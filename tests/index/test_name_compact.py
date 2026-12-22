"""T3: hyphen- and space-insensitive name matching (L-Eval / Leval, TinyLFU /
Tiny-LFU / Tiny LFU, RocksDB / Rocks DB)."""

import json

import pytest
from fakes import FakeEmbedder

from citescout.agent.tools import Toolbox
from citescout.index.contexts import SqliteContextIndex, _store
from citescout.index.db import connect, title_key
from citescout.index.fts import build_fts
from citescout.index.graph import compute_scores
from citescout.index.grobid import RawContext
from citescout.index.search import LocalIndex
from citescout.models import Paper
from citescout.names import compact, compact_run, compact_variants
from citescout.pipeline.slot_run import _evidence
from citescout.pipeline.things import EmptyContextIndex, resolve_thing
from citescout.slot_models import CiteSlot

TITLES = {
    1: "L-Eval: Instituting Standardized Evaluation for Long Context Models",
    2: "Tiny-LFU: A Highly Efficient Cache Admission Policy",
    3: "Tiny LFU for Flash Caches",
    4: "TinyLFU: Revisited",
    5: "Rocks DB Internals Explained",
    6: "RocksDB: Evolution of a Key-Value Store",
    7: "A Frobnitz Primer",
    8: "Frob nitz split words",
}


def _build(tmp_path, ids):
    db = connect(tmp_path / "c.sqlite")
    for pid in ids:
        db.execute(
            "INSERT INTO papers(id, dblp_key, title, norm_title, abstract, venue_abbr,"
            " ccf_tier, kind, year, pub_date, authors, main_track, non_paper, tier)"
            " VALUES (?,?,?,?,?,'V','A','conference',2020,'2020-06-01',?,1,0,'ccf')",
            (
                pid,
                f"k{pid}",
                TITLES[pid],
                title_key(TITLES[pid]),
                "x",
                json.dumps(["A B"]),
            ),
        )
    db.commit()
    compute_scores(db)
    build_fts(db)
    db.close()
    return LocalIndex(tmp_path / "c.sqlite", None)


@pytest.fixture
def idx(tmp_path):
    i = _build(tmp_path, TITLES)
    yield i
    i.close()


def test_compact_form():
    assert compact("L-Eval") == compact("Leval") == "leval"
    assert compact("Tiny LFU") == compact("Tiny-LFU") == compact("TinyLFU")
    assert compact("Pelikán DB") == "pelikandb"
    assert compact("  ") == ""


def test_compact_run_needs_whole_words_of_the_text():
    assert compact_run("Leval", "L-Eval: Instituting evaluation")
    assert compact_run("RocksDB", "The Rocks DB internals")
    assert compact_run("Tiny-LFU", "TinyLFU revisited")
    assert not compact_run("raft", "Craftsmanship in code")  # not inside a word
    assert not compact_run("", "anything")


def test_compact_variants_exclude_the_plain_phrase():
    v = compact_variants("Tiny-LFU")
    assert "tinylfu" in v and "tiny lfu" not in v
    assert "l eval" in compact_variants("Leval")
    assert "rocks db" in compact_variants("RocksDB")
    assert compact_variants("x") == []


@pytest.mark.parametrize(
    "name,ids,want",
    [
        ("Leval", [1, 7], {1}),
        ("L-Eval", [1, 7], {1}),
        ("TinyLFU", [2, 3, 7], {2, 3}),  # the camel-case split "tiny lfu"
        ("Tiny-LFU", [4, 7], {4}),  # the joined form "tinylfu"
        ("Tiny LFU", [4, 7], {4}),
        ("RocksDB", [5, 7], {5}),
        ("Rocks DB", [6, 7], {6}),
    ],
)
def test_name_lookup_finds_hyphen_and_space_variants(tmp_path, name, ids, want):
    ix = _build(tmp_path, ids)
    try:
        got = {int(h.node[2:]) for h in ix.name_lookup(name, k=10)}
    finally:
        ix.close()
    assert got == want


def test_name_lookup_variants_only_when_the_phrase_has_no_title_hit(idx):
    # "Frobnitz" has a title hit: the split-words paper is not pulled in
    assert [h.node for h in idx.name_lookup("Frobnitz", k=10)] == ["p:7"]
    # no title hit for the phrase "frob nitz"? it has one (p:8); only that one
    assert [h.node for h in idx.name_lookup("Frob nitz", k=10)] == ["p:8"]


