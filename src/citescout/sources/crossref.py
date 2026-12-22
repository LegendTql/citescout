from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import quote

from citescout.http import HttpClient
from citescout.models import Paper, VenueKind
from citescout.sources.base import SourceError, parse_errors_as_source_error
from citescout.text import normalize_title

BASE = "https://api.crossref.org"

_VENUE_KINDS: dict[str, VenueKind] = {
    "proceedings-article": "conference",
    "journal-article": "journal",
    "posted-content": "preprint",
}
_TAGS = re.compile(r"<[^>]+>")
_SPACES = re.compile(r"\s+")


def _clean_abstract(raw: str | None) -> str | None:
    if not raw:
        return None
    text = _SPACES.sub(" ", html.unescape(_TAGS.sub(" ", raw))).strip()
    # Tag removal leaves a space before punctuation that followed inline markup.
    text = re.sub(r"\s+([.,;:!?)])", r"\1", text)
    return text or None


def _year(work: dict[str, Any]) -> int | None:
    for field in ("issued", "published-print", "published-online"):
        parts = (work.get(field) or {}).get("date-parts") or [[]]
        if parts[0] and parts[0][0]:
            return int(parts[0][0])
    return None


def _author(a: dict[str, Any]) -> str | None:
    name = " ".join(x for x in (a.get("given"), a.get("family")) if x)
    return name or a.get("name") or None


# works that stand alone (no proceedings or journal whose editors these could be):
# the people Crossref lists as their editors wrote them. An RFC lists its "Ed."
# author so (RFC 8478: Y. Collet, author; M. Kucherawy, editor)
_OWN_EDITOR_TYPES = frozenset(["report", "report-component", "standard"])
_RFC_DOI = re.compile(r"^10\.17487/rfc\d+$", re.IGNORECASE)


def _authors(work: dict[str, Any]) -> list[str]:
    """Every author, in Crossref's order; for a work that stands alone (a report, a
    standard, an RFC) also its editors, after the authors: they are its writers."""
    people = list(work.get("author") or [])
    if (work.get("type") or "") in _OWN_EDITOR_TYPES or _RFC_DOI.match(
        work.get("DOI") or ""
    ):
        people += work.get("editor") or []
    names = [n for n in map(_author, people) if n]
    return list(dict.fromkeys(names))  # one person listed in both roles: once


def _field(work: dict[str, Any], key: str) -> str | None:
    """A short text field ("volume", "issue", "page"), whitespace collapsed."""
    value = work.get(key)
    text = " ".join(str(value).split()) if value is not None else ""
    return text or None


def _clean_title(raw: str) -> str:
    return _SPACES.sub(" ", _TAGS.sub("", html.unescape(raw))).strip()


def _title(work: dict[str, Any]) -> str:
    """Title plus the first subtitle (ACM stores "Spanner" + "Google's ...")."""
    titles = work.get("title") or []
    title = _clean_title(titles[0]) if titles and titles[0] else ""
    subtitles = work.get("subtitle") or []
    sub = _clean_title(subtitles[0]) if subtitles and subtitles[0] else ""
    if title and sub and normalize_title(sub) not in normalize_title(title):
        title = f"{title}: {sub}"
    return title


def _venue_kind(work_type: str, containers: list[str]) -> VenueKind | None:
    """Known Crossref types map to a kind; a chapter in proceedings is a conference."""
    if work_type == "book-chapter" and any(
        "proceedings" in (c or "").lower() for c in containers
    ):
        return "conference"
    return _VENUE_KINDS.get(work_type)


def _to_paper(work: dict[str, Any]) -> Paper | None:
    title = _title(work)
    if not title:
        return None
    containers = work.get("container-title") or []
    return Paper(
        title=title,
        authors=_authors(work),
        year=_year(work),
        venue=containers[0] if containers else None,
        venue_kind=_venue_kind(work.get("type") or "", containers),
        volume=_field(work, "volume"),
        number=_field(work, "issue"),
        pages=_field(work, "page"),
        abstract=_clean_abstract(work.get("abstract")),
        doi=work.get("DOI"),
        citation_count=work.get("is-referenced-by-count"),
        found_by={"crossref"},
    )


class Crossref:
    name = "crossref"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    def _params(self, **params: Any) -> dict[str, Any]:
        if self.http.contact_email:
            params["mailto"] = self.http.contact_email
        return params

    @parse_errors_as_source_error
    async def by_doi(self, doi: str) -> Paper | None:
        path = quote(doi.strip(), safe="/")
        try:
            data = await self.http.get_json(
                f"{BASE}/works/{path}", params=self._params()
            )
        except SourceError as e:
            if e.status == 404:
                return None
            raise
        return _to_paper(data.get("message") or {})

    @parse_errors_as_source_error
    async def search_title(self, title: str, limit: int = 3) -> list[Paper]:
        data = await self.http.get_json(
            f"{BASE}/works",
            params=self._params(**{"query.bibliographic": title, "rows": limit}),
        )
        items = (data.get("message") or {}).get("items") or []
        return [p for p in map(_to_paper, items) if p is not None]
