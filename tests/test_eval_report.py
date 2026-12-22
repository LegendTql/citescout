from citescout.config import EvalConfig
from citescout.evaluation.items import EvalItem, TruthRef
from citescout.evaluation.report import render_report
from citescout.evaluation.runner import ResultRow
from citescout.evaluation.score import RecRow


def _item(id_, split):
    return EvalItem(
        id=id_,
        kind="sentence",
        text="t",
        truth=[TruthRef(key="k1", title="K1")],
        split=split,
    )


def _row(config, item_id, split, hit=True, error=None, tokens=1000):
    recs = [RecRow(key="k1", title="K1", verdict="verified")] if hit else []
    return ResultRow(
        config=config,
        item_id=item_id,
        kind="sentence",
        split=split,
        recs=recs,
        hits=[1] if hit else [],
        tokens=tokens,
        seconds=2.0,
        steps=3,
        stop="done",
        dropped_by_gate=0,
        error=error,
    )


ITEMS = [_item("a", "seen"), _item("b", "heldout")]
ROWS = [
    _row("A6-pipeline", "a", "seen"),
    _row("A6-pipeline", "b", "heldout"),
    _row("A1-keyword", "a", "seen"),
    _row("A1-keyword", "b", "heldout", hit=False, error="Boom", tokens=0),
]


def test_report_has_one_row_per_config_and_split_sections():
    md = render_report(ROWS, ITEMS, {}, {}, EvalConfig())
    assert "| A1-keyword |" in md and "| A6-pipeline |" in md
    assert "seen" in md and "heldout" in md
    assert md.index("A1-keyword") < md.index("A6-pipeline")


def test_metrics_errors_cost_and_footnotes():
    fab = {
        ("A6-pipeline", "a"): {"fabricated": 0, "exists": 2, "unverified": 1},
        ("A6-pipeline", "b"): {"fabricated": 0, "exists": 3, "unverified": 2},
    }
    md = render_report(
        ROWS, ITEMS, {}, fab, EvalConfig(), audit_note="index only", kappa={"n": 9}
    )
    a1 = next(ln for ln in md.splitlines() if ln.startswith("| A1-keyword |"))
    cells = [c.strip() for c in a1.strip("|").split("|")]
    assert cells[1] == "2" and cells[2] == "0.500"  # error row counts as 0 recall
    assert cells[-1] == "1"  # errors
    assert cells[9] == "1,000"  # tokens: mean over non-error rows
    assert "0.0% (3 unv.)" in md
    assert "85 %" in md and "upper bound" in md and "same model" in md
    assert "index only" in md and "kappa" in md
    assert "(single claim)" not in md and "single claim" in md


def test_l0_first_and_no_split_tables_when_only_none():
    items = [_item("a", "none")]
    rows = [_row("A6-pipeline", "a", "none"), _row("L0-llm-only", "a", "none")]
    md = render_report(rows, items, {}, {}, EvalConfig())
    assert md.index("L0-llm-only") < md.index("A6-pipeline")
    assert "### sentence: seen" not in md


def _cells(md, config):
    ln = next(x for x in md.splitlines() if x.startswith(f"| {config} |"))
    return [c.strip() for c in ln.strip("|").split("|")]


def test_p10_dash_without_labels_and_value_with_labels():
    from citescout.evaluation.judge import precision_at

    md = render_report(ROWS, ITEMS, None, {}, EvalConfig())
    assert _cells(md, "A6-pipeline")[6] == "—"
    assert "P@10 needs `citescout eval judge`" in md
    md = render_report(ROWS, ITEMS, {}, {}, EvalConfig())
    assert _cells(md, "A6-pipeline")[6] == f"{precision_at(ROWS[0], {}, 10):.3f}"
    assert "needs `citescout eval judge`" not in md


