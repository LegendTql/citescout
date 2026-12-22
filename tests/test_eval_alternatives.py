import pytest

from citescout.evaluation.alternatives import (
    AltRow,
    alt_counts,
    alt_report,
    classify,
    preference_flags,
)
from citescout.index.db import connect, title_key


@pytest.fixture
def db(tmp_path):
    return connect(tmp_path / "a.sqlite")


def _paper(db, key, year=2020, tier=None, cited_by=0):
    cur = db.execute(
        "INSERT INTO papers (dblp_key, title, norm_title, year, ccf_tier, cited_by, "
        "main_track, non_paper) VALUES (?,?,?,?,?,?,1,0)",
        (key, key, title_key(key), year, tier, cited_by),
    )
    return cur.lastrowid


def _cite(db, citing, paper=None, oa=None):
    db.execute(
        "INSERT INTO refs (citing, cited_openalex, cited_paper, src) VALUES (?,?,?,'t')",
        (citing, oa, paper),
    )


@pytest.fixture
def graph(db):
    # gold G; L cites G (linked); C is co-cited with G by three papers; O unrelated
    g, lnk, co, other = (_paper(db, k) for k in ("g", "l", "c", "o"))
    citers = [_paper(db, f"z{i}") for i in range(3)]
    _cite(db, lnk, paper=g)
    for z in citers:
        _cite(db, z, paper=g)
        _cite(db, z, paper=co)
    _cite(db, citers[0], oa="W1")  # external work co-cited once only
    db.commit()
    return {"g": f"p:{g}", "l": f"p:{lnk}", "c": f"p:{co}", "o": f"p:{other}"}


def test_classify_author_linked_cocited_other(db, graph):
    gold = [{graph["g"]}]
    assert classify(graph["g"], gold, db) == "author"
    assert classify(graph["l"], gold, db) == "linked"
    assert classify(graph["c"], gold, db) == "co_cited"
    assert classify(graph["o"], gold, db) == "other"
    assert classify("x:W1", gold, db) == "other"  # co-cited once < min_co


def test_classify_linked_in_the_other_direction(db, graph):
    # the recommendation is cited by the gold
    assert classify(graph["g"], [{graph["l"]}], db) == "linked"


def test_classify_min_co_threshold(db, graph):
    assert classify(graph["c"], [{graph["g"]}], db, min_co=4) == "other"


def test_preference_flags(db):
    new_a = _paper(db, "n", year=2024, tier="A", cited_by=50)
    old_b = _paper(db, "b", year=2012, tier="B", cited_by=100)
    f = preference_flags(f"p:{new_a}", db, 2026)
    assert f == {"ccf_a": True, "recent": True, "high_cited": True}
    f = preference_flags(f"p:{old_b}", db, 2026)
    assert f == {"ccf_a": False, "recent": False, "high_cited": False}  # 100/14 < 20
    assert preference_flags("x:W9", db, 2026) == {
        "ccf_a": False,
        "recent": False,
        "high_cited": False,
    }


def test_alt_counts_and_report(db, graph):
    rows = [
        AltRow(
            item="s1",
            shown=[graph["g"], graph["l"], graph["c"], graph["o"]],
            gold=[{graph["g"]}],
            cutoff_year=2026,
        )
    ]
    c = alt_counts(rows, db)
    assert (c.shown, c.author, c.linked, c.co_cited, c.other) == (4, 1, 1, 1, 1)
    assert c.gold == 1 and c.gold_found == 1
    text = alt_report(rows, db, title="toy")
    assert "Reasonable alternatives" in text and "toy" in text


def test_run_metrics_and_report(db, graph):
    from citescout.evaluation.alternatives import compare_report, run_metrics

    def spot(sid, shown, seconds=10):
        return {
            "spot_id": sid,
            "gold_nodes": [[graph["g"]]],
            "tokens": 1000,
            "seconds": seconds,
            "cands": [{"rec": {"node": n}} for n in shown],
        }

    a = run_metrics(
        "before",
        [spot("s1", [graph["o"], graph["g"]]), spot("s2", [graph["o"]])],
        {},
        db,
    )
    b = run_metrics(
        "after",
        [spot("s1", [graph["g"]]), spot("s2", [graph["l"], graph["g"]])],
        {},
        db,
    )
    assert (a.found, a.at5, a.spots_hit, a.mrr) == (1, 1, 1, 0.25)
    assert (b.found, b.spots_hit, b.mrr) == (2, 2, 0.75)
    text = compare_report([a, b], 0.5)
    assert "| Author citations found (any shown) | 1 (50%) | 2 (100%) |" in text
    assert "| Spots better / worse than before | — | 1 / 0 |" in text
    assert "| MRR (first author citation) | 0.250 | 0.750 |" in text
