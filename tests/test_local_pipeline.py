import asyncio
import re
from datetime import date

import pytest
from fakes import (
    FakeEmbedder,
    FakeLLM,
    FakeRecords,
    FakeReranker,
    FakeSource,
    quoting_judge,
)
from pytest import approx

from citescout.agent.tools import Candidate, CandidateBoard, Toolbox
from citescout.config import AblationConfig, ClosureConfig, Settings
from citescout.evaluation.fabrication import Proposed, _Proposals
from citescout.models import Claim, ClaimAnalysis, ClaimTrace, Judgment, Paper
from citescout.pipeline.claims import _AnalysisResponse
from citescout.pipeline.local import (
    citation_closure,
    find_for_claim_local,
    rerank_top,
    shared_tail,
)
from citescout.pipeline.run import Deps

CLAIM = Claim(id="c1", text="Page replacement caching policies", kind="topic")
BELADY = Paper(
    title="Belady OPT",
    year=1966,
    venue="IBM Sys J",
    doi="10.1/b",
    openalex_id="W9",
    abstract="optimal replacement policy for paging",
    source="external",
)
STAGES = ["analyze", "search", "expand", "co_cited", "rerank", "judge", "rank", "gate"]
STAGES_CLOSURE = [*STAGES[:6], "closure", *STAGES[6:]]


def analysis_llm(
    confidence=0.9,
    queries=("page replacement caching",),
    kind="topic",
    topic="",
    synonyms=(),
    proposals=(),
):
    def handler(system, user, schema):
        if schema is _Proposals:  # verified suggestions (empty unless given)
            return _Proposals(papers=list(proposals))
        assert schema is _AnalysisResponse
        return _AnalysisResponse(
            kind=kind,
            confidence=confidence,
            aspects=["caching"],
            queries=list(queries),
            hypothetical_abstract="We study page replacement caching.",
            topic=topic,
            synonyms=list(synonyms),
        )

    return FakeLLM(handler)


def judge_llm():
    return quoting_judge()


def make_deps(index, records=(), web=(), fast=None, reranker=True):
    rec = FakeRecords(list(records))

    return Deps(
        sources=list(web),
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=rec,
        fast_llm=fast or analysis_llm(),
        judge_llm=judge_llm(),
        embedder=FakeEmbedder(),
        index=index,
        reranker=FakeReranker() if reranker else None,
    )


async def test_finds_co_cited_classic(tiny_index):
    deps = make_deps(tiny_index, records=[BELADY])
    res = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
    by_key = {r.paper.key: r for r in res.recommendations}
    assert "doi:10.1/b" in by_key
    assert by_key["doi:10.1/b"].score.co_citation > 0
    assert res.kind == "topic"
    assert res.cite_command.startswith("\\cite{")


async def test_falls_back_to_web_when_index_empty():
    web = Paper(
        title="Web page replacement caching survey",
        authors=["Ann Author"],
        year=2021,
        doi="10.1/web",
        abstract="A survey of page replacement caching in systems.",
        venue="Conf",
        venue_kind="conference",
    )
    src = FakeSource("fake", {"page replacement caching": [web]})
    deps = make_deps(None, records=[web], web=[src])
    res = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
    assert [r.paper.key for r in res.recommendations] == ["doi:10.1/web"]
    assert [s.name for s in res.trace.stages] == STAGES


async def test_unverified_web_paper_never_returned():
    fake = Paper(
        title="Invented page replacement caching paper",
        authors=["No One"],
        year=2021,
        doi="10.1/fake",
        abstract="An invented page replacement caching paper for systems.",
    )
    src = FakeSource("fake", {"page replacement caching": [fake]})
    deps = make_deps(None, records=[], web=[src])
    res = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
    assert res.recommendations == []
    assert res.trace.dropped_by_gate == [fake.key]


async def test_published_before_respected(tiny_index):
    deps = make_deps(tiny_index, records=[BELADY])
    res = await find_for_claim_local(
        CLAIM, deps, Settings(), date(2019, 1, 1), this_year=2026
    )
    assert res.recommendations == []  # the whole fixture is 1966 / 2020+
    res = await find_for_claim_local(
        CLAIM, deps, Settings(), date(2021, 1, 1), this_year=2026
    )
    years = {r.paper.year for r in res.recommendations}
    assert years and 2022 not in years


async def test_trace_has_stages(tiny_index):
    deps = make_deps(tiny_index, records=[BELADY])
    res = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
    assert [s.name for s in res.trace.stages] == STAGES_CLOSURE
    assert res.trace.llm_tokens > 0
    assert res.trace.kind_confidence == 0.9


