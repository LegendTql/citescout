import itertools
import json
from pathlib import Path

import pytest

from citescout.index.db import connect
from citescout.index.enrich_usenix import crawl_usenix, parse_usenix_page

FIX = Path(__file__).parent.parent / "fixtures"
PAGE = (FIX / "usenix_page.html").read_bytes()


def _add(db, key, ee, *, venue="FAST", year=2026):
    db.execute(
        "INSERT INTO papers (dblp_key, title, norm_title, venue_abbr, year, main_track,"
        " non_paper, ee) VALUES (?,?,?,?,?,1,0,?)",
        (key, key, key, venue, year, json.dumps([ee])),
    )
    db.commit()
    return db.execute("SELECT id FROM papers WHERE dblp_key=?", (key,)).fetchone()[0]


@pytest.fixture
def db(tmp_path):
    return connect(tmp_path / "i.sqlite")


def test_parse_usenix_page():
    abstract, pdf = parse_usenix_page(PAGE)
    assert abstract.startswith("Caching is hard at scale.")
    assert "Our evaluation shows" in abstract
    assert pdf == "https://www.usenix.org/system/files/fast26-example.pdf"


def test_crawl_respects_delay_and_commits(db, tmp_path):
    _add(db, "conf/fast/A", "https://www.usenix.org/conference/fast26/presentation/a")
    _add(db, "conf/fast/B", "https://www.usenix.org/conference/fast26/presentation/b")
    events = []
    other = connect(tmp_path / "i.sqlite")

    def get(url):
        events.append(("get", url))
        if url.endswith(".pdf"):
            seen = other.execute(
                "SELECT usenix_status FROM papers WHERE dblp_key='conf/fast/A'"
            ).fetchone()[0]
            events.append(("seen", seen))
            return 200, b"%PDF-1.5 data"
        return 200, PAGE

    stats = crawl_usenix(
        db,
        get,
        tmp_path / "pdfs",
        delay=10.0,
        sleep=lambda s: events.append(("sleep", s)),
    )
    gets = [i for i, e in enumerate(events) if e[0] == "get"]
    assert len(gets) == 4
    for a, b in itertools.pairwise(gets):
        assert any(e[0] == "sleep" and e[1] >= 10.0 for e in events[a:b])
    assert ("seen", "ok") in events  # page row committed before the PDF request
    assert stats.pages == 2 and stats.pdfs == 2
    row = db.execute(
        "SELECT pdf_path, abstract, abstract_src FROM papers WHERE dblp_key='conf/fast/A'"
    ).fetchone()
    assert row["pdf_path"].endswith("conf_fast_A.pdf") and Path(
        row["pdf_path"]
    ).read_bytes().startswith(b"%PDF")
    assert row["abstract_src"] == "usenix"


def test_crawl_direct_pdf_link(db, tmp_path):
    _add(db, "conf/fast/D", "https://www.usenix.org/system/files/fast26-d.pdf")
    urls = []

    def get(url):
        urls.append(url)
        return 200, b"%PDF-1.4"

    crawl_usenix(db, get, tmp_path, sleep=lambda s: None)
    row = db.execute("SELECT usenix_status, pdf_url, pdf_path FROM papers").fetchone()
    assert row["pdf_url"] == "https://www.usenix.org/system/files/fast26-d.pdf"
    assert row["usenix_status"] == "noabstract"
    assert row["pdf_path"].endswith("conf_fast_D.pdf")
    assert urls == [row["pdf_url"]]  # fetched once, as the PDF


def test_crawl_http_error_recorded(db, tmp_path):
    _add(db, "conf/fast/E", "https://www.usenix.org/conference/fast26/presentation/e")
    urls = []

    def get(url):
        urls.append(url)
        return 404, b""

    crawl_usenix(db, get, tmp_path, sleep=lambda s: None)
    row = db.execute("SELECT usenix_status, pdf_path FROM papers").fetchone()
    assert row["usenix_status"] == "http404" and row["pdf_path"] is None
    assert len(urls) == 1


def test_crawl_non_pdf_body_and_order(db, tmp_path):
    _add(db, "conf/x/old", "https://www.usenix.org/c/old", venue="FAST", year=2010)
    _add(
        db,
        "conf/x/sec",
        "https://www.usenix.org/c/sec",
        venue="USENIX Security",
        year=2026,
    )
    _add(db, "conf/x/new", "https://www.usenix.org/c/new", venue="FAST", year=2026)
    urls = []

    def get(url):
        urls.append(url)
        return (200, PAGE) if not url.endswith(".pdf") else (200, b"<html>")

    crawl_usenix(db, get, tmp_path, limit=2, sleep=lambda s: None)
    assert urls[0] == "https://www.usenix.org/c/new"
    assert urls[2] == "https://www.usenix.org/c/old"
    row = db.execute(
        "SELECT pdf_path FROM papers WHERE dblp_key='conf/x/new'"
    ).fetchone()
    assert row["pdf_path"] == "error:200"


def _add_raw(db, key, ee, *, venue, main_track, tier):
    db.execute(
        "INSERT INTO papers (dblp_key, title, norm_title, venue_abbr, year, main_track,"
        " non_paper, tier, ee) VALUES (?,?,?,?,2026,?,0,?,?)",
        (key, key, key, venue, main_track, tier, json.dumps([ee])),
    )
    db.commit()


def test_crawl_selects_workshop_rows(db, tmp_path):
    _add_raw(
        db,
        "conf/hotcloud/W",
        "https://www.usenix.org/conference/hotcloud26/presentation/w",
        venue="HotCloud",
        main_track=0,
        tier="workshop",
    )
    urls = []

    def get(url):
        urls.append(url)
        return (200, PAGE) if not url.endswith(".pdf") else (200, b"%PDF-1.5")

    stats = crawl_usenix(db, get, tmp_path, sleep=lambda s: None)
    assert urls[0].endswith("/presentation/w") and stats.papers == 1
    row = db.execute("SELECT usenix_status FROM papers").fetchone()
    assert row["usenix_status"] == "ok"


def test_crawl_skips_colocated_and_preprint_rows(db, tmp_path):
    for key, tier in (("conf/x/co", None), ("conf/x/pre", "preprint")):
        _add_raw(
            db,
            key,
            "https://www.usenix.org/c/" + key[-2:],
            venue="HotCloud",
            main_track=0,
            tier=tier,
        )
    urls = []
    stats = crawl_usenix(
        db, lambda u: urls.append(u) or (200, PAGE), tmp_path, sleep=lambda s: None
    )
    assert urls == [] and stats.papers == 0
