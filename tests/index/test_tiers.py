import asyncio
import sqlite3

import numpy as np
import pytest

from citescout.config import Settings, effective_tiers
from citescout.evaluation.runner import PRESETS
from citescout.index.db import SCHEMA, connect, ensure_schema, searchable_sql
from citescout.index.fts import build_fts, search_fts
from citescout.index.search import LocalIndex, _allowed_ids
from citescout.index.vectors import _save, embed_papers

ALL = ["workshop", "preprint"]


def _add(db, pid, title, track, tier, non_paper=0, ccf="A"):
    db.execute(
        "INSERT INTO papers(id, dblp_key, title, norm_title, venue_abbr, ccf_tier,"
        " kind, year, main_track, non_paper, tier) VALUES (?,?,?,?,?,?,?,2020,?,?,?)",
        (
            pid,
            f"k{pid}",
            title,
            title.lower(),
            "V",
            ccf,
            "conference",
            track,
            non_paper,
            tier,
        ),
    )


@pytest.fixture
def db(tmp_path):
    d = connect(tmp_path / "p.sqlite")
    _add(d, 1, "gamma ccf paper", 1, "ccf")
    _add(d, 2, "gamma workshop paper", 0, "workshop", ccf=None)
    _add(d, 3, "gamma preprint paper quokka", 0, "preprint", ccf=None)
    _add(d, 4, "gamma colocated paper", 0, None)
    _add(d, 5, "gamma editorial", 1, "ccf", non_paper=1)
    d.commit()
    build_fts(d, ALL)
    return d


def test_migration_sets_ccf_tier(tmp_path):
    raw = sqlite3.connect(tmp_path / "old.sqlite")
    raw.execute(
        "CREATE TABLE papers (id INTEGER PRIMARY KEY, dblp_key TEXT UNIQUE NOT NULL,"
        " title TEXT NOT NULL, norm_title TEXT NOT NULL, main_track INTEGER)"
    )
    raw.executemany(
        "INSERT INTO papers VALUES (?,?,?,?,?)",
        [(1, "a", "t", "t", 1), (2, "b", "t2", "t2", 0)],
    )
    raw.commit()
    ensure_schema(raw)
    assert dict(raw.execute("SELECT id, tier FROM papers")) == {1: "ccf", 2: None}


def test_searchable_sql_variants():
    assert searchable_sql() == ("main_track = 1", [])
    assert searchable_sql("p") == ("p.main_track = 1", [])
    assert searchable_sql("p", ["workshop", "preprint"]) == (
        "(p.main_track = 1 OR p.tier IN (?,?))",
        ["workshop", "preprint"],
    )


def test_no_extra_tiers_equals_old_scope(db):
    assert {h[0] for h in search_fts(db, "gamma", 10)} == {1}
    assert {h[0] for h in search_fts(db, "gamma", 10, None, ALL)} == {1, 2, 3}
    assert _allowed_ids(db, None, []).tolist() == [1]
    assert _allowed_ids(db, None, ["workshop"]).tolist() == [1, 2]
    assert _allowed_ids(db, None, ALL) is None


def test_embed_selection_and_order(db, tmp_path):
    class Emb:
        def __init__(self):
            self.seen = []

        async def embed(self, texts):
            self.seen += texts
            return [[1.0, 0.0] for _ in texts]

    for extra, want in (
        ([], ["ccf"]),
        (ALL, ["ccf", "workshop", "preprint"]),
    ):
        emb = Emb()
        asyncio.run(
            embed_papers(db, emb, tmp_path / f"v{len(extra)}", extra_tiers=extra)
        )
        assert [t.split()[1] for t in emb.seen] == want


def test_preprint_found_only_when_enabled(db, tmp_path):
    path = tmp_path / "p.sqlite"
    db.close()
    for extra, found in ((ALL, True), ([], False)):
        with LocalIndex(path, None, extra_tiers=extra) as idx:
            hits = idx.hybrid_search("quokka", None, 5)
            assert ("p:3" in [h.node for h in hits]) is found


def test_preprint_masked_in_vectors(db, tmp_path):
    d = tmp_path / "vec"
    d.mkdir()
    np.save(d / "ids_000000.npy", np.array([3, 1], dtype=np.int64))
    _save(d / "vec_000000.npy", np.array([[1.0, 0.0], [0.5, 0.5]], dtype=np.float32))
    path = tmp_path / "p.sqlite"
    db.close()
    for extra, want in ((ALL, {"p:3", "p:1"}), ([], {"p:1"})):
        with LocalIndex(path, d, extra_tiers=extra) as idx:
            hits = idx.hybrid_search("zzz", [1.0, 0.0], 5)
            assert {h.node for h in hits} == want


