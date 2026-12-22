"""Read side of the local index: hybrid (FTS + vector) search, graph lookups, snapshots."""

from __future__ import annotations

import logging
import re
import shutil
import sqlite3
import threading
from collections import OrderedDict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Literal, Self

import numpy as np

from citescout.index import SearchFilters
from citescout.index.authors import surname_key
from citescout.index.db import published_before_sql, row_to_paper, searchable_sql
from citescout.index.fts import fts_query, search_fts
from citescout.index.graph import (
    bib_links,
    co_cited,
    in_field_before,
    neighbors,
    node_to_paper,
    pool_votes,
)
from citescout.index.match import (
    ExternalIndex,
    IndexCand,
    best_index_match,
    external_index,
)
from citescout.index.vectors import VectorIndex
from citescout.models import Paper
from citescout.names import compact_variants

log = logging.getLogger(__name__)


@dataclass
class Hit:
    node: str
    paper: Paper
    score: float  # reciprocal-rank-fusion score
    ranks: dict[str, int] = field(default_factory=dict)  # source -> 1-based rank
    # Raw source scores, None when that source did not return the paper:
    bm25: float | None = None  # negated weighted BM25 from search_fts (higher = better)
    cosine: float | None = None  # cosine similarity to the query vector


_MASK_CACHE = 16  # filter values whose vector row masks LocalIndex keeps


def _allowed_ids(
    db: sqlite3.Connection,
    f: SearchFilters | None,
    extra_tiers: Sequence[str] = (),
) -> np.ndarray | None:
    """Paper ids satisfying the filters (None = unrestricted), for the vector search.

    Vectors cover every row searchable with all extra tiers, so a mask is also needed
    (even without filters) when rows of a tier outside `extra_tiers` exist.
    """
    track, targs = searchable_sql(extra_tiers=extra_tiers)
    where = [track, "COALESCE(non_paper, 0) = 0"]
    args: list = list(targs)
    n_base = len(where)
    f = f if f is not None else SearchFilters()
    if f.tiers:
        where.append(f"ccf_tier IN ({','.join('?' * len(f.tiers))})")
        args += f.tiers
    if f.areas:
        where.append(f"area IN ({','.join('?' * len(f.areas))})")
        args += f.areas
    if f.year_min is not None:
        where.append("year >= ?")
        args.append(f.year_min)
    if f.year_max is not None:
        where.append("year <= ?")
        args.append(f.year_max)
    if f.published_before is not None:
        where.append(published_before_sql())
        args += [f.published_before.isoformat(), f.published_before.year]
    if len(where) == n_base:
        marks = ",".join("?" * len(extra_tiers))
        try:
            excluded = db.execute(
                "SELECT 1 FROM papers WHERE COALESCE(main_track, 0) != 1"
                " AND tier IS NOT NULL"
                + (f" AND tier NOT IN ({marks})" if extra_tiers else "")
                + " LIMIT 1",
                list(extra_tiers),
            ).fetchone()
        except sqlite3.OperationalError as e:
            if "no such column: tier" not in str(e):  # unmigrated index
                raise
            excluded = None
        if excluded is None:
            return None
    sql = "SELECT id FROM papers WHERE " + " AND ".join(where)
    return np.fromiter((r[0] for r in db.execute(sql, args)), dtype=np.int64)


def _filter_sql(f: SearchFilters | None) -> tuple[str, list]:
    """` AND ...` clauses (alias `p`) for the search filters, and their arguments."""
    if f is None:
        return "", []
    sql: list[str] = []
    args: list = []
    if f.tiers:
        sql.append(f"p.ccf_tier IN ({','.join('?' * len(f.tiers))})")
        args += f.tiers
    if f.areas:
        sql.append(f"p.area IN ({','.join('?' * len(f.areas))})")
        args += f.areas
    if f.year_min is not None:
        sql.append("p.year >= ?")
        args.append(f.year_min)
    if f.year_max is not None:
        sql.append("p.year <= ?")
        args.append(f.year_max)
    if f.published_before is not None:
        sql.append(published_before_sql("p"))
        args += [f.published_before.isoformat(), f.published_before.year]
    return "".join(f" AND {c}" for c in sql), args


