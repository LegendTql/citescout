"""Resolve `refs.cited_paper` to index papers and collect heavily cited external works.

Resolution order: OpenAlex id, then DOI (both set-based SQL), then normalised title for
GROBID references (Python pass). Work is done in rowid batches with one commit per batch,
so it can run next to crawlers writing the same WAL database.

Papers without a DOI (most USENIX papers) get no OpenAlex id from `enrich_openalex`, so
OpenAlex references to them would never resolve. They are linked by title instead:
`collect_external` links a fetched work to a matching index paper rather than storing it
as external, `link_external_to_index` does the same for stored external works, and
`link_openalex_by_source` pages through a venue's OpenAlex source.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from citescout.index.db import title_key
from citescout.index.enrich_openalex import (
    ASSUMED_KEY_LEN,
    BASE,
    BATCH,
    MAX_URL_BYTES,
    FetchPage,
    abstract_from_index,
    get_json,
)
from citescout.text import strip_author_prefix

FetchWork = Callable[[str], "dict | None"]
FetchWorks = Callable[[list[str]], tuple[list[dict], int | None]]

WORK_API = "https://api.openalex.org/works/"
WORK_SELECT = (
    "id,title,publication_year,publication_date,primary_location,doi,cited_by_count,"
    "referenced_works,abstract_inverted_index"
)
LINK_SELECT = (
    "id,title,publication_year,publication_date,doi,cited_by_count,referenced_works,"
    "abstract_inverted_index"
)
DEFAULT_LINK_VENUES = ["FAST", "OSDI", "NSDI", "USENIX ATC", "USENIX Security"]
# OpenAlex /sources?search= terms per venue_abbr; a source is used when its
# display_name contains the term (after title_key normalisation).
SOURCE_SEARCH: dict[str, list[str]] = {
    "FAST": ["File and Storage Technologies"],
    "OSDI": ["Operating Systems Design and Implementation"],
    "NSDI": ["Networked Systems Design and Implementation"],
    "USENIX ATC": ["USENIX Annual Technical Conference"],
    "USENIX Security": ["USENIX Security Symposium"],
}


@dataclass
class ExternalStats:
    added: int = 0  # new external_works rows
    linked: int = 0  # works that turned out to be index papers (linked, not added)
    missing: int = 0  # unknown to OpenAlex, recorded in external_misses
    stopped_for_budget: bool = False


@dataclass
class LinkStats:
    venues: int = 0
    works: int = 0  # OpenAlex works seen
    linked: int = 0
    refs: int = 0  # reference rows added for linked papers
    stopped_for_budget: bool = False
    unmatched_venues: list[str] = field(
        default_factory=list
    )  # no OpenAlex source found


@dataclass
class ResolveStats:
    by_openalex: int = 0
    by_doi: int = 0
    by_title: int = 0
    unresolved: int = 0


def _ranges(db: sqlite3.Connection, batch: int):
    hi = db.execute("SELECT max(rowid) FROM refs").fetchone()[0] or 0
    for lo in range(1, hi + 1, batch):
        yield lo, lo + batch - 1


def _resolve_by_column(
    db: sqlite3.Connection, batch: int, ref_col: str, paper_col: str
) -> int:
    sql = f"""UPDATE refs SET cited_paper = p.id FROM papers p
              WHERE refs.rowid BETWEEN ? AND ? AND refs.cited_paper IS NULL
                AND refs.{ref_col} IS NOT NULL AND p.{paper_col} = refs.{ref_col}
                AND p.id != refs.citing"""
    n = 0
    for lo, hi in _ranges(db, batch):
        n += db.execute(sql, (lo, hi)).rowcount
        db.commit()
    return n


def _pick_by_year(cands: list[tuple[int, int | None]], year: int | None) -> int | None:
    if len(cands) == 1:
        return cands[0][0]
    if year is None:
        return None
    near = sorted(
        (abs(y - year), pid) for pid, y in cands if y is not None and abs(y - year) <= 1
    )
    return near[0][1] if near else None


def _resolve_titles(db: sqlite3.Connection, batch: int) -> int:
    n = 0
    for lo, hi in _ranges(db, batch):
        rows = db.execute(
            """SELECT rowid, citing, cited_text FROM refs
               WHERE rowid BETWEEN ? AND ? AND cited_paper IS NULL
                 AND cited_openalex IS NULL AND src IN ('grobid', 's2')
                 AND cited_text IS NOT NULL""",
            (lo, hi),
        ).fetchall()
        cache: dict = {}  # title key or ("arxiv", id) -> [(id, year)]
        updates = []
        for rowid, citing, text in rows:
            try:
                info = json.loads(text)
            except ValueError:
                continue
            if not isinstance(info, dict):
                continue
            arxiv = info.get("arxiv")
            if isinstance(arxiv, str) and arxiv:
                if ("arxiv", arxiv) not in cache:
                    cache[("arxiv", arxiv)] = [
                        (r[0], r[1])
                        for r in db.execute(
                            "SELECT id, year FROM papers WHERE arxiv_id = ?", (arxiv,)
                        )
                    ]
                hit = [c for c in cache[("arxiv", arxiv)] if c[0] != citing]
                if len(hit) == 1:
                    updates.append((hit[0][0], rowid))
                    continue
            title = info.get("title")
            if not title:
                continue
            # the title as given first; without a glued author list only if that fails
            found: list[tuple[int, int | None]] = []
            for t in dict.fromkeys((title, strip_author_prefix(title))):
                key = title_key(t)
                if not key:
                    continue
                if key not in cache:
                    cache[key] = _papers_by_key(db, key)
                found = cache[key]
                if found:
                    break
            cands = [c for c in found if c[0] != citing]
            year = info.get("year")
            pid = _pick_by_year(cands, year if isinstance(year, int) else None)
            if pid is not None:
                updates.append((pid, rowid))
        if updates:
            db.executemany(
                "UPDATE refs SET cited_paper = ? WHERE rowid = ? AND cited_paper IS NULL",
                updates,
            )
        db.commit()
        n += len(updates)
    return n


def _papers_by_key(db: sqlite3.Connection, key: str) -> list[tuple[int, int | None]]:
    """(id, year) of papers with this title key, else of the one paper with this tail
    key (the reference may have lost a "System:" prefix)."""
    found = [
        (r[0], r[1])
        for r in db.execute("SELECT id, year FROM papers WHERE norm_title = ?", (key,))
    ]
    if found:
        return found
    tail = [
        (r[0], r[1])
        for r in db.execute("SELECT id, year FROM papers WHERE norm_tail = ?", (key,))
    ]
    return tail if len(tail) == 1 else []


def resolve_refs(db: sqlite3.Connection, batch: int = 50_000) -> ResolveStats:
    stats = ResolveStats()
    stats.by_openalex = _resolve_by_column(db, batch, "cited_openalex", "openalex_id")
    stats.by_doi = _resolve_by_column(db, batch, "cited_doi", "doi")
    stats.by_title = _resolve_titles(db, batch)
    stats.unresolved = db.execute(
        "SELECT count(*) FROM refs WHERE cited_paper IS NULL"
    ).fetchone()[0]
    return stats


def _short_id(url: str) -> str:
    return url.rsplit("/", 1)[-1]


def _near(year: int | None, other: int | None) -> bool:
    return year is None or other is None or abs(year - other) <= 1


def _match_paper(
    db: sqlite3.Connection, title: str | None, year: int | None
) -> int | None:
    """The unique index paper without an OpenAlex id whose title key matches (year +-1)."""
    key = title_key(title or "")
    if not key:
        return None
    cands = [
        pid
        for pid, y in db.execute(
            "SELECT id, year FROM papers WHERE norm_title = ? AND openalex_id IS NULL"
            " AND COALESCE(non_paper, 0) = 0",
            (key,),
        )
        if _near(y, year)
    ]
    return cands[0] if len(cands) == 1 else None


def _link(
    db: sqlite3.Connection,
    pid: int,
    wid: str,
    cited_by: int | None,
    pub_date: str | None,
    abstract: str | None,
    refs: list[str],
) -> tuple[bool, int]:
    """Give paper `pid` the OpenAlex id `wid` (no commit). Returns (linked, refs added).

    Fills cited_by/pub_date/abstract only where NULL, adds the work's references,
    resolves refs citing `wid`, and drops `wid` from external_works.
    """
    if (
        not wid
        or db.execute(
            "SELECT 1 FROM papers WHERE openalex_id = ? LIMIT 1", (wid,)
        ).fetchone()
    ):
        return False, 0  # another paper already owns this work
    cur = db.execute(
        """UPDATE papers SET openalex_id = ?,
               cited_by = COALESCE(cited_by, ?),
               pub_date = COALESCE(pub_date, ?),
               abstract = COALESCE(abstract, ?),
               abstract_src = CASE WHEN abstract IS NULL AND ? IS NOT NULL
                                   THEN 'openalex' ELSE abstract_src END,
               refs_status = CASE WHEN ? = 0 THEN refs_status
                                  WHEN refs_status IS NULL THEN 'openalex'
                                  WHEN instr(refs_status, 'openalex') > 0 THEN refs_status
                                  ELSE refs_status || ',openalex' END
           WHERE id = ? AND openalex_id IS NULL""",
        (wid, cited_by, pub_date, abstract, abstract, len(refs), pid),
    )
    if cur.rowcount == 0:
        return False, 0
    added = 0
    for r in dict.fromkeys(refs):
        added += db.execute(
            """INSERT INTO refs (citing, cited_openalex, src) SELECT ?, ?, 'openalex'
               WHERE NOT EXISTS (SELECT 1 FROM refs WHERE citing = ? AND cited_openalex = ?
                                 AND src = 'openalex')""",
            (pid, r, pid, r),
        ).rowcount
    db.execute(
        "UPDATE refs SET cited_paper = ? WHERE cited_openalex = ? AND cited_paper IS NULL"
        " AND citing != ?",
        (pid, wid, pid),
    )
    db.execute("DELETE FROM external_works WHERE openalex_id = ?", (wid,))
    return True, added


def _link_work(db: sqlite3.Connection, pid: int, w: dict) -> tuple[bool, int]:
    return _link(
        db,
        pid,
        _short_id(w.get("id") or ""),
        w.get("cited_by_count"),
        w.get("publication_date"),
        abstract_from_index(w.get("abstract_inverted_index")),
        [_short_id(r) for r in w.get("referenced_works") or [] if r],
    )


def make_fetch_work(
    api_key: str | None = None,
    timeout: float = 30.0,
    sleep: Callable[[float], None] = time.sleep,
) -> FetchWork:
    """OpenAlex single-work lookup (no credits); None for a 404.

    The key comes from OPENALEX_API_KEY. 429 (Retry-After, capped at 120 s), 5xx and
    network errors are retried up to 6 times; errors never contain the key.
    """
    key = api_key or os.environ.get("OPENALEX_API_KEY")
    if not key:
        raise RuntimeError("OPENALEX_API_KEY is not set")

    def fetch(work_id: str) -> dict | None:
        qs = urllib.parse.urlencode({"select": WORK_SELECT, "api_key": key})
        url = f"{WORK_API}{urllib.parse.quote(work_id)}?{qs}"
        body, _ = get_json(url, sleep=sleep, timeout=timeout)
        return body

    return fetch


def make_fetch_works(
    api_key: str, sleep: Callable[[float], None] = time.sleep, timeout: float = 60.0
) -> FetchWorks:
    """OpenAlex batch lookup: `filter=openalex_id:W1|W2|...` (1 credit per request).

    Ids are split into requests of <= 100 ids whose encoded URL stays <= 7,500 bytes.
    Returns (works found, lowest credits remaining); ids OpenAlex lacks are simply
    absent. Retry/backoff and key-free errors come from `get_json`.
    """
    if not api_key:
        raise RuntimeError("OPENALEX_API_KEY is not set")

    def url_for(ids: list[str], key: str) -> str:
        qs = urllib.parse.urlencode(
            {
                "filter": "openalex_id:" + "|".join(ids),
                "per-page": BATCH,
                "select": WORK_SELECT,
                "api_key": key,
            }
        )
        return f"{BASE}works?{qs}"

    overhead = len(url_for([], "x" * ASSUMED_KEY_LEN))

    def split(ids: list[str]) -> list[list[str]]:
        groups: list[list[str]] = []
        cur: list[str] = []
        size = overhead
        for i in ids:
            add = len(urllib.parse.quote(i, safe="")) + (3 if cur else 0)
            if cur and (len(cur) >= BATCH or size + add > MAX_URL_BYTES):
                groups.append(cur)
                cur, size = [], overhead
                add = len(urllib.parse.quote(i, safe=""))
            cur.append(i)
            size += add
        if cur:
            groups.append(cur)
        return groups

    def fetch(ids: list[str]) -> tuple[list[dict], int | None]:
        works: list[dict] = []
        credits: int | None = None
        for group in split(ids):
            body, remaining = get_json(
                url_for(group, api_key), sleep=sleep, timeout=timeout
            )
            if body is None:
                raise RuntimeError("OpenAlex HTTP 404")
            works.extend(body.get("results") or [])
            if remaining is not None:
                credits = remaining if credits is None else min(credits, remaining)
        return works, credits

    return fetch


def _record_miss(db: sqlite3.Connection, wid: str) -> None:
    db.execute(
        "INSERT OR REPLACE INTO external_misses (openalex_id, status, tried_at)"
        " VALUES (?, 'notfound', ?)",
        (wid, datetime.now(UTC).isoformat(timespec="seconds")),
    )


def _store_work(
    db: sqlite3.Connection, wid: str, w: dict, stats: ExternalStats
) -> None:
    """Link `w` to a matching index paper or insert it into external_works (no commit)."""
    pid = _match_paper(db, w.get("title"), w.get("publication_year"))
    if pid is not None and _link_work(db, pid, {**w, "id": wid})[0]:
        stats.linked += 1
        return
    loc = w.get("primary_location") or {}
    venue = (loc.get("source") or {}).get("display_name")
    doi = (w.get("doi") or "").lower().removeprefix("https://doi.org/") or None
    db.execute(
        "INSERT OR IGNORE INTO external_works"
        " (openalex_id, title, year, venue, doi, cited_by, abstract) VALUES (?,?,?,?,?,?,?)",
        (
            wid,
            w.get("title"),
            w.get("publication_year"),
            venue,
            doi,
            w.get("cited_by_count"),
            abstract_from_index(w.get("abstract_inverted_index")),
        ),
    )
    stats.added += 1


def collect_external(
    db: sqlite3.Connection,
    fetch: FetchWork | None = None,
    min_citations: int = 3,
    limit: int = 0,
    fetch_batch: FetchWorks | None = None,
    stop_below: int = 300,
) -> ExternalStats:
    """Fetch and store unresolved OpenAlex ids cited by >= min_citations distinct papers.

    A fetched work whose title matches a unique index paper without an OpenAlex id
    (year within +-1 when both are known) is linked to that paper instead of being
    stored. Ids OpenAlex does not know go to `external_misses` and are skipped by
    later runs. With `fetch_batch`, ids are fetched 100 at a time (ids missing from a
    response are misses), committing per batch and stopping when the credits
    remaining drop below `stop_below`; otherwise `fetch` looks up one id at a time.
    """
    if fetch is None and fetch_batch is None:
        raise ValueError("collect_external needs fetch or fetch_batch")
    sql = """SELECT cited_openalex FROM refs
             WHERE cited_paper IS NULL AND cited_openalex IS NOT NULL
               AND cited_openalex NOT IN (SELECT openalex_id FROM external_works)
               AND cited_openalex NOT IN (SELECT openalex_id FROM external_misses)
             GROUP BY cited_openalex HAVING count(DISTINCT citing) >= ?
             ORDER BY count(DISTINCT citing) DESC, cited_openalex"""
    params: list[int] = [min_citations]
    if limit > 0:
        sql += " LIMIT ?"
        params.append(limit)
    ids = [r[0] for r in db.execute(sql, params)]
    stats = ExternalStats()
    if fetch_batch is not None:
        for i in range(0, len(ids), BATCH):
            chunk = ids[i : i + BATCH]
            works, credits = fetch_batch(chunk)
            by_id = {_short_id(w.get("id") or ""): w for w in works}
            for wid in chunk:
                w = by_id.get(wid)
                if not w:
                    _record_miss(db, wid)
                    stats.missing += 1
                else:
                    _store_work(db, wid, w, stats)
            db.commit()
            if credits is not None and credits < stop_below:
                stats.stopped_for_budget = True
                break
        return stats
    assert fetch is not None
    for wid in ids:
        w = fetch(wid)
        if not w:
            _record_miss(db, wid)
            stats.missing += 1
        else:
            _store_work(db, wid, w, stats)
        db.commit()
    return stats


def link_external_to_index(db: sqlite3.Connection, batch: int = 1000) -> int:
    """Link stored external works that are really index papers (title match); returns count.

    The external row is deleted and references to it resolve to the paper.
    """
    rows = db.execute("SELECT openalex_id, title, year FROM external_works").fetchall()
    n = 0
    for i, (wid, title, year) in enumerate(rows, start=1):
        pid = _match_paper(db, title, year)
        if pid is not None:
            cited_by, abstract = db.execute(
                "SELECT cited_by, abstract FROM external_works WHERE openalex_id = ?",
                (wid,),
            ).fetchone() or (None, None)
            n += _link(db, pid, wid, cited_by, None, abstract, [])[0]
        if i % batch == 0:
            db.commit()
    db.commit()
    return n


def _find_sources(fetch_page: FetchPage, venue: str) -> tuple[list[str], int | None]:
    """OpenAlex source ids whose display_name contains one of the venue's search terms."""
    ids: list[str] = []
    credits: int | None = None
    for term in SOURCE_SEARCH.get(venue, [venue]):
        body, remaining = fetch_page(
            "sources", {"search": term, "select": "id,display_name", "per-page": "50"}
        )
        if remaining is not None:
            credits = remaining if credits is None else min(credits, remaining)
        want = title_key(term)
        for src in body.get("results") or []:
            if want and want in title_key(src.get("display_name") or ""):
                ids.append(_short_id(src.get("id") or ""))
    return [i for i in dict.fromkeys(ids) if i], credits


