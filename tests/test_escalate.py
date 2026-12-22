# ruff: noqa: F811, F401
"""Escalation of unanswered slots to the search agent, and verification of its answer."""

import openai
import pytest
from fakes import quoting_judge
from test_slot_run import ZORP, idx, make_deps, rec

from citescout.agent.slot_agent import AgentAnswer
from citescout.config import Settings
from citescout.llm import record_tokens
from citescout.models import Paper
from citescout.pipeline import escalate as esc
from citescout.pipeline import slot_run
from citescout.pipeline.gate import GateOutcome
from citescout.pipeline.run import _CiteKeys
from citescout.pipeline.slot_run import _fill_slot, _Guard
from citescout.slot_models import (
    AgentUse,
    CiteSlot,
    PageSuggestion,
    SlotCandidate,
    SlotResult,
)

SENT = "We build on Zorp for logging."
USE = AgentUse(steps=2, tools=["search", "answer"], tokens=50, stopped="answer")


def cslot(thing="Zorp", attaches="name", role="use", **kw):
    base = dict(  # noqa: C408
        id="s", anchor_text=thing, span=(0, 4), attaches_to=attaches, role=role,
        thing=thing, property="", form="single",
    )  # fmt: skip
    return CiteSlot(**{**base, **kw})


def first(slot, status="none_found", route=("lookup",), **kw):
    return SlotResult(slot=slot, status=status, route=list(route), **kw)


def guard(exclude=(), before=None):
    return _Guard(frozenset(exclude), frozenset(), before)


class Agent:
    """Stands in for `run_slot_agent`."""

    def __init__(self, nodes=(), exc=None, use=USE, papers=None, tokens=0):
        self.nodes, self.exc, self.use, self.calls = list(nodes), exc, use, []
        self.papers, self.tokens = papers, tokens

    async def __call__(self, slot, sentence, tools, llm, ctxindex, cfg, **kw):
        self.calls.append((slot, sentence, kw))
        if self.tokens:
            record_tokens(self.tokens)
        if self.exc is not None:
            raise self.exc
        if self.papers is not None:
            return AgentAnswer(
                nodes=self.nodes, papers=self.papers, why="w", use=self.use
            )
        found = {n: tools.index.get(n) for n in self.nodes}  # as the run would show
        nodes = [n for n in self.nodes if found[n] is not None]
        return AgentAnswer(
            nodes=nodes, papers=[found[n] for n in nodes], why="w", use=self.use
        )


@pytest.fixture
def agent(monkeypatch):
    def make(nodes=(), exc=None, **kw):
        a = Agent(nodes, exc, **kw)
        monkeypatch.setattr(esc, "run_slot_agent", a)
        return a

    return make


async def run(idx, res, g=None, judge=None, sentence=SENT, settings=None):
    deps = make_deps(idx, judge or quoting_judge())
    return await esc.escalate(
        res, sentence, deps, settings or Settings(), None, g or guard(), _CiteKeys()
    )


# --- should_escalate ------------------------------------------------------------------


def test_should_escalate_truth_table():
    on, off = Settings(), Settings()
    off.slots.escalate = False
    s = cslot()
    for status in ("none_found", "check_needed"):
        assert esc.should_escalate(first(s, status), on, True)
        assert not esc.should_escalate(first(s, status), off, True)
        assert not esc.should_escalate(first(s, status), on, False)
        assert not esc.should_escalate(first(s, status, route=()), on, True)
    for status in (
        "found", "needs_non_paper_source", "needs_full_text", "reuse_existing",
        "author_must_supply", "none_needed",
    ):  # fmt: skip
        assert not esc.should_escalate(first(s, status), on, True)


def _class_found(years, confirmed=True, form="examples"):
    s = cslot(thing="", attaches="class", role="example", form=form)
    cands = [
        SlotCandidate(
            rec=rec(f"T{y}", f"10.1/{y}", year=y), property_confirmed=confirmed
        )
        for y in years
    ]
    return first(s, "found", route=("search",), candidates=cands)


