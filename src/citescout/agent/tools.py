"""Tool layer for the Crawler agent and the baseline pipeline.

Tools never raise: failures come back as an empty `ToolResult` with a note.
`citescout.index` (numpy/faiss) is only imported for typing.
"""

from __future__ import annotations

import asyncio
import functools
import json
import logging
import sqlite3
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING, Literal

from citescout.config import AblationConfig
from citescout.index.db import published_before_sql, searchable_sql, title_key
from citescout.index.match import ExcludedKeys
from citescout.llm import LLM, SERVICE_ERRORS, Embedder, LLMOutputError, embedder_model
from citescout.models import ClaimAnalysis, Paper, ToolCallTrace
from citescout.pipeline.retrieve import _allowed, merge_papers
from citescout.pipeline.suggest import SuggestStats, propose
from citescout.sources.base import PaperSource, SourceError
from citescout.text import model_key

if TYPE_CHECKING:
    from citescout.index import SearchFilters
    from citescout.index.search import LocalIndex
    from citescout.pipeline.things import ContextIndex


CITED_LIKE_K = 20  # works taken from the context search (= things.CITED_LIKE_K)
GRAPH_DISABLED = "graph tools disabled (ablation)"


WEB_SOURCE_SECONDS = 25.0  # the most one outside source may take in a web search


@dataclass
class Candidate:
    node: str
    paper: Paper
    found_by: set[str] = field(default_factory=set)
    hybrid: float = 0.0
    rerank: float | None = None
    co_citation: int = 0
    consensus: int = 0  # how many top board candidates cite it (topic claims)
    preference: float = 0.0  # share of the reader's preference criteria met
    # the draft's bibliography: BIB_IN when the paper is in it, plus its citation
    # links to the bibliography's papers
    bib: int = 0


log = logging.getLogger(__name__)

DEFECT = "defect:"  # prefix of the mark of a tool that failed because of a bug
VECTORS_OFF = "vectors disabled"  # `[ablation] use_vectors = false`


class ToolFailure(Exception):
    """A failure a tool expects (a source that does not answer, something that is not
    available). `message` is what the model is told, in words it can act on; `mark`
    names what ran degraded (default: the tool)."""

    def __init__(self, message: str, mark: str = "") -> None:
        self.message, self.mark = message, mark
        super().__init__(message)


def _why(e: Exception) -> str:
    """An expected failure in words (never the exception's own text: it may hold
    addresses with keys, and it tells the model nothing it can use)."""
    if isinstance(e, TimeoutError):
        return "it took too long"
    if isinstance(e, SourceError):
        return f"{e.source} did not answer" + (
            f" (HTTP {e.status})" if e.status else ""
        )
    if isinstance(e, sqlite3.OperationalError):
        return "the local index is busy or cannot be read"
    if isinstance(e, (*SERVICE_ERRORS, LLMOutputError)):
        return "the model service did not give a usable answer"
    if isinstance(e, OSError):
        return "a file or network operation failed"
    return type(e).__name__


# failures that are the world's, not ours: a tool that meets one ran "degraded"
EXPECTED: tuple[type[Exception], ...] = (
    SourceError,
    TimeoutError,
    OSError,  # includes httpx's transport errors' base and file errors
    sqlite3.OperationalError,
    LLMOutputError,
    *SERVICE_ERRORS,
)


def failure(tool: str, e: Exception) -> tuple[str, str]:
    """(what the model is told, the mark for `degraded`) for an exception a tool
    raised. The one place a failure is put into words, for every tool.

    An expected failure (`ToolFailure`, a source or service that does not answer)
    marks the tool as degraded. Anything else is a bug in the tool: it is logged with
    its traceback and marked `defect:<tool>`, which makes the spot's result not final
    (`journal.is_final`), so a bug is never mistaken for "nothing found" and kept."""
    if isinstance(e, ToolFailure):
        return e.message, e.mark or tool
    import httpx

    if isinstance(e, (*EXPECTED, httpx.HTTPError)):
        return (
            f"{tool} could not be completed: {_why(e)}. Use another tool, or answer "
            "with what you have."
        ), tool
    log.error("tool %s failed with a defect", tool, exc_info=e)
    return (
        f"{tool} failed because of an internal error ({type(e).__name__}). This is a "
        "fault in the tool, not an empty result: use another tool, or give_up if "
        "you cannot go on."
    ), DEFECT + tool