async def test_low_confidence_adds_claim_text_query(tiny_index):
    deps = make_deps(
        tiny_index, records=[BELADY], fast=analysis_llm(confidence=0.3, kind="method")
    )
    res = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
    assert res.trace.kind_confidence == 0.3
    assert res.kind == "topic"  # unsure type is judged as topic
    analyze = res.trace.stages[0]
    assert analyze.name == "analyze" and analyze.count_out == 2  # query + claim text


async def test_a_kind_the_spot_fixed_is_kept_when_the_analysis_is_unsure(tiny_index):
    # the spot's reason decides the judge's question: an unsure analysis would turn
    # it into "topic" (anything on the subject passes); it still adds the claim text
    deps = make_deps(
        tiny_index, records=[BELADY], fast=analysis_llm(confidence=0.3, kind="topic")
    )
    fixed = CLAIM.model_copy(update={"kind": "method", "fixed_kind": True})
    res = await find_for_claim_local(fixed, deps, Settings(), this_year=2026)
    assert res.kind == "method"
    assert res.trace.stages[0].count_out == 2  # query + claim text


async def test_shared_tail_without_reranker_orders_by_hybrid(tiny_index):
    deps = make_deps(tiny_index, records=[BELADY], reranker=False)
    board = CandidateBoard(10)
    for node, h in (("p:1", 0.5), ("p:2", 0.1)):
        board.add([Candidate(node, tiny_index.get(node), hybrid=h)], "search_index")
    trace = ClaimTrace()
    analysis = ClaimAnalysis(
        kind="topic", confidence=0.9, aspects=[], queries=[], hypothetical_abstract=""
    )
    recs = await shared_tail(CLAIM, analysis, board, deps, Settings(), trace)
    assert {r.paper.title for r in recs} == {
        "page replacement caching",
        "virtual memory paging",
    }
    assert [s.name for s in trace.stages] == ["rerank", "judge", "rank", "gate"]


async def test_llm_tokens_are_per_claim_under_concurrency(tiny_index):
    class SlowLLM(FakeLLM):
        async def complete_json(self, system, user, schema):
            await asyncio.sleep(0)  # let the other claim run in between
            return await super().complete_json(system, user, schema)

    def deps():
        d = make_deps(tiny_index, records=[BELADY])
        d.fast_llm = SlowLLM(d.fast_llm.handler)
        d.judge_llm = SlowLLM(d.judge_llm.handler)
        return d

    alone = await find_for_claim_local(CLAIM, deps(), Settings(), this_year=2026)
    shared = deps()
    both = await asyncio.gather(
        *(find_for_claim_local(CLAIM, shared, Settings(), this_year=2026) for _ in "ab")
    )
    assert alone.trace.llm_tokens > 0
    assert [r.trace.llm_tokens for r in both] == [alone.trace.llm_tokens] * 2


def test_select_prefers_reranked_candidates():
    from citescout.pipeline.local import _select

    def cand(node, hybrid, rerank=None):
        return Candidate(node, Paper(title=node), hybrid=hybrid, rerank=rerank)

    scored = [cand("a", 0.9), cand("b", 0.1, 0.8), cand("c", 0.0, 0.2)]
    assert [c.node for c in _select(scored, 2)] == ["b", "c"]  # agent board
    plain = [cand("a", 0.9), cand("b", 0.1), cand("c", 0.0)]
    assert [c.node for c in _select(plain, 2)] == ["a", "b"]  # baseline A board


async def test_same_key_candidates_judged_once_with_own_evidence(tiny_index):
    """A p: and an x: node with the same paper key: one is judged (the index row),
    and its evidence is a span of its own abstract."""
    index = Paper(
        title="page replacement caching",
        doi="10.1/same",
        abstract="We study page replacement caching in systems.",
        source="index",
        dblp_key="k1",
        index_id=1,
        year=2020,
    )
    external = Paper(
        title="Page replacement caching revisited",
        doi="10.1/same",
        openalex_id="W1",
        abstract="Optimal page replacement caching for virtual memory.",
        source="external",
        year=2020,
    )
    judge = quoting_judge()
    deps = make_deps(tiny_index, records=[external])
    deps.judge_llm = judge
    board = CandidateBoard(10)
    board.add([Candidate("x:W1", external, hybrid=0.9, rerank=0.9)], "co_cited")
    board.add([Candidate("p:1", index, hybrid=0.1, rerank=0.2)], "search_index")
    analysis = ClaimAnalysis(
        kind="topic", confidence=0.9, aspects=[], queries=[], hypothetical_abstract=""
    )
    recs = await shared_tail(CLAIM, analysis, board, deps, Settings(), ClaimTrace())

    listed = [
        t
        for _, u, _ in judge.calls
        for t in re.findall(r"^P\d+\nTitle: (.*)$", u, re.MULTILINE)
    ]
    assert listed == ["page replacement caching"]  # index row preferred over external
    (rec,) = recs
    assert rec.paper.source == "index"
    assert rec.evidence and rec.evidence in index.abstract


