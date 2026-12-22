"""Escalation: a slot the cheap path left `none_found` / `check_needed` goes to the
slot agent, and its answer is verified in code before it can make the slot `found`.

Verification (never trusts the agent): the answer's nodes are fetched through the
call's `Toolbox` (cutoff, exclusions), each record passes the existence check and the
guard; a lookup-type slot then gets the identity check of the lookup path, a
search-type slot the relevance judge of the search path. `found` needs at least one
identity-verified / property-confirmed agent candidate.
"""

from __future__ import annotations

from datetime import date

from citescout.agent.effort import pick_effort
from citescout.agent.slot_agent import make_verifier, norm_url, run_slot_agent
from citescout.config import Settings
from citescout.models import Claim, Paper, Recommendation
from citescout.pipeline.content_check import (
    MISMATCH_NOTE,
    MOVED_NOTE,
    check_top,
)
from citescout.pipeline.content_check import enabled as content_check_on
from citescout.pipeline.context import ProjectContext, bib_key_for
from citescout.pipeline.fulltext_check import confirm_in_fulltext
from citescout.pipeline.gate import check_existence, confirm_evidence
from citescout.pipeline.open_slots import (
    _KIND,
    FULLTEXT_NOTE,
    UNCONFIRMED_NOTE,
    fact_number_confirmed,
    open_query_text,
)
from citescout.pipeline.relevance import judge
from citescout.pipeline.run import Deps, _CiteKeys
from citescout.pipeline.slot_run import (
    _NEUTRAL,
    UNVERIFIED_NOTE,
    _evidence,
    _Guard,
    _identity,
    _thing,
    _toolbox,
)
from citescout.pipeline.things import EmptyContextIndex
from citescout.slot_models import (
    CiteSlot,
    SlotCandidate,
    SlotResult,
    unnamed_role_slot,
)

ESCALATE_STATUSES = {"none_found", "check_needed"}
FOUND_NOTE = "found by the search agent"
NOTHING_NOTE = "the search agent found nothing better"
_LOOKUP_ATTACHES = {"name", "authors", "term"}
_LOOKUP_ROLES = {"use", "baseline", "compare"}


STALE_NOTE = (
    "all results are from {year} or earlier; the search agent looked for newer work"
)
UNCONFIRMED_WEAK_NOTE = (
    "no result was confirmed to fit; the search agent looked for better matches"
)
_BODY_FORMS = {"examples", "exhaustive"}


def weak_reason(res: SlotResult, settings: Settings, before: date | None) -> str | None:
    """Why a `found` body-of-work slot (attaches to a class, a few or all works fit)
    should still go to the agent, or None. Weak: no candidate is confirmed to fit, or
    every dated candidate is `stale_years` or more older than the cutoff (this year
    without one): a body of work cited in a recent paper should reach recent work."""
    slot = res.slot
    if (
        not settings.slots.escalate_weak
        or res.status != "found"
        or slot.attaches_to != "class"
        or slot.form not in _BODY_FORMS
        or not res.candidates
        or "agent" in res.route
    ):
        return None
    if not any(c.property_confirmed for c in res.candidates):
        return UNCONFIRMED_WEAK_NOTE
    years = [c.rec.paper.year for c in res.candidates if c.rec.paper.year]
    if settings.slots.stale_years and years and len(years) == len(res.candidates):
        newest = max(years)
        ref = (before or date.today()).year
        if ref - newest >= settings.slots.stale_years:
            return STALE_NOTE.format(year=newest)
    return None


def should_escalate(
    res: SlotResult, settings: Settings, use_llm: bool, before: date | None = None
) -> bool:
    """Escalation is on, a model is allowed, a route ran, and it left an open status
    or weak results for a body of work (`weak_reason`)."""
    if not (settings.slots.escalate and use_llm and res.route):
        return False
    return (
        res.status in ESCALATE_STATUSES
        or weak_reason(res, settings, before) is not None
    )


