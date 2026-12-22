"""Load the downloaded arXiv CS metadata as the 'preprint' tier, skipping known papers."""

from __future__ import annotations

import ast
import calendar
import gzip
import json
import re
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from citescout.index.db import title_key, title_tail_key

_INSERT = """INSERT INTO papers (dblp_key, title, norm_title, norm_tail, authors, year,
    pub_date, doi, arxiv_id, abstract, abstract_src, type, kind, venue_abbr, tier,
    main_track, non_paper)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'arxiv', 'preprint', 'preprint', 'arXiv',
    'preprint', 0, 0)"""
# A row that can own an arXiv record: not a preprint, and searchable in some tier
# (main track, or a ccf/workshop tier) and not editorial. Co-located rows
# (main_track 0, tier NULL) and non-papers are never searchable, so they own nothing.
OWNER_SQL = (
    "COALESCE(tier, '') != 'preprint' AND (main_track = 1 OR tier IS NOT NULL)"
    " AND COALESCE(non_paper, 0) = 0"
)
YEAR_TOL = 2  # title-only twins: |arXiv year - row year| at most this (unknown: ok)


_ID_NEW = re.compile(r"^(\d{2})(\d{2})\.\d")
_ID_OLD = re.compile(r"^[A-Za-z.-]+/(\d{2})(\d{2})\d")


def first_version_date(arxiv_id: str, created: str | None) -> str | None:
    """Upper bound on the v1 date: min(created, last day of the id's YYMM month).

    The harvested `created` is often a later version's date. An id without a
    parsable YYMM keeps `created` unchanged.
    """
    m = _ID_NEW.match(arxiv_id or "") or _ID_OLD.match(arxiv_id or "")
    if not m or not 1 <= int(m.group(2)) <= 12:
        return created or None
    yy, mm = int(m.group(1)), int(m.group(2))
    y = (1900 if yy > 90 else 2000) + yy
    cap = f"{y:04d}-{mm:02d}-{calendar.monthrange(y, mm)[1]:02d}"
    c = (created or "").strip()
    return min(c, cap) if len(c) == 10 and c[:4].isdigit() else cap


def _year(date: str | None) -> int | None:
    return int(date[:4]) if date and date[:4].isdigit() else None


def fix_preprint_dates(db: sqlite3.Connection, batch: int = 5000) -> int:
    """Recompute pub_date/year of existing preprint rows via `first_version_date`.

    The stored pub_date stands in for `created`. Idempotent; returns rows changed.
    """
    todo: list[tuple] = []
    for rid, a, pd, yr in db.execute(
        "SELECT id, arxiv_id, pub_date, year FROM papers WHERE tier = 'preprint'"
    ).fetchall():
        d = first_version_date(a or "", pd)
        if d != pd or _year(d) != yr:
            todo.append((d, _year(d), rid))
    for i in range(0, len(todo), batch):
        db.executemany(
            "UPDATE papers SET pub_date = ?, year = ? WHERE id = ?", todo[i : i + batch]
        )
        db.commit()
    return len(todo)


def year_close(a: int | None, b: int | None) -> bool:
    return a is None or b is None or abs(a - b) <= YEAR_TOL


@dataclass
class ImportStats:
    read: int = 0
    inserted: int = 0
    dup_arxiv: int = 0
    dup_doi: int = 0
    dup_title: int = 0
    skipped_bad: int = 0
    already: int = 0  # arxiv:<id> rows from an earlier run (not duplicates)
    reconciled: int = 0  # preprint rows merged into their twins (reconcile_preprints)


