"""Build the local paper index from the DBLP XML dump and CCF venue tables.

DBLP_DIR must contain dblp.xml.gz and dblp.dtd (https://dblp.org/xml/).
Re-running rebuilds the DBLP-derived `papers` columns but keeps enrichment columns
(abstracts, OpenAlex ids, ...) for papers whose dblp_key is unchanged. Requires lxml
(the `index` extra).
"""

from __future__ import annotations

import csv
import gzip
import json
import os
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from lxml import etree

from citescout.index.arxiv_import import reconcile_preprints
from citescout.index.db import title_key, title_tail_key

# Extra DBLP streams that are the main track for a prefix (besides the prefix's
# last component and the venue abbreviation).
MAIN_STREAM_ALIASES = {
    "conf/kbse": {"ase", "kbse"},
    "conf/wcre": {"saner", "wcre"},
    "conf/icsm": {"icsm", "icsme"},
    "conf/ipps": {"ipdps", "ipps"},
    "conf/IEEEpact": {"pact", "ieeepact"},
    "conf/iwpc": {"icpc", "iwpc", "wpc"},
    "conf/sigsoft": {"fse", "sigsoft"},
    "conf/cloud": {"socc", "cloud"},
    "conf/mss": {"mss", "msst"},
    "conf/IEEEscc": {"scc"},
    "conf/ispw": {"ispw", "icssp", "icsp", "spw"},
    "conf/fm": {"fm", "fme"},
}
NON_PAPER = re.compile(
    r"^(introduction to the special|guest editor|editorial|editor'?s? (note|introduction)|"
    r"front matter|back matter|errat(um|a)|corrigendum|retraction|table of contents|"
    r"message from|welcome (message|from)|in memoriam|preface|keynote|panel:)",
    re.IGNORECASE,
)
# PACMPL issue number (<number> in DBLP) -> the conference row it stands for.
PACMPL_ISSUES = {
    "pldi": "conf/pldi",
    "popl": "conf/popl",
    "oopsla": "conf/oopsla",
    "oopsla1": "conf/oopsla",
    "oopsla2": "conf/oopsla",
    "icfp": "conf/icfp",
}
_DATA = Path(__file__).resolve().parent.parent / "data"
_default_venues: dict[str, list[dict]] | None = None
DISAMBIG = re.compile(r"\s+\d{4}$")  # "Xiangqun Zhang 0002" -> "Xiangqun Zhang"
BATCH = 5000


@dataclass
class BuildStats:
    papers: int
    venues: int
    removed: int
    reconciled: int = 0  # preprint rows merged into their new twins


