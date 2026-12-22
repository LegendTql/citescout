"""Evidence invariant (all modes): every recommendation's evidence is a verbatim span
of its returned paper's title (depth "title") or abstract (depth "abstract")."""

import json

import pytest
from fakes import (
    FakeEmbedder,
    FakeLLM,
    FakeRecords,
    FakeReranker,
    FakeSource,
    quoting_judge,
)

import citescout.pipeline.local as local_mod
import citescout.pipeline.run as run_mod
from citescout.agent.crawler import Action
from citescout.agent.run import find_for_claim_agent
from citescout.agent.selfcheck import SelfCheck
from citescout.config import Settings
from citescout.models import Claim, ClaimResult, Paper, QueryPlan
from citescout.pipeline.claims import _AnalysisResponse
from citescout.pipeline.gate import GateOutcome, confirm_evidence
from citescout.pipeline.local import find_for_claim_local
from citescout.pipeline.relevance import _find_span
from citescout.pipeline.run import Deps, find_for_claim

QUERY = "cache admission policy"
CLAIM = Claim(
    id="c1", text="Cache admission policies filter one-hit wonders.", kind="topic"
)

# Judged on its title only (no abstract); the authoritative record has the main title.
TINYLFU = Paper(
    title="TinyLFU: A Highly Efficient Cache Admission Policy",
    authors=["Gil Einziger"],
    year=2017,
    doi="10.1/tlfu",
    venue="ToS",
    venue_kind="journal",
)
TINYLFU_RECORD = TINYLFU.model_copy(update={"title": "TinyLFU"})

# Fuzzy-matches its record (same work), but the record's title does not contain the
# candidate's title nor the other way round: the title evidence cannot be kept.
FLASH = Paper(
    title="Efficient Garbage-Collection on Flash Storage Devices",
    authors=["Ann Author"],
    year=2019,
    doi="10.1/flash",
    venue="FAST",
    venue_kind="conference",
)
FLASH_RECORD = FLASH.model_copy(
    update={"title": "Efficient Garbage Collection for Flash Storage Devices"}
)


def _analysis_or_action(actions):
    acts = iter(actions)

    def handler(system, user, schema):
        if schema is _AnalysisResponse:
            return _AnalysisResponse(
                kind="topic",
                confidence=0.9,
                aspects=["cache admission"],
                queries=[QUERY],
                hypothetical_abstract="",
            )
        if schema is Action:
            return next(acts, json.dumps({"tool": "stop", "args": {}}))
        if schema is SelfCheck:
            return SelfCheck()
        assert schema is QueryPlan
        return QueryPlan(queries=[QUERY], hypothetical_abstract="")

    return FakeLLM(handler)


def _deps(web: list[Paper], records: list[Paper]) -> Deps:
    rec = FakeRecords(records)
    return Deps(
        sources=[FakeSource("fake", {QUERY: web})],
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=rec,
        fast_llm=_analysis_or_action(
            [json.dumps({"tool": "web_search", "args": {"query": QUERY}})]
        ),
        judge_llm=quoting_judge(),
        embedder=FakeEmbedder(),
        index=None,
        reranker=FakeReranker(),
    )


async def _run(mode: str, deps: Deps) -> ClaimResult:
    fn = {
        "web": find_for_claim,
        "pipeline": find_for_claim_local,
        "agent": find_for_claim_agent,
    }[mode]
    return await fn(CLAIM, deps, Settings(), this_year=2026)


def assert_invariant(res: ClaimResult) -> None:
    for r in res.recommendations:
        text = r.paper.title if r.depth == "title" else r.paper.abstract
        assert r.evidence and text, r
        assert _find_span(r.evidence, text) is not None, (r.evidence, text)


@pytest.mark.parametrize("mode", ["pipeline", "agent"])
async def test_title_evidence_keeps_longer_candidate_title(mode):
    res = await _run(mode, _deps([TINYLFU], [TINYLFU_RECORD]))
    assert_invariant(res)
    [rec] = res.recommendations
    assert rec.depth == "title"
    assert rec.paper.title == TINYLFU.title  # contains the record's main title
    assert rec.paper.doi == "10.1/tlfu"


@pytest.mark.parametrize("mode", ["pipeline", "agent"])
async def test_title_evidence_missing_from_record_is_dropped(mode):
    res = await _run(mode, _deps([FLASH], [FLASH_RECORD]))
    assert_invariant(res)
    assert res.recommendations == []
    assert any(
        d.startswith(FLASH.key) and "evidence" in d for d in res.trace.dropped_by_gate
    )


@pytest.mark.parametrize("mode", ["web", "pipeline", "agent"])
async def test_abstract_evidence_missing_after_gate_is_dropped(mode, monkeypatch):
    """A gate that hands back another abstract: the judged evidence is not in it."""
    paper = TINYLFU.model_copy(
        update={"abstract": "TinyLFU filters one-hit wonders from the cache."}
    )

    async def gate(p, **kw):
        return GateOutcome(
            status="verified",
            paper=p.model_copy(update={"abstract": "An unrelated abstract text."}),
        )

    monkeypatch.setattr(run_mod, "check_existence", gate)
    monkeypatch.setattr(local_mod, "check_existence", gate)
    res = await _run(mode, _deps([paper], [paper]))
    assert_invariant(res)
    assert res.recommendations == []
    assert any("evidence" in d for d in res.trace.dropped_by_gate)


@pytest.mark.parametrize("mode", ["web", "pipeline", "agent"])
async def test_invariant_holds_in_every_mode(mode):
    with_abstract = Paper(
        title="Window TinyLFU cache admission policy",
        authors=["Gil Einziger"],
        year=2018,
        doi="10.1/wtlfu",
        abstract="We present a cache admission policy that filters one-hit wonders.",
        venue="ToS",
        venue_kind="journal",
    )
    papers = [with_abstract, TINYLFU, FLASH]
    res = await _run(mode, _deps(papers, [with_abstract, TINYLFU_RECORD, FLASH_RECORD]))
    assert res.recommendations
    assert_invariant(res)


def test_confirm_evidence_rules():
    ev = "A Highly Efficient Cache Admission Policy"
    kept = confirm_evidence(ev, "title", TINYLFU, TINYLFU_RECORD)
    assert kept is not None and kept[0].title == TINYLFU.title and kept[1] == ev
    # evidence already in the verified title: the verified paper comes back unchanged
    full = TINYLFU.model_copy()
    same = confirm_evidence(ev, "title", TINYLFU, full)
    assert same is not None and same[0] is full
    # one word without a digit is never evidence
    assert confirm_evidence("TinyLFU", "title", TINYLFU, TINYLFU_RECORD) is None
    rec = TINYLFU_RECORD.model_copy(update={"abstract": "It filters ONE-HIT  wonders."})
    out = confirm_evidence("filters one-hit wonders", "abstract", rec, rec)
    assert out is not None and out[0] is rec and out[1] == "filters ONE-HIT  wonders"
    assert confirm_evidence(FLASH.title, "title", FLASH, FLASH_RECORD) is None
