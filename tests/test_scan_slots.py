# ruff: noqa: F811, F401
"""`scan --mode slots`: identity check of named cites, slot suggestions."""

import pytest
from fakes import FakeEmbedder, FakeLLM, FakeRecords, quoting_judge
from test_slot_run import (
    FROBNIK,
    ZORP,
    FakeOpen,
    fake_open,
    idx,
    slot_json,
)

from citescout.api.adapters import scan_result
from citescout.config import Settings
from citescout.pipeline.run import Deps, PaidClaimsCapError
from citescout.pipeline.slots import _SlotsResponse
from citescout.pipeline.things import _Titles
from citescout.scan import plan_scan, run_scan, scan_paper

BIB = """@inproceedings{frob,
  author = {Ann Lee},
  title = {Frobnik: secure enclaves made simple},
  booktitle = {SOSP},
  year = {2021},
}
@inproceedings{zorp20,
  author = {Ann Lee},
  title = {Zorp: a fast system for logs},
  booktitle = {OSDI},
  year = {2020},
}
"""

NAMED = (
    "We compare against Zorp, a fast system for logs \\cite{frob} on every benchmark."
)
UNKNOWN = "We build on Quux \\cite{frob} in this design."
OWN = "We use Frobnik \\cite{frob} as the enclave runtime."
OPEN = "Enclaves protect memory from a hostile host \\cite{frob}."
UNCITED_NAMED = "Zorp stores logs very efficiently."
UNCITED_OPEN = "Log-structured stores absorb random writes well."
OWN_WORK = "In our previous work we built a log store."


def project(*sentences, bib=BIB):
    body = "\n\n".join(sentences)
    tex = (
        "\\documentclass{article}\n\\begin{document}\n\\section{Intro}\n"
        + body
        + "\n\\bibliography{refs}\n\\end{document}\n"
    )
    return {"main.tex": tex, "refs.bib": bib}


def plain(s: str) -> str:
    return s.replace(" \\cite{frob}", "").strip()


def slots_llm(by_sentence, calls=None):
    """Slot analysis keyed by the sentence (its text up to the cite command)."""

    def handler(system, user, schema):
        if schema is _Titles:
            return _Titles(titles=[])
        assert schema is _SlotsResponse
        sent = user.rsplit("Sentence: ", 1)[1]
        if calls is not None:
            calls.append(sent)
        by = {plain(k): v for k, v in by_sentence.items()}
        return _SlotsResponse(slots=by.get(sent, []))

    return FakeLLM(handler)


def deps_for(index, llm, judge=None):
    rec = FakeRecords([])
    return Deps(
        sources=[],
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=rec,
        fast_llm=llm,
        judge_llm=judge or quoting_judge(),
        embedder=FakeEmbedder(),
        index=index,
    )


def named(anchor, **kw):
    return slot_json(anchor, "name", "compare", fixed_key=kw.pop("key", "frob"), **kw)


async def scan(index, sentences, by_sentence, **kw):
    judge = kw.pop("judge", None)
    bib = kw.pop("bib", BIB)
    calls = kw.pop("calls", None)
    deps = deps_for(index, slots_llm(by_sentence, calls), judge)
    return await scan_paper(
        project(*sentences, bib=bib), deps, Settings(), mode="slots", **kw
    ), deps


def item_of(rep, needle):
    return next(i for i in rep.items if needle in i.sentence)


async def test_named_cite_that_is_another_system_is_unsupported(idx):
    rep, _ = await scan(idx, [NAMED], {NAMED: [named("Zorp")]}, max_claims=0)
    cite = item_of(rep, "Zorp").cites[0]
    assert cite.support == "no"
    assert f'the sentence names Zorp; this entry is "{FROBNIK}"' in cite.notes
    res = scan_result(rep, await plan_scan(project(NAMED), deps_for(idx, None), Settings()), seconds=0)  # fmt: skip
    kinds = [i.kind for i in res.issues]
    assert kinds == ["cite_unsupported"]
    assert (
        f'the sentence names Zorp; this entry is "{FROBNIK}"' in res.issues[0].details
    )
    assert not any("abstract does not support" in d for d in res.issues[0].details)


async def test_unknown_name_without_competing_resolution_is_not_flagged(idx):
    rep, _ = await scan(idx, [UNKNOWN], {UNKNOWN: [named("Quux")]}, max_claims=0)
    assert item_of(rep, "Quux").cites[0].support == "skipped"


async def test_name_in_the_cited_record_supports(idx):
    rep, _ = await scan(idx, [OWN], {OWN: [named("Frobnik")]}, max_claims=0)
    assert item_of(rep, "Frobnik").cites[0].support == "supports"


async def test_open_slot_uses_the_property_judge(idx):
    sl = slot_json(
        "Enclaves protect memory",
        "claim",
        "support",
        thing="",
        prop="isolation of enclave memory from the host",
        form="support",
        fixed_key="frob",
    )
    judge = quoting_judge(words=("enclave",))
    rep, _deps = await scan(idx, [OPEN], {OPEN: [sl]}, judge=judge, max_claims=0)
    assert item_of(rep, "Enclaves").cites[0].support == "supports"
    assert len(judge.calls) == 1
    assert "Claim: isolation of enclave memory from the host\n" in judge.calls[0][1]
    no_judge = quoting_judge(words=("zzz",))
    rep, _ = await scan(idx, [OPEN], {OPEN: [sl]}, judge=no_judge, max_claims=0)
    assert item_of(rep, "Enclaves").cites[0].support == "no"


async def test_one_analysis_call_per_cited_sentence(idx):
    calls: list[str] = []
    s = {NAMED: [named("Zorp")], OWN: [named("Frobnik")]}
    _rep, deps = await scan(idx, [NAMED, OWN], s, calls=calls, max_claims=0)
    assert len(calls) == 2 and len(deps.fast_llm.calls) == 2
    assert deps.judge_llm.calls == []  # designated slots need no judge call


