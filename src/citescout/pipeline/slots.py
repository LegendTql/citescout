"""Slot analysis: split one sentence into citation spots (one LLM call)."""

from __future__ import annotations

import re
from typing import Any, NamedTuple, get_args

from pydantic import BaseModel, ValidationError, field_validator

from citescout.llm import LLM, TRANSIENT_LLM_ERRORS
from citescout.slot_models import AttachesTo, CiteSlot, Form, Role, ThingKind

SLOTS_SYSTEM = """\
You split one sentence from a systems paper into citation slots: the places where a \
reader expects a reference. Each slot is filled by its own rule, so be precise.
Fields of each slot:
- "anchor_text": the exact words of the sentence the reference attaches to (copy verbatim).
- "attaches_to": what the anchor is: "name" (a named system/tool/dataset), "term" (a \
named technique or concept), "authors" ("Surname et al." or author names), \
"described_work" (a specific study described but not named), "class" (a category of \
systems or techniques), "claim" (a statement), "fact" (a number or measurement).
- "role": why it is cited: "use" (the paper uses it), "baseline" (compared against), \
"compare" (contrasted with), "credit" (credits the origin), "example" (one instance of \
a class), "support" (evidence for a claim), "background" (general context).
- "thing": for name/term/authors/described_work, the thing itself (e.g. "Memcached"); \
otherwise "".
- "property": what the cited work must be or state for this citation to fit, including \
what the rest of the sentence says about it. Write it from the WHOLE sentence, not just \
the anchor; "" only if the sentence says nothing more.
- "form": how many references fit: "single" (exactly one), "examples" (a few \
instances), "exhaustive" (all well-known ones), "support" (one to three evidence papers).
- "needs_citation": false for a slot that needs no reference.
- "fixed_key": only when existing cite keys are listed in the input: the key this slot \
describes; use each listed key exactly once.
- "own_artifact": true when the thing is the authors' own or an unnamed tool, setup or \
dataset that only the authors can identify ("We evaluate on an in-house simulator"); \
false (the default) for a name, or a class of public things such as "...comparable to \
the lengths found in current long-context datasets [CITE]" (a class of public datasets).
- "thing_kind": what the named thing is: "work" (a paper or a study), "software" (a \
system, tool, library or service), "dataset", "documentation" (a manual, specification \
text or language reference), "standard" (a standard or RFC), or "unknown" (the \
default). "We build on RocksDB" -> "software"; "the Kconfig language documentation" -> \
"documentation".
- "at_cite": only when the sentence carries the marker [CITE]: true for the slot of the \
citation at [CITE] (exactly one slot); that slot always has needs_citation true.
Rules:
- In a list such as "A [1], B [2] and C [3]" (or "A, B and C" that need citations), emit \
one slot per name. A class phrase followed by one group of citations is one slot.
- A list of approaches, layers, designs, techniques or problems (numbered "(1) ... \
(2) ...", or "X, Y, and Z" after "such as", "e.g.", "including") whose items each have \
their own literature gets one slot per item, attaches_to "class" with form "examples", \
even without names: "two designs: (1) log-structured stores and (2) update-in-place \
stores" is two slots. Only a list of the authors' own components needs none.
- A general statement illustrated by concrete technical problems or phenomena \
("failures such as disk stalls or NIC flaps", "lock contention", "tail-latency \
spikes") still needs citations: one slot per item (attaches_to "class", role \
"example", form "examples"). "This workflow" or "this setting" is not the authors' own \
design: only what the authors themselves propose, build or measure needs no citation.
- A sentence describing the authors' own design or plan needs no citation: return one \
slot with needs_citation false.
- A reference to a body of work rather than one study is "class" with form "examples" \
(or "exhaustive" for "all/most prior work"): "Prior work has studied X extensively", \
"many systems ...", "recent work on X", "several studies". A specific study stays \
designated with form "single": "a recent study showed ..." is "described_work", \
"X et al. found ..." is "authors".
- A sentence saying what the authors' own system or this paper does, proposes or \
achieves needs no citation for that: the subject is "we", "our <noun>", one of the \
paper's own names, or a \\macro used as a noun (\\sysname employs ...). Only an \
external work named in it gets a slot.
- Technique names in a list are citable without a proper name: "via dictionary-based \
and entropy coding" or "lossy scientific codecs and inference-time quantization" is one \
slot per technique (attaches_to "class", form "examples"). Do not add a slot for the \
general phrase that introduces such a list ("compression techniques such as ...") \
when the items get their own.
- When the items of a list are only the subject of a claim that follows them ("models \
fine-tuned for reasoning, safety or coding exhibit different parameter shifts"), the \
claim is ONE slot whose anchor_text is the claim's words after the list; the items \
get no slots of their own. But when the items are techniques, methods or systems \
that each have their own literature ("Lossy scientific codecs and inference-time \
quantization cannot guarantee exact recovery"), each item gets its own slot, as \
above, and the claim none.
- A sentence that draws the paper's own conclusion from its own results needs no \
citation: it opens with "Consequently", "Therefore", "Thus", "As a result" or "This \
shows / means / implies / suggests", and the previous sentence reports what the \
authors themselves found, measured or observed ("we find", "our analysis shows", a \
reference to their own figure or table). Only an external work named in it gets a slot.
Return {"slots": [...]}. Return {"slots": []} if the sentence needs no citation.

Examples:
1. "Key-value caches such as Memcached and CacheLib serve most reads in web services."
{"slots": [{"anchor_text": "Memcached", "attaches_to": "name", "role": "example", \
"thing": "Memcached", "property": "an in-memory key-value cache used to serve reads in \
web services", "form": "single", "needs_citation": true}, {"anchor_text": "CacheLib", \
"attaches_to": "name", "role": "example", "thing": "CacheLib", "property": "an \
in-memory key-value cache used to serve reads in web services", "form": "single", \
"needs_citation": true}]}
2. "We adopt copy-on-write snapshots to keep recovery cheap."
{"slots": [{"anchor_text": "copy-on-write snapshots", "attaches_to": "term", \
"role": "use", "thing": "copy-on-write snapshots", "property": "snapshot technique \
that keeps crash recovery cheap", "form": "single", "needs_citation": true}]}
3. "Following Chen et al., we replay traces at fixed arrival rates."
{"slots": [{"anchor_text": "Chen et al.", "attaches_to": "authors", "role": "use", \
"thing": "Chen et al.", "property": "work whose methodology replays traces at fixed \
arrival rates", "form": "single", "needs_citation": true}]}
4. "A recent study of production clusters found that most jobs are short."
{"slots": [{"anchor_text": "A recent study of production clusters", "attaches_to": \
"described_work", "role": "support", "thing": "study of production clusters", \
"property": "study of production clusters finding that most jobs are short", "form": \
"single", "needs_citation": true}]}
5. "Log-structured file systems reduce write amplification on flash."
{"slots": [{"anchor_text": "Log-structured file systems", "attaches_to": "class", \
"role": "example", "thing": "", "property": "log-structured file system that reduces \
write amplification on flash", "form": "examples", "needs_citation": true}]}
6. "Tail latency grows by 3x once utilization passes 80%."
{"slots": [{"anchor_text": "Tail latency grows by 3x once utilization passes 80%", \
"attaches_to": "fact", "role": "support", "thing": "", "property": "measurement showing \
tail latency growing 3x above 80% utilization", "form": "support", "needs_citation": \
true}]}
7. "We compare against RocksDB, which pioneered leveled compaction, and contrast with \
the design of WiscKey."
{"slots": [{"anchor_text": "RocksDB", "attaches_to": "name", "role": "baseline", \
"thing": "RocksDB", "property": "LSM key-value store with leveled compaction", \
"form": "single", "needs_citation": true}, {"anchor_text": "leveled compaction", \
"attaches_to": "term", "role": "credit", "thing": "leveled compaction", "property": \
"original source of leveled compaction, as used by RocksDB", "form": "single", \
"needs_citation": true}, {"anchor_text": "WiscKey", "attaches_to": "name", "role": \
"compare", "thing": "WiscKey", "property": "key-value separation design contrasted \
with ours", "form": "single", "needs_citation": true}]}
8. "Our scheduler places each task on the node holding its input."
{"slots": [{"anchor_text": "Our scheduler places each task on the node holding its \
input", "attaches_to": "claim", "role": "support", "thing": "", "property": "", \
"form": "support", "needs_citation": false}]}
9. "Prior work has studied cache eviction extensively."
{"slots": [{"anchor_text": "Prior work has studied cache eviction", "attaches_to": \
"class", "role": "background", "thing": "", "property": "work studying cache \
eviction", "form": "examples", "needs_citation": true}]}
10. "Many systems batch small writes to amortize the cost of flushing to disk."
{"slots": [{"anchor_text": "Many systems batch small writes", "attaches_to": "class", \
"role": "example", "thing": "", "property": "system that batches small writes to \
amortize the cost of flushing to disk", "form": "examples", "needs_citation": true}]}
11. "Zhang et al. found that most cloud VMs are idle at night."
{"slots": [{"anchor_text": "Zhang et al.", "attaches_to": "authors", "role": \
"support", "thing": "Zhang et al.", "property": "study finding that most cloud VMs are \
idle at night", "form": "single", "needs_citation": true}]}
12. "We evaluate on an in-house simulator."
{"slots": [{"anchor_text": "an in-house simulator", "attaches_to": "class", "role": \
"use", "thing": "", "property": "", "form": "single", "needs_citation": true, \
"own_artifact": true}]}
13. "Our contexts are comparable to the lengths found in current long-context datasets."
{"slots": [{"anchor_text": "current long-context datasets", "attaches_to": "class", \
"role": "compare", "thing": "", "property": "public long-context datasets with \
comparable input lengths", "form": "examples", "needs_citation": true, \
"own_artifact": false}]}
14. "\\sysname employs LLMs to prune the Kconfig space."
{"slots": []}
15. "\\sysname outperforms RocksDB on every benchmark."
{"slots": [{"anchor_text": "RocksDB", "attaches_to": "name", "role": "baseline", \
"thing": "RocksDB", "property": "key-value store compared against", "form": \
"single", "needs_citation": true}]}
16. "We build on RocksDB."
{"slots": [{"anchor_text": "RocksDB", "attaches_to": "name", "role": "use", "thing": \
"RocksDB", "property": "key-value store the system is built on", "form": "single", \
"needs_citation": true, "thing_kind": "software"}]}
17. "Options follow the Kconfig language documentation."
{"slots": [{"anchor_text": "the Kconfig language documentation", "attaches_to": \
"name", "role": "use", "thing": "Kconfig language documentation", "property": \
"documentation of the Kconfig language", "form": "single", "needs_citation": true, \
"thing_kind": "documentation"}]}
18. "We consider two designs: (1) log-structured stores and (2) update-in-place stores."
{"slots": [{"anchor_text": "log-structured stores", "attaches_to": "class", "role": \
"example", "thing": "", "property": "log-structured storage design", "form": \
"examples", "needs_citation": true}, {"anchor_text": "update-in-place stores", \
"attaches_to": "class", "role": "example", "thing": "", "property": "storage design \
that updates data in place", "form": "examples", "needs_citation": true}]}
19. "Failures such as disk stalls, NIC flaps, or memory leaks can lengthen recovery."
{"slots": [{"anchor_text": "disk stalls", "attaches_to": "class", "role": "example", \
"thing": "", "property": "work studying disk stalls and their effect on recovery", \
"form": "examples", "needs_citation": true}, {"anchor_text": "NIC flaps", \
"attaches_to": "class", "role": "example", "thing": "", "property": "work studying \
NIC flaps or network link failures", "form": "examples", "needs_citation": true}, \
{"anchor_text": "memory leaks", "attaches_to": "class", "role": "example", "thing": "", \
"property": "work studying memory leaks in long-running systems", "form": "examples", \
"needs_citation": true}]}
20. "General-purpose compressors exploit redundancy via dictionary-based and entropy \
coding."
{"slots": [{"anchor_text": "dictionary-based", "attaches_to": "class", "role": \
"example", "thing": "", "property": "dictionary-based compression technique", "form": \
"examples", "needs_citation": true}, {"anchor_text": "entropy coding", "attaches_to": \
"class", "role": "example", "thing": "", "property": "entropy coding technique", \
"form": "examples", "needs_citation": true}]}
21. "Models fine-tuned for reasoning, safety or coding exhibit different parameter \
shifts."
{"slots": [{"anchor_text": "exhibit different parameter shifts", "attaches_to": \
"claim", "role": "support", "thing": "", "property": "study showing that models \
fine-tuned for different tasks shift their parameters differently", "form": \
"support", "needs_citation": true}]}
22. (previous sentence: "In our trace, we find that 92% of requests touch 3% of the \
keys (Fig. 2).") "Consequently, a small cache in front of the store absorbs most of \
the load."
{"slots": []}"""


