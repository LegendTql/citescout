from datetime import date

import pytest
from fakes import FakeSource

from citescout.config import Budget
from citescout.models import Paper, QueryPlan
from citescout.pipeline.retrieve import expand, merge_papers, retrieve_seeds
from citescout.text import title_similarity

WORDS = [
    "alpha",
    "bravo",
    "charlie",
    "delta",
    "echo",
    "foxtrot",
    "golf",
    "hotel",
    "india",
    "juliet",
    "kilo",
    "lima",
    "mike",
    "november",
    "oscar",
    "papa",
    "quebec",
    "romeo",
    "sierra",
    "tango",
]


def P(title, **kw):
    return Paper(title=title, year=kw.pop("year", 2020), **kw)


def test_title_similarity():
    assert title_similarity("Paxos Made Simple", "paxos made  simple!") == 100
    assert title_similarity("Paxos Made Simple", "Paxos Made Live") < 95


def test_merge_preprint_and_published():
    a = P(
        "Fast Storage",
        venue_kind="preprint",
        doi="10.48550/arxiv.2301.1",
        arxiv_id="2301.1",
        found_by={"arxiv"},
        abstract="short",
    )
    b = P(
        "FAST STORAGE",
        venue="FAST",
        venue_kind="conference",
        doi="10.5555/x",
        found_by={"openalex"},
        abstract="a longer abstract",
        citation_count=7,
    )
    [m] = merge_papers([a, b])
    assert m.venue_kind == "conference" and m.venue == "FAST"
    assert m.doi == "10.5555/x" and m.arxiv_id == "2301.1"
    assert m.found_by == {"arxiv", "openalex"}
    assert m.abstract == "a longer abstract" and m.citation_count == 7


def test_merge_keeps_distinct_titles():
    assert len(merge_papers([P("Paxos Made Simple"), P("Paxos Made Live")])) == 2


def test_merge_is_transitive():
    a = P("Alpha one", arxiv_id="1")
    b = P("Totally different", arxiv_id="1", doi="10.1/b")
    c = P("Something else", doi="10.1/b")
    assert len(merge_papers([a, c, b])) == 1


def test_merge_never_matches_empty_titles():
    assert len(merge_papers([P("???"), P("!!!")])) == 2
    assert len(merge_papers([P(""), P("")])) == 2


async def test_retrieve_seeds_survives_failing_source():
    r = P("Seed", doi="10.1/s")
    plan = QueryPlan(queries=["q1", "q2"], hypothetical_abstract="")
    bad = FakeSource("broken", fail=True)
    good = FakeSource("ok", search_results={"q1": [r], "q2": [r]})
    seeds, degraded = await retrieve_seeds(plan, [bad, good], 10)
    assert [s.key for s in seeds] == [r.key]
    assert degraded == ["broken"]


async def test_retrieve_other_exceptions_propagate():
    class Boom(FakeSource):
        async def search(self, query, limit):
            raise ValueError("x")

    plan = QueryPlan(queries=["q"], hypothetical_abstract="")
    with pytest.raises(ValueError):
        await retrieve_seeds(plan, [Boom("b")], 10)


async def test_expand_builds_edges_and_local_citations():
    s1, s2, r = P("S1", doi="10.1/1"), P("S2", doi="10.1/2"), P("R", doi="10.1/r")
    src = FakeSource("ok", refs={s1.key: [r], s2.key: [r]})
    pool, degraded = await expand([s1, s2], {s1.key: 1, s2.key: 1}, [src], Budget())
    assert pool.local_citations(r.key) == 2
    assert (s1.key, r.key) in pool.edges and degraded == []


async def test_expand_cites_direction_and_remaps_keys():
    s = P("Seed", arxiv_id="9")
    citer = P("Citer", doi="10.1/c")
    ref_pub = P("Seed", arxiv_id="9", doi="10.1/pub", venue_kind="conference")
    src = FakeSource("ok", cites={s.key: [citer]}, refs={s.key: [ref_pub]})
    pool, _ = await expand([s], {}, [src], Budget())
    assert set(pool.papers) == {"doi:10.1/pub", citer.key}
    assert pool.edges == {(citer.key, "doi:10.1/pub")}  # self-loop dropped


