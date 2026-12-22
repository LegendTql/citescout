"""Workflow B: analyze -> Crawler -> preview judge -> self-check -> (Crawler round 2)
-> shared tail (rerank, judge, citation closure, rank, gate, BibTeX).

Budgets (`Settings.agent`, spec §6.3) cover the crawl loop only: both Crawler rounds,
the self-check and its seed searches, metered by `_CrawlBudget` (wall time and a
context-local token counter around those calls). Analysis, the preview judge, rerank,
the final judge, ranking and the gate run outside it; when it is used up, the rest of
the workflow runs on what was found. The tail's citation closure (topic claims) uses
the same toolbox and board and also runs outside it. Each Crawler round gets what
remains; the self-check round gets at most `ROUND2_STEPS` steps. Both rounds share one
candidate board, so a paper found twice is merged (scores and co-citation counts by
max, never summed). `trace.llm_tokens` is the whole claim's total.

The self-check round is seeded in code: every self-check query is run as a
`search_index` call before the Crawler continues, with those queries as its
suggestions and the missing aspects listed first.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import date

from citescout.agent.crawler import CrawlResult, run_crawler
from citescout.agent.selfcheck import PREVIEW, self_check
from citescout.agent.tools import Candidate, CandidateBoard, Toolbox
from citescout.config import AgentBudget, Settings, effective_tiers
from citescout.index import SearchFilters
from citescout.llm import count_tokens
from citescout.models import (
    BudgetUsed,
    Claim,
    ClaimAnalysis,
    ClaimResult,
    ClaimTrace,
    Judgment,
)
from citescout.pipeline.claims import analyze_claim
from citescout.pipeline.local import (
    SEARCH_K,
    Known,
    add_degraded,
    judge_candidates,
    judging_kind,
    known_judgments,
    rerank_query,
    rerank_top,
    result_kind,
    shared_tail,
    strategy_queries,
    suggest_stats,
)
from citescout.pipeline.run import Deps, _CiteKeys, _Timer

ROUND2_STEPS = 4
MAX_WEB_SEARCHES = 3  # per claim, both rounds; further calls are refused (paid API)
_VERDICT_ORDER = {"supports": 0, "partial": 1, "no": 2}


class _CrawlBudget:
    """Time and tokens spent inside the crawl loop (Crawler rounds, self-check, seeds)."""

    def __init__(self, agent: AgentBudget, clock: Callable[[], float]) -> None:
        self.agent = agent
        self.clock = clock
        self.seconds = 0.0
        self.tokens = 0

    @asynccontextmanager
    async def metered(self) -> AsyncIterator[None]:
        t0 = self.clock()
        with count_tokens() as counter:
            try:
                yield
            finally:
                self.seconds += self.clock() - t0
                self.tokens += counter.tokens

    def remaining(self, steps: int) -> tuple[AgentBudget | None, str]:
        """What is left as a Crawler budget, or (None, what ran out)."""
        seconds = self.agent.max_seconds - self.seconds
        left = self.agent.max_tokens - self.tokens
        if seconds <= 0:
            return None, "time"
        if left <= 0:
            return None, "token"
        return AgentBudget(
            max_steps=steps,
            max_candidates=self.agent.max_candidates,
            max_seconds=seconds,
            max_tokens=left,
            low_score=self.agent.low_score,
        ), ""


def _dedup(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out = []
    for s in items:
        if s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
    return out


async def find_for_claim_agent(
    claim: Claim,
    deps: Deps,
    settings: Settings,
    published_before: date | None = None,
    this_year: int | None = None,
    *,
    cite_keys: _CiteKeys | None = None,
    clock: Callable[[], float] = time.monotonic,
    exclude: set[str] | frozenset[str] = frozenset(),
    exclude_keys: set[str] | frozenset[str] = frozenset(),
) -> ClaimResult:
    """Find references for one claim with the Crawler agent (workflow B).

    `trace.llm_tokens` counts only this claim's LLM calls, also when claims run
    concurrently. Never raises for invalid model output or transient LLM errors.
    `exclude` (index nodes) and `exclude_keys` (DOIs, title keys) remove the paper
    under evaluation from every tool result (see `Toolbox`).
    """
    t0 = clock()
    with count_tokens() as tokens:
        res = await _agent(
            claim,
            deps,
            settings,
            published_before,
            this_year,
            cite_keys,
            clock,
            exclude,
            exclude_keys,
        )
    res.trace.llm_tokens = tokens.tokens
    if res.trace.budget is not None:
        res.trace.budget.claim_seconds = clock() - t0
    return res


async def _agent(
    claim: Claim,
    deps: Deps,
    settings: Settings,
    published_before: date | None,
    this_year: int | None,
    cite_keys: _CiteKeys | None,
    clock: Callable[[], float],
    exclude: set[str] | frozenset[str],
    exclude_keys: set[str] | frozenset[str],
) -> ClaimResult:
    spent = _CrawlBudget(settings.agent, clock)
    trace = ClaimTrace()
    timer = _Timer(trace)

    analysis = await analyze_claim(claim, deps.fast_llm, settings.budget.max_queries)
    trace.kind_confidence = analysis.confidence
    analysis = analysis.model_copy(
        update={
            "queries": strategy_queries(
                claim, analysis, settings.ablation.use_claim_types
            )
        }
    )
    timer.stage("analyze", 1, len(analysis.queries))

    filters = (
        SearchFilters(published_before=published_before) if published_before else None
    )
    board = CandidateBoard(settings.agent.max_candidates, settings.agent.low_score)
    toolbox = Toolbox(
        deps.index,
        deps.embedder,
        deps.sources,
        filters,
        exclude=exclude,
        board=board,
        exclude_keys=exclude_keys,
        ablation=settings.ablation,
        max_web_searches=MAX_WEB_SEARCHES,
        extra_tiers=effective_tiers(settings),
    )

    reranker = deps.reranker if settings.ablation.use_reranker else None
    rq = rerank_query(claim, analysis, settings)

    async def crawl(a: ClaimAnalysis, steps: int, rnd: int) -> CrawlResult | str:
        """Run one Crawler round, or return what ran out before it could start."""
        budget, out = spent.remaining(steps)
        if budget is None:
            return f"no {out} left"
        async with spent.metered():
            res = await run_crawler(
                claim,
                a,
                toolbox,
                board,
                deps.fast_llm,
                reranker,
                budget,
                clock,
                rerank_query=rq,
            )
        trace.steps += [s.model_copy(update={"round": rnd}) for s in res.steps]
        return res

    first = await crawl(analysis, settings.agent.max_steps, 1)
    if isinstance(first, str):
        trace.stop_reason = f"skipped: {first}"
        timer.stage("crawl", 0, len(board))
    else:
        trace.stop_reason = first.stop_reason
        timer.stage("crawl", len(first.steps), len(board))

    # preview: the judged top 50 (judgments are reused by the tail), best first
    kind = judging_kind(analysis, settings)
    known: Known | None = None
    if settings.ablation.use_selfcheck:
        selected = await rerank_top(
            claim, board, deps, settings, trace.degraded_sources, analysis
        )
        judged, trace.skipped_batches = await judge_candidates(
            claim, selected, deps, settings, kind, analysis=analysis
        )
        known = known_judgments(judged)
        preview: list[tuple[Candidate, Judgment]] = sorted(
            judged, key=lambda cj: _VERDICT_ORDER[cj[1].verdict]
        )  # stable: rerank order within a verdict
        async with spent.metered():
            check = await self_check(claim, analysis, preview[:PREVIEW], deps.fast_llm)
        trace.selfcheck = check
        timer.stage("selfcheck", len(judged), len(check.queries))

        if check.missing_aspects or check.queries:
            _, out = spent.remaining(ROUND2_STEPS)
            if out:
                trace.stop_reason += f"; round 2 skipped: no {out} left"
            else:
                async with spent.metered():
                    for q in check.queries:
                        await toolbox.search_index(q, SEARCH_K)
                second_analysis = analysis.model_copy(
                    update={
                        "queries": check.queries or analysis.queries,
                        "aspects": _dedup(check.missing_aspects + analysis.aspects),
                    }
                )
                second = await crawl(second_analysis, ROUND2_STEPS, 2)
                if isinstance(second, str):
                    trace.stop_reason += f"; round 2: seeded only, {second}"
                    timer.stage("crawl2", 0, len(board))
                else:
                    trace.stop_reason += f"; round 2: {second.stop_reason}"
                    timer.stage("crawl2", len(second.steps), len(board))

    trace.tool_calls = list(toolbox.calls)
    trace.suggest = suggest_stats(trace.tool_calls)
    add_degraded(trace.degraded_sources, toolbox.degraded)
    trace.budget = BudgetUsed(
        steps_round1=sum(1 for s in trace.steps if s.round == 1),
        steps_round2=sum(1 for s in trace.steps if s.round == 2),
        max_steps=settings.agent.max_steps,
        max_steps_round2=ROUND2_STEPS,
        candidates=len(board),
        max_candidates=settings.agent.max_candidates,
        crawl_seconds=spent.seconds,
        max_seconds=settings.agent.max_seconds,
        crawl_tokens=spent.tokens,
        max_tokens=settings.agent.max_tokens,
    )
    recs = await shared_tail(
        claim,
        analysis,
        board,
        deps,
        settings,
        trace,
        cite_keys=cite_keys,
        this_year=this_year,
        timer=timer,
        known=known,
        published_before=published_before,
        toolbox=toolbox,
    )
    keys = ",".join(r.cite_key for r in recs)
    return ClaimResult(
        claim=claim,
        recommendations=recs,
        cite_command=f"\\cite{{{keys}}}" if recs else "",
        trace=trace,
        kind=result_kind(kind),
    )