async def test_settings_k_overrides_per_kind_k(tiny_index):
    """`Settings.k` (CLI --k) caps recommendations in pipeline mode, above or below
    the per-kind default of 5."""
    deps = make_deps(tiny_index, records=[BELADY])
    default = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
    assert len(default.recommendations) == 5
    more = await find_for_claim_local(CLAIM, deps, Settings(k=10), this_year=2026)
    assert len(more.recommendations) > 5
    fewer = await find_for_claim_local(CLAIM, deps, Settings(k=2), this_year=2026)
    assert len(fewer.recommendations) == 2


class FailingReranker:
    async def rerank(self, query, papers):
        raise RuntimeError("the reranker needs: pip install 'citescout[local]'")


async def test_degraded_sources_reported_in_pipeline(tiny_index):
    from citescout.render import claim_to_markdown

    tiny_index.vectors.model = "bge-m3"
    emb = FakeEmbedder()
    emb.model = "text-embedding-v3"
    deps = make_deps(tiny_index, records=[BELADY])
    deps.embedder = emb
    deps.reranker = FailingReranker()
    res = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
    assert res.recommendations  # hybrid order without the reranker
    assert {"vectors", "reranker"} <= set(res.trace.degraded_sources)
    assert len(res.trace.degraded_sources) == len(set(res.trace.degraded_sources))
    [footer] = [
        line for line in claim_to_markdown(res).splitlines() if line.startswith("_")
    ]
    assert "degraded sources: " in footer and "reranker" in footer


async def test_degraded_web_source_reported_in_pipeline():
    src = FakeSource("openalex", fail=True)
    deps = make_deps(None, web=[src])
    res = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
    assert res.trace.degraded_sources[:2] == ["index", "web:openalex"]


async def test_same_work_under_two_keys_recommended_once(tiny_index):
    """An index row and a web copy of the same work (other key, year +-1): one rec (M3)."""
    web = Paper(
        title="Page Replacement Caching",
        authors=["Ann Author"],
        year=2021,
        doi="10.1/dup",
        abstract="We study page replacement caching in systems, journal version.",
    )
    later = web.model_copy(update={"year": 2023, "doi": "10.1/later"})
    deps = make_deps(tiny_index, records=[web, later])
    analysis = ClaimAnalysis(
        kind="topic", confidence=0.9, aspects=[], queries=[], hypothetical_abstract=""
    )

    async def titles(*extra):
        board = CandidateBoard(10)
        board.add([Candidate("p:1", tiny_index.get("p:1"), hybrid=0.5)], "search")
        board.add([Candidate(f"w:{p.key}", p, hybrid=0.4) for p in extra], "web")
        recs = await shared_tail(CLAIM, analysis, board, deps, Settings(), ClaimTrace())
        return [(r.paper.title, r.paper.year) for r in recs]

    same = await titles(web)
    assert len(same) == 1 and same[0][0].lower() == "page replacement caching"
    apart = await titles(later)  # two years apart: another work
    assert len(apart) == 2


class CountingSource(FakeSource):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.searches = 0

    async def search(self, query, limit):
        self.searches += 1
        return await super().search(query, limit)


class ConstantReranker:
    def __init__(self, score):
        self.score = score

    async def rerank(self, query, papers):
        return [self.score] * len(papers)


async def test_pipeline_web_fallback_when_best_rerank_is_low(tiny_index):
    """Enough candidates but all weak by the reranker: web_search runs too (P3)."""

    async def run(reranker):
        src = CountingSource("openalex")
        deps = make_deps(tiny_index, records=[BELADY], web=[src])
        deps.reranker = reranker
        res = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
        return src.searches, res

    low, res = await run(ConstantReranker(0.1))
    assert low >= 1
    assert "web_search" in [c.tool for c in res.trace.tool_calls]
    good, _ = await run(ConstantReranker(0.9))
    assert good == 0
    unscored, _ = await run(None)  # no rerank scores: only the size rule applies
    assert unscored == 0


class RecordingReranker(FakeReranker):
    def __init__(self):
        self.queries: list[str] = []

    async def rerank(self, query, papers):
        self.queries.append(query)
        return await super().rerank(query, papers)


def _board(index):
    board = CandidateBoard(10)
    board.add([Candidate("p:1", index.get("p:1"), hybrid=0.5)], "search_index")
    return board