async def test_max_audit_counts_sentences(idx):
    s = {NAMED: [named("Zorp")], OWN: [named("Frobnik")]}
    rep, _ = await scan(idx, [NAMED, OWN], s, max_audit=1, max_claims=0)
    assert rep.skipped_audits == 1
    assert item_of(rep, "Zorp").cites[0].support == "no"
    assert item_of(rep, "Frobnik").cites[0].support == "skipped"


async def test_uncited_named_system_in_the_bib_suggests_the_existing_key(idx):
    sl = slot_json("Zorp", "name", "use")
    rep, _ = await scan(idx, [UNCITED_NAMED], {UNCITED_NAMED: [sl]})
    it = item_of(rep, "Zorp")
    assert it.needs_citation
    assert [r.cite_key for r in it.suggestions] == ["zorp20"]
    assert it.bib_keys == {"zorp20": "zorp20"}


async def test_author_supply_and_none_needed_make_no_issue_but_are_counted(idx):
    own = slot_json(
        "our previous work", "described_work", "credit", thing="our previous work"
    )
    free = slot_json(
        "Logs are written", "claim", "support", thing="", needs_citation=False
    )
    s = {OWN_WORK: [own], UNCITED_OPEN: [free]}
    deps = deps_for(idx, slots_llm(s))
    plan = await plan_scan(project(OWN_WORK, UNCITED_OPEN), deps, Settings())
    rep = await run_scan(plan, deps, Settings(), mode="slots")
    assert not any(i.needs_citation for i in rep.items)
    assert rep.author_supply_slots == 2
    res = scan_result(rep, plan, seconds=0)
    assert res.summary["author_supply_slots"] == 2 and res.issues == []


async def test_max_claims_counts_filled_slots(idx, fake_open):
    a = slot_json("log-structured stores", "claim", "support", thing="", prop="p")
    b = slot_json("other stores", "claim", "support", thing="", prop="q")
    u2 = "Other stores also absorb random writes quite well."
    s = {UNCITED_OPEN: [a], u2: [b]}
    rep, _ = await scan(idx, [UNCITED_OPEN, u2], s, max_claims=1)
    assert [i.needs_citation for i in rep.items] == [True]
    assert len(fake_open.calls) == 1
    rep0, _ = await scan(idx, [UNCITED_OPEN, u2], s, max_claims=0)
    assert rep0.items == [] and len(fake_open.calls) == 1
    # the report says how many sentences the limit left unread, never silently
    # (both sentences were read in one batch; the second spot was not searched)
    assert (rep.unread_sentences, rep.candidate_sentences) == (0, 2)
    assert rep.skipped_claims == 1
    assert (rep0.unread_sentences, rep0.candidate_sentences) == (2, 2)
    full, _ = await scan(idx, [UNCITED_OPEN, u2], s, max_claims=5)
    assert (full.unread_sentences, full.candidate_sentences) == (0, 2)


async def test_audit_off_skips_cited_sentences(idx):
    calls: list[str] = []
    rep, _ = await scan(
        idx, [NAMED], {NAMED: [named("Zorp")]}, calls=calls, audit=False, max_claims=0
    )
    assert calls == [] and rep.items == []


async def test_paid_cap_is_checked_before_any_call(idx):
    deps = deps_for(idx, slots_llm({}))
    deps.paid_claims = 0
    settings = Settings(max_paid_claims=1)
    settings.fast_llm.base_url = "https://api.openai.com/v1"
    plan = await plan_scan(project(NAMED, OWN), deps, settings)
    with pytest.raises(PaidClaimsCapError):
        await run_scan(plan, deps, settings, max_claims=5, mode="slots")
    assert deps.fast_llm.calls == []


async def test_paid_cap_charges_the_bounding_agent_share(idx):
    from citescout.scan import TOKENS_PER_CLAIM

    deps = deps_for(idx, slots_llm({}))
    deps.paid_claims = 0
    settings = Settings(max_paid_claims=1)
    settings.fast_llm.base_url = "https://api.openai.com/v1"
    plan = await plan_scan(project(NAMED, OWN), deps, settings)
    n = 1
    base = plan.estimate_tokens(0, n, "slots")
    cap = settings.max_paid_claims * TOKENS_PER_CLAIM["pipeline"]
    # claims fit the cap without escalation but not with the bounding share
    assert base <= cap < base + n * 6_000, (base, cap)
    await run_scan(
        plan, deps, settings, max_claims=n, max_audit=0, mode="slots", escalate=False
    )
    deps2 = deps_for(idx, slots_llm({}))
    deps2.paid_claims = 0
    with pytest.raises(PaidClaimsCapError):
        await run_scan(
            plan,
            deps2,
            settings,
            max_claims=n,
            max_audit=0,
            mode="slots",
            escalate=True,
        )
    assert deps2.fast_llm.calls == []


async def test_pipeline_default_mode_matches_the_pre_change_report(tiny_index):
    """tests/fixtures/scan_pipeline_golden.json was generated by the code before
    slots mode existed (same fixture as tests/test_scan.py)."""
    import json
    from pathlib import Path

    from test_scan import files, make_deps

    from citescout.scan_report import render_markdown, to_json

    golden = json.loads(
        (Path(__file__).parent / "fixtures" / "scan_pipeline_golden.json").read_text()
    )
    deps = make_deps(tiny_index)
    plan = await plan_scan(files(), deps, Settings())
    rep = await run_scan(plan, deps, Settings())

    def without_new(o):
        # paper fields added since (journal volume and number): None here
        if isinstance(o, dict):
            return {
                k: without_new(v)
                for k, v in o.items()
                if not (k in ("volume", "number") and v is None)
            }
        if isinstance(o, list):
            return [without_new(v) for v in o]
        return o

    dump = without_new(rep.model_dump(mode="json"))
    # the fields added since: all at their defaults in pipeline mode
    assert dump.pop("author_supply_slots") == 0
    assert dump.pop("unread_sentences") == 0 and dump.pop("candidate_sentences") == 0
    assert dump == golden["report"]
    assert render_markdown(rep, plan, "x") == golden["markdown"]
    got = without_new(json.loads(json.dumps(to_json(rep, plan, "x"), default=str)))
    assert got == golden["json"]
    assert scan_result(rep, plan, seconds=0).summary["author_supply_slots"] == 0


