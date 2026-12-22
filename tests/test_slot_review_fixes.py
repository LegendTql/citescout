# ruff: noqa: F811, F401
"""Fixes from the final whole-branch review of the slots engine (C1, I1-I6, M1-M3).

Each test goes through the real path the review probed: `analyze_slots` with a
FakeLLM that returns the realistic shape (`thing` left empty, LaTeX spacing in the
text), then `find_slots` / `fill_slot` / `find_open` / `run_slots`.
"""

import asyncio
import json
import re
from datetime import date

import pytest
from fakes import FakeEmbedder, FakeLLM, FakeRecords
from test_slot_run import (
    ZORP,
    FakeCtx,
    fake_open,
    free_settings,
    idx,
    llm_for,
    make_deps,
    slot_json,
)

from citescout.agent.tools import Toolbox
from citescout.config import Settings
from citescout.index.db import connect, title_key
from citescout.index.fts import build_fts
from citescout.index.graph import compute_scores
from citescout.index.search import LocalIndex
from citescout.models import Paper, Recommendation, ScoreBreakdown
from citescout.pipeline import open_slots, slot_run
from citescout.pipeline.run import Deps, PaidClaimsCapError
from citescout.pipeline.slot_run import fill_slot, find_slots
from citescout.pipeline.slots import SLOTS_SYSTEM, _SlotsResponse, analyze_slots
from citescout.pipeline.things import (
    CitedFor,
    EmptyContextIndex,
    _Titles,
    resolve_thing,
    title_acronym_matches,
)
from citescout.slot_models import REASON_SHAPE, CiteSlot, SlotCandidate, SlotResult

pytestmark = pytest.mark.usefixtures("json_agent")


def one_slot_llm(sentence_items):
    """Slot analysis returns `sentence_items[sentence]`; proposals are recorded."""

    def handler(system, user, schema):
        if schema is _Titles:
            return _Titles(titles=[])
        sent = user.rsplit("Sentence: ", 1)[1]
        return _SlotsResponse(slots=sentence_items.get(sent, []))

    return FakeLLM(handler)


def proposals(llm):
    return [c for c in llm.calls if c[2] is _Titles]


# --- C1: unnamed use / baseline / compare is author_must_supply -----------------------


UNNAMED = {
    "We use an in-house simulator to replay the traces.": (
        "an in-house simulator",
        "use",
    ),
    "We compare to a simple baseline.": ("a simple baseline", "baseline"),
    "We compare against our previous system.": ("our previous system", "compare"),
}


@pytest.mark.parametrize("sentence", list(UNNAMED))
async def test_c1_unnamed_role_slot_is_author_must_supply_end_to_end(
    idx, fake_open, sentence
):
    anchor, role = UNNAMED[sentence]
    llm = one_slot_llm(
        {
            sentence: [
                slot_json(
                    anchor, "class", role, thing="", form="single", own_artifact=True
                )
            ]
        }
    )
    (slots,) = [await analyze_slots(sentence, llm)]
    assert slots[0].thing == ""  # designated only by its role: no thing filled in
    deps = make_deps(idx, llm)
    out = await find_slots(sentence, deps, Settings(max_paid_claims=5))
    r = out[0].slots[0]
    assert r.status == "author_must_supply", r
    assert r.candidates == []
    assert proposals(llm) == []  # never reaches the LLM-proposal resolver
    assert fake_open.calls == [] and deps.paid_claims == 0


async def test_c1_named_role_slot_continues(idx, fake_open):
    s = "We use DPDK for packet processing."
    llm = one_slot_llm({s: [slot_json("DPDK", "class", "use", thing="")]})
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    assert out[0].slots[0].status != "author_must_supply"


async def test_c1_thing_defaults_to_anchor_only_for_name_term_authors(idx):
    s = "We use Zorp and an in-house simulator, following Chen et al. on caching."
    items = [
        slot_json("Zorp", "name", "use", thing=""),
        slot_json("an in-house simulator", "class", "use", thing=""),
        slot_json("Chen et al.", "authors", "use", thing=""),
        slot_json("caching", "term", "background", thing=""),
    ]
    slots = await analyze_slots(s, one_slot_llm({s: items}))
    assert [x.thing for x in slots] == ["Zorp", "", "Chen et al.", "caching"]


async def test_c1_resolver_never_proposes_for_unnamed_role_slot(idx):
    sl = CiteSlot(
        id="s1",
        anchor_text="a simple baseline",
        span=(14, 31),
        attaches_to="class",
        role="baseline",
        form="single",
    )
    llm = one_slot_llm({})
    tools = Toolbox(idx, FakeEmbedder(), [], None)
    r = await resolve_thing(
        sl, "We compare to a simple baseline.", tools, llm, EmptyContextIndex()
    )
    assert r.groups == [] and llm.calls == []


# --- I1: LaTeX spacing in anchors -----------------------------------------------------


@pytest.mark.parametrize(
    "sentence,anchor,want",
    [
        ("We build on Open~vSwitch for switching.", "Open vSwitch", "Open~vSwitch"),
        ("We build on Open\\,vSwitch here.", "Open vSwitch", "Open\\,vSwitch"),
        ("We build on Open\\ vSwitch here.", "Open vSwitch", "Open\\ vSwitch"),
        ("We build on Open  vSwitch here.", "Open vSwitch", "Open  vSwitch"),
        (
            "Following Chen et~al.~\\cite{c}, we replay traces.",
            "Chen et al.",
            "Chen et~al.",
        ),
    ],
)
async def test_i1_tolerant_anchor_keeps_designation(sentence, anchor, want):
    attaches = "authors" if "et" in anchor else "name"
    llm = one_slot_llm({sentence: [slot_json(anchor, attaches, "use", thing="")]})
    (s,) = await analyze_slots(sentence, llm)
    assert s.anchor_text == want
    assert sentence[s.span[0] : s.span[1]] == want
    assert s.designated and s.attaches_to == attaches and s.role == "use"


