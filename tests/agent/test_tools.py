from datetime import date

from fakes import FakeEmbedder, FakeSource

from citescout.agent.tools import Candidate, CandidateBoard, Toolbox
from citescout.index import SearchFilters
from citescout.index.db import title_key
from citescout.models import Paper


def _box(index, **kw):
    return Toolbox(
        index, FakeEmbedder(), kw.pop("web", []), kw.pop("filters", None), **kw
    )


async def test_search_index_returns_candidates(tiny_index):
    tb = _box(tiny_index)
    r = await tb.search_index("page replacement caching", k=3)
    assert r.candidates[0].node == "p:1"
    assert r.candidates[0].hybrid > 0
    assert tb.calls[-1].tool == "search_index" and tb.calls[-1].returned == len(
        r.candidates
    )


async def test_search_index_respects_filters_and_missing_vectors(tiny_index):
    tb = _box(tiny_index, filters=SearchFilters(year_max=1900))
    assert (await tb.search_index("caching")).candidates == []
    tiny_index.vectors = None
    r = await _box(tiny_index).search_index("page replacement", k=3)
    assert r.candidates and "vectors missing" in r.note


async def test_expand_refs_and_cited_by(tiny_index):
    tb = _box(tiny_index)
    refs = await tb.expand("p:1", "refs")
    assert {c.node for c in refs.candidates} == {"x:W9", "p:5"}
    cited = await tb.expand("x:W9", "cited_by")
    assert {c.node for c in cited.candidates} == {"p:1", "p:2", "p:3", "p:4"}
    ex = _box(tiny_index, exclude={"p:1"})
    assert "p:1" not in {
        c.node for c in (await ex.expand("x:W9", "cited_by")).candidates
    }


async def test_co_cited_counts(tiny_index):
    r = await _box(tiny_index).co_cited(["p:1", "p:2", "p:3"], k=5)
    by = {c.node: c.co_citation for c in r.candidates}
    assert by == {"x:W9": 3, "p:5": 2}


async def test_unknown_node_note_not_raise(tiny_index):
    tb = _box(tiny_index)
    r = await tb.expand("p:999", "refs")
    assert r.candidates == [] and "unknown" in r.note
    assert (await tb.co_cited(["p:999"])).candidates == []


async def test_no_index_note():
    tb = _box(None)
    for r in (
        await tb.search_index("q"),
        await tb.expand("p:1", "refs"),
        await tb.co_cited(["p:1"]),
    ):
        assert r.candidates == [] and "no local index" in r.note


async def test_web_search_failure_note():
    p = Paper(title="Web Paper", doi="10.1/w")
    good = FakeSource("good", {"q": [p]})
    bad = FakeSource("bad", fail=True)
    r = await _box(None, web=[bad, good]).web_search("q")
    assert [c.node for c in r.candidates] == ["w:doi:10.1/w"]
    assert r.candidates[0].paper.source == "web" and "bad" in r.note
    r2 = await _box(None, web=[bad]).web_search("q")
    assert r2.candidates == [] and "bad" in r2.note


async def test_read_fulltext_unavailable(tiny_index):
    r = await _box(tiny_index).read_fulltext("p:1", "what?")
    assert r.candidates == [] and "unavailable" in r.note


async def test_board_fills_trace_new(tiny_index):
    board = CandidateBoard(10)
    tb = _box(tiny_index, board=board)
    await tb.expand("p:1", "refs")
    await tb.expand("p:2", "refs")
    assert [c.new for c in tb.calls] == [2, 0]
    assert board.get("p:5").found_by == {"expand"}


def _c(node, hybrid, title=None, doi=None):
    return Candidate(node, Paper(title=title or node, doi=doi), hybrid=hybrid)


def test_board_merges_and_caps():
    b = CandidateBoard(max_size=2)
    assert b.add([_c("p:1", 0.5)], "a") == 1
    assert b.add([_c("p:1", 0.9)], "b") == 0
    assert len(b) == 1
    c = b.get("p:1")
    assert c.found_by == {"a", "b"} and c.hybrid == 0.9
    b.add([_c("p:2", 0.3), _c("p:3", 0.1)], "a")
    assert len(b) == 2 and b.full
    assert b.get("p:3") is None
    assert [x.node for x in b.top(5)] == ["p:1", "p:2"]


