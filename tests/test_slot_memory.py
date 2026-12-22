# ruff: noqa: F811, F401
"""Memory across the spots of a paper: a resolved name is reused, not looked up again."""

import asyncio
from datetime import date

import pytest
from test_slot_run import (
    ZORP,
    fake_open,
    free_settings,
    idx,
    llm_for,
    make_deps,
    slot_json,
)

from citescout.config import Settings
from citescout.pipeline import slot_run
from citescout.pipeline.context import ProjectContext
from citescout.pipeline.memory import SlotMemory
from citescout.pipeline.slot_run import fill_slot, find_slots
from citescout.slot_models import CiteSlot, SlotCandidate, SlotResult

S1 = "We store logs in Zorp."
S2 = "We also keep logs in Zorp."
SLOTS = {S1: [slot_json("Zorp")], S2: [slot_json("Zorp")]}


@pytest.fixture
def lookups(monkeypatch):
    """Counts the thing resolver's calls (the real one still runs)."""
    calls = []
    real = slot_run.resolve_thing

    async def counting(slot, sentence, *a, **kw):
        calls.append(slot.anchor_text)
        await asyncio.sleep(0)
        return await real(slot, sentence, *a, **kw)

    monkeypatch.setattr(slot_run, "resolve_thing", counting)
    return calls


def cslot(anchor="Zorp", attaches_to="name", **kw):
    return CiteSlot(
        id="s1",
        anchor_text=anchor,
        span=(0, 1),
        attaches_to=attaches_to,
        role=kw.pop("role", "use"),
        thing=anchor,
        form="single",
        **kw,
    )


def done(slot, status="found", **kw):
    return SlotResult(slot=slot, status=status, **kw)


# --- the memory itself ---------------------------------------------------------


def test_key_only_for_lookup_type_slots_and_is_compact():
    m = SlotMemory()
    assert m.key(cslot("Rocks DB")) == m.key(cslot("RocksDB"))
    assert m.key(cslot("Rocks DB")) == m.key(cslot("rocks-db"))
    # one thing, one entry: its name and term spots share it
    assert m.key(cslot("Raft", "term")) == m.key(cslot("Raft", "name"))
    assert m.key(cslot("Lamport et al.", "authors")) is None
    assert m.key(cslot("stores", "class", role="example")) is None
    # a class sent to the name lookup by its role is still an open spot
    assert m.key(cslot("Primal-Dual", "class", role="baseline")) is None
    assert m.key(cslot("Zorp study", "described_work")) is None
    assert m.key(cslot("x", "claim", role="support")) is None
    assert m.key(cslot("Zorp", needs_citation=False)) is None
    assert m.key(cslot("!!!")) is None


def test_key_depends_on_cutoff_exclusions_and_scope():
    m = SlotMemory()
    s = cslot()
    base = m.key(s)
    assert m.key(s, before=date(2020, 1, 1)) != base
    assert m.key(s, before=date(2020, 1, 1)) != m.key(s, before=date(2021, 1, 1))
    assert m.key(s, exclude=frozenset({"p:1"})) != base
    assert m.key(s, exclude_keys=frozenset({"a"})) != base
    assert m.key(s, exclude_keys=frozenset({"a"})) == m.key(
        s, exclude_keys=frozenset({"a"})
    )
    # the paper is in the key; its bibliography is not (it grows while a run writes)
    a = ProjectContext(title="Paper A", entries={"a": {}})
    b = ProjectContext(title="Paper B", entries={"a": {}})
    assert m.key(s, ctx=a) != m.key(s, ctx=b)
    assert m.key(s, ctx=a) != base
    assert m.key(s, ctx=a) == m.key(
        s, ctx=ProjectContext(title="Paper A", entries={"a": {}, "new": {}})
    )


