import asyncio
from datetime import date

import pytest
from fakes import FakeEmbedder, FakeLLM

from citescout.agent.tools import Candidate, CandidateBoard, Toolbox
from citescout.config import AblationConfig
from citescout.evaluation.fabrication import Proposed, _Proposals
from citescout.index import SearchFilters
from citescout.index.db import connect, title_key
from citescout.index.fts import build_fts
from citescout.index.search import LocalIndex
from citescout.index.vectors import embed_papers
from citescout.models import Paper

SRC = "Bodega: Serving Linearizable Reads Locally from Anywhere at Anytime"
TWIN = SRC + " via Roster Leases"
OTHER = "Bodega Pastry Ordering and Delivery Scheduling for Bakeries"
AID = "2509.17285"


@pytest.fixture
def tier_index(tmp_path):
    db = connect(tmp_path / "t.sqlite")
    rows = [
        (1, "k1", SRC, "2025-06-01", 2025, "ccf", 1, None, None),
        (2, f"arxiv:{AID}", TWIN, "2025-05-01", 2025, "preprint", 0, AID, None),
        (3, "arxiv:2601.00001", OTHER, "2026-03-01", 2026, "preprint", 0, None, None),
    ]
    for i, key, title, pd, yr, tier, mt, aid, doi in rows:
        db.execute(
            "INSERT INTO papers (id, dblp_key, title, norm_title, abstract, pub_date,"
            " year, tier, main_track, non_paper, arxiv_id)"
            " VALUES (?,?,?,?,?,?,?,?,?,0,?)",
            (
                i,
                key,
                title,
                title_key(title),
                f"{title} linearizable reads",
                pd,
                yr,
                tier,
                mt,
                aid,
            ),
        )
        if tier == "preprint":
            db.execute(
                "UPDATE papers SET kind='preprint', type='preprint',"
                " venue_abbr='arXiv' WHERE id=?",
                (i,),
            )
    db.commit()
    build_fts(db, ["preprint"])
    vdir = tmp_path / "vec"
    asyncio.run(embed_papers(db, FakeEmbedder(), vdir, extra_tiers=["preprint"]))
    db.close()
    idx = LocalIndex(tmp_path / "t.sqlite", vdir, extra_tiers=["preprint"])
    yield idx
    idx.close()


def _tb(idx, **kw):
    kw.setdefault("ablation", AblationConfig(use_suggest=True))
    return Toolbox(idx, FakeEmbedder(), [], board=CandidateBoard(50), **kw)


def _nodes(res):
    return {c.node for c in res.candidates}


async def test_preprint_visible_without_exclusion(tier_index):
    res = await _tb(tier_index).search_index("linearizable reads roster leases", k=10)
    assert "p:2" in _nodes(res)


async def test_preprint_twin_excluded_by_title_key(tier_index):
    # the twin's title key equals the source's: exact
    tb = _tb(tier_index, exclude_keys={title_key(TWIN)})
    res = await tb.search_index("linearizable reads roster leases", k=10)
    assert "p:2" not in _nodes(res)
    llm = FakeLLM(
        lambda s, u, sch: _Proposals(papers=[Proposed(title=TWIN, year=2025)])
    )
    res = await tb.suggest_papers("claim", None, llm)
    assert "p:2" not in _nodes(res)


async def test_preprint_excluded_by_arxiv_key(tier_index):
    tb = _tb(tier_index, exclude_keys={f"arxiv:{AID}"})
    res = await tb.search_index("linearizable reads roster leases", k=10)
    assert "p:2" not in _nodes(res) and "p:1" in _nodes(res)
    llm = FakeLLM(
        lambda s, u, sch: _Proposals(papers=[Proposed(title=TWIN, year=2025)])
    )
    assert "p:2" not in _nodes(await tb.suggest_papers("claim", None, llm))


async def test_preprint_twin_with_variant_title_excluded(tier_index):
    # preprint title extends the excluded paper's title
    tb = _tb(tier_index, exclude_keys={title_key(SRC)})
    res = await tb.search_index("linearizable reads roster leases", k=10)
    assert "p:2" not in _nodes(res)


async def test_unrelated_title_sharing_prefix_not_excluded(tier_index):
    tb = _tb(tier_index, exclude_keys={title_key(SRC), "10.1/x", "arxiv:0000.0000"})
    res = await tb.search_index("bodega pastry bakeries", k=10)
    assert "p:3" in _nodes(res)
    short = Toolbox(None, FakeEmbedder(), [], exclude_keys={title_key("Bodega")})
    c = Candidate(node="w:1", paper=Paper(title="Bodega Pastry Ordering"))
    assert not short._excluded(c)


