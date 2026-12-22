"""What makes a paid scan safe to repeat and to stop, for every front-end.

`citescout cite`, the HTTP API behind the editor extensions and anything else that
runs a scan get the same three things from here, so none of them has its own copy:

- the run's scope (`run_scope`): what a kept answer depends on;
- the journal of the paper (`open_journal`): finished work, reused by a later run;
- the spend stop (`guarded_scan`): the run is cancelled when it has used more than its
  limit, with everything finished so far kept.

Evaluation (`evaluation/whole_paper.py`) deliberately uses none of this: a measured run
must compute everything itself.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Callable
from datetime import date

from citescout import llm
from citescout import scan as scan_mod
from citescout.config import Settings
from citescout.journal import Journal, index_stamp, journal_path
from citescout.scan import ScanPlan, ScanReport, estimate_dollars

SCOPE_FORMAT = "journal-9"
SPEND_CHECK_EVERY = 30.0  # seconds between looks at what a run has spent


def run_scope(
    session_run,
    entries: list[str],
    settings: Settings,
    plan: ScanPlan,
    *,
    cutoff: date | None,
    escalate: bool,
) -> str:
    """What the answers of a run depend on, as a short hash. A journal line of another
    scope is never used."""
    raw = json.dumps(
        [
            session_run.scope_of(sorted(entries), settings),
            cutoff.isoformat() if cutoff else "",
            sorted(plan.exclude),
            sorted(plan.exclude_keys),
            escalate,
            # other models or another journal format: other answers
            settings.fast_llm.model,
            settings.judge_llm.model,
            settings.embedding.model,
            "+".join(settings.web_search.order) if settings.tools.enabled else "off",
            SCOPE_FORMAT,
        ]
    )
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def open_journal(
    session_run,
    entries: list[str],
    settings: Settings,
    plan: ScanPlan,
    *,
    cutoff: date | None = None,
    escalate: bool = True,
    frozen: bool = False,
    fresh: bool = False,
) -> Journal | None:
    """The paper's journal for this run (None without a stored paper session).
    `fresh`: what earlier runs kept for this scope is forgotten first. `frozen`:
    nothing new is computed, only what is kept is used (`cite --apply`)."""
    if session_run is None or session_run.store is None:
        return None
    journal = Journal(
        journal_path(session_run.store.root, session_run.session.key),
        run_scope(
            session_run, entries, settings, plan, cutoff=cutoff, escalate=escalate
        ),
        frozen=frozen,
        # spots searched before the index got new papers are done again
        index=index_stamp(settings.index.path),
    )
    if fresh and not frozen:
        journal.clear()
    return journal


def default_limit(estimate_usd: float) -> float:
    """The spend limit of a run that was given none: half again its estimate, and at
    least 25 cents above it."""
    return max(1.5 * estimate_usd, estimate_usd + 0.25)


class OverBudget(Exception):
    """A run was stopped because it had used more than its limit. Its finished work
    is in the journal: the same request again continues it."""

    def __init__(self, spent: float, limit: float) -> None:
        self.spent, self.limit = spent, limit
        super().__init__(
            f"this run has used ${spent:.2f}, more than its limit of ${limit:.2f}"
        )


def spent_usd(counter: llm.TokenCounter, settings: Settings) -> float:
    from citescout.evaluation.slots_eval import estimate_usd

    return estimate_usd(counter.tokens, settings, counter.cache_hit, counter.cache_miss)


async def guarded_scan(
    plan: ScanPlan,
    deps,
    settings: Settings,
    *,
    limit_usd: float | None,
    on_tick: Callable[[float, llm.TokenCounter], None] | None = None,
    every: float = SPEND_CHECK_EVERY,
    **scan_args,
) -> tuple[ScanReport, llm.TokenCounter]:
    """`run_scan(plan, deps, settings, **scan_args)` under a spend limit.

    Every `every` seconds what the run has spent is looked at (`on_tick(dollars,
    counter)`, for a progress line); above `limit_usd` the run is cancelled and
    `OverBudget` is raised. None: no limit. Returns the report and the run's token
    counter."""
    main = asyncio.current_task()
    over: list[float] = []

    async def watch(counter: llm.TokenCounter) -> None:
        while True:
            await asyncio.sleep(every)
            spent = spent_usd(counter, settings)
            if on_tick is not None:
                on_tick(spent, counter)
            if limit_usd is not None and spent > limit_usd and main is not None:
                over.append(spent)
                main.cancel()
                return

    with llm.count_tokens() as counter:
        ticker = asyncio.create_task(watch(counter))
        try:
            # (looked up at call time: tests and wrappers replace it on the module)
            report = await scan_mod.run_scan(plan, deps, settings, **scan_args)
        except asyncio.CancelledError:
            if over and limit_usd is not None:
                if main is not None:
                    main.uncancel()
                raise OverBudget(over[0], limit_usd) from None
            raise
        finally:
            ticker.cancel()
    return report, counter


def estimate_run_usd(
    plan: ScanPlan,
    settings: Settings,
    claims: int,
    audits: int,
    mode: str,
    escalate: bool,
) -> float:
    return estimate_dollars(
        plan.estimate_tokens(audits, claims, mode, escalate=escalate), settings
    )
