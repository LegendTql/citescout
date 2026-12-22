"""Build the local paper index (SQLite) from the DBLP XML dump and CCF venue tables.

Usage:
    python3 scripts/index/build_dblp_index.py DBLP_DIR OUT_SQLITE CCF_CSV [CCF_CSV ...]

DBLP_DIR must contain dblp.xml.gz and dblp.dtd (https://dblp.org/xml/).
Re-running rebuilds the `papers` rows from DBLP but keeps enrichment columns
(abstracts, OpenAlex ids, ...) for papers whose dblp_key is unchanged.
Requires lxml.
"""

from __future__ import annotations

import csv
import gzip
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

from lxml import etree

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
    refs_status   TEXT               -- NULL = not tried, or source name(s)
);
CREATE INDEX IF NOT EXISTS papers_doi ON papers(doi);
CREATE INDEX IF NOT EXISTS papers_norm_title ON papers(norm_title);
CREATE INDEX IF NOT EXISTS papers_openalex ON papers(openalex_id);
CREATE INDEX IF NOT EXISTS papers_venue ON papers(venue_abbr, year);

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

CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
"""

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
DISAMBIG = re.compile(r"\s+\d{4}$")  # "Xiangqun Zhang 0002" -> "Xiangqun Zhang"


def norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", t.lower())


def norm_abbr(a: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", a.lower())


def load_venues(paths: list[Path]) -> dict[str, list[dict]]:
    """DBLP prefix -> venue rows, highest tier first.

    A prefix can hold several CCF venues (conf/ccs holds CCS and AsiaCCS); the
    record's DBLP stream picks the row (see pick_venue). The same venue listed in
    two categories keeps its highest tier.
    """
    venues: dict[str, list[dict]] = {}
    for p in paths:
        for row in csv.DictReader(open(p, encoding="utf-8")):
            prefix = (row.get("dblp_prefix") or "").strip().strip("/")
            if not prefix:
                continue
            rows = venues.setdefault(prefix, [])
            same = next((r for r in rows if norm_abbr(r["abbr"]) == norm_abbr(row["abbr"])), None)
            if same is None:
                rows.append(row)
            elif row["tier"] < same["tier"]:
                rows[rows.index(same)] = row
            rows.sort(key=lambda r: r["tier"])
    return venues


def pick_venue(rows: list[dict], stream: str) -> dict:
    """The row whose abbreviation is this record's stream (asiaccs -> AsiaCCS), else the primary row."""
    return next((r for r in rows if r["abbr"] and norm_abbr(r["abbr"]) == stream), rows[0])


def stream_of(toc: str | None) -> str:
    s = (toc or "").split("/")[-1].split(".html")[0]
    return re.sub(r"\d.*$", "", s).lower()


def is_main(prefix: str, venue: dict, kind_tag: str, stream: str) -> bool:
    if venue["kind"] == "journal" or kind_tag == "article":
        return True
    ok = {prefix.split("/")[-1].lower(), norm_abbr(venue["abbr"])} | MAIN_STREAM_ALIASES.get(prefix, set())
    return stream in ok or stream.startswith("usenix_") and prefix == "conf/usenix"


def text(el) -> str:
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip()


def main() -> None:
    dblp_dir, out = Path(sys.argv[1]), Path(sys.argv[2])
    venues = load_venues([Path(p) for p in sys.argv[3:]])
    out.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    db.execute("PRAGMA journal_mode=WAL")
    seen: set[str] = set()
    t0, n = time.time(), 0
    cwd = os.getcwd()
    os.chdir(dblp_dir)  # dblp.xml references dblp.dtd relatively
    try:
        with gzip.open("dblp.xml.gz", "rb") as f:
            ctx = etree.iterparse(f, events=("end",), tag=("article", "inproceedings"),
                                  load_dtd=True, resolve_entities=True, huge_tree=True)
            batch = []
            for _, el in ctx:
                key = el.get("key", "")
                parts = key.split("/")
                prefix = "/".join(parts[:2]) if len(parts) >= 3 else None
                rows = venues.get(prefix)
                if rows is not None and el.find("title") is not None:
                    title = re.sub(r"\.$", "", text(el.find("title")))
                    toc = el.findtext("url")
                    stream = stream_of(toc)
                    v = pick_venue(rows, stream)
                    ee = [e.text for e in el.findall("ee") if e.text]
                    doi = next((e.split("doi.org/", 1)[1].lower() for e in ee if "doi.org/" in e), None)
                    year = el.findtext("year")
                    batch.append((
                        key, el.tag, title, norm_title(title),
                        json.dumps([DISAMBIG.sub("", text(a)) for a in el.findall("author")], ensure_ascii=False),
                        int(year) if year and year.isdigit() else None,
                        v["abbr"], v["tier"], v["kind"], v["area"], stream,
                        int(is_main(prefix, v, el.tag, stream)), int(bool(NON_PAPER.match(title))),
                        el.findtext("pages"), doi, json.dumps(ee),
                    ))
                    seen.add(key)
                    n += 1
                    if len(batch) >= 5000:
                        _flush(db, batch)
                el.clear()
                while el.getprevious() is not None:
                    del el.getparent()[0]
            _flush(db, batch)
    finally:
        os.chdir(cwd)
    # Drop papers that are no longer in the selected venues/dump.
    stale = [k for (k,) in db.execute("SELECT dblp_key FROM papers") if k not in seen]
    db.executemany("DELETE FROM papers WHERE dblp_key = ?", [(k,) for k in stale])
    db.execute("INSERT OR REPLACE INTO meta VALUES ('dblp_built', ?)", (time.strftime("%Y-%m-%d %H:%M:%S"),))
    db.commit()
    print(f"{n:,} papers from {len(venues)} venues in {time.time() - t0:.0f}s; removed {len(stale)} stale -> {out}")


def _flush(db: sqlite3.Connection, batch: list) -> None:
    db.executemany(
        """INSERT INTO papers (dblp_key, type, title, norm_title, authors, year, venue_abbr, ccf_tier,
                               kind, area, stream, main_track, non_paper, pages, doi, ee)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(dblp_key) DO UPDATE SET
             type=excluded.type, title=excluded.title, norm_title=excluded.norm_title,
             authors=excluded.authors, year=excluded.year, venue_abbr=excluded.venue_abbr,
             ccf_tier=excluded.ccf_tier, kind=excluded.kind, area=excluded.area,
             stream=excluded.stream, main_track=excluded.main_track, non_paper=excluded.non_paper,
             pages=excluded.pages, doi=excluded.doi, ee=excluded.ee""",
        batch,
    )
    db.commit()
    batch.clear()


if __name__ == "__main__":
    main()
