"""The memory of the paper being written: what every step of a request knows about it.

Built from the project's LaTeX without a model call (title, abstract, authors, the
system's own names, section titles, the `.bib`), plus two index lookups: each `.bib`
entry matched to an index paper, and the authors' own earlier papers (papers co-authored
by at least two of the draft's authors, so a namesake is not taken for them).

`render()` is the paper context put first in every DeepSeek prompt of the request
(`llm.paper_prefix`): it is identical for all calls of a paper (stable order, nothing
per spot), so the provider's prefix cache serves it once the first call has paid.
"""

from __future__ import annotations

import asyncio
import hashlib
import itertools
import json
import re
from collections import OrderedDict
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date

from pydantic import BaseModel

from citescout.pipeline.context import ProjectContext

MAX_BIB_LINES = 150
MAX_OWN = 30  # own papers kept (the own-work search channel uses them all)
MAX_OWN_SHOWN = 5  # own papers listed in the prompt (the newest, each summarised)
MAX_AUTHOR_PAIRS = 15  # first 6 authors
_CACHE: OrderedDict[str, PaperMemory] = OrderedDict()
_CACHE_SIZE = 16


class BibItem(BaseModel):
    key: str
    title: str
    year: str = ""
    node: str | None = None  # the matched index paper, if any


class OwnPaper(BaseModel):
    node: str
    title: str
    year: int | None = None
    venue: str = ""
    gist: str = ""  # the abstract's first sentence (the MAX_GIST newest papers)


MAX_GIST = 5  # own papers that carry a one-sentence summary (the newest)
GIST_CHARS = 240


def first_sentence(abstract: str | None) -> str:
    """The first sentence of `abstract`, at most GIST_CHARS characters."""
    text = re.sub(r"\s+", " ", (abstract or "").strip())
    if not text:
        return ""
    m = re.search(r"(?<=[.!?])\s+(?=[A-Z])", text)
    out = text[: m.start()] if m else text
    return out if len(out) <= GIST_CHARS else out[: GIST_CHARS - 1].rstrip() + "…"


class PaperMemory(BaseModel):
    title: str = ""
    abstract: str = ""
    authors: list[str] = []  # surnames, as in ProjectContext.own_authors
    own_names: list[str] = []
    sections: list[str] = []
    bib: list[BibItem] = []
    own_papers: list[OwnPaper] = []

    @property
    def empty(self) -> bool:
        return not (self.title or self.abstract or self.bib)

    def bib_nodes(self) -> list[str]:
        return [b.node for b in self.bib if b.node]

    def own_nodes(self) -> list[str]:
        return [p.node for p in self.own_papers]

    def render(self) -> str:
        """The paper context for the prompts (stable: same memory, same text)."""
        if self.empty:
            return ""
        lines = [
            "# The paper being written (context for every step; never cite this paper itself)",
        ]
        if self.title:
            lines.append(f"Title: {self.title}")
        if self.authors:
            lines.append(
                "Authors (surnames): " + ", ".join(a.title() for a in self.authors)
            )
        if self.own_names:
            lines.append("The authors' own systems: " + ", ".join(self.own_names))
        if self.abstract:
            lines.append(f"Abstract: {self.abstract}")
        if self.sections:
            lines.append("Sections: " + " | ".join(self.sections))
        if self.bib:
            lines.append(
                f"Already in the paper's bibliography ({len(self.bib)} entries"
                + (
                    f", first {MAX_BIB_LINES} by key"
                    if len(self.bib) > MAX_BIB_LINES
                    else ""
                )
                + "):"
            )
            for b in self.bib[:MAX_BIB_LINES]:
                lines.append(
                    f"- [{b.key}] {b.title}" + (f" ({b.year})" if b.year else "")
                )
        if self.own_papers:
            lines.append("The authors' own earlier papers:")
            for p in self.own_papers[:MAX_OWN_SHOWN]:
                when = " ".join(x for x in (p.venue, str(p.year or "")) if x)
                lines.append(
                    f"- {p.title}"
                    + (f" ({when})" if when else "")
                    + (f": {p.gist}" if p.gist else "")
                )
        return "\n".join(lines)


