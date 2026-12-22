import json

from fakes import FakeLLM

from citescout.agent.selfcheck import SelfCheck, self_check
from citescout.agent.tools import Candidate
from citescout.models import Claim, ClaimAnalysis, Judgment, Paper

CLAIM = Claim(id="c1", text="Page replacement caching policies", kind="topic")
ANALYSIS = ClaimAnalysis(
    kind="topic",
    confidence=0.9,
    aspects=["page replacement", "admission policy"],
    queries=["page replacement caching"],
    hypothetical_abstract="",
)


def item(i, verdict="supports", authors=("Ann Lee", "Bo Chen")):
    p = Paper(
        title=f"Paper {i} on caching",
        authors=list(authors),
        year=2000 + i,
        venue=f"Venue{i}",
        abstract="We study caching.",
    )
    j = Judgment(paper_key=p.key, verdict=verdict, reason="r", evidence="")
    return Candidate(f"p:{i}", p), j


async def test_selfcheck_flags_missing_aspect():
    reply = {
        "missing_aspects": ["admission policy", " admission policy "],
        "issues": ["one author group holds most of the top 5"],
        "queries": ["cache admission", "TinyLFU", "W-TinyLFU", "a fourth one"],
    }
    llm = FakeLLM(lambda s, u, schema: json.dumps(reply))
    preview = [item(i, "no" if i == 3 else "supports") for i in range(1, 13)]
    sc = await self_check(CLAIM, ANALYSIS, preview, llm)
    assert sc.missing_aspects == ["admission policy"]
    assert sc.issues == ["one author group holds most of the top 5"]
    assert sc.queries == ["cache admission", "TinyLFU", "W-TinyLFU"]  # at most 3
    system, user, schema = llm.calls[0]
    assert schema is SelfCheck
    assert "admission policy" in user and "page replacement" in user
    assert "Paper 1 on caching" in user and "Venue1" in user and "2001" in user
    assert "Ann Lee" in user and "Bo Chen" not in user  # first author only
    assert "verdict: no" in user and "verdict: supports" in user
    assert "Paper 10 on caching" in user
    assert "Paper 11 on caching" not in user  # only the top 10
    for flag in ("duplicate", "half of the top 5"):
        assert flag in system


async def test_selfcheck_error_empty():
    llm = FakeLLM(lambda s, u, schema: "not json")
    sc = await self_check(CLAIM, ANALYSIS, [item(1)], llm)
    assert sc == SelfCheck(missing_aspects=[], issues=[], queries=[])


async def test_selfcheck_with_nothing_found():
    llm = FakeLLM(lambda s, u, schema: '{"missing_aspects": ["page replacement"]}')
    sc = await self_check(CLAIM, ANALYSIS, [], llm)
    assert sc.missing_aspects == ["page replacement"] and sc.queries == []
    assert "none" in llm.calls[0][1].lower()
