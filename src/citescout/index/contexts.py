"""Citation-context index: how do other papers cite a name?

`build_contexts` runs GROBID full-text extraction over the PDFs we hold and stores, for
every in-text citation, the words right before the marker (the anchor) and the cited
reference. `SqliteContextIndex` answers "which works are cited for <name>" and "which
names is this work cited for" (the `ContextIndex` protocol of `pipeline/things.py`).
"""

from __future__ import annotations

import asyncio
import re
import sqlite3
import threading
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx
from lxml import etree

from citescout.index.db import connect, row_to_paper, title_key
from citescout.index.grobid import RawContext, parse_citation_contexts
from citescout.index.match import ExcludedKeys, is_preprint
from citescout.index.resolve import _papers_by_key, _pick_by_year
from citescout.index.search import open_readonly
from citescout.names import _camel_words, compact, name_key
from citescout.pipeline.things import (
    _STOP,
    CITED_LIKE_CONTEXTS,
    CITED_LIKE_K,
    CitedFor,
    CitedLike,
)
from citescout.text import strip_author_prefix

__all__ = [
    "CITED_LIKE_CONTEXTS",
    "CITED_LIKE_K",
    "BuildStats",
    "CitedLike",
    "GrobidUnavailable",
    "RawContext",
    "SqliteContextIndex",
    "anchor_keys",
    "build_context_fts",
    "build_contexts",
    "like_query",
    "parse_citation_contexts",
]

MIN_TITLE_KEY = 10  # shorter title keys are too ambiguous to link
MIN_NAME_COUNT = 2  # names_for: a name must be seen this often
MAX_KEY_ROWS = 5000  # contexts read for one key (the most recently stored)
MAX_NAME_TOKENS = 3  # stored names and phrase keys have at most this many tokens
Progress = Callable[[int, int], None]


def _tokens(text: str) -> list[str]:
    """Tokens of `citescout.names.name_key` (lowercase, accents stripped, internal
    hyphens kept): the one normalisation of the draft side, storage and query."""
    return name_key(text).split()


def anchor_norm(anchor_raw: str) -> str:
    return name_key(anchor_raw)


def anchor_keys(anchor_raw: str) -> list[str]:
    """Keys to index an anchor under: its last token, and its last 2 and 3 tokens
    (`name_key` tokens)."""
    toks = _tokens(anchor_raw)
    keys = [" ".join(toks[-n:]) for n in (1, 2, 3) if len(toks) >= n]
    return list(dict.fromkeys(keys))


COMPACT_PREFIX = "="  # key prefix of a name's compact form (never a `name_key` char)


def query_keys(name: str) -> list[str]:
    """Every key whose rows are the same name as `name` up to hyphens and spaces:
    its `name_key`, its compact key (indexes built with compact keys), and the
    hyphen / space / joined / camel-case spellings (indexes built without them).
    Rows reached through any of them are exact-name rows (compact-equal), not
    fallbacks. [] for a name of more than MAX_NAME_TOKENS tokens or no tokens."""
    key, truncated = _query_key(name)
    if key is None or truncated:
        return []
    toks = key.split()
    keys = [key, COMPACT_PREFIX + compact(key)]
    spellings = {"".join(toks), " ".join(toks), "-".join(toks)}
    spellings |= {" ".join(toks).replace("-", " "), " ".join(toks).replace("-", "")}
    camel = " ".join(_camel_words(name))
    if camel:
        spellings |= {camel, camel.replace(" ", "-"), camel.replace(" ", "")}
    keys += sorted(
        k for k in spellings if k != key and len(k.split()) <= MAX_NAME_TOKENS
    )
    return keys


def _query_key(name: str) -> tuple[str | None, bool]:
    """(key, truncated) of a query name: its `name_key`; a name of more than
    MAX_NAME_TOKENS tokens is looked up under its last MAX_NAME_TOKENS (truncated:
    every row found that way is a fallback). There is no last-token fallback."""
    toks = _tokens(name)
    if not toks:
        return None, False
    return " ".join(toks[-MAX_NAME_TOKENS:]), len(toks) > MAX_NAME_TOKENS


# --- build -----------------------------------------------------------------------------


@dataclass
class BuildStats:
    done: int = 0
    failed: int = 0
    contexts: int = 0
    skipped: int = 0  # transport errors: left untried for the next run


