from citescout.api.schema import Candidate, Cost, Evidence, Feedback, FindResult, Slot
from citescout.api.sessions import apply_feedback, open_run, remember
from citescout.config import Settings
from citescout.pipeline.context import ProjectContext
from citescout.session import SessionStore


def _cand(key, node):
    return Candidate(
        key=key,
        title=f"Paper {key}",
        tier="ccf",
        node=node,
        cite_key=key,
        verdict="strong",
        evidence=Evidence(quote="q", where="abstract", url=None),
        score=1.0,
        bibtex="@x{}",
    )


def _result():
    slot = Slot(
        id="s1",
        anchor_text="KV cache compression",
        span=(0, 5),
        kind="topic",
        need_min=1,
        need_max=5,
        status="found",
        candidates=[_cand("h2o", "p:5"), _cand("snap", "p:6")],
    )
    return FindResult(
        sentence="x", slots=[slot], cite_command="", cost=Cost(tokens=0, seconds=0)
    )


def test_open_run_needs_a_project_and_the_switch(tmp_path):
    ctx = ProjectContext(title="LLM-42", own_authors=["gond"])
    store = SessionStore(tmp_path)
    run = open_run("overleaf:abc", ctx, Settings(), store=store)
    assert run is not None and run.session.title == "LLM-42"
    off = Settings()
    off.slots.session = False
    assert open_run("overleaf:abc", ctx, off, store=store) is None
    assert open_run(None, None, Settings(), store=store) is None
    assert (
        open_run(None, ProjectContext(), Settings(), store=store) is None
    )  # nothing stable


def test_feedback_becomes_a_decision_in_the_session(tmp_path):
    store = SessionStore(tmp_path)
    run = open_run(
        "overleaf:abc", ProjectContext(title="LLM-42"), Settings(), store=store
    )
    res = _result()
    remember(res, run)
    fb = Feedback(
        request_id=res.request_id,
        slot_id="s1",
        candidate_key="h2o",
        action="reject",
        client="overleaf",
    )
    assert apply_feedback(fb, store=store)
    back = store.open(run.session.key)
    assert back.rejected_nodes("kv cache compression") == {"p:5"}
    ins = Feedback(
        request_id=res.request_id,
        slot_id="s1",
        candidate_key="snap",
        action="insert",
        client="overleaf",
    )
    assert apply_feedback(ins, store=store)
    assert store.open(run.session.key).inserted_nodes() == ["p:6"]
    unknown = Feedback(
        request_id="nope",
        slot_id="s1",
        candidate_key="h2o",
        action="reject",
        client="vscode",
    )
    assert not apply_feedback(unknown, store=store)


async def test_a_decision_made_while_a_run_is_going_is_seen_and_kept(tmp_path):
    from citescout.session import SessionStore

    store = SessionStore(tmp_path)
    run = open_run(
        "overleaf:live", ProjectContext(title="LLM-42"), Settings(), store=store
    )
    res = _result()
    remember(res, run)
    # feedback arrives while the run still holds its session
    fb = Feedback(
        request_id=res.request_id,
        slot_id="s1",
        candidate_key="h2o",
        action="reject",
        client="overleaf",
    )
    assert apply_feedback(fb, store=store)
    assert run.session.rejected_nodes("KV cache compression") == {
        "p:5"
    }  # the same object
    run.save()  # the run's save keeps the decision
    assert SessionStore(tmp_path).open(run.session.key).rejected_nodes(
        "kv cache compression"
    ) == {"p:5"}


def test_feedback_on_the_early_list_is_recorded(tmp_path):
    store = SessionStore(tmp_path)
    run = open_run("overleaf:early", ProjectContext(title="T"), Settings(), store=store)
    early = _result()
    remember(early, run)  # the early result: h2o and snap shown
    final = early.model_copy(deep=True)
    final.slots[0].candidates = [_cand("other", "p:7")]  # the final list differs
    remember(final, run)
    fb = Feedback(
        request_id=early.request_id,
        slot_id="s1",
        candidate_key="snap",
        action="insert",
        client="vscode",
    )
    assert apply_feedback(fb, store=store)
    assert store.open(run.session.key).inserted_nodes() == ["p:6"]
