"""Full author names for the preprint entries CiteScout is about to write.

The arXiv metadata in the index holds surnames only ("Touvron and Lavril and ..."),
which prints as a list of bare surnames. Before writing, every new preprint entry
whose authors are all single words is looked up once in the arXiv API (a free,
public API; spaced 3 s apart as arXiv asks) and its author field is replaced by the
full names. Anything that fails leaves the entry as it was, and the report says how
many were completed. Only the arXiv identifier of the entry is sent.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable

from citescout.evaluation.latex import parse_bib
from citescout.models import Paper

log = logging.getLogger(__name__)

MAX_LOOKUPS = 60  # preprint entries completed per run at most
TOTAL_SECONDS = 300.0

ById = Callable[[str], Awaitable[Paper | None]]


def surnames_only(author: str) -> bool:
    names = [a.strip() for a in re.split(r"\s+and\s+", author) if a.strip()]
    return bool(names) and all(len(n.strip("{}").split()) == 1 for n in names)


def _field(entry_text: str, name: str) -> re.Match | None:
    return re.search(
        rf"(^|\n)(\s*{name}\s*=\s*)\{{(.*?)\}}(,?)\s*(?=\n)", entry_text, re.DOTALL
    )


async def complete_preprint_authors(
    bib_text: str, keys: set[str], by_id: ById
) -> tuple[str, int]:
    """`bib_text` with the author field of each entry in `keys` that is a preprint
    (it has an `eprint`) and lists surnames only replaced by the full names arXiv
    gives; and how many entries were completed."""
    from citescout.pipeline.bibtex import _authors_field

    todo = [
        (k, f["eprint"])
        for k, f in parse_bib(bib_text).items()
        if k in keys and f.get("eprint") and surnames_only(f.get("author", ""))
    ][:MAX_LOOKUPS]
    if not todo:
        return bib_text, 0
    full: dict[str, list[str]] = {}

    async def one(key: str, eprint: str) -> None:
        try:
            p = await by_id(eprint)
        except Exception as e:  # noqa: BLE001 - one entry never stops the others
            log.info("arXiv lookup of %s failed: %r", eprint, e)
            return
        if p is not None and p.authors and not surnames_only(" and ".join(p.authors)):
            full[key] = p.authors

    try:
        await asyncio.wait_for(
            asyncio.gather(*(one(k, e) for k, e in todo)), TOTAL_SECONDS
        )
    except TimeoutError:
        log.info("arXiv lookups stopped after %.0f s", TOTAL_SECONDS)
    out, done = bib_text, 0
    for key, authors in full.items():
        m = re.search(rf"@\w+\s*\{{\s*{re.escape(key)}\s*,", out)
        if m is None:
            continue
        end = out.find("\n}", m.end())
        entry = out[m.start() : end if end > 0 else len(out)]
        f = _field(entry, "author")
        if f is None:
            continue
        [(_, value)] = _authors_field(Paper(title="x", authors=authors))
        new_entry = entry[: f.start(3)] + value + entry[f.end(3) :]
        out = out[: m.start()] + new_entry + out[m.start() + len(entry) :]
        done += 1
    return out, done
