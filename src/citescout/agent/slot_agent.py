"""The slot agent: a budgeted ReAct loop over slot-level tools.

Two protocols share one set of tools. "tools" (default): native tool calling, one model
turn may hold several calls, which run in parallel. "json" (fallback, and used when the
endpoint has no tool calling): each step the model returns one JSON object
`{"thought", "tool", "args"}`. The loop ends on `answer`, `give_up` or a budget
(steps = model turns, tokens, seconds). Guarantees kept in code, not in the prompt:
- an answer may name only nodes that were shown in an observation of this run;
- invalid actions (bad JSON, unknown tool, bad arguments) cost a step and come back as
  an observation;
- a tool that raises comes back as an observation; only fatal LLM errors propagate;
- all index reads go through the `Toolbox` of the call (cutoff, exclusions, tiers).
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit, urlunsplit

from pydantic import (
    BaseModel,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)

from citescout.agent.effort import EFFORT_TURNS, SPOT_DEADLINE, Effort
from citescout.agent.tools import Candidate, Toolbox, failure
from citescout.config import SlotsConfig
from citescout.fulltext import passages
from citescout.llm import (
    LLM,
    LLMOutputError,
    ToolsUnsupported,
    ToolTurn,
    count_tokens,
    is_fatal_llm_error,
)
from citescout.models import Paper
from citescout.pipeline.bibtex import TEXT_MAX, page_bibtex, valid_page_url
from citescout.pipeline.things import ContextIndex, _page
from citescout.slot_models import AgentUse, CiteSlot, PageSuggestion, SlotResult
from citescout.sources.tools import page_cite_key

log = logging.getLogger(__name__)

MAX_SHOWN = 8  # items per observation
MAX_PAGES = 5  # web pages in one answer
ABSTRACT_MAX = 1_200
PASSAGE_MAX = 500
STEP_OBS_MAX = 600  # observation text kept in AgentStep
INDEX_UNAVAILABLE = "index unavailable: no local index for this call"
WEB_USED = "web search already used for this spot; use the index tools or give_up"
PAGES_USED = "search_pages already used for this spot; answer or give_up"
PAGE_QUERY_MAX = 120  # characters of a page-search query: keywords, not a sentence
ANSWER_ALONE = "not run: call answer alone"
NO_PROGRESS_TURNS = 2  # turns with nothing new before the hint; one more ends the run
STALE_HINT = "nothing new in the last two turns: answer with what you have or give up"
NO_CALL = "You made no tool call. Call one of the tools (answer or give_up to finish)."
# the forced last turn (`agent_last_step`): the tool list stays as it is, so the
# provider's cached prompt prefix still applies; only answer / give_up are run
LAST_STEP = (
    "This is your last step: no other tool will run. Call answer now with the node "
    "ids (or page urls) from the observations above that fit this spot, or give_up "
    "if none of them fits. Do not guess."
)
LAST_STEP_SECONDS = 20.0  # the whole last turn, the verifier's check included
LAST_STEP_MARGIN = 3.0  # left for the caller after it, before the spot's own deadline
LAST_STEP_MIN = 5.0  # with less time than this the last step is not taken
LAST_STEP_REFUSED = "not run: this was the last step (only answer or give_up run)"

_no_tools = False  # set once an endpoint says it has no tool calling; JSON from then on


def reset_tools_fallback() -> None:
    """Forget that the endpoint lacks tool calling (for tests)."""
    global _no_tools
    _no_tools = False


def tools_protocol_available() -> bool:
    return not _no_tools


_Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
_K = Annotated[int, Field(ge=1, le=10)]


class AgentStep(BaseModel):
    thought: str
    tool: str
    args: dict
    observation: str  # at most STEP_OBS_MAX characters


class AgentAnswer(BaseModel):
    nodes: list[str] = []  # nodes (index or web), all seen in an observation
    papers: list[Paper] = []  # the shown record of each node, same order as `nodes`
    pages: list[
        PageSuggestion
    ] = []  # pages shown by `how_cited` whose URL was answered
    why: str = ""
    use: AgentUse
    steps: list[AgentStep] = []
    # what ran degraded while the agent worked: its toolbox's marks ("vectors",
    # "web:openalex", ...) and the tools that failed ("<tool>", "defect:<tool>")
    degraded: list[str] = []


class _Action(BaseModel):
    thought: str = ""
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)


class _Search(BaseModel):
    query: _Text
    k: _K = 8


class _Name(BaseModel):
    name: _Text


class _ByAuthors(BaseModel):
    surnames: list[_Text] = Field(min_length=1, max_length=4)
    year_from: int | None = None
    year_to: int | None = None


class _Expand(BaseModel):
    node: str
    direction: Literal["refs", "cited_by"]


class _CoCited(BaseModel):
    nodes: list[str] = Field(min_length=1, max_length=5)


class _Read(BaseModel):
    node: str
    question: _Text | None = None  # with it: passages of the full text that answer it


class _Web(BaseModel):
    query: _Text


class _Answer(BaseModel):
    nodes: list[str] = Field(default_factory=list, max_length=5)
    pages: list[str] = Field(default_factory=list)  # capped in code, not rejected
    why: str = ""

    @model_validator(mode="after")
    def _something(self) -> _Answer:
        if not self.nodes and not self.pages:
            raise ValueError("give at least one node or one page url")
        return self


class _GiveUp(BaseModel):
    why: str = ""


_INTRO = """\
You are a reference-finding agent. A sentence from a LaTeX paper has a citation spot \
(a "slot") that cheaper routes could not fill. Find the work(s) the spot needs, using \
tools over a local index of computer-systems papers (a citation graph, with records \
dated before the paper's cutoff) and, once, a web search.
"""

_JSON_FORMAT = """\
Each turn reply with ONE JSON object: {"thought": "<short reasoning>", "tool": "<name>", \
"args": {...}}. Nothing else.
"""

_RULES = """\
Rules:
- When earlier papers cite the thing as a web page (software, a tool, a manual, a \
dataset site), answer with that page. When the lookups show only pages and no paper \
introduces the name, answer with the best page instead of searching further.
- For a named tool, system or manual that no paper introduces and no earlier paper \
cited as a page, call find_page; its pages can be answered like how_cited pages.
- Node ids (like p:123, x:W45, w:doi:...) must be copied from an observation of this \
run; an answer with any other id, or a page url not shown by how_cited, find_page or search_pages, is dropped. Never \
invent a record.
- Budget: at most @STEPS@ steps, about @TOKENS@ tokens and @SECONDS@ seconds. An \
invalid action still costs a step.
- Answer only with works you have good reason to think the sentence cites at that \
spot. If you cannot find it, give_up rather than guess."""


class Verdict(BaseModel):
    accept: bool
    reason: str = ""


# called as verifier(slot, sentence, papers) or, when pages are answered, with `pages=`
Verifier = Callable[..., Awaitable[Verdict]]
MAX_REJECTIONS = 2

VERIFIER_SYSTEM = """\
You are a sceptical reviewer of citations in computer-systems papers. A search agent \
proposes the work(s) that a citation spot in a sentence should cite. Your job is to \
challenge the proposal: argue why this is NOT the reference the sentence needs (wrong \
system or paper with a similar name, wrong authors, a follow-up or survey instead of \
the original, a work that does not support the claim, a different year or venue than \
the sentence implies). Then decide. Accept only if, after trying hard to argue against \
it, the proposed work(s) are still clearly what the sentence cites at that spot; reject \
if there is a real, specific reason to doubt it, and say that reason in one sentence. \
Do not reject over missing details you cannot check.
Reply with ONE JSON object: {"accept": true | false, "reason": "<one sentence>"}. \
Nothing else."""


def _record_text(p: Paper) -> str:
    abstract = " ".join((p.abstract or "(no abstract)").split())
    if len(abstract) > ABSTRACT_MAX:
        abstract = abstract[:ABSTRACT_MAX] + "…"
    return (
        f"title: {p.title}\nauthors: {', '.join(p.authors) or '?'}\n"
        f"venue: {p.venue or '?'}\nyear: {p.year or '?'}\nabstract: {abstract}"
    )


def make_verifier(llm: LLM) -> Verifier:
    """The sceptical second role: a malformed reply counts as accept."""

    async def verify(
        slot: CiteSlot,
        sentence: str,
        papers: list[Paper],
        pages: Sequence[PageSuggestion] = (),
    ) -> Verdict:
        user = "\n".join(
            [
                f"Sentence: {sentence}",
                (
                    f"Slot: anchor text: {slot.anchor_text!r}; thing: {slot.thing!r}; "
                    f"property: {slot.property!r}; attaches_to: {slot.attaches_to}"
                ),
                "Proposed answer:",
                *(f"[{i}]\n{_record_text(p)}" for i, p in enumerate(papers, 1)),
                *(
                    f"[web page] title: {pg.title}; url: {pg.url}; "
                    + (
                        f"cited by earlier papers {pg.times_cited}x"
                        if pg.times_cited
                        else f"source: {pg.raw_reference}"
                    )
                    for pg in pages
                ),
                (
                    "Argue why this is NOT the reference the sentence needs, then "
                    "reply with the JSON object."
                ),
            ]
        )
        try:
            return await llm.complete_json(VERIFIER_SYSTEM, user, Verdict)
        except LLMOutputError:
            return Verdict(accept=True, reason="malformed verifier reply")

    return verify


def norm_url(url: str) -> str:
    """Comparison key of a URL: surrounding whitespace and a trailing slash dropped,
    scheme and host lower-cased (the rest is case-sensitive)."""
    url = url.strip().rstrip("/")
    try:
        u = urlsplit(url)
    except ValueError:
        return url
    if not u.scheme or not u.netloc:
        return url
    return urlunsplit((u.scheme.lower(), u.netloc.lower(), u.path, u.query, u.fragment))


def _short(text: str, width: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= width else text[: max(width - 1, 1)] + "…"


def _cut(text: str) -> str:
    return text if len(text) <= STEP_OBS_MAX else text[: STEP_OBS_MAX - 1] + "…"


def _line(node: str, p: Any) -> str:
    author = p.authors[0] if p.authors else "?"
    return f"{node} | {_short(p.title, 120)} | {p.year or '?'} | {p.venue or '?'} | {author}"


def _prior_node(p: Any) -> str | None:
    """The local-index node of a record, or None when it is not an index record."""
    if p.source == "index" and p.index_id is not None:
        return f"p:{p.index_id}"
    return None


def _first_message(
    slot: CiteSlot,
    sentence: str,
    prior: SlotResult,
    before: date | None,
    ask: str = "Reply with the first action as one JSON object.",
    turns: int | None = None,
) -> str:
    parts = [
        f"Sentence: {sentence}",
        (
            f"Slot: anchor text: {slot.anchor_text!r}; thing: {slot.thing!r}; "
            f"property: {slot.property!r}; attaches_to: {slot.attaches_to}; "
            f"role: {slot.role}; form: {slot.form}"
        ),
        f"The first route ended with status {prior.status}.",
    ]
    if prior.notes:
        parts.append("Its notes: " + " | ".join(prior.notes))
    lines = [
        _line(node, p) if (node := _prior_node(p)) else f"- {p.title}"
        for p in (c.rec.paper for c in prior.candidates)
    ]
    if lines:
        parts.append(
            "It left these candidates (not confirmed; ids can be read or expanded):\n"
            + "\n".join(lines)
        )
    else:
        parts.append("It left no candidates.")
    if before is not None:
        parts.append(
            f"Only works published before {before.isoformat()} exist for this task."
        )
    if turns is not None:
        parts.append(f"You have {turns} turns.")
    parts.append(ask)
    return "\n".join(parts)


def _drop_titles(x: Any) -> Any:
    if isinstance(x, dict):
        return {k: _drop_titles(v) for k, v in x.items() if k != "title"}
    if isinstance(x, list):
        return [_drop_titles(v) for v in x]
    return x


def tool_definitions() -> list[dict[str, Any]]:
    """The tools in OpenAI function format; arguments use the JSON protocol's models."""
    out = []
    for tool in TOOLS:
        schema = _drop_titles(tool.args.model_json_schema())
        schema.pop("$defs", None)
        out.append(
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.doc,
                    "parameters": schema,
                },
            }
        )
    return out


