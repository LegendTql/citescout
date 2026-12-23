"""`scan` in slots mode: the support check of a cited name is an identity check,
and suggestions come from the per-citation-spot engine (`pipeline/slot_run.py`).

A designated cite is reported unsupported only when the sentence names a thing
that the cited record does not mention and that the resolver (no LLM call) pins
to exactly one other work. Every other case is `supports` or `skipped`: a false
accusation is worse than a miss.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Awaitable, Callable

from citescout.agent.effort import SPOT_DEADLINE
from citescout.agent.tools import Toolbox
from citescout.config import Settings, effective_tiers
from citescout.index.db import title_key
from citescout.index.match import match_titles
from citescout.journal import Journal, analysis_key, spot_key
from citescout.llm import count_tokens, is_fatal_llm_error
from citescout.models import Paper
from citescout.pipeline.auto import mark_auto, paper_pool
from citescout.pipeline.context import (
    ProjectContext,
    build_project_context,
    resolve_in_context,
)
from citescout.pipeline.memory import SlotMemory
from citescout.pipeline.open_slots import query_section
from citescout.pipeline.origin_check import origin_on_reuse
from citescout.pipeline.pool import judge_pool
from citescout.pipeline.run import Deps, _CiteKeys
from citescout.pipeline.session_run import current_run
from citescout.pipeline.slot_run import (
    _evidence,
    _Guard,
    _thing,
    fill_slot,
    over_cap,
    with_memory,
)
from citescout.pipeline.slots import (
    FLOAT_PARTS,
    FixedCite,
    analyze_slots,
    whole_sentence_slot,
)
from citescout.pipeline.things import (
    EmptyContextIndex,
    _has_surnames,
    _slot_surnames,
    resolve_thing,
)
from citescout.scan import (
    ANALYSES_PER_CLAIM,
    CLAIM_CONCURRENCY,
    AuditResult,
    ScanItem,
    ScanPlan,
    ScanReport,
    Support,
    _audit_key,
    _doi_points_elsewhere,
    _existing_key,
    _support,
)
from citescout.slot_models import CiteSlot, SlotResult

log = logging.getLogger(__name__)

SURVEY_LIKE = re.compile(
    r"\b(?:survey|overview|review|tutorial|systematization|sok|a study of|taxonomy)\b",
    re.IGNORECASE,
)
REFS_K = 2000  # references read from the index to see whether a record cites a work
# slot outcomes whose candidates are ready to cite (keys mapped, BibTeX offered)
SETTLED = ("found", "reuse_existing")
NAMED_NOTE = 'the sentence names {thing}; this entry is "{title}"'
_NAME_ATTACHES = ("name", "term")


def _key_has(thing: str, key: str) -> bool:
    flat = "".join(c for c in thing.lower() if c.isalnum())
    return len(flat) >= 3 and flat in "".join(c for c in key.lower() if c.isalnum())


def _same_work(a: Paper, b: Paper, entry_title: str) -> bool:
    if a.doi and a.doi == b.doi:
        return True
    if a.arxiv_id and a.arxiv_id == b.arxiv_id:
        return True
    if a.index_id is not None and a.index_id == b.index_id:
        return True
    for t in (b.title, entry_title):
        if t and (title_key(a.title) == title_key(t) or match_titles(a.title, t)):
            return True
    return False


class _Auditor:
    def __init__(self, plan: ScanPlan, deps: Deps, settings: Settings) -> None:
        self.plan, self.deps, self.settings = plan, deps, settings
        self.tools = (
            Toolbox(
                deps.index,
                deps.embedder,
                deps.sources,
                None,
                exclude=plan.exclude,
                exclude_keys=plan.exclude_keys,
                ablation=settings.ablation,
                extra_tiers=effective_tiers(settings),
            )
            if deps.index is not None
            else None
        )

    async def check(
        self, slot: CiteSlot, sentence: str, res: AuditResult
    ) -> tuple[Support, str | None]:
        """(support, the note to attach) for one cited record and its slot."""
        paper = res.matched
        assert paper is not None
        entry = self.plan.entries.get(res.key, {})
        if not slot.designated:
            if not (paper.abstract and paper.abstract.strip()):
                return "no_abstract", None
            text = slot.property or sentence
            kind = "fact" if slot.attaches_to == "fact" else "topic"
            return await _support(text, paper, self.deps, self.settings, kind), None
        thing = _thing(slot)
        entry_title = entry.get("title") or paper.title
        if slot.attaches_to == "authors":
            ok = _has_surnames(paper, _slot_surnames(thing))
            return ("supports" if ok else "skipped"), None
        if (
            _evidence(thing, paper)[0]
            or _key_has(thing, res.key)
            or (entry.get("title") and _evidence(thing, Paper(title=entry_title))[0])
        ):
            return "supports", None
        if not (paper.abstract and paper.abstract.strip()):
            return "no_abstract", None
        if slot.attaches_to in _NAME_ATTACHES and await self._names_other(
            slot, sentence, paper, entry_title
        ):
            return "no", NAMED_NOTE.format(thing=thing, title=entry_title)
        return "skipped", None

    async def _names_other(
        self, slot: CiteSlot, sentence: str, paper: Paper, entry_title: str
    ) -> bool:
        """The thing resolves, strongly and unambiguously, to a different work."""
        node = (
            f"p:{paper.index_id}"
            if paper.source == "index" and paper.index_id is not None
            else None
        )
        if self.tools is None or node is None:  # not an index record: never flagged
            return False
        if SURVEY_LIKE.search(entry_title) or SURVEY_LIKE.search(paper.title):
            return False
        try:
            r = await resolve_thing(
                slot,
                sentence,
                self.tools,
                None,
                self.deps.context_index or EmptyContextIndex(),
            )
        except Exception as e:  # noqa: BLE001 - an audit never fails on a lookup
            log.warning("identity check failed: %s", type(e).__name__)
            return False
        if len(r.groups) != 1 or any(
            n.startswith(("ambiguous", "check:")) for n in r.notes
        ):
            return False
        group = r.groups[0]
        if not group.papers:
            return False
        if any(_same_work(p, paper, entry_title) for p in group.papers):
            return False
        try:  # a follow-up or extension cites the work it is about
            refs = await asyncio.to_thread(
                self.deps.index.neighbors, node, "refs", REFS_K
            )
        except Exception as e:  # noqa: BLE001 - no graph, no accusation
            log.warning("reference lookup failed: %s", type(e).__name__)
            return False
        return not set(refs) & set(group.nodes)


def _cited_slots(slots: list[CiteSlot]) -> dict[str, CiteSlot]:
    return {s.fixed_key: s for s in slots if s.fixed_key}


PARAGRAPH_BEFORE, PARAGRAPH_AFTER = 4, 3  # sentences of the paragraph sent around one
_BREAK_LINE = re.compile(r"\s*(?:$|\\(?:sub)*section\*?\s*[{\[]|\\paragraph\b)")


def paragraph_ids(plan: ScanPlan) -> list[int]:
    """A paragraph number per sentence: a new paragraph starts at a new file or
    section, or after a blank line (or a heading) in the source between two
    sentences. Without source positions every sentence is its own paragraph."""
    sents, pos = plan.sentences, plan.positions
    if len(pos) != len(sents) or plan.files is None:
        return list(range(len(sents)))
    ids, n = [], 0
    for i, s in enumerate(sents):
        if i:
            (f0, l0), (f1, l1) = pos[i - 1], pos[i]
            prev = sents[i - 1]
            lines = (plan.files.get(f1) or "").split("\n")
            gap = lines[l0 : l1 - 1] if f0 == f1 and 0 < l0 < l1 else []
            if (
                f0 != f1
                or (s.section, s.top) != (prev.section, prev.top)
                or any(_BREAK_LINE.match(x) for x in gap)
            ):
                n += 1
        ids.append(n)
    return ids


def paragraph_of(plan: ScanPlan, ids: list[int], i: int) -> str:
    """The sentences of sentence `i`'s paragraph around it (the sentence included),
    or "" when it stands alone."""
    sents = plan.sentences
    lo = hi = i
    while lo > 0 and i - lo < PARAGRAPH_BEFORE and ids[lo - 1] == ids[i]:
        lo -= 1
    while hi + 1 < len(sents) and hi - i < PARAGRAPH_AFTER and ids[hi + 1] == ids[i]:
        hi += 1
    return " ".join(s.text for s in sents[lo : hi + 1]) if hi > lo else ""


# sections where a category or a body of earlier work is given more works: the
# introduction's context and the related-work topic sentences (the study of top
# systems papers, docs/research/2026-12-23-citation-placement-study.md)
WIDE_REASONS = frozenset({"category", "prior_work"})
_WIDE_TOP = re.compile(
    r"^(?:\d+\s*)?(?:intro|related (?:work|literature|research|systems)"
    r"|prior work|background and related)"
)


def wide_section(top: str) -> bool:
    """`top` (a top-level section title) is the introduction or a related-work
    section ("Related Work", "Background and Related Work")."""
    t = (top or "").strip().lower()
    return bool(_WIDE_TOP.match(t)) or "related work" in t


def section_path(s) -> str:
    """ "evaluation > experimental setup": the top section and the innermost one."""
    inner = (s.section or "").strip()
    return f"{s.top} > {inner}" if inner and inner.lower() != s.top else s.top


async def _analyze(
    plan: ScanPlan,
    deps: Deps,
    i: int,
    fixed: list[FixedCite],
    own_names: list[str] | None = None,
    ids: list[int] | None = None,
) -> list[CiteSlot] | None:
    """The slots of sentence `i`; None when the analysis failed for an uncited one."""
    sents = plan.sentences
    sent = sents[i].text
    part = sents[i].part
    prose = part not in FLOAT_PARTS
    try:
        slots = await analyze_slots(
            sent,
            deps.fast_llm,
            previous=sents[i - 1].text if i > 0 and prose else "",
            following=sents[i + 1].text if i + 1 < len(sents) and prose else "",
            fixed=fixed,
            own_names=own_names,
            section=section_path(sents[i]),
            paragraph=paragraph_of(plan, ids, i) if ids is not None and prose else "",
            part=part,
        )
        if wide_section(sents[i].top):
            for slot in slots:
                slot.wide = slot.reason in WIDE_REASONS
        return slots
    except Exception as e:  # fall back to judging the sentence
        if is_fatal_llm_error(e):
            raise
        log.warning("slot analysis failed: %s", type(e).__name__)
    if not fixed:
        return None
    slots = []
    for n, f in enumerate(fixed, start=1):
        s = whole_sentence_slot(sent, f"s{n}")
        s.fixed_key = f.key
        slots.append(s)
    return slots


async def _gather(coros: list[Awaitable]) -> list:
    async with asyncio.TaskGroup() as tg:
        tasks = [tg.create_task(c) for c in coros]
    return [t.result() for t in tasks]


def _project(plan: ScanPlan) -> ProjectContext:
    if plan.files is None:
        return ProjectContext(entries=plan.entries)
    ctx = build_project_context(plan.files, plan.main)
    return ctx.model_copy(update={"entries": plan.entries})


async def run_slots(
    plan: ScanPlan,
    deps: Deps,
    settings: Settings,
    max_claims: int,
    max_audit: int,
    *,
    escalate: bool = True,
    memory: SlotMemory | None = None,
    session_run=None,
    journal: Journal | None = None,
) -> ScanReport:
    """`_run_slots` with the paper's memory (`paper_memory`) as the current memory and
    first in every prompt of the scan; with `session_run`, inside that paper session
    (`session_run.SessionRun`)."""
    from citescout.llm import warm_prefix
    from citescout.pipeline.paper_memory import mark_own_work, paper_memory, using_paper
    from citescout.pipeline.session_run import using_run

    mem = None
    if settings.slots.paper_memory:
        mem = await paper_memory(
            _project(plan),
            deps.index,
            before=plan.before,
            exclude=frozenset(plan.exclude),
        )
    with (
        using_paper(mem, session_run, freeze=settings.slots.freeze_prefix),
        using_run(session_run),
    ):
        if mem is not None and not mem.empty and not (journal and journal.frozen):
            # one call first, so the parallel calls after it find the paper prefix
            # in the provider's cache instead of all missing it at once
            await warm_prefix(deps.fast_llm)
        report = await _run_slots(
            plan,
            deps,
            settings,
            max_claims,
            max_audit,
            escalate=escalate,
            memory=memory,
            journal=journal,
        )
        if session_run is not None:
            await session_run.finish()
    for item in report.items:
        mark_own_work(item.slot_results, mem)
    return report


async def _run_slots(
    plan: ScanPlan,
    deps: Deps,
    settings: Settings,
    max_claims: int,
    max_audit: int,
    *,
    escalate: bool = True,
    memory: SlotMemory | None = None,
    journal: Journal | None = None,
) -> ScanReport:
    """`escalate`: unanswered spots go to the search agent (on by default).
    `memory`: names resolved earlier (this scan's or the project's) are reused; a
    fresh one per scan when none is given. `journal`: finished analyses and spot
    results are read from it and written to it at once (an interrupted run
    continues); a frozen journal computes nothing new."""
    if memory is None and settings.slots.memory:
        memory = SlotMemory()
    settings = settings.model_copy(
        update={"slots": settings.slots.model_copy(update={"escalate": escalate})}
    )
    sents = plan.sentences
    para_ids = paragraph_ids(plan)
    items: dict[int, ScanItem] = {}

    def item(i: int) -> ScanItem:
        if i not in items:
            s = sents[i]
            f, ln = plan.positions[i] if i < len(plan.positions) else ("", s.line)
            items[i] = ScanItem(
                file=f, line=ln, section=s.section, sentence=s.text, part=s.part
            )
        return items[i]

    limit = asyncio.Semaphore(CLAIM_CONCURRENCY)

    async def limited(coro_fn: Callable[[], Awaitable]):
        async with limit:
            return await coro_fn()

    analysed: dict[int, list[CiteSlot] | None] = {}
    skipped_audits = 0
    ctx = _project(plan)
    with count_tokens() as tokens:
        # 1. existence and metadata of every cited key; then the support check,
        # one slot analysis per cited sentence
        if plan.audit:
            cache: dict[str, AuditResult] = {}
            for _i, key in plan.occurrences:
                if key not in cache:
                    cache[key] = await _audit_key(key, plan.entries, deps)
            rows: dict[int, list[AuditResult]] = {}
            for i, key in plan.occurrences:
                rows.setdefault(i, []).append(cache[key].model_copy())
            auditor = _Auditor(plan, deps, settings)
            budget = max_audit
            jobs = []
            for i in sorted(rows):
                todo = [
                    r
                    for r in rows[i]
                    if r.matched is not None and not _doi_points_elsewhere(r)
                ]
                if not todo:
                    continue
                if budget <= 0:
                    skipped_audits += len(todo)
                    continue
                budget -= 1
                jobs.append((i, todo))

            async def audit_sentence(i: int, todo: list[AuditResult]) -> None:
                keys = list(dict.fromkeys(r.key for r in rows[i]))
                fixed = [
                    FixedCite(k, plan.entries.get(k, {}).get("title", "")) for k in keys
                ]
                slots = await _analyze(plan, deps, i, fixed, ctx.own_names, para_ids)
                analysed[i] = slots
                by_key = _cited_slots(slots or [])
                for res in todo:
                    slot = by_key.get(res.key)
                    if slot is None:
                        continue
                    res.support, note = await auditor.check(slot, sents[i].text, res)
                    if note:
                        res.notes.append(note)

            await _gather([limited(lambda j=j: audit_sentence(*j)) for j in jobs])
            for i in sorted(rows):
                item(i).cites.extend(rows[i])

        # 2. suggestions: slots of the candidate sentences, in document order
        cite_keys = _CiteKeys()
        cite_keys.taken |= set(plan.entries)
        order = [i for chunk in plan.chunks for i in chunk]

        def a_key(i: int) -> str:
            return analysis_key(
                sents[i].text,
                sents[i - 1].text if i > 0 else "",
                sents[i + 1].text if i + 1 < len(sents) else "",
            )

        async def analyze_uncited(i: int) -> list[CiteSlot] | None:
            if journal is not None and journal.has_analysis(a_key(i)):
                return journal.analysis(a_key(i))
            with count_tokens() as spent:
                try:
                    slots = await asyncio.wait_for(
                        _analyze(plan, deps, i, [], ctx.own_names, para_ids),
                        settings.slots.analysis_max_seconds,
                    )
                except TimeoutError:
                    log.warning("slot analysis timed out")
                    return None  # counted as a failed analysis; done again on a re-run
            # an analysis made while the model call failed is the whole-sentence
            # fallback: used for this run, never kept
            if journal is not None and slots is not None and not spent.failures:
                journal.put_analysis(a_key(i), slots)
            return slots

        if journal is not None and journal.frozen:  # only what is already there
            order = [i for i in order if journal.has_analysis(a_key(i))]
        to_fill: list[tuple[int, CiteSlot]] = []
        in_draft: set[int] = set()  # id() of the slots the draft's own entries settle
        retrieval = skipped = author = 0
        considered: set[int] = set()
        pos = 0
        cap = ANALYSES_PER_CLAIM * max_claims
        used = failed = 0  # analyses of uncited sentences made / that failed
        while pos < len(order) and retrieval < max_claims and used < cap:
            batch = order[pos : pos + CLAIM_CONCURRENCY]
            fresh = [i for i in batch if i not in analysed][: cap - used]
            batch = [i for i in batch if i in analysed or i in fresh]
            pos += len(batch)
            used += len(fresh)
            if not batch:
                break
            got = await _gather(
                [limited(lambda i=i: analyze_uncited(i)) for i in fresh]
            )
            analysed.update(zip(fresh, got, strict=True))
            failed += sum(1 for g in got if g is None)
            for i in batch:
                considered.add(i)
                slots = [s for s in analysed.get(i) or [] if s.fixed_key is None]
                skip = over_cap(slots)
                for j, slot in enumerate(slots):
                    if j in skip:
                        continue
                    if not slot.needs_citation:
                        author += 1
                        continue
                    try:
                        hit = resolve_in_context(slot, sents[i].text, ctx)
                    except Exception as e:  # noqa: BLE001 - only this slot is lost
                        log.warning("context lookup failed: %s", type(e).__name__)
                        continue
                    if hit is not None and hit.status in (
                        "author_must_supply",
                        "none_needed",
                    ):
                        author += 1
                    elif hit is not None:
                        to_fill.append((i, slot))  # the draft's own entry: free
                        in_draft.add(id(slot))
                    elif retrieval < max_claims:
                        retrieval += 1
                        to_fill.append((i, slot))
                    else:
                        skipped += 1

        guard = _Guard(plan.exclude, plan.exclude_keys, plan.before)

        async def fill(i: int, slot: CiteSlot, patience: float = 1.0) -> SlotResult:
            async def run() -> SlotResult:
                query_section.set(sents[i].section)  # this task's own context

                async def bounded() -> SlotResult:
                    # one deadline for everything this spot does (searches, model
                    # calls, the agent), counted from when it gets its place. On
                    # timeout it is an ordinary result, so identical spots waiting
                    # for this one are not cancelled with it.
                    limit_s = settings.slots.spot_max_seconds * patience
                    SPOT_DEADLINE.set(time.monotonic() + limit_s)
                    try:
                        return await asyncio.wait_for(
                            fill_slot(
                                slot,
                                sents[i].text,
                                deps,
                                settings,
                                ctx,
                                cite_keys=cite_keys,
                                exclude=plan.exclude,
                                exclude_keys=plan.exclude_keys,
                                published_before=plan.before,
                            ),
                            limit_s,
                        )
                    except TimeoutError:
                        return SlotResult(
                            slot=slot,
                            status="check_needed",
                            notes=[f"timed out after {limit_s:.0f} s: search it again"],
                            degraded=["timeout"],
                        )

                return await limited(bounded)

            if id(slot) in in_draft:
                return await run()
            s_key = spot_key(sents[i].text, slot)
            if journal is not None and journal.has_spot(s_key):
                res = journal.spot(s_key, slot)
                # kept by a run with the other one-click setting, maybe: a named
                # thing is asked about now (and the answer kept), then marked anew
                asked = await origin_on_reuse(
                    res,
                    sents[i].text,
                    deps.judge_llm,
                    settings.slots.auto_cite,
                    settings.slots.origin_check,
                )
                if asked is not res:
                    res = asked
                    journal.put_spot(s_key, res)
                mark_auto(res, settings.slots.auto_cite, settings.slots.origin_check)
                # the keys it used stay taken, and the same paper keeps its key
                for c in res.candidates:
                    cite_keys.taken.add(c.rec.cite_key)
                    cite_keys.entries.setdefault(
                        c.rec.paper.key, (c.rec.cite_key, c.rec.bibtex)
                    )
                kept_run = current_run()
                if kept_run is not None:  # its chosen papers count again in this run
                    kept_run.note_auto(slot, res)
                return res
            # the key lock is taken before a permit of `limit`, never inside one
            res = await with_memory(memory, settings, slot, ctx, guard, run)
            # an answer reused from the paper's session brings keys this run did not
            # hand out: they are taken now, and the same paper keeps its key
            for c in res.candidates:
                cite_keys.taken.add(c.rec.cite_key)
                cite_keys.entries.setdefault(
                    c.rec.paper.key, (c.rec.cite_key, c.rec.bibtex)
                )
            if journal is not None:
                journal.put_spot(s_key, res)
            return res

        if journal is not None and journal.frozen:
            kept = [
                (i, s)
                for i, s in to_fill
                if id(s) in in_draft or journal.has_spot(spot_key(sents[i].text, s))
            ]
            skipped += len(to_fill) - len(kept)
            to_fill = kept

        results = await _gather([fill(*a) for a in to_fill])
        # a spot cut off by its time limit (on a busy machine its searches wait for
        # the reranker and the model) is searched once more now that the others are
        # done; measured: a run of 205 spots lost 11 this way, 7 of them at sentences
        # the authors cite. It gets twice the time then: a spot with many candidates
        # to judge (a body of earlier work, a category) can need more than one limit
        # even on a quiet machine (a replay lost 5 of 192 spots after the retry).
        # What times out again stays "search it again".
        again = [n for n, r in enumerate(results) if "timeout" in r.degraded]
        if again:
            redone = await _gather([fill(*to_fill[n], patience=2.0) for n in again])
            for n, r in zip(again, redone, strict=True):
                results[n] = r
        # one-click citing: every result carries the engine's choice, also the spots
        # the draft's own .bib settles (they bypass `with_memory`); an open spot's
        # supporting papers put the works the paper names elsewhere first
        on, origin = settings.slots.auto_cite, settings.slots.origin_check
        for res in results:
            mark_auto(res, on, origin)
        results = await judge_pool(
            results, [sents[i].text for i, _ in to_fill], deps, settings, limited
        )
        pool = paper_pool(results)
        for (i, _slot), res in zip(to_fill, results, strict=True):
            if res.status in ("author_must_supply", "none_needed"):
                author += 1
                continue
            mark_auto(res, on, origin, pool)
            it = item(i)
            it.needs_citation = True
            it.slot_results.append(res)
            settled = res.status in SETTLED
            for c in res.candidates:
                it.suggestions.append(c.rec)
                key = c.existing_bib_key or _existing_key(c.rec.paper, plan.entries)
                if key is not None and settled:
                    it.bib_keys[c.rec.cite_key] = key
        if failed:
            plan.notes.append(f"{failed} sentences could not be analysed")
        chunks_left = sum(
            1 for ch in plan.chunks if any(i not in considered for i in ch)
        )
    return ScanReport(
        items=[items[i] for i in sorted(items)],
        planned_claims=retrieval + skipped,
        skipped_claims=skipped,
        skipped_audits=skipped_audits,
        detection_chunks_skipped=chunks_left,
        unread_sentences=sum(1 for i in order if i not in considered),
        candidate_sentences=len(order),
        tokens=tokens.tokens,
        author_supply_slots=author,
    )
