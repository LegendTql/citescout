"""Full author names for the preprint entries CiteScout is about to write.

The arXiv metadata in the index holds surnames only ("Touvron and Lavril and ..."),
which prints as a list of bare surnames. Before writing, every new preprint entry
whose people are all named by one word (a team such as "{Gemma Team}" does not
count) is looked up once in the arXiv API (a free, public API; spaced 3 s apart as
arXiv asks) and its author field is replaced by the full names. The lookups run one
after the other: the HTTP client gives each request a fixed time budget that
includes waiting for its turn, so lookups sent all at once made the last ones in the
queue time out (two of thirteen in one run). Anything that fails leaves the entry as
it was, and the report says how many were completed. Only the arXiv identifier of
the entry is sent.

`clean_authors` removes what is not a person or a team from an author list: arXiv
lists the Qwen2.5 report as "Qwen", ":", "An Yang", ... (a label for the list, then
its colon).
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


# a name that stands for a group, not a person: printed as one braced author
GROUP_AUTHOR = re.compile(
    r"\b(?:Team|Collaboration|Consortium|Group|Inc\.?|LLC|Ltd\.?)$"
)
_LETTER = re.compile(r"[^\W\d_]")


def clean_authors(names: list[str]) -> list[str]:
    """`names` without entries that are no one: blanks and marks without a letter
    (":"), and the label of a list written "Label: First Person, ..." ("Qwen", ":"
    or "Qwen:") when people follow it. Nothing is added, merged or reordered; two
    people with one surname both stay."""
    out: list[str] = []
    items = [" ".join(n.split()) for n in names]
    for i, name in enumerate(items):
        if not _LETTER.search(name):
            continue
        nxt = next((n for n in items[i + 1 :] if n), "")
        label = name.endswith(":") or (nxt and not _LETTER.search(nxt) and ":" in nxt)
        if label and any(_LETTER.search(n) for n in items[i + 1 :]):
            continue
        out.append(name.rstrip(":").strip())
    return out


def _persons(author: str) -> list[str]:
    """The people of a BibTeX author field: teams and marks left out."""
    names = [a.strip().strip("{}").strip() for a in re.split(r"\s+and\s+", author)]
    return [n for n in clean_authors(names) if not GROUP_AUTHOR.search(n)]


def surnames_only(author: str) -> bool:
    """Every person in the field is named by one word ("Touvron and Lavril"); a
    team ("{Gemma Team} and Mesnard and ...") or a stray mark does not count."""
    names = _persons(author)
    return bool(names) and all(len(n.split()) == 1 for n in names)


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
        names = clean_authors(p.authors) if p is not None else []
        if names and not surnames_only(" and ".join(names)):
            full[key] = names

    async def all_of_them() -> None:
        # one at a time: sent together, they queue for the host and the last ones
        # use up their time budget waiting (see the module docstring)
        for k, e in todo:
            await one(k, e)

    try:
        await asyncio.wait_for(all_of_them(), TOTAL_SECONDS)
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