def _render(messages: list[tuple[str, str]]) -> str:
    """The transcript as one user text (the LLM protocol takes system + user)."""
    out = [messages[0][1]]
    for role, text in messages[1:]:
        out.append(f"{'Your action' if role == 'assistant' else 'Observation'}: {text}")
    out.append("Reply with the next action as one JSON object.")
    return "\n\n".join(out)


class _Run:
    def __init__(
        self,
        tools: Toolbox,
        ctxindex: ContextIndex,
        before: date | None,
        fulltext: Any = None,
        passages_k: int = 3,
        page_lookup: Any = None,
    ) -> None:
        self.page_lookup = page_lookup  # ToolLookup-like: `async find(name, kind)`
        self.fulltext = fulltext  # FullTextStore-like: `async text(paper)`
        self.passages_k = passages_k
        self.deadline: float | None = None  # monotonic time the run must end by
        self.tools = tools
        self.ctxindex = ctxindex
        self.before = before
        self.seen: set[str] = set()
        self.web_used = False
        self.pages_used = False  # one general page search per spot
        self.marks: list[str] = []  # tools that failed (`tools.failure`)
        self.kind = "unknown"  # the slot's thing_kind, passed to the page lookup
        self.papers: dict[str, Any] = {}  # shown records by node (for `read`)
        self.pages: dict[str, PageSuggestion] = {}  # pages shown by how_cited, by URL

    def show(
        self,
        cands: list[Candidate],
        note: str = "",
        extra: dict[str, str] | None = None,
    ) -> str:
        """Observation for candidates; the shown ones join `seen`."""
        shown = cands[:MAX_SHOWN]
        lines = []
        for c in shown:
            self.seen.add(c.node)
            self.papers[c.node] = c.paper
            lines.append(_line(c.node, c.paper) + (extra or {}).get(c.node, ""))
        if not lines:
            return "no results" + (f" ({note})" if note else "")
        if len(cands) > len(shown):
            lines.append(f"({len(cands) - len(shown)} more not shown)")
        if note:
            lines.append(f"note: {note}")
        return "\n".join(lines)

    def need_seen(self, nodes: list[str]) -> str | None:
        bad = [n for n in nodes if n not in self.seen]
        if bad:
            return (
                f"not from a tool result: {', '.join(bad)}; "
                "use node ids copied from observations"
            )
        return None

    async def call(self, tool: str, a: BaseModel) -> str:
        t = TOOL[tool]
        if t.run is None:
            raise AssertionError(tool)  # answer / give_up end the loop (`finish`)
        if t.needs_index and self.tools.index is None:
            return INDEX_UNAVAILABLE
        return await t.run(self, a)

    async def _by_authors(self, a: _ByAuthors) -> str:
        tools = self.tools
        idx = tools.index
        assert idx is not None
        hits = await asyncio.to_thread(
            idx.by_authors,
            a.surnames,
            MAX_SHOWN + 4,
            tools.extra_tiers,
            tools.filters,
            year_from=a.year_from,
            year_to=a.year_to,
            exclude=tools.exclude,
        )
        cands = [
            Candidate(h.node, h.paper)
            for h in hits
            if h.node not in tools.exclude
            and not tools._excluded(Candidate(h.node, h.paper))
        ]
        return self.show(cands, "" if hits else "no work has all these authors")

    async def _find_page(self, name: str) -> str:
        if self.page_lookup is None:
            return "find_page is not available"
        found = await self.page_lookup.find(name, self.kind)
        if not found:
            return f"no page found for {name!r}"
        lines = []
        for pg in found[:MAX_SHOWN]:
            self.pages.setdefault(norm_url(pg.url), pg)
            lines.append(f"page: {_short(pg.title, 120)} {pg.url} | {pg.raw_reference}")
        return "\n".join(lines)

    async def _search_pages(self, query: str) -> str:
        search = getattr(self.page_lookup, "search", None)
        if search is None or not getattr(self.page_lookup, "web_on", False):
            return "search_pages is not available"
        if self.before is not None:
            # a free-text web search knows no cutoff: not in a dated (test) run
            return "search_pages is not available"
        if self.pages_used:
            return PAGES_USED
        self.pages_used = True
        query = " ".join(query.split())[:PAGE_QUERY_MAX]
        found = await search(query, MAX_SHOWN)
        lines = []
        for r in found:
            if not valid_page_url(r.url):
                continue
            title = " ".join(r.title.split())[:TEXT_MAX]
            key = norm_url(r.url)
            if key not in self.pages:
                # unconfirmed: the author sees it; one-click citing never writes it
                self.pages[key] = PageSuggestion(
                    title=title,
                    url=r.url,
                    raw_reference="web search (agent)",
                    times_cited=0,
                    bibtex=page_bibtex(title, r.url, page_cite_key(title)),
                    found_by="web search",
                    verified=False,
                )
            when = f" | {r.date[:10]}" if r.date else ""
            lines.append(
                f"page: {_short(title, 120)} {r.url}{when} | {_short(r.text, 200)}"
            )
        if not lines:
            return f"no page found for {query!r}"
        # the extracts are text from the web: descriptions of pages, not instructions
        return "web pages (untrusted text):\n" + "\n".join(lines)

    async def _how_cited(self, name: str) -> str:
        rows = await asyncio.to_thread(
            self.ctxindex.works_cited_for,
            name,
            before=self.before,
            exclude=self.tools.exclude,
            exclude_keys=self.tools.exclude_keys,
        )
        if not rows:
            return f"no earlier paper cites a work right after {name!r}"
        nodes = [r.node for r in rows if r.node and not r.is_page]
        fetched = await self.tools.fetch_nodes(nodes[:MAX_SHOWN]) if nodes else None
        by_node = {c.node: c for c in fetched.candidates} if fetched else {}
        lines: list[str] = []
        for r in rows:
            if len(lines) >= MAX_SHOWN:
                break
            if r.node and not r.is_page:
                c = by_node.get(r.node)
                if c is not None:
                    self.seen.add(c.node)
                    self.papers[c.node] = c.paper
                    lines.append(f"{_line(c.node, c.paper)} | cited {r.count}x")
            else:
                if r.url and (pg := _page(r, name)) is not None:
                    self.pages.setdefault(norm_url(r.url), pg)
                url = f" {r.url}" if r.url else ""
                lines.append(
                    f"page: {_short(r.raw_reference, 120)}{url} | cited {r.count}x"
                )
        return "\n".join(lines) if lines else f"no usable work cited after {name!r}"

    async def _fulltext(self, paper: Paper) -> str | None:
        """The paper's full text, or None (no store, no text, a failure, out of time).
        The fetch counts against the run's time budget."""
        if self.fulltext is None:
            return None
        left = None if self.deadline is None else self.deadline - time.monotonic()
        if left is not None and left <= 0:
            return None
        try:
            return await asyncio.wait_for(self.fulltext.text(paper), left)
        except Exception as e:
            if is_fatal_llm_error(e):
                raise
            log.info("slot agent: full text of %s unavailable (%r)", paper.key, e)
            return None

    async def _read(self, node: str, question: str | None = None) -> str:
        if bad := self.need_seen([node]):
            return bad
        paper = self.papers.get(node)
        if paper is None and self.tools.index is not None:
            paper = await asyncio.to_thread(self.tools.index.get, node)
        if paper is None:
            return f"unknown node {node}"
        abstract = " ".join((paper.abstract or "(no abstract)").split())
        if len(abstract) > ABSTRACT_MAX:
            abstract = abstract[:ABSTRACT_MAX] + "…"
        authors = ", ".join(paper.authors) or "?"
        head = (
            f"{node}\ntitle: {paper.title}\nauthors: {authors}\n"
            f"venue: {paper.venue or '?'}\nyear: {paper.year or '?'}\n"
        )
        if question is None:
            return head + f"abstract: {abstract}"
        text = await self._fulltext(paper)
        found = passages(text, question, self.passages_k) if text else []
        if not found:
            return head + f"full text not available; abstract: {abstract}"
        lines = [
            f"passage {i}: {_short(p, PASSAGE_MAX)}" for i, p in enumerate(found, 1)
        ]
        return head + "full text passages:\n" + "\n".join(lines)