async def test_expand_respects_budget():
    s = P("Seed", doi="10.1/s")
    nbrs = [P(f"{w} study", doi=f"10.1/n{i}") for i, w in enumerate(WORDS)]
    src = FakeSource("ok", refs={s.key: nbrs})
    pool, _ = await expand([s], {}, [src], Budget(max_candidates=5))
    assert len(pool.papers) == 5 and s.key in pool.papers
    assert all(a in pool.papers and b in pool.papers for a, b in pool.edges)


async def test_expand_picks_top_priority_and_second_hop():
    a, b = P("A", doi="10.1/a"), P("B", doi="10.1/b")
    n1, n2 = P("N1", doi="10.1/n1"), P("N2", doi="10.1/n2")
    src = FakeSource(
        "ok", refs={a.key: [n1], b.key: [n2], n1.key: [P("Deep", doi="10.1/d")]}
    )
    bud = Budget(expand_top=1, hops=2)
    pool, _ = await expand([a, b], {a.key: 2, b.key: 1}, [src], bud)
    assert n2.key not in pool.papers and "doi:10.1/d" in pool.papers


async def test_published_before_filters():
    s = P("Seed", doi="10.1/s", year=2020)
    new = P("New", doi="10.1/new", year=2024)
    dated = P("Dated", doi="10.1/d", publication_date=date(2023, 6, 1), year=2020)
    undated = Paper(title="Undated", doi="10.1/u")
    old = P("Old", doi="10.1/old", year=2021)
    src = FakeSource("ok", refs={s.key: [new, dated, undated, old]})
    pool, _ = await expand([s], {}, [src], Budget(), published_before=date(2023, 1, 1))
    assert set(pool.papers) == {s.key, old.key}
    pool, _ = await expand([s, new], {}, [src], Budget())
    assert new.key in pool.papers


async def test_expand_degraded_sources():
    s = P("Seed", doi="10.1/s")
    pool, degraded = await expand(
        [s], {}, [FakeSource("broken", fail=True), FakeSource("ok")], Budget()
    )
    assert degraded == ["broken"] and list(pool.papers) == [s.key]


def test_merge_conflicting_dois_kept_apart():
    a = P("Same Title", doi="10.1/a")
    b = P("Same Title", doi="10.2/b")
    assert len(merge_papers([a, b])) == 2
    c = P("Other", doi="10.1/a", arxiv_id="5")
    d = P("Another", doi="10.2/b", arxiv_id="5")
    assert len(merge_papers([c, d])) == 2


def test_merge_conflicting_dois_transitive():
    a = P("Same Title", doi="10.1/a")
    b = P("Same Title", arxiv_id="7", doi="10.48550/arxiv.7")
    c = P("Same Title", doi="10.2/b")
    out = merge_papers([a, b, c])
    assert len(out) == 2
    merged = next(m for m in out if m.arxiv_id == "7")
    assert merged.doi == "10.1/a"  # B joins the first in input order
    assert any(m.doi == "10.2/b" and m.arxiv_id is None for m in out)


async def test_retrieve_seeds_published_before():
    old, new = P("Old", doi="10.1/o", year=2020), P("New", doi="10.1/n", year=2024)
    plan = QueryPlan(queries=["q"], hypothetical_abstract="")
    src = FakeSource("ok", search_results={"q": [old, new]})
    seeds, _ = await retrieve_seeds(plan, [src], 10, published_before=date(2023, 1, 1))
    assert [s.key for s in seeds] == [old.key]


async def test_expand_filters_seeds_by_published_before():
    old, new = P("Old", doi="10.1/o", year=2020), P("New", doi="10.1/n", year=2024)
    pool, _ = await expand(
        [old, new], {}, [FakeSource("ok")], Budget(), published_before=date(2023, 1, 1)
    )
    assert set(pool.papers) == {old.key}


async def test_expand_cap_keeps_seeds_then_earliest_neighbors():
    seeds = [P("Seed one", doi="10.1/s1"), P("Seed two", doi="10.1/s2")]
    nbrs = [P(f"{w} study", doi=f"10.1/n{i}") for i, w in enumerate(WORDS[:10])]
    src = FakeSource("ok", refs={seeds[0].key: nbrs})
    pool, _ = await expand(seeds, {}, [src], Budget(max_candidates=5))
    assert list(pool.papers) == [s.key for s in seeds] + [n.key for n in nbrs[:3]]


