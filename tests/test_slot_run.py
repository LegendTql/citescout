import asyncio
import json
from datetime import date

import pytest
from fakes import FakeEmbedder, FakeLLM, FakeRecords

from citescout.config import LLMConfig, Settings
from citescout.index.db import connect, title_key
from citescout.index.fts import build_fts
from citescout.index.graph import compute_scores
from citescout.index.search import LocalIndex
from citescout.llm import LLMOutputError, record_tokens
from citescout.models import Paper, Recommendation, ScoreBreakdown
from citescout.pipeline import slot_run
from citescout.pipeline.context import ProjectContext
from citescout.pipeline.gate import GateOutcome
from citescout.pipeline.run import (
    CLAIM_CONCURRENCY,
    Deps,
    PaidClaimsCapError,
    TooManyClaimsError,
)
from citescout.pipeline.slot_run import (
    MAX_DESIGNATED_PER_SENTENCE,
    MAX_SENTENCES,
    MAX_SLOTS_PER_SENTENCE,
    SentenceSlots,
    fill_slot,
    find_slots,
    split_sentences,
)
from citescout.pipeline.slots import _SlotsResponse
from citescout.pipeline.things import CitedFor, _Titles
from citescout.slot_models import CiteSlot, SlotResult

# --- fixtures -------------------------------------------------------------------


pytestmark = pytest.mark.usefixtures("json_agent")


def _add(db, pid, title, abstract, venue, kind, year, authors=None, pub=None):
    db.execute(
        "INSERT INTO papers(id, dblp_key, title, norm_title, abstract, venue_abbr,"
        " ccf_tier, kind, year, pub_date, authors, main_track, non_paper, tier,"
        " cited_by) VALUES (?,?,?,?,?,?,'A',?,?,?,?,1,0,'ccf',10)",
        (
            pid,
            f"k{pid}",
            title,
            title_key(title),
            abstract,
            venue,
            kind,
            year,
            pub or f"{year}-06-01",
            json.dumps(authors or ["Ann Lee"]),
        ),
    )


ZORP = "Zorp: a fast system for logs"
FROBNIK = "Frobnik: secure enclaves made simple"


@pytest.fixture
def idx(tmp_path):
    db = connect(tmp_path / "s.sqlite")
    _add(db, 1, ZORP, "We present Zorp, a log system.", "OSDI", "conference", 2020)
    _add(db, 2, "CFS: Cooperative File System", "A p2p store.", "SOSP", "conference", 2001)  # fmt: skip
    _add(db, 3, "CFS: the Completely Fair Scheduler", "A cpu scheduler.", "ATC", "conference", 2007)  # fmt: skip
    _add(db, 4, FROBNIK, "We present Frobnik, an enclave runtime.", "SOSP", "conference", 2021)  # fmt: skip
    db.commit()
    compute_scores(db)
    build_fts(db)
    db.close()
    i = LocalIndex(tmp_path / "s.sqlite", None)
    yield i
    i.close()


def slot_json(anchor, attaches_to="name", role="use", thing=None, prop="", **kw):
    d = {
        "anchor_text": anchor,
        "attaches_to": attaches_to,
        "role": role,
        "thing": anchor if thing is None else thing,
        "property": prop,
        "form": kw.pop("form", "single"),
        "needs_citation": kw.pop("needs_citation", True),
    }
    d.update(kw)
    return d


def _unmarked(marked, known=()):
    """The sentence without the [CITE] placeholder find_slots(focus_at=) inserts."""
    if "[CITE]" not in marked:
        return marked
    squash = marked.replace("[CITE]", "").replace(" ", "")
    return next((k for k in known if k.replace(" ", "") == squash), marked)


def llm_for(slots_by_sentence, fail=None):
    """Slot analysis returns the slots listed for the sentence; proposals are empty."""

    def handler(system, user, schema):
        if schema is _Titles:
            return _Titles(titles=[])
        assert schema is _SlotsResponse
        sent = _unmarked(user.rsplit("Sentence: ", 1)[1], slots_by_sentence)
        if fail is not None:
            raise fail
        return _SlotsResponse(slots=slots_by_sentence.get(sent, []))

    return FakeLLM(handler)


def make_deps(index, llm, ctxindex=None):
    rec = FakeRecords([])
    return Deps(
        sources=[],
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=rec,
        fast_llm=llm,
        judge_llm=llm,
        embedder=FakeEmbedder(),
        index=index,
        context_index=ctxindex,
    )


def rec(title, doi, year=2020):
    p = Paper(title=title, year=year, doi=doi, abstract="An abstract.")
    sc = ScoreBreakdown(
        recency=0, venue_kind=0, ccf_tier=0, citations=0, local_citations=0, total=1
    )
    return Recommendation(
        paper=p,
        cite_key=f"k{doi}",
        bibtex="@misc{x}",
        verdict="supports",
        reason="r",
        evidence="An abstract.",
        depth="abstract",
        score=sc,
    )


class FakeOpen:
    """Stands in for `find_open`: records its calls, returns the given recs."""

    def __init__(self, recs=(), tokens=0):
        self.recs, self.tokens, self.calls = list(recs), tokens, []

    async def __call__(self, slot, sentence, deps, settings, ctx=None, **kw):
        from citescout.slot_models import SlotCandidate

        self.calls.append((slot, sentence, kw))
        if self.tokens:
            record_tokens(self.tokens)
        cands = [SlotCandidate(rec=r, property_confirmed=True) for r in self.recs]
        return SlotResult(
            slot=slot, status="found" if cands else "none_found", candidates=cands
        )


@pytest.fixture
def fake_open(monkeypatch):
    f = FakeOpen([rec("Some log-structured store", "10.1/ls")])
    monkeypatch.setattr(slot_run, "find_open", f)
    return f


def no_toolbox(monkeypatch):
    def boom(*a, **kw):
        raise AssertionError("Toolbox built")

    monkeypatch.setattr(slot_run, "Toolbox", boom)


FREE = LLMConfig(base_url="http://localhost:11434/v1", model="qwen")


def free_settings(**kw):
    return Settings(fast_llm=FREE, judge_llm=FREE, **kw)


class FakeCtx:
    def __init__(self, rows):
        self.rows = rows

    def works_cited_for(
        self, name, *, before=None, exclude=frozenset(), exclude_keys=frozenset()
    ):
        return [r for r in self.rows if r.node is None or r.node not in exclude]

    def names_for(self, node, **kw):
        return []


def all_papers(out: list[SentenceSlots]) -> list[Paper]:
    return [c.rec.paper for s in out for r in s.slots for c in r.candidates]


# --- tests ----------------------------------------------------------------------


async def test_named_slot_found_with_verified_identity_and_bibtex(idx, fake_open):
    s = "We store logs in Zorp."
    llm = llm_for({s: [slot_json("Zorp")]})
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    assert len(out) == 1 and out[0].sentence == s and out[0].offset == 0
    r = out[0].slots[0]
    assert r.status == "found"
    c = r.candidates[0]
    assert c.rec.paper.title == ZORP
    assert c.identity == "verified"
    assert c.rec.verdict == "supports"
    assert c.rec.evidence == ZORP and c.rec.depth == "title"
    assert c.rec.bibtex.startswith("@") and c.rec.cite_key in c.rec.bibtex
    assert fake_open.calls == []


async def test_two_slots_in_one_sentence_are_independent(idx, fake_open):
    s = "We store logs in Zorp and in log-structured stores."
    llm = llm_for(
        {
            s: [
                slot_json("Zorp"),
                slot_json(
                    "log-structured stores",
                    "class",
                    "example",
                    thing="",
                    prop="a log-structured store",
                    form="examples",
                ),
            ]
        }
    )
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    r1, r2 = out[0].slots
    assert (r1.slot.id, r2.slot.id) == ("s1", "s2")
    assert r1.status == "found" and r1.candidates[0].rec.paper.title == ZORP
    assert r2.status == "found"
    assert r2.candidates[0].rec.paper.title == "Some log-structured store"
    assert len(fake_open.calls) == 1 and fake_open.calls[0][0].id == "s2"


