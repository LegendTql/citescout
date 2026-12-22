from datetime import date

from citescout.config import Settings
from citescout.models import (
    ClaimResult,
    ClaimTrace,
    Paper,
    Recommendation,
    ScoreBreakdown,
)
from citescout.pipeline import open_slots
from citescout.pipeline.context import ProjectContext
from citescout.pipeline.open_slots import (
    find_open,
    open_query_text,
    words_before_spot,
)
from citescout.slot_models import CiteSlot

SENT = "Caches often use LRU eviction [X]."


def mk_slot(attaches_to="claim", form="support", prop="LRU is widely used", **kw):
    return CiteSlot(
        id="s1",
        anchor_text="[X]",
        span=(0, 3),
        attaches_to=attaches_to,
        role="support",
        property=prop,
        form=form,
        **kw,
    )


def rec(n, verdict="supports"):
    p = Paper(title=f"Paper {n}", year=2020, doi=f"10.1/{n}", abstract="a")
    sc = ScoreBreakdown(
        recency=0,
        venue_kind=0,
        ccf_tier=0,
        citations=0,
        local_citations=0,
        total=1.0,
    )
    return Recommendation(
        paper=p,
        cite_key=f"k{n}",
        bibtex="@misc{}",
        verdict=verdict,
        reason="r",
        evidence="e",
        depth="abstract",
        score=sc,
    )


class Fake:
    def __init__(self, recs, tokens=7):
        self.recs, self.tokens, self.calls = recs, tokens, []

    async def __call__(self, claim, deps, settings, published_before=None, *a, **kw):
        self.calls.append((claim, settings, published_before, a, kw))
        return ClaimResult(
            claim=claim,
            recommendations=self.recs,
            cite_command="",
            trace=ClaimTrace(llm_tokens=self.tokens),
        )


def patch(monkeypatch, recs):
    f = Fake(recs)
    monkeypatch.setattr(open_slots, "find_for_claim_local", f)
    return f


async def test_claim_text_is_property_and_kind_mapped(monkeypatch):
    f = patch(monkeypatch, [])
    prop = Settings(slots={"open_query": "property"})
    for att, kind in [
        ("class", "topic"),
        ("claim", "method"),
        ("fact", "fact"),
        ("described_work", "method"),
    ]:
        await find_open(mk_slot(att), SENT, None, prop)
        c = f.calls[-1][0]
        assert (c.id, c.text, c.kind) == ("s1", "LRU is widely used", kind)
    await find_open(mk_slot(prop=""), SENT, None, prop)
    assert f.calls[-1][0].text == SENT


async def test_k_is_need_max(monkeypatch):
    f = patch(monkeypatch, [])
    s = Settings()
    await find_open(mk_slot(form="exhaustive"), SENT, None, s)
    assert f.calls[-1][1].k == 10


async def test_confirmed_before_unconfirmed_and_bib_first(monkeypatch):
    recs = [rec(1, "partial"), rec(2), rec(3), rec(4, "partial")]
    patch(monkeypatch, recs)
    ctx = ProjectContext(
        entries={"mine": {"title": "Paper 3", "doi": "10.1/3"}, "m4": {"doi": "10.1/4"}}
    )
    r = await find_open(mk_slot(form="exhaustive"), SENT, None, Settings(), ctx)
    order = [c.rec.cite_key for c in r.candidates]
    assert order == ["k3", "k2", "k4", "k1"]
    assert [c.property_confirmed for c in r.candidates] == [True, True, False, False]
    assert r.candidates[0].existing_bib_key == "mine"
    assert r.candidates[1].existing_bib_key is None
    assert r.tokens == 7


async def test_fact_with_only_partial_is_needs_full_text(monkeypatch):
    patch(monkeypatch, [rec(1, "partial")])
    r = await find_open(mk_slot("fact", "single"), SENT, None, Settings())
    assert r.status == "needs_full_text"
    assert all(c.property_confirmed is False for c in r.candidates)
    assert "property not confirmed from the abstract" in r.notes


async def test_class_slot_with_partials_is_found_with_note(monkeypatch):
    patch(monkeypatch, [rec(1, "partial")])
    r = await find_open(mk_slot("class", "examples"), SENT, None, Settings())
    assert r.status == "found"
    assert "property not confirmed from the abstract" in r.notes