async def test_i1_latex_anchor_resolves_through_find_slots(idx, fake_open):
    s = "We store logs in Zorp~\\cite{z}."
    llm = one_slot_llm({s: [slot_json("Zorp", "name", "use", thing="")]})
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    r = out[0].slots[0]
    assert r.slot.designated and r.status == "found"
    assert r.candidates[0].rec.paper.title == ZORP


async def test_i1_anchor_miss_keeps_the_analysis():
    s = "We build on the Frobnicator runtime for isolation."
    item = slot_json(
        "Frobnicator 2", "name", "baseline", thing="", prop="an isolation runtime"
    )
    item["form"] = "single"
    (sl,) = await analyze_slots(s, one_slot_llm({s: [item]}))
    assert sl.span == (0, len(s)) and sl.anchor_text == s
    assert (sl.attaches_to, sl.role, sl.form) == ("name", "baseline", "single")
    assert sl.property == "an isolation runtime"
    assert sl.thing == "Frobnicator 2" and sl.designated


# --- I2: one name key; no last-token fallback for multi-token names --------------------


def test_i2_name_key():
    from citescout.names import name_key, norm

    assert name_key("Pelikán") == "pelikan"
    assert name_key("X-Engine") == "x-engine"
    assert name_key("(RocksDB),") == "rocksdb"
    assert name_key("Open~vSwitch") == "open vswitch"
    assert norm is name_key or norm("Pelikán") == "pelikan"


def test_i2_draft_side_uses_the_same_key():
    from citescout.pipeline.context import (
        ProjectContext,
        _cited_after,
        resolve_in_context,
    )

    got = _cited_after("We cache with Pelikán~\\cite{pk} and X-Engine~\\cite{xe}.")
    assert got.get("pelikan") == ["pk"] and got.get("x-engine") == ["xe"]
    ctx = ProjectContext(cited_after=got, entries={"pk": {"title": "Pelikan"}})
    sl = CiteSlot(
        id="s1",
        anchor_text="Pelikán",
        span=(0, 7),
        attaches_to="name",
        role="use",
        thing="Pelikán",
        form="single",
    )
    hit = resolve_in_context(sl, "We use Pelikán.", ctx)
    assert hit is not None and hit.key == "pk"


def _ctx_db(tmp_path):
    from citescout.index.contexts import RawContext, _store
    from citescout.names import name_before

    path = tmp_path / "c.sqlite"
    db = connect(path)

    def add(pid, title, year):
        db.execute(
            "INSERT INTO papers(id, dblp_key, title, norm_title, year, pub_date,"
            " main_track, non_paper) VALUES (?,?,?,?,?,?,1,0)",
            (pid, f"k{pid}", title, title_key(title), year, f"{year}-06-01"),
        )

    add(1, "X-Engine: an optimized storage engine", 2019)
    add(2, "Pelikan: a modular cache", 2020)
    add(3, "Fast Paxos: a faster consensus", 2006)
    add(4, "Open vSwitch: the design", 2015)
    add(5, "A storage engine study", 2010)
    add(6, "Ceph: a file system", 2006)
    for citing in (10, 11, 12):
        add(citing, f"Citing paper number {citing}", 2021)
    db.commit()

    def ctx(anchor, ref_title):
        name = name_before(anchor)
        return RawContext(
            "", anchor, bool(name), ref_title, ref_title, None, None, name=name
        )

    rows = [
        ctx("built on X-Engine", "X-Engine: an optimized storage engine"),
        ctx("caches such as Pelikán", "Pelikan: a modular cache"),
        ctx("variants such as Fast Paxos", "Fast Paxos: a faster consensus"),
        ctx("in Open vSwitch", "Open vSwitch: the design"),
        ctx("in Open vSwitch", "Open vSwitch: the design"),
        ctx("the vSwitch", "Ceph: a file system"),
        ctx("the storage Engine", "A storage engine study"),
    ]
    with db:
        for c in rows:
            _store(db, 10, 2021, [c])
    db.close()
    return path


def test_i2_context_index_store_and_query_share_the_key(tmp_path):
    from citescout.index.contexts import SqliteContextIndex

    idx = SqliteContextIndex(_ctx_db(tmp_path))
    try:
        assert [c.node for c in idx.works_cited_for("X-Engine")] == ["p:1"]
        assert [c.node for c in idx.works_cited_for("Pelikán")] == ["p:2"]
        assert [c.node for c in idx.works_cited_for("Pelikan")] == ["p:2"]
        # multi-token / hyphenated names: no last-token fallback
        assert idx.works_cited_for("Multi-Paxos") == []
        assert idx.works_cited_for("Fancy vSwitch") == []
        assert all(not c.fallback for c in idx.works_cited_for("X-Engine"))
        # a single-token name reaches longer stored names, flagged as fallback
        got = {(c.node, c.fallback) for c in idx.works_cited_for("vSwitch")}
        assert got == {("p:4", True), ("p:6", False)}
        got = {(c.node, c.fallback) for c in idx.works_cited_for("Paxos")}
        assert got == {("p:3", True)}
    finally:
        idx.close()