def _lookup_type(slot: CiteSlot, sentence: str) -> bool:
    """Checked by identity (a named thing, authors, a term, or a role on a named
    thing); the rest are judged on what the sentence says."""
    if unnamed_role_slot(slot, sentence):
        return False
    return slot.attaches_to in _LOOKUP_ATTACHES or slot.role in _LOOKUP_ROLES


async def escalate(
    res: SlotResult,
    sentence: str,
    deps: Deps,
    settings: Settings,
    ctx: ProjectContext | None,
    guard: _Guard,
    cite_keys: _CiteKeys,
) -> SlotResult:
    """Run the agent on `res.slot` and merge its verified answer into `res`.
    Raises only what `run_slot_agent` / the verification raise (the caller keeps
    `res` on failure)."""
    slot = res.slot
    tools = _toolbox(deps, settings, guard)
    prior = guard.apply(res)
    mode = settings.slots.agent_effort
    effort = pick_effort(slot, prior, sentence) if mode == "auto" else mode
    answer = await run_slot_agent(
        slot,
        sentence,
        tools,
        deps.fast_llm,
        deps.context_index or EmptyContextIndex(),
        settings.slots,
        prior=prior,
        before=guard.before,
        effort=effort,
        fulltext=deps.fulltext if settings.fulltext.enabled else None,
        passages_k=settings.fulltext.passages,
        page_lookup=deps.tools if settings.tools.enabled else None,
        verifier=(
            make_verifier(deps.judge_llm)
            if settings.slots.agent_mode == "pair"
            else None
        ),
    )
    papers = answer.papers  # the records the agent was shown (index or web)
    # what ran degraded while the agent worked belongs to the spot's result: a search
    # without vectors or a tool that failed because of a bug makes it not final
    degraded = list(dict.fromkeys([*res.degraded, *answer.degraded]))

    verified: list[Paper] = []
    seen: set[str] = set()
    for paper in papers:
        if guard.blocked(paper):
            continue
        outcome = await check_existence(
            paper,
            crossref=deps.crossref,
            dblp=deps.dblp,
            arxiv=deps.arxiv,
            openalex=deps.openalex,
        )
        v = outcome.paper
        if outcome.status != "verified" or v is None:
            continue  # rejected, or a lookup outage: never returned
        if guard.blocked(v) or v.key in seen:
            continue
        seen.add(v.key)
        verified.append(v)

    fulltext_note = False
    if _lookup_type(slot, sentence):
        cands = await _lookup_candidates(slot, verified, deps, ctx, cite_keys)
    else:
        cands = await _search_candidates(
            slot, sentence, verified, deps, settings, ctx, cite_keys
        )
        n_before = sum(1 for c in cands if _ok(c))
        cands = await confirm_in_fulltext(slot, sentence, cands, deps, settings)
        if sum(1 for c in cands if _ok(c)) > n_before:
            fulltext_note = True

    route = [*res.route, "agent"]
    # Pages are web references, not papers: the guard does not drop them, and the
    # context index already applied the call's exclude_keys to what the agent saw.
    pages = list(res.pages)
    have_pages = {norm_url(p.url) for p in pages}
    for pg in answer.pages:
        if norm_url(pg.url) not in have_pages:
            have_pages.add(norm_url(pg.url))
            pages.append(pg)
    if not cands:
        if answer.pages:
            return res.model_copy(
                update={
                    "status": "needs_non_paper_source",
                    "pages": pages,
                    "route": route,
                    "agent": answer.use,
                    "degraded": degraded,
                    "notes": [*res.notes, FOUND_NOTE],
                }
            )
        return res.model_copy(
            update={
                "route": route,
                "agent": answer.use,
                "degraded": degraded,
                "notes": [*res.notes, NOTHING_NOTE],
            }
        )
    n_unverified = sum(1 for c in cands if not _ok(c))  # before the content check
    mismatched = confirmed = False
    if (
        _lookup_type(slot, sentence)
        and content_check_on(slot, settings.slots.content_check)
        and any(_ok(c) for c in cands)
    ):
        cands, confirmed, mismatched = await check_top(
            slot, sentence, cands, deps.fast_llm, is_ok=_ok
        )
    good = [c for c in cands if _ok(c)]
    rest = [c for c in cands if not _ok(c)]
    ordered = [*good, *rest]
    have = {c.rec.paper.key for c in ordered}
    ordered += [c for c in res.candidates if c.rec.paper.key not in have]
    notes = [*res.notes, FOUND_NOTE]
    if fulltext_note:
        notes.append(FULLTEXT_NOTE)
    if mismatched:
        notes.append(MOVED_NOTE if confirmed else MISMATCH_NOTE)
    if n_unverified:
        notes.append(UNVERIFIED_NOTE if slot.designated else UNCONFIRMED_NOTE)
    if good and not (mismatched and not confirmed):  # after a "no": only a "yes"
        status = "found"
    elif answer.pages:
        status = "needs_non_paper_source"
    else:
        status = res.status if res.status != "none_found" else "check_needed"
    return res.model_copy(
        update={
            "status": status,
            "candidates": ordered,
            "pages": pages,
            "notes": notes,
            "route": route,
            "agent": answer.use,
            "degraded": degraded,
        }
    )


