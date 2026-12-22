"""Effort per spot: how many model turns the slot agent may use, chosen from what the
cheap first route already found."""

from __future__ import annotations

from contextvars import ContextVar
from typing import Literal

from citescout.slot_models import CiteSlot, SlotResult

Effort = Literal["low", "medium", "high"]
EFFORT_TURNS: dict[str, int] = {"low": 2, "medium": 4, "high": 6}


def pick_effort(
    slot: CiteSlot, prior: SlotResult, sentence: str = "", cited: bool | None = None
) -> Effort:
    """low: a named thing whose pages the first route found, authors it already
    lists candidates for (one more look is enough), or a term no earlier paper cites
    a work or page for (`cited` False, see `escalate.agent_plan`: one short look for a
    paper it may be named after). high: nothing found at all (an open-type slot with
    no candidate, a name with no candidate and no page). medium: the rest. `sentence`
    is what `_lookup_type` needs to tell name from open slots."""
    from citescout.pipeline.escalate import _lookup_type  # escalate imports the agent

    has_c, has_p = bool(prior.candidates), bool(prior.pages)
    lookup = _lookup_type(slot, sentence)
    if lookup and has_p:
        return "low"
    if slot.attaches_to == "authors" and has_c:
        return "low"
    if slot.attaches_to == "term" and cited is False:
        return "low"
    if not has_c:
        return "high"  # an open-type slot, or a name, with nothing to start from
    return "medium"


# The moment (time.monotonic) the citation spot being worked on is cut off by its
# caller (`scan_slots`: `spot_max_seconds`), when there is such a limit. The agent's
# forced last step fits itself into what is left, so it never turns a spot that has
# an answer into one that "timed out".
SPOT_DEADLINE: ContextVar[float | None] = ContextVar(
    "citescout_spot_deadline", default=None
)