async def test_topic_rerank_query_uses_topic_synonyms_and_hyde(tiny_index):
    rr = RecordingReranker()
    deps = make_deps(tiny_index)
    deps.reranker = rr
    analysis = ClaimAnalysis(
        kind="topic",
        confidence=0.9,
        aspects=[],
        queries=[],
        hypothetical_abstract="We study page replacement.",
        topic="cache eviction policies",
        synonyms=["cache replacement", "buffer management"],
    )
    await rerank_top(CLAIM, _board(tiny_index), deps, Settings(), None, analysis)
    q = rr.queries[0]
    assert q.startswith("cache eviction policies")
    assert "cache replacement" in q and "buffer management" in q
    assert q.endswith("We study page replacement.")
    assert CLAIM.text not in q


async def test_method_and_ablated_rerank_query_stays_claim_text(tiny_index):
    analysis = ClaimAnalysis(
        kind="method",
        confidence=0.9,
        aspects=[],
        queries=[],
        hypothetical_abstract="h",
        topic="t",
        synonyms=["s"],
    )
    settings_off = Settings()
    settings_off.ablation.use_claim_types = False
    topic = analysis.model_copy(update={"kind": "topic"})
    for a, settings in ((analysis, Settings()), (topic, settings_off)):
        rr = RecordingReranker()
        deps = make_deps(tiny_index)
        deps.reranker = rr
        await rerank_top(CLAIM, _board(tiny_index), deps, settings, None, a)
        assert rr.queries == [CLAIM.text]


# --- citation closure (topic claims): co-cited works of the accepted papers ---

TOPIC = ClaimAnalysis(
    kind="topic", confidence=0.9, aspects=[], queries=[], hypothetical_abstract=""
)


def closure_judge():
    """Accepts p:1 (caching), p:2 (paging), p:3 (journaling) and Belady (replacement);
    p:5 (garbage collection, co-cited by p:1 and p:2) is judged `no`."""
    return quoting_judge(("caching", "paging", "journaling", "replacement"))


def call_titles(call) -> list[str]:
    return re.findall(r"^P\d+\nTitle: (.*)$", call[1], re.MULTILINE)


async def closure_run(
    index,
    settings=None,
    *,
    analysis=TOPIC,
    judge=None,
    filters=None,
    exclude=frozenset(),
    exclude_keys=frozenset(),
    published_before=None,
    nodes=("p:1", "p:2", "p:3"),
):
    """shared_tail over a board of `nodes` (found by search), with the Toolbox that
    holds that board; Belady (x:W9) is not on the board."""
    settings = settings or Settings()
    deps = make_deps(index, records=[BELADY])
    deps.judge_llm = judge or closure_judge()
    board = CandidateBoard(50)
    board.add([Candidate(n, index.get(n), hybrid=0.5) for n in nodes], "search_index")
    tools = Toolbox(
        index,
        FakeEmbedder(),
        [],
        filters,
        exclude=exclude,
        board=board,
        exclude_keys=exclude_keys,
        ablation=settings.ablation,
    )
    trace = ClaimTrace()
    recs = await shared_tail(
        CLAIM,
        analysis,
        board,
        deps,
        settings,
        trace,
        this_year=2026,
        published_before=published_before,
        toolbox=tools,
    )
    return recs, trace, deps.judge_llm, tools


async def test_closure_adds_cocited_classic(tiny_index):
    """Belady (x:W9) is cited by all three accepted papers but search never found it:
    the closure adds it, judges it on its own abstract and it is recommended."""
    recs, _, judge, tools = await closure_run(tiny_index)
    assert len(judge.calls) == 2  # the main judge, then one closure batch
    assert "Belady OPT" not in call_titles(judge.calls[0])
    assert "Belady OPT" in call_titles(judge.calls[1])
    by_key = {r.paper.key: r for r in recs}
    belady = by_key["doi:10.1/b"]
    assert belady.paper.source == "external"
    assert belady.verdict == "supports"
    assert belady.evidence and belady.evidence in BELADY.abstract
    assert belady.score.co_citation > 0
    # accepted-set count 3 is the maximum on the board: full topic co_citation weight
    assert belady.score.co_citation == approx(
        Settings().ranking_by_kind["topic"].co_citation
    )
    assert tools.board.get("x:W9").co_citation == 3  # cited by the 3 accepted papers
    # the already judged papers are not judged again
    assert sorted(call_titles(judge.calls[1])) == [
        "Belady OPT",
        "garbage collection latency",
    ]


async def test_closure_skipped_when_nothing_accepted(tiny_index):
    judge = quoting_judge(("no-such-word",))
    recs, trace, judge, tools = await closure_run(tiny_index, judge=judge)
    assert recs == []
    assert len(judge.calls) == 1  # no extra judge call
    assert all(c.tool != "co_cited" for c in tools.calls)
    assert "closure" not in [s.name for s in trace.stages]


