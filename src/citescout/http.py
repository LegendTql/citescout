from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from typing import Any, NamedTuple
from urllib.parse import urlparse

import httpx

from citescout.cache import Cache
from citescout.sources.base import SourceError

# httpx logs every request URL at INFO; a URL can carry an API key (OpenAlex)
logging.getLogger("httpx").setLevel(logging.WARNING)

BACKOFF_BASE = 2.0  # seconds; backoff = min(BACKOFF_BASE**attempt, 30)

MAX_RETRY_AFTER = 60.0
REQUEST_SECONDS = 40.0  # the most one request may take, retries and waits included

CIRCUIT_THRESHOLD = 2  # consecutive retry-exhausted requests before a host is cut off
CIRCUIT_COOLDOWN = 120.0  # seconds a cut-off host is left alone before one new try

DEFAULT_MIN_INTERVAL: dict[str, float] = {
    "api.openalex.org": 0.1,
    "api.semanticscholar.org": 1.0,
    "export.arxiv.org": 3.0,
    "api.crossref.org": 0.1,
    "dblp.org": 1.0,
}


class Fetched(NamedTuple):
    status: int
    body: bytes
    location: str | None = None


class HttpClient:
    def __init__(
        self,
        cache: Cache,
        contact_email: str | None,
        min_interval: dict[str, float] | None = None,
        max_retries: int = 4,
        request_seconds: float = REQUEST_SECONDS,
    ) -> None:
        self.cache = cache
        self.contact_email = contact_email
        self.min_interval = {**DEFAULT_MIN_INTERVAL, **(min_interval or {})}
        self.max_retries = max_retries
        self.request_seconds = request_seconds
        ua = (
            f"citescout/0.1 (mailto:{contact_email})"
            if contact_email
            else "citescout/0.1"
        )
        self._client = httpx.AsyncClient(
            timeout=30.0, follow_redirects=True, headers={"User-Agent": ua}
        )
        self._locks: dict[str, asyncio.Lock] = {}
        self._open_until: dict[str, float] = {}
        self._tripped: set[str] = set()
        self._last: dict[str, float] = {}
        self._not_before: dict[str, float] = {}
        # Per-host count of consecutive requests that exhausted their retries.
        self._failures: dict[str, int] = {}

    @staticmethod
    def _key(url: str, params: dict | None) -> str:
        raw = "GET" + url + json.dumps(sorted((params or {}).items()), default=str)
        return hashlib.sha256(raw.encode()).hexdigest()

    async def _throttle(self, host: str) -> None:
        """Wait out the per-host interval; caller must hold the host lock."""
        ready = max(
            self._last.get(host, float("-inf")) + self.min_interval.get(host, 0.0),
            self._not_before.get(host, float("-inf")),
        )
        delay = ready - time.monotonic()
        if delay > 0:
            await asyncio.sleep(delay)

    def _circuit_open(self, host: str) -> bool:
        """A host that keeps failing is left alone for CIRCUIT_COOLDOWN seconds, then
        gets one new try: one more failure cuts it off again, a success clears it."""
        if self._failures.get(host, 0) < CIRCUIT_THRESHOLD:
            return False
        now = time.monotonic()
        until = self._open_until.get(host)
        if until is None:
            self._open_until[host] = now + CIRCUIT_COOLDOWN
            self._tripped.add(host)
            return True
        if now < until:
            return True
        del self._open_until[host]
        self._failures[host] = CIRCUIT_THRESHOLD - 1
        return False

    async def _request(
        self,
        url: str,
        params: dict | None,
        headers: dict | None,
        max_retries: int | None = None,
        json_body: dict | None = None,
    ) -> httpx.Response:
        """One GET (or, with `json_body`, one POST of that JSON) with retries."""
        host = urlparse(url).hostname or url
        retries = self.max_retries if max_retries is None else max_retries
        lock = self._locks.setdefault(host, asyncio.Lock())
        status: int | None = None
        began = False  # reached the host at least once (not only waited in line)
        try:
            # one request, with its retries and waits, takes at most request_seconds:
            # no caller is held for minutes by a slow or refusing host
            async with asyncio.timeout(self.request_seconds):
                for attempt in range(retries + 1):
                    retry_after: float | None = None
                    async with lock:
                        began = True
                        # Circuit breaker: a host that keeps failing is skipped for the
                        # client's lifetime instead of costing every caller its retries.
                        if self._circuit_open(host):
                            raise SourceError(host, None, "circuit open")
                        await self._throttle(host)
                        try:
                            if json_body is not None:
                                resp = await self._client.post(
                                    url, params=params, json=json_body, headers=headers
                                )
                            else:
                                resp = await self._client.get(
                                    url, params=params, headers=headers
                                )
                        except httpx.TransportError:
                            status = None
                        else:
                            status = resp.status_code
                            if (
                                status != 429
                                and not 500 <= status <= 599
                                and not 201 <= status <= 299
                            ):
                                if status >= 400:
                                    raise SourceError(host, status)
                                self._failures[host] = 0
                                return resp
                            try:
                                retry_after = float(resp.headers["Retry-After"])
                            except (KeyError, ValueError):
                                retry_after = None
                        finally:
                            self._last[host] = time.monotonic()
                    if attempt < retries:
                        backoff = (
                            min(retry_after, MAX_RETRY_AFTER)
                            if retry_after is not None
                            else min(BACKOFF_BASE**attempt, 30)
                        )
                        # Shared per-host: every caller's next request waits this out.
                        self._not_before[host] = max(
                            self._not_before.get(host, 0.0), time.monotonic() + backoff
                        )
        except TimeoutError:
            if began:
                self._failures[host] = self._failures.get(host, 0) + 1
            raise SourceError(host, None, "timed out" if began else "busy") from None
        self._failures[host] = self._failures.get(host, 0) + 1
        raise SourceError(host, status)

    def switched_off(self) -> list[str]:
        """Hosts that were cut off at some point of this client's life (they kept
        failing; each was tried again after a pause)."""
        for h in list(self._failures):
            self._circuit_open(h)  # registers a host whose breaker just tripped
        return sorted(self._tripped)

    async def _get(
        self,
        url: str,
        params: dict | None,
        headers: dict | None,
        ttl: int,
        as_json: bool,
        max_retries: int | None,
    ) -> Any:
        key = self._key(url, params) + (":json" if as_json else ":text")
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        resp = await self._request(url, params, headers, max_retries)
        if as_json:
            try:
                value = resp.json()
            except ValueError:
                raise SourceError(
                    urlparse(url).hostname or url, resp.status_code, "invalid JSON body"
                ) from None
        else:
            value = resp.text
        self.cache.set(key, value, ttl)
        return value

    async def get_json(
        self,
        url: str,
        params: dict | None = None,
        headers: dict | None = None,
        ttl: int = 7 * 86400,
        max_retries: int | None = None,
    ) -> Any:
        """GET JSON (cached). `max_retries` overrides the client default for this call."""
        return await self._get(url, params, headers, ttl, True, max_retries)

    async def post_json(
        self,
        url: str,
        body: dict,
        headers: dict | None = None,
        ttl: int = 7 * 86400,
        max_retries: int | None = None,
        fresh: bool = False,
    ) -> Any:
        """POST a JSON body, return the JSON answer (cached by url and body; headers,
        which may carry a key, are never part of the cache key). `fresh` neither
        reads nor writes the cache."""
        key = "POST:" + self._key(url, body) + ":json"
        if not fresh:
            cached = self.cache.get(key)
            if cached is not None:
                return cached
        resp = await self._request(url, None, headers, max_retries, json_body=body)
        try:
            value = resp.json()
        except ValueError:
            raise SourceError(
                urlparse(url).hostname or url, resp.status_code, "invalid JSON body"
            ) from None
        if not fresh:
            self.cache.set(key, value, ttl)
        return value

    async def get_text(
        self,
        url: str,
        params: dict | None = None,
        headers: dict | None = None,
        ttl: int = 7 * 86400,
        max_retries: int | None = None,
    ) -> str:
        """GET text (cached). `max_retries` overrides the client default for this call."""
        return await self._get(url, params, headers, ttl, False, max_retries)

    async def get_bytes(self, url: str, max_bytes: int) -> Fetched:
        """One uncached GET of a binary body, without retries and WITHOUT following
        redirects: `Fetched(status, body, location)`.

        Same per-host lock, spacing and circuit breaker as `_request`. The body is read
        as a stream and abandoned (empty) once it exceeds `max_bytes`. 3xx/4xx/5xx statuses
        are returned, not raised (`location` is the redirect target); transport failures
        and timeouts raise SourceError and count towards the host's circuit breaker, as
        do 5xx answers.
        """
        host = urlparse(url).hostname or url
        lock = self._locks.setdefault(host, asyncio.Lock())
        async with lock:
            if self._circuit_open(host):
                raise SourceError(host, None, "circuit open")
            await self._throttle(host)
            try:
                async with asyncio.timeout(30.0):
                    async with self._client.stream(
                        "GET", url, follow_redirects=False
                    ) as resp:
                        status = resp.status_code
                        loc = resp.headers.get("location")
                        body = bytearray()
                        async for chunk in resp.aiter_bytes():
                            body += chunk
                            if len(body) > max_bytes:
                                body = bytearray()
                                break
                        if 500 <= status <= 599:
                            self._failures[host] = self._failures.get(host, 0) + 1
                        else:
                            self._failures[host] = 0
                        return Fetched(status, bytes(body), loc)
            except (httpx.HTTPError, TimeoutError) as e:
                self._failures[host] = self._failures.get(host, 0) + 1
                raise SourceError(host, None, f"{host}: {e!r}") from e
            finally:
                self._last[host] = time.monotonic()

    async def aclose(self) -> None:
        await self._client.aclose()
