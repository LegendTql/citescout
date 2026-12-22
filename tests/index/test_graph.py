import pytest

from citescout.index.db import connect, title_key
from citescout.index.graph import co_cited, compute_scores, neighbors, node_to_paper


@pytest.fixture
def db(tmp_path):
    return connect(tmp_path / "g.sqlite")


def _paper(db, key, main_track=1, non_paper=0):
    cur = db.execute(
        "INSERT INTO papers (dblp_key, title, norm_title, year, main_track, non_paper) "
        "VALUES (?,?,?,2020,?,?)",
        (key, key, title_key(key), main_track, non_paper),
    )
    return cur.lastrowid


def _cite(db, citing, paper=None, oa=None):
    db.execute(
        "INSERT INTO refs (citing, cited_openalex, cited_paper, src) VALUES (?,?,?,'openalex')",
        (citing, oa, paper),
    )


@pytest.fixture
def toy(db):
    ids = [_paper(db, f"p{i}") for i in range(1, 6)]
    db.execute(
        "INSERT INTO external_works (openalex_id, title, year, venue, doi, cited_by, abstract) "
        "VALUES ('W9','Belady',1966,'IBM Sys J','10.1/b',500,'OPT')"
    )
    p1, p2, p3, p4, p5 = ids
    for p in (p1, p2, p3):
        _cite(db, p, oa="W9")
    _cite(db, p1, paper=p4)
    _cite(db, p2, paper=p4)
    _cite(db, p4, paper=p5)
    db.commit()
    return ids


def test_in_field_cites_and_pagerank(db, toy):
    n = compute_scores(db)
    assert n == 6
    sc = {r[0]: (r[1], r[2]) for r in db.execute("SELECT * FROM node_scores")}
    assert sc["x:W9"][0] == 3
    assert sc[f"p:{toy[3]}"][0] == 2
    assert sc["x:W9"][1] == max(v[1] for v in sc.values())
    assert sum(v[1] for v in sc.values()) == pytest.approx(1.0, abs=1e-6)


def test_neighbors_directions(db, toy):
    p1, p2, p3, p4, p5 = toy
    compute_scores(db)
    assert neighbors(db, f"p:{p1}", "refs", 10) == ["x:W9", f"p:{p4}"]
    assert neighbors(db, f"p:{p1}", "refs", 1) == ["x:W9"]
    assert set(neighbors(db, "x:W9", "cited_by", 10)) == {
        f"p:{p}" for p in (p1, p2, p3)
    }
    assert neighbors(db, f"p:{p5}", "cited_by", 10) == [f"p:{p4}"]
    assert neighbors(db, "x:W9", "refs", 10) == []


def test_co_cited_finds_common_reference(db, toy):
    p1, p2, p3, *_ = toy
    assert co_cited(db, [f"p:{p1}", f"p:{p2}", f"p:{p3}"], k=1) == [("x:W9", 3)]
    got = co_cited(db, [f"p:{p1}", f"p:{p2}"], k=5, exclude={"x:W9"})
    assert got == [(f"p:{toy[3]}", 2)]


def test_workshop_papers_do_not_count(db, toy):
    w = _paper(db, "ws", main_track=0)
    e = _paper(db, "ed", non_paper=1)
    _cite(db, w, oa="W9")
    _cite(db, e, oa="W9")
    db.commit()
    compute_scores(db)
    assert (
        db.execute(
            "SELECT in_field_cites FROM node_scores WHERE node='x:W9'"
        ).fetchone()[0]
        == 3
    )
    assert "x:W9" not in neighbors(db, f"p:{w}", "refs", 5)


def test_node_to_paper_external(db, toy):
    p = node_to_paper(db, "x:W9")
    assert p.source == "external"
    assert (p.openalex_id, p.title, p.year, p.venue, p.doi) == (
        "W9",
        "Belady",
        1966,
        "IBM Sys J",
        "10.1/b",
    )
    assert (p.citation_count, p.abstract) == (500, "OPT")
    q = node_to_paper(db, f"p:{toy[0]}")
    assert q.source == "index" and q.index_id == toy[0]
    assert node_to_paper(db, "x:nope") is None


# --- I1: filters and exclusions in graph lookups ----------------------------------


def _fpaper(db, key, year, pub=None, tier="A", area="arch"):
    cur = db.execute(
        "INSERT INTO papers (dblp_key, title, norm_title, year, pub_date, ccf_tier, area,"
        " main_track, non_paper) VALUES (?,?,?,?,?,?,?,1,0)",
        (key, key, title_key(key), year, pub, tier, area),
    )
    return cur.lastrowid


