from fakes import FakeLLM

from citescout.llm import LLMOutputError
from citescout.pipeline.slots import (
    FixedCite,
    _SlotItem,
    _SlotsResponse,
    analyze_slots,
    is_designated,
    whole_sentence_slot,
)
from citescout.slot_models import FORM_COUNTS, REASON_SHAPE, CiteSlot

SENT = "In-memory caches such as Memcached and CacheLib serve most reads."
SENT2 = "Eviction policies such as LRU-K and ARC adapt to scan-heavy workloads."
FIXED = [
    FixedCite("lru93", "The LRU-K page replacement algorithm"),
    FixedCite("arc03", "ARC"),
]


def item(anchor, **kw):
    d = {"attaches_to": "name", "role": "example", "form": "single", "thing": "", **kw}
    return _SlotItem(anchor_text=anchor, **d)


def llm_with(*items):
    return FakeLLM(
        lambda s, u, sch: _SlotsResponse(
            slots=[i if isinstance(i, dict) else i.model_dump() for i in items]
        )
    )


def raising(s, u, sch):
    raise LLMOutputError("bad")


def test_designated_rule():
    assert is_designated("name", "example") and is_designated("class", "baseline")
    assert not is_designated("class", "example") and not is_designated(
        "fact", "support"
    )


def test_form_counts():
    s = CiteSlot(
        id="s1",
        anchor_text="x",
        span=(0, 1),
        attaches_to="class",
        role="example",
        form="examples",
    )
    # examples: 2-5, written up to 3 outside the introduction and related work, 2 for
    # an item of a list, 7 in a wide section; a body of earlier work keeps 5
    assert (s.need_min, s.need_max) == (2, 3)
    s.list_item = True
    assert s.need_max == 2
    s.list_item, s.reason = False, "prior_work"
    assert s.need_max == 5
    s.wide = True
    assert s.need_max == 7
    s.list_item = True  # an item of a list keeps 2 in the introduction too
    assert s.need_max == 2
    s.list_item = False
    assert FORM_COUNTS == {
        "single": (1, 1),
        "examples": (2, 5),
        "exhaustive": (3, 10),
        "support": (1, 3),
    }
    d = s.model_dump()
    assert d["designated"] is False and d["need_min"] == 2 and d["need_max"] == 7


async def test_analyze_two_named_slots():
    llm = llm_with(
        item("Memcached", thing="Memcached"), item("CacheLib", thing="CacheLib")
    )
    slots = await analyze_slots(SENT, llm)
    assert [s.thing for s in slots] == ["Memcached", "CacheLib"]
    assert all(s.designated for s in slots)
    assert all(SENT[s.span[0] : s.span[1]] == s.anchor_text for s in slots)
    assert [s.id for s in slots] == ["s1", "s2"]


async def test_anchor_matches_case_and_whitespace_insensitively():
    (s,) = await analyze_slots(SENT, llm_with(item("memcached", thing="Memcached")))
    assert s.anchor_text == "Memcached"


async def test_anchor_not_in_sentence_falls_back_to_whole_sentence():
    # only the span falls back; the analysis (a name slot) is kept (final review I1)
    (s,) = await analyze_slots("Caches matter.", llm_with(item("buffer pools")))
    assert s.anchor_text == "Caches matter." and s.span == (0, 14)
    assert s.attaches_to == "name" and s.thing == "buffer pools" and s.designated


async def test_malformed_output_gives_one_open_slot():
    (s,) = await analyze_slots("Caches matter.", FakeLLM(raising))
    assert s.attaches_to == "claim" and s.form == "support"
    assert s.property == "Caches matter."


async def test_empty_slot_list_means_none_needed():
    (s,) = await analyze_slots("We now describe our design.", llm_with())
    assert s.needs_citation is False


async def test_fixed_cites_are_all_described():
    llm = llm_with(
        item("LRU-K", thing="LRU-K", fixed_key="lru93"),
        item("ARC", thing="ARC", fixed_key="bogus"),
    )
    slots = await analyze_slots(SENT2, llm, fixed=FIXED)
    assert sorted(s.fixed_key for s in slots if s.fixed_key) == ["arc03", "lru93"]
    assert len(slots) == 3  # bogus key cleared; arc03 gets a whole-sentence slot
    assert [s.id for s in slots] == ["s1", "s2", "s3"]


