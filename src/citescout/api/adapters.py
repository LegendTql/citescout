"""Engine models -> v1 result models. The engine itself is not touched."""

from __future__ import annotations

import re
from typing import get_args

from citescout.api.schema import (
    Candidate,
    Cost,
    Evidence,
    FindResult,
    PageSuggestion,
    PaperRef,
    ScanIssue,
    ScanIssueKind,
    ScanResult,
    Slot,
    SlotKind,
    Tier,
)
from citescout.ccf import ccf_lookup
from citescout.models import ClaimResult, Paper, Recommendation
from citescout.pipeline.auto import page_key
from citescout.pipeline.slot_run import SentenceSlots
from citescout.scan import AuditResult, ScanItem, ScanPlan, ScanReport, existing_key
from citescout.slot_models import SlotCandidate, SlotResult

_KIND: dict[str, SlotKind] = {"topic": "topic", "method": "technique", "fact": "fact"}


def _url(p: Paper) -> str | None:
    if p.doi:
        return f"https://doi.org/{p.doi}"
    if p.arxiv_id:
        return f"https://arxiv.org/abs/{p.arxiv_id}"
    if p.dblp_key:
        return f"https://dblp.org/rec/{p.dblp_key}"
    return None


def paper_ref(p: Paper) -> PaperRef:
    info = ccf_lookup(p)
    tier: Tier
    if p.venue_kind == "preprint":
        tier = "preprint"
    elif p.venue_kind == "workshop":
        tier = "workshop"
    elif info is None and p.source in ("web", "external"):
        tier = "external"
    else:
        tier = "ccf"
    return PaperRef(
        key=p.key,
        title=p.title,
        authors=list(p.authors),
        year=p.year,
        venue=p.venue,
        ccf_tier=info.tier if info else None,
        tier=tier,
        doi=p.doi,
        arxiv_id=p.arxiv_id,
        url=_url(p),
        node=f"p:{p.index_id}" if p.index_id is not None else None,
    )


def candidate(rec: Recommendation, entries: dict[str, dict] | None = None) -> Candidate:
    ref = paper_ref(rec.paper)
    return Candidate(
        **ref.model_dump(),
        cite_key=rec.cite_key,
        verdict="strong" if rec.verdict == "supports" else "weak",
        evidence=Evidence(quote=rec.evidence, where=rec.depth, url=ref.url),
        score=rec.score.total,
        bibtex=rec.bibtex,
        existing_bib_key=existing_key(rec.paper, entries) if entries else None,
    )


def _locate(text: str, anchor: str) -> tuple[int, int]:
    """Code-point span of `anchor` in `text`: exact, then whitespace/case-insensitive,
    else the whole text."""
    i = text.find(anchor)
    if i >= 0 and anchor:
        return (i, i + len(anchor))
    words = anchor.split()
    if words:
        m = re.search(r"\s+".join(map(re.escape, words)), text, re.IGNORECASE)
        if m:
            return (m.start(), m.end())
    return (0, len(text))


def find_result(
    text: str,
    results: list[ClaimResult],
    k: int,
    *,
    tokens: int,
    seconds: float,
    entries: dict[str, dict] | None = None,
    notes: list[str] | None = None,
) -> FindResult:
    slots: list[Slot] = []
    for i, res in enumerate(results, 1):
        span = _locate(text, res.claim.text)
        cands = [candidate(r, entries) for r in res.recommendations[:k]]
        slots.append(
            Slot(
                id=f"s{i}",
                anchor_text=text[span[0] : span[1]],
                span=span,
                kind=_KIND.get(res.kind or res.claim.kind, "claim"),
                need_min=1,
                need_max=k,
                status="found" if cands else "none_found",
                candidates=cands,
                notes=list(notes or []),
            )
        )
    return FindResult(
        sentence=text,
        slots=slots,
        cite_command=" ".join(r.cite_command for r in results if r.cite_command),
        cost=Cost(tokens=tokens, seconds=seconds),
        degraded=sorted({d for r in results for d in r.trace.degraded_sources}),
    )


_ATTACH_KIND: dict[str, SlotKind] = {
    "name": "entity",
    "term": "term",
    "authors": "entity",
    "described_work": "claim",
    "class": "topic",
    "claim": "claim",
    "fact": "fact",
}


def _slot_candidate(c: SlotCandidate) -> Candidate:
    out = candidate(c.rec)
    out.identity = c.identity
    out.property_confirmed = c.property_confirmed
    out.existing_bib_key = c.existing_bib_key
    out.own_work = c.own_work
    return out


def _cite_key_of(res: SlotResult, cands: list[Candidate]) -> str | None:
    """The key to cite for a slot: its first candidate, else (a reuse_existing slot
    without a resolvable candidate) the key named in its notes."""
    if cands:
        return cands[0].existing_bib_key or cands[0].cite_key
    return res.existing_key


