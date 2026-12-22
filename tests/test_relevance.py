import httpx
import openai
import pytest
from fakes import FakeEmbedder, FakeLLM

from citescout.models import Claim, Paper, QueryPlan
from citescout.pipeline.relevance import judge, prefilter, similarities

CLAIM = Claim(id="c1", text="graph neural networks classify nodes", kind="topic")
PLAN = QueryPlan(
    queries=["gnn"],
    hypothetical_abstract="We classify nodes with graph neural networks.",
)


def paper(
    i: int, abstract: str | None = "Graph neural networks classify nodes well."
) -> Paper:
    return Paper(title=f"Paper {i}", doi=f"10.1/{i}", abstract=abstract)


async def test_similarities_title_only_without_abstract():
    p = paper(1, None)
    sims = await similarities("Paper 1", [p], FakeEmbedder())
    assert sims[p.key] > 0.99


async def test_prefilter_excludes_no_abstract():
    papers = [paper(1), paper(2, None), paper(3, "Cooking pasta at home.")]
    kept, excluded = await prefilter(CLAIM, PLAN, papers, FakeEmbedder(), top=10)
    assert excluded == 1
    assert all(p.abstract for p in kept)
    assert len(kept) == 2


async def test_prefilter_orders_by_similarity():
    papers = [paper(1, "Cooking pasta at home."), paper(2)]
    kept, _ = await prefilter(CLAIM, PLAN, papers, FakeEmbedder(), top=10)
    assert kept[0].doi == "10.1/2"
    kept, _ = await prefilter(CLAIM, PLAN, papers, FakeEmbedder(), top=1)
    assert [p.doi for p in kept] == ["10.1/2"]


def _reply(*items):
    import json

    return json.dumps(
        {
            "judgments": [
                {"id": i, "verdict": v, "reason": "r", "evidence": e}
                for i, v, e in items
            ]
        }
    )


async def test_judge_maps_ids_and_ignores_unknown():
    papers = [paper(1), paper(2)]
    llm = FakeLLM(
        lambda s, u, sc: _reply(
            ("P1", "supports", "classify nodes well"), ("P9", "supports", "x")
        )
    )
    out, _ = await judge(CLAIM, papers, llm, batch=10)
    assert [j.paper_key for j in out] == [papers[0].key]
    assert out[0].verdict == "supports"


async def test_judge_rejects_unquoted_evidence():
    llm = FakeLLM(lambda s, u, sc: _reply(("P1", "supports", "totally invented quote")))
    out, _ = await judge(CLAIM, [paper(1)], llm, batch=10)
    assert out[0].verdict == "no"


async def test_judge_accepts_whitespace_case_variant():
    llm = FakeLLM(
        lambda s, u, sc: _reply(("P1", "supports", "GRAPH  neural\nnetworks"))
    )
    out, _ = await judge(CLAIM, [paper(1)], llm, batch=10)
    assert out[0].verdict == "supports"


async def test_judge_strips_quotes_and_ellipses():
    llm = FakeLLM(
        lambda s, u, sc: _reply(("P1", "partial", '"...classify nodes well..."'))
    )
    out, _ = await judge(CLAIM, [paper(1)], llm, batch=10)
    assert out[0].verdict == "partial"


async def test_judge_empty_evidence_becomes_no():
    llm = FakeLLM(lambda s, u, sc: _reply(("P1", "supports", ""), ("P2", "no", "")))
    out, _ = await judge(CLAIM, [paper(1), paper(2)], llm, batch=10)
    assert [j.verdict for j in out] == ["no", "no"]


async def test_judge_duplicate_id_keeps_first():
    llm = FakeLLM(
        lambda s, u, sc: _reply(
            ("P1", "supports", "classify nodes well"), ("P1", "no", "")
        )
    )
    out, _ = await judge(CLAIM, [paper(1)], llm, batch=10)
    assert len(out) == 1 and out[0].verdict == "supports"


async def test_judge_skips_failing_batch():
    papers = [paper(i) for i in range(1, 5)]

    def handler(s, u, sc):
        if "Paper 1" in u or "Paper 2" in u:
            return "not json"
        return _reply(
            ("P1", "supports", "classify nodes well"),
            ("P2", "supports", "classify nodes well"),
        )

    out, _ = await judge(CLAIM, papers, FakeLLM(handler), batch=2)
    assert [j.paper_key for j in out] == [papers[2].key, papers[3].key]


