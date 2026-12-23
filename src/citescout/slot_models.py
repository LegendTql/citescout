"""Types for the "slots" engine mode: citation spots within a sentence."""

from __future__ import annotations

import builtins
from typing import Literal

from pydantic import BaseModel, computed_field

from citescout.models import Recommendation
from citescout.names import has_name_token

AttachesTo = Literal[
    "name", "term", "authors", "described_work", "class", "claim", "fact"
]
Role = Literal[
    "use", "baseline", "compare", "credit", "example", "support", "background"
]
ThingKind = Literal[
    "work", "software", "dataset", "documentation", "standard", "unknown"
]
Form = Literal["single", "examples", "exhaustive", "support"]
# why the sentence needs this citation (`docs/superpowers/specs/2026-12-22-citation-
# purpose-design.md`): the reason fixes where the citation goes, what kind of work it
# needs and how many (`REASON_SHAPE`)
Reason = Literal[
    "name", "authors", "study", "technique", "category", "claim", "fact", "prior_work"
]
# reason -> (attaches_to, form, role when the model gives none)
REASON_SHAPE: dict[str, tuple[str, str, str]] = {
    "name": ("name", "single", "example"),
    "authors": ("authors", "single", "support"),
    "study": ("described_work", "single", "support"),
    "technique": ("term", "single", "credit"),
    "category": ("class", "examples", "example"),
    "claim": ("claim", "support", "support"),
    "fact": ("fact", "single", "support"),
    "prior_work": ("class", "examples", "background"),
}
SlotStatus = Literal[
    "found",
    "check_needed",  # candidates listed, but no identity verified / ambiguous / "check:"
    "reuse_existing",
    "author_must_supply",
    "none_needed",
    "needs_full_text",
    "needs_non_paper_source",
    "none_found",
]

NOT_FOCUSED_NOTE = "not searched: outside the requested spot"  # find_slots(focus_at=)

FORM_COUNTS: dict[Form, tuple[int, int]] = {
    "single": (1, 1),
    "examples": (2, 5),
    "exhaustive": (3, 10),
    "support": (1, 3),
}

# works for a category or a body of earlier work in the introduction or in related
# work (`CiteSlot.wide`): in top systems papers such spots carry 4-7 works
WIDE_MAX = 7
# examples elsewhere (background, design, evaluation): authors write 2-3 (a category in
# background or the body: median 2, at most 3 in 38 of 51 brackets), and an item of a
# list of applications, domains or methods takes 1-2 (1 in 20 of 35 items, never more
# than 4) (docs/research/2026-12-23-citation-study-wave2.md)
NARROW_MAX = 3
LIST_ITEM_MAX = 2

# candidates a client shows for a slot before "show more": what its form asks for,
# at least 3 and at most 10 (the rest of the list stays available)
SHOW_MIN, SHOW_MAX = 3, 10


def shown_count(need_max: int) -> int:
    return min(SHOW_MAX, max(SHOW_MIN, need_max))


_DESIGNATED_ATTACHES = {"name", "term", "authors", "described_work"}
_DESIGNATED_ROLES = {"use", "baseline", "compare"}