def _judged(judge) -> list[str]:
    return [t for call in judge.calls for t in call_titles(call)]


async def test_closure_respects_exclude_and_published_before(tiny_index):
    from citescout.index import SearchFilters

    # the paper under evaluation: neither by node nor by DOI may it come back
    for kw in ({"exclude": {"x:W9"}}, {"exclude_keys": {"10.1/b"}}):
        recs, _, judge, _ = await closure_run(tiny_index, **kw)
        assert "Belady OPT" not in _judged(judge)
        assert "doi:10.1/b" not in {r.paper.key for r in recs}
        assert "garbage collection latency" in _judged(judge)  # the closure ran
    # p:5 (2022) is co-cited too, but published after the cutoff
    cutoff = date(2021, 1, 1)
    recs, _, judge, _ = await closure_run(
        tiny_index,
        filters=SearchFilters(published_before=cutoff),
        published_before=cutoff,
    )
    assert "garbage collection latency" not in _judged(judge)
    assert "Belady OPT" in _judged(judge)
    assert all(r.paper.year is None or r.paper.year < 2021 for r in recs)


async def test_closure_off_by_ablation(tiny_index):
    for settings in (
        Settings(ablation=AblationConfig(use_closure=False)),
        Settings(closure=ClosureConfig(enabled=False)),
        Settings(ablation=AblationConfig(use_graph=False)),
    ):
        recs, trace, judge, tools = await closure_run(tiny_index, settings)
        assert len(judge.calls) == 1
        assert all(c.tool != "co_cited" for c in tools.calls)
        assert "closure" not in [s.name for s in trace.stages]
        assert "doi:10.1/b" not in {r.paper.key for r in recs}


async def test_closure_not_for_method_or_untyped_claims(tiny_index):
    """Method (and fact) claims are unchanged: no closure call. With claim types
    ablated there is no judging kind, so no closure either."""
    method = TOPIC.model_copy(update={"kind": "method"})
    untyped = Settings(ablation=AblationConfig(use_claim_types=False))
    for analysis, settings in ((method, Settings()), (TOPIC, untyped)):
        _, trace, judge, tools = await closure_run(
            tiny_index, settings, analysis=analysis
        )
        assert len(judge.calls) == 1
        assert all(c.tool != "co_cited" for c in tools.calls)
        assert [s.name for s in trace.stages] == ["rerank", "judge", "rank", "gate"]


async def test_closure_trace_stage(tiny_index, tmp_path):
    from citescout.models import ClaimResult
    from citescout.trace import write_trace

    settings = Settings(closure=ClosureConfig(max_accepted=2))
    recs, trace, _, _ = await closure_run(tiny_index, settings)
    assert [s.name for s in trace.stages] == [
        "rerank",
        "judge",
        "closure",
        "rank",
        "gate",
    ]
    stage = trace.stages[2]
    assert stage.count_in == 2  # accepted nodes used (max_accepted)
    assert stage.count_out == 1  # Belady accepted; p:5 judged `no`
    call = trace.tool_calls[-1]
    assert call.tool == "co_cited" and call.args == {"nodes": ["p:1", "p:2"], "k": 10}
    assert trace.closure == call
    assert {"Belady OPT", "garbage collection latency"} <= {
        j.title for j in trace.judged
    }
    res = ClaimResult(
        claim=CLAIM, recommendations=recs, cite_command="", trace=trace, kind="topic"
    )
    write_trace([res], tmp_path / "t.md")
    md = (tmp_path / "t.md").read_text()
    assert "### Citation closure" in md
    assert "co_cited(" in md and "-> 1 accepted" in md


async def test_pipeline_closure_counts_tokens_and_stage(tiny_index):
    deps = make_deps(tiny_index, records=[BELADY])
    res = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
    names = [s.name for s in res.trace.stages]
    assert names == STAGES_CLOSURE
    assert res.trace.tool_calls[-1] == res.trace.closure
    assert (
        res.trace.llm_tokens == deps.fast_llm.tokens_used + deps.judge_llm.tokens_used
    )


async def test_closure_rejects_mismatched_toolbox_board(tiny_index):
    board = CandidateBoard(50)
    tools = Toolbox(tiny_index, FakeEmbedder(), [], None, board=CandidateBoard(50))
    judged = [
        (
            Candidate("p:1", tiny_index.get("p:1"), hybrid=0.5),
            Judgment(paper_key="k", verdict="supports", reason="r", evidence="e"),
        )
    ]
    with pytest.raises(ValueError, match="toolbox.board"):
        await citation_closure(
            CLAIM,
            TOPIC,
            board,
            tools,
            judged,
            make_deps(tiny_index),
            Settings(),
            ClaimTrace(),
        )
    assert tools.calls == []


