"""Memory across the spots of one paper (or one call): once a named thing is resolved,
later slots naming the same thing reuse the result instead of a new lookup, content
check and possibly agent run.

A result is stored only when it is settled (`found`, `reuse_existing`,
`needs_non_paper_source`, or a judged "none of these is its reference" from the
origin check) and is the slot's FINAL result (after escalation, the content check and
the origin check). The key holds the kind of spot (name or term), the compact form of
the thing, the settings that shape a result, the call's cutoff and a hash of its
exclusions, so an entry made under one cutoff / exclusion set never answers a call
with another.

Not in the key, by design: the spot's role and what the sentence says about the
thing. One name means one thing in a paper, and keying on them made every mention
different (run 1 of the whole-paper test: 13 names searched 2 to 7 times each, 0
reuses). Nor the draft's bibliography: it grows while a run writes, and a reused
result gets its `existing_bib_key` recomputed against the current one.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from datetime import date
from typing import TYPE_CHECKING

from citescout.journal import is_final
from citescout.names import compact
from citescout.pipeline.context import ProjectContext, bib_key_for
from citescout.slot_models import CiteSlot, SlotResult

if TYPE_CHECKING:
    from citescout.config import Settings

MAX_ENTRIES = 500
STORED = frozenset({"found", "reuse_existing", "needs_non_paper_source"})


def _storable(result: SlotResult) -> bool:
    from citescout.pipeline.origin_check import NOT_ORIGIN_NOTE

    if result.status in STORED:
        return True
    # the judge looked at the candidates and found none to be the name's reference:
    # that answer holds for every later mention too
    return result.status == "check_needed" and NOT_ORIGIN_NOTE in result.notes


def _hash(parts: list[str]) -> str:
    return hashlib.sha1("\x00".join(parts).encode()).hexdigest()[:16]


_STOP = frozenset(
    [
        "a",
        "an",
        "the",
        "of",
        "in",
        "on",
        "for",
        "to",
        "and",
        "or",
        "with",
        "by",
        "at",
        "as",
        "is",
        "are",
        "be",
        "its",
        "it",
        "this",
        "that",
        "from",
    ]
)


def _property_hash(prop: str) -> str:
    words = [w for w in re.findall(r"[a-z0-9]+", prop.lower()) if w not in _STOP]
    return _hash([" ".join(words)]) if words else ""


def _settings_hash(settings: Settings | None) -> str:
    if settings is None:
        return ""
    sl = settings.slots
    return _hash(
        [
            str(v)
            for v in (
                settings.k,
                sl.escalate,
                sl.content_check,
                sl.agent_mode,
                sl.agent_effort,
            )
        ]
    )


def _thing(slot: CiteSlot) -> str:
    return (slot.thing or slot.anchor_text).strip()


class SlotMemory:
    """At most `MAX_ENTRIES` results, the oldest dropped. Not thread-safe (one event
    loop)."""

    def __init__(self) -> None:
        self._items: OrderedDict[str, SlotResult] = OrderedDict()
        self._locks: dict[str, asyncio.Lock] = {}

    def __len__(self) -> int:
        return len(self._items)

    def key(
        self,
        slot: CiteSlot,
        *,
        before: date | None = None,
        exclude: frozenset[str] | set[str] = frozenset(),
        exclude_keys: frozenset[str] | set[str] = frozenset(),
        ctx: ProjectContext | None = None,
        settings: Settings | None = None,
    ) -> str | None:
        """None for a slot that is not a name or term slot (`authors` slots choose
        by the whole sentence and never use memory). See the module text for what
        is in the key and what is not."""
        from citescout.pipeline.escalate import _LOOKUP_ATTACHES  # one definition

        if (
            not slot.needs_citation
            or slot.attaches_to not in _LOOKUP_ATTACHES
            or slot.attaches_to == "authors"
        ):
            return None
        thing = compact(_thing(slot))
        if not thing:
            return None
        # the paper, not its bibliography: a memory shared by two papers never mixes
        # them, and a bibliography that grows during a run does not empty it
        paper = _hash([ctx.title, *ctx.own_names]) if ctx is not None else ""
        return "|".join(
            [
                slot.attaches_to,
                thing,
                _settings_hash(settings),
                before.isoformat() if before else "",
                _hash([*sorted(exclude), "\x01", *sorted(exclude_keys)]),
                paper,
            ]
        )

    def get(self, slot: CiteSlot, **scope) -> SlotResult | None:
        """A copy of the stored result for `slot`: its own slot, no tokens, route
        `["memory"]`, candidates as stored but with `existing_bib_key` recomputed
        against the current project context (`ctx` in `scope`) when there is one."""
        k = self.key(slot, **scope)
        stored = self._items.get(k) if k is not None else None
        if stored is None:
            return None
        ctx = scope.get("ctx")
        res = stored.model_copy(deep=True)
        if ctx is not None:
            for c in res.candidates:
                c.existing_bib_key = bib_key_for(c.rec.paper, ctx)
        return res.model_copy(
            update={
                "slot": slot,
                "tokens": 0,
                "route": ["memory"],
                "agent": None,
                "notes": [*res.notes, f"same as an earlier citation of {_thing(slot)}"],
            }
        )

    def put(self, slot: CiteSlot, result: SlotResult, **scope) -> None:
        k = self.key(slot, **scope)
        # a result made while our own search or a model call was failing is not the
        # name's answer: the next sentence naming it looks it up again
        if k is None or not _storable(result) or not is_final(result):
            return
        self._items[k] = result.model_copy(deep=True)
        self._items.move_to_end(k)
        while len(self._items) > MAX_ENTRIES:
            self._items.popitem(last=False)

    async def resolve(
        self,
        slot: CiteSlot,
        compute: Callable[[], Awaitable[SlotResult]],
        **scope,
    ) -> SlotResult:
        """The stored result, else `compute()` once per key even when several slots
        ask at the same time (later ones wait on the key's lock, then hit). Call it
        before taking a slot-filling permit, never inside one."""
        k = self.key(slot, **scope)
        if k is None:
            return await compute()
        hit = self.get(slot, **scope)
        if hit is not None:
            return hit
        if len(self._locks) > 4 * MAX_ENTRIES:
            self._locks = {x: v for x, v in self._locks.items() if v.locked()}
        lock = self._locks.setdefault(k, asyncio.Lock())
        async with lock:
            hit = self.get(slot, **scope)
            if hit is not None:
                return hit
            res = await compute()
            self.put(slot, res, **scope)
            return res
