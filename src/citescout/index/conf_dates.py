"""Conference dates from DBLP: the day a conference paper became citable.

Many conference papers have no publication date on record (the newest most of all:
OpenAlex and Semantic Scholar know them late). With a publication cutoff (`--before`,
used by experiments) such a paper of the cutoff year was hidden, whatever month its
conference took place in. DBLP's proceedings records say when it did:

    <proceedings key="conf/nsdi/2026">
    <title>23rd USENIX Symposium ..., NSDI 2026, Renton, WA, May 4-6, 2026.</title>

and each paper names its proceedings in `<crossref>`. This module reads both from the
DBLP dump and stores the conference's first day in `papers.conf_date`. It is a fact of
its own, never written into `pub_date`; the cutoff rule (`db.published_before_sql`)
uses it only where `pub_date` is unknown.
"""

from __future__ import annotations

import gzip
import re
import sqlite3
from collections.abc import Iterable
from datetime import date
from pathlib import Path

_MONTHS = {
    m: i
    for i, names in enumerate(
        [
            ("january", "jan"), ("february", "feb"), ("march", "mar"),
            ("april", "apr"), ("may",), ("june", "jun"), ("july", "jul"),
            ("august", "aug"), ("september", "sep", "sept"), ("october", "oct"),
            ("november", "nov"), ("december", "dec"),
        ],
        1,
    )
    for m in names
}  # fmt: skip
_M = "|".join(sorted(_MONTHS, key=len, reverse=True))
# "May 4-6, 2026", "July 30 - August 1, 2026", "April 28, 2025"
_MDY = re.compile(
    rf"\b({_M})\.?\s+(\d{{1,2}})(?:\s*[-–/]\s*(?:(?:{_M})\.?\s+)?\d{{1,2}})?,?\s+(\d{{4}})\b",
    re.IGNORECASE,
)
# "29 September 2026", "4-6 May 2026"
_DMY = re.compile(
    rf"\b(\d{{1,2}})(?:\s*[-–/]\s*\d{{1,2}})?\s+({_M})\.?,?\s+(\d{{4}})\b",
    re.IGNORECASE,
)
# "29 September - 2 October 2026": the first day's year is the last one's
_DM_DMY = re.compile(
    rf"\b(\d{{1,2}})\s+({_M})\.?\s*[-–]\s*\d{{1,2}}\s+(?:{_M})\.?,?\s+(\d{{4}})\b",
    re.IGNORECASE,
)


def parse_conf_date(title: str, year: int | None = None) -> date | None:
    """The first day of the conference a DBLP proceedings title names, or None.
    With `year` (the record's), a date more than a year away from it is refused: a
    title can also name the year of the series' founding or of another event."""
    found: list[date] = []
    for rx, order in ((_MDY, "mdy"), (_DMY, "dmy"), (_DM_DMY, "dmy")):
        for m in rx.finditer(title):
            a, b, y = m.group(1), m.group(2), int(m.group(3))
            month, day = (a, b) if order == "mdy" else (b, a)
            try:
                found.append(date(y, _MONTHS[month.lower().rstrip(".")], int(day)))
            except (KeyError, ValueError):
                continue
    if year is not None:
        found = [d for d in found if abs(d.year - year) <= 1]
    return min(found) if found else None


_OPEN = re.compile(
    r'<(inproceedings|proceedings|incollection|article)\b[^>]*\bkey="([^"]+)"'
)
_TITLE = re.compile(r"<title>(.*?)</title>", re.DOTALL)
_YEAR = re.compile(r"<year>(\d{4})</year>")
_CROSS = re.compile(r"<crossref>([^<]+)</crossref>")
_CLOSE = re.compile(r"</(inproceedings|proceedings|incollection|article)>")
_VOLUME = re.compile(r"<volume>([^<]{1,20})</volume>")
_NUMBER = re.compile(r"<number>([^<]{1,20})</number>")


