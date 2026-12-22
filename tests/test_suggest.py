from datetime import date

from fakes import FakeEmbedder, FakeLLM

from citescout.agent.tools import CandidateBoard, Toolbox
from citescout.config import AblationConfig
from citescout.evaluation.fabrication import Proposed, _Proposals
from citescout.index import SearchFilters
from citescout.index.db import title_key
from citescout.llm import LLMOutputError
from citescout.models import ClaimAnalysis
from citescout.pipeline.suggest import propose


def _llm(*papers):
    return FakeLLM(lambda s, u, sch: _Proposals(papers=list(papers)))


def _tb(idx, **kw):
    kw.setdefault("ablation", AblationConfig(use_suggest=True))
    return Toolbox(idx, FakeEmbedder(), [], board=CandidateBoard(50), **kw)


async def test_suggest_admits_only_index_matches(tiny_index):
    llm = _llm(
        Proposed(title="Page Replacement Caching", year=2020),
        Proposed(title="the page replacement caching.", year=2021),  # article/punct
        Proposed(title="Virtual Memory Paging Systems Revisited Deeply", year=2020),
        Proposed(title="A Completely Invented Paper About Dragons", year=2020),
    )
    res = await _tb(tiny_index).suggest_papers("claim", None, llm)
    nodes = {c.node for c in res.candidates}
    assert "p:1" in nodes
    assert all("suggest" in c.found_by for c in res.candidates)
    import json

    stats = json.loads(res.note)
    assert stats["proposed"] == 4 and stats["dropped"] >= 1
    assert stats["matched"] == len(res.candidates)


async def test_suggest_respects_exclusions_and_cutoff(tiny_index):
    llm = _llm(
        Proposed(title="page replacement caching", year=2020),
        Proposed(title="virtual memory paging", year=2020),
        Proposed(title="file system journaling", year=2020),
    )
    tb = _tb(
        tiny_index,
        exclude={"p:1"},
        filters=SearchFilters(published_before=date(2020, 1, 1)),
    )
    res = await tb.suggest_papers("claim", None, llm)
    assert res.candidates == []  # p:1 excluded, others are 2020 (not before)
    import json

    assert json.loads(res.note)["dropped"] == 3
    tb2 = _tb(tiny_index, filters=SearchFilters(published_before=date(2021, 1, 1)))
    res2 = await tb2.suggest_papers("claim", None, llm)
    assert len(res2.candidates) == 3


async def test_suggest_external_cutoff(tiny_index):
    llm = _llm(Proposed(title="Belady OPT", year=1966))
    res = await _tb(tiny_index).suggest_papers("c", None, llm)
    assert [c.node for c in res.candidates] == ["x:W9"]
    tb = _tb(tiny_index, filters=SearchFilters(published_before=date(1966, 6, 1)))
    assert (await tb.suggest_papers("c", None, llm)).candidates == []


async def test_suggest_llm_failure_degrades(tiny_index):
    def boom(s, u, sch):
        raise LLMOutputError("bad")

    tb = _tb(tiny_index)
    res = await tb.suggest_papers("claim", None, FakeLLM(boom))
    assert res.candidates == [] and "suggest" in tb.degraded and res.note


async def test_suggest_disabled_by_ablation(tiny_index):
    llm = _llm(Proposed(title="page replacement caching"))
    tb = _tb(tiny_index, ablation=AblationConfig(use_suggest=False))
    res = await tb.suggest_papers("claim", None, llm)
    assert res.candidates == [] and llm.calls == []


async def test_suggest_no_index():
    llm = _llm(Proposed(title="x"))
    tb = Toolbox(None, FakeEmbedder(), [])
    res = await tb.suggest_papers("claim", None, llm)
    assert res.candidates == [] and llm.calls == []


async def test_propose_prompt_includes_topic():
    llm = _llm()
    a = ClaimAnalysis(
        kind="topic",
        confidence=0.9,
        aspects=[],
        queries=[],
        hypothetical_abstract="",
        topic="cache eviction",
        synonyms=["replacement policy"],
    )
    await propose("claim text", a, llm, k=7)
    user = llm.calls[0][1]
    assert "cache eviction" in user and "replacement policy" in user and "7" in user


