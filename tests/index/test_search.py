import sqlite3
from datetime import date

import numpy as np
import pytest

from citescout.index import SearchFilters
from citescout.index.db import connect
from citescout.index.fts import build_fts
from citescout.index.search import LocalIndex, snapshot
from citescout.index.vectors import _save


def _add(db, pid, title, abstract=None, area="os"):
    db.execute(
        "INSERT INTO papers(id, dblp_key, title, norm_title, abstract, venue_abbr, ccf_tier,"
        " area, year, main_track, non_paper) VALUES (?,?,?,?,?,'SOSP','A',?,2020,1,0)",
        (pid, f"k{pid}", title, title.lower(), abstract, area),
    )


def _vec_dir(tmp_path, order):
    """Shard whose cosine order for query e0 is `order` (best first)."""
    d = tmp_path / "vec"
    d.mkdir()
    vecs = np.zeros((len(order), 4), dtype=np.float32)
    for i in range(len(order)):
        vecs[i, 0] = 1.0 - 0.1 * i
        vecs[i, 1] = 0.1 * i
    np.save(d / "ids_000000.npy", np.array(order, dtype=np.int64))
    _save(d / "vec_000000.npy", vecs)
    return d


def test_rrf_merges_sources(tmp_path):
    db = connect(tmp_path / "p.sqlite")
    _add(db, 1, "zebra zebra zebra", "zebra")  # FTS rank 1
    _add(db, 2, "zebra", None)  # FTS rank 2
    _add(db, 3, "unrelated vector only")
    _add(db, 4, "other vector only")
    db.commit()
    build_fts(db)
    db.close()
    # vector order: 3, 4, 1 -> paper 1 is 3rd by vectors
    vdir = _vec_dir(tmp_path, [3, 4, 1, 2])
    idx = LocalIndex(tmp_path / "p.sqlite", vdir)
    hits = idx.hybrid_search("zebra", [1.0, 0.0, 0.0, 0.0], k=4)
    by = {h.node: h for h in hits}
    assert by["p:1"].ranks == {"fts": 1, "vec": 3}
    assert by["p:2"].ranks["fts"] == 2
    order = [h.node for h in hits]
    assert order.index("p:1") < order.index("p:2")
    assert by["p:1"].score > by["p:2"].score
    assert by["p:1"].paper.title == "zebra zebra zebra"
    assert by["p:3"].ranks == {"vec": 1}
    assert idx.sources_used == ["fts", "vec"]
    assert by["p:1"].bm25 is not None and by["p:1"].bm25 > by["p:2"].bm25
    assert by["p:3"].bm25 is None
    assert by["p:3"].cosine == pytest.approx(1.0)
    assert by["p:3"].cosine > by["p:1"].cosine
    idx.close()


def test_filters_apply_to_vectors(tmp_path):
    db = connect(tmp_path / "p.sqlite")
    _add(db, 1, "alpha", area="os")
    _add(db, 2, "beta", area="db")
    db.commit()
    build_fts(db)
    db.close()
    idx = LocalIndex(tmp_path / "p.sqlite", _vec_dir(tmp_path, [1, 2]))
    hits = idx.hybrid_search(
        "nomatch", [1.0, 0, 0, 0], k=5, filters=SearchFilters(areas=["db"])
    )
    assert [h.node for h in hits] == ["p:2"]
    idx.close()


def test_fts_only_without_vectors(tmp_path):
    db = connect(tmp_path / "p.sqlite")
    _add(db, 1, "cache eviction policies")
    _add(db, 2, "something else")
    db.commit()
    build_fts(db)
    db.close()
    idx = LocalIndex(tmp_path / "p.sqlite", None)
    assert idx.vectors is None
    assert idx.has_fts and not idx.has_vectors
    with pytest.raises(ValueError, match="no vectors"):
        idx.hybrid_search("cache eviction", [1.0, 0.0], k=5)
    hits = idx.hybrid_search(
        "cache eviction", [1.0, 0.0], k=5, allow_missing_vectors=True
    )
    assert [h.node for h in hits] == ["p:1"]
    assert hits[0].ranks == {"fts": 1}
    assert idx.sources_used == ["fts"]
    assert hits[0].bm25 > 0 and hits[0].cosine is None
    assert idx.get("p:2").title == "something else"
    assert idx.scores("p:1") == (0, 0.0)
    idx.close()


