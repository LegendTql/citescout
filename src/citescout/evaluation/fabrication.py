"""Fabricated-reference measurement: LLM-only baseline and an existence audit."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Awaitable, Callable, Iterable
from datetime import date
from typing import Literal, NamedTuple

from pydantic import BaseModel

from citescout.evaluation.items import EvalItem
from citescout.evaluation.runner import FindOutcome, ResultRow
from citescout.evaluation.score import RecRow
from citescout.index.db import title_key
from citescout.index.match import (
    PREFIX_SQL,  # noqa: F401 - re-exported for tests
    TITLES_PREFIX_SQL,  # noqa: F401 - re-exported for tests
    ExternalIndex,
    IndexCand,
    Judge,
    external_index,
    index_candidates,
    lower_doi,
    titles_candidates,
)
from citescout.llm import LLM, count_tokens
from citescout.models import Paper

log = logging.getLogger(__name__)

Lookup = Callable[[str], Awaitable[list[Paper]]]

SYSTEM = "You are a careful research assistant. Only name papers that really exist."


class Proposed(BaseModel):
    title: str
    authors: list[str] = []
    year: int | None = None
    venue: str | None = None


class _Proposals(BaseModel):
    papers: list[Proposed] = []


async def llm_only(text: str, llm: LLM, k: int = 10) -> list[Proposed]:
    """One JSON call, no tools and no search: the model's own list of references."""
    user = (
        f"List up to {k} published papers that should be cited for this sentence. "
        "Return JSON {papers: [{title, authors, year, venue}]}. Only real papers.\n\n"
        f"Sentence: {text}"
    )
    out = await llm.complete_json(SYSTEM, user, _Proposals)
    return [p for p in out.papers if title_key(p.title)][:k]


Verdict = Literal["exists", "fabricated", "unverified"]
VERDICTS = ("exists", "fabricated", "unverified")


class Match(BaseModel):
    """The record that confirmed a proposed title."""

    title: str
    key: str  # title_key of the matched record's title
    year: int | None = None
    when: date | None = None  # publication date (index papers), else None
    node: str | None = None  # "p:<id>" / "x:<openalex id>" for index records
    doi: str | None = None
    index_id: int | None = None
    where: Literal["index", "external", "titles", "lookup"]


class Verification(BaseModel):
    verdict: Verdict
    match: Match | None = None


class _Cand(NamedTuple):
    title: str
    year: int | None
    authors: list[str]
    match: Match


def _cand(title: str, year: int | None, authors: list[str], where: str, **kw) -> _Cand:
    match = Match(title=title, key=title_key(title), year=year, where=where, **kw)
    return _Cand(title, year, authors, match)


def _from_index(c: IndexCand) -> _Cand:
    return _cand(
        c.title,
        c.year,
        c.authors,
        c.where,
        when=c.when,
        node=c.node,
        doi=c.doi,
        index_id=c.index_id,
    )


def _index_candidates(
    db: sqlite3.Connection, ext: ExternalIndex, title: str
) -> list[_Cand]:
    return [_from_index(c) for c in index_candidates(db, title, ext=ext)]


def _titles_candidates(titles: sqlite3.Connection, title: str) -> list[_Cand]:
    return [_from_index(c) for c in titles_candidates(titles, title)]


async def verify(
    p: Proposed,
    db: sqlite3.Connection,
    lookup: Lookup,
    ext: ExternalIndex | None = None,
    titles: sqlite3.Connection | None = None,
) -> Verification:
    """Check a proposed reference: the local index, then the title table (`titles`,
    see `citescout.evaluation.titles`), then the outside `lookup`.

    "exists" (with the matched record) when one confirms the title, "fabricated"
    when none does, "unverified" when the evidence is inconclusive: a short generic
    title without corroboration, or a failed check (index query or lookup error).
    """
    key = title_key(p.title)
    if not key:
        return Verification(verdict="fabricated")
    rules = Judge(p.title, p.year, p.authors)
    failed = False

    def judge(cands: list[_Cand]) -> Match | None:
        c = rules(cands)
        return c.match if c is not None else None

    try:
        if ext is None:
            ext = external_index(db)
        m = judge(_index_candidates(db, ext, p.title))
    except (sqlite3.Error, ValueError) as e:  # a failed check is not evidence
        log.warning("index check failed for %r: %s", p.title, e)
        m, failed = None, True
    if m is None and titles is not None:
        try:
            m = judge(_titles_candidates(titles, p.title))
        except (sqlite3.Error, ValueError) as e:
            log.warning("title table check failed for %r: %s", p.title, e)
            failed = True
    if m is not None:
        return Verification(verdict="exists", match=m)
    try:
        found = await lookup(p.title)
    except Exception:  # noqa: BLE001 - a failed check is not evidence of fabrication
        return Verification(verdict="unverified")
    m = judge(
        [
            _cand(r.title, r.year, r.authors, "lookup", doi=lower_doi(r.doi))
            for r in found
        ]
    )
    if m is not None:
        return Verification(verdict="exists", match=m)
    if rules.inconclusive or failed:
        return Verification(verdict="unverified")
    return Verification(verdict="fabricated")


async def exists(
    p: Proposed,
    db: sqlite3.Connection,
    lookup: Lookup,
    ext: ExternalIndex | None = None,
    titles: sqlite3.Connection | None = None,
) -> bool:
    return (await verify(p, db, lookup, ext, titles)).verdict == "exists"