def test_match_title_locked_and_external_index_cached(tiny_index, monkeypatch):
    import citescout.index.search as search_mod
    from citescout.index.match import best_index_match

    built = []
    real = search_mod.external_index
    monkeypatch.setattr(
        search_mod, "external_index", lambda db: built.append(1) or real(db)
    )
    a = tiny_index.match_title("Belady OPT", 1966, [])
    b = tiny_index.match_title("page replacement caching", 2020, [])
    assert a == best_index_match(tiny_index.db, "Belady OPT", 1966, [])
    assert b.node == "p:1"
    assert len(built) == 1


def _add_row(idx, pid, title, main_track, tier, year=2019):
    import sqlite3

    path = idx.db.execute("PRAGMA database_list").fetchone()[2]
    w = sqlite3.connect(path)
    w.execute(
        "INSERT INTO papers (id, dblp_key, title, norm_title, year, main_track,"
        " non_paper, tier, kind) VALUES (?,?,?,?,?,?,0,?,?)",
        (pid, f"k{pid}", title, title_key(title), year, main_track, tier, tier),
    )
    w.commit()
    w.close()


_PRE = "Quokka Scheduling For Marsupial Clusters"


async def test_suggest_admits_preprint_when_enabled_under_cutoff(tiny_index):
    _add_row(tiny_index, 90, _PRE, 0, "preprint")
    tiny_index.extra_tiers = ("workshop", "preprint")
    llm = _llm(Proposed(title=_PRE, year=2019))
    tb = _tb(tiny_index, filters=SearchFilters(published_before=date(2021, 1, 1)))
    res = await tb.suggest_papers("c", None, llm)
    assert [c.node for c in res.candidates] == ["p:90"]


async def test_suggest_rejects_preprint_when_tiers_off(tiny_index):
    _add_row(tiny_index, 90, _PRE, 0, "preprint")
    llm = _llm(Proposed(title=_PRE, year=2019))
    for f in (None, SearchFilters(), SearchFilters(published_before=date(2021, 1, 1))):
        res = await _tb(tiny_index, filters=f).suggest_papers("c", None, llm)
        assert res.candidates == []


async def test_suggest_rejects_colocated_row_without_filters(tiny_index):
    _add_row(tiny_index, 91, _PRE, 0, None)
    tiny_index.extra_tiers = ("workshop", "preprint")
    llm = _llm(Proposed(title=_PRE, year=2019))
    for f in (None, SearchFilters()):
        res = await _tb(tiny_index, filters=f).suggest_papers("c", None, llm)
        assert res.candidates == []


async def test_suggest_dedupes_proposals_and_stats_identity(tiny_index):
    import json

    llm = _llm(
        Proposed(title="Page Replacement Caching", year=2020),
        Proposed(title="page replacement caching", year=2020),
        Proposed(title="Invented Thing About Nothing Real", year=2020),
        Proposed(title="Invented Thing About Nothing Real", year=2020),
    )
    res = await _tb(tiny_index).suggest_papers("c", None, llm)
    s = json.loads(res.note)
    assert s["proposed"] == 2
    assert s["proposed"] == s["matched"] + s["dropped"] + s["unverified"]


async def test_category_question_asks_for_classic_and_recent_papers():
    seen = []

    def handler(system, user, schema):
        seen.append(user)
        return _Proposals(papers=[])

    await propose("Microservice systems for analytics", None, FakeLLM(handler), 5, True)
    await propose("Caching helps.", None, FakeLLM(handler), 5)
    cat, claim = seen
    assert "represent this category of work" in cat and "last three years" in cat
    assert "Category: Microservice systems for analytics" in cat
    assert claim.startswith(
        "List up to 5 published papers that should be cited for this claim. "
        "Prefer influential and classic papers. Return JSON"
    )
    assert "Claim: Caching helps." in claim
