"""Output renderers: JSON, BibTeX and Markdown."""

from __future__ import annotations

import json

from citescout.ccf import ccf_lookup
from citescout.models import ClaimResult, Recommendation
from citescout.slot_models import SlotResult


def to_json(results: list[ClaimResult]) -> str:
    return json.dumps(
        [r.model_dump(mode="json") for r in results], indent=2, ensure_ascii=False
    )


def to_bib(results: list[ClaimResult]) -> str:
    """Unique BibTeX entries by cite key, in first-appearance order."""
    seen: set[str] = set()
    entries: list[str] = []
    for res in results:
        for rec in res.recommendations:
            if rec.cite_key not in seen:
                seen.add(rec.cite_key)
                entries.append(rec.bibtex.strip())
    return "\n\n".join(entries) + ("\n" if entries else "")


def _venue_line(rec: Recommendation) -> str:
    paper = rec.paper
    parts = [" ".join(str(x) for x in (paper.venue, paper.year) if x)]
    info = ccf_lookup(paper)
    if info is not None:
        parts.append(f"CCF-{info.tier}")
    return ", ".join(p for p in parts if p)


def _footer(res: ClaimResult) -> str:
    t = res.trace
    stages = (
        ", ".join(f"{s.name} {s.count_in}->{s.count_out}" for s in t.stages) or "none"
    )
    degraded = ", ".join(t.degraded_sources) or "none"
    return (
        f"_stages: {stages}; tokens: {t.llm_tokens}; no abstract: {t.no_abstract}; "
        f"dropped by gate: {len(t.dropped_by_gate)}; unverified: {len(t.unverified)}; "
        f"skipped batches: {t.skipped_batches}; degraded sources: {degraded}_"
    )


def claim_to_markdown(res: ClaimResult) -> str:
    kind = res.kind or res.claim.kind
    lines = [f"## {res.claim.text}", f"Kind: {kind}", ""]
    if res.recommendations:
        lines += [f"`{res.cite_command}`", ""]
        for i, rec in enumerate(res.recommendations, 1):
            venue = _venue_line(rec)
            head = f"{i}. **{rec.paper.title}**" + (f" ({venue})" if venue else "")
            lines.append(f"{head} — {rec.reason}")
            if rec.evidence:
                lines.append(f'   > "{rec.evidence}"')
            lines.append(
                f"   verdict: {rec.verdict}; verified: {rec.depth}; "
                f"source: {rec.paper.source}"
            )
    else:
        lines.append("No verified references found.")
    lines += ["", _footer(res), ""]
    return "\n".join(lines)


def to_markdown(results: list[ClaimResult]) -> str:
    return "\n".join(claim_to_markdown(r) for r in results)


def _existing_key(res: SlotResult) -> str:
    for c in res.candidates:
        return c.existing_bib_key or c.rec.cite_key
    return res.existing_key or ""


CHECK_NEEDED = "Found candidates but could not confirm them"


def check_needed_text(notes: list[str]) -> str:
    """The `check_needed` status sentence (same wording in the extensions)."""
    why = "; ".join(n for n in notes if not n.startswith("existing key: "))
    return f"{CHECK_NEEDED} — check: {why}" if why else CHECK_NEEDED


def slot_to_markdown(res: SlotResult) -> str:
    """One block per slot: its anchor, a status sentence, then the candidates."""
    slot = res.slot
    lines = [f"## {slot.anchor_text}", f"Status: {res.status}", ""]
    if res.status == "reuse_existing":
        lines.append(f"Already in your bibliography: \\cite{{{_existing_key(res)}}}")
    elif res.status == "author_must_supply":
        lines.append(f"Only you can supply this: {slot.property or slot.thing}")
    elif res.status == "none_needed":
        lines.append("No citation needed")
    elif res.status == "needs_non_paper_source":
        for pg in res.pages or []:
            lines.append(f"Usually cited as a page: {pg.title} {pg.url}")
        if not res.pages:
            lines.append("Usually cited as a page")
    elif res.status == "needs_full_text":
        lines.append(f"Could not confirm from abstracts: {slot.property or slot.thing}")
    elif res.status == "none_found":
        lines.append("No verified references found.")
    elif res.status == "check_needed":
        lines.append(check_needed_text(res.notes))
    for i, c in enumerate(res.candidates, 1):
        rec = c.rec
        venue = _venue_line(rec)
        head = f"{i}. **{rec.paper.title}**" + (f" ({venue})" if venue else "")
        extra = []
        if c.identity:
            extra.append(f"identity: {c.identity}")
        if c.property_confirmed is not None:
            extra.append(f"property confirmed: {c.property_confirmed}")
        lines.append(f"{head} — {rec.reason}" if rec.reason else head)
        if rec.evidence:
            lines.append(f'   > "{rec.evidence}"')
        lines.append(
            "   "
            + "; ".join([f"verdict: {rec.verdict}", f"verified: {rec.depth}", *extra])
        )
    if res.status == "found" and res.candidates:
        lines.insert(3, f"`\\cite{{{res.candidates[0].rec.cite_key}}}`")
    if res.status != "check_needed":  # its notes are in the status line
        lines += [
            f"_note: {n}_" for n in res.notes if not n.startswith("existing key: ")
        ]
    lines.append("")
    return "\n".join(lines)


def slots_to_bib(sentences) -> str:
    """Unique BibTeX entries of the candidates of `found` slots, in order. Entries of
    `reuse_existing` slots are the author's own and are never written."""
    seen: set[str] = set()
    entries: list[str] = []
    for sent in sentences:
        for res in sent.slots:
            if res.status != "found":
                continue
            for c in res.candidates:
                if c.rec.cite_key not in seen:
                    seen.add(c.rec.cite_key)
                    entries.append(c.rec.bibtex.strip())
    return "\n\n".join(entries) + ("\n" if entries else "")
