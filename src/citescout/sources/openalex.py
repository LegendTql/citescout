from __future__ import annotations

import os
import re
from datetime import date
from typing import Any

from citescout.http import HttpClient
from citescout.models import Paper, VenueKind
from citescout.sources.base import SourceError, parse_errors_as_source_error

BASE = "https://api.openalex.org"
BATCH = 50
MAX_PER_PAGE = 200

_VENUE_KINDS: dict[str, VenueKind] = {
    "conference": "conference",
    "journal": "journal",
    "repository": "preprint",
}
_ARXIV_URL = re.compile(
    r"arxiv\.org/(?:abs|pdf)/([^\s?#]+?)(?:v\d+)?(?:\.pdf)?$", re.IGNORECASE
)
_ARXIV_DOI = re.compile(r"10\.48550/arxiv\.(.+)$", re.IGNORECASE)


def _short_id(url: str) -> str:
    return url.rsplit("/", 1)[-1]


def _abstract(index: dict[str, list[int]] | None) -> str | None:
    if not index:
        return None
    slots: dict[int, str] = {}
    for word, positions in index.items():
        for pos in positions:
            slots[pos] = word
    return " ".join(slots[i] for i in sorted(slots)) or None


def _arxiv_id(work: dict[str, Any]) -> str | None:
    ids = work.get("ids") or {}
    candidates = [ids.get("arxiv"), work.get("doi")]
    candidates += [loc.get("landing_page_url") for loc in work.get("locations") or []]
    for c in candidates:
        if not c:
            continue
        for rx in (_ARXIV_DOI, _ARXIV_URL):
            m = rx.search(c)
            if m:
                return m.group(1)
    return None


def _pub_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def _authors(work: dict[str, Any]) -> list[str]:
    """Every authorship in order: the author's name, or the name as printed on the
    work when OpenAlex has not matched the authorship to an author."""
    out = []
    for a in work.get("authorships") or []:
        name = (a.get("author") or {}).get("display_name") or a.get("raw_author_name")
        if isinstance(name, str) and name.strip():
            out.append(" ".join(name.split()))
    return out


def _biblio(work: dict[str, Any]) -> dict[str, str | None]:
    """Volume, issue and pages ("1098-1101") from OpenAlex's `biblio`."""
    b = work.get("biblio") or {}

    def text(key: str) -> str | None:
        v = b.get(key)
        t = " ".join(str(v).split()) if v is not None else ""
        return t or None

    first, last = text("first_page"), text("last_page")
    pages = f"{first}-{last}" if first and last and first != last else first or last
    return {"volume": text("volume"), "number": text("issue"), "pages": pages}


def _to_paper(work: dict[str, Any]) -> Paper:
    source = (work.get("primary_location") or {}).get("source") or {}
    return Paper(
        title=work.get("title") or work.get("display_name") or "",
        authors=_authors(work),
        **_biblio(work),
        year=work.get("publication_year"),
        publication_date=_pub_date(work.get("publication_date")),
        venue=source.get("display_name"),
        venue_kind=_VENUE_KINDS.get(source.get("type") or "", "other")
        if source
        else None,
        abstract=_abstract(work.get("abstract_inverted_index")),
        doi=work.get("doi"),
        arxiv_id=_arxiv_id(work),
        openalex_id=_short_id(work["id"]),
        citation_count=work.get("cited_by_count"),
        found_by={"openalex"},
    )


class OpenAlexSource:
    name = "openalex"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    def _params(self, **params: Any) -> dict[str, Any]:
        if self.http.contact_email:
            params["mailto"] = self.http.contact_email
        # without the key a request lands in the anonymous pool: answered slowly and
        # refused (429) under any load, which stalls every caller behind the retries
        key = os.environ.get("OPENALEX_API_KEY", "").strip()
        if key:
            params["api_key"] = key
        return params

    async def _works(self, **params: Any) -> list[dict[str, Any]]:
        data = await self.http.get_json(f"{BASE}/works", params=self._params(**params))
        return data.get("results", [])

    async def _work(self, path: str) -> dict[str, Any] | None:
        try:
            return await self.http.get_json(
                f"{BASE}/works/{path}", params=self._params()
            )
        except SourceError as e:
            if e.status == 404:
                return None
            raise

    @parse_errors_as_source_error
    async def search(self, query: str, limit: int) -> list[Paper]:
        works = await self._works(
            search=query, **{"per-page": min(limit, MAX_PER_PAGE)}
        )
        return [_to_paper(w) for w in works]

    @parse_errors_as_source_error
    async def by_id(self, openalex_id: str) -> Paper | None:
        work = await self._work(_short_id(openalex_id))
        return _to_paper(work) if work else None

    @parse_errors_as_source_error
    async def resolve(self, paper: Paper) -> Paper | None:
        if paper.openalex_id:
            return await self.by_id(paper.openalex_id)
        if paper.doi:
            path = f"doi:{paper.doi}"
        elif paper.arxiv_id:
            path = f"doi:10.48550/arxiv.{paper.arxiv_id}"
        else:
            return None
        work = await self._work(path)
        return _to_paper(work) if work else None

    @parse_errors_as_source_error
    async def references(self, paper: Paper, limit: int) -> list[Paper]:
        full = await self._work_for(paper)
        if full is None:
            return []
        ids = [_short_id(u) for u in full.get("referenced_works") or []][:limit]
        out: list[Paper] = []
        for i in range(0, len(ids), BATCH):
            chunk = ids[i : i + BATCH]
            works = await self._works(
                filter="openalex_id:" + "|".join(chunk), **{"per-page": len(chunk)}
            )
            out.extend(_to_paper(w) for w in works)
        return out

    @parse_errors_as_source_error
    async def citations(self, paper: Paper, limit: int) -> list[Paper]:
        oid = paper.openalex_id
        if not oid:
            resolved = await self.resolve(paper)
            oid = resolved.openalex_id if resolved else None
        if not oid:
            return []
        works = await self._works(
            filter=f"cites:{oid}",
            sort="cited_by_count:desc",
            **{"per-page": min(limit, MAX_PER_PAGE)},
        )
        return [_to_paper(w) for w in works]

    @parse_errors_as_source_error
    async def pdf_url(self, paper: Paper) -> str | None:
        """PDF URL of the work's best open-access location, else its `oa_url` when that
        points at a PDF; None when the work or such a location is missing."""
        work = await self._work_for(paper)
        if not work:
            return None
        url = (work.get("best_oa_location") or {}).get("pdf_url")
        if not url:
            oa = (work.get("open_access") or {}).get("oa_url")
            url = oa if oa and oa.lower().split("?")[0].endswith(".pdf") else None
        return url or None

    async def _work_for(self, paper: Paper) -> dict[str, Any] | None:
        if paper.openalex_id:
            return await self._work(paper.openalex_id)
        if paper.doi:
            return await self._work(f"doi:{paper.doi}")
        if paper.arxiv_id:
            return await self._work(f"doi:10.48550/arxiv.{paper.arxiv_id}")
        return None