async def test_reuse_existing_returns_users_key_without_search(
    idx, fake_open, monkeypatch
):
    no_toolbox(monkeypatch)
    s = "We store logs in Zorp."
    llm = llm_for({s: [slot_json("Zorp")]})
    ctx = ProjectContext(
        entries={"zorp20": {"title": ZORP, "year": "2020", "author": "Ann Lee"}}
    )
    out = await find_slots(s, make_deps(idx, llm), free_settings(), project=ctx)
    r = out[0].slots[0]
    assert r.status == "reuse_existing"
    assert len(r.candidates) == 1
    c = r.candidates[0]
    assert c.existing_bib_key == "zorp20" and c.rec.cite_key == "zorp20"
    assert c.rec.paper.title == ZORP
    assert "zorp20" in c.rec.bibtex
    assert fake_open.calls == [] and len(llm.calls) == 1
    # an entry that cannot be resolved: still reuse_existing, no candidate, a note
    ctx2 = ProjectContext(entries={"zorp": {"title": "Zorp"}})
    out = await find_slots(s, make_deps(idx, llm), free_settings(), project=ctx2)
    r = out[0].slots[0]
    assert r.status == "reuse_existing" and r.candidates == [] and r.notes


async def test_author_must_supply_makes_no_retrieval_and_no_llm_beyond_analysis(
    idx, fake_open, monkeypatch
):
    no_toolbox(monkeypatch)
    s = "We compare against our previous system."
    llm = llm_for(
        {s: [slot_json("our previous system", "described_work", "compare", thing="")]}
    )
    deps = make_deps(idx, llm)
    out = await find_slots(s, deps, Settings(max_paid_claims=1))
    r = out[0].slots[0]
    assert r.status == "author_must_supply" and r.candidates == []
    assert len(llm.calls) == 1 and fake_open.calls == []
    assert deps.paid_claims == 0


async def test_none_needed_slot_has_no_candidates(idx, fake_open, monkeypatch):
    no_toolbox(monkeypatch)
    s = "Our scheduler places tasks near their data."
    llm = llm_for(
        {s: [slot_json(s, "claim", "support", thing="", needs_citation=False)]}
    )
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    r = out[0].slots[0]
    assert r.status == "none_needed" and r.candidates == [] and r.pages == []
    assert fake_open.calls == []


async def test_ambiguous_name_lists_both_groups_with_note(idx, fake_open):
    s = "We compare against CFS."
    llm = llm_for({s: [slot_json("CFS", role="compare")]})
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    r = out[0].slots[0]
    titles = {c.rec.paper.title for c in r.candidates}
    assert titles == {
        "CFS: Cooperative File System",
        "CFS: the Completely Fair Scheduler",
    }
    assert any("ambiguous" in n for n in r.notes)
    assert r.status == "check_needed"  # R11: ambiguous is never `found`


async def test_prefer_page_gives_needs_non_paper_source_with_pages(idx, fake_open):
    s = "We store logs in Zorp."
    ctxi = FakeCtx(
        [
            CitedFor(None, "Zorp project", "https://zorp.example.org", True, 9),
            CitedFor("p:1", "Zorp", None, False, 2),
        ]
    )
    llm = llm_for({s: [slot_json("Zorp")]})
    out = await find_slots(s, make_deps(idx, llm, ctxi), free_settings())
    r = out[0].slots[0]
    assert r.status == "needs_non_paper_source"
    assert [p.url for p in r.pages] == ["https://zorp.example.org"]
    assert [c.rec.paper.title for c in r.candidates] == [ZORP]
    assert r.candidates[0].identity == "verified"


async def test_described_work_goes_to_open_path_single(idx, fake_open):
    s = "A recent study of production clusters found most jobs are short."
    llm = llm_for(
        {
            s: [
                slot_json(
                    "A recent study of production clusters",
                    "described_work",
                    "support",
                    thing="study of production clusters",
                    prop="study finding most jobs are short",
                    form="support",
                )
            ]
        }
    )
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    assert len(fake_open.calls) == 1
    assert fake_open.calls[0][0].form == "single"
    assert out[0].slots[0].status == "found"


async def test_gate_rejection_gives_none_found_and_note(idx, fake_open, monkeypatch):
    async def reject(paper, **kw):
        return GateOutcome(status="rejected", reason="no record")

    monkeypatch.setattr(slot_run, "check_existence", reject)
    s = "We store logs in Zorp."
    llm = llm_for({s: [slot_json("Zorp")]})
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    r = out[0].slots[0]
    assert r.status == "none_found" and r.candidates == []
    assert "rejected by the existence check" in r.notes
    assert "could not verify (lookup failed)" not in r.notes


async def test_gate_outage_is_not_called_a_rejection(idx, fake_open, monkeypatch):
    async def outage(paper, **kw):
        return GateOutcome(status="unverified", reason="lookup failed: timeout")

    monkeypatch.setattr(slot_run, "check_existence", outage)
    s = "We store logs in Zorp."
    llm = llm_for({s: [slot_json("Zorp")]})
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    r = out[0].slots[0]
    assert r.status == "none_found" and r.candidates == []  # never returned unverified
    assert "could not verify (lookup failed)" in r.notes
    assert "rejected by the existence check" not in r.notes


async def test_excluded_paper_never_in_any_slot(idx, monkeypatch):
    # the open path (faked) returns the excluded paper too: it must be dropped
    leaky = FakeOpen([rec(FROBNIK, "10.1/frob", year=2021)])
    monkeypatch.setattr(slot_run, "find_open", leaky)
    s = "We run code in Frobnik and in enclave runtimes."
    t = "Frobnik is fast."
    llm = llm_for(
        {
            s: [
                slot_json("Frobnik"),
                slot_json(
                    "enclave runtimes", "class", "example", thing="", form="examples"
                ),
            ],
            t: [slot_json("Frobnik", role="credit")],
        }
    )
    ctx = ProjectContext(entries={"frob": {"title": FROBNIK, "year": "2021"}})
    for kw in (
        {
            "exclude": frozenset({"p:4"}),
            "exclude_keys": frozenset({title_key(FROBNIK)}),
        },
        {"exclude_keys": frozenset({title_key(FROBNIK)})},
        {"exclude_keys": frozenset({"10.1/frob", title_key(FROBNIK)})},
    ):
        for project in (None, ctx):
            out = await find_slots(
                f"{s} {t}",
                make_deps(idx, llm),
                free_settings(),
                project=project,
                **kw,
            )
            titles = [p.title for p in all_papers(out)]
            assert FROBNIK not in titles, (kw, project)
            named = out[0].slots[0]
            assert named.status == "none_found"
            # the draft's entry for the excluded paper is not reused
            assert not any("already cited" in n for n in named.notes)
    # node exclusion alone: the named slot finds nothing
    out = await find_slots(
        t, make_deps(idx, llm), free_settings(), exclude=frozenset({"p:4"})
    )
    assert out[0].slots[0].status == "none_found"
    assert FROBNIK not in [p.title for p in all_papers(out)]
    # the cutoff: a paper dated on/after published_before never comes back
    out = await find_slots(
        f"{s} {t}",
        make_deps(idx, llm),
        free_settings(),
        published_before=date(2021, 6, 1),
    )
    assert FROBNIK not in [p.title for p in all_papers(out)]


def test_draft_entry_of_the_excluded_paper_incl_arxiv_twin():
    g = slot_run._Guard(frozenset(), frozenset({"arxiv:2101.00001"}), None)
    assert g.entry_excluded({"title": "Other title", "eprint": "2101.00001v2"})
    assert g.entry_excluded({"title": "X", "url": "https://arxiv.org/abs/2101.00001"})
    assert not g.entry_excluded({"title": "X", "eprint": "2101.00002"})
    g = slot_run._Guard(frozenset(), frozenset({"10.1/frob", title_key(FROBNIK)}), None)
    assert g.entry_excluded({"title": "{Frobnik}: Secure Enclaves Made Simple"})
    assert g.entry_excluded({"title": "Renamed", "doi": "10.1/FROB"})
    assert not g.entry_excluded({"title": ZORP})


