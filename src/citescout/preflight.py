"""Before a long run spends anything: ask every outside service one question.

A service that does not answer in time is reported and, where the run can go on
without it (an outside literature source), left out for this run. The embedding
server is required when vector search is on: without it the run does not start.
"""

from __future__ import annotations

import asyncio
import time

SOURCE_SECONDS = 15.0
EMBED_SECONDS = 20.0
PROBE = "citation recommendation"


async def check_sources(deps, seconds: float = SOURCE_SECONDS) -> list[str]:
    """One search per outside source. Sources that fail or take longer than `seconds`
    are removed from `deps.sources` for this run. Returns one line per source."""
    lines: list[str] = []
    keep = []
    for src in list(deps.sources):
        t = time.monotonic()
        try:
            # a query no cache has seen: the answer must come from the service itself
            await asyncio.wait_for(
                src.search(f"{PROBE} {int(time.time())}", 1), seconds
            )
        except Exception as e:  # noqa: BLE001 - any failure means "not usable now"
            why = (
                "no answer in time"
                if isinstance(e, TimeoutError)
                else str(e) or type(e).__name__
            )
            lines.append(f"{src.name}: OFF for this run ({why[:80]})")
            continue
        keep.append(src)
        lines.append(f"{src.name}: ok ({time.monotonic() - t:.1f} s)")
    deps.sources[:] = keep
    return lines


async def check_web_search(deps, seconds: float = SOURCE_SECONDS) -> str | None:
    """One line on the general web search, or None when it is not configured. A
    provider that fails or is slow is switched off for this run."""
    finder = getattr(deps, "tools", None)
    web = getattr(finder, "web", None)
    if web is None:
        return None
    t = time.monotonic()
    try:
        found = await asyncio.wait_for(web.search("PostgreSQL", 1, fresh=True), seconds)
    except Exception as e:  # noqa: BLE001
        why = (
            "no answer in time"
            if isinstance(e, TimeoutError)
            else str(e) or type(e).__name__
        )
        finder.web = None
        return f"web search ({web.name}): OFF for this run ({why[:80]})"
    if not found:
        finder.web = None
        return f"web search ({web.name}): OFF for this run (it returned nothing)"
    last = getattr(web, "last", "")
    via = f", answered by {last}" if last and not web.name.startswith(last) else ""
    return f"web search ({web.name}): ok ({time.monotonic() - t:.1f} s{via})"


async def check_embedder(deps, seconds: float = EMBED_SECONDS) -> str | None:
    """None when the embedding server answers; else why it does not."""
    if getattr(deps, "embedder", None) is None:
        return None
    try:
        await asyncio.wait_for(deps.embedder.embed_query([PROBE]), seconds)
    except Exception as e:  # noqa: BLE001
        return "no answer in time" if isinstance(e, TimeoutError) else type(e).__name__
    return None