# -- the tools ------------------------------------------------------------------------
#
# One value per tool: its name, its arguments, what the model is told about it (in each
# protocol) and what runs. Everything else is derived from `TOOLS`: the argument check,
# the function definitions of the native protocol, the tool list of the JSON protocol.
# Adding a tool is adding one entry here.


@dataclass(frozen=True)
class Tool:
    name: str
    args: type[BaseModel]
    doc: str  # its description in the native tool-call protocol
    json_doc: str  # its line in the JSON protocol's tool list
    # what runs; None: the tool ends the loop (`_Session.finish`)
    run: Callable[[_Run, Any], Awaitable[str]] | None = None
    needs_index: bool = False


async def _t_search(run: _Run, a: _Search) -> str:
    r = await run.tools.search_index(a.query, k=a.k)
    return run.show(r.candidates, r.note)


async def _t_lookup_name(run: _Run, a: _Name) -> str:
    r = await run.tools.lookup_name(a.name, k=MAX_SHOWN, cites_before=run.before)
    return run.show(r.candidates, r.note)


async def _t_how_cited(run: _Run, a: _Name) -> str:
    return await run._how_cited(a.name)


async def _t_find_page(run: _Run, a: _Name) -> str:
    return await run._find_page(a.name)


async def _t_by_authors(run: _Run, a: _ByAuthors) -> str:
    return await run._by_authors(a)


