"""Slots mode orchestrator: split a text into sentences, each sentence into citation
slots, and fill every slot by the v2 rules.

Per slot: context first (the draft's own bibliography, or a reference only the
authors can supply), then the designated path (resolve the named thing, choose the
document, verify identity) or the open path (`find_open`). Every returned paper has
passed the existence gate and carries BibTeX built from its record. In evaluation,
`exclude` / `exclude_keys` / `published_before` are enforced by the tools and once
more on every result here (the draft's own entries are exempt from the cutoff only).
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from datetime import date
from typing import Literal

from pydantic import BaseModel

from citescout.agent.tools import Toolbox
from citescout.config import Settings, effective_tiers
from citescout.index import SearchFilters
from citescout.index.match import ExcludedKeys
from citescout.llm import count_tokens, is_fatal_llm_error
from citescout.models import Paper, Recommendation, ScoreBreakdown
from citescout.names import compact_run
from citescout.pipeline.bibtex import bibtex_for
from citescout.pipeline.content_check import (
    MISMATCH_NOTE,
    MOVED_NOTE,
    check_top,
)
from citescout.pipeline.content_check import enabled as content_check_on
from citescout.pipeline.context import (
    ContextHit,
    ProjectContext,
    _arxiv_ids,
    bib_key_for,
    resolve_in_context,
)
from citescout.pipeline.gate import check_existence
from citescout.pipeline.memory import SlotMemory
from citescout.pipeline.open_slots import find_open, query_section, query_title
from citescout.pipeline.run import (
    CLAIM_CONCURRENCY,
    Deps,
    PaidClaimsCapError,
    TooManyClaimsError,
    _CiteKeys,
    _first_leaf,
)
from citescout.pipeline.slots import analyze_slots, nearest_slot, whole_sentence_slot
from citescout.pipeline.things import (
    EmptyContextIndex,
    ThingGroup,
    _before_ok,
    _has_surnames,
    _slot_surnames,
    choose_document,
    resolve_thing,
    title_acronym_matches,
)
from citescout.resolve import resolve_reference
from citescout.scan import is_non_paper
from citescout.slot_models import (
    NOT_FOCUSED_NOTE,
    CiteSlot,
    PageSuggestion,
    SlotCandidate,
    SlotResult,
    unnamed_role_slot,
)

log = logging.getLogger(__name__)

MAX_SENTENCES = 12
MAX_SLOTS_PER_SENTENCE = 6  # open slots (full retrieval) per sentence
MAX_DESIGNATED_PER_SENTENCE = 24  # designated slots (name/term/author lookups)

PROPERTY_NOTE = "what the sentence says about it was not checked (abstract only)"
UNVERIFIED_NOTE = "the name was not found in the title or abstract of some candidates"
GATE_REJECTED_NOTE = "rejected by the existence check"
GATE_OUTAGE_NOTE = "could not verify (lookup failed)"
TOO_MANY_SLOTS_NOTE = (
    "not searched: more than {n} {kind} citation spots in one sentence"
)
_NEUTRAL = ScoreBreakdown(
    recency=0.0, venue_kind=0.0, ccf_tier=0.0, citations=0.0, local_citations=0.0,
    total=0.0,
)  # fmt: skip


def over_cap(slots: list[CiteSlot], keep: int | None = None) -> dict[int, str]:
    """Slots left unsearched by the per-sentence caps, by index -> note. Open and
    designated slots are counted separately, in sentence order; `keep` (the
    focused slot) is never capped."""
    seen = {True: 0, False: 0}
    out: dict[int, str] = {}
    for j, s in enumerate(slots):
        if j == keep:
            continue
        seen[s.designated] += 1
        limit = MAX_DESIGNATED_PER_SENTENCE if s.designated else MAX_SLOTS_PER_SENTENCE
        if seen[s.designated] > limit:
            kind = "designated" if s.designated else "open"
            out[j] = TOO_MANY_SLOTS_NOTE.format(n=limit, kind=kind)
    return out


class SentenceSlots(BaseModel):
    sentence: str
    offset: int  # start of the sentence in the input text
    slots: list[SlotResult]


# --- sentences ------------------------------------------------------------------

_ABBREVS = (
    "e.g.", "i.e.", "et al.", "al.", "etc.", "fig.", "figs.", "sec.", "secs.",
    "sect.", "eq.", "eqs.", "vs.", "cf.", "dr.", "prof.",
)  # fmt: skip
_CASED_ABBREVS = ("No.",)  # "the answer is no." still ends a sentence
_TERMINATORS = ".!?\u3002\uff01\uff1f"
_CJK_TERMINATORS = "\u3002\uff01\uff1f"  # end a sentence without a following space
_CLOSERS = "\"')]\u201d\u2019\u300d\u300f\uff09"
BRACE_RESET = 400  # an unclosed "{" stops counting after this many characters
_BLANK_LINE = re.compile(r"\n[ \t]*\n")


def _abbrev_before(text: str, i: int) -> bool:
    """The period at `i` ends an abbreviation (whole word; `et~al.` too) or a
    single-letter initial ("J. Smith", "U.S.")."""
    head = text[max(0, i - 8) : i + 1].replace("~", " ")
    for a, h in [(a, head.lower()) for a in _ABBREVS] + [
        (a, head) for a in _CASED_ABBREVS
    ]:
        if h.endswith(a):
            k = len(h) - len(a) - 1
            if k < 0 or not h[k].isalnum():
                return True
    prev = text[i - 1] if i > 0 else ""
    return prev.isascii() and prev.isalpha() and (i < 2 or not text[i - 2].isalnum())


def split_sentences(text: str) -> list[tuple[int, str]]:
    """(offset, sentence) pairs; never splits after the abbreviations above or a
    single-letter initial, nor inside braces (`\\cite{...}`, `{...}`). An unclosed
    "{" stops counting at a blank line or after BRACE_RESET characters. The CJK
    terminators split without a following space."""
    out: list[tuple[int, str]] = []

    def emit(start: int, end: int) -> None:
        seg = text[start:end]
        s = seg.strip()
        if s:
            out.append((start + len(seg) - len(seg.lstrip()), s))

    start, depth, i, n = 0, 0, 0, len(text)
    brace_at = 0  # the last brace seen while inside braces
    while i < n:
        ch = text[i]
        if depth and (i - brace_at > BRACE_RESET or _BLANK_LINE.match(text, i)):
            depth = 0
        if ch == "{":
            depth += 1
            brace_at = i
        elif ch == "}":
            depth = max(0, depth - 1)
            brace_at = i
        elif ch in _TERMINATORS and depth == 0:
            j = i + 1
            while j < n and text[j] in _TERMINATORS:
                j += 1
            while j < n and text[j] in _CLOSERS:
                j += 1
            cjk = any(c in _CJK_TERMINATORS for c in text[i:j])
            ends = j == n or text[j].isspace() or cjk
            if ends and not (ch == "." and j == i + 1 and _abbrev_before(text, i)):
                emit(start, j)
                start = i = j
                continue
        i += 1
    emit(start, n)
    return out


# --- evaluation guard -------------------------------------------------------------

_PREPRINT = re.compile(r"arxiv|corr\b|preprint", re.IGNORECASE)


class _Guard:
    """The paper under evaluation (nodes, keys incl. its arXiv twin) and the cutoff."""

    def __init__(
        self,
        exclude: frozenset[str],
        exclude_keys: frozenset[str],
        before: date | None,
    ) -> None:
        self.exclude = exclude
        self.exclude_keys = exclude_keys
        self.keys = ExcludedKeys(exclude_keys)
        self.before = before

    def excluded(self, p: Paper) -> bool:
        if self.keys and self.keys.paper(p):
            return True
        nodes = set()
        if p.index_id is not None:
            nodes.add(f"p:{p.index_id}")
        if p.openalex_id:
            nodes.add(f"x:{p.openalex_id}")
        return bool(nodes & self.exclude)

    def too_late(self, p: Paper) -> bool:
        return self.before is not None and not _before_ok(p, self.before)

    def blocked(self, p: Paper) -> bool:
        return self.excluded(p) or self.too_late(p)

    def entry_excluded(self, e: dict) -> bool:
        """A draft bibliography entry that is the paper under evaluation."""
        if not self.keys:
            return False
        title = re.sub(r"[{}]", "", e.get("title") or "")
        doi = (e.get("doi") or "").strip().lower() or None
        venue = " ".join(
            str(e.get(f) or "")
            for f in ("journal", "booktitle", "venue", "howpublished", "note")
        )
        ids = sorted(_arxiv_ids(e))
        preprint = bool(ids) or bool(_PREPRINT.search(venue))
        return any(
            self.keys.matches(title, doi, aid, preprint) for aid in (ids or [None])
        )

    def apply(self, res: SlotResult) -> SlotResult:
        """Drop excluded (and, except the draft's own entries, too late) papers."""
        keep = [
            c
            for c in res.candidates
            if not self.excluded(c.rec.paper)
            and (res.status == "reuse_existing" or not self.too_late(c.rec.paper))
        ]
        if len(keep) == len(res.candidates):
            return res
        update: dict = {"candidates": keep}
        if not keep and res.status in ("found", "check_needed", "needs_full_text"):
            update["status"] = "none_found"
        elif (
            res.status == "found"
            and any(c.identity is not None for c in res.candidates)
            and not any(c.identity == "verified" for c in keep)
        ):  # a designated slot whose verified candidates were all dropped
            update["status"] = "check_needed"
        return res.model_copy(update=update)


# --- identity and evidence ----------------------------------------------------------


def _name_re(name: str) -> re.Pattern | None:
    words = name.split()
    if not words:
        return None
    body = r"\s+".join(re.escape(w) for w in words)
    pre = r"(?<!\w)" if re.match(r"\w", name.strip()) else ""
    post = r"(?!\w)" if re.search(r"\w$", name.strip()) else ""
    return re.compile(pre + body + post, re.IGNORECASE)


def _abstract_spans(abstract: str) -> list[str]:
    return [s for _, s in split_sentences(abstract)]


Depth = Literal["title", "abstract"]


def _evidence(name: str, p: Paper) -> tuple[str, Depth]:
    """(span, depth): the shortest title/abstract span containing the name; the
    title when its initials spell the name; ("", "abstract") otherwise."""
    rx = _name_re(name)
    spans: list[tuple[str, Depth]] = []
    if rx is not None:

        def has(text: str) -> bool:  # as written, or hyphen/space-insensitively
            return bool(rx.search(text)) or compact_run(name, text)

        if has(p.title):
            spans.append((p.title, "title"))
        spans += [(s, "abstract") for s in _abstract_spans(p.abstract or "") if has(s)]
    if spans:
        return min(spans, key=lambda sd: len(sd[0]))
    if title_acronym_matches(name, p.title):
        return p.title, "title"
    return "", "abstract"


def _thing(slot: CiteSlot) -> str:
    return (slot.thing or slot.anchor_text).strip()


def _identity(
    slot: CiteSlot, p: Paper, from_context: bool, force_unverified: bool
) -> Literal["verified", "unverified"]:
    if force_unverified:
        return "unverified"
    if from_context:
        return "verified"
    thing = _thing(slot)
    if slot.attaches_to == "authors":
        ok = _has_surnames(p, _slot_surnames(thing))
    else:
        ok = bool(_evidence(thing, p)[0])
    return "verified" if ok else "unverified"


# --- filling one slot ---------------------------------------------------------------


def _context_hit(
    slot: CiteSlot, sentence: str, ctx: ProjectContext | None, guard: _Guard
) -> ContextHit | None:
    hit = resolve_in_context(slot, sentence, ctx)
    if (
        hit is not None
        and hit.status == "reuse_existing"
        and guard.entry_excluded(hit.entry or {})
    ):
        return None  # the paper under evaluation is never reused
    return hit


class _HitFailed:
    """The context lookup of a slot raised; carries the exception class name."""

    def __init__(self, error: str) -> None:
        self.error = error


def _safe_context_hit(
    slot: CiteSlot, sentence: str, ctx: ProjectContext | None, guard: _Guard
) -> ContextHit | None | _HitFailed:
    try:
        return _context_hit(slot, sentence, ctx, guard)
    except Exception as e:  # noqa: BLE001 - one slot never fails the others
        log.warning("slot %s context lookup failed: %s", slot.id, type(e).__name__)
        return _HitFailed(type(e).__name__)


async def fill_slot(
    slot: CiteSlot,
    sentence: str,
    deps: Deps,
    settings: Settings,
    ctx: ProjectContext | None,
    *,
    published_before: date | None = None,
    cite_keys: _CiteKeys | None = None,
    exclude: set[str] | frozenset[str] = frozenset(),
    exclude_keys: set[str] | frozenset[str] = frozenset(),
    use_llm: bool = True,
    memory: SlotMemory | None = None,
) -> SlotResult:
    """Fill one slot. Never raises (a failure is `none_found` with a note naming the
    exception class). `tokens` = the LLM tokens this slot spent. `use_llm=False`: the
    thing resolver makes no LLM call (scan audits); the open path is unchanged.
    `slot.fixed_key` is not read here. A fatal API error (`is_fatal_llm_error`:
    bad key, no balance, unknown model, bad request) is raised, not isolated.
    `memory`: a name already resolved under the same cutoff, exclusions and
    bibliography is answered from it (route `["memory"]`), and a settled result is
    stored in it (unless `settings.slots.memory` is off)."""
    guard = _Guard(frozenset(exclude), frozenset(exclude_keys), published_before)
    cite_keys = cite_keys or _CiteKeys()

    hit: ContextHit | None | object = _DECIDE
    if memory is not None and slot.needs_citation:
        got = _safe_context_hit(slot, sentence, ctx, guard)
        if not isinstance(got, _HitFailed):
            hit = got

    async def fill() -> SlotResult:
        return await _fill_slot(
            slot, sentence, deps, settings, ctx, guard, cite_keys, use_llm, hit
        )

    if hit is _DECIDE or hit is not None:  # the draft's own bibliography settles it
        return await fill()
    res = await with_memory(memory, settings, slot, ctx, guard, fill)
    if use_llm:
        # an answer taken from the name memory or the paper's session may have been
        # made by a scan that does not write (no origin check): asked now
        from citescout.pipeline.auto import mark_auto
        from citescout.pipeline.origin_check import origin_on_reuse

        s = settings.slots
        asked = await origin_on_reuse(
            res, sentence, deps.judge_llm, s.auto_cite, s.origin_check
        )
        if asked is not res:
            res = mark_auto(asked, s.auto_cite, s.origin_check)
    return res


async def with_memory(
    memory: SlotMemory | None,
    settings: Settings,
    slot: CiteSlot,
    ctx: ProjectContext | None,
    guard: _Guard,
    fill: Callable[[], Awaitable[SlotResult]],
) -> SlotResult:
    """`fill()` through the name memory (see `SlotMemory.resolve`) and, inside a paper
    session, through its orchestrator (`SessionRun.wrap`: answered claims, single-
    flight, the worker's snapshot, the event record)."""
    from citescout.pipeline.auto import mark_auto
    from citescout.pipeline.session_run import current_run

    async def named() -> SlotResult:
        if memory is None or not settings.slots.memory:
            res = await fill()
        else:
            res = await memory.resolve(
                slot,
                fill,
                before=guard.before,
                exclude=guard.exclude,
                exclude_keys=guard.exclude_keys,
                ctx=ctx,
                settings=settings,
            )
        # one-click citing: the engine's choice travels with the result
        return mark_auto(res, settings.slots.auto_cite, settings.slots.origin_check)

    run = current_run()
    if run is None:
        return await named()
    res = await run.wrap(
        slot,
        query_section.get(),
        guard.before,
        guard.exclude,
        guard.exclude_keys,
        named,
        scope=run.scope_of(sorted(ctx.entries) if ctx is not None else None, settings),
    )
    # an answer remembered from a request with the other setting carries that
    # request's marking: it is made anew for this one
    return mark_auto(res, settings.slots.auto_cite, settings.slots.origin_check)


_DECIDE = object()  # sentinel: the context step has not been run for the slot


async def _fill_slot(
    slot: CiteSlot,
    sentence: str,
    deps: Deps,
    settings: Settings,
    ctx: ProjectContext | None,
    guard: _Guard,
    cite_keys: _CiteKeys,
    use_llm: bool = True,
    hit: ContextHit | None | object = _DECIDE,
    on_first: Callable[[SlotResult], None] | None = None,
) -> SlotResult:
    """`fill_slot` with the context decision (`_context_hit`) already made, so
    `find_slots` runs `resolve_in_context` once per slot. `on_first`: called with the
    first route's result (marked `refining`) before the search agent starts on it."""
    with count_tokens() as tokens:
        try:
            if hit is _DECIDE:
                hit = (
                    _context_hit(slot, sentence, ctx, guard)
                    if slot.needs_citation
                    else None
                )
            assert hit is None or isinstance(hit, ContextHit)
            res = await _fill(
                slot, sentence, deps, settings, ctx, guard, cite_keys, use_llm, hit
            )
            from citescout.pipeline.escalate import (
                escalate,
                should_escalate,
                weak_reason,
            )

            if should_escalate(res, settings, use_llm, guard.before):
                if why := weak_reason(res, settings, guard.before):
                    # the agent reads the notes: it is told what to look for
                    res = res.model_copy(update={"notes": [*res.notes, why]})
                if on_first is not None:
                    try:
                        on_first(guard.apply(res).model_copy(update={"refining": True}))
                    except Exception as e:  # noqa: BLE001 - a callback never aborts
                        log.warning("on_first callback failed: %s", type(e).__name__)
                try:
                    res = await escalate(
                        res, sentence, deps, settings, ctx, guard, cite_keys
                    )
                except Exception as e:  # the first route's result is kept
                    if is_fatal_llm_error(e):
                        raise
                    log.warning(
                        "slot %s: search agent failed: %s", slot.id, type(e).__name__
                    )
                    res = res.model_copy(
                        update={
                            "notes": [
                                *res.notes,
                                f"search agent failed: {type(e).__name__}",
                            ]
                        }
                    )
            if use_llm and settings.slots.auto_cite and settings.slots.origin_check:
                from citescout.pipeline.origin_check import confirm_origin

                # one-click citing: a named thing is written only when the judge
                # chose its paper as the reference (see `origin_check`)
                res = await confirm_origin(res, sentence, deps.judge_llm)
            res = guard.apply(res)
        except Exception as e:  # one slot never fails the others
            if is_fatal_llm_error(e):  # bad key, no balance...: stop the whole call
                raise
            log.warning("slot %s failed: %s", slot.id, type(e).__name__)
            res = SlotResult(
                slot=slot,
                status="none_found",
                notes=[f"slot failed: {type(e).__name__}"],
            )
    res.tokens = tokens.tokens
    if tokens.failures and "llm" not in res.degraded:
        # made while a model call failed (unreachable, timed out, rate-limited): the
        # steps that needed it fell back to less, so this is not the spot's answer
        res.degraded = [*res.degraded, "llm"]
    return res


async def _fill(
    slot: CiteSlot,
    sentence: str,
    deps: Deps,
    settings: Settings,
    ctx: ProjectContext | None,
    guard: _Guard,
    cite_keys: _CiteKeys,
    use_llm: bool,
    hit: ContextHit | None,
) -> SlotResult:
    if not slot.needs_citation:
        return SlotResult(slot=slot, status="none_needed")
    if hit is not None:
        if hit.status in ("author_must_supply", "none_needed"):
            return SlotResult(
                slot=slot,
                status=hit.status,
                notes=[hit.note] if hit.note else [],
                route=["context"],
            )
        res = await _reuse(slot, hit, deps, guard)
        return res.model_copy(update={"route": ["context"]})
    if slot.designated:
        res = await _designated(
            slot, sentence, deps, settings, ctx, guard, cite_keys, use_llm
        )
        if not res.route:
            res = res.model_copy(update={"route": ["lookup"]})
        return res
    res = await _open(slot, sentence, deps, settings, ctx, guard, cite_keys)
    return res.model_copy(update={"route": ["search"]})


async def _open(
    slot: CiteSlot,
    sentence: str,
    deps: Deps,
    settings: Settings,
    ctx: ProjectContext | None,
    guard: _Guard,
    cite_keys: _CiteKeys,
) -> SlotResult:
    return await find_open(
        slot,
        sentence,
        deps,
        settings,
        ctx,
        published_before=guard.before,
        cite_keys=cite_keys,
        exclude=guard.exclude,
        exclude_keys=guard.exclude_keys,
    )


def _entry_year(e: dict) -> int | None:
    y = str(e.get("year") or "").strip()
    return int(y) if y.isdigit() else None


async def _reuse(
    slot: CiteSlot, hit: ContextHit, deps: Deps, guard: _Guard
) -> SlotResult:
    """The draft's own entry, resolved to a verified record; no search."""
    key = hit.key or ""
    e = hit.entry or {}
    notes = [hit.note] if hit.note else []

    def bare(note: str) -> SlotResult:
        return SlotResult(
            slot=slot,
            status="reuse_existing",
            notes=[*notes, note, f"existing key: {key}"],
            existing_key=key or None,
        )

    title = re.sub(r"[{}]", "", e.get("title") or "").strip()
    doi = (e.get("doi") or "").strip()
    if not key or not (title or doi):
        return bare(f"the draft's entry {key} has no title or DOI to check")
    if is_non_paper(e):
        return bare(f"the draft's entry {key} is not a paper")
    authors = [a.strip() for a in re.split(r"\s+and\s+", e.get("author") or "") if a]
    found = await resolve_reference(title, doi, _entry_year(e), authors, deps)
    if found.status != "found" or found.paper is None:
        return bare(f"the draft's entry {key} could not be resolved ({found.status})")
    outcome = await check_existence(
        found.paper,
        crossref=deps.crossref,
        dblp=deps.dblp,
        arxiv=deps.arxiv,
        openalex=deps.openalex,
    )
    if outcome.status != "verified" or outcome.paper is None:
        return bare(f"the draft's entry {key} could not be verified ({outcome.status})")
    paper = outcome.paper
    if guard.excluded(found.paper) or guard.excluded(paper):
        return SlotResult(slot=slot, status="none_found", notes=notes)
    evidence, depth = _evidence(_thing(slot), paper)
    rec = Recommendation(
        paper=paper,
        cite_key=key,
        bibtex=await bibtex_for(paper, key, deps.dblp),
        verdict="supports",
        reason=f"already cited in the draft as {key}",
        evidence=evidence,
        depth=depth,
        score=_NEUTRAL,
    )
    return SlotResult(
        slot=slot,
        status="reuse_existing",
        candidates=[SlotCandidate(rec=rec, existing_bib_key=key)],
        notes=notes,
        existing_key=key,
    )


def _from_context(group: ThingGroup) -> dict[int, bool]:
    """id(paper) -> the context index cited it for the name."""
    if len(group.nodes) != len(group.papers):
        return {}
    return {
        id(p): group.cited_counts.get(n, 0) > 0
        for p, n in zip(group.papers, group.nodes, strict=True)
    }


def _toolbox(deps: Deps, settings: Settings, guard: _Guard) -> Toolbox:
    """The index tools of one slot: the call's cutoff and exclusions apply."""
    before = guard.before
    return Toolbox(
        deps.index,
        deps.embedder,
        deps.sources,
        SearchFilters(published_before=before) if before else None,
        exclude=guard.exclude,
        exclude_keys=guard.exclude_keys,
        ablation=settings.ablation,
        extra_tiers=effective_tiers(settings),
    )


TOOL_PAGE_NOTE = "no paper introduces {thing}; a web page is usually cited"
_TOOL_KINDS = frozenset({"software", "dataset", "documentation", "standard"})


async def _tool_pages(
    slot: CiteSlot, sentence: str, deps: Deps, settings: Settings
) -> list[PageSuggestion]:
    """Official pages of a named tool or documentation that no paper introduces and
    no earlier paper cited (Wikidata / GitHub; not cutoff-aware). Never raises except
    fatal LLM errors; `[]` when off, not a name-like thing, or nothing found."""
    lookup = deps.tools
    if lookup is None or not settings.tools.enabled:
        return []
    if slot.own_artifact or slot.attaches_to == "described_work":
        return []
    if unnamed_role_slot(slot, sentence):
        return []
    thing = _thing(slot)
    if not thing:
        return []
    if not (slot.thing_kind in _TOOL_KINDS or slot.attaches_to == "name"):
        return []
    try:
        return (await lookup.find(thing, slot.thing_kind))[:3]
    except Exception as e:  # a failing lookup never loses the result
        if is_fatal_llm_error(e):
            raise
        log.info("tool lookup failed for %r (%r)", thing, e)
        return []


async def _designated(
    slot: CiteSlot,
    sentence: str,
    deps: Deps,
    settings: Settings,
    ctx: ProjectContext | None,
    guard: _Guard,
    cite_keys: _CiteKeys,
    use_llm: bool,
) -> SlotResult:
    before = guard.before
    tools = _toolbox(deps, settings, guard)
    resolution = await resolve_thing(
        slot,
        sentence,
        tools,
        deps.fast_llm if use_llm else None,
        deps.context_index or EmptyContextIndex(),
        before=before,
    )
    notes = list(resolution.notes)
    if not resolution.groups:
        tool_pages = await _tool_pages(slot, sentence, deps, settings)
        if tool_pages and slot.thing_kind in _TOOL_KINDS:
            thing = _thing(slot)
            return SlotResult(
                slot=slot,
                status="needs_non_paper_source",
                pages=tool_pages,
                notes=[*notes, TOOL_PAGE_NOTE.format(thing=thing)],
                route=["lookup"],
            )
        # a work / unknown name keeps the old path (the paper may be found by the
        # open search or the agent); the pages found are only attached to its result

        def attach(res: SlotResult) -> SlotResult:
            if not tool_pages:
                return res
            return res.model_copy(update={"pages": [*res.pages, *tool_pages]})

        fallback = ["lookup", "search"]
        if slot.attaches_to == "described_work":
            single = slot.model_copy(update={"form": "single"})
            res = await _open(single, sentence, deps, settings, ctx, guard, cite_keys)
            return attach(
                res.model_copy(
                    update={"notes": [*notes, *res.notes], "route": fallback}
                )
            )
        if slot.attaches_to == "term":
            # the name lookup found nothing: search the sentence, keeping the form
            res = await _open(slot, sentence, deps, settings, ctx, guard, cite_keys)
            return attach(
                res.model_copy(
                    update={"notes": [*notes, *res.notes], "route": fallback}
                )
            )
        if unnamed_role_slot(slot, sentence):
            # a class named only through its role (own_artifact false): no thing to
            # resolve, the open search finds the examples
            res = await _open(slot, sentence, deps, settings, ctx, guard, cite_keys)
            return attach(
                res.model_copy(
                    update={"notes": [*notes, *res.notes], "route": fallback}
                )
            )
        return attach(SlotResult(slot=slot, status="none_found", notes=notes))

    force_unverified = any(n.startswith("check:") for n in notes)
    choices = [choose_document(g, slot, sentence) for g in resolution.groups]
    pages: dict[str, PageSuggestion] = {}
    items: list[tuple[Paper, bool]] = []
    for g, choice in zip(resolution.groups, choices, strict=True):
        if choice.note:
            notes.append(choice.note)
        for pg in choice.pages:
            pages.setdefault(pg.url, pg)
        ctx_of = _from_context(g)
        items += [(p, ctx_of.get(id(p), False)) for p in choice.papers]

    cands: list[SlotCandidate] = []
    from_ctxs: list[bool] = []  # parallel to `cands`
    seen: set[str] = set()
    rejected = unverified = 0
    for paper, from_ctx in items:
        if guard.blocked(paper):
            continue
        outcome = await check_existence(
            paper,
            crossref=deps.crossref,
            dblp=deps.dblp,
            arxiv=deps.arxiv,
            openalex=deps.openalex,
        )
        if outcome.status == "rejected":
            rejected += 1
            continue
        if outcome.status != "verified" or outcome.paper is None:
            unverified += 1  # a lookup outage: never returned unverified
            continue
        v = outcome.paper
        if guard.blocked(v) or v.key in seen:
            continue
        seen.add(v.key)
        identity = _identity(slot, v, from_ctx, force_unverified)
        evidence, depth = _evidence(_thing(slot), v)
        cite_key, bibtex = await cite_keys.get(v, deps.dblp)
        rec = Recommendation(
            paper=v,
            cite_key=cite_key,
            bibtex=bibtex,
            verdict="supports" if identity == "verified" else "partial",
            reason=(
                f"the work named {_thing(slot)!r}"
                if identity == "verified"
                else f"a candidate for {_thing(slot)!r}; identity not confirmed"
            ),
            evidence=evidence,
            depth=depth,
            score=_NEUTRAL,
        )
        cands.append(
            SlotCandidate(
                rec=rec, identity=identity, existing_bib_key=bib_key_for(v, ctx)
            )
        )
        from_ctxs.append(from_ctx)

    page_list = list(pages.values())
    # `found` needs >= 1 identity-verified candidate and neither an "ambiguous" nor
    # a "check:" note (R11); otherwise the candidates are listed as `check_needed`
    doubt = any(n.startswith(("ambiguous", "check:")) for n in notes)
    page_first = bool(page_list) and (choices[0].prefer_page or not cands)
    some_unverified = any(c.identity == "unverified" for c in cands)  # before the check
    fit_confirmed = mismatched = False
    if (
        use_llm
        and not page_first
        and not doubt
        and any(c.identity == "verified" for c in cands)
        and content_check_on(slot, settings.slots.content_check)
    ):
        cands, fit_confirmed, mismatched = await check_top(
            slot,
            sentence,
            cands,
            deps.fast_llm,
            is_ok=lambda c: c.identity == "verified",
            skip=from_ctxs,
        )
        if mismatched:
            # after a "no", only a later explicit "yes" keeps the result `found`
            notes.append(MOVED_NOTE if fit_confirmed else MISMATCH_NOTE)
            doubt = any(n.startswith(("ambiguous", "check:")) for n in notes)

    if not cands and unverified:
        notes.append(GATE_OUTAGE_NOTE)
    if not cands and rejected:
        notes.append(GATE_REJECTED_NOTE)
    if some_unverified:
        notes.append(UNVERIFIED_NOTE)
    if (
        slot.property.strip()
        and not fit_confirmed
        and any(c.identity == "verified" for c in cands)
    ):
        notes.append(PROPERTY_NOTE)
    if page_first:
        status = "needs_non_paper_source"
    elif cands and any(c.identity == "verified" for c in cands) and not doubt:
        status = "found"
    elif cands:  # listed, but the author must confirm which work is meant
        status = "check_needed"
    else:
        status = "none_found"
    return SlotResult(
        slot=slot, status=status, candidates=cands, pages=page_list, notes=notes
    )


# --- the whole text -------------------------------------------------------------------


async def _find_slots(
    text: str,
    deps: Deps,
    settings: Settings,
    *,
    project: ProjectContext | None = None,
    published_before: date | None = None,
    exclude: set[str] | frozenset[str] = frozenset(),
    exclude_keys: set[str] | frozenset[str] = frozenset(),
    on_result: Callable[[SentenceSlots], None] | None = None,
    on_partial: Callable[[list[SentenceSlots]], None] | None = None,
    context_before: str = "",
    context_after: str = "",
    focus_at: int | None = None,
    memory: SlotMemory | None = None,
) -> list[SentenceSlots]:
    """Slots and their results for every sentence of `text`, in order.

    `context_before` / `context_after`: the neighbours of `text` in its document;
    given to slot analysis as the previous sentence of the first and the following
    sentence of the last sentence of `text` (neighbours inside `text` win). No
    slots are made for them.

    One slot-analysis call per sentence (with its neighbours as context), then every
    slot is filled (`fill_slot`). On a paid LLM endpoint, each slot that triggers
    retrieval (it needs a citation and the draft does not settle it) counts as one
    claim against `Settings.max_paid_claims`; the cap is checked before any
    retrieval. The slot-analysis tokens go to the sentence's first slot.

    At most CLAIM_CONCURRENCY slots are filled at once across all sentences (slot
    analysis has its own limit of the same size; no permit is held while waiting
    for another). Open slots beyond MAX_SLOTS_PER_SENTENCE and designated ones beyond
    MAX_DESIGNATED_PER_SENTENCE in one sentence (never the focused one) are returned
    as `none_found` with a note, without retrieval and without being counted. A
    failing `on_result` callback is logged and ignored.

    `focus_at` (an offset into `text`): only the sentence containing it is analysed
    (and returned), and only its slot nearest to the offset is filled (ties: the
    slot ending at or before the offset); the other slots come back `none_found`
    with NOT_FOCUSED_NOTE, without retrieval and not counted against the paid cap.

    `on_partial`: called once, when every slot has a first result and at least one
    is still with the search agent: every sentence with each slot's result so far
    (`refining` on the slots the agent is working on). A failing callback is logged
    and ignored. The return value is the final result, as without it.

    `memory`: a lookup-type slot naming something already resolved in this memory
    (same cutoff, exclusions and bibliography) is answered from it; the first
    occurrence is resolved once even when sentences are filled concurrently. None
    (the default, and the evaluation's setting): no reuse.
    """
    sentences = split_sentences(text)
    if len(sentences) > MAX_SENTENCES:
        raise TooManyClaimsError(
            f"too many claims ({len(sentences)} > {MAX_SENTENCES}); pass a paragraph, "
            "or use `citescout scan` for a whole paper"
        )
    exclude, exclude_keys = frozenset(exclude), frozenset(exclude_keys)
    guard = _Guard(exclude, exclude_keys, published_before)
    sentence_limit = asyncio.Semaphore(CLAIM_CONCURRENCY)  # slot analysis
    slot_limit = asyncio.Semaphore(CLAIM_CONCURRENCY)  # slot filling, all sentences

    async def analyze(i: int) -> tuple[list[CiteSlot], int, list[str]]:
        sent = sentences[i][1]
        notes: list[str] = []
        async with sentence_limit:
            with count_tokens() as tokens:
                try:
                    slots = await analyze_slots(
                        sent,
                        deps.fast_llm,
                        previous=sentences[i - 1][1] if i > 0 else context_before,
                        following=(
                            sentences[i + 1][1]
                            if i + 1 < len(sentences)
                            else context_after
                        ),
                        cite_at=(
                            None if focus_at is None else focus_at - sentences[i][0]
                        ),
                        own_names=project.own_names if project else None,
                    )
                except Exception as e:  # fall back to today's unit
                    if is_fatal_llm_error(e):
                        raise
                    log.warning("slot analysis failed: %s", type(e).__name__)
                    slots = [whole_sentence_slot(sent)]
                    notes.append(f"slot analysis failed: {type(e).__name__}")
        for s in slots:
            s.fixed_key = None  # no existing cites were given in find
        return slots or [whole_sentence_slot(sent)], tokens.tokens, notes

    if focus_at is None:
        chosen = list(range(len(sentences)))
    elif sentences:  # the sentence containing the offset (else the nearest one)
        chosen = [
            min(
                range(len(sentences)),
                key=lambda i: max(
                    sentences[i][0] - focus_at,
                    focus_at - (sentences[i][0] + len(sentences[i][1])),
                    0,
                ),
            )
        ]
    else:
        chosen = []
    analyzed = await _gather([analyze(i) for i in chosen])
    focus: list[int | None] = [None] * len(analyzed)
    if focus_at is not None:
        for k, i in enumerate(chosen):
            slots_k = analyzed[k][0]
            marked = [j for j, s in enumerate(slots_k) if s.at_cite]
            focus[k] = (
                marked[0]
                if marked
                else _nearest_slot(slots_k, focus_at - sentences[i][0])
            )

    capped = [
        over_cap(slots, focus[k] if focus_at is not None else None)
        for k, (slots, _, _) in enumerate(analyzed)
    ]

    def live(k: int, j: int) -> bool:  # the slot is searched (focus, cap aside)
        return focus_at is None or focus[k] == j

    # the context decision of each searched slot, made once (None: settled by
    # needs_citation, or not decided); slots beyond the cap are not searched
    hits: list[list[ContextHit | None | _HitFailed]] = [
        [
            _safe_context_hit(s, sentences[chosen[k]][1], project, guard)
            if j not in capped[k] and s.needs_citation and live(k, j)
            else None
            for j, s in enumerate(slots)
        ]
        for k, (slots, _, _) in enumerate(analyzed)
    ]
    if settings.is_paid():
        n = sum(
            1
            for k, ((slots, _, _), row) in enumerate(zip(analyzed, hits, strict=True))
            for j, (s, hit) in enumerate(zip(slots, row, strict=True))
            if j not in capped[k]
            and live(k, j)
            and s.needs_citation
            and not isinstance(hit, _HitFailed)
            and hit is None
        )
        total = deps.paid_claims + n
        if total > settings.max_paid_claims:
            done = f" ({deps.paid_claims} already counted)" if deps.paid_claims else ""
            raise PaidClaimsCapError(
                f"{n} claims{done} exceed max_paid_claims="
                f"{settings.max_paid_claims} for a paid LLM endpoint; use fewer claims "
                "or raise max_paid_claims"
            )
        deps.paid_claims = total

    cite_keys = _CiteKeys()
    if project is not None:
        cite_keys.taken |= set(project.entries)  # generated keys never clash

    # early results for `on_partial`: (sentence k, slot j) -> first result
    first: dict[tuple[int, int], SlotResult] = {}
    n_slots = sum(len(slots) for slots, _, _ in analyzed)
    partial_sent = False

    def record(k: int, j: int, res: SlotResult) -> None:
        nonlocal partial_sent
        if on_partial is None or partial_sent or (k, j) in first:
            return
        first[(k, j)] = res
        if len(first) < n_slots or not any(r.refining for r in first.values()):
            return
        partial_sent = True
        snapshot = [
            SentenceSlots(
                sentence=sentences[chosen[i]][1],
                offset=sentences[chosen[i]][0],
                slots=[first[(i, jj)] for jj in range(len(analyzed[i][0]))],
            )
            for i in range(len(analyzed))
        ]
        try:
            on_partial(snapshot)
        except Exception as e:  # noqa: BLE001 - a callback never aborts the run
            log.warning("on_partial callback failed: %s", type(e).__name__)

    async def fill(
        s: CiteSlot, k: int, j: int, sent: str, hit: ContextHit | None | _HitFailed
    ) -> SlotResult:
        res = await fill_one(s, k, j, sent, hit)
        record(k, j, res)  # no-op when the slot already reported an early result
        return res

    async def fill_one(
        s: CiteSlot, k: int, j: int, sent: str, hit: ContextHit | None | _HitFailed
    ) -> SlotResult:
        if not live(k, j):  # outside the requested spot: no retrieval, not counted
            return SlotResult(slot=s, status="none_found", notes=[NOT_FOCUSED_NOTE])
        if isinstance(hit, _HitFailed):  # the context lookup raised: only this slot
            return SlotResult(
                slot=s, status="none_found", notes=[f"slot failed: {hit.error}"]
            )
        if j in capped[k]:  # no retrieval, not counted
            return SlotResult(slot=s, status="none_found", notes=[capped[k][j]])

        async def run() -> SlotResult:
            async with slot_limit:  # one permit per slot, never held with another
                return await _fill_slot(
                    s,
                    sent,
                    deps,
                    settings,
                    project,
                    guard,
                    cite_keys,
                    hit=hit,
                    on_first=lambda r: record(k, j, r),
                )

        if hit is not None:  # the draft's own bibliography settles it: cheap
            return await run()
        # the memory's key lock is taken before a permit, so a waiter holds none
        return await with_memory(memory, settings, s, project, guard, run)

    async def one(k: int) -> SentenceSlots:
        offset, sent = sentences[chosen[k]]
        slots, tokens, notes = analyzed[k]
        results = list(
            await asyncio.gather(
                *(
                    fill(s, k, j, sent, hit)
                    for j, (s, hit) in enumerate(zip(slots, hits[k], strict=True))
                )
            )
        )
        t0 = focus[k] or 0  # the analysis tokens go to the focused (else first) slot
        first = results[t0]
        results[t0] = first.model_copy(
            update={"tokens": first.tokens + tokens, "notes": [*notes, *first.notes]}
        )
        out = SentenceSlots(sentence=sent, offset=offset, slots=results)
        if on_result is not None:
            try:
                on_result(out)
            except Exception as e:  # noqa: BLE001 - a callback never aborts the run
                log.warning("on_result callback failed: %s", type(e).__name__)
        return out

    return await _gather([one(k) for k in range(len(analyzed))])


def _nearest_slot(slots: list[CiteSlot], at: int) -> int | None:
    return nearest_slot(slots, at) if slots else None


async def _gather(coros: list) -> list:
    """Run concurrently; the first failure cancels the rest and is raised as is."""
    try:
        async with asyncio.TaskGroup() as tg:
            tasks = [tg.create_task(c) for c in coros]
    except BaseExceptionGroup as eg:
        raise _first_leaf(eg) from None
    return [t.result() for t in tasks]


async def find_slots(
    text: str,
    deps: Deps,
    settings: Settings,
    *,
    section: str = "",
    doc_title: str = "",
    session_run=None,
    **kwargs,
) -> list[SentenceSlots]:
    """`_find_slots` (see there for every other argument) with the sentence's
    `section` and the `doc_title` (used when there is no project context) known to
    the open slots' vector queries (`open_slots.vector_context`)."""
    from citescout.pipeline.paper_memory import mark_own_work, paper_memory, using_paper
    from citescout.pipeline.session_run import using_run

    mem = None
    if settings.slots.paper_memory:
        mem = await paper_memory(
            kwargs.get("project"),
            deps.index if deps is not None else None,
            before=kwargs.get("published_before"),
            exclude=frozenset(kwargs.get("exclude") or ()),
        )
    ts, tt = query_section.set(section), query_title.set(doc_title)
    try:
        with (
            using_paper(mem, session_run, freeze=settings.slots.freeze_prefix),
            using_run(session_run),
        ):
            out = await _find_slots(text, deps, settings, **kwargs)
            if session_run is not None:
                await session_run.finish()
            return mark_own_work(out, mem)
    finally:
        query_section.reset(ts)
        query_title.reset(tt)