async def test_paid_cap_counts_retrieval_slots(idx, fake_open):
    s = "We store logs in Zorp and in log-structured stores."
    cls = slot_json("log-structured stores", "class", "example", thing="")
    llm = llm_for({s: [slot_json("Zorp"), cls]})
    deps = make_deps(idx, llm)
    with pytest.raises(PaidClaimsCapError, match="max_paid_claims=1"):
        await find_slots(s, deps, Settings(max_paid_claims=1))
    assert fake_open.calls == []  # raised before any retrieval
    # none_needed and reuse_existing slots are not counted
    t = "We store logs in Zorp and in log-structured stores; our scheduler is new."
    mine = slot_json(
        "our scheduler is new", "claim", "support", thing="", needs_citation=False
    )
    llm = llm_for({t: [slot_json("Zorp"), mine, cls]})
    ctx = ProjectContext(entries={"zorp20": {"title": ZORP, "year": "2020"}})
    deps = make_deps(idx, llm)
    out = await find_slots(t, deps, Settings(max_paid_claims=1), project=ctx)
    assert [r.status for r in out[0].slots] == [
        "reuse_existing",
        "none_needed",
        "found",
    ]
    assert deps.paid_claims == 1
    with pytest.raises(PaidClaimsCapError, match="1 already counted"):
        await find_slots(t, deps, Settings(max_paid_claims=1), project=ctx)
    # free endpoints are not capped
    deps = make_deps(idx, llm_for({s: [slot_json("Zorp"), cls]}))
    out = await find_slots(s, deps, free_settings(max_paid_claims=1))
    assert len(out[0].slots) == 2 and deps.paid_claims == 0


async def test_too_many_sentences_raises(idx):
    llm = llm_for({})
    text = " ".join(f"Sentence number {i} is here." for i in range(MAX_SENTENCES + 1))
    with pytest.raises(TooManyClaimsError, match=r"too many claims \(13 > 12\)"):
        await find_slots(text, make_deps(idx, llm), free_settings())
    assert llm.calls == []


def test_split_sentences_abbreviations_and_cites():
    text = (
        "Caches, e.g. CacheLib, i.e. a library, help. "
        "Smith et al. showed it, cf. Fig. 3, Sec. 2 and Eq. 4 vs. ours, etc. too!  "
        "It cites \\cite{a. B} and {x. Y} here? Yes."
    )
    got = split_sentences(text)
    assert [s for _, s in got] == [
        "Caches, e.g. CacheLib, i.e. a library, help.",
        "Smith et al. showed it, cf. Fig. 3, Sec. 2 and Eq. 4 vs. ours, etc. too!",
        "It cites \\cite{a. B} and {x. Y} here?",
        "Yes.",
    ]
    for off, s in got:
        assert text[off : off + len(s)] == s
    assert split_sentences("") == []
    assert split_sentences("No terminator") == [(0, "No terminator")]


async def test_slot_analysis_failure_still_returns_a_result(
    idx, fake_open, monkeypatch
):
    s = "Caches use LRU."
    for err in (RuntimeError("boom"), LLMOutputError("bad json")):
        llm = llm_for({}, fail=err)
        got: list[SentenceSlots] = []
        out = await find_slots(
            s, make_deps(idx, llm), free_settings(), on_result=got.append
        )
        assert got == out and len(out) == 1
        r = out[0].slots[0]
        assert r.slot.anchor_text == s and r.slot.attaches_to == "claim"
        assert r.status == "found"
    # a slot whose filling raises becomes none_found with the exception class named

    async def broken(*a, **kw):
        raise ValueError("nope")

    monkeypatch.setattr(slot_run, "resolve_thing", broken)
    t = "Caches use LRU and Zorp."
    llm = llm_for({t: [slot_json("Zorp"), slot_json("LRU", "class", "example")]})
    out = await find_slots(t, make_deps(idx, llm), free_settings())
    r, other = out[0].slots
    assert other.status == "found"  # the sibling slot is not cancelled
    assert r.status == "none_found" and any("ValueError" in n for n in r.notes)


async def test_tokens_are_per_slot_result(idx, monkeypatch):
    f = FakeOpen([rec("Some log-structured store", "10.1/ls")], tokens=7)
    monkeypatch.setattr(slot_run, "find_open", f)
    s = "We store logs in Zorp and in log-structured stores."
    llm = llm_for(
        {s: [slot_json("Zorp"), slot_json("log-structured stores", "class", "example")]}
    )
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    r1, r2 = out[0].slots
    # FakeLLM spends 10 per call: analysis (first slot) + one name proposal
    assert r1.tokens == 20
    assert r2.tokens == 7


async def test_fill_slot_direct_use_llm_false_makes_no_llm_call(idx, fake_open):
    llm = llm_for({})
    slot = CiteSlot(
        id="s1",
        anchor_text="Zorp",
        span=(17, 21),
        attaches_to="name",
        role="use",
        thing="Zorp",
        form="single",
    )
    r = await fill_slot(
        slot, "We store logs in Zorp.", make_deps(idx, llm), free_settings(), None,
        use_llm=False,
    )  # fmt: skip
    assert r.status == "found" and llm.calls == [] and r.tokens == 0


async def test_identity_unverified_when_name_absent_or_check_note(idx, monkeypatch):
    s = "We build on Chordstore."

    def handler(system, user, schema):
        if schema is _Titles:  # a verified proposal whose record lacks the name
            return _Titles.model_validate(
                {"titles": [{"title": "CFS: Cooperative File System", "year": 2001}]}
            )
        return _SlotsResponse(slots=[slot_json("Chordstore")])

    out = await find_slots(s, make_deps(idx, FakeLLM(handler)), free_settings())
    r = out[0].slots[0]
    assert r.status == "check_needed"  # R11: no identity-verified candidate
    c = r.candidates[0]
    assert c.rec.paper.title == "CFS: Cooperative File System"
    assert (c.identity, c.rec.verdict, c.rec.evidence) == ("unverified", "partial", "")
    # cited for the name in the context index: verified although the name is absent
    ctxi = FakeCtx([CitedFor("p:2", "Chordstore", None, False, 4)])
    out = await find_slots(
        s,
        make_deps(idx, llm_for({s: [slot_json("Chordstore")]}), ctxi),
        free_settings(),
    )
    assert out[0].slots[0].candidates[0].identity == "verified"
    assert out[0].slots[0].status == "found"
    # a "check:" note from the resolver forces unverified
    from citescout.pipeline.things import ThingGroup, ThingResolution

    p1 = idx.get("p:1")

    async def resolved(*a, **kw):
        return ThingResolution(
            groups=[
                ThingGroup(papers=[p1], nodes=["p:1"], agreement=1, sources=["name"])
            ],
            notes=["check: the sentence may mean a different 'Zorp'"],
        )

    monkeypatch.setattr(slot_run, "resolve_thing", resolved)
    t = "We store logs in Zorp."
    out = await find_slots(
        t, make_deps(idx, llm_for({t: [slot_json("Zorp")]})), free_settings()
    )
    c = out[0].slots[0].candidates[0]
    assert c.identity == "unverified" and c.rec.verdict == "partial"
    assert any(n.startswith("check:") for n in out[0].slots[0].notes)
    assert out[0].slots[0].status == "check_needed"


def test_split_sentences_initials_unclosed_brace_and_cjk():
    text = "J. Smith and the U.S. team, Dr. Lee and No. 5 won. The answer is no. Done."
    assert [x for _, x in split_sentences(text)] == [
        "J. Smith and the U.S. team, Dr. Lee and No. 5 won.",
        "The answer is no.",
        "Done.",
    ]
    # an unclosed brace stops at a blank line ...
    text = "See {broken. Still inside.\n\nNext paragraph here. Last one."
    got = [x for _, x in split_sentences(text)]
    assert got[-1] == "Last one." and len(got) == 2
    # ... or after BRACE_RESET characters
    long = "See {" + "word " * 100 + "end. Second one. Third one."
    got = [x for _, x in split_sentences(long)]
    assert got[-2:] == ["Second one.", "Third one."]
    # CJK terminators split without a following space
    text = "\u8fd9\u662f\u4e00\u53e5\u3002\u7b2c\u4e8c\u53e5\uff01\u597d\uff1fYes."
    got = split_sentences(text)
    assert [x for _, x in got] == [
        "\u8fd9\u662f\u4e00\u53e5\u3002",
        "\u7b2c\u4e8c\u53e5\uff01",
        "\u597d\uff1f",
        "Yes.",
    ]
    for off, x in got:
        assert text[off : off + len(x)] == x