async def test_i2_fallback_rows_are_never_strong_or_verified(idx, fake_open):
    # p:2 (CFS) cited for "Chordstore" only through a fallback key: no group
    s = "We build on Chordstore."
    weak = FakeCtx([CitedFor("p:2", "CFS", None, False, 6, fallback=True)])
    llm = one_slot_llm({s: [slot_json("Chordstore", "name", "use", thing="")]})
    out = await find_slots(s, make_deps(idx, llm, weak), free_settings())
    r = out[0].slots[0]
    assert r.status == "none_found" and r.candidates == []
    # and fallback rows do not suppress the proposal call
    assert len(proposals(llm)) == 1

    # found through a proposal + a fallback row: identity stays unverified
    def handler(system, user, schema):
        if schema is _Titles:
            return _Titles.model_validate(
                {"titles": [{"title": "CFS: Cooperative File System", "year": 2001}]}
            )
        return _SlotsResponse(slots=[slot_json("Chordstore", thing="")])

    out = await find_slots(s, make_deps(idx, FakeLLM(handler), weak), free_settings())
    r = out[0].slots[0]
    assert [c.identity for c in r.candidates] == ["unverified"]
    assert r.status == "check_needed"
    # the same row as exact evidence verifies the identity
    exact = FakeCtx([CitedFor("p:2", "CFS", None, False, 6)])
    out = await find_slots(s, make_deps(idx, FakeLLM(handler), exact), free_settings())
    r = out[0].slots[0]
    assert [c.identity for c in r.candidates] == ["verified"] and r.status == "found"


# --- I3: cutoff-aware citation counts on the designated path ---------------------------


def _paper_row(db, pid, title, year, abstract="", authors=(), kind="conference"):
    db.execute(
        "INSERT INTO papers(id, dblp_key, title, norm_title, abstract, venue_abbr,"
        " ccf_tier, kind, year, pub_date, authors, main_track, non_paper, tier,"
        " cited_by) VALUES (?,?,?,?,?,?,'A',?,?,?,?,1,0,'ccf',?)",
        (pid, f"k{pid}", title, title_key(title), abstract, "OSDI", kind, year,
         f"{year}-06-01", json.dumps(list(authors)), 0),
    )  # fmt: skip


@pytest.fixture
def cutoff_idx(tmp_path):
    db = connect(tmp_path / "cut.sqlite")
    _paper_row(db, 1, "Blorp: a log service", 2010, "A log service.")
    _paper_row(db, 2, "Blorp: a packet filter", 2011, "A packet filter.")
    _paper_row(db, 3, "Locking granularity in databases", 1990, "Locks.",
               authors=["Jim Gray"])  # fmt: skip
    _paper_row(db, 4, "Locking protocols in databases", 1995, "Locks.",
               authors=["Jim Gray"])  # fmt: skip
    # later papers (after the 2015 cutoff) cite the second Blorp and the 1995 paper
    for i in range(10, 16):
        _paper_row(db, i, f"Later work number {i}", 2020, "Unrelated.")
        for cited in (2, 4):
            db.execute(
                "INSERT INTO refs (citing, cited_paper, src) VALUES (?,?,'openalex')",
                (i, cited),
            )
    db.execute("UPDATE papers SET cited_by = 100 WHERE id IN (2, 4)")
    db.commit()
    compute_scores(db)
    build_fts(db)
    db.close()
    i = LocalIndex(tmp_path / "cut.sqlite", None)
    yield i
    i.close()


CUT = date(2015, 1, 1)


async def test_i3_later_citations_do_not_change_the_winner(cutoff_idx):
    sl = CiteSlot(id="s1", anchor_text="Blorp", span=(0, 5), attaches_to="name",
                  role="use", thing="Blorp", form="single")  # fmt: skip
    sent = "We use Blorp."
    tools = Toolbox(cutoff_idx, FakeEmbedder(), [], None)
    now = await resolve_thing(sl, sent, tools, None, EmptyContextIndex())
    assert now.groups[0].papers[0].title == "Blorp: a packet filter"  # whole graph
    tools = Toolbox(cutoff_idx, FakeEmbedder(), [], None)
    then = await resolve_thing(sl, sent, tools, None, EmptyContextIndex(), before=CUT)
    assert then.groups[0].papers[0].title == "Blorp: a log service"


def test_i3_name_lookup_ranks_by_counts_as_of_the_cutoff(cutoff_idx):
    assert [h.node for h in cutoff_idx.name_lookup("Blorp", k=1)] == ["p:2"]
    got = cutoff_idx.name_lookup("Blorp", k=1, cites_before=CUT)
    assert [h.node for h in got] == ["p:1"]


async def test_i3_authors_path_ignores_later_citations(cutoff_idx):
    sl = CiteSlot(id="s1", anchor_text="Gray et al.", span=(0, 11),
                  attaches_to="authors", role="use", thing="Gray et al.",
                  property="locking in databases", form="single")  # fmt: skip
    sent = "Following Gray et al., we lock rows."
    tools = Toolbox(cutoff_idx, FakeEmbedder(), [], None)
    now = await resolve_thing(sl, sent, tools, None, EmptyContextIndex())
    assert now.groups[0].papers[0].index_id == 4
    tools = Toolbox(cutoff_idx, FakeEmbedder(), [], None)
    then = await resolve_thing(sl, sent, tools, None, EmptyContextIndex(), before=CUT)
    assert then.groups[0].papers[0].index_id == 3


# --- I4: check_needed ------------------------------------------------------------------