async def test_preprint_after_cutoff_filtered(tier_index):
    tb = _tb(tier_index, filters=SearchFilters(published_before=date(2025, 5, 15)))
    nodes = _nodes(await tb.search_index("bodega linearizable reads pastry", k=10))
    assert "p:2" in nodes  # 2025-05-01 is before the cutoff
    assert "p:1" not in nodes and "p:3" not in nodes  # 2025-06-01, 2026-03-01
    tb2 = _tb(tier_index, filters=SearchFilters(published_before=date(2025, 4, 1)))
    assert _nodes(await tb2.search_index("bodega linearizable reads", k=10)) == set()


async def test_ccf_variant_title_not_excluded(tier_index):
    # a CCF row with a variant title (e.g. an extended version) is kept
    tb = _tb(tier_index, exclude_keys={title_key(SRC)})
    ccf = Candidate(
        node="p:9", paper=Paper(title=TWIN, venue="SOSP", venue_kind="conference")
    )
    pre = Candidate(node="p:8", paper=Paper(title=TWIN, venue_kind="preprint"))
    assert not tb._excluded(ccf) and tb._excluded(pre)


async def test_arxiv_key_ignores_version_suffix():
    tb = Toolbox(None, FakeEmbedder(), [], exclude_keys={"arxiv:2509.17285v2"})
    c = Candidate(node="w:1", paper=Paper(title="Other", arxiv_id="2509.17285v1"))
    assert tb._excluded(c)


# --- W1: effective tiers per call (ablation), not frozen in LocalIndex ---------------


def _analysis_llm(queries):
    from citescout.pipeline.claims import _AnalysisResponse

    def handler(system, user, schema):
        if schema is _Proposals:
            return _Proposals(papers=[])
        return _AnalysisResponse(
            kind="topic",
            confidence=0.9,
            aspects=["reads"],
            queries=list(queries),
            hypothetical_abstract="roster leases",
            topic="",
            synonyms=[],
        )

    return FakeLLM(handler)


def _deps(index, queries=("roster leases",)):
    from fakes import FakeRecords, FakeReranker, quoting_judge

    from citescout.pipeline.run import Deps

    rec = FakeRecords([])
    return Deps(
        sources=[],
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=rec,
        fast_llm=_analysis_llm(queries),
        judge_llm=quoting_judge(),
        embedder=FakeEmbedder(),
        index=index,
        reranker=FakeReranker(),
    )


async def test_make_find_ccfonly_preset_hides_preprints(tier_index):
    from citescout.config import Settings
    from citescout.evaluation.items import EvalItem, TruthRef
    from citescout.evaluation.runner import make_find

    find = make_find(Settings(), _deps(tier_index))
    item = EvalItem(
        id="w1",
        kind="topic",
        text="roster leases",
        truth=[TruthRef(key="k", title="K")],
    )

    def ids(res):
        return {r.paper.index_id for c in res for r in c.recommendations}

    assert 2 in ids(await find(item, "A6-pipeline"))
    assert 2 not in ids(await find(item, "A6-ccfonly"))


async def test_hybrid_search_tiers_per_call_and_mask_cache(tier_index):
    q = "linearizable reads roster leases"
    vec = (await FakeEmbedder().embed([q]))[0]
    on = {h.node for h in tier_index.hybrid_search(q, vec, 10)}
    off = {h.node for h in tier_index.hybrid_search(q, vec, 10, extra_tiers=())}
    assert "p:2" in on and "p:2" not in off
    # vectors only (no FTS words): the cached mask must not leak across tier sets
    vq = (await FakeEmbedder().embed(["roster leases"]))[0]
    tier_index.has_fts = False
    try:
        first = {h.node for h in tier_index.hybrid_search("", vq, 10)}
        second = {h.node for h in tier_index.hybrid_search("", vq, 10, extra_tiers=())}
    finally:
        tier_index.has_fts = True
    assert "p:2" in first and "p:2" not in second


async def test_toolbox_tiers_follow_ablation(tier_index):
    off = _tb(
        tier_index, ablation=AblationConfig(use_suggest=True, use_extra_tiers=False)
    )
    on = _tb(tier_index)
    q = "linearizable reads roster leases"
    assert "p:2" in _nodes(await on.search_index(q, k=10))
    assert "p:2" not in _nodes(await off.search_index(q, k=10))
    llm = FakeLLM(
        lambda s, u, sch: _Proposals(papers=[Proposed(title=TWIN, year=2025)])
    )
    assert "p:2" in _nodes(await on.suggest_papers("claim", None, llm))
    assert "p:2" not in _nodes(await off.suggest_papers("claim", None, llm))