CITE_MARK = "[CITE]"
CITE_INSTRUCTION = (
    f"Note: a citation is required at {CITE_MARK}; describe that citation spot (it may attach "
    "to a term or name earlier in the sentence, not only the words right before it). "
    f"Set at_cite true on that slot and never copy {CITE_MARK} into an anchor, thing "
    "or property."
)


class FixedCite(NamedTuple):
    key: str
    title: str


class _SlotItem(BaseModel):
    anchor_text: str
    attaches_to: AttachesTo
    role: Role
    thing: str = ""
    property: str = ""
    form: Form
    needs_citation: bool = True
    fixed_key: str | None = None
    at_cite: bool = False
    own_artifact: bool = False
    thing_kind: ThingKind = "unknown"

    @field_validator("thing_kind", mode="before")
    @classmethod
    def _kind_or_unknown(cls, v: Any) -> Any:
        return v if v in get_args(ThingKind) else "unknown"


class _SlotsResponse(BaseModel):
    slots: list[dict[str, Any]]  # validated one by one so a bad item drops only itself


def _valid_items(resp: _SlotsResponse) -> list[_SlotItem]:
    items = []
    for raw in resp.slots:
        try:
            items.append(_SlotItem.model_validate(raw))
        except ValidationError:
            continue
    return items