def test_weak_class_results_escalate_when_all_are_old():
    from datetime import date

    on = Settings()
    old = _class_found([2011, 2014, 2016])
    assert esc.weak_reason(old, on, date(2026, 9, 1)) == esc.STALE_NOTE.format(
        year=2016
    )
    assert esc.should_escalate(old, on, True, date(2026, 9, 1))
    recent = _class_found([2014, 2023])  # one recent result is enough
    assert esc.weak_reason(recent, on, date(2026, 9, 1)) is None
    assert not esc.should_escalate(recent, on, True, date(2026, 9, 1))
    assert esc.should_escalate(old, on, True, None)  # no cutoff: this year counts


def test_weak_class_results_escalate_when_none_is_confirmed():
    from datetime import date

    weak = _class_found([2024, 2025], confirmed=False)
    assert (
        esc.weak_reason(weak, Settings(), date(2026, 1, 1)) == esc.UNCONFIRMED_WEAK_NOTE
    )
    assert esc.should_escalate(weak, Settings(), True, date(2026, 1, 1))


def test_weak_rule_limits():
    from datetime import date

    d = date(2026, 1, 1)
    off = Settings()
    off.slots.escalate_weak = False
    assert not esc.should_escalate(_class_found([2010]), off, True, d)
    nostale = Settings()
    nostale.slots.stale_years = 0  # the age test is off
    assert not esc.should_escalate(_class_found([2010]), nostale, True, d)
    assert not esc.should_escalate(_class_found([2010]), Settings(), False, d)
    single = _class_found([2010], form="single")  # one specific work: age says nothing
    assert not esc.should_escalate(single, Settings(), True, d)
    named = first(
        cslot(), "found", route=("lookup",), candidates=_class_found([2010]).candidates
    )
    assert not esc.should_escalate(named, Settings(), True, d)  # a named thing
    undated = _class_found([2010])
    undated.candidates[0].rec.paper.year = None
    assert esc.weak_reason(undated, Settings(), d) is None  # no year known: no claim
    agent_ran = _class_found([2010]).model_copy(update={"route": ["search", "agent"]})
    assert not esc.should_escalate(agent_ran, Settings(), True, d)


# --- lookup-type slots ----------------------------------------------------------------


async def test_name_slot_verified_record_is_found(idx, agent):
    a = agent(["p:1"])
    out = await run(idx, first(cslot()))
    assert out.status == "found" and out.route == ["lookup", "agent"]
    assert out.agent == USE
    c = out.candidates[0]
    assert c.identity == "verified" and c.rec.paper.title == ZORP
    assert "found by the search agent" in out.notes
    assert a.calls and a.calls[0][2]["prior"].slot.id == "s"


async def test_unverified_record_is_check_needed(idx, agent):
    agent(["p:1"])
    out = await run(idx, first(cslot("Quux")))
    assert out.status == "check_needed"
    assert out.candidates[0].identity == "unverified"
    assert out.route == ["lookup", "agent"] and out.agent == USE
    assert esc.UNVERIFIED_NOTE in out.notes


async def test_authors_slot_needs_every_surname(idx, agent):
    agent(["p:1"])  # authors: Ann Lee
    ok = await run(idx, first(cslot("Lee et al.", "authors")))
    assert ok.status == "found"
    bad = await run(idx, first(cslot("Lee and Gray", "authors")))
    assert bad.status == "check_needed"


async def test_verified_agent_candidates_go_first_and_dedup(idx, agent):
    agent(["p:1"])
    old = await run(idx, first(cslot("Zorp")))  # the record as the first route had it
    prior = first(
        cslot("Zorp"),
        "check_needed",
        candidates=[
            old.candidates[0],
            SlotCandidate(rec=rec("Other", "10.1/o"), identity="unverified"),
        ],
        notes=["ambiguous: two works"],
    )
    out = await run(idx, prior)
    assert [c.rec.paper.title for c in out.candidates] == [ZORP, "Other"]
    assert out.status == "found"  # an earlier "ambiguous" note does not block
    assert "ambiguous: two works" in out.notes