@dataclass
class ToolResult:
    candidates: list[Candidate]
    note: str = ""
    # short names of what ran degraded, e.g. "vectors", "web:openalex" (see Toolbox)
    degraded: list[str] = field(default_factory=list)


class CandidateBoard:
    """Deduplicated candidate set, capped at `max_size`.

    Over the cap, candidates are evicted in this order: first those neither co-cited
    nor reranked at or above `low_score`, then the others; within each group the
    lowest score goes first (the rerank score if set, else the hybrid score). Works
    found through the graph have no hybrid score, so a plain hybrid order would
    evict a co-cited classic before any keyword hit.
    """

    def __init__(self, max_size: int, low_score: float = 0.3) -> None:
        self.max_size = max_size
        self.low_score = low_score
        self._items: dict[str, Candidate] = {}
        self._keys: dict[str, str] = {}  # paper.key -> node

    def __len__(self) -> int:
        return len(self._items)

    @property
    def full(self) -> bool:
        return len(self._items) >= self.max_size

    def get(self, node: str) -> Candidate | None:
        return self._items.get(node)

    def add(self, cands: list[Candidate], via: str) -> int:
        """Merge candidates in; returns how many were new to the board.

        A duplicate only merges scores and `found_by`; the kept candidate's `paper` is
        never touched (the gate trusts index rows as they are). A web candidate merges
        into an index node with the same paper key; an index node arriving after a web
        duplicate replaces it, taking over its hybrid and co-citation scores. An index
        or external candidate never takes a web copy's rerank score (it was computed on
        the web paper's text); it keeps its own, or None so it is scored again.
        """
        new = 0
        for c in cands:
            existing = self._items.get(c.node)
            alias = self._keys.get(c.paper.key)
            if existing is None and alias is not None:
                if c.node.startswith("w:"):
                    existing = self._items.get(alias)
                elif alias.startswith("w:") and alias in self._items:
                    web = self._items.pop(alias)
                    c.found_by = set(c.found_by) | web.found_by
                    # the web paper's rerank score was for its own text: not carried
                    c.hybrid = max(c.hybrid, web.hybrid)
                    c.co_citation = max(c.co_citation, web.co_citation)
                    self._items[c.node] = c
                    self._keys[c.paper.key] = c.node
                    existing = c
            if existing is not None:
                existing.found_by |= c.found_by | {via}
                # a web copy's rerank score was for its own text, not the index row's
                web_into_row = c.node.startswith("w:") and not existing.node.startswith(
                    "w:"
                )
                _merge_scores(existing, c, rerank=not web_into_row)
                continue
            c.found_by = set(c.found_by) | {via}
            self._items[c.node] = c
            self._keys.setdefault(c.paper.key, c.node)
            new += 1
        while len(self._items) > self.max_size:
            worst = min(self._items.values(), key=self._keep_score)
            del self._items[worst.node]
            self._keys = {k: n for k, n in self._keys.items() if n != worst.node}
        return new

    def _keep_score(self, c: Candidate) -> tuple[bool, bool, float]:
        """Eviction order, lowest first. Verified LLM suggestions go last: they have
        no hybrid score, but the suggester already checked them against the index."""
        is_suggested = "suggest" in c.found_by
        protected = c.co_citation > 0 or (
            c.rerank is not None and c.rerank >= self.low_score
        )
        return (
            is_suggested,
            protected,
            c.rerank if c.rerank is not None else c.hybrid,
        )

    def all(self) -> list[Candidate]:
        """Every candidate, in insertion order."""
        return list(self._items.values())

    def top(self, n: int, by: str = "hybrid") -> list[Candidate]:
        def score(c: Candidate) -> float:
            v = getattr(c, by)
            return float("-inf") if v is None else float(v)

        return sorted(self._items.values(), key=score, reverse=True)[:n]


