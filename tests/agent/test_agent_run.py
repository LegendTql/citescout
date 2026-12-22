import asyncio
import json
import re

from fakes import (
    FakeEmbedder,
    FakeLLM,
    FakeRecords,
    FakeReranker,
    FakeSource,
    quoting_judge,
)

from citescout.agent.crawler import Action
from citescout.agent.run import find_for_claim_agent
from citescout.agent.selfcheck import SelfCheck
from citescout.config import AblationConfig, AgentBudget, RerankerConfig, Settings
from citescout.evaluation.fabrication import Proposed, _Proposals
from citescout.models import Claim, Paper
from citescout.pipeline.claims import _AnalysisResponse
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
COVERED = SelfCheck(missing_aspects=[], issues=[], queries=[])
FIRST = ["analyze", "crawl", "selfcheck"]
TAIL = ["rerank", "judge", "rank", "gate"]
TAIL_CLOSURE = ["rerank", "judge", "closure", "rank", "gate"]


def act(tool, **args):
    return json.dumps({"tool": tool, "args": args, "why": ""})


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def fast_llm(
    actions,
    checks=(COVERED,),
    *,
    confidence=0.9,
    kind="topic",
    queries=("page replacement caching",),
    on_check=None,
    topic="",
    synonyms=(),
    proposals=(),
):
    """Analysis, crawler actions and self-checks, routed by the reply schema."""
    acts = iter(actions)
    chks = iter(checks)

    def handler(system, user, schema):
        if schema is _Proposals:
            return _Proposals(papers=list(proposals))
        if schema is _AnalysisResponse:
            return _AnalysisResponse(
                kind=kind,
                confidence=confidence,
                aspects=["page replacement", "paging"],
                queries=list(queries),
                hypothetical_abstract="We study page replacement caching.",
                topic=topic,
                synonyms=list(synonyms),
            )
        if schema is Action:
            return next(acts, act("stop"))
        assert schema is SelfCheck
        if on_check is not None:
            on_check()
        return next(chks)

    return FakeLLM(handler)


def make_deps(index, fast, judge=None, records=(BELADY,), web=()):
    rec = FakeRecords(list(records))
    return Deps(
        sources=list(web),
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=rec,
        fast_llm=fast,
        judge_llm=judge or quoting_judge(),
        embedder=FakeEmbedder(),
        index=index,
        reranker=FakeReranker(),
    )


def schemas(llm):
    return [schema for _, _, schema in llm.calls]


def judged_titles(judge):
    return [
        t
        for _, u, _ in judge.calls
        for t in re.findall(r"^P\d+\nTitle: (.*)$", u, re.MULTILINE)
    ]


async def test_agent_runs_second_round_when_missing(tiny_index):
    check = SelfCheck(
        missing_aspects=["paging"], issues=[], queries=["virtual memory paging"]
    )
    fast = fast_llm(
        [
            act("search_index", query="page replacement caching", k=1),
            act("stop"),
            act("stop"),  # round two
        ],
        [check],
    )
    judge = quoting_judge(("caching", "paging"))
    deps = make_deps(tiny_index, fast, judge)
    res = await find_for_claim_agent(CLAIM, deps, Settings(), this_year=2026)

    tr = res.trace
    assert [s.name for s in tr.stages] == FIRST + ["crawl2"] + TAIL_CLOSURE
    assert schemas(fast).count(Action) == 3 and schemas(fast).count(SelfCheck) == 1
    # round two is seeded with the self-check's query, then the crawler runs again
    seeded = [
        c for c in tr.tool_calls if c.args.get("query") == "virtual memory paging"
    ]
    assert seeded and seeded[0].tool == "search_index"
    assert [s.round for s in tr.steps] == [1, 1, 2]
    assert tr.stop_reason == "model; round 2: model"
    assert tr.selfcheck == check
    # the round-two prompt suggests the self-check query and names the missing aspect
    round2 = [u for _, u, s in fast.calls if s is Action][-1]
    assert "Suggested queries: virtual memory paging" in round2
    titles = {r.paper.title for r in res.recommendations}
    assert "virtual memory paging" in titles  # found only by the second round
    assert "page replacement caching" in titles
    # the tail judges only what round two added; the preview's judgments are reused
    seen = judged_titles(judge)
    assert len(seen) == len(set(seen)) and "virtual memory paging" in seen


