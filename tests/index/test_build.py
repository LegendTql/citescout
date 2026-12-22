import json
from pathlib import Path

import pytest

from citescout.index.build import build_from_dblp, load_venues, pick_venue
from citescout.index.db import connect, title_key

FIX = Path(__file__).parent.parent / "fixtures" / "dblp"
CCF = Path(__file__).parent.parent.parent / "src" / "citescout" / "data"


@pytest.fixture
def built(tmp_path):
    db = connect(tmp_path / "i.sqlite")
    stats = build_from_dblp(FIX, db, [CCF / "ccf.csv", CCF / "ccf_extra.csv"])
    return db, stats


def _row(db, key):
    return db.execute("SELECT * FROM papers WHERE dblp_key=?", (key,)).fetchone()


def test_build_counts(built):
    db, stats = built
    assert stats.papers == 7
    assert db.execute("SELECT count(*) FROM papers").fetchone()[0] == 7
    assert stats.venues == len(load_venues([CCF / "ccf.csv", CCF / "ccf_extra.csv"]))
    assert stats.removed == 0
    assert db.execute("SELECT v FROM meta WHERE k='dblp_built'").fetchone()


def test_main_track_and_workshops(built):
    db, _ = built
    assert _row(db, "conf/sosp/BBB19")["main_track"] == 1
    assert _row(db, "conf/sosp/CCC19")["main_track"] == 0
    assert _row(db, "conf/fast/AAA17")["main_track"] == 1


def test_stream_picks_venue(built):
    db, _ = built
    asia = _row(db, "conf/ccs/EEE21")
    assert (asia["venue_abbr"], asia["ccf_tier"], asia["main_track"]) == (
        "AsiaCCS",
        "C",
        1,
    )
    assert _row(db, "conf/ccs/DDD20")["ccf_tier"] == "A"
    assert (
        pick_venue([{"abbr": "CCS"}, {"abbr": "AsiaCCS"}], "asiaccs")["abbr"]
        == "AsiaCCS"
    )


def test_non_paper_flag(built):
    db, _ = built
    assert _row(db, "journals/tos/FFF22")["non_paper"] == 1
    assert _row(db, "conf/sosp/BBB19")["non_paper"] == 0


def test_doi_from_ee_and_authors_cleaned(built):
    db, _ = built
    r = _row(db, "conf/ccs/DDD20")
    assert r["doi"] == "10.1145/3372297.3417000"
    assert json.loads(r["authors"]) == ["Xiangqun Zhang", "Dee Moe"]
    assert _row(db, "conf/fast/AAA17")["doi"] is None
    assert _row(db, "conf/fast/AAA17")["title"] == "Caching über Flash"


def test_rebuild_keeps_enrichment(built, tmp_path):
    db, _ = built
    db.execute("UPDATE papers SET abstract='x' WHERE dblp_key='conf/sosp/BBB19'")
    db.execute(
        "INSERT INTO papers (dblp_key, title, norm_title) VALUES ('conf/gone/X1','G','g')"
    )
    db.commit()
    stats = build_from_dblp(FIX, db, [CCF / "ccf.csv", CCF / "ccf_extra.csv"])
    assert _row(db, "conf/sosp/BBB19")["abstract"] == "x"
    assert stats.removed == 1
    assert _row(db, "conf/gone/X1") is None


def test_norm_title_uses_title_key(built):
    db, _ = built
    r = _row(db, "conf/fast/GGG18")
    assert r["title"] == 'M{\\"u}ller & caches'
    assert r["norm_title"] == title_key(r["title"]) == "mullercaches"


def test_recompute_title_keys(built):
    from citescout.index.build import recompute_title_keys

    db, _ = built
    db.execute("UPDATE papers SET norm_title='stale'")
    db.commit()
    assert recompute_title_keys(db) == 7
    r = _row(db, "conf/fast/GGG18")
    assert r["norm_title"] == "mullercaches"


def test_cwd_restored(built):
    import os

    assert Path(os.getcwd()) != FIX
