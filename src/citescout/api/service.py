"""Entry points shared by the CLI, MCP server and HTTP API."""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Callable

from citescout import llm, runs
from citescout import scan as scan_mod
from citescout.agent.tools import Toolbox
from citescout.api.adapters import (
    find_result,
    find_result_from_slots,
    paper_ref,
    scan_result,
)
from citescout.api.schema import (
    FindRequest,
    FindResult,
    ScanRequest,
    ScanResult,
    SearchRequest,
    SearchResult,
    VerifyRequest,
    VerifyResult,
    new_request_id,
)
from citescout.api.sessions import open_run, remember
from citescout.config import Settings, effective_tiers
from citescout.evaluation.latex import parse_bib
from citescout.index import SearchFilters
from citescout.pipeline.bibtex import bibtex_for, make_cite_key
from citescout.pipeline.context import build_project_context
from citescout.pipeline.memory import SlotMemory
from citescout.pipeline.run import Deps, find_citations
from citescout.pipeline.slot_run import find_slots
from citescout.resolve import resolve_reference

# The one place that decides the engine mode when a caller did not choose one.
DEFAULT_MODE = "slots"


# seconds between looks at what a scan has spent (`runs.guarded_scan`)
SPEND_CHECK_EVERY = runs.SPEND_CHECK_EVERY


def resolve_mode(
    requested: str | None, has_index: bool, fallback: str = "pipeline"
) -> str:
    """`requested` if the caller chose a mode; else `slots` when there is a local
    index, else `fallback` (the pre-slots behaviour without an index)."""
    if requested is not None:
        return requested
    return DEFAULT_MODE if has_index else fallback


class NoIndexError(RuntimeError):
    """Slots mode needs the local index."""


def require_index(deps: Deps, settings: Settings) -> None:
    if deps.index is None:
        raise NoIndexError(
            "slots mode needs the local index (none found at "
            f"{settings.index.path}); build it with `citescout index ...` "
            "or use --mode web"
        )


def with_preferences(
    settings: Settings,
    on: bool | None,
    preset: str | None = None,
    order: list[str] | None = None,
) -> Settings:
    """`settings` with the request's ranking preference: switched on or off, a
    preset, a custom order (an order alone means preset "custom"). Nothing given:
    `settings` unchanged. A preset or an order turns the preference on unless `on`
    is False."""
    update: dict = {}
    if order is not None:
        update["order"] = list(order)
        update["preset"] = preset or "custom"
    elif preset is not None:
        update["preset"] = preset
    if on is not None:
        update["enabled"] = on
    elif update:
        update["enabled"] = True
    if not update:
        return settings
    pref = settings.preferences.model_copy(update=update)
    return settings.model_copy(update={"preferences": pref})


async def run_find(
    req: FindRequest,
    deps: Deps,
    settings: Settings,
    *,
    entries: dict[str, dict] | None = None,
    project_files: tuple[dict[str, str], str | None] | None = None,
    memory: SlotMemory | None = None,
    on_partial: Callable[[FindResult], None] | None = None,
) -> FindResult:
    """`req.file` (with a project) scopes the draft's context to that file's paper.
    `memory`: the project's slot memory; a find without one gets a fresh memory for
    this request (names repeated within the text are resolved once)."""
    start = time.monotonic()
    notes: list[str] = []
    if project_files is not None and req.file is not None:
        scoped = await asyncio.to_thread(
            build_project_context, *project_files, file=req.file
        )
        notes = scoped.notes
        if not notes:  # a paper was found; else keep the whole-project entries
            entries = scoped.entries
    settings = with_preferences(
        settings, req.preferences, req.preference_preset, req.preference_order
    )
    mode = req.mode or resolve_mode(None, deps.index is not None)
    if mode == "slots":
        require_index(deps, settings)
        settings = settings.model_copy(update={"k": req.k})
        ctx = None
        if project_files is not None:
            ctx = (
                scoped
                if req.file is not None
                else await asyncio.to_thread(build_project_context, *project_files)
            )
        if memory is None:
            memory = SlotMemory()

        # one request id for the early and the final result: feedback on a paper
        # inserted from the early list refers to the same request
        rid = new_request_id()
        # the paper session: history, answered claims and decisions across requests
        run = open_run(req.paper, ctx, settings, llm=getattr(deps, "fast_llm", None))

        def early(parts: list) -> None:
            if on_partial is not None:
                partial = find_result_from_slots(
                    req.sentence,
                    parts,
                    tokens=counter.tokens,
                    seconds=time.monotonic() - start,
                    notes=notes,
                ).model_copy(update={"request_id": rid})
                remember(partial, run)  # Insert / Reject on the early list count too
                on_partial(partial)

        with llm.count_tokens() as counter:
            sentences = await find_slots(
                req.sentence,
                deps,
                settings,
                project=ctx,
                memory=memory,
                on_partial=early if on_partial is not None else None,
                session_run=run,
            )
        result = find_result_from_slots(
            req.sentence,
            sentences,
            tokens=counter.tokens,
            seconds=time.monotonic() - start,
            notes=notes,
        ).model_copy(update={"request_id": rid})
        remember(result, run)
        return result
    with llm.count_tokens() as counter:
        results = await find_citations(
            req.sentence, deps, settings.model_copy(update={"k": req.k}), mode=mode
        )
    return find_result(
        req.sentence,
        results,
        req.k,
        tokens=counter.tokens,
        seconds=time.monotonic() - start,
        entries=entries,
        notes=notes,
    )


