import pytest

from citescout.config import RankingWeights
from citescout.models import Judgment, Paper
from citescout.pipeline.rank import rank, score
from citescout.pipeline.retrieve import CandidatePool

W = RankingWeights()


def P(title, year=2026, **kw):
    return Paper(title=title, year=year, doi=f"10.1/{title.lower()}", **kw)


def J(p, verdict):
    return Judgment(paper_key=p.key, verdict=verdict, reason="r", evidence="e")


def test_score_components():
    p = Paper(title="X", year=2026, dblp_key="conf/fast/X26", citation_count=100)
    s = score(p, local=2, max_cites=100, max_local=2, w=W, this_year=2026)
    assert s.total == pytest.approx(1.0)


def test_recency_horizon():
    p = Paper(title="X", year=2016)
    assert score(p, 0, 0, 0, W, 2026).recency == 0


def test_future_year_clamped():
    p = Paper(title="X", year=2030)
    assert score(p, 0, 0, 0, W, 2026).recency == pytest.approx(0.30)


def test_journal_half_credit():
    p = Paper(title="X", year=2020, venue_kind="journal")
    assert score(p, 0, 0, 0, W, 2026).venue_kind == pytest.approx(0.5 * 0.20)


def test_rank_supports_before_partial():
    a = P("A", year=2015)
    b = P("B", year=2026, citation_count=100)
    pool = CandidatePool(papers={a.key: a, b.key: b})
    out = rank([(b, J(b, "partial")), (a, J(a, "supports"))], pool, W, 2026)
    assert [p.title for p, _, _ in out] == ["A", "B"]


def test_rank_drops_no():
    a, b = P("A"), P("B")
    pool = CandidatePool(papers={a.key: a, b.key: b})
    out = rank([(a, J(a, "supports")), (b, J(b, "no"))], pool, W, 2026)
    assert [p.title for p, _, _ in out] == ["A"]


def test_relevance_not_rescued():
    p = Paper(
        title="X",
        year=2026,
        dblp_key="conf/fast/X26",
        citation_count=10**6,
        doi="10.1/x",
    )
    pool = CandidatePool(papers={p.key: p})
    assert rank([(p, J(p, "no"))], pool, W, 2026) == []


def test_tie_break_by_key_and_local_citations():
    a, b, c = P("A"), P("B"), P("C")
    pool = CandidatePool(
        papers={x.key: x for x in (a, b, c)}, edges={(a.key, c.key), (b.key, c.key)}
    )
    out = rank([(x, J(x, "supports")) for x in (b, a, c)], pool, W, 2026)
    assert [p.title for p, _, _ in out] == ["C", "A", "B"]


# ---- per-claim-type ranking with graph signals ----
from citescout.agent.tools import Candidate
from citescout.config import Settings
from citescout.pipeline.rank import rank_candidates


def C(paper, co=0):
    return Candidate(node=f"x:{paper.title}", paper=paper, co_citation=co)


def test_topic_prefers_classic():
    belady = Paper(
        title="Belady", year=1966, doi="10.1/belady", venue="IBM Systems Journal"
    )
    new = Paper(title="New", year=2025, doi="10.1/new", venue="IBM Systems Journal")
    cb, cn = C(belady, co=5), C(new, co=0)
    out = rank_candidates(
        [(cn, J(new, "supports")), (cb, J(belady, "supports"))],
        Settings().ranking_by_kind["topic"],
        2026,
        {cb.node: 40, cn.node: 0},
    )
    assert out[0][0] is cb
    assert out[0][2].in_field == pytest.approx(0.30)
    assert out[0][2].co_citation == pytest.approx(0.30)


def test_fact_prefers_recent():
    old = Paper(title="Old", year=2012, doi="10.1/old")
    new = Paper(title="Newer", year=2025, doi="10.1/newer")
    co, cn = C(old, co=1), C(new, co=1)
    out = rank_candidates(
        [(co, J(old, "supports")), (cn, J(new, "supports"))],
        Settings().ranking_by_kind["fact"],
        2026,
        {co.node: 5, cn.node: 5},
    )
    assert out[0][0] is cn


def test_supports_before_partial_and_no_dropped():
    a = Paper(title="A", year=2020, doi="10.1/a")
    b = Paper(title="B", year=2026, doi="10.1/b")
    c = Paper(title="Cc", year=2026, doi="10.1/c")
    ca, cb, cc = C(a), C(b, co=9), C(c, co=9)
    out = rank_candidates(
        [(cb, J(b, "partial")), (ca, J(a, "supports")), (cc, J(c, "no"))],
        Settings().ranking_by_kind["topic"],
        2026,
        {ca.node: 0, cb.node: 50, cc.node: 50},
    )
    assert [o[0] for o in out] == [ca, cb]


def test_index_style_paper_resolves_ccf():
    p = Paper(title="X", year=2020, venue="FAST", venue_kind="conference")
    c = C(p)
    out = rank_candidates([(c, J(p, "supports"))], W, 2026, {})
    assert out[0][2].ccf_tier == pytest.approx(0.20)
    ext = Paper(title="Y", year=2020, venue="Some Obscure Workshop")
    out = rank_candidates([(C(ext), J(ext, "supports"))], W, 2026, {})
    assert out[0][2].ccf_tier == 0


