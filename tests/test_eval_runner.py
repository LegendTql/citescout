import asyncio
from datetime import date

import pytest

from citescout.config import Settings
from citescout.evaluation.items import EvalItem, TruthRef
from citescout.evaluation.runner import PRESETS, ResultRow, make_find, run_eval
from citescout.models import ClaimResult


def _item(id_, **kw):
    return EvalItem(
        id=id_,
        kind="sentence",
        text="t " + id_,
        truth=[TruthRef(key="k", title="K")],
        split="seen",
        **kw,
    )


def _row(item_id):
    return ResultRow(
        config="A6-pipeline",
        item_id=item_id,
        kind="sentence",
        split="seen",
        recs=[],
        hits=[],
        tokens=0,
        seconds=0.1,
        steps=0,
        stop="done",
        dropped_by_gate=0,
    )


async def test_runner_passes_cutoff_and_exclusions(tmp_path):
    seen = []

    async def find(item, config):
        seen.append((item.published_before, item.exclude))
        return []

    item = _item("a", published_before=date(2023, 10, 23), exclude=["p:1"])
    await run_eval([item], ["A6-pipeline"], find, tmp_path)
    assert seen == [(date(2023, 10, 23), ["p:1"])]


async def test_resume_skips_done_and_ignores_partial_line(tmp_path):
    (tmp_path / "results.jsonl").write_text(
        _row("a").model_dump_json() + "\n" + '{"config": "A6-pip'
    )
    calls = []

    async def find(item, config):
        calls.append((item.id, config))
        return []

    rows = await run_eval([_item("a"), _item("b")], ["A6-pipeline"], find, tmp_path)
    assert calls == [("b", "A6-pipeline")]
    assert len(rows) == 2
    assert len((tmp_path / "results.jsonl").read_text().splitlines()) == 2


async def test_error_rows_count_as_zero(tmp_path):
    async def find(item, config):
        raise RuntimeError("LLM down")

    rows = await run_eval([_item("a")], ["A6-pipeline"], find, tmp_path)
    assert rows[0].error == "RuntimeError: LLM down" and rows[0].hits == []


async def test_cancellation_is_not_swallowed(tmp_path):
    async def find(item, config):
        raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        await run_eval([_item("a")], ["A6-pipeline"], find, tmp_path)


def test_presets_are_cumulative():
    assert PRESETS["A3-+graph"][1] == {
        "use_vectors": True,
        "use_graph": True,
        "use_reranker": False,
        "use_claim_types": False,
        "use_closure": False,
        "use_suggest": False,
    }
    assert all(
        PRESETS[f"A{i}-{n}"][1]["use_suggest"] is False
        for i, n in (
            (1, "keyword"),
            (2, "+vectors"),
            (4, "+reranker"),
            (5, "+claimtypes"),
        )
    )
    assert PRESETS["A6-nosuggest"] == ("pipeline", {"use_suggest": False})
    assert PRESETS["B-agent-nosuggest"] == ("agent", {"use_suggest": False})
    names = list(PRESETS)
    assert names.index("A6-nosuggest") + 1 == names.index("A6-pipeline")
    assert names.index("B-agent-nosuggest") + 1 == names.index("B-agent")


def test_suggest_presets_turn_suggest_on_explicitly():
    assert PRESETS["A7-suggest"] == ("pipeline", {"use_suggest": True})
    assert PRESETS["B-agent-suggest"] == ("agent", {"use_suggest": True})
    assert PRESETS["A6-pipeline"] == ("pipeline", {})
    assert PRESETS["B-agent"] == ("agent", {})
    assert PRESETS["A6-pipeline"] == ("pipeline", {})
    assert PRESETS["B-agent-noselfcheck"] == ("agent", {"use_selfcheck": False})
    assert PRESETS["A6-ccfonly"] == ("pipeline", {"use_extra_tiers": False})
    assert PRESETS["B-agent-ccfonly"] == ("agent", {"use_extra_tiers": False})


async def test_make_find_applies_preset_and_single_claim(monkeypatch):
    got = {}

    async def fake_local(claim, deps, settings, published_before, **kw):
        got.update(claim=claim, ab=settings.ablation, pb=published_before, kw=kw)
        return ClaimResult.model_construct(recommendations=[])

    monkeypatch.setattr("citescout.pipeline.local.find_for_claim_local", fake_local)
    item = _item("a", published_before=date(2020, 1, 1), exclude_keys=["x"])
    res = await make_find(Settings(), object())(item, "A1-keyword")
    assert len(res) == 1
    assert got["claim"].text == "t a" and got["claim"].kind == "topic"
    assert got["ab"].use_vectors is False and got["ab"].use_selfcheck is True
    assert got["pb"] == date(2020, 1, 1)
    assert got["kw"]["exclude_keys"] == frozenset({"x"})
    assert "exclude" not in got["kw"]


