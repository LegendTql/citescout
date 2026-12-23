import pytest

from citescout.models import Paper, Recommendation, ScoreBreakdown
from citescout.pipeline.auto import (
    auto_nodes,
    auto_pick,
    mark_auto,
    page_key,
    paper_pool,
)
from citescout.slot_models import CiteSlot, PageSuggestion, SlotCandidate, SlotResult

ZERO = ScoreBreakdown(
    recency=0, venue_kind=0, ccf_tier=0, citations=0, local_citations=0, total=0
)


def slot(attaches_to="class", form="examples", role="background"):
    return CiteSlot(
        id="s1",
        anchor_text="x",
        span=(0, 1),
        attaches_to=attaches_to,
        role=role,
        form=form,
    )


def cand(key, verdict="supports", identity=None, confirmed=None, bib=None, node=None):
    rec = Recommendation(
        paper=Paper(title=f"T {key}", year=2020, index_id=node),
        cite_key=key,
        bibtex="@x{}",
        verdict=verdict,
        reason="",
        evidence="",
        depth="abstract",
        score=ZERO,
    )
    return SlotCandidate(
        rec=rec, identity=identity, property_confirmed=confirmed, existing_bib_key=bib
    )


def res(status="found", cands=(), **kw):
    return SlotResult(
        slot=kw.pop("slot", slot()), status=status, candidates=list(cands), **kw
    )


def test_off_and_refining_choose_nothing():
    r = res(cands=[cand("a")])
    assert auto_pick(r, False) == ([], "")
    assert auto_pick(res(cands=[cand("a")], refining=True)) == ([], "")


def test_a_key_already_in_the_bib_is_certain():
    r = res("reuse_existing", [cand("new", bib="mine")], existing_key="mine")
    assert auto_pick(r) == (["mine"], "certain")


def test_a_named_thing_is_written_only_when_the_judge_chose_its_paper():
    name = slot("name", "single", "use")

    def chosen(key, origin, **kw):
        c = cand(key, identity="verified", **kw)
        c.origin = origin
        return c

    ok = res(cands=[chosen("raft", True), cand("other")], slot=name)
    assert auto_pick(ok) == (["raft"], "certain")
    for bad in (
        chosen("raft", None),  # verified in code only: the name is in its title
        chosen("raft", False),  # the judge looked at it and said no
        chosen("raft", True, confirmed=False),
    ):
        assert auto_pick(res(cands=[bad], slot=name)) == ([], "")
    # a `check_needed` result is never written, whatever its candidates say
    assert auto_pick(res("check_needed", [chosen("raft", True)], slot=name)) == ([], "")


def test_with_the_origin_check_off_a_verified_identity_is_enough():
    name = slot("name", "single", "use")
    ok = res(cands=[cand("raft", identity="verified"), cand("other")], slot=name)
    assert auto_pick(ok, origin=False) == (["raft"], "certain")
    assert mark_auto(ok, True, False).auto_keys == ["raft"]
    for bad in (
        cand("raft", identity="unverified"),
        cand("raft"),
        cand("raft", identity="verified", confirmed=False),
    ):
        assert auto_pick(res(cands=[bad], slot=name), origin=False) == ([], "")


