"""Per-spot evaluation (offline: fixtures and fake engines only)."""

import asyncio
import json
from datetime import date

import pytest

from citescout.config import Settings
from citescout.evaluation import slots_dataset as D
from citescout.evaluation import slots_eval as E
from citescout.index.db import connect, title_key
from citescout.models import ClaimResult, Paper, Recommendation, ScoreBreakdown
from citescout.pipeline.slot_run import SentenceSlots
from citescout.slot_models import CiteSlot, SlotCandidate, SlotResult


def _add(db, pid, title, year, doi=None, authors=("Ann Lee",)):
    db.execute(
        "INSERT INTO papers(id, dblp_key, title, norm_title, abstract, year, pub_date,"
        " authors, doi, main_track, non_paper) VALUES (?,?,?,?,?,?,?,?,?,1,0)",
        (pid, f"k{pid}", title, title_key(title), "abs", year, f"{year}-06-01",
         json.dumps(list(authors)), doi),
    )  # fmt: skip


CITING = "Citing Paper About Caches and Their Evaluation"


@pytest.fixture
def db(tmp_path):
    d = connect(tmp_path / "i.sqlite")
    _add(d, 1, "Caching with Delayed Hits for Latency", 2020, "10.1/a")
    _add(d, 2, "Zorp: a fast system for logs", 2020)  # conference version
    _add(d, 3, "Zorp: a fast system for logs", 2021)  # arXiv/journal twin
    _add(d, 4, CITING, 2023, "10.9/self")
    d.commit()
    yield d
    d.close()


def _row(sentence, marker, adj, ref_title, ref_id, raw="raw", index=True):
    ref = None
    if ref_title is not None:
        ref = {"id": ref_id, "title": ref_title, "year": "2020", "authors": ["Lee"],
               "venue": "V" if index else "", "index": {"venue": "V"} if index else None}  # fmt: skip
    return {"section": "Intro", "sentence": sentence, "prev": "Before.", "next": "After.",
            "marker": marker, "adjacent_markers": adj, "ref": ref, "ref_raw": raw}  # fmt: skip


def _write(dirpath, stem, rows):
    dirpath.mkdir(exist_ok=True)
    (dirpath / f"{stem}.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
    )


META = {"p1": D.PaperMeta(title=CITING, date=date(2023, 5, 1), doi="10.9/self", arxiv_id="2301.0001")}  # fmt: skip
S1 = "Caches cut latency [3, 4, 5] and also help [9]."
ROWS = [
    _row(S1, "[3,", ["4,", "5]"], "Caching with Delayed Hits for Latency", "b3"),
    _row(S1, "4,", ["[3,", "5]"], "Zorp: a fast system for logs", "b4"),
    _row(S1, "5]", ["[3,", "4,"], None, None),  # no reference: dropped from gold
    _row(S1, "[9]", [], "Some web page", "b9", raw="Foo. https://example.com/x", index=False),
]  # fmt: skip


def test_build_spots_groups_markers_and_removes_them(db, tmp_path):
    _write(tmp_path / "ex", "p1", ROWS)
    spots = D.build_spots([tmp_path / "ex"], db, META, {"p1"})
    assert [s.sentence for s in spots] == [
        "Caches cut latency and also help [9].",
        "Caches cut latency [3, 4, 5] and also help.",
    ]
    a, b = spots
    assert a.split == "dev" and a.paper_date == date(2023, 5, 1)
    assert a.removed_at == len("Caches cut latency")
    assert [g.title for g in a.gold] == [
        "Caching with Delayed Hits for Latency",
        "Zorp: a fast system for logs",
    ]
    assert a.previous == "Before." and a.following == "After."
    assert b.gold[0].is_page and b.gold[0].nodes == []