async def test_expand_hop2_frontier_ordered_by_indegree():
    seed = P("Seed", doi="10.1/s")
    citer = P("Citer", doi="10.1/citer")  # in-degree 0, discovered first
    cited = P("Cited", doi="10.1/cited")  # in-degree 1, discovered second
    deep_citer, deep_cited = (
        P("DeepCiter", doi="10.1/dc"),
        P("DeepCited", doi="10.1/dd"),
    )
    a = FakeSource("a", cites={seed.key: [citer]}, refs={citer.key: [deep_citer]})
    b = FakeSource("b", refs={seed.key: [cited], cited.key: [deep_cited]})
    pool, _ = await expand([seed], {}, [a, b], Budget(expand_top=1, hops=2))
    assert deep_cited.key in pool.papers
    assert deep_citer.key not in pool.papers


def _uniq(prefix: str, i: int) -> Paper:
    import hashlib

    h = hashlib.md5(f"{prefix}{i}".encode()).hexdigest()[:12]
    return P(f"{prefix} {h}", doi=f"10.9/{prefix.lower()}{i}")


class CountingSource(FakeSource):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.graph_calls = 0

    async def references(self, paper, limit):
        self.graph_calls += 1
        return await super().references(paper, limit)

    async def citations(self, paper, limit):
        self.graph_calls += 1
        return await super().citations(paper, limit)


async def test_expand_reserves_half_the_pool_for_neighbors():
    # Reviewer's probe shape: ~111 seeds would otherwise fill the 50-slot pool.
    seeds = [_uniq("Seed", i) for i in range(111)]
    priority = {s.key: float(i % 7) for i, s in enumerate(seeds)}
    refs = {
        s.key: [_uniq(f"Ref{i}x", j) for j in range(20)] for i, s in enumerate(seeds)
    }
    src = CountingSource("ok", refs=refs)
    pool, _ = await expand(seeds, priority, [src], Budget())
    assert len(pool.papers) == 50
    kept_seeds = [k for k in pool.papers if k.startswith("doi:10.9/seed")]
    order = sorted(range(111), key=lambda i: -priority[seeds[i].key])  # stable
    assert kept_seeds == [seeds[i].key for i in order[:25]]
    neighbors = [k for k in pool.papers if k.startswith("doi:10.9/ref")]
    assert len(neighbors) == 25
    assert pool.edges and all(
        a in pool.papers and b in pool.papers for a, b in pool.edges
    )


async def test_expand_stops_fetching_once_pool_is_full():
    seeds = [_uniq("Seed", i) for i in range(4)]
    refs = {
        s.key: [_uniq(f"Ref{i}x", j) for j in range(20)] for i, s in enumerate(seeds)
    }
    src = CountingSource("ok", refs=refs)
    pool, _ = await expand(seeds, {}, [src], Budget(max_candidates=10))
    # 10 // 2 = 5 seed slots -> all 4 seeds kept; first seed's refs fill the rest.
    assert len(pool.papers) == 10
    assert src.graph_calls == 2  # references + citations of the first seed only


def test_merge_takes_title_and_dates_from_published_record():
    preprint = P(
        "Fast storage: a preprint title",
        year=2022,
        publication_date=date(2022, 3, 1),
        venue_kind="preprint",
        arxiv_id="2203.1",
        doi="10.48550/arxiv.2203.1",
    )
    published = P(
        "Fast Storage: A Preprint Title",
        year=2023,
        publication_date=date(2023, 2, 20),
        venue="FAST",
        venue_kind="conference",
        doi="10.5555/fast",
    )
    [m] = merge_papers([preprint, published])  # arXiv record first
    assert m.title == "Fast Storage: A Preprint Title"
    assert (m.year, m.publication_date) == (2023, date(2023, 2, 20))
    assert m.venue == "FAST" and m.arxiv_id == "2203.1"


def test_merge_published_without_date_does_not_borrow_preprint_date():
    preprint = P(
        "Some Systems Paper",
        year=2022,
        publication_date=date(2022, 3, 1),
        venue_kind="preprint",
        arxiv_id="2203.2",
    )
    published = P(
        "Some Systems Paper", year=2023, venue="OSDI", venue_kind="conference"
    )
    [m] = merge_papers([preprint, published])
    assert m.year == 2023 and m.publication_date is None