def open_readonly(db_path: Path, check_same_thread: bool = True) -> sqlite3.Connection:
    """Read-only connection (no pragma or schema writes); FileNotFoundError if missing."""
    db_path = Path(db_path)
    if not db_path.is_file():
        raise FileNotFoundError(f"index database not found: {db_path}")
    db = sqlite3.connect(
        f"file:{db_path}?mode=ro",
        uri=True,
        timeout=120,
        check_same_thread=check_same_thread,
    )
    db.row_factory = sqlite3.Row
    return db


# hosts that serve a paper's PDF to anyone (proceedings published open access). A link
# to any other host (a publisher, ACM's digital library) is not followed from the index
FREE_PDF_HOSTS = (
    "usenix.org", "aclanthology.org", "openreview.net", "proceedings.mlr.press",
    "papers.nips.cc", "proceedings.neurips.cc", "openaccess.thecvf.com", "vldb.org",
    "ojs.aaai.org", "www.ijcai.org", "jmlr.org",
)  # fmt: skip


def free_pdf_host(url: str) -> bool:
    from urllib.parse import urlparse

    host = (urlparse(url).hostname or "").lower()
    return urlparse(url).scheme == "https" and any(
        host == h or host.endswith("." + h) for h in FREE_PDF_HOSTS
    )


