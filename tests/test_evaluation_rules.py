"""Evaluation rules (I5): the paper under evaluation is excluded in every mode, and a
publication cutoff disables whole-graph in-field counts in ranking."""

import json
from datetime import date

import pytest
from fakes import (
    FakeEmbedder,
    FakeLLM,
    FakeRecords,
    FakeReranker,
    FakeSource,
    quoting_judge,
)

from citescout.agent.crawler import Action
from citescout.agent.selfcheck import SelfCheck
from citescout.config import Settings
from citescout.index.db import title_key
from citescout.models import Paper, QueryPlan
from citescout.pipeline.claims import _AnalysisResponse, _ClaimItem, _ClaimsResponse
from citescout.pipeline.run import Deps, find_citations
from citescout.trace import write_trace

TEXT = "Page replacement caching policies decide what to evict."
BELADY = Paper(
    title="Belady OPT",
    year=1966,
    venue="IBM Sys J",
    doi="10.1/b",
    openalex_id="W9",
    abstract="optimal replacement policy for paging",
    source="external",
)
CUTOFF_NOTE = "citations counted as of the cutoff"


def fast_llm() -> FakeLLM:
    actions = iter(
        [
            json.dumps({"tool": "search_index", "args": {"query": "page replacement"}}),
            json.dumps(
                {"tool": "co_cited", "args": {"nodes": ["p:1", "p:2", "p:3", "p:4"]}}
            ),
        ]
    )

    def handler(system, user, schema):
        if schema is _ClaimsResponse:
            return _ClaimsResponse(claims=[_ClaimItem(text=TEXT, kind="topic")])
        if schema is _AnalysisResponse:
            return _AnalysisResponse(
                kind="topic",
                confidence=0.9,
                aspects=["caching"],
                queries=["page replacement caching"],
                hypothetical_abstract="We study page replacement caching.",
            )
        if schema is Action:
            return next(actions, json.dumps({"tool": "stop", "args": {}}))
        if schema is SelfCheck:
            return SelfCheck()
        assert schema is QueryPlan
        return QueryPlan(queries=["page replacement caching"], hypothetical_abstract="")

    return FakeLLM(handler)


def deps_for(index, web=()) -> Deps:
    rec = FakeRecords([BELADY, *web])
    return Deps(
        sources=[FakeSource("fake", {"page replacement caching": list(web)})],
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=rec,
        fast_llm=fast_llm(),
        judge_llm=quoting_judge(),
        embedder=FakeEmbedder(),
        index=index,
        reranker=FakeReranker(),
    )


def titles(results) -> set[str]:
    return {r.paper.title for res in results for r in res.recommendations}


@pytest.mark.parametrize("mode", ["pipeline", "agent"])
async def test_exclusions_reach_the_toolbox(tiny_index, mode):
    settings = Settings(k=20)
    base = await find_citations(TEXT, deps_for(tiny_index), settings, mode=mode)
    assert {"page replacement caching", "Belady OPT"} <= titles(base)
    res = await find_citations(
        TEXT,
        deps_for(tiny_index),
        settings,
        mode=mode,
        exclude={"p:1"},
        exclude_keys={title_key("Belady OPT")},
    )
    assert titles(res)
    assert not {"page replacement caching", "Belady OPT"} & titles(res)


async def test_exclude_keys_in_web_mode():
    papers = [
        Paper(
            title=f"Page replacement caching study {i}",
            authors=["Ann Author"],
            year=2020,
            doi=f"10.1/w{i}",
            abstract="A study of page replacement caching policies.",
        )
        for i in (1, 2)
    ]
    base = await find_citations(TEXT, deps_for(None, papers), Settings(), mode="web")
    assert titles(base) == {p.title for p in papers}
    res = await find_citations(
        TEXT,
        deps_for(None, papers),
        Settings(),
        mode="web",
        exclude_keys={"10.1/w1", title_key(papers[1].title)},
    )
    assert titles(res) == set()


@pytest.mark.parametrize("mode", ["pipeline", "agent"])
async def test_cutoff_counts_in_field_as_of_cutoff(tiny_index, mode, tmp_path):
    settings = Settings(k=20)
    open_ = await find_citations(TEXT, deps_for(tiny_index), settings, mode=mode)
    assert any(r.score.in_field > 0 for r in open_[0].recommendations)
    assert CUTOFF_NOTE not in open_[0].trace.notes
    cut = await find_citations(
        TEXT, deps_for(tiny_index), settings, date(2030, 1, 1), mode=mode
    )
    assert cut[0].recommendations
    assert any(r.score.in_field > 0 for r in cut[0].recommendations)
    assert CUTOFF_NOTE in cut[0].trace.notes
    write_trace(cut, tmp_path / "t.md")
    assert f"- notes: {CUTOFF_NOTE}" in (tmp_path / "t.md").read_text()


CITATIONS_NOTE = CUTOFF_NOTE


@pytest.mark.parametrize("mode", ["pipeline", "agent"])
async def test_cutoff_disables_citation_counts(tiny_index, mode):
    settings = Settings(k=20)
    open_ = await find_citations(TEXT, deps_for(tiny_index), settings, mode=mode)
    assert any(r.score.citations > 0 for r in open_[0].recommendations)
    assert CITATIONS_NOTE not in open_[0].trace.notes
    cut = await find_citations(
        TEXT, deps_for(tiny_index), settings, date(2030, 1, 1), mode=mode
    )
    assert cut[0].recommendations
    assert all(r.score.citations == 0 for r in cut[0].recommendations)
    assert CITATIONS_NOTE in cut[0].trace.notes


async def test_cutoff_disables_citation_counts_in_web_mode():
    papers = [
        Paper(
            title=f"Page replacement caching study {i}",
            authors=["Ann Author"],
            year=2020,
            doi=f"10.1/w{i}",
            abstract="A study of page replacement caching policies.",
            citation_count=10 * i,
        )
        for i in (1, 2)
    ]
    open_ = await find_citations(TEXT, deps_for(None, papers), Settings(), mode="web")
    assert any(r.score.citations > 0 for r in open_[0].recommendations)
    cut = await find_citations(
        TEXT, deps_for(None, papers), Settings(), date(2030, 1, 1), mode="web"
    )
    assert cut[0].recommendations
    assert all(r.score.citations == 0 for r in cut[0].recommendations)
    assert CITATIONS_NOTE in cut[0].trace.notes


async def test_this_year_reaches_local_ranking(tiny_index):
    from citescout.models import Claim
    from citescout.pipeline.local import find_for_claim_local

    claim = Claim(id="c1", text=TEXT, kind="topic")
    old = await find_for_claim_local(
        claim, deps_for(tiny_index), Settings(k=20), date(2030, 1, 1), this_year=2021
    )
    new = await find_for_claim_local(
        claim, deps_for(tiny_index), Settings(k=20), date(2030, 1, 1), this_year=2100
    )
    rec_old = {r.paper.title: r.score.recency for r in old.recommendations}
    rec_new = {r.paper.title: r.score.recency for r in new.recommendations}
    common = rec_old.keys() & rec_new.keys()
    assert common and all(rec_old[t] > rec_new[t] for t in common if t != "Belady OPT")
