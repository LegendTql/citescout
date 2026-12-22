"""Truth matching and ranking metrics (Recall@k, MRR)."""

from __future__ import annotations

from pydantic import BaseModel

from citescout.evaluation.items import EvalItem, TruthRef
from citescout.index.db import title_key
from citescout.index.graph import node_of
from citescout.index.match import is_preprint
from citescout.models import Recommendation


class RecRow(BaseModel):
    node: str | None = None
    doi: str | None = None
    key: str
    title: str
    verdict: str
    index_id: int | None = None
    arxiv_id: str | None = None  # None in rows written before it
    preprint: bool = False  # an arXiv preprint (`index.match.is_preprint`)
    depth: str = ""  # evidence depth ("abstract", "fulltext", ...); "" in older rows


def rec_row(rec: Recommendation) -> RecRow:
    p = rec.paper
    return RecRow(
        node=node_of(p),
        doi=p.doi.lower() if p.doi else None,
        key=title_key(p.title),
        title=p.title,
        verdict=str(getattr(rec.verdict, "value", rec.verdict)),
        index_id=p.index_id,
        arxiv_id=p.arxiv_id,
        preprint=is_preprint(p),
        depth=str(getattr(rec, "depth", "") or ""),
    )


def _matches(t: TruthRef, r: RecRow) -> bool:
    """A truth entry matches on node, else DOI, else title key."""
    if t.node and r.node and t.node == r.node:
        return True
    if t.doi and r.doi and t.doi.lower() == r.doi.lower():
        return True
    return bool(t.key and r.key and t.key == r.key)


def hit_ranks(item: EvalItem, recs: list[RecRow]) -> list[int]:
    """1-based ranks of recommendations hitting a truth entry; each entry counts once."""
    matched: set[int] = set()
    ranks = []
    for rank, rec in enumerate(recs, start=1):
        for i, t in enumerate(item.truth):
            if i not in matched and _matches(t, rec):
                matched.add(i)
                ranks.append(rank)
                break
    return ranks


def recall_at(item: EvalItem, recs: list[RecRow], k: int) -> float:
    if not item.truth:
        return 0.0
    return sum(1 for r in hit_ranks(item, recs) if r <= k) / len(item.truth)


def mrr(item: EvalItem, recs: list[RecRow]) -> float:
    ranks = hit_ranks(item, recs)
    return 1.0 / ranks[0] if ranks else 0.0