async def test_no_candidates_is_none_found(monkeypatch):
    patch(monkeypatch, [])
    r = await find_open(mk_slot(), SENT, None, Settings())
    assert r.status == "none_found" and r.candidates == []


async def test_truncates_to_open_k_and_notes_when_short(monkeypatch):
    patch(monkeypatch, [rec(i) for i in range(5)])
    r = await find_open(mk_slot(form="support"), SENT, None, Settings())
    assert len(r.candidates) == 5 and r.status == "found"  # open_k=5 > need_max=3
    assert not any("fewer" in n for n in r.notes)
    patch(monkeypatch, [rec(1)])
    r = await find_open(mk_slot(form="exhaustive"), SENT, None, Settings())
    assert "fewer than 3 found" in r.notes


async def test_exclusions_and_cutoff_are_passed_through(monkeypatch):
    f = patch(monkeypatch, [])
    cut = date(2020, 1, 1)
    await find_open(
        mk_slot(),
        SENT,
        None,
        Settings(),
        published_before=cut,
        cite_keys=None,
        exclude=frozenset({"n1"}),
        exclude_keys=frozenset({"doi:x"}),
    )
    _, _, pb, _, kw = f.calls[-1]
    assert pb == cut
    assert kw["exclude"] == frozenset({"n1"})
    assert kw["exclude_keys"] == frozenset({"doi:x"})
    assert "cite_keys" in kw


def test_open_query_text_variants():
    s = mk_slot()
    assert open_query_text(s, SENT, "sentence") == SENT
    assert open_query_text(s, SENT, "property") == "LRU is widely used"
    assert (
        open_query_text(s, SENT, "both") == f"{SENT}\nNeeds support: LRU is widely used"
    )
    empty = mk_slot(prop="")
    for how in ("sentence", "property", "both"):
        assert open_query_text(empty, SENT, how) == SENT


def test_list_item_query_is_its_own_anchor_and_property():
    s = mk_slot(attaches_to="class", form="examples", prop="work on disk stalls")
    s.anchor_text, s.list_item = "disk stalls", True
    for how in ("sentence", "property", "both"):
        assert open_query_text(s, SENT, how) == "disk stalls: work on disk stalls"
    s.property = ""  # nothing of its own to search with: the sentence
    assert open_query_text(s, SENT, "sentence") == SENT


async def test_find_open_uses_configured_query_text(monkeypatch):
    # by default an open spot is searched and judged on its property (what the
    # cited work must state), not the whole sentence
    f = patch(monkeypatch, [])
    await find_open(mk_slot(), SENT, None, Settings())
    assert f.calls[-1][0].text == "LRU is widely used"
    s = Settings(slots={"open_query": "sentence"})
    await find_open(mk_slot(), SENT, None, s)
    assert f.calls[-1][0].text == SENT


async def test_the_reason_fixes_the_judges_question(monkeypatch):
    # a category's member must describe the technique, a body of earlier work takes
    # any work on it; the claim analysis cannot turn either into another question
    f = patch(monkeypatch, [])
    await find_open(mk_slot(reason="category"), SENT, None, Settings())
    claim = f.calls[-1][0]
    assert (claim.kind, claim.fixed_kind) == ("method", True)
    await find_open(mk_slot(reason="prior_work"), SENT, None, Settings())
    claim = f.calls[-1][0]
    assert (claim.kind, claim.fixed_kind) == ("topic", True)
    await find_open(mk_slot(), SENT, None, Settings())  # an analysis without reasons
    assert f.calls[-1][0].fixed_kind is False


async def test_open_k_asked_and_kept_for_a_single_slot(monkeypatch):
    f = patch(monkeypatch, [rec(i) for i in range(8)])
    r = await find_open(
        mk_slot(form="single"), SENT, None, Settings(slots={"open_k": 5})
    )
    assert f.calls[-1][1].k == 5
    assert [c.rec.cite_key for c in r.candidates] == [f"k{i}" for i in range(5)]
    f = patch(
        monkeypatch, [rec(i, "partial" if i < 6 else "supports") for i in range(8)]
    )
    r = await find_open(
        mk_slot(form="single"), SENT, None, Settings(slots={"open_k": 5})
    )
    assert [c.rec.cite_key for c in r.candidates[:2]] == ["k6", "k7"]
    assert len(r.candidates) == 5


def _spot(sentence, anchor, **kw):
    i = sentence.index(anchor)
    return CiteSlot(
        id="s1",
        anchor_text=anchor,
        span=(i, i + len(anchor)),
        attaches_to="claim",
        role="support",
        property="p",
        form="support",
        **kw,
    )