def test_ranking_by_kind_defaults_complete():
    by = Settings().ranking_by_kind
    assert set(by) == {"topic", "method", "fact"}
    for w in by.values():
        assert all(
            getattr(w, f) >= 0
            for f in (
                "recency",
                "venue_kind",
                "ccf_tier",
                "citations",
                "in_field",
                "co_citation",
            )
        )


def test_accepted_set_cocitation_ranks_classic_first():
    """A 1966 work cited by 5 accepted papers outranks a 2025 paper with none."""
    classic = Paper(title="Classic", year=1966, doi="10.1/classic")
    fresh = Paper(title="Fresh", year=2025, doi="10.1/fresh")
    cc, cf = C(classic, co=5), C(fresh, co=0)
    out = rank_candidates(
        [(cf, J(fresh, "supports")), (cc, J(classic, "supports"))],
        Settings().ranking_by_kind["topic"],
        2026,
        {},  # evaluation cutoff: no in-field counts
    )
    assert out[0][0] is cc
    assert out[0][2].co_citation == pytest.approx(0.30)


def test_partial_kept_for_topic():
    a = Paper(title="Aa", year=2020, doi="10.1/a")
    b = Paper(title="Bb", year=2020, doi="10.1/b")
    ca, cb = C(a, co=0), C(b, co=9)
    out = rank_candidates(
        [(cb, J(b, "partial")), (ca, J(a, "supports"))],
        Settings().ranking_by_kind["topic"],
        2026,
        {},
    )
    assert [(o[0], o[1].verdict) for o in out] == [(ca, "supports"), (cb, "partial")]


def test_preference_score_weighs_criteria_by_position():
    from citescout.config import PreferenceConfig
    from citescout.pipeline.rank import preference_score

    pref = PreferenceConfig(enabled=True)
    new_osdi = Paper(title="a", venue="OSDI", year=2024, citation_count=100)
    old_osdi = Paper(title="b", venue="OSDI", year=2012, citation_count=100)
    new_hotos = Paper(title="c", venue="HotOS", year=2025, citation_count=1)
    order = ("ccf_a", "recent", "cited")  # weights 1.0, 0.6, 0.35
    assert preference_score(new_osdi, 2026, pref, order) == pytest.approx(1.0)
    # OSDI, not recent, 100/14 = 7.1 cites a year (of 20)
    assert preference_score(old_osdi, 2026, pref, order) == pytest.approx(
        (1.0 + 0.35 * 100 / 14 / 20) / 1.95
    )
    assert preference_score(new_hotos, 2026, pref, order) == pytest.approx(
        (0.6 + 0.35 * 1 / 20) / 1.95
    )
    # the order matters: recent first favours the HotOS paper
    assert preference_score(
        new_hotos, 2026, pref, ("recent", "ccf_a")
    ) > preference_score(new_hotos, 2026, pref, ("ccf_a", "recent"))
    # under an evaluation cutoff the citation criteria are left out
    assert preference_score(
        new_hotos, 2026, pref, order, use_citations=False
    ) == pytest.approx(0.6 / 1.6)
    assert preference_score(Paper(title="d"), 2026, pref, order) == 0.0


def test_preference_classic_and_co_cited():
    from citescout.config import PreferenceConfig
    from citescout.pipeline.rank import preference_score

    pref = PreferenceConfig(enabled=True)
    rdd = Paper(title="r", venue="NSDI", year=2012, citation_count=5000)
    assert preference_score(rdd, 2026, pref, ("classic",)) == 1.0
    assert preference_score(rdd, 2026, pref, ("recent",)) == 0.0
    assert preference_score(rdd, 2026, pref, ("co_cited",), co_cited=True) == 1.0
    assert preference_score(rdd, 2026, pref, ("co_cited",)) == 0.0


def test_preference_orders_by_preset_and_kind():
    from citescout.config import DEFAULT_ORDERS, PRESET_ORDERS, PreferenceConfig

    d = PreferenceConfig()
    assert d.order_for("topic") == DEFAULT_ORDERS["topic"]
    assert d.order_for("method")[0] == "cited"
    assert d.order_for("fact")[0] == "recent"
    assert (
        PreferenceConfig(preset="recent_top").order_for("method")
        == PRESET_ORDERS["recent_top"]
    )
    custom = PreferenceConfig(preset="custom", order=["recent", "recent", "ccf_a"])
    assert custom.order_for("topic") == ("recent", "ccf_a")


def test_preference_bonus_reorders_the_final_ranking():
    from citescout.agent.tools import Candidate
    from citescout.pipeline.rank import rank_candidates

    a = Candidate("p:1", P("old", year=2010), hybrid=0.5)
    b = Candidate("p:2", P("new", year=2010), hybrid=0.5)
    judged = [(a, J(a.paper, "supports")), (b, J(b.paper, "supports"))]
    w = RankingWeights()
    plain = rank_candidates(judged, w, 2026, {})
    liked = rank_candidates(judged, w, 2026, {}, {"p:2": 0.5})
    assert [c.node for c, _, _ in plain] == ["p:1", "p:2"]  # tie: node order
    assert [c.node for c, _, _ in liked] == ["p:2", "p:1"]
    assert liked[0][2].preference == 0.5