async def test_judge_skips_batch_on_api_error():
    def handler(s, u, sc):
        raise openai.APIConnectionError(request=httpx.Request("POST", "http://x"))

    assert await judge(CLAIM, [paper(1)], FakeLLM(handler), batch=10) == ([], 1)


async def test_judge_prompt_states_kind_and_paper_ids():
    llm = FakeLLM(lambda s, u, sc: _reply())
    claim = Claim(id="c", text="X reaches 90% accuracy", kind="fact")
    await judge(claim, [paper(1)], llm, batch=10)
    system, user, _ = llm.calls[0]
    assert "fact" in (system + user)
    assert "P1" in user and "Paper 1" in user


async def test_judge_stores_verbatim_span_from_abstract():
    p = paper(1, "Graph Neural   Networks classify nodes well.")
    llm = FakeLLM(
        lambda s, u, sc: _reply(
            ("P1", "supports", '"...graph neural networks CLASSIFY nodes..."')
        )
    )
    out, _ = await judge(CLAIM, [p], llm, batch=10)
    assert out[0].verdict == "supports"
    assert out[0].evidence in p.abstract
    assert out[0].evidence == "Graph Neural   Networks classify nodes"


async def test_judge_rejects_trivial_evidence():
    llm = FakeLLM(lambda s, u, sc: _reply(("P1", "supports", "the")))
    out, _ = await judge(CLAIM, [paper(1, "The method is good.")], llm, batch=10)
    assert out[0].verdict == "no"


async def test_judge_rejects_mid_word_match():
    llm = FakeLLM(lambda s, u, sc: _reply(("P1", "supports", "the other method")))
    out, _ = await judge(CLAIM, [paper(1, "Bathe other methods here.")], llm, batch=10)
    assert out[0].verdict == "no"


async def test_judge_accepts_single_numeric_token():
    llm = FakeLLM(lambda s, u, sc: _reply(("P1", "supports", "95.2%")))
    out, _ = await judge(CLAIM, [paper(1, "It reaches 95.2% accuracy.")], llm, batch=10)
    assert out[0].verdict == "supports" and out[0].evidence == "95.2%"


async def test_judge_accepts_normal_quote():
    llm = FakeLLM(lambda s, u, sc: _reply(("P1", "supports", "classify nodes well")))
    out, _ = await judge(CLAIM, [paper(1)], llm, batch=10)
    assert out[0].verdict == "supports"


def _status_error(cls, code):
    req = httpx.Request("POST", "http://x")
    return cls("boom", response=httpx.Response(code, request=req), body=None)


def _transient_errors():
    req = httpx.Request("POST", "http://x")
    return [
        openai.APIConnectionError(request=req),
        openai.APITimeoutError(request=req),
        _status_error(openai.RateLimitError, 429),
        _status_error(openai.InternalServerError, 500),
    ]


def _fatal_errors():
    return [
        _status_error(openai.AuthenticationError, 401),
        _status_error(openai.PermissionDeniedError, 403),
        _status_error(openai.BadRequestError, 400),
        _status_error(openai.NotFoundError, 404),
        _status_error(openai.APIStatusError, 402),  # insufficient balance
    ]


@pytest.mark.parametrize("exc", _transient_errors(), ids=lambda e: type(e).__name__)
async def test_judge_counts_transient_skips(exc):
    papers = [paper(i) for i in range(1, 5)]

    def handler(s, u, sc):
        if "Paper 1" in u:
            raise exc
        return _reply(("P1", "supports", "classify nodes well"))

    out, skipped = await judge(CLAIM, papers, FakeLLM(handler), batch=2)
    assert skipped == 1
    assert [j.paper_key for j in out] == [papers[2].key]


async def test_judge_counts_invalid_output_skips():
    out, skipped = await judge(CLAIM, [paper(1)], FakeLLM(lambda s, u, sc: "x"), 10)
    assert (out, skipped) == ([], 1)


@pytest.mark.parametrize("exc", _fatal_errors(), ids=lambda e: type(e).__name__)
async def test_judge_fatal_llm_errors_propagate(exc):
    def handler(s, u, sc):
        raise exc

    with pytest.raises(type(exc)):
        await judge(CLAIM, [paper(1)], FakeLLM(handler), batch=10)