def test_snapshot_copies_consistently(tmp_path):
    path = tmp_path / "p.sqlite"
    db = connect(path)
    _add(db, 1, "one")
    _add(db, 2, "two")
    db.commit()
    writer = connect(path)
    writer.execute("BEGIN IMMEDIATE")
    _add(writer, 3, "uncommitted")  # open write transaction during the snapshot
    vdir = _vec_dir(tmp_path, [1, 2])
    out = snapshot(path, vdir, tmp_path / "snaps", date(2026, 12, 11))
    writer.rollback()
    assert out.name == "20261211"
    snap = sqlite3.connect(out / "papers-20261211.sqlite")
    assert snap.execute("SELECT COUNT(*) FROM papers").fetchone()[0] == 2
    assert snap.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert (out / "vectors" / "ids_000000.npy").is_file()
    snap.close()
    # the snapshot is usable as an index
    LocalIndex(out / "papers-20261211.sqlite", out / "vectors").close()


def test_local_index_is_read_only(tmp_path):
    import os

    import pytest

    db = connect(tmp_path / "p.sqlite")
    _add(db, 1, "cache eviction policies")
    db.commit()
    build_fts(db)
    db.close()
    path = tmp_path / "p.sqlite"
    before = path.read_bytes()
    os.chmod(path, 0o444)
    try:
        idx = LocalIndex(path, None)
        assert [h.node for h in idx.hybrid_search("cache", None, 3)] == ["p:1"]
        with pytest.raises(sqlite3.OperationalError):
            idx.db.execute("DELETE FROM papers")
        idx.close()
    finally:
        os.chmod(path, 0o644)
    assert path.read_bytes() == before


def test_local_index_missing_db_names_path(tmp_path):
    import pytest

    with pytest.raises(FileNotFoundError, match="nope.sqlite"):
        LocalIndex(tmp_path / "nope.sqlite", None)


def test_search_filters_validate_tiers_and_areas():
    import pytest

    SearchFilters(tiers=["A", "B", "C"], areas=["arch", "network", "cross"])
    with pytest.raises(ValueError, match="'D'"):
        SearchFilters(tiers=["A", "D"])
    with pytest.raises(ValueError, match="'os'"):
        SearchFilters(areas=["os"])


def test_local_index_graph_wrappers_take_filters(tmp_path):
    from citescout.index.graph import compute_scores

    db = connect(tmp_path / "p.sqlite")
    _add(db, 1, "target")
    _add(db, 2, "early citer")
    _add(db, 3, "late citer")
    db.execute("UPDATE papers SET year = 2016 WHERE id = 1")
    db.execute("UPDATE papers SET year = 2018, pub_date = '2018-05-01' WHERE id = 2")
    db.execute("UPDATE papers SET year = 2022, pub_date = '2022-05-01' WHERE id = 3")
    for c in (2, 3):
        db.execute(
            "INSERT INTO refs (citing, cited_paper, src) VALUES (?, 1, 'openalex')",
            (c,),
        )
    db.commit()
    compute_scores(db)
    db.close()
    f = SearchFilters(published_before=date(2020, 1, 1))
    with LocalIndex(tmp_path / "p.sqlite", None) as idx:
        assert idx.neighbors("p:1", "cited_by", 5, filters=f) == ["p:2"]
        assert idx.neighbors("p:1", "cited_by", 5, exclude={"p:2"}) == ["p:3"]
        assert idx.co_cited(["p:2", "p:3"], 5) == [("p:1", 2)]
        assert idx.co_cited(["p:2", "p:3"], 5, filters=f) == [("p:1", 1)]
        assert idx.co_cited(["p:2", "p:3"], 5, exclude={"p:1"}) == []