def test_an_open_claim_gets_every_paper_rated_as_supporting():
    r = res(
        cands=[cand("a"), cand("b", verdict="partial"), cand("c"), cand("d"), cand("e")]
    )
    # the supporting ones, up to what the spot asks for: 3 examples of a class outside
    # the introduction and related work
    assert auto_pick(r) == (["a", "c", "d"], "likely")
    wide = res(cands=r.candidates, slot=slot())
    wide.slot.wide = True
    assert auto_pick(wide) == (["a", "c", "d", "e"], "likely")  # every supporting one
    # at most what the spot asks for: 3 examples of a class (7 in a wide section), 3
    # for a claim that needs support; "all well-known ones" stops at the limit of 7
    many = res(cands=[cand(f"k{i}") for i in range(14)])
    assert auto_pick(many) == ([f"k{i}" for i in range(3)], "likely")
    claim = res(
        cands=[cand(f"k{i}") for i in range(14)],
        slot=slot("claim", "support", "support"),
    )
    assert auto_pick(claim) == (["k0", "k1", "k2"], "likely")
    every = res(
        cands=[cand(f"k{i}") for i in range(14)], slot=slot("class", "exhaustive")
    )
    assert auto_pick(every) == ([f"k{i}" for i in range(7)], "likely")
    # a class named through its role ("prior systems", compared with) is an open
    # claim too: the judge's "supports" writes it, no identity is asked for
    role = res(
        cands=[cand("a"), cand("b", verdict="partial")],
        slot=slot("class", "examples", "compare"),
    )
    assert auto_pick(role) == (["a"], "likely")
    assert auto_pick(res(cands=[cand("b", verdict="partial")])) == ([], "")
    assert auto_pick(res(cands=[cand("a", confirmed=False)])) == ([], "")
    assert auto_pick(res(cands=[cand("a", bib="mine")])) == (["mine"], "likely")


@pytest.mark.parametrize(
    "status",
    [
        "check_needed",
        "needs_full_text",
        "none_found",
        "author_must_supply",
        "none_needed",
    ],
)
def test_uncertain_results_are_never_chosen(status):
    assert auto_pick(res(status, [cand("a", identity="verified")]), True) == (
        [],
        "",
    )


def test_a_tool_page_is_chosen():
    page = PageSuggestion(
        title="Git LFS",
        url="https://git-lfs.com",
        raw_reference="",
        times_cited=0,
        bibtex="@misc{gitlfs,\n  title = {Git LFS},\n  howpublished = {\\url{https://git-lfs.com}}\n}",
    )
    assert page_key(page) == "gitlfs"
    r = res("needs_non_paper_source", pages=[page])
    assert auto_pick(r) == (["gitlfs"], "tool page")


def test_mark_auto_and_the_index_papers_of_the_choice():
    r = mark_auto(
        res(
            cands=[
                cand("a", node=5),
                cand("b", node=None),
                cand("c", verdict="partial", node=7),
            ]
        ),
        True,
    )
    assert r.auto_keys == ["a", "b"] and r.auto_reason == "likely"
    assert auto_nodes(r) == [("p:5", "a", "T a")]


def test_a_web_search_page_is_written_only_when_it_was_confirmed():
    def page(verified):
        return PageSuggestion(
            title="Git LFS",
            url="https://git-lfs.com",
            raw_reference="web search: official site",
            times_cited=0,
            bibtex="@misc{gitlfspage,\n  title = {Git LFS}\n}",
            found_by="web search",
            verified=verified,
        )

    assert auto_pick(res("needs_non_paper_source", pages=[page(True)])) == (
        ["gitlfspage"],
        "tool page",
    )
    # nothing confirmed it: the author decides, one-click citing writes nothing
    assert auto_pick(res("needs_non_paper_source", pages=[page(False)])) == ([], "")


def _picked(reason, keys):
    r = res(cands=[cand(k) for k in keys])
    r.auto_keys, r.auto_reason = list(keys), reason
    return r


def test_a_sentence_keeps_named_things_first_then_claims_rank_by_rank():
    from citescout.pipeline.auto import MAX_PER_SENTENCE, sentence_picks

    assert MAX_PER_SENTENCE == 15
    a = _picked("likely", [f"a{i}" for i in range(7)])
    name = _picked("certain", ["raft"])
    b = _picked("likely", [f"b{i}" for i in range(7)])
    page = _picked("tool page", ["etcdpage"])
    keep, cut = sentence_picks([a, name, b, page], 15)
    assert keep[id(name)] == ["raft"] and keep[id(page)] == ["etcdpage"]
    # 13 left for the two claims: rank by rank, so 7 and 6
    assert keep[id(a)] == [f"a{i}" for i in range(7)]
    assert keep[id(b)] == [f"b{i}" for i in range(6)]
    assert [(r is b, keys) for r, keys in cut] == [(True, ["b6"])]