def norm_abbr(a: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", a.lower())


def _rank(row: dict) -> str:
    """Sort key: CCF tiers A < B < C; untiered (workshop) rows come last so CCF rows win."""
    return row["tier"] or "~"


def load_venues(paths: list[Path]) -> dict[str, list[dict]]:
    """DBLP prefix -> venue rows, highest tier first.

    A prefix can hold several CCF venues (conf/ccs holds CCS and AsiaCCS); the
    record's DBLP stream picks the row (see pick_venue). The same venue listed in
    two categories keeps its highest tier.
    """
    venues: dict[str, list[dict]] = {}
    for p in paths:
        with open(p, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                prefix = (row.get("dblp_prefix") or "").strip().strip("/")
                if not prefix:
                    continue
                rows = venues.setdefault(prefix, [])
                same = next(
                    (r for r in rows if norm_abbr(r["abbr"]) == norm_abbr(row["abbr"])),
                    None,
                )
                if same is None:
                    rows.append(row)
                elif _rank(row) < _rank(same):
                    rows[rows.index(same)] = row
                rows.sort(key=_rank)
    return venues


def _pacmpl(venues: dict[str, list[dict]], number: str | None) -> dict | None:
    prefix = PACMPL_ISSUES.get((number or "").strip().lower())
    rows = venues.get(prefix) if prefix else None
    return rows[0] if rows else None


def pacmpl_venue(number: str | None) -> dict | None:
    """Venue row (abbr, tier, kind, area) for a PACMPL issue number, case-insensitive; None if unknown."""
    global _default_venues
    if _default_venues is None:
        _default_venues = load_venues([_DATA / "ccf.csv", _DATA / "ccf_extra.csv"])
    return _pacmpl(_default_venues, number)


def pick_venue(rows: list[dict], stream: str) -> dict:
    """The row whose abbreviation is this record's stream (asiaccs -> AsiaCCS), else the primary row."""
    return next(
        (r for r in rows if r["abbr"] and norm_abbr(r["abbr"]) == stream), rows[0]
    )


def stream_of(toc: str | None) -> str:
    s = (toc or "").split("/")[-1].split(".html")[0]
    return re.sub(r"\d.*$", "", s).lower()


def is_main_track(prefix: str, venue: dict, kind_tag: str, stream: str) -> bool:
    if venue["kind"] == "journal" or kind_tag == "article":
        return True
    ok = {
        prefix.split("/")[-1].lower(),
        norm_abbr(venue["abbr"]),
    } | MAIN_STREAM_ALIASES.get(prefix, set())
    return stream in ok or (stream.startswith("usenix_") and prefix == "conf/usenix")


def _text(el) -> str:
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip()


def build_from_dblp(
    dblp_dir: Path, db: sqlite3.Connection, ccf_csvs: list[Path]
) -> BuildStats:
    """Upsert papers of the CCF venues from dblp.xml.gz; drop rows no longer in the dump."""
    venues = load_venues([Path(p) for p in ccf_csvs])
    seen: set[str] = set()
    batch: list[tuple] = []
    n = 0
    cwd = os.getcwd()
    os.chdir(dblp_dir)  # dblp.xml references dblp.dtd relatively
    try:
        with gzip.open("dblp.xml.gz", "rb") as f:
            ctx = etree.iterparse(
                f,
                events=("end",),
                tag=("article", "inproceedings"),
                load_dtd=True,
                resolve_entities=True,
                huge_tree=True,
            )
            for _, el in ctx:
                key = el.get("key", "")
                parts = key.split("/")
                prefix = "/".join(parts[:2]) if len(parts) >= 3 else None
                rows = venues.get(prefix) if prefix else None
                if rows is not None and el.find("title") is not None:
                    title = re.sub(r"\.$", "", _text(el.find("title")))
                    stream = stream_of(el.findtext("url"))
                    v = pick_venue(rows, stream)
                    if prefix == "journals/pacmpl":
                        v = _pacmpl(venues, el.findtext("number")) or v
                    ee = [e.text for e in el.findall("ee") if e.text]
                    doi = next(
                        (
                            e.split("doi.org/", 1)[1].lower()
                            for e in ee
                            if "doi.org/" in e
                        ),
                        None,
                    )
                    year = el.findtext("year")
                    workshop = v["kind"] == "workshop"
                    # PACM rows are kind conference but arrive as <article>: always main track.
                    main = not workshop and (
                        el.tag == "article" or is_main_track(prefix, v, el.tag, stream)
                    )
                    batch.append(
                        (
                            key,
                            el.tag,
                            title,
                            title_key(title),
                            title_tail_key(title),
                            json.dumps(
                                [
                                    DISAMBIG.sub("", _text(a))
                                    for a in el.findall("author")
                                ],
                                ensure_ascii=False,
                            ),
                            int(year) if year and year.isdigit() else None,
                            v["abbr"],
                            None if workshop else (v["tier"] or None),
                            v["kind"],
                            v["area"],
                            stream,
                            int(main),
                            int(bool(NON_PAPER.match(title))),
                            el.findtext("pages"),
                            doi,
                            json.dumps(ee),
                            "workshop" if workshop else ("ccf" if main else None),
                        )
                    )
                    seen.add(key)
                    n += 1
                    if len(batch) >= BATCH:
                        _flush(db, batch)
                el.clear()
                while el.getprevious() is not None:
                    del el.getparent()[0]
            _flush(db, batch)
    finally:
        os.chdir(cwd)
    stale = [
        k
        for (k,) in db.execute(
            "SELECT dblp_key FROM papers WHERE tier IS NULL OR tier != 'preprint'"
        )
        if k not in seen
    ]
    db.executemany("DELETE FROM papers WHERE dblp_key = ?", [(k,) for k in stale])
    db.execute(
        "INSERT OR REPLACE INTO meta VALUES ('dblp_built', ?)",
        (time.strftime("%Y-%m-%d %H:%M:%S"),),
    )
    db.commit()
    # the published version of a paper imported earlier as a preprint replaces it
    merged = reconcile_preprints(db)
    return BuildStats(
        papers=n, venues=len(venues), removed=len(stale), reconciled=merged
    )


def _flush(db: sqlite3.Connection, batch: list[tuple]) -> None:
    db.executemany(
        """INSERT INTO papers (dblp_key, type, title, norm_title, norm_tail, authors, year, venue_abbr,
                               ccf_tier, kind, area, stream, main_track, non_paper, pages, doi, ee, tier)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(dblp_key) DO UPDATE SET
             type=excluded.type, title=excluded.title, norm_title=excluded.norm_title, norm_tail=excluded.norm_tail,
             authors=excluded.authors, year=excluded.year, venue_abbr=excluded.venue_abbr,
             ccf_tier=excluded.ccf_tier, kind=excluded.kind, area=excluded.area,
             stream=excluded.stream, main_track=excluded.main_track, non_paper=excluded.non_paper,
             pages=excluded.pages, doi=excluded.doi, ee=excluded.ee, tier=excluded.tier""",
        batch,
    )
    db.commit()
    batch.clear()


def recompute_title_keys(db: sqlite3.Connection) -> int:
    """One-off: rewrite norm_title and norm_tail for every row with title_key. Commits every 10,000 rows."""
    updates: list[tuple[str, str | None, int]] = []
    total = 0
    for pid, title in db.execute("SELECT id, title FROM papers").fetchall():
        updates.append((title_key(title), title_tail_key(title), pid))
        total += 1
        if len(updates) >= 10_000:
            db.executemany(
                "UPDATE papers SET norm_title=?, norm_tail=? WHERE id=?", updates
            )
            db.commit()
            updates.clear()
    if updates:
        db.executemany(
            "UPDATE papers SET norm_title=?, norm_tail=? WHERE id=?", updates
        )
        db.commit()
    return total
