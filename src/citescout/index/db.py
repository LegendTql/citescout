"""SQLite access for the local paper index (schema, connection, row mapping)."""

from __future__ import annotations

import html
import json
import re
import sqlite3
import unicodedata
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from citescout.models import Paper
from citescout.text import normalize_title

# Schema changes are additive only: background crawlers write to the same file.
SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
    id            INTEGER PRIMARY KEY,
    dblp_key      TEXT UNIQUE NOT NULL,
    type          TEXT,              -- inproceedings | article
    title         TEXT NOT NULL,
    norm_title    TEXT NOT NULL,
    authors       TEXT,              -- JSON list, DBLP disambiguation suffixes removed
    year          INTEGER,
    venue_abbr    TEXT,
    ccf_tier      TEXT,
    kind          TEXT,              -- conference | journal
    area          TEXT,
    stream        TEXT,              -- DBLP table-of-contents stream, e.g. sosp, plos
    main_track    INTEGER,           -- 1 = main conference/journal, 0 = co-located workshop etc.
    non_paper     INTEGER,           -- 1 = editorial, front matter, erratum ...
    pages         TEXT,
    doi           TEXT,
    ee            TEXT,              -- JSON list of electronic-edition links
    openalex_id   TEXT,
    s2_id         TEXT,
    abstract      TEXT,
    abstract_src  TEXT,              -- openalex | usenix | s2 | grobid | crossref
    cited_by      INTEGER,
    pub_date      TEXT,
    oa_status     TEXT,              -- NULL = not tried, ok, notfound
    refs_status   TEXT,              -- NULL = not tried, or source name(s)
    usenix_status TEXT,
    pdf_url       TEXT,
    pdf_path      TEXT,
    grobid_status TEXT,
    s2_status     TEXT,
    arxiv_id      TEXT,              -- arXiv identifier (new or old style), for LaTeX sources
    norm_tail     TEXT,              -- title_key of the text after the first colon, if long enough
    tier          TEXT,              -- ccf | workshop | preprint (NULL = co-located, never searchable)
    ctx_status    TEXT,              -- citation contexts: NULL = not tried, ok, failed
    s2b_status    TEXT,              -- Semantic Scholar batch: NULL = not tried, ok, notfound
    conf_date     TEXT,              -- first day of its conference, from the DBLP proceedings title (`index conf-dates`); never copied into pub_date
    volume        TEXT,              -- journal volume and number, from the DBLP record (`index conf-dates`)
    number        TEXT
);
CREATE INDEX IF NOT EXISTS papers_doi ON papers(doi);
CREATE INDEX IF NOT EXISTS papers_norm_title ON papers(norm_title);
CREATE INDEX IF NOT EXISTS papers_arxiv ON papers(arxiv_id);
CREATE INDEX IF NOT EXISTS papers_norm_tail ON papers(norm_tail);
CREATE INDEX IF NOT EXISTS papers_openalex ON papers(openalex_id);
CREATE INDEX IF NOT EXISTS papers_venue ON papers(venue_abbr, year);
CREATE INDEX IF NOT EXISTS papers_tier ON papers(tier);

-- One row per (citing paper, cited work). The cited side is identified by whatever
-- the source gives; cited_paper is filled when it resolves to a paper in `papers`.
CREATE TABLE IF NOT EXISTS refs (
    citing        INTEGER NOT NULL REFERENCES papers(id),
    cited_openalex TEXT,
    cited_doi     TEXT,
    cited_text    TEXT,              -- unstructured reference string, if that is all we have
    cited_paper   INTEGER REFERENCES papers(id),
    src           TEXT NOT NULL,     -- openalex | crossref | s2 | grobid
    UNIQUE (citing, cited_openalex, cited_doi, cited_text, src)
);
CREATE INDEX IF NOT EXISTS refs_cited_paper ON refs(cited_paper);
CREATE INDEX IF NOT EXISTS refs_cited_openalex ON refs(cited_openalex);

