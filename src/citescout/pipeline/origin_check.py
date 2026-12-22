"""Origin check: is the paper found for a named spot the reference a reader expects
there, before it is written without the author looking?

The name lookup verifies identity in code: the name stands in the title or abstract.
That is true of every paper that works ON the thing ("Beating CountSketch ..." for
CountSketch), of another thing with the same name (R2 the record-and-replay tool for
the object store R2), and of thousands of papers for a general term ("delta
compression"). The content check (`content_check`) only answers "no" on a clear
mismatch of subject. For one-click citing that is not enough, so one more model call
per named spot shows the judge the top candidates and asks which of them IS the
reference for the thing, or none.

The answer is stored on the candidates (`origin` True / False); `pipeline.auto` writes
a named thing only when one candidate has `origin` True. An unreadable reply or a
non-fatal error leaves the result as it was (`origin` None): nothing is written for
it. A fatal API error (`is_fatal_llm_error`) propagates.
"""

from __future__ import annotations

import logging

from pydantic import BaseModel

from citescout.llm import LLM, is_fatal_llm_error
from citescout.pipeline.content_check import MISMATCH_NOTE, MOVED_NOTE
from citescout.slot_models import CiteSlot, SlotCandidate, SlotResult

log = logging.getLogger(__name__)

MAX_ORIGIN_CANDIDATES = 3
# The whole abstract: a paper often names what it introduces only after its motivation
# (run 2 of the whole-paper test: "we design Elf" stood at character 1,100, and a cut
# at 900 refused the authors' own ELF paper as the reference for ELF). The bound only
# stops a pathological record (a book's table of contents: 6,285 characters in run 2).
# Index abstracts, sample of 49,664 (2026-12-22): median 1,156 characters, 99th
# percentile 2,217; 99.8% are shown whole, and 74% were cut at the old 900. Cost: about
# 570 characters (~140 tokens) more per call, averaged over run 2's 57 calls.
ABSTRACT_CHARS = 3_000
NOT_ORIGIN_NOTE = (
    "check: none of the papers found is the reference this name is cited by "
    "(they use or extend it, or are something else with the same name)"
)
ORIGIN_REASON = "confirmed as the reference for {thing!r}"

ORIGIN_SYSTEM = """\
You choose the reference for one citation spot. A sentence from a paper names \
something at the spot: a system, tool, model, dataset, algorithm, technique or term. \
A reader expects there the reference this thing is cited by: the paper that introduced \
it, or the publication it is known from. Up to three candidate papers were found by \
name.

Choose the candidate that IS that reference. Choose 0 when none is:
- a candidate that only uses, extends, improves, analyses, surveys, accelerates or \
compares the thing is not its reference ("Beating X for ...", "An improved analysis \
of X", "X on GPUs" are not the reference for X);
- a candidate about a different thing that merely shares the name or its letters is \
not its reference: check the field, and what the sentence says the thing is;
- when the spot is a general technique or concept and the candidates are simply \
papers that work on it, none of them is its reference.
When two candidates are versions of one work (a preprint and its conference paper), \
choose the peer-reviewed one. Use the title, venue, year and abstract, and what you \
reliably know about these papers; when in doubt choose 0.

Reply with JSON only: {"choice": <1, 2, 3 or 0>, "why": "<one short sentence>"}"""


# A study named by its authors ("Chen et al.") or described by what it did: the lookup
# verifies only that the surname is among a paper's authors, true of thousands of
# papers on other subjects (the whole-paper test wrote "He et al." twice with papers by
# other people named He). The judge chooses the paper that IS the study, or none.
ORIGIN_WORK_SYSTEM = """\
You choose the reference for one citation spot. A sentence from a paper refers to a \
study by its authors ("Chen et al.") or describes a study: what it did, proposed or \
found. A reader expects there the paper of that study. Up to three candidate papers \
were found by the surname and the subject.

Choose the candidate that IS that study. Choose 0 when none is:
- when the sentence gives a surname, it must be among the candidate's authors;
- the candidate must be about what the sentence says the study did or found: the \
same subject and the same contribution. A paper by someone of the same surname on \
another subject is not the study, nor is a paper on a neighbouring question;
- a candidate that only cites, uses, extends or surveys the study is not it.
When two candidates are versions of one work (a preprint and its conference paper), \
choose the peer-reviewed one. Use the title, authors, venue, year and abstract, and \
what you reliably know about these papers; when in doubt choose 0.

Reply with JSON only: {"choice": <1, 2, 3 or 0>, "why": "<one short sentence>"}"""


class _Origin(BaseModel):
    choice: int = 0
    why: str = ""


ORIGIN_KINDS = frozenset({"name", "term"})
WORK_KINDS = frozenset({"authors", "described_work"})


def asks_origin(slot: CiteSlot) -> bool:
    """The spots the question fits: a named system, tool or term has ONE reference,
    the work that introduced it; a study named by its authors or described by what it
    did has one paper, which the judge must recognise by its authors and its subject
    (`ORIGIN_WORK_SYSTEM`)."""
    return slot.attaches_to in ORIGIN_KINDS or slot.attaches_to in WORK_KINDS


