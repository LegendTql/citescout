import csv
import json

from fakes import FakeLLM

from citescout.evaluation.items import EvalItem, TruthRef
from citescout.evaluation.judge import (
    JudgeOut,
    cohen_kappa,
    export_label_sheet,
    judge_rows,
    kappa_report,
    precision_at,
)
from citescout.evaluation.runner import ResultRow
from citescout.evaluation.score import RecRow


def rec(node, title="T", verdict="accepted", index_id=None, doi=None):
    return RecRow(
        node=node, doi=doi, key=title.lower(), title=title, verdict=verdict,
        index_id=index_id,
    )  # fmt: skip


def row_with(hits, recs, config="A6-pipeline", item_id="i"):
    return ResultRow(
        config=config, item_id=item_id, kind="sentence", split="seen", recs=recs,
        hits=hits, tokens=0, seconds=0.0, steps=0, stop="done", dropped_by_gate=0,
    )  # fmt: skip


def item(id_="i"):
    return EvalItem(
        id=id_,
        kind="sentence",
        text="Caching, a topic.",
        truth=[TruthRef(key="k", title="K")],
    )


class CountingLLM(FakeLLM):
    def __init__(self, label="no"):
        super().__init__(lambda s, u, sc: JudgeOut(label=label, reason="r"))

    @property
    def n(self):
        return len(self.calls)


def test_cohen_kappa_known_values():
    assert cohen_kappa(["y", "y", "n", "n"], ["y", "y", "n", "n"]) == 1.0
    assert round(cohen_kappa(["y", "y", "n", "n"], ["y", "n", "y", "n"]), 3) == 0.0
    assert cohen_kappa([], []) == 0.0


def test_precision_counts_partial_as_half():
    row = row_with([1], [rec("p:7"), rec("p:8"), rec("p:9"), rec("p:10")])
    labels = {("i", "p:8"): "yes", ("i", "p:9"): "partial"}
    assert precision_at(row, labels, 10) == (1 + 1 + 0.5) / 4
    assert precision_at(row_with([], []), {}, 10) == 0.0


def test_precision_excludes_unverified():
    row = row_with([], [rec("p:1", verdict="exists"), rec("p:2", verdict="unverified")])
    assert precision_at(row, {("i", "p:1"): "yes"}) == 1.0


async def test_judge_rows_skips_hits_and_caches(tmp_path, small_db):
    recs = [
        rec("p:1", index_id=1),
        rec("p:2", index_id=2),
        rec("x:W100"),
        rec(None, "No id"),
    ]
    rows = [row_with([1], recs), row_with([], recs, config="other")]
    llm = CountingLLM("no")
    a = await judge_rows(rows, [item()], small_db, llm, out=tmp_path)
    assert llm.n == 4  # p:2, W100, No id; p:1 only in the second row
    b = await judge_rows(rows, [item()], small_db, llm, out=tmp_path)
    assert llm.n == 4
    assert a == b
    assert len((tmp_path / "judge.jsonl").read_text().splitlines()) == llm.n


async def test_judge_rows_cache_and_partial_line(tmp_path, small_db):
    rows = [row_with([], [rec("p:2", index_id=2), rec("p:3", index_id=3)])]
    llm = CountingLLM("yes")
    await judge_rows(rows, [item()], small_db, llm, out=tmp_path)
    p = tmp_path / "judge.jsonl"
    p.write_text(p.read_text() + '{"item_id": "i", "rec_k')
    llm2 = CountingLLM("yes")
    labels = await judge_rows(rows, [item()], small_db, llm2, out=tmp_path)
    assert llm2.n == 0 and labels == {("i", "p:2"): "yes", ("i", "p:3"): "yes"}


async def test_judge_prompt_has_abstract_and_l0_verdicts(tmp_path, small_db):
    rows = [
        row_with(
            [],
            [
                rec("p:1", index_id=1, verdict="exists"),
                rec("p:90", verdict="fabricated"),
                rec("p:91", verdict="unverified"),
            ],
        )
    ]
    llm = CountingLLM("yes")
    labels = await judge_rows(rows, [item()], small_db, llm)
    assert llm.n == 1 and "We study caching." in llm.calls[0][1]
    assert labels == {("i", "p:1"): "yes"}  # fabricated: "no" from its own verdict


def _sheet_fixture(tmp_path, small_db):
    recs = [rec("p:1", 'Paper, "One"', index_id=1), rec("p:2", "Two", index_id=2),
            rec("p:3", "Three", index_id=3), rec("p:4", "Four", index_id=4)]  # fmt: skip
    rows = [row_with([1, 2], recs[:4])]
    labels = {("i", "p:3"): "partial", ("i", "p:4"): "no"}
    return labels, rows


def test_label_sheet_hides_labels(tmp_path, small_db):
    labels, rows = _sheet_fixture(tmp_path, small_db)
    n = export_label_sheet(
        labels, [item()], rows, n=4, seed=13, path=tmp_path / "sheet.csv", db=small_db
    )
    assert n == 4
    text = (tmp_path / "sheet.csv").read_text()
    assert text.splitlines()[0] == "id,sentence,paper_title,paper_abstract,human_label"
    assert "A6-pipeline" not in text and "partial" not in text and "truth" not in text
    recs = list(csv.DictReader(text.splitlines(keepends=True)))
    assert {r["human_label"] for r in recs} == {""}
    key = json.loads((tmp_path / "labels_key.json").read_text())
    assert sorted(v["judge_label"] for v in key.values()) == [
        "no",
        "partial",
        "truth",
        "truth",
    ]
    assert all(v["configs"] == ["A6-pipeline"] for v in key.values())