class GatedOpen:
    """`find_open` stand-in that counts the calls in flight and holds them until
    the test releases them."""

    def __init__(self, limit):
        self.limit, self.in_flight, self.max_seen, self.calls = limit, 0, 0, 0
        self.full, self.release = asyncio.Event(), asyncio.Event()

    async def __call__(self, slot, sentence, deps, settings, ctx=None, **kw):
        self.calls += 1
        self.in_flight += 1
        self.max_seen = max(self.max_seen, self.in_flight)
        if self.in_flight >= self.limit:
            self.full.set()
        await self.release.wait()
        self.in_flight -= 1
        return SlotResult(slot=slot, status="none_found")


def class_slots(words):
    return [slot_json(w, "class", "example", thing="") for w in words]


async def test_slot_filling_concurrency_is_bounded(idx, monkeypatch):
    gated = GatedOpen(CLAIM_CONCURRENCY)
    monkeypatch.setattr(slot_run, "find_open", gated)
    a = [f"alpha{i}" for i in range(5)]
    b = [f"beta{i}" for i in range(5)]
    s1, s2 = " ".join(a) + ".", " ".join(b) + "."
    llm = llm_for({s1: class_slots(a), s2: class_slots(b)})
    task = asyncio.create_task(
        find_slots(f"{s1} {s2}", make_deps(idx, llm), free_settings())
    )
    await gated.full.wait()
    # every slot task that could start has run by now (they were ready before us)
    assert gated.in_flight == CLAIM_CONCURRENCY
    gated.release.set()
    out = await task
    assert gated.calls == 10 and gated.max_seen == CLAIM_CONCURRENCY
    assert [len(x.slots) for x in out] == [5, 5]


async def test_more_than_max_slots_per_sentence_are_not_searched(idx, fake_open):
    words = [f"gamma{i}" for i in range(12)]
    s = " ".join(words) + "."
    llm = llm_for({s: class_slots(words)})
    deps = make_deps(idx, llm)
    out = await find_slots(s, deps, Settings(max_paid_claims=MAX_SLOTS_PER_SENTENCE))
    res = out[0].slots
    assert len(res) == 12 and len(fake_open.calls) == MAX_SLOTS_PER_SENTENCE == 6
    assert [r.status for r in res[:6]] == ["found"] * 6
    for r in res[6:]:
        assert r.status == "none_found" and r.candidates == []
        assert r.notes == [
            "not searched: more than 6 open citation spots in one sentence"
        ]
    assert deps.paid_claims == 6  # the unsearched slots are not counted


async def test_raising_on_result_does_not_abort_the_call(idx, fake_open):
    s1, s2 = "Caches use LRU.", "Disks use FIFO."
    llm = llm_for(
        {
            s1: [slot_json("LRU", "class", "example", thing="")],
            s2: [slot_json("FIFO", "class", "example", thing="")],
        }
    )
    seen = []

    def callback(x):
        seen.append(x.sentence)
        raise RuntimeError("UI went away")

    out = await find_slots(
        f"{s1} {s2}", make_deps(idx, llm), free_settings(), on_result=callback
    )
    assert [x.sentence for x in out] == [s1, s2] and sorted(seen) == sorted([s1, s2])
    assert all(r.status == "found" for x in out for r in x.slots)


async def test_context_lookup_failure_fails_only_that_slot(idx, fake_open, monkeypatch):
    s = "We store logs in Zorp and in log-structured stores."
    llm = llm_for(
        {
            s: [
                slot_json("Zorp"),
                slot_json(
                    "log-structured stores",
                    "class",
                    "example",
                    thing="",
                    prop="a log-structured store",
                    form="examples",
                ),
            ]
        }
    )
    real = slot_run.resolve_in_context

    def flaky(slot, sentence, ctx):
        if slot.anchor_text == "Zorp":
            raise KeyError("boom")
        return real(slot, sentence, ctx)

    monkeypatch.setattr(slot_run, "resolve_in_context", flaky)
    ctx = ProjectContext(entries={"x": {"title": "Other", "year": "2020"}})
    out = await find_slots(s, make_deps(idx, llm), free_settings(), project=ctx)
    r1, r2 = out[0].slots
    assert r1.status == "none_found" and any("KeyError" in n for n in r1.notes)
    assert r2.status == "found"


async def test_context_before_and_after_reach_slot_analysis(idx, fake_open):
    s = "We store logs in Zorp."
    users = []

    def handler(system, user, schema):
        if schema is _Titles:
            return _Titles(titles=[])
        users.append(user)
        return _SlotsResponse(slots=[slot_json("Zorp")])

    llm = FakeLLM(handler)
    out = await find_slots(
        s,
        make_deps(idx, llm),
        free_settings(),
        context_before="Logs matter.",
        context_after="They grow.",
    )
    assert len(users) == 1  # one analysis call; no slots made for the context
    assert "Previous sentence (context only): Logs matter." in users[0]
    assert "Following sentence (context only): They grow." in users[0]
    assert [r.slot.anchor_text for p in out for r in p.slots] == ["Zorp"]


async def test_own_neighbours_win_over_context(idx, fake_open):
    text = "First one here. Second one here."
    users = []

    def handler(system, user, schema):
        users.append(user)
        return _SlotsResponse(slots=[])

    await find_slots(
        text,
        make_deps(idx, FakeLLM(handler)),
        free_settings(),
        context_before="BEFORE.",
        context_after="AFTER.",
    )
    first = next(u for u in users if u.endswith("Sentence: First one here."))
    second = next(u for u in users if u.endswith("Sentence: Second one here."))
    assert "BEFORE." in first and "Second one here." in first and "AFTER." not in first
    assert (
        "First one here." in second and "AFTER." in second and "BEFORE." not in second
    )


# --- focus_at -------------------------------------------------------------------------

NOT_FOCUSED = "not searched: outside the requested spot"


def _three(s):
    cls = {"attaches_to": "class", "role": "example", "thing": "", "form": "examples"}
    return [
        slot_json("alpha", **cls),
        slot_json("beta", **cls),
        slot_json("gamma", **cls),
    ]


async def test_focus_at_fills_only_the_nearest_slot(idx, fake_open):
    s = "We study alpha, beta and gamma."
    llm = llm_for({s: _three(s)})
    deps = make_deps(idx, llm)
    out = await find_slots(
        s, deps, Settings(max_paid_claims=5), focus_at=s.index("beta") + 2
    )
    r = out[0].slots
    assert [x.status for x in r] == ["none_found", "found", "none_found"]
    assert len(fake_open.calls) == 1 and fake_open.calls[0][0].anchor_text == "beta"
    assert deps.paid_claims == 1
    for x in (r[0], r[2]):
        assert x.candidates == [] and NOT_FOCUSED in x.notes


async def test_focus_at_none_is_as_before(idx, fake_open):
    s = "We study alpha, beta and gamma."
    deps = make_deps(idx, llm_for({s: _three(s)}))
    out = await find_slots(s, deps, Settings(max_paid_claims=5), focus_at=None)
    assert [x.status for x in out[0].slots] == ["found"] * 3
    assert len(fake_open.calls) == 3 and deps.paid_claims == 3


async def test_focus_at_analyses_only_its_sentence(idx, fake_open):
    a = "We study alpha."
    b = "Then beta follows."
    llm = llm_for({a: [slot_json("alpha", "class", "example", thing="")],
                   b: [slot_json("beta", "class", "example", thing="")]})  # fmt: skip
    deps = make_deps(idx, llm)
    text = f"{a} {b}"
    out = await find_slots(text, deps, free_settings(), focus_at=text.index("beta"))
    assert len(out) == 1 and out[0].sentence == b
    assert out[0].offset == text.index(b)
    assert len(llm.calls) == 1 and len(fake_open.calls) == 1


