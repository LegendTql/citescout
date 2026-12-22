"""Claim detection and query planning (first pipeline stage)."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field, field_validator

from citescout.llm import LLM, TRANSIENT_LLM_ERRORS
from citescout.models import Claim, ClaimAnalysis, ClaimKind, QueryPlan
from citescout.text import clean_latex, normalize_ws

CLAIMS_SYSTEM = """\
You split academic text into citation-worthy claims: statements that a reader would \
expect a reference for.
Rules:
- Copy each claim verbatim from the input. Do not paraphrase, merge, or add words.
- Skip sentences that need no citation (definitions of your own method, transitions).
- kind="topic": a broad statement about a research area, e.g. \
"Extensive literature has explored cache eviction".
- kind="method": a statement about how a technique works or what it achieves, e.g. \
"LSM-trees reduce write amplification through compaction".
- kind="fact": a specific measurement, number, or dataset statistic, e.g. \
"NVMe SSD read latency is tens of microseconds".
Return {"claims": [{"text": "...", "kind": "topic" | "method" | "fact"}]}."""

ANALYZE_SYSTEM = """\
You analyze one claim from an academic paper to plan a literature search.
Produce:
- "kind": "topic" (broad research area, e.g. "Extensive literature has explored cache \
eviction"), "method" (how a technique works, e.g. "LSM-trees reduce write amplification \
through compaction") or "fact" (specific number/measurement, e.g. "NVMe SSD read latency \
is tens of microseconds").
- "confidence": 0 to 1, how sure you are of the kind.
- "aspects": 1 to 4 short noun phrases naming what a supporting paper must cover.
- "queries": at most {max_queries} keyword-style queries for scholarly search. Short, \
distinctive terms; no full sentences.
- "hypothetical_abstract": one paragraph abstract of an ideal supporting paper.
- "topic": for a topic claim, a short noun phrase naming the research topic, e.g. \
"cache eviction policies"; "" for other kinds.
- "synonyms": for a topic claim, at most 5 alternative names the literature uses for the \
same topic, e.g. "cache replacement", "page replacement", "buffer management", \
"cache admission"; [] for other kinds.
Return {"kind": ..., "confidence": ..., "aspects": [...], "queries": [...], \
"hypothetical_abstract": "...", "topic": "...", "synonyms": [...]}."""

MAX_SYNONYMS = 5

_LEGACY_KINDS = {"conceptual": "topic", "factual": "fact"}


def _map_legacy(v):
    """Cached LLM answers may carry the v1 kinds."""
    return _LEGACY_KINDS.get(v, v)


QUERY_SYSTEM = """\
You plan literature searches for one claim from an academic paper.
Produce:
- "queries": at most {max_queries} keyword-style queries for scholarly search engines \
(OpenAlex, Semantic Scholar, arXiv). Short, distinctive terms; no full sentences.
- "hypothetical_abstract": one paragraph abstract of an ideal paper that would support \
the claim.
Return {"queries": [...], "hypothetical_abstract": "..."}."""


class _ClaimItem(BaseModel):
    text: str
    kind: ClaimKind

    _legacy = field_validator("kind", mode="before")(_map_legacy)


class _AnalysisResponse(BaseModel):
    kind: ClaimKind
    confidence: float = Field(ge=0.0, le=1.0)
    aspects: list[str]
    queries: list[str]
    hypothetical_abstract: str = ""
    topic: str = ""
    synonyms: list[str] = Field(default_factory=list)

    _legacy = field_validator("kind", mode="before")(_map_legacy)


class _ClaimsResponse(BaseModel):
    claims: list[_ClaimItem]


def _find_span(claim: str, cleaned: str) -> str | None:
    """Return the original substring of `cleaned` matching `claim` (ws/case-insensitive)."""
    words = claim.split()
    if not words:
        return None
    m = re.search(r"\s+".join(map(re.escape, words)), cleaned, re.IGNORECASE)
    return m.group(0) if m else None


async def detect_claims(text: str, llm: LLM) -> list[Claim]:
    cleaned = clean_latex(text)
    if not cleaned:
        return []
    try:
        resp = await llm.complete_json(CLAIMS_SYSTEM, cleaned, _ClaimsResponse)
    except TRANSIENT_LLM_ERRORS:
        return [Claim(id="c1", text=cleaned, kind="topic")]
    spans = [(c, m) for c in resp.claims if (m := _find_span(c.text, cleaned))]
    if not spans:
        return [Claim(id="c1", text=cleaned, kind="topic")]
    return [
        Claim(id=f"c{i}", text=span, kind=c.kind)
        for i, (c, span) in enumerate(spans, start=1)
    ]


async def plan_queries(claim: Claim, llm: LLM, max_queries: int) -> QueryPlan:
    system = QUERY_SYSTEM.replace("{max_queries}", str(max_queries))
    try:
        plan = await llm.complete_json(system, claim.text, QueryPlan)
    except TRANSIENT_LLM_ERRORS:
        return QueryPlan(queries=[claim.text], hypothetical_abstract=claim.text)
    seen: set[str] = set()
    queries: list[str] = []
    for q in plan.queries:
        key = normalize_ws(q)
        if key and key not in seen:
            seen.add(key)
            queries.append(q.strip())
    return QueryPlan(
        queries=queries[:max_queries] or [claim.text],
        hypothetical_abstract=plan.hypothetical_abstract,
    )


def _dedup(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = normalize_ws(item).lower()
        if key and key not in seen:
            seen.add(key)
            out.append(item.strip())
    return out


async def analyze_claim(claim: Claim, llm: LLM, max_queries: int) -> ClaimAnalysis:
    system = ANALYZE_SYSTEM.replace("{max_queries}", str(max_queries))
    try:
        a = await llm.complete_json(system, claim.text, _AnalysisResponse)
    except TRANSIENT_LLM_ERRORS:
        return ClaimAnalysis(
            kind=claim.kind,
            confidence=0.0,
            aspects=[claim.text],
            queries=[claim.text],
            hypothetical_abstract="",
            topic=claim.text,
        )
    return ClaimAnalysis(
        kind=a.kind,
        confidence=a.confidence,
        aspects=_dedup(a.aspects)[:4] or [claim.text],
        queries=_dedup(a.queries)[:max_queries] or [claim.text],
        hypothetical_abstract=a.hypothetical_abstract,
        topic=normalize_ws(a.topic) or claim.text,
        synonyms=_dedup(a.synonyms)[:MAX_SYNONYMS],
    )