def _merge_scores(into: Candidate, other: Candidate, rerank: bool = True) -> None:
    into.hybrid = max(into.hybrid, other.hybrid)
    into.co_citation = max(into.co_citation, other.co_citation)
    if rerank and other.rerank is not None:
        into.rerank = (
            other.rerank if into.rerank is None else max(into.rerank, other.rerank)
        )


def _web_allowed(p: Paper, f: SearchFilters) -> bool:
    if not _allowed(p, f.published_before):
        return False
    year = p.year or (p.publication_date.year if p.publication_date else None)
    if f.year_min is not None and (year is None or year < f.year_min):
        return False
    return not (f.year_max is not None and (year is None or year > f.year_max))


def _vector_problem(index: LocalIndex | None, embedder: Embedder) -> str:
    """Why the index vectors cannot be queried with `embedder`, or "".

    The model recorded in the vectors' manifest.json must be the embedder's model
    (unknown on either side: assumed to match; the dimension is checked per query).
    """
    vectors = getattr(index, "vectors", None)
    stored = getattr(vectors, "model", None)
    query = embedder_model(embedder)
    if stored and query and model_key(stored) != model_key(query):
        return f"vectors model mismatch (index {stored}, embedder {query})"
    return ""


class Toolbox:
    """The Crawler's tools over one claim. Tools never raise.

    `degraded` collects short names of parts that ran degraded, for
    `ClaimTrace.degraded_sources`: "index" (no local index), "vectors" (missing,
    disabled, mismatched or failing: keyword search only), "web:<source>" (a web
    source failed), the name of a tool whose call failed, and "reranker" (reported by
    the callers through `mark_degraded`).
    """

    def __init__(
        self,
        index: LocalIndex | None,
        embedder: Embedder,
        web_sources: list[PaperSource],
        filters: SearchFilters | None = None,
        exclude: set[str] | frozenset[str] = frozenset(),
        board: CandidateBoard | None = None,
        exclude_keys: set[str] | frozenset[str] = frozenset(),
        ablation: AblationConfig | None = None,
        max_web_searches: int | None = None,
        extra_tiers: Sequence[str] | None = None,
        context_index: ContextIndex | None = None,
        vector_context: str = "",
    ) -> None:
        # exclude_keys: lowercase DOIs, `arxiv:<id>` and title keys (`citescout.index.db.title_key`) of the paper
        # under evaluation, so it cannot come back via web_search or another node.
        # prepended to the vector query (document title and section), see `_query_vector`
        self.vector_context = vector_context.strip()
        self.index = index
        self.context_index = context_index
        self.embedder = embedder
        self.web_sources = web_sources
        self.filters = filters
        self.exclude = frozenset(exclude)
        self.board = board
        self.exclude_keys = frozenset(exclude_keys)
        self._excluded_keys = ExcludedKeys(self.exclude_keys)
        self.ablation = ablation or AblationConfig()
        # The effective extra tiers of every index call (`config.effective_tiers` of
        # the caller's settings). None: the index's configured tiers, unless the
        # ablation turns the extra tiers off.
        if extra_tiers is None:
            configured = tuple(getattr(index, "extra_tiers", ()) or ())
            extra_tiers = configured if self.ablation.use_extra_tiers else ()
        self.extra_tiers: tuple[str, ...] = tuple(extra_tiers)
        self.calls: list[ToolCallTrace] = []
        self.degraded: list[str] = []
        self._vector_problem = _vector_problem(index, embedder)
        # web_search calls allowed (None: no limit); later calls are refused with a note
        self.max_web_searches = max_web_searches
        self.web_searches = 0

    def mark_degraded(self, name: str) -> None:
        if name not in self.degraded:
            self.degraded.append(name)

    async def _run(
        self,
        tool: str,
        args: dict,
        fn: Callable[[], Awaitable[ToolResult]],
        needs_index: bool = True,
        via: str | None = None,
    ) -> ToolResult:
        t0 = time.monotonic()
        if needs_index and self.index is None:
            res = ToolResult([], "no local index available", ["index"])
        else:
            try:
                res = await fn()
            except Exception as e:  # noqa: BLE001 - tools never raise
                note, mark = failure(tool, e)
                res = ToolResult([], note, [mark])
        for name in res.degraded:
            self.mark_degraded(name)
        if self.exclude_keys:
            res.candidates = [c for c in res.candidates if not self._excluded(c)]
        new = (
            self.board.add(res.candidates, via or tool) if self.board is not None else 0
        )
        self.calls.append(
            ToolCallTrace(
                tool=tool,
                args=args,
                returned=len(res.candidates),
                new=new,
                seconds=time.monotonic() - t0,
                note=res.note,
            )
        )
        return res

    def _excluded(self, c: Candidate) -> bool:
        """The paper under evaluation (see `ExcludedKeys`)."""
        return self._excluded_keys.paper(c.paper)

    async def search_index(
        self, query: str, k: int = 20, use_vector: bool = True
    ) -> ToolResult:
        """Hybrid search; keyword-only (with a note) when the vectors cannot be used.

        Vectors missing, disabled (ablation) or embedded with another model, a failed
        query embedding, a dimension mismatch or a failed vector search all keep the
        keyword (FTS) hits instead of failing the call.
        """

        async def go() -> ToolResult:
            idx = self.index
            assert idx is not None
            vec, why = await self._query_vector(query) if use_vector else (None, "")
            n = k + len(self.exclude)

            def search(v: list[float] | None) -> list:
                return idx.hybrid_search(
                    query,
                    v,
                    n,
                    self.filters,
                    allow_missing_vectors=v is None,
                    extra_tiers=self.extra_tiers,
                )

            try:
                hits = await asyncio.to_thread(search, vec)
            except Exception as e:  # keep the keyword hits (re-raised without a vector)
                if vec is None:
                    raise
                why = f"vector search failed ({type(e).__name__})"
                hits = await asyncio.to_thread(search, None)
            cands = [
                Candidate(h.node, h.paper, hybrid=h.score)
                for h in hits
                if h.node not in self.exclude
            ][:k]
            if not why:
                return ToolResult(cands)
            # Switched off in the settings is a choice, not something that failed:
            # nothing ran "degraded", and such a result is kept like any other.
            marks = [] if why == VECTORS_OFF else ["vectors"]
            return ToolResult(cands, f"{why}; keyword search only", marks)

        return await self._run(
            "search_index", {"query": query, "k": k, "use_vector": use_vector}, go
        )

    async def _query_vector(self, query: str) -> tuple[list[float] | None, str]:
        """(query vector, "") or (None, why the vectors are not used)."""
        idx = self.index
        assert idx is not None
        if not self.ablation.use_vectors:
            return None, VECTORS_OFF
        if not idx.has_vectors:
            return None, "vectors missing"
        if self._vector_problem:
            return None, self._vector_problem
        try:
            text = f"{self.vector_context} {query}" if self.vector_context else query
            vec = (await self.embedder.embed_query([text]))[0]
        except Exception as e:  # noqa: BLE001 - keyword search still works
            return None, f"query embedding failed ({type(e).__name__})"
        dim = getattr(idx.vectors, "dim", None)
        if dim is not None and len(vec) != dim:
            self._vector_problem = (
                f"vectors dimension mismatch (index {dim}, embedder {len(vec)})"
            )
            return None, self._vector_problem
        return vec, ""

    async def expand(
        self, node: str, direction: Literal["refs", "cited_by"], k: int = 20
    ) -> ToolResult:
        async def go() -> ToolResult:
            if not self.ablation.use_graph:
                return ToolResult([], GRAPH_DISABLED)
            idx = self.index
            assert idx is not None
            if await asyncio.to_thread(idx.get, node) is None:
                return ToolResult([], f"unknown node {node}")
            nodes = await asyncio.to_thread(
                idx.neighbors,
                node,
                direction,
                k,
                self.filters,
                self.exclude,
                self.extra_tiers,
            )
            return ToolResult(await self._candidates(nodes))

        return await self._run(
            "expand", {"node": node, "direction": direction, "k": k}, go
        )

    async def co_cited(self, nodes: list[str], k: int = 10) -> ToolResult:
        async def go() -> ToolResult:
            if not self.ablation.use_graph:
                return ToolResult([], GRAPH_DISABLED)
            idx = self.index
            assert idx is not None
            known = [n for n in nodes if await asyncio.to_thread(idx.get, n)]
            if not known:
                return ToolResult([], "no known nodes given")
            pairs = await asyncio.to_thread(
                idx.co_cited, known, k, self.exclude, self.filters, self.extra_tiers
            )
            cands = await self._candidates([n for n, _ in pairs])
            counts = dict(pairs)
            for c in cands:
                c.co_citation = counts[c.node]
            note = "" if len(known) == len(nodes) else "some nodes unknown, ignored"
            return ToolResult(cands, note)

        return await self._run("co_cited", {"nodes": nodes, "k": k}, go)

    async def web_search(self, query: str, k: int = 10) -> ToolResult:
        async def go() -> ToolResult:
            if not self.web_sources:
                return ToolResult([], "no web sources configured")
            limit = self.max_web_searches
            if limit is not None and self.web_searches >= limit:
                return ToolResult([], f"web_search refused: at most {limit} per claim")
            self.web_searches += 1

            # each outside source gets WEB_SOURCE_SECONDS: a slow or rate-limited one
            # is reported as failed instead of holding the whole search (and the
            # spot) for minutes behind its retries
            async def one(s):
                try:
                    return await asyncio.wait_for(
                        s.search(query, k), WEB_SOURCE_SECONDS
                    )
                except TimeoutError:
                    return SourceError(s.name, None, "timed out")

            results = await asyncio.gather(
                *(one(s) for s in self.web_sources),
                return_exceptions=True,
            )
            papers: list[Paper] = []
            failed: list[str] = []
            for s, r in zip(self.web_sources, results, strict=True):
                if isinstance(r, SourceError):
                    failed.append(s.name)
                elif isinstance(r, BaseException):
                    raise r
                else:
                    papers += [p.model_copy(update={"source": "web"}) for p in r]
            # Tiers/areas do not apply to web papers (no CCF data); dates do.
            f = self.filters
            if f is not None:
                papers = [p for p in papers if _web_allowed(p, f)]
            merged = merge_papers(papers)[:k]
            cands = [Candidate(f"w:{p.key}", p) for p in merged]
            note = f"sources failed: {', '.join(failed)}" if failed else ""
            return ToolResult(cands, note, [f"web:{name}" for name in failed])

        return await self._run("web_search", {"query": query, "k": k}, go, False)

    async def read_fulltext(self, node: str, question: str) -> ToolResult:
        async def go() -> ToolResult:
            return ToolResult([], "full text unavailable in this phase")

        return await self._run(
            "read_fulltext", {"node": node, "question": question}, go, False
        )

    async def lookup_name(
        self, name: str, k: int = 10, cites_before: date | None = None
    ) -> ToolResult:
        """Papers whose title, then abstract, contains `name` as a phrase (exclusion,
        scope and filters as in `search_index`); candidates join the board as "name".
        `cites_before`: rank the matches by in-field citations as of that date (the
        excluded nodes never counted), not by whole-graph counts."""

        async def go() -> ToolResult:
            idx = self.index
            assert idx is not None
            n = 2 * k + len(self.exclude)
            hits = await asyncio.to_thread(
                functools.partial(
                    idx.name_lookup,
                    name,
                    n,
                    self.extra_tiers,
                    self.filters,
                    cites_before=cites_before,
                    exclude=self.exclude,
                )
            )
            cands = [
                Candidate(h.node, h.paper) for h in hits if h.node not in self.exclude
            ]
            return ToolResult((await self._vet(cands))[:k])

        return await self._run("lookup_name", {"name": name, "k": k}, go, via="name")

    async def cited_like(self, text: str, k: int = CITED_LIKE_K) -> ToolResult:
        """Works other papers cite for statements that read like `text` (the
        citation-context full-text search); cutoff, exclusion, scope and filters as
        in `fetch_nodes`. Candidates join the board as "cited_like"."""

        async def go() -> ToolResult:
            ctx = self.context_index
            if ctx is None:
                return ToolResult([], "no context index")
            idx = self.index
            assert idx is not None
            before = self.filters.published_before if self.filters else None
            got = await asyncio.to_thread(
                functools.partial(
                    ctx.works_cited_like,
                    text,
                    before=before,
                    exclude=self.exclude,
                    exclude_keys=self.exclude_keys,
                    k=k,
                )
            )
            nodes = [c.node for c in got if c.node not in self.exclude]
            cands = await self._candidates(list(dict.fromkeys(nodes)))
            return ToolResult(await self._vet(cands))

        return await self._run("cited_like", {"k": k}, go, via="cited_like")

    async def _vet(self, cands: list[Candidate]) -> list[Candidate]:
        """Candidates that are not the paper under evaluation and pass scope/filters."""
        return [
            c
            for c in cands
            if c.node not in self.exclude
            and not self._excluded(c)
            and await asyncio.to_thread(self._passes_filters, c)
        ]

    async def fetch_nodes(self, nodes: list[str], via: str = "context") -> ToolResult:
        """Index nodes proposed from outside (e.g. the citation-context index), fetched
        and checked like any candidate: excluded nodes, `exclude_keys`, the search scope
        and the filters all apply. Candidates join the board as `via`."""

        async def go() -> ToolResult:
            idx = self.index
            assert idx is not None
            cands = await self._candidates(
                [n for n in dict.fromkeys(nodes) if n not in self.exclude]
            )
            return ToolResult(await self._vet(cands))

        return await self._run("fetch_nodes", {"nodes": nodes[:20]}, go, via=via)

    async def search_bib(
        self, query: str, bib: Sequence[str], k: int = 10, via: str = "bib"
    ) -> ToolResult:
        """The draft's bibliography papers that best match `query` (keyword and, when
        possible, vector match among them), checked like any candidate."""

        async def go() -> ToolResult:
            idx = self.index
            assert idx is not None
            vec, _ = await self._query_vector(query)
            nodes = await asyncio.to_thread(idx.rank_within, query, list(bib), k, vec)
            cands = await self._candidates([n for n in nodes if n not in self.exclude])
            return ToolResult(await self._vet(cands))

        return await self._run("search_bib", {"query": query, "k": k}, go, via=via)

    async def suggest_papers(
        self,
        claim_text: str,
        analysis: ClaimAnalysis | None,
        llm: LLM,
        k: int = 10,
        category: bool = False,
        proposed: Awaitable[list] | None = None,
    ) -> ToolResult:
        """LLM proposals; only those matching an index record become candidates
        (`category`: ask for a class of work's representative papers). `proposed`:
        the model call already started by the caller (`propose(...)` as a task, so it
        runs alongside the searches); its failure is handled like a call made here."""

        async def go() -> ToolResult:
            if not self.ablation.use_suggest:
                return ToolResult([], "suggest disabled (ablation)")
            idx = self.index
            assert idx is not None
            stats = SuggestStats()
            try:
                proposals = await (
                    proposed
                    if proposed is not None
                    else propose(claim_text, analysis, llm, k, category)
                )
            except Exception as e:  # noqa: BLE001 - LLM failures never raise
                note, mark = failure("suggest", e)
                return ToolResult([], note, [mark])
            seen_titles: set[str] = set()
            unique = []
            for p in proposals:
                tk = title_key(p.title)
                if tk not in seen_titles:
                    seen_titles.add(tk)
                    unique.append(p)
            proposals = unique
            stats.proposed = len(proposals)
            nodes: list[str] = []
            for p in proposals:
                m = await asyncio.to_thread(
                    idx.match_searchable, p.title, p.year, p.authors, self.extra_tiers
                )
                if m == "unverified":
                    stats.unverified += 1
                elif m is None or m.node is None:
                    stats.dropped += 1
                elif m.node in nodes:
                    stats.dropped += 1  # another proposal matched the same record
                else:
                    nodes.append(m.node)
            cands: list[Candidate] = []
            for c in await self._candidates(nodes):
                if (
                    c.node in self.exclude
                    or self._excluded(c)
                    or not await asyncio.to_thread(self._passes_filters, c)
                ):
                    stats.dropped += 1
                    continue
                c.found_by = {"suggest"}
                cands.append(c)
            stats.matched = len(cands)
            return ToolResult(cands, json.dumps(stats.model_dump()))

        return await self._run(
            "suggest_papers", {"claim": claim_text[:200], "k": k}, go
        )

    def _passes_filters(self, c: Candidate) -> bool:
        """The search filters for one node (same rules as the SQL in graph/search)."""
        f = self.filters
        idx = self.index
        if idx is None:
            return True
        if c.node.startswith("p:"):
            return self._passes_scope_and_filters(c, f)
        if f is None:
            return True
        if not (
            f.tiers
            or f.areas
            or f.year_min is not None
            or f.year_max is not None
            or f.published_before is not None
        ):
            return True  # unrestricted external work
        # external work: year only, no tier/area
        y = c.paper.year
        if f.tiers or f.areas:
            return False
        if f.year_min is not None and (y is None or y < f.year_min):
            return False
        if f.year_max is not None and (y is None or y > f.year_max):
            return False
        return f.published_before is None or (
            y is not None and y < f.published_before.year
        )

    def _passes_scope_and_filters(self, c: Candidate, f: SearchFilters | None) -> bool:
        """An index node must be in the searchable scope (effective tiers) and pass `f`."""
        idx = self.index
        assert idx is not None
        track, targs = searchable_sql(extra_tiers=idx.tiers(self.extra_tiers))
        where = ["id = ?", track, "COALESCE(non_paper, 0) = 0"]
        args: list = [int(c.node[2:]), *targs]
        if f is None:
            from citescout.index import SearchFilters

            f = SearchFilters()
        if f.tiers:
            where.append(f"ccf_tier IN ({','.join('?' * len(f.tiers))})")
            args += f.tiers
        if f.areas:
            where.append(f"area IN ({','.join('?' * len(f.areas))})")
            args += f.areas
        if f.year_min is not None:
            where.append("year >= ?")
            args.append(f.year_min)
        if f.year_max is not None:
            where.append("year <= ?")
            args.append(f.year_max)
        if f.published_before is not None:
            where.append(published_before_sql())
            args += [f.published_before.isoformat(), f.published_before.year]
        with idx._lock:
            row = idx.db.execute(
                "SELECT 1 FROM papers WHERE " + " AND ".join(where), args
            ).fetchone()
        return row is not None

    async def _candidates(self, nodes: list[str]) -> list[Candidate]:
        idx = self.index
        assert idx is not None
        out = []
        for n in nodes:
            p = await asyncio.to_thread(idx.get, n)
            if p is not None:
                out.append(Candidate(n, p))
        return out