def test_gold_resolution_arxiv_conference_pair_and_split(db, tmp_path):
    _write(tmp_path / "ex", "p1", ROWS)
    spot = D.build_spots([tmp_path / "ex"], db, META, set())[0]
    assert spot.split == "test"
    zorp = spot.gold[1]
    assert set(zorp.nodes) == {"p:2", "p:3"}  # both versions
    assert zorp.nodes[0] in ("p:2", "p:3")
    assert spot.gold[0].nodes == ["p:1"]
    assert not zorp.is_page
    # the citing paper is excluded as for an EvalItem
    assert spot.exclude == ["p:4"]
    assert "10.9/self" in spot.exclude_keys and "arxiv:2301.0001" in spot.exclude_keys
    assert title_key(CITING) in spot.exclude_keys


def test_unknown_or_unresolvable_paper_is_an_error_unless_skipped(db, tmp_path):
    _write(tmp_path / "ex", "p1", ROWS)
    _write(tmp_path / "ex", "nometa", ROWS)
    junk = {
        "junk": D.PaperMeta(
            title="Open access to the Proceedings", date=date(2023, 1, 1)
        )
    }
    _write(tmp_path / "ex", "junk", ROWS)
    with pytest.raises(D.UnresolvedPapersError) as e:
        D.build_spots([tmp_path / "ex"], db, {**META, **junk}, set())
    assert e.value.stems == ["junk", "nometa"]
    skipped = []
    spots = D.build_spots([tmp_path / "ex"], db, {**META, **junk}, set(), skipped)
    assert skipped == ["junk", "nometa"] and {s.paper for s in spots} == {"p1"}
    assert all(s.exclude or s.exclude_keys for s in spots)


def test_meta_node_is_used_for_exclusion(db, tmp_path):
    _write(tmp_path / "ex", "q", ROWS)
    meta = {"q": D.PaperMeta(title="Whatever", date=date(2023, 1, 1), node="p:4")}
    spots = D.build_spots([tmp_path / "ex"], db, meta, set())
    assert spots and all(s.exclude[0] == "p:4" for s in spots)


def test_adjacent_brackets_form_one_spot(db, tmp_path):
    s = "Sequence parallelism [21][23], [24] helps."
    rows = [
        _row(s, "[21]", [], "Caching with Delayed Hits for Latency", "b3"),
        _row(s, "[23]", [], "Zorp: a fast system for logs", "b4"),
        _row(s, "[24]", [], "Another Title Entirely Here", "b5"),
    ]
    _write(tmp_path / "ex", "p1", rows)
    (spot,) = D.build_spots([tmp_path / "ex"], db, META, set())
    assert spot.sentence == "Sequence parallelism helps." and len(spot.gold) == 3


def test_twin_refs_are_dropped_from_warm_bib_and_count_as_gold(db, tmp_path):
    rows = [_row("We use Zorp [4].", "[4]", [], "Zorp: a fast system for logs", "b4")]
    _write(tmp_path / "ex", "p1", rows)
    refs = {
        "b4": {"title": "Zorp: a fast system for logs", "year": "2020", "authors": ["Lee"]},
        "b5": {"title": "Zorp: a fast system for logs", "year": "2021", "authors": ["Lee"]},
        "b7": {"title": "Another", "year": "2019", "authors": ["Roe"]},
    }  # fmt: skip
    (tmp_path / "ex" / "p1.refs.json").write_text(
        json.dumps({"paper": "x", "refs": refs})
    )
    (spot,) = D.build_spots([tmp_path / "ex"], db, META, set())
    assert spot.gold[0].twin_ref_ids == ["b5"] and spot.bib_drop == ["b4", "b5"]
    assert set(D.warm_bib(spot, refs)) == {"refb7"}