def _ok(c: SlotCandidate) -> bool:
    return c.identity == "verified" or c.property_confirmed is True


async def _lookup_candidates(
    slot: CiteSlot,
    papers: list[Paper],
    deps: Deps,
    ctx: ProjectContext | None,
    cite_keys: _CiteKeys,
) -> list[SlotCandidate]:
    out = []
    for v in papers:
        identity = _identity(slot, v, False, False)
        evidence, depth = _evidence(_thing(slot), v)
        cite_key, bibtex = await cite_keys.get(v, deps.dblp)
        rec = Recommendation(
            paper=v,
            cite_key=cite_key,
            bibtex=bibtex,
            verdict="supports" if identity == "verified" else "partial",
            reason=(
                f"the work named {_thing(slot)!r}, found by the search agent"
                if identity == "verified"
                else f"a candidate for {_thing(slot)!r} from the search agent; "
                "identity not confirmed"
            ),
            evidence=evidence,
            depth=depth,
            score=_NEUTRAL,
        )
        out.append(
            SlotCandidate(
                rec=rec, identity=identity, existing_bib_key=bib_key_for(v, ctx)
            )
        )
    return out


async def _search_candidates(
    slot: CiteSlot,
    sentence: str,
    papers: list[Paper],
    deps: Deps,
    settings: Settings,
    ctx: ProjectContext | None,
    cite_keys: _CiteKeys,
) -> list[SlotCandidate]:
    """The search path's judge on the agent's records, with the claim text and the
    fact-number rule `find_open` uses."""
    if not papers:
        return []
    kind = _KIND.get(slot.attaches_to, "method")
    claim = Claim(
        id=slot.id,
        text=open_query_text(slot, sentence, settings.slots.open_query),
        kind=kind,
    )
    judgments, _ = await judge(
        claim,
        papers,
        deps.judge_llm,
        settings.budget.judge_batch,
        kind=kind if settings.ablation.use_claim_types else None,
    )
    by_key = {j.paper_key: j for j in judgments}
    fact = slot.attaches_to == "fact"
    out = []
    for v in papers:
        j = by_key.get(v.key)
        if j is not None and j.verdict == "no":
            continue  # the judge rejects it, as on the search path
        checked = confirm_evidence(j.evidence, j.depth, v, v) if j else None
        confirmed = bool(
            j
            and checked is not None
            and j.verdict == "supports"
            and (not fact or fact_number_confirmed(sentence, checked[1]))
        )
        cite_key, bibtex = await cite_keys.get(v, deps.dblp)
        rec = Recommendation(
            paper=v,
            cite_key=cite_key,
            bibtex=bibtex,
            verdict=j.verdict if j else "partial",
            reason=j.reason if j else "found by the search agent; not judged",
            evidence=checked[1] if checked else "",
            depth=j.depth if j else "abstract",
            score=_NEUTRAL,
        )
        out.append(
            SlotCandidate(
                rec=rec,
                property_confirmed=confirmed,
                existing_bib_key=bib_key_for(v, ctx),
            )
        )
    return out