def _open(res: SlotResult) -> list[SlotCandidate]:
    """The candidates the judge may still choose from: not those an earlier check
    (the content check, or this one) already refused."""
    return [c for c in res.candidates if c.origin is not False][:MAX_ORIGIN_CANDIDATES]


def applies(res: SlotResult) -> bool:
    """A named spot whose answer is a paper found by search (not the draft's own
    entry, not a web page) and that could be written."""
    return (
        asks_origin(res.slot)
        and res.slot.needs_citation
        and res.status in ("found", "check_needed")
        and bool(_open(res))
    )


def unasked(res: SlotResult) -> bool:
    """`res` is a result the question fits and nobody asked it yet: an answer made
    by an editor scan (which does not write) and kept for the paper."""
    return (
        applies(res)
        and NOT_ORIGIN_NOTE not in res.notes  # asked, and the answer was "none"
        and not any(c.origin is True for c in res.candidates)
    )


async def origin_on_reuse(
    res: SlotResult, sentence: str, llm: LLM, auto_cite: bool, origin_check: bool
) -> SlotResult:
    """`res`, asked now when it comes from memory, a session or kept work without
    the judge's choice and this run writes citations. Otherwise `res` itself."""
    if not (auto_cite and origin_check and unasked(res)):
        return res
    return await confirm_origin(res, sentence, llm)


def _abstract(text: str | None) -> str:
    """The abstract as shown to the judge: whole up to ABSTRACT_CHARS, else cut at a
    word boundary and marked."""
    text = (text or "").strip()
    if not text:
        return "(no abstract)"
    if len(text) <= ABSTRACT_CHARS:
        return text
    return text[:ABSTRACT_CHARS].rsplit(" ", 1)[0] + " [...]"


def _user(res: SlotResult, sentence: str, cands: list[SlotCandidate]) -> str:
    slot = res.slot
    lines = [
        f"Sentence: {sentence}",
        f"Spot: {slot.anchor_text}",
        f"Name / thing: {slot.thing or slot.anchor_text}",
        f"What the sentence says about it: {slot.property or '(nothing more)'}",
        "",
    ]
    work = slot.attaches_to in WORK_KINDS
    for n, c in enumerate(cands, 1):
        p = c.rec.paper
        abstract = _abstract(p.abstract)
        year = p.year if p.year is not None else "(unknown)"
        lines += [f"Candidate {n}: {p.title}"]
        if work:  # a study is recognised by who wrote it
            lines += [f"  Authors: {', '.join(p.authors) or '(unknown)'}"]
        lines += [
            f"  Venue: {p.venue or '(unknown)'}; year: {year}",
            f"  Abstract: {abstract}",
        ]
    return "\n".join(lines)


async def confirm_origin(res: SlotResult, sentence: str, llm: LLM) -> SlotResult:
    """`res` with the judge's choice among its first candidates (see the module
    text). The chosen candidate moves to the front, verified; with "none", a `found`
    result becomes `check_needed`."""
    if not applies(res):
        return res
    top = _open(res)
    rest = [c for c in res.candidates if not any(c is t for t in top)]
    user = _user(res, sentence, top)  # outside the try: a bug here must raise
    system = ORIGIN_WORK_SYSTEM if res.slot.attaches_to in WORK_KINDS else ORIGIN_SYSTEM
    try:
        resp = await llm.complete_json(system, user, _Origin)
    except Exception as e:
        if is_fatal_llm_error(e):
            raise
        log.warning("origin check failed: %s: %s", type(e).__name__, e)
        return res
    choice = resp.choice if isinstance(resp.choice, int) else 0
    thing = res.slot.thing or res.slot.anchor_text
    if not 1 <= choice <= len(top):
        marked = [c.model_copy(update={"origin": False}) for c in top]
        notes = (
            res.notes if NOT_ORIGIN_NOTE in res.notes else [*res.notes, NOT_ORIGIN_NOTE]
        )
        return res.model_copy(
            update={
                "candidates": [*marked, *rest],
                "status": "check_needed",
                "notes": notes,
            }
        )
    out = []
    for n, c in enumerate(top, 1):
        if n != choice:
            out.append(c.model_copy(update={"origin": False}))
            continue
        rec = c.rec.model_copy(
            update={"verdict": "supports", "reason": ORIGIN_REASON.format(thing=thing)}
        )
        out.insert(
            0, c.model_copy(update={"origin": True, "identity": "verified", "rec": rec})
        )
    # the judge settled which work is meant: the lookup's doubt about two works of
    # one name is answered. A paper the content check refused stays refused (it was
    # not shown); its note now says that it was moved down, not that nothing fits.
    notes = [
        MOVED_NOTE if n == MISMATCH_NOTE else n
        for n in res.notes
        if not n.startswith(("ambiguous", "check: the sentence may mean"))
        and n != NOT_ORIGIN_NOTE
    ]
    return res.model_copy(
        update={
            "candidates": [*out, *rest],
            "status": "found",
            "notes": list(dict.fromkeys(notes)),
        }
    )
