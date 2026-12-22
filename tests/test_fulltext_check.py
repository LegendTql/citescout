from types import SimpleNamespace

import httpx
import openai
import pytest
from fakes import FakeLLM

from citescout.config import Settings
from citescout.models import Paper, Recommendation, ScoreBreakdown
from citescout.pipeline import open_slots
from citescout.pipeline.fulltext_check import FullTextVerdict, confirm_in_fulltext
from citescout.pipeline.open_slots import find_open
from citescout.slot_models import CiteSlot, SlotCandidate

SENT = "Caches often use LRU eviction [X]."
QUOTE = "LRU eviction is widely used in practice by caches"
TEXT = (
    "Introduction. We study caches. "
    + QUOTE
    + ". More text follows here about other topics entirely. " * 5
)
FACT_SENT = "The system reaches 93.4% throughput [X]."
FACT_QUOTE = "the system reaches 93.4 percent throughput on the benchmark"
FACT_TEXT = "Evaluation. In our experiments " + FACT_QUOTE + ". Further text."


def mk_slot(attaches_to="claim", prop="LRU is widely used"):
    return CiteSlot(
        id="s1",
        anchor_text="[X]",
        span=(0, 3),
        attaches_to=attaches_to,
        role="support",
        property=prop,
        form="support",
    )


def cand(n, confirmed=False):
    sc = ScoreBreakdown(
        recency=0, venue_kind=0, ccf_tier=0, citations=0, local_citations=0, total=1.0
    )
    rec = Recommendation(
        paper=Paper(title=f"Paper {n}", year=2020, doi=f"10.1/{n}", abstract="a"),
        cite_key=f"k{n}",
        bibtex="@misc{}",
        verdict="supports" if confirmed else "partial",
        reason="r",
        evidence="e",
        depth="abstract",
        score=sc,
    )
    return SlotCandidate(rec=rec, property_confirmed=confirmed)


class Store:
    def __init__(self, texts):
        self.texts, self.asked = texts, []

    async def text(self, paper):
        self.asked.append(paper.title)
        return self.texts.get(paper.title)


def judge(supports=True, quote=QUOTE):
    def handler(system, user, schema):
        assert schema is FullTextVerdict
        return FullTextVerdict(supports=supports, quote=quote)

    return FakeLLM(handler)


def deps(store, llm):
    return SimpleNamespace(fulltext=store, judge_llm=llm)


async def run(cands, store, llm, slot=None, sent=SENT, settings=None):
    return await confirm_in_fulltext(
        slot or mk_slot(), sent, cands, deps(store, llm), settings or Settings()
    )


async def test_quote_in_text_confirms():
    llm = judge()
    out = await run([cand(1)], Store({"Paper 1": TEXT}), llm)
    c = out[0]
    assert c.property_confirmed is True
    assert (c.rec.verdict, c.rec.depth, c.rec.evidence) == (
        "supports",
        "fulltext",
        QUOTE,
    )
    system, user, _ = llm.calls[0]
    assert SENT in user and "LRU is widely used" in user and "300" in system


async def test_quote_not_in_text_leaves_candidate_unchanged():
    c = cand(1)
    out = await run(
        [c], Store({"Paper 1": TEXT}), judge(quote="something else entirely not there")
    )
    assert out == [c] and out[0].property_confirmed is False


async def test_supports_false_unchanged():
    c = cand(1)
    out = await run([c], Store({"Paper 1": TEXT}), judge(supports=False))
    assert out == [c]


async def test_malformed_judge_output_is_not_confirmed():
    c = cand(1)
    llm = FakeLLM(lambda s, u, sc: "not json")
    assert await run([c], Store({"Paper 1": TEXT}), llm) == [c]


async def test_fact_number_only_in_full_text_is_confirmed():
    out = await run(
        [cand(1)],
        Store({"Paper 1": FACT_TEXT}),
        judge(quote=FACT_QUOTE),
        slot=mk_slot("fact", "93.4% throughput"),
        sent=FACT_SENT,
    )
    assert out[0].property_confirmed is True and out[0].rec.depth == "fulltext"