async def test_i4_unverified_identity_is_check_needed(idx, fake_open):
    s = "We build on Chordstore."

    def handler(system, user, schema):
        if schema is _Titles:
            return _Titles.model_validate(
                {"titles": [{"title": "CFS: Cooperative File System", "year": 2001}]}
            )
        return _SlotsResponse(slots=[slot_json("Chordstore", thing="")])

    out = await find_slots(s, make_deps(idx, FakeLLM(handler)), free_settings())
    r = out[0].slots[0]
    assert r.status == "check_needed"
    assert [c.rec.paper.title for c in r.candidates] == ["CFS: Cooperative File System"]
    assert any("not found in the title or abstract" in n for n in r.notes)


async def test_i4_ambiguous_is_check_needed(idx, fake_open):
    s = "We compare against CFS."
    llm = one_slot_llm({s: [slot_json("CFS", "name", "compare", thing="")]})
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    r = out[0].slots[0]
    assert r.status == "check_needed" and len(r.candidates) == 2
    assert any(n.startswith("ambiguous") for n in r.notes)


async def test_i4_check_note_is_check_needed_and_verified_is_found(idx, monkeypatch):
    from citescout.pipeline.things import ThingGroup, ThingResolution

    t = "We store logs in Zorp."
    out = await find_slots(
        t, make_deps(idx, one_slot_llm({t: [slot_json("Zorp", thing="")]})),
        free_settings(),
    )  # fmt: skip
    assert out[0].slots[0].status == "found"
    p1 = idx.get("p:1")

    async def resolved(*a, **kw):
        return ThingResolution(
            groups=[ThingGroup(papers=[p1], nodes=["p:1"], agreement=1, sources=["name"])],
            notes=["check: the sentence may mean a different 'Zorp'"],
        )  # fmt: skip

    monkeypatch.setattr(slot_run, "resolve_thing", resolved)
    out = await find_slots(
        t, make_deps(idx, one_slot_llm({t: [slot_json("Zorp", thing="")]})),
        free_settings(),
    )  # fmt: skip
    assert out[0].slots[0].status == "check_needed"


def _cn_result(status="check_needed"):
    p = Paper(title="CFS: Cooperative File System", year=2001, doi="10.1/cfs")
    sc = ScoreBreakdown(recency=0, venue_kind=0, ccf_tier=0, citations=0,
                        local_citations=0, total=0)  # fmt: skip
    rec = Recommendation(paper=p, cite_key="cfs01", bibtex="@misc{cfs01}",
                         verdict="partial", reason="r", evidence="", depth="abstract",
                         score=sc)  # fmt: skip
    sl = CiteSlot(id="s1", anchor_text="Chordstore", span=(12, 22),
                  attaches_to="name", role="use", thing="Chordstore", form="single")  # fmt: skip
    return SlotResult(
        slot=sl,
        status=status,
        candidates=[SlotCandidate(rec=rec, identity="unverified")],
        notes=["the name was not found in the title or abstract of some candidates"],
    )


def test_i4_surfaces_cite_command_markdown_bib_guard_mcp():
    from citescout.api.adapters import find_result_from_slots
    from citescout.api.schema import Slot
    from citescout.mcp_server import find_citations_tool
    from citescout.pipeline.slot_run import SentenceSlots, _Guard
    from citescout.render import slot_to_markdown, slots_to_bib

    sent = "We build on Chordstore."
    ss = SentenceSlots(sentence=sent, offset=0, slots=[_cn_result()])
    fr = find_result_from_slots(sent, [ss], tokens=0, seconds=0.0)
    assert fr.slots[0].status == "check_needed" and fr.cite_command == ""
    assert "check_needed" in str(Slot.model_json_schema())
    md = slot_to_markdown(_cn_result())
    assert (
        "Found candidates but could not confirm them — check: the name was not found"
        in md
    )
    assert "\\cite{cfs01}" not in md
    assert slots_to_bib([ss]) == ""
    found = SentenceSlots(sentence=sent, offset=0, slots=[_cn_result("found")])
    assert (
        "cfs01"
        in find_result_from_slots(sent, [found], tokens=0, seconds=0).cite_command
    )
    g = _Guard(frozenset(), frozenset({"10.1/cfs"}), None)
    assert g.apply(_cn_result()).status == "none_found"
    assert "check_needed" in (find_citations_tool.__doc__ or "")


def test_i4_schema_json_has_check_needed():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    assert "check_needed" in (root / "extensions/shared/schema.json").read_text()
    assert '"check_needed"' in (root / "extensions/shared/src/api.d.ts").read_text()


# --- I5: a fact needs its number in the evidence ---------------------------------------


FACT = "Tail latency grows by 3x once utilization passes 80%."


def _fact_rec(evidence, doi):
    p = Paper(title=f"Paper {doi}", year=2019, doi=doi, abstract=evidence)
    sc = ScoreBreakdown(recency=0, venue_kind=0, ccf_tier=0, citations=0,
                        local_citations=0, total=0)  # fmt: skip
    return Recommendation(paper=p, cite_key=f"k{doi[-1]}", bibtex="@misc{x}",
                          verdict="supports", reason="r", evidence=evidence,
                          depth="abstract", score=sc)  # fmt: skip


@pytest.mark.parametrize(
    "evidence,confirmed",
    [
        ("Latency triples once load passes 80% in our clusters.", True),
        ("Tail latency grows 3x at high utilization.", True),
        ("Tail latency grows 3× at high utilization.", True),
        ("Tail latency grows sharply at high utilization.", False),
        ("We ran 3 nodes for 80 hours.", False),
    ],
)
async def test_i5_fact_needs_a_shared_number(monkeypatch, idx, evidence, confirmed):
    from citescout.models import ClaimResult, ClaimTrace

    async def fake_local(claim, deps, settings, published_before=None, **kw):
        return ClaimResult.model_construct(
            claim=claim, recommendations=[_fact_rec(evidence, "10.1/f1")],
            cite_command="", trace=ClaimTrace(),
        )  # fmt: skip

    monkeypatch.setattr(open_slots, "find_for_claim_local", fake_local)
    item = slot_json(FACT, "fact", "support", thing="", prop="tail latency grows",
                     form="support")  # fmt: skip
    (sl,) = await analyze_slots(FACT, one_slot_llm({FACT: [item]}))
    res = await fill_slot(
        sl, FACT, make_deps(idx, one_slot_llm({})), free_settings(), None
    )
    assert res.candidates[0].property_confirmed is confirmed
    assert res.status == ("found" if confirmed else "needs_full_text")