def _slot_of(res: SlotResult, sid: str, offset: int = 0) -> tuple[Slot, str | None]:
    """The v1 `Slot` of one slot outcome (status, notes, candidates with identity,
    page suggestions as they are), and the key to cite for it."""
    cs = res.slot
    cands = [_slot_candidate(c) for c in res.candidates]
    notes = list(res.notes)
    key = _cite_key_of(res, cands)
    if res.status == "reuse_existing" and key and f"existing key: {key}" not in notes:
        notes.append(f"existing key: {key}")
    slot = Slot(
        id=sid,
        anchor_text=cs.anchor_text,
        span=(cs.span[0] + offset, cs.span[1] + offset),
        kind=_ATTACH_KIND[cs.attaches_to],
        need_min=cs.need_min,
        need_max=cs.need_max,
        status=res.status,
        candidates=cands,
        designated=cs.designated,
        attaches_to=cs.attaches_to,
        role=cs.role,
        thing=cs.thing,
        property=cs.property,
        form=cs.form,
        notes=notes,
        page_suggestions=[
            PageSuggestion(**p.model_dump(), cite_key=page_key(p)) for p in res.pages
        ],
        refining=res.refining,
        auto_keys=list(res.auto_keys),
        auto_reason=res.auto_reason,
    )
    return slot, key


def find_result_from_slots(
    text: str,
    sentences: list[SentenceSlots],
    *,
    tokens: int,
    seconds: float,
    notes: list[str] | None = None,
) -> FindResult:
    """One `Slot` per `SlotResult`, ids numbered across the whole text, spans moved
    from sentence to text offsets."""
    slots: list[Slot] = []
    cites: list[str] = []
    degraded: set[str] = set()
    for sent in sentences:
        for res in sent.slots:
            degraded.update(res.degraded)
            slot, key = _slot_of(res, f"s{len(slots) + 1}", sent.offset)
            slot.notes.extend(n for n in notes or [] if n not in slot.notes)
            slots.append(slot)
            if res.status in ("found", "reuse_existing") and key:
                cites.append(f"\\cite{{{key}}}")
    return FindResult(
        sentence=text,
        slots=slots,
        cite_command=" ".join(cites),
        cost=Cost(tokens=tokens, seconds=seconds),
        degraded=sorted(degraded),
    )


def _missing_slot(item: ScanItem) -> Slot:
    """One slot for a sentence that needs a citation, built from its suggestions."""
    cands = []
    for r in item.suggestions:
        c = candidate(r)
        c.existing_bib_key = item.bib_keys.get(r.cite_key)
        cands.append(c)
    span = (0, len(item.sentence))
    return Slot(
        id="s1",
        anchor_text=item.sentence,
        span=span,
        kind="claim",
        need_min=1,
        need_max=max(len(cands), 1),
        status="found" if cands else "none_found",
        candidates=cands,
    )


_CITE_KIND: dict[str, ScanIssueKind] = {
    "not_found": "cite_not_found",
    "unresolved_key": "cite_not_found",
    "metadata_mismatch": "cite_metadata_mismatch",
    "unverified": "cite_unverified",
    "not_a_paper": "cite_not_a_paper",
}


def _cite_issue(item: ScanItem, c: AuditResult) -> ScanIssue | None:
    """The issue a citation raises, or None when it is fine."""
    kind: ScanIssueKind | None = _CITE_KIND.get(c.status)
    if kind is None and c.support == "no":
        kind = "cite_unsupported"
    if kind is None:
        return None
    details: list[str] = []
    if c.status == "unresolved_key":
        details.append("key not in .bib")
    if c.title:
        details.append(f"title: {c.title}")
    details += [f"mismatch: {m}" for m in c.mismatches]
    details += list(c.notes)
    if kind == "cite_unsupported" and not any(
        n.startswith("the sentence names ") for n in c.notes
    ):
        details.append("the cited paper's abstract does not support this sentence")
    return ScanIssue(
        file=item.file,
        line=item.line,
        section=item.section,
        sentence=item.sentence,
        kind=kind,
        cite_key=c.key,
        details=details,
    )


def scan_result(report: ScanReport, plan: ScanPlan, *, seconds: float) -> ScanResult:
    issues: list[ScanIssue] = []
    summary: dict[str, int] = {k: 0 for k in get_args(ScanIssueKind)}
    summary["cite_ok"] = 0
    summary["skipped_claims"] = report.skipped_claims
    summary["skipped_audits"] = report.skipped_audits
    summary["unmapped_claims"] = report.unmapped_claims
    summary["detection_chunks_skipped"] = report.detection_chunks_skipped
    summary["author_supply_slots"] = report.author_supply_slots
    for it in report.items:
        if it.needs_citation:
            issues.append(
                ScanIssue(
                    file=it.file,
                    line=it.line,
                    section=it.section,
                    sentence=it.sentence,
                    kind="missing_citation",
                    slots=(
                        [
                            # unique across the scan (feedback names a slot by id)
                            _slot_of(r, f"s{len(issues) + 1}.{n}")[0]
                            for n, r in enumerate(it.slot_results, start=1)
                        ]
                        if it.slot_results
                        else [_missing_slot(it)]
                    ),
                )
            )
        for c in it.cites:
            issue = _cite_issue(it, c)
            if issue is None:
                summary["cite_ok"] += 1
            else:
                issues.append(issue)
    for i in issues:
        summary[i.kind] += 1
    return ScanResult(
        issues=issues,
        summary=summary,
        notes=list(plan.notes),
        cost=Cost(tokens=report.tokens, seconds=seconds),
    )