def test_twin_cited_at_another_spot_stays_in_bib(db, tmp_path):
    rows = [
        _row("We use Zorp [4].", "[4]", [], "Zorp: a fast system for logs", "b4"),
        _row("Zorp again [5].", "[5]", [], "Zorp: a fast system for logs", "b5"),
    ]
    _write(tmp_path / "ex", "p1", rows)
    refs = {
        "b4": {"title": "Zorp: a fast system for logs", "year": "2020", "authors": ["Lee"]},
        "b5": {"title": "Zorp: a fast system for logs", "year": "2021", "authors": ["Lee"]},
    }  # fmt: skip
    (tmp_path / "ex" / "p1.refs.json").write_text(json.dumps({"refs": refs}))
    spots = D.build_spots([tmp_path / "ex"], db, META, set())
    assert all(s.bib_drop == [] for s in spots)


def test_labels_and_sampling(tmp_path):
    p = tmp_path / "l.jsonl"
    p.write_text(
        json.dumps(
            {"id": "a", "designated": True, "attaches_to": "name", "form": "single"}
        )
        + "\n",
        encoding="utf-8",
    )
    lab = D.load_labels(p)
    assert lab["a"].designated and lab["a"].form == "single"
    spots = [
        D.Spot(
            id=f"{q}{i}",
            paper=q,
            paper_date=date(2023, 1, 1),
            split="test",
            sentence="s",
            gold=[],
        )
        for q in "xy"
        for i in range(5)
    ]
    a = D.sample_spots(spots, 2, 7)
    assert len(a) == 4 and [s.id for s in a] == [
        s.id for s in D.sample_spots(spots, 2, 7)
    ]
    assert sum(s.paper == "x" for s in a) == 2


def test_warm_bib_excludes_gold_unless_cited_elsewhere(db, tmp_path):
    s2 = "Again we rely on Zorp [4]."
    rows = ROWS + [_row(s2, "[4]", [], "Zorp: a fast system for logs", "b4")]
    _write(tmp_path / "ex", "p1", rows)
    spots = D.build_spots([tmp_path / "ex"], db, META, set())
    refs = {
        "b3": {"title": "Caching with Delayed Hits for Latency", "year": "2020", "authors": ["Lee"]},
        "b4": {"title": "Zorp: a fast system for logs", "year": "2020", "authors": ["Lee", "Kim"]},
        "b7": {"title": "Another", "year": "2019", "authors": ["Roe"]},
        "b8": {"title": "", "year": "", "authors": []},
    }  # fmt: skip
    group = next(s for s in spots if s.sentence.startswith("Caches cut latency and"))
    bib = D.warm_bib(group, refs)
    assert set(bib) == {
        "refb4",
        "refb7",
    }  # b3 is gold and cited only here; b4 elsewhere
    assert bib["refb4"]["author"] == "Lee and Kim"


# --- run_spot ------------------------------------------------------------------------


def _paper(title, pid=None, doi=None, year=2020):
    return Paper(
        title=title, year=year, doi=doi, index_id=pid, source="index" if pid else "web"
    )


def _rec(p):
    sc = ScoreBreakdown(recency=0, venue_kind=0, ccf_tier=0, citations=0, local_citations=0, total=1)  # fmt: skip
    return Recommendation(paper=p, cite_key="k", bibtex="@misc{x}", verdict="supports",
                          reason="r", evidence="e", depth="abstract", score=sc)  # fmt: skip


def _slot(sid, span, status="found", papers=(), confirmed=None):
    slot = CiteSlot(id=sid, anchor_text="a", span=span, attaches_to="name", role="use",
                    thing="a", form="single")  # fmt: skip
    return SlotResult(
        slot=slot,
        status=status,
        candidates=[
            SlotCandidate(rec=_rec(p), property_confirmed=confirmed) for p in papers
        ],
    )


def _spot(label=None):
    return D.Spot(
        id="p1#0.0", paper="p1", paper_date=date(2023, 5, 1), split="test",
        sentence="Caches cut latency and also help.", gold=[
            D.GoldRef(title="T", raw_reference="r", nodes=["p:2", "p:3"], ref_id="b4")],
        removed_at=18, exclude=["p:4"], exclude_keys=["10.9/self", title_key(CITING)],
        label=label,
    )  # fmt: skip