def _err_row(item_id):
    return _row(item_id).model_copy(
        update={"error": "RuntimeError: x", "stop": "error"}
    )


async def test_error_rows_skipped_by_default_and_retried_on_request(tmp_path):
    (tmp_path / "results.jsonl").write_text(_err_row("a").model_dump_json() + "\n")
    calls = []

    async def find(item, config):
        calls.append(item.id)
        return []

    await run_eval([_item("a")], ["A6-pipeline"], find, tmp_path)
    assert calls == []
    rows = await run_eval(
        [_item("a")], ["A6-pipeline"], find, tmp_path, retry_errors=True
    )
    assert calls == ["a"]
    assert len(rows) == 1 and rows[0].error is None
    assert len((tmp_path / "results.jsonl").read_text().splitlines()) == 1


async def test_find_may_return_outcome(tmp_path):
    from citescout.evaluation.runner import FindOutcome
    from citescout.evaluation.score import RecRow

    async def find(item, config):
        return FindOutcome(
            recs=[RecRow(key="k", title="K", verdict="v")], tokens=5, steps=2, stop="s"
        )

    rows = await run_eval([_item("a")], ["A6-pipeline"], find, tmp_path)
    assert rows[0].hits == [1] and rows[0].tokens == 5 and rows[0].steps == 2
    assert rows[0].stop == "s"


async def test_duplicates_run_once(tmp_path):
    calls = []

    async def find(item, config):
        calls.append((item.id, config))
        return []

    rows = await run_eval(
        [_item("a"), _item("a")], ["A6-pipeline", "A6-pipeline"], find, tmp_path
    )
    assert calls == [("a", "A6-pipeline")] and len(rows) == 1
    assert len((tmp_path / "results.jsonl").read_text().splitlines()) == 1


async def test_make_find_passes_cutoff_year_as_this_year(monkeypatch):
    got = {}

    async def fake_local(claim, deps, settings, published_before, **kw):
        got.update(kw)
        return ClaimResult.model_construct(recommendations=[])

    monkeypatch.setattr("citescout.pipeline.local.find_for_claim_local", fake_local)
    await make_find(Settings(), object())(
        _item("a", published_before=date(2020, 5, 1)), "A6-pipeline"
    )
    assert got["this_year"] == 2020
    got.clear()
    await make_find(Settings(), object())(_item("b"), "A6-pipeline")
    assert got["this_year"] is None


def test_readers_do_not_rewrite_results(tmp_path):
    from citescout.evaluation.judge import _load_cache
    from citescout.evaluation.runner import _load_done

    p = tmp_path / "results.jsonl"
    text = _row("a").model_dump_json() + "\n" + '{"config": "A6-pip'
    p.write_text(text)
    assert [r.item_id for r in _load_done(p)] == ["a"]
    assert p.read_text() == text
    _load_done(p, repair=True)
    assert p.read_text() == _row("a").model_dump_json() + "\n"

    j = tmp_path / "judge.jsonl"
    jtext = '{"item_id": "a", "rec_key": "k", "label": "yes"}\n{"item_id": "a", "re'
    j.write_text(jtext)
    assert list(_load_cache(j)) == [("a", "k")]
    assert j.read_text() == jtext
    _load_cache(j, repair=True)
    assert j.read_text() == '{"item_id": "a", "rec_key": "k", "label": "yes"}\n'


async def test_changed_item_text_is_rerun_with_warning(tmp_path):
    calls, warnings = [], []

    async def find(item, config):
        calls.append(item.id)
        return []

    await run_eval([_item("a"), _item("b")], ["A6-pipeline"], find, tmp_path)
    rows = [
        __import__("json").loads(x)
        for x in (tmp_path / "results.jsonl").read_text().splitlines()
    ]
    assert all(r["text_hash"] for r in rows)
    calls.clear()
    changed = _item("a").model_copy(update={"text": "a new sentence"})
    rows = await run_eval(
        [changed, _item("b")], ["A6-pipeline"], find, tmp_path, warn=warnings.append
    )
    assert calls == ["a"]
    assert len(rows) == 2 and len(warnings) == 1 and "1 " in warnings[0]
    assert len((tmp_path / "results.jsonl").read_text().splitlines()) == 2