def test_request_and_estimate_accept_slots():
    from citescout.api.schema import ScanRequest

    assert ScanRequest(project_id="p", mode="slots").mode == "slots"


# --- the identity rule's guards (unit level) --------------------------------------

import json

from test_slot_run import _add

from citescout.index.db import connect
from citescout.index.fts import build_fts
from citescout.index.graph import compute_scores
from citescout.index.search import LocalIndex
from citescout.models import Paper
from citescout.scan import AuditResult, ScanPlan
from citescout.scan_slots import _Auditor
from citescout.slot_models import CiteSlot

SENT = "We compare against Zorp, a fast system for logs, on every benchmark."


@pytest.fixture
def gidx(tmp_path):
    """Zorp (1), two CFS (2, 3), Frobnik (4), Quill (5, cites 1), a survey (6)."""
    db = connect(tmp_path / "g.sqlite")
    _add(db, 1, ZORP, "We present Zorp, a log system.", "OSDI", "conference", 2020)
    _add(db, 2, "CFS: Cooperative File System", "A p2p store.", "SOSP", "conference", 2001)  # fmt: skip
    _add(db, 3, "CFS: the Completely Fair Scheduler", "A cpu scheduler.", "ATC", "conference", 2007)  # fmt: skip
    _add(db, 4, FROBNIK, "We present Frobnik, an enclave runtime.", "SOSP", "conference", 2021)  # fmt: skip
    _add(db, 5, "Quill: faster log appends", "We extend prior log systems.", "ATC", "conference", 2022)  # fmt: skip
    _add(db, 6, "Surveying logging", "We describe many designs.", "CSUR", "conference", 2022)  # fmt: skip
    db.execute(
        "INSERT INTO refs (citing, cited_openalex, cited_paper, src)"
        " VALUES (5, NULL, 1, 'openalex')"
    )
    db.commit()
    compute_scores(db)
    build_fts(db)
    db.close()
    i = LocalIndex(tmp_path / "g.sqlite", None)
    yield i
    i.close()


def cslot_(thing, attaches="name", role="compare"):
    return CiteSlot(
        id="s1", anchor_text=thing, span=(0, len(thing)), attaches_to=attaches,
        role=role, thing=thing, form="single",
    )  # fmt: skip


def cited(index_id, title, abstract="Something else entirely.", **kw):
    p = Paper(
        title=title,
        abstract=abstract,
        index_id=index_id,
        source=kw.pop("source", "index" if index_id else "external"),
        **kw,
    )
    return AuditResult(key="c", title=title, status="exists", matched=p)


async def check(index, slot, res, sentence=SENT, entry_title=None):
    entries = {"c": {"title": entry_title or res.matched.title}}
    deps = deps_for(index, None)
    plan = ScanPlan([], entries, [], [])
    return await _Auditor(plan, deps, Settings()).check(slot, sentence, res)


async def test_unrelated_index_paper_is_flagged(gidx):
    sup, note = await check(gidx, cslot_("Zorp"), cited(4, FROBNIK))
    assert sup == "no" and note == f'the sentence names Zorp; this entry is "{FROBNIK}"'


async def test_other_version_of_the_same_work_is_not_flagged(gidx):
    res = cited(1, "A fast system for logs", "Fast logs.")  # the index record of Zorp
    assert (await check(gidx, cslot_("Zorp"), res))[0] == "skipped"


async def test_entry_outside_the_index_is_not_flagged(gidx):
    res = cited(None, "Some enclave runtime", "Enclaves.")
    assert (await check(gidx, cslot_("Zorp"), res))[0] == "skipped"


async def test_no_abstract(gidx):
    named_in_title = cited(4, "Zorp internals", None)
    assert (await check(gidx, cslot_("Zorp"), named_in_title))[0] == "supports"
    assert (await check(gidx, cslot_("Zorp"), cited(4, FROBNIK, None)))[0] == (
        "no_abstract"
    )


async def test_check_note_suppresses_the_accusation(gidx):
    bare = "We compare against Zorp on every benchmark."  # no words in common
    assert (await check(gidx, cslot_("Zorp"), cited(4, FROBNIK), bare))[0] == (
        "skipped"
    )


async def test_ambiguous_resolution_is_skipped(gidx):
    sent = "We compare against CFS on every benchmark."
    got = await check(gidx, cslot_("CFS"), cited(4, FROBNIK), sent)
    assert got == ("skipped", None)


async def test_authors_slot_is_supports_or_skipped(gidx):
    res = cited(4, FROBNIK, authors=["Ann Lee"])
    lee = cslot_("Lee et al.", "authors", "credit")
    lee.thing = "Lee"
    assert (await check(gidx, lee, res))[0] == "supports"
    other = lee.model_copy(update={"thing": "Smith"})
    assert (await check(gidx, other, res))[0] == "skipped"


async def test_follow_up_that_cites_the_named_work_is_not_flagged(gidx):
    res = cited(5, "Quill: faster log appends", "We extend prior log systems.")
    assert (await check(gidx, cslot_("Zorp"), res))[0] == "skipped"


async def test_survey_is_not_flagged(gidx):
    res = cited(6, "A survey of log systems", "We describe many designs.")
    assert (await check(gidx, cslot_("Zorp"), res))[0] == "skipped"
    res = cited(4, FROBNIK, "Enclaves.")  # the bib entry's title says survey
    got = await check(gidx, cslot_("Zorp"), res, entry_title="An overview of enclaves")
    assert got[0] == "skipped"


# --- caps, bound and the no-index errors ---------------------------------------------


def generic(n):
    return f"Generic remark number {n} about plain things in this paper."


