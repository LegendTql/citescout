"""Shared title matcher: proposed references against the local index.

Used by the evaluation's existence audit and by verified LLM suggestions, so both
apply the same rules: exact key (article variants), prefix/suffix and pre-colon
head of at least MIN_PREFIX characters, ratio >= SIMILARITY; exact keys need no
year check, fuzzy ones must be within YEAR_TOL years; short titles need year and
author corroboration.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from collections.abc import Iterable, Sequence
from datetime import date
from difflib import SequenceMatcher
from typing import Literal, NamedTuple

from citescout.index.db import searchable_sql, title_key
from citescout.models import Paper

SIMILARITY = 0.9
MIN_PREFIX = 20  # key length for prefix/suffix and subtitle-dropped matches
SHORT_KEY = 15
YEAR_TOL = 2
ARTICLES = ("the", "a", "an")

# Index range scans on papers_norm_title; "{" sorts after "z" and the digits.
PREFIX_SQL = (
    "SELECT id, title, year, pub_date, doi, authors FROM papers"
    " WHERE norm_title >= ? AND norm_title < ?"
    " ORDER BY length(norm_title) LIMIT 5"
)
_COLS = "id, title, year, pub_date, doi, authors"

TITLES_PREFIX_SQL = (
    "SELECT title, year, first_author_surname FROM titles"
    " WHERE title_key >= ? AND title_key < ?"
    " ORDER BY length(title_key) LIMIT 5"
)


class ExternalIndex(NamedTuple):
    titles: dict[str, str]  # title_key -> openalex_id
    dois: dict[str, str]  # lowercase doi -> openalex_id


def external_index(db: sqlite3.Connection) -> ExternalIndex:
    """Title-key and DOI lookups for external works (built once per run)."""
    titles: dict[str, str] = {}
    dois: dict[str, str] = {}
    for r in db.execute("SELECT openalex_id, title, doi FROM external_works"):
        if r["title"]:
            titles.setdefault(title_key(r["title"]), r["openalex_id"])
            if r["doi"]:
                dois.setdefault(r["doi"].strip().lower(), r["openalex_id"])
    return ExternalIndex(titles, dois)


class IndexCand(NamedTuple):
    """An index paper ("p:<id>") or external work ("x:<openalex id>")."""

    node: str | None
    title: str
    year: int | None
    authors: list[str]
    doi: str | None
    when: date | None = None  # publication date (index papers), else None
    index_id: int | None = None
    where: str = "index"  # "index" | "external" (| "titles" | "lookup" upstream)


def to_date(pub_date: str | None, year: int | None) -> date | None:
    if pub_date:
        try:
            return date.fromisoformat(pub_date[:10])
        except ValueError:
            pass
    return date(year, 1, 1) if year else None


def _key(title: str) -> str:
    """Title key without one leading article."""
    words = title.split()
    if len(words) > 1 and words[0].lower() in ARTICLES:
        title = " ".join(words[1:])
    return title_key(title)


def _variants(key: str) -> list[str]:
    """Stored-key spellings of an article-free key (with and without an article)."""
    return [key, *(a + key for a in ARTICLES)]


def title_variants(title: str) -> tuple[str, list[str]]:
    """(article-free key, exact keys to try: article variants, the title before a
    colon, and every prefix of at least MIN_PREFIX characters)."""
    key = _key(title)
    head = _key(title.split(":")[0])
    keys = _variants(key)
    if ":" in title and len(head) >= MIN_PREFIX:
        keys += _variants(head)
    # stored titles that are a prefix of the proposal (the proposal added a subtitle)
    for n in range(MIN_PREFIX, min(len(key), 150)):
        keys += _variants(key[:n])
    return key, list(dict.fromkeys(keys))


def match_titles(a: str, b: str) -> Literal["exact", "fuzzy"] | None:
    """ "exact" for equal keys, "fuzzy" for the lenient rules, else None.
    Takes titles (a leading article is ignored)."""
    ka, kb = _key(a), _key(b)
    if not ka or not kb:
        return None
    if ka == kb:
        return "exact"
    if SequenceMatcher(None, ka, kb).ratio() >= SIMILARITY:
        return "fuzzy"
    short, long_ = sorted((ka, kb), key=len)
    if len(short) >= MIN_PREFIX and (long_.startswith(short) or long_.endswith(short)):
        return "fuzzy"
    ha, hb = _key(a.split(":")[0]), _key(b.split(":")[0])
    if ha == hb and len(ha) >= MIN_PREFIX:
        return "fuzzy"
    return None


ARXIV_DOI = "10.48550/arxiv."  # DOI prefix arXiv assigns (lowercase)


def arxiv_norm(aid: str) -> str:
    """Lowercase arXiv id without a trailing version suffix."""
    return re.sub(r"v\d+$", "", aid.strip().lower())


def is_preprint(p: Paper) -> bool:
    """An arXiv preprint: the preprint tier, venue arXiv, or a web record with an id."""
    return (
        p.venue_kind == "preprint"
        or (p.venue or "").lower() == "arxiv"
        or (p.source == "web" and bool(p.arxiv_id))
    )


class ExcludedKeys:
    """Keys of the paper under evaluation: lowercase DOIs, `arxiv:<id>` and title keys.

    A work is that paper when its DOI or title key is a key, its arXiv id (or the
    `10.48550/arxiv.<id>` DOI) is an `arxiv:` key, or, for preprints only, its title
    matches a title key leniently (`match_titles`: an arXiv twin with a variant
    title). A CCF/workshop paper with a similar title may be a real reference.
    """

    def __init__(self, keys: Iterable[str]) -> None:
        self.keys = frozenset(keys)
        self.arxiv = frozenset(
            arxiv_norm(k[6:]) for k in self.keys if k.startswith("arxiv:")
        )
        self.titles = tuple(
            k for k in self.keys if k and not k.startswith(("10.", "arxiv:"))
        )

    def __bool__(self) -> bool:
        return bool(self.keys)

    def matches(
        self,
        title: str,
        doi: str | None,
        arxiv_id: str | None = None,
        preprint: bool = False,
    ) -> bool:
        doi = (doi or "").strip().lower()
        if doi in self.keys or title_key(title) in self.keys:
            return True
        ids = {arxiv_norm(arxiv_id)} if arxiv_id else set()
        if doi.startswith(ARXIV_DOI):
            ids.add(arxiv_norm(doi[len(ARXIV_DOI) :]))
        if ids & self.arxiv:
            return True
        return preprint and any(match_titles(title, k) for k in self.titles)

    def paper(self, p: Paper) -> bool:
        return self.matches(p.title, p.doi, p.arxiv_id, is_preprint(p))


def year_ok(x: int | None, y: int | None) -> bool:
    return x is None or y is None or abs(x - y) <= YEAR_TOL


def is_short(title: str) -> bool:
    return len(title_key(title)) < SHORT_KEY or len(title.split()) < 3


def surnames(names: list[str]) -> set[str]:
    out = set()
    for n in names:
        n = n.strip()
        if not n:
            continue
        out.add((n.split(",")[0] if "," in n else n.split()[-1]).lower())
    return out


def lower_doi(doi: str | None) -> str | None:
    return doi.strip().lower() if doi else None


def index_candidates(
    db: sqlite3.Connection,
    title: str,
    *,
    ext: ExternalIndex | None = None,
    searchable: Sequence[str] | None = None,
) -> list[IndexCand]:
    """Index papers and external works whose title may match `title`.

    `searchable` (the effective extra tiers; None: every row) keeps only the index
    papers search can return (`searchable_sql`), non-preprint rows first.
    """
    if ext is None:
        ext = external_index(db)
    key, keys = title_variants(title)
    marks = ",".join("?" * len(keys))
    scope, sargs = "", []
    if searchable is not None:
        track, sargs = searchable_sql(extra_tiers=searchable)
        scope = f" AND {track} AND COALESCE(non_paper, 0) = 0"
    rows = list(
        db.execute(
            f"SELECT {_COLS} FROM papers WHERE norm_title IN ({marks}){scope}"
            " ORDER BY length(norm_title) LIMIT 10",
            [*keys, *sargs],
        )
    )
    if len(key) >= MIN_PREFIX:  # indexed prefix scans (keys are [a-z0-9] only)
        prefix_sql = (
            f"SELECT {_COLS} FROM papers WHERE norm_title >= ? AND norm_title < ?"
            f"{scope} ORDER BY length(norm_title) LIMIT 5"
        )
        for k in dict.fromkeys(_variants(key)):
            rows += db.execute(prefix_sql, [k, k + "{", *sargs])
    if searchable and "preprint" in searchable and rows:
        # a CCF/workshop row the proposal matches wins over a preprint variant
        ids = json.dumps(sorted({r["id"] for r in rows}))
        pre = {
            r[0]
            for r in db.execute(
                "SELECT id FROM papers WHERE id IN (SELECT value FROM json_each(?))"
                " AND tier = 'preprint'",
                (ids,),
            )
        }
        rows.sort(key=lambda r: r["id"] in pre)
    out = [
        IndexCand(
            f"p:{r['id']}",
            r["title"],
            r["year"],
            json.loads(r["authors"] or "[]"),
            lower_doi(r["doi"]),
            to_date(r["pub_date"], r["year"]),
            r["id"],
            "index",
        )
        for r in rows
    ]
    for k in keys:
        oid = ext.titles.get(k)
        if oid:
            r = db.execute(
                "SELECT title, year, doi FROM external_works WHERE openalex_id = ?",
                (oid,),
            ).fetchone()
            if r:
                out.append(
                    IndexCand(
                        f"x:{oid}",
                        r["title"],
                        r["year"],
                        [],
                        lower_doi(r["doi"]),
                        where="external",
                    )
                )
    return out


def titles_candidates(titles: sqlite3.Connection, title: str) -> list[IndexCand]:
    """Title-table records (`citescout.evaluation.titles`) whose title may match."""
    key, keys = title_variants(title)
    marks = ",".join("?" * len(keys))
    rows = list(
        titles.execute(
            "SELECT title, year, first_author_surname FROM titles"
            f" WHERE title_key IN ({marks}) ORDER BY length(title_key) LIMIT 10",
            keys,
        )
    )
    if len(key) >= MIN_PREFIX:
        for k in dict.fromkeys(_variants(key)):
            rows += titles.execute(TITLES_PREFIX_SQL, (k, k + "{"))
    return [
        IndexCand(None, r[0], r[1], [r[2]] if r[2] else [], None, where="titles")
        for r in rows
    ]


class TitleTable:
    """The local DBLP+arXiv title table behind a lock (one connection, many threads)."""

    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db
        self._lock = threading.Lock()

    def candidates(self, title: str) -> list[IndexCand]:
        with self._lock:
            return titles_candidates(self.db, title)

    def close(self) -> None:
        with self._lock:
            self.db.close()


class Judge:
    """Applies the year and short-title rules to candidates for one proposal."""

    def __init__(
        self,
        title: str,
        year: int | None,
        authors: list[str],
        *,
        only_exact: bool = False,
    ) -> None:
        self.title, self.year, self.only_exact = title, year, only_exact
        self.short = is_short(title)
        self.mine = surnames(authors)
        self.inconclusive = False  # a short-title match lacked corroboration

    def __call__(self, cands):
        for c in cands:
            kind = match_titles(self.title, c.title)
            if kind is None or (self.only_exact and kind != "exact"):
                continue
            if self.short:
                theirs = surnames(c.authors)
                if (
                    self.year is not None
                    and c.year is not None
                    and abs(self.year - c.year) <= YEAR_TOL
                    and (not self.mine or not theirs or self.mine & theirs)
                ):
                    return c
                self.inconclusive = True
            elif kind == "exact" or year_ok(self.year, c.year):
                return c
        return None


def best_index_match(
    db: sqlite3.Connection,
    title: str,
    year: int | None,
    authors: list[str],
    *,
    ext: ExternalIndex | None = None,
    searchable: Sequence[str] | None = None,
) -> IndexCand | None | Literal["unverified"]:
    """The index record confirming a proposed reference, None when nothing matches,
    "unverified" when only an uncorroborated short-title match exists.

    `searchable`: match only among the rows search can return under these extra
    tiers (verified suggestions); None matches every row (existence checks).
    """
    if not title_key(title):
        return None
    cands = index_candidates(db, title, ext=ext, searchable=searchable)
    # an exact-key record wins over fuzzy neighbours that happen to scan first
    found = Judge(title, year, authors, only_exact=True)(cands)
    if found is not None:
        return found
    judge = Judge(title, year, authors)
    found = judge(cands)
    if found is not None:
        return found
    return "unverified" if judge.inconclusive else None