async def test_focus_at_none_needed_sentence_is_unfocused_none_needed(idx, fake_open):
    s = "Our scheduler is new."
    llm = llm_for({s: [slot_json("scheduler", needs_citation=False)]})
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    assert out[0].slots[0].status == "none_needed" and fake_open.calls == []


async def test_focus_at_spot_always_needs_a_citation(idx, fake_open):
    # the user asked for a citation here: the model's needs_citation=false is overruled
    s = "Our scheduler is new."
    cls = {"attaches_to": "class", "role": "example", "thing": ""}
    llm = llm_for({s: [slot_json("scheduler", needs_citation=False, **cls)]})
    out = await find_slots(s, make_deps(idx, llm), free_settings(), focus_at=3)
    assert out[0].slots[0].slot.needs_citation
    assert out[0].slots[0].status != "none_needed" and len(fake_open.calls) == 1


async def test_focus_at_passes_cite_at_and_picks_the_at_cite_slot(idx, fake_open):
    s = "We study alpha, beta and gamma."
    seen = []

    def handler(system, user, schema):
        seen.append(user)
        cls = {"attaches_to": "class", "role": "example", "form": "examples"}
        return _SlotsResponse(
            slots=[
                {"anchor_text": "alpha", **cls},
                {"anchor_text": "beta", **cls},
                # the model says the citation spot belongs to gamma, although the
                # offset is nearest to beta
                {"anchor_text": "gamma", "at_cite": True, **cls},
            ]
        )

    deps = make_deps(idx, FakeLLM(handler))
    at = s.index("beta") + 4
    out = await find_slots(s, deps, free_settings(), focus_at=at)
    assert "beta [CITE]" in seen[0]
    assert [x.status for x in out[0].slots] == ["none_found", "none_found", "found"]
    assert fake_open.calls[0][0].anchor_text == "gamma"


async def test_unnamed_class_role_slot_without_own_artifact_goes_to_the_open_search(
    idx, fake_open
):
    s = "Our contexts are comparable to current long-context datasets."
    llm = llm_for(
        {s: [slot_json("current long-context datasets", "class", "compare", thing="",
                       form="examples")]}
    )  # fmt: skip
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    assert out[0].slots[0].status == "found" and len(fake_open.calls) == 1


# --- T4: an aspect document on the designated path -----------------------------------

WAFL_T = "Wafl: a write anywhere file layout"
ASPECT_T = "Checking Wafl metadata integrity"


@pytest.fixture
def idx_aspect(tmp_path):
    db = connect(tmp_path / "w.sqlite")
    _add(db, 1, WAFL_T, "We present Wafl, a file system layout.", "USENIX", "conference", 1994)  # fmt: skip
    _add(db, 2, ASPECT_T, "We check metadata integrity in memory for Wafl.", "FAST", "conference", 2018)  # fmt: skip
    _add(db, 3, "Wafl on flash", "Wafl on solid state devices.", "ATC", "conference", 2015)  # fmt: skip
    for c in (2, 3):
        db.execute(
            "INSERT INTO refs (citing, cited_paper, src) VALUES (?,1,'openalex')", (c,)
        )
    db.commit()
    compute_scores(db)
    build_fts(db)
    db.close()
    i = LocalIndex(tmp_path / "w.sqlite", None)
    yield i
    i.close()


ASPECT_S = "Recon and WAFL both check in-memory metadata."
ASPECT_P = "file system that checks metadata integrity in memory"


def _aspect_slot(role="compare"):
    return slot_json("WAFL", "name", role, prop=ASPECT_P)


async def test_aspect_document_first_with_note_and_introducer_second(idx_aspect):
    llm = llm_for({ASPECT_S: [_aspect_slot()]})
    out = await find_slots(ASPECT_S, make_deps(idx_aspect, llm), free_settings())
    r = out[0].slots[0]
    titles = [c.rec.paper.title for c in r.candidates]
    assert titles[:2] == [ASPECT_T, WAFL_T] and r.status == "found"
    assert [c.identity for c in r.candidates[:2]] == ["verified", "verified"]
    assert any("original is listed second" in n for n in r.notes)


async def test_aspect_document_never_for_credit(idx_aspect):
    llm = llm_for({ASPECT_S: [_aspect_slot("credit")]})
    out = await find_slots(ASPECT_S, make_deps(idx_aspect, llm), free_settings())
    titles = [c.rec.paper.title for c in out[0].slots[0].candidates]
    assert titles == [WAFL_T]


async def test_aspect_document_evaluation_safety(idx_aspect):
    llm = llm_for({ASPECT_S: [_aspect_slot()]})
    # the excluded paper is never returned, in any position
    out = await find_slots(
        ASPECT_S, make_deps(idx_aspect, llm), free_settings(), exclude={"p:2"}
    )
    titles = [c.rec.paper.title for c in out[0].slots[0].candidates]
    assert ASPECT_T not in titles and titles == [WAFL_T]
    # by key as well (the arXiv/DOI/title key of the paper under evaluation)
    out = await find_slots(
        ASPECT_S,
        make_deps(idx_aspect, llm),
        free_settings(),
        exclude_keys={title_key(ASPECT_T)},
    )
    assert ASPECT_T not in [c.rec.paper.title for c in out[0].slots[0].candidates]
    # the cutoff drops it (2018) but keeps the original (1994)
    out = await find_slots(
        ASPECT_S,
        make_deps(idx_aspect, llm),
        free_settings(),
        published_before=date(2017, 1, 1),
    )
    titles = [c.rec.paper.title for c in out[0].slots[0].candidates]
    assert titles == [WAFL_T]


# --- per-kind caps; the focused slot is never capped -----------------------------------


class FakeResolver:
    """Stands in for `resolve_thing`: records the things it was asked for."""

    def __init__(self):
        self.things = []

    async def __call__(self, slot, sentence, *a, **kw):
        from types import SimpleNamespace

        self.things.append(slot.anchor_text)
        return SimpleNamespace(groups=[], notes=["resolved"])


@pytest.fixture
def resolver(monkeypatch):
    f = FakeResolver()
    monkeypatch.setattr(slot_run, "resolve_thing", f)
    return f


def _capped_idx(r):
    return [
        i for i, x in enumerate(r) if any("not searched: more" in n for n in x.notes)
    ]


async def test_seventeen_named_slots_are_all_filled(idx, resolver):
    names = [f"Nm{i}" for i in range(17)]
    s = ", ".join(names) + "."
    llm = llm_for({s: [slot_json(n) for n in names]})
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    assert len(out[0].slots) == 17 and len(resolver.things) == 17
    assert _capped_idx(out[0].slots) == []


async def test_focus_at_fills_a_slot_past_the_cap(idx, resolver):
    names = [f"Nm{i}" for i in range(17)]
    s = ", ".join(names) + "."
    llm = llm_for({s: [slot_json(n) for n in names]})
    out = await find_slots(
        s, make_deps(idx, llm), free_settings(), focus_at=s.index("Nm14") + 2
    )
    assert resolver.things == ["Nm14"]
    assert [x.notes for x in out[0].slots if "resolved" in x.notes] != []
    assert _capped_idx(out[0].slots) == []


async def test_focus_at_open_slot_past_the_cap_is_filled(idx, fake_open):
    words = [f"gamma{i}" for i in range(12)]
    s = " ".join(words) + "."
    llm = llm_for({s: class_slots(words)})
    out = await find_slots(
        s, make_deps(idx, llm), free_settings(), focus_at=s.index("gamma11") + 2
    )
    assert [c[0].anchor_text for c in fake_open.calls] == ["gamma11"]
    assert out[0].slots[11].status == "found"


async def test_ten_open_slots_cap_at_six(idx, fake_open):
    words = [f"gamma{i}" for i in range(10)]
    s = " ".join(words) + "."
    llm = llm_for({s: class_slots(words)})
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    assert _capped_idx(out[0].slots) == [6, 7, 8, 9] and len(fake_open.calls) == 6
    assert "more than 6 open" in out[0].slots[6].notes[0]