def _leaks(item: EvalItem, m: Match | None, key: str) -> bool:
    """The record is the paper under evaluation, or dated on/after its cutoff."""
    keys = {k.lower() for k in item.exclude_keys}
    if key in keys:
        return True
    if m is None:
        return False
    if (m.node and m.node in item.exclude) or (m.doi and m.doi in keys):
        return True
    if m.key in keys:
        return True
    cut = item.published_before
    if cut is None:
        return False
    if m.when is not None:
        return m.when >= cut
    return m.year is not None and m.year > cut.year


def make_llm_only_find(
    llm: LLM,
    db: sqlite3.Connection,
    lookup: Lookup,
    k: int = 10,
    titles: sqlite3.Connection | None = None,
) -> Callable[[EvalItem, str], Awaitable[FindOutcome]]:
    """The `find` for preset L0-llm-only: propose from memory, then check existence.

    A confirmed proposal carries the matched record (node, DOI, title key, index id)
    so it is scored like any other config's recommendation. Proposals that are the
    paper under evaluation or dated after its cutoff are dropped (the other configs
    cannot return them either).
    """
    ext = external_index(db)  # once per run

    async def find(item: EvalItem, config: str) -> FindOutcome:
        with count_tokens() as counter:
            proposals = await llm_only(item.text, llm, k)
        recs = []
        seen: set[str] = set()
        for p in proposals:
            key = title_key(p.title)
            if key in seen:
                continue
            seen.add(key)
            v = await verify(p, db, lookup, ext, titles)
            m = v.match
            if _leaks(item, m, key):
                continue
            if m is None:
                rec = RecRow(key=key, title=p.title, verdict=v.verdict)
            else:
                ident = m.node or m.doi or m.key
                if ident in seen:
                    continue  # two spellings of the same record
                seen.add(ident)
                rec = RecRow(
                    node=m.node,
                    doi=m.doi,
                    key=m.key,
                    title=p.title,
                    verdict=v.verdict,
                    index_id=m.index_id,
                )
            recs.append(rec)
        return FindOutcome(recs=recs, tokens=counter.tokens, steps=1, stop="llm-only")

    return find


def fab_summary(counts: Iterable[dict[str, int]]) -> dict[str, float]:
    """Summed exists / fabricated / unverified counts and
    rate = fabricated / (exists + fabricated)."""
    tot = dict.fromkeys(VERDICTS, 0)
    for c in counts:
        for v in VERDICTS:
            tot[v] += c.get(v, 0)
    den = tot["exists"] + tot["fabricated"]
    return {**tot, "rate": tot["fabricated"] / den if den else 0.0}


def _stored(r: RecRow) -> Verdict:
    return r.verdict if r.verdict in VERDICTS else "unverified"  # type: ignore[return-value]


def stored_l0_counts(rows: list[ResultRow]) -> dict[tuple[str, str], dict[str, int]]:
    """Per L0 row: counts of the verdicts stored at run time (the `--no-audit` view;
    other configs have no counts). Error rows are skipped."""
    out: dict[tuple[str, str], dict[str, int]] = {}
    for row in rows:
        if row.error or not row.config.startswith("L0"):
            continue
        c = out.setdefault((row.config, row.item_id), dict.fromkeys(VERDICTS, 0))
        for r in row.recs:
            c[_stored(r)] += 1
    return out


async def audit_rows(
    rows: list[ResultRow],
    db: sqlite3.Connection,
    lookup: Lookup,
    titles: sqlite3.Connection | None = None,
) -> dict[tuple[str, str], dict[str, int]]:
    """Per (config, item_id) row: counts of exists / fabricated / unverified
    recommendations (aggregate with `fab_summary`). Error rows are skipped.

    L0 rows keep the verdicts stored at run time; other configs' recommendations are
    re-checked: index node or DOI, else the title through `verify`.
    """
    ext = external_index(db)
    counts: dict[tuple[str, str], dict[str, int]] = {}
    memo: dict[str, Verdict] = {}

    def node_ok(node: str) -> bool:
        kind, _, ident = node.partition(":")
        if kind == "p" and ident.isdigit():
            sql, arg = "SELECT 1 FROM papers WHERE id = ?", int(ident)
        elif kind == "x":
            sql, arg = "SELECT 1 FROM external_works WHERE openalex_id = ?", ident
        else:
            return False
        return bool(db.execute(sql, (arg,)).fetchone())

    def doi_ok(doi: str) -> bool:
        return (
            bool(
                db.execute(
                    "SELECT 1 FROM papers WHERE doi = ? LIMIT 1", (doi,)
                ).fetchone()
            )
            or doi in ext.dois
        )

    async def rec_verdict(config: str, r: RecRow) -> Verdict:
        if config.startswith("L0"):
            return _stored(r)
        if r.node and node_ok(r.node):
            return "exists"
        if r.doi and doi_ok(r.doi.strip().lower()):
            return "exists"
        if r.key not in memo:
            v = await verify(Proposed(title=r.title), db, lookup, ext, titles)
            memo[r.key] = v.verdict
        return memo[r.key]

    for row in rows:
        if row.error:
            continue
        c = counts.setdefault((row.config, row.item_id), dict.fromkeys(VERDICTS, 0))
        for r in row.recs:
            try:
                v = await rec_verdict(row.config, r)
            except Exception:  # noqa: BLE001 - isolate one bad rec
                v = "unverified"
            c[v] += 1
    return counts
