"""The orchestrator side of a paper session (design: paper-session-design.md).

A `SessionRun` wraps one Find or scan of a paper. Every spot that goes to retrieval
passes through `SessionRun.wrap` (via `slot_run.with_memory`):

1. an open claim already answered in this session is answered from it, without a
   worker (route `memory`);
2. an identical claim still being worked on is waited for (single-flight), so the paper
   pays once and both spots get the same answer;
3. otherwise the worker runs with a read-only snapshot of the session (`current_view`):
   the summary, recent spots of the same section, decisions and answers about the
   same phrase. Workers see what finished before they started, as subagents do;
4. the result becomes an event (and, when settled, an answered claim).

The orchestrator is the session's only writer: no locks beyond the event loop. The
session is saved every `SAVE_EVERY` events and when the run ends.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date

from pydantic import BaseModel

from citescout.journal import is_final
from citescout.llm import VIEW_HEAD, task_context
from citescout.pipeline.auto import auto_nodes, candidate_key
from citescout.session import (
    ClaimAnswer,
    Decision,
    Event,
    PaperSession,
    SessionStore,
    norm_anchor,
)
from citescout.slot_models import CiteSlot, SlotResult

log = logging.getLogger(__name__)

SAVE_EVERY = 10
VIEW_BUDGET = 1_500  # tokens of events outside the summary before it is refreshed
SUMMARY_SYSTEM = (
    "You keep the running notes of a citation session for one paper. Summarise the "
    "finished citation spots below in at most 120 words: which topics and claims "
    "already have references and which papers (cite keys) were chosen, which found "
    "nothing. Merge with the earlier summary if given. Facts only."
)


class _Summary(BaseModel):
    summary: str


VIEW_EVENTS = 5  # recent spots of the same section shown to a worker
_ANSWERABLE = ("found",)  # settled results stored as answered claims


# `slots` settings that do not change what a spot's search returns, so a kept answer
# is good whichever way they are set. `auto_cite` only marks, on top of a result, the
# keys one-click citing would write (`auto.mark_auto`, applied again on every reuse):
# `cite` has it on and an editor's scan may have it off, and the two must still share
# their kept work.
NOT_SHAPING = ("auto_cite",)


class _WorkerCutOff(Exception):
    """Told to the spots waiting for an identical claim when the spot working on it
    was cancelled (see `SessionRun.wrap`)."""


class SessionView(BaseModel):
    """What a worker is shown of the session (rendered after the call's instructions)."""

    summary: str = ""
    recent: list[Event] = []
    decisions: list[str] = []  # "rejected: key: title" / "inserted: key: title"
    answered: list[str] = []  # "phrase -> picks" for the same phrase

    @property
    def empty(self) -> bool:
        return not (self.summary or self.recent or self.decisions or self.answered)

    def render(self) -> str:
        if self.empty:
            return ""
        out = [VIEW_HEAD]
        if self.summary:
            out.append(f"Summary of earlier spots: {self.summary}")
        if self.recent:
            out.append("Recent spots in this section:")
            for e in self.recent:
                picks = "; ".join(e.picks[:2]) or e.status
                out.append(f'- "{e.anchor}": {picks}')
        if self.decisions:
            out.append("The author's decisions about this phrase:")
            out += [f"- {d}" for d in self.decisions]
        if self.answered:
            out.append("Earlier answers for this phrase:")
            out += [f"- {a}" for a in self.answered]
        return "\n".join(out)


_RUN: ContextVar[SessionRun | None] = ContextVar("citescout_session_run", default=None)
_VIEW: ContextVar[SessionView | None] = ContextVar(
    "citescout_session_view", default=None
)


def current_run() -> SessionRun | None:
    return _RUN.get()


def current_view() -> SessionView | None:
    return _VIEW.get()


def _picks(res: SlotResult, n: int = 3) -> list[str]:
    out = []
    for c in res.candidates[:n]:
        p = c.rec.paper
        key = c.existing_bib_key or c.rec.cite_key
        out.append(f"{key}: {p.title}" + (f" ({p.year})" if p.year else ""))
    if not out and res.existing_key:
        out.append(f"{res.existing_key} (already in the .bib)")
    return out


class SessionRun:
    def __init__(
        self,
        session: PaperSession,
        store: SessionStore | None = None,
        llm=None,
        view_budget: int = VIEW_BUDGET,
    ) -> None:
        self.session = session
        self.store = store
        self.llm = llm  # for the summary of older events; None: no summary
        self.view_budget = view_budget
        self._inflight: dict[str, asyncio.Future[SlotResult]] = {}
        self._unsaved = 0
        self._summary_lock = asyncio.Lock()
        self._summary_task: asyncio.Task | None = None
        # node -> the decision to record once the paper is written (see note_auto)
        self.auto_inserted: dict[str, Decision] = {}

    # -- keys -------------------------------------------------------------------------

    @staticmethod
    def claim_key(
        slot: CiteSlot,
        before: date | None,
        exclude: frozenset[str] | set[str],
        exclude_keys: frozenset[str] | set[str],
        scope: str = "",
    ) -> str | None:
        """Equal for spots that make the same open claim (same phrase, property, kind
        and form, same cutoff and exclusions) under the same `scope` (the .bib, the
        settings that shape a result, the papers inserted so far: see `scope_of`);
        None for named things (the name memory covers them) and spots that need no
        citation."""
        if not slot.needs_citation or slot.designated or not slot.anchor_text.strip():
            return None
        raw = json.dumps(
            [
                slot.attaches_to,
                slot.form,
                norm_anchor(slot.anchor_text),
                norm_anchor(slot.property),
                before.isoformat() if before else "",
                sorted(exclude),
                sorted(exclude_keys),
                scope,
            ]
        )
        return hashlib.sha256(raw.encode()).hexdigest()[:24]

    def scope_of(self, entries: list[str] | None, settings) -> str:
        """What else changes an open claim's answer: the draft's bibliography keys
        and the result-shaping settings (k, slots, preferences, ablation, tiers).
        Papers inserted during the session are not part of it, neither while they
        are only chosen nor once they are written to the `.bib`: otherwise every
        insert would change the scope and nothing would ever be reused, and a second
        run on the same paper would pay again for all it left open (the same claim
        still gets the same answer). Entries the author adds or removes do count."""
        own = {d.key for d in self.session.decisions if d.action == "insert" and d.key}
        own |= set(self.session.written_keys)
        if entries is not None:
            entries = [k for k in entries if k not in own]
        shaping = (
            settings.model_dump(
                mode="json",
                include={"k", "slots", "preferences", "ablation", "reranker"},
            )
            if settings is not None
            else {}
        )
        for name in NOT_SHAPING:  # see there
            shaping.get("slots", {}).pop(name, None)
        if settings is not None:
            shaping["tiers"] = list(settings.index.extra_tiers)
        raw = json.dumps(
            [sorted(entries or []), shaping],
            sort_keys=True,
            default=str,
        )
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    # -- the snapshot a worker sees ------------------------------------------------------

    def view(self, anchor: str, section: str) -> SessionView:
        s = self.session
        a = norm_anchor(anchor)
        recent = [
            e for e in s.events[s.summary_upto :] if e.section == section and section
        ]
        decisions = [
            f"{d.action}ed: {d.key}" + (f": {d.title}" if d.title else "")
            for d in s.decisions
            if norm_anchor(d.anchor) == a
        ]
        answered = [
            f'"{c.anchor}" -> {"; ".join(c.picks[:2])}'
            for c in s.claims.values()
            if norm_anchor(c.anchor) == a and c.picks
        ]
        return SessionView(
            summary=s.summary,
            recent=recent[-VIEW_EVENTS:],
            decisions=decisions[-5:],
            answered=answered[-3:],
        )

    # -- orchestration ----------------------------------------------------------------

    async def wrap(
        self,
        slot: CiteSlot,
        section: str,
        before: date | None,
        exclude: frozenset[str] | set[str],
        exclude_keys: frozenset[str] | set[str],
        fill: Callable[[], Awaitable[SlotResult]],
        scope: str = "",
    ) -> SlotResult:
        key = self.claim_key(slot, before, exclude, exclude_keys, scope)
        waited = False
        while key is not None:
            stored = self.session.claims.get(key)
            if stored is not None and stored.result:
                self.session.bump("reused_claims")
                return self._without_rejected(
                    slot,
                    self._from_memory(slot, SlotResult.model_validate(stored.result)),
                )
            pending = self._inflight.get(key)
            if pending is None:
                break
            if not waited:
                self.session.bump("waited_claims")
                waited = True
            try:
                got = await asyncio.shield(pending)
            except _WorkerCutOff:
                # the spot that was doing this work was cut off (its own time limit):
                # that is its affair, this spot does the work itself
                continue
            return self._without_rejected(slot, self._from_memory(slot, got))
        future: asyncio.Future[SlotResult] | None = None
        if key is not None:
            future = asyncio.get_running_loop().create_future()
            self._inflight[key] = future
        view = self.view(slot.anchor_text, section)
        reset = _VIEW.set(view)
        try:
            with task_context(view.render()):
                res = await fill()
        except BaseException as e:
            if future is not None and not future.done():
                # A worker that was cancelled must not cancel the spots waiting for
                # it: they are told it is gone and take over. Everything else (a
                # failure, a stop of the whole run) they see as it is.
                gone = isinstance(e, asyncio.CancelledError)
                future.set_exception(_WorkerCutOff() if gone else e)
                future.exception()  # retrieved: no "never retrieved" warning
            if isinstance(e, Exception):  # a failed worker: an event, nothing else
                self.session.record(
                    Event(
                        section=section,
                        anchor=slot.anchor_text,
                        kind=slot.attaches_to,
                        status="failed",
                        route=[type(e).__name__],
                    )
                )
            raise
        finally:
            _VIEW.reset(reset)
            if key is not None:
                self._inflight.pop(key, None)
        if future is not None and not future.done():
            future.set_result(res)
        res = self._without_rejected(slot, res)
        self._record(slot, section, res, key)
        self._schedule_summary()  # off the result path: the next workers see it
        return res

    def _schedule_summary(self) -> None:
        if self.llm is None or self._pending_tokens() <= self.view_budget:
            return
        if self._summary_task is not None and not self._summary_task.done():
            return  # one at a time; it covers everything pending when it starts
        self._summary_task = asyncio.get_running_loop().create_task(
            self.maybe_summarize()
        )

    async def finish(self, timeout: float = 30.0) -> None:
        """Wait (bounded) for a running summary, then save: call before the run ends."""
        task = self._summary_task
        if task is not None and not task.done():
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout)
            except Exception as e:  # noqa: BLE001 - a late summary is not worth failing for
                log.info("session summary not finished: %s", type(e).__name__)
        self.save()

    def _without_rejected(self, slot: CiteSlot, res: SlotResult) -> SlotResult:
        """`res` without the papers the author rejected for this phrase."""
        gone = self.session.rejected_nodes(slot.anchor_text)
        if not gone:
            return res
        keep = [
            c
            for c in res.candidates
            if c.rec.paper.index_id is None or f"p:{c.rec.paper.index_id}" not in gone
        ]
        if len(keep) == len(res.candidates):
            return res
        self.session.bump("rejected_filtered", len(res.candidates) - len(keep))
        left = {candidate_key(c) for c in keep}
        gone_keys = {candidate_key(c) for c in res.candidates} - left
        return res.model_copy(
            update={
                "candidates": keep,
                # a rejected paper is never written automatically either
                "auto_keys": [k for k in res.auto_keys if k not in gone_keys],
            }
        )

    def _pending_tokens(self) -> int:
        s = self.session
        text = "\n".join(
            f"{e.section} {e.anchor} {e.status} {' '.join(e.picks)}"
            for e in s.events[s.summary_upto :]
        )
        return int(len(text) / 3.5)

    async def maybe_summarize(self) -> bool:
        """Compact the session history: when the events outside the summary exceed
        `view_budget` tokens, one model call folds them into the summary."""
        if self.llm is None or self._pending_tokens() <= self.view_budget:
            return False
        async with self._summary_lock:
            if self._pending_tokens() <= self.view_budget:
                return False
            s = self.session
            upto = len(s.events)
            lines = [
                f'- [{e.section}] "{e.anchor}" ({e.kind}): {e.status}; '
                + ("; ".join(e.picks) or "nothing chosen")
                for e in s.events[s.summary_upto : upto]
            ]
            user = (f"Earlier summary: {s.summary}\n\n" if s.summary else "") + (
                "Finished spots:\n" + "\n".join(lines)
            )
            try:
                out = await self.llm.complete_json(SUMMARY_SYSTEM, user, _Summary)
            except Exception:  # noqa: BLE001 - keep the events; try again later
                return False
            s.summary = out.summary.strip()[:2000]
            s.summary_upto = upto
            s.bump("compactions")
            return True

    def _from_memory(self, slot: CiteSlot, res: SlotResult) -> SlotResult:
        out = res.model_copy(deep=True)
        out.slot = slot
        out.route = ["memory"]
        out.tokens = 0
        out.refining = False
        return out

    def _record(
        self, slot: CiteSlot, section: str, res: SlotResult, key: str | None
    ) -> None:
        s = self.session
        s.record(
            Event(
                section=section,
                anchor=slot.anchor_text,
                kind=slot.attaches_to,
                status=res.status,
                route=list(res.route),
                picks=_picks(res),
            )
        )
        # (only "found" results are remembered, so a "nothing found" from a moment
        # when an outside source failed is never given again as an answer)
        if key is not None and res.status in _ANSWERABLE and is_final(res):
            s.claims[key] = ClaimAnswer(
                key=key,
                anchor=slot.anchor_text,
                picks=_picks(res),
                result=res.model_dump(mode="json"),
            )
        self.note_auto(slot, res)
        self._unsaved += 1
        if self._unsaved >= SAVE_EVERY:
            self.save()

    # -- one-click citing: what this run chose to write ----------------------------------

    def note_auto(self, slot: CiteSlot, res: SlotResult) -> None:
        """The papers chosen to be written at this spot count as part of the
        bibliography for the spots after it (it grows while the run goes on). They
        are kept for this run only: a dry run, an interrupted run or an undone one
        must not leave "inserted" decisions behind. `commit_inserts` saves them once
        the paper was really written."""
        for node, ckey, title in auto_nodes(res):
            self.auto_inserted.setdefault(
                node,
                Decision(
                    action="insert",
                    anchor=slot.anchor_text,
                    key=ckey,
                    node=node,
                    title=title,
                ),
            )

    def inserted_nodes(self) -> list[str]:
        """Papers the author inserted earlier, and those this run chose so far."""
        saved = self.session.inserted_nodes()
        return saved + [n for n in self.auto_inserted if n not in saved]

    def commit_inserts(self, keys: set[str] | None = None) -> int:
        """Record as decisions the chosen papers that were written (`keys`: the cite
        keys actually written; None: all). Returns how many."""
        n = 0
        for node, d in self.auto_inserted.items():
            if (
                keys is None or d.key in keys
            ) and node not in self.session.inserted_nodes():
                self.session.decide(d)
                n += 1
        self.auto_inserted.clear()
        self.save()
        return n

    def note_written(self, keys: set[str]) -> None:
        """Remember the cite keys a run wrote into the .bib (see `scope_of`)."""
        have = set(self.session.written_keys)
        new = sorted(k for k in keys if k and k not in have)
        if new:
            self.session.written_keys.extend(new)
            self.save()

    def save(self) -> None:
        if self.store is not None:
            self.store.save(self.session)
        self._unsaved = 0


@contextmanager
def using_run(run: SessionRun | None) -> Iterator[None]:
    """Run with `run` as the current session run; saved when the block ends."""
    reset = _RUN.set(run)
    try:
        yield
    finally:
        _RUN.reset(reset)
        if run is not None:
            run.save()
