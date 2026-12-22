"""Self-check: one LLM look at the judged top candidates before the result is final.

It flags claim aspects no good candidate covers, near-duplicates, and one author group
holding more than half of the top 5, and proposes at most 3 new queries. The agent
runs one more Crawler round when anything is missing (`citescout.agent.run`).
"""

from __future__ import annotations

import logging

from citescout.agent.tools import Candidate
from citescout.llm import LLM, TRANSIENT_LLM_ERRORS
from citescout.models import Claim, ClaimAnalysis, Judgment, SelfCheck

__all__ = ["PREVIEW", "SelfCheck", "self_check"]

log = logging.getLogger(__name__)

PREVIEW = 10  # judged candidates shown to the model

SYSTEM = """\
You check the current search result for one claim from an academic paper before it \
is final. You see the aspects a supporting paper must cover and the current top \
papers in rank order, each with the judge's verdict (supports / partial / no).
Report:
- "missing_aspects": aspects (copied from the list) that no paper with verdict \
supports or partial covers.
- "issues": short notes on problems: near-duplicate papers (the same work twice, e.g. \
a conference and a journal version), or one author group holding more than half of \
the top 5.
- "queries": at most 3 short keyword queries that would find papers for the missing \
aspects or replace the problem papers; [] if the result is fine.
Return {"missing_aspects": [...], "issues": [...], "queries": [...]}."""


def _line(i: int, cand: Candidate, j: Judgment) -> str:
    p = cand.paper
    first = p.authors[0] if p.authors else "unknown"
    return (
        f"{i}. {p.title} ({p.venue or 'unknown venue'}, {p.year or 'n.d.'}); "
        f"first author: {first}; verdict: {j.verdict}"
    )


def _prompt(
    claim: Claim, analysis: ClaimAnalysis, preview: list[tuple[Candidate, Judgment]]
) -> str:
    lines = [
        f"Claim: {claim.text}",
        "Aspects:",
        *(f"- {a}" for a in analysis.aspects),
        f"Top papers ({min(len(preview), PREVIEW)}):",
    ]
    lines += [_line(i, c, j) for i, (c, j) in enumerate(preview[:PREVIEW], 1)]
    if not preview:
        lines.append("none found yet")
    return "\n".join(lines)


async def self_check(
    claim: Claim,
    analysis: ClaimAnalysis,
    preview: list[tuple[Candidate, Judgment]],
    llm: LLM,
) -> SelfCheck:
    """Check the judged top candidates (`preview`, best first; the first 10 are shown).

    A transient LLM error (or output that stays invalid) gives an empty `SelfCheck`,
    so no second round runs.
    """
    try:
        return await llm.complete_json(
            SYSTEM, _prompt(claim, analysis, preview), SelfCheck
        )
    except TRANSIENT_LLM_ERRORS as e:
        log.warning("self-check failed (%r); keeping the result as is", e)
        return SelfCheck()