async def test_trace_records_topic_and_synonyms_for_topic_claims(tiny_index):
    fast = analysis_llm(topic="page replacement", synonyms=("cache eviction",))
    deps = make_deps(tiny_index, records=[BELADY], fast=fast)
    res = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
    assert res.trace.topic == "page replacement"
    assert res.trace.synonyms == ["cache eviction"]


async def test_trace_topic_and_synonyms_empty_for_method_claims(tiny_index):
    fast = analysis_llm(kind="method", topic="page replacement", synonyms=("x",))
    deps = make_deps(tiny_index, records=[BELADY], fast=fast)
    res = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
    assert res.kind == "method"
    assert res.trace.topic == "" and res.trace.synonyms == []


FLASH = Proposed(title="flash storage wear", year=2020)


def _suggest_settings(**ablation):
    ablation.setdefault("use_suggest", True)
    return Settings(ablation=AblationConfig(use_vectors=False, **ablation))


async def test_suggested_paper_is_judged_and_recommended(tiny_index):
    fast = analysis_llm(proposals=[FLASH, Proposed(title="Invented Dragons Paper")])
    deps = make_deps(tiny_index, fast=fast)
    deps.judge_llm = quoting_judge(("flash",))
    res = await find_for_claim_local(CLAIM, deps, _suggest_settings(), this_year=2026)
    assert [r.paper.title for r in res.recommendations] == ["flash storage wear"]
    assert res.trace.suggest is not None
    s = res.trace.suggest
    assert (s.proposed, s.matched, s.dropped) == (2, 1, 1)
    assert any(c.tool == "suggest_papers" for c in res.trace.tool_calls)
    flash = [b for b in res.trace.board if "flash" in b.title]
    assert flash and all("suggest" in b.found_by for b in flash)


async def test_use_suggest_false_never_sends_the_suggest_prompt(tiny_index):
    fast = analysis_llm(proposals=[FLASH])
    deps = make_deps(tiny_index, fast=fast)
    deps.judge_llm = quoting_judge(("flash",))
    res = await find_for_claim_local(
        CLAIM, deps, _suggest_settings(use_suggest=False), this_year=2026
    )
    assert _Proposals not in [schema for _, _, schema in fast.calls]
    assert all("suggest" not in b.found_by for b in res.trace.board)
    assert res.trace.suggest is None


async def test_suggest_off_never_sends_the_suggest_prompt(tiny_index):
    assert Settings().ablation.use_suggest is True  # default on since Phase 4b
    fast = analysis_llm(proposals=[FLASH])
    deps = make_deps(tiny_index, fast=fast)
    deps.judge_llm = quoting_judge(("flash",))
    off = Settings(ablation=AblationConfig(use_suggest=False))
    res = await find_for_claim_local(CLAIM, deps, off, this_year=2026)
    assert _Proposals not in [schema for _, _, schema in fast.calls]
    assert res.trace.suggest is None


async def test_suggest_tokens_counted_in_claim(tiny_index):
    on = make_deps(tiny_index, fast=analysis_llm())
    off = make_deps(tiny_index, fast=analysis_llm())
    a = await find_for_claim_local(
        CLAIM, on, Settings(ablation=AblationConfig(use_suggest=True)), this_year=2026
    )
    b = await find_for_claim_local(
        CLAIM, off, Settings(ablation=AblationConfig(use_suggest=False)), this_year=2026
    )
    assert a.trace.llm_tokens == b.trace.llm_tokens + 10


@pytest.mark.parametrize("delay", [0, 5])
async def test_suggest_joins_board_after_searches_whatever_the_latency(
    tiny_index, delay
):
    base = analysis_llm(proposals=[FLASH])

    async def slow(system, user, schema):
        if schema is _Proposals:
            for _ in range(delay):
                await asyncio.sleep(0)
        return await FakeLLM.complete_json(base, system, user, schema)

    base.complete_json = slow
    deps = make_deps(tiny_index, fast=base)
    res = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
    tools = [c.tool for c in res.trace.tool_calls]
    assert tools.index("suggest_papers") > max(
        i for i, t in enumerate(tools) if t == "search_index"
    )
    assert tools.index("suggest_papers") < tools.index("expand")