async def test_nothing_usable_keeps_the_earlier_result(idx, agent):
    agent(["p:99"])  # not in the index
    old = SlotCandidate(rec=rec("Other", "10.1/o"), identity="unverified")
    prior = first(
        cslot(), "check_needed", candidates=[old], notes=["n1"], route=["lookup"]
    )
    out = await run(idx, prior)
    assert out.status == "check_needed" and out.candidates == [old]
    assert out.notes == ["n1", "the search agent found nothing better"]
    assert out.route == ["lookup", "agent"] and out.agent == USE


async def test_the_paper_under_evaluation_is_dropped(idx, agent):
    agent(["p:1"])
    out = await run(idx, first(cslot()), g=guard(exclude={"p:1"}))
    assert out.status == "none_found" and out.candidates == []
    assert "the search agent found nothing better" in out.notes


async def test_cutoff_applies_to_the_answer(idx, agent):
    from datetime import date

    agent(["p:1"])  # Zorp is from 2020
    out = await run(idx, first(cslot()), g=guard(before=date(2019, 1, 1)))
    assert out.status == "none_found" and out.candidates == []


# --- search-type slots ----------------------------------------------------------------


def open_slot(**kw):
    return cslot("log systems", "class", "example", property="a log system", **kw)


async def test_search_slot_confirmed_by_the_judge(idx, agent):
    agent(["p:1"])
    out = await run(idx, first(open_slot(), route=["search"]))
    assert out.status == "found" and out.route == ["search", "agent"]
    c = out.candidates[0]
    assert c.property_confirmed is True and c.identity is None


async def test_search_slot_judged_no_is_dropped(idx, agent):
    agent(["p:1"])
    out = await run(
        idx, first(open_slot(), route=["search"]), judge=quoting_judge(("zzz",))
    )
    assert out.status == "none_found"  # judged "no": dropped like the search path
    assert "the search agent found nothing better" in out.notes


async def test_fact_slot_needs_the_number(idx, agent):
    agent(["p:1"])
    slot = cslot("logs", "fact", "support", property="x")
    out = await run(idx, first(slot, route=["search"]), sentence="Zorp is 7x faster.")
    assert out.status == "check_needed"  # the abstract has no "7x"
    assert out.candidates[0].property_confirmed is False


async def test_fact_number_only_in_full_text_is_confirmed_there(idx, agent):
    from fakes import FakeLLM

    from citescout.pipeline.fulltext_check import FullTextVerdict

    quote = "In our tests Zorp is 7x faster than the baseline"
    base = quoting_judge()

    def handler(system, user, schema):
        if schema is FullTextVerdict:
            return FullTextVerdict(supports=True, quote=quote)
        return base.handler(system, user, schema)

    class Store:
        async def text(self, paper):
            return "Evaluation. " + quote + ". Done."

    agent(["p:1"])
    deps = make_deps(idx, FakeLLM(handler))
    deps.fulltext = Store()
    slot = cslot("logs", "fact", "support", property="x")
    out = await esc.escalate(
        first(slot, route=["search"]),
        "Zorp is 7x faster.",
        deps,
        Settings(),
        None,
        guard(),
        _CiteKeys(),
    )
    c = out.candidates[0]
    assert out.status == "found" and c.property_confirmed is True
    assert (c.rec.depth, c.rec.evidence) == ("fulltext", quote)
    assert "confirmed in the full text" in out.notes


# --- wiring in _fill_slot ---------------------------------------------------------------


def patch_fill(monkeypatch, res):
    async def fake(*a, **kw):
        return res

    monkeypatch.setattr(slot_run, "_fill", fake)


async def fill(idx, slot, settings=None, use_llm=True):
    return await _fill_slot(
        slot, SENT, make_deps(idx, quoting_judge()), settings or Settings(), None,
        guard(), _CiteKeys(), use_llm, hit=None,
    )  # fmt: skip


async def test_agent_exception_keeps_the_result_and_notes_it(idx, agent, monkeypatch):
    agent(exc=RuntimeError("boom"))
    patch_fill(monkeypatch, first(cslot(), notes=["n1"]))
    out = await fill(idx, cslot())
    assert out.status == "none_found" and out.route == ["lookup"]
    assert out.notes == ["n1", "search agent failed: RuntimeError"]