def read_dblp(
    lines: Iterable[str], volumes: dict[str, tuple[str, str]] | None = None
) -> tuple[dict[str, date], dict[str, str]]:
    """(proceedings key -> first day, paper key -> proceedings key) from the lines of
    a DBLP dump. One pass; a record is the text between its opening and closing tag
    (several records can share a line). `volumes`, when given, is filled with
    journal article key -> (volume, number)."""
    dates: dict[str, date] = {}
    cross: dict[str, str] = {}
    kind = key = ""
    buf: list[str] = []

    def close() -> None:
        text = "".join(buf)
        if kind == "proceedings":
            t, y = _TITLE.search(text), _YEAR.search(text)
            d = (
                parse_conf_date(t.group(1), int(y.group(1)) if y else None)
                if t
                else None
            )
            if d is not None:
                dates[key] = d
        elif kind == "article":
            if volumes is not None:
                v, n = _VOLUME.search(text), _NUMBER.search(text)
                if v or n:
                    volumes[key] = (
                        v.group(1).strip() if v else "",
                        n.group(1).strip() if n else "",
                    )
        else:
            c = _CROSS.search(text)
            if c:
                cross[key] = c.group(1).strip()

    for line in lines:
        pos = 0
        while True:
            if not key:
                m = _OPEN.search(line, pos)
                if m is None:
                    break
                kind, key, buf = m.group(1), m.group(2), []
                pos = m.end()
            m = _CLOSE.search(line, pos)
            if m is None:
                buf.append(line[pos:])
                break
            buf.append(line[pos : m.start()])
            close()
            kind = key = ""
            pos = m.end()
    return dates, cross


def store(db: sqlite3.Connection, dates: dict[str, date], cross: dict[str, str]) -> int:
    """Write `conf_date` for every paper whose proceedings have a date; returns how
    many rows now carry one. Papers are matched by their DBLP key."""
    db.execute("CREATE TEMP TABLE IF NOT EXISTS _conf(k TEXT PRIMARY KEY, d TEXT)")
    db.execute("DELETE FROM _conf")
    db.executemany(
        "INSERT OR REPLACE INTO _conf VALUES (?, ?)",
        ((k, dates[p].isoformat()) for k, p in cross.items() if p in dates),
    )
    db.execute(
        "UPDATE papers SET conf_date = (SELECT d FROM _conf WHERE k = papers.dblp_key) "
        "WHERE dblp_key IN (SELECT k FROM _conf)"
    )
    db.commit()
    return db.execute(
        "SELECT COUNT(*) FROM papers WHERE conf_date IS NOT NULL"
    ).fetchone()[0]


def store_volumes(db: sqlite3.Connection, volumes: dict[str, tuple[str, str]]) -> int:
    """Write `volume` and `number` of journal articles, matched by DBLP key."""
    db.execute(
        "CREATE TEMP TABLE IF NOT EXISTS _vol(k TEXT PRIMARY KEY, v TEXT, n TEXT)"
    )
    db.execute("DELETE FROM _vol")
    db.executemany(
        "INSERT OR REPLACE INTO _vol VALUES (?, ?, ?)",
        ((k, v or None, n or None) for k, (v, n) in volumes.items()),
    )
    db.execute(
        "UPDATE papers SET volume = (SELECT v FROM _vol WHERE k = papers.dblp_key), "
        "number = (SELECT n FROM _vol WHERE k = papers.dblp_key) "
        "WHERE dblp_key IN (SELECT k FROM _vol)"
    )
    db.commit()
    return db.execute(
        "SELECT COUNT(*) FROM papers WHERE volume IS NOT NULL"
    ).fetchone()[0]


def fill_conf_dates(db: sqlite3.Connection, dblp_xml_gz: Path) -> dict[str, int]:
    volumes: dict[str, tuple[str, str]] = {}
    with gzip.open(dblp_xml_gz, "rt", encoding="iso-8859-1", errors="replace") as f:
        dates, cross = read_dblp(f, volumes)
    n = store(db, dates, cross)
    nv = store_volumes(db, volumes)
    return {
        "proceedings_with_a_date": len(dates),
        "papers_linked": len(cross),
        "papers_dated": n,
        "journal_articles_with_a_volume": nv,
    }
