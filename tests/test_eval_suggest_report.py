from citescout.config import EvalConfig
from citescout.evaluation.items import EvalItem, TruthRef
from citescout.evaluation.report import render_report
from citescout.evaluation.runner import ResultRow, run_eval
from citescout.evaluation.score import RecRow
from citescout.models import (
    Claim,
    ClaimResult,
    ClaimTrace,
    Paper,
    Recommendation,
    ScoreBreakdown,
    SuggestFunnel,
    SuggestStats,
)


def _item(id_, split="seen", truth_node="p:1"):
    return EvalItem(
        id=id_,
        kind="sentence",
        text="t " + id_,
        truth=[TruthRef(key="t1", title="T1", node=truth_node)],
        split=split,
    )


def _rec(index_id):
    return Recommendation(
        paper=Paper(title=f"T{index_id}", source="index", index_id=index_id),
        cite_key=f"k{index_id}",
        bibtex="",
        verdict="supports",
        reason="r",
        evidence="e",
        depth="abstract",
        score=ScoreBreakdown(
            recency=0, venue_kind=0, ccf_tier=0, citations=0, local_citations=0, total=0
        ),
    )


def _row(config, item_id, split, suggest):
    return ResultRow(
        config=config,
        item_id=item_id,
        kind="sentence",
        split=split,
        recs=[RecRow(key="k1", title="K1", verdict="verified")],
        hits=[1],
        tokens=1,
        seconds=1.0,
        steps=1,
        stop="done",
        dropped_by_gate=0,
        suggest=suggest,
    )


def _sg(n):
    return {
        "proposed": 10 * n,
        "matched_index": 8 * n,
        "dropped": 2 * n,
        "unverified": 0,
        "on_board": 8 * n,
        "judged": 6 * n,
        "accepted": 3 * n,
        "recommended": 2 * n,
        "recommended_hits": n,
    }


async def test_runner_records_suggest_funnel(tmp_path):
    async def find(item, config):
        trace = ClaimTrace(
            suggest=SuggestStats(proposed=10, matched=8, dropped=2, unverified=0),
            suggest_funnel=SuggestFunnel(
                matched=8,
                judged=6,
                accepted=3,
                recommended=2,
                recommended_nodes=["p:1", "p:2"],
            ),
        )
        return [
            ClaimResult(
                claim=Claim(id="c", text="t", kind="method"),
                recommendations=[_rec(1), _rec(2), _rec(3)],
                cite_command="",
                trace=trace,
            )
        ]

    rows = await run_eval([_item("a")], ["A6-pipeline"], find, tmp_path)
    assert rows[0].error is None, rows[0].error
    assert rows[0].hits == [1]
    assert rows[0].suggest == {
        "proposed": 10,
        "matched_index": 8,
        "dropped": 2,
        "unverified": 0,
        "on_board": 8,
        "judged": 6,
        "accepted": 3,
        "recommended": 2,
        "recommended_hits": 1,
    }


async def test_runner_no_traces_means_no_suggest(tmp_path):
    async def find(item, config):
        return []

    rows = await run_eval([_item("a")], ["A6-pipeline"], find, tmp_path)
    assert rows[0].suggest is None


def test_report_suggest_funnel_by_split():
    items = [_item("a", "seen"), _item("b", "heldout")]
    rows = [
        _row("B-agent-suggest", "a", "seen", _sg(1)),
        _row("B-agent-suggest", "b", "heldout", _sg(2)),
        _row("A6-pipeline", "a", "seen", None),
        _row("A6-pipeline", "b", "heldout", None),
    ]
    md = render_report(rows, items, {}, {}, EvalConfig())
    assert "## Suggestion funnel" in md
    sec = md.split("## Suggestion funnel")[1]
    sec = sec.split("\n## ")[0]
    lines = [ln for ln in sec.splitlines() if ln.startswith("| ")]
    assert any(
        ln.startswith(
            "| B-agent-suggest | all | 2 | 30 | 24 | 6 | 0 | 24 | 18 | 9 | 6 | 3 |"
        )
        for ln in lines
    )
    assert any(ln.startswith("| B-agent-suggest | seen | 1 | 10 |") for ln in lines)
    assert any(ln.startswith("| B-agent-suggest | held-out | 1 | 20 |") for ln in lines)
    assert "A6-pipeline" not in sec
    assert md.index("## Suggestion funnel") < md.index("## Notes")


def test_no_suggest_no_section():
    rows = [_row("A6-pipeline", "a", "seen", None)]
    md = render_report(rows, [_item("a")], {}, {}, EvalConfig())
    assert "Suggestion funnel" not in md


def test_old_rows_without_suggest_load():
    row = _row("A6-pipeline", "a", "seen", None)
    import json

    d = json.loads(row.model_dump_json())
    del d["suggest"]
    old = ResultRow.model_validate_json(json.dumps(d))
    assert old.suggest is None
    md = render_report([old], [_item("a")], {}, {}, EvalConfig())
    assert "A6-pipeline" in md and "Suggestion funnel" not in md