async def test_i5_scan_audit_judges_a_fact_slot_as_fact(idx):
    from test_scan_slots import project, scan

    # (no "%": it starts a LaTeX comment)
    sent = "Tail latency grows by 3x once utilization passes 80 percent \\cite{frob}."
    item = slot_json("Tail latency grows by 3x", "fact",
                     "support", thing="", prop="tail latency grows 3x above 80%",
                     form="support", fixed_key="frob")  # fmt: skip
    seen = []

    def judge(system, user, schema):
        seen.append(system)
        return json.dumps({"judgments": [
            {"id": "P1", "verdict": "no", "reason": "r", "evidence": ""}]})  # fmt: skip

    await scan(idx, [sent], {sent: [item]}, judge=FakeLLM(judge), max_claims=0)
    assert seen and "Claim kind: fact" in seen[0]


# --- I6: evaluation runner ---------------------------------------------------------------


def _spot(i):
    from citescout.evaluation import slots_dataset as D

    return D.Spot(
        id=f"p1#{i}", paper="p1", paper_date=date(2023, 5, 1), split="test",
        sentence=f"We store logs in Zorp number {i}.",
        gold=[D.GoldRef(title=ZORP, raw_reference="r", nodes=["p:1"], ref_id="b1")],
        removed_at=20, exclude=["p:99"], exclude_keys=["10.9/self"],
        label=D.SpotLabel(designated=True, attaches_to="name", form="single"),
    )  # fmt: skip


async def test_i6_paid_claims_are_counted_per_spot(idx, fake_open):
    from citescout.evaluation import slots_eval as E

    spots = [_spot(i) for i in range(3)]
    llm = one_slot_llm({s.sentence: [slot_json("Zorp", thing="")] for s in spots})
    deps = make_deps(idx, llm)
    settings = Settings(max_paid_claims=1)  # a paid endpoint
    outs = [
        await E.run_spot(s, deps, settings, setting="cold", mode="slots", bib=None)
        for s in spots
    ]
    assert [o.status for o in outs] == ["found"] * 3
    assert deps.paid_claims == 0  # the shared deps are never charged


async def test_i6_cap_and_configuration_errors_abort_the_run(tmp_path):
    import openai

    from citescout.evaluation import slots_eval as E

    async def capped(spot, mode, setting):
        raise PaidClaimsCapError("2 claims exceed max_paid_claims=1")

    with pytest.raises(E.RunAborted, match="max_paid_claims"):
        await E.run_spots([_spot(0), _spot(1)], [("slots", "cold")], capped,
                          tmp_path / "r", settings=Settings())  # fmt: skip
    assert E.load_outcomes(tmp_path / "r" / "spots.jsonl") == []

    async def bad_key(spot, mode, setting):
        import httpx

        req = httpx.Request("POST", "http://x")
        raise openai.AuthenticationError(
            "bad key", response=httpx.Response(401, request=req), body=None
        )

    with pytest.raises(E.RunAborted, match="AuthenticationError"):
        await E.run_spots([_spot(0)], [("slots", "cold")], bad_key, tmp_path / "r2",
                          settings=Settings())  # fmt: skip
    assert E.load_outcomes(tmp_path / "r2" / "spots.jsonl") == []

    async def flaky(spot, mode, setting):  # an ordinary failure is still a row
        raise RuntimeError("boom")

    s = await E.run_spots([_spot(0)], [("slots", "cold")], flaky, tmp_path / "r3",
                          settings=Settings())  # fmt: skip
    assert s.errors == 1