def is_designated(attaches_to: AttachesTo, role: Role) -> bool:
    return attaches_to in ("name", "term", "authors", "described_work") or role in (
        "use",
        "baseline",
        "compare",
    )


def whole_sentence_slot(sentence: str, sid: str = "s1") -> CiteSlot:
    return CiteSlot(
        id=sid,
        anchor_text=sentence,
        span=(0, len(sentence)),
        attaches_to="claim",
        role="support",
        property=sentence,
        form="support",
    )


# LaTeX spacing that reads as a space: "~", "\,", "\ " and runs of whitespace
_LATEX_SPACE = r"(?:\s|~|\\,|\\ )+"


def _anchor_words(anchor: str) -> list[str]:
    return re.sub(_LATEX_SPACE, " ", anchor).split()


def _occurrences(anchor: str, sentence: str) -> list[tuple[int, int]]:
    """Spans of `anchor` in `sentence` (in the original text), LaTeX spacing and
    whitespace runs counting as one space: "Open vSwitch" finds "Open~vSwitch",
    "Chen et al." finds "Chen et~al."."""
    words = [re.escape(w) for w in _anchor_words(anchor)]
    if not words:
        return []
    body = _LATEX_SPACE.join(words)
    pre = r"(?<!\w)" if re.match(r"\w", anchor) else ""
    post = r"(?!\w)" if re.search(r"\w$", anchor) else ""
    for pattern, flags in (
        (pre + body + post, 0),
        (pre + body + post, re.IGNORECASE),
        (body, re.IGNORECASE),
    ):
        found = [(m.start(), m.end()) for m in re.finditer(pattern, sentence, flags)]
        if found:
            return found
    return []


