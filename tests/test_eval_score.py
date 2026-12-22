from datetime import date

from citescout.config import Settings, load_settings
from citescout.evaluation.items import (
    EvalItem,
    TruthRef,
    load_items,
    save_items,
    topic_items_from_bench,
)
from citescout.evaluation.score import RecRow, hit_ranks, mrr, recall_at
from citescout.index.db import title_key


def test_hit_by_node_doi_or_title_key_counts_each_truth_once():
    item = EvalItem(
        id="i",
        kind="paper",
        text="t",
        split="seen",
        published_before=None,
        exclude=[],
        exclude_keys=[],
        source={},
        truth=[
            TruthRef(node="p:1", doi=None, key="a", title="A"),
            TruthRef(node=None, doi="10.1/x", key="b", title="B"),
            TruthRef(node=None, doi=None, key="c", title="C"),
        ],
    )
    recs = [
        RecRow(
            node="p:9", doi=None, key="zz", title="Z", verdict="supports", index_id=9
        ),
        RecRow(
            node="p:1", doi=None, key="a", title="A", verdict="supports", index_id=1
        ),
        RecRow(
            node=None,
            doi="10.1/x",
            key="other",
            title="B'",
            verdict="partial",
            index_id=None,
        ),
        RecRow(
            node="p:7", doi=None, key="c", title="C", verdict="supports", index_id=7
        ),
        RecRow(
            node="p:1", doi=None, key="a", title="A dup", verdict="supports", index_id=1
        ),
    ]
    assert hit_ranks(item, recs) == [2, 3, 4]
    assert recall_at(item, recs, 3) == 2 / 3
    assert recall_at(item, recs, 10) == 1.0
    assert mrr(item, recs) == 0.5


def test_empty_truth_gives_zero_not_error():
    item = EvalItem(
        id="i",
        kind="paper",
        text="t",
        truth=[],
        split="none",
        published_before=None,
        exclude=[],
        exclude_keys=[],
        source={},
    )
    assert recall_at(item, [], 10) == 0.0 and mrr(item, []) == 0.0


def test_topic_items_from_bench_uses_title_keys():
    items = topic_items_from_bench(
        [{"name": "c", "input": "x", "papers": [{"title": "LIRS: An Efficient ..."}]}]
    )
    assert items[0].kind == "topic" and items[0].truth[0].key == title_key(
        "LIRS: An Efficient ..."
    )


def test_eval_config_defaults():
    assert Settings().eval.heldout_after == date(2025, 7, 1)


def test_eval_table_in_config_file(tmp_path, monkeypatch):
    cfg = tmp_path / "c.toml"
    cfg.write_text("[eval]\nheldout_after = 2025-01-01\njudge_concurrency = 2\n")
    monkeypatch.delenv("CITESCOUT_EMAIL", raising=False)
    s = load_settings(cfg)
    assert s.eval.heldout_after == date(2025, 1, 1) and s.eval.judge_concurrency == 2


def test_items_jsonl_round_trip(tmp_path):
    item = EvalItem(
        id="i",
        kind="paper",
        text="t",
        split="heldout",
        published_before=date(2025, 8, 1),
        truth=[TruthRef(node="p:1", key="a", title="A")],
    )
    save_items([item], tmp_path / "x" / "items.jsonl")
    assert load_items(tmp_path / "x" / "items.jsonl") == [item]