async def test_fatal_llm_error_propagates(idx, agent, monkeypatch):
    err = openai.AuthenticationError(
        "bad key",
        response=__import__("httpx").Response(
            401, request=__import__("httpx").Request("POST", "http://x")
        ),
        body=None,
    )
    agent(exc=err)
    patch_fill(monkeypatch, first(cslot()))
    with pytest.raises(openai.AuthenticationError):
        await fill(idx, cslot())


async def test_found_is_never_escalated(idx, agent, monkeypatch):
    a = agent(["p:1"])
    patch_fill(monkeypatch, first(cslot(), "found"))
    out = await fill(idx, cslot())
    assert out.status == "found" and not a.calls and out.route == ["lookup"]


async def test_no_llm_or_switch_off_never_escalates(idx, agent, monkeypatch):
    a = agent(["p:1"])
    patch_fill(monkeypatch, first(cslot()))
    await fill(idx, cslot(), use_llm=False)
    off = Settings()
    off.slots.escalate = False
    await fill(idx, cslot(), settings=off)
    assert not a.calls


async def test_escalation_runs_before_the_guard(idx, agent, monkeypatch):
    agent(["p:1"])
    patch_fill(monkeypatch, first(cslot()))
    out = await fill(idx, cslot())
    assert out.status == "found" and out.route == ["lookup", "agent"]


async def test_pair_mode_passes_a_verifier_single_does_not(idx, agent):
    for mode, want in (("single", False), ("pair", True)):
        a = agent([])
        s = Settings()
        s.slots.agent_mode = mode
        await run(idx, first(cslot()), settings=s)
        assert (a.calls[0][2]["verifier"] is not None) is want


# --- web records, exclusions, tokens ---------------------------------------------------


def web_paper(title=ZORP, year=2020, **kw):
    return Paper(title=title, year=year, abstract="We present Zorp.", **kw)


async def test_web_answer_that_passes_every_check_is_found(idx, agent, monkeypatch):
    async def accept(paper, **kw):
        return GateOutcome(status="verified", paper=paper)

    monkeypatch.setattr(esc, "check_existence", accept)
    agent(["w:doi:10.1/z"], papers=[web_paper(doi="10.1/z")])
    out = await run(idx, first(cslot()))
    assert out.status == "found" and out.route == ["lookup", "agent"]
    assert out.candidates[0].identity == "verified"


async def test_web_answer_rejected_by_the_existence_check_is_dropped(
    idx, agent, monkeypatch
):
    async def reject(paper, **kw):
        return GateOutcome(status="rejected", paper=None)

    monkeypatch.setattr(esc, "check_existence", reject)
    agent(["w:doi:10.1/z"], papers=[web_paper(doi="10.1/z")])
    old = SlotCandidate(rec=rec("Other", "10.1/o"), identity="unverified")
    out = await run(idx, first(cslot(), "check_needed", candidates=[old], notes=["n1"]))
    assert out.status == "check_needed" and out.candidates == [old]
    assert out.notes == ["n1", "the search agent found nothing better"]


async def test_web_answer_after_the_cutoff_is_dropped(idx, agent):
    from datetime import date

    agent(["w:doi:10.1/z"], papers=[web_paper(year=2022, doi="10.1/z")])
    out = await run(idx, first(cslot()), g=guard(before=date(2021, 1, 1)))
    assert out.status == "none_found" and out.candidates == []
    assert "the search agent found nothing better" in out.notes


async def test_record_matching_exclude_keys_is_dropped(idx, agent):
    from citescout.index.db import title_key

    g = _Guard(frozenset(), frozenset({"10.1/self", title_key(ZORP)}), None)
    for p in (web_paper(doi="10.1/self"), web_paper(title=ZORP)):
        agent(["w:doi:x"], papers=[p])
        out = await run(idx, first(cslot()), g=g)
        assert out.status == "none_found" and out.candidates == []


async def test_tokens_spent_by_a_failing_agent_are_counted(idx, agent, monkeypatch):
    agent(exc=RuntimeError("boom"), tokens=77)
    patch_fill(monkeypatch, first(cslot()))
    out = await fill(idx, cslot())
    assert out.tokens == 77 and "search agent failed: RuntimeError" in out.notes[-1]


# --- content check on the agent's named answer ------------------------------------------