def test_words_before_spot():
    sent = (
        "One two three four five six seven eight nine ten eleven twelve [X] and more."
    )
    assert words_before_spot(_spot(sent, "twelve"), sent) == (
        "five six seven eight nine ten eleven twelve"
    )
    assert words_before_spot(_spot(sent, "twelve"), sent, n=2) == "eleven twelve"
    whole = "Caches often use LRU eviction in many production systems today."
    slot = CiteSlot(
        id="s",
        anchor_text=whole,
        span=(0, len(whole)),
        attaches_to="claim",
        role="support",
        property="p",
        form="support",
    )
    assert (
        words_before_spot(slot, whole)
        == "use LRU eviction in many production systems today"
    )
    short = "Few words here."
    slot = CiteSlot(
        id="s",
        anchor_text="here",
        span=(0, 14),
        attaches_to="claim",
        role="support",
        property="p",
        form="support",
    )
    assert words_before_spot(slot, short) == "Few words here"
    for bad in ((0, 0), (5, 900), (-3, -1), (4, 2)):
        slot = CiteSlot(
            id="s",
            anchor_text="x",
            span=bad,
            attaches_to="claim",
            role="support",
            property="p",
            form="support",
        )
        assert words_before_spot(slot, "Whole sentence stays here.") == (
            "Whole sentence stays here"
        )
    assert words_before_spot(slot, " . ") == ""


async def test_find_open_passes_words_before_spot(monkeypatch):
    f = patch(monkeypatch, [])
    sent = "Kernel bypass networking is widely used in fast RDMA operations [X] today."
    await find_open(_spot(sent, "operations"), sent, None, Settings())
    assert f.calls[0][4]["cited_like_extra"] == [
        "networking is widely used in fast RDMA operations"
    ]


async def test_default_open_k_is_ten_and_twelve_hits_give_ten(monkeypatch):
    assert Settings().slots.open_k == 10
    f = patch(monkeypatch, [rec(i) for i in range(12)])
    r = await find_open(mk_slot(form="single"), SENT, None, Settings())
    assert f.calls[-1][1].k == 10
    assert [c.rec.cite_key for c in r.candidates] == [f"k{i}" for i in range(10)]


def test_vector_context_title_and_section():
    from citescout.pipeline.open_slots import query_section, query_title, vector_context

    s = Settings()
    s.slots.query_context = True
    ctx = ProjectContext(title="Atlas: Fast Things.")
    t = query_section.set("Background")
    try:
        assert vector_context(ctx, s) == "Atlas: Fast Things. Background:"
        assert vector_context(None, s) == "Background:"
        tt = query_title.set("Eval Paper")
        assert vector_context(None, s) == "Eval Paper. Background:"
        assert vector_context(ctx, s) == "Atlas: Fast Things. Background:"  # ctx wins
        query_title.reset(tt)
        off = Settings()
        off.slots.query_context = False
        assert vector_context(ctx, off) == ""
    finally:
        query_section.reset(t)
    assert vector_context(None, s) == ""


async def test_toolbox_prefixes_only_the_vector_query(tiny_index):
    from fakes import FakeEmbedder

    from citescout.agent.tools import Toolbox

    emb = FakeEmbedder()
    tools = Toolbox(tiny_index, emb, [], vector_context="Atlas. Background:")
    await tools.search_index("page cache eviction", 5)
    assert emb.query_calls == [["Atlas. Background: page cache eviction"]]
    plain = FakeEmbedder()
    await Toolbox(tiny_index, plain, []).search_index("page cache eviction", 5)
    assert plain.query_calls == [["page cache eviction"]]


async def test_find_slots_sets_and_resets_the_section():
    from citescout.pipeline import slot_run
    from citescout.pipeline.open_slots import query_section, query_title

    seen = []

    async def fake(text, deps, settings, **kw):
        seen.append((query_section.get(), query_title.get(), sorted(kw)))
        return []

    real = slot_run._find_slots
    slot_run._find_slots = fake
    try:
        await slot_run.find_slots(
            "x", None, Settings(), section="Intro", doc_title="T", memory=None
        )
    finally:
        slot_run._find_slots = real
    assert seen == [("Intro", "T", ["memory"])]
    assert query_section.get() == "" and query_title.get() == ""
