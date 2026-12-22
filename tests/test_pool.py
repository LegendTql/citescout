"""The paper's own literature at its open spots (`pipeline.pool`): an open spot is
offered the works the paper names elsewhere that share its key words, and only those
the judge rates as supporting join it."""

import json

from fakes import FakeLLM

from citescout.config import Settings
from citescout.models import Paper, Recommendation, ScoreBreakdown
from citescout.pipeline.auto import auto_pick, paper_pool
from citescout.pipeline.pool import judge_pool, offered, pool_works
from citescout.slot_models import CiteSlot, SlotCandidate, SlotResult

ZERO = ScoreBreakdown(
    recency=0, venue_kind=0, ccf_tier=0, citations=0, local_citations=0, total=0
)
NAMED_ABSTRACT = (
    "We store thousands of fine-tuned models with delta compression against their "
    "base models and cut the storage footprint by half."
)


def cand(key, title, abstract, verdict="supports"):
    rec = Recommendation(
        paper=Paper(title=title, abstract=abstract, year=2025, citation_count=30),
        cite_key=key,
        bibtex="@x{}",
        verdict=verdict,
        reason="",
        evidence="",
        depth="abstract",
        score=ZERO,
    )
    return SlotCandidate(rec=rec, property_confirmed=verdict == "supports")


def spot(reason, attaches_to, prop="", anchor="x"):
    return CiteSlot(
        id=reason,
        anchor_text=anchor,
        span=(0, 1),
        attaches_to=attaches_to,
        role="background",
        form="single" if attaches_to == "name" else "examples",
        reason=reason,
        property=prop,
    )


def results():
    named = SlotResult(
        slot=spot("name", "name", anchor="ZipStore"),
        status="found",
        candidates=[cand("zipstore", "ZipStore: model storage", NAMED_ABSTRACT)],
        auto_keys=["zipstore"],
        auto_reason="certain",
    )
    prior = SlotResult(
        slot=spot(
            "prior_work",
            "class",
            "delta compression is highly effective in reducing storage footprint",
        ),
        status="found",
        candidates=[cand("other", "Other deltas", "Delta compression of images.")],
    )
    unrelated = SlotResult(
        slot=spot("category", "class", anchor="graph partitioning"),
        status="found",
        candidates=[cand("part", "A partitioner", "We partition graphs.")],
    )
    return [named, prior, unrelated]


def test_only_spots_sharing_a_key_word_are_offered_the_named_works():
    rs = results()
    pool = pool_works(rs)
    assert list(pool) == [rs[0].candidates[0].rec.paper.key]
    assert [c.rec.cite_key for c in offered(rs[1], pool)] == ["zipstore"]
    assert offered(rs[2], pool) == []  # nothing in common with graph partitioning
    assert offered(rs[0], pool) == []  # a named thing has its own work


async def limited(fn):
    return await fn()


async def test_a_named_work_the_judge_rates_supporting_joins_the_spot_and_comes_first():
    def reply(system, user, schema):
        assert "ZipStore" in user and "partition" not in user
        quote = "with delta compression against their base models"
        return json.dumps(
            {"judgments": [{"id": "P1", "verdict": "supports", "evidence": quote}]}
        )

    llm = FakeLLM(reply)
    deps = type("D", (), {"judge_llm": llm})()
    rs = await judge_pool(results(), ["s0", "s1", "s2"], deps, Settings(), limited)
    assert len(llm.calls) == 1
    keys = [c.rec.cite_key for c in rs[1].candidates]
    assert keys == ["other", "zipstore"]
    pool = paper_pool(rs)
    assert auto_pick(rs[1], pool=pool)[0][0] == "zipstore"
    assert rs[2] is not None and len(rs[2].candidates) == 1


async def test_a_named_work_the_judge_does_not_rate_supporting_is_not_added():
    llm = FakeLLM(
        lambda s, u, sc: json.dumps(
            {"judgments": [{"id": "P1", "verdict": "no", "evidence": ""}]}
        )
    )
    deps = type("D", (), {"judge_llm": llm})()
    rs = await judge_pool(results(), ["s0", "s1", "s2"], deps, Settings(), limited)
    assert [c.rec.cite_key for c in rs[1].candidates] == ["other"]
