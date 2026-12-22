"""Local title table for the existence check (`citescout eval build-titles`).

Every DBLP record (all publication types, CoRR/informal and USENIX included) and,
optionally, the arXiv OAI harvest parts, keyed by `title_key`: the L0 baseline and
the fabrication audit look a proposed title up here after the local index and
before Crossref (DBLP's search API is not reachable from the build machine).
The first record seen for a key wins (DBLP before arXiv).
"""

from __future__ import annotations

import gzip
import json
import re
import sqlite3
from collections.abc import Callable, Iterator
from pathlib import Path

from citescout.index.db import title_key

SCHEMA = """
CREATE TABLE IF NOT EXISTS titles (
    title_key            TEXT PRIMARY KEY,
    title                TEXT NOT NULL,
    year                 INTEGER,
    first_author_surname TEXT,
    source               TEXT
) WITHOUT ROWID;
"""
# DBLP record elements that are publications (`www` = person pages, skipped)
DBLP_TYPES = (
    "article",
    "inproceedings",
    "proceedings",
    "book",
    "incollection",
    "phdthesis",
    "mastersthesis",
)
BATCH = 50_000
PROGRESS_EVERY = 500_000
_DISAMBIG = re.compile(r"\s+\d{4}$")  # "Jane Doe 0002" -> "Jane Doe"

Row = tuple[str, str, int | None, str | None, str]


def _surname(name: str | None) -> str | None:
    name = _DISAMBIG.sub("", (name or "").strip())
    if not name:
        return None
    return (name.split(",")[0] if "," in name else name.split()[-1]).lower()


def _year(v: str | None) -> int | None:
    v = (v or "").strip()[:4]
    return int(v) if v.isdigit() else None


def _row(title: str, year: int | None, author: str | None, source: str) -> Row | None:
    title = re.sub(r"\s+", " ", title).strip().removesuffix(".").strip()
    key = title_key(title)
    if not key:
        return None
    return (key, title, year, _surname(author), source)


def iter_dblp(path: Path) -> Iterator[Row]:
    """Rows from dblp.xml.gz; dblp.dtd (entities) must sit beside it."""
    from lxml import etree  # the `index` extra

    with gzip.open(path, "rb") as f:  # f.name lets libxml2 find dblp.dtd
        ctx = etree.iterparse(
            f,
            events=("end",),
            # www/data records are not titles we want, but they must fire events so
            # they are cleared too: the dump holds ~4M contiguous www records.
            tag=(*DBLP_TYPES, "www", "data"),
            load_dtd=True,
            resolve_entities=True,
            huge_tree=True,
            no_network=True,
        )
        for _, el in ctx:
            t = el.find("title") if el.tag in DBLP_TYPES else None
            if t is not None:
                a = el.find("author")
                if a is None:
                    a = el.find("editor")
                row = _row(
                    "".join(t.itertext()),
                    _year(el.findtext("year")),
                    "".join(a.itertext()) if a is not None else None,
                    "dblp:" + el.get("key", ""),
                )
                if row:
                    yield row
            el.clear()
            while el.getprevious() is not None:
                del el.getparent()[0]


def iter_arxiv(parts_dir: Path) -> Iterator[Row]:
    """Rows from the arXiv OAI harvest (`part_*.jsonl.gz`: title, created, authors)."""
    for part in sorted(Path(parts_dir).glob("part_*.jsonl.gz")):
        with gzip.open(part, "rt", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                except ValueError:
                    continue  # a truncated last line of a part being written
                authors = r.get("authors") or []
                row = _row(
                    r.get("title") or "",
                    _year(r.get("created")),
                    authors[0] if authors else None,
                    "arxiv:" + (r.get("arxiv") or ""),
                )
                if row:
                    yield row


def build_titles(
    out: Path,
    dblp: Path | None = None,
    arxiv_parts: Path | None = None,
    progress: Callable[[str], None] | None = None,
    batch: int = BATCH,
) -> dict[str, int]:
    """Create (or add to) the title table at `out`; returns records read per source
    and the table size. Existing keys are kept (first record wins)."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(out)
    db.execute("PRAGMA journal_mode = WAL")
    db.execute("PRAGMA synchronous = OFF")
    db.executescript(SCHEMA)
    counts: dict[str, int] = {}
    sources: list[tuple[str, Iterator[Row]]] = []
    if dblp is not None:
        sources.append(("dblp", iter_dblp(dblp)))
    if arxiv_parts is not None:
        sources.append(("arxiv", iter_arxiv(arxiv_parts)))
    try:
        for name, rows in sources:
            n = 0
            buf: list[Row] = []
            for row in rows:
                buf.append(row)
                n += 1
                if len(buf) >= batch:
                    _insert(db, buf)
                if progress and n % PROGRESS_EVERY == 0:
                    progress(f"{name}: {n:,} records")
            _insert(db, buf)
            counts[name] = n
            if progress:
                progress(f"{name}: {n:,} records (done)")
        counts["titles"] = db.execute("SELECT count(*) FROM titles").fetchone()[0]
    finally:
        db.close()
    return counts


def _insert(db: sqlite3.Connection, buf: list[Row]) -> None:
    db.executemany("INSERT OR IGNORE INTO titles VALUES (?,?,?,?,?)", buf)
    db.commit()
    buf.clear()


def open_titles(path: Path) -> sqlite3.Connection | None:
    """The title table read-only, or None when it was not built."""
    path = Path(path)
    if not path.is_file():
        return None
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
    db.row_factory = sqlite3.Row
    return db