DES = D.SpotLabel(designated=True, attaches_to="name", form="single")


def test_run_spot_passes_cutoff_exclusions_and_picks_nearest_slot(monkeypatch):
    seen = {}

    async def fake(text, deps, settings, **kw):
        seen.update(kw)
        far = _slot("s1", (0, 6), papers=[_paper("Far", 9)])
        near = _slot("s2", (10, 18), papers=[_paper("Near", 2)])
        return [SentenceSlots(sentence=text, offset=0, slots=[far, near])]

    monkeypatch.setattr("citescout.pipeline.slot_run.find_slots", fake)
    out = asyncio.run(
        E.run_spot(_spot(DES), None, Settings(), setting="cold", mode="slots", bib=None)
    )
    assert seen["published_before"] == date(2023, 5, 1)
    assert seen["exclude"] == frozenset({"p:4"}) and "10.9/self" in seen["exclude_keys"]
    assert seen["project"] is None
    assert [c.rec.node for c in out.cands] == ["p:2"] and out.status == "found"


def test_run_spot_warm_builds_project_context(monkeypatch):
    seen = {}

    async def fake(text, deps, settings, **kw):
        seen.update(kw)
        return []

    monkeypatch.setattr("citescout.pipeline.slot_run.find_slots", fake)
    bib = {"refb7": {"title": "Another", "year": "2019", "author": "Roe"}}
    asyncio.run(
        E.run_spot(_spot(DES), None, Settings(), setting="warm", mode="slots", bib=bib)
    )
    assert seen["project"].entries == bib


def test_run_spot_leak_raises(monkeypatch):
    async def fake(text, deps, settings, **kw):
        leak = _slot("s1", (0, 5), papers=[_paper("Whatever", 4)])  # the citing node
        return [SentenceSlots(sentence=text, offset=0, slots=[leak])]

    monkeypatch.setattr("citescout.pipeline.slot_run.find_slots", fake)
    with pytest.raises(E.LeakError):
        asyncio.run(
            E.run_spot(
                _spot(DES), None, Settings(), setting="cold", mode="slots", bib=None
            )
        )


def test_run_spot_baseline_merges_claims_in_rank_order(monkeypatch):
    seen = {}

    async def fake(text, deps, settings, cutoff=None, **kw):
        seen.update(kw, cutoff=cutoff)
        mk = lambda ps: ClaimResult.model_construct(
            recommendations=[_rec(p) for p in ps]
        )
        return [
            mk([_paper("A1", 11), _paper("A2", 12)]),
            mk([_paper("B1", 21), _paper("A1", 11)]),
        ]

    monkeypatch.setattr("citescout.pipeline.run.find_citations", fake)
    out = asyncio.run(
        E.run_spot(
            _spot(DES), None, Settings(), setting="cold", mode="pipeline", bib=None
        )
    )
    assert [c.rec.title for c in out.cands] == ["A1", "B1", "A2"]
    assert seen["mode"] == "pipeline" and seen["cutoff"] == date(2023, 5, 1)
    assert seen["exclude"] == frozenset({"p:4"})


# --- score ------------------------------------------------------------------------------


def _o(i, designated, status, nodes, gold_nodes=(("p:2", "p:3"),), mode="slots",
       setting="cold", page=False, form="single", confirmed=None, split="test", **kw):  # fmt: skip
    return E.SpotOutcome(
        spot_id=i, mode=mode, setting=setting, designated=designated, status=status, split=split,
        cands=[E.CandRow(rec=E.RecRow(node=n, key=n or "", title=n or "", verdict="supports"),
                         confirmed=confirmed) for n in nodes],
        gold_nodes=[list(g) for g in gold_nodes], gold_page=page, form=form, **kw,
    )  # fmt: skip


