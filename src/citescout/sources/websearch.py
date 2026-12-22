"""General web search behind one interface.

A provider turns a short query into a list of pages (title, address, extract).
Nothing here decides which page is right: `sources/pages.py` cleans the list, has a
model select one page or none, and checks the name against it.

Providers:
- "deepseek": the Search API (POST /v1/tools/search), same key as the models.
- "tavily": Tavily's Search API (its own key, TAVILY_API_KEY).
A search hosted by another model provider (Claude, OpenAI) fits the same interface:
run the model with its search tool switched on and return the pages it found.

With `fallback` providers configured, `FailoverSearch` moves to the next one when a
provider cannot answer (the idea of per-provider cool-downs is opencode's).
"""

from __future__ import annotations

import logging
import os
import re
import time
from typing import Protocol
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import BaseModel

from citescout.config import WebSearchConfig
from citescout.http import HttpClient
from citescout.sources.base import SourceError

log = logging.getLogger(__name__)

QUERY_MAX = 200  # characters of a query sent out
TEXT_MAX = 600  # characters of a result's extract kept
MAX_COUNT = 50

# query parameters that only track the visitor
_TRACKING = re.compile(
    r"^(utm_\w+|trk|_gl|_ga|gclid|gbraid|wbraid|fbclid|msclkid|mc_cid|mc_eid|ref_src|spm)$",
    re.IGNORECASE,
)
# a file or commit view of a GitHub repository stands for the repository
_GITHUB_VIEWS = frozenset({"blob", "tree", "raw", "commit", "commits"})
_HF_VIEWS = frozenset({"blob", "tree", "resolve", "raw", "commit", "commits"})
# pages of papers: a paper is cited as a paper, never as a web page
SCHOLARLY_HOSTS = frozenset(
    {
        "arxiv.org",
        "doi.org",
        "dl.acm.org",
        "ieeexplore.ieee.org",
        "semanticscholar.org",
        "openreview.net",
        "researchgate.net",
        "scholar.google.com",
        "dblp.org",
        "link.springer.com",
        "sciencedirect.com",
        "aclanthology.org",
        "proceedings.mlr.press",
        "papers.nips.cc",
        "proceedings.neurips.cc",
    }
)


class WebResult(BaseModel):
    title: str
    url: str
    text: str = ""  # an extract of the page, as the provider gives it
    site: str = ""
    date: str | None = None  # ISO date of the page when the provider knows it


class WebSearch(Protocol):
    name: str

    async def search(
        self, query: str, count: int = 10, *, fresh: bool = False
    ) -> list[WebResult]:
        """Pages for `query`, best first. Raises SourceError when the provider
        fails; an empty list means it found nothing."""
        ...


def host_of(url: str) -> str:
    """The host of an address, lowercased, without a leading "www."."""
    host = (urlsplit(url).hostname or "").lower()
    return host.removeprefix("www.")


def canonical_url(url: str) -> str:
    """The address to cite for a search result: no fragment, no tracking parameters;
    a file or commit view of a GitHub repository becomes the repository. "" for an
    address that is not http(s)."""
    try:
        s = urlsplit(url.strip())
    except ValueError:
        return ""
    if s.scheme not in ("http", "https") or not s.hostname:
        return ""
    host = s.hostname.lower()
    parts = [p for p in s.path.split("/") if p]
    if host == "raw.githubusercontent.com" and len(parts) >= 2:
        return f"https://github.com/{parts[0]}/{parts[1]}"
    if (
        host in ("github.com", "www.github.com")
        and len(parts) >= 3
        and parts[2] in _GITHUB_VIEWS
    ):
        return f"https://github.com/{parts[0]}/{parts[1]}"
    if host in ("huggingface.co", "www.huggingface.co"):
        # a file view of a model, dataset or space stands for the repository
        n = 3 if parts[:1] and parts[0] in ("datasets", "spaces") else 2
        if len(parts) > n and parts[n] in _HF_VIEWS:
            return "https://huggingface.co/" + "/".join(parts[:n])
    query = urlencode(
        [
            (k, v)
            for k, v in parse_qsl(s.query, keep_blank_values=True)
            if not _TRACKING.match(k)
        ]
    )
    return urlunsplit((s.scheme, s.netloc, s.path, query, ""))


