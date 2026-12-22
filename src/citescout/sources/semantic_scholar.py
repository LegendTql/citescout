from __future__ import annotations

from datetime import date
from typing import Any

from citescout.http import HttpClient
from citescout.models import Paper, VenueKind
from citescout.sources.base import SourceError, parse_errors_as_source_error

BASE = "https://api.semanticscholar.org/graph/v1"
FIELDS = (
    "title,abstract,year,publicationDate,venue,publicationVenue,"
    "externalIds,citationCount,authors,publicationTypes"
)


def _venue_kind(rec: dict[str, Any]) -> VenueKind | None:
    pv = rec.get("publicationVenue") or {}
    names = [rec.get("venue") or "", pv.get("name") or ""]
    if pv.get("type") == "repository" or any("arxiv" in n.lower() for n in names):
        return "preprint"
    types = rec.get("publicationTypes")
    if not types:
        return None
    if "Conference" in types:
        return "conference"
    if "JournalArticle" in types:
        return "journal"
    return "other"


def _pub_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def _to_paper(rec: dict[str, Any]) -> Paper:
    ext = rec.get("externalIds") or {}
    venue = rec.get("venue") or (rec.get("publicationVenue") or {}).get("name") or None
    return Paper(
        title=rec.get("title") or "",
        authors=[a["name"] for a in rec.get("authors") or [] if a.get("name")],
        year=rec.get("year"),
        publication_date=_pub_date(rec.get("publicationDate")),
        venue=venue,
        venue_kind=_venue_kind(rec),
        abstract=rec.get("abstract") or None,
        doi=ext.get("DOI"),
        arxiv_id=ext.get("ArXiv"),
        s2_id=rec.get("paperId"),
        citation_count=rec.get("citationCount"),
        found_by={"semantic_scholar"},
    )


def _paper_id(paper: Paper) -> str | None:
    if paper.s2_id:
        return paper.s2_id
    if paper.doi:
        return f"DOI:{paper.doi}"
    if paper.arxiv_id:
        return f"ARXIV:{paper.arxiv_id}"
    return None


class SemanticScholarSource:
    name = "semantic_scholar"

    def __init__(self, http: HttpClient, api_key: str | None) -> None:
        self.http = http
        self.api_key = api_key

    async def _get(self, path: str, **params: Any) -> dict[str, Any]:
        headers = {"x-api-key": self.api_key} if self.api_key else None
        return await self.http.get_json(
            f"{BASE}{path}", params={**params, "fields": FIELDS}, headers=headers
        )

    @parse_errors_as_source_error
    async def search(self, query: str, limit: int) -> list[Paper]:
        data = await self._get("/paper/search", query=query, limit=limit)
        return [_to_paper(r) for r in data.get("data") or []]

    async def _neighbors(
        self, paper: Paper, edge: str, wrapper: str, limit: int
    ) -> list[Paper]:
        pid = _paper_id(paper)
        if pid is None:
            return []
        try:
            data = await self._get(f"/paper/{pid}/{edge}", limit=limit)
        except SourceError as e:
            if e.status == 404:
                return []
            raise
        return [
            _to_paper(item[wrapper])
            for item in data.get("data") or []
            if (item.get(wrapper) or {}).get("title")
        ]

    # Graph calls are skipped without an API key: the unauthenticated pool
    # rate-limits them so hard that each costs minutes of retries.
    @parse_errors_as_source_error
    async def references(self, paper: Paper, limit: int) -> list[Paper]:
        if not self.api_key:
            return []
        return await self._neighbors(paper, "references", "citedPaper", limit)

    @parse_errors_as_source_error
    async def citations(self, paper: Paper, limit: int) -> list[Paper]:
        if not self.api_key:
            return []
        return await self._neighbors(paper, "citations", "citingPaper", limit)