@pytest.fixture
def dated(db):
    """early (2018) and late (2022) both cite target T, index paper X and external W9."""
    t = _fpaper(db, "target", 2016, "2016-03-01")
    x = _fpaper(db, "xpaper", 2015, tier="B", area="db")
    early = _fpaper(db, "early", 2018, "2018-05-01")
    late = _fpaper(db, "late", 2022, "2022-01-10")
    db.execute(
        "INSERT INTO external_works (openalex_id, title, year) VALUES ('W9','Belady',1966)"
    )
    for c in (early, late):
        _cite(db, c, paper=t)
        _cite(db, c, paper=x)
        _cite(db, c, oa="W9")
    db.commit()
    compute_scores(db)
    return {"t": t, "x": x, "early": early, "late": late}


def test_neighbors_cited_by_respects_published_before(db, dated):
    from datetime import date

    from citescout.index import SearchFilters

    t = f"p:{dated['t']}"
    both = {f"p:{dated['early']}", f"p:{dated['late']}"}
    assert set(neighbors(db, t, "cited_by", 10)) == both
    f = SearchFilters(published_before=date(2020, 1, 1))
    assert neighbors(db, t, "cited_by", 10, filters=f) == [f"p:{dated['early']}"]
    assert neighbors(db, "x:W9", "cited_by", 10, filters=f) == [f"p:{dated['early']}"]


def test_neighbors_refs_filters_and_exclude(db, dated):
    from citescout.index import SearchFilters

    e = f"p:{dated['early']}"
    t, x = f"p:{dated['t']}", f"p:{dated['x']}"
    assert set(neighbors(db, e, "refs", 10)) == {t, x, "x:W9"}
    # year filter applies to external works through external_works.year
    assert set(neighbors(db, e, "refs", 10, filters=SearchFilters(year_min=2000))) == {
        t,
        x,
    }
    # tier/area filters drop external works (they have neither)
    assert neighbors(db, e, "refs", 10, filters=SearchFilters(tiers=["A"])) == [t]
    assert neighbors(db, e, "refs", 10, filters=SearchFilters(areas=["db"])) == [x]
    # LIMIT applies after exclusion
    got = neighbors(db, e, "refs", 1, exclude={"x:W9", t})
    assert got == [x]


def test_co_cited_published_before_and_exclude(db, dated):
    from datetime import date

    from citescout.index import SearchFilters

    seeds = [f"p:{dated['early']}", f"p:{dated['late']}"]
    full = dict(co_cited(db, seeds, 10))
    assert set(full.values()) == {2}
    f = SearchFilters(published_before=date(2020, 1, 1))
    assert set(dict(co_cited(db, seeds, 10, filters=f)).values()) == {1}
    # LIMIT after exclusion, in SQL
    top = co_cited(db, seeds, 1, exclude={"x:W9", f"p:{dated['t']}"})
    assert top == [(f"p:{dated['x']}", 2)]
    assert co_cited(db, seeds, 10, filters=SearchFilters(year_max=2000)) == [
        ("x:W9", 2)
    ]


def test_co_cited_ignores_external_inputs(db, dated):
    """M4: only p: nodes cite anything; x: inputs are ignored."""
    e = f"p:{dated['early']}"
    assert co_cited(db, ["x:W9", e], 10) == co_cited(db, [e], 10)
    assert co_cited(db, ["x:W9"], 10) == []


def test_node_of():
    from citescout.index.graph import node_of
    from citescout.models import Paper

    assert node_of(Paper(title="a", index_id=7, openalex_id="W1")) == "p:7"
    assert node_of(Paper(title="b", openalex_id="W1")) == "x:W1"
    assert node_of(Paper(title="c")) is None


def test_pool_votes_counts_voters_citing_each_candidate(db, toy):
    from citescout.index.graph import pool_votes

    p1, p2, p3, p4, p5 = toy
    voters = [f"p:{p1}", f"p:{p2}", f"p:{p3}"]
    got = pool_votes(db, voters, ["x:W9", f"p:{p4}", f"p:{p5}"])
    assert got == {"x:W9": 3, f"p:{p4}": 2}  # p5 is cited only by p4, not a voter
    assert pool_votes(db, ["x:W9"], ["x:W9"]) == {}  # external works cite nothing
    assert pool_votes(db, voters, []) == {}
