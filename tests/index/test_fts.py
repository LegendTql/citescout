from datetime import date

import pytest

from citescout.index import SearchFilters
from citescout.index.db import connect
from citescout.index.fts import build_fts, fts_query, search_fts


def _add(
    db,
    pid,
    title,
    abstract=None,
    tier="A",
    area="os",
    year=2020,
    pub=None,
    main=1,
    non=0,
):
    db.execute(
        "INSERT INTO papers(id, dblp_key, title, norm_title, abstract, venue_abbr, ccf_tier,"
        " area, year, pub_date, main_track, non_paper) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            pid,
            f"k{pid}",
            title,
            title.lower(),
            abstract,
            "SOSP",
            tier,
            area,
            year,
            pub,
            main,
            non,
        ),
    )


@pytest.fixture
def db(tmp_path):
    d = connect(tmp_path / "p.sqlite")
    _add(d, 1, "FIFO queues are all you need for cache eviction", "Simple.")
    _add(d, 2, "A study of storage", "We discuss cache eviction policies in depth.")
    _add(d, 3, "Title only paper about scheduling", None)
    d.commit()
    return d


def test_search_ranks_title_match_first(db):
    assert build_fts(db) == 3
    hits = search_fts(db, "cache eviction", 10)
    assert [h[0] for h in hits][:2] == [1, 2]
    assert hits[0][1] > hits[1][1]


@pytest.mark.parametrize(
    "q", ["S3-FIFO", '"quoted"', "C++", "key:value", "AND OR NOT", "*", "(", ""]
)
def test_special_characters_never_raise(db, q):
    build_fts(db)
    res = search_fts(db, q, 5)
    if q == "":
        assert res == []
    assert isinstance(res, list)


def test_fts_query_shapes():
    assert fts_query("S3-FIFO") == '"s3 fifo"'
    assert fts_query("the cache eviction") == '"cache" OR "eviction"'
    assert fts_query("AND OR NOT") == ""
    assert fts_query("*(") == ""


def test_title_only_papers_searchable(db):
    build_fts(db)
    assert [h[0] for h in search_fts(db, "scheduling", 5)] == [3]


def test_filters(tmp_path):
    d = connect(tmp_path / "f.sqlite")
    _add(d, 1, "cache alpha", tier="A", area="os", year=2015, pub="2015-03-01")
    _add(d, 2, "cache beta", tier="B", area="db", year=2020, pub="2020-06-01")
    _add(d, 3, "cache gamma", tier="A", area="db", year=2022)
    _add(d, 4, "cache delta", tier="A", area="os", year=2024, pub="2024-01-01")
    _add(d, 5, "cache workshop", main=0)
    _add(d, 6, "cache editorial", non=1)
    d.commit()
    assert build_fts(d) == 4

    def ids(f):
        return {h[0] for h in search_fts(d, "cache", 10, f)}

    assert ids(None) == {1, 2, 3, 4}
    assert ids(SearchFilters(tiers=["B"])) == {2}
    assert ids(SearchFilters(areas=["db"])) == {2, 3}
    assert ids(SearchFilters(year_min=2020, year_max=2022)) == {2, 3}
    assert ids(SearchFilters(published_before=date(2020, 6, 1))) == {1}
    assert ids(SearchFilters(published_before=date(2023, 1, 1))) == {1, 2, 3}


def test_build_fts_idempotent(db):
    assert build_fts(db) == 3
    assert build_fts(db) == 3
    assert len(search_fts(db, "cache", 10)) == 2


def test_missing_fts_table_is_empty_other_errors_raise(tmp_path):
    import sqlite3

    d = connect(tmp_path / "n.sqlite")
    _add(d, 1, "cache")
    d.commit()
    assert search_fts(d, "cache", 5) == []  # FTS never built
    raw = sqlite3.connect(tmp_path / "broken.sqlite")
    raw.execute(
        "CREATE VIRTUAL TABLE papers_fts USING fts5(title, abstract, venue_abbr)"
    )
    with pytest.raises(sqlite3.OperationalError, match="no such table"):
        search_fts(raw, "cache", 5)  # papers table missing: a real error
