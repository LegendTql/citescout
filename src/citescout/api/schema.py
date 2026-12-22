"""Result format v1: the one JSON shape of the CLI, MCP server, HTTP API and editors."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from citescout.config import PreferenceCriterion, PreferencePreset

SCHEMA_VERSION = "1"

SlotKind = Literal["entity", "technique", "claim", "topic", "term", "fact"]
Tier = Literal["ccf", "workshop", "preprint", "external"]


class ResultModel(BaseModel):
    """Base of every OUTPUT model (results, issues, feedback records...): defaulted
    fields are still always present in the JSON, so the schema marks them required."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class RequestModel(BaseModel):
    """Base of every INPUT model (requests, uploads): defaulted fields stay optional
    in the schema because clients may omit them."""


def new_request_id() -> str:
    return uuid.uuid4().hex


class Evidence(ResultModel):
    quote: str
    where: Literal["title", "abstract", "fulltext"]
    url: str | None = None


class PaperRef(ResultModel):
    key: str
    title: str
    authors: list[str] = []
    year: int | None = None
    venue: str | None = None
    ccf_tier: str | None = None
    tier: Tier
    doi: str | None = None
    arxiv_id: str | None = None
    url: str | None = None
    node: str | None = None  # the local index paper ("p:123"), when it is one


class Candidate(PaperRef):
    cite_key: str
    verdict: Literal["strong", "weak"]
    evidence: Evidence
    score: float
    bibtex: str
    existing_bib_key: str | None = None
    # slots mode only: did the name in the sentence match the paper, and does its
    # abstract state the property the sentence asserts
    identity: Literal["verified", "unverified"] | None = None
    property_confirmed: bool | None = None
    # one of the draft authors' own earlier papers (the paper memory)
    own_work: bool = False


class PageSuggestion(ResultModel):
    """A web page (not a paper) that is usually cited for a thing."""

    title: str
    url: str
    raw_reference: str
    times_cited: int
    bibtex: str
    cite_key: str | None = None  # the key of `bibtex`


class Slot(ResultModel):
    id: str
    anchor_text: str
    span: tuple[int, int]
    kind: SlotKind
    need_min: int
    need_max: int
    status: Literal[
        "found",
        "check_needed",
        "none_found",
        "needs_full_text",
        "needs_non_paper_source",
        "reuse_existing",
        "author_must_supply",
        "none_needed",
    ]
    candidates: list[Candidate] = []
    # slots mode only (None / empty in the other modes)
    designated: bool | None = None
    attaches_to: str | None = None
    role: str | None = None
    thing: str | None = None
    property: str | None = None
    form: str | None = None
    notes: list[str] = []
    page_suggestions: list[PageSuggestion] = []
    # an early result (JobStatus.partial): the search agent is still working on this
    # slot; the job's final result replaces it
    refining: bool = False
    # one-click citing (scan with `auto_cite`): the keys the engine chose to cite
    # here without review, and the group ("certain", "tool page", "likely")
    auto_keys: list[str] = []
    auto_reason: str = ""


class Cost(ResultModel):
    tokens: int
    seconds: float


class FindResult(ResultModel):
    schema_version: str = SCHEMA_VERSION
    request_id: str = Field(default_factory=new_request_id)
    sentence: str
    slots: list[Slot]
    cite_command: str
    cost: Cost
    degraded: list[str] = []


class FindRequest(RequestModel):
    sentence: str = Field(min_length=1, max_length=5000)
    project_id: str | None = None
    k: int = Field(default=5, ge=1, le=20)
    mode: Literal["pipeline", "agent", "slots"] | None = None  # None: the default
    # the project `.tex` file the sentence comes from: Find then uses the bibliography
    # of the paper that file belongs to (needs `project_id`)
    file: str | None = None
    # a stable id of the paper (Overleaf project id, VS Code folder, ...): Finds and
    # scans with the same id share one paper session; None: keyed by title + authors
    paper: str | None = Field(default=None, max_length=500)
    # the reader's ranking preference for this request (None: the server's
    # `[preferences]`): on or off, a preset, and the order of a custom preset
    preferences: bool | None = None
    preference_preset: PreferencePreset | None = None
    preference_order: list[PreferenceCriterion] | None = Field(
        default=None, max_length=5
    )


ScanIssueKind = Literal[
    "missing_citation",
    "cite_not_found",
    "cite_metadata_mismatch",
    "cite_unsupported",
    "cite_unverified",
    "cite_not_a_paper",
]


class ScanIssue(ResultModel):
    file: str
    line: int
    section: str
    sentence: str
    kind: ScanIssueKind
    cite_key: str | None = None
    details: list[str] = []
    slots: list[Slot] = []


class ScanResult(ResultModel):
    schema_version: str = SCHEMA_VERSION
    request_id: str = Field(default_factory=new_request_id)
    issues: list[ScanIssue]
    summary: dict[str, int]
    notes: list[str] = []
    cost: Cost


