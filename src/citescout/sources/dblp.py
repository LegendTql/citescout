from __future__ import annotations

import re
from typing import Any

from citescout.http import HttpClient
from citescout.models import Paper, VenueKind
from citescout.sources.base import SourceError, parse_errors_as_source_error

SEARCH_URL = "https://dblp.org/search/publ/api"
REC_URL = "https://dblp.org/rec"

_VENUE_KINDS: dict[str, VenueKind] = {
    "Conference and Workshop Papers": "conference",
    "Journal Articles": "journal",
    "Informal and Other Publications": "preprint",
}
_DISAMBIGUATION = re.compile(r"\s+\d{4}$")
# DBLP is enrichment only and often answers with a bot challenge (202): never
# spend retries on it.
_NO_RETRY = 0


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _author_name(a: Any) -> str:
    text = a.get("text", "") if isinstance(a, dict) else str(a)
    return _DISAMBIGUATION.sub("", text).strip()


def _to_paper(info: dict[str, Any]) -> Paper | None:
    title = (info.get("title") or "").strip().rstrip(".").strip()
    if not title:
        return None
    venues = _as_list(info.get("venue"))
    year = info.get("year")
    return Paper(
        title=title,
        authors=[
            n
            for n in (
                _author_name(a)
                for a in _as_list((info.get("authors") or {}).get("author"))
            )
            if n
        ],
        year=int(year) if year and str(year).isdigit() else None,
        venue=str(venues[0]) if venues else None,
        venue_kind=_VENUE_KINDS.get(info.get("type") or "", "other"),
        doi=info.get("doi"),
        dblp_key=info.get("key"),
        found_by={"dblp"},
    )


class Dblp:
    name = "dblp"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    @parse_errors_as_source_error
    async def search_title(self, title: str, limit: int = 3) -> list[Paper]:
        data = await self.http.get_json(
            SEARCH_URL,
            params={"q": title, "format": "json", "h": limit},
            max_retries=_NO_RETRY,
        )
        hits = _as_list(((data.get("result") or {}).get("hits") or {}).get("hit"))
        papers = [_to_paper(h.get("info") or {}) for h in hits]
        return [p for p in papers if p is not None]

    @parse_errors_as_source_error
    async def bibtex(self, dblp_key: str) -> str:
        url = f"{REC_URL}/{dblp_key}.bib"
        text = await self.http.get_text(url, max_retries=_NO_RETRY)
        if not text.lstrip().startswith("@"):
            raise SourceError("dblp.org", 200, "dblp returned a non-BibTeX body")
        return text