def _find_anchor(
    anchor: str, sentence: str, used: dict[str, int] | None = None
) -> tuple[int, int] | None:
    """The n-th slot with the same anchor gets the n-th occurrence (last one reused)."""
    anchor = anchor.strip()
    if not anchor:
        return None
    found = _occurrences(anchor, sentence)
    if not found:
        return None
    key = " ".join(w.lower() for w in _anchor_words(anchor))
    n = used.get(key, 0) if used is not None else 0
    if used is not None:
        used[key] = n + 1
    return found[min(n, len(found) - 1)]


def mark_cite(sentence: str, cite_at: int) -> str:
    """`sentence` with the placeholder inserted at the offset `cite_at` (clamped)."""
    at = max(0, min(cite_at, len(sentence)))
    pre, post = sentence[:at], sentence[at:]
    lead = "" if not pre or pre[-1].isspace() else " "
    trail = " " if post[:1].isalnum() else ""
    return f"{pre}{lead}{CITE_MARK}{trail}{post}"


def _user_message(
    sentence: str,
    previous: str,
    following: str,
    fixed: list[FixedCite],
    cite_at: int | None = None,
    own_names: list[str] | None = None,
) -> str:
    parts = []
    if own_names:
        parts.append(
            "The paper's own names (its own system, no citation needed for it): "
            + ", ".join(own_names)
        )
    if previous:
        parts.append(f"Previous sentence (context only): {previous}")
    if following:
        parts.append(f"Following sentence (context only): {following}")
    if fixed:
        parts.append(
            "Existing cite keys in this sentence (one slot each, set fixed_key):\n"
            + "\n".join(f"- {f.key}: {f.title}" for f in fixed)
        )
    if cite_at is not None:
        parts.append(CITE_INSTRUCTION)
        sentence = mark_cite(sentence, cite_at)
    parts.append(f"Sentence: {sentence}")
    return "\n\n".join(parts)


