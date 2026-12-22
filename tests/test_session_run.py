import asyncio
from datetime import date

from citescout.models import Paper, Recommendation, ScoreBreakdown
from citescout.pipeline.session_run import SessionRun, current_view, using_run
from citescout.session import Decision, Event, PaperSession, SessionStore
from citescout.slot_models import CiteSlot, SlotCandidate, SlotResult


def slot(anchor="prior KV-cache compression work", attaches_to="class", **kw):
    return CiteSlot(
        id="s1",
        anchor_text=anchor,
        span=(0, len(anchor)),
        attaches_to=attaches_to,
        role="background",
        form="examples",
        property=kw.get("property", "compress the KV cache"),
    )


def found(title="H2O", key="h2o23"):
    rec = Recommendation(
        paper=Paper(title=title, year=2023),
        cite_key=key,
        bibtex="@x{}",
        verdict="supports",
        reason="",
        evidence="",
        depth="abstract",
        score=ScoreBreakdown(
            recency=0, venue_kind=0, ccf_tier=0, citations=0, local_citations=0, total=0
        ),
    )
    return SlotResult(
        slot=slot(),
        status="found",
        candidates=[SlotCandidate(rec=rec)],
        route=["search"],
    )


def run_with(tmp_path=None):
    store = SessionStore(tmp_path) if tmp_path else None
    return SessionRun(PaperSession(key="ab" * 16, title="LLM-42"), store)


async def wrap(run, s, fill, section="Background"):
    return await run.wrap(s, section, date(2026, 1, 1), frozenset(), frozenset(), fill)


async def test_an_answered_claim_is_reused_without_a_worker():
    run = run_with()
    calls = []

    async def fill():
        calls.append(1)
        return found()

    a = await wrap(run, slot(), fill)
    b = await wrap(run, slot(), fill)
    assert len(calls) == 1 and a.route == ["search"] and b.route == ["memory"]
    assert b.candidates[0].rec.cite_key == "h2o23" and b.tokens == 0
    assert run.session.stats["reused_claims"] == 1 and len(run.session.events) == 1


async def test_identical_claims_in_flight_share_one_worker():
    run = run_with()
    calls = []

    async def slow():
        calls.append(1)
        await asyncio.sleep(0.05)
        return found()

    a, b = await asyncio.gather(wrap(run, slot(), slow), wrap(run, slot(), slow))
    assert len(calls) == 1
    assert sorted([a.route, b.route]) == [["memory"], ["search"]]
    assert run.session.stats["waited_claims"] == 1


async def test_named_things_and_other_claims_are_not_merged():
    run = run_with()
    calls = []

    async def fill():
        calls.append(1)
        return found()

    await wrap(run, slot("vLLM", attaches_to="name", property=""), fill)
    await wrap(run, slot("vLLM", attaches_to="name", property=""), fill)
    await wrap(run, slot(property="evict tokens"), fill)
    await wrap(run, slot(property="compress the KV cache"), fill)
    assert len(calls) == 4  # names: the name memory's job; different properties differ


async def test_a_failed_worker_leaves_no_answer_and_waiters_see_the_error():
    run = run_with()

    async def boom():
        await asyncio.sleep(0.02)
        raise RuntimeError("down")

    results = await asyncio.gather(
        wrap(run, slot(), boom), wrap(run, slot(), boom), return_exceptions=True
    )
    assert all(isinstance(r, RuntimeError) for r in results)
    assert run.session.claims == {} and run._inflight == {}
    # the worker's failure is an event; the waiter's is not a second one
    assert [(e.status, e.route) for e in run.session.events] == [
        ("failed", ["RuntimeError"])
    ]