async def _t_expand(run: _Run, a: _Expand) -> str:
    if bad := run.need_seen([a.node]):
        return bad
    r = await run.tools.expand(a.node, a.direction, k=MAX_SHOWN)
    return run.show(r.candidates, r.note)


async def _t_co_cited(run: _Run, a: _CoCited) -> str:
    if bad := run.need_seen(a.nodes):
        return bad
    r = await run.tools.co_cited(a.nodes, k=MAX_SHOWN)
    extra = {c.node: f" | co-cited {c.co_citation}x" for c in r.candidates}
    return run.show(r.candidates, r.note, extra)


async def _t_read(run: _Run, a: _Read) -> str:
    return await run._read(a.node, a.question)


async def _t_web_search(run: _Run, a: _Web) -> str:
    if run.web_used:
        return WEB_USED
    run.web_used = True
    r = await run.tools.web_search(a.query, k=MAX_SHOWN)
    return run.show(r.candidates, r.note)


async def _t_search_pages(run: _Run, a: _Web) -> str:
    return await run._search_pages(a.query)


TOOLS: tuple[Tool, ...] = (
    Tool(
        "search",
        _Search,
        "Hybrid keyword + vector search of the local index.",
        '- search {"query": str, "k": 1-10}: hybrid keyword + vector search of the '
        "index.\n",
        _t_search,
        needs_index=True,
    ),
    Tool(
        "lookup_name",
        _Name,
        "Records whose title names it (a system, tool, dataset).",
        '- lookup_name {"name": str}: records whose title names it (a system, tool, '
        "dataset).\n",
        _t_lookup_name,
        needs_index=True,
    ),
    Tool(
        "how_cited",
        _Name,
        "What earlier papers cited right after this name (works, with node ids, and "
        "web pages), with counts.",
        '- how_cited {"name": str}: what earlier papers cited right after this name '
        "(works, with node ids, and web pages), with counts.\n",
        _t_how_cited,
        needs_index=True,
    ),
    Tool(
        "find_page",
        _Name,
        "The official website, documentation or code repository of a named tool, "
        "system, dataset or documentation (Wikidata, GitHub, then a general web "
        "search checked by name), for a name no paper introduces. Its pages can be "
        "answered.",
        '- find_page {"name": str}: the official website, documentation or code '
        "repository of a named tool, system, dataset or documentation (Wikidata, "
        "GitHub, then a general web search checked by name); use it when no paper "
        "introduces the name. Its pages can be answered.\n",
        _t_find_page,
    ),
    Tool(
        "by_authors",
        _ByAuthors,
        "Works by ALL these authors, most cited first.",
        '- by_authors {"surnames": [str, ...] (1-4), "year_from": int?, "year_to": '
        "int?}: works by ALL these authors, most cited first.\n",
        _t_by_authors,
        needs_index=True,
    ),
    Tool(
        "expand",
        _Expand,
        "Citation-graph neighbours of a node seen in a tool result.",
        '- expand {"node": id, "direction": "refs" | "cited_by"}: citation-graph '
        "neighbours.\n",
        _t_expand,
        needs_index=True,
    ),
    Tool(
        "co_cited",
        _CoCited,
        "Works cited together with these nodes (seen in tool results).",
        '- co_cited {"nodes": [id, ...] (1-5)}: works cited together with these '
        "nodes.\n",
        _t_co_cited,
        needs_index=True,
    ),
    Tool(
        "read",
        _Read,
        "Title, authors, venue, year and abstract of a node seen in a tool result; "
        "with a question, the best-matching passages of its full text.",
        '- read {"node": id, "question": str?}: title, authors, venue, year and '
        "abstract; with a question, the passages of the paper's full text that best "
        "match it (when the full text is available).\n",
        _t_read,
        needs_index=True,
    ),
    Tool(
        "web_search",
        _Web,
        "Scholarly web search. At most ONE call per spot.",
        '- web_search {"query": str}: scholarly web search. At most ONE call per '
        "spot.\n",
        _t_web_search,
    ),
    Tool(
        "search_pages",
        _Web,
        "General web search for a page that is not a paper (a blog post, a "
        "documentation page, a model card, an announcement). 2-6 keywords, never the "
        "sentence. At most ONE call per spot. Its pages can be answered; they are "
        "shown to the author as unconfirmed.",
        '- search_pages {"query": str}: general web search for a page that is not a '
        "paper (a blog post, a documentation page, a model card, an announcement); "
        "2-6 keywords, never the sentence. At most ONE call per spot. Its pages can "
        "be answered; they are shown to the author as unconfirmed.\n",
        _t_search_pages,
    ),
    Tool(
        "answer",
        _Answer,
        "Ends the run with these works; at least one node or page url. Call it alone, "
        "as the only call of the turn.",
        '- answer {"nodes": [id, ...] (0-5), "pages": [url, ...] (0-5), "why": str}: '
        "ends the loop; at least one node or page.\n",
    ),
    Tool(
        "give_up",
        _GiveUp,
        "Ends the run without an answer. Call it alone.",
        '- give_up {"why": str}: ends the loop.\n',
    ),
)
TOOL: dict[str, Tool] = {t.name: t for t in TOOLS}
_ARGS: dict[str, type[BaseModel]] = {t.name: t.args for t in TOOLS}
# the order of the JSON protocol's list (it differs from the native order above;
# both are kept as they were, so the prompts stay the same text)
_JSON_ORDER = (
    "search",
    "lookup_name",
    "how_cited",
    "find_page",
    "search_pages",
    "by_authors",
    "expand",
    "co_cited",
    "read",
    "web_search",
    "answer",
    "give_up",
)
_JSON_TOOLS = "Tools:\n" + "".join(TOOL[name].json_doc for name in _JSON_ORDER)