async def test_fixed_key_used_once():
    llm = llm_with(item("LRU-K", fixed_key="lru93"), item("ARC", fixed_key="lru93"))
    slots = await analyze_slots(SENT2, llm, fixed=FIXED[:1])
    assert [s.fixed_key for s in slots] == ["lru93", None]


async def test_thing_required_for_designated():
    (s,) = await analyze_slots(SENT, llm_with(item("Memcached", thing="")))
    assert s.thing == "Memcached"


def test_whole_sentence_slot():
    s = whole_sentence_slot("Hi there.", "s4")
    assert s.id == "s4" and s.form == "support" and s.property == "Hi there."


async def test_context_reaches_prompt():
    llm = llm_with(item("Memcached"))
    await analyze_slots(SENT, llm, previous="PREV", following="NEXT")
    assert "PREV" in llm.calls[0][1] and "NEXT" in llm.calls[0][1]


async def test_non_ascii_spans():
    sent = "Größe zählt: Memcached skaliert gut — CacheLib auch."
    slots = await analyze_slots(sent, llm_with(item("CacheLib"), item("Memcached")))
    assert all(sent[s.span[0] : s.span[1]] == s.anchor_text for s in slots)
    assert [s.anchor_text for s in slots] == ["CacheLib", "Memcached"]


async def test_repeated_anchor_gets_distinct_spans():
    sent = "LRU helps here, and LRU hurts there."
    slots = await analyze_slots(sent, llm_with(item("LRU"), item("LRU"), item("LRU")))
    assert [s.span for s in slots] == [(0, 3), (20, 23), (20, 23)]


async def test_anchor_respects_word_boundaries():
    sent = "Research on ARC is old."
    (s,) = await analyze_slots(sent, llm_with(item("ARC")))
    assert sent[s.span[0] : s.span[1]] == "ARC" and s.span[0] == 12


async def test_fixed_with_llm_failure_gives_one_slot_per_key():
    slots = await analyze_slots(SENT2, FakeLLM(raising), fixed=FIXED)
    assert [s.fixed_key for s in slots] == ["lru93", "arc03"]


async def test_anchor_fallback_keeps_fixed_key():
    llm = llm_with(item("nonexistent", fixed_key="lru93"))
    slots = await analyze_slots(SENT2, llm, fixed=FIXED[:1])
    assert len(slots) == 1 and slots[0].fixed_key == "lru93"
    assert slots[0].span == (0, len(SENT2))


async def test_one_bad_item_drops_only_itself():
    bad = {
        "anchor_text": "ARC",
        "attaches_to": "bogus",
        "role": "use",
        "form": "single",
    }
    slots = await analyze_slots(SENT2, llm_with(item("LRU-K"), bad, item("ARC")))
    assert [s.anchor_text for s in slots] == ["LRU-K", "ARC"]


async def test_bad_item_with_fixed_key_gets_whole_sentence_slot():
    bad = {
        "anchor_text": "ARC",
        "attaches_to": "bogus",
        "role": "use",
        "form": "single",
        "fixed_key": "arc03",
    }
    slots = await analyze_slots(
        SENT2, llm_with(item("LRU-K", fixed_key="lru93"), bad), fixed=FIXED
    )
    assert {s.fixed_key for s in slots} == {"lru93", "arc03"}


# --- cite_at (T1) ---------------------------------------------------------------------

CITE_SENT = (
    "Given the end-to-end argument, we believe that applications should handle "
    "user data corruption."
)