def test_all_error_config_shows_dashes():
    rows = [_row("A1-keyword", "a", "seen", hit=False, error="x", tokens=0)]
    c = _cells(render_report(rows, ITEMS, {}, {}, EvalConfig()), "A1-keyword")
    assert c[2] == "0.000" and c[-1] == "1"
    assert c[8:12] == ["—"] * 4


def test_unmatched_rows_noted():
    rows = ROWS + [_row("A6-pipeline", "zzz", "seen")]
    md = render_report(rows, ITEMS, {}, {}, EvalConfig())
    assert "1 result rows had no matching item" in md
    assert "R@20 exceeds R@10" in md
    assert "had no matching" not in render_report(ROWS, ITEMS, {}, {}, EvalConfig())


def _rec(key, verdict="supports", node=None):
    return RecRow(node=node, key=key, title=key.upper(), verdict=verdict)


def test_tables_use_common_items_plus_per_config_table():
    items = [_item("a", "seen"), _item("b", "seen"), _item("c", "seen")]
    rows = [
        _row("A6-pipeline", "a", "seen"),
        _row("A6-pipeline", "b", "seen", hit=False),
        _row("A6-pipeline", "c", "seen", hit=False),
        _row("A1-keyword", "a", "seen"),
    ]
    md = render_report(rows, items, {}, {}, EvalConfig())
    main = md.split("#### ")[0]
    assert _cells(main, "A6-pipeline")[1:3] == ["1", "1.000"]
    assert "1 items common to all" in md
    own = md.split("#### ")[1]
    assert "each config on all of its own items" in own
    assert _cells(own, "A6-pipeline")[1:3] == ["3", "0.333"]
    same = render_report(ROWS, ITEMS, {}, {}, EvalConfig())
    assert "####" not in same and "common to all" not in same


def test_p10_only_at_full_judge_coverage():
    row = _row("A6-pipeline", "a", "seen").model_copy(
        update={"recs": [_rec("k1"), _rec("x"), _rec("y")]}
    )
    rows = [row]
    md = render_report(rows, ITEMS, {("a", "x"): "yes"}, {}, EvalConfig())
    assert _cells(md, "A6-pipeline")[6] == "—"
    assert "Judge coverage below 100 %" in md and "A6-pipeline 1/2 (50 %)" in md
    labels = {("a", "x"): "yes", ("a", "y"): "no"}
    md = render_report(rows, ITEMS, labels, {}, EvalConfig())
    assert _cells(md, "A6-pipeline")[6] == f"{2 / 3:.3f}"
    assert "Judge coverage below" not in md


def test_l0_all_unverified_row_left_out_of_p10():
    l0 = [
        _row("L0-llm-only", "a", "seen").model_copy(
            update={"recs": [_rec("k1", "exists")]}
        ),
        _row("L0-llm-only", "b", "heldout", hit=False).model_copy(
            update={"recs": [_rec("q", "unverified")]}
        ),
    ]
    md = render_report(l0, ITEMS, {}, {}, EvalConfig())
    assert _cells(md, "L0-llm-only")[6] == "1.000"


def test_fabricated_per_table_and_leaks_gate_dropped():
    rows = [
        _row("A6-pipeline", "a", "seen").model_copy(
            update={"excluded_leaks": 2, "dropped_by_gate": 4}
        ),
        _row("A6-pipeline", "b", "heldout"),
    ]
    fab = {
        ("A6-pipeline", "a"): {"exists": 3, "fabricated": 1, "unverified": 0},
        ("A6-pipeline", "b"): {"exists": 1, "fabricated": 0, "unverified": 2},
    }
    md = render_report(rows, ITEMS, {}, fab, EvalConfig())
    tables = md.split("### ")[1:]
    assert _cells(tables[0], "A6-pipeline")[7] == "20.0% (2 unv.)"
    assert _cells(tables[1], "A6-pipeline")[7] == "25.0%"
    assert _cells(tables[2], "A6-pipeline")[7] == "0.0% (2 unv.)"
    assert _cells(tables[0], "A6-pipeline")[12] == "2.0"  # gate-dropped/claim
    assert "excluded source paper: 2 (expected 0)" in tables[0]
    assert "excluded source paper: 0 (expected 0)" in tables[2]
    assert "gate-dropped/claim" in md