def test_score_keeps_designated_and_open_apart():
    outs = [
        _o("d1", True, "found", ["p:2"], tokens=10, seconds=1.0),  # document hit
        _o("d2", True, "found", ["p:3"], tokens=30, seconds=3.0),  # thing, not document
        _o("d3", True, "found", ["p:9"]),  # wrong thing
        _o("d4", True, "needs_non_paper_source", [], gold_nodes=[[]], page=True),
        _o(
            "d5", True, "needs_non_paper_source", [], gold_nodes=[("p:2",)]
        ),  # false page
        _o("d6", True, "found", ["p:7"], gold_nodes=[[]]),  # gold outside index
        _o("o1", False, "found", ["p:8", "p:2"], form="examples", confirmed=True),
        _o("o2", False, "found", ["p:8"], form="examples", confirmed=False),
        _o("o3", False, "none_found", [], gold_nodes=[("p:2",)], form="single"),
        _o("u", None, "found", ["p:2"]),  # unlabelled: ignored
    ]
    rep = E.score(outs, ks=(1, 5))
    des = next(g for g in rep.groups if g.kind == "designated")
    opn = next(g for g in rep.groups if g.kind == "open")
    # scored designated: d1, d2, d3, d5 (d4, d6 have no gold node)
    assert des.spots == 6 and des.gold_outside_index == 2
    assert des.thing_at_1 == pytest.approx(2 / 4)
    assert des.document_at_1 == pytest.approx(
        1 / 4
    ) and des.wrong_thing_rate == pytest.approx(1 / 4)
    assert des.page_outcome_precision == pytest.approx(1 / 2)
    assert des.statuses["found"] == 4 and des.tokens_per_spot is not None
    assert (
        opn.spots == 3
        and opn.hit_at_k[1] == 0.0
        and opn.hit_at_k[5] == pytest.approx(1 / 3)
    )
    assert opn.confirmed_share == pytest.approx(2 / 3)
    # o1: 2 in (2,5) -> 0; o2: 1 -> 1; o3: none_found, form single (1,1), 0 -> 1
    assert opn.list_size_error == pytest.approx(2 / 3)
    assert opn.thing_at_1 is None and des.hit_at_k == {}
    text = E.render_report(rep)
    assert "## Designated spots" in text and "## Open spots" in text


def test_reuse_is_scored_as_the_answer():
    outs = [
        _o("a", True, "reuse_existing", [], setting="warm", gold_nodes=[[]], reuse_correct=True, gold_in_bib=True),
        _o("b", True, "reuse_existing", [], setting="warm", reuse_correct=False, gold_in_bib=True),
        _o("c", True, "found", ["p:2"], setting="warm", gold_in_bib=True),
        _o("d", True, "found", ["p:9"], setting="warm"),
    ]  # fmt: skip
    g = E.score(outs).groups[0]
    assert g.setting == "warm" and g.reuse_precision == 0.5
    assert g.reuse_recall == pytest.approx(1 / 3)  # a is the only correct reuse of 3
    # a correct reuse is thing@1 and document@1 without any index node; b and d are wrong
    assert g.thing_at_1 == pytest.approx(2 / 4) and g.document_at_1 == pytest.approx(
        2 / 4
    )
    assert g.wrong_thing_rate == pytest.approx(2 / 4)


def test_reuse_matches_by_key_doi_title_then_node():
    spot = _spot(DES)
    spot.gold[0].doi = "10.1/x"
    base = E.base_outcome(spot, "slots", "warm")
    assert E.reuse_matches(
        base.model_copy(update={"existing_key": "refb4"}), spot, None, None
    )
    other = base.model_copy(update={"existing_key": "refzz"})
    assert E.reuse_matches(other, spot, {"doi": "10.1/X"}, None)
    assert E.reuse_matches(other, spot, {"title": "T"}, None)
    assert not E.reuse_matches(other, spot, {"title": "Nope"}, None)
    row = E.RecRow(node="p:3", key="k", title="t", verdict="supports")
    assert E.reuse_matches(other, spot, {"title": "Nope"}, row)