async def test_twenty_six_designated_slots_cap_at_twenty_four(idx, resolver):
    assert MAX_DESIGNATED_PER_SENTENCE == 24
    names = [f"Nm{i}" for i in range(26)]
    s = ", ".join(names) + "."
    llm = llm_for({s: [slot_json(n) for n in names]})
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    assert _capped_idx(out[0].slots) == [24, 25] and len(resolver.things) == 24
    assert "more than 24 designated" in out[0].slots[25].notes[0]


async def test_caps_count_each_kind_in_sentence_order(idx, resolver, fake_open):
    # 7 open slots first, then a name: the 7th open (index 6) is capped, the name is not
    words = [f"gamma{i}" for i in range(7)]
    s = " ".join(words) + " Zorp."
    slots = class_slots(words) + [slot_json("Zorp")]
    llm = llm_for({s: slots})
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    assert _capped_idx(out[0].slots) == [6]
    assert resolver.things == ["Zorp"]


# --- the route record -----------------------------------------------------------------


async def test_route_context_paths(idx, fake_open, monkeypatch):
    no_toolbox(monkeypatch)
    s = "We store logs in Zorp."
    ctx = ProjectContext(entries={"zorp20": {"title": ZORP, "year": "2020"}})
    out = await find_slots(
        s,
        make_deps(idx, llm_for({s: [slot_json("Zorp")]})),
        free_settings(),
        project=ctx,
    )
    assert out[0].slots[0].route == ["context"]
    t = "We compare against our previous system."
    llm = llm_for(
        {t: [slot_json("our previous system", "described_work", "compare", thing="")]}
    )
    out = await find_slots(t, make_deps(idx, llm), Settings(max_paid_claims=1))
    assert out[0].slots[0].status == "author_must_supply"
    assert out[0].slots[0].route == ["context"]


async def test_route_lookup_search_and_unsearched(idx, fake_open):
    s = "We store logs in Zorp."
    out = await find_slots(
        s, make_deps(idx, llm_for({s: [slot_json("Zorp")]})), free_settings()
    )
    assert out[0].slots[0].status == "found" and out[0].slots[0].route == ["lookup"]
    t = "We study alpha, beta and gamma."
    cls = {"attaches_to": "class", "role": "example", "thing": "", "form": "examples"}
    llm = llm_for({t: [slot_json(w, **cls) for w in ("alpha", "beta", "gamma")]})
    out = await find_slots(
        t,
        make_deps(idx, llm),
        Settings(max_paid_claims=5),
        focus_at=t.index("beta") + 2,
    )
    assert [x.route for x in out[0].slots] == [[], ["search"], []]
    u = "Our scheduler places tasks near their data."
    llm = llm_for(
        {u: [slot_json(u, "claim", "support", thing="", needs_citation=False)]}
    )
    out = await find_slots(u, make_deps(idx, llm), free_settings())
    assert out[0].slots[0].route == []


async def test_route_capped_slots_are_empty(idx, fake_open):
    words = [f"gamma{i}" for i in range(12)]
    s = " ".join(words) + "."
    deps = make_deps(idx, llm_for({s: class_slots(words)}))
    out = await find_slots(s, deps, Settings(max_paid_claims=MAX_SLOTS_PER_SENTENCE))
    assert [r.route for r in out[0].slots[:6]] == [["search"]] * 6
    assert [r.route for r in out[0].slots[6:]] == [[]] * 6


async def test_route_described_work_fallback(idx, fake_open):
    s = "A recent study of production clusters found most jobs are short."
    slot = slot_json(
        "A recent study of production clusters",
        "described_work",
        "support",
        thing="study of production clusters",
        prop="study finding most jobs are short",
        form="support",
    )
    out = await find_slots(s, make_deps(idx, llm_for({s: [slot]})), free_settings())
    assert out[0].slots[0].route == ["lookup", "search"]


async def test_term_slot_with_no_lookup_hit_goes_to_open_search(idx, fake_open):
    s = "We build on Quuxfrob."
    slot = slot_json("Quuxfrob", "term", "use", thing="Quuxfrob", form="examples")
    out = await find_slots(s, make_deps(idx, llm_for({s: [slot]})), free_settings())
    r = out[0].slots[0]
    assert len(fake_open.calls) == 1
    assert fake_open.calls[0][0].form == "examples"  # keeps its own form
    assert r.status == "found" and r.route == ["lookup", "search"]


# --- escalation to the search agent ---------------------------------------------------


def _quux_llm():
    s = "We build on Quux for storage."
    return s, llm_for({s: [slot_json("Quux")]})


async def test_escalation_off_never_calls_the_agent(idx, monkeypatch):
    from citescout.pipeline import escalate as esc

    async def boom(*a, **kw):
        raise AssertionError("agent called")

    monkeypatch.setattr(esc, "run_slot_agent", boom)
    s, llm = _quux_llm()
    settings = free_settings()
    settings.slots.escalate = False
    out = await find_slots(s, make_deps(idx, llm), settings)
    r = out[0].slots[0]
    assert r.status == "none_found" and r.route == ["lookup"] and r.agent is None


async def test_escalation_on_runs_the_agent_on_an_unanswered_slot(idx, monkeypatch):
    from citescout.agent.slot_agent import AgentAnswer
    from citescout.pipeline import escalate as esc
    from citescout.slot_models import AgentUse

    calls = []

    async def fake(slot, sentence, *a, **kw):
        calls.append(slot.id)
        return AgentAnswer(nodes=[], why="", use=AgentUse(steps=1, stopped="give_up"))

    monkeypatch.setattr(esc, "run_slot_agent", fake)
    s, llm = _quux_llm()
    out = await find_slots(s, make_deps(idx, llm), free_settings())
    r = out[0].slots[0]
    assert len(calls) == 1 and r.route == ["lookup", "agent"]
    assert r.agent is not None and "the search agent found nothing better" in r.notes


# --- content check on found named results -------------------------------------------

SENT_C = "We store logs in Zorp."


def fit_llm(fits, slots=None):
    """Slot analysis returns the Zorp slot with a property; each content-check call
    pops the next fit (a str that is not a fit is returned as is)."""
    fits = list(fits)
    slots = slots or [slot_json("Zorp", prop="a log system")]

    def handler(system, user, schema):
        if schema is _Titles:
            return _Titles(titles=[])
        if schema is _SlotsResponse:
            return _SlotsResponse(slots=slots)
        nxt = fits.pop(0)
        return json.dumps({"fit": nxt, "why": "w"})

    llm = FakeLLM(handler)
    llm.remaining = fits
    return llm


def fit_calls(llm):
    return [c for c in llm.calls if c[2].__name__ == "_Fit"]


async def test_content_check_no_on_the_only_candidate_gives_check_needed(idx):
    llm = fit_llm(["no"])
    out = await find_slots(SENT_C, make_deps(idx, llm), free_settings())
    r = out[0].slots[0]
    assert r.status == "check_needed"  # never none_found: the candidate is kept
    assert [c.rec.paper.title for c in r.candidates] == [ZORP]
    assert r.candidates[0].identity == "unverified"
    assert r.candidates[0].rec.verdict == "partial"
    assert (
        "check: the paper found does not match what the sentence says about it"
        in r.notes
    )
    assert len(fit_calls(llm)) == 1


async def test_content_check_yes_is_found_without_the_property_note(idx):
    llm = fit_llm(["yes"])
    out = await find_slots(SENT_C, make_deps(idx, llm), free_settings())
    r = out[0].slots[0]
    assert r.status == "found" and r.candidates[0].identity == "verified"
    assert slot_run.PROPERTY_NOTE not in r.notes


async def test_content_check_unsure_or_unparseable_leaves_the_result(idx):
    for reply in ("unsure", "garbage"):
        llm = fit_llm([reply])
        out = await find_slots(SENT_C, make_deps(idx, llm), free_settings())
        r = out[0].slots[0]
        assert r.status == "found" and r.candidates[0].identity == "verified"
        assert slot_run.PROPERTY_NOTE in r.notes
        assert not any(n.startswith("check:") for n in r.notes)