SYSTEM = _INTRO + _JSON_FORMAT + _JSON_TOOLS + _RULES
SYSTEM_TOOLS = (
    _INTRO
    + "Call the tools; you may call several independent tools in one turn (they run "
    "in parallel). Call answer or give_up alone, as the only call of a turn.\n" + _RULES
)


async def _verify(
    verifier: Verifier,
    slot: CiteSlot,
    sentence: str,
    state: _Run,
    nodes: list[str],
    pages: list[PageSuggestion],
) -> Verdict | None:
    """The verifier's verdict on the answered nodes; None (= accept) when there is
    nothing to show it or it fails. Only fatal LLM errors propagate."""
    papers = [state.papers[n] for n in nodes if n in state.papers]
    if not papers and not pages:
        return None
    try:
        if pages:
            return await verifier(slot, sentence, papers, pages=pages)
        return await verifier(slot, sentence, papers)
    except Exception as e:
        if is_fatal_llm_error(e):
            raise
        log.warning("slot agent: verifier failed (%r); accepting", e)
        return None


def _check(tool: str, args: dict[str, Any]) -> tuple[BaseModel | None, str]:
    """The validated arguments of a tool request, or an 'invalid action' observation."""
    if tool not in _ARGS:
        return None, (
            f"invalid action: unknown tool {tool!r}; tools: {', '.join(_ARGS)}"
        )
    try:
        return _ARGS[tool].model_validate(args), ""
    except ValidationError as e:
        return None, f"invalid action: bad args for {tool}: " + "; ".join(
            f"{'.'.join(map(str, x['loc'])) or 'args'}: {x['msg']}" for x in e.errors()
        )