def test_allowed_ids_cached_per_filter_value(tmp_path, monkeypatch):
    from citescout.index import search as smod

    db = connect(tmp_path / "p.sqlite")
    _add(db, 1, "alpha", area="arch")
    _add(db, 2, "beta", area="db")
    db.commit()
    build_fts(db)
    db.close()
    calls = []
    real = smod._allowed_ids

    def counting(db, f, extra_tiers=()):
        calls.append(f)
        return real(db, f, extra_tiers)

    monkeypatch.setattr(smod, "_allowed_ids", counting)
    idx = LocalIndex(tmp_path / "p.sqlite", _vec_dir(tmp_path, [1, 2]))
    q = [1.0, 0, 0, 0]
    for _ in range(3):
        hits = idx.hybrid_search("x", q, 5, filters=SearchFilters(areas=["db"]))
        assert [h.node for h in hits] == ["p:2"]
    assert len(calls) == 1
    idx.hybrid_search("x", q, 5, filters=SearchFilters(areas=["arch"]))
    assert len(calls) == 2
    idx.close()


def test_sources_used_without_fts(tmp_path):
    db = connect(tmp_path / "p.sqlite")
    _add(db, 1, "alpha")
    db.commit()
    db.close()  # no build_fts
    idx = LocalIndex(tmp_path / "p.sqlite", _vec_dir(tmp_path, [1]))
    assert not idx.has_fts and idx.has_vectors
    hits = idx.hybrid_search("alpha", [1.0, 0, 0, 0], 3)
    assert [h.node for h in hits] == ["p:1"] and idx.sources_used == ["vec"]
    assert idx.hybrid_search("alpha", None, 3) == [] and idx.sources_used == []
    idx.close()


def test_concurrent_searches_from_threads(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    from citescout.index.graph import compute_scores

    db = connect(tmp_path / "p.sqlite")
    for i in range(1, 41):
        _add(db, i, f"cache paper {i} eviction", f"abstract {i} cache")
    for i in range(2, 41):
        db.execute(
            "INSERT INTO refs (citing, cited_paper, src) VALUES (?, 1, 'openalex')",
            (i,),
        )
    db.commit()
    build_fts(db)
    compute_scores(db)
    db.close()
    idx = LocalIndex(tmp_path / "p.sqlite", _vec_dir(tmp_path, list(range(1, 41))))
    f = SearchFilters(year_min=2000)

    def work(_):
        out = []
        for _ in range(25):
            hits = idx.hybrid_search("cache eviction", [1.0, 0, 0, 0], 5, filters=f)
            out.append(
                (
                    [h.node for h in hits],
                    idx.neighbors("p:1", "cited_by", 3),
                    idx.get("p:2").title,
                    idx.scores("p:1")[0],
                )
            )
        return out

    expected = work(0)[0]
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(work, range(4)))
    assert all(r == expected for batch in results for r in batch)
    idx.close()


def test_by_doi_uses_the_doi_index(tiny_index, tmp_path):
    w = sqlite3.connect(tmp_path / "t.sqlite")
    w.execute("UPDATE papers SET doi = '10.5/abc' WHERE id = 2")
    w.commit()
    w.close()
    sqls: list[str] = []
    tiny_index.db.set_trace_callback(sqls.append)
    try:
        paper = tiny_index.by_doi("  10.5/ABC ")
        ext = tiny_index.by_doi("10.1/B")
    finally:
        tiny_index.db.set_trace_callback(None)
    assert paper is not None and paper.index_id == 2
    assert ext is not None and ext.title == "Belady OPT"
    q = next(s for s in sqls if "FROM papers" in s)
    plan = " ".join(
        str(r[-1]) for r in tiny_index.db.execute("EXPLAIN QUERY PLAN " + q)
    )
    assert "papers_doi" in plan
    assert not any("lower(doi)" in s for s in sqls)


def test_hybrid_search_runs_in_parallel_threads_with_the_same_results(tiny_index):
    from concurrent.futures import ThreadPoolExecutor

    queries = [
        "page replacement caching",
        "file system journaling",
        "tail latency rpc",
    ] * 4
    alone = [[h.node for h in tiny_index.hybrid_search(q, None, 5)] for q in queries]
    with ThreadPoolExecutor(6) as pool:
        together = list(
            pool.map(
                lambda q: [h.node for h in tiny_index.hybrid_search(q, None, 5)],
                queries,
            )
        )
    assert together == alone
    assert len(tiny_index._readers) >= 2  # several threads had their own connection
    tiny_index.close()
    assert tiny_index._readers == []
