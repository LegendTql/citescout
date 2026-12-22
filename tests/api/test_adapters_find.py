import json

import pytest
from test_cli import TEXT, fake_deps, restore_logging  # noqa: F401
from typer.testing import CliRunner

from citescout import cli
from citescout.api.adapters import candidate, find_result
from citescout.api.schema import Evidence, FindResult
from citescout.models import (
    Claim,
    ClaimResult,
    ClaimTrace,
    Paper,
    Recommendation,
    ScoreBreakdown,
)

runner = CliRunner()


def rec(paper, verdict="supports", evidence="q", depth="abstract", cite_key="k1"):
    return Recommendation(
        paper=paper,
        cite_key=cite_key,
        bibtex="@article{k1}",
        verdict=verdict,
        reason="r",
        evidence=evidence,
        depth=depth,
        score=ScoreBreakdown(
            recency=0,
            venue_kind=0,
            ccf_tier=0,
            citations=0,
            local_citations=0,
            total=0.5,
        ),
    )


def claim_result(text, kind, recs, degraded=()):
    return ClaimResult(
        claim=Claim(id="c1", text=text, kind=kind),
        recommendations=recs,
        cite_command="\\cite{k1}" if recs else "",
        trace=ClaimTrace(degraded_sources=list(degraded)),
    )


P = Paper(title="T", doi="10.1/x", venue="SOSP", year=2023)


def test_one_slot_per_claim_with_span():
    text = "Caches matter. LRU is a classic policy for page replacement."
    res = find_result(
        text,
        [claim_result("LRU is a classic policy", "method", [rec(P)])],
        k=5,
        tokens=10,
        seconds=1.0,
    )
    (slot,) = res.slots
    assert slot.kind == "technique" and slot.anchor_text == "LRU is a classic policy"
    assert text[slot.span[0] : slot.span[1]] == "LRU is a classic policy"
    assert slot.need_min == 1 and slot.need_max == 5 and slot.status == "found"
    assert res.cite_command == "\\cite{k1}" and res.cost.tokens == 10


def test_anchor_not_found_falls_back_to_whole_text():
    text = "Caches matter. LRU is a classic policy."
    res = find_result(
        text,
        [claim_result("Least recently used evicts old pages", "topic", [rec(P)])],
        k=5,
        tokens=0,
        seconds=0,
    )
    (slot,) = res.slots
    assert slot.span == (0, len(text)) and slot.anchor_text == text


def test_whitespace_case_insensitive_anchor():
    text = "Caches matter.  lru is   a classic policy."
    res = find_result(
        text,
        [claim_result("LRU is a classic policy", "fact", [rec(P)])],
        k=5,
        tokens=0,
        seconds=0,
    )
    (slot,) = res.slots
    assert text[slot.span[0] : slot.span[1]] == slot.anchor_text
    assert slot.anchor_text == "lru is   a classic policy"


def test_zero_claims_zero_slots():
    assert find_result("Hello.", [], k=5, tokens=0, seconds=0).slots == []


def test_claim_without_recommendations_is_none_found():
    res = find_result(
        "Hello there.",
        [claim_result("Hello there", "topic", [])],
        k=5,
        tokens=0,
        seconds=0,
    )
    (slot,) = res.slots
    assert slot.status == "none_found" and slot.candidates == []
    assert res.cite_command == ""


def test_candidates_limited_to_k():
    recs = [rec(Paper(title=f"T{i}", doi=f"10.1/{i}")) for i in range(4)]
    res = find_result(
        "Hello there.",
        [claim_result("Hello there", "topic", recs)],
        k=2,
        tokens=0,
        seconds=0,
    )
    assert len(res.slots[0].candidates) == 2


def test_degraded_is_sorted_union():
    crs = [
        claim_result("a b", "topic", [], degraded=["s2", "dblp"]),
        claim_result("c d", "topic", [], degraded=["dblp", "arxiv"]),
    ]
    res = find_result("a b c d", crs, k=5, tokens=0, seconds=0)
    assert res.degraded == ["arxiv", "dblp", "s2"]


def test_candidate_fields():
    c = candidate(rec(P, "partial", "a quote", "abstract"))
    assert c.verdict == "weak"
    assert c.evidence == Evidence(
        quote="a quote", where="abstract", url="https://doi.org/10.1/x"
    )
    assert c.tier == "ccf" and c.ccf_tier == "A" and c.key == "doi:10.1/x"
    assert c.cite_key == "k1" and c.score == 0.5 and c.existing_bib_key is None


def test_candidate_url_fallbacks():
    assert (
        candidate(rec(Paper(title="T", arxiv_id="2101.00001"))).url
        == "https://arxiv.org/abs/2101.00001"
    )
    assert (
        candidate(rec(Paper(title="T", dblp_key="conf/sosp/X23"))).url
        == "https://dblp.org/rec/conf/sosp/X23"
    )
    assert candidate(rec(Paper(title="T"))).url is None


def test_candidate_tier_preprint_workshop_external():
    pre = Paper(title="T", venue_kind="preprint", arxiv_id="1")
    ws = Paper(title="T", venue_kind="workshop", venue="HotOS Workshop")
    ext = Paper(title="T", venue="Some Journal", source="web")
    assert candidate(rec(pre)).tier == "preprint"
    assert candidate(rec(ws)).tier == "workshop"
    assert candidate(rec(ext)).tier == "external"
    assert candidate(rec(ext)).ccf_tier is None


def test_existing_bib_key_from_entries():
    entries = {"lru93": {"title": "T", "doi": ""}}
    c = candidate(rec(Paper(title="T", doi="10.9/y")), entries)
    assert c.existing_bib_key == "lru93"


def test_astral_chars_span():
    text = "Latency is 5 𝜇s per op. LRU-K improves hit ratio."
    res = find_result(
        text,
        [claim_result("LRU-K improves hit ratio", "fact", [rec(P)])],
        k=5,
        tokens=0,
        seconds=0,
    )
    (slot,) = res.slots
    assert text[slot.span[0] : slot.span[1]] == "LRU-K improves hit ratio"


def test_cli_find_json_is_v1(fake_deps):  # noqa: F811
    r = runner.invoke(cli.app, ["find", "--json", "--mode", "pipeline", TEXT])
    assert r.exit_code == 0, r.output
    res = FindResult.model_validate_json(r.stdout)
    assert res.sentence == TEXT and res.schema_version == "1"


def test_cli_schema_command():
    r = runner.invoke(cli.app, ["schema"])
    assert r.exit_code == 0, r.output
    assert "FindResult" in json.loads(r.stdout)["$defs"]


@pytest.mark.asyncio
async def test_run_find_uses_k_and_mode(monkeypatch):
    from citescout.api import service
    from citescout.api.schema import FindRequest
    from citescout.config import Settings

    seen = {}

    async def fake(text, deps, settings, mode):
        seen.update(k=settings.k, mode=mode)
        return []

    monkeypatch.setattr(service, "find_citations", fake)
    res = await service.run_find(
        FindRequest(sentence="Hello.", k=3, mode="agent"), None, Settings()
    )
    assert seen == {"k": 3, "mode": "agent"} and res.slots == []


def test_unknown_claim_kind_maps_to_claim():
    cr = claim_result("Hello there", "topic", [])
    cr.claim.kind = "weird"  # no validation on assignment
    res = find_result("Hello there.", [cr], k=5, tokens=0, seconds=0)
    assert res.slots[0].kind == "claim"
