from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import date

from citescout.http import HttpClient
from citescout.models import Paper
from citescout.sources.base import SourceError, parse_errors_as_source_error

BASE = "https://export.arxiv.org/api/query"
NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
_VERSION = re.compile(r"v\d+$")
_LETTER = re.compile(r"[^\W\d_]")
_BOOLEAN = {"and", "or", "andnot"}
_FIELD_PREFIX = re.compile(r"^(?:ti|au|abs|co|jr|cat|rn|id|all):", re.IGNORECASE)
_ID_PREFIX = re.compile(
    r"^(?:arxiv:|https?://(?:www\.)?arxiv\.org/(?:abs|pdf)/)", re.IGNORECASE
)


def _terms(query: str) -> list[str]:
    terms = []
    for raw in query.split():
        t = _FIELD_PREFIX.sub("", re.sub(r'["()]', "", raw))
        if t and t.lower() not in _BOOLEAN:
            terms.append(t)
    return terms


def _bare_id(arxiv_id: str) -> str:
    s = _ID_PREFIX.sub("", arxiv_id.strip())
    s = re.sub(r"\.pdf$", "", s, flags=re.IGNORECASE)
    return _VERSION.sub("", s)


def _text(entry: ET.Element, tag: str) -> str:
    el = entry.find(tag, NS)
    return " ".join((el.text or "").split()) if el is not None else ""


def _to_paper(entry: ET.Element) -> Paper | None:
    entry_id = _text(entry, "atom:id")
    title = _text(entry, "atom:title")
    if "/abs/" not in entry_id or not title:
        return None  # error entries and untitled records
    arxiv_id = _VERSION.sub("", entry_id.split("/abs/", 1)[1])
    published = _text(entry, "atom:published")[:10]
    try:
        pub_date = date.fromisoformat(published) if published else None
    except ValueError:
        pub_date = None
    return Paper(
        title=title,
        # every author as listed, but not a bare mark: the Qwen2.5 report's listing
        # "Qwen: An Yang, ..." comes back as "Qwen", ":", "An Yang", ...
        authors=[
            n
            for a in entry.findall("atom:author", NS)
            if _LETTER.search(n := _text(a, "atom:name"))
        ],
        year=pub_date.year if pub_date else None,
        publication_date=pub_date,
        venue_kind="preprint",
        abstract=_text(entry, "atom:summary") or None,
        doi=_text(entry, "arxiv:doi") or f"10.48550/arxiv.{arxiv_id}",
        arxiv_id=arxiv_id,
        found_by={"arxiv"},
    )


def _parse(xml: str, strict: bool = False) -> list[Paper]:
    root = ET.fromstring(xml)
    if strict and any(
        "/api/errors" in _text(e, "atom:id") for e in root.findall("atom:entry", NS)
    ):
        raise SourceError("arxiv", 200, f"arxiv error: {xml[:200]}")
    papers = (_to_paper(e) for e in root.findall("atom:entry", NS))
    return [p for p in papers if p is not None]


class ArxivSource:
    name = "arxiv"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    @parse_errors_as_source_error
    async def search(self, query: str, limit: int) -> list[Paper]:
        terms = _terms(query)
        if not terms:
            return []
        xml = await self.http.get_text(
            BASE,
            params={
                "search_query": " AND ".join(f"all:{t}" for t in terms),
                "max_results": limit,
            },
        )
        return _parse(xml, strict=True)

    @parse_errors_as_source_error
    async def by_id(self, arxiv_id: str) -> Paper | None:
        arxiv_id = _bare_id(arxiv_id)
        xml = await self.http.get_text(
            BASE, params={"id_list": arxiv_id, "max_results": 1}
        )
        papers = _parse(xml)
        return papers[0] if papers else None

    async def references(self, paper: Paper, limit: int) -> list[Paper]:
        return []

    async def citations(self, paper: Paper, limit: int) -> list[Paper]:
        return []
