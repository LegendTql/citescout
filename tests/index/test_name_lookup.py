from datetime import date

import pytest

from citescout.index import SearchFilters
from citescout.index.db import connect
from citescout.index.fts import build_fts
from citescout.index.graph import compute_scores
from citescout.index.search import LocalIndex


def _add(db, pid, title, abstract=None, tier="ccf", track=1, year=2020):
    db.execute(
        "INSERT INTO papers(id, dblp_key, title, norm_title, abstract, venue_abbr,"
        " ccf_tier, kind, year, main_track, non_paper, tier)"
        " VALUES (?,?,?,?,?,'V','A','conference',?,?,0,?)",
        (pid, f"k{pid}", title, title.lower(), abstract, year, track, tier),
    )


@pytest.fixture
def idx(tmp_path):
    db = connect(tmp_path / "n.sqlite")
    _add(db, 1, "Frobnitz: a fast store", "about storage")
    _add(db, 2, "Frobnitz revisited", "again")
    _add(db, 3, "A study of caches", "we extend Frobnitz with tiers")
    _add(db, 4, "Frob nitz split words", "frob then nitz")  # not the phrase
    _add(db, 5, "Frobnitz workshop paper", "x", tier="preprint", track=0)
    _add(db, 6, "Frobnitz in 1999", "old", year=1999)
    # paper 2 is cited more than paper 1 -> ranks first among title hits
    for citing in (3, 4):
        db.execute(
            "INSERT INTO refs (citing, cited_paper, src) VALUES (?,2,'openalex')",
            (citing,),
        )
    db.commit()
    compute_scores(db)
    build_fts(db, ["preprint"])
    db.close()
    i = LocalIndex(tmp_path / "n.sqlite", None)
    yield i
    i.close()


def test_name_lookup_title_before_abstract_and_phrase_only(idx):
    hits = idx.name_lookup("Frobnitz", k=10)
    nodes = [h.node for h in hits]
    assert nodes[:3] == ["p:2", "p:1", "p:6"] or nodes[:3] == ["p:2", "p:6", "p:1"]
    assert nodes[-1] == "p:3"  # abstract-only after every title hit
    assert "p:4" not in nodes  # words apart: not the phrase
    assert "p:5" not in nodes  # preprint tier not enabled
    assert idx.name_lookup("Frobnitz", k=2)[0].node == "p:2"
    assert len(idx.name_lookup("Frobnitz", k=2)) == 2


def test_name_lookup_short_empty_tiers_filters(idx):
    assert idx.name_lookup("F") == []
    assert idx.name_lookup("  ") == []
    assert idx.name_lookup('"; DROP') == []
    assert "p:5" in [
        h.node for h in idx.name_lookup("Frobnitz", extra_tiers=["preprint"])
    ]
    f = SearchFilters(published_before=date(2010, 1, 1))
    assert [h.node for h in idx.name_lookup("Frobnitz", filters=f)] == ["p:6"]


def test_name_lookup_skips_non_papers(tmp_path):
    db = connect(tmp_path / "np.sqlite")
    _add(db, 1, "Frobnitz front matter")
    _add(db, 2, "Frobnitz real")
    db.execute("UPDATE papers SET non_paper = 1 WHERE id = 1")
    db.commit()
    build_fts(db)
    db.close()
    i = LocalIndex(tmp_path / "np.sqlite", None)
    assert [h.node for h in i.name_lookup("Frobnitz", k=1)] == ["p:2"]
    i.close()