class ScanRequest(RequestModel):
    project_id: str
    max_claims: int = Field(default=20, ge=0, le=200)
    max_audit: int = Field(default=50, ge=0, le=1000)
    mode: Literal["pipeline", "agent", "slots"] | None = None  # None: the default
    # one .tex file of the project (path, or a unique file name): only its sentences
    # are scanned; None: the whole project
    only: str | None = None
    # a stable id of the paper (as for FindRequest): its session continues
    paper: str | None = Field(default=None, max_length=500)
    # one-click citing: mark on every slot the keys the engine would write without
    # review (`Slot.auto_keys`)
    auto_cite: bool = False
    # Finished work of earlier scans of this paper is reused (unchanged sentences are
    # not analysed or searched again). True: search everything again
    fresh: bool = False
    # stop the scan when it has used more than this many dollars (what is finished is
    # kept: the same request continues it). None: half again the scan's estimate
    max_usd: float | None = Field(default=None, ge=0)
    preferences: bool | None = None  # these three as for FindRequest
    preference_preset: PreferencePreset | None = None
    preference_order: list[PreferenceCriterion] | None = Field(
        default=None, max_length=5
    )


class VerifyRequest(RequestModel):
    bibtex: str | None = None
    title: str | None = None
    authors: list[str] = []
    year: int | None = None
    venue: str | None = None
    doi: str | None = None


class VerifyResult(ResultModel):
    schema_version: str = SCHEMA_VERSION
    request_id: str = Field(default_factory=new_request_id)
    status: Literal["exists", "mismatch", "not_found", "unverified"]
    notes: list[str] = []
    matched: PaperRef | None = None
    bibtex: str | None = None


class SearchRequest(RequestModel):
    query: str = Field(min_length=1, max_length=500)
    k: int = Field(default=10, ge=1, le=50)


class SearchResult(ResultModel):
    schema_version: str = SCHEMA_VERSION
    request_id: str = Field(default_factory=new_request_id)
    query: str
    hits: list[PaperRef]
    note: str | None = None


class ProjectFiles(RequestModel):
    files: dict[str, str]
    main: str | None = None


class ProjectInfo(ResultModel):
    project_id: str
    main: str | None
    tex_files: list[str]
    bib_files: list[str]


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Feedback(RequestModel):
    request_id: str = Field(max_length=200)
    slot_id: str = Field(max_length=200)
    candidate_key: str = Field(max_length=200)
    action: Literal["accept", "reject", "insert"]
    reason: str | None = Field(default=None, max_length=2000)
    client: Literal["vscode", "overleaf", "mcp", "cli"]
    ts: str = Field(default_factory=_now_iso, max_length=64)


class Progress(ResultModel):
    stage: str
    done: int
    total: int


class ErrorInfo(ResultModel):
    code: str
    message: str


class ErrorResponse(ResultModel):
    """The body of every HTTP error response."""

    error: ErrorInfo


class JobRef(ResultModel):
    job_id: str


class JobStatus(ResultModel):
    job_id: str
    kind: Literal["find", "scan"]
    status: Literal["queued", "running", "done", "failed", "cancelled"]
    progress: Progress | None = None
    # while running: an early result to show now (find: every slot's first result,
    # `refining` on the slots the search agent is still working on); None otherwise
    partial: FindResult | ScanResult | None = None
    result: FindResult | ScanResult | None = None
    error: ErrorInfo | None = None


class CancelResult(ResultModel):
    cancelled: bool


class Health(ResultModel):
    ok: bool
    version: str
    schema_version: str = SCHEMA_VERSION
    index_ready: bool
    per_claim_usd: float
    per_audit_usd: float
    # HMAC-SHA256(token, "citescout-health-v1:<port>:<nonce>") in hex when the
    # request carried `?nonce=`: proves this server knows the client's token.
    proof: str | None = None


# Every model of the format (results derive from ResultModel, requests from RequestModel). Later tasks append theirs here (one line each).
MODELS: list[type[BaseModel]] = [
    Evidence,
    PaperRef,
    Candidate,
    PageSuggestion,
    Slot,
    Cost,
    FindResult,
    FindRequest,
    ScanIssue,
    ScanResult,
    ScanRequest,
    VerifyRequest,
    VerifyResult,
    SearchRequest,
    SearchResult,
    ProjectFiles,
    ProjectInfo,
    Feedback,
    Progress,
    ErrorInfo,
    ErrorResponse,
    JobRef,
    JobStatus,
    CancelResult,
    Health,
]


def json_schema() -> dict:
    """One JSON Schema document whose `$defs` holds every model in `MODELS`."""
    defs: dict[str, dict] = {}
    for model in MODELS:
        schema = TypeAdapter(model).json_schema(
            ref_template="#/$defs/{model}", mode="serialization"
        )
        defs.update(schema.pop("$defs", {}))
        defs[model.__name__] = schema
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "CiteScout result format",
        "x-schema-version": SCHEMA_VERSION,
        "$defs": dict(sorted(defs.items())),
    }
