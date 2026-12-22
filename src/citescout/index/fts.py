"""FTS5 keyword index over the papers table (external-content, BM25)."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Sequence

from citescout.index import SearchFilters
from citescout.index.db import published_before_sql, searchable_sql

_BATCH = 50_000

_STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "but",
        "by",
        "for",
        "from",
        "has",
        "have",
        "in",
        "into",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "not",
        "that",
        "the",
        "their",
        "this",
        "to",
        "was",
        "were",
        "which",
        "with",
        "we",
        "our",
        "us",
        "can",
        "via",
        "using",
        "use",
    ]
)
# A word, optionally joined to more words by hyphens (S3-FIFO -> one phrase).
_TERM = re.compile(r"[^\W_]+(?:-[^\W_]+)*")
_WORD = re.compile(r"[^\W_]+")


def fts_query(text: str) -> str:
    """Free text -> safe FTS5 query ('' when nothing searchable remains).

    Words become quoted tokens, hyphenated terms quoted phrases, joined with OR.
    Only [letters digits] reach the output, so no operator or quote can leak.
    """
    parts: list[str] = []
    for term in _TERM.findall(text.lower()):
        words = _WORD.findall(term)
        if len(words) == 1:
            if words[0] in _STOPWORDS:
                continue
            parts.append(f'"{words[0]}"')
        else:
            parts.append('"' + " ".join(words) + '"')
    return " OR ".join(dict.fromkeys(parts))


def build_fts(db: sqlite3.Connection, extra_tiers: Sequence[str] = ()) -> int:
    """(Re)build `papers_fts` from searchable, non-editorial papers; returns rows indexed.

    Pass every configured extra tier: queries narrow to the effective tiers via
    `search_fts`, so switching tiers off needs no rebuild.

    External-content table: it does NOT follow later updates to `papers` (no
    triggers, they would slow the crawlers), so rerun this after enrichment
    fills abstracts. Rebuild drops and recreates the table; rows are inserted in
    rowid batches with one commit per batch so crawlers' writes are not blocked.
    """
    db.commit()
    db.execute("DROP TABLE IF EXISTS papers_fts")
    db.execute(
        "CREATE VIRTUAL TABLE papers_fts USING fts5(title, abstract, venue_abbr,"
        " content='papers', content_rowid='id', tokenize='porter unicode61')"
    )
    db.commit()
    lo_hi = db.execute("SELECT MIN(id), MAX(id) FROM papers").fetchone()
    if lo_hi[0] is None:
        return 0
    lo, hi = lo_hi[0], lo_hi[1]
    scope, scope_args = searchable_sql(extra_tiers=extra_tiers)
    for start in range(lo, hi + 1, _BATCH):
        db.execute(
            "INSERT INTO papers_fts(rowid, title, abstract, venue_abbr)"
            " SELECT id, title, abstract, venue_abbr FROM papers"
            f" WHERE id BETWEEN ? AND ? AND {scope} AND COALESCE(non_paper, 0) = 0",
            (start, min(start + _BATCH - 1, hi), *scope_args),
        )
        db.commit()
    return db.execute("SELECT COUNT(*) FROM papers_fts_docsize").fetchone()[0]


def search_fts(
    db: sqlite3.Connection,
    query: str,
    k: int,
    filters: SearchFilters | None = None,
    extra_tiers: Sequence[str] = (),
) -> list[tuple[int, float]]:
    """Top-k (paper id, score) by BM25, higher is better; title weighs 3x abstract.

    The score is the negated weighted `bm25()` value. Returns [] when the FTS table
    does not exist; any other database error propagates.
    """
    q = fts_query(query)
    if not q:
        return []
    sql = [
        "SELECT papers_fts.rowid, -bm25(papers_fts, 3.0, 1.0, 0.5) AS score",
        "FROM papers_fts JOIN papers p ON p.id = papers_fts.rowid",
        "WHERE papers_fts MATCH ?",
    ]
    scope, scope_args = searchable_sql("p", extra_tiers)
    sql.append(f"AND {scope}")
    args: list = [q, *scope_args]
    f = filters
    if f is not None:
        if f.tiers:
            sql.append(f"AND p.ccf_tier IN ({','.join('?' * len(f.tiers))})")
            args += f.tiers
        if f.areas:
            sql.append(f"AND p.area IN ({','.join('?' * len(f.areas))})")
            args += f.areas
        if f.year_min is not None:
            sql.append("AND p.year >= ?")
            args.append(f.year_min)
        if f.year_max is not None:
            sql.append("AND p.year <= ?")
            args.append(f.year_max)
        if f.published_before is not None:
            sql.append("AND " + published_before_sql("p"))
            args += [f.published_before.isoformat(), f.published_before.year]
    sql.append("ORDER BY score DESC LIMIT ?")
    args.append(k)
    try:
        rows = db.execute(" ".join(sql), args).fetchall()
    except sqlite3.OperationalError as e:
        if str(e) == "no such table: papers_fts":  # FTS not built yet
            return []
        raise
    return [(int(r[0]), float(r[1])) for r in rows]