def test_a_sentence_with_little_room_and_shared_keys():
    from citescout.pipeline.auto import sentence_picks

    a = _picked("likely", ["x", "a1", "a2"])
    b = _picked("likely", ["x", "b1", "b2"])
    keep, cut = sentence_picks([a, b], 3)  # the sentence already has 12
    assert keep[id(a)] == ["x", "a1"] and keep[id(b)] == ["b1"]  # x counts once
    assert [keys for _, keys in cut] == [["a2"], ["b2"]]
    keep, cut = sentence_picks([a, b], 0)
    assert keep[id(a)] == [] and keep[id(b)] == []
    assert [keys for _, keys in cut] == [["x", "a1", "a2"], ["x", "b1", "b2"]]
    keep, cut = sentence_picks([a, b], 15)
    assert cut == []


def test_a_claim_is_written_only_when_the_quote_says_what_the_claim_says():
    from citescout.pipeline.auto import quote_states_claim

    claim = slot("claim", "support", "support")
    claim.property = "choosing which tensors serve as bases is NP-hard"
    off = cand("deepsketch")
    off.rec.evidence = "we propose DeepSketch, a new reference search technique"
    on = cand("hard")
    on.rec.evidence = "We show that choosing optimal bases is NP-hard"
    r = res(cands=[off, on], slot=claim)
    assert auto_pick(r) == (["hard"], "likely")
    assert not quote_states_claim(off.rec.evidence, claim)
    # a class is not checked this way (the measurement showed no separation there)
    cls = slot("class", "examples")
    cls.property = "choosing which tensors serve as bases is NP-hard"
    assert auto_pick(res(cands=[off], slot=cls)) == (["deepsketch"], "likely")
    # a claim with a single key word needs that one word; with none, no check
    one = slot("claim", "support", "support")
    one.property = "deduplication"
    assert quote_states_claim("block deduplication saves space", one)
    one.property = ""
    assert quote_states_claim("anything", one)


def _dated(key, year, evidence="", title=None, cites=100):
    """A candidate of `year`; 100 citations: a representative work, which a category
    writes (`MIN_MEMBER_CITES`)."""
    c = cand(key)
    c.rec.paper = c.rec.paper.model_copy(
        update={"year": year, "title": title or f"T {key}", "citation_count": cites}
    )
    c.rec.evidence = evidence
    return c


def test_a_body_of_earlier_work_keeps_the_ranking_order():
    # the ranking (best fit; top venues and much-cited work first among equals)
    # decides; no alternation of old and recent work, which authors do not follow
    s = slot("class", "examples")
    s.reason, s.property = "prior_work", ""
    cands = [
        _dated("a2012", 2012),
        _dated("b2014", 2014),
        _dated("c2015", 2015),
        _dated("d2024", 2024),
        _dated("e2025", 2025),
    ]
    keys, why = auto_pick(res(cands=cands, slot=s))
    assert why == "likely"
    assert keys == ["a2012", "b2014", "c2015", "d2024", "e2025"]


def test_a_category_keeps_its_classics_and_one_recent_work():
    s = slot("class", "examples")
    s.reason = "category"
    s.anchor_text = "entropy coding"
    ev = "an entropy coding method"
    old = [_dated(f"k{y}", y, ev) for y in (1952, 1987, 1994, 2001, 2005)]
    new = _dated("k2024", 2024, ev)
    keys, _ = auto_pick(res(cands=[*old, new], slot=s))
    assert keys == ["k1952", "k1987", "k2024"]  # 3 outside a wide section


def test_a_category_member_must_name_the_category():
    # a neighbouring subject the judge let through is not written as a member
    s = slot("class", "examples")
    s.reason = "category"
    s.anchor_text = "dictionary-based"
    near = _dated("dedup", 2020, "we find duplicate chunks across backups")
    member = _dated(
        "lz77", 1977, "", title="A universal algorithm for dictionary-based compression"
    )
    assert auto_pick(res(cands=[near, member], slot=s)) == (["lz77"], "likely")