# --- W3: suggest matches among the searchable rows first ------------------------------

CCF_T = "Serving Linearizable Reads Locally from Anywhere at Anytime with Roster Leases"
PRE_T = "Serving Linearizable Reads Locally from Anywhere"
PROPOSED = "Serving Linearizable Reads Locally from Anywhere at Anytime"


@pytest.fixture
def shadow_index(tmp_path):
    db = connect(tmp_path / "s.sqlite")
    for i, title, tier, mt in (
        (1, CCF_T, "ccf", 1),
        (2, PRE_T, "preprint", 0),
    ):
        db.execute(
            "INSERT INTO papers (id, dblp_key, title, norm_title, year, tier,"
            " main_track, non_paper, kind) VALUES (?,?,?,?,2024,?,?,0,?)",
            (
                i,
                f"k{i}",
                title,
                title_key(title),
                tier,
                mt,
                "preprint" if tier == "preprint" else "conference",
            ),
        )
    db.commit()
    db.close()
    idx = LocalIndex(tmp_path / "s.sqlite", None, extra_tiers=["preprint"])
    yield idx
    idx.close()


@pytest.mark.parametrize("tiers_on", [True, False])
async def test_suggest_prefers_searchable_ccf_row_over_preprint(shadow_index, tiers_on):
    tb = _tb(
        shadow_index,
        ablation=AblationConfig(use_suggest=True, use_extra_tiers=tiers_on),
    )
    llm = FakeLLM(
        lambda s, u, sch: _Proposals(papers=[Proposed(title=PROPOSED, year=2024)])
    )
    assert _nodes(await tb.suggest_papers("claim", None, llm)) == {"p:1"}


def test_unscoped_matcher_still_sees_preprints(shadow_index):
    m = shadow_index.match_title(PRE_T, 2024, [])
    assert m is not None and m.node == "p:2"
    s = shadow_index.match_searchable(PRE_T, 2024, [], extra_tiers=())
    assert s is not None and s.node == "p:1"  # p:1 extends the title (fuzzy)


# --- W6: leak counters know arXiv keys, the arXiv DOI and preprint twins --------------


def test_excluded_leaks_counts_arxiv_and_preprint_twins():
    from citescout.evaluation.items import EvalItem, TruthRef
    from citescout.evaluation.runner import excluded_leaks
    from citescout.evaluation.score import RecRow, rec_row
    from citescout.models import Recommendation, ScoreBreakdown

    item = EvalItem(
        id="i",
        kind="paper",
        text="t",
        truth=[TruthRef(key="k", title="K")],
        exclude_keys=[f"arxiv:{AID}", title_key(SRC)],
    )

    def rec(paper):
        return rec_row(
            Recommendation(
                paper=paper,
                cite_key="c",
                bibtex="",
                verdict="supports",
                reason="",
                evidence="",
                depth="title",
                score=ScoreBreakdown(
                    recency=0,
                    venue_kind=0,
                    ccf_tier=0,
                    citations=0,
                    local_citations=0,
                    total=0,
                ),
            )
        )

    leaks = [
        RecRow(doi=f"10.48550/arxiv.{AID}", key="a", title="A", verdict="v"),
        rec(Paper(title="B", arxiv_id=f"{AID}v2", venue="SOSP")),
        rec(Paper(title=TWIN, venue="arXiv", venue_kind="preprint")),
    ]
    fine = [
        rec(Paper(title=TWIN, venue="SOSP", venue_kind="conference")),
        RecRow(doi="10.48550/arxiv.2601.00001", key="o", title=OTHER, verdict="v"),
    ]
    assert excluded_leaks(item, leaks) == 3
    assert excluded_leaks(item, fine) == 0


def test_web_mode_exclusion_knows_arxiv_keys_and_preprint_twins():
    from citescout.pipeline.run import _excluded

    keys = frozenset({f"arxiv:{AID}", title_key(SRC)})
    assert _excluded(Paper(title="Other", arxiv_id=AID), keys)
    assert _excluded(Paper(title="Other", doi=f"10.48550/arxiv.{AID}"), keys)
    assert _excluded(Paper(title=TWIN, venue="arXiv"), keys)
    assert not _excluded(Paper(title=TWIN, venue="SOSP"), keys)