-- Works referenced by index papers but outside the index (e.g. Belady 1966).
CREATE TABLE IF NOT EXISTS external_works (
    openalex_id   TEXT PRIMARY KEY,
    title         TEXT,
    year          INTEGER,
    venue         TEXT,
    doi           TEXT,
    cited_by      INTEGER,
    abstract      TEXT
);

CREATE INDEX IF NOT EXISTS external_works_doi ON external_works(doi);

-- OpenAlex ids that `collect_external` could not fetch (404), so later runs skip them.
CREATE TABLE IF NOT EXISTS external_misses (
    openalex_id   TEXT PRIMARY KEY,
    status        TEXT,              -- notfound
    tried_at      TEXT               -- ISO timestamp (UTC)
);

-- Graph scores over the in-field citation graph.
CREATE TABLE IF NOT EXISTS node_scores (
    node          TEXT PRIMARY KEY,
    in_field_cites INTEGER,
    pagerank      REAL
);

-- How papers cite things: one row per in-text citation marker (the words right before
-- it and the cited reference). cite_context_keys holds the lookup keys of each anchor.
CREATE TABLE IF NOT EXISTS cite_contexts (
    id            INTEGER PRIMARY KEY,
    citing        INTEGER NOT NULL REFERENCES papers(id),
    anchor_norm   TEXT NOT NULL,
    anchor_raw    TEXT NOT NULL,
    name_like     INTEGER NOT NULL,
    cited_paper   INTEGER,
    cited_openalex TEXT,
    cited_raw     TEXT NOT NULL,
    cited_url     TEXT,
    is_page       INTEGER NOT NULL,
    citing_year   INTEGER
);
CREATE INDEX IF NOT EXISTS cite_contexts_anchor ON cite_contexts(anchor_norm);
CREATE INDEX IF NOT EXISTS cite_contexts_cited_paper ON cite_contexts(cited_paper);
CREATE INDEX IF NOT EXISTS cite_contexts_cited_openalex ON cite_contexts(cited_openalex);
CREATE INDEX IF NOT EXISTS cite_contexts_citing ON cite_contexts(citing);
CREATE TABLE IF NOT EXISTS cite_context_keys (
    key           TEXT NOT NULL,
    ctx           INTEGER NOT NULL REFERENCES cite_contexts(id)
);
CREATE INDEX IF NOT EXISTS cite_context_keys_key ON cite_context_keys(key);

CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
"""


def ensure_schema(db: sqlite3.Connection) -> None:
    """Create missing tables/indexes and add missing columns. Idempotent."""
    ref = sqlite3.connect(":memory:")
    ref.executescript(SCHEMA)
    for (table,) in ref.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        have = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
        if not have:
            continue  # created by SCHEMA below
        for _, name, ctype, *_rest in ref.execute(f"PRAGMA table_info({table})"):
            if name not in have:
                try:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ctype}")
                except sqlite3.OperationalError as e:  # added by a concurrent process
                    if "duplicate column" not in str(e):
                        raise
    ref.close()
    db.executescript(SCHEMA)
    # Migration: every main-track row is tier 'ccf' (co-located rows stay NULL).
    if db.execute(
        "SELECT 1 FROM papers WHERE main_track = 1 AND tier IS NULL LIMIT 1"
    ).fetchone():
        db.execute(
            "UPDATE papers SET tier = 'ccf' WHERE main_track = 1 AND tier IS NULL"
        )
    db.commit()


def searchable_sql(
    alias: str = "", extra_tiers: Sequence[str] = ()
) -> tuple[str, list]:
    """The shared track predicate of what search covers, and its arguments.

    Without extra tiers exactly `main_track = 1` (today's scope); with them
    `(main_track = 1 OR tier IN (...))`. Callers add `COALESCE(non_paper, 0) = 0`.
    """
    a = f"{alias}." if alias else ""
    if not extra_tiers:
        return f"{a}main_track = 1", []
    marks = ",".join("?" * len(extra_tiers))
    return f"({a}main_track = 1 OR {a}tier IN ({marks}))", list(extra_tiers)


def published_before_sql(alias: str = "") -> str:
    """The publication-cutoff test for a `papers` row, with two `?`: the cutoff as an
    ISO date, then its year. The publication date when known, else the first day of
    its conference (`conf_date`); a paper with neither counts by its year alone, so
    one of the cutoff year is left out."""
    a = f"{alias}." if alias else ""
    known = f"COALESCE({a}pub_date, {a}conf_date)"
    return f"(CASE WHEN {known} IS NOT NULL THEN {known} < ? ELSE {a}year < ? END)"


def connect(path: Path) -> sqlite3.Connection:
    """Open the index database (WAL, long busy timeout) and ensure the schema."""
    db = sqlite3.connect(path, timeout=120)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    ensure_schema(db)
    return db


_LATEX_ACCENT = re.compile(r"\\[\"'`^~=.]\s*\{?([A-Za-z])\}?")
# Letter-named accents (\c{c}, \v{s}, \H{o}, \u{g}, also "\c c") and ligatures {\ss} {\o} {\aa} ... (as their literal characters).
_LATEX_LETTER_ACCENT = re.compile(r"\\[cvHu](?![A-Za-z])\s*\{?([A-Za-z])\}?")
_LATEX_LIGATURES = {
    "ss": "\u00df",
    "o": "\u00f8",
    "O": "\u00d8",
    "aa": "\u00e5",
    "AA": "\u00c5",
    "ae": "\u00e6",
    "AE": "\u00c6",
    "oe": "\u0153",
    "OE": "\u0152",
}
_LATEX_LIGATURE = re.compile(r"\{\\(ss|o|O|aa|AA|ae|AE|oe|OE)\}")


def title_key(title: str) -> str:
    """Matching key: unescape HTML/LaTeX accents, fold, drop everything but [a-z0-9]."""
    t = unicodedata.normalize("NFKC", html.unescape(title))
    t = _LATEX_ACCENT.sub(r"\1", t)
    t = _LATEX_LETTER_ACCENT.sub(r"\1", t)
    t = _LATEX_LIGATURE.sub(lambda m: _LATEX_LIGATURES[m.group(1)], t)
    t = t.replace("{", "").replace("}", "")
    return normalize_title(t).replace(" ", "")


def title_tail_key(title: str) -> str | None:
    """title_key of the text after the first colon; None if no colon or the key is < 20 chars."""
    _, sep, tail = title.partition(":")
    if not sep:
        return None
    key = title_key(tail)
    return key if len(key) >= 20 else None


def row_to_paper(row: sqlite3.Row) -> Paper:
    # the conference's first day stands in where no publication date is on record
    pub = row["pub_date"] or (row["conf_date"] if "conf_date" in row.keys() else None)  # noqa: SIM118 (a Row: `in` looks at values)
    try:
        pub_date = date.fromisoformat(pub) if pub else None
    except ValueError:
        pub_date = None
    return Paper(
        title=row["title"],
        authors=json.loads(row["authors"]) if row["authors"] else [],
        year=row["year"],
        publication_date=pub_date,
        venue=row["venue_abbr"],
        venue_kind=row["kind"],
        abstract=row["abstract"],
        doi=row["doi"],
        openalex_id=row["openalex_id"],
        s2_id=row["s2_id"],
        arxiv_id=row["arxiv_id"],
        dblp_key=row["dblp_key"],
        pages=row["pages"],
        citation_count=row["cited_by"],
        source="index",
        index_id=row["id"],
        volume=row["volume"] if "volume" in row.keys() else None,  # noqa: SIM118
        number=row["number"] if "number" in row.keys() else None,  # noqa: SIM118
    )