async def test_agent_no_second_round_when_covered(tiny_index):
    fast = fast_llm(
        [act("search_index", query="page replacement caching"), act("stop")]
    )
    judge = quoting_judge()
    deps = make_deps(tiny_index, fast, judge)
    res = await find_for_claim_agent(CLAIM, deps, Settings(), this_year=2026)
    seen = judged_titles(judge)
    judge_stage = next(s for s in res.trace.stages if s.name == "judge")
    assert len(seen) == len(set(seen)) == len(res.trace.judged)
    assert len(seen) == judge_stage.count_in + 1  # + Belady, from the closure
    assert [s.name for s in res.trace.stages] == FIRST + TAIL_CLOSURE
    assert schemas(fast).count(Action) == 2
    assert res.trace.stop_reason == "model"
    assert [s.round for s in res.trace.steps] == [1, 1]
    assert res.recommendations


async def test_agent_end_to_end_tiny_index(tiny_index):
    fast = fast_llm(
        [
            act("search_index", query="page replacement caching"),
            act("co_cited", nodes=["p:1", "p:2", "p:3", "p:4"], k=5),
            act("stop"),
        ]
    )
    judge = quoting_judge(("caching", "paging", "replacement"))
    deps = make_deps(tiny_index, fast, judge)
    res = await find_for_claim_agent(CLAIM, deps, Settings(), this_year=2026)

    by_title = {r.paper.title: r for r in res.recommendations}
    belady = by_title["Belady OPT"]  # the co-cited classic, an external work
    assert belady.score.co_citation > 0
    assert belady.paper.doi == "10.1/b"
    idx = by_title["page replacement caching"]  # a verified index paper
    assert idx.paper.source == "index" and idx.paper.dblp_key == "k1"
    assert idx.bibtex.startswith("@") and idx.cite_key in idx.bibtex
    assert "page replacement caching" in idx.bibtex.lower()
    assert idx.evidence and idx.verdict == "supports"
    assert res.kind == "topic"
    assert res.cite_command.startswith("\\cite{")
    tr = res.trace
    assert [s.action["tool"] for s in tr.steps] == ["search_index", "co_cited", "stop"]
    assert all(s.raw_error is None for s in tr.steps)
    # the crawler's co_cited call, then the tail's citation closure
    assert [c.tool for c in tr.tool_calls] == ["search_index", "co_cited", "co_cited"]
    assert tr.closure == tr.tool_calls[-1]
    # Belady (x:W9) is accepted, but only index nodes seed the closure
    assert "x:W9" not in tr.closure.args["nodes"]
    assert all(n.startswith("p:") for n in tr.closure.args["nodes"])
    assert tr.kind_confidence == 0.9
    # every LLM call of this claim, analysis to judge, is counted
    assert tr.llm_tokens == fast.tokens_used + judge.tokens_used > 0


async def test_low_confidence_merges_without_double_count(tiny_index):
    fast = fast_llm(
        [
            act("search_index", query="page replacement caching"),
            act("search_index", query=CLAIM.text),  # method strategy
            act("co_cited", nodes=["p:1", "p:2"], k=5),
            act("co_cited", nodes=["p:1", "p:2", "p:3", "p:4"], k=5),
            act("stop"),
        ],
        confidence=0.3,
        kind="method",
    )
    deps = make_deps(tiny_index, fast)
    res = await find_for_claim_agent(CLAIM, deps, Settings(), this_year=2026)

    assert [s.action["tool"] for s in res.trace.steps][2:] == ["co_cited"] * 2 + [
        "stop"
    ]
    assert all(s.raw_error is None for s in res.trace.steps)
    first = next(u for _, u, s in fast.calls if s is Action)
    assert f"Suggested queries: page replacement caching; {CLAIM.text}" in first
    assert res.kind == "topic"  # an unsure type is judged as topic
    keys = [r.paper.key for r in res.recommendations]
    assert len(keys) == len(set(keys))
    by_title = {r.paper.title: r for r in res.recommendations}
    belady, p5 = by_title["Belady OPT"], by_title["garbage collection latency"]
    # co-citation counts are taken once from the merged board (max, not sum):
    # Belady 4 and p:5 2 -> 0.5; summing both calls would give 4/6.
    ratio = p5.score.co_citation / belady.score.co_citation
    assert abs(ratio - 0.5) < 1e-9