def test_kappa_report(tmp_path, small_db):
    labels, rows = _sheet_fixture(tmp_path, small_db)
    sheet = tmp_path / "sheet.csv"
    export_label_sheet(labels, [item()], rows, n=4, path=sheet, db=small_db)
    key = json.loads((tmp_path / "labels_key.json").read_text())
    rs = list(csv.DictReader(sheet.open()))
    for r in rs:
        j = key[r["id"]]["judge_label"]
        r["human_label"] = "YES" if j == "truth" else j
    rs[0]["human_label"] = ""
    with open(sheet, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rs[0]))
        w.writeheader()
        w.writerows(rs)
    rep = kappa_report(sheet, tmp_path / "labels_key.json")
    assert rep["n"] == 3 and rep["skipped"] == 1
    assert rep["agreement"] == 1.0 and rep["kappa_3class"] == 1.0


def test_abstract_falls_back_to_doi_and_title_key(small_db):
    from citescout.evaluation.judge import _abstract
    from citescout.evaluation.sentences import external_index
    from citescout.index.db import title_key

    small_db.execute("UPDATE external_works SET abstract = 'Belady study.'")
    ext = external_index(small_db)
    by_doi = RecRow(doi="10.1/ONE", key="zz", title="x", verdict="supports")
    assert _abstract(small_db, by_doi, ext) == "We study caching."
    by_key = RecRow(key=title_key("Paper One"), title="Paper One", verdict="exists")
    assert _abstract(small_db, by_key, ext) == "We study caching."
    ext_doi = RecRow(doi="10.1147/sj.52.0078", key="zz", title="x", verdict="v")
    assert _abstract(small_db, ext_doi, ext) == "Belady study."
    ext_key = RecRow(
        key=title_key(
            "A study of replacement algorithms for a virtual-storage computer"
        ),
        title="x",
        verdict="v",
    )
    assert _abstract(small_db, ext_key, ext) == "Belady study."
    assert (
        _abstract(small_db, RecRow(key="nothing", title="x", verdict="v"), ext) is None
    )


async def test_judge_rows_web_rec_gets_abstract_by_doi(small_db):
    rows = [row_with([], [rec(None, "Paper One web copy", doi="10.1/one")])]
    llm = CountingLLM("yes")
    await judge_rows(rows, [item()], small_db, llm)
    assert "We study caching." in llm.calls[0][1]


async def test_fabricated_l0_rec_never_labels_a_web_rec(small_db):
    l0 = row_with([], [rec(None, "Same Title", verdict="fabricated")], "L0-llm-only")
    web = row_with([], [rec(None, "Same Title", verdict="supports")], "A0-web")
    llm = CountingLLM("yes")
    labels = await judge_rows([l0, web], [item()], small_db, llm)
    assert llm.n == 1 and labels == {("i", "same title"): "yes"}
    assert precision_at(l0, labels) == 0.0  # fabricated -> "no" from its own verdict
    assert precision_at(web, labels) == 1.0


def test_precision_none_when_all_unverified():
    row = row_with([], [rec(None, "A", verdict="unverified")], "L0-llm-only")
    assert precision_at(row, {}) is None
    assert precision_at(row_with([], []), {}) == 0.0


def test_judge_coverage_counts_labelled_non_hits():
    from citescout.evaluation.judge import coverage, needs_label

    row = row_with(
        [1],
        [rec("p:1"), rec("p:2"), rec("p:3"), rec(None, "F", verdict="fabricated"),
         rec(None, "U", verdict="unverified")],
    )  # fmt: skip
    assert [needs_label(r) for r in row.recs] == [True, True, True, False, False]
    assert coverage([row], {("i", "p:2"): "yes"}) == (1, 2)
    assert coverage([row], {("i", "p:2"): "yes", ("i", "p:3"): "no"}) == (2, 2)


async def test_judge_failures_are_counted(small_db):
    from citescout.evaluation.judge import coverage

    class Flaky(FakeLLM):
        def __init__(self):
            super().__init__(lambda s, u, sc: JudgeOut(label="yes"))

        async def complete_json(self, system, user, schema):
            if "Two" in user:
                raise RuntimeError("timeout")
            return await super().complete_json(system, user, schema)

    rows = [row_with([], [rec("p:1", "One"), rec("p:2", "Two")])]
    labels = await judge_rows(rows, [item()], small_db, Flaky())
    assert labels == {("i", "p:1"): "yes"}
    have, total = coverage(rows, labels)
    assert total - have == 1


def test_kappa_report_judged_only(tmp_path, small_db):
    labels, rows = _sheet_fixture(tmp_path, small_db)
    sheet = tmp_path / "sheet.csv"
    export_label_sheet(labels, [item()], rows, n=4, path=sheet, db=small_db)
    key = json.loads((tmp_path / "labels_key.json").read_text())
    rs = list(csv.DictReader(sheet.open()))
    for r in rs:
        j = key[r["id"]]["judge_label"]
        r["human_label"] = "yes" if j == "truth" else ("no" if j == "partial" else j)
    with open(sheet, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rs[0]))
        w.writeheader()
        w.writerows(rs)
    rep = kappa_report(sheet, tmp_path / "labels_key.json")
    assert rep["n"] == 4 and rep["n_judged"] == 2
    assert rep["agreement_judged"] == 0.5
    assert rep["agreement"] == 0.75
    assert "kappa_3class_judged" in rep and "kappa_binary_judged" in rep