def test_i6_cli_reports_abort(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from citescout.evaluation import slots_eval as E
    from citescout.evaluation.cli import eval_app

    async def boom(*a, **kw):
        raise E.RunAborted("paid-claims cap reached: 2 claims exceed max_paid_claims=1")

    monkeypatch.setattr(E, "run_spots", boom)
    idxfile = tmp_path / "i.sqlite"
    idxfile.write_text("")
    cfg = tmp_path / "c.toml"
    cfg.write_text(f'[index]\npath = "{idxfile}"\n')
    spots = tmp_path / "s.jsonl"
    spots.write_text("")
    labels = tmp_path / "l.jsonl"
    labels.write_text("")
    monkeypatch.setattr("citescout.pipeline.run.build_deps", lambda s: _Closable())
    res = CliRunner().invoke(eval_app, [
        "slots-run", "--spots", str(spots), "--labels", str(labels),
        "--extraction", str(tmp_path), "--out", str(tmp_path / "run"),
        "--config", str(cfg)])  # fmt: skip
    assert res.exit_code == 3, res.output
    assert "run aborted" in res.output and "max_paid_claims" in res.output


class _Closable:
    async def aclose(self):
        return None


def test_i6_report_compares_pairs_on_their_common_spots():
    from citescout.evaluation import slots_eval as E

    def row(i, mode, status="found", nodes=("p:2",)):
        return E.SpotOutcome(
            spot_id=i, mode=mode, setting="cold", designated=True, status=status,
            split="test", gold_nodes=[["p:2"]],
            cands=[E.CandRow(rec=E.RecRow(node=n, key=n, title=n, verdict="supports"))
                   for n in nodes],
        )  # fmt: skip

    outs = [row(f"s{i}", "slots") for i in range(10)]
    outs += [row(f"s{i}", "pipeline", nodes=("p:9",)) for i in range(10)]
    outs += [row(f"s{i}", "agent") for i in range(3)]  # the agent subset
    rep = E.score(outs)
    pair = next(p for p in rep.pairs if {p.a, p.b} == {"slots/cold", "pipeline/cold"})
    assert pair.common == 10
    assert {g.mode: g.spots for g in pair.groups} == {"slots": 10, "pipeline": 10}
    agent_pair = next(
        p for p in rep.pairs if {p.a, p.b} == {"slots/cold", "agent/cold"}
    )
    assert agent_pair.common == 3
    text = E.render_report(rep)
    assert "pipeline/cold vs slots/cold: 10 common spots" in text or (
        "slots/cold vs pipeline/cold: 10 common spots" in text
    )


# --- M1: prompt ---------------------------------------------------------------------------


def test_m1_prompt_has_class_and_designated_examples():
    assert "Prior work has studied" in SLOTS_SYSTEM
    m = re.search(
        r'"Prior work has studied[^"]*"\n(\{.*?\]\})', SLOTS_SYSTEM, re.DOTALL
    )
    assert m, "example for 'Prior work has studied ... extensively'"
    # the examples give a reason; the reason fixes what the spot attaches to and
    # how many works it takes (REASON_SHAPE)
    ex = json.loads(m.group(1).replace("\\\n", ""))
    attaches, form, _ = REASON_SHAPE[ex["slots"][0]["reason"]]
    assert attaches == "class" and form in ("examples", "exhaustive")
    m = re.search(r'"Many [^"]*"\n(\{.*?\]\})', SLOTS_SYSTEM, re.DOTALL)
    assert (
        m and REASON_SHAPE[json.loads(m.group(1))["slots"][0]["reason"]][0] == "class"
    )
    m = re.search(
        r'"[A-Z][a-z]+ et al\. found[^"]*"\n(\{.*?\]\})', SLOTS_SYSTEM, re.DOTALL
    )
    assert m, "example for 'X et al. found ...'"
    first = json.loads(m.group(1))["slots"][0]
    attaches, form, _ = REASON_SHAPE[first["reason"]]
    assert attaches in ("authors", "described_work") and form == "single"
    assert "recent work on" in SLOTS_SYSTEM.lower()
    assert "a recent study showed" in SLOTS_SYSTEM.lower()


def test_m1_examples_are_valid_json():
    for m in re.finditer(
        r"^\{\"slots\".*?\]\}$", SLOTS_SYSTEM, re.DOTALL | re.MULTILINE
    ):
        json.loads(m.group(0))


# --- M2: acronym of a title prefix -------------------------------------------------------


def test_m2_acronym_prefix():
    t = "Practical Byzantine Fault Tolerance and Proactive Recovery"
    assert title_acronym_matches("PBFT", t)
    assert title_acronym_matches("pbft", t)
    assert title_acronym_matches("PBFT", "Practical Byzantine Fault Tolerance")
    assert not title_acronym_matches("PBR", t)  # not a subsequence
    assert not title_acronym_matches("BFT", t)  # not a prefix
    assert not title_acronym_matches("PB", t)  # fewer than 3 letters


# --- M3: a hallucinated fixed_key in scan -------------------------------------------------


async def test_m3_unknown_fixed_key_keeps_the_slot(idx, fake_open):
    from test_scan_slots import UNCITED_OPEN, scan

    sl = slot_json("log-structured stores", "claim", "support", thing="", prop="p",
                   fixed_key="ghost")  # fmt: skip
    rep, _ = await scan(idx, [UNCITED_OPEN], {UNCITED_OPEN: [sl]}, max_claims=1)
    assert [i.needs_citation for i in rep.items] == [True]
    assert len(fake_open.calls) == 1
    (s,) = await analyze_slots(UNCITED_OPEN, one_slot_llm({UNCITED_OPEN: [sl]}))
    assert s.fixed_key is None


def test_i4_eval_counts_only_found_as_confident():
    from citescout.evaluation import slots_eval as E

    def row(i, status, node):
        return E.SpotOutcome(
            spot_id=i, mode="slots", setting="cold", designated=True, status=status,
            split="test", gold_nodes=[["p:2"]],
            cands=[E.CandRow(rec=E.RecRow(node=node, key="k", title="t", verdict="partial"))],
        )  # fmt: skip

    g = E.score([row("a", "found", "p:9"), row("b", "check_needed", "p:9")]).groups[0]
    assert g.wrong_thing_rate == pytest.approx(1 / 2)  # the check_needed miss is not
    assert g.statuses == {"found": 1, "check_needed": 1}
    assert "check_needed 1" in E.render_report(
        E.score([row("b", "check_needed", "p:9")])
    )


async def test_c1_unnamed_thing_in_a_first_person_sentence(idx, fake_open):
    s = "We use the simulator from our earlier study."
    # N1: the first-person phrase is inside the slot's anchor
    anchor = "the simulator from our earlier study"
    llm = one_slot_llm({s: [slot_json(anchor, "name", "use", thing="")]})
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    r = out[0].slots[0]
    assert r.status == "author_must_supply" and proposals(llm) == []
    # a named thing in a first-person sentence still resolves
    t = "We store logs in Zorp, as in our earlier study."
    llm = one_slot_llm({t: [slot_json("Zorp", "name", "use", thing="")]})
    out = await find_slots(t, make_deps(idx, llm), free_settings())
    assert out[0].slots[0].status == "found"


def test_c1_first_person_rule_keeps_its_scope():
    from citescout.pipeline.context import resolve_in_context

    def sl(anchor, attaches_to, role, thing=""):
        return CiteSlot(id="s1", anchor_text=anchor, span=(0, 1), attaches_to=attaches_to,
                        role=role, thing=thing, form="examples")  # fmt: skip

    # a class slot in a sentence that also mentions the authors' earlier work
    s = "Unlike our earlier work, log-structured stores absorb random writes."
    assert (
        resolve_in_context(sl("log-structured stores", "class", "example"), s, None)
        is None
    )
    # a described work whose thing the analysis left empty
    t = "A recent study of production clusters found, as in our previous work, short jobs."
    assert resolve_in_context(sl("A recent study of production clusters",
                                 "described_work", "support"), t, None) is None  # fmt: skip
    hit = resolve_in_context(
        sl("our previous work", "described_work", "support"), t, None
    )
    assert hit is not None and hit.status == "author_must_supply"


# === second pass (N1-N4, I1 residual) ===================================================


@pytest.mark.parametrize(
    "sentence,anchor",
    [
        (
            "Unlike our previous system, we use log-structured merge trees.",
            "log-structured merge trees",
        ),
        ("As in our prior work, we use consistent hashing.", "consistent hashing"),
    ],
)
async def test_n1_term_elsewhere_in_a_first_person_sentence_is_resolved(
    idx, fake_open, sentence, anchor
):
    llm = one_slot_llm({sentence: [slot_json(anchor, "term", "use", thing="")]})
    out = await find_slots(sentence, make_deps(idx, llm), free_settings())
    r = out[0].slots[0]
    assert r.status != "author_must_supply", r.notes
    assert len(proposals(llm)) == 1  # it went to the resolver


async def test_n1_first_person_phrase_in_the_thing(idx, fake_open):
    s = "We use the simulator of our earlier study."
    item = slot_json("the simulator", "name", "use",
                     thing="the simulator from our earlier study")  # fmt: skip
    out = await find_slots(
        s, make_deps(idx, one_slot_llm({s: [item]})), free_settings()
    )
    assert out[0].slots[0].status == "author_must_supply"


def _paper_scan(n_sent=300, n_cited=60):
    sents = []
    for i in range(n_sent):
        cite = " \\cite{frob,zorp20}" if i < n_cited else ""
        sents.append(
            f"Generic remark number {i} about plain things in this paper{cite}."
        )
    return sents


async def test_n2_default_slots_scan_of_a_typical_paper_passes_the_paid_check(idx):
    from test_scan_slots import deps_for, project, slots_llm

    from citescout.scan import plan_scan, run_scan

    settings = Settings()  # paid endpoint, default caps
    assert settings.is_paid()
    deps = deps_for(idx, slots_llm({}))
    plan = await plan_scan(project(*_paper_scan()), deps, settings)
    assert plan.llm_calls_upper_bound(50, 20, "slots") > settings.max_paid_claims
    await run_scan(plan, deps, settings, mode="slots")  # no PaidClaimsCapError


async def test_n2_over_cap_slots_scan_is_refused_before_any_call(idx):
    from test_scan_slots import deps_for, project, slots_llm

    from citescout.scan import plan_scan, run_scan

    settings = Settings(max_paid_claims=10)  # 10 x 25k = 250k tokens
    deps = deps_for(idx, slots_llm({}))
    plan = await plan_scan(project(*_paper_scan()), deps, settings)
    with pytest.raises(PaidClaimsCapError) as ei:
        await run_scan(plan, deps, settings, mode="slots")
    msg = str(ei.value)
    assert "tokens" in msg and "$" in msg and "250,000 tokens" in msg
    assert deps.fast_llm.calls == [] and deps.judge_llm.calls == []


async def _scan_one(idx, sentence, items, ctxindex=None):
    from test_scan_slots import deps_for, project, slots_llm

    from citescout.scan import plan_scan, run_scan

    deps = deps_for(idx, slots_llm({sentence: items}))
    deps.context_index = ctxindex
    plan = await plan_scan(project(sentence, bib=""), deps, free_settings())
    rep = await run_scan(plan, deps, free_settings(), mode="slots")
    return rep, plan


async def test_n3_check_needed_reaches_the_scan_report(idx):
    from citescout.api.adapters import scan_result
    from citescout.scan_report import render_markdown, to_json

    s = "We compare our design against CFS in every experiment."
    rep, plan = await _scan_one(idx, s, [slot_json("CFS", "name", "compare", thing="")])
    (it,) = rep.items
    assert [r.status for r in it.slot_results] == ["check_needed"]
    assert it.bib_keys == {}
    keys = {r.cite_key for r in it.suggestions}
    assert len(keys) == 2
    (issue,) = scan_result(rep, plan, seconds=0).issues
    (sl,) = issue.slots
    assert sl.status == "check_needed"
    assert any(n.startswith("ambiguous") for n in sl.notes)
    assert {c.identity for c in sl.candidates} == {"verified"}
    md = render_markdown(rep, plan, "x")
    assert "check: ambiguous" in md
    assert "## BibTeX for suggested references" not in md
    assert to_json(rep, plan, "x")["bibtex"] == []
    assert to_json(rep, plan, "x")["items"][0]["slot_results"][0]["status"] == (
        "check_needed"
    )


async def test_n3_found_and_page_outcomes_keep_their_status(idx):
    from citescout.api.adapters import scan_result
    from citescout.scan_report import render_markdown

    s = "We store all of our logs in Zorp for durability."
    rep, plan = await _scan_one(idx, s, [slot_json("Zorp", "name", "use", thing="")])
    (it,) = rep.items
    assert [r.status for r in it.slot_results] == ["found"]
    assert scan_result(rep, plan, seconds=0).issues[0].slots[0].status == "found"
    assert "## BibTeX for suggested references" in render_markdown(rep, plan, "x")
    pages = FakeCtx([
        CitedFor(None, "Zorp project", "https://zorp.example.org", True, 9),
        CitedFor("p:1", "Zorp", None, False, 2),
    ])  # fmt: skip
    rep, plan = await _scan_one(
        idx, s, [slot_json("Zorp", "name", "use", thing="")], pages
    )
    (sl,) = scan_result(rep, plan, seconds=0).issues[0].slots
    assert sl.status == "needs_non_paper_source"
    assert [p.url for p in sl.page_suggestions] == ["https://zorp.example.org"]
    md = render_markdown(rep, plan, "x")
    assert "https://zorp.example.org" in md and "check:" in md


def _auth_error():
    import httpx
    import openai

    req = httpx.Request("POST", "http://x")
    return openai.AuthenticationError(
        "bad key", response=httpx.Response(401, request=req), body=None
    )


async def test_n4_fatal_api_error_in_analysis_propagates(idx, fake_open):
    import openai

    def handler(system, user, schema):
        raise _auth_error()

    with pytest.raises(openai.AuthenticationError):
        await find_slots("We store logs in Zorp.", make_deps(idx, FakeLLM(handler)),
                         free_settings())  # fmt: skip


async def test_n4_fatal_api_error_in_the_proposal_propagates(idx, fake_open):
    import openai

    s = "We build on Chordstore."

    def handler(system, user, schema):
        if schema is _Titles:
            raise _auth_error()
        return _SlotsResponse(slots=[slot_json("Chordstore", thing="")])

    with pytest.raises(openai.AuthenticationError):
        await find_slots(s, make_deps(idx, FakeLLM(handler)), free_settings())
    with pytest.raises(openai.AuthenticationError):
        (sl,) = await analyze_slots(
            s, one_slot_llm({s: [slot_json("Chordstore", thing="")]})
        )
        await fill_slot(sl, s, make_deps(idx, FakeLLM(handler)), free_settings(), None)

    # an ordinary exception is still isolated to its slot
    def flaky(system, user, schema):
        if schema is _Titles:
            raise RuntimeError("boom")
        return _SlotsResponse(slots=[slot_json("Chordstore", thing="")])

    out = await find_slots(s, make_deps(idx, FakeLLM(flaky)), free_settings())
    assert out[0].slots[0].status == "none_found"


async def test_n4_eval_run_aborts_and_stays_resumable(idx, fake_open, tmp_path):
    from citescout.evaluation import slots_eval as E

    spots = [_spot(0), _spot(1)]
    bad = spots[1].sentence

    def handler(system, user, schema):
        if schema is _Titles:
            return _Titles(titles=[])
        sent = re.sub(r" ?\[CITE\] ?", "", user.rsplit("Sentence: ", 1)[1])
        if sent == bad:
            raise _auth_error()
        return _SlotsResponse(slots=[slot_json("Zorp", thing="")])

    deps = make_deps(idx, FakeLLM(handler))

    async def one(spot, mode, setting):
        return await E.run_spot(spot, deps, free_settings(), setting=setting,
                                mode=mode, bib=None)  # fmt: skip

    out = tmp_path / "run"
    with pytest.raises(E.RunAborted, match="AuthenticationError"):
        await E.run_spots(spots, [("slots", "cold")], one, out,
                          settings=free_settings(), concurrency=1)  # fmt: skip
    rows = E.load_outcomes(out / "spots.jsonl")
    assert [r.spot_id for r in rows] == [spots[0].id] and rows[0].error is None
    good = make_deps(idx, one_slot_llm({s.sentence: [slot_json("Zorp", thing="")]
                                        for s in spots}))  # fmt: skip

    async def again(spot, mode, setting):
        return await E.run_spot(spot, good, free_settings(), setting=setting,
                                mode=mode, bib=None)  # fmt: skip

    s = await E.run_spots(spots, [("slots", "cold")], again, out,
                          settings=free_settings(), concurrency=1)  # fmt: skip
    assert s.ran == 1 and s.skipped_done == 1


@pytest.fixture
def ovs_idx(tmp_path):
    db = connect(tmp_path / "ovs.sqlite")
    _paper_row(db, 1, "The Design and Implementation of Open vSwitch", 2015,
               "We present Open vSwitch, a multi-layer virtual switch.")  # fmt: skip
    db.commit()
    compute_scores(db)
    build_fts(db)
    db.close()
    i = LocalIndex(tmp_path / "ovs.sqlite", None)
    yield i
    i.close()


@pytest.mark.parametrize(
    "sentence",
    [
        "We build on Open~vSwitch~\\cite{o} for switching.",
        "We build on Open\\,vSwitch for switching.",
    ],
)
async def test_i1_residual_latex_spaced_thing_is_found(ovs_idx, sentence):
    llm = one_slot_llm({sentence: [slot_json("Open vSwitch", "name", "use", thing="")]})
    (sl,) = await analyze_slots(sentence, llm)
    assert sl.thing == "Open vSwitch"
    res = await fill_slot(sl, sentence, make_deps(ovs_idx, llm), free_settings(), None)
    assert res.status == "found"
    assert res.candidates[0].identity == "verified"