class _Linker:
    """Link cited references to `papers` / `external_works` (DOI, then title key)."""

    def __init__(self, db: sqlite3.Connection, citing: int) -> None:
        self.db, self.citing = db, citing
        self._cache: dict[tuple, tuple[int | None, str | None]] = {}

    def link(self, c: RawContext) -> tuple[int | None, str | None]:
        k = (c.ref_doi, c.ref_title, c.ref_year)
        if k not in self._cache:
            self._cache[k] = self._link(c)
        return self._cache[k]

    def _link(self, c: RawContext) -> tuple[int | None, str | None]:
        if c.ref_doi:
            row = self.db.execute(
                "SELECT id FROM papers WHERE doi = ? AND id != ? LIMIT 1",
                (c.ref_doi, self.citing),
            ).fetchone()
            if row:
                return row[0], None
            row = self.db.execute(
                "SELECT openalex_id FROM external_works WHERE doi = ? LIMIT 1",
                (c.ref_doi,),
            ).fetchone()
            if row:
                return None, row[0]
        for t in dict.fromkeys((c.ref_title, strip_author_prefix(c.ref_title))):
            key = title_key(t)
            if len(key) < MIN_TITLE_KEY:
                continue
            found = [x for x in _papers_by_key(self.db, key) if x[0] != self.citing]
            if found:
                return _pick_by_year(found, c.ref_year), None
        return None, None


def _store_keys(c: RawContext, norm: str) -> list[str]:
    """A name is indexed under its full run, its last token (so "vSwitch" finds
    "Open vSwitch", as a fallback row) and its compact form ("=" + `names.compact`, so
    "Leval", "L-Eval" and "L Eval" meet); a phrase under its last 1, 2 and 3 tokens.
    Hyphens stay inside a token ("x-engine" is one token)."""
    if c.name_like and c.name:
        keys = [norm, norm.split()[-1]]
        flat = compact(norm)
        if flat:  # "=tinylfu": one key for every hyphen/space spelling of the name
            keys.append(COMPACT_PREFIX + flat)
        return list(dict.fromkeys(keys))
    return anchor_keys(c.anchor_raw)


def _is_page(c: RawContext, linked: bool) -> bool:
    from citescout.scan import _PAPER_SITES

    if linked or c.ref_doi or not c.ref_url or c.ref_venue:
        return False
    return not any(site in c.ref_url.lower() for site in _PAPER_SITES)