def test_a_quote_that_shares_only_the_papers_subject_states_nothing(monkeypatch):
    from citescout.pipeline import paper_memory as pm
    from citescout.pipeline.auto import quote_states_claim

    mem = pm.PaperMemory(title="Lossless Storage for Large Language Models")
    monkeypatch.setattr(pm, "current_memory", lambda: mem)
    claim = slot("claim", "support", "support")
    claim.property = "large language models have become foundational infrastructure"
    assert not quote_states_claim("we store large language models compactly", claim)
    assert quote_states_claim(
        "language models have become foundational infrastructure for AI", claim
    )
    bare = slot("claim", "support", "support")
    bare.property = "storage of large language models"  # nothing beyond the subject
    assert not quote_states_claim("lossless storage of language models", bare)


def test_key_words_join_word_forms_and_keep_hyphenated_words_whole():
    from citescout.pipeline.auto import key_words

    # one key word for the forms of a word
    for a, b in (
        ("decode phase", "autoregressive decoding"),
        ("sketching", "compact sketches"),
        ("delta compression", "compressed deltas"),
        ("entropy coding", "entropy coders"),
        ("query processing", "queries are processed"),
        ("graph-based", "a graph-based index"),
    ):
        assert key_words(a) & key_words(b), (a, b)
    assert key_words("classes") == key_words("class")
    # not every word joins
    assert not key_words("graph") & key_words("grammar")
    # a hyphenated word stays one: a method keeping its index in a "PM-tree" is not
    # thereby "tree-based"
    assert not key_words("tree-based") & key_words("points indexed in a PM-tree")


def test_a_category_member_names_the_hyphenated_category_itself():
    s = slot("class", "examples")
    s.reason, s.anchor_text = "category", "tree-based"
    kd = _cited("kd", 2019, 246, evidence="we revisit tree-based search with kd-trees")
    pm = _cited("pm", 2020, 139, evidence="an LSH method whose points sit in a PM-tree")
    assert auto_pick(res(cands=[kd, pm], slot=s)) == (["kd"], "likely")


def test_a_prior_work_paper_needs_one_key_word_of_the_phrase_not_two():
    s = slot("class", "examples")
    s.reason = "prior_work"
    s.property = "systems that apply delta encoding at the whole-model granularity"
    one = _dated(
        "bitdelta", 2024, "decompose fine-tuned weights into a base and a delta"
    )
    by_title = _dated(
        "zip",
        2025,
        "we exploit structured differences",
        title="Delta compression for model hubs",
    )
    off = _dated("off", 2023, "we schedule GPU kernels")  # shares nothing
    keys, _ = auto_pick(res(cands=[one, by_title, off], slot=s))
    assert set(keys) == {"bitdelta", "zip"}


def _cited(key, year, cites, evidence="an entropy coding method"):
    c = _dated(key, year, evidence)
    c.rec.paper = c.rec.paper.model_copy(update={"citation_count": cites})
    return c


def test_a_category_writes_its_most_cited_members_first():
    s = slot("class", "examples")
    s.reason, s.anchor_text = "category", "entropy coding"  # need_max 3
    cands = [
        _cited("rank1", 2011, 119),
        _cited("rank2", 2004, 3599),
        _cited("rank3", 1999, 3915),
        _cited("rank4", 2009, 1019),
        _cited("rank5", 2001, 2000),
        _cited("rank6", 2003, 1500),
        _cited("new", 2024, 60),
    ]
    keys, _ = auto_pick(res(cands=cands, slot=s))
    # the most cited first, and one recent work among the first need_max
    assert keys == ["rank3", "rank2", "new"]


def test_a_category_member_with_few_citations_is_written_only_from_the_papers_own_works():
    s = slot("class", "examples")
    s.reason, s.anchor_text = "category", "entropy coding"
    cands = [
        _cited("uses_it", 2025, 11),  # a recent paper that applies the technique
        _cited("classic", 1987, 1424),
        _cited("edge", 2019, 50),
    ]
    keys, _ = auto_pick(res(cands=cands, slot=s))
    # a little-cited member is not an example of a broad field ...
    assert keys == ["classic", "edge"]
    alone = res(cands=[_cited("uses_it", 2025, 11)], slot=s)
    assert auto_pick(alone) == ([], "")
    # ... but in the paper's own niche, a work it names elsewhere, it is written
    keys, _ = auto_pick(res(cands=cands, slot=s), pool=frozenset({"uses_it"}))
    assert keys == ["uses_it", "classic", "edge"]