def _same_title(a: str, b: str) -> bool:
    """Same work by title: equal title keys, or equal after the "System:" head."""
    from citescout.index.db import title_key

    ka, kb = title_key(a), title_key(b)
    if ka and ka == kb:
        return True
    ta, tb = (title_key(x.split(":", 1)[1]) if ":" in x else "" for x in (a, b))
    return bool(ta) and ta == tb


def _key(ctx: ProjectContext, before: date | None) -> str:
    raw = json.dumps(
        [
            ctx.title,
            ctx.abstract,
            ctx.own_authors,
            ctx.own_names,
            ctx.sections,
            sorted(ctx.entries.items()),
            before.isoformat() if before else "",
        ],
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def _own_papers(
    index, authors: list[str], before: date | None, exclude: set[str], title: str = ""
) -> list[OwnPaper]:
    """Papers co-authored by at least two of `authors` (index `by_authors` over author
    pairs), newest first; published before `before` when given."""
    found: dict[str, OwnPaper] = {}
    pairs = list(itertools.combinations(authors[:6], 2))[:MAX_AUTHOR_PAIRS]
    year_to = before.year if before else None
    for a, b in pairs:
        try:
            hits = index.by_authors([a, b], k=20, year_to=year_to, exclude=exclude)
        except Exception:  # noqa: BLE001 - no author table: no own papers
            return []
        for h in hits:
            if h.node in exclude or h.node in found:
                continue
            if title and _same_title(h.paper.title, title):
                continue  # the paper being written (e.g. its arXiv version)
            found[h.node] = OwnPaper(
                node=h.node,
                title=h.paper.title,
                year=h.paper.year,
                venue=h.paper.venue or "",
                gist=first_sentence(getattr(h.paper, "abstract", None)),
            )
    out = sorted(found.values(), key=lambda p: (-(p.year or 0), p.title))[:MAX_OWN]
    for p in out[MAX_GIST:]:
        p.gist = ""  # summaries only for the newest: the prefix stays small
    return out


def _build(
    ctx: ProjectContext, index, before: date | None, exclude: set[str]
) -> PaperMemory:
    bib: list[BibItem] = []
    if index is not None and ctx.entries:
        for key in sorted(ctx.entries):
            e = ctx.entries[key]
            got = index.resolve_entries({key: e})
            node = got[0] if got else None
            if node in exclude:
                node = None
            bib.append(
                BibItem(
                    key=key,
                    title=(e.get("title") or "").strip("{} "),
                    year=str(e.get("year") or ""),
                    node=node,
                )
            )
    else:
        bib = [
            BibItem(
                key=k,
                title=(e.get("title") or "").strip("{} "),
                year=str(e.get("year") or ""),
            )
            for k, e in sorted(ctx.entries.items())
        ]
    own = (
        _own_papers(index, list(ctx.own_authors), before, exclude, ctx.title)
        if index is not None and len(ctx.own_authors) >= 2
        else []
    )
    return PaperMemory(
        title=ctx.title,
        abstract=ctx.abstract,
        authors=list(ctx.own_authors),
        own_names=list(ctx.own_names),
        sections=list(ctx.sections),
        bib=bib,
        own_papers=own,
    )


async def paper_memory(
    ctx: ProjectContext | None,
    index,
    *,
    before: date | None = None,
    exclude: set[str] | frozenset[str] = frozenset(),
) -> PaperMemory | None:
    """The memory of the paper in `ctx` (None without a project). Built once per
    project version and cutoff, then served from a small in-process cache."""
    if ctx is None:
        return None
    k = _key(ctx, before) + "|" + ",".join(sorted(exclude))
    hit = _CACHE.get(k)
    if hit is not None:
        _CACHE.move_to_end(k)
        return hit
    mem = await asyncio.to_thread(_build, ctx, index, before, set(exclude))
    _CACHE[k] = mem
    while len(_CACHE) > _CACHE_SIZE:
        _CACHE.popitem(last=False)
    return mem


# the memory of the request's paper (None outside a project), for the steps that use it
_CURRENT: ContextVar[PaperMemory | None] = ContextVar(
    "citescout_paper_memory", default=None
)


def current_memory() -> PaperMemory | None:
    return _CURRENT.get()


MAX_DELTA = 40  # bibliography changes carried as a delta before the prefix is rewritten
DELTA_HEAD = "# The paper's bibliography since the list at the top was written"


def _bib_line(b: BibItem) -> str:
    return f"[{b.key}] {b.title}" + (f" ({b.year})" if b.year else "")


def frozen(mem: PaperMemory | None, session=None) -> tuple[str, str]:
    """(prefix, delta) for the prompts of `mem`'s paper.

    Without a paper session the prefix is simply `mem.render()`. With one
    (`session.PaperSession`), the text first sent for this paper is kept and sent
    again unchanged for as long as only the bibliography changes: entries added or
    removed since go into the short `delta`, which the prompts carry last. A provider's
    prefix cache keys on the start of a prompt, so an inserted reference then costs
    those few lines instead of everything behind the changed line. The prefix is
    rewritten when anything else changes (title, abstract, sections, own papers) or
    the delta grows past MAX_DELTA entries.

    Only the text is frozen: the current memory (`current_memory`) is always `mem`."""
    if mem is None or mem.empty:
        return "", ""
    text = mem.render()
    if session is None:
        return text, ""
    rest = hashlib.sha256(
        mem.model_copy(update={"bib": []}).model_dump_json().encode()
    ).hexdigest()[:16]
    now = {b.key: _bib_line(b) for b in mem.bib}
    base = session.prefix_base
    if isinstance(base, dict) and base.get("rest") == rest:
        was: dict[str, str] = base.get("bib") or {}
        added = [line for k, line in now.items() if was.get(k) != line]
        removed = [k for k in was if k not in now]
        if not added and not removed:
            return str(base.get("text") or text), ""
        if len(added) + len(removed) <= MAX_DELTA:
            lines = [DELTA_HEAD]
            if added:
                lines.append(f"Added or changed ({len(added)}):")
                lines += [f"- {line}" for line in added]
            if removed:
                lines.append("No longer in it: " + ", ".join(removed))
            return str(base.get("text") or text), "\n".join(lines)
    session.prefix_base = {"text": text, "rest": rest, "bib": now}
    return text, ""


@contextmanager
def using_paper(
    mem: PaperMemory | None, run=None, *, freeze: bool = True
) -> Iterator[None]:
    """Run with `mem` as the current paper memory and its context first in every
    prompt (`llm.paper_prefix`); nothing changes when `mem` is None or empty. With the
    paper's session run (`session_run.SessionRun`), the context text stays the one
    first sent for this paper and later bibliography changes follow as a delta
    (`frozen`)."""
    from citescout.llm import paper_prefix

    session = getattr(run, "session", None) if freeze else None
    text, delta = frozen(mem, session)
    reset = _CURRENT.set(mem)
    try:
        with paper_prefix(text, delta):
            yield
    finally:
        _CURRENT.reset(reset)


def mark_own_work(results, mem: PaperMemory | None):
    """Flag the candidates that are the authors' own papers, in place (sentences of
    `SlotResult`s, or `SlotResult`s); returns `results`."""
    own = set(mem.own_nodes()) if mem is not None else set()
    if not own:
        return results
    for item in results:
        for res in getattr(item, "slots", [item]):
            for c in getattr(res, "candidates", []):
                pid = c.rec.paper.index_id
                if pid is not None and f"p:{pid}" in own:
                    c.own_work = True
    return results
