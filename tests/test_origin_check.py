import pytest
from fakes import FakeLLM

from citescout.models import Paper, Recommendation, ScoreBreakdown
from citescout.pipeline.auto import auto_pick
from citescout.pipeline.content_check import MISMATCH_NOTE, MOVED_NOTE
from citescout.pipeline.origin_check import (
    ABSTRACT_CHARS,
    NOT_ORIGIN_NOTE,
    ORIGIN_SYSTEM,
    confirm_origin,
    origin_on_reuse,
    unasked,
)
from citescout.slot_models import CiteSlot, SlotCandidate, SlotResult

ZERO = ScoreBreakdown(
    recency=0, venue_kind=0, ccf_tier=0, citations=0, local_citations=0, total=0
)
SENT = "TensorSketch is a compact CountSketch-based fingerprint."


def cand(key, title, identity="verified", verdict="supports"):
    rec = Recommendation(
        paper=Paper(title=title, year=2004, abstract=f"About {title}."),
        cite_key=key,
        bibtex="@x{}",
        verdict=verdict,
        reason="the work named 'CountSketch'",
        evidence="",
        depth="abstract",
        score=ZERO,
    )
    return SlotCandidate(rec=rec, identity=identity)


def result(cands, status="found", attaches_to="term", notes=()):
    slot = CiteSlot(
        id="s1",
        anchor_text="CountSketch",
        span=(26, 37),
        attaches_to=attaches_to,
        role="use",
        thing="CountSketch",
        property="sketch used for the fingerprint",
        form="single",
    )
    return SlotResult(
        slot=slot, status=status, candidates=list(cands), notes=list(notes)
    )


def llm(choice):
    return FakeLLM(lambda system, user, schema: f'{{"choice": {choice}, "why": "w"}}')


BEATING = cand("braverman2016beating", "Beating CountSketch for heavy hitters")
ORIGINAL = cand("charikar2004finding", "Finding frequent items in data streams")


async def test_the_chosen_paper_moves_to_the_front_and_is_written():
    fake = llm(2)
    res = await confirm_origin(result([BEATING, ORIGINAL]), SENT, fake)
    assert [c.rec.cite_key for c in res.candidates] == [
        "charikar2004finding",
        "braverman2016beating",
    ]
    assert [c.origin for c in res.candidates] == [True, False]
    assert res.status == "found"
    assert auto_pick(res) == (["charikar2004finding"], "certain")
    system, user, _ = fake.calls[0]
    assert system == ORIGIN_SYSTEM
    assert "Candidate 1: Beating CountSketch" in user and SENT in user
    assert "Candidate 2: Finding frequent items" in user


async def test_none_of_them_leaves_the_spot_for_the_author():
    res = await confirm_origin(result([BEATING]), SENT, llm(0))
    assert res.status == "check_needed" and NOT_ORIGIN_NOTE in res.notes
    assert res.candidates[0].origin is False
    assert auto_pick(res) == ([], "")
    # the note is not added a second time (a result reused from the name memory)
    again = await confirm_origin(res, SENT, llm(0))
    assert again.notes.count(NOT_ORIGIN_NOTE) == 1


async def test_a_paper_the_code_could_not_verify_is_written_when_the_judge_chose_it():
    # the search agent found the right paper, but its title does not hold the name
    unsure = cand(
        "charikar2004finding",
        "Finding frequent items in data streams",
        identity="unverified",
        verdict="partial",
    )
    start = result(
        [unsure], status="check_needed", notes=["ambiguous: two works", "kept note"]
    )
    res = await confirm_origin(start, SENT, llm(1))
    top = res.candidates[0]
    assert (top.origin, top.identity, top.rec.verdict) == (True, "verified", "supports")
    assert res.status == "found" and res.notes == ["kept note"]
    assert auto_pick(res) == (["charikar2004finding"], "certain")


async def test_only_the_first_three_are_shown_and_the_rest_keep_their_place():
    cands = [cand(f"k{i}", f"Paper {i}") for i in range(5)]
    fake = llm(3)
    res = await confirm_origin(result(cands), SENT, fake)
    assert [c.rec.cite_key for c in res.candidates] == ["k2", "k0", "k1", "k3", "k4"]
    assert [c.origin for c in res.candidates] == [True, False, False, None, None]
    assert "Candidate 4" not in fake.calls[0][1]


@pytest.mark.parametrize("reply", ['{"choice": 9, "why": ""}', '{"choice": -1}'])
async def test_a_choice_out_of_range_is_none(reply):
    res = await confirm_origin(result([BEATING]), SENT, FakeLLM(lambda *_: reply))
    assert res.status == "check_needed" and auto_pick(res) == ([], "")


async def test_an_unreadable_reply_or_an_error_writes_nothing():
    res = await confirm_origin(result([BEATING]), SENT, FakeLLM(lambda *_: "not json"))
    assert res.status == "found" and res.candidates[0].origin is None
    assert auto_pick(res) == ([], "")  # not chosen by the judge: not written

    def boom(*_):
        raise TimeoutError("slow")

    res = await confirm_origin(result([BEATING]), SENT, FakeLLM(boom))
    assert res.candidates[0].origin is None and auto_pick(res) == ([], "")


