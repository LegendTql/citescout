import httpx
import openai
import pytest
from fakes import FakeLLM
from test_relevance import _fatal_errors, _transient_errors

from citescout.models import Claim, ClaimAnalysis, QueryPlan
from citescout.pipeline.claims import (
    _ClaimItem,
    _ClaimsResponse,
    analyze_claim,
    detect_claims,
    plan_queries,
)

TEXT = "Log-structured file systems improve write throughput. Reads are 3x slower."


async def test_detect_claims_drops_invented_text():
    llm = FakeLLM(
        lambda s, u, sch: _ClaimsResponse(
            claims=[
                _ClaimItem(
                    text="Log-structured file systems improve write throughput.",
                    kind="topic",
                ),
                _ClaimItem(text="Something the user never wrote.", kind="fact"),
            ]
        )
    )
    claims = await detect_claims(TEXT, llm)
    assert [c.id for c in claims] == ["c1"]
    assert claims[0].text == "Log-structured file systems improve write throughput."


async def test_detect_claims_matches_whitespace_case_insensitively():
    llm = FakeLLM(
        lambda s, u, sch: _ClaimsResponse(
            claims=[_ClaimItem(text="reads are  3x\nslower.", kind="fact")]
        )
    )
    claims = await detect_claims(TEXT, llm)
    assert len(claims) == 1 and claims[0].kind == "fact"
    assert claims[0].text == "Reads are 3x slower."  # original span, not the LLM string


async def test_detect_claims_fallback_single_claim():
    llm = FakeLLM(lambda s, u, sch: '{"claims": []}')
    claims = await detect_claims(r"Hello~\cite{x} \emph{world}.", llm)
    assert claims == [Claim(id="c1", text="Hello world.", kind="topic")]


async def test_detect_claims_no_cite_keys_in_claims():
    seen = {}

    def handler(system, user, schema):
        seen["user"] = user
        return _ClaimsResponse(
            claims=[_ClaimItem(text="LFS improves throughput", kind="topic")]
        )

    llm = FakeLLM(handler)
    claims = await detect_claims(r"LFS improves throughput~\cite{rosenblum92}.", llm)
    assert "rosenblum92" not in seen["user"]
    assert all("rosenblum92" not in c.text for c in claims)


async def test_plan_queries_truncates_and_dedupes():
    llm = FakeLLM(
        lambda s, u, sch: QueryPlan(
            queries=[
                "LFS write",
                "lfs WRITE",
                "log structured",
                "flash fs",
                "ssd gc",
                "extra",
            ],
            hypothetical_abstract="We study LFS.",
        )
    )
    plan = await plan_queries(Claim(id="c1", text="x", kind="topic"), llm, 4)
    assert len(plan.queries) == 4
    assert len({q.lower() for q in plan.queries}) == 4
    assert plan.queries[0] == "LFS write"


async def test_detect_claims_empty_input_skips_llm():
    llm = FakeLLM(lambda s, u, sch: _ClaimsResponse(claims=[]))
    for src in ["", "   \n", r"\cite{x}", "% only a comment"]:
        assert await detect_claims(src, llm) == []
    assert llm.calls == []


@pytest.mark.parametrize("exc", _transient_errors(), ids=lambda e: type(e).__name__)
async def test_claims_and_queries_fall_back_on_transient_errors(exc):
    def handler(s, u, sc):
        raise exc

    claims = await detect_claims(TEXT, FakeLLM(handler))
    assert [c.text for c in claims] == [TEXT]
    claim = Claim(id="c1", text="Some claim.", kind="topic")
    plan = await plan_queries(claim, FakeLLM(handler), 4)
    assert plan.queries == ["Some claim."]


@pytest.mark.parametrize("exc", _fatal_errors(), ids=lambda e: type(e).__name__)
async def test_claims_and_queries_propagate_fatal_errors(exc):
    def handler(s, u, sc):
        raise exc

    with pytest.raises(type(exc)):
        await detect_claims(TEXT, FakeLLM(handler))
    claim = Claim(id="c1", text="Some claim.", kind="topic")
    with pytest.raises(type(exc)):
        await plan_queries(claim, FakeLLM(handler), 4)


