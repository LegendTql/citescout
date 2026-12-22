"""Open path: fill a class-of-work or claim/fact slot with the local pipeline.

The judge's question is the property the sentence states; the list size follows the
sentence form. No LLM call is added to what `find_for_claim_local` makes.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections import OrderedDict
from contextvars import ContextVar
from datetime import date

from citescout.config import Settings, effective_tiers
from citescout.llm import count_tokens
from citescout.models import Claim, ClaimKind
from citescout.pipeline.context import ProjectContext, bib_key_for
from citescout.pipeline.local import find_for_claim_local
from citescout.pipeline.run import Deps
from citescout.slot_models import CiteSlot, SlotCandidate, SlotResult

_KIND: dict[str, ClaimKind] = {
    "class": "topic",
    "claim": "method",
    "fact": "fact",
    "described_work": "method",
}
# the judge's question for each reason: a member of a category must describe that
# technique ("method"), a body of earlier work takes any work on it ("topic"), a
# claim needs a paper that states it ("method": not merely the same area)
_REASON_KIND: dict[str, ClaimKind] = {
    "category": "method",
    "prior_work": "topic",
    "claim": "method",
    "fact": "fact",
    "study": "method",
}


def claim_kind(slot: CiteSlot) -> tuple[ClaimKind, bool]:
    """The judging kind of an open spot, and whether its reason fixes it."""
    if slot.reason in _REASON_KIND:
        return _REASON_KIND[slot.reason], True
    return _KIND.get(slot.attaches_to, "method"), False


UNCONFIRMED_NOTE = "property not confirmed from the abstract"
# a "prior works" phrase keeps more judged candidates: up to 5 are written, and the
# other works confirmed for it are listed in the report
PRIOR_WORK_KEEP = 15
FULLTEXT_NOTE = "confirmed in the full text"
FACT_NUMBER_NOTE = "the number the sentence states is not in the quoted evidence"

# a number with an optional unit or percent sign right after it ("3x", "80%",
# "2.5 GB/s" -> ("2.5", "gb/s")); not part of a word or a cite key ("smith2019")
_UNIT = (
    r"%|percent\b|×|x\b|times\b|-?fold\b|[kmgtp]i?b(?:/s|ps)?\b|[kmg]?bps\b"
    r"|[mµμun]?s\b|sec(?:onds?)?\b|min(?:utes?)?\b|h(?:ours?)?\b|[kmg]?hz\b"
    r"|i?ops\b|qps\b|rps\b|cores?\b|nodes?\b|machines?\b|servers?\b|gpus?\b"
)
_NUMBER = re.compile(rf"(?<![\w.])(\d+(?:[.,]\d+)*)\s?({_UNIT})?", re.IGNORECASE)
_SAME_UNIT = {"percent": "%", "×": "x", "times": "x", "fold": "x", "-fold": "x"}


def _numbers(text: str) -> set[tuple[str, str]]:
    """(number, unit) pairs of `text`; unit "" when none follows."""
    out = set()
    for m in _NUMBER.finditer(text.replace("\\%", "%")):
        num = m.group(1).replace(",", "")
        unit = (m.group(2) or "").lower()
        out.add((num, _SAME_UNIT.get(unit, unit)))
    return out


def fact_number_confirmed(sentence: str, evidence: str) -> bool:
    """The evidence quote contains a numeric token that also occurs in the sentence
    (the same number; when both carry a unit or percent sign, the same unit)."""
    want = _numbers(sentence)
    have = _numbers(evidence)
    return any(n == m and (u == v or not u or not v) for n, u in want for m, v in have)


def open_query_text(slot: CiteSlot, sentence: str, how: str) -> str:
    """The text the open search runs on: the sentence, the property, or both. A list
    item (one of several open slots of the sentence) runs on its own anchor and
    property whatever `how` says."""
    prop = slot.property.strip()
    if slot.list_item and prop:
        return f"{slot.anchor_text}: {prop}"
    if how == "property":
        return slot.property or sentence
    if how == "both" and prop:
        return f"{sentence}\nNeeds support: {slot.property}"
    return sentence


def words_before_spot(slot: CiteSlot, sentence: str, n: int = 8) -> str:
    """The last `n` words of the sentence up to the end of the slot's anchor (where
    the citation goes). A missing, empty, out-of-range or whole-sentence span: the
    whole sentence without its trailing punctuation and whitespace."""
    start, end = slot.span if slot.span else (0, 0)
    if 0 <= start < end < len(sentence.rstrip()):
        return " ".join(sentence[:end].split()[-n:])
    whole = sentence.rstrip().rstrip(".!?;:, ").rstrip()
    return " ".join(whole.split()[-n:])


def _order(cands: list[SlotCandidate], keep: int) -> list[SlotCandidate]:
    # stable sort: confirmed first, then in-draft bibliography, then pipeline order
    return sorted(
        cands, key=lambda c: (not c.property_confirmed, c.existing_bib_key is None)
    )[:keep]


def _notes(slot: CiteSlot, cands: list[SlotCandidate]) -> list[str]:
    notes: list[str] = []
    if any(not c.property_confirmed for c in cands):
        notes.append(UNCONFIRMED_NOTE)
    if slot.attaches_to == "fact" and any(
        c.rec.verdict == "supports" and not c.property_confirmed for c in cands
    ):
        notes.append(FACT_NUMBER_NOTE)
    if 0 < len(cands) < slot.need_min:
        notes.append(f"fewer than {slot.need_min} found")
    return notes


# the section of the sentence being searched, set by `find_slots` (one request at a
# time per task); the document title comes from `ProjectContext.title`
query_section: ContextVar[str] = ContextVar("query_section", default="")
# the document title when there is no project context (evaluation items)
query_title: ContextVar[str] = ContextVar("query_title", default="")


def vector_context(ctx: ProjectContext | None, settings: Settings) -> str:
    """ "<title>. <section>:" (either part may be missing) for the vector query of an
    open slot; "" when `slots.query_context` is off or nothing is known."""
    if not settings.slots.query_context:
        return ""
    title = (
        ((ctx.title if ctx is not None else "") or query_title.get())
        .strip()
        .rstrip(".")
    )
    section = query_section.get().strip()
    parts = [f"{title}." if title else "", f"{section}:" if section else ""]
    return " ".join(p for p in parts if p)


_BIB_CACHE: OrderedDict[tuple, tuple[str, ...]] = OrderedDict()
_BIB_CACHE_SIZE = 32


async def bib_nodes(
    ctx: ProjectContext | None, deps: Deps, settings: Settings
) -> tuple[str, ...]:
    """Index nodes of the draft's bibliography (`slots.use_bib`), resolved once per
    distinct bibliography and index; () when off or there is none."""
    from citescout.pipeline.session_run import current_run

    run = current_run()
    inserted = tuple(run.inserted_nodes()) if run is not None else ()
    if not settings.slots.use_bib:
        return ()
    if ctx is None or not ctx.entries:
        return inserted  # papers the author inserted in this session count already
    index = getattr(deps, "index", None)
    if index is None:
        return inserted
    key = (
        id(index),
        json.dumps(ctx.entries, sort_keys=True, default=str),
        tuple(effective_tiers(settings)),
    )
    hit = _BIB_CACHE.get(key)
    if hit is not None:
        _BIB_CACHE.move_to_end(key)
        return hit + tuple(n for n in inserted if n not in hit)
    nodes = tuple(
        await asyncio.to_thread(
            index.resolve_entries, ctx.entries, effective_tiers(settings)
        )
    )
    _BIB_CACHE[key] = nodes
    while len(_BIB_CACHE) > _BIB_CACHE_SIZE:
        _BIB_CACHE.popitem(last=False)
    return nodes + tuple(n for n in inserted if n not in nodes)


async def find_open(
    slot: CiteSlot,
    sentence: str,
    deps: Deps,
    settings: Settings,
    ctx: ProjectContext | None = None,
    *,
    published_before: date | None = None,
    cite_keys=None,
    exclude=frozenset(),
    exclude_keys=frozenset(),
) -> SlotResult:
    keep = max(settings.slots.open_k, slot.need_max)
    if slot.reason == "prior_work":
        keep = max(keep, PRIOR_WORK_KEEP)  # what is not written is listed
    kind, fixed = claim_kind(slot)
    claim = Claim(
        id=slot.id,
        text=open_query_text(slot, sentence, settings.slots.open_query),
        kind=kind,
        fixed_kind=fixed,
    )
    res = await find_for_claim_local(
        claim,
        deps,
        settings.model_copy(update={"k": keep}),
        published_before,
        cite_keys=cite_keys,
        exclude=exclude,
        exclude_keys=exclude_keys,
        cited_like_extra=[words_before_spot(slot, sentence)],
        vector_context=vector_context(ctx, settings),
        bib_nodes=await bib_nodes(ctx, deps, settings),
    )
    fact = slot.attaches_to == "fact"
    cands = [
        SlotCandidate(
            rec=r,
            property_confirmed=r.verdict == "supports"
            and (not fact or fact_number_confirmed(sentence, r.evidence)),
            existing_bib_key=bib_key_for(r.paper, ctx),
        )
        for r in res.recommendations
    ]
    cands = _order(cands, keep)
    notes = _notes(slot, cands)
    extra = 0
    store = getattr(deps, "fulltext", None)
    if (
        store is not None
        and settings.fulltext.enabled
        and cands
        and slot.attaches_to != "class"
        and not any(c.property_confirmed for c in cands)
    ):
        from citescout.pipeline.fulltext_check import confirm_in_fulltext

        with count_tokens() as spent:
            checked = await confirm_in_fulltext(slot, sentence, cands, deps, settings)
        extra = spent.tokens
        if any(
            a.property_confirmed != b.property_confirmed
            for a, b in zip(cands, checked, strict=True)
        ):
            cands = _order(checked, keep)
            notes = [*_notes(slot, cands), FULLTEXT_NOTE]
    if not cands:
        status = "none_found"
    elif any(c.property_confirmed for c in cands) or slot.attaches_to == "class":
        status = "found"
    else:
        status = "needs_full_text"
    return SlotResult(
        slot=slot,
        status=status,
        candidates=cands,
        notes=notes,
        tokens=res.trace.llm_tokens + extra,
        degraded=list(res.trace.degraded_sources),
    )