async def test_open_claims_pages_and_empty_results_are_not_asked():
    fake = llm(1)
    open_claim = result([BEATING], attaches_to="claim")
    open_claim.slot.role = "support"
    assert await confirm_origin(open_claim, SENT, fake) is open_claim
    reuse = result([BEATING], status="reuse_existing")
    assert await confirm_origin(reuse, SENT, fake) is reuse
    empty = result([], status="none_found")
    assert await confirm_origin(empty, SENT, fake) is empty
    assert fake.calls == []


async def test_authors_and_described_studies_are_asked_which_paper_is_the_study():
    # "Chen et al.": the lookup verified the surname only, which papers by other
    # people of that name on any subject share; it is not enough to write it
    by_authors = result([BEATING], attaches_to="authors")
    assert auto_pick(by_authors) == ([], "")
    with_authors = BEATING.model_copy(
        update={
            "rec": BEATING.rec.model_copy(
                update={
                    "paper": BEATING.rec.paper.model_copy(
                        update={
                            "authors": ["Vladimir Braverman", "Stephen R. Chestnut"]
                        }
                    )
                }
            )
        }
    )
    fake = llm(1)
    res = await confirm_origin(
        result([with_authors], attaches_to="authors"), SENT, fake
    )
    system, user = fake.calls[0][0], fake.calls[0][1]
    assert "refers to a study by its authors" in system  # the study's own question
    assert "Authors: Vladimir Braverman, Stephen R. Chestnut" in user
    assert res.candidates[0].origin is True
    assert auto_pick(res) == (["braverman2016beating"], "certain")
    # "none": a described study is not written
    none = await confirm_origin(
        result([BEATING], attaches_to="described_work"), SENT, llm(0)
    )
    assert none.status == "check_needed" and auto_pick(none) == ([], "")
    # a name's question does not show authors
    fake = llm(1)
    await confirm_origin(result([BEATING]), SENT, fake)
    assert "Authors:" not in fake.calls[0][1]
    assert "refers to a study by its authors" not in fake.calls[0][0]


async def test_a_paper_the_content_check_refused_is_never_shown_or_chosen():
    refused = BEATING.model_copy(update={"origin": False, "identity": "unverified"})
    fake = llm(1)
    start = result([ORIGINAL, refused], notes=[MISMATCH_NOTE, "ambiguous: two works"])
    res = await confirm_origin(start, SENT, fake)
    assert "Beating CountSketch" not in fake.calls[0][1]  # only the open one is shown
    assert [(c.rec.cite_key, c.origin) for c in res.candidates] == [
        ("charikar2004finding", True),
        ("braverman2016beating", False),
    ]
    # the refusal is still told, as "moved down"; the doubt about two works is gone
    assert res.notes == [MOVED_NOTE]
    # every candidate refused: nobody is asked, nothing is written
    none_left = result([refused])
    assert await confirm_origin(none_left, SENT, fake) is none_left
    assert auto_pick(none_left) == ([], "")


async def test_an_answer_kept_without_the_question_is_asked_when_it_is_reused():
    kept = result([BEATING, ORIGINAL])  # made by an editor scan: nobody asked
    assert unasked(kept)
    off = await origin_on_reuse(kept, SENT, llm(2), auto_cite=False, origin_check=True)
    assert off is kept  # a scan that does not write does not ask
    off = await origin_on_reuse(kept, SENT, llm(2), auto_cite=True, origin_check=False)
    assert off is kept
    asked = await origin_on_reuse(kept, SENT, llm(2), auto_cite=True, origin_check=True)
    assert auto_pick(asked) == (["charikar2004finding"], "certain")
    # asked once: a chosen answer and a "none" are both final
    again = llm(1)
    assert await origin_on_reuse(asked, SENT, again, True, True) is asked
    none = await confirm_origin(result([BEATING, ORIGINAL]), SENT, llm(0))
    assert not unasked(none)
    assert await origin_on_reuse(none, SENT, again, True, True) is none
    assert again.calls == []


# an abstract that names what it introduces only after its motivation (run 2: the
# authors' ELF paper says "we design Elf" at character 1,100 of 1,835)
_MOTIVATION = (
    "Pre-trained models are stored and shared at a growing scale, and storing them "
    "costs a lot of space. We study how compressible their parameters are. "
)
ELF_ABSTRACT = (
    _MOTIVATION
    * 8
    + "Motivated by our findings, we design Elf, a lossy floating-point compression "
    "method that eliminates the common exponent field of the parameters."
)


async def test_the_judge_sees_the_whole_abstract_where_the_name_comes_late():
    assert ELF_ABSTRACT.index("we design Elf") > 900
    paper = cand("su2024everything", "Everything about storage compressibility")
    paper.rec.paper.abstract = ELF_ABSTRACT
    start = result([paper], status="check_needed")
    fake = llm(1)
    res = await confirm_origin(start, SENT, fake)
    user = fake.calls[0][1]
    assert "we design Elf" in user and "eliminates the common exponent field" in user
    assert res.candidates[0].origin is True


async def test_a_pathological_abstract_is_cut_at_a_word_and_marked():
    paper = cand("cover2006elements", "Elements of Information Theory")
    paper.rec.paper.abstract = "Chapter on entropy. " * 400  # 8,000 characters
    fake = llm(0)
    await confirm_origin(result([paper]), SENT, fake)
    shown = fake.calls[0][1].split("Abstract: ", 1)[1]
    assert shown.endswith(" [...]") and len(shown) <= ABSTRACT_CHARS + len(" [...]")
    assert shown[: -len(" [...]")].endswith(("Chapter", "on", "entropy."))