async def test_old_rows_without_hash_count_as_done(tmp_path):
    (tmp_path / "results.jsonl").write_text(_row("a").model_dump_json() + "\n")
    calls = []

    async def find(item, config):
        calls.append(item.id)
        return []

    await run_eval([_item("a")], ["A6-pipeline"], find, tmp_path)
    assert calls == []


async def test_excluded_leaks_counted(tmp_path):
    from citescout.evaluation.runner import FindOutcome
    from citescout.evaluation.score import RecRow

    async def find(item, config):
        return FindOutcome(
            recs=[
                RecRow(node="p:1", key="x1", title="X", verdict="v"),
                RecRow(doi="10.1/ONE", key="x2", title="X", verdict="v"),
                RecRow(key="paperone", title="Paper One", verdict="v"),
                RecRow(node="p:2", doi="10.1/two", key="ok", title="Y", verdict="v"),
            ]
        )

    item = _item("a", exclude=["p:1"], exclude_keys=["10.1/one", "paperone"])
    rows = await run_eval([item], ["A6-pipeline"], find, tmp_path)
    assert rows[0].excluded_leaks == 3


def test_run_metadata_records_resolved_flags(tmp_path):
    from citescout.evaluation.runner import run_metadata

    meta = run_metadata(
        Settings(),
        configs=["A3-+graph", "A6-nosuggest", "A6-pipeline", "B-agent", "A7-suggest"],
        seed=1,
        limit=2,
        datasets=[],
    )
    cs = meta["config_settings"]
    assert cs["A6-pipeline"]["mode"] == "pipeline"
    assert [cs[c]["ablation"]["use_suggest"] for c in cs] == [
        False,  # A3-+graph (cumulative ablation keeps it off)
        False,  # A6-nosuggest
        True,  # A6-pipeline (defaults: on since Phase 4b)
        True,  # B-agent (defaults)
        True,  # A7-suggest
    ]
    assert cs["A3-+graph"]["ablation"]["use_closure"] is False
    assert set(cs["B-agent"]["ablation"]) == set(Settings().ablation.model_dump())


def _slot(titles, steps=0):
    from types import SimpleNamespace

    from citescout.models import Paper, Recommendation

    cands = [
        SimpleNamespace(
            rec=Recommendation.model_construct(
                paper=Paper(title=t), verdict="supports", depth="abstract"
            )
        )
        for t in titles
    ]
    agent = SimpleNamespace(steps=steps) if steps else None
    return SimpleNamespace(
        candidates=cands, agent=agent, slot=SimpleNamespace(need_max=5)
    )


def test_slot_recs_merge_by_rank_without_repeats():
    from types import SimpleNamespace

    from citescout.evaluation.runner import merge_slot_recs

    parts = [
        SimpleNamespace(slots=[_slot(["A1", "A2", "A3"]), _slot(["B1", "A1"])]),
        SimpleNamespace(slots=[_slot([]), _slot(["C1"])]),
    ]
    assert [r.title for r in merge_slot_recs(parts)] == ["A1", "B1", "C1", "A2", "A3"]


async def test_make_find_slots_preset_runs_whole_sentence(monkeypatch):
    from types import SimpleNamespace

    got = {}

    async def fake_find_slots(text, deps, settings, **kw):
        got.update(text=text, kw=kw)
        return [SimpleNamespace(slots=[_slot(["X", "Y"], steps=3), _slot(["Z"])])]

    monkeypatch.setattr("citescout.pipeline.slot_run.find_slots", fake_find_slots)
    item = _item("a", published_before=date(2020, 1, 1), exclude=["p:1"])
    out = await make_find(Settings(), object())(item, "S-slots")
    assert got["text"] == "t a"
    assert got["kw"]["published_before"] == date(2020, 1, 1)
    assert got["kw"]["exclude"] == frozenset({"p:1"})
    assert "focus_at" not in got["kw"]  # every slot of the sentence is searched
    assert [r.title for r in out.recs] == ["X", "Z", "Y"]
    assert out.steps == 3


def test_slot_recs_keep_only_what_the_user_is_shown():
    from types import SimpleNamespace

    from citescout.evaluation.runner import merge_slot_recs

    one = _slot([f"A{i}" for i in range(8)])
    one.slot = SimpleNamespace(need_max=1)  # one work: 3 shown
    many = _slot([f"B{i}" for i in range(12)])
    many.slot = SimpleNamespace(need_max=10)  # all prior work: 10 shown
    out = merge_slot_recs([SimpleNamespace(slots=[one, many])], shown_only=True)
    assert sum(r.title.startswith("A") for r in out) == 3
    assert sum(r.title.startswith("B") for r in out) == 10