async def test_content_check_not_called_without_property_or_llm_or_switch(idx):
    llm = fit_llm([], slots=[slot_json("Zorp")])
    out = await find_slots(SENT_C, make_deps(idx, llm), free_settings())
    assert out[0].slots[0].status == "found" and fit_calls(llm) == []
    llm = fit_llm(["no"])
    off = free_settings()
    off.slots.content_check = False
    out = await find_slots(SENT_C, make_deps(idx, llm), off)
    assert out[0].slots[0].status == "found" and fit_calls(llm) == []
    llm = fit_llm(["no"])
    deps = make_deps(idx, llm)
    slot = CiteSlot(
        id="s1", anchor_text="Zorp", span=(0, 4), attaches_to="name", role="use",
        thing="Zorp", property="a log system", form="single",
    )  # fmt: skip
    res = await slot_run._designated(
        slot, SENT_C, deps, free_settings(), None, slot_run._Guard(frozenset(), frozenset(), None),
        slot_run._CiteKeys(), False,
    )  # fmt: skip
    assert res.status == "found" and fit_calls(llm) == []


async def test_content_check_skips_a_candidate_from_the_drafts_context(idx):
    s = "We store logs in Chordstore."
    ctxi = FakeCtx([CitedFor("p:2", "Chordstore", None, False, 4)])
    llm = fit_llm(["no"], slots=[slot_json("Chordstore", prop="a file system")])
    out = await find_slots(s, make_deps(idx, llm, ctxi), free_settings())
    r = out[0].slots[0]
    assert r.status == "found" and fit_calls(llm) == []


@pytest.fixture
def idx2(tmp_path):
    db = connect(tmp_path / "s2.sqlite")
    _add(db, 1, ZORP, "We present Zorp, a log system.", "OSDI", "conference", 2020)
    _add(db, 2, "Zorp Lite: logs on phones", "We present Zorp Lite for phones.", "ATC", "conference", 2022)  # fmt: skip
    _add(db, 3, "Zorp Edge: logs at the edge", "We present Zorp Edge.", "ATC", "conference", 2023)  # fmt: skip
    db.commit()
    compute_scores(db)
    build_fts(db)
    db.close()
    i = LocalIndex(tmp_path / "s2.sqlite", None)
    yield i
    i.close()


async def test_second_verified_candidate_that_fits_moves_first(idx2, monkeypatch):
    from citescout.pipeline.things import ThingGroup, ThingResolution

    p1, p2 = idx2.get("p:1"), idx2.get("p:2")

    async def resolved(*a, **kw):
        return ThingResolution(
            groups=[
                ThingGroup(
                    papers=[p1, p2], nodes=["p:1", "p:2"], agreement=1, sources=["name"]
                )
            ],
            notes=[],
        )

    monkeypatch.setattr(slot_run, "resolve_thing", resolved)
    llm = fit_llm(["no", "yes"])
    out = await find_slots(SENT_C, make_deps(idx2, llm), free_settings())
    r = out[0].slots[0]
    assert r.status == "found"
    assert r.candidates[0].rec.paper.title == "Zorp Lite: logs on phones"
    assert r.candidates[0].identity == "verified"
    assert r.candidates[1].identity == "unverified"
    assert (
        "a paper with this name did not match the sentence and was moved down"
        in r.notes
    )
    assert not any(n.startswith("check:") for n in r.notes)
    assert len(fit_calls(llm)) == 2


async def test_content_check_stops_after_two_checks(idx2, monkeypatch):
    from citescout.pipeline.things import ThingGroup, ThingResolution

    p1, p2 = idx2.get("p:1"), idx2.get("p:2")

    async def resolved(*a, **kw):
        return ThingResolution(
            groups=[
                ThingGroup(
                    papers=[p1, p2], nodes=["p:1", "p:2"], agreement=1, sources=["name"]
                )
            ],
            notes=[],
        )

    monkeypatch.setattr(slot_run, "resolve_thing", resolved)
    llm = fit_llm(["no", "no"])
    out = await find_slots(SENT_C, make_deps(idx2, llm), free_settings())
    r = out[0].slots[0]
    assert r.status == "check_needed" and len(r.candidates) == 2
    assert len(fit_calls(llm)) == 2
    assert slot_run.MISMATCH_NOTE in r.notes


def _zorp_versions(monkeypatch, idx2, nodes):
    from citescout.pipeline.things import ThingGroup, ThingResolution

    papers = [idx2.get(n) for n in nodes]

    async def resolved(*a, **kw):
        return ThingResolution(
            groups=[
                ThingGroup(papers=papers, nodes=nodes, agreement=1, sources=["name"])
            ],
            notes=[],
        )

    monkeypatch.setattr(slot_run, "resolve_thing", resolved)


async def test_no_then_unsure_is_check_needed_with_the_mismatch_note(idx2, monkeypatch):
    _zorp_versions(monkeypatch, idx2, ["p:1", "p:2"])
    llm = fit_llm(["no", "unsure"])
    out = await find_slots(SENT_C, make_deps(idx2, llm), free_settings())
    r = out[0].slots[0]
    assert r.status == "check_needed" and len(r.candidates) == 2
    assert slot_run.MISMATCH_NOTE in r.notes
    assert r.candidates[0].identity == "verified"  # still verified, listed first
    assert r.candidates[1].identity == "unverified"  # the rejected one, last


async def test_no_then_the_limit_leaves_a_third_unchecked_check_needed(
    idx2, monkeypatch
):
    _zorp_versions(monkeypatch, idx2, ["p:1", "p:2", "p:3"])
    llm = fit_llm(["no", "no"])
    out = await find_slots(SENT_C, make_deps(idx2, llm), free_settings())
    r = out[0].slots[0]
    assert len(fit_calls(llm)) == 2
    assert r.status == "check_needed" and len(r.candidates) == 3
    assert slot_run.MISMATCH_NOTE in r.notes
    assert r.candidates[0].identity == "verified"


async def test_no_on_a_lone_candidate_is_check_needed(idx):
    llm = fit_llm(["no"])
    out = await find_slots(SENT_C, make_deps(idx, llm), free_settings())
    assert out[0].slots[0].status == "check_needed"


# --- tools and documentation (Wikidata / GitHub pages) -----------------------------


class FakeTools:
    def __init__(self, pages=()):
        self.pages, self.calls = list(pages), []

    async def find(self, name, kind):
        self.calls.append((name, kind))
        return list(self.pages)


def _tool_page():
    from citescout.slot_models import PageSuggestion

    return PageSuggestion(
        title="Nginx: web server",
        url="https://nginx.org/",
        raw_reference="Wikidata official website",
        times_cited=0,
        bibtex="@misc{nginxpage,\n  title = {Nginx},\n}",
    )


def _tool_deps(index, llm, tools):
    d = make_deps(index, llm)
    d.tools = tools
    return d


async def test_software_name_without_paper_ends_with_the_tool_page(idx, fake_open):
    s = "We serve requests with Nginx."
    llm = llm_for({s: [slot_json("Nginx", thing_kind="software")]})
    tools = FakeTools([_tool_page()])
    out = await find_slots(s, _tool_deps(idx, llm, tools), free_settings())
    r = out[0].slots[0]
    assert r.status == "needs_non_paper_source"
    assert [p.url for p in r.pages] == ["https://nginx.org/"]
    assert r.pages[0].times_cited == 0 and r.candidates == []
    assert "no paper introduces Nginx; a web page is usually cited" in r.notes
    assert tools.calls == [("Nginx", "software")]
    assert fake_open.calls == []