def test_board_merges_web_by_doi():
    b = CandidateBoard(5)
    b.add([_c("w:doi:10.1/x", 0.0, doi="10.1/x")], "web_search")
    n = b.add([_c("w:other", 0.0, title="T", doi="10.1/x")], "web_search")
    assert n == 0 and len(b) == 1


def test_agent_package_imports_without_index_deps():
    import subprocess
    import sys

    code = (
        "import sys, citescout.agent.tools;"
        "assert not {'numpy','faiss'} & set(sys.modules)"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


async def test_search_index_applies_exclude(tiny_index):
    tb = _box(tiny_index, exclude={"p:1"})
    r = await tb.search_index("page replacement caching", k=3)
    assert "p:1" not in {c.node for c in r.candidates}
    assert len(r.candidates) == 3


async def test_web_search_applies_date_filters():
    from datetime import date

    old = Paper(title="Old", year=2018, doi="10.1/o")
    new = Paper(title="New", year=2022, doi="10.1/n")
    dated = Paper(title="Dated", publication_date=date(2020, 6, 1), doi="10.1/d")
    src = FakeSource("s", {"q": [old, new, dated]})
    f = SearchFilters(published_before=date(2021, 1, 1), year_min=2019)
    r = await _box(None, web=[src], filters=f).web_search("q")
    assert [c.paper.title for c in r.candidates] == ["Dated"]
    r = await _box(None, web=[src], filters=SearchFilters(year_max=2018)).web_search(
        "q"
    )
    assert [c.paper.title for c in r.candidates] == ["Old"]


async def test_exclude_keys_drop_by_doi_and_title(tiny_index):
    web = FakeSource(
        "s",
        {
            "q": [
                Paper(title="Self Paper", doi="10.1/self"),
                Paper(title="The Other: Paper!", doi="10.1/other"),
                Paper(title="Keep", doi="10.1/keep"),
            ]
        },
    )
    keys = {"10.1/self", title_key("the other paper")}
    tb = _box(tiny_index, web=[web], exclude_keys=keys)
    assert [c.paper.title for c in (await tb.web_search("q")).candidates] == ["Keep"]
    keys = {title_key("page replacement caching")}
    r = await _box(tiny_index, exclude_keys=keys).search_index(
        "page replacement caching"
    )
    assert "p:1" not in {c.node for c in r.candidates}


async def test_filters_and_exclude_reach_expand_and_co_cited(tiny_index):
    # p:5 is from 2022, everything else 2020.
    f = SearchFilters(year_max=2021)
    tb = _box(tiny_index, filters=f)
    assert {c.node for c in (await tb.expand("p:1", "refs")).candidates} == {"x:W9"}
    assert (await tb.expand("p:6", "cited_by")).candidates == []
    got = await tb.co_cited(["p:1", "p:2"], k=5)
    assert {c.node for c in got.candidates} == {"x:W9"}
    tb = _box(tiny_index, exclude={"x:W9"})
    got = await tb.co_cited(["p:1", "p:2"], k=5)
    assert {c.node for c in got.candidates} == {"p:5"}


async def test_exclude_keys_match_latex_accent_title():
    web = FakeSource("s", {"q": [Paper(title="Müller caches", doi="10.1/m")]})
    tb = _box(None, web=[web], exclude_keys={title_key('M{\\"u}ller caches')})
    assert (await tb.web_search("q")).candidates == []


def test_board_merge_never_mixes_web_fields_into_index_paper():
    index = Paper(
        title="LRU-K", doi="10.1/lru", source="index", dblp_key="k1", year=1993
    )
    web = Paper(
        title="The LRU-K page replacement algorithm",
        doi="10.1/lru",
        year=1994,
        venue="Web Venue",
        abstract="web abstract",
        authors=["Someone Else"],
    )
    snapshot = index.model_dump()

    # index first, then a web duplicate: the index paper object is kept as it was
    b = CandidateBoard(5)
    b.add([Candidate("p:1", index, hybrid=0.2)], "search_index")
    n = b.add([Candidate("w:doi:10.1/lru", web, hybrid=0.0, rerank=0.9)], "web_search")
    assert n == 0 and len(b) == 1
    c = b.get("p:1")
    assert c.paper is index and index.model_dump() == snapshot
    assert c.found_by == {"search_index", "web_search"}
    assert c.rerank is None  # the web copy's score was for its own text

    # web first, then the index row: the index candidate replaces the web one
    b = CandidateBoard(5)
    b.add([Candidate("w:doi:10.1/lru", web, hybrid=0.0, rerank=0.9)], "web_search")
    n = b.add([Candidate("x:W1", index, hybrid=0.3, co_citation=3)], "co_cited")
    assert n == 0 and len(b) == 1
    assert b.get("w:doi:10.1/lru") is None
    c = b.get("x:W1")
    assert c.paper is index and index.model_dump() == snapshot
    assert c.found_by == {"web_search", "co_cited"}
    assert c.hybrid == 0.3 and c.co_citation == 3
    assert c.rerank is None  # the web paper's score does not carry over: re-scored
    # later web duplicates still alias to the index node
    assert b.add([Candidate("w:other", web)], "web_search") == 0 and len(b) == 1


class _NamedEmbedder(FakeEmbedder):
    """FakeEmbedder with a model name, counting calls; optional failure or dimension."""

    def __init__(self, model="bge-m3", fail=False, dims=None):
        self.model = model
        self.fail = fail
        self.n = 0
        if dims is not None:
            self.DIMS = dims

    async def embed(self, texts):
        self.n += 1
        if self.fail:
            raise RuntimeError("embedding endpoint down")
        return await super().embed(texts)


async def test_vectors_model_mismatch_runs_keyword_only(tiny_index):
    tiny_index.vectors.model = "bge-m3"
    emb = _NamedEmbedder("text-embedding-v3")
    tb = Toolbox(tiny_index, emb, [])
    r = await tb.search_index("page replacement caching", k=3)
    assert r.candidates and r.candidates[0].node == "p:1"
    assert "mismatch" in r.note and "keyword search only" in r.note
    assert emb.n == 0  # the query is never embedded with the wrong model
    assert tb.degraded == ["vectors"]
    # the same model (Ollama tag spelling) uses the vectors
    same = _NamedEmbedder("bge-m3:latest")
    tb2 = Toolbox(tiny_index, same, [])
    r2 = await tb2.search_index("page replacement caching", k=3)
    assert same.n == 1 and r2.note == "" and tb2.degraded == []


async def test_embed_failure_keeps_keyword_hits(tiny_index):
    tb = Toolbox(tiny_index, _NamedEmbedder(fail=True), [])
    r = await tb.search_index("page replacement caching", k=3)
    assert r.candidates and r.candidates[0].node == "p:1"
    assert "keyword search only" in r.note and "embed" in r.note
    assert tb.degraded == ["vectors"]


async def test_vector_dimension_mismatch_keeps_keyword_hits(tiny_index):
    emb = _NamedEmbedder(dims=8)
    tb = Toolbox(tiny_index, emb, [])
    r = await tb.search_index("page replacement caching", k=3)
    assert r.candidates and r.candidates[0].node == "p:1"
    assert "keyword search only" in r.note
    assert tb.degraded == ["vectors"]
    await tb.search_index("virtual memory paging", k=3)
    assert emb.n == 1  # known mismatch: not embedded again


async def test_degraded_short_names(tiny_index, monkeypatch):
    bad = FakeSource("openalex", fail=True)
    tb = _box(tiny_index, web=[bad])
    await tb.web_search("q")
    await tb.web_search("q2")

    import sqlite3

    def boom(*a, **k):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(tiny_index, "neighbors", boom)
    r = await tb.expand("p:1", "refs")
    assert r.candidates == []
    assert r.note.startswith("expand could not be completed: the local index is busy")
    assert "database is locked" not in r.note  # words for the model, not the raw text
    tiny_index.vectors = None
    await tb.search_index("page replacement")
    assert tb.degraded == ["web:openalex", "expand", "vectors"]
    none = _box(None)
    await none.search_index("q")
    assert none.degraded == ["index"]
    ok = _box(tiny_index)
    await ok.expand("p:999", "refs")  # a bad node id is the model's error
    assert ok.degraded == []


async def test_a_bug_in_a_tool_is_a_defect_not_an_outage(
    tiny_index, monkeypatch, caplog
):
    import logging

    from citescout.journal import is_final
    from citescout.slot_models import CiteSlot, SlotResult

    def bug(*a, **k):
        raise KeyError("no such column")

    monkeypatch.setattr(tiny_index, "neighbors", bug)
    tb = _box(tiny_index)
    with caplog.at_level(logging.ERROR, logger="citescout.agent.tools"):
        r = await tb.expand("p:1", "refs")
    assert "internal error (KeyError)" in r.note and "no such column" not in r.note
    assert tb.degraded == ["defect:expand"]
    # the bug is in the log with its traceback, for us
    assert (
        "tool expand failed with a defect" in caplog.text and "KeyError" in caplog.text
    )
    # and a spot it happened in is not kept as an answer
    slot = CiteSlot(
        id="s1",
        anchor_text="x",
        span=(0, 1),
        attaches_to="class",
        role="background",
        form="examples",
    )
    assert not is_final(
        SlotResult(slot=slot, status="none_found", degraded=tb.degraded)
    )
    assert is_final(SlotResult(slot=slot, status="none_found", degraded=["expand"]))


def test_full_board_keeps_co_cited_and_well_scored_candidates():
    """Eviction never drops a co-cited or well-reranked candidate before the others."""
    b = CandidateBoard(max_size=10, low_score=0.3)
    classic = Candidate("x:W9", Paper(title="Belady OPT"), co_citation=3)
    graph_hit = Candidate("p:500", Paper(title="graph found"), rerank=0.8)
    weak = Candidate("p:501", Paper(title="weak"), rerank=0.1)
    b.add([classic, graph_hit, weak], "graph")
    b.add([_c(f"p:{i}", 0.02) for i in range(1, 8)], "search_index")
    assert len(b) == 10
    b.add([_c(f"p:{i}", 0.03) for i in range(100, 150)], "search_index")
    assert len(b) == 10
    assert b.get("x:W9") is classic and b.get("p:500") is graph_hit
    # the rest is evicted by rerank score if set, else hybrid score
    assert b.get("p:501") is weak  # rerank 0.1 ranks above hybrid 0.03
    assert not any(b.get(f"p:{i}") for i in range(1, 8))  # hybrid 0.02 went first


async def test_search_index_embeds_query_with_embed_query(tiny_index):
    emb = _NamedEmbedder("bge-m3")
    tiny_index.vectors.model = "bge-m3"
    tb = Toolbox(tiny_index, emb, [])
    await tb.search_index("page replacement caching", k=3)
    assert emb.query_calls == [["page replacement caching"]]


async def test_query_model_does_not_trigger_manifest_mismatch(tiny_index):
    from citescout.config import LLMConfig
    from citescout.llm import OpenAICompatEmbedder

    cfg = LLMConfig(
        base_url="http://x/v1",
        model="qwen3-embedding-8b",
        query_model="qwen3-embedding-8b-query",
        api_key_env="",
    )
    tiny_index.vectors.model = "qwen3-embedding-8b"
    tb = Toolbox(tiny_index, OpenAICompatEmbedder(cfg, client=object()), [])
    assert tb._vector_problem == ""


class _FakeContexts:
    def __init__(self, nodes):
        from citescout.pipeline.things import CitedLike

        self.got = [CitedLike(n, 2, 3.0, "kernel bypass") for n in nodes]
        self.calls = []

    def works_cited_like(self, text, **kw):
        self.calls.append((text, kw))
        return self.got


async def test_cited_like_adds_candidates_to_board(tiny_index):
    board = CandidateBoard(50)
    ctx = _FakeContexts(["p:1", "p:2", "p:999"])
    tb = _box(tiny_index, board=board, context_index=ctx, exclude={"p:2"})
    r = await tb.cited_like("page replacement caching")
    assert [c.node for c in r.candidates] == ["p:1"]  # excluded / unknown dropped
    assert board.get("p:1").found_by == {"cited_like"}
    assert tb.calls[-1].tool == "cited_like" and tb.calls[-1].new == 1
    assert ctx.calls[0][1]["exclude"] == frozenset({"p:2"})


async def test_cited_like_applies_cutoff_and_exclude_keys(tiny_index):
    ctx = _FakeContexts(["p:1"])
    tb = _box(
        tiny_index,
        filters=SearchFilters(published_before=date(2000, 1, 1)),
        context_index=ctx,
        exclude_keys={"arxiv:1"},
    )
    await tb.cited_like("page replacement")
    kw = ctx.calls[0][1]
    assert kw["before"] == date(2000, 1, 1)
    assert kw["exclude_keys"] == frozenset({"arxiv:1"})


async def test_cited_like_without_context_index(tiny_index):
    tb = _box(tiny_index)
    r = await tb.cited_like("page replacement")
    assert r.candidates == [] and r.note == "no context index"
    assert tb.calls[-1].tool == "cited_like"


async def test_cited_like_never_raises(tiny_index):
    class Boom:
        def works_cited_like(self, *a, **k):
            raise RuntimeError("x")

    r = await _box(tiny_index, context_index=Boom()).cited_like("q")
    assert r.candidates == [] and "failed" in r.note


async def test_web_search_drops_a_source_that_takes_too_long(monkeypatch):
    import asyncio

    from citescout.agent import tools as tools_mod
    from citescout.models import Paper

    class Slow:
        name = "slowsource"

        async def search(self, query, k):
            await asyncio.sleep(5)
            return [Paper(title="never")]

    class Fast:
        name = "fastsource"

        async def search(self, query, k):
            return [Paper(title="A fast paper about logs", year=2020)]

    monkeypatch.setattr(tools_mod, "WEB_SOURCE_SECONDS", 0.05)
    box = tools_mod.Toolbox.__new__(tools_mod.Toolbox)
    box.web_sources = [Slow(), Fast()]
    box.max_web_searches = None
    box.web_searches = 0
    box.filters = None

    async def run(name, args, go, *a, **kw):
        return await go()

    box._run = run
    res = await asyncio.wait_for(box.web_search("logs", 5), 2)
    assert [c.paper.title for c in res.candidates] == ["A fast paper about logs"]
    assert "sources failed: slowsource" in res.note


async def test_the_vector_fallback_does_not_swallow_a_vanished_embedding_server():
    from types import SimpleNamespace

    import pytest

    from citescout.agent import tools as tools_mod
    from citescout.llm import ServiceGone

    class Emb:
        def __init__(self, exc):
            self.exc = exc

        async def embed_query(self, texts):
            raise self.exc

    box = tools_mod.Toolbox.__new__(tools_mod.Toolbox)
    box.index = SimpleNamespace(has_vectors=True, vectors=SimpleNamespace(dim=4))
    box.ablation = SimpleNamespace(use_vectors=True)
    box._vector_problem = ""
    box.vector_context = ""
    # an ordinary failure: keyword search goes on without vectors
    box.embedder = Emb(ConnectionError("refused"))
    vec, why = await box._query_vector("kv cache")
    assert vec is None and "query embedding failed" in why
    # a batch run that waited in vain: the run must stop
    box.embedder = Emb(ServiceGone("the embedding server did not answer for 300 s"))
    with pytest.raises(ServiceGone):
        await box._query_vector("kv cache")


async def test_vectors_switched_off_by_choice_are_not_a_degradation(tiny_index):
    """`[ablation] use_vectors = false` is a setting (the editor's server runs like
    that when no embedding server is up). A search made that way did not run degraded,
    so its result is kept like any other. Vectors that are missing still count."""
    from citescout.config import AblationConfig

    off = _box(tiny_index, ablation=AblationConfig(use_vectors=False))
    r = await off.search_index("page replacement caching", k=3)
    assert r.candidates and "vectors disabled; keyword search only" in r.note
    assert off.degraded == []

    tiny_index.vectors = None
    missing = _box(tiny_index)
    await missing.search_index("page replacement caching", k=3)
    assert missing.degraded == ["vectors"]


async def test_one_model_under_a_providers_spelling_is_the_same_model(tiny_index):
    """The index says which model built its vectors. A provider spells the same
    model differently ("Qwen/Qwen3-Embedding-8B" for our server's
    "qwen3-embedding-8b"); that must not switch vector search off. A really
    different model still does."""
    from types import SimpleNamespace

    from citescout.text import model_key

    assert model_key("Qwen/Qwen3-Embedding-8B") == model_key("qwen3-embedding-8b")
    assert model_key("bge-m3:latest") == model_key("BAAI/bge-m3")
    assert model_key("Qwen/Qwen3-Embedding-4B") != model_key("qwen3-embedding-8b")

    class Named(FakeEmbedder):
        def __init__(self, name):
            super().__init__()
            self.cfg = SimpleNamespace(model=name)

    tiny_index.vectors.model = "qwen3-embedding-8b"
    same = _box(tiny_index)
    same.embedder = Named("Qwen/Qwen3-Embedding-8B")
    same._vector_problem = ""
    from citescout.agent import tools as tools_mod

    assert tools_mod._vector_problem(tiny_index, Named("Qwen/Qwen3-Embedding-8B")) == ""
    other = tools_mod._vector_problem(tiny_index, Named("Qwen/Qwen3-Embedding-4B"))
    assert "vectors model mismatch" in other
    tb = Toolbox(tiny_index, Named("Qwen/Qwen3-Embedding-8B"), [])
    await tb.search_index("page replacement caching", k=3)
    assert tb.degraded == []  # vector search ran