async def test_cite_at_marks_the_spot_and_keeps_spans_in_the_original():
    at = CITE_SENT.index(".", len("Given the end-to-end argument"))
    seen = []

    def handler(s, u, sch):
        seen.append((s, u))
        return _SlotsResponse(
            slots=[
                {
                    "anchor_text": "end-to-end argument",
                    "attaches_to": "term",
                    "role": "support",
                    "thing": "end-to-end argument",
                    "property": "the end-to-end argument",
                    "form": "single",
                    "needs_citation": False,  # the model is overruled at [CITE]
                    "at_cite": True,
                }
            ]
        )

    out = await analyze_slots(CITE_SENT, FakeLLM(handler), cite_at=at)
    _system, user = seen[0]
    assert "corruption [CITE]." in user and "[CITE]" not in CITE_SENT
    assert "a citation is required at [CITE]" in user
    assert "not only the words right before it" in user
    (s,) = out
    assert s.needs_citation and s.at_cite and s.attaches_to == "term"
    assert s.anchor_text == "end-to-end argument"
    assert CITE_SENT[s.span[0] : s.span[1]] == "end-to-end argument"


async def test_cite_at_placeholder_never_leaks_into_spans_or_anchors():
    at = len(CITE_SENT) - 1
    llm = llm_with(
        {
            "anchor_text": "user data corruption [CITE]",
            "attaches_to": "claim",
            "role": "support",
            "form": "support",
            "thing": "data [CITE]",
            "property": "corruption [CITE]",
            "at_cite": True,
        },
        {
            "anchor_text": "[CITE]",
            "attaches_to": "claim",
            "role": "support",
            "form": "support",
        },
    )
    out = await analyze_slots(CITE_SENT, llm, cite_at=at)
    for s in out:
        assert "[CITE]" not in s.anchor_text + s.thing + s.property
        assert 0 <= s.span[0] <= s.span[1] <= len(CITE_SENT)
    assert out[0].anchor_text == "user data corruption"
    assert CITE_SENT[out[0].span[0] : out[0].span[1]] == "user data corruption"


async def test_cite_at_without_at_cite_forces_the_nearest_slot():
    s = "Alpha is fast, and Beta is slow."
    at = s.index("Beta") + 4
    llm = llm_with(
        item("Alpha", needs_citation=False), item("Beta", needs_citation=False)
    )
    out = await analyze_slots(s, llm, cite_at=at)
    assert [x.needs_citation for x in out] == [False, True]
    assert [x.at_cite for x in out] == [False, True]


async def test_cite_at_with_no_slots_gives_a_needed_whole_sentence_slot():
    out = await analyze_slots("We do things.", llm_with(), cite_at=5)
    assert len(out) == 1 and out[0].needs_citation and out[0].at_cite


async def test_cite_at_none_sends_the_sentence_unchanged():
    seen = []

    def handler(s, u, sch):
        seen.append(u)
        return _SlotsResponse(slots=[])

    await analyze_slots(SENT, FakeLLM(handler))
    assert "[CITE]" not in seen[0]


async def test_own_artifact_flag_is_read_from_the_response_and_defaults_false():
    out = await analyze_slots(
        "We evaluate on an in-house simulator, comparable to public datasets.",
        llm_with(
            item("an in-house simulator", attaches_to="class", role="use",
                 own_artifact=True),
            item("public datasets", attaches_to="class", role="compare"),
        ),
    )  # fmt: skip
    assert [s.own_artifact for s in out] == [True, False]


def test_prompt_explains_own_artifact_with_both_examples():
    from citescout.pipeline.slots import SLOTS_SYSTEM

    assert "own_artifact" in SLOTS_SYSTEM
    assert "We evaluate on an in-house simulator" in SLOTS_SYSTEM
    assert "long-context datasets [CITE]" in SLOTS_SYSTEM


async def test_thing_kind_is_read_from_the_response_and_defaults_unknown():
    out = await analyze_slots(
        "We build on RocksDB and follow Raft.",
        llm_with(
            item("RocksDB", thing_kind="software"),
            item("Raft"),
            {**item("Raft").model_dump(), "thing_kind": "gizmo"},  # bad value
        ),
    )
    assert [s.thing_kind for s in out] == ["software", "unknown", "unknown"]


def test_prompt_explains_thing_kind_with_both_examples():
    from citescout.pipeline.slots import SLOTS_SYSTEM

    assert "thing_kind" in SLOTS_SYSTEM
    assert "We build on RocksDB" in SLOTS_SYSTEM
    assert "the Kconfig language documentation" in SLOTS_SYSTEM
    assert "own_artifact" in SLOTS_SYSTEM and "\\sysname employs LLMs" in SLOTS_SYSTEM


