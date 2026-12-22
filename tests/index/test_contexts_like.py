from datetime import date

from citescout.index.contexts import (
    CITED_LIKE_CONTEXTS,
    CITED_LIKE_K,
    SqliteContextIndex,
    build_context_fts,
    like_query,
)
from citescout.index.db import connect, title_key
from citescout.pipeline.things import EmptyContextIndex


def test_constants():
    assert (CITED_LIKE_K, CITED_LIKE_CONTEXTS) == (20, 200)


def test_like_query_keeps_content_words_only():
    q = like_query(r"Kernel bypass \cite{x} \sysname the networking 42 of")
    assert q == '"kernel" OR "bypass" OR "networking"'
    assert like_query('say "hello" or \\textbf{world}') == '"say" OR "hello" OR "world"'
    assert like_query("the of and") == ""
    assert like_query(r"\cite{a} 12 \sysname") == ""
    assert like_query("") == ""


def test_like_query_distinct_and_longest_first_cap():
    assert like_query("cache cache Cache") == '"cache"'
    q = like_query("aaa bbbbbb cc ddddd eeee fffffff", max_terms=3)
    # the 3 longest, in original order
    assert q == '"bbbbbb" OR "ddddd" OR "fffffff"'
    # ties: first occurrence wins
    assert like_query("aaaa bbbb cccc", max_terms=2) == '"aaaa" OR "bbbb"'


def _add(db, key, title, year, pub_date=None, arxiv=None):
    cur = db.execute(
        "INSERT INTO papers (dblp_key, title, norm_title, year, pub_date, arxiv_id)"
        " VALUES (?,?,?,?,?,?)",
        (key, title, title_key(title), year, pub_date, arxiv),
    )
    return cur.lastrowid


def _db(tmp_path):
    path = tmp_path / "i.sqlite"
    db = connect(path)
    ids = {
        "dpdk": _add(db, "w1", "DPDK Fast Packet Processing", 2014),
        "other": _add(db, "w2", "Some Other Systems Work", 2015),
        "solo": _add(db, "w3", "Cited Once", 2016),
        "a": _add(db, "a", "Citing A", 2018),
        "b": _add(db, "b", "Citing B", 2019),
        "c": _add(db, "c", "Citing C", 2020),
        "late": _add(db, "l", "Citing Late", 2022, pub_date="2022-05-01"),
        "self": _add(db, "s", "Self Paper", 2020, arxiv="2001.00001"),
    }

    def ins(citing, year, anchor, paper=None, page=0):
        db.execute(
            "INSERT INTO cite_contexts (citing, anchor_norm, anchor_raw, name_like,"
            " cited_paper, cited_raw, cited_url, is_page, citing_year)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (citing, anchor.lower(), anchor, 0, paper, "raw", None, page, year),
        )

    ids["ins"] = ins
    return path, db, ids


def _populate(tmp_path):
    path, db, ids = _db(tmp_path)
    ins = ids.pop("ins")
    for k, y in (("a", 2018), ("b", 2019), ("c", 2020)):
        ins(ids[k], y, "kernel bypass networking for fast packets", ids["dpdk"])
    ins(ids["a"], 2018, "kernel bypass networking stacks", ids["other"])
    ins(ids["a"], 2018, "kernel bypass networking stacks", ids["dpdk"])  # same citing
    ins(ids["late"], 2022, "kernel bypass networking", ids["other"])
    ins(ids["self"], 2020, "kernel bypass networking", ids["other"])
    ins(ids["c"], 2020, "kernel bypass networking", ids["solo"])
    ins(ids["a"], 2018, "kernel bypass networking page", None, page=1)
    ins(ids["a"], 2018, "unrelated filesystem journaling", ids["other"])
    db.commit()
    db.close()
    assert build_context_fts(path) == 10
    return path, ids


def test_ranks_many_papers_over_one(tmp_path):
    path, ids = _populate(tmp_path)
    idx = SqliteContextIndex(path)
    got = {g.node: g for g in idx.works_cited_like("kernel bypass networking")}
    dpdk, solo = got[f"p:{ids['dpdk']}"], got[f"p:{ids['solo']}"]
    # three independent papers (paper a's second context of the work counts once)
    assert dpdk.contexts == 3 and solo.contexts == 1
    assert dpdk.score > solo.score > 0
    order = [g.node for g in idx.works_cited_like("kernel bypass networking")]
    assert order.index(dpdk.node) < order.index(solo.node)
    assert dpdk.example.startswith("kernel bypass")


def test_one_context_per_citing_paper(tmp_path):
    path, db, ids = _db(tmp_path)
    ins = ids.pop("ins")
    for _ in range(10):  # one paper citing the work ten times
        ins(ids["a"], 2018, "kernel bypass networking", ids["solo"])
    for k, y in (("a", 2018), ("b", 2019), ("c", 2020)):
        ins(ids[k], y, "kernel bypass networking", ids["dpdk"])
    db.commit()
    db.close()
    build_context_fts(path)
    got = {
        g.node: g
        for g in SqliteContextIndex(path).works_cited_like("kernel bypass networking")
    }
    assert got[f"p:{ids['solo']}"].contexts == 1
    assert got[f"p:{ids['dpdk']}"].score > 2.5 * got[f"p:{ids['solo']}"].score


def test_cutoff_exclude_and_keys(tmp_path):
    path, ids = _populate(tmp_path)
    idx = SqliteContextIndex(path)
    other = f"p:{ids['other']}"
    got = idx.works_cited_like("kernel bypass networking", before=date(2022, 1, 1))
    assert {g.node: g.contexts for g in got}[other] == 2  # a and self, not "late"
    got = idx.works_cited_like("kernel bypass networking", before=date(2020, 1, 1))
    assert {g.node: g.contexts for g in got} == {
        f"p:{ids['dpdk']}": 2,
        other: 1,
    }  # papers dated 2020+ are not read (solo: only cited by 2020)
    # the paper under evaluation cites with the very sentence: not read
    got = idx.works_cited_like(
        "kernel bypass networking", exclude=frozenset({f"p:{ids['self']}"})
    )
    assert {g.node: g.contexts for g in got}[other] == 2
    got = idx.works_cited_like(
        "kernel bypass networking",
        exclude_keys=frozenset({"arxiv:2001.00001"}),
    )
    assert {g.node: g.contexts for g in got}[other] == 2
    # an excluded cited work is not returned
    got = idx.works_cited_like("kernel bypass networking", exclude=frozenset({other}))
    assert other not in [g.node for g in got]


def test_pages_and_unlinked_left_out_and_k(tmp_path):
    path, _ids = _populate(tmp_path)
    idx = SqliteContextIndex(path)
    got = idx.works_cited_like("kernel bypass networking page")
    assert all(g.node.startswith("p:") for g in got)
    assert len(idx.works_cited_like("kernel bypass networking", k=1)) == 1


def test_missing_fts_table_and_empty_query(tmp_path):
    path, db, _ids = _db(tmp_path)
    db.commit()
    db.close()
    idx = SqliteContextIndex(path)
    assert idx.works_cited_like("kernel bypass networking") == []
    assert EmptyContextIndex().works_cited_like("kernel bypass") == []


def test_stop_word_or_latex_only_sentence_returns_empty_without_error(tmp_path):
    path, _ids = _populate(tmp_path)
    idx = SqliteContextIndex(path)
    for text in ("the of and", r"\sysname \cite{x}", "42", ""):
        assert idx.works_cited_like(text) == []


def test_rebuild_is_idempotent(tmp_path):
    path, _ids = _populate(tmp_path)
    assert build_context_fts(path) == 10