async def test_second_round_gets_four_steps(tiny_index):
    check = SelfCheck(missing_aspects=["paging"], issues=[], queries=["paging"])
    round2 = [act("search_index", query=f"q{i}") for i in range(6)]
    fast = fast_llm(
        [act("search_index", query="page replacement caching"), act("stop"), *round2],
        [check],
    )
    deps = make_deps(tiny_index, fast)
    res = await find_for_claim_agent(CLAIM, deps, Settings(), this_year=2026)
    assert [s.round for s in res.trace.steps] == [1, 1, 2, 2, 2, 2]
    assert res.trace.stop_reason == "model; round 2: steps"


async def test_second_round_skipped_when_no_time_left(tiny_index):
    clock = Clock()

    def late():
        clock.t = 1000.0  # the self-check finishes after the claim's time budget

    check = SelfCheck(missing_aspects=["paging"], issues=[], queries=["paging"])
    fast = fast_llm(
        [act("search_index", query="page replacement caching"), act("stop")],
        [check],
        on_check=late,
    )
    deps = make_deps(tiny_index, fast)
    res = await find_for_claim_agent(
        CLAIM, deps, Settings(), this_year=2026, clock=clock
    )
    assert [s.name for s in res.trace.stages] == FIRST + TAIL_CLOSURE
    assert schemas(fast).count(Action) == 2
    assert res.trace.stop_reason == "model; round 2 skipped: no time left"
    assert not any(c.args.get("query") == "paging" for c in res.trace.tool_calls)
    assert res.recommendations  # the tail still runs on the first round's board


async def test_second_round_budget_is_what_remains(tiny_index):
    clock = Clock()
    settings = Settings(agent=AgentBudget(max_seconds=60.0))

    def mid():
        clock.t = 50.0

    check = SelfCheck(missing_aspects=["paging"], issues=[], queries=["paging"])
    prompts = []
    fast = fast_llm(
        [act("search_index", query="page replacement caching"), act("stop")],
        [check],
        on_check=mid,
    )
    inner = fast.handler

    def spy(system, user, schema):
        prompts.append(user)
        return inner(system, user, schema)

    fast.handler = spy
    deps = make_deps(tiny_index, fast)
    await find_for_claim_agent(CLAIM, deps, settings, this_year=2026, clock=clock)
    round2 = [
        u for u, (_, _, s) in zip(prompts, fast.calls, strict=True) if s is Action
    ]
    assert "Budget left: 4 steps, 10 s" in round2[-1]


async def test_agent_tokens_are_per_claim_under_concurrency(tiny_index):
    class SlowLLM(FakeLLM):
        async def complete_json(self, system, user, schema):
            await asyncio.sleep(0)  # let the other claim run in between
            return await super().complete_json(system, user, schema)

    def deps_for(n):
        fast = SlowLLM(fast_llm([], [COVERED] * n).handler)
        judge = SlowLLM(quoting_judge().handler)
        return make_deps(tiny_index, fast, judge)

    alone = await find_for_claim_agent(CLAIM, deps_for(1), Settings(), this_year=2026)
    deps = deps_for(2)
    both = await asyncio.gather(
        *(find_for_claim_agent(CLAIM, deps, Settings(), this_year=2026) for _ in "ab")
    )
    assert alone.trace.llm_tokens > 0
    assert [r.trace.llm_tokens for r in both] == [alone.trace.llm_tokens] * 2


