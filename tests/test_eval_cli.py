"""`citescout eval ...` commands (offline: deps and search are faked)."""

import json
from datetime import date

import pytest
from typer.testing import CliRunner

from citescout.evaluation.cli import eval_app
from citescout.evaluation.items import EvalItem, TruthRef, save_items
from citescout.evaluation.runner import select_items

runner = CliRunner()


def _item(id_, split):
    return EvalItem(
        id=id_,
        kind="sentence",
        text="text " + id_,
        truth=[TruthRef(key="k", title="K")],
        split=split,
        published_before=date(2024, 1, 1),
        source={"venue": "SOSP"},
    )


def _items(n_seen=6, n_held=3):
    return [_item(f"s{i}", "seen") for i in range(n_seen)] + [
        _item(f"h{i}", "heldout") for i in range(n_held)
    ]


def test_select_items_interleaves_splits_and_is_deterministic():
    items = _items()
    a = select_items(items, 4, 13)
    assert [i.split for i in a] in (
        ["seen", "heldout", "seen", "heldout"],
        ["heldout", "seen", "heldout", "seen"],
    )
    assert [i.id for i in a] == [i.id for i in select_items(list(items), 4, 13)]
    assert [i.id for i in a] == [i.id for i in select_items(items[::-1], 4, 13)]
    every = select_items(items, 100, 13)
    assert sorted(i.id for i in every) == sorted(i.id for i in items)
    assert sum(i.split == "heldout" for i in select_items(items, 6, 13)) == 3


class _Deps:
    async def aclose(self):
        pass


@pytest.fixture
def fake_run(monkeypatch, tmp_path):
    seen = {}

    def fake_build(settings):
        seen["settings"] = settings
        return _Deps()

    def fake_make_find(settings, deps, llm_only=None):
        async def find(item, config):
            seen.setdefault("ids", []).append(item.id)
            return []

        return find

    monkeypatch.setattr("citescout.pipeline.run.build_deps", fake_build)
    monkeypatch.setattr("citescout.evaluation.runner.make_find", fake_make_find)
    monkeypatch.delenv("CITESCOUT_EMAIL", raising=False)
    cfg = tmp_path / "c.toml"
    cfg.write_text(f'llm_cache = true\n[index]\npath = "{tmp_path / "idx.sqlite"}"\n')
    ds = tmp_path / "ds.jsonl"
    save_items(_items(), ds)
    seen["cfg"], seen["ds"] = cfg, ds
    return seen


def _run(fake_run, tmp_path, *extra):
    return runner.invoke(
        eval_app,
        [
            "run", "--configs", "A0-web", "--limit", "4",
            "--dataset", str(fake_run["ds"]), "--out", str(tmp_path / "run"),
            "--config", str(fake_run["cfg"]), *extra,
        ],
    )  # fmt: skip


def test_run_disables_llm_cache_and_writes_run_json(fake_run, tmp_path):
    r = _run(fake_run, tmp_path)
    assert r.exit_code == 0, r.output
    assert fake_run["settings"].llm_cache is False
    assert "seen 2" in r.output and "heldout 2" in r.output
    assert sorted(fake_run["ids"]) == sorted(
        i.id for i in select_items(_items(), 4, 13)
    )
    meta = json.loads((tmp_path / "run" / "run.json").read_text())
    inv = meta["invocations"][-1]
    assert inv["llm_cache"] is False and inv["seed"] == 13 and inv["limit"] == 4
    assert inv["configs"] == ["A0-web"]
    assert inv["datasets"][0]["items"] == 9 and inv["datasets"][0]["selected"] == 4
    assert inv["models"]["fast_llm"] == "deepseek-flash"
    assert inv["embedding_model"] == "text-embedding-v3"
    assert inv["heldout_after"] == "2025-07-01" and inv["started"]
    assert inv["index"]["path"].endswith("idx.sqlite") and inv["index"]["mtime"] is None


def test_run_use_llm_cache_flag_and_seed(fake_run, tmp_path):
    r = _run(fake_run, tmp_path, "--use-llm-cache", "--seed", "5")
    assert r.exit_code == 0, r.output
    assert fake_run["settings"].llm_cache is True
    r = _run(fake_run, tmp_path)
    meta = json.loads((tmp_path / "run" / "run.json").read_text())
    assert [i["llm_cache"] for i in meta["invocations"]] == [True, False]
    assert meta["invocations"][0]["seed"] == 5


def test_run_checks_dataset_and_index(fake_run, tmp_path):
    r = runner.invoke(
        eval_app,
        ["run", "--configs", "A0-web", "--limit", "1", "--dataset",
         str(tmp_path / "missing.jsonl"), "--config", str(fake_run["cfg"])],
    )  # fmt: skip
    assert r.exit_code == 2 and "missing.jsonl" in r.output
    r = runner.invoke(
        eval_app,
        ["run", "--configs", "L0-llm-only", "--limit", "1", "--dataset",
         str(fake_run["ds"]), "--config", str(fake_run["cfg"])],
    )  # fmt: skip
    assert r.exit_code == 2 and "index" in r.output


# --- judge / label-sheet / report ------------------------------------------


def _write_rows(run, rows):
    run.mkdir(parents=True, exist_ok=True)
    (run / "results.jsonl").write_text(
        "".join(r.model_dump_json() + "\n" for r in rows)
    )


def _res(config, item_id, recs, kind="sentence"):
    from citescout.evaluation.runner import ResultRow

    return ResultRow(
        config=config, item_id=item_id, kind=kind, split="seen", recs=recs, hits=[],
        tokens=10, seconds=1.0, steps=1, stop="done", dropped_by_gate=0,
    )  # fmt: skip


