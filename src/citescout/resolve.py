"""One reference resolver for `citescout scan` and the MCP `verify_reference` tool.

Sources, in order: the local index by DOI, the index by title, the local DBLP+arXiv
title table (arXiv-only papers), Crossref by DOI, Crossref by title. Title matches
follow the shared rules of `citescout.index.match` (`Judge`: year and short-title
corroboration). A fuzzy (non-exact) title-only match is accepted only when
corroborated (years within one, first-author surnames overlapping); otherwise it
is reported as `unverified` with the closest record. A failed lookup is never
`not_found`.
"""

from __future__ import annotations

import asyncio
import sqlite3
from typing import Literal

from pydantic import BaseModel

from citescout.index.match import Judge, match_titles, surnames
from citescout.models import Paper
from citescout.pipeline.run import Deps

Via = Literal["index_doi", "index_title", "titles", "crossref_doi", "crossref_title"]


class Resolution(BaseModel):
    status: Literal["found", "doi_mismatch", "unverified", "not_found"]
    paper: Paper | None = None
    via: Via | None = None
    closest: Paper | None = None
    exact_title: bool = False
    notes: list[str] = []


def _corroborated(year: int | None, authors: list[str], paper: Paper) -> bool:
    """A fuzzy title match counts when the years are within one and the first-author
    surnames overlap (an unknown year, or a side without authors, does not veto)."""
    if year is not None and paper.year is not None and abs(year - paper.year) > 1:
        return False
    mine, theirs = surnames(authors[:1]), surnames(paper.authors[:1])
    return not mine or not theirs or bool(mine & theirs)


_STALE = ("closest record:", "short title:", "lookup failed:")


def _tidy(notes: list[str], found: bool) -> list[str]:
    """Notes without duplicates (order kept); a found result also drops the notes of
    earlier steps that did not decide it (closest record, short title, failed lookup)."""
    out: list[str] = []
    for n in notes:
        if (found and n.startswith(_STALE)) or n in out:
            continue
        out.append(n)
    return out


def _describe(p: Paper) -> str:
    return f"{p.title} ({p.year or 'n.d.'})"


async def resolve_reference(
    title: str, doi: str, year: int | None, authors: list[str], deps: Deps
) -> Resolution:
    title, doi = (title or "").strip(), (doi or "").strip().lower()
    notes: list[str] = []
    state = {"failed": [], "inconclusive": False, "closest": None}

    def fail(source: str) -> None:
        state["failed"].append(source)
        notes.append(f"lookup failed: {source}")

    def near(p: Paper) -> None:
        if state["closest"] is None:
            state["closest"] = p
            notes.append(f"closest record: {_describe(p)}")

    def accept(p: Paper, via: Via) -> Resolution | None:
        """found when `p` (a title match) is exact or corroborated, else remember."""
        kind = match_titles(title, p.title)
        if kind == "exact" or (kind and _corroborated(year, authors, p)):
            return Resolution(
                status="found",
                paper=p,
                via=via,
                exact_title=kind == "exact",
                notes=_tidy(notes, True),
            )
        near(p)
        return None

    def judged(cands: list, make) -> Paper | None:
        """The candidate the shared rules accept (exact keys first), as a Paper."""
        c = Judge(title, year, authors, only_exact=True)(cands)
        if c is None:
            rules = Judge(title, year, authors)
            c = rules(cands)
            if c is None:
                if rules.inconclusive:
                    state["inconclusive"] = True
                    notes.append("short title: match lacks year/author corroboration")
                for x in cands:
                    if match_titles(title, x.title):
                        near(make(x))
                        break
                return None
        return make(c)

    def doi_result(p: Paper, via: Via) -> Resolution:
        if title and match_titles(title, p.title) is None:
            notes.append(
                f"DOI points to a different paper: {p.title!r}; "
                "check the DOI or the title"
            )
            return Resolution(
                status="doi_mismatch",
                paper=p,
                via=via,
                notes=_tidy(notes, False),
            )
        exact = bool(title) and match_titles(title, p.title) == "exact"
        return Resolution(
            status="found",
            paper=p,
            via=via,
            exact_title=exact,
            notes=_tidy(notes, True),
        )

    idx = deps.index
    if idx is not None and doi:
        p = await asyncio.to_thread(idx.by_doi, doi)
        if p is not None:
            return doi_result(p, "index_doi")
    if idx is not None and title:
        cand = await asyncio.to_thread(idx.match_title, title, year, authors)
        if cand == "unverified":
            state["inconclusive"] = True
            notes.append("short title: match lacks year/author corroboration")
        elif cand is not None and cand.node:
            p = await asyncio.to_thread(idx.get, cand.node)
            if p is not None and (r := accept(p, "index_title")) is not None:
                return r
    if deps.titles is not None and title:
        try:
            cands = await asyncio.to_thread(deps.titles.candidates, title)
        except (sqlite3.Error, ValueError):
            fail("titles")
        else:
            p = judged(
                cands,
                lambda c: Paper(
                    title=c.title, year=c.year, authors=c.authors, source="titles"
                ),
            )
            if p is not None and (r := accept(p, "titles")) is not None:
                return r
    if doi:
        try:
            p = await deps.crossref.by_doi(doi)
        except Exception:  # noqa: BLE001 - any failed lookup is "unverified"
            fail("crossref")
        else:
            if p is not None:
                return doi_result(p, "crossref_doi")
            notes.append("DOI not found")
    if title:
        try:
            found = await deps.crossref.search_title(title, limit=3)
        except Exception:  # noqa: BLE001
            fail("crossref")
        else:
            p = judged(found, lambda c: c)
            if p is not None and (r := accept(p, "crossref_title")) is not None:
                return r
    closest = state["closest"]
    unverified = bool(state["failed"]) or state["inconclusive"] or closest is not None
    return Resolution(
        status="unverified" if unverified else "not_found",
        closest=closest,
        notes=_tidy(notes, False),
    )