def fit_judge(fit):
    from fakes import FakeLLM

    def handler(system, user, schema):
        return f'{{"fit": "{fit}", "why": "w"}}'

    return FakeLLM(handler)


async def test_lookup_answer_the_content_check_rejects_is_not_found(idx, agent):
    agent(["p:1"])
    slot = cslot(property="a log system")
    out = await run(idx, first(slot), judge=fit_judge("no"))
    assert out.status == "check_needed"
    assert out.candidates[0].identity == "unverified"
    assert any(n.startswith("check:") for n in out.notes)


async def test_lookup_answer_the_content_check_accepts_is_found(idx, agent):
    agent(["p:1"])
    slot = cslot(property="a log system")
    out = await run(idx, first(slot), judge=fit_judge("yes"))
    assert out.status == "found" and out.candidates[0].identity == "verified"


async def test_lookup_answer_without_property_or_switch_is_not_checked(idx, agent):
    agent(["p:1"])
    out = await run(idx, first(cslot()), judge=fit_judge("no"))
    assert out.status == "found"
    off = Settings()
    off.slots.content_check = False
    out = await run(
        idx, first(cslot(property="a log system")), judge=fit_judge("no"), settings=off
    )
    assert out.status == "found"


# --- web page answers ------------------------------------------------------------------


def page(url="http://zorp.example/", times=4):
    return PageSuggestion(
        title="Zorp",
        url=url,
        raw_reference="Zorp",
        times_cited=times,
        bibtex="@misc{z}",
    )


class PageAgent(Agent):
    def __init__(self, pages, **kw):
        super().__init__(**kw)
        self.pages_out = pages

    async def __call__(self, *a, **kw):
        ans = await super().__call__(*a, **kw)
        return ans.model_copy(update={"pages": self.pages_out})


@pytest.fixture
def page_agent(monkeypatch):
    def make(pages, nodes=(), **kw):
        a = PageAgent(pages, nodes=nodes, **kw)
        monkeypatch.setattr(esc, "run_slot_agent", a)
        return a

    return make


async def test_pages_only_is_needs_non_paper_source(idx, page_agent):
    page_agent([page()])
    out = await run(idx, first(cslot(), route=["lookup"]))
    assert out.status == "needs_non_paper_source"
    assert [p.url for p in out.pages] == ["http://zorp.example/"]
    assert out.route == ["lookup", "agent"] and out.agent == USE
    assert out.notes[-1] == "found by the search agent"
    assert out.candidates == []


async def test_pages_and_a_verified_paper_is_found_with_pages(idx, page_agent):
    page_agent([page()], nodes=["p:1"])
    out = await run(idx, first(cslot()))
    assert out.status == "found" and out.candidates[0].identity == "verified"
    assert [p.url for p in out.pages] == ["http://zorp.example/"]


async def test_pages_and_unverified_paper_is_needs_non_paper_source(idx, page_agent):
    page_agent([page()], nodes=["p:99"])  # not in the index: no paper survives
    old = SlotCandidate(rec=rec("Other", "10.1/o"), identity="unverified")
    out = await run(idx, first(cslot(), "check_needed", candidates=[old]))
    assert out.status == "needs_non_paper_source" and out.candidates == [old]


async def test_a_weak_found_result_keeps_its_papers_when_the_agent_finds_pages(
    idx, page_agent
):
    # escalated only because its papers are old: the agent's pages join them, the
    # confirmed papers stay and the result stays "found"
    prior = _class_found([2011, 2014])
    page_agent([page()])  # pages and no paper
    out = await run(idx, prior)
    assert out.status == "found"
    assert out.candidates == prior.candidates
    assert [p.url for p in out.pages] == ["http://zorp.example/"]


async def test_page_already_in_the_result_is_not_duplicated(idx, page_agent):
    page_agent([page("http://Zorp.example"), page("http://other.example/")])
    prior = first(cslot(), pages=[page("http://zorp.example/", times=9)])
    out = await run(idx, prior)
    assert [p.url for p in out.pages] == [
        "http://zorp.example/",
        "http://other.example/",
    ]
    assert out.pages[0].times_cited == 9


