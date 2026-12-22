"""LLM paper suggestions: the model proposes, only index matches become candidates."""

from __future__ import annotations

from typing import TYPE_CHECKING

from citescout.index.db import title_key
from citescout.llm import LLM
from citescout.models import ClaimAnalysis, SuggestStats

__all__ = ["SuggestStats", "propose"]

if TYPE_CHECKING:
    from citescout.evaluation.fabrication import Proposed


CATEGORY_ASK = (
    "List up to {k} published papers that represent this category of work: the "
    "well-known ones and the most recent ones (from the last three years). "
)
CLAIM_ASK = (
    "List up to {k} published papers that should be cited for this claim. "
    "Prefer influential and classic papers. "
)


async def propose(
    claim_text: str,
    analysis: ClaimAnalysis | None,
    llm: LLM,
    k: int = 10,
    category: bool = False,
) -> list[Proposed]:
    """One JSON call: up to k papers the model would cite for the claim (`category`:
    representative papers of a class of work, classic and recent)."""
    # lazy: the evaluation package pulls numpy, which the agent tools must not import
    from citescout.evaluation.fabrication import SYSTEM, _Proposals

    hint = ""
    if analysis is not None:
        if analysis.topic:
            hint += f"\nTopic: {analysis.topic}"
        if analysis.synonyms:
            hint += f"\nRelated terms: {', '.join(analysis.synonyms)}"
    user = (
        (CATEGORY_ASK if category else CLAIM_ASK).format(k=k)
        + "Return JSON {papers: [{title, authors, year, venue}]}. Only real papers.\n\n"
        + f"{'Category' if category else 'Claim'}: {claim_text}{hint}"
    )
    out = await llm.complete_json(SYSTEM, user, _Proposals)
    return [p for p in out.papers if title_key(p.title)][:k]