async def test_shared_tail_forwards_toolbox_exclude_to_cutoff_counts(tiny_index):
    """Under a cutoff the toolbox's exclusions reach `in_field_before`, so the
    evaluated paper and its twins never add to a citation count."""
    calls = []
    real = tiny_index.in_field_before

    def recording(nodes, cutoff, exclude=()):
        calls.append((list(nodes), cutoff, frozenset(exclude)))
        return real(nodes, cutoff, exclude)

    tiny_index.in_field_before = recording
    await closure_run(
        tiny_index, published_before=date(2030, 1, 1), exclude=frozenset({"p:9"})
    )
    assert calls, "in_field_before was not called under a cutoff"
    assert all(c[1] == date(2030, 1, 1) and c[2] == {"p:9"} for c in calls)


class _CountingContexts:
    def __init__(self):
        from citescout.pipeline.things import CitedLike

        self.calls = []
        self.out = [CitedLike("p:1", 2, 1.0, "page replacement")]

    def works_cited_like(self, text, **kw):
        self.calls.append((text, kw))
        return self.out


async def test_find_local_calls_cited_like_once(tiny_index):
    deps = make_deps(tiny_index, records=[BELADY])
    deps.context_index = _CountingContexts()
    res = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
    assert len(deps.context_index.calls) == 1
    assert deps.context_index.calls[0][0] == CLAIM.text
    names = [s.name for s in res.trace.stages]
    assert names.index("search") < names.index("cited_like") < names.index("expand")
    assert any(c.tool == "cited_like" for c in res.trace.tool_calls)


async def test_find_local_cited_like_off_by_ablation(tiny_index):
    deps = make_deps(tiny_index, records=[BELADY])
    deps.context_index = _CountingContexts()
    settings = Settings(ablation=AblationConfig(use_cited_like=False))
    res = await find_for_claim_local(CLAIM, deps, settings, this_year=2026)
    assert deps.context_index.calls == []
    assert "cited_like" not in [s.name for s in res.trace.stages]


async def test_find_local_cited_like_extra_texts(tiny_index):
    deps = make_deps(tiny_index, records=[BELADY])
    deps.context_index = _CountingContexts()
    res = await find_for_claim_local(
        CLAIM,
        deps,
        Settings(),
        this_year=2026,
        cited_like_extra=["caching policies in practice", f" {CLAIM.text} ", ""],
    )
    texts = [c[0] for c in deps.context_index.calls]
    assert sorted(texts) == sorted([CLAIM.text, "caching policies in practice"])
    stage = next(s for s in res.trace.stages if s.name == "cited_like")
    assert stage.count_in == 2


async def test_find_local_cited_like_extra_off_by_ablation(tiny_index):
    deps = make_deps(tiny_index, records=[BELADY])
    deps.context_index = _CountingContexts()
    settings = Settings(ablation=AblationConfig(use_cited_like=False))
    await find_for_claim_local(
        CLAIM, deps, settings, this_year=2026, cited_like_extra=["more text"]
    )
    assert deps.context_index.calls == []


def test_select_reserves_places_for_pool_consensus():
    from citescout.pipeline.local import _select

    def c(node, hybrid, consensus=0):
        x = Candidate(node, Paper(title=node), hybrid=hybrid)
        x.consensus = consensus
        return x

    cands = [c(f"h{i}", 1.0 - i / 100) for i in range(10)] + [
        c("classic", 0.01, consensus=5),
        c("weak", 0.02, consensus=1),  # one vote is not consensus
    ]
    picked = [x.node for x in _select(cands, 5, consensus_reserve=2)]
    assert "classic" in picked and "weak" not in picked and len(picked) == 5
    assert [x.node for x in _select(cands, 5)][:5] == [f"h{i}" for i in range(5)]


async def test_consensus_votes_are_counted_for_topic_claims_only(
    tiny_index, monkeypatch
):
    calls = []
    real = type(tiny_index).pool_votes

    def spy(self, voters, cands):
        calls.append((list(voters), list(cands)))
        return real(self, voters, cands)

    monkeypatch.setattr(type(tiny_index), "pool_votes", spy)
    topic = make_deps(
        tiny_index, records=[BELADY], fast=analysis_llm(topic="page replacement")
    )
    await find_for_claim_local(CLAIM, topic, Settings(), this_year=2026)
    assert len(calls) == 1 and calls[0][0]  # the top board candidates vote
    method = make_deps(tiny_index, records=[BELADY], fast=analysis_llm(kind="method"))
    await find_for_claim_local(CLAIM, method, Settings(), this_year=2026)
    assert len(calls) == 1  # a method claim is not a body of work
    off = Settings()
    off.reranker.consensus_reserve = 0
    await find_for_claim_local(CLAIM, topic, off, this_year=2026)
    assert len(calls) == 1


class _ByTitleReranker:
    """Scores the paper titled "late" highest; counts how many papers it scored."""

    def __init__(self):
        self.scored = 0

    async def rerank(self, query, papers):
        self.scored += len(papers)
        return [1.0 if p.title == "late" else 0.1 for p in papers]