def test_put_stores_only_settled_statuses():
    m = SlotMemory()
    for status in ("found", "reuse_existing", "needs_non_paper_source"):
        m = SlotMemory()
        m.put(cslot(), done(cslot(), status))
        assert m.get(cslot()) is not None, status
    for status in ("check_needed", "none_found", "author_must_supply", "none_needed"):
        m = SlotMemory()
        m.put(cslot(), done(cslot(), status))
        assert m.get(cslot()) is None, status
    # found, but while vector search or a model call was failing: not the answer
    for part in ("vectors", "llm", "timeout"):
        m = SlotMemory()
        weak = done(cslot(), "found")
        weak.degraded = [part]
        m.put(cslot(), weak)
        assert m.get(cslot()) is None, part
    m = SlotMemory()
    ok = done(cslot(), "found")
    ok.degraded = ["web:openalex"]  # only an outside source failed: kept
    m.put(cslot(), ok)
    assert m.get(cslot()) is not None


def test_oldest_of_500_is_dropped():
    m = SlotMemory()
    for i in range(501):
        s = cslot(f"Name{i}")
        m.put(s, done(s))
    assert len(m) == 500
    assert m.get(cslot("Name0")) is None
    assert m.get(cslot("Name1")) is not None and m.get(cslot("Name500")) is not None


def test_a_hit_is_a_copy_for_the_new_slot():
    m = SlotMemory()
    first = cslot("Zorp")
    r = done(first, tokens=99, route=["lookup"], notes=["n"])
    m.put(first, r)
    second = cslot("ZORP")
    second.id = "s7"
    hit = m.get(second)
    assert hit.slot is second and hit.slot.id == "s7"
    assert hit.tokens == 0 and hit.route == ["memory"]
    assert hit.notes == ["n", "same as an earlier citation of ZORP"]
    hit.notes.append("x")
    assert m.get(second).notes == ["n", "same as an earlier citation of ZORP"]
    assert r.route == ["lookup"] and r.tokens == 99


# --- find_slots -------------------------------------------------------------------


async def test_second_sentence_is_answered_from_memory(idx, fake_open, lookups):
    out = await find_slots(
        S1 + " " + S2,
        make_deps(idx, llm_for(SLOTS)),
        free_settings(),
        memory=SlotMemory(),
    )
    first, second = out[0].slots[0], out[1].slots[0]
    assert len(lookups) == 1
    assert first.route == ["lookup"] and second.route == ["memory"]
    assert second.status == "found"
    assert second.candidates[0].rec.paper.title == ZORP
    assert "same as an earlier citation of Zorp" in second.notes
    assert second.slot.anchor_text == "Zorp"


async def test_no_memory_given_means_no_reuse(idx, fake_open, lookups):
    out = await find_slots(
        S1 + " " + S2, make_deps(idx, llm_for(SLOTS)), free_settings()
    )
    assert len(lookups) == 2
    assert [r.slots[0].route for r in out] == [["lookup"], ["lookup"]]


async def test_memory_false_in_settings_means_no_reuse(idx, fake_open, lookups):
    st = free_settings(slots={"memory": False})
    out = await find_slots(
        S1 + " " + S2, make_deps(idx, llm_for(SLOTS)), st, memory=SlotMemory()
    )
    assert len(lookups) == 2
    assert out[1].slots[0].route == ["lookup"]


async def test_one_lookup_when_concurrent_sentences_name_the_same_thing(
    idx, fake_open, lookups
):
    s3 = "Zorp is built for speed."
    slots = {**SLOTS, s3: [slot_json("Zorp")]}
    out = await find_slots(
        f"{S1} {S2} {s3}",
        make_deps(idx, llm_for(slots)),
        free_settings(),
        memory=SlotMemory(),
    )
    assert len(lookups) == 1
    assert sorted(r.slots[0].route[0] for r in out) == ["lookup", "memory", "memory"]