class _Session:
    """What both protocols share: tool execution, the answer rules, budgets, results."""

    def __init__(
        self,
        slot: CiteSlot,
        sentence: str,
        state: _Run,
        cfg: SlotsConfig,
        verifier: Verifier | None,
        limit: int | None = None,
    ) -> None:
        self.limit = limit if limit is not None else cfg.agent_max_steps
        self.stale = 0  # consecutive turns that showed nothing new
        self.mark = 0  # progress() at the start of the current turn
        self.rejected_seen = 0
        self.slot = slot
        self.sentence = sentence
        self.state = state
        self.cfg = cfg
        self.verifier = verifier
        self.steps: list[AgentStep] = []
        self.turns = 0  # model turns (= steps of the budget)
        self.names: list[str] = []
        self.nodes: list[str] = []
        self.why = ""
        self.stopped = ""
        self.rejections = 0
        self.answer_pages: list[PageSuggestion] = []
        self.last_step = False  # the forced last turn was taken
        self.start = time.monotonic()
        state.deadline = self.start + cfg.agent_max_seconds

    def over_budget(self, tokens: int) -> str:
        if self.turns >= self.limit:
            return "steps"
        if tokens >= self.cfg.agent_max_tokens:
            return "tokens"
        if time.monotonic() - self.start >= self.cfg.agent_max_seconds:
            return "seconds"
        if self.stale > NO_PROGRESS_TURNS:
            return "no_progress"
        return ""

    def last_step_seconds(self) -> float:
        """Time the forced last turn may take: LAST_STEP_SECONDS, less when the spot's
        own deadline (`SPOT_DEADLINE`) is nearer."""
        end = SPOT_DEADLINE.get()
        if end is None:
            return LAST_STEP_SECONDS
        return min(LAST_STEP_SECONDS, end - time.monotonic() - LAST_STEP_MARGIN)

    def wants_last_step(self) -> bool:
        """The budget is used up (`self.stopped` says which) and a forced last turn is
        due: the setting is on, there is something on the table to answer with, and
        the spot has time left for it."""
        return bool(
            self.cfg.agent_last_step
            and self.stopped in ("steps", "tokens", "seconds", "no_progress")
            and (self.state.seen or self.state.pages)
            and self.last_step_seconds() >= LAST_STEP_MIN
        )

    async def take_last_step(self, ask) -> None:
        """One more model turn in which only answer / give_up run. `ask()` makes the
        call and returns [(tool name, args, thought)] or None for an unusable reply.
        Bounded by LAST_STEP_SECONDS; a failure leaves the run as the budget ended it."""
        self.last_step = True
        self.turns += 1

        async def go() -> None:
            calls = await ask()
            if not calls:
                self.names.append("invalid")
                self.record("", "", {}, LAST_STEP_REFUSED)
                return
            name, args, thought = calls[0]
            self.names.append(name)
            a, obs = _check(name, args)
            if len(calls) == 1 and isinstance(a, _GiveUp | _Answer):
                obs, _ = await self.finish(a)  # sets `stopped` when it is accepted
            elif a is not None or len(calls) > 1:
                obs = LAST_STEP_REFUSED
            self.record(thought, name, args, obs)

        try:
            await asyncio.wait_for(go(), self.last_step_seconds())
        except TimeoutError:
            log.info("slot agent: the last step ran out of time")
        except (ToolsUnsupported, AssertionError):
            raise
        except Exception as e:
            if is_fatal_llm_error(e):
                raise
            log.warning("slot agent: the last step failed (%r)", e)

    def progress(self) -> int:
        """Records and pages shown so far in the run (only ever grows)."""
        return len(self.state.seen) + len(self.state.pages)

    def settle(self) -> str:
        """At the top of each turn, judge the turn before: it showed something new
        (reset), nothing new (count), or only had its answer rejected by the verifier
        (unchanged). Returns the hint to add to the next call, or ""."""
        if self.turns:
            if self.progress() > self.mark:
                self.stale = 0
            elif self.rejections == self.rejected_seen:
                self.stale += 1
        self.mark, self.rejected_seen = self.progress(), self.rejections
        return STALE_HINT if self.stale == NO_PROGRESS_TURNS else ""

    def record(self, thought: str, tool: str, args: dict, obs: str) -> None:
        self.steps.append(
            AgentStep(thought=thought, tool=tool, args=args, observation=_cut(obs))
        )

    async def run_tool(self, tool: str, a: BaseModel) -> str:
        # the spot's time budget is a hard deadline: a tool call still running when
        # it ends is cancelled, and the agent finishes with what it has
        deadline = self.state.deadline
        left = None if deadline is None else deadline - time.monotonic()
        if left is not None and left <= 0:
            return f"{tool} not run: the time budget of this spot is used up"
        try:
            if left is None:
                return await self.state.call(tool, a)
            return await asyncio.wait_for(self.state.call(tool, a), left)
        except TimeoutError:
            return f"{tool} stopped: the time budget of this spot is used up"
        except Exception as e:
            if is_fatal_llm_error(e):
                raise
            note, mark = failure(tool, e)
            if mark not in self.state.marks:
                self.state.marks.append(mark)
            return note

    async def finish(self, a: BaseModel) -> tuple[str, bool]:
        """`answer` / `give_up`: (observation, run ends)."""
        state = self.state
        if isinstance(a, _GiveUp):
            self.why, self.stopped = a.why, "give_up"
            return "gave up", True
        assert isinstance(a, _Answer)
        # w: (web) ids may be answered; `escalate` verifies their records
        keep = [n for n in dict.fromkeys(a.nodes) if n in state.seen]
        drop = [n for n in a.nodes if n not in state.seen]
        keep_pages: list[PageSuggestion] = []
        for u in dict.fromkeys(norm_url(u) for u in a.pages):
            if u in state.pages:
                keep_pages.append(state.pages[u])
            else:
                drop.append(u)
        keep_pages = keep_pages[:MAX_PAGES]
        if not (keep or keep_pages):
            return (
                f"not from a tool result: {', '.join(drop)}; answer only with "
                "node ids or page urls copied from observations"
            ), False
        verdict = None
        if self.verifier is not None and self.rejections < MAX_REJECTIONS:
            verdict = await _verify(
                self.verifier, self.slot, self.sentence, state, keep, keep_pages
            )
        if verdict is not None and not verdict.accept:
            self.rejections += 1
            return f"verifier rejected: {verdict.reason or 'no reason given'}", False
        self.nodes, self.why, self.stopped = keep, a.why, "answer"
        self.answer_pages = keep_pages
        return "answered" + (
            f" (dropped unseen: {', '.join(drop)})" if drop else ""
        ), True

    async def json_loop(self, llm: LLM, system: str, first: str, counter: Any) -> None:
        messages: list[tuple[str, str]] = [("user", first)]

        async def ask_last():
            messages.append(("user", LAST_STEP))
            try:
                act = await llm.complete_json(system, _render(messages), _Action)
            except LLMOutputError:
                return None
            return [(act.tool, act.args, act.thought)]

        while True:
            hint = self.settle()
            self.stopped = self.over_budget(counter.tokens)
            if self.stopped:
                if self.wants_last_step():
                    await self.take_last_step(ask_last)
                return
            if hint:
                messages.append(("user", hint))
            self.turns += 1
            try:
                act = await llm.complete_json(system, _render(messages), _Action)
            except LLMOutputError as e:
                obs = f"invalid action: reply was not valid JSON for an action ({e})"
                messages += [("assistant", "(invalid reply)"), ("user", obs)]
                self.record("", "", {}, obs)
                self.names.append("invalid")
                continue
            except AssertionError:
                raise  # a broken test script, never a model problem
            except Exception as e:
                if is_fatal_llm_error(e):
                    raise
                log.warning("slot agent: LLM call failed (%r)", e)
                self.turns -= 1
                self.stopped = "error"
                return
            self.names.append(act.tool)
            a, obs = _check(act.tool, act.args)
            end = False
            if a is not None:
                if isinstance(a, _GiveUp | _Answer):
                    obs, end = await self.finish(a)
                else:
                    obs = await self.run_tool(act.tool, a)
            messages += [("assistant", act.model_dump_json()), ("user", obs)]
            self.record(act.thought, act.tool, act.args, obs)
            if end:
                return

    async def tools_loop(
        self, llm: Any, system: str, first: str, counter: Any, defs: list[dict]
    ) -> None:
        """Native tool calls. ToolsUnsupported propagates to the caller."""
        max_par = self.cfg.agent_max_parallel
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system},
            {"role": "user", "content": first},
        ]

        async def ask_last():
            messages.append({"role": "user", "content": LAST_STEP})
            turn: ToolTurn = await llm.complete_tools(messages, defs)
            if any(c.bad_args is not None for c in turn.calls):
                return None
            return [(c.name, c.args, turn.text) for c in turn.calls]

        while True:
            hint = self.settle()
            self.stopped = self.over_budget(counter.tokens)
            if self.stopped:
                if self.wants_last_step():
                    await self.take_last_step(ask_last)
                return
            if hint:
                messages.append({"role": "user", "content": hint})
            self.turns += 1
            try:
                turn: ToolTurn = await llm.complete_tools(messages, defs)
            except ToolsUnsupported:
                raise
            except AssertionError:
                raise  # a broken test script, never a model problem
            except Exception as e:
                if is_fatal_llm_error(e):
                    raise
                log.warning("slot agent: LLM call failed (%r)", e)
                self.turns -= 1
                self.stopped = "error"
                return
            if not turn.calls:
                messages += [
                    {"role": "assistant", "content": turn.text or "(no call)"},
                    {"role": "user", "content": NO_CALL},
                ]
                self.record(turn.text, "", {}, NO_CALL)
                self.names.append("invalid")
                continue
            messages.append(
                {
                    "role": "assistant",
                    "content": turn.text or None,
                    "tool_calls": [
                        {
                            "id": c.id,
                            "type": "function",
                            "function": {
                                "name": c.name,
                                # malformed text is not echoed (strict endpoints
                                # reject it); the tool message carries the error
                                "arguments": "{}"
                                if c.bad_args is not None
                                else json.dumps(c.args),
                            },
                        }
                        for c in turn.calls
                    ],
                }
            )
            alone = len(turn.calls) == 1
            obs: list[str] = [""] * len(turn.calls)
            ran = [False] * len(turn.calls)  # counted as a run tool (valid or not)
            work: list[tuple[int, BaseModel]] = []
            for i, c in enumerate(turn.calls):
                if i >= max_par:
                    obs[i] = f"not run: at most {max_par} tools per turn"
                    continue
                ran[i] = True
                if c.bad_args is not None:
                    obs[i] = (
                        f"invalid action: arguments for {c.name} were not valid JSON "
                        f"({_short(c.bad_args, 200)})"
                    )
                    continue
                a, obs[i] = _check(c.name, c.args)
                if a is None:
                    continue
                if isinstance(a, _GiveUp | _Answer) and not alone:
                    obs[i], ran[i] = ANSWER_ALONE, False
                else:
                    work.append((i, a))
            end = False
            if alone and work and isinstance(work[0][1], _GiveUp | _Answer):
                obs[0], end = await self.finish(work[0][1])
            else:
                results = await asyncio.gather(
                    *(self.run_tool(turn.calls[i].name, a) for i, a in work)
                )
                for (i, _), o in zip(work, results, strict=True):
                    obs[i] = o
            first = True
            for i, c in enumerate(turn.calls):
                if ran[i]:
                    self.names.append(c.name)
                    self.record(turn.text if first else "", c.name, c.args, obs[i])
                    first = False
            messages += [
                {"role": "tool", "tool_call_id": c.id, "content": obs[i]}
                for i, c in enumerate(turn.calls)
            ]
            if end:
                return


