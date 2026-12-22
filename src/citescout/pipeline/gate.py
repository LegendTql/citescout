"""Existence gate: a paper passes only if an authoritative record confirms it."""

from __future__ import annotations

import logging
import re
from typing import Literal

from pydantic import BaseModel
from unidecode import unidecode

from citescout.models import Paper
from citescout.pipeline.relevance import _find_span
from citescout.sources.arxiv import ArxivSource
from citescout.sources.crossref import Crossref
from citescout.sources.dblp import Dblp
from citescout.sources.openalex import OpenAlexSource
from citescout.text import normalize_title, title_similarity

MIN_TITLE_SIMILARITY = 90
_ARXIV_DOI_PREFIX = "10.48550/arxiv."
_AUTHORITATIVE_ONLY = ("doi", "dblp_key")
_CORR_PREFIX = "journals/corr/"
logger = logging.getLogger(__name__)


def last_name(author: str) -> str:
    tokens = author.split()
    return re.sub(r"[^a-z]", "", unidecode(tokens[-1]).lower()) if tokens else ""


def _main_title(title: str) -> str:
    """The part before the first ": " ("Spanner: Google's ..." -> "Spanner")."""
    return title.split(": ", 1)[0]


def _titles_match(a: str, b: str) -> bool:
    """Full titles match, or one side's main title matches the other's full title.

    Main title against main title alone is not enough: "X: A" and "X: B" differ.
    """
    pairs = ((a, b), (_main_title(a), b), (a, _main_title(b)))
    return any(title_similarity(x, y) >= MIN_TITLE_SIMILARITY for x, y in pairs)


def _matches(candidate: Paper, record: Paper) -> bool:
    if not _titles_match(candidate.title, record.title):
        return False
    if (
        candidate.year is not None
        and record.year is not None
        and abs(candidate.year - record.year) > 1
    ):
        return False
    if candidate.authors and record.authors:
        return last_name(candidate.authors[0]) == last_name(record.authors[0])
    return True


def _merge(auth: Paper, cand: Paper) -> Paper:
    data = {}
    for name in Paper.model_fields:
        a, c = getattr(auth, name), getattr(cand, name)
        if name in _AUTHORITATIVE_ONLY:
            data[name] = a  # never taken from the unverified candidate
        elif name == "found_by":
            data[name] = set(a) | set(c)
        elif name == "authors":
            data[name] = a or c
        elif name == "abstract":
            # The judge's evidence was checked against the candidate's abstract.
            data[name] = c if c else a
        else:
            data[name] = a if a is not None else c
    return Paper(**data)


async def _authoritative(
    paper: Paper, crossref: Crossref, arxiv: ArxivSource, openalex: OpenAlexSource
) -> Paper | None:
    doi = paper.doi
    if doi and not doi.startswith(_ARXIV_DOI_PREFIX):
        return await crossref.by_doi(doi)
    arxiv_id = paper.arxiv_id
    if not arxiv_id and doi:
        arxiv_id = doi[len(_ARXIV_DOI_PREFIX) :]
    if arxiv_id:
        return await arxiv.by_id(arxiv_id)
    if paper.openalex_id:
        return await openalex.by_id(paper.openalex_id)
    hits = [
        h
        for h in await crossref.search_title(paper.title, limit=3)
        if _matches(paper, h)
    ]
    if not hits:
        return None
    return max(hits, key=lambda h: title_similarity(paper.title, h.title))


def _same_version(merged: Paper, hit: Paper) -> bool:
    """A DBLP hit usable for enrichment: same paper and, as far as known, same version."""
    if not hit.dblp_key or not _matches(merged, hit):
        return False
    if hit.doi and hit.doi != merged.doi:
        return False
    # CoRR entries are arXiv versions: BibTeX would say journal={CoRR}.
    return not hit.dblp_key.startswith(_CORR_PREFIX) or merged.venue_kind == "preprint"


class GateOutcome(BaseModel):
    status: Literal["verified", "rejected", "unverified"]
    paper: Paper | None = None
    reason: str = ""
    dblp_failed: bool = False  # DBLP enrichment lookup failed (paper still verified)