def test_colocated_workshop_never_searchable(db, tmp_path):
    assert 4 not in {h[0] for h in search_fts(db, "gamma", 10, None, ALL)}
    assert 4 not in _allowed_ids(db, None, ["workshop"]).tolist()
    assert "colocated" not in searchable_sql("", ALL)[0]


def test_ccfonly_presets():
    assert PRESETS["A6-ccfonly"] == ("pipeline", {"use_extra_tiers": False})
    assert PRESETS["B-agent-ccfonly"] == ("agent", {"use_extra_tiers": False})


def test_effective_tiers():
    s = Settings()
    assert effective_tiers(s) == ALL
    s.ablation.use_extra_tiers = False
    assert effective_tiers(s) == []


def _graph_db(tmp_path):
    d = connect(tmp_path / "g.sqlite")
    _add(d, 1, "citing one", 1, "ccf")
    _add(d, 2, "citing two", 1, "ccf")
    _add(d, 3, "cited preprint", 0, "preprint", ccf=None)
    _add(d, 4, "cited workshop", 0, "workshop", ccf=None)
    for citing in (1, 2):
        for cited in (3, 4):
            d.execute(
                "INSERT INTO refs (citing, cited_paper, src) VALUES (?,?,'openalex')",
                (citing, cited),
            )
    d.commit()
    d.close()
    return tmp_path / "g.sqlite"


def test_neighbors_hide_preprint_when_tiers_off(tmp_path):
    path = _graph_db(tmp_path)
    with LocalIndex(path, None, extra_tiers=[]) as idx:
        assert idx.neighbors("p:1", "refs", 10) == []


def test_neighbors_show_preprint_when_enabled(tmp_path):
    path = _graph_db(tmp_path)
    with LocalIndex(path, None, extra_tiers=ALL) as idx:
        assert sorted(idx.neighbors("p:1", "refs", 10)) == ["p:3", "p:4"]
    with LocalIndex(path, None, extra_tiers=["preprint"]) as idx:
        assert idx.neighbors("p:1", "refs", 10) == ["p:3"]


def test_co_cited_hides_workshop_when_tiers_off(tmp_path):
    path = _graph_db(tmp_path)
    with LocalIndex(path, None, extra_tiers=[]) as idx:
        assert idx.co_cited(["p:1", "p:2"], 10) == []
    with LocalIndex(path, None, extra_tiers=ALL) as idx:
        assert dict(idx.co_cited(["p:1", "p:2"], 10)) == {"p:3": 2, "p:4": 2}


def test_unmigrated_db_searches_without_tiers(tmp_path, caplog):
    path = tmp_path / "old.sqlite"
    raw = sqlite3.connect(path)
    old = SCHEMA.replace("norm_tail     TEXT,", "norm_tail     TEXT").replace(
        "    tier          TEXT               -- ccf | workshop | preprint (NULL = co-located, never searchable)\n",
        "",
    )
    old = "\n".join(ln for ln in old.splitlines() if "papers_tier" not in ln)
    raw.executescript(old)
    raw.execute(
        "INSERT INTO papers(id, dblp_key, title, norm_title, main_track, non_paper)"
        " VALUES (1,'a','zebra paper','zebra paper',1,0)"
    )
    raw.execute(
        "CREATE VIRTUAL TABLE papers_fts USING fts5(title, abstract, venue_abbr,"
        " content='papers', content_rowid='id')"
    )
    raw.execute("INSERT INTO papers_fts(rowid, title) VALUES (1, 'zebra paper')")
    raw.commit()
    raw.close()
    with caplog.at_level("WARNING"), LocalIndex(path, None, extra_tiers=ALL) as idx:
        assert idx.extra_tiers == ()
        assert [h.node for h in idx.hybrid_search("zebra", None, 5)] == ["p:1"]
        assert _allowed_ids(idx.db, None, idx.extra_tiers) is None
    assert sum("no tier column" in r.message for r in caplog.records) == 1


def test_graph_tiers_per_call(tmp_path):
    d = connect(tmp_path / "g.sqlite")
    _add(d, 1, "citing ccf paper", 1, "ccf")
    _add(d, 2, "cited ccf paper", 1, "ccf")
    _add(d, 3, "cited preprint paper", 0, "preprint", ccf=None)
    for cited in (2, 3):
        d.execute(
            "INSERT INTO refs (citing, cited_paper, src) VALUES (1, ?, 'openalex')",
            (cited,),
        )
    d.commit()
    d.close()
    with LocalIndex(tmp_path / "g.sqlite", None, extra_tiers=ALL) as idx:
        assert set(idx.neighbors("p:1", "refs", 10)) == {"p:2", "p:3"}
        assert idx.neighbors("p:1", "refs", 10, extra_tiers=()) == ["p:2"]
        assert {n for n, _ in idx.co_cited(["p:1"], 10)} == {"p:2", "p:3"}
        assert [n for n, _ in idx.co_cited(["p:1"], 10, extra_tiers=())] == ["p:2"]
