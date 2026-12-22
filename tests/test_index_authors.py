import json
from datetime import date

import pytest

from citescout.index import SearchFilters
from citescout.index.authors import build_author_index, surname_key
from citescout.index.db import connect
from citescout.index.search import LocalIndex


def _add(db, pid, title, authors, year=2014, cited_by=0, tier="ccf"):
    db.execute(
        "INSERT INTO papers(id, dblp_key, title, norm_title, authors, venue_abbr,"
        " ccf_tier, kind, year, pub_date, main_track, non_paper, tier, cited_by)"
        " VALUES (?,?,?,?,?,'V','A','conference',?,?,1,0,?,?)",
        (
            pid,
            f"k{pid}",
            title,
            title.lower(),
            json.dumps(authors),
            year,
            f"{year}-06-01",
            tier,
            cited_by,
        ),
    )


@pytest.fixture
def path(tmp_path):
    p = tmp_path / "a.sqlite"
    db = connect(p)
    _add(db, 1, "Raft", ["Diego Ongaro", "John Ousterhout"], cited_by=500)
    _add(db, 2, "RAMCloud", ["John Ousterhout", "Mendel Rosenblum"], cited_by=900)
    _add(db, 3, "Raft v2", ["Diego Ongaro", "John Ousterhout"], 2020, cited_by=50)
    _add(db, 4, "Other", ["Ann Wang"], cited_by=5)
    _add(db, 5, "Another", ["Bo Wang", "Cy Wang"], cited_by=7)
    db.commit()
    db.close()
    return p


def test_surname_key():
    assert surname_key("Diego Ongaro") == "ongaro"
    assert surname_key("José Faleiro") == "faleiro"
    assert surname_key("Ousterhout, John") == "ousterhout"
    assert surname_key("") == ""


def test_build_is_incremental(path):
    n = build_author_index(path)
    assert n == 2 + 2 + 2 + 1 + 1  # paper 5 has one distinct surname
    assert build_author_index(path) == 0
    db = connect(path)
    _add(db, 6, "New", ["Zed Wang"])
    db.commit()
    db.close()
    assert build_author_index(path) == 1
    assert build_author_index(path, rebuild=True) == n + 1


def test_by_authors(path):
    build_author_index(path)
    with LocalIndex(path, None) as idx:
        hits = idx.by_authors(["Ongaro", "Ousterhout"])
        assert [h.node for h in hits] == ["p:1", "p:3"]  # cited_by desc, no p:2
        assert [h.node for h in idx.by_authors(["Ousterhout"])] == ["p:2", "p:1", "p:3"]
        assert len(idx.by_authors(["Ousterhout"], k=2)) == 2
        assert idx.by_authors([]) == []
        assert idx.by_authors(["Nobody"]) == []
        f = SearchFilters(published_before=date(2018, 1, 1))
        assert [h.node for h in idx.by_authors(["Ongaro"], filters=f)] == ["p:1"]
        assert [h.node for h in idx.by_authors(["Ongaro"], year_from=2019)] == ["p:3"]
        assert [h.node for h in idx.by_authors(["Ongaro"], year_to=2015)] == ["p:1"]
        assert [h.node for h in idx.by_authors(["Ongaro"], exclude=["p:1"])] == ["p:3"]


def test_by_authors_missing_table(path):
    with LocalIndex(path, None) as idx:
        assert idx.by_authors(["Ongaro"]) == []
