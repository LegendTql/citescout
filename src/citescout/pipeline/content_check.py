"""Content check: does the paper found for a named spot fit what the sentence says?

Identity is verified in code (the name is in the title or abstract), which cannot tell
two systems of the same name apart. One small model call per candidate compares the
sentence with the paper's title and abstract and answers only "no" on a clear mismatch
of subject; anything unclear (no abstract, a bad reply, a transient error) is "unsure"
and leaves the result as it was. A fatal API error (`is_fatal_llm_error`) propagates.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from typing import Literal

from pydantic import BaseModel

from citescout.llm import LLM, is_fatal_llm_error
from citescout.models import Paper
from citescout.slot_models import CiteSlot, SlotCandidate

log = logging.getLogger(__name__)

Fit = Literal["yes", "no", "unsure"]
MISMATCH_NOTE = "check: the paper found does not match what the sentence says about it"
MOVED_NOTE = "a paper with this name did not match the sentence and was moved down"
MAX_CHECKS = 2  # per slot
ABSTRACT_CHARS = 1_200

FIT_SYSTEM = """\
You check a citation suggestion. A sentence from a paper names something at one spot \
(a system, tool, term or authors) and says something about it. A paper was found for \
that name. Decide whether this paper can be the work the sentence refers to at that \
spot.

Answer "yes" when the title and abstract fit what the sentence says about the thing \
(same system, same field, same kind of work).
Answer "no" ONLY on a clear mismatch of subject: a different system or tool that \
merely has the same name, or work in a different field from what the sentence is about.
Answer "unsure" when the abstract is missing or does not settle it. Do not answer "no" \
just because the abstract does not mention a detail of the sentence.

Reply with JSON only: {"fit": "yes" | "no" | "unsure", "why": "<one short sentence>"}"""


class _Fit(BaseModel):
    fit: str
    why: str = ""


def _user(slot: CiteSlot, sentence: str, paper: Paper) -> str:
    abstract = (paper.abstract or "").strip()[:ABSTRACT_CHARS] or "(no abstract)"
    return (
        f"Sentence: {sentence}\n"
        f"Spot: {slot.anchor_text}\n"
        f"Name / thing: {slot.thing or slot.anchor_text}\n"
        f"What the sentence says about it: {slot.property}\n\n"
        f"Paper title: {paper.title}\n"
        f"Venue: {paper.venue or '(unknown)'}\n"
        f"Year: {paper.year if paper.year is not None else '(unknown)'}\n"
        f"Abstract: {abstract}"
    )


async def content_fit(slot: CiteSlot, sentence: str, paper: Paper, llm: LLM) -> Fit:
    """ "yes" / "no" / "unsure"; any non-fatal error or unreadable reply is "unsure"."""
    user = _user(slot, sentence, paper)  # outside the try: a bug here must raise
    try:
        resp = await llm.complete_json(FIT_SYSTEM, user, _Fit)
    except Exception as e:
        if is_fatal_llm_error(e):
            raise
        log.warning("content check failed: %s: %s", type(e).__name__, e)
        return "unsure"
    fit = str(resp.fit).strip().lower()
    return fit if fit in ("yes", "no") else "unsure"  # type: ignore[return-value]


def enabled(slot: CiteSlot, content_check: bool) -> bool:
    return content_check and bool(slot.property.strip())


async def check_top(
    slot: CiteSlot,
    sentence: str,
    cands: list[SlotCandidate],
    llm: LLM,
    *,
    is_ok: Callable[[SlotCandidate], bool],
    skip: Sequence[bool] | None = None,
) -> tuple[list[SlotCandidate], bool, bool]:
    """Check the first acceptable candidate (at most MAX_CHECKS times). A "no" makes it
    `unverified` and the next acceptable one is checked. `skip[i]`: candidate i was
    given by the draft's own context and is not checked (the check stops there).

    Returns (candidates, confirmed, rejected): the rejected ones moved behind the
    others (otherwise in order); `confirmed`: the first acceptable candidate got
    "yes"; `rejected`: at least one got "no"."""
    skip = skip or [False] * len(cands)
    order = list(range(len(cands)))
    out = list(cands)
    gone: set[int] = set()
    confirmed = False
    for _ in range(MAX_CHECKS):
        i = next((k for k in order if k not in gone and is_ok(out[k])), None)
        if i is None or skip[i]:
            break
        fit = await content_fit(slot, sentence, out[i].rec.paper, llm)
        if fit == "yes":
            confirmed = True
            break
        if fit == "unsure":
            break
        gone.add(i)
        c = out[i]
        out[i] = c.model_copy(
            update={
                "identity": "unverified",
                "origin": False,  # refused for this sentence: never chosen later
                "property_confirmed": False if c.property_confirmed else None,
                "rec": c.rec.model_copy(
                    update={
                        "verdict": "partial",
                        "reason": f"a candidate for {slot.thing or slot.anchor_text!r}; "
                        "it does not match what the sentence says",
                    }
                ),
            }
        )
    keep = [k for k in order if k not in gone]
    return (
        [out[k] for k in keep] + [out[k] for k in order if k in gone],
        confirmed,
        bool(gone),
    )