def test_oracle_truth_coverage_and_venues():
    items = [
        EvalItem(
            id="p1", kind="paper", text="t", split="none",
            truth=[TruthRef(key=f"k{i}", title="K") for i in range(20)],
            source={"venue": "SOSP", "refs_total": 40, "unresolved": 10},
        ),
        EvalItem(
            id="p2", kind="paper", text="t", split="none",
            truth=[TruthRef(key="k1", title="K")],
            source={"venue": "OSDI", "refs_total": 10, "unresolved": 5},
        ),
    ]  # fmt: skip
    rows = [
        _row("A6-pipeline", i, "none").model_copy(update={"kind": "paper"})
        for i in ("p1", "p2")
    ]
    md = render_report(rows, items, {}, {}, EvalConfig())
    assert "Oracle R@10: 0.750" in md
    assert "on average 62 %" in md
    assert "Venues (2 items): SOSP 1, OSDI 1." in md


def test_header_cache_and_kappa_notes():
    meta = {
        "invocations": [
            {"started": "2026-12-12T10:00:00", "configs": ["A6-pipeline"],
             "datasets": [{"path": "d.jsonl", "items": 50, "selected": 10}],
             "limit": 10, "seed": 13, "llm_cache": False,
             "models": {"fast_llm": "deepseek-chat", "judge_llm": "deepseek-chat"},
             "embedding_model": "emb", "heldout_after": "2025-07-01",
             "index": {"path": "i.sqlite", "mtime": "2026-12-01T00:00:00"}},
        ]
    }  # fmt: skip
    kappa = {"n": 10, "kappa_3class": 0.9, "kappa_binary": 0.95, "n_judged": 6,
             "kappa_3class_judged": 0.5, "kappa_binary_judged": 0.6}  # fmt: skip
    md = render_report(ROWS, ITEMS, {}, {}, EvalConfig(), kappa=kappa, meta=meta)
    assert "d.jsonl (10 of 50 items)" in md and "seed 13" in md
    assert "LLM response cache: off in every run" in md
    assert "HTTP cache" in md
    i = md.index("judge-labelled pairs (n=6): kappa 3-class 0.50")
    assert i < md.index("(n=10): kappa 3-class 0.90")
    on = {"invocations": [dict(meta["invocations"][0], llm_cache=True)]}
    assert "ON in 1 of 1 runs" in render_report(
        ROWS, ITEMS, {}, {}, EvalConfig(), meta=on
    )
    inv = dict(
        meta["invocations"][0],
        configs=["A6-nosuggest", "A6-pipeline"],
        config_settings={
            "A6-nosuggest": {"mode": "pipeline", "ablation": {"use_suggest": False}},
            "A6-pipeline": {"mode": "pipeline", "ablation": {"use_suggest": True}},
        },
    )
    md = render_report(ROWS, ITEMS, {}, {}, EvalConfig(), meta={"invocations": [inv]})
    assert "A6-nosuggest (suggest off), A6-pipeline (suggest on)" in md
    assert "A6-pipeline (suggest" not in render_report(
        ROWS, ITEMS, {}, {}, EvalConfig(), meta=meta
    )
    md = render_report(ROWS, ITEMS, {}, {}, EvalConfig(), kappa={"n": 0})
    assert "Agreement with human labels: —" in md
    assert "no run.json" in md


def test_cost_and_cutoff_footnotes():
    md = render_report(ROWS, ITEMS, {}, {}, EvalConfig())
    assert "not the evaluation judge" in md and "web-search APIs" in md
    assert "whole-graph citation counts" in md and "co-citation" in md
    assert "Graph-neighbour ordering (`expand`)" in md and "arm-neutral" in md
