"""The Crawler: a budgeted loop in which the LLM picks one tool per step (workflow B).

Local models call tools poorly, so every step is one JSON `Action` validated in code.
Guarantees kept in code, not in the prompt:
- invalid output gets one repair prompt carrying the error, then the loop stops;
- budgets (steps, wall time, tokens, candidates) are checked before each step and after
  each tool call; results of a call that crosses a budget are kept;
- corrective rule: after two `search_index` calls with a low best rerank score (or no
  rerank score at all: reranker disabled or failing), `stop` is refused once unless a
  new query or `web_search` was tried; a second unremedied `stop` runs `web_search`
  itself before stopping.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

from citescout.agent.tools import Candidate, CandidateBoard, Toolbox
from citescout.config import AgentBudget
from citescout.llm import LLM, TRANSIENT_LLM_ERRORS, TokenCounter, count_tokens
from citescout.models import Claim, ClaimAnalysis, StepTrace, ToolCallTrace
from citescout.pipeline.rerank import Reranker
from citescout.text import normalize_ws

log = logging.getLogger(__name__)

ToolName = Literal[
    "search_index",
    "expand",
    "co_cited",
    "web_search",
    "read_fulltext",
    "suggest_papers",
    "stop",
]
StopReason = Literal["model", "steps", "time", "tokens", "candidates", "invalid_action"]

SUMMARY_MAX = 1500
ASPECT_POOL = 20  # candidates scored per aspect (best by claim rerank)
RERANK_PER_STEP = 50  # unscored board candidates reranked after one tool call
TOP_NODES = 10
RECENT_CALLS = 3

_Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
K_MIN, K_MAX = 1, 20


def _clamp_k(k: int) -> int:
    return min(max(k, K_MIN), K_MAX)


_K = Annotated[int, AfterValidator(_clamp_k)]  # out-of-range k is clamped, not refused
_LIFTED = ("query", "node", "nodes", "direction")  # tool args models put at top level


class _SearchArgs(BaseModel):
    query: _Text
    k: _K = 20
    use_vector: bool = True


class _ExpandArgs(BaseModel):
    node: str
    direction: Literal["refs", "cited_by"]
    k: _K = 20


class _CoCitedArgs(BaseModel):
    nodes: list[str] = Field(min_length=1, max_length=20)
    k: _K = 10


class _WebArgs(BaseModel):
    query: _Text
    k: _K = 10


class _FulltextArgs(BaseModel):
    node: str
    question: _Text


SUGGEST_K_MAX = 10
_SuggestK = Annotated[int, AfterValidator(lambda k: min(max(k, K_MIN), SUGGEST_K_MAX))]


class _SuggestArgs(BaseModel):
    k: _SuggestK = 10


class _StopArgs(BaseModel):
    pass


_ARGS: dict[str, type[BaseModel]] = {
    "search_index": _SearchArgs,
    "expand": _ExpandArgs,
    "co_cited": _CoCitedArgs,
    "web_search": _WebArgs,
    "read_fulltext": _FulltextArgs,
    "suggest_papers": _SuggestArgs,
    "stop": _StopArgs,
}


def _errors(e: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(map(str, err['loc'])) or 'args'}: {err['msg']}"
        for err in e.errors()
    )


class Action(BaseModel):
    """One step chosen by the model. The schema is structural; `checked_args` validates
    the arguments of the chosen tool against the board."""

    tool: ToolName
    args: dict[str, Any] = Field(default_factory=dict)
    why: str = ""

    @model_validator(mode="before")
    @classmethod
    def _lift_args(cls, data: Any) -> Any:
        """Move top-level `query`/`node`/`nodes`/`direction` into `args` (a common
        local-model slip); a key already inside `args` wins."""
        if not isinstance(data, dict) or not any(k in data for k in _LIFTED):
            return data
        args = data.get("args")
        if args is not None and not isinstance(args, dict):
            return data  # left to validation
        data = dict(data)
        args = dict(args or {})
        for key in _LIFTED:
            if key in data:
                args.setdefault(key, data.pop(key))
        data["args"] = args
        return data

    @field_validator("args", mode="before")
    @classmethod
    def _none_args(cls, v: Any) -> Any:
        return {} if v is None else v

    def checked_args(
        self, board: CandidateBoard, use_suggest: bool = True
    ) -> dict[str, Any]:
        """Normalized arguments for the tool; raises ValueError with a readable message.

        `suggest_papers` is refused like an unknown tool when `use_suggest` is False.
        """
        if self.tool == "suggest_papers" and not use_suggest:
            raise ValueError(f"unknown tool: {self.tool}")
        try:
            args = _ARGS[self.tool].model_validate(self.args).model_dump()
        except ValidationError as e:
            raise ValueError(f"bad args for {self.tool}: {_errors(e)}") from None
        if self.tool == "co_cited":
            args["nodes"] = list(dict.fromkeys(args["nodes"]))
            nodes = args["nodes"]
        else:
            nodes = [args["node"]] if "node" in args else []
        missing = [n for n in nodes if board.get(n) is None]
        if missing:
            raise ValueError(
                f"{self.tool}: node(s) not on the board: {', '.join(missing)}; "
                "use ids from the 'Top nodes' list"
            )
        return args


@dataclass
class BudgetLeft:
    steps: int
    seconds: float
    tokens: int


class CrawlResult(BaseModel):
    steps: list[StepTrace]
    stop_reason: StopReason
    seconds: float = 0.0
    tokens: int = 0


# ---------------------------------------------------------------- state summary


def _short(text: str, width: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= width else text[: max(width - 1, 1)] + "…"


def _fmt(score: float | None) -> str:
    return "n/a" if score is None else f"{score:.2f}"


def _fmt_args(call: ToolCallTrace, width: int) -> str:
    a = call.args
    if "query" in a:
        return f'"{_short(str(a["query"]), width)}"'
    if "nodes" in a:
        nodes = list(a["nodes"])
        more = f" +{len(nodes) - 3}" if len(nodes) > 3 else ""
        return ",".join(map(str, nodes[:3])) + more
    if "direction" in a:
        return f"{a.get('node')} {a['direction']}"
    return str(a.get("node", ""))


def _best_claim_score(board: CandidateBoard) -> float | None:
    top = board.top(1, by="rerank")
    return top[0].rerank if top else None


@dataclass(frozen=True)
class _Detail:
    """How much text the summary spends on each part (dropped in this order)."""

    call_width: int  # query/args/notes of recent calls; 0 = tool name and counts only
    title_width: int  # titles and aspect names
    aspect_titles: bool = True
    node_titles: bool = True


# Ordered from most to least detail: recent-call details go first, then titles shrink,
# then aspect titles and node titles go. Node ids are never shortened.
_DETAIL_LEVELS = (
    *(_Detail(cw, 60) for cw in (60, 30, 0)),
    *(_Detail(0, tw) for tw in (48, 40, 32, 24, 16)),
    _Detail(0, 16, aspect_titles=False),
    _Detail(0, 16, aspect_titles=False, node_titles=False),
)


def _render_parts(
    board: CandidateBoard,
    analysis: ClaimAnalysis,
    calls: list[ToolCallTrace],
    left: BudgetLeft,
    aspect_scores: dict[str, dict[str, float]],
    d: _Detail,
) -> tuple[list[str], list[str]]:
    """(context lines, top-node lines)."""
    w = d.title_width
    best = _fmt(_best_claim_score(board))
    lines = [
        f"Candidates on board: {len(board)}. Best claim score: {best} (0-1; <0.3 is weak).",
        "Aspects (best score; top matches):",
    ]
    for aspect in analysis.aspects:
        ranked = sorted(
            (
                (s, c)
                for n, s in aspect_scores.get(aspect, {}).items()
                if (c := board.get(n)) is not None
            ),
            key=lambda sc: -sc[0],
        )[:2]
        line = f"- {_short(aspect, w)}: {_fmt(ranked[0][0]) if ranked else 'n/a'}"
        if d.aspect_titles and ranked:
            line += "; " + "; ".join(f'"{_short(c.paper.title, w)}"' for _, c in ranked)
        lines.append(line)
    lines.append("Recent tool calls:")
    recent = calls[-RECENT_CALLS:]
    for c in recent:
        detail = ""
        if d.call_width:
            detail = f" {_short(_fmt_args(c, d.call_width), 2 * d.call_width)}"
            if c.note:
                detail += f" ({_short(c.note, d.call_width)})"
        lines.append(f"- {c.tool}{detail} -> {c.returned} returned, {c.new} new")
    if not recent:
        lines.append("- none yet")
    lines.append(
        f"Budget left: {left.steps} steps, {max(left.seconds, 0):.0f} s, "
        f"{max(left.tokens, 0)} tokens."
    )
    lines.append(
        "web_search costs OpenAlex credits: use it only when the index lacks coverage."
    )
    by = "rerank" if _best_claim_score(board) is not None else "hybrid"
    top = board.top(TOP_NODES, by=by)
    lines.append("Top nodes (id score title):" if top else "Top nodes: none yet")
    nodes = []
    for c in top:
        line = f"{c.node} {_fmt(c.rerank if by == 'rerank' else c.hybrid)}"
        if d.node_titles:
            line += f" {_short(c.paper.title, w)}"
        nodes.append(line)
    return lines, nodes


def summarize_state(
    board: CandidateBoard,
    analysis: ClaimAnalysis,
    calls: list[ToolCallTrace],
    budget_left: BudgetLeft,
    aspect_scores: dict[str, dict[str, float]] | None = None,
) -> str:
    """Compact state for the model (at most SUMMARY_MAX characters).

    `aspect_scores` maps aspect -> node -> reranker score for that aspect. When space is
    short, recent-call details go first, then titles; the top-node ids (which the model
    needs to name nodes) are kept whole.
    """
    scores = aspect_scores or {}
    for d in _DETAIL_LEVELS:
        lines, nodes = _render_parts(board, analysis, calls, budget_left, scores, d)
        text = "\n".join(lines + nodes)
        if len(text) <= SUMMARY_MAX:
            return text
    # Pathological sizes (very long ids or aspects): keep whole node lines first, then
    # as many whole context lines as fit.
    kept_nodes: list[str] = []
    size = 0
    for n in nodes:
        if size + len(n) + 1 > SUMMARY_MAX:
            break
        kept_nodes.append(n)
        size += len(n) + 1
    kept: list[str] = []
    for line in lines:
        line = _short(line, SUMMARY_MAX)
        if size + len(line) + 1 > SUMMARY_MAX:
            break
        kept.append(line)
        size += len(line) + 1
    return "\n".join(kept + kept_nodes)[:SUMMARY_MAX]


# ---------------------------------------------------------------- prompts

SYSTEM = """\
You are a literature-search agent. You look for papers that support one claim from an \
academic paper, using tools over a local index of computer-systems papers (DBLP records \
with a citation graph) and a paid web search as a fallback.
Each turn, reply with ONE JSON object: {"tool": "<name>", "args": {...}, "why": "<short reason>"}.
Tools:
- search_index {"query": str, "k": 1-20}: keyword + vector search of the local index. \
Short, distinctive keyword queries; do not repeat a query.
- expand {"node": id, "direction": "refs" | "cited_by", "k": 1-20}: papers that a board \
paper cites (refs) or that cite it (cited_by).
- co_cited {"nodes": [id, ...] (1-20 ids), "k": 1-20}: papers often cited together with \
the given board papers; finds the classic works of a topic.
- web_search {"query": str, "k": 1-20}: scholarly web search (OpenAlex). Costs credits; \
use it only when the index lacks coverage.
- read_fulltext {"node": id, "question": str}: full text (not available yet).
- suggest_papers {"k": 1-10}: ask the language model to name papers it knows that \
should be cited; only papers that exist in the local index are added.
- stop {}: finish when every aspect has good matches.
Node ids must come from the "Top nodes" list. Queries are at most 200 characters. \
Scores are reranker relevance from 0 to 1."""


def _system(use_suggest: bool) -> str:
    """The system prompt; without `suggest_papers` its tool line is left out."""
    if use_suggest:
        return SYSTEM
    return "\n".join(
        line for line in SYSTEM.split("\n") if not line.startswith("- suggest_papers")
    )


def _user_prompt(
    claim: Claim, analysis: ClaimAnalysis, summary: str, feedback: str
) -> str:
    parts = [
        f"Claim: {claim.text}",
        f"Claim type: {analysis.kind} (confidence {analysis.confidence:.2f})",
        "Suggested queries: " + "; ".join(analysis.queries),
        "State:",
        summary,
    ]
    if feedback:
        parts.append(f"Note: {feedback}")
    parts.append("Reply with the next action as one JSON object.")
    return "\n".join(parts)


# ---------------------------------------------------------------- loop helpers


async def _ask(
    llm: LLM, user: str, board: CandidateBoard, use_suggest: bool = True
) -> tuple[Action | None, dict[str, Any], str | None]:
    try:
        action = await llm.complete_json(_system(use_suggest), user, Action)
        return action, action.checked_args(board, use_suggest), None
    except TRANSIENT_LLM_ERRORS as e:
        return None, {}, _short(f"invalid output: {e}", 600)
    except ValueError as e:
        return None, {}, _short(str(e), 600)


async def _decide(
    llm: LLM, user: str, board: CandidateBoard, use_suggest: bool = True
) -> tuple[Action | None, dict[str, Any], str | None]:
    """One action, with one repair attempt. Returns (action, args, error text)."""
    action, args, err = await _ask(llm, user, board, use_suggest)
    if action is not None:
        return action, args, None
    repair = (
        f"{user}\n\nYour previous reply was invalid: {err}\n"
        "Reply again with one valid JSON action."
    )
    action, args, err2 = await _ask(llm, repair, board, use_suggest)
    if action is not None:
        return action, args, f"repaired: {err}"
    return None, {}, f"{err} | after repair: {err2}"


async def _rerank_unscored(
    board: CandidateBoard, query: str, reranker: Reranker | None
) -> bool:
    """Score unscored board candidates; False when the reranker failed."""
    if reranker is None:
        return True
    pending = [c for c in board.top(len(board)) if c.rerank is None][:RERANK_PER_STEP]
    if not pending:
        return True
    try:
        scores = await reranker.rerank(query, [c.paper for c in pending])
        pairs = list(zip(pending, scores, strict=True))  # wrong length = failure
    except Exception as e:  # noqa: BLE001 - the loop continues on hybrid scores
        log.warning("reranker failed in crawler (%r)", e)
        return False
    for c, score in pairs:
        c.rerank = score
    return True


async def _score_aspects(
    board: CandidateBoard,
    analysis: ClaimAnalysis,
    reranker: Reranker | None,
    cache: dict[str, dict[str, float]],
) -> bool:
    """Score the best claim matches against each aspect (cached per aspect and node).

    False when the reranker failed.
    """
    if reranker is None or len(board) == 0:
        return True
    by = "rerank" if _best_claim_score(board) is not None else "hybrid"
    pool = board.top(ASPECT_POOL, by=by)
    for aspect in analysis.aspects:
        seen = cache.setdefault(aspect, {})
        todo: list[Candidate] = [c for c in pool if c.node not in seen]
        if not todo:
            continue
        try:
            scores = await reranker.rerank(aspect, [c.paper for c in todo])
            pairs = list(zip(todo, scores, strict=True))
        except Exception as e:  # noqa: BLE001
            log.warning("reranker failed on aspect (%r)", e)
            return False
        for c, score in pairs:
            seen[c.node] = score
    return True


def _scores_low(board: CandidateBoard, low: float) -> bool:
    """Nothing found, or the best claim score is below `low`.

    Without any rerank score (reranker disabled, missing or failing) quality is
    unknown, so it counts as low: after two searches the corrective rule then asks for
    one rewritten query or a `web_search` before `stop`. (Hybrid scores are rank
    fusion values with no absolute scale, so they cannot stand in for the threshold.)
    """
    if len(board) == 0:
        return True
    best = _best_claim_score(board)
    return best is None or best < low


# ---------------------------------------------------------------- the loop


async def run_crawler(
    claim: Claim,
    analysis: ClaimAnalysis,
    toolbox: Toolbox,
    board: CandidateBoard,
    llm: LLM,
    reranker: Reranker | None,
    budget: AgentBudget,
    clock: Callable[[], float] = time.monotonic,
    rerank_query: str | None = None,
) -> CrawlResult:
    """Run the Crawler until the model stops, a budget runs out, or output stays invalid.

    The toolbox must add its results to `board` (`Toolbox(board=board)`); anything else
    is a programming error and raises ValueError. Otherwise never raises for invalid
    model output or transient LLM errors. The token budget counts only this crawl's
    LLM calls (a context-local counter), not other claims running concurrently.
    """
    if toolbox.board is not board:
        raise ValueError("run_crawler: toolbox.board must be the board passed in")
    with count_tokens() as counter:
        return await _crawl(
            claim,
            analysis,
            toolbox,
            board,
            llm,
            reranker,
            budget,
            clock,
            counter,
            rerank_query or claim.text,
        )


async def _crawl(
    claim: Claim,
    analysis: ClaimAnalysis,
    toolbox: Toolbox,
    board: CandidateBoard,
    llm: LLM,
    reranker: Reranker | None,
    budget: AgentBudget,
    clock: Callable[[], float],
    counter: TokenCounter,
    claim_query: str,
) -> CrawlResult:
    start = clock()
    calls0 = len(toolbox.calls)
    steps: list[StepTrace] = []
    aspect_cache: dict[str, dict[str, float]] = {}
    feedback = ""
    searches = 0
    queries_seen: set[str] = set()
    remedied = False  # a new query or a web_search was tried (corrective rule)
    refused = False
    use_suggest = toolbox.ablation.use_suggest and toolbox.index is not None

    def elapsed() -> float:
        return clock() - start

    def used_tokens() -> int:
        return counter.tokens

    def over_budget() -> StopReason | None:
        if elapsed() >= budget.max_seconds:
            return "time"
        if used_tokens() >= budget.max_tokens:
            return "tokens"
        if board.full or len(board) >= budget.max_candidates:
            return "candidates"
        return None

    def result(reason: StopReason) -> CrawlResult:
        return CrawlResult(
            steps=steps, stop_reason=reason, seconds=elapsed(), tokens=used_tokens()
        )

    async def rerank_unscored() -> None:
        if not await _rerank_unscored(board, claim_query, reranker):
            toolbox.mark_degraded("reranker")

    await rerank_unscored()  # e.g. a board from round one
    while True:
        reason = over_budget()
        if reason is None and len(steps) >= budget.max_steps:
            reason = "steps"
        if reason is not None:
            return result(reason)

        if not await _score_aspects(board, analysis, reranker, aspect_cache):
            toolbox.mark_degraded("reranker")
        left = BudgetLeft(
            steps=budget.max_steps - len(steps),
            seconds=budget.max_seconds - elapsed(),
            tokens=budget.max_tokens - used_tokens(),
        )
        summary = summarize_state(
            board, analysis, toolbox.calls[calls0:], left, aspect_cache
        )
        user = _user_prompt(claim, analysis, summary, feedback)
        feedback = ""
        action, args, err = await _decide(llm, user, board, use_suggest)
        if action is None:
            steps.append(StepTrace(action=None, raw_error=err))
            return result("invalid_action")

        forced = False
        if action.tool == "stop":
            corrective = (
                searches >= 2 and not remedied and _scores_low(board, budget.low_score)
            )
            if not corrective:
                steps.append(StepTrace(action=action.model_dump(), raw_error=err))
                return result("model")
            if not refused:
                refused = True
                feedback = (
                    f"stop refused: the best score is below {budget.low_score} after "
                    f"{searches} index searches. Try search_index with rewritten queries "
                    "(different terms, synonyms, broader or narrower), or web_search if "
                    "the index does not cover this topic."
                )
                note = "stop refused by the corrective rule"
                steps.append(
                    StepTrace(
                        action=action.model_dump(),
                        raw_error=f"{err}; {note}" if err else note,
                    )
                )
                continue
            forced = True
            first = analysis.queries[0].strip() if analysis.queries else ""
            query = (first or claim.text.strip())[:200]
            web = Action(
                tool="web_search",
                args={"query": query, "k": 10},
                why="forced by the corrective rule",
            )
            try:
                args = web.checked_args(board)
            except ValueError:  # no usable query: accept the stop
                steps.append(StepTrace(action=action.model_dump(), raw_error=err))
                return result("model")
            action = web
            err = "stop refused again: web_search forced by the corrective rule"

        reason = over_budget()  # the decision itself may have used up the budget
        if reason is not None:
            note = f"not executed: {reason} budget exhausted"
            steps.append(
                StepTrace(
                    action=action.model_copy(update={"args": args}).model_dump(),
                    raw_error=f"{err}; {note}" if err else note,
                )
            )
            return result(reason)
        if action.tool == "suggest_papers":
            # the model's tokens count in this crawl's counter (and the claim's)
            await toolbox.suggest_papers(claim.text, analysis, llm, **args)
        else:
            await getattr(toolbox, action.tool)(**args)
        trace = toolbox.calls[-1] if len(toolbox.calls) > calls0 else None
        steps.append(
            StepTrace(
                action=action.model_copy(update={"args": args}).model_dump(),
                raw_error=err,
                tool=trace,
            )
        )
        if action.tool == "web_search":
            remedied = True
        elif action.tool == "search_index":
            q = normalize_ws(args["query"])
            if searches >= 2 and q not in queries_seen:
                remedied = True
            queries_seen.add(q)
            searches += 1

        if elapsed() >= budget.max_seconds:
            return result("time")  # the crossing call's candidates stay on the board
        await rerank_unscored()
        reason = over_budget()
        if reason is not None:
            return result(reason)
        if forced:
            return result("model")
