"""Baseline A: a fixed-order pipeline over the local tools, and the shared tail.

`shared_tail` (rerank -> judge -> citation closure -> rank -> gate -> BibTeX) is also
used by the agent.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Sequence
from datetime import date

from citescout.agent.tools import Candidate, CandidateBoard, Toolbox
from citescout.config import Settings, effective_tiers
from citescout.index import SearchFilters
from citescout.index.db import title_key
from citescout.llm import count_tokens
from citescout.models import (
    BoardEntry,
    Claim,
    ClaimAnalysis,
    ClaimKind,
    ClaimResult,
    ClaimTrace,
    JudgedEntry,
    Judgment,
    Paper,
    Recommendation,
    SuggestFunnel,
    SuggestStats,
    ToolCallTrace,
)
from citescout.pipeline.claims import analyze_claim
from citescout.pipeline.gate import EVIDENCE_DROPPED, check_existence, confirm_evidence
from citescout.pipeline.paper_memory import current_memory
from citescout.pipeline.rank import (
    CUTOFF_COUNTS_NOTE,
    cutoff_weights,
    preference_score,
    rank_candidates,
)
from citescout.pipeline.relevance import judge
from citescout.pipeline.run import Deps, _CiteKeys, _Timer
from citescout.pipeline.suggest import propose

log = logging.getLogger(__name__)

LOW_CONFIDENCE = 0.6
MAX_BOARD = 200
MAX_CITED_LIKE_TEXTS = 3  # claim text plus extra query texts
SEARCH_K = 20
EXPAND_TOP = 5
CO_CITED_TOP = 10
MIN_CANDIDATES = 3
TRACE_BOARD = 20
IN_FIELD_CUTOFF_NOTE = CUTOFF_COUNTS_NOTE  # old name


def suggest_stats(calls: list[ToolCallTrace]) -> SuggestStats | None:
    """The `suggest_papers` stats summed over `calls`; None when none ran (a disabled
    or failed call carries no stats JSON in its note)."""
    total: SuggestStats | None = None
    for c in calls:
        if c.tool != "suggest_papers":
            continue
        try:
            s = SuggestStats.model_validate(json.loads(c.note))
        except ValueError:
            continue
        total = total or SuggestStats()
        total.proposed += s.proposed
        total.matched += s.matched
        total.dropped += s.dropped
        total.unverified += s.unverified
    return total


def effective_kind(analysis: ClaimAnalysis) -> ClaimKind:
    """Judging kind: an unsure type is judged as `topic` (the lenient strategy)."""
    return analysis.kind if analysis.confidence >= LOW_CONFIDENCE else "topic"


def judging_kind(analysis: ClaimAnalysis, settings: Settings) -> ClaimKind | None:
    """The kind for judging and ranking; None when claim types are ablated (v1 rules)."""
    return effective_kind(analysis) if settings.ablation.use_claim_types else None


def result_kind(kind: ClaimKind | None) -> ClaimKind:
    """`ClaimResult.kind`: with claim types ablated every claim counts as `topic`."""
    return kind or "topic"


def _top(cands: list[Candidate], by: str) -> list[Candidate]:
    def score(c: Candidate) -> float:
        v = getattr(c, by)
        return float("-inf") if v is None else float(v)

    return sorted(cands, key=score, reverse=True)


SUGGEST_K = 10  # papers the model is asked for (Toolbox.suggest_papers default)
MIN_CONSENSUS = 2  # voters needed for a consensus place
MIN_PREFERENCE = 0.5  # preference score for a preference place
BIB_IN = 3  # `Candidate.bib` for a paper in the draft's bibliography (+ its links)


def _select(
    cands: list[Candidate],
    n: int,
    consensus_reserve: int = 0,
    preference_reserve: int = 0,
    bib_reserve: int = 0,
) -> list[Candidate]:
    """Top `n` of `cands`; a fifth of the slots is reserved for co-cited works, and up
    to `consensus_reserve` for works that at least `MIN_CONSENSUS` of the top
    candidates cite (`Candidate.consensus`, set for topic claims).

    Candidates scored by the reranker come first, by that score; the rest follow by
    hybrid score. Graph-only candidates have no hybrid score, so a plain hybrid top-n
    would drop them.
    """
    reserve = n // 5
    co = [c for c in _top(cands, "co_citation") if c.co_citation > 0][:reserve]
    seen = {c.node for c in co}
    agreed = [
        c
        for c in sorted(cands, key=lambda c: (-c.consensus, -(c.hybrid or 0.0)))
        if c.consensus >= MIN_CONSENSUS and c.node not in seen
    ][: max(0, min(consensus_reserve, n - len(co)))]
    seen |= {c.node for c in agreed}
    liked = [
        c
        for c in sorted(cands, key=lambda c: (-c.preference, -(c.hybrid or 0.0)))
        if c.preference >= MIN_PREFERENCE and c.node not in seen
    ][: max(0, min(preference_reserve, n - len(co) - len(agreed)))]
    seen |= {c.node for c in liked}
    taken = len(co) + len(agreed) + len(liked)
    in_bib = [
        c
        for c in sorted(cands, key=lambda c: (-c.bib, -(c.hybrid or 0.0)))
        if c.bib > 0 and c.node not in seen
    ][: max(0, min(bib_reserve, n - taken))]
    seen |= {c.node for c in in_bib}
    ordered = sorted(
        _top(cands, "hybrid"), key=lambda c: (c.rerank is None, -(c.rerank or 0.0))
    )  # stable: hybrid order within the unscored ones
    rest = [c for c in ordered if c.node not in seen]
    return (rest[: n - taken - len(in_bib)] + co + agreed + liked + in_bib)[:n]


def rerank_query(
    claim: Claim, analysis: ClaimAnalysis | None, settings: Settings
) -> str:
    """The cross-encoder query: the claim text, except for topic claims, where the
    vague sentence is replaced by topic + synonyms + hypothetical abstract."""
    if analysis is None or judging_kind(analysis, settings) != "topic":
        return claim.text
    parts = [analysis.topic, *analysis.synonyms, analysis.hypothetical_abstract]
    return "\n".join(p.strip() for p in parts if p and p.strip()) or claim.text


async def rerank_top(
    claim: Claim,
    board: CandidateBoard,
    deps: Deps,
    settings: Settings,
    degraded: list[str] | None = None,
    analysis: ClaimAnalysis | None = None,
) -> list[Candidate]:
    """The top `reranker.max_candidates` candidates, cross-encoder scored, best first.

    First the unscored candidates are scored, at most `max_candidates` of them (topic
    claims: `rerank_pool_topic`, so a candidate the first-stage score ranks low can
    still reach the judge on its cross-encoder score) (chosen
    as `_select` would choose among them: hybrid order, co-cited reserve), so new
    candidates compete with already-scored ones on the same score. Then `_select`
    picks from the whole board. Without a reranker (or when it fails) unscored
    candidates keep the hybrid order, after any scored ones; a failure adds
    "reranker" to `degraded`.
    """
    n = settings.reranker.max_candidates
    keep = settings.reranker.consensus_reserve
    liked = settings.preferences.reserve if settings.preferences.enabled else 0
    bib = settings.reranker.bib_reserve if settings.slots.use_bib else 0
    pool = n
    if analysis is not None and judging_kind(analysis, settings) == "topic":
        pool = max(n, settings.reranker.rerank_pool_topic)
    todo = _select([c for c in board.all() if c.rerank is None], pool, keep, liked, bib)
    await _rerank(claim, todo, deps, settings, degraded, analysis)
    selected = _select(board.all(), n, keep, liked, bib)
    selected.sort(key=lambda c: (c.rerank is None, -(c.rerank or 0.0)))  # stable
    return selected


async def _rerank(
    claim: Claim,
    cands: list[Candidate],
    deps: Deps,
    settings: Settings,
    degraded: list[str] | None,
    analysis: ClaimAnalysis | None,
) -> None:
    """Set the cross-encoder score of `cands` (query: `rerank_query`). Without a
    reranker they stay unscored; a failure also adds "reranker" to `degraded`."""
    reranker = deps.reranker if settings.ablation.use_reranker else None
    if reranker is None or not cands:
        return
    try:
        scores = await reranker.rerank(
            rerank_query(claim, analysis, settings), [c.paper for c in cands]
        )
        pairs = list(zip(cands, scores, strict=True))
    except Exception as exc:  # noqa: BLE001 - fall back to hybrid order
        log.warning("reranker failed (%r); ordering by hybrid score", exc)
        if degraded is not None:
            add_degraded(degraded, ["reranker"])
    else:
        for c, sc in pairs:
            c.rerank = sc


def same_work(a: Paper, b: Paper) -> bool:
    """Same title key and both years known within one year (e.g. a web copy of an
    index row, or a conference and a journal version under different keys)."""
    if a.year is None or b.year is None or abs(a.year - b.year) > 1:
        return False
    return title_key(a.title) == title_key(b.title)


def add_degraded(into: list[str], names: list[str]) -> None:
    """Append the names not yet in `into` (`ClaimTrace.degraded_sources`), in order."""
    for name in names:
        if name not in into:
            into.append(name)


Known = dict[str, tuple[Paper, Judgment]]

_SOURCE_RANK = {"index": 0, "external": 1, "web": 2}


MAX_SUGGEST_JUDGED = 10  # suggested candidates judged beyond the rerank selection


def suggested_extra(
    board: CandidateBoard,
    selected: list[Candidate],
    limit: int = MAX_SUGGEST_JUDGED,
) -> list[Candidate]:
    """Suggested board candidates not in `selected` (by node or paper key), in board
    insertion order, at most `limit`."""
    nodes = {c.node for c in selected}
    keys = {c.paper.key for c in selected}
    out: list[Candidate] = []
    for c in board.all():
        if "suggest" not in c.found_by or c.node in nodes or c.paper.key in keys:
            continue
        out.append(c)
        nodes.add(c.node)
        keys.add(c.paper.key)
        if len(out) >= limit:
            break
    return out


def one_per_key(cands: list[Candidate]) -> list[Candidate]:
    """One candidate per paper key, in the given order.

    The board can hold different nodes with the same key (a `p:` and an `x:` node, or
    two index rows with the same title). The kept one: source index > external > web,
    then the higher rerank score, then the higher hybrid score.
    """

    def pref(c: Candidate) -> tuple[int, float, float]:
        rerank = c.rerank if c.rerank is not None else float("-inf")
        return (_SOURCE_RANK.get(c.paper.source, 3), -rerank, -c.hybrid)

    best: dict[str, Candidate] = {}
    for c in cands:
        cur = best.get(c.paper.key)
        if cur is None or pref(c) < pref(cur):
            best[c.paper.key] = c
    return [c for c in cands if best[c.paper.key] is c]


async def judge_candidates(
    claim: Claim,
    selected: list[Candidate],
    deps: Deps,
    settings: Settings,
    kind: ClaimKind | None,
    known: Known | None = None,
    analysis: ClaimAnalysis | None = None,
) -> tuple[list[tuple[Candidate, Judgment]], int]:
    """Judge the candidates in order; returns (judged pairs, skipped batches).

    Candidates sharing a paper key are judged once, as one candidate (`one_per_key`),
    so every judgment belongs to exactly one `Paper` and its evidence to that text.

    `known` holds judgments already made for this claim and kind (paper key ->
    (paper, judgment)). One is reused only for the very same `Paper` object: a board
    may swap a web paper for the index row with the same key, and evidence was
    checked against the judged paper's own text.

    `analysis` supplies the topic and synonyms for the topic judge question.
    """
    known = known or {}
    selected = one_per_key(selected)

    def reused(c: Candidate) -> Judgment | None:
        hit = known.get(c.paper.key)
        return hit[1] if hit is not None and hit[0] is c.paper else None

    todo = [c.paper for c in selected if reused(c) is None]
    judgments, skipped = await judge(
        claim,
        todo,
        deps.judge_llm,
        settings.budget.judge_batch,
        kind=kind,
        topic=analysis.topic if analysis else None,
        synonyms=analysis.synonyms if analysis else None,
    )
    fresh = {j.paper_key: j for j in judgments}  # 1:1 with papers (one_per_key)
    out = []
    for c in selected:
        j = reused(c) or fresh.get(c.paper.key)
        if j is not None:
            out.append((c, j))
    return out, skipped


def known_judgments(judged: list[tuple[Candidate, Judgment]]) -> Known:
    """`known` for `judge_candidates` from earlier judged pairs."""
    return {c.paper.key: (c.paper, j) for c, j in judged}


def _judged_entries(judged: list[tuple[Candidate, Judgment]]) -> list[JudgedEntry]:
    return [
        JudgedEntry(
            node=c.node,
            title=c.paper.title,
            verdict=j.verdict,
            reason=j.reason,
            evidence=j.evidence,
            depth=j.depth,
        )
        for c, j in judged
    ]


def accepted_nodes(judged: list[tuple[Candidate, Judgment]], n: int) -> list[str]:
    """Up to `n` accepted (supports/partial) index nodes, the most relevant first: by
    rerank score, then (unscored, or tied) by hybrid score.

    External (`x:`) and web nodes are left out: they have no outgoing citation edges,
    so `co_cited` ignores them and they would only take slots.
    """
    acc = [c for c, j in judged if j.verdict != "no" and c.node.startswith("p:")]
    acc.sort(key=lambda c: (c.rerank is None, -(c.rerank or 0.0), -c.hybrid))
    return [c.node for c in acc[:n]]


def _closure_applies(
    kind: ClaimKind | None,
    deps: Deps,
    settings: Settings,
    toolbox: Toolbox | None,
) -> bool:
    """Topic claims only, with a local index, the graph and the closure switched on."""
    return (
        kind == "topic"
        and toolbox is not None
        and deps.index is not None
        and settings.closure.enabled
        and settings.ablation.use_closure
        and settings.ablation.use_graph
    )


async def citation_closure(
    claim: Claim,
    analysis: ClaimAnalysis,
    board: CandidateBoard,
    toolbox: Toolbox,
    judged: list[tuple[Candidate, Judgment]],
    deps: Deps,
    settings: Settings,
    trace: ClaimTrace,
    known: Known | None = None,
) -> tuple[list[tuple[Candidate, Judgment]], int] | None:
    """Judge the works co-cited by the accepted papers of a topic claim; (new judged
    pairs, accepted nodes used), or None when nothing was accepted (no tool call, no
    judge call).

    `toolbox.co_cited` over up to `Settings.closure.max_accepted` accepted nodes
    (`accepted_nodes`) puts its top `k` works on `board` (the toolbox's board), with
    the toolbox's filters and exclusions and the board's merge rules: a work's
    co-citation count is max-merged, never summed. The works on the board that were
    not judged yet (by node or paper key) are reranked with the same query and judged
    with the same rules (`known` judgments are reused). The call is added to
    `trace.tool_calls` and `trace.closure`.
    """
    if toolbox.board is not board:
        raise ValueError("citation_closure: toolbox.board must be the board passed in")
    nodes = accepted_nodes(judged, settings.closure.max_accepted)
    if not nodes:
        return None
    before = len(toolbox.calls)
    res = await toolbox.co_cited(nodes, settings.closure.k)
    calls = toolbox.calls[before:]
    trace.tool_calls += calls
    trace.closure = calls[-1] if calls else None
    add_degraded(trace.degraded_sources, toolbox.degraded)

    seen_nodes = {c.node for c, _ in judged}
    seen_keys = {c.paper.key for c, _ in judged}
    new: list[Candidate] = []
    for c in res.candidates:
        on_board = board.get(c.node)  # None if the board evicted it at once
        if (
            on_board is None
            or on_board.node in seen_nodes
            or on_board.paper.key in seen_keys
        ):
            continue
        seen_nodes.add(on_board.node)
        new.append(on_board)
    if not new:
        return [], len(nodes)
    await _rerank(
        claim,
        [c for c in new if c.rerank is None],
        deps,
        settings,
        trace.degraded_sources,
        analysis,
    )
    new.sort(key=lambda c: (c.rerank is None, -(c.rerank or 0.0)))  # stable
    extra, skipped = await judge_candidates(
        claim, new, deps, settings, "topic", known, analysis
    )
    trace.skipped_batches += skipped
    return extra, len(nodes)


async def shared_tail(
    claim: Claim,
    analysis: ClaimAnalysis,
    board: CandidateBoard,
    deps: Deps,
    settings: Settings,
    trace: ClaimTrace,
    *,
    cite_keys: _CiteKeys | None = None,
    this_year: int | None = None,
    timer: _Timer | None = None,
    known: Known | None = None,
    published_before: date | None = None,
    toolbox: Toolbox | None = None,
) -> list[Recommendation]:
    """Rerank, judge, close over citations, rank, gate and BibTeX the candidates on
    `board`.

    Only papers the existence gate verified are returned; rejected and unverified
    ones are recorded in `trace`. `known`: judgments already made for this claim
    (see `judge_candidates`). `trace.skipped_batches` is added to, not reset.

    Citation closure (topic claims only, see `citation_closure`): the works co-cited
    by the accepted papers are added through `toolbox` (whose board is `board`, so
    its filters and exclusions apply), judged in one extra batch and ranked with the
    rest; stage "closure" (accepted nodes used -> newly accepted). Skipped without a
    toolbox or index, when nothing was accepted, with the graph ablated, or when
    `Settings.closure.enabled` / `ablation.use_closure` is off.

    Evaluation rule: with `published_before` set, ranking's `in_field` is the number
    of distinct index papers published before the cutoff that cite the candidate
    (`LocalIndex.in_field_before`), never counting the evaluated paper or its twins
    (`toolbox.exclude`); the record `citations` weight moves to `in_field`
    (`cutoff_weights`) and `trace.notes` says so. Without a graph signal (no index,
    or `use_graph` off) `in_field` stays empty. `expand` keeps the order `neighbors`
    returns (by whole-graph in-field counts) and adds none of its own.
    """
    cite_keys = cite_keys or _CiteKeys()
    this_year = this_year if this_year is not None else date.today().year
    timer = timer or _Timer(trace)
    kind = judging_kind(analysis, settings)
    if kind == "topic":  # what the topic judge question and rerank query used
        trace.topic = analysis.topic
        trace.synonyms = list(analysis.synonyms)

    suggested_keys = {c.paper.key for c in board.all() if "suggest" in c.found_by}
    n_matched = sum(1 for c in board.all() if "suggest" in c.found_by)

    # rerank: cross-encoder over the top candidates; without one, order by hybrid score
    selected = await rerank_top(
        claim, board, deps, settings, trace.degraded_sources, analysis
    )
    # suggested candidates outside the selection are judged too (up to a limit)
    extra_suggested = suggested_extra(board, selected)
    await _rerank(
        claim,
        [c for c in extra_suggested if c.rerank is None],
        deps,
        settings,
        trace.degraded_sources,
        analysis,
    )
    selected = selected + extra_suggested
    trace.board = [
        BoardEntry(
            node=c.node,
            title=c.paper.title,
            source=c.paper.source,
            hybrid=c.hybrid,
            rerank=c.rerank,
            co_citation=c.co_citation,
            found_by=sorted(c.found_by),
        )
        for c in selected[:TRACE_BOARD]
    ]
    timer.stage("rerank", len(board), len(selected))

    judged, skipped = await judge_candidates(
        claim, selected, deps, settings, kind, known, analysis
    )
    trace.skipped_batches += skipped
    trace.judged = _judged_entries(judged)
    trace.no_abstract = sum(1 for c in selected if not (c.paper.abstract or "").strip())
    timer.stage("judge", len(selected), len(judged))

    if _closure_applies(kind, deps, settings, toolbox):
        assert toolbox is not None
        closed = await citation_closure(
            claim, analysis, board, toolbox, judged, deps, settings, trace, known
        )
        if closed is not None:
            extra, used = closed
            judged = judged + extra
            trace.judged += _judged_entries(extra)
            trace.no_abstract += sum(
                1 for c, _ in extra if not (c.paper.abstract or "").strip()
            )
            accepted = sum(1 for _, j in extra if j.verdict != "no")
            timer.stage("closure", used, accepted)

    in_field: dict[str, int] = {}
    if deps.index is not None and settings.ablation.use_graph:
        if published_before is not None:
            in_field = await asyncio.to_thread(
                deps.index.in_field_before,
                [c.node for c, _ in judged],
                published_before,
                toolbox.exclude if toolbox else (),
            )
        else:
            for c, _ in judged:
                in_field[c.node] = (await asyncio.to_thread(deps.index.scores, c.node))[
                    0
                ]
    weights = settings.ranking_by_kind[kind] if kind else settings.ranking
    if published_before is not None:
        weights = cutoff_weights(weights, trace)
    if not settings.ablation.use_graph:  # no citation-graph signal may reach ranking
        for c, _ in judged:
            c.co_citation = 0
    bonus = None
    if settings.preferences.enabled and settings.preferences.bonus:
        bonus = {c.node: settings.preferences.bonus * c.preference for c, _ in judged}
    ranked = rank_candidates(judged, weights, this_year, in_field, bonus)
    timer.stage("rank", len(judged), len(ranked))

    limit = settings.k or weights.k
    recs: list[Recommendation] = []
    rec_nodes: list[str] = []
    for cand, j, sc in ranked:
        if len(recs) >= limit:
            break
        outcome = await check_existence(
            cand.paper,
            crossref=deps.crossref,
            dblp=deps.dblp,
            arxiv=deps.arxiv,
            openalex=deps.openalex,
        )
        if outcome.dblp_failed:
            add_degraded(trace.degraded_sources, ["dblp"])
        if outcome.status == "rejected":
            trace.dropped_by_gate.append(cand.paper.key)
            continue
        if outcome.status == "unverified":
            trace.unverified.append(cand.paper.key)
            continue
        assert outcome.paper is not None
        checked = confirm_evidence(j.evidence, j.depth, cand.paper, outcome.paper)
        if checked is None:  # e.g. title evidence missing from the record's title
            trace.dropped_by_gate.append(f"{cand.paper.key} ({EVIDENCE_DROPPED})")
            continue
        verified, evidence = checked
        if any(
            r.paper.key == verified.key or same_work(r.paper, verified) for r in recs
        ):
            continue  # the same record, or the same work under another key
        cite_key, bibtex = await cite_keys.get(verified, deps.dblp)
        recs.append(
            Recommendation(
                paper=verified,
                cite_key=cite_key,
                bibtex=bibtex,
                verdict=j.verdict,
                reason=j.reason,
                evidence=evidence,
                depth=j.depth,
                score=sc,
            )
        )
        if cand.paper.key in suggested_keys:
            rec_nodes.append(cand.node)
    timer.stage("gate", len(ranked), len(recs))
    if n_matched:
        mine = [j for c, j in judged if c.paper.key in suggested_keys]
        trace.suggest_funnel = SuggestFunnel(
            matched=n_matched,
            judged=len(mine),
            accepted=sum(1 for j in mine if j.verdict != "no"),
            recommended=len(rec_nodes),
            recommended_nodes=rec_nodes,
        )
    return recs


async def find_for_claim_local(
    claim: Claim,
    deps: Deps,
    settings: Settings,
    published_before: date | None = None,
    this_year: int | None = None,
    *,
    cite_keys: _CiteKeys | None = None,
    exclude: set[str] | frozenset[str] = frozenset(),
    exclude_keys: set[str] | frozenset[str] = frozenset(),
    cited_like_extra: Sequence[str] = (),
    vector_context: str = "",
    bib_nodes: Sequence[str] = (),
) -> ClaimResult:
    """Baseline A: analyze -> search -> expand -> co-cited -> (web) -> shared tail.

    `trace.llm_tokens` counts only this claim's LLM calls (a context-local counter).
    `exclude` (index nodes) and `exclude_keys` (DOIs, title keys) remove the paper
    under evaluation from every tool result (see `Toolbox`).
    """
    with count_tokens() as tokens:
        res = await _find_local(
            claim,
            deps,
            settings,
            published_before,
            this_year,
            cite_keys,
            exclude,
            exclude_keys,
            cited_like_extra,
            vector_context,
            bib_nodes,
        )
    res.trace.llm_tokens = tokens.tokens
    return res


async def _weak_board(
    claim: Claim,
    board: CandidateBoard,
    deps: Deps,
    settings: Settings,
    trace: ClaimTrace,
    analysis: ClaimAnalysis | None = None,
) -> bool:
    """The best rerank score is below `Settings.agent.low_score`.

    Scores the board first (what the tail would score; the tail reuses the scores).
    Without rerank scores (no reranker, or it failed) the board is not called weak.
    """
    await rerank_top(claim, board, deps, settings, trace.degraded_sources, analysis)
    scores = [c.rerank for c in board.all() if c.rerank is not None]
    return bool(scores) and max(scores) < settings.agent.low_score


def strategy_queries(
    claim: Claim, analysis: ClaimAnalysis, use_types: bool = True
) -> list[str]:
    """The analysis queries; an unsure type adds the method strategy (Task 1 rule):
    the claim text itself, since method papers are found by their distinctive names."""
    queries = list(analysis.queries)
    if use_types and analysis.confidence < LOW_CONFIDENCE and claim.text not in queries:
        queries.append(claim.text)
    return queries


async def _find_local(
    claim: Claim,
    deps: Deps,
    settings: Settings,
    published_before: date | None,
    this_year: int | None,
    cite_keys: _CiteKeys | None,
    exclude: set[str] | frozenset[str],
    exclude_keys: set[str] | frozenset[str],
    cited_like_extra: Sequence[str] = (),
    vector_context: str = "",
    bib_nodes: Sequence[str] = (),
) -> ClaimResult:
    trace = ClaimTrace()
    timer = _Timer(trace)

    analysis = await analyze_claim(claim, deps.fast_llm, settings.budget.max_queries)
    trace.kind_confidence = analysis.confidence
    queries = strategy_queries(claim, analysis, settings.ablation.use_claim_types)
    if claim.fixed_kind:
        # the spot's reason decides the judge's question, not an unsure guess (an
        # unsure guess would be judged as "topic": anything on the subject passes)
        analysis = analysis.model_copy(update={"kind": claim.kind, "confidence": 1.0})
    timer.stage("analyze", 1, len(queries))

    filters = (
        SearchFilters(published_before=published_before) if published_before else None
    )
    board = CandidateBoard(MAX_BOARD, settings.agent.low_score)
    tools = Toolbox(
        deps.index,
        deps.embedder,
        deps.sources,
        filters,
        exclude=exclude,
        board=board,
        exclude_keys=exclude_keys,
        ablation=settings.ablation,
        extra_tiers=effective_tiers(settings),
        context_index=deps.context_index,
        vector_context=vector_context,
    )

    search_queries = queries + (
        [analysis.hypothetical_abstract]
        if analysis.hypothetical_abstract.strip()
        else []
    )
    category = settings.slots.category_suggest and claim.kind == "topic"
    # the suggestion call runs while the index is searched; its verified papers still
    # join the board after the searches, so the board order (and with it ties and
    # evictions) never depends on LLM latency
    proposed = None
    if settings.ablation.use_suggest and deps.index is not None:
        proposed = asyncio.create_task(
            propose(claim.text, analysis, deps.fast_llm, SUGGEST_K, category)
        )
    try:
        await asyncio.gather(*(tools.search_index(q, SEARCH_K) for q in search_queries))
    except BaseException:
        if proposed is not None:
            proposed.cancel()
        raise
    await tools.suggest_papers(
        claim.text,
        analysis,
        deps.fast_llm,
        SUGGEST_K,
        category=category,
        proposed=proposed,
    )
    use_bib = bool(settings.slots.use_bib and bib_nodes and deps.index is not None)
    if use_bib:
        await tools.search_bib(claim.text, bib_nodes, settings.slots.bib_k)
    # the authors' own earlier papers (paper memory) that match the claim
    mem = current_memory()
    if mem is not None and mem.own_papers and deps.index is not None:
        await tools.search_bib(
            claim.text, mem.own_nodes(), settings.slots.own_k, via="own_work"
        )
    timer.stage("search", len(search_queries), len(board))

    if settings.ablation.use_cited_like and deps.context_index is not None:
        before = len(board)
        texts = list(
            dict.fromkeys(
                t for t in (x.strip() for x in (claim.text, *cited_like_extra)) if t
            )
        )[:MAX_CITED_LIKE_TEXTS]
        for text in texts:
            await tools.cited_like(text)
        timer.stage("cited_like", len(texts), len(board) - before)

    before = len(board)
    top = board.top(EXPAND_TOP, "hybrid")
    await asyncio.gather(
        *(tools.expand(c.node, d, SEARCH_K) for c in top for d in ("refs", "cited_by"))
    )
    timer.stage("expand", len(top), len(board) - before)

    before = len(board)
    seeds = [c.node for c in board.top(CO_CITED_TOP, "hybrid")]
    if seeds:
        await tools.co_cited(seeds, k=10)
    # web fallback (accounted to this stage): too few candidates, or all weak
    if len(board) < MIN_CANDIDATES or await _weak_board(
        claim, board, deps, settings, trace, analysis
    ):
        await asyncio.gather(*(tools.web_search(q) for q in queries))
    timer.stage("co_cited", len(seeds), len(board) - before)
    if (
        settings.reranker.consensus_reserve
        and settings.ablation.use_graph
        and deps.index is not None
        and judging_kind(analysis, settings) == "topic"
    ):
        voters = [
            c.node for c in board.top(settings.reranker.consensus_voters, "hybrid")
        ]
        votes = await asyncio.to_thread(
            deps.index.pool_votes, voters, [c.node for c in board.all()]
        )
        for c in board.all():
            c.consensus = votes.get(c.node, 0)
    if use_bib and settings.ablation.use_graph:
        links = await asyncio.to_thread(
            deps.index.bib_links, bib_nodes, [c.node for c in board.all()]
        )
        in_bib = set(bib_nodes)
        for c in board.all():
            c.bib = (BIB_IN if c.node in in_bib else 0) + links.get(c.node, 0)
    elif use_bib:
        in_bib = set(bib_nodes)
        for c in board.all():
            c.bib = BIB_IN if c.node in in_bib else 0
    if settings.preferences.enabled:
        # "recent" is relative to the draft's date: the cutoff under evaluation
        if published_before is not None:
            year = published_before.year
        else:
            year = this_year if this_year is not None else date.today().year
        order = settings.preferences.order_for(claim.kind)
        for c in board.all():
            c.preference = preference_score(
                c.paper,
                year,
                settings.preferences,
                order,
                use_citations=published_before is None,
                co_cited=(
                    c.consensus >= MIN_CONSENSUS or c.co_citation > 0 or c.bib > 0
                ),
            )
    trace.tool_calls = list(tools.calls)
    trace.suggest = suggest_stats(trace.tool_calls)
    add_degraded(trace.degraded_sources, tools.degraded)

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
        published_before=published_before,
        toolbox=tools,
    )
    keys = ",".join(r.cite_key for r in recs)
    return ClaimResult(
        claim=claim,
        recommendations=recs,
        cite_command=f"\\cite{{{keys}}}" if recs else "",
        trace=trace,
        kind=result_kind(judging_kind(analysis, settings)),
    )