async def test_expensive_preview_judge_does_not_skip_second_round(tiny_index):
    from citescout.llm import record_tokens

    clock = Clock()
    judge = quoting_judge()
    inner = judge.handler

    def costly(system, user, schema):
        record_tokens(100_000)  # far above the 30k crawl budget
        clock.t += 1000.0  # and far above its 60 s
        return inner(system, user, schema)

    judge.handler = costly
    check = SelfCheck(missing_aspects=["paging"], issues=[], queries=["paging"])
    fast = fast_llm(
        [act("search_index", query="page replacement caching"), act("stop")], [check]
    )
    deps = make_deps(tiny_index, fast, judge)
    res = await find_for_claim_agent(
        CLAIM, deps, Settings(), this_year=2026, clock=clock
    )
    # the judge runs outside the crawl budget: round two still runs
    assert [s.name for s in res.trace.stages] == FIRST + ["crawl2"] + TAIL_CLOSURE
    assert res.trace.stop_reason == "model; round 2: model"
    assert res.trace.llm_tokens > 100_000  # the claim total still counts the judge


async def test_preview_judgment_not_reused_for_replaced_paper(tiny_index):
    """A web duplicate judged in the preview is replaced by the index row in round two;
    the tail re-judges the index paper on its own abstract."""
    web = Paper(
        title="page replacement caching",  # same paper key as the index row p:1
        abstract="Web copy about page replacement caching for websites.",
    )
    src = FakeSource("fake", {"page replacement caching": [web]})
    check = SelfCheck(
        missing_aspects=[], issues=[], queries=["page replacement caching"]
    )
    fast = fast_llm(
        [act("web_search", query="page replacement caching"), act("stop")], [check]
    )
    judge = quoting_judge()
    deps = make_deps(tiny_index, fast, judge, web=[src])
    res = await find_for_claim_agent(CLAIM, deps, Settings(), this_year=2026)

    assert judged_titles(judge).count("page replacement caching") == 2
    rec = next(r for r in res.recommendations if r.paper.title == web.title)
    assert rec.paper.source == "index"
    index_abstract = tiny_index.get("p:1").abstract
    assert rec.evidence and rec.evidence in index_abstract
    assert "Web copy" not in rec.evidence


async def test_seeded_only_round_two_seed_reaches_judge(tiny_index):
    """Round two runs out of time after its seed searches: the unscored seeds still
    compete on rerank score with the already-reranked candidates."""
    clock = Clock()

    class LateEmbedder(FakeEmbedder):
        async def embed(self, texts):
            clock.t += 1000.0  # only the seed search embeds (round one is keyword-only)
            return await super().embed(texts)

    words = ["garbage", "scheduler", "flash", "kernel", "network", "transaction"]
    round1 = [act("search_index", query=w, k=1, use_vector=False) for w in words]
    check = SelfCheck(
        missing_aspects=[], issues=[], queries=["page replacement caching"]
    )
    fast = fast_llm([*round1, act("stop")], [check])
    judge = quoting_judge()
    deps = make_deps(tiny_index, fast, judge)
    deps.embedder = LateEmbedder()
    settings = Settings(reranker=RerankerConfig(max_candidates=5))
    res = await find_for_claim_agent(CLAIM, deps, settings, this_year=2026, clock=clock)

    assert res.trace.stop_reason.endswith("round 2: seeded only, no time left")
    assert "page replacement caching" in judged_titles(judge)
    assert "page replacement caching" in {r.paper.title for r in res.recommendations}