async def test_attributes_is_read_from_the_response_and_defaults_true():
    out = await analyze_slots(
        "Ours beats RocksDB, which bounds read amplification with leveled compaction.",
        llm_with(item("RocksDB", attributes=False), item("leveled compaction")),
    )
    assert [s.attributes for s in out] == [False, True]


async def test_the_section_is_sent_as_context():
    seen = []

    def handler(s, u, sch):
        seen.append(u)
        return _SlotsResponse(slots=[])

    await analyze_slots(SENT, FakeLLM(handler), section="evaluation")
    await analyze_slots(SENT, FakeLLM(handler))
    assert "Section (context only): evaluation" in seen[0]
    assert "Section" not in seen[1]


def test_prompt_says_what_a_citation_is_for():
    from citescout.pipeline.slots import SLOTS_SYSTEM

    # one question, a gate for the paper's own content, and one reason per slot
    assert "what in this sentence comes from outside this paper?" in SLOTS_SYSTEM
    assert "comes from the cited work" in SLOTS_SYSTEM
    assert (
        '"The rest of this section surveys prior work on congestion control."\n'
        '{"slots": []}' in SLOTS_SYSTEM
    )
    assert "two shortcomings of current schedulers:" in SLOTS_SYSTEM
    assert "no earlier system, to our knowledge, does" in SLOTS_SYSTEM
    assert "X saturates at 40 Gb/s" in SLOTS_SYSTEM
    for reason in REASON_SHAPE:
        assert f'"{reason}"' in SLOTS_SYSTEM
    # a mention in the paper's own result keeps its slot, marked as describing nothing
    assert '"describes": false}]}' in SLOTS_SYSTEM
    # a model family named in the paper's own setup is a name
    assert "Our corpus holds 900 models derived from Falcon" in SLOTS_SYSTEM


async def test_the_reason_fixes_the_shape_of_a_slot():
    sent = "Prior work on tiering keeps hot rows in memory, unlike WiscKey."
    out = await analyze_slots(
        sent,
        llm_with(
            {"anchor_text": "Prior work on tiering", "reason": "prior_work",
             "property": "work on tiering", "refers_to": ["Pegasus", " ", 3]},
            {"anchor_text": "WiscKey", "reason": "name", "role": "compare",
             "describes": False, "refers_to": ["ignored"]},
            {"anchor_text": "hot rows", "reason": "gizmo"},  # an unknown reason
            {"anchor_text": "memory"},  # neither a reason nor attaches_to/form
        ),
    )  # fmt: skip
    work, name = out
    assert (work.attaches_to, work.form, work.role) == (
        "class",
        "examples",
        "background",
    )
    assert (work.reason, work.refers_to) == ("prior_work", ["Pegasus"])
    assert (name.attaches_to, name.form, name.role) == ("name", "single", "compare")
    assert name.attributes is False and name.refers_to == [] and name.thing == "WiscKey"


async def test_the_paragraph_replaces_the_neighbouring_sentences():
    seen = []

    def handler(s, u, sch):
        seen.append(u)
        return _SlotsResponse(slots=[])

    await analyze_slots(
        SENT, FakeLLM(handler), previous="Before.", following="After.",
        paragraph="Before. " + SENT + " After.",
    )  # fmt: skip
    await analyze_slots(SENT, FakeLLM(handler), previous="Before.")
    assert "Paragraph (context only): Before." in seen[0]
    assert "Previous sentence" not in seen[0]
    assert "Previous sentence (context only): Before." in seen[1]


def test_prompt_splits_enumerated_classes_and_examples_of_problems():
    from citescout.pipeline.slots import SLOTS_SYSTEM

    # a numbered or comma list of approaches/layers: one slot per item
    assert "We consider two designs: (1) log-structured stores" in SLOTS_SYSTEM
    assert "one slot per" in SLOTS_SYSTEM
    # a general statement whose examples are concrete problems is one claim; a list of
    # common vocabulary or an inventory gets nothing
    assert "Failures such as disk stalls, NIC flaps, or memory leaks" in SLOTS_SYSTEM
    assert 'is ONE "claim"' in SLOTS_SYSTEM
    assert "A list of common \\\ntechnical vocabulary" in SLOTS_SYSTEM or (
        "technical vocabulary or an inventory gets no slots" in SLOTS_SYSTEM
    )