def test_a_wide_spot_takes_up_to_seven_works():
    # a category in the introduction or in related work (`CiteSlot.wide`)
    s = slot("class", "examples")
    s.reason, s.anchor_text, s.property = "category", "entropy coding", ""
    cands = [_cited(f"w{n}", 2010 + n, 500 - n) for n in range(9)]
    assert len(auto_pick(res(cands=cands, slot=s))[0]) == 3
    s.list_item = True  # an item of a list of applications or methods
    assert len(auto_pick(res(cands=cands, slot=s))[0]) == 2
    s.list_item, s.wide = False, True
    assert len(auto_pick(res(cands=cands, slot=s))[0]) == 7


def test_a_body_of_earlier_work_is_not_reordered_by_citations():
    s = slot("class", "examples")
    s.reason, s.property = "prior_work", ""
    cands = [
        _cited("old_few", 2012, 10),
        _cited("old_many", 2014, 900),
        _cited("new1", 2024, 3),
        _cited("new2", 2025, 50),
    ]
    keys, _ = auto_pick(res(cands=cands, slot=s))
    # citations alone do not reorder it: much-cited work of a neighbouring field
    # came first that way
    assert keys == ["old_few", "old_many", "new1", "new2"]


def test_the_works_the_paper_names_elsewhere_come_first_at_a_body_of_work():
    # "prior works demonstrate that delta compression ...": both papers support the
    # spot; the one the paper discusses by name elsewhere is the one it means
    s = slot("class", "single")  # need_max 1
    s.reason, s.property = "prior_work", ""
    cands = [_cited("other_delta", 2023, 300), _cited("named_system", 2025, 20)]
    assert auto_pick(res(cands=cands, slot=s))[0] == ["other_delta"]
    keys, why = auto_pick(res(cands=cands, slot=s), pool=frozenset({"named_system"}))
    assert (keys, why) == (["named_system"], "likely")
    # the pool orders supporting papers only: a named work the judge did not rate
    # as supporting is not written
    cands[1].rec = cands[1].rec.model_copy(update={"verdict": "partial"})
    assert auto_pick(res(cands=cands, slot=s), pool=frozenset({"named_system"}))[0] == [
        "other_delta"
    ]


def test_search_results_fill_a_body_of_work_only_when_the_paper_names_none():
    # the owner's rule: a "prior works" phrase stands for the works the paper names
    # elsewhere on that topic; search results only when there are none
    s = slot("class", "examples")
    s.reason, s.property = "prior_work", ""
    cands = [_cited(f"found{n}", 2020 + n, 100) for n in range(4)]
    cands.insert(2, _cited("named_system", 2025, 20))
    keys, why = auto_pick(res(cands=cands, slot=s), pool=frozenset({"named_system"}))
    assert (keys, why) == (["named_system"], "likely")
    # with none of the paper's own works among the supporting papers: the best fits
    keys, _ = auto_pick(res(cands=cands, slot=s), pool=frozenset({"elsewhere"}))
    assert keys == ["found0", "found1", "named_system", "found2", "found3"]
    # a category is not a body of earlier work: its other members stay
    s.reason, s.anchor_text = "category", "entropy coding"
    keys, _ = auto_pick(res(cands=cands, slot=s), pool=frozenset({"named_system"}))
    assert keys[0] == "named_system" and len(keys) > 1


def test_the_pool_is_the_works_written_for_named_things():
    named = res(cands=[_cited("sys_a", 2024, 10)], slot=slot("name", "single"))
    named.auto_keys, named.auto_reason = ["sys_a"], "certain"
    claim = res(cands=[_cited("paper_b", 2024, 10)], slot=slot("claim"))
    claim.auto_keys, claim.auto_reason = ["paper_b"], "likely"
    assert paper_pool([named, claim]) == frozenset({"sys_a"})