def _pool_board(n=8):
    board = CandidateBoard(50)
    cands = [
        Candidate(
            f"p:{i}", Paper(title="late" if i == 4 else f"t{i}"), hybrid=1 - i / 100
        )
        for i in range(n)
    ]
    board.add(cands, "search_index")
    return board


async def test_topic_claims_score_a_larger_pool_but_judge_the_same_number(tiny_index):
    settings = Settings()
    settings.reranker.max_candidates = 3
    settings.reranker.rerank_pool_topic = 6
    settings.reranker.consensus_reserve = 0
    for analysis, want_scored, want_late in ((TOPIC, 6, True), (None, 3, False)):
        rr = _ByTitleReranker()
        deps = make_deps(tiny_index)
        deps.reranker = rr
        got = await rerank_top(CLAIM, _pool_board(), deps, settings, None, analysis)
        assert rr.scored == want_scored
        assert len(got) == 3
        assert ("late" in [c.paper.title for c in got]) is want_late


def test_select_reserves_places_for_preferred_papers():
    from citescout.pipeline.local import _select

    def c(node, hybrid, pref=0.0):
        x = Candidate(node, Paper(title=node), hybrid=hybrid)
        x.preference = pref
        return x

    cands = [c(f"h{i}", 1.0 - i / 100) for i in range(10)] + [
        c("liked", 0.01, pref=1.0),
        c("half", 0.02, pref=0.4),  # below MIN_PREFERENCE
    ]
    picked = [x.node for x in _select(cands, 5, preference_reserve=2)]
    assert "liked" in picked and "half" not in picked and len(picked) == 5
    assert "liked" not in [x.node for x in _select(cands, 5)]


async def test_bibliography_papers_join_the_board_when_switched_on(tiny_index):
    deps = make_deps(
        tiny_index, records=[BELADY], fast=analysis_llm(topic="page replacement")
    )
    on = Settings()
    on.slots.use_bib = True
    res = await find_for_claim_local(
        CLAIM, deps, on, this_year=2026, bib_nodes=["p:7", "p:9"]
    )
    assert any(c.tool == "search_bib" for c in res.trace.tool_calls)
    no_bib = Settings()
    no_bib.slots.use_bib = False
    off = await find_for_claim_local(
        CLAIM, deps, no_bib, this_year=2026, bib_nodes=["p:7", "p:9"]
    )
    assert not any(c.tool == "search_bib" for c in off.trace.tool_calls)


async def test_suggestion_call_runs_while_the_index_is_searched(
    tiny_index, monkeypatch
):
    import asyncio as aio

    from citescout.evaluation.fabrication import Proposed

    events = []
    llm = analysis_llm(proposals=[Proposed(title="virtual memory paging", year=2020)])
    real = llm.complete_json

    async def slow_json(system, user, schema):
        if schema is _Proposals:
            events.append("suggest start")
            await aio.sleep(0.2)
            events.append("suggest end")
        return await real(system, user, schema)

    llm.complete_json = slow_json
    real_search = type(tiny_index).hybrid_search

    def spy(self, *a, **kw):
        events.append("search")
        return real_search(self, *a, **kw)

    monkeypatch.setattr(type(tiny_index), "hybrid_search", spy)
    deps = make_deps(tiny_index, records=[BELADY], fast=llm)
    res = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
    # the model call started before the searches were done
    assert events.index("suggest start") < max(
        i for i, e in enumerate(events) if e == "search"
    )
    tools = [c.tool for c in res.trace.tool_calls]
    # its papers still join after the searches (stable board order)
    assert tools.index("suggest_papers") > max(
        i for i, t in enumerate(tools) if t == "search_index"
    )
    sug = next(c for c in res.trace.tool_calls if c.tool == "suggest_papers")
    assert sug.returned == 1


async def test_own_papers_join_as_their_own_channel(tiny_index):
    from citescout.pipeline.paper_memory import OwnPaper, PaperMemory, using_paper

    deps = make_deps(
        tiny_index, records=[BELADY], fast=analysis_llm(topic="page replacement")
    )
    mem = PaperMemory(
        title="T", own_papers=[OwnPaper(node="p:1", title="page replacement caching")]
    )
    with using_paper(mem):
        res = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
    own = [
        c
        for c in res.trace.tool_calls
        if c.tool == "search_bib" and c.args.get("k") == Settings().slots.own_k
    ]
    assert own and own[0].returned >= 1
    plain = await find_for_claim_local(CLAIM, deps, Settings(), this_year=2026)
    assert not any(c.tool == "search_bib" for c in plain.trace.tool_calls)