async def test_several_open_slots_are_list_items_searched_on_their_own():
    sent = "Failures such as disk stalls or NIC flaps slow recovery in RocksDB."
    cls = {"attaches_to": "class", "form": "examples"}
    out = await analyze_slots(
        sent,
        llm_with(
            item("disk stalls", property="work on disk stalls", **cls),
            item("NIC flaps", property="work on NIC flaps", **cls),
            item("RocksDB", thing="RocksDB"),  # named: looked up, never a list item
        ),
    )
    assert [s.list_item for s in out] == [True, True, False]


async def test_a_single_open_slot_keeps_the_sentence_query():
    out = await analyze_slots(
        "Log-structured file systems reduce write amplification.",
        llm_with(
            item("Log-structured file systems", attaches_to="class", form="examples")
        ),
    )
    assert [s.list_item for s in out] == [False]


async def test_a_spot_on_one_of_the_papers_own_names_is_never_searched():
    from fakes import FakeLLM

    from citescout.pipeline.slots import analyze_slots

    reply = (
        '{"slots": [{"anchor_text": "TensorSketch", "attaches_to": "name", "role": '
        '"use", "thing": "TensorSketch", "property": "p", "form": "single", '
        '"needs_citation": true}, {"anchor_text": "CountSketch", "attaches_to": '
        '"name", "role": "use", "thing": "CountSketch", "property": "q", "form": '
        '"single", "needs_citation": true}]}'
    )
    sent = "TensorSketch is a compact CountSketch-based fingerprint."
    slots = await analyze_slots(
        sent,
        FakeLLM(lambda *_: reply),
        own_names=["TensorDex", "TensorSketch", "\\tensorsketch"],
    )
    assert [(s.anchor_text, s.needs_citation, s.own_artifact) for s in slots] == [
        ("TensorSketch", False, True),
        ("CountSketch", True, False),
    ]


async def test_a_table_keeps_only_the_names_of_what_it_shows():
    # the docs/research/2026-12-23 study: captions and tables cite a named dataset,
    # baseline or technique shown, never a claim
    table = "Method & Throughput RocksDB & 120 LevelDB & 80"
    seen = []

    def handler(system, user, schema):
        seen.append(user)
        return _SlotsResponse(
            slots=[
                {"anchor_text": "RocksDB", "reason": "name", "thing": "RocksDB"},
                {"anchor_text": "Throughput", "reason": "claim"},
                {"anchor_text": "LevelDB", "reason": "name", "thing": "LevelDB"},
            ]
        )

    slots = await analyze_slots(table, FakeLLM(handler), part="table")
    assert [s.thing for s in slots] == ["RocksDB", "LevelDB"]
    assert seen[0].startswith("Part: table")
    # running prose keeps every slot and says nothing of a part
    prose = await analyze_slots(table, FakeLLM(handler))
    assert len(prose) == 3 and not any("Part:" in u for u in seen[1:])


def test_a_wide_spot_asks_for_up_to_seven_works():
    s = CiteSlot(
        id="s1", anchor_text="x", span=(0, 1), attaches_to="class", role="example",
        form="examples", reason="category", wide=True,
    )  # fmt: skip
    assert s.need_max == 7
    claim = s.model_copy(update={"form": "support"})
    assert claim.need_max == 3  # only examples get more


def test_prompt_keeps_techniques_contrasts_and_known_mechanisms_apart():
    from citescout.pipeline.slots import SLOTS_SYSTEM

    flat = " ".join(SLOTS_SYSTEM.replace("\\\n", " ").split())
    # an abbreviation of one technique is a technique, also among baselines
    assert "the abbreviation of one technique" in flat
    assert "never a category whose works are its later variants" in flat
    # the group the paper's own design is set against gets nothing
    assert '"whereas", "while", "rather than" or "instead of"' in flat
    # how a well-known mechanism behaves gets nothing, also as a premise
    assert (
        "A statement of how a well-known mechanism works or behaves gets none" in flat
    )
    assert "We compare against three alternative placement policies" in flat