def clean(results: list[WebResult], *, papers: bool = True) -> list[WebResult]:
    """Results with canonical addresses, the first of each address only. With
    `papers=False`, pages of papers (arXiv, publishers) are dropped."""
    out: list[WebResult] = []
    seen: set[str] = set()
    for r in results:
        url = canonical_url(r.url)
        if not url or not r.title.strip():
            continue
        if not papers and host_of(url) in SCHOLARLY_HOSTS:
            continue
        k = url.lower().rstrip("/")
        if k in seen:
            continue
        seen.add(k)
        out.append(r.model_copy(update={"url": url}))
    return out


class DeepSeekSearch:
    """DeepSeek's Search API. One request per search; the answer is cached like any
    other outside request."""

    name = "deepseek"

    def __init__(
        self, http: HttpClient, base_url: str, api_key: str, lang: str = "en"
    ) -> None:
        self.http = http
        self.url = base_url.rstrip("/") + "/v1/tools/search"
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self.lang = lang

    async def search(
        self, query: str, count: int = 10, *, fresh: bool = False
    ) -> list[WebResult]:
        q = " ".join(query.split())[:QUERY_MAX]
        if self.lang and "lang:" not in q:
            q = f"{q} lang:{self.lang}"
        data = await self.http.post_json(
            self.url,
            {"query": q, "count": max(1, min(count, MAX_COUNT))},
            headers=self._headers,
            max_retries=1,
            fresh=fresh,
        )
        out: list[WebResult] = []
        rows = data.get("results") if isinstance(data, dict) else None
        for x in rows or []:
            if not isinstance(x, dict):
                continue
            url, title = x.get("url"), x.get("title")
            if not isinstance(url, str) or not isinstance(title, str):
                continue
            text = x.get("summary") or x.get("snippet") or ""
            out.append(
                WebResult(
                    title=" ".join(title.split()),
                    url=url,
                    text=" ".join(str(text).split())[:TEXT_MAX],
                    site=str(x.get("site_name") or ""),
                    date=x.get("date") if isinstance(x.get("date"), str) else None,
                )
            )
        return out


class TavilySearch:
    """Tavily's Search API (https://docs.tavily.com). One request per search."""

    name = "tavily"
    url = "https://api.tavily.com/search"

    def __init__(self, http: HttpClient, api_key: str, lang: str = "") -> None:
        self.http = http
        self._headers = {"Authorization": f"Bearer {api_key}"}
        # not sent (Tavily has no language operator); the page finder reads it to
        # drop translated copies of a page
        self.lang = lang

    async def search(
        self, query: str, count: int = 10, *, fresh: bool = False
    ) -> list[WebResult]:
        q = " ".join(query.split())[:QUERY_MAX]
        data = await self.http.post_json(
            self.url,
            {
                "query": q,
                "max_results": max(1, min(count, TAVILY_MAX_COUNT)),
                "search_depth": "basic",
            },
            headers=self._headers,
            max_retries=1,
            fresh=fresh,
        )
        out: list[WebResult] = []
        rows = data.get("results") if isinstance(data, dict) else None
        for x in rows or []:
            if not isinstance(x, dict):
                continue
            url, title = x.get("url"), x.get("title")
            if not isinstance(url, str) or not isinstance(title, str):
                continue
            date = x.get("published_date")
            out.append(
                WebResult(
                    title=" ".join(title.split()),
                    url=url,
                    text=" ".join(str(x.get("content") or "").split())[:TEXT_MAX],
                    site=host_of(url),
                    date=date if isinstance(date, str) else None,
                )
            )
        return out


