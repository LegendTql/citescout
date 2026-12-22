"""Official pages and repositories of tools and documentation (Wikidata, GitHub).

A tool nobody introduced in a paper (Nginx, Redis, a kernel manual) is cited as a web
page. This looks the named thing up in two free public sources:

1. Wikidata: an entity whose label or alias equals the name (compact form) and that
   has an official website (P856) or a source code repository (P1324);
2. GitHub repository search: a repository whose name equals the name (compact form)
   with at least `MIN_STARS` stars.

Neither source is cutoff-aware, so the per-spot evaluation never uses this. Every
failure gives `[]`; politeness: one request per second per host, a 10 s timeout, a
generic User-Agent. After a rate-limit answer (HTTP 403/429) GitHub is not called again
for the rest of the process.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

from citescout.names import compact
from citescout.pipeline.bibtex import TEXT_MAX, page_bibtex, valid_page_url
from citescout.slot_models import PageSuggestion
from citescout.sources.base import SourceError

if TYPE_CHECKING:
    from citescout.http import HttpClient

log = logging.getLogger(__name__)

WIKIDATA = "https://www.wikidata.org/w/api.php"
GITHUB = "https://api.github.com/search/repositories"
# Wikimedia asks for a descriptive User-Agent with a way to reach the project: the
# project page, never personal data.
USER_AGENT = "citescout/0.1 (+https://github.com/LegendTql/citescout)"
MIN_STARS = 100
DOMINANT_STARS = 1000  # a repository whose owner is not the name needs this many ...
DOMINANCE = 10  # ... and this multiple of the next same-named repository's stars
MAX_PAGES = 3
MIN_NAME = 3  # shorter compact names ("Go", "R") are too ambiguous
CACHE_MAX = 2000
# a Wikidata item is software-like when it has one of: source code repository,
# programmed in, software version identifier, operating system
SOFTWARE_PROPS = ("P1324", "P277", "P348", "P306")
_NOT_SOFTWARE = re.compile(
    r"\b(singers?|musicians?|bands?|albums?|songs?|films?|actors?|actress|journals?|"
    r"magazines?|newspapers?|persons?|politicians?|footballers?|villages?|cit(?:y|ies)|"
    r"rivers?|python library|client library|bindings?|wrapper)\b",
    re.IGNORECASE,
)
_COMPANY = re.compile(r"\bcompan(?:y|ies)\b", re.IGNORECASE)
_SOFTWARE = re.compile(r"\bsoftware\b", re.IGNORECASE)
MIN_INTERVAL = 1.0  # seconds between two requests to one host
TIMEOUT = 10.0
_RATE_LIMITED = (403, 429)

Fetcher = Callable[[str, dict[str, Any]], Awaitable[Any]]
"""GET `url` with query `params`, return the parsed JSON; raise `SourceError`."""


def http_fetcher(http: HttpClient) -> Fetcher:
    async def fetch(url: str, params: dict[str, Any]) -> Any:
        github = urlparse(url).hostname == "api.github.com"
        return await http.get_json(
            url,
            params=params,
            headers={"User-Agent": USER_AGENT},
            max_retries=0 if github else 1,
        )

    return fetch


def _claim_url(claims: dict, prop: str) -> str | None:
    """The best valid url of a claim list: preferred rank first, deprecated never."""
    ranked = []
    for c in claims.get(prop) or []:
        rank = c.get("rank", "normal")
        value = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if rank != "deprecated" and valid_page_url(value):
            ranked.append((rank != "preferred", value))
    return min(ranked)[1] if ranked else None


def _software_like(desc: str, claims: dict) -> bool:
    if not any(claims.get(p) for p in SOFTWARE_PROPS):
        return False
    if _NOT_SOFTWARE.search(desc):
        return False
    return not (_COMPANY.search(desc) and not _SOFTWARE.search(desc))


def _same_url(a: str, b: str) -> bool:
    return a.lower().rstrip("/") == b.lower().rstrip("/")


def _key(name: str) -> str:
    return f"{compact(name)[:20] or 'page'}page"


page_cite_key = _key  # the cite key of a page, from the name of the thing


class ToolLookup:
    def __init__(
        self,
        fetch: Fetcher,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    ) -> None:
        self._fetch = fetch
        self._clock = clock
        self._sleep = sleep
        self._locks: dict[str, asyncio.Lock] = {}
        self._last: dict[str, float] = {}
        self._cache: OrderedDict[str, list[PageSuggestion]] = OrderedDict()
        self._inflight: dict[str, asyncio.Task[list[PageSuggestion]]] = {}
        self._github_off = False

    @classmethod
    def from_http(cls, http: HttpClient) -> ToolLookup:
        return cls(http_fetcher(http))

    async def _get(self, url: str, params: dict[str, Any]) -> Any:
        host = urlparse(url).hostname or url
        lock = self._locks.setdefault(host, asyncio.Lock())
        async with lock:
            wait = self._last.get(host, float("-inf")) + MIN_INTERVAL - self._clock()
            if wait > 0:
                await self._sleep(wait)
            try:
                return await asyncio.wait_for(self._fetch(url, params), TIMEOUT)
            finally:
                self._last[host] = self._clock()

    async def find(self, name: str, kind: str = "unknown") -> list[PageSuggestion]:
        """At most 3 pages for the named thing (Wikidata first, then at most one
        GitHub repository); `[]` on any failure or doubt. Answers are cached per name
        (a failed source is not cached; at most CACHE_MAX names), and concurrent
        lookups of one name share one set of requests."""
        name = " ".join(name.split())
        key = compact(name)
        if len(key) < MIN_NAME:
            return []
        if key in self._cache:
            return list(self._cache[key])
        task = self._inflight.get(key)
        if task is None:
            task = asyncio.ensure_future(self._lookup(name, key, kind))
            self._inflight[key] = task
            task.add_done_callback(lambda _t, k=key: self._inflight.pop(k, None))
        return list(await asyncio.shield(task))

    async def _lookup(self, name: str, key: str, kind: str) -> list[PageSuggestion]:
        ok = True
        out: list[PageSuggestion] = []
        repo: str | None = None
        # documentation / standards are not software items: GitHub only
        if kind not in ("documentation", "standard"):
            try:
                out, repo = await self._wikidata(name)
            except Exception as e:  # noqa: BLE001 - a failing source never raises
                ok = False
                log.info("tool lookup: wikidata failed for %r (%r)", name, e)
        if not self._github_off:
            try:
                hit = await self._github(name, repo)
                # Wikidata's repository and the chosen one disagree: Wikidata wins
                if hit is not None and (repo is None or _same_url(hit.url, repo)):
                    out.append(hit)
            except Exception as e:  # noqa: BLE001
                if isinstance(e, SourceError) and e.status in _RATE_LIMITED:
                    self._github_off = True
                    log.warning(
                        "tool lookup: GitHub rate limit (HTTP %s); not calling "
                        "GitHub again in this process",
                        e.status,
                    )
                else:
                    log.info("tool lookup: github failed for %r (%r)", name, e)
                ok = False
        out = _dedupe(out)[:MAX_PAGES]
        if ok:
            self._cache[key] = out
            while len(self._cache) > CACHE_MAX:
                self._cache.popitem(last=False)
        return out

    async def _wikidata(self, name: str) -> tuple[list[PageSuggestion], str | None]:
        """The page of the one software-like item named `name`, and its repository
        url; nothing when no item or more than one qualifies."""
        found = await self._get(
            WIKIDATA,
            {
                "action": "wbsearchentities",
                "search": name,
                "language": "en",
                "type": "item",
                "limit": 5,
                "format": "json",
            },
        )
        ids = [h["id"] for h in found.get("search") or [] if h.get("id")]
        if not ids:
            return [], None
        got = await self._get(
            WIKIDATA,
            {
                "action": "wbgetentities",
                "ids": "|".join(ids),
                "props": "labels|aliases|descriptions|claims",
                "languages": "en",
                "format": "json",
            },
        )
        entities = got.get("entities") or {}
        want = compact(name)
        hits: list[tuple[PageSuggestion, str | None]] = []
        for qid in ids:
            e = entities.get(qid) or {}
            label = ((e.get("labels") or {}).get("en") or {}).get("value", "")
            aliases = [
                a.get("value", "") for a in (e.get("aliases") or {}).get("en", [])
            ]
            if want not in {compact(x) for x in [label, *aliases] if x}:
                continue
            claims = e.get("claims") or {}
            desc = ((e.get("descriptions") or {}).get("en") or {}).get("value", "")
            if not _software_like(desc, claims):
                continue
            site = _claim_url(claims, "P856")
            repo = _claim_url(claims, "P1324")
            url, source = (
                (site, "Wikidata official website")
                if site
                else (repo, "Wikidata source code repository")
            )
            if not url:
                continue
            title = f"{label or name}: {desc}" if desc else (label or name)
            hits.append((_page(title, url, source, name), repo))
        if len(hits) != 1:
            return [], None
        return [hits[0][0]], hits[0][1]

    async def _github(
        self, name: str, wikidata_repo: str | None
    ) -> PageSuggestion | None:
        """The one repository named `name` that is clearly the tool: owned by `name`,
        or Wikidata's repository, or far ahead of its namesakes in stars."""
        res = await self._get(
            GITHUB,
            {
                "q": f"{name} in:name",
                "sort": "stars",
                "order": "desc",
                "per_page": 5,
            },
        )
        want = compact(name)
        same = []
        for r in res.get("items") or []:
            if r.get("fork") or r.get("archived"):
                continue
            if compact(r.get("name") or "") != want:
                continue
            if not valid_page_url(r.get("html_url")) or not r.get("full_name"):
                continue
            same.append(r)
        same.sort(key=lambda r: r.get("stargazers_count") or 0, reverse=True)
        for i, r in enumerate(same):
            stars = r.get("stargazers_count") or 0
            if stars < MIN_STARS:
                continue
            owner = (r.get("owner") or {}).get("login") or r["full_name"].split("/")[0]
            nxt = (same[i + 1].get("stargazers_count") or 0) if i + 1 < len(same) else 0
            if not (
                compact(owner) == want
                or (wikidata_repo and _same_url(r["html_url"], wikidata_repo))
                or (i == 0 and stars >= DOMINANT_STARS and stars >= DOMINANCE * nxt)
            ):
                continue
            desc = " ".join((r.get("description") or "").split())[:TEXT_MAX]
            full = r["full_name"]
            return _page(
                f"{full}: {desc}" if desc else full,
                r["html_url"],
                f"GitHub repository, {stars} stars",
                name,
            )
        return None


def _page(title: str, url: str, raw: str, name: str) -> PageSuggestion:
    title = " ".join(title.split())[:TEXT_MAX]
    return PageSuggestion(
        title=title,
        url=url,
        raw_reference=raw,
        times_cited=0,
        bibtex=page_bibtex(title, url, _key(name)),
    )


def _dedupe(pages: list[PageSuggestion]) -> list[PageSuggestion]:
    seen: set[str] = set()
    out = []
    for p in pages:
        k = p.url.lower().rstrip("/")
        if k not in seen:
            seen.add(k)
            out.append(p)
    return out
