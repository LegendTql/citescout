"""The paper's own literature at its open spots.

The works a run writes for named things ("certain": the systems, tools and techniques
the paper names, `auto.paper_pool`) are the paper's own literature, as the works of a
half-written draft's .bib are. A claim, a category or a "prior works" phrase elsewhere
in the paper often takes from them ("prior works demonstrate that delta compression
...", where the paper discusses two such systems by name), but the spot's own search
may not find them. So after every spot is done, each open spot is offered the few
works of the pool that share a key word of what it asks, and the judge rates them with
the spot's own question; those rated as supporting join its candidates and come first
among its supporting papers. Nothing is written that the judge did not rate as
supporting, and the spot's own limits still apply.
"""

from __future__ import annotations

import asyncio

from citescout.models import Claim
from citescout.pipeline.auto import NAMED_KINDS, _topic_words, candidate_key, key_words
from citescout.pipeline.open_slots import (
    claim_kind,
    fact_number_confirmed,
    open_query_text,
)
from citescout.pipeline.relevance import judge
from citescout.slot_models import SlotCandidate, SlotResult

POOL_K = 4  # works of the pool offered to one spot, at most
OPEN_REASONS = ("claim", "fact", "category", "prior_work")
OPEN_STATUSES = ("found", "needs_full_text", "none_found")


def pool_works(results: list[SlotResult]) -> dict[str, SlotCandidate]:
    """The works the run writes as named things, by paper key (those with an
    abstract: the judge reads it)."""
    out: dict[str, SlotCandidate] = {}
    for r in results:
        if r.auto_reason != "certain":
            continue
        by_key = {candidate_key(c): c for c in r.candidates}
        for k in r.auto_keys:
            c = by_key.get(k)
            if c is not None and (c.rec.paper.abstract or "").strip():
                out.setdefault(c.rec.paper.key, c)
    return out


def _want(slot) -> set[str]:
    if slot.reason == "category":
        return key_words(slot.anchor_text) - _topic_words()
    return key_words(slot.property) - key_words(slot.thing) - _topic_words()


def offered(res: SlotResult, pool: dict[str, SlotCandidate]) -> list[SlotCandidate]:
    """The pool's works offered to an open spot: not among its candidates, sharing a
    key word of what it asks; the most shared words first, then the most cited."""
    slot = res.slot
    if (
        slot.reason not in OPEN_REASONS
        or slot.attaches_to in NAMED_KINDS
        or res.status not in OPEN_STATUSES
        or res.refining
    ):
        return []
    want = _want(slot)
    if not want:
        return []
    have = {c.rec.paper.key for c in res.candidates}
    scored = []
    for key, c in pool.items():
        if key in have:
            continue
        p = c.rec.paper
        n = len(want & (key_words(p.title) | key_words(p.abstract)))
        if n:
            scored.append((-n, -(p.citation_count or 0), key, c))
    scored.sort(key=lambda t: t[:3])
    return [t[3] for t in scored[:POOL_K]]


async def judge_pool(
    results: list[SlotResult], sentences: list[str], deps, settings, limited
) -> list[SlotResult]:
    """`results` with the pool's works the judge rated as supporting added to the
    open spots (`sentences[i]` is the sentence of `results[i]`)."""
    pool = pool_works(results)
    if not pool:
        return results

    async def one(res: SlotResult, sentence: str) -> SlotResult:
        picked = offered(res, pool)
        if not picked:
            return res
        slot = res.slot
        kind, fixed = claim_kind(slot)
        claim = Claim(
            id=slot.id,
            text=open_query_text(slot, sentence, settings.slots.open_query),
            kind=kind,
            fixed_kind=fixed,
        )
        papers = [c.rec.paper for c in picked]
        judgments, _ = await limited(
            lambda: judge(
                claim, papers, deps.judge_llm, settings.budget.judge_batch, kind
            )
        )
        by_paper = {j.paper_key: j for j in judgments}
        new = []
        for c in picked:
            j = by_paper.get(c.rec.paper.key)
            if j is None or j.verdict != "supports":
                continue
            rec = c.rec.model_copy(
                update={
                    "verdict": "supports",
                    "evidence": j.evidence,
                    "reason": j.reason,
                    "depth": j.depth,
                }
            )
            fact = slot.attaches_to == "fact"
            new.append(
                SlotCandidate(
                    rec=rec,
                    property_confirmed=not fact
                    or fact_number_confirmed(sentence, j.evidence),
                    existing_bib_key=c.existing_bib_key,
                )
            )
        if not new:
            return res
        status = "found" if any(c.property_confirmed for c in new) else res.status
        return res.model_copy(
            update={
                "candidates": [*res.candidates, *new],
                "status": status,
                "notes": [
                    *res.notes,
                    f"{len(new)} of the works the paper names elsewhere support it",
                ],
            }
        )

    return list(
        await asyncio.gather(
            *(one(r, s) for r, s in zip(results, sentences, strict=True))
        )
    )