class LocalIndex:
    """Read-only view of the index (SQLite opened with mode=ro; never writes).

    Thread-safe (e.g. several `asyncio.to_thread` calls at once): the shared SQLite
    connection is used under a lock (for the methods that keep cached state); the
    searches and graph reads use a per-thread connection and FAISS runs outside the
    lock, so they run in parallel.
    `sources_used` describes the most recent hybrid_search of any thread.
    """

    def __init__(
        self,
        db_path: Path,
        vectors_dir: Path | None,
        extra_tiers: Sequence[str] = (),
    ) -> None:
        self.db_path = Path(db_path)
        self._warned_pdf: set[str] = set()
        self.db = open_readonly(db_path, check_same_thread=False)
        # The configured extra tiers (the default when a call passes none). Callers
        # pass their effective tiers (`config.effective_tiers`) per call, so one shared
        # index serves ablations with and without the extra tiers.
        self.extra_tiers: tuple[str, ...] = tuple(extra_tiers)
        self.has_tier_column: bool = any(
            r[1] == "tier" for r in self.db.execute("PRAGMA table_info(papers)")
        )
        if self.extra_tiers and not self.has_tier_column:
            log.warning("index has no tier column; run any write command to migrate")
            self.extra_tiers = ()
        self._lock = threading.Lock()
        self.vectors: VectorIndex | None = None
        if vectors_dir is not None and Path(vectors_dir).is_dir():
            try:
                self.vectors = VectorIndex.load(Path(vectors_dir))
            except FileNotFoundError:
                self.vectors = None
        # (tiers, SearchFilters.key()) -> vector row mask (None = unrestricted), small
        # LRU. The index is a read-only view: masks are not invalidated by later writes.
        self._masks: OrderedDict[tuple, np.ndarray | None] = OrderedDict()
        self.has_fts: bool = (
            self.db.execute(
                "SELECT 1 FROM sqlite_master WHERE name = 'papers_fts'"
            ).fetchone()
            is not None
        )
        self.sources_used: list[str] = []  # sources queried by the last hybrid_search
        self._external: ExternalIndex | None = None
        # one read-only connection per worker thread for the keyword part of
        # hybrid_search, so searches run in parallel instead of queueing on `_lock`
        self._local = threading.local()
        self._readers: list[sqlite3.Connection] = []
        self._closed = False

    def _reader(self) -> sqlite3.Connection:
        """This thread's own read-only connection (opened on first use)."""
        db = getattr(self._local, "db", None)
        if db is None:
            db = open_readonly(self.db_path, check_same_thread=False)
            self._local.db = db
            with self._lock:
                self._readers.append(db)
        return db

    @property
    def has_vectors(self) -> bool:
        return self.vectors is not None

    def tiers(self, extra_tiers: Sequence[str] | None = None) -> tuple[str, ...]:
        """The extra tiers a call searches: `extra_tiers`, or the configured ones when
        None; always empty on an unmigrated index (no tier column)."""
        if not self.has_tier_column:
            return ()
        return self.extra_tiers if extra_tiers is None else tuple(extra_tiers)

    def close(self) -> None:
        with self._lock:
            self.db.close()
            for db in self._readers:
                db.close()
            self._readers.clear()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def hybrid_search(
        self,
        query: str,
        query_vec: list[float] | None,
        k: int,
        filters: SearchFilters | None = None,
        rrf_k: int = 60,
        allow_missing_vectors: bool = False,
        extra_tiers: Sequence[str] | None = None,
    ) -> list[Hit]:
        """Reciprocal-rank fusion of BM25 and vector search.

        `extra_tiers`: the caller's effective extra tiers (None: the configured ones).

        Raises ValueError when `query_vec` is given but the index has no vectors,
        unless `allow_missing_vectors` (then it is FTS only). The sources actually
        queried are in `self.sources_used`; each Hit has its per-source ranks and
        raw scores.
        """
        if query_vec is not None and self.vectors is None and not allow_missing_vectors:
            raise ValueError(
                "query_vec given but the index has no vectors; embed the index or "
                "pass allow_missing_vectors=True"
            )
        pool = k * 3
        results: dict[str, list[tuple[int, float]]] = {}
        use_vec = self.vectors is not None and query_vec is not None
        mask = None
        tiers = self.tiers(extra_tiers)
        reader = self._reader()
        if self.has_fts:  # outside the lock: each thread has its own connection
            results["fts"] = search_fts(reader, query, pool, filters, tiers)
        with self._lock:
            if use_vec:
                mask = self._row_mask(filters, tiers)
        if use_vec:
            assert self.vectors is not None and query_vec is not None
            results["vec"] = self.vectors.search(query_vec, pool, row_mask=mask)
        self.sources_used = list(results)
        scores: dict[int, float] = {}
        ranks: dict[int, dict[str, int]] = {}
        raw: dict[int, dict[str, float]] = {}
        for name, hits_ in results.items():
            for rank, (pid, value) in enumerate(hits_, start=1):
                scores[pid] = scores.get(pid, 0.0) + 1.0 / (rrf_k + rank)
                ranks.setdefault(pid, {})[name] = rank
                raw.setdefault(pid, {})[name] = value
        hits: list[Hit] = []
        # rows come from this thread's own connection
        for pid in sorted(scores, key=lambda p: (-scores[p], p)):
            row = reader.execute("SELECT * FROM papers WHERE id = ?", (pid,)).fetchone()
            if row is None:  # vector shard newer than the database
                continue
            hits.append(
                Hit(
                    f"p:{pid}",
                    row_to_paper(row),
                    scores[pid],
                    ranks[pid],
                    bm25=raw[pid].get("fts"),
                    cosine=raw[pid].get("vec"),
                )
            )
            if len(hits) == k:
                break
        return hits

    def name_lookup(
        self,
        name: str,
        k: int = 10,
        extra_tiers: Sequence[str] | None = None,
        filters: SearchFilters | None = None,
        *,
        cites_before: date | None = None,
        exclude: Iterable[str] = (),
    ) -> list[Hit]:
        """Papers whose title, then abstract, contains `name` as an exact phrase. When
        no title has the phrase, the title column is searched once more under the
        hyphen/space variants of the name (`names.compact_variants`: "Leval" finds
        "L-Eval", "TinyLFU" finds "Tiny-LFU", "Rocks DB" finds "RocksDB").

        Title hits come first, then abstract-only hits; within each, by in-field
        citations (most first). Same tier scope and filters as `hybrid_search`.
        `[]` for names shorter than 2 characters or without FTS.

        `cites_before` (evaluation): the in-field citations are counted as of that
        date (`in_field_before`, `exclude` never counted), over up to
        NAME_POOL matches per column taken in id order, so a later paper's
        citations never decide which hits are examined.
        """
        words = re.findall(r"[^\W_]+", name.lower())
        if len("".join(words)) < 2 or not self.has_fts:
            return []
        phrase = '"' + " ".join(words) + '"'
        variants = compact_variants(name)
        tiers = self.tiers(extra_tiers)
        scope, scope_args = searchable_sql("p", tiers)
        extra, extra_args = _filter_sql(filters)
        ids: list[int] = []
        title_n = 0
        with self._lock:
            for col in ("title", "abstract"):
                if cites_before is None:
                    sql = (
                        "SELECT p.id FROM papers_fts JOIN papers p ON p.id = papers_fts.rowid"
                        " LEFT JOIN node_scores ns ON ns.node = 'p:' || p.id"
                        f" WHERE papers_fts MATCH ? AND {scope} AND COALESCE(p.non_paper, 0) = 0{extra}"
                        " ORDER BY COALESCE(ns.in_field_cites, 0) DESC, p.id LIMIT ?"
                    )
                else:
                    sql = (
                        "SELECT p.id FROM papers_fts JOIN papers p ON p.id = papers_fts.rowid"
                        f" WHERE papers_fts MATCH ? AND {scope} AND COALESCE(p.non_paper, 0) = 0{extra}"
                        " ORDER BY p.id LIMIT ?"
                    )
                limit = k if cites_before is None else max(k, NAME_POOL)
                matches = [f"{col} : {phrase}"]
                try:
                    rows = self.db.execute(
                        sql, [matches[0], *scope_args, *extra_args, limit]
                    ).fetchall()
                    if col == "title" and not rows and variants:
                        # no title spells the name as written: try it with hyphens
                        # and spaces moved (one FTS query over a few phrases)
                        alt = (
                            "title : (" + " OR ".join(f'"{v}"' for v in variants) + ")"
                        )
                        rows = self.db.execute(
                            sql, [alt, *scope_args, *extra_args, limit]
                        ).fetchall()
                except sqlite3.OperationalError as e:
                    if "no such table" in str(e):  # FTS or scores not built
                        return []
                    raise
                if cites_before is not None and rows:
                    counts = in_field_before(
                        self.db, [f"p:{r[0]}" for r in rows], cites_before, exclude
                    )
                    rows = sorted(rows, key=lambda r: (-counts[f"p:{r[0]}"], r[0]))
                    rows = rows[:k]
                for r in rows:
                    if r[0] not in ids:
                        ids.append(r[0])
                if col == "title":
                    title_n = len(ids)
            # keep room for abstract-only hits (an originator may not name itself in
            # its title) when title hits alone would fill every slot
            n_abs = len(ids) - title_n
            keep_title = min(title_n, k - min(n_abs, k // 3))
            ids = ids[:keep_title] + ids[title_n:]
            title_n = keep_title
            hits: list[Hit] = []
            for rank, pid in enumerate(ids[:k], start=1):
                row = self.db.execute(
                    "SELECT * FROM papers WHERE id = ?", (pid,)
                ).fetchone()
                if row is None:
                    continue
                in_title = rank <= title_n
                hits.append(
                    Hit(
                        f"p:{pid}",
                        row_to_paper(row),
                        (1.0 if in_title else 0.0) + 1.0 / (60 + rank),
                        {"name_title" if in_title else "name_abstract": rank},
                    )
                )
        return hits

    def by_authors(
        self,
        surnames: Sequence[str],
        k: int = 20,
        extra_tiers: Sequence[str] | None = None,
        filters: SearchFilters | None = None,
        *,
        year_from: int | None = None,
        year_to: int | None = None,
        exclude: Iterable[str] = (),
    ) -> list[Hit]:
        """Papers with ALL the given author surnames (`surname_key` applied), through
        the `paper_authors` table (`citescout index authors`); most cited first, then
        by id. Same tier scope and filters as `name_lookup`; `year_from`/`year_to` are
        inclusive bounds on the year. `[]` without surnames or without the table."""
        keys = list(dict.fromkeys(k_ for s in surnames if (k_ := surname_key(s))))
        if not keys or k <= 0:
            return []
        scope, scope_args = searchable_sql("p", self.tiers(extra_tiers))
        extra, extra_args = _filter_sql(filters)
        if year_from is not None:
            extra += " AND p.year >= ?"
            extra_args.append(year_from)
        if year_to is not None:
            extra += " AND p.year <= ?"
            extra_args.append(year_to)
        skip = []
        for node in exclude:
            if node.startswith("p:") and node[2:].isdigit():
                skip.append(int(node[2:]))
        if skip:
            extra += f" AND p.id NOT IN ({','.join('?' * len(skip))})"
            extra_args += skip
        with self._lock:
            try:
                # rarest surname first: its rows drive the joins on the primary key
                counts = {
                    key: self.db.execute(
                        "SELECT COUNT(*) FROM paper_authors WHERE surname = ?", (key,)
                    ).fetchone()[0]
                    for key in keys
                }
                if not all(counts.values()):
                    return []
                keys.sort(key=counts.__getitem__)
                joins = "".join(
                    f" JOIN paper_authors a{i} ON a{i}.paper = a0.paper"
                    f" AND a{i}.surname = ?"
                    for i in range(1, len(keys))
                )
                rows = self.db.execute(
                    "SELECT p.* FROM paper_authors a0"
                    f"{joins} JOIN papers p ON p.id = a0.paper"
                    f" WHERE a0.surname = ? AND {scope}"
                    f" AND COALESCE(p.non_paper, 0) = 0{extra}"
                    " ORDER BY COALESCE(p.cited_by, 0) DESC, p.id LIMIT ?",
                    [*keys[1:], keys[0], *scope_args, *extra_args, k],
                ).fetchall()
            except sqlite3.OperationalError as e:
                if "no such table" in str(e):
                    return []
                raise
        return [
            Hit(f"p:{r['id']}", row_to_paper(r), 1.0 / (60 + rank), {"authors": rank})
            for rank, r in enumerate(rows, start=1)
        ]

    def _row_mask(
        self, filters: SearchFilters | None, tiers: tuple[str, ...]
    ) -> np.ndarray | None:
        """Cached vector row mask for `filters` under `tiers` (call with the lock held)."""
        if self.vectors is None:
            return None
        key = (tuple(sorted(set(tiers))), (filters or SearchFilters()).key())
        if key in self._masks:
            self._masks.move_to_end(key)
            return self._masks[key]
        allowed = _allowed_ids(self.db, filters, tiers)
        mask = None if allowed is None else self.vectors.row_mask(allowed)
        self._masks[key] = mask
        if len(self._masks) > _MASK_CACHE:
            self._masks.popitem(last=False)
        return mask

    def match_title(
        self, title: str, year: int | None, authors: list[str]
    ) -> IndexCand | None | Literal["unverified"]:
        """`best_index_match` over every row (existence checks: resolver, scan,
        fabrication audit) under the lock; the external index is built once."""
        with self._lock:
            if self._external is None:
                self._external = external_index(self.db)
            return best_index_match(self.db, title, year, authors, ext=self._external)

    def match_searchable(
        self,
        title: str,
        year: int | None,
        authors: list[str],
        extra_tiers: Sequence[str] | None = None,
    ) -> IndexCand | None | Literal["unverified"]:
        """`match_title` among the rows search returns under `extra_tiers` (None: the
        configured tiers), non-preprint rows first: for verified suggestions."""
        tiers = self.tiers(extra_tiers)
        with self._lock:
            if self._external is None:
                self._external = external_index(self.db)
            return best_index_match(
                self.db, title, year, authors, ext=self._external, searchable=tiers
            )

    def get(self, node: str) -> Paper | None:
        return node_to_paper(self._reader(), node)

    def free_pdf(self, node: str) -> tuple[str | None, str | None]:
        """(a PDF link of the paper on a host that serves it free, the arXiv id of
        the same paper held as a preprint row under the same title) for an index
        paper; (None, None) when neither is known."""
        kind, _, ident = node.partition(":")
        if kind != "p" or not ident.isdigit():
            return None, None
        with self._lock:
            row = self.db.execute(
                "SELECT pdf_url, arxiv_id, norm_title FROM papers WHERE id = ?",
                (int(ident),),
            ).fetchone()
            if row is None:
                return None, None
            url = row[0] if row[0] and free_pdf_host(row[0]) else None
            twin = row[1]
            if not twin and row[2]:
                hit = self.db.execute(
                    "SELECT arxiv_id FROM papers WHERE norm_title = ? AND id <> ? "
                    "AND arxiv_id IS NOT NULL LIMIT 1",
                    (row[2], int(ident)),
                ).fetchone()
                twin = hit[0] if hit else None
        return url, twin

    def pdf_path(self, node: str) -> Path | None:
        """The local PDF of an index paper (``papers.pdf_path``) as an absolute path, or
        None. A relative value is looked up under the database directory, the data
        directory (its parent) and the working directory; a path that resolves outside
        the data directory is refused."""
        kind, _, ident = node.partition(":")
        if kind != "p" or not ident.isdigit():
            return None
        with self._lock:
            row = self.db.execute(
                "SELECT pdf_path FROM papers WHERE id = ?", (int(ident),)
            ).fetchone()
        value = (row[0] if row else None) or ""
        if not value.lower().endswith(".pdf"):  # NULL or an "error:<status>" marker
            return None
        data_dir = self.db_path.parent.parent.resolve()
        path = Path(value)
        # Stored values are relative to the repository root (the data directory's
        # parent: `data/pdfs/arxiv/...`), or absolute; older ones relative to the
        # database or data directory.
        bases = (
            (None,)
            if path.is_absolute()
            else (
                data_dir.parent,
                self.db_path.parent,
                data_dir,
                Path.cwd(),
            )
        )
        outside = None
        for base in bases:
            cand = (base / path if base else path).resolve()
            if not cand.is_file():
                continue
            if cand.is_relative_to(data_dir):
                return cand
            outside = outside or cand
        if outside is not None and value not in self._warned_pdf:
            self._warned_pdf.add(value)
            log.warning(
                "pdf_path %s of %s resolves outside the data directory %s: refused",
                value,
                node,
                data_dir,
            )
        return None

    def by_doi(self, doi: str) -> Paper | None:
        """The index paper (or external work) with this DOI (case-insensitive: DOIs
        are stored lowercase, so the lookup can use the papers_doi index)."""
        doi = doi.strip().lower()
        if not doi:
            return None
        with self._lock:
            row = self.db.execute(
                "SELECT id FROM papers WHERE doi = ? LIMIT 1", (doi,)
            ).fetchone()
            if row is not None:
                return node_to_paper(self.db, f"p:{row['id']}")
            row = self.db.execute(
                "SELECT openalex_id FROM external_works WHERE doi = ? LIMIT 1",
                (doi,),
            ).fetchone()
            if row is not None:
                return node_to_paper(self.db, f"x:{row['openalex_id']}")
        return None

    def neighbors(
        self,
        node: str,
        direction: Literal["refs", "cited_by"],
        k: int,
        filters: SearchFilters | None = None,
        exclude: set[str] | frozenset = frozenset(),
        extra_tiers: Sequence[str] | None = None,
    ) -> list[str]:
        """See `graph.neighbors`; filters/exclude apply to the returned nodes."""
        tiers = self.tiers(extra_tiers)
        return neighbors(self._reader(), node, direction, k, filters, exclude, tiers)

    def co_cited(
        self,
        nodes: list[str],
        k: int,
        exclude: set[str] | frozenset = frozenset(),
        filters: SearchFilters | None = None,
        extra_tiers: Sequence[str] | None = None,
    ) -> list[tuple[str, int]]:
        """See `graph.co_cited`; only p: inputs count, x: inputs are ignored."""
        tiers = self.tiers(extra_tiers)
        return co_cited(self._reader(), nodes, k, exclude, filters, tiers)

    def pool_votes(self, voters: list[str], candidates: list[str]) -> dict[str, int]:
        """See `graph.pool_votes`."""
        return pool_votes(self._reader(), voters, candidates)

    def bib_links(
        self, bib: Iterable[str], candidates: Iterable[str]
    ) -> dict[str, int]:
        """See `graph.bib_links`."""
        return bib_links(self._reader(), bib, candidates)

    def resolve_entries(
        self, entries: dict[str, dict], extra_tiers: Sequence[str] | None = None
    ) -> list[str]:
        """Index nodes of a draft's bibliography entries (DOI first, then the title,
        year and authors as for verified suggestions), in entry order, no repeats."""
        out: list[str] = []
        for e in entries.values():
            node = None
            doi = (e.get("doi") or "").strip().lower()
            if doi:
                p = self.by_doi(doi)
                if p is not None and p.index_id is not None:
                    node = f"p:{p.index_id}"
            title = (e.get("title") or "").strip().strip("{}")
            if node is None and title:
                year = e.get("year")
                y = int(year) if str(year or "").strip().isdigit() else None
                authors = [
                    a.strip()
                    for a in (e.get("author") or "").split(" and ")
                    if a.strip()
                ]
                m = self.match_searchable(title, y, authors, extra_tiers)
                if m is not None and m != "unverified":
                    node = m.node
            if node and node not in out:
                out.append(node)
        return out

    def rank_within(
        self,
        query: str,
        nodes: Sequence[str],
        k: int,
        query_vec: list[float] | None = None,
    ) -> list[str]:
        """`nodes` (index papers only) ordered by how well they match `query`:
        reciprocal-rank fusion of BM25 among them and, with `query_vec`, vector
        similarity among them. Nodes matching neither are left out."""
        ids = [int(n[2:]) for n in nodes if n.startswith("p:") and n[2:].isdigit()]
        if not ids or k <= 0:
            return []
        orders: list[list[int]] = []
        q = fts_query(query)
        if q and self.has_fts:
            sql = (
                "SELECT rowid FROM papers_fts WHERE papers_fts MATCH ? "
                f"AND rowid IN ({','.join('?' * len(ids))}) ORDER BY bm25(papers_fts)"
            )
            with self._lock:
                orders.append([r[0] for r in self.db.execute(sql, [q, *ids])])
        if query_vec is not None and self.vectors is not None:
            with self._lock:
                orders.append(
                    [
                        p
                        for p, _ in self.vectors.search(
                            query_vec, len(ids), allowed=set(ids)
                        )
                    ]
                )
        score: dict[int, float] = {}
        for order in orders:
            for i, p in enumerate(order):
                score[p] = score.get(p, 0.0) + 1 / (60 + i + 1)
        ranked = sorted(score, key=lambda p: -score[p])
        return [f"p:{p}" for p in ranked[:k]]

    def scores(self, node: str) -> tuple[int, float]:
        """(in-field citations, PageRank); (0, 0.0) for unscored nodes."""
        row = (
            self._reader()
            .execute(
                "SELECT in_field_cites, pagerank FROM node_scores WHERE node = ?",
                (node,),
            )
            .fetchone()
        )
        return (int(row[0] or 0), float(row[1] or 0.0)) if row else (0, 0.0)

    def in_field_before(
        self, nodes: list[str], published_before: date, exclude: Iterable[str]
    ) -> dict[str, int]:
        """In-field citations as of `published_before` (see `graph.in_field_before`)."""
        return in_field_before(self._reader(), nodes, published_before, exclude)


NAME_POOL = 500  # name_lookup with cites_before: matches ranked per column


def snapshot(
    db_path: Path, vectors_dir: Path, snapshots_dir: Path, today: date
) -> Path:
    """Consistent copy (sqlite backup API) plus the vectors dir under snapshots_dir/YYYYMMDD."""
    stamp = today.strftime("%Y%m%d")
    out = Path(snapshots_dir) / stamp
    out.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(db_path, timeout=120)
    dst = sqlite3.connect(out / f"papers-{stamp}.sqlite")
    try:
        src.backup(dst)
        dst.execute("PRAGMA journal_mode=DELETE")  # self-contained single file
    finally:
        dst.close()
        src.close()
    target = out / "vectors"
    if target.exists():
        shutil.rmtree(target)
    if Path(vectors_dir).is_dir():
        shutil.copytree(vectors_dir, target)
    return out