@pytest.fixture
def judged_run(monkeypatch, tmp_path, small_db):
    from fakes import FakeLLM

    from citescout.evaluation.judge import JudgeOut
    from citescout.evaluation.score import RecRow

    class Flaky(FakeLLM):
        def __init__(self):
            super().__init__(lambda s, u, sc: JudgeOut(label="yes"))

        async def complete_json(self, system, user, schema):
            if "Broken" in user:
                raise RuntimeError("timeout")
            return await super().complete_json(system, user, schema)

    class Deps:
        judge_llm = Flaky()

        async def aclose(self):
            pass

    monkeypatch.setattr("citescout.pipeline.run.build_deps", lambda s: Deps())
    monkeypatch.delenv("CITESCOUT_EMAIL", raising=False)
    cfg = tmp_path / "c.toml"
    cfg.write_text(f'[index]\npath = "{tmp_path / "small.sqlite"}"\n')
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    save_items([_item("s1", "seen")], a)
    save_items([_item("s2", "seen")], b)
    run = tmp_path / "run"
    _write_rows(
        run,
        [
            _res("A6-pipeline", "s1", [RecRow(node="p:2", key="x", title="Two", verdict="v")]),
            _res("A6-pipeline", "s2", [RecRow(node="p:3", key="y", title="Broken", verdict="v")]),
            _res("A6-pipeline", "gone", [RecRow(node="p:4", key="z", title="Z", verdict="v")]),
        ],
    )  # fmt: skip
    return {"cfg": cfg, "a": a, "b": b, "run": run}


def test_judge_takes_several_datasets_and_reports_failures(judged_run):
    j = judged_run
    before = (j["run"] / "results.jsonl").read_text()
    r = runner.invoke(
        eval_app,
        ["judge", "--out", str(j["run"]), "--dataset", str(j["a"]),
         "--dataset", str(j["b"]), "--config", str(j["cfg"])],
    )  # fmt: skip
    assert r.exit_code == 0, r.output
    assert "1 result rows had no matching item" in r.output
    assert "1 pairs not labelled; rerun to retry" in r.output
    assert "1 judged pairs" in r.output
    assert (j["run"] / "results.jsonl").read_text() == before


def test_label_sheet_takes_several_datasets(judged_run):
    j = judged_run
    (j["run"] / "judge.jsonl").write_text(
        '{"item_id": "s1", "rec_key": "p:2", "label": "yes"}\n'
        '{"item_id": "s2", "rec_key": "p:3", "label": "no"}\n{"item_id": "s'
    )
    before = (j["run"] / "judge.jsonl").read_text()
    r = runner.invoke(
        eval_app,
        ["label-sheet", "--out", str(j["run"]), "--dataset", str(j["a"]),
         "--dataset", str(j["b"]), "--n", "10", "--config", str(j["cfg"])],
    )  # fmt: skip
    assert r.exit_code == 0, r.output
    assert "wrote 2 rows" in r.output
    assert "1 result rows had no matching item" in r.output
    assert (j["run"] / "judge.jsonl").read_text() == before


def test_report_reads_run_json_kappa_path_and_no_audit(judged_run, tmp_path):
    from citescout.evaluation.score import RecRow

    j = judged_run
    _write_rows(
        j["run"],
        [
            _res("L0-llm-only", "s1", [RecRow(key="q", title="Q", verdict="fabricated"),
                                      RecRow(key="r", title="R", verdict="exists")]),
            _res("A6-pipeline", "s1", [RecRow(node="p:2", key="x", title="Two", verdict="v")]),
        ],
    )  # fmt: skip
    (j["run"] / "run.json").write_text(
        json.dumps({"invocations": [{"started": "T0", "configs": ["A6-pipeline"],
                                     "llm_cache": False, "seed": 13}]})
    )  # fmt: skip
    kp = tmp_path / "elsewhere.json"
    kp.write_text(json.dumps({"n": 4, "kappa_3class": 0.7, "kappa_binary": 0.8}))
    r = runner.invoke(
        eval_app,
        ["report", "--run", str(j["run"]), "--dataset", str(j["a"]), "--no-audit",
         "--kappa", str(kp), "--config", str(j["cfg"])],
    )  # fmt: skip
    assert r.exit_code == 0, r.output
    md = (j["run"] / "report.md").read_text()
    assert "- T0: A6-pipeline" in md and "off in every run" in md
    assert "kappa 3-class 0.70" in md
    l0 = next(x for x in md.splitlines() if x.startswith("| L0-llm-only |"))
    assert "50.0%" in l0
    a6 = next(x for x in md.splitlines() if x.startswith("| A6-pipeline |"))
    assert "—" in a6.split("|")[8]


def test_build_topics_from_bench_cases(tmp_path):
    from citescout.evaluation.items import load_items

    cases = tmp_path / "bench"
    cases.mkdir()
    (cases / "lru.json").write_text(
        json.dumps({"input": "Caching evicts pages.", "papers": [{"title": "LRU-K"}]})
    )
    out = tmp_path / "topics.jsonl"
    r = runner.invoke(
        eval_app, ["build-topics", "--cases", str(cases), "--out", str(out)]
    )
    assert r.exit_code == 0, r.output
    items = load_items(out)
    assert [i.id for i in items] == ["lru"] and items[0].kind == "topic"
    assert "wrote 1 topic items" in r.output
    r = runner.invoke(eval_app, ["build-topics", "--cases", str(tmp_path / "none")])
    assert r.exit_code == 2