async def test_one_sentence_naming_the_same_thing_twice_does_not_deadlock(
    idx, fake_open, lookups
):
    s = "Zorp is fast, and Zorp is small."
    slots = {s: [slot_json("Zorp"), slot_json("Zorp")]}
    out = await asyncio.wait_for(
        find_slots(
            s, make_deps(idx, llm_for(slots)), free_settings(), memory=SlotMemory()
        ),
        5,
    )
    assert len(lookups) == 1
    assert sorted(r.route[0] for r in out[0].slots) == ["lookup", "memory"]


async def test_waiting_for_a_key_holds_no_fill_permit(idx, fake_open, monkeypatch):
    """CLAIM_CONCURRENCY waiters plus the holder must not starve each other."""
    monkeypatch.setattr(slot_run, "CLAIM_CONCURRENCY", 1)
    s = "Zorp is fast, and Zorp is small, and Zorp is old."
    slots = {s: [slot_json("Zorp")] * 3}
    out = await asyncio.wait_for(
        find_slots(
            s, make_deps(idx, llm_for(slots)), free_settings(), memory=SlotMemory()
        ),
        5,
    )
    assert sorted(r.route[0] for r in out[0].slots) == ["lookup", "memory", "memory"]


async def test_different_cutoffs_do_not_share(idx, fake_open, lookups):
    mem = SlotMemory()
    llm = llm_for(SLOTS)
    await find_slots(
        S1, make_deps(idx, llm), free_settings(), memory=mem,
        published_before=date(2024, 1, 1),
    )  # fmt: skip
    await find_slots(
        S2, make_deps(idx, llm), free_settings(), memory=mem,
        published_before=date(2025, 1, 1),
    )  # fmt: skip
    assert len(lookups) == 2
    await find_slots(
        S2, make_deps(idx, llm), free_settings(), memory=mem,
        published_before=date(2025, 1, 1),
    )  # fmt: skip
    assert len(lookups) == 2  # same cutoff: reused


async def test_different_exclusions_do_not_share(idx, fake_open, lookups):
    mem = SlotMemory()
    llm = llm_for(SLOTS)
    await find_slots(S1, make_deps(idx, llm), free_settings(), memory=mem)
    out = await find_slots(
        S2, make_deps(idx, llm), free_settings(), memory=mem, exclude={"p:999"}
    )
    assert len(lookups) == 2 and out[0].slots[0].route == ["lookup"]
    await find_slots(
        S2, make_deps(idx, llm), free_settings(), memory=mem, exclude_keys={"zz"}
    )
    assert len(lookups) == 3


async def test_a_key_made_under_one_paper_does_not_answer_another(
    idx, fake_open, lookups
):
    mem = SlotMemory()
    llm = llm_for(SLOTS)
    a = ProjectContext(title="Paper A", entries={"a1": {"title": "Unrelated A"}})
    b = ProjectContext(title="Paper B", entries={"b1": {"title": "Unrelated B"}})
    await find_slots(S1, make_deps(idx, llm), free_settings(), project=a, memory=mem)
    out = await find_slots(
        S2, make_deps(idx, llm), free_settings(), project=b, memory=mem
    )
    assert len(lookups) == 2 and out[0].slots[0].route == ["lookup"]
    out = await find_slots(
        S2, make_deps(idx, llm), free_settings(), project=b, memory=mem
    )
    assert len(lookups) == 2 and out[0].slots[0].route == ["memory"]


def test_a_hit_recomputes_the_bib_key_against_the_current_context():
    from test_slot_run import rec

    m = SlotMemory()
    s = cslot("Zorp")
    r = done(s, candidates=[SlotCandidate(rec=rec(ZORP, "10.1/zorp"))])
    r.candidates[0].existing_bib_key = "stale"
    other = ProjectContext(entries={"o": {"title": "Unrelated"}})
    m.put(s, r, ctx=other)
    assert m.get(s, ctx=other).candidates[0].existing_bib_key is None
    # same bibliography keys, but this context lists the paper under its own key
    same = ProjectContext(entries={"o": {"title": ZORP, "year": "2020"}})
    assert m.get(s, ctx=same).candidates[0].existing_bib_key == "o"
    assert m.get(s, ctx=other).candidates[0].rec is not r.candidates[0].rec