async def test_preview_skipped_batches_counted(tiny_index):
    calls = []
    judge = quoting_judge()
    inner = judge.handler

    def flaky(system, user, schema):
        calls.append(1)
        if len(calls) == 1:
            return "not json"  # the first preview batch is skipped
        return inner(system, user, schema)

    judge.handler = flaky
    fast = fast_llm(
        [act("search_index", query="page replacement caching"), act("stop")]
    )
    deps = make_deps(tiny_index, fast, judge)
    res = await find_for_claim_agent(CLAIM, deps, Settings(), this_year=2026)
    assert res.trace.skipped_batches == 1
    assert res.recommendations  # the tail judged the skipped papers again


async def test_settings_k_overrides_per_kind_k(tiny_index):
    def run(settings):
        fast = fast_llm(
            [
                act("search_index", query="page replacement caching"),
                act("co_cited", nodes=["p:1", "p:2", "p:3", "p:4"], k=5),
                act("stop"),
            ]
        )
        deps = make_deps(tiny_index, fast)
        return find_for_claim_agent(CLAIM, deps, settings, this_year=2026)

    assert len((await run(Settings())).recommendations) == 5
    assert len((await run(Settings(k=10))).recommendations) > 5
    assert len((await run(Settings(k=1))).recommendations) == 1


class FailingReranker:
    async def rerank(self, query, papers):
        raise RuntimeError("the reranker needs: pip install 'citescout[local]'")


async def test_degraded_sources_reported_in_agent(tiny_index):
    fast = fast_llm(
        [
            act("search_index", query="page replacement caching"),
            act("web_search", query="page replacement caching"),
            act("stop"),
        ]
    )
    deps = make_deps(tiny_index, fast, web=[FakeSource("openalex", fail=True)])
    deps.reranker = FailingReranker()
    res = await find_for_claim_agent(CLAIM, deps, Settings(), this_year=2026)
    assert res.recommendations
    assert set(res.trace.degraded_sources) == {"reranker", "web:openalex"}


class CountingSource(FakeSource):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.searches = 0

    async def search(self, query, limit):
        self.searches += 1
        return await super().search(query, limit)


async def test_at_most_three_web_searches_per_claim(tiny_index):
    """Further web_search calls are refused with a note and still count as steps (M7)."""
    fast = fast_llm(
        [act("web_search", query=f"page replacement {i}") for i in range(5)]
        + [act("stop")]
    )
    src = CountingSource("openalex")
    deps = make_deps(tiny_index, fast, web=[src])
    res = await find_for_claim_agent(CLAIM, deps, Settings(), this_year=2026)
    assert src.searches == 3
    web = [c for c in res.trace.tool_calls if c.tool == "web_search"]
    assert len(web) == 5
    assert all("refused" in c.note for c in web[3:])
    assert not any("refused" in c.note for c in web[:3])
    assert res.trace.budget.steps_round1 == 6  # 5 web_search steps + stop
    assert res.trace.degraded_sources == []  # a refusal is not a degradation


async def test_agent_closure_adds_cocited_classic(tiny_index):
    """The crawler only searches; Belady (x:W9), cited by the accepted papers, enters
    through the citation closure in the tail, judged on its own abstract."""
    fast = fast_llm(
        [act("search_index", query="page replacement caching"), act("stop")]
    )
    judge = quoting_judge(("caching", "paging", "replacement"))
    deps = make_deps(tiny_index, fast, judge)
    res = await find_for_claim_agent(CLAIM, deps, Settings(), this_year=2026)

    tr = res.trace
    assert [s.name for s in tr.stages] == FIRST + TAIL_CLOSURE
    assert [c.tool for c in tr.tool_calls] == ["search_index", "co_cited"]
    assert tr.closure == tr.tool_calls[-1]
    assert tr.stages[len(FIRST) + 2].count_out >= 1  # the closure stage
    # Belady is judged once, in the last (closure) judge call only
    assert judged_titles(judge).count("Belady OPT") == 1
    last = judge.calls[-1][1]
    assert "Title: Belady OPT" in last
    belady = next(r for r in res.recommendations if r.paper.title == "Belady OPT")
    assert belady.evidence and belady.evidence in BELADY.abstract
    assert belady.score.co_citation > 0
    # the closure judge is counted in the claim's tokens (outside the crawl budget)
    assert tr.llm_tokens == fast.tokens_used + judge.tokens_used
    crawl_calls = schemas(fast).count(Action) + schemas(fast).count(SelfCheck)
    assert tr.budget.crawl_tokens == crawl_calls * 10  # FakeLLM: 10 per call


