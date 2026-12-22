"""Seed retrieval, paper merging and citation-graph expansion."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from datetime import date

from pydantic import BaseModel
from rapidfuzz import fuzz

from citescout.config import Budget
from citescout.models import Paper, QueryPlan
from citescout.sources.base import PaperSource, SourceError
from citescout.text import normalize_title

_ARXIV_DOI_PREFIX = "10.48550/arxiv."
_TITLE_THRESHOLD = 95
_ID_FIELDS = ("doi", "arxiv_id", "openalex_id", "s2_id")


def _find(parent: list[int], i: int) -> int:
    while parent[i] != i:
        parent[i] = parent[parent[i]]
        i = parent[i]
    return i


def _hard_doi(p: Paper) -> str | None:
    """The DOI if it is a real (non-arXiv) one; only these can conflict."""
    return p.doi if p.doi and not p.doi.startswith(_ARXIV_DOI_PREFIX) else None


def _group(papers: list[Paper]) -> list[list[int]]:
    """Group indices of papers that are the same work (transitive), in first-seen order.

    Two groups holding different non-arXiv DOIs are never unioned.
    """
    parent = list(range(len(papers)))
    dois: list[set[str]] = [{d} if (d := _hard_doi(p)) else set() for p in papers]

    def union(i: int, j: int) -> None:
        ri, rj = _find(parent, i), _find(parent, j)
        if ri == rj or len(dois[ri] | dois[rj]) > 1:
            return
        lo, hi = min(ri, rj), max(ri, rj)
        parent[hi] = lo
        dois[lo] |= dois[hi]

    seen: dict[tuple[str, str], int] = {}
    for i, p in enumerate(papers):
        for f in _ID_FIELDS:
            v = getattr(p, f)
            if not v:
                continue
            if (f, v) in seen:
                union(i, seen[(f, v)])
            else:
                seen[(f, v)] = i
    titles = [normalize_title(p.title) for p in papers]
    for i in range(len(papers)):
        if not titles[i]:
            continue
        for j in range(i):
            if (
                titles[j]
                and _find(parent, i) != _find(parent, j)
                and fuzz.token_sort_ratio(titles[i], titles[j]) >= _TITLE_THRESHOLD
            ):
                union(i, j)
    groups: dict[int, list[int]] = {}
    for i in range(len(papers)):
        groups.setdefault(_find(parent, i), []).append(i)
    return sorted(groups.values(), key=lambda g: g[0])


def _first(values: Iterable):
    return next((v for v in values if v), None)


def _merge_group(group: list[Paper]) -> Paper:
    if len(group) == 1:
        return group[0]
    published = [p for p in group if p.venue_kind in ("conference", "journal")]
    venue_src = (
        published[0]
        if published
        else _first(p for p in group if p.venue or p.venue_kind)
    )
    dois = [p.doi for p in group if p.doi]
    doi = _first(d for d in dois if not d.startswith(_ARXIV_DOI_PREFIX)) or _first(dois)
    counts = [p.citation_count for p in group if p.citation_count is not None]
    abstracts = [p.abstract for p in group if p.abstract]
    if published:
        # Title and dates of the published version, not the preprint: the gate
        # checks them against the authoritative (published) record.
        pub = published[0]
        title = pub.title or group[0].title
        year = pub.year if pub.year is not None else _first(p.year for p in group)
        pub_date = pub.publication_date or _first(
            p.publication_date
            for p in group
            if p.publication_date and (year is None or p.publication_date.year == year)
        )
    else:
        title = group[0].title
        year = _first(p.year for p in group)
        pub_date = _first(p.publication_date for p in group)
    return Paper(
        title=title,
        authors=_first(p.authors for p in group) or [],
        year=year,
        publication_date=pub_date,
        venue=venue_src.venue if venue_src else None,
        venue_kind=venue_src.venue_kind if venue_src else None,
        abstract=max(abstracts, key=len) if abstracts else None,
        doi=doi,
        arxiv_id=_first(p.arxiv_id for p in group),
        openalex_id=_first(p.openalex_id for p in group),
        s2_id=_first(p.s2_id for p in group),
        dblp_key=_first(p.dblp_key for p in group),
        citation_count=max(counts) if counts else None,
        found_by=set().union(*(p.found_by for p in group)),
    )


def merge_papers(papers: Iterable[Paper]) -> list[Paper]:
    """Deduplicate papers sharing an ID or a near-identical title (transitively)."""
    items = list(papers)
    return [_merge_group([items[i] for i in g]) for g in _group(items)]


class CandidatePool(BaseModel):
    papers: dict[str, Paper]
    edges: set[tuple[str, str]] = set()  # (citing key, cited key)

    def local_citations(self, key: str) -> int:
        return sum(1 for _, cited in self.edges if cited == key)


def _allowed(p: Paper, before: date | None) -> bool:
    if before is None:
        return True
    if p.publication_date is not None:
        return p.publication_date < before
    if p.year is not None:
        return p.year < before.year
    return False


async def _gather(calls: list) -> tuple[list[list[Paper]], list[str]]:
    """Run (source_name, coroutine) pairs concurrently; SourceError -> degraded name."""
    results = await asyncio.gather(*(c for _, c in calls), return_exceptions=True)
    out: list[list[Paper]] = []
    degraded: list[str] = []
    for (name, _), r in zip(calls, results, strict=True):
        if isinstance(r, SourceError):
            if name not in degraded:
                degraded.append(name)
            out.append([])
        elif isinstance(r, BaseException):
            raise r
        else:
            out.append(r)
    return out, degraded


async def retrieve_seeds(
    plan: QueryPlan,
    sources: list[PaperSource],
    per_query: int,
    published_before: date | None = None,
) -> tuple[list[Paper], list[str]]:
    calls = [(s.name, s.search(q, per_query)) for q in plan.queries for s in sources]
    results, degraded = await _gather(calls)
    found = [p for res in results for p in res if _allowed(p, published_before)]
    return merge_papers(found), degraded


async def expand(
    seeds: list[Paper],
    priority: dict[str, float],
    sources: list[PaperSource],
    budget: Budget,
    published_before: date | None = None,
) -> tuple[CandidatePool, list[str]]:
    allowed = [p for p in seeds if _allowed(p, published_before)]
    # Reserve half the pool for graph neighbors: keep the top seeds by priority
    # (stable on ties) so expansion can contribute candidates and edges.
    seed_slots = max(1, budget.max_candidates // 2)
    by_priority = sorted(
        range(len(allowed)), key=lambda i: -priority.get(allowed[i].key, 0.0)
    )
    raw: list[Paper] = [allowed[i] for i in by_priority[:seed_slots]]
    raw_edges: list[tuple[int, int]] = []  # raw indices (citing, cited)
    degraded: list[str] = []

    cache: dict = {}

    def snapshot() -> tuple[
        list[list[int]], list[Paper], list[str], set[tuple[str, str]]
    ]:
        """Merged, capped pool; raw index -> final key; edges remapped to final keys."""
        stamp = (len(raw), len(raw_edges))
        if cache.get("stamp") == stamp:
            return cache["snap"]
        groups = _group(raw)[: budget.max_candidates]
        merged = [_merge_group([raw[i] for i in g]) for g in groups]
        keys = [m.key for m in merged]
        raw_to_key = {i: keys[gi] for gi, g in enumerate(groups) for i in g}
        edges = {
            (raw_to_key[a], raw_to_key[b])
            for a, b in raw_edges
            if a in raw_to_key and b in raw_to_key and raw_to_key[a] != raw_to_key[b]
        }
        cache.update(stamp=stamp, snap=(groups, merged, keys, edges))
        return groups, merged, keys, edges

    groups, merged, keys, _ = snapshot()
    ranked = sorted(range(len(merged)), key=lambda i: -priority.get(keys[i], 0.0))
    frontier = [merged[i] for i in ranked[: budget.expand_top]]

    def full() -> bool:
        return len(snapshot()[0]) >= budget.max_candidates

    for _ in range(budget.hops):
        if not frontier or full():
            break
        key_to_raw = {m.key: g[0] for g, m in zip(groups, merged, strict=True)}
        n_before = len(raw)
        # One frontier paper at a time (its sources/directions concurrently), so
        # no further neighbors are fetched once the pool is full.
        for fp in frontier:
            if full():
                break
            fi = key_to_raw[fp.key]
            calls, meta = [], []
            for s in sources:
                calls.append((s.name, s.references(fp, budget.neighbors_per_seed)))
                meta.append(True)
                calls.append((s.name, s.citations(fp, budget.neighbors_per_seed)))
                meta.append(False)
            results, d = await _gather(calls)
            degraded += [n for n in d if n not in degraded]
            for is_ref, res in zip(meta, results, strict=True):
                for nb in res:
                    if not _allowed(nb, published_before):
                        continue
                    raw.append(nb)
                    ni = len(raw) - 1
                    raw_edges.append((fi, ni) if is_ref else (ni, fi))
        groups, merged, keys, edges = snapshot()
        new = [m for g, m in zip(groups, merged, strict=True) if g[0] >= n_before]
        indeg: dict[str, int] = {}
        for _, cited in edges:
            indeg[cited] = indeg.get(cited, 0) + 1
        order = sorted(range(len(new)), key=lambda i: -indeg.get(new[i].key, 0))
        frontier = [new[i] for i in order[: budget.expand_top]]

    _, merged, keys, edges = snapshot()
    pool = CandidatePool(papers=dict(zip(keys, merged, strict=True)), edges=edges)
    return pool, degraded