async def test_no_pages_and_nothing_usable_is_unchanged(idx, agent):
    agent(["p:99"])
    out = await run(idx, first(cslot()))
    assert out.status == "none_found" and out.pages == []
    assert out.notes[-1] == "the search agent found nothing better"


def fit_seq(fits):
    from fakes import FakeLLM

    fits = list(fits)
    return FakeLLM(lambda system, user, schema: f'{{"fit": "{fits.pop(0)}"}}')


async def _three_web(idx, agent, monkeypatch, fits):
    async def accept(paper, **kw):
        return GateOutcome(status="verified", paper=paper)

    monkeypatch.setattr(esc, "check_existence", accept)
    papers = [
        web_paper(title=f"Zorp {t}: logs", doi=f"10.1/{t}") for t in ("a", "b", "c")
    ]
    agent([p.key for p in papers], papers=papers)
    judge = fit_seq(fits)
    out = await run(idx, first(cslot(property="a log system")), judge=judge)
    return out, judge


async def test_escalate_no_then_yes_is_found_with_the_soft_note(
    idx, agent, monkeypatch
):
    out, _ = await _three_web(idx, agent, monkeypatch, ["no", "yes"])
    assert out.status == "found"
    assert out.candidates[0].rec.paper.title == "Zorp b: logs"
    assert esc.MOVED_NOTE in out.notes
    assert not any(n.startswith("check:") for n in out.notes)


async def test_escalate_no_then_unsure_is_check_needed(idx, agent, monkeypatch):
    out, _ = await _three_web(idx, agent, monkeypatch, ["no", "unsure"])
    assert out.status == "check_needed" and esc.MISMATCH_NOTE in out.notes
    assert len(out.candidates) == 3


async def test_escalate_no_no_leaves_the_third_unchecked_check_needed(
    idx, agent, monkeypatch
):
    out, judge = await _three_web(idx, agent, monkeypatch, ["no", "no"])
    assert len(judge.calls) == 2
    assert out.status == "check_needed" and esc.MISMATCH_NOTE in out.notes


async def test_escalate_counts_the_content_check_tokens(idx, agent):
    agent(["p:1"], tokens=7)
    out = await _fill_fit(idx, "yes")
    assert out.tokens >= 7 + 10  # the agent's 7 and the check's 10 (FakeLLM)


async def _fill_fit(idx, fit):
    return await _fill_slot(
        cslot(property="a log system"), SENT, make_deps(idx, fit_judge(fit)),
        Settings(), None, guard(), _CiteKeys(), True, hit=None,
    )  # fmt: skip


# --- effort -----------------------------------------------------------------------------


async def test_auto_effort_is_picked_from_the_first_result(idx, agent):
    a = agent([])
    await run(idx, first(cslot()))  # a name, no candidate, no page
    assert a.calls[0][2]["effort"] == "high"
    a = agent([])
    await run(idx, first(cslot(), pages=[page()]))
    assert a.calls[0][2]["effort"] == "low"


async def test_fixed_effort_overrides_the_pick(idx, agent):
    a = agent([])
    s = Settings()
    s.slots.agent_effort = "medium"
    await run(idx, first(cslot()), settings=s)
    assert a.calls[0][2]["effort"] == "medium"


async def test_what_ran_degraded_in_the_agent_reaches_the_spots_result(
    idx, monkeypatch
):
    """A search without vectors, or a tool that failed because of a bug, while the
    agent worked makes the spot's result not final, whatever the agent answered."""
    from citescout.journal import is_final

    async def agent_with_marks(slot, sentence, tools, llm, ctxindex, cfg, **kw):
        return AgentAnswer(
            nodes=[],
            papers=[],
            why="w",
            use=USE,
            degraded=["web:openalex", "defect:read"],
        )

    monkeypatch.setattr(esc, "run_slot_agent", agent_with_marks)
    before = first(cslot())
    before.degraded = ["web:openalex", "dblp"]
    patch_fill(monkeypatch, before)
    out = await fill(idx, cslot())
    assert out.degraded == ["web:openalex", "dblp", "defect:read"]  # united, in order
    assert not is_final(out)


# --- where the agent cannot help: a term no earlier paper cites anything for ---------


