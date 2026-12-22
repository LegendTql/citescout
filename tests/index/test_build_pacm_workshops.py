from pathlib import Path

import pytest

from citescout.index.build import build_from_dblp, load_venues, pacmpl_venue
from citescout.index.db import connect

FIX = Path(__file__).parent.parent / "fixtures" / "dblp_pacm"
DATA = Path(__file__).parent.parent.parent / "src" / "citescout" / "data"
CSVS = [
    DATA / "ccf.csv",
    DATA / "ccf_extra.csv",
    DATA / "pacm.csv",
    DATA / "workshops.csv",
]


@pytest.fixture
def db(tmp_path):
    d = connect(tmp_path / "i.sqlite")
    build_from_dblp(FIX, d, CSVS)
    return d


def _row(db, key):
    return db.execute("SELECT * FROM papers WHERE dblp_key=?", (key,)).fetchone()


def test_pacmmod_is_sigmod_tier_a_main_track(db):
    r = _row(db, "journals/pacmmod/A24")
    assert (r["venue_abbr"], r["ccf_tier"], r["kind"], r["area"]) == (
        "SIGMOD",
        "A",
        "conference",
        "db",
    )
    assert (r["main_track"], r["tier"]) == (1, "ccf")


def test_pacmpl_split_by_number(db):
    got = {
        k: (r["venue_abbr"], r["ccf_tier"], r["main_track"])
        for k in ("P024", "P124", "P224", "P324")
        for r in [_row(db, f"journals/pacmpl/{k}")]
    }
    assert got == {
        "P024": ("PLDI", "A", 1),
        "P124": ("OOPSLA", "A", 1),
        "P224": ("ICFP", "B", 1),
        "P324": ("PACM PL", "C", 1),
    }
    assert pacmpl_venue("oopsla1")["abbr"] == "OOPSLA"
    assert pacmpl_venue("XYZ") is None and pacmpl_venue(None) is None


def test_workshop_rows_tier_workshop_not_main_track(db):
    r = _row(db, "conf/ebpf/E23")
    assert (r["tier"], r["main_track"], r["kind"], r["ccf_tier"]) == (
        "workshop",
        0,
        "workshop",
        None,
    )
    h = _row(db, "conf/hotos/H23")  # already a CCF venue: stays ccf
    assert (h["tier"], h["main_track"], h["ccf_tier"]) == ("ccf", 1, "B")


def test_prefix_in_both_lists_keeps_ccf_row(tmp_path):
    ws = tmp_path / "w.csv"
    ws.write_text(
        "dblp_prefix,abbr,name,tier,kind,area,aliases\n"
        "conf/hotos,HotOS,HotOS,,workshop,arch,\n"
        "conf/hotos,HotOSW,HotOS W,,workshop,arch,\n"
    )
    v = load_venues([DATA / "ccf.csv", ws])
    assert v["conf/hotos"][0]["tier"] == "B"
    assert [r["abbr"] for r in v["conf/hotos"]] == ["HotOS", "HotOSW"]
    d = connect(tmp_path / "x.sqlite")
    build_from_dblp(FIX, d, [DATA / "ccf.csv", ws])
    assert _row(d, "conf/hotos/H23")["tier"] == "ccf"


def test_unlisted_venue_skipped(db):
    assert _row(db, "conf/zzzz/Z23") is None


def test_rebuild_keeps_preprint_rows(tmp_path):
    d = connect(tmp_path / "i.sqlite")
    build_from_dblp(FIX, d, CSVS)
    d.execute(
        "INSERT INTO papers (dblp_key, type, title, norm_title, tier, main_track) "
        "VALUES ('arxiv:2401.00001','preprint','P','p','preprint',0)"
    )
    d.commit()
    st = build_from_dblp(FIX, d, CSVS)
    assert _row(d, "arxiv:2401.00001") is not None
    assert st.removed == 0


def test_build_csvs_include_pacm_and_lookup_csv_does_not():
    from citescout.index.cli import _ccf_csvs

    names = [p.name for p in _ccf_csvs()]
    assert "pacm.csv" in names
    ccf = (DATA / "ccf.csv").read_text()
    assert "journals/pacmmod" not in ccf and "journals/pomacs" not in ccf


def test_workshops_csv_lists_only_prefixes_absent_from_ccf_lists():
    import csv

    def prefixes(name):
        with open(DATA / name, encoding="utf-8") as f:
            return {r["dblp_prefix"] for r in csv.DictReader(f) if r["dblp_prefix"]}

    ccf = prefixes("ccf.csv") | prefixes("ccf_extra.csv") | prefixes("pacm.csv")
    assert not prefixes("workshops.csv") & ccf