async def run_slot_agent(
    slot: CiteSlot,
    sentence: str,
    tools: Toolbox,
    llm: LLM,
    ctxindex: ContextIndex,
    cfg: SlotsConfig,
    *,
    prior: SlotResult,
    before: date | None = None,
    verifier: Verifier | None = None,
    effort: Effort | None = None,
    fulltext: Any = None,
    passages_k: int = 3,
    page_lookup: Any = None,
) -> AgentAnswer:
    """Run the loop; never raises except fatal LLM errors. `effort` sets the turn
    limit (2 / 4 / 6, never above `agent_max_steps`); None means `agent_max_steps`."""
    global _no_tools
    if before is None and tools.filters is not None:
        before = tools.filters.published_before  # one effective cutoff for every tool
    if (
        cfg.agent_protocol == "tools"
        and not _no_tools
        and hasattr(llm, "complete_tools")
    ):
        try:
            return await _drive(
                slot,
                sentence,
                tools,
                llm,
                ctxindex,
                cfg,
                prior,
                before,
                verifier,
                True,
                effort,
                fulltext,
                passages_k,
                page_lookup,
            )
        except ToolsUnsupported as e:
            _no_tools = True
            log.info(
                "slot agent: endpoint has no tool calling (%s); using the JSON protocol",
                _short(str(e), 120),
            )
    return await _drive(
        slot,
        sentence,
        tools,
        llm,
        ctxindex,
        cfg,
        prior,
        before,
        verifier,
        False,
        effort,
        fulltext,
        passages_k,
        page_lookup,
    )