def test_name_lookup_variant_respects_cites_before_and_exclude(idx):
    from datetime import date

    assert idx.name_lookup("Leval", k=10, cites_before=date(2019, 1, 1)) != []
    # the toolbox drops the excluded paper after the variant lookup too
    import asyncio

    tools = Toolbox(idx, FakeEmbedder(), [], None, exclude=frozenset({"p:1"}))
    res = asyncio.run(tools.lookup_name("Leval", k=5))
    assert [c.node for c in res.candidates] == []


def _slot(thing):
    return CiteSlot(
        id="s1",
        anchor_text=thing,
        span=(0, len(thing)),
        attaches_to="name",
        role="use",
        thing=thing,
        form="single",
    )


async def test_resolver_title_head_by_compact_form(tmp_path):
    for name, ids, want in (
        ("Leval", [1, 7], TITLES[1]),
        ("Tiny-LFU", [4, 7], TITLES[4]),
        ("Rocks DB", [6, 7], TITLES[6]),
    ):
        ix = _build(tmp_path, ids)
        try:
            tools = Toolbox(ix, FakeEmbedder(), [], None)
            r = await resolve_thing(
                _slot(name), f"We use {name}.", tools, None, EmptyContextIndex()
            )
        finally:
            ix.close()
        (tmp_path / "c.sqlite").unlink()
        assert r.groups and [p.title for p in r.groups[0].papers] == [want], name


def test_identity_evidence_is_compact_insensitive():
    for name, title in (
        ("Leval", TITLES[1]),
        ("TinyLFU", TITLES[2]),
        ("Tiny LFU", TITLES[4]),
        ("RocksDB", TITLES[5]),
        ("Rocks DB", TITLES[6]),
    ):
        span, depth = _evidence(name, Paper(title=title, year=2020))
        assert span == title and depth == "title", name
    assert _evidence("Leval", Paper(title="Unrelated work", year=2020))[0] == ""


# --- the citation-context index (d) -------------------------------------------------


def _ctx_db(tmp_path, names):
    path = tmp_path / "x.sqlite"
    db = connect(path)
    db.execute(
        "INSERT INTO papers (id, dblp_key, title, norm_title, year) VALUES (1,'c','Citing',"
        "'citing',2020)"
    )
    cited = "A Highly Efficient Cache Admission Policy"
    db.execute(
        "INSERT INTO papers (id, dblp_key, title, norm_title, year) VALUES (2,'t',?,?,2017)",
        (cited, title_key(cited)),
    )
    for name in names:
        _store(
            db,
            1,
            2020,
            [RawContext("", name, True, cited, "ref", None, None, name=name)],
        )
    db.commit()
    db.close()
    return path


@pytest.mark.parametrize(
    "stored,query",
    [
        ("tiny-lfu", "TinyLFU"),
        ("tiny-lfu", "Tiny LFU"),
        ("tinylfu", "Tiny-LFU"),
        ("rocks db", "RocksDB"),
        ("rocksdb", "Rocks DB"),
        ("l-eval", "Leval"),
    ],
)
def test_context_index_compact_equal_is_an_exact_match_not_a_fallback(
    tmp_path, stored, query
):
    path = _ctx_db(tmp_path, [stored])
    got = SqliteContextIndex(path).works_cited_for(query)
    assert [(c.node, c.count, c.fallback) for c in got] == [("p:2", 1, False)]


def test_context_index_variants_work_on_an_index_built_before_compact_keys(tmp_path):
    import sqlite3

    path = _ctx_db(tmp_path, ["tiny-lfu"])
    db = sqlite3.connect(path)
    db.execute("DELETE FROM cite_context_keys WHERE key LIKE '=%'")
    db.commit()
    db.close()
    ix = SqliteContextIndex(path)
    assert [c.fallback for c in ix.works_cited_for("Tiny LFU")] == [False]
    assert [c.fallback for c in ix.works_cited_for("TinyLFU")] == [False]


def test_context_index_last_token_fallback_is_still_never_strong(tmp_path):
    path = _ctx_db(tmp_path, ["open vswitch"])
    got = SqliteContextIndex(path).works_cited_for("vSwitch")
    assert [c.fallback for c in got] == [True]
    assert SqliteContextIndex(path).works_cited_for("Fancy vSwitch") == []