async def test_a_worker_cut_off_by_its_time_limit_does_not_cancel_its_waiters():
    """Two identical claims: the first does the work, the second waits. When the first
    is cut off by its own time limit, the second must not be cancelled with it (in a
    scan that would stop the whole run): it does the work itself."""
    run = run_with()
    calls = []

    async def fill():
        calls.append(1)
        if len(calls) == 1:
            await asyncio.sleep(30)  # the first worker hangs
        return found()

    async def bounded(limit):
        try:
            return await asyncio.wait_for(wrap(run, slot(), fill), limit)
        except TimeoutError:
            return "timed out"

    first, second = await asyncio.wait_for(
        asyncio.gather(bounded(0.05), bounded(5), return_exceptions=True), 10
    )
    assert first == "timed out"
    assert not isinstance(second, BaseException), second
    assert second.status == "found" and len(calls) == 2
    assert run._inflight == {} and run.session.stats["waited_claims"] == 1
    # the answer is remembered: a third identical claim costs nothing
    third = await wrap(run, slot(), fill)
    assert third.route == ["memory"] and len(calls) == 2


async def test_a_stop_of_the_whole_run_reaches_the_waiters_as_it_is():
    from citescout.llm import ServiceGone

    run = run_with()

    async def gone():
        await asyncio.sleep(0.02)
        raise ServiceGone("the embedding server did not answer for 300 s")

    results = await asyncio.gather(
        wrap(run, slot(), gone), wrap(run, slot(), gone), return_exceptions=True
    )
    assert all(isinstance(r, ServiceGone) for r in results)


async def test_the_worker_sees_a_snapshot_of_the_session():
    run = run_with()
    s = run.session
    s.summary = "Earlier: serving systems cited."
    s.record(
        Event(
            section="Background",
            anchor="vLLM",
            status="found",
            picks=["vllm: vLLM (2023)"],
        )
    )
    s.record(Event(section="Design", anchor="other", status="found"))
    s.decide(
        Decision(
            action="reject",
            anchor="prior KV-cache compression work",
            key="xyz",
            title="Bad Paper",
        )
    )
    seen = {}

    async def fill():
        seen["view"] = current_view()
        return found()

    await wrap(run, slot(), fill)
    v = seen["view"]
    assert v.summary.startswith("Earlier") and [e.anchor for e in v.recent] == ["vLLM"]
    assert v.decisions == ["rejected: xyz: Bad Paper"]
    text = v.render()
    assert "Recent spots in this section" in text and "rejected: xyz" in text
    assert current_view() is None  # only inside the worker


async def test_saved_when_the_run_ends(tmp_path):
    run = run_with(tmp_path)

    async def fill():
        return found()

    with using_run(run):
        await wrap(run, slot(), fill)
    back = SessionStore(tmp_path).open(run.session.key)
    assert len(back.events) == 1 and len(back.claims) == 1


async def test_older_events_are_folded_into_a_summary_when_over_budget():
    from fakes import FakeLLM

    asked = []

    def handler(system, user, schema):
        asked.append(user)
        return schema(summary="KV compression cited: h2o23.")

    run = SessionRun(PaperSession(key="ef" * 16), llm=FakeLLM(handler), view_budget=30)

    async def fill():
        return found()

    for i in range(6):
        await wrap(run, slot(f"claim number {i}"), fill)
    await run.finish()  # the summary runs off the result path
    s = run.session
    assert s.summary == "KV compression cited: h2o23." and s.summary_upto > 0
    assert s.stats["compactions"] >= 1 and "Finished spots" in asked[0]
    # the worker's view now carries the summary, not the summarised events
    v = run.view("anything", "Background")
    assert v.summary and all(e in s.events[s.summary_upto :] for e in v.recent)


async def test_rejected_papers_are_not_offered_again_for_the_phrase():
    run = run_with()
    res = found()
    res.candidates[0].rec.paper.index_id = 5
    run.session.decide(
        Decision(
            action="reject",
            anchor="Prior KV-cache compression work",
            key="h2o23",
            node="p:5",
        )
    )

    async def fill():
        return res

    out = await wrap(run, slot(), fill)
    assert out.candidates == [] and run.session.stats["rejected_filtered"] == 1