class Ctx:
    """A citation-context index answering `works_cited_for` with fixed rows."""

    def __init__(self, rows=(), exc=None):
        self.rows, self.exc, self.asked = list(rows), exc, []

    def works_cited_for(
        self, name, *, before=None, exclude=frozenset(), exclude_keys=frozenset()
    ):
        self.asked.append(name)
        if self.exc is not None:
            raise self.exc
        return self.rows


def cited_row(fallback=False):
    from citescout.pipeline.things import CitedFor

    return CitedFor("p:1", "Some paper", None, False, 3, fallback=fallback)


async def run_ctx(idx, res, ctx, sentence=SENT, settings=None):
    deps = make_deps(idx, quoting_judge(), ctxindex=ctx)
    return await esc.escalate(
        res, sentence, deps, settings or Settings(), None, guard(), _CiteKeys()
    )


BIN = "Binary entropy captures the per-element bit uncertainty."


async def test_a_plain_term_no_paper_cites_is_not_sent_to_the_agent(idx, agent):
    # run 2: "binary entropy", "rolling hashes", "the primal-dual schema" ... 6 runs,
    # about 110k tokens, nothing right written (a Wikipedia page and a 3-page
    # abstract were written wrongly)
    a = agent(["p:1"])
    ctx = Ctx([cited_row(fallback=True)])  # a longer name's row only: not cited
    prior = first(cslot("binary entropy", "term"), "check_needed")
    out = await run_ctx(idx, prior, ctx, sentence=BIN)
    assert a.calls == [] and ctx.asked == ["binary entropy"]
    assert out.status == "check_needed" and out.route == ["lookup"]
    assert out.agent is None and out.candidates == prior.candidates
    assert out.notes[-1] == esc.UNCITED_TERM_NOTE.format(thing="binary entropy")
    # also with a fixed effort: there is no reference to look for
    s = Settings()
    s.slots.agent_effort = "high"
    await run_ctx(idx, prior, ctx, sentence=BIN, settings=s)
    assert a.calls == []


async def test_a_named_term_no_paper_cites_gets_one_short_look(idx, agent):
    a = agent([])
    term = cslot("Johnson-Lindenstrauss", "term")
    await run_ctx(idx, first(term, "check_needed"), Ctx())
    assert a.calls[0][2]["effort"] == "low"  # not "high": no candidate, no page
    s = Settings()
    s.slots.agent_effort = "medium"  # a fixed effort is the user's choice
    a = agent([])
    await run_ctx(idx, first(term, "check_needed"), Ctx(), settings=s)
    assert a.calls[0][2]["effort"] == "medium"


async def test_a_cited_term_and_every_name_run_the_agent_as_before(idx, agent):
    a = agent([])
    await run_ctx(idx, first(cslot("binary entropy", "term")), Ctx([cited_row()]), BIN)
    assert a.calls[0][2]["effort"] == "high"
    # a name with no citing paper: the agent settles variants ("FM-Delta vanilla",
    # "Raw Tensor HNSW" in run 2), so it runs, and the index is not even asked
    a, ctx = agent([]), Ctx()
    await run_ctx(idx, first(cslot("Zorp vanilla")), ctx)
    assert a.calls[0][2]["effort"] == "high" and ctx.asked == []


async def test_without_a_context_index_nothing_is_decided_from_it(idx, agent):
    from citescout.pipeline.things import EmptyContextIndex

    for ctx in (None, EmptyContextIndex(), Ctx(exc=RuntimeError("db gone"))):
        a = agent([])
        await run_ctx(idx, first(cslot("binary entropy", "term")), ctx, sentence=BIN)
        assert a.calls and a.calls[0][2]["effort"] == "high", ctx


def test_agent_plan_table():
    plain, named = cslot("rolling hashes", "term"), cslot("ILP", "term")
    assert esc.agent_plan(plain, SENT, False) == "skip"
    assert esc.agent_plan(named, SENT, False) == "short"
    assert esc.agent_plan(plain, SENT, True) is None
    assert esc.agent_plan(plain, SENT, None) is None  # nothing known: run as chosen
    for att in ("name", "class", "claim", "authors"):
        assert esc.agent_plan(cslot("rolling hashes", att), SENT, False) is None