async def test_check_needed_and_none_found_are_not_stored(idx, fake_open, lookups):
    s1, s2 = "We use Quux here.", "Quux is also used."
    slots = {s1: [slot_json("Quux")], s2: [slot_json("Quux")]}
    mem = SlotMemory()
    out = await find_slots(
        s1 + " " + s2, make_deps(idx, llm_for(slots)), free_settings(), memory=mem
    )
    assert len(mem) == 0
    assert all(r.slots[0].route != ["memory"] for r in out)
    assert len(lookups) == 2


async def test_stored_result_is_the_final_one_and_a_hit_skips_escalation(
    idx, monkeypatch, lookups
):
    from citescout.pipeline import escalate as esc

    n = []
    real = esc.escalate

    async def counting(res, *a, **kw):
        n.append(1)
        return await real(res, *a, **kw)

    monkeypatch.setattr(esc, "escalate", counting)
    mem = SlotMemory()
    s = "We use Zorp. Zorp is good."
    out = await find_slots(
        s,
        make_deps(idx, llm_for({"We use Zorp.": [slot_json("Zorp")],
                                "Zorp is good.": [slot_json("Zorp")]})),
        free_settings(),
        memory=mem,
    )  # fmt: skip
    assert len(lookups) == 1
    assert [r.slots[0].route for r in out] == [["lookup"], ["memory"]]
    assert n == []  # found by lookup: nothing escalated, nothing re-run on the hit


async def test_fill_slot_with_memory_reuses(idx, fake_open, lookups):
    mem = SlotMemory()
    deps = make_deps(idx, llm_for({}))
    a, b = cslot("Zorp"), cslot("Zorp")
    b.id = "s2"
    r1 = await fill_slot(a, S1, deps, free_settings(), None, memory=mem)
    r2 = await fill_slot(b, S2, deps, free_settings(), None, memory=mem)
    assert r1.status == "found" and r2.route == ["memory"] and r2.slot.id == "s2"
    assert len(lookups) == 1


def test_evaluation_shares_no_memory():
    import inspect

    from citescout.evaluation import slots_eval

    src = inspect.getsource(slots_eval)
    assert "memory" not in src  # find_slots gets no memory: spots are independent


# --- role, property, settings, authors, failure -----------------------------------


def _two(a, b):
    return {S1: [a], S2: [b]}


async def _run(idx, slots, **kw):
    return await find_slots(
        S1 + " " + S2,
        make_deps(idx, llm_for(slots)),
        kw.pop("settings", free_settings()),
        memory=kw.pop("memory", SlotMemory()),
    )


async def test_one_name_is_looked_up_once_whatever_its_role(idx, fake_open, lookups):
    # run 1 of the whole-paper test: ZipLLM as baseline, compare, use ... was looked
    # up 7 times; one name means one thing in a paper
    out = await _run(
        idx, _two(slot_json("Zorp", role="credit"), slot_json("Zorp", role="use"))
    )
    assert len(lookups) == 1
    assert [r.slots[0].route for r in out] == [["lookup"], ["memory"]]


async def test_what_the_sentence_says_about_the_name_does_not_matter(
    idx, fake_open, lookups
):
    a = slot_json("Zorp", prop="its  Log format")
    out = await _run(idx, _two(a, slot_json("Zorp", prop="throughput")))
    assert len(lookups) == 1 and out[1].slots[0].route == ["memory"]