def link_openalex_by_source(
    db: sqlite3.Connection,
    fetch_page: FetchPage,
    venues: list[str] | None = None,
    source_ids: dict[str, list[str]] | None = None,
    stop_below: int = 300,
) -> LinkStats:
    """Link papers of `venues` (venue_abbr) to OpenAlex works of the venue's source(s).

    Source ids come from `source_ids[venue]` when given, else from /sources?search=.
    Works are paged with a cursor (200 per page); each is title-matched (year +-1) to
    the venue's papers without an OpenAlex id and linked with its references. Commits
    after every page; stops when fewer than `stop_below` credits remain.
    """
    stats = LinkStats()

    def low(remaining: int | None) -> bool:
        if remaining is not None and remaining < stop_below:
            stats.stopped_for_budget = True
        return stats.stopped_for_budget

    for venue in venues or DEFAULT_LINK_VENUES:
        ids = (source_ids or {}).get(venue)
        if not ids:
            ids, remaining = _find_sources(fetch_page, venue)
            if not ids:
                stats.unmatched_venues.append(venue)
            if low(remaining):
                break
            if not ids:
                continue
        stats.venues += 1
        cands: dict[str, list[tuple[int, int | None]]] = {}
        for pid, year, key in db.execute(
            "SELECT id, year, norm_title FROM papers WHERE venue_abbr = ?"
            " AND openalex_id IS NULL AND COALESCE(non_paper, 0) = 0",
            (venue,),
        ):
            cands.setdefault(key, []).append((pid, year))
        params = {
            "filter": "primary_location.source.id:" + "|".join(ids),
            "per-page": "200",
            "select": LINK_SELECT,
        }
        cursor: str | None = "*"
        while cursor:
            body, remaining = fetch_page("works", {**params, "cursor": cursor})
            results = body.get("results") or []
            for w in results:
                stats.works += 1
                key = title_key(w.get("title") or "")
                year = w.get("publication_year")
                match = [c for c in cands.get(key, []) if _near(c[1], year)]
                if len(match) != 1:
                    continue
                ok, added = _link_work(db, match[0][0], w)
                if ok:
                    stats.linked += 1
                    stats.refs += added
                    cands[key].remove(match[0])
            db.commit()
            if low(remaining):
                return stats
            cursor = (body.get("meta") or {}).get("next_cursor") if results else None
    return stats