def _records(parts_dir: Path) -> Iterator[dict]:
    for part in sorted(Path(parts_dir).glob("part_*.jsonl.gz")):
        with gzip.open(part, "rt", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                except ValueError:
                    continue  # truncated last line of a part being written
                yield r if isinstance(r, dict) else {}


def _authors(raw) -> list[str]:
    if isinstance(raw, str):
        try:
            raw = ast.literal_eval(raw)
        except (ValueError, SyntaxError):
            raw = [raw]
    if not isinstance(raw, (list, tuple)):
        return []
    return [str(a).strip() for a in raw if str(a).strip()]


def _doi(raw, arxiv_id: str) -> str:
    d = str(raw).strip().lower() if raw else ""
    if d in ("", "none", "null"):
        return f"10.48550/arxiv.{arxiv_id}".lower()
    return d


def import_arxiv(
    db: sqlite3.Connection, parts_dir: Path, *, limit: int = 0, batch: int = 5000
) -> ImportStats:
    """Insert arXiv records not already in the index; one commit per batch.

    A record is a duplicate of an owner row (`OWNER_SQL`) or of a preprint row with
    the same arXiv id or DOI, or the same title key with years at most `YEAR_TOL`
    apart; the owner gets its arXiv id. Never-searchable rows (co-located, non-paper)
    own nothing: their papers stay searchable as preprints.
    """
    st = ImportStats()
    fix_preprint_dates(db)
    have_key: set[str] = set()
    arx: set[str] = set()
    doi: dict[str, int | None] = {}
    # title key -> [(owner id or None for a preprint row, year)], owners first
    title: dict[str, list[tuple[int | None, int | None]]] = {}
    for k in db.execute("SELECT dblp_key FROM papers WHERE dblp_key LIKE 'arxiv:%'"):
        have_key.add(k[0])
    for rid, a, d, nt, yr, owns in db.execute(
        f"SELECT id, arxiv_id, doi, norm_title, year, ({OWNER_SQL}) FROM papers"
        " WHERE tier = 'preprint' OR " + OWNER_SQL
    ):
        own = rid if owns else None
        if a and own is not None:
            arx.add(a)
        # Non-preprint owners always win; preprint keys only fill gaps.
        if d:
            if own is None:
                doi.setdefault(d.lower(), None)
            else:
                doi[d.lower()] = own
        if nt:
            entries = title.setdefault(nt, [])
            if own is None:
                entries.append((None, yr))
            else:
                entries.insert(0, (own, yr))
    rows: list[tuple] = []
    tags: list[tuple] = []

    def flush() -> None:
        db.executemany(_INSERT, rows)
        db.executemany(
            "UPDATE papers SET arxiv_id = ? WHERE id = ? AND arxiv_id IS NULL", tags
        )
        db.commit()
        rows.clear()
        tags.clear()

    for r in _records(parts_dir):
        if limit and st.read >= limit:
            break
        st.read += 1
        aid = str(r.get("arxiv") or "").strip()
        ttl = " ".join(str(r.get("title") or "").split())
        abstract = " ".join(str(r.get("abstract") or "").split())
        if not (aid and ttl and abstract):
            st.skipped_bad += 1
            continue
        if f"arxiv:{aid}" in have_key:
            st.already += 1
            continue
        if aid in arx:
            st.dup_arxiv += 1
            continue
        d = _doi(r.get("doi"), aid)
        key = title_key(ttl)
        if d in doi:
            st.dup_doi += 1
            if doi[d] is not None:
                tags.append((aid, doi[d]))
            continue
        created = first_version_date(aid, str(r.get("created") or ""))
        year = _year(created)
        twin = next((e for e in title.get(key, ()) if year_close(year, e[1])), None)
        if twin is not None:
            st.dup_title += 1
            if twin[0] is not None:
                tags.append((aid, twin[0]))
            continue
        rows.append(
            (
                f"arxiv:{aid}",
                ttl,
                key,
                title_tail_key(ttl),
                json.dumps(_authors(r.get("authors")), ensure_ascii=False),
                year,
                created or None,
                d,
                aid,
                abstract,
            )
        )
        have_key.add(f"arxiv:{aid}")
        doi[d] = None
        title.setdefault(key, []).append((None, year))
        st.inserted += 1
        if len(rows) + len(tags) >= batch:
            flush()
    flush()
    st.reconciled = reconcile_preprints(db)
    return st


def reconcile_preprints(db: sqlite3.Connection) -> int:
    """Merge preprint rows into the published row of the same paper; returns how many.

    A preprint's twin is an owner row (`OWNER_SQL`) with the same arXiv id, else the
    same DOI, else the same title key with years at most `YEAR_TOL` apart. The owner
    gets the arXiv id if it has none, references to the preprint (`refs.cited_paper`)
    move to the owner, and the preprint row (with its own refs and graph score) is
    deleted. Run after every `index build` / `import-arxiv`: a later DBLP build adds
    the published version of papers imported earlier as preprints.
    """
    arx: dict[str, int] = {}
    doi: dict[str, int] = {}
    title: dict[str, list[tuple[int, int | None]]] = {}
    for rid, a, d, nt, yr in db.execute(
        f"SELECT id, arxiv_id, doi, norm_title, year FROM papers WHERE {OWNER_SQL}"
    ):
        if a:
            arx.setdefault(a.strip().lower(), rid)
        if d:
            doi.setdefault(d.strip().lower(), rid)
        if nt:
            title.setdefault(nt, []).append((rid, yr))
    if not (arx or doi or title):
        return 0
    merges: list[tuple[int, int, str | None]] = []  # (preprint id, owner id, arxiv id)
    for rid, a, d, nt, yr in db.execute(
        "SELECT id, arxiv_id, doi, norm_title, year FROM papers WHERE tier = 'preprint'"
    ):
        owner = arx.get((a or "").strip().lower()) or doi.get((d or "").strip().lower())
        if owner is None and nt:
            owner = next((o for o, y in title.get(nt, ()) if year_close(yr, y)), None)
        if owner is not None:
            merges.append((rid, owner, a))
    if not merges:
        return 0
    db.executemany(
        "UPDATE papers SET arxiv_id = ? WHERE id = ? AND arxiv_id IS NULL",
        [(a, o) for _, o, a in merges if a],
    )
    db.executemany(
        "UPDATE refs SET cited_paper = ? WHERE cited_paper = ?",
        [(o, p) for p, o, _ in merges],
    )
    db.executemany("DELETE FROM refs WHERE citing = ?", [(p,) for p, _, _ in merges])
    db.executemany(
        "DELETE FROM node_scores WHERE node = ?", [(f"p:{p}",) for p, _, _ in merges]
    )
    db.executemany("DELETE FROM papers WHERE id = ?", [(p,) for p, _, _ in merges])
    db.commit()
    return len(merges)