def _store(
    db: sqlite3.Connection, pid: int, year: int | None, ctxs: list[RawContext]
) -> int:
    linker = _Linker(db, pid)
    n = 0
    for c in ctxs:
        paper, oa = linker.link(c)
        norm = name_key(c.name) if c.name_like and c.name else anchor_norm(c.anchor_raw)
        if not norm:
            continue
        cur = db.execute(
            """INSERT INTO cite_contexts (citing, anchor_norm, anchor_raw, name_like,
                   cited_paper, cited_openalex, cited_raw, cited_url, is_page, citing_year)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                pid,
                norm,
                c.anchor_raw,
                int(c.name_like),
                paper,
                oa,
                c.ref_raw or c.ref_title,
                c.ref_url,
                int(_is_page(c, paper is not None or oa is not None)),
                year,
            ),
        )
        db.executemany(
            "INSERT INTO cite_context_keys (key, ctx) VALUES (?, ?)",
            [(k, cur.lastrowid) for k in _store_keys(c, norm)],
        )
        n += 1
    return n


TRANSIENT = frozenset({429, 502, 503, 504})  # left untried: retried next run
MAX_CONSECUTIVE_DOWN = 5
_BACKOFF = 2.0  # seconds, times the attempt number


class GrobidUnavailable(RuntimeError):
    """GROBID did not answer MAX_CONSECUTIVE_DOWN requests in a row."""


async def _fetch(
    client: httpx.AsyncClient, url: str, pdf: Path
) -> tuple[int, bytes] | None:
    """processFulltextDocument: (status, body), or None on a transport error."""
    data = {
        "segmentSentences": "1",
        "includeRawCitations": "1",
        "consolidateCitations": "0",
    }
    body = await asyncio.to_thread(pdf.read_bytes)
    r = None
    for attempt in range(3):
        try:
            r = await client.post(
                f"{url}/api/processFulltextDocument",
                data=data,
                files={"input": (pdf.name, body, "application/pdf")},
            )
        except httpx.TransportError:
            return None
        if r.status_code != 503:
            break
        await asyncio.sleep(_BACKOFF * (attempt + 1))
    return r.status_code, r.content


async def build_contexts(
    db_path: Path,
    grobid_url: str,
    *,
    limit: int | None = None,
    concurrency: int = 4,
    progress: Progress | None = None,
) -> BuildStats:
    """Fill `cite_contexts` for papers with a local PDF and `ctx_status IS NULL`.

    Resumable; one transaction per paper. A paper whose PDF is missing, whose GROBID
    answer is a (non-transient) error or is not XML is marked `failed`. A transport
    error or a 429/502/503/504 answer leaves it untried; after
    MAX_CONSECUTIVE_DOWN transport errors in a row the run stops with
    `GrobidUnavailable`. All database writes happen on the calling thread.
    """
    db = connect(db_path)
    try:
        rows = db.execute(
            """SELECT id, pdf_path, year FROM papers
               WHERE pdf_path LIKE '%.pdf' AND ctx_status IS NULL ORDER BY id"""
        ).fetchall()
        if limit:
            rows = rows[:limit]
        stats = BuildStats()
        sem = asyncio.Semaphore(max(1, concurrency))
        url = grobid_url.rstrip("/")
        down = {"n": 0}
        async with httpx.AsyncClient(timeout=300, trust_env=False) as client:

            async def work(pid: int, pdf: str, year: int | None):
                p = Path(pdf)
                if not p.is_file():
                    return pid, year, "failed", []
                async with sem:
                    if down["n"] >= MAX_CONSECUTIVE_DOWN:
                        return pid, year, None, []
                    res = await _fetch(client, url, p)
                if res is None:
                    down["n"] += 1
                    return pid, year, None, []
                down["n"] = 0
                status, body = res
                if status in TRANSIENT:
                    return pid, year, None, []
                if status != 200:
                    return pid, year, "failed", []
                try:
                    return pid, year, "ok", parse_citation_contexts(body)
                except etree.XMLSyntaxError:
                    return pid, year, "failed", []

            tasks = [asyncio.create_task(work(*r)) for r in rows]
            for fut in asyncio.as_completed(tasks):
                pid, year, status, ctxs = await fut
                if status is None:
                    stats.skipped += 1
                else:
                    with db:  # one transaction per paper
                        if status == "ok":
                            stats.contexts += _store(db, pid, year, ctxs)
                        db.execute(
                            "UPDATE papers SET ctx_status = ? WHERE id = ?",
                            (status, pid),
                        )
                    stats.done += status == "ok"
                    stats.failed += status == "failed"
                if progress is not None:
                    progress(stats.done + stats.failed + stats.skipped, len(rows))
        if down["n"] >= MAX_CONSECUTIVE_DOWN:
            raise GrobidUnavailable(
                f"GROBID at {grobid_url} did not answer {MAX_CONSECUTIVE_DOWN} requests"
                f" in a row; stopped after {stats.done} papers ({stats.skipped} untried)"
            )
        return stats
    finally:
        db.close()


_CITE_CMD = re.compile(
    r"\\(?:[a-zA-Z]*cite[a-zA-Z]*|ref|label)\*?(?:\[[^\]]*\])*\{[^}]*\}"
)
_LATEX_CMD = re.compile(r"\\[a-zA-Z]+\*?")
_WORD = re.compile(r"[^\W_]+")
MIN_LIKE_TERM = 3


def like_query(text: str, max_terms: int = 12) -> str:
    """FTS5 `OR` query of the distinct content words of `text` ("" when none remain).

    LaTeX commands (a citation with its keys too), digits-only tokens, stop words and
    tokens shorter than MIN_LIKE_TERM are dropped; when more than `max_terms` words
    remain the `max_terms` longest are kept (ties: first occurrence), in text order.
    Terms are plain letters and digits in double quotes, so nothing can leak into the
    FTS5 syntax."""
    text = _LATEX_CMD.sub(" ", _CITE_CMD.sub(" ", text))
    words = list(
        dict.fromkeys(
            w
            for w in _WORD.findall(text.lower())
            if len(w) >= MIN_LIKE_TERM and not w.isdigit() and w not in _STOP
        )
    )
    if len(words) > max_terms:
        keep = sorted(range(len(words)), key=lambda i: (-len(words[i]), i))[:max_terms]
        words = [words[i] for i in sorted(keep)]
    return " OR ".join(f'"{w}"' for w in words)


def build_context_fts(db_path: Path) -> int:
    """(Re)build `cite_contexts_fts`, an external-content FTS5 table over
    `cite_contexts.anchor_raw` (every row, name-like ones too); returns rows indexed.
    Like `papers_fts` it does not follow later inserts: rerun after `index contexts`."""
    db = connect(db_path)
    try:
        db.commit()
        db.execute("DROP TABLE IF EXISTS cite_contexts_fts")
        db.execute(
            "CREATE VIRTUAL TABLE cite_contexts_fts USING fts5(anchor,"
            " content='cite_contexts', content_rowid='id',"
            " tokenize='porter unicode61')"
        )
        db.execute(
            "INSERT INTO cite_contexts_fts(rowid, anchor)"
            " SELECT id, anchor_raw FROM cite_contexts"
        )
        db.commit()
        return db.execute("SELECT COUNT(*) FROM cite_contexts_fts_docsize").fetchone()[
            0
        ]
    finally:
        db.close()


# --- read side -----------------------------------------------------------------------------


class SqliteContextIndex:
    """`ContextIndex` over the `cite_contexts` table (read-only, thread-safe)."""

    def __init__(self, db_path: Path) -> None:
        self.db = open_readonly(db_path, check_same_thread=False)
        self._lock = threading.Lock()

    def close(self) -> None:
        with self._lock:
            self.db.close()

    @staticmethod
    def has_rows(db_path: Path) -> bool:
        """True when the database has a `cite_contexts` table with rows."""
        try:
            db = open_readonly(db_path)
        except (FileNotFoundError, sqlite3.Error):
            return False
        try:
            return (
                db.execute("SELECT 1 FROM cite_contexts LIMIT 1").fetchone() is not None
            )
        except sqlite3.OperationalError:
            return False
        finally:
            db.close()

    def _rows(self, sql: str, args: tuple) -> list[sqlite3.Row]:
        with self._lock:
            return self.db.execute(sql, args).fetchall()

    def works_cited_for(
        self,
        name: str,
        *,
        before: date | None = None,
        exclude: frozenset[str] = frozenset(),
        exclude_keys: frozenset[str] = frozenset(),
    ) -> list[CitedFor]:
        """Works cited for `name` (its `name_key` and its hyphen/space spellings, a
        compact-equal stored name being an exact match, never a fallback; no
        last-token fallback for a
        multi-token or hyphenated name). Rows of a longer stored name reached
        through its last-token key ("vSwitch" -> "Open vSwitch"), and every row of a
        name longer than MAX_NAME_TOKENS, come back with `fallback=True`: they are
        never strong evidence of identity."""
        key, truncated = _query_key(name)
        if key is None:
            return []
        flt = _Filter(self, before, exclude, ExcludedKeys(exclude_keys))
        return self._count(key, flt, truncated, query_keys(name))

    def works_cited_like(
        self,
        text: str,
        *,
        before: date | None = None,
        exclude: frozenset[str] = frozenset(),
        exclude_keys: frozenset[str] = frozenset(),
        k: int = CITED_LIKE_K,
    ) -> list[CitedLike]:
        """Works cited in the CITED_LIKE_CONTEXTS contexts whose anchor best matches
        `text` (bm25 over `cite_contexts_fts`; linked works only, pages left out),
        filtered like `works_cited_for`. A work scores the sum of -bm25 over its best
        context of each citing paper, so one paper citing it ten times counts once.
        [] when the FTS table is missing or `text` has no content word."""
        q = like_query(text)
        if not q:
            return []
        try:
            rows = self._rows(
                """SELECT c.citing, c.citing_year, c.cited_paper, c.anchor_raw,
                          -bm25(cite_contexts_fts) AS score
                   FROM cite_contexts_fts JOIN cite_contexts c ON c.id = cite_contexts_fts.rowid
                   WHERE cite_contexts_fts MATCH ? AND c.cited_paper IS NOT NULL
                   ORDER BY bm25(cite_contexts_fts) LIMIT ?""",
                (q, CITED_LIKE_CONTEXTS),
            )
        except sqlite3.OperationalError as e:
            if "no such table" in str(e):
                return []
            raise
        flt = _Filter(self, before, exclude, ExcludedKeys(exclude_keys))
        flt.load_citing({r["citing"] for r in rows})
        best: dict[tuple[str, int], tuple[float, str]] = {}
        for r in rows:  # best-first, so the first context of a pair is its best
            if flt.citing_dropped(r["citing"], r["citing_year"]):
                continue
            node = f"p:{r['cited_paper']}"
            if flt.cited_dropped(node):
                continue
            best.setdefault((node, r["citing"]), (r["score"], r["anchor_raw"]))
        works: dict[str, list] = {}
        for (node, _citing), (score, anchor) in best.items():
            w = works.setdefault(node, [0, 0.0, -1e18, ""])
            w[0] += 1
            w[1] += score
            if score > w[2]:
                w[2], w[3] = score, anchor
        out = [CitedLike(n, w[0], w[1], w[3]) for n, w in works.items()]
        out.sort(key=lambda c: (-c.score, c.node))
        return out[:k]

    def _key_rows(self, key: str) -> list[sqlite3.Row]:
        """The most recently stored MAX_KEY_ROWS contexts of an anchor key."""
        return self._rows(
            """SELECT c.id, c.citing, c.citing_year, c.cited_paper, c.cited_openalex,
                      c.cited_raw, c.cited_url, c.is_page, c.name_like, c.anchor_norm
               FROM cite_context_keys k JOIN cite_contexts c ON c.id = k.ctx
               WHERE k.key = ? ORDER BY k.ctx DESC LIMIT ?""",
            (key, MAX_KEY_ROWS),
        )

    def _count(
        self, key: str, flt: _Filter, truncated: bool, keys: list[str] | None = None
    ) -> list[CitedFor]:
        """Count the rows of `keys` (default: `key` alone), each context once. A
        stored name that is compact-equal to the query (same letters and digits, any
        hyphens and spaces) is an exact-name row, hence strong; a longer stored name
        reached through its last token is a fallback."""
        rows: list[sqlite3.Row] = []
        seen_ids: set[int] = set()
        for k in keys or [key]:
            for r in self._key_rows(k):
                if r["id"] not in seen_ids:
                    seen_ids.add(r["id"])
                    rows.append(r)
        flt.load_citing({r["citing"] for r in rows})
        groups: dict[tuple, list] = {}
        for r in rows:
            if flt.citing_dropped(r["citing"], r["citing_year"]):
                continue
            node = _node(r["cited_paper"], r["cited_openalex"])
            if node is not None:
                if flt.cited_dropped(node):
                    continue
            elif flt.raw_dropped(r["cited_raw"]):
                continue
            # a stored name longer than the query (reached through its last token)
            fb = truncated or bool(
                r["name_like"] and compact(r["anchor_norm"]) != compact(key)
            )
            if node:
                gk: tuple = ("n", node, fb)
            elif r["is_page"]:
                gk = ("u", r["cited_url"] or r["cited_raw"], fb)
            else:
                gk = ("r", r["cited_raw"], fb)
            g = groups.setdefault(
                gk, [node, r["cited_raw"], r["cited_url"], bool(r["is_page"]), 0, fb]
            )
            g[4] += 1
        out = [CitedFor(*g) for g in groups.values()]
        out.sort(key=lambda c: (c.fallback, -c.count, c.node or "", c.raw_reference))
        return out

    def names_for(
        self,
        node: str,
        *,
        before: date | None = None,
        exclude: frozenset[str] = frozenset(),
        exclude_keys: frozenset[str] = frozenset(),
    ) -> list[str]:
        """Normalised names `node` is cited for (seen at least MIN_NAME_COUNT times),
        most used first; contexts are filtered like `works_cited_for`."""
        kind, _, ident = node.partition(":")
        if kind == "p" and ident.isdigit():
            col, val = "cited_paper", int(ident)
        elif kind == "x" and ident:
            col, val = "cited_openalex", ident
        else:
            return []
        flt = _Filter(self, before, exclude, ExcludedKeys(exclude_keys))
        if flt.cited_dropped(node):
            return []
        rows = self._rows(
            f"SELECT citing, citing_year, anchor_norm FROM cite_contexts"
            f" WHERE {col} = ? AND name_like = 1 ORDER BY id DESC LIMIT ?",
            (val, MAX_KEY_ROWS),
        )
        flt.load_citing({r["citing"] for r in rows})
        names = Counter(
            r["anchor_norm"]
            for r in rows
            if not flt.citing_dropped(r["citing"], r["citing_year"])
        )
        return [n for n, c in names.most_common() if c >= MIN_NAME_COUNT]


def _node(paper: int | None, openalex: str | None) -> str | None:
    if paper is not None:
        return f"p:{paper}"
    return f"x:{openalex}" if openalex else None


class _Filter:
    """Exclusion and date cutoff for one call (with small caches)."""

    def __init__(
        self,
        idx: SqliteContextIndex,
        before: date | None,
        exclude: frozenset[str],
        keys: ExcludedKeys,
    ) -> None:
        self.idx, self.before, self.exclude, self.keys = idx, before, exclude, keys
        self._meta: dict[int, sqlite3.Row] = {}
        self._citing: dict[int, bool] = {}
        self._cited: dict[str, bool] = {}
        self._raw: dict[str, bool] = {}

    def load_citing(self, ids: set[int]) -> None:
        """Fetch the citing papers' metadata, one query per 500 ids."""
        if not (self.keys or self.before is not None):
            return
        todo = sorted(ids - self._meta.keys())
        for i in range(0, len(todo), 500):
            chunk = todo[i : i + 500]
            marks = ",".join("?" * len(chunk))
            for row in self.idx._rows(
                f"SELECT * FROM papers WHERE id IN ({marks})", tuple(chunk)
            ):
                self._meta[row["id"]] = row

    def citing_dropped(self, pid: int, ctx_year: int | None) -> bool:
        if pid not in self._citing:
            self._citing[pid] = self._citing_dropped(pid, ctx_year)
        return self._citing[pid]

    def _citing_dropped(self, pid: int, ctx_year: int | None) -> bool:
        if f"p:{pid}" in self.exclude:
            return True
        row = self._meta.get(pid)
        if self.keys and row is not None:
            p = row_to_paper(row)
            if self.keys.matches(p.title, p.doi, p.arxiv_id, is_preprint(p)):
                return True
        if self.before is not None:
            pub = None
            if row is not None:  # the conference's first day when no date is known
                pub = row["pub_date"] or (
                    row["conf_date"] if "conf_date" in row.keys() else None  # noqa: SIM118 (a Row: `in` looks at values)
                )
            year = ctx_year if ctx_year is not None else (row["year"] if row else None)
            try:
                if pub:
                    return date.fromisoformat(pub) >= self.before
            except ValueError:
                pass
            return year is None or year >= self.before.year
        return False

    def cited_dropped(self, node: str) -> bool:
        if node in self._cited:
            return self._cited[node]
        dropped = node in self.exclude
        if not dropped and self.keys:
            kind, _, ident = node.partition(":")
            if kind == "p":
                rows = self.idx._rows(
                    "SELECT * FROM papers WHERE id = ?", (int(ident),)
                )
                if rows:
                    p = row_to_paper(rows[0])
                    dropped = self.keys.matches(
                        p.title, p.doi, p.arxiv_id, is_preprint(p)
                    )
            else:
                rows = self.idx._rows(
                    "SELECT title, doi FROM external_works WHERE openalex_id = ?",
                    (ident,),
                )
                if rows:
                    dropped = self.keys.matches(rows[0]["title"] or "", rows[0]["doi"])
        self._cited[node] = dropped
        return dropped

    def raw_dropped(self, raw: str) -> bool:
        """An unlinked reference that is an excluded work: the raw reference string
        contains an excluded title key, DOI or arXiv id."""
        if not self.keys:
            return False
        if raw not in self._raw:
            tk, low = title_key(raw), raw.lower()
            hit = any(
                (k in tk if len(k) >= MIN_TITLE_KEY else False)
                for k in self.keys.titles
            )
            hit = hit or any(
                k in low for k in self.keys.keys if k.startswith("10.") and "/" in k
            )
            hit = hit or any(
                a and a in low
                for a in (
                    k[6:].lower() for k in self.keys.keys if k.startswith("arxiv:")
                )
            )
            self._raw[raw] = hit
        return self._raw[raw]