def test_errors_stay_in_denominators_and_splits_and_common_set_are_separate():
    def row(i, mode, sp, status="found", nodes=("p:2",), error=None):
        return _o(i, True, status, list(nodes), mode=mode, split=sp, error=error)

    outs = [
        row("a", "slots", "dev"), row("b", "slots", "dev", "error", (), "boom"),
        row("a", "pipeline", "dev"), row("b", "pipeline", "dev"),
        row("c", "pipeline", "dev"),  # not run by slots: outside the common set
        row("t1", "slots", "test", nodes=("p:9",)), row("t1", "pipeline", "test"),
    ]  # fmt: skip
    rep = E.score(outs)
    assert rep.common_spots == {"dev": 2, "test": 1} and rep.runs == {
        "dev": 2,
        "test": 2,
    }
    d = {(g.split, g.mode): g for g in rep.groups}
    assert d[("dev", "slots")].spots == 2 and d[("dev", "slots")].errors == 1
    assert d[("dev", "slots")].thing_at_1 == pytest.approx(1 / 2)  # error = miss
    assert d[("dev", "pipeline")].spots == 3  # each run on all its own spots
    # the comparison uses the spots common to the pair: c is not common
    (dev_pair,) = [p for p in rep.pairs if p.split == "dev"]
    assert dev_pair.common == 2
    assert {g.mode: g.spots for g in dev_pair.groups} == {"slots": 2, "pipeline": 2}
    assert (
        d[("test", "slots")].thing_at_1 == 0.0
        and d[("test", "pipeline")].thing_at_1 == 1.0
    )
    assert E.score(outs, split="test").common_spots == {"test": 1}
    text = E.render_report(rep)
    assert "# Split: dev" in text and "# Split: test" in text
    assert "errors" in text and "pipeline/cold vs slots/cold: 2 common spots" in text


def test_run_spot_refuses_empty_exclusion():
    spot = _spot(DES).model_copy(update={"exclude": [], "exclude_keys": []})
    with pytest.raises(ValueError, match="empty exclusion"):
        asyncio.run(
            E.run_spot(spot, None, Settings(), setting="cold", mode="slots", bib=None)
        )


def test_leak_message_names_candidate_and_spot(monkeypatch):
    async def fake(text, deps, settings, **kw):
        leak = _slot("s1", (0, 5), papers=[_paper("The Citing Thing", 4)])
        return [SentenceSlots(sentence=text, offset=0, slots=[leak])]

    monkeypatch.setattr("citescout.pipeline.slot_run.find_slots", fake)
    with pytest.raises(E.LeakError, match=r"p1#0\.0.*The Citing Thing.*p:4"):
        asyncio.run(
            E.run_spot(
                _spot(DES), None, Settings(), setting="cold", mode="slots", bib=None
            )
        )


def test_run_spot_passes_neighbour_context(monkeypatch):
    seen = {}

    async def fake(text, deps, settings, **kw):
        seen.update(kw)
        return []

    monkeypatch.setattr("citescout.pipeline.slot_run.find_slots", fake)
    spot = _spot(DES).model_copy(update={"previous": "Before.", "following": "After."})
    asyncio.run(
        E.run_spot(spot, None, Settings(), setting="cold", mode="slots", bib=None)
    )
    assert seen["context_before"] == "Before." and seen["context_after"] == "After."


def test_metadata_records_commit_and_options():
    m = E.slots_run_metadata(
        Settings(),
        configs=[("slots", "warm")],
        spots=3,
        split="dev",
        max_usd=1.5,
        concurrency=2,
    )
    assert m["split"] == "dev" and m["max_usd"] == 1.5 and m["concurrency"] == 2
    assert m["modes"] == ["slots"] and "git_commit" in m


# --- resumable run ----------------------------------------------------------------------


