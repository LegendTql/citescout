"""Confirm a claim or fact in a paper's full text when its abstract could not.

One judge call per paper (JSON `{"supports": bool, "quote": str}`) over the passages of
the full text that best match the sentence. A paper is confirmed only when the judge
says it supports the sentence and its quote is a verbatim span of the extracted text
(`quote_in`); for a `fact` slot the quote must also carry the sentence's number. Any
failure leaves the candidate as it was; only fatal LLM errors propagate.
"""

from __future__ import annotations

import asyncio
import logging

from pydantic import BaseModel

from citescout.config import Settings
from citescout.fulltext import passages, quote_in
from citescout.llm import is_fatal_llm_error
from citescout.pipeline.open_slots import _numbers, fact_number_confirmed
from citescout.pipeline.run import Deps
from citescout.slot_models import CiteSlot, SlotCandidate

log = logging.getLogger(__name__)

QUOTE_MAX = 300  # asked of the model
QUOTE_SLACK = 400  # a longer quote is not accepted

_SYSTEM = """You check whether passages from the full text of a paper support a sentence \
from another paper.
You get the sentence, what a citation there must support, and passages of the paper's \
text (numbered; the text may contain extraction noise).
Answer {{"supports": true, "quote": "..."}} only when a passage directly states what the \
sentence says (for a number or fact: that same number or fact). Otherwise \
{{"supports": false, "quote": ""}}.
"quote" must be an exact, verbatim span copied from one passage that shows the support, \
at most {limit} characters. Never paraphrase, never join separate passages. Judge only \
from the passages."""


class FullTextVerdict(BaseModel):
    supports: bool = False
    quote: str = ""


def _user(slot: CiteSlot, sentence: str, found: list[str]) -> str:
    listing = "\n\n".join(f"[{i}] {p}" for i, p in enumerate(found, 1))
    prop = slot.property.strip() or "(not stated; use the sentence)"
    return f"Sentence: {sentence}\nMust support: {prop}\n\nPassages:\n\n{listing}"


async def _check_one(
    slot: CiteSlot,
    sentence: str,
    cand: SlotCandidate,
    deps: Deps,
    settings: Settings,
) -> SlotCandidate:
    fact = slot.attaches_to == "fact"
    try:
        text = await deps.fulltext.text(cand.rec.paper)  # type: ignore[union-attr]
        if not text:
            return cand
        nums = sorted({n for n, _ in _numbers(sentence)}) if fact else []
        found = passages(
            text,
            f"{sentence} {slot.property}",
            settings.fulltext.passages,
            numbers=nums,
        )
        if not found:
            return cand
        verdict = await deps.judge_llm.complete_json(
            _SYSTEM.format(limit=QUOTE_MAX),
            _user(slot, sentence, found),
            FullTextVerdict,
        )
    except Exception as e:
        if is_fatal_llm_error(e):
            raise
        log.info("full-text check of %s failed: %r", cand.rec.paper.key, e)
        return cand
    quote = " ".join(verdict.quote.split())
    if (
        not verdict.supports
        or len(quote) > QUOTE_SLACK
        or not quote_in(text, quote)
        or (fact and not fact_number_confirmed(sentence, quote))
    ):
        return cand
    rec = cand.rec.model_copy(
        update={
            "verdict": "supports",
            "evidence": quote,
            "depth": "fulltext",
            "reason": "a passage of the full text supports the sentence",
        }
    )
    return cand.model_copy(update={"rec": rec, "property_confirmed": True})


async def confirm_in_fulltext(
    slot: CiteSlot,
    sentence: str,
    cands: list[SlotCandidate],
    deps: Deps,
    settings: Settings,
) -> list[SlotCandidate]:
    """`cands` with the ones the full text confirms marked (same order). The first
    `settings.fulltext.max_papers` unconfirmed candidates are read, concurrently."""
    if not settings.fulltext.enabled or deps.fulltext is None:
        return cands
    todo = [i for i, c in enumerate(cands) if not c.property_confirmed][
        : settings.fulltext.max_papers
    ]
    if not todo:
        return cands
    results = await asyncio.gather(
        *(_check_one(slot, sentence, cands[i], deps, settings) for i in todo),
        return_exceptions=True,
    )
    for r in results:
        if isinstance(r, BaseException):
            raise r  # only fatal LLM errors get here (and cancellation)
    out = list(cands)
    for i, r in zip(todo, results, strict=True):
        out[i] = r  # type: ignore[assignment]
    return out