async def run_scan(
    files: dict[str, str],
    main: str | None,
    req: ScanRequest,
    deps: Deps,
    settings: Settings,
    on_progress: Callable[[str, int, int], None] | None = None,
    memory: SlotMemory | None = None,
) -> ScanResult:
    """Plan and run a scan. `PaidClaimsCapError` propagates; budgeting per call
    (a fresh `paid_claims` count) is the caller's job. `memory`: the project's slot
    memory (the scan makes its own when none is given).

    A slots scan of a paper with a session runs like `citescout cite` does
    (`citescout.runs`): finished work is kept in the paper's journal and reused by the
    next scan (`req.fresh` searches everything again), and the scan is stopped with
    `runs.OverBudget` when it has used more than its limit (`req.max_usd`)."""
    start = time.monotonic()
    settings = with_preferences(
        settings, req.preferences, req.preference_preset, req.preference_order
    )
    mode = resolve_mode(req.mode, deps.index is not None)
    if mode == "slots":
        require_index(deps, settings)
    if req.auto_cite != settings.slots.auto_cite:
        settings = settings.model_copy(deep=True)
        settings.slots.auto_cite = req.auto_cite

    def progress(stage: str, done: int, total: int) -> None:
        if on_progress is not None:
            on_progress(stage, done, total)

    plan = await scan_mod.plan_scan(files, deps, settings, main=main, only=req.only)
    progress("plan", 1, 1)
    claims = 0 if plan.suggestions_skipped else max(req.max_claims, 0)
    progress("scan", 0, 1)
    run = journal = None
    limit_usd = None
    audits = max(req.max_audit, 0)
    if mode == "slots":
        ctx = await asyncio.to_thread(build_project_context, files, main)
        run = open_run(req.paper, ctx, settings, llm=getattr(deps, "fast_llm", None))
        journal = await asyncio.to_thread(
            runs.open_journal,
            run,
            list(ctx.entries),
            settings,
            plan,
            escalate=settings.slots.escalate,
            fresh=req.fresh,
        )
        limit_usd = (
            req.max_usd
            if req.max_usd is not None
            else runs.default_limit(
                runs.estimate_run_usd(
                    plan, settings, claims, audits, mode, settings.slots.escalate
                )
            )
        )
    report, _ = await runs.guarded_scan(
        plan,
        deps,
        settings,
        limit_usd=limit_usd,
        every=SPEND_CHECK_EVERY,
        max_claims=claims,
        max_audit=audits,
        mode=mode,
        escalate=settings.slots.escalate,
        memory=memory,
        session_run=run,
        **({"journal": journal} if journal is not None else {}),
    )
    if journal is not None:
        # the scan is complete: its work stays for the next one
        await asyncio.to_thread(journal.compact)
    progress("scan", 1, 1)
    result = scan_result(report, plan, seconds=time.monotonic() - start)
    remember(result, run)
    return result


def _split_authors(author: str) -> list[str]:
    return [a.strip() for a in re.split(r"\s+and\s+", author) if a.strip()]


def _year(s: str | int | None) -> int | None:
    m = re.search(r"\d{4}", str(s or ""))
    return int(m.group()) if m else None


async def run_verify(
    req: VerifyRequest, deps: Deps, settings: Settings
) -> VerifyResult:
    """Check that a reference exists (index, DBLP/arXiv titles, then Crossref).
    Explicit request fields win over the ones read from `bibtex`."""
    title, doi, year, authors = req.title, req.doi, req.year, list(req.authors)
    if req.bibtex:
        entries = parse_bib(req.bibtex)
        if not entries:
            raise ValueError("no BibTeX entry found in `bibtex`")
        e = next(iter(entries.values()))
        title = title or e["title"] or None
        doi = doi or e["doi"] or None
        year = year or _year(e["year"])
        authors = authors or _split_authors(e["author"])
    doi = (doi or "").strip().lower() or None
    if not title and not doi:
        raise ValueError("give a title, a doi or a bibtex entry")
    res = await resolve_reference(title or "", doi or "", year, authors, deps)
    notes = list(res.notes)
    if deps.index is None:
        notes.insert(0, "no local index; checked Crossref only")
    if res.status == "doi_mismatch":
        return VerifyResult(
            status="mismatch",
            notes=notes,
            matched=paper_ref(res.paper) if res.paper is not None else None,
        )
    paper = res.paper
    if paper is None:
        return VerifyResult(status=res.status, notes=notes)  # unverified | not_found
    key = make_cite_key(paper, set())
    return VerifyResult(
        status="exists",
        notes=notes,
        matched=paper_ref(paper),
        bibtex=await bibtex_for(paper, key, deps.dblp),
    )


async def run_search(
    req: SearchRequest,
    deps: Deps,
    settings: Settings,
    filters: SearchFilters | None = None,
) -> SearchResult:
    """Hybrid keyword + vector search of the local CCF paper index."""
    if deps.index is None:
        raise RuntimeError("no local index configured (see `citescout index`)")
    box = Toolbox(
        deps.index,
        deps.embedder,
        [],
        filters=filters,
        extra_tiers=effective_tiers(settings),
    )
    res = await box.search_index(req.query, k=req.k)
    if "index" in res.degraded and not res.candidates:
        raise RuntimeError(res.note)
    return SearchResult(
        query=req.query,
        hits=[paper_ref(c.paper) for c in res.candidates],
        note=res.note or None,
    )