class CiteSlot(BaseModel):
    id: str
    anchor_text: str
    span: tuple[int, int]
    attaches_to: AttachesTo
    role: Role
    thing: str = ""
    property: str = ""
    form: Form
    needs_citation: bool = True
    fixed_key: str | None = None  # scan: the existing cite key this slot describes
    # set by slot analysis when the caller gave the position of the citation
    # (`cite_at`): this is the slot of that spot
    at_cite: bool = False
    # the thing is the authors' own, or an unnamed tool/setup/dataset only they can
    # identify (the model's judgement; "a class of public datasets" is not)
    own_artifact: bool = False
    # the model's reading of what the named thing is (engine only, not in the API)
    thing_kind: ThingKind = "unknown"
    # a spot on a name, term, authors or described work: the sentence states something
    # that comes from that work (what it is, does, proposes, reports or provides);
    # False when it only names it while saying something of the paper's own (its
    # results about it, its own use of it). One-click citing writes a False spot only
    # where the paper first cites that work (engine only, not in the API)
    attributes: bool = True
    # why the sentence needs it (None: an analysis made before reasons existed)
    reason: Reason | None = None
    # a "prior works" phrase: the named works it stands for, read from the paragraph;
    # they are cited there with the keys they got (engine only, not in the API)
    refers_to: list[str] = []
    # one of several open slots of its sentence (engine only): searched with its own
    # anchor and property, since the whole sentence would give every slot the same
    # results
    list_item: bool = False
    # a category or a body of earlier work in the introduction or in related work,
    # where authors give more works (engine only): up to WIDE_MAX of them
    wide: bool = False

    @computed_field  # type: ignore[prop-decorator]
    @builtins.property
    def designated(self) -> bool:
        return (
            self.attaches_to in _DESIGNATED_ATTACHES or self.role in _DESIGNATED_ROLES
        )

    @computed_field  # type: ignore[prop-decorator]
    @builtins.property
    def need_min(self) -> int:
        return FORM_COUNTS[self.form][0]

    @computed_field  # type: ignore[prop-decorator]
    @builtins.property
    def need_max(self) -> int:
        top = FORM_COUNTS[self.form][1]
        if self.form != "examples":
            return top
        if self.list_item:  # also in the introduction and related work
            return LIST_ITEM_MAX
        if self.wide:
            return max(top, WIDE_MAX)
        if self.reason == "prior_work":  # the owner's rule: up to 5 of the works meant
            return top
        return min(top, NARROW_MAX)


def unnamed_role_slot(slot: CiteSlot, sentence: str) -> bool:
    """A slot designated only through its role (use / baseline / compare on a class,
    claim or fact) whose thing and anchor contain no name-like token ("We use an
    in-house simulator", "We compare to a simple baseline"). Only the author can
    supply its reference: it is `author_must_supply` and never reaches the thing
    resolver (nor its LLM proposal)."""
    return (
        slot.role in _DESIGNATED_ROLES
        and slot.attaches_to not in _DESIGNATED_ATTACHES
        and not has_name_token(slot.thing, sentence)
        and not has_name_token(slot.anchor_text, sentence)
    )


class PageSuggestion(BaseModel):
    title: str
    url: str
    raw_reference: str
    times_cited: int
    bibtex: str
    found_by: str = ""  # "" (earlier papers / Wikidata / GitHub) or "web search"
    # False: a general web search result nothing confirmed as the official page of the
    # thing named; it is shown to the author and never written by one-click citing
    verified: bool = True


class SlotCandidate(BaseModel):
    rec: Recommendation
    identity: Literal["verified", "unverified"] | None = None
    property_confirmed: bool | None = None
    # one-click citing (`pipeline.origin_check`): the judge chose this paper as THE
    # reference for the named thing (True), or looked at it and did not (False)
    origin: bool | None = None
    existing_bib_key: str | None = None
    own_work: bool = False  # one of the draft authors' own earlier papers


RouteStep = Literal["context", "lookup", "search", "agent", "memory"]


class AgentUse(BaseModel):
    steps: int = 0
    tools: list[str] = []
    tokens: int = 0
    stopped: str = ""
    rejections: int = 0  # answers the verifier rejected (pair mode)
    effort: str = ""  # "low" | "medium" | "high" ("" = no level: agent_max_steps)
    # the budget ran out and the agent got one forced last turn (`agent_last_step`);
    # `stopped` then says how that turn ended ("answer", "give_up" or the budget)
    last_step: bool = False


class SlotResult(BaseModel):
    slot: CiteSlot
    status: SlotStatus
    candidates: list[SlotCandidate] = []
    pages: list[PageSuggestion] = []
    notes: list[str] = []
    tokens: int = 0
    degraded: list[str] = []  # sources that failed during the search
    existing_key: str | None = None  # reuse_existing: the draft's own key
    route: list[RouteStep] = []  # the paths that ran, in order; [] = none searched
    agent: AgentUse | None = None
    # an early result (`find_slots(on_partial=...)`): the search agent is still
    # working on this slot, a final result follows
    refining: bool = False
    # one-click citing (`pipeline.auto`): the keys to cite here without review at the
    # run has `slots.auto_cite` on, and the group they come from
    auto_keys: list[str] = []
    auto_reason: str = ""