async def test_agent_method_claim_has_no_closure(tiny_index):
    fast = fast_llm(
        [act("search_index", query="page replacement caching"), act("stop")],
        kind="method",
    )
    deps = make_deps(tiny_index, fast)
    res = await find_for_claim_agent(CLAIM, deps, Settings(), this_year=2026)
    assert res.kind == "method"
    assert [s.name for s in res.trace.stages] == FIRST + TAIL
    assert [c.tool for c in res.trace.tool_calls] == ["search_index"]
    assert res.trace.closure is None


async def test_agent_trace_records_topic_and_synonyms(tiny_index):
    fast = fast_llm(
        [act("search_index", query="page replacement caching"), act("stop")],
        topic="page replacement",
        synonyms=("cache eviction",),
    )
    deps = make_deps(tiny_index, fast)
    res = await find_for_claim_agent(CLAIM, deps, Settings(), this_year=2026)
    assert res.trace.topic == "page replacement"
    assert res.trace.synonyms == ["cache eviction"]


async def test_agent_method_claim_trace_has_no_topic(tiny_index):
    fast = fast_llm(
        [act("search_index", query="page replacement caching"), act("stop")],
        kind="method",
        topic="page replacement",
        synonyms=("cache eviction",),
    )
    deps = make_deps(tiny_index, fast)
    res = await find_for_claim_agent(CLAIM, deps, Settings(), this_year=2026)
    assert res.trace.topic == "" and res.trace.synonyms == []


FLASH = Proposed(title="flash storage wear", year=2020)


async def test_agent_suggest_papers_adds_candidates_and_counts(tiny_index):
    fast = fast_llm(
        [act("suggest_papers"), act("stop")],
        proposals=[FLASH, Proposed(title="Nope X")],
    )
    deps = make_deps(tiny_index, fast, quoting_judge(("flash",)))
    on = Settings(ablation=AblationConfig(use_suggest=True))
    res = await find_for_claim_agent(CLAIM, deps, on, this_year=2026)
    tr = res.trace
    assert tr.steps[0].action["tool"] == "suggest_papers"
    assert tr.steps[0].tool is not None and tr.steps[0].tool.returned == 1
    assert tr.suggest is not None and (tr.suggest.proposed, tr.suggest.matched) == (
        2,
        1,
    )
    assert "flash storage wear" in {r.paper.title for r in res.recommendations}
    assert all("suggest" in b.found_by for b in tr.board if "flash" in b.title)
    # the suggest call is a step and its tokens are inside the crawl budget
    assert tr.budget.steps_round1 == 2
    crawl_calls = sum(1 for s in schemas(fast) if s in (Action, _Proposals))
    assert tr.budget.crawl_tokens >= crawl_calls * 10


async def test_agent_suggest_off_is_invalid_and_hidden(tiny_index):
    fast = fast_llm([act("suggest_papers")], proposals=[FLASH])
    deps = make_deps(tiny_index, fast)
    off = Settings(ablation=AblationConfig(use_suggest=False))
    res = await find_for_claim_agent(CLAIM, deps, off, this_year=2026)
    assert _Proposals not in schemas(fast)
    assert res.trace.suggest is None
    assert (
        "unknown tool" in res.trace.steps[0].raw_error
    )  # refused like an unknown tool
    assert res.trace.steps[0].tool is None
    assert all("suggest_papers" not in s for s, _, sc in fast.calls if sc is Action)
    on = fast_llm([act("stop")])
    cfg = Settings(ablation=AblationConfig(use_suggest=True))
    await find_for_claim_agent(CLAIM, make_deps(tiny_index, on), cfg)
    assert any("suggest_papers" in s for s, _, sc in on.calls if sc is Action)
