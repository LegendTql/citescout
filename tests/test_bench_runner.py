import json
from types import SimpleNamespace as NS

from citescout.bench import (
    load_cases,
    rank_expected,
    recall_at,
    render_summary,
    run_bench,
)
from citescout.pipeline.run import PaidClaimsCapError

CASE = {
    "name": "c1",
    "input": "claim",
    "papers": [
        {"title": "Alpha: A Study", "name": "Alpha"},
        {"title": "Beta Systems"},
        {"title": "Gamma"},
    ],
}


def _res(titles, tokens=5, stop="done"):
    return NS(
        recommendations=[NS(paper=NS(title=t)) for t in titles],
        trace=NS(llm_tokens=tokens, stop_reason=stop),
    )


def test_load_cases(tmp_path):
    (tmp_path / "b.json").write_text(json.dumps({"input": "x", "papers": []}))
    (tmp_path / "a.json").write_text(json.dumps({"input": "y", "papers": []}))
    cases = load_cases(tmp_path)
    assert [c["name"] for c in cases] == ["a", "b"]


def test_real_bench_cases_load():
    from pathlib import Path

    cases = load_cases(Path(__file__).parent / "regression" / "bench")
    assert len(cases) == 8
    assert all(c["papers"] and c["input"] for c in cases)


def test_rank_and_recall_use_title_key():
    got = ["Other", "alpha: a study", "Beta Systems!"]
    ranks = rank_expected(CASE, got)
    assert ranks == {"Alpha": 2, "Beta Systems": 3, "Gamma": None}
    assert recall_at(CASE, got, 2) == 1 / 3
    assert recall_at(CASE, got, 10) == 2 / 3
    assert recall_at({"papers": []}, got, 10) == 0.0


async def test_run_bench_collects_rows_and_handles_cap():
    calls = []

    async def find(text, mode):
        calls.append(mode)
        if mode == "agent":
            raise PaidClaimsCapError("too many")
        return [_res(["Alpha: A Study", "x"], tokens=7, stop="enough")]

    rows = await run_bench([CASE], ["pipeline", "agent"], find, k=10)
    assert calls == ["pipeline", "agent"]
    ok, capped = rows
    assert ok["recall"] == 1 / 3 and ok["tokens"] == 7 and ok["stop"] == "enough"
    assert ok["ranks"]["Alpha"] == 1 and ok["error"] is None
    assert "PaidClaimsCapError" in capped["error"] and capped["tokens"] == 0
    assert capped["recall"] == 0.0


def test_render_summary():
    rows = [
        {
            "case": "c1",
            "mode": "pipeline",
            "recall": 2 / 3,
            "ranks": {"Alpha": 1, "Gamma": None},
            "tokens": 7,
            "seconds": 1.234,
            "stop": "enough",
            "error": None,
        },
        {
            "case": "c1",
            "mode": "agent",
            "recall": 0.0,
            "ranks": {},
            "tokens": 0,
            "seconds": 0.1,
            "stop": "",
            "error": "PaidClaimsCapError: x",
        },
    ]
    md = render_summary(rows, k=10)
    assert "| case | mode | recall@10 |" in md
    assert "Alpha:1, Gamma:-" in md and "0.67" in md and "1.2" in md
    assert "ERROR PaidClaimsCapError: x" in md


async def test_run_bench_records_any_exception_and_continues():
    async def find(text, mode):
        if mode == "agent":
            raise RuntimeError("boom")
        return [_res(["Alpha: A Study"])]

    rows = await run_bench([CASE], ["agent", "pipeline"], find, k=10)
    bad, ok = rows
    assert bad["error"] == "RuntimeError: boom" and bad["recall"] == 0.0
    assert ok["error"] is None and ok["recall"] == 1 / 3


async def test_run_bench_calls_on_row_after_every_row():
    seen = []

    async def find(text, mode):
        return [_res(["Alpha: A Study"])]

    await run_bench(
        [CASE], ["a", "b"], find, on_row=lambda rows: seen.append(len(rows))
    )
    assert seen == [1, 2]
