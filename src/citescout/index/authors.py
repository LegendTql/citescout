"""Author-surname table: `paper_authors(surname, paper)`, for "X et al." lookups."""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from collections.abc import Iterator
from pathlib import Path

from citescout.index.db import connect

_WORD = re.compile(r"[^\W_]+")
_BATCH = 50_000

_DDL = (
    "CREATE TABLE IF NOT EXISTS paper_authors ("
    " surname TEXT NOT NULL, paper INTEGER NOT NULL,"
    " PRIMARY KEY (surname, paper)) WITHOUT ROWID"
)


def fold(s: str) -> str:
    """`s` without combining accents."""
    return "".join(
        c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)
    )


def surname_key(name: str) -> str:
    """Lowercase, accent-free surname: the last word of the name, or of the part
    before a comma ("Ousterhout, John"). "" when the name has no letters."""
    name = name.split(",", 1)[0]
    toks = _WORD.findall(fold(name))
    return toks[-1].lower() if toks else ""


def _rows(db: sqlite3.Connection, after: int) -> Iterator[tuple[str, int]]:
    cur = db.execute(
        "SELECT id, authors FROM papers WHERE id > ? AND authors IS NOT NULL"
        " ORDER BY id",
        (after,),
    )
    for pid, raw in cur:
        try:
            names = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if not isinstance(names, list):
            continue
        keys = {surname_key(n) for n in names if isinstance(n, str)}
        for k in sorted(keys - {""}):
            yield k, pid


def build_author_index(db_path: Path, *, rebuild: bool = False) -> int:
    """Fill `paper_authors` (one row per distinct surname per paper), streamed and
    committed in batches that end on a paper boundary. Incremental: only papers with an id above the
    highest indexed one, unless `rebuild` (drop and recreate). Returns rows inserted."""
    db = connect(db_path)
    try:
        if rebuild:
            db.execute("DROP TABLE IF EXISTS paper_authors")
        db.execute(_DDL)
        after = db.execute("SELECT MAX(paper) FROM paper_authors").fetchone()[0] or 0
        # a second connection streams the read, so inserts do not disturb the cursor
        reader = sqlite3.connect(db_path, timeout=120)
        n = 0
        try:
            batch: list[tuple[str, int]] = []

            def flush() -> None:  # one short transaction per batch: other writers
                nonlocal n, batch  # (crawlers, enrichers) are never locked out for long
                db.executemany(
                    "INSERT OR IGNORE INTO paper_authors VALUES (?, ?)", batch
                )
                db.commit()
                n += len(batch)
                batch = []

            for row in _rows(reader, after):
                # cut only between papers, so MAX(paper) is a safe resume point
                if len(batch) >= _BATCH and row[1] != batch[-1][1]:
                    flush()
                batch.append(row)
            if batch:
                flush()
        finally:
            reader.close()
        return n
    finally:
        db.close()