_THING_FROM_ANCHOR = frozenset({"name", "term", "authors"})


def _unmark(text: str) -> str:
    return " ".join(text.replace(CITE_MARK, " ").split())


def _build(item: _SlotItem, sentence: str, used: dict[str, int]) -> CiteSlot:
    """The slot of one analysis item. Its thing defaults to the anchor only for a
    name, term or authors anchor; a slot designated only through its role keeps the
    model's thing (possibly empty, which `resolve_in_context` reads as "no name").
    An anchor not found in the sentence (even allowing for LaTeX spacing) makes the
    whole sentence the span; the analysis itself (attaches_to, role, thing,
    property, form) is kept."""
    item = item.model_copy(
        update={
            "anchor_text": _unmark(item.anchor_text),
            "thing": _unmark(item.thing),
            "property": _unmark(item.property),
        }
    )  # the placeholder never reaches an anchor, a thing or a property
    span = _find_anchor(item.anchor_text, sentence, used)
    anchor = (
        sentence[span[0] : span[1]]
        if span is not None
        else " ".join(_anchor_words(item.anchor_text))
    )
    thing = item.thing.strip()
    if not thing and item.attaches_to in _THING_FROM_ANCHOR:
        thing = " ".join(_anchor_words(anchor))  # "Open~vSwitch" -> "Open vSwitch"
    if span is None:
        span, anchor = (0, len(sentence)), sentence
    return CiteSlot(
        id="",
        anchor_text=anchor,
        span=span,
        attaches_to=item.attaches_to,
        role=item.role,
        thing=thing,
        property=item.property.strip(),
        form=item.form,
        needs_citation=item.needs_citation,
        fixed_key=item.fixed_key,
        at_cite=item.at_cite,
        own_artifact=item.own_artifact,
        thing_kind=item.thing_kind,
    )