async def test_a_tool_no_curated_source_knows_gets_its_page_from_the_web_search(
    idx, fake_open
):
    from citescout.pipeline.auto import auto_pick
    from citescout.sources.pages import PageFinder
    from citescout.sources.websearch import WebResult

    class Web:
        name = "fake"

        def __init__(self, results):
            self.results, self.queries = results, []

        async def search(self, query, count=10, *, fresh=False):
            self.queries.append(query)
            return list(self.results)

    def run(results, pick):
        s = "We store checkpoints with Git LFS."
        llm = llm_for({s: [slot_json("Git LFS", thing_kind="software")]})
        web = Web(results)
        finder = PageFinder(
            FakeTools([]),  # Wikidata and GitHub know nothing
            web,
            FakeLLM(lambda system, user, schema: pick),
        )
        return s, web, find_slots(s, _tool_deps(idx, llm, finder), free_settings())

    mirror = WebResult(
        title="git-lfs(1) - Debian", url="https://manpages.debian.org/git-lfs.1"
    )
    repo = WebResult(
        title="Git Large File Storage", url="https://github.com/git-lfs/git-lfs#1"
    )
    _, web, out = run(
        [mirror, repo], '{"pick": 2, "exact": true, "why": "official repository"}'
    )
    r = (await out)[0].slots[0]
    assert web.queries == ["Git LFS official site"]  # the name, never the sentence
    assert r.status == "needs_non_paper_source"
    [p] = r.pages
    assert p.url == "https://github.com/git-lfs/git-lfs" and p.verified
    assert p.found_by == "web search" and "Accessed" not in p.bibtex
    assert auto_pick(r) == (["gitlfspage"], "tool page")  # one-click citing writes it

    # the model chooses a page that does not carry the name: shown, never written
    other = WebResult(title="Large files in Mercurial", url="https://hg.example/")
    _, _, out = run([other], '{"pick": 1, "exact": true}')
    r = (await out)[0].slots[0]
    assert [p.verified for p in r.pages] == [False] and auto_pick(r) == ([], "")

    # the model chooses none: no page, the spot goes on like any name without one
    _, _, out = run([mirror], '{"pick": null}')
    r = (await out)[0].slots[0]
    assert r.pages == [] and r.status != "needs_non_paper_source"


async def test_unknown_or_work_name_keeps_the_old_path_and_only_attaches_pages(
    idx, fake_open
):
    for kind in ("unknown", "work"):
        s = "We serve requests with Nginx."
        llm = llm_for({s: [slot_json("Nginx", thing_kind=kind)]})
        tools = FakeTools([_tool_page()])
        out = await find_slots(s, _tool_deps(idx, llm, tools), free_settings())
        r = out[0].slots[0]
        assert r.status == "none_found"  # as before the lookup existed
        assert [p.url for p in r.pages] == ["https://nginx.org/"]
        assert not any("no paper introduces" in n for n in r.notes)
        assert tools.calls == [("Nginx", kind)]


async def test_term_of_unknown_kind_still_gets_the_open_search(idx, fake_open):
    s = "We adopt copy-on-write snapshots."
    llm = llm_for({s: [slot_json("copy-on-write snapshots", "term")]})
    tools = FakeTools([])
    out = await find_slots(s, _tool_deps(idx, llm, tools), free_settings())
    assert out[0].slots[0].route == ["lookup", "search"] and tools.calls == []


async def test_no_page_found_keeps_the_old_outcome(idx, fake_open):
    s = "We serve requests with Nginx."
    llm = llm_for({s: [slot_json("Nginx", thing_kind="software")]})
    tools = FakeTools([])
    out = await find_slots(s, _tool_deps(idx, llm, tools), free_settings())
    r = out[0].slots[0]
    assert r.status == "none_found" and r.pages == []
    assert len(tools.calls) == 1


async def test_name_that_resolves_to_a_paper_never_calls_the_lookup(idx, fake_open):
    s = "We store logs in Zorp."
    llm = llm_for({s: [slot_json("Zorp", thing_kind="software")]})
    tools = FakeTools([_tool_page()])
    out = await find_slots(s, _tool_deps(idx, llm, tools), free_settings())
    r = out[0].slots[0]
    assert r.status == "found" and r.pages == []
    assert tools.calls == []


async def test_context_index_page_is_not_replaced_by_the_lookup(idx, fake_open):
    s = "We store logs in Zorp."
    ctxi = FakeCtx(
        [CitedFor(None, "Zorp project", "https://zorp.example.org", True, 9)]
    )
    llm = llm_for({s: [slot_json("Zorp", thing_kind="software")]})
    tools = FakeTools([_tool_page()])
    d = _tool_deps(idx, llm, tools)
    d.context_index = ctxi
    out = await find_slots(s, d, free_settings())
    r = out[0].slots[0]
    assert [p.url for p in r.pages] == ["https://zorp.example.org"]
    assert tools.calls == []


async def test_tools_disabled_makes_no_call(idx, fake_open):
    from citescout.config import ToolsConfig

    s = "We serve requests with Nginx."
    llm = llm_for({s: [slot_json("Nginx", thing_kind="software")]})
    tools = FakeTools([_tool_page()])
    out = await find_slots(
        s,
        _tool_deps(idx, llm, tools),
        free_settings(tools=ToolsConfig(enabled=False)),
    )
    assert out[0].slots[0].status == "none_found" and tools.calls == []


async def test_no_lookup_for_an_unnamed_class_or_without_llm_slot(idx, fake_open):
    s = "Log-structured stores batch writes."
    llm = llm_for(
        {s: [slot_json("Log-structured stores", "class", "example", thing="",
                       prop="a log-structured store", form="examples",
                       thing_kind="software")]}
    )  # fmt: skip
    tools = FakeTools([_tool_page()])
    await find_slots(s, _tool_deps(idx, llm, tools), free_settings())
    assert tools.calls == []


async def test_a_failing_lookup_never_loses_the_old_result(idx, fake_open):
    class Boom:
        async def find(self, name, kind):
            raise RuntimeError("down")

    s = "We serve requests with Nginx."
    llm = llm_for({s: [slot_json("Nginx", thing_kind="software")]})
    out = await find_slots(s, _tool_deps(idx, llm, Boom()), free_settings())
    assert out[0].slots[0].status == "none_found"


async def test_early_result_comes_before_the_agent_finishes(idx, monkeypatch):
    import asyncio as aio

    from citescout.agent.slot_agent import AgentAnswer
    from citescout.pipeline import escalate as esc
    from citescout.slot_models import AgentUse

    events = []

    async def slow_agent(slot, sentence, *a, **kw):
        events.append("agent start")
        await aio.sleep(0.1)
        events.append("agent end")
        return AgentAnswer(nodes=[], why="", use=AgentUse(steps=1, stopped="give_up"))

    monkeypatch.setattr(esc, "run_slot_agent", slow_agent)
    s, llm = _quux_llm()
    early = []

    def on_partial(parts):
        events.append("partial")
        early.append(parts)

    out = await find_slots(
        s, make_deps(idx, llm), free_settings(), on_partial=on_partial
    )
    assert events == ["partial", "agent start", "agent end"] or events.index(
        "partial"
    ) < events.index("agent end")
    assert len(early) == 1
    first = early[0][0].slots[0]
    assert first.refining is True and first.route == ["lookup"]
    final = out[0].slots[0]
    assert final.refining is False and final.route == ["lookup", "agent"]


async def test_no_early_result_when_nothing_escalates(idx, monkeypatch):
    s, llm = _quux_llm()
    settings = free_settings()
    settings.slots.escalate = False
    early = []
    await find_slots(s, make_deps(idx, llm), settings, on_partial=early.append)
    assert early == []


async def test_find_slots_records_its_spots_in_the_session(idx, monkeypatch, tmp_path):
    from citescout.pipeline import escalate as esc
    from citescout.pipeline.session_run import SessionRun
    from citescout.session import PaperSession, SessionStore

    async def no_agent(*a, **kw):
        raise AssertionError("not expected")

    monkeypatch.setattr(esc, "run_slot_agent", no_agent)
    settings = free_settings()
    settings.slots.escalate = False
    s, llm = _quux_llm()
    store = SessionStore(tmp_path)
    run = SessionRun(PaperSession(key="cd" * 16), store)
    await find_slots(s, make_deps(idx, llm), settings, session_run=run, section="Intro")
    back = store.open("cd" * 16)
    assert [(e.section, e.anchor, e.status) for e in back.events] == [
        ("Intro", "Quux", "none_found")
    ]
