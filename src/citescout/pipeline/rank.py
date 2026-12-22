"""Preference-weighted ranking of judged papers. Relevance always comes first."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

from citescout.ccf import ccf_lookup
from citescout.config import POSITION_WEIGHTS, PreferenceConfig, RankingWeights
from citescout.models import ClaimTrace, Judgment, Paper, ScoreBreakdown
from citescout.pipeline.retrieve import CandidatePool

if TYPE_CHECKING:
    from citescout.agent.tools import Candidate

CUTOFF_COUNTS_NOTE = "citations counted as of the cutoff"
CITATIONS_CUTOFF_NOTE = CUTOFF_COUNTS_NOTE  # old name
_TIER = {"A": 1.0, "B": 0.66, "C": 0.33}
_KIND = {"conference": 1.0, "journal": 0.5}


def preference_score(
    paper: Paper,
    this_year: int,
    pref: PreferenceConfig,
    order: Sequence[str] = ("ccf_a", "recent", "cited"),
    use_citations: bool = True,
    co_cited: bool = False,
) -> float:
    """Weighted share (0..1) of the criteria in `order` the paper meets, position i
    weighing POSITION_WEIGHTS[i] (see `PreferenceConfig`). `use_citations=False` (an
    evaluation cutoff: today's counts include later citations) leaves "cited" and
    "classic" out. `co_cited`: the candidate is cited together with the strongest
    candidates or the draft's bibliography."""
    info = ccf_lookup(paper)
    age = this_year - paper.year if paper.year is not None else None
    per_year = (paper.citation_count or 0) / max(1, age or 0)
    got = total = 0.0
    for i, crit in enumerate(order[: len(POSITION_WEIGHTS)]):
        if crit in ("cited", "classic") and not use_citations:
            continue
        w = POSITION_WEIGHTS[i]
        if crit == "ccf_a":
            v = float(bool(info and info.tier in pref.ccf_tiers))
        elif crit == "recent":
            v = float(age is not None and 0 <= age <= pref.recent_years)
        elif crit == "cited":
            v = min(1.0, per_year / pref.min_cites_per_year) if age is not None else 0.0
        elif crit == "classic":
            v = float(
                age is not None
                and age > pref.classic_years
                and per_year >= pref.min_cites_per_year / 2
            )
        elif crit == "co_cited":
            v = float(co_cited)
        else:
            continue
        got += w * v
        total += w
    return got / total if total else 0.0


def cutoff_weights(weights: RankingWeights, trace: ClaimTrace) -> RankingWeights:
    """Weights under an evaluation cutoff: today's record citation counts include
    citations made after the cutoff, so the `citations` weight moves to `in_field`,
    which is then counted as of the cutoff (`in_field_before`). Noted in `trace`."""
    if CUTOFF_COUNTS_NOTE not in trace.notes:
        trace.notes.append(CUTOFF_COUNTS_NOTE)
    return weights.model_copy(
        update={"in_field": weights.in_field + weights.citations, "citations": 0.0}
    )


def score(
    paper: Paper,
    local: int,
    max_cites: int,
    max_local: int,
    w: RankingWeights,
    this_year: int,
    in_field: float = 0.0,
    co_citation: float = 0.0,
) -> ScoreBreakdown:
    if paper.year is None:
        recency = 0.0
    else:
        recency = min(
            1.0, max(0.0, 1 - (this_year - paper.year) / w.recency_horizon_years)
        )
    info = ccf_lookup(paper)
    kind = info.kind if info else paper.venue_kind
    kind_v = _KIND.get(kind or "", 0.0)
    tier_v = _TIER[info.tier] if info else 0.0
    cites = paper.citation_count or 0
    cite_v = math.log1p(cites) / math.log1p(max_cites) if max_cites > 0 else 0.0
    local_v = local / max_local if max_local > 0 else 0.0
    parts = {
        "recency": recency * w.recency,
        "venue_kind": kind_v * w.venue_kind,
        "ccf_tier": tier_v * w.ccf_tier,
        "citations": min(1.0, cite_v) * w.citations,
        "local_citations": local_v * w.local_citations,
        "in_field": in_field * w.in_field,
        "co_citation": co_citation * w.co_citation,
    }
    return ScoreBreakdown(**parts, total=sum(parts.values()))


def rank(
    judged: list[tuple[Paper, Judgment]],
    pool: CandidatePool,
    w: RankingWeights,
    this_year: int,
) -> list[tuple[Paper, Judgment, ScoreBreakdown]]:
    kept = [(p, j) for p, j in judged if j.verdict != "no"]
    locals_ = {p.key: pool.local_citations(p.key) for p, _ in kept}
    max_cites = max((p.citation_count or 0 for p, _ in kept), default=0)
    max_local = max(locals_.values(), default=0)
    out = [
        (p, j, score(p, locals_[p.key], max_cites, max_local, w, this_year))
        for p, j in kept
    ]
    out.sort(key=lambda t: (t[1].verdict != "supports", -t[2].total, t[0].key))
    return out


def rank_candidates(
    judged: list[tuple[Candidate, Judgment]],
    weights: RankingWeights,
    this_year: int,
    in_field: dict[str, int],
    bonus: dict[str, float] | None = None,
) -> list[tuple[Candidate, Judgment, ScoreBreakdown]]:
    """Rank judged board candidates; `in_field` maps node -> in-field citation count.

    Topic claims: the co-citation signal is `Candidate.co_citation`, normalised by the
    maximum over the kept (verdict != "no") judged candidates. When citation closure ran it is the number of accepted
    papers citing the work; it is max-merged on the board with any earlier co-citation
    from other `co_cited` calls, so the two counts can mix (the larger wins). Without
    closure it is the board's co-citation. `in_field` is empty under an evaluation
    cutoff (`published_before`).
    """
    kept = [(c, j) for c, j in judged if j.verdict != "no"]
    max_cites = max((c.paper.citation_count or 0 for c, _ in kept), default=0)
    max_in = max((in_field.get(c.node, 0) for c, _ in kept), default=0)
    max_co = max((c.co_citation for c, _ in kept), default=0)
    out = []
    for c, j in kept:
        inf = (
            math.log1p(in_field.get(c.node, 0)) / math.log1p(max_in) if max_in else 0.0
        )
        co = c.co_citation / max_co if max_co else 0.0
        s = score(c.paper, 0, max_cites, 0, weights, this_year, inf, co)
        extra = (bonus or {}).get(c.node, 0.0)
        if extra:
            s = s.model_copy(update={"preference": extra, "total": s.total + extra})
        out.append((c, j, s))
    out.sort(key=lambda t: (t[1].verdict != "supports", -t[2].total, t[0].node))
    return out