async def test_plan_queries_empty_list_falls_back_to_claim_text():
    llm = FakeLLM(
        lambda s, u, sch: QueryPlan(queries=["  "], hypothetical_abstract="h")
    )
    claim = Claim(id="c1", text="Some claim.", kind="topic")
    plan = await plan_queries(claim, llm, 4)
    assert plan.queries == ["Some claim."] and plan.hypothetical_abstract == "h"
    llm = FakeLLM(lambda s, u, sch: QueryPlan(queries=[], hypothetical_abstract="h"))
    assert (await plan_queries(claim, llm, 4)).queries == ["Some claim."]


async def test_detect_claims_three_kinds():
    reply = (
        '{"claims": [{"text": "Extensive literature has explored cache eviction.", '
        '"kind": "topic"}, {"text": "LSM-trees reduce write amplification.", '
        '"kind": "method"}, {"text": "NVMe latency is 80 us.", "kind": "fact"}]}'
    )
    text = (
        "Extensive literature has explored cache eviction. "
        "LSM-trees reduce write amplification. NVMe latency is 80 us."
    )
    claims = await detect_claims(text, FakeLLM(lambda s, u, sc: reply))
    assert [c.kind for c in claims] == ["topic", "method", "fact"]


async def test_legacy_kinds_mapped():
    reply = (
        '{"claims": [{"text": "Hello world.", "kind": "conceptual"}, '
        '{"text": "It is 3x.", "kind": "factual"}]}'
    )
    claims = await detect_claims(
        "Hello world. It is 3x.", FakeLLM(lambda s, u, sc: reply)
    )
    assert [c.kind for c in claims] == ["topic", "fact"]


CLAIM = Claim(id="c1", text="LSM-trees reduce write amplification.", kind="topic")


async def test_analyze_claim_parses():
    reply = (
        '{"kind": "method", "confidence": 0.9, "aspects": ["LSM-tree", "compaction"], '
        '"queries": ["lsm tree write amplification", "compaction"], '
        '"hypothetical_abstract": "We study LSM compaction."}'
    )
    a = await analyze_claim(CLAIM, FakeLLM(lambda s, u, sc: reply), 4)
    assert a == ClaimAnalysis(
        kind="method",
        confidence=0.9,
        aspects=["LSM-tree", "compaction"],
        queries=["lsm tree write amplification", "compaction"],
        hypothetical_abstract="We study LSM compaction.",
        topic=CLAIM.text,  # no topic in the reply: the claim text
    )


async def test_analyze_claim_transient_error_fallback():
    def handler(s, u, sc):
        raise openai.APIConnectionError(request=httpx.Request("POST", "http://x"))

    a = await analyze_claim(CLAIM, FakeLLM(handler), 4)
    assert a == ClaimAnalysis(
        kind="topic",
        confidence=0.0,
        aspects=[CLAIM.text],
        queries=[CLAIM.text],
        hypothetical_abstract="",
        topic=CLAIM.text,
    )


async def test_queries_capped():
    reply = (
        '{"kind": "fact", "confidence": 0.5, "aspects": ["a"], '
        '"queries": ["q1", "q2", "Q2", "q3", "q4"], "hypothetical_abstract": "x"}'
    )
    a = await analyze_claim(CLAIM, FakeLLM(lambda s, u, sc: reply), 3)
    assert a.queries == ["q1", "q2", "q3"]


async def test_analysis_parses_topic_and_synonyms():
    reply = (
        '{"kind": "topic", "confidence": 0.9, "aspects": ["eviction"], '
        '"queries": ["cache eviction"], "hypothetical_abstract": "We study eviction.", '
        '"topic": " cache eviction  policies ", "synonyms": ["cache replacement", '
        '"Cache Replacement", "page replacement", "buffer management", '
        '"cache admission", "caching", "extra one"]}'
    )
    a = await analyze_claim(CLAIM, FakeLLM(lambda s, u, sc: reply), 4)
    assert a.topic == "cache eviction policies"
    assert a.synonyms == [
        "cache replacement",
        "page replacement",
        "buffer management",
        "cache admission",
        "caching",
    ]


@pytest.mark.parametrize(
    "extra", ["", ', "topic": "", "synonyms": []', ', "topic": "  "']
)
async def test_analysis_missing_topic_falls_back_to_claim_text(extra):
    reply = (
        '{"kind": "topic", "confidence": 0.9, "aspects": ["a"], "queries": ["q"], '
        '"hypothetical_abstract": "h"' + extra + "}"
    )
    a = await analyze_claim(CLAIM, FakeLLM(lambda s, u, sc: reply), 4)
    assert a.topic == CLAIM.text
    assert a.synonyms == []