TAVILY_MAX_COUNT = 20
# how long a provider is left alone after it could not answer
COOLDOWN = 60.0  # rate limit, server error, no answer
QUOTA_COOLDOWN = 15 * 60.0  # the plan's quota is used up (402, Tavily's 432)
_QUOTA = frozenset({402, 432})
_REFUSED = frozenset({401, 403})  # the key is wrong or not allowed
_BAD_REQUEST = frozenset({400, 422})  # our request: another provider is not asked


class FailoverSearch:
    """Several providers behind one: the first that is not resting answers. A provider
    that hits its rate limit or quota, is down, or refuses its key is left alone for a
    while (a refused key: for the rest of the process, with one warning naming it) and
    the next one takes over. When none can answer, the last error is raised."""

    def __init__(self, providers: list[WebSearch], lang: str = "") -> None:
        if not providers:
            raise ValueError("FailoverSearch needs at least one provider")
        self.providers = providers
        self.lang = lang
        self.name = ", then ".join(p.name for p in providers)
        self.used: dict[str, int] = {}  # answered searches per provider
        self.last = ""  # the provider that answered last
        self._rest: dict[str, float] = {}  # provider -> monotonic time it rests until
        self._off: set[str] = set()  # providers that refused the key

    def _resting(self, name: str, now: float) -> bool:
        if name in self._off:
            return True
        until = self._rest.get(name)
        if until is None:
            return False
        if until <= now:
            del self._rest[name]
            return False
        return True

    async def search(
        self, query: str, count: int = 10, *, fresh: bool = False
    ) -> list[WebResult]:
        error: SourceError | None = None
        for p in self.providers:
            now = time.monotonic()
            if self._resting(p.name, now):
                continue
            try:
                found = await p.search(query, count, fresh=fresh)
            except SourceError as e:
                if e.status in _BAD_REQUEST:
                    raise
                error = e
                if e.status in _REFUSED:
                    self._off.add(p.name)
                    log.warning(
                        "web search: %s refused the key (HTTP %s); it is not used "
                        "again in this run. Check its key.",
                        p.name,
                        e.status,
                    )
                else:
                    rest = QUOTA_COOLDOWN if e.status in _QUOTA else COOLDOWN
                    self._rest[p.name] = now + rest
                    log.info(
                        "web search: %s cannot answer (%s); resting %.0f s",
                        p.name,
                        e.status or e,
                        rest,
                    )
                continue
            self.used[p.name] = self.used.get(p.name, 0) + 1
            self.last = p.name
            return found
        if error is not None:
            raise error
        raise SourceError(self.name, None, "every web search provider is resting")


def _provider(name: str, cfg: WebSearchConfig, http: HttpClient) -> WebSearch | None:
    env = cfg.tavily_api_key_env if name == "tavily" else cfg.api_key_env
    key = os.environ.get(env, "") if env else ""
    if not key:
        log.info("web search: %s is left out: %s is not set", name, env)
        return None
    if name == "tavily":
        return TavilySearch(http, key, cfg.lang)
    return DeepSeekSearch(http, cfg.base_url, key, cfg.lang)


def make_web_search(cfg: WebSearchConfig, http: HttpClient) -> WebSearch | None:
    """The configured provider (several: one that fails over between them), or None
    when web search is off or no provider has a key."""
    made = [p for name in cfg.order if (p := _provider(name, cfg, http)) is not None]
    if not made:
        return None
    if len(made) == 1:
        return made[0]
    return FailoverSearch(made, cfg.lang)


def search_fee(web: object, searches: int, cfg: WebSearchConfig) -> tuple[float, str]:
    """(dollars, note) for `searches` web searches of a run: each at its provider's
    price. The note names the providers that stood in for the first one."""
    used: dict[str, int] = getattr(web, "used", None) or {}
    first = cfg.order[0] if cfg.order else ""
    others = {n: c for n, c in used.items() if n != first and c}
    stood_in = min(sum(others.values()), searches)
    fee = (searches - stood_in) * cfg.price(first)
    left = stood_in
    for n, c in others.items():
        c = min(c, left)
        fee += c * cfg.price(n)
        left -= c
    note = ", ".join(f"{c} via {n}" for n, c in others.items())
    return fee, note