def test_judge_rules_cover_all_kinds():
    from typing import get_args

    from citescout.models import ClaimKind
    from citescout.pipeline.relevance import _RULES

    assert set(_RULES) == set(get_args(ClaimKind))
    assert all(_RULES[k].strip() for k in _RULES)


async def test_topic_title_only_judged():
    p = paper(1, None).model_copy(update={"title": "Graph neural networks for nodes"})
    llm = FakeLLM(lambda s, u, sc: _reply(("P1", "supports", "Graph neural networks")))
    out, skipped = await judge(CLAIM, [p], llm, batch=10, kind="topic")
    assert skipped == 0 and len(out) == 1
    assert out[0].verdict == "supports" and out[0].depth == "title"
    assert out[0].evidence == "Graph neural networks"


async def test_method_title_only_skipped():
    llm = FakeLLM(lambda s, u, sc: _reply())
    claim = Claim(id="c", text="X works by Y", kind="method")
    out, _ = await judge(claim, [paper(1, None)], llm, batch=10, kind="method")
    assert out == [] and llm.calls == []


async def test_title_evidence_not_in_title_rejected():
    llm = FakeLLM(lambda s, u, sc: _reply(("P1", "supports", "classify nodes well")))
    out, _ = await judge(CLAIM, [paper(1, None)], llm, batch=10, kind="topic")
    assert out[0].verdict == "no" and out[0].depth == "title"


async def test_kind_specific_prompt():
    llm = FakeLLM(lambda s, u, sc: _reply())
    await judge(CLAIM, [paper(1)], llm, batch=10, kind="topic")
    assert "significant work on this topic" in llm.calls[0][0]
    claim = Claim(id="c", text="X works", kind="method")
    await judge(claim, [paper(1)], llm, batch=10, kind="method")
    assert "propose/describe this method" in llm.calls[1][0]


async def test_kind_none_keeps_v1_no_abstract_not_title_judged():
    llm = FakeLLM(lambda s, u, sc: _reply())
    await judge(CLAIM, [paper(1)], llm, batch=10)
    assert "abstract" in llm.calls[0][0]


async def test_topic_judge_prompt_contains_topic_and_synonyms():
    llm = FakeLLM(lambda s, u, sc: _reply())
    await judge(
        CLAIM,
        [paper(1)],
        llm,
        batch=10,
        kind="topic",
        topic="cache eviction policies",
        synonyms=["page replacement", 'buffer "mgmt" {x}', "cache\nadmission"],
    )
    system = llm.calls[0][0]
    assert "Is this paper a contribution to cache eviction policies" in system
    assert (
        'also called: page replacement, buffer "mgmt" {x}, cache admission)' in system
    )
    assert "supports the claim" in system
    assert "significant work on this topic" not in system
    assert '"evidence" must be an exact, verbatim quote' in system  # rules unchanged


async def test_topic_judge_title_only_prompt_uses_topic_too():
    llm = FakeLLM(lambda s, u, sc: _reply())
    await judge(CLAIM, [paper(1, None)], llm, batch=10, kind="topic", topic="caching")
    assert "contribution to caching?" in llm.calls[0][0]


async def test_method_and_fact_judge_prompts_unchanged():
    for kind, marker in (
        ("method", "propose/describe this method"),
        ("fact", "does a passage state this fact/number"),
    ):
        plain = FakeLLM(lambda s, u, sc: _reply())
        topical = FakeLLM(lambda s, u, sc: _reply())
        claim = Claim(id="c", text="X works", kind=kind)
        await judge(claim, [paper(1)], plain, batch=10, kind=kind)
        await judge(
            claim, [paper(1)], topical, batch=10, kind=kind, topic="t", synonyms=["s"]
        )
        assert plain.calls[0][0] == topical.calls[0][0]
        assert marker in plain.calls[0][0]


async def test_kind_none_ignores_topic():
    a = FakeLLM(lambda s, u, sc: _reply())
    b = FakeLLM(lambda s, u, sc: _reply())
    await judge(CLAIM, [paper(1)], a, batch=10)
    await judge(CLAIM, [paper(1)], b, batch=10, topic="t", synonyms=["s"])
    assert a.calls[0][0] == b.calls[0][0]
