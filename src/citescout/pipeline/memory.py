"""Memory across the spots of one paper (or one call): once a named thing is resolved,
later slots naming the same thing reuse the result instead of a new lookup, content
check and possibly agent run.

A result is stored only when it is settled (`found`, `reuse_existing`,
`needs_non_paper_source`, or a judged "none of these is its reference" from the
origin check) and is the slot's FINAL result (after escalation, the content check and
the origin check). The key holds the compact form of the thing, the settings that
shape a result, the call's cutoff and a hash of its exclusions, so an entry made under
one cutoff / exclusion set never answers a call with another.

One thing, one entry: a name spot and a term spot of the same thing share it. Both go
through the same name lookup, content check, agent and origin check, and one-click
citing treats them alike, so splitting them only searched twice (run 2 of the
whole-paper test: CountSketch, HNSW, LSH and "RandProj 2048d", each analysed once as a
name and once as a term, about 61k tokens). The one path the two do not share is a
term the lookup cannot resolve at all: it falls back to the open search of its
sentence (route "search"). That answer is about the sentence, not the name, so it is
kept under the term's own entry and never answers a name spot.

Not stored: an open doubt (`check_needed` without the origin check's "none", and
`none_found`). The lookup would give a later spot the same candidates, but the steps
after it read that spot's sentence: the content check, the search agent and the origin
check. In run 2, "BitX" ended `check_needed` at implementation.tex:67 (the agent gave
up), and at evaluation.tex:128, whose sentence says "XOR-based delta compression", the
agent found ZipLLM, the authors' citation there. Storing the first answer would have
lost it.

Not in the key, by design: the spot's role and what the sentence says about the
thing. One name means one thing in a paper, and keying on them made every mention
different (run 1 of the whole-paper test: 13 names searched 2 to 7 times each, 0
reuses). Nor the draft's bibliography: it grows while a run writes, and a reused
result gets its `existing_bib_key` recomputed against the current one. Class, claim
and fact spots never use the memory, even when their role sends them to the name
lookup: one-click citing writes every supporting candidate of an open spot, so a
name's list (its reference first, the refused ones after it) must not answer one.
"""

from __future__ import annotations

import asyncio
import hashlib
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
# the spots that use the memory: a named thing with one reference ("Chen et al." is
# chosen by the whole sentence and never uses it)
KINDS = frozenset({"name", "term"})


def _storable(result: SlotResult) -> bool:
    from citescout.pipeline.origin_check import NOT_ORIGIN_NOTE

    if result.status in STORED:
        return True
    # the judge looked at the candidates and found none to be the name's reference:
    # that answer holds for every later mention too
    return result.status == "check_needed" and NOT_ORIGIN_NOTE in result.notes


def _hash(parts: list[str]) -> str:
    return hashlib.sha1("\x00".join(parts).encode()).hexdigest()[:16]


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


def _searched(key: str, slot: CiteSlot) -> str:
    """The entry of an answer that came from the open search of the spot's sentence
    (a term the name lookup found nothing for): kept apart from the thing's own entry
    and per kind of spot, so a name spot never receives it."""
    return f"{key}|search:{slot.attaches_to}"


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
        """The thing's entry, shared by its name and term spots; None for any other
        slot. See the module text for what is in the key and what is not."""
        if not slot.needs_citation or slot.attaches_to not in KINDS:
            return None
        thing = compact(_thing(slot))
        if not thing:
            return None
        # the paper, not its bibliography: a memory shared by two papers never mixes
        # them, and a bibliography that grows during a run does not empty it
        paper = _hash([ctx.title, *ctx.own_names]) if ctx is not None else ""
        return "|".join(
            [
                thing,
                _settings_hash(settings),
                before.isoformat() if before else "",
                _hash([*sorted(exclude), "\x01", *sorted(exclude_keys)]),
                paper,
            ]
        )

    def _stored(self, k: str, slot: CiteSlot) -> SlotResult | None:
        """The lookup's answer for the thing, else the answer this kind of spot got
        from the open search of its sentence (a term the lookup could not resolve)."""
        own = self._items.get(k)
        return own if own is not None else self._items.get(_searched(k, slot))

    def get(self, slot: CiteSlot, **scope) -> SlotResult | None:
        """A copy of the stored result for `slot`: its own slot, no tokens, route
        `["memory"]`, candidates as stored but with `existing_bib_key` recomputed
        against the current project context (`ctx` in `scope`) when there is one."""
        k = self.key(slot, **scope)
        stored = self._stored(k, slot) if k is not None else None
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
        if "search" in result.route:
            k = _searched(k, slot)  # about the sentence, not the name: this kind only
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
