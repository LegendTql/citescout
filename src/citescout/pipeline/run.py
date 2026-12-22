"""Pipeline orchestrator: wires every stage into `find_citations`."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from citescout.cache import Cache
from citescout.config import Settings
from citescout.fulltext import FullTextStore
from citescout.http import HttpClient
from citescout.index.match import ExcludedKeys, TitleTable
from citescout.llm import (
    LLM,
    LOCAL_EMBED_MODEL,
    Embedder,
    FallbackEmbedder,
    LocalEmbedder,
    OpenAICompatEmbedder,
    OpenAICompatLLM,
    count_tokens,
)
from citescout.models import (
    Claim,
    ClaimResult,
    ClaimTrace,
    Judgment,
    Paper,
    Recommendation,
    StageTrace,
)
from citescout.pipeline.bibtex import bibtex_for, make_cite_key
from citescout.pipeline.claims import detect_claims, plan_queries
from citescout.pipeline.gate import EVIDENCE_DROPPED, check_existence, confirm_evidence
from citescout.pipeline.rank import cutoff_weights, rank
from citescout.pipeline.relevance import judge, prefilter, similarities
from citescout.pipeline.rerank import ApiReranker, CrossEncoderReranker, Reranker
from citescout.pipeline.retrieve import expand, retrieve_seeds
from citescout.sources.arxiv import ArxivSource
from citescout.sources.base import PaperSource
from citescout.sources.crossref import Crossref
from citescout.sources.dblp import Dblp
from citescout.sources.openalex import OpenAlexSource
from citescout.sources.pages import PageFinder
from citescout.sources.semantic_scholar import SemanticScholarSource
from citescout.sources.tools import ToolLookup
from citescout.sources.websearch import make_web_search

if TYPE_CHECKING:
    from citescout.index.search import LocalIndex
    from citescout.pipeline.things import ContextIndex

log = logging.getLogger(__name__)


@dataclass
class Deps:
    sources: list[PaperSource]
    openalex: OpenAlexSource
    arxiv: ArxivSource
    crossref: Crossref
    dblp: Dblp
    fast_llm: LLM
    judge_llm: LLM
    embedder: Embedder
    http: HttpClient | None = None
    cache: Cache | None = None
    index: LocalIndex | None = None
    reranker: Reranker | None = None
    titles: TitleTable | None = None  # DBLP+arXiv title table (arXiv-only papers)
    # claims run on a paid LLM endpoint with these deps (one Deps per process run:
    # the CLI and an evaluation harness build one); capped by Settings.max_paid_claims
    paid_claims: int = 0
    # citation-context index for the slots mode (None: an empty one is used)
    context_index: ContextIndex | None = None
    # cached paper full text (None: disabled)
    fulltext: FullTextStore | None = None
    # official pages of tools and documentation (None: disabled; not cutoff-aware)
    tools: PageFinder | ToolLookup | None = None  # `async find(name, kind)`
    _closed: bool = field(default=False, init=False, repr=False)

    async def aclose(self) -> None:
        """Close the HTTP client, LLMs, embedder and reranker. Idempotent; shared objects
        close once."""
        if self._closed:
            return
        self._closed = True
        seen: set[int] = set()
        errors: list[Exception] = []
        for obj in (
            self.http,
            self.fast_llm,
            self.judge_llm,
            self.embedder,
            self.reranker,
        ):
            if obj is None or id(obj) in seen:
                continue
            seen.add(id(obj))
            close = getattr(obj, "aclose", None)
            if close is not None:
                try:
                    await close()
                except Exception as exc:  # noqa: BLE001 - keep closing the rest
                    errors.append(exc)
        if self.cache is not None:
            try:
                self.cache.close()
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)
        if self.titles is not None:
            try:
                self.titles.close()
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)
        if self.index is not None:
            try:
                self.index.close()
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)
        close_ctx = getattr(self.context_index, "close", None)
        if close_ctx is not None:
            try:
                close_ctx()
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)
        if errors:
            raise errors[0]


def build_deps(settings: Settings) -> Deps:
    """Construct real clients. Raises RuntimeError if an LLM/embedding key is missing.

    The caller owns the returned deps and must `await deps.aclose()` when done.
    """
    # LLM clients first: a missing key fails fast before any cache/http resource is opened.
    # Whatever was constructed before a failure is closed again.
    made: list = []
    try:
        fast = OpenAICompatLLM(settings.fast_llm)
        made.append(fast)
        if settings.judge_llm == settings.fast_llm:
            judge_llm = fast
        else:
            judge_llm = OpenAICompatLLM(settings.judge_llm)
            made.append(judge_llm)
        embedder = make_embedder(settings)
        made.append(embedder)
        cache = Cache(settings.cache_path)
        made.append(cache)
        if settings.llm_cache:  # keys are checked first, so the cache opens last
            fast.cache = judge_llm.cache = cache
        http = HttpClient(cache, settings.contact_email)
        made.append(http)
        openalex = OpenAlexSource(http)
        arxiv = ArxivSource(http)
        s2 = SemanticScholarSource(http, os.environ.get(settings.s2_api_key_env))
        index = _open_index(settings)
        titles = _open_titles(settings)
        ctx_index = _open_context_index(settings)
        if ctx_index is not None:
            made.append(ctx_index)
        reranker = make_reranker(settings)
        if reranker is not None and hasattr(reranker, "aclose"):
            made.append(reranker)
        fulltext = (
            FullTextStore(settings.fulltext, index=index, openalex=openalex, http=http)
            if settings.fulltext.enabled
            else None
        )
        return Deps(
            sources=[openalex, s2, arxiv],
            openalex=openalex,
            arxiv=arxiv,
            crossref=Crossref(http),
            dblp=Dblp(http),
            fast_llm=fast,
            judge_llm=judge_llm,
            embedder=embedder,
            http=http,
            cache=cache,
            index=index,
            reranker=reranker,
            titles=titles,
            context_index=ctx_index,
            fulltext=fulltext,
            tools=(
                PageFinder(
                    ToolLookup.from_http(http),
                    make_web_search(settings.web_search, http),
                    fast,
                    count=settings.web_search.count,
                    max_searches=settings.web_search.max_per_run,
                )
                if settings.tools.enabled
                else None
            ),
        )
    except BaseException:
        _close_partial(made)
        raise


def _open_titles(settings: Settings) -> TitleTable | None:
    """The title table (`eval build-titles`) when the file exists, else None."""
    from citescout.evaluation.titles import open_titles

    db = open_titles(settings.eval.titles_path)
    return TitleTable(db) if db is not None else None


def _open_context_index(settings: Settings) -> ContextIndex | None:
    """The citation-context index when the database has a `cite_contexts` table with rows."""
    path = settings.index.path
    if not path.is_file():
        return None
    from citescout.index.contexts import SqliteContextIndex

    if not SqliteContextIndex.has_rows(path):
        return None
    return SqliteContextIndex(path)


def _open_index(settings: Settings) -> LocalIndex | None:
    """The local index, or None when no database exists or the `index` extra is missing."""
    if not settings.index.path.is_file():
        return None
    try:
        from citescout.index.search import LocalIndex
    except ImportError:
        log.info("index extra not installed; local index disabled")
        return None
    return LocalIndex(
        settings.index.path,
        settings.index.vectors,
        extra_tiers=settings.index.extra_tiers,  # configured; calls narrow per ablation
    )


def make_reranker(settings: Settings) -> Reranker | None:
    """The reranker of `settings.reranker`: a /rerank endpoint (default: the embedding
    server's) with the CPU model as the fallback, or the CPU model alone."""
    r = settings.reranker
    if not r.enabled:
        return None
    cpu = CrossEncoderReranker(r.model, cache_dir=_models_dir(settings))
    if r.backend == "local":
        return cpu
    emb = settings.embedding
    if r.api_base_url:
        base, key_env = r.api_base_url, r.api_key_env
    elif emb.provider == "openai" and emb.base_url:
        base, key_env = emb.base_url, r.api_key_env or emb.api_key_env
    else:
        return cpu  # no endpoint to call
    key = os.environ.get(key_env) if key_env else None
    return ApiReranker(
        base, r.api_model or r.model, key, fallback=cpu, timeout=r.api_timeout
    )


def make_embedder(settings: Settings) -> Embedder:
    emb = settings.embedding
    if emb.provider == "local":
        return LocalEmbedder(emb.model, cache_dir=_models_dir(settings))
    if emb.api_key_env and not os.environ.get(emb.api_key_env):
        log.info(
            "embedding API key not set; using local CPU embeddings (%s)",
            LOCAL_EMBED_MODEL,
        )
        return LocalEmbedder(LOCAL_EMBED_MODEL, cache_dir=_models_dir(settings))
    fb = settings.embedding_fallback
    if fb is None or fb.provider != "openai":
        return OpenAICompatEmbedder(emb)
    if fb.api_key_env and not os.environ.get(fb.api_key_env):
        log.info("embedding fallback is left out: %s is not set", fb.api_key_env)
        return OpenAICompatEmbedder(emb)
    # With a second place to go, the first is not waited for: an unreachable GPU
    # server means "use the API now". The wait (a batch run's patience before it
    # stops) moves to the fallback, for when neither answers.
    wait = max(emb.wait_seconds, fb.wait_seconds)
    return FallbackEmbedder(
        OpenAICompatEmbedder(emb.model_copy(update={"wait_seconds": 0.0})),
        OpenAICompatEmbedder(fb.model_copy(update={"wait_seconds": wait})),
    )


def _models_dir(settings: Settings) -> Path:
    return settings.cache_path.parent / "models"


def _close_partial(objs: list) -> None:
    """Best-effort close of clients built by a failed `build_deps` (sync context)."""
    for obj in reversed(objs):
        try:
            if isinstance(obj, Cache) or not hasattr(obj, "aclose"):
                obj.close()
            else:
                _run_close(obj.aclose)
        except Exception:  # noqa: BLE001, S110 - already failing; keep closing
            pass


def _run_close(aclose: Callable[[], Awaitable[None]]) -> None:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        asyncio.run(aclose())
    else:  # called from async code: schedule the close on the running loop
        task = loop.create_task(aclose())
        _PENDING_CLOSES.add(task)
        task.add_done_callback(_PENDING_CLOSES.discard)


_PENDING_CLOSES: set[asyncio.Task] = set()


@dataclass
class _CiteKeys:
    """Cite keys and BibTeX shared by all claims of one `find_citations` call."""

    taken: set[str] = field(default_factory=set)
    entries: dict[str, tuple[str, str]] = field(default_factory=dict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def get(self, paper: Paper, dblp: Dblp) -> tuple[str, str]:
        async with self.lock:
            if paper.key not in self.entries:
                key = make_cite_key(paper, self.taken)
                self.entries[paper.key] = (key, await bibtex_for(paper, key, dblp))
            return self.entries[paper.key]


class _Timer:
    def __init__(self, trace: ClaimTrace) -> None:
        self.trace = trace
        self._t = time.perf_counter()

    def stage(self, name: str, count_in: int, count_out: int) -> None:
        now = time.perf_counter()
        self.trace.stages.append(
            StageTrace(
                name=name, seconds=now - self._t, count_in=count_in, count_out=count_out
            )
        )
        self._t = now


async def find_for_claim(
    claim: Claim,
    deps: Deps,
    settings: Settings,
    published_before: date | None = None,
    this_year: int | None = None,
    *,
    cite_keys: _CiteKeys | None = None,
    exclude: set[str] | frozenset[str] = frozenset(),
    exclude_keys: set[str] | frozenset[str] = frozenset(),
) -> ClaimResult:
    """Run the full pipeline for one claim.

    `trace.llm_tokens` counts only this claim's LLM calls (a context-local counter),
    also when claims run concurrently. `exclude_keys` (DOIs, title keys) drop the
    paper under evaluation from the candidates; `exclude` names index nodes, which
    web mode has none of (accepted for a uniform signature).
    """
    with count_tokens() as tokens:
        res = await _find_for_claim(
            claim, deps, settings, published_before, this_year, cite_keys, exclude_keys
        )
    res.trace.llm_tokens = tokens.tokens
    return res


async def _find_for_claim(
    claim: Claim,
    deps: Deps,
    settings: Settings,
    published_before: date | None,
    this_year: int | None,
    cite_keys: _CiteKeys | None,
    exclude_keys: set[str] | frozenset[str] = frozenset(),
) -> ClaimResult:
    cite_keys = cite_keys or _CiteKeys()
    this_year = this_year if this_year is not None else date.today().year
    b = settings.budget
    trace = ClaimTrace()
    timer = _Timer(trace)

    plan = await plan_queries(claim, deps.fast_llm, b.max_queries)
    timer.stage("queries", 1, len(plan.queries))

    seeds, degraded = await retrieve_seeds(
        plan, deps.sources, b.seeds_per_query, published_before
    )
    timer.stage("seeds", len(plan.queries), len(seeds))

    query_text = claim.text + "\n" + plan.hypothetical_abstract
    priority = await similarities(query_text, seeds, deps.embedder)
    pool, degraded2 = await expand(seeds, priority, deps.sources, b, published_before)
    degraded += [d for d in degraded2 if d not in degraded]
    trace.degraded_sources = degraded
    candidates = [p for p in pool.papers.values() if not _excluded(p, exclude_keys)]
    timer.stage("expand", len(seeds), len(candidates))

    shortlist, trace.no_abstract = await prefilter(
        claim, plan, candidates, deps.embedder, b.prefilter_top
    )
    timer.stage("prefilter", len(candidates), len(shortlist))

    judgments, trace.skipped_batches = await judge(
        claim, shortlist, deps.judge_llm, b.judge_batch
    )
    by_key: dict[str, Judgment] = {j.paper_key: j for j in judgments}
    judged = [(p, by_key[p.key]) for p in shortlist if p.key in by_key]
    timer.stage("judge", len(shortlist), len(judged))

    weights = settings.ranking
    if published_before is not None:
        weights = cutoff_weights(weights, trace)
    ranked = rank(judged, pool, weights, this_year)
    timer.stage("rank", len(judged), len(ranked))

    limit = settings.k or settings.ranking.k
    recs: list[Recommendation] = []
    for paper, j, sc in ranked:
        if len(recs) >= limit:
            break
        outcome = await check_existence(
            paper,
            crossref=deps.crossref,
            dblp=deps.dblp,
            arxiv=deps.arxiv,
            openalex=deps.openalex,
        )
        if outcome.dblp_failed and "dblp" not in trace.degraded_sources:
            trace.degraded_sources.append("dblp")
        if outcome.status == "rejected":
            trace.dropped_by_gate.append(paper.key)
            continue
        if outcome.status == "unverified":
            trace.unverified.append(paper.key)
            continue
        assert outcome.paper is not None
        checked = confirm_evidence(j.evidence, j.depth, paper, outcome.paper)
        if checked is None:  # e.g. title evidence missing from the record's title
            trace.dropped_by_gate.append(f"{paper.key} ({EVIDENCE_DROPPED})")
            continue
        verified, evidence = checked
        if any(r.paper.key == verified.key for r in recs):
            continue  # two candidates resolved to the same record
        cite_key, bibtex = await cite_keys.get(verified, deps.dblp)
        recs.append(
            Recommendation(
                paper=verified,
                cite_key=cite_key,
                bibtex=bibtex,
                verdict=j.verdict,
                reason=j.reason,
                evidence=evidence,
                depth="abstract",
                score=sc,
            )
        )
    timer.stage("gate", len(ranked), len(recs))

    keys = ",".join(r.cite_key for r in recs)
    return ClaimResult(
        claim=claim,
        recommendations=recs,
        cite_command=f"\\cite{{{keys}}}" if recs else "",
        trace=trace,
    )


def _excluded(p: Paper, exclude_keys: set[str] | frozenset[str]) -> bool:
    """The paper under evaluation (the Toolbox rule, `index.match.ExcludedKeys`)."""
    if not exclude_keys:
        return False
    return ExcludedKeys(exclude_keys).paper(p)


MAX_CLAIMS = 20
# claims / slots worked on at once: DeepSeek calls, searches (per-thread connections)
# and the GPU reranker run in parallel; 8 covers a sentence's open spots in one wave
CLAIM_CONCURRENCY = 8


class TooManyClaimsError(ValueError):
    """The input has more claims than `find` handles (it is meant for a paragraph)."""


class PaidClaimsCapError(ValueError):
    """A run on a paid LLM endpoint has more claims than `Settings.max_paid_claims`."""


Mode = Literal["web", "pipeline", "agent"]


def _first_leaf(eg: BaseException) -> BaseException:
    while isinstance(eg, BaseExceptionGroup):
        eg = eg.exceptions[0]
    return eg


async def find_citations(
    text: str,
    deps: Deps,
    settings: Settings,
    published_before: date | None = None,
    on_result: Callable[[ClaimResult], None] | None = None,
    mode: Mode = "agent",
    *,
    exclude: set[str] | frozenset[str] = frozenset(),
    exclude_keys: set[str] | frozenset[str] = frozenset(),
) -> list[ClaimResult]:
    """Find references for every claim in `text`.

    `mode`: "web" = v1 pipeline over the web sources (baseline A0), "pipeline" = fixed
    order over the local index (baseline A), "agent" = Crawler agent (workflow B).
    Ablation switches are read from `settings.ablation` by the stages themselves.

    Evaluation: `exclude` (index nodes, e.g. "p:123") and `exclude_keys` (lowercase
    DOIs and `citescout.index.db.title_key` keys) keep the paper under evaluation out
    of every result; `published_before` hides later papers, turns off the citation
    count signal in ranking (`cutoff_weights`) and, in the local modes, whole-graph
    in-field counts (see `shared_tail`).
    """
    if mode == "web":
        find_one = find_for_claim
    else:  # imported here: these modules import this one
        from citescout.agent.run import find_for_claim_agent
        from citescout.pipeline.local import find_for_claim_local

        find_one = find_for_claim_local if mode == "pipeline" else find_for_claim_agent
    claims = await detect_claims(text, deps.fast_llm)
    if len(claims) > MAX_CLAIMS:
        raise TooManyClaimsError(
            f"too many claims ({len(claims)} > {MAX_CLAIMS}); pass a paragraph, "
            "or use `citescout scan` for a whole paper"
        )
    if settings.is_paid():
        total = deps.paid_claims + len(claims)
        if total > settings.max_paid_claims:
            done = f" ({deps.paid_claims} already counted)" if deps.paid_claims else ""
            raise PaidClaimsCapError(
                f"{len(claims)} claims{done} exceed max_paid_claims="
                f"{settings.max_paid_claims} for a paid LLM endpoint; use fewer claims "
                "or raise max_paid_claims"
            )
        deps.paid_claims = total
    cite_keys = _CiteKeys()
    limit = asyncio.Semaphore(CLAIM_CONCURRENCY)
    excluded: dict = {}  # passed only when set
    if exclude:
        excluded["exclude"] = frozenset(exclude)
    if exclude_keys:
        excluded["exclude_keys"] = frozenset(exclude_keys)

    async def one(claim: Claim) -> ClaimResult:
        async with limit:
            res = await find_one(
                claim,
                deps,
                settings,
                published_before,
                cite_keys=cite_keys,
                **excluded,
            )
        if on_result is not None:
            on_result(res)
        return res

    # TaskGroup cancels sibling claims as soon as one fails.
    try:
        async with asyncio.TaskGroup() as tg:
            tasks = [tg.create_task(one(c)) for c in claims]
    except BaseExceptionGroup as eg:
        # Surface the underlying error so callers can catch it directly.
        raise _first_leaf(eg) from None
    return [t.result() for t in tasks]