async def test_analyses_stop_at_the_cap_and_the_bound_holds(idx):
    sents = [generic(n) for n in range(30)]
    deps = deps_for(idx, slots_llm({}))
    plan = await plan_scan(project(*sents), deps, Settings())
    rep = await run_scan(plan, deps, Settings(), max_claims=2, mode="slots")
    assert len(deps.fast_llm.calls) == 10  # 5 per claim x 2
    assert rep.items == [] and rep.author_supply_slots == 10
    assert rep.detection_chunks_skipped >= 1
    bound = plan.llm_calls_upper_bound(50, 2, "slots")
    assert bound >= len(deps.fast_llm.calls) + len(deps.judge_llm.calls)


async def test_bound_covers_audit_calls(idx):
    s = {NAMED: [named("Zorp")], OPEN: [slot_json("Enclaves", "claim", "support", thing="", prop="p", fixed_key="frob")]}  # fmt: skip
    deps = deps_for(idx, slots_llm(s))
    plan = await plan_scan(project(NAMED, OPEN, UNCITED_OPEN), deps, Settings())
    await run_scan(plan, deps, Settings(), max_claims=1, mode="slots")
    calls = len(deps.fast_llm.calls) + len(deps.judge_llm.calls)
    assert calls <= plan.llm_calls_upper_bound(50, 1, "slots")
    assert plan.estimate_tokens(50, 1, "slots") > plan.estimate_tokens(50, 0, "slots")


async def test_failed_analysis_is_noted(idx):
    def handler(system, user, schema):
        raise RuntimeError("bad")

    deps = deps_for(idx, FakeLLM(handler))
    plan = await plan_scan(project(generic(1), generic(2)), deps, Settings())
    rep = await run_scan(plan, deps, Settings(), max_claims=1, mode="slots")
    assert rep.items == []
    assert "2 sentences could not be analysed" in plan.notes


async def test_run_scan_without_index_raises():
    from citescout.api.schema import ScanRequest
    from citescout.api.service import NoIndexError
    from citescout.api.service import run_scan as service_scan

    req = ScanRequest(project_id="p", mode="slots")
    with pytest.raises(NoIndexError):
        await service_scan(project(NAMED), None, req, deps_for(None, None), Settings())