def test_run_spots_resumable_cost_guard_and_unlabelled(tmp_path):
    spots = [_spot(DES).model_copy(update={"id": f"s{i}"}) for i in range(4)] + [
        _spot(None).model_copy(update={"id": "nolabel"})
    ]
    calls = []

    async def run_one(spot, mode, setting):
        calls.append(spot.id)
        return E.SpotOutcome(spot_id=spot.id, mode=mode, setting=setting, designated=True,
                             tokens=1_000_000)  # fmt: skip

    cfg = [("slots", "cold")]
    out = tmp_path / "run"
    s = Settings()
    first = asyncio.run(
        E.run_spots(spots, cfg, run_one, out, settings=s, concurrency=1, max_spots=2)
    )
    assert (
        first.ran == 2
        and first.stopped == "max_spots"
        and first.skipped_unlabelled == 1
    )
    second = asyncio.run(
        E.run_spots(spots, cfg, run_one, out, settings=s, concurrency=1)
    )
    assert second.skipped_done == 2 and second.ran == 2
    assert sorted(calls) == ["s0", "s1", "s2", "s3"]  # none run twice
    # cost guard: 1M tokens cost > $0.01, so only the first spot runs
    out2 = tmp_path / "run2"
    calls.clear()
    third = asyncio.run(
        E.run_spots(spots, cfg, run_one, out2, settings=s, concurrency=1, max_usd=0.01)
    )
    assert third.ran == 1 and third.stopped == "max_usd"
    # a partial trailing line is ignored and repaired
    path = out / "spots.jsonl"
    path.write_text(path.read_text() + '{"spot_id": "x', encoding="utf-8")
    again = asyncio.run(E.run_spots(spots, cfg, run_one, out, settings=s))
    assert again.ran == 0 and len(E.load_outcomes(path)) == 4


def test_run_spots_leak_stops_the_run(tmp_path):
    async def run_one(spot, mode, setting):
        raise E.LeakError("leak")

    with pytest.raises(E.LeakError):
        asyncio.run(
            E.run_spots(
                [_spot(DES)],
                [("slots", "cold")],
                run_one,
                tmp_path / "r",
                settings=Settings(),
            )
        )
    assert E.load_outcomes(tmp_path / "r" / "spots.jsonl") == []


def test_slots_report_cli(tmp_path):
    from typer.testing import CliRunner

    from citescout.evaluation.cli import eval_app

    run = tmp_path / "run"
    run.mkdir()
    (run / "spots.jsonl").write_text(
        _o("d1", True, "found", ["p:2"]).model_dump_json() + "\n", encoding="utf-8"
    )
    res = CliRunner().invoke(eval_app, ["slots-report", "--run", str(run)])
    assert res.exit_code == 0 and "## Designated spots" in res.output
    assert (run / "report.md").is_file()


def test_run_spot_passes_focus_and_scores_the_focused_slot(monkeypatch):
    seen = {}

    async def fake(text, deps, settings, **kw):
        seen.update(kw)
        far = _slot("s1", (0, 6), status="none_found")
        far.notes = ["not searched: outside the requested spot"]
        near = _slot("s2", (30, 33), papers=[_paper("Near", 2)])  # not the nearest
        return [SentenceSlots(sentence=text, offset=0, slots=[far, near])]

    monkeypatch.setattr("citescout.pipeline.slot_run.find_slots", fake)
    out = asyncio.run(
        E.run_spot(_spot(DES), None, Settings(), setting="cold", mode="slots", bib=None)
    )
    assert seen["focus_at"] == 18
    assert [c.rec.node for c in out.cands] == ["p:2"] and out.status == "found"


# --- route and agent use ------------------------------------------------------------------


