"""Shared data models."""

from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import (
    BaseModel,
    Field,
    field_serializer,
    field_validator,
    model_serializer,
)

from citescout.text import normalize_title

VenueKind = Literal["conference", "journal", "workshop", "preprint", "other"]
ClaimKind = Literal["topic", "method", "fact"]
Verdict = Literal["supports", "partial", "no"]

_DOI_PREFIX = re.compile(r"^(?:https?://)?(?:dx\.)?doi\.org/", re.IGNORECASE)


class Paper(BaseModel):
    title: str
    authors: list[str] = []
    year: int | None = None
    publication_date: date | None = None
    venue: str | None = None
    venue_kind: VenueKind | None = None
    abstract: str | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    openalex_id: str | None = None
    s2_id: str | None = None
    dblp_key: str | None = None
    pages: str | None = None
    volume: str | None = None  # journals: from the DBLP record (`index conf-dates`)
    number: str | None = None
    citation_count: int | None = None
    found_by: set[str] = set()
    source: Literal["index", "external", "titles", "web"] = "web"
    index_id: int | None = None

    @field_validator("doi")
    @classmethod
    def _normalize_doi(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = _DOI_PREFIX.sub("", v.strip()).lower()
        return v or None

    @field_serializer("found_by", when_used="json")
    def _sorted_found_by(self, v: set[str]) -> list[str]:
        return sorted(v)

    @property
    def key(self) -> str:
        if self.doi:
            return f"doi:{self.doi}"
        if self.arxiv_id:
            return f"arxiv:{self.arxiv_id}"
        if self.openalex_id:
            return f"openalex:{self.openalex_id}"
        if self.s2_id:
            return f"s2:{self.s2_id}"
        return f"title:{normalize_title(self.title)}"


class Claim(BaseModel):
    id: str
    text: str
    kind: ClaimKind
    # the kind is what the spot's reason asks (a category member, a body of work,
    # a finding), not the claim analysis's guess: the judge's question keeps it
    fixed_kind: bool = False


class ClaimAnalysis(BaseModel):
    kind: ClaimKind
    confidence: float = Field(ge=0.0, le=1.0)
    aspects: list[str]
    queries: list[str]
    hypothetical_abstract: str
    topic: str = ""
    synonyms: list[str] = Field(default_factory=list)


class QueryPlan(BaseModel):
    queries: list[str]
    hypothetical_abstract: str


class Judgment(BaseModel):
    paper_key: str
    verdict: Verdict
    reason: str
    evidence: str
    depth: Literal["abstract", "title", "fulltext"] = "abstract"


class ScoreBreakdown(BaseModel):
    recency: float
    venue_kind: float
    ccf_tier: float
    citations: float
    local_citations: float
    in_field: float = 0.0
    co_citation: float = 0.0
    preference: float = 0.0  # the reader's preference bonus; left out when 0
    total: float

    @model_serializer(mode="wrap")
    def _drop_zero_preference(self, handler):
        out = handler(self)
        if isinstance(out, dict) and not out.get("preference"):
            out.pop("preference", None)
        return out


class Recommendation(BaseModel):
    paper: Paper
    cite_key: str
    bibtex: str
    verdict: Verdict
    reason: str
    evidence: str
    depth: Literal["abstract", "title", "fulltext"]
    score: ScoreBreakdown


class StageTrace(BaseModel):
    name: str
    seconds: float
    count_in: int
    count_out: int


class ToolCallTrace(BaseModel):
    tool: str
    args: dict = {}
    returned: int = 0
    new: int = 0
    seconds: float = 0.0
    note: str = ""


class StepTrace(BaseModel):
    """One Crawler decision: the (validated) action, any error or refusal, and the tool call."""

    action: dict | None = (
        None  # Action.model_dump(); None when no valid action was produced
    )
    raw_error: str | None = (
        None  # invalid output (repaired or fatal), or a refused stop
    )
    tool: ToolCallTrace | None = None
    round: int = 1  # 1 = first Crawler round, 2 = the self-check round


class SelfCheck(BaseModel):
    """Self-check of the judged top candidates (workflow B).

    `missing_aspects`: claim aspects no good candidate covers; `issues`: near-duplicates
    or one author group dominating the top 5; `queries`: at most 3 new search queries.
    """

    missing_aspects: list[str] = []
    issues: list[str] = []
    queries: list[str] = []

    @field_validator("missing_aspects", "issues", "queries", mode="before")
    @classmethod
    def _clean(cls, v: object) -> object:
        if v is None:
            return []
        if not isinstance(v, list):
            return v
        seen: set[str] = set()
        out: list[object] = []
        for item in v:
            if not isinstance(item, str):
                out.append(item)  # left to the type check
                continue
            text = " ".join(item.split())
            if text and text.lower() not in seen:
                seen.add(text.lower())
                out.append(text)
        return out

    @field_validator("queries")
    @classmethod
    def _at_most_three(cls, v: list[str]) -> list[str]:
        return v[:3]


class BoardEntry(BaseModel):
    """One candidate of the board as the final rerank saw it (index/agent modes)."""

    node: str
    title: str
    source: str = ""
    hybrid: float = 0.0
    rerank: float | None = None
    co_citation: int = 0
    found_by: list[str] = []


class JudgedEntry(BaseModel):
    """One judged candidate, whatever its verdict (recommendations keep only the kept)."""

    node: str
    title: str
    verdict: Verdict
    reason: str
    evidence: str
    depth: Literal["abstract", "title", "fulltext"] = "abstract"


class BudgetUsed(BaseModel):
    """Per-claim crawl budget used against its caps (agent mode; R9: crawl loop only)."""

    steps_round1: int = 0
    steps_round2: int = 0
    max_steps: int = 0  # cap of round 1; round 2 has its own cap, `max_steps_round2`
    max_steps_round2: int = 0
    candidates: int = 0  # board size at the end
    max_candidates: int = 0
    crawl_seconds: float = 0.0
    max_seconds: float = 0.0
    crawl_tokens: int = 0
    max_tokens: int = 0
    claim_seconds: float = 0.0  # whole claim, wall time (analysis to gate)


class SuggestStats(BaseModel):
    """Outcome of one `suggest_papers` call (see `pipeline/suggest.py`)."""

    proposed: int = 0
    matched: int = 0
    dropped: int = 0  # no index match, or filtered out (exclusions, cutoff, ...)
    unverified: int = 0  # only an uncorroborated short-title match


class SuggestFunnel(BaseModel):
    """What became of the LLM-suggested candidates of one claim."""

    matched: int = 0  # suggested candidates on the board after search
    judged: int = 0
    accepted: int = 0  # verdict != "no"
    recommended: int = 0
    recommended_nodes: list[str] = []


class ClaimTrace(BaseModel):
    stages: list[StageTrace] = []
    llm_tokens: int = 0
    no_abstract: int = 0
    dropped_by_gate: list[str] = []
    unverified: list[str] = []
    degraded_sources: list[str] = []
    skipped_batches: int = 0  # judge batches skipped after transient LLM errors
    kind_confidence: float | None = None  # the model's confidence in the claim type
    notes: list[str] = []  # run conditions, e.g. "in_field disabled: evaluation cutoff"
    # agent mode (workflow B)
    steps: list[StepTrace] = []  # Crawler decisions of both rounds (`StepTrace.round`)
    tool_calls: list[ToolCallTrace] = []  # every tool call, incl. self-check seeds
    stop_reason: str = ""  # e.g. "model; round 2: steps" or "...; round 2 skipped: ..."
    selfcheck: SelfCheck | None = None
    budget: BudgetUsed | None = None
    board: list[BoardEntry] = []  # the top 20 candidates after the final rerank
    judged: list[JudgedEntry] = []  # every candidate the final judge saw
    # the citation-closure `co_cited` call (topic claims; also in `tool_calls`)
    closure: ToolCallTrace | None = None
    # topic claims: the topic and synonyms the judge and reranker used (else empty)
    topic: str = ""
    synonyms: list[str] = []
    suggest: SuggestStats | None = None  # verified LLM suggestions, when they ran
    suggest_funnel: SuggestFunnel | None = None  # None: nothing came from suggest


class ClaimResult(BaseModel):
    claim: Claim
    recommendations: list[Recommendation]
    cite_command: str
    trace: ClaimTrace
    kind: ClaimKind | None = None  # type the index/agent pipelines used