async def analyze_slots(
    sentence: str,
    llm: LLM,
    *,
    previous: str = "",
    following: str = "",
    fixed: list[FixedCite] | None = None,
    cite_at: int | None = None,
    own_names: list[str] | None = None,
) -> list[CiteSlot]:
    """The citation slots of `sentence`. `cite_at` (an offset into the sentence):
    the position of the required citation, sent to the model as a `[CITE]`
    placeholder; the slot of that spot has `at_cite` and `needs_citation` set (the
    model's `at_cite` slot, else the slot nearest to the offset). Spans always refer
    to the original sentence. `own_names`: the paper's own system names, listed in the
    prompt when known."""
    fixed = fixed or []
    keys = {f.key for f in fixed}
    try:
        resp = await llm.complete_json(
            SLOTS_SYSTEM,
            _user_message(sentence, previous, following, fixed, cite_at, own_names),
            _SlotsResponse,
        )
    except TRANSIENT_LLM_ERRORS:
        if fixed:
            return _number(_with_fixed([], sentence, fixed, keys))
        slot = whole_sentence_slot(sentence)
        slot.at_cite = cite_at is not None
        return _number([slot])
    used: dict[str, int] = {}
    slots = [_build(it, sentence, used) for it in _valid_items(resp)]
    if not slots and not fixed:
        slot = whole_sentence_slot(sentence)
        slot.needs_citation = cite_at is not None
        slots = [slot]
    if cite_at is not None:
        _mark_spot(slots, cite_at)
    # a fixed_key that is not one of this sentence's cited keys is ignored (the slot
    # stays an ordinary slot); every given key gets exactly one slot
    slots = _with_fixed(slots, sentence, fixed, keys)
    _mark_own(slots, own_names or [])
    _mark_list_items(slots)
    return _number(slots)


def _mark_own(slots: list[CiteSlot], own_names: list[str]) -> None:
    """A spot on one of the paper's own names needs no citation, whatever the model
    said (it is the authors' to describe, not to cite)."""
    own = {n.lower().lstrip("\\") for n in own_names}
    for s in slots:
        if s.at_cite or s.fixed_key is not None or not s.needs_citation:
            continue
        name = (s.thing or s.anchor_text).strip().lower()
        if s.attaches_to in ("name", "term") and name in own:
            s.needs_citation = False
            s.own_artifact = True


def _mark_list_items(slots: list[CiteSlot]) -> None:
    """Two or more open slots (searched by content, not looked up by name) in one
    sentence are list items: each is searched with its own words."""
    open_ = [s for s in slots if s.needs_citation and not s.designated]
    if len(open_) >= 2:
        for s in open_:
            s.list_item = True


def _mark_spot(slots: list[CiteSlot], cite_at: int) -> None:
    """Exactly one slot is the [CITE] spot (the model's choice, else the nearest
    span) and it needs a citation."""
    flagged = [s for s in slots if s.at_cite]
    if flagged:
        for extra in flagged[1:]:
            extra.at_cite = False
        spot = flagged[0]
    elif slots:
        spot = slots[nearest_slot(slots, cite_at)]
    else:
        return
    spot.at_cite = True
    spot.needs_citation = True


def nearest_slot(slots: list[CiteSlot], at: int) -> int:
    """Index of the slot whose span is nearest to `at`; ties go to the slot ending
    at or before `at`."""

    def key(j: int) -> tuple[int, int]:
        a, b = slots[j].span
        d = 0 if a <= at <= b else min(abs(at - a), abs(at - b))
        return d, 0 if b <= at else 1

    return min(range(len(slots)), key=key)


def _with_fixed(
    slots: list[CiteSlot], sentence: str, fixed: list[FixedCite], keys: set[str]
) -> list[CiteSlot]:
    """Every fixed key gets exactly one slot; unknown or repeated keys are cleared."""
    seen: set[str] = set()
    for s in slots:
        if s.fixed_key is not None and (s.fixed_key not in keys or s.fixed_key in seen):
            s.fixed_key = None
        elif s.fixed_key is not None:
            seen.add(s.fixed_key)
    for f in fixed:
        if f.key not in seen:
            slot = whole_sentence_slot(sentence)
            slot.fixed_key = f.key
            slots.append(slot)
    return slots


def _number(slots: list[CiteSlot]) -> list[CiteSlot]:
    for i, s in enumerate(slots, start=1):
        s.id = f"s{i}"
    return slots