def test_run_spot_records_route_and_agent_use(monkeypatch):
    from citescout.slot_models import AgentUse

    async def fake(text, deps, settings, **kw):
        s = _slot("s1", (0, 5), papers=[_paper("Zorp", 2)])
        s.route = ["lookup", "agent"]
        s.agent = AgentUse(
            steps=3,
            tools=["search", "read", "answer"],
            tokens=9,
            rejections=1,
            effort="high",
        )
        return [SentenceSlots(sentence=text, offset=0, slots=[s])]

    monkeypatch.setattr("citescout.pipeline.slot_run.find_slots", fake)
    out = asyncio.run(
        E.run_spot(_spot(DES), None, Settings(), setting="cold", mode="slots", bib=None)
    )
    assert out.route == ["lookup", "agent"] and out.agent_steps == 3
    assert out.agent_tools == ["search", "read", "answer"]
    assert out.agent_rejections == 1
    assert out.agent_effort == "high"


def test_old_result_rows_without_route_still_load(tmp_path):
    row = E.base_outcome(_spot(DES), "slots", "cold").model_dump()
    for k in (
        "route",
        "agent_steps",
        "agent_tools",
        "agent_rejections",
        "agent_effort",
    ):
        del row[k]
    p = tmp_path / "spots.jsonl"
    p.write_text(json.dumps(row) + "\n", encoding="utf-8")
    (o,) = E.load_outcomes(p)
    assert o.route == [] and o.agent_steps == 0 and o.agent_tools == []
    assert o.agent_effort == ""


def _routed(sid, route, status, nodes, designated=True, tokens=100):
    o = E.base_outcome(_spot(D.SpotLabel(designated=designated, attaches_to="name", form="single")), "slots", "cold")  # fmt: skip
    o.spot_id, o.route, o.status, o.tokens = sid, route, status, tokens
    o.cands = [E.CandRow(rec=E.rec_row(_rec(_paper(f"T{n}", n)))) for n in nodes]
    return o


def test_report_has_a_by_route_table():
    outs = [
        _routed("a", ["lookup"], "found", [2]),  # hit: p:2 is gold
        _routed("b", ["lookup"], "found", [9]),  # miss
        _routed("c", ["lookup", "agent"], "found", [3], tokens=300),  # hit (twin)
        _routed("d", ["search"], "none_found", [], designated=False),
    ]
    rep = E.score(outs, split="all")
    des = next(g for g in rep.groups if g.kind == "designated")
    by = {r.route: r for r in des.by_route}
    assert (by["lookup"].spots, by["lookup"].gold_in_index, by["lookup"].hits) == (2, 2, 1)  # fmt: skip
    assert (
        by["lookup → agent"].hits == 1 and by["lookup → agent"].tokens_per_spot == 300
    )
    text = E.render_report(rep)
    assert "By route: slots/cold, designated spots" in text
    assert "| lookup → agent | 1 | 1 | 1 | 300.00 |" in text
    assert "hit@5" in text  # the open spots' table


def test_resume_with_other_escalate_or_agent_mode_is_refused():
    on, off = Settings(), Settings()
    off.slots.escalate = False
    meta = {"invocations": [E.slots_run_metadata(on, configs=[("slots", "cold")], spots=1)]}  # fmt: skip
    assert meta["invocations"][0]["escalate"] is True
    assert meta["invocations"][0]["agent_mode"] == "single"
    E.check_resume(meta, on)
    E.check_resume(None, off)
    with pytest.raises(ValueError, match="escalate"):
        E.check_resume(meta, off)
    pair = Settings()
    pair.slots.agent_mode = "pair"
    with pytest.raises(ValueError, match="agent_mode"):
        E.check_resume(meta, pair)
    old = {"invocations": [{"kind": "slots"}]}  # made before these keys existed
    E.check_resume(old, off)
    with pytest.raises(ValueError):
        E.check_resume(old, on)


def test_spot_deps_never_carries_the_tool_lookup():
    import dataclasses

    @dataclasses.dataclass
    class D_:
        tools: object = object()
        paid_claims: int = 3

    out = E.spot_deps(D_())
    assert out.tools is None and out.paid_claims == 0


def test_eval_cli_turns_the_tool_lookup_off():
    import inspect

    from citescout.evaluation import cli

    src = inspect.getsource(cli.slots_run)
    assert "tools" in src and "enabled" in src