def test_a_judged_refusal_is_remembered_and_an_open_doubt_is_not():
    from citescout.pipeline.origin_check import NOT_ORIGIN_NOTE

    m = SlotMemory()
    s = cslot()
    refused = SlotResult(slot=s, status="check_needed", notes=[NOT_ORIGIN_NOTE])
    m.put(s, refused)
    assert m.get(s).status == "check_needed"
    m2 = SlotMemory()
    m2.put(s, SlotResult(slot=s, status="check_needed", notes=["ambiguous: two works"]))
    assert m2.get(s) is None


async def test_authors_slots_are_never_stored_or_served(idx, fake_open, lookups):
    m = SlotMemory()
    s = cslot("Lee et al.", "authors")
    m.put(s, done(s))
    assert len(m) == 0 and m.get(s) is None


async def test_a_different_escalate_setting_does_not_hit(idx, fake_open, lookups):
    mem = SlotMemory()
    llm = llm_for(SLOTS)
    await find_slots(S1, make_deps(idx, llm), free_settings(), memory=mem)
    st = free_settings(slots={"escalate": False})
    out = await find_slots(S2, make_deps(idx, llm), st, memory=mem)
    assert len(lookups) == 2 and out[0].slots[0].route == ["lookup"]


async def test_a_first_occurrence_that_raises_releases_the_lock(
    idx, fake_open, monkeypatch
):
    real = slot_run.resolve_thing
    n = []

    async def flaky(slot, sentence, *a, **kw):
        n.append(1)
        await asyncio.sleep(0)
        if len(n) == 1:
            raise RuntimeError("boom")
        return await real(slot, sentence, *a, **kw)

    monkeypatch.setattr(slot_run, "resolve_thing", flaky)
    out = await asyncio.wait_for(_run(idx, SLOTS), 5)
    statuses = [r.slots[0].status for r in out]
    assert "found" in statuses and len(n) == 2


# --- one thing, one entry (run 2: CountSketch, HNSW, LSH, RandProj 2048d) -------------


def test_a_name_and_a_term_of_one_thing_share_one_entry():
    m = SlotMemory()
    name, term = cslot("CountSketch"), cslot("Count-Sketch", "term")
    m.put(term, done(term, route=["lookup"]))
    hit = m.get(name)
    assert hit is not None and hit.slot is name and hit.route == ["memory"]
    assert len(m) == 1


async def test_a_term_after_its_name_is_answered_from_memory(idx, fake_open, lookups):
    out = await _run(idx, _two(slot_json("Zorp"), slot_json("Zorp", "term")))
    assert len(lookups) == 1
    assert [r.slots[0].route for r in out] == [["lookup"], ["memory"]]
    assert out[1].slots[0].slot.attaches_to == "term"


def test_a_terms_open_search_answer_never_answers_a_name():
    # a term the lookup found nothing for was searched by its sentence: that answer
    # is about the sentence, not the name
    m = SlotMemory()
    term, name = cslot("Quux", "term"), cslot("Quux")
    m.put(term, done(term, route=["lookup", "search"]))
    assert m.get(name) is None
    assert m.get(cslot("Quux", "term")).route == ["memory"]  # as before, for terms
    # the name's own lookup answer is then the thing's answer, for both kinds
    m.put(name, done(name, "needs_non_paper_source", route=["lookup"]))
    assert m.get(name).status == "needs_non_paper_source"
    assert m.get(cslot("Quux", "term")).status == "needs_non_paper_source"


def test_an_open_doubt_after_the_agent_is_not_stored():
    # run 2: "BitX" gave up at implementation.tex:67; at evaluation.tex:128 its
    # sentence led the agent to ZipLLM, the authors' citation. Not stored.
    from citescout.pipeline.content_check import MISMATCH_NOTE
    from citescout.pipeline.escalate import NOTHING_NOTE

    m = SlotMemory()
    s = cslot("BitX")
    gave_up = done(
        s,
        "check_needed",
        route=["lookup", "agent"],
        notes=[MISMATCH_NOTE, NOTHING_NOTE],
    )
    m.put(s, gave_up)
    assert m.get(s) is None and len(m) == 0