async def _check_external(paper: Paper, openalex: OpenAlexSource) -> GateOutcome:
    """External works are real only if their OpenAlex record is found; it supplies the metadata."""
    if not paper.openalex_id:
        return GateOutcome(status="rejected", reason="external work has no OpenAlex id")
    try:
        record = await openalex.by_id(paper.openalex_id)
    except Exception as exc:  # noqa: BLE001 - any resolver failure affects this paper only
        logger.warning("openalex lookup failed for %s: %r", paper.openalex_id, exc)
        return GateOutcome(status="unverified", reason=f"lookup failed: {exc!r}")
    if record is None:
        return GateOutcome(status="rejected", reason="no OpenAlex record found")
    if not _matches(paper, record):
        return GateOutcome(
            status="rejected", reason="metadata mismatch with OpenAlex record"
        )
    verified = record.model_copy(
        update={
            "source": "external",
            # The judge's evidence was checked against the candidate's abstract.
            "abstract": paper.abstract or record.abstract,
            "openalex_id": record.openalex_id or paper.openalex_id,
            "found_by": set(record.found_by) | set(paper.found_by),
        }
    )
    return GateOutcome(status="verified", paper=verified, reason="verified (openalex)")


async def check_existence(
    paper: Paper,
    *,
    crossref: Crossref,
    dblp: Dblp,
    arxiv: ArxivSource,
    openalex: OpenAlexSource,
) -> GateOutcome:
    if paper.source == "index":
        if paper.index_id is None or not paper.dblp_key:
            return GateOutcome(
                status="rejected", reason="index paper lacks an index row or record key"
            )
        # The index row comes from a DBLP record, or (preprint tier, key "arxiv:<id>")
        # from an arXiv record: authoritative, no network needed.
        if paper.dblp_key.startswith("arxiv:"):
            return GateOutcome(
                status="verified", paper=paper, reason="verified (index, arXiv record)"
            )
        return GateOutcome(status="verified", paper=paper, reason="verified (index)")
    if paper.source == "external":
        return await _check_external(paper, openalex)
    try:
        record = await _authoritative(paper, crossref, arxiv, openalex)
    except Exception as exc:  # noqa: BLE001 - any resolver failure affects this paper only
        logger.warning("existence check failed for %s: %r", paper.key, exc)
        return GateOutcome(status="unverified", reason=f"lookup failed: {exc!r}")
    if record is None:
        return GateOutcome(status="rejected", reason="no authoritative record found")
    if not _matches(paper, record):
        return GateOutcome(
            status="rejected", reason="metadata mismatch with authoritative record"
        )
    merged = _merge(record, paper)
    # DBLP is enrichment only: failures never affect a verified paper.
    try:
        hits = await dblp.search_title(merged.title, limit=3)
    except Exception as exc:  # noqa: BLE001 - DBLP is enrichment only
        logger.warning("dblp enrichment failed for %s: %r", paper.key, exc)
        return GateOutcome(
            status="verified", paper=merged, reason="verified", dblp_failed=True
        )
    good = [h for h in hits if _same_version(merged, h)]
    if good:
        best = max(
            good,
            key=lambda h: (
                h.venue_kind == merged.venue_kind,
                title_similarity(merged.title, h.title),
            ),
        )
        updates: dict = {"dblp_key": best.dblp_key}
        if not merged.venue and best.venue:
            updates["venue"] = best.venue
            updates["venue_kind"] = best.venue_kind
        merged = merged.model_copy(update=updates)
    return GateOutcome(status="verified", paper=merged, reason="verified")


async def verify_existence(
    paper: Paper,
    *,
    crossref: Crossref,
    dblp: Dblp,
    arxiv: ArxivSource,
    openalex: OpenAlexSource,
) -> Paper | None:
    outcome = await check_existence(
        paper, crossref=crossref, dblp=dblp, arxiv=arxiv, openalex=openalex
    )
    return outcome.paper if outcome.status == "verified" else None


EVIDENCE_DROPPED = "evidence not in the verified record"


def _contains_main_title(candidate: str, record: str) -> bool:
    """`candidate` contains the record's main title as whole words (normalized)."""
    main = normalize_title(_main_title(record))
    return bool(main) and f" {main} " in f" {normalize_title(candidate)} "


def confirm_evidence(
    evidence: str, depth: str, candidate: Paper, verified: Paper
) -> tuple[Paper, str] | None:
    """The paper to return and its evidence span, or None when the evidence is lost.

    The judge checked `evidence` against the candidate's text; the gate may hand back
    another title (an authoritative record matched on its main title alone) or, in
    principle, another abstract. Evidence must be a span of the returned paper's title
    (depth "title") or abstract (any other depth). For title depth, a candidate title
    that contains the record's main title (the same work, its longer title) is kept on
    the verified paper. The returned span is the verified text's own spelling.
    """
    text = verified.title if depth == "title" else (verified.abstract or "")
    span = _find_span(evidence, text)
    if span is not None:
        return verified, span
    if depth == "title" and _contains_main_title(candidate.title, verified.title):
        span = _find_span(evidence, candidate.title)
        if span is not None:
            return verified.model_copy(update={"title": candidate.title}), span
    return None
