from datetime import date

import pytest

from citescout.index.db import connect, title_key
from citescout.index.graph import in_field_before


@pytest.fixture
def db(tmp_path):
    return connect(tmp_path / "f.sqlite")


def _paper(db, key, pub_date=None, year=2020, main_track=1):
    cur = db.execute(
        "INSERT INTO papers (dblp_key, title, norm_title, year, pub_date, main_track) "
        "VALUES (?,?,?,?,?,?)",
        (key, key, title_key(key), year, pub_date, main_track),
    )
    return cur.lastrowid


def _cite(db, citing, paper=None, oa=None):
    db.execute(
        "INSERT INTO refs (citing, cited_openalex, cited_paper, src) VALUES (?,?,?,'openalex')",
        (citing, oa, paper),
    )


@pytest.fixture
def g(db):
    a = _paper(db, "A")
    b = _paper(db, "B", "2018-05-01", 2018)
    c = _paper(db, "C", "2022-01-01", 2022)
    d = _paper(db, "D", "2017-03-01", 2017)
    e = _paper(db, "E", "2016-03-01", 2016, main_track=0)
    db.execute(
        "INSERT INTO external_works (openalex_id, title, year, venue, doi, cited_by, abstract) "
        "VALUES ('X','Ext',1990,'V','10.1/x',5,'a')"
    )
    for p in (b, c, d, e):
        _cite(db, p, paper=a)
    _cite(db, b, paper=a)  # duplicate refs row: still one citing paper
    _cite(db, b, oa="X")
    _cite(db, c, oa="X")
    db.commit()
    return {"A": a, "B": b, "C": c, "D": d, "E": e}


CUT = date(2020, 1, 1)


def test_in_field_before_counts_only_earlier_citers(db, g):
    got = in_field_before(db, [f"p:{g['A']}", "x:X"], CUT, set())
    assert got == {f"p:{g['A']}": 2, "x:X": 1}


def test_in_field_before_ignores_twins_and_later_citers(db, g):
    got = in_field_before(db, [f"p:{g['A']}", "x:X"], CUT, {f"p:{g['D']}"})
    assert got == {f"p:{g['A']}": 1, "x:X": 1}
    got = in_field_before(db, [f"p:{g['A']}"], CUT, {f"p:{g['B']}", f"p:{g['D']}"})
    assert got[f"p:{g['A']}"] == 0


def test_in_field_before_unknown_node_is_zero(db, g):
    assert in_field_before(db, ["p:999", "x:nope", "bogus"], CUT, set()) == {
        "p:999": 0,
        "x:nope": 0,
        "bogus": 0,
    }
    assert in_field_before(db, [], CUT, set()) == {}