async def test_inserted_papers_join_the_bibliography_channel():
    from citescout.pipeline.context import ProjectContext
    from citescout.pipeline.open_slots import bib_nodes

    run = run_with()
    run.session.decide(Decision(action="insert", anchor="x", key="k", node="p:42"))
    with using_run(run):
        got = await bib_nodes(
            ProjectContext(), None, __import__("citescout.config").config.Settings()
        )
    assert got == ("p:42",)


async def test_the_bib_and_settings_scope_answers_but_session_inserts_do_not():
    from citescout.config import Settings

    run = run_with()
    calls = []

    async def fill():
        calls.append(1)
        return found()

    s = Settings()
    scope = run.scope_of(["vllm"], s)
    await run.wrap(slot(), "B", None, frozenset(), frozenset(), fill, scope=scope)
    run.session.decide(Decision(action="insert", anchor="x", key="k", node="p:9"))
    # an insert during the session does not throw the stored answers away
    assert run.scope_of(["vllm"], s) == scope
    await run.wrap(
        slot(),
        "B",
        None,
        frozenset(),
        frozenset(),
        fill,
        scope=run.scope_of(["vllm"], s),
    )
    assert len(calls) == 1
    other = Settings()
    other.k = 9
    # the entry CiteScout wrote for that insert, and one a `cite` run wrote, are not
    # the author's changes: the .bib on disk has them, the scope stays
    assert run.scope_of(["k", "vllm"], s) == scope
    run.note_written({"page21", ""})
    assert run.session.written_keys == ["page21"]
    assert run.scope_of(["k", "page21", "vllm"], s) == scope
    for sc in (
        run.scope_of(["vllm", "h2o"], s),  # the .bib on disk changed
        run.scope_of(["vllm"], other),  # "show more"
    ):
        await run.wrap(slot(), "B", None, frozenset(), frozenset(), fill, scope=sc)
    assert len(calls) == 3


async def test_the_engines_choice_counts_for_this_run_and_is_saved_only_when_written(
    tmp_path,
):
    from citescout.config import Settings
    from citescout.pipeline.auto import mark_auto
    from citescout.pipeline.context import ProjectContext
    from citescout.pipeline.open_slots import bib_nodes

    run = run_with(tmp_path)
    res = found()
    res.candidates[0].rec.paper.index_id = 5

    async def fill():
        return mark_auto(res.model_copy(deep=True), True)

    out = await wrap(run, slot(), fill)
    assert out.auto_keys == ["h2o23"]
    # for this run it is part of the bibliography (later spots search around it) ...
    assert run.inserted_nodes() == ["p:5"]
    with using_run(run):
        assert await bib_nodes(ProjectContext(), None, Settings()) == ("p:5",)
    # ... but nothing is saved as "inserted": a dry run, an interrupted or an undone
    # run leaves no decision behind
    assert run.session.inserted_nodes() == []
    assert SessionStore(tmp_path).open(run.session.key).inserted_nodes() == []
    # once the paper was really written, the written ones become decisions
    assert run.commit_inserts({"some-other-key"}) == 0
    run.note_auto(slot(), out)
    assert run.commit_inserts({"h2o23"}) == 1
    assert SessionStore(tmp_path).open(run.session.key).inserted_nodes() == ["p:5"]
    # the author then rejects it for this phrase: not offered, not chosen again
    run.session.decide(
        Decision(action="reject", anchor=slot().anchor_text, key="h2o23", node="p:5")
    )
    again = await wrap(run, slot(), fill)
    assert again.candidates == [] and again.auto_keys == []


async def test_a_result_made_while_search_was_down_is_not_remembered_as_an_answer():
    run = run_with()
    calls = []

    async def fill():
        calls.append(1)
        r = found()
        r.degraded = ["vectors"] if len(calls) == 1 else ["web:openalex"]
        return r

    await wrap(run, slot(), fill)
    assert run.session.claims == {}  # vector search was down: not an answer to reuse
    await wrap(run, slot(), fill)
    assert (
        len(calls) == 2 and len(run.session.claims) == 1
    )  # only an outside source failed: kept