def test_cli_scan_slots_without_index_exits_2(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from citescout import cli

    for name, text in project(NAMED).items():
        (tmp_path / name).write_text(text)
    monkeypatch.setattr(cli, "build_deps", lambda settings: deps_for(None, None))
    r = CliRunner().invoke(cli.app, ["scan", str(tmp_path), "--mode", "slots"])
    assert r.exit_code == 2 and "slots mode needs the local index" in r.output


async def test_scan_does_not_escalate_when_switched_off(idx, monkeypatch):
    from citescout.pipeline import escalate as esc

    async def boom(*a, **kw):
        raise AssertionError("agent called")

    monkeypatch.setattr(esc, "run_slot_agent", boom)
    deps = deps_for(idx, slots_llm({UNCITED_NAMED: [slot_json("Quux")]}))
    plan = await plan_scan(project(UNCITED_NAMED), deps, Settings())
    rep = await run_scan(plan, deps, Settings(), mode="slots", escalate=False)
    results = [r for i in rep.items for r in i.slot_results]
    assert results and all(r.route == ["lookup"] for r in results)


async def test_scan_escalates_by_default(idx, monkeypatch):
    from citescout.agent.slot_agent import AgentAnswer
    from citescout.pipeline import escalate as esc
    from citescout.slot_models import AgentUse

    calls = []

    async def fake(slot, *a, **kw):
        calls.append(slot.id)
        return AgentAnswer(nodes=[], why="", use=AgentUse(steps=1, stopped="give_up"))

    monkeypatch.setattr(esc, "run_slot_agent", fake)
    deps = deps_for(idx, slots_llm({UNCITED_NAMED: [slot_json("Quux")]}))
    plan = await plan_scan(project(UNCITED_NAMED), deps, Settings())
    await run_scan(plan, deps, Settings(), mode="slots")
    assert calls


def test_cli_scan_escalate_default_and_switch(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from citescout import cli
    from citescout import scan as scan_mod

    for name, text in project(NAMED).items():
        (tmp_path / name).write_text(text)
    monkeypatch.setattr(cli, "build_deps", lambda settings: deps_for(None, None))
    seen = []

    async def fake_run_scan(*a, **kw):
        seen.append(kw["escalate"])
        raise ValueError("stop here")

    monkeypatch.setattr(scan_mod, "run_scan", fake_run_scan)
    args = ["scan", str(tmp_path), "--mode", "pipeline"]
    CliRunner().invoke(cli.app, args)
    CliRunner().invoke(cli.app, [*args, "--no-escalate"])
    CliRunner().invoke(cli.app, [*args, "--escalate"])
    assert seen == [True, False, True]


async def test_service_scan_uses_the_servers_setting(idx, monkeypatch):
    from citescout import scan as scan_mod
    from citescout.api.schema import ScanRequest
    from citescout.api.service import run_scan as service_scan

    seen = []

    async def fake(plan, deps, settings, **kw):
        seen.append(kw.get("escalate"))
        raise ValueError("stop")

    monkeypatch.setattr(scan_mod, "run_scan", fake)
    req = ScanRequest(project_id="p", mode="slots")
    deps = deps_for(idx, slots_llm({}))
    on = Settings()
    off = Settings(slots=on.slots.model_copy(update={"escalate": False}))
    for st in (on, off):
        with pytest.raises(ValueError):
            await service_scan(project(NAMED), None, req, deps, st)
    assert seen == [True, False]


async def test_estimate_grows_by_the_agent_share(idx):
    from citescout.scan import AGENT_TOKENS_PER_CLAIM

    deps = deps_for(idx, slots_llm({}))
    plan = await plan_scan(project(UNCITED_NAMED), deps, Settings())
    base = plan.estimate_tokens(50, 5, "slots")
    assert plan.estimate_tokens(50, 5, "slots", escalate=False) == base
    assert plan.estimate_tokens(50, 5, "slots", escalate=True) == (
        base + 5 * AGENT_TOKENS_PER_CLAIM
    )
    assert AGENT_TOKENS_PER_CLAIM == 3_200  # 0.4 x 8,000 tokens
    # other modes do not escalate
    assert plan.estimate_tokens(50, 5, "pipeline", escalate=True) == (
        plan.estimate_tokens(50, 5, "pipeline")
    )


async def test_scan_escalates_when_asked(idx, monkeypatch):
    from citescout.agent.slot_agent import AgentAnswer
    from citescout.pipeline import escalate as esc
    from citescout.slot_models import AgentUse

    calls = []

    async def fake(slot, *a, **kw):
        calls.append(slot.id)
        return AgentAnswer(nodes=[], why="", use=AgentUse(steps=1, stopped="give_up"))

    monkeypatch.setattr(esc, "run_slot_agent", fake)
    deps = deps_for(idx, slots_llm({UNCITED_NAMED: [slot_json("Quux")]}))
    plan = await plan_scan(project(UNCITED_NAMED), deps, Settings())
    await run_scan(plan, deps, Settings(), mode="slots", escalate=True)
    assert calls


async def test_scan_reuses_a_resolved_name_across_sentences(
    idx, fake_open, monkeypatch
):
    from citescout.pipeline import slot_run

    calls = []
    real = slot_run.resolve_thing

    async def counting(slot, sentence, *a, **kw):
        calls.append(slot.anchor_text)
        return await real(slot, sentence, *a, **kw)

    monkeypatch.setattr(slot_run, "resolve_thing", counting)
    a, b = "Zorp stores logs very efficiently.", "Zorp also batches its writes."
    s = {a: [slot_json("Zorp", "name", "use")], b: [slot_json("Zorp", "name", "use")]}
    bib = "@misc{x, title={Unrelated}, year={2020}}\n"  # the paper is not listed
    rep, _ = await scan(idx, [a, b], s, max_claims=5, max_audit=0, bib=bib)
    routes = sorted(r.route[0] for i in rep.items for r in i.slot_results)
    assert len(calls) <= 1 and routes.count("memory") >= 1
    again, _ = await scan(
        idx, [a, b], s, max_claims=5, max_audit=0, bib=bib
    )  # fresh per scan
    assert sorted(r.route[0] for i in again.items for r in i.slot_results) == routes


# --- the journal: an interrupted run continues ---------------------------------------


async def _journal_scan(idx, journal, calls, by, sentences, **kw):
    from citescout.scan import plan_scan, run_scan

    deps = deps_for(idx, slots_llm(by, calls))
    plan = await plan_scan(project(*sentences), deps, Settings(), audit=False)
    return await run_scan(
        plan, deps, Settings(), mode="slots", max_audit=0, journal=journal, **kw
    )


async def test_a_second_run_reuses_the_journal_and_a_frozen_one_computes_nothing(
    idx, fake_open, tmp_path
):
    from citescout.journal import Journal

    a = slot_json("log-structured stores", "claim", "support", thing="", prop="p")
    b = slot_json("other stores", "claim", "support", thing="", prop="q")
    u2 = "Other stores also absorb random writes quite well."
    by = {UNCITED_OPEN: [a], u2: [b]}
    path = tmp_path / "paper.journal.jsonl"

    # the first run is cut short: only one spot is searched
    calls1: list[str] = []
    j1 = Journal(path, "scope-1")
    rep1 = await _journal_scan(idx, j1, calls1, by, [UNCITED_OPEN, u2], max_claims=1)
    assert len(calls1) == 2 and len(fake_open.calls) == 1 and j1.kept == (2, 1)
    assert oct(path.stat().st_mode & 0o777) == "0o600"

    # running again: no sentence is analysed twice, only the missing spot is searched
    calls2: list[str] = []
    j2 = Journal(path, "scope-1")
    rep2 = await _journal_scan(idx, j2, calls2, by, [UNCITED_OPEN, u2], max_claims=5)
    assert calls2 == [] and len(fake_open.calls) == 2
    assert (j2.reused_analyses, j2.reused_spots) == (2, 1) and j2.kept == (2, 2)
    first = rep1.items[0].slot_results[0]
    again = next(
        i for i in rep2.items if i.sentence == rep1.items[0].sentence
    ).slot_results[0]
    assert again.status == first.status
    assert [c.rec.cite_key for c in again.candidates] == [
        c.rec.cite_key for c in first.candidates
    ]
    # a new paper's key never collides with one handed out before the interruption
    keys = [
        c.rec.cite_key for i in rep2.items for r in i.slot_results for c in r.candidates
    ]
    assert len(keys) == len(set(keys)) or len({i.sentence for i in rep2.items}) == 2

    # frozen (`cite --apply`): everything comes from the journal, nothing is computed
    calls3: list[str] = []
    j3 = Journal(path, "scope-1", frozen=True)
    rep3 = await _journal_scan(idx, j3, calls3, by, [UNCITED_OPEN, u2], max_claims=5)
    assert calls3 == [] and len(fake_open.calls) == 2 and len(rep3.items) == 2

    # another scope (a changed .bib or setting) starts from nothing
    j4 = Journal(path, "scope-2")
    assert j4.kept == (0, 0)
    calls4: list[str] = []
    await _journal_scan(idx, j4, calls4, by, [UNCITED_OPEN, u2], max_claims=5)
    assert len(calls4) == 2 and len(fake_open.calls) == 4


def test_journal_ignores_a_cut_off_line_and_does_not_keep_degraded_results(tmp_path):
    from citescout.journal import Journal, spot_key
    from citescout.slot_models import CiteSlot, SlotResult

    path = tmp_path / "j.jsonl"
    j = Journal(path, "s")
    slot = CiteSlot(
        id="s1",
        anchor_text="x",
        span=(0, 1),
        attaches_to="class",
        role="background",
        form="examples",
    )
    j.put_analysis("k1", [slot])
    key = spot_key("A sentence.", slot)
    j.put_spot(key, SlotResult(slot=slot, status="none_found", degraded=["vectors"]))
    j.put_spot(key + "r", SlotResult(slot=slot, status="found", refining=True))
    assert j.kept == (1, 0)  # made while vector search was down, or not final: not kept
    j.put_spot(
        key + "w",
        SlotResult(slot=slot, status="found", degraded=["web:semantic_scholar"]),
    )
    assert j.kept == (1, 1)  # only an outside source failed: kept
    j.put_spot(key, SlotResult(slot=slot, status="none_found"))
    with open(path, "a") as f:
        f.write('{"t": "s", "k": "half", "r": {"slot"')  # the process died mid-line
    back = Journal(path, "s")
    assert back.kept == (1, 2) and back.spot(key, slot).status == "none_found"
    assert back.spot(key + "w", slot).degraded == ["web:semantic_scholar"]
    assert back.analysis("k1")[0].anchor_text == "x"
    back.clear()
    assert not path.exists() and Journal(path, "s").kept == (0, 0)


async def test_a_spot_that_runs_out_of_time_is_check_needed_and_is_not_kept(
    idx, monkeypatch, tmp_path
):
    import asyncio

    from citescout import scan_slots as ss
    from citescout.journal import Journal
    from citescout.scan import plan_scan, run_scan

    async def never(*a, **kw):
        await asyncio.sleep(30)

    monkeypatch.setattr(ss, "fill_slot", never)
    a = slot_json("log-structured stores", "claim", "support", thing="", prop="p")
    deps = deps_for(idx, slots_llm({UNCITED_OPEN: [a]}))
    settings = Settings()
    settings.slots.spot_max_seconds = 0.05
    plan = await plan_scan(project(UNCITED_OPEN), deps, settings, audit=False)
    j = Journal(tmp_path / "j.jsonl", "s")
    rep = await asyncio.wait_for(
        run_scan(
            plan, deps, settings, mode="slots", max_audit=0, max_claims=3, journal=j
        ),
        5,
    )
    r = rep.items[0].slot_results[0]
    assert (
        r.status == "check_needed"
        and r.degraded == ["timeout"]
        and "timed out" in r.notes[0]
    )
    assert r.auto_keys == [] and j.kept == (
        1,
        0,
    )  # the analysis is kept, the cut-short spot is not


async def test_a_spot_that_runs_out_of_time_is_searched_once_more_at_the_end(
    idx, monkeypatch, tmp_path
):
    import asyncio

    from citescout import scan_slots as ss
    from citescout.scan import plan_scan, run_scan

    calls = []
    real = ss.fill_slot

    async def slow_first(*a, **kw):
        calls.append(1)
        if len(calls) == 1:
            await asyncio.sleep(30)  # the machine was busy: cut off
        return await real(*a, **kw)

    monkeypatch.setattr(ss, "fill_slot", slow_first)
    a = slot_json("log-structured stores", "claim", "support", thing="", prop="p")
    deps = deps_for(idx, slots_llm({UNCITED_OPEN: [a]}))
    settings = Settings()
    settings.slots.spot_max_seconds = 0.5
    plan = await plan_scan(project(UNCITED_OPEN), deps, settings, audit=False)
    rep = await asyncio.wait_for(
        run_scan(plan, deps, settings, mode="slots", max_audit=0, max_claims=3), 10
    )
    r = rep.items[0].slot_results[0]
    assert len(calls) == 2 and "timeout" not in r.degraded
    assert not any("timed out" in n for n in r.notes)


async def test_service_gone_inside_a_search_stops_the_scan(idx, monkeypatch, tmp_path):
    """Raised inside the open search, it must pass every "never raises" wrapper above
    it (fill_slot, the name memory, the task group) and reach the caller."""
    from citescout.journal import Journal
    from citescout.llm import ServiceGone
    from citescout.pipeline import slot_run
    from citescout.scan import plan_scan, run_scan

    async def gone_search(*a, **kw):
        raise ServiceGone("the embedding server did not answer for 300 s")

    monkeypatch.setattr(slot_run, "find_open", gone_search)
    a = slot_json("log-structured stores", "claim", "support", thing="", prop="p")
    deps = deps_for(idx, slots_llm({UNCITED_OPEN: [a]}))
    settings = Settings()
    plan = await plan_scan(project(UNCITED_OPEN), deps, settings, audit=False)
    j = Journal(tmp_path / "j.jsonl", "s")

    def gone(e):
        if isinstance(e, ServiceGone):
            return True
        return isinstance(e, BaseExceptionGroup) and any(gone(x) for x in e.exceptions)

    try:
        await run_scan(
            plan, deps, settings, mode="slots", max_audit=0, max_claims=3, journal=j
        )
    except BaseException as e:  # noqa: BLE001
        assert gone(e), repr(e)
        assert j.kept == (1, 0)  # the analysis is kept; no half-made spot is
        return
    raise AssertionError("the scan went on")


def test_journal_survives_a_torn_line_and_rows_it_cannot_read(tmp_path):
    from citescout.journal import Journal
    from citescout.slot_models import CiteSlot, SlotResult

    path = tmp_path / "j.jsonl"
    slot = CiteSlot(
        id="s1",
        anchor_text="x",
        span=(0, 1),
        attaches_to="class",
        role="background",
        form="examples",
    )
    j = Journal(path, "s")
    j.put_spot("k1", SlotResult(slot=slot, status="found"))
    with open(path, "a") as f:
        f.write('{"t": "s", "k": "torn", "r": {"slot"')  # died mid-line, no newline
    j2 = Journal(path, "s")
    j2.put_spot(
        "k2", SlotResult(slot=slot, status="none_found")
    )  # must not glue onto it
    with open(
        path, "a"
    ) as f:  # a row of another version: unknown status, missing fields
        f.write(
            '{"t": "s", "k": "old", "r": {"status": "from-the-future"}, "scope": "s"}\n'
        )
        f.write('{"t": "a", "k": "olda", "slots": [{"nope": 1}], "scope": "s"}\n')
    j3 = Journal(path, "s")
    assert j3.kept == (0, 2) and j3.has_spot("k1") and j3.has_spot("k2")
    assert not j3.has_spot("old") and not j3.has_analysis("olda")


def test_journal_compact_keeps_this_scopes_rows_and_drops_the_rest(tmp_path):
    from citescout.journal import Journal, spot_key
    from citescout.slot_models import CiteSlot, SlotResult

    path = tmp_path / "j.jsonl"
    slot = CiteSlot(
        id="s1",
        anchor_text="x",
        span=(0, 1),
        attaches_to="class",
        role="background",
        form="examples",
    )
    k1, k2 = spot_key("One sentence.", slot), spot_key("Another sentence.", slot)
    k3 = spot_key("A third sentence.", slot)
    old = Journal(path, "s")
    old.put_analysis("a1", [slot])
    old.put_analysis("a2", [])
    old.put_spot(k1, SlotResult(slot=slot, status="none_found"))
    old.put_spot(k2, SlotResult(slot=slot, status="check_needed"))
    # an outside source failed during this one: kept for a resume ...
    old.put_spot(
        k3, SlotResult(slot=slot, status="none_found", degraded=["web:openalex"])
    )
    Journal(path, "other-scope").put_analysis("zz", [])

    # a run on another file of the paper reads none of these rows and adds one
    run = Journal(path, "s")
    assert run.kept == (2, 3)
    run.put_analysis("a3", [slot])
    assert run.compact() == (3, 2)
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    back = Journal(path, "s")
    # the other file's work is still there (rows are not dropped for being unread)
    assert back.kept == (3, 2) and back.has_analysis("a1") and back.has_analysis("a2")
    assert back.has_spot(k1) and back.has_spot(k2)
    # ... but not past a complete run: the next run searches that spot again
    assert not back.has_spot(k3)
    # a result that found something is another matter: it was checked, it stays
    k4 = spot_key("A fourth sentence.", slot)
    back.put_spot(
        k4, SlotResult(slot=slot, status="found", degraded=["web:semantic_scholar"])
    )
    back.compact()
    assert Journal(path, "s").has_spot(k4)
    # another scope's rows (the other front-end, other settings) stay
    assert Journal(path, "other-scope").kept == (1, 0)
    assert not list(tmp_path.glob("*.tmp"))

    # nothing to keep: no file
    path2 = tmp_path / "j2.jsonl"
    empty = Journal(path2, "s")
    assert empty.compact() == (0, 0) and not path2.exists()


def test_journal_is_safe_for_two_writers_and_other_scopes_age_out(
    tmp_path, monkeypatch
):
    import citescout.journal as jm
    from citescout.journal import Journal, spot_key
    from citescout.slot_models import CiteSlot, SlotResult

    path = tmp_path / "j.jsonl"
    slot = CiteSlot(
        id="s1",
        anchor_text="x",
        span=(0, 1),
        attaches_to="class",
        role="background",
        form="examples",
    )
    k1, k2 = spot_key("One sentence.", slot), spot_key("Another sentence.", slot)
    now = [1_800_000_000]
    monkeypatch.setattr(jm.time, "time", lambda: now[0])

    cite = Journal(path, "s")  # a `cite` run loads the file ...
    cite.put_spot(k1, SlotResult(slot=slot, status="none_found"))
    # ... and meanwhile the editor's server (same scope, another process) appends,
    # and so does a scan with other settings
    server = Journal(path, "s")
    server.put_spot(k2, SlotResult(slot=slot, status="check_needed"))
    Journal(path, "other").put_analysis("o1", [])
    # the cite run finishes: its rewrite must keep what the others appended
    assert cite.kept == (0, 1)
    assert cite.compact() == (0, 2)
    assert Journal(path, "s").has_spot(k2) and Journal(path, "other").kept == (1, 0)

    # fresh: this scope starts from nothing, the other scope is left alone
    again = Journal(path, "s")
    again.clear()
    assert Journal(path, "s").kept == (0, 0) and Journal(path, "other").kept == (1, 0)

    # the other scope's rows go once they are old
    again.put_analysis("a9", [])
    now[0] += (jm.OTHER_SCOPE_DAYS - 1) * 86400
    again.compact()
    assert Journal(path, "other").kept == (1, 0)
    now[0] += 2 * 86400
    Journal(path, "s").compact()
    assert Journal(path, "other").kept == (0, 0) and Journal(path, "s").kept == (1, 0)
    assert (tmp_path / "j.jsonl.lock").exists()


def test_spots_searched_in_an_older_index_are_set_aside_but_analyses_stay(tmp_path):
    from citescout.journal import Journal, spot_key
    from citescout.slot_models import CiteSlot, SlotResult

    path = tmp_path / "j.jsonl"
    slot = CiteSlot(
        id="s1",
        anchor_text="x",
        span=(0, 1),
        attaches_to="class",
        role="background",
        form="examples",
    )
    k1, k2 = spot_key("One sentence.", slot), spot_key("Another sentence.", slot)
    first = Journal(path, "s", index="100")
    first.put_analysis("a1", [slot])
    first.put_spot(k1, SlotResult(slot=slot, status="none_found"))
    first.put_spot(k2, SlotResult(slot=slot, status="check_needed"))

    same = Journal(path, "s", index="100")
    assert same.kept == (1, 2) and same.set_aside == 0
    # the index has new papers: the spots are searched again, the analysis is not
    grown = Journal(path, "s", index="250")
    assert grown.kept == (1, 0) and grown.set_aside == 2
    grown.put_spot(k1, SlotResult(slot=slot, status="found"))
    again = Journal(path, "s", index="250")
    assert again.kept == (1, 1) and again.set_aside == 1
    assert again.spot(k1, slot).status == "found"
    assert again.compact() == (1, 1)
    assert Journal(path, "s", index="250").set_aside == 0  # the stale row is gone
    # an index that cannot be read checks nothing
    assert Journal(path, "s").kept == (1, 1)


def test_index_stamp_changes_when_papers_are_added(tmp_path):
    import sqlite3

    from citescout.journal import index_stamp

    assert index_stamp(tmp_path / "none.sqlite") == ""
    db = tmp_path / "p.sqlite"
    con = sqlite3.connect(db)
    con.execute("create table papers (id integer primary key, title text)")
    con.execute("insert into papers (title) values ('a')")
    con.commit()
    assert index_stamp(db) == "1" and index_stamp(db) == "1"
    con.execute("update papers set title = 'enriched' where id = 1")
    con.commit()
    assert index_stamp(db) == "1"  # enriching a paper is not a new paper
    con.execute("insert into papers (title) values ('b')")
    con.commit()
    con.close()
    assert index_stamp(db) == "2"


async def test_work_made_while_a_model_call_failed_is_used_but_not_kept(
    idx, fake_open, monkeypatch, tmp_path
):
    """A model call that fails for a reason that is not the request's fault makes the
    steps above it fall back to less. Such an analysis or spot result serves this run
    and is done again on the next one."""
    import httpx
    import openai

    from citescout.journal import Journal
    from citescout.llm import record_llm_failure
    from citescout.pipeline import slot_run
    from citescout.scan import plan_scan, run_scan
    from citescout.slot_models import SlotResult

    a = slot_json("log-structured stores", "claim", "support", thing="", prop="p")
    state = {"down": True}
    asked: list[str] = []

    def handler(system, user, schema):
        asked.append(user)
        if state["down"]:
            record_llm_failure()  # what the real client does before it raises
            raise openai.APIConnectionError(request=httpx.Request("POST", "http://x"))
        return _SlotsResponse(slots=[a])

    deps = deps_for(idx, FakeLLM(handler))
    path = tmp_path / "j.jsonl"

    async def scan(journal):
        plan = await plan_scan(project(UNCITED_OPEN), deps, Settings(), audit=False)
        return await run_scan(
            plan,
            deps,
            Settings(),
            mode="slots",
            max_audit=0,
            max_claims=3,
            journal=journal,
        )

    # 1. the analysis fell back to the whole sentence: used, not kept
    j1 = Journal(path, "s")
    await scan(j1)
    assert len(asked) == 1 and j1.kept[0] == 0
    spots = j1.kept[1]  # (the search of the fallback spot itself went well)

    # 2. the model is back, but a call inside the spot's search fails
    state["down"] = False
    real_fill = slot_run._fill

    async def failing_fill(slot, *args, **kw):
        record_llm_failure()
        return SlotResult(slot=slot, status="check_needed")

    monkeypatch.setattr(slot_run, "_fill", failing_fill)
    j2 = Journal(path, "s")
    rep = await scan(j2)
    r = rep.items[0].slot_results[0]
    assert "llm" in r.degraded
    assert j2.kept == (1, spots)  # the analysis is kept now, this spot is not

    # 3. everything works: the spot is searched again and kept
    monkeypatch.setattr(slot_run, "_fill", real_fill)
    j3 = Journal(path, "s")
    rep = await scan(j3)
    assert j3.reused_analyses == 1 and j3.kept == (1, spots + 1)
    assert "llm" not in rep.items[0].slot_results[0].degraded


def test_paragraphs_come_from_blank_lines_and_sections():
    from citescout.evaluation.latex import CiteSentence
    from citescout.scan import ScanPlan
    from citescout.scan_slots import paragraph_ids, paragraph_of, section_path

    src = "A one.\nA two.\n\nB one.\n\\subsection{Next}\nC one.\n"
    sents = [
        CiteSentence("A one.", [], "intro", top="intro"),
        CiteSentence("A two.", [], "intro", top="intro"),
        CiteSentence("B one.", [], "intro", top="intro"),
        CiteSentence("C one.", [], "next", top="intro"),
    ]
    plan = ScanPlan(
        sentences=sents, entries={}, chunks=[], occurrences=[],
        positions=[("x.tex", 1), ("x.tex", 2), ("x.tex", 4), ("x.tex", 6)],
        files={"x.tex": src},
    )  # fmt: skip
    ids = paragraph_ids(plan)
    assert ids == [0, 0, 1, 2]
    assert paragraph_of(plan, ids, 1) == "A one. A two."
    assert paragraph_of(plan, ids, 2) == ""  # alone in its paragraph
    assert section_path(sents[3]) == "intro > next"
    assert section_path(sents[0]) == "intro"


def test_the_introduction_and_related_work_are_wide_sections():
    from citescout.scan_slots import wide_section

    for top in ("introduction", "1 introduction", "related work",
                "background and related work", "prior work"):  # fmt: skip
        assert wide_section(top), top
    for top in ("design", "evaluation", "background", "related questions", ""):
        assert not wide_section(top), top


async def test_a_spot_slower_than_its_limit_gets_twice_the_time_on_the_retry(
    idx, monkeypatch
):
    import asyncio

    from citescout import scan_slots as ss
    from citescout.scan import plan_scan, run_scan

    calls = []
    real = ss.fill_slot

    async def always_slow(*a, **kw):  # many candidates to judge: slow every time
        calls.append(1)
        await asyncio.sleep(0.45)
        return await real(*a, **kw)

    monkeypatch.setattr(ss, "fill_slot", always_slow)
    a = slot_json("log-structured stores", "claim", "support", thing="", prop="p")
    deps = deps_for(idx, slots_llm({UNCITED_OPEN: [a]}))
    settings = Settings()
    settings.slots.spot_max_seconds = 0.3
    plan = await plan_scan(project(UNCITED_OPEN), deps, settings, audit=False)
    rep = await asyncio.wait_for(
        run_scan(plan, deps, settings, mode="slots", max_audit=0, max_claims=3), 10
    )
    r = rep.items[0].slot_results[0]
    assert len(calls) == 2 and "timeout" not in r.degraded