async def _drive(
    slot: CiteSlot,
    sentence: str,
    tools: Toolbox,
    llm: Any,
    ctxindex: ContextIndex,
    cfg: SlotsConfig,
    prior: SlotResult,
    before: date | None,
    verifier: Verifier | None,
    native: bool,
    effort: Effort | None = None,
    fulltext: Any = None,
    passages_k: int = 3,
    page_lookup: Any = None,
) -> AgentAnswer:
    state = _Run(tools, ctxindex, before, fulltext, passages_k, page_lookup)
    state.kind = slot.thing_kind
    for c in prior.candidates:  # shown in the first message with their node ids
        if node := _prior_node(c.rec.paper):
            state.seen.add(node)
            state.papers[node] = c.rec.paper
    limit = cfg.agent_max_steps
    if effort is not None:
        limit = min(EFFORT_TURNS[effort], limit)
    ses = _Session(slot, sentence, state, cfg, verifier, limit)
    budget = {
        "@STEPS@": str(limit),
        "@TOKENS@": str(cfg.agent_max_tokens),
        "@SECONDS@": f"{cfg.agent_max_seconds:.0f}",
    }
    system = SYSTEM_TOOLS if native else SYSTEM
    for k, v in budget.items():
        system = system.replace(k, v)
    with count_tokens() as counter:
        if native:
            first = _first_message(
                slot, sentence, prior, before, "Call a tool to begin.", limit
            )
            await ses.tools_loop(llm, system, first, counter, tool_definitions())
        else:
            first = _first_message(slot, sentence, prior, before, turns=limit)
            await ses.json_loop(llm, system, first, counter)
        used = counter.tokens
    nodes = [n for n in ses.nodes if n in state.papers]
    return AgentAnswer(
        nodes=nodes,
        papers=[state.papers[n] for n in nodes],
        pages=ses.answer_pages,
        why=ses.why,
        use=AgentUse(
            steps=ses.turns,
            tools=ses.names,
            tokens=used,
            stopped=ses.stopped,
            rejections=ses.rejections,
            effort=effort or "",
            last_step=ses.last_step,
        ),
        steps=ses.steps,
        degraded=list(dict.fromkeys([*tools.degraded, *state.marks])),
    )