async def test_fact_quote_without_the_number_is_not_confirmed():
    text = "Evaluation. In our experiments the system is fast on the benchmark."
    c = cand(1)
    out = await run(
        [c],
        Store({"Paper 1": text}),
        judge(quote="the system is fast on the benchmark"),
        slot=mk_slot("fact", "93.4% throughput"),
        sent=FACT_SENT,
    )
    assert out == [c]


async def test_no_text_is_unchanged():
    c = cand(1)
    assert await run([c], Store({}), judge()) == [c]


async def test_at_most_three_papers_are_read_and_confirmed_are_skipped():
    cs = [cand(1, confirmed=True)] + [cand(n) for n in range(2, 8)]
    store = Store({f"Paper {n}": TEXT for n in range(1, 8)})
    llm = judge()
    out = await run(cs, store, llm)
    assert sorted(store.asked) == ["Paper 2", "Paper 3", "Paper 4"]
    assert len(llm.calls) == 3
    assert [c.rec.depth for c in out[:4]] == [
        "abstract",
        "fulltext",
        "fulltext",
        "fulltext",
    ]
    assert all(c.property_confirmed is not True for c in out[4:])


async def test_fatal_llm_error_propagates():
    def handler(s, u, sc):
        raise openai.AuthenticationError(
            "bad key",
            response=httpx.Response(401, request=httpx.Request("POST", "http://x")),
            body=None,
        )

    with pytest.raises(openai.AuthenticationError):
        await run([cand(1)], Store({"Paper 1": TEXT}), FakeLLM(handler))


async def test_store_failure_is_isolated():
    class Boom:
        async def text(self, paper):
            raise RuntimeError("disk")

    c = cand(1)
    assert await run([c], Boom(), judge()) == [c]


async def test_disabled_makes_no_call():
    store, llm = Store({"Paper 1": TEXT}), judge()
    c = cand(1)
    s = Settings(fulltext={"enabled": False})
    assert await run([c], store, llm, settings=s) == [c]
    assert store.asked == [] and llm.calls == []


async def test_no_store_is_unchanged():
    c = cand(1)
    out = await confirm_in_fulltext(
        mk_slot(),
        SENT,
        [c],
        SimpleNamespace(fulltext=None, judge_llm=judge()),
        Settings(),
    )
    assert out == [c]


class Fake:
    def __init__(self, recs):
        self.recs = recs

    async def __call__(self, claim, deps, settings, *a, **kw):
        from citescout.models import ClaimResult, ClaimTrace

        return ClaimResult(
            claim=claim,
            recommendations=self.recs,
            cite_command="",
            trace=ClaimTrace(llm_tokens=7),
        )


async def test_find_open_needs_full_text_becomes_found(monkeypatch):
    recs = [cand(1).rec, cand(2).rec]
    monkeypatch.setattr(open_slots, "find_for_claim_local", Fake(recs))
    d = deps(Store({"Paper 2": TEXT}), judge())
    r = await find_open(mk_slot(), SENT, d, Settings())
    assert r.status == "found"
    assert [c.rec.cite_key for c in r.candidates] == ["k2", "k1"]  # confirmed first
    assert "confirmed in the full text" in r.notes
    assert "property not confirmed from the abstract" in r.notes  # k1 still is


async def test_find_open_stays_needs_full_text_without_text(monkeypatch):
    monkeypatch.setattr(open_slots, "find_for_claim_local", Fake([cand(1).rec]))
    d = deps(Store({}), judge())
    r = await find_open(mk_slot(), SENT, d, Settings())
    assert r.status == "needs_full_text"
    assert "confirmed in the full text" not in r.notes


async def test_find_open_fact_confirmed_in_full_text(monkeypatch):
    monkeypatch.setattr(open_slots, "find_for_claim_local", Fake([cand(1).rec]))
    d = deps(Store({"Paper 1": FACT_TEXT}), judge(quote=FACT_QUOTE))
    r = await find_open(mk_slot("fact", "93.4% throughput"), FACT_SENT, d, Settings())
    assert r.status == "found" and r.candidates[0].rec.depth == "fulltext"


async def test_find_open_confirmed_abstract_never_reads_full_text(monkeypatch):
    monkeypatch.setattr(open_slots, "find_for_claim_local", Fake([cand(1, True).rec]))
    store = Store({"Paper 1": TEXT})
    r = await find_open(mk_slot(), SENT, deps(store, judge()), Settings())
    assert r.status == "found" and store.asked == []
