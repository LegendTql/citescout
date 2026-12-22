"""Fill abstracts, citation counts and reference lists from OpenAlex, by DOI in batches.

Resumable: papers with oa_status set are skipped. Stops before the daily OpenAlex budget
runs out (it resets at 00:00 UTC). The API key is passed by the caller (read from
OPENALEX_API_KEY) and never appears in exceptions, logs or the database.
"""

from __future__ import annotations

import contextlib
import http.client
import json
import math
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from .db import searchable_sql

BASE = "https://api.openalex.org/"
API = BASE + "works"
BATCH = 100  # OpenAlex OR-filter limit
SELECT = (
    "id,doi,abstract_inverted_index,cited_by_count,referenced_works,publication_date,ids,"
    "best_oa_location"
)
MAX_ATTEMPTS = 6
MAX_URL_BYTES = 7500  # OpenAlex rejects URLs over 8190 bytes
ASSUMED_KEY_LEN = 64
RETRY_AFTER_DEFAULT = 10.0  # seconds, when Retry-After is missing or an HTTP-date
RETRY_AFTER_CAP = 120.0

FetchWorks = Callable[[list[str]], tuple[list[dict], int | None]]
# (path, query params) -> (JSON body, x-ratelimit-remaining); e.g. ("works", {"filter": ...}).
FetchPage = Callable[[str, dict[str, str]], tuple[dict, int | None]]


@dataclass
class EnrichStats:
    done: int
    abstracts: int
    refs: int
    stopped_for_budget: bool
    links: int = 0  # open-access PDF links found


def retry_after_seconds(value: str | None) -> float:
    """Seconds to wait for a Retry-After header: delta-seconds capped at 120 s.

    HTTP-date values (and anything unparsable) fall back to 10 s.
    """
    try:
        secs = float((value or "").strip())
    except ValueError:
        return RETRY_AFTER_DEFAULT
    if not math.isfinite(secs):
        return RETRY_AFTER_DEFAULT
    return min(max(secs, 0.0), RETRY_AFTER_CAP)


def abstract_from_index(inv: dict | None) -> str | None:
    if not inv:
        return None
    pos = [(i, w) for w, idx in inv.items() for i in idx]
    return " ".join(w for _, w in sorted(pos)) or None


def build_url(dois: list[str], api_key: str) -> str:
    params = {
        "filter": "doi:" + "|".join(dois),
        "per-page": BATCH,
        "select": SELECT,
        "api_key": api_key,
    }
    return API + "?" + urllib.parse.urlencode(params)


def pack_batches(rows: list, max_bytes: int = MAX_URL_BYTES) -> list[list]:
    """Greedily pack (id, doi) rows into batches of <= BATCH DOIs whose encoded URL stays short."""
    overhead = len(build_url([], "x" * ASSUMED_KEY_LEN))
    batches: list[list] = []
    cur: list = []
    size = overhead
    for row in rows:
        add = len(urllib.parse.quote(row[1], safe="")) + (
            3 if cur else 0
        )  # "|" encodes to %7C
        if cur and (len(cur) >= BATCH or size + add > max_bytes):
            batches.append(cur)
            cur, size, add = [], overhead, len(urllib.parse.quote(row[1], safe=""))
        cur.append(row)
        size += add
    if cur:
        batches.append(cur)
    return batches


def get_json(
    url: str,
    sleep: Callable[[float], None] = time.sleep,
    timeout: float = 60.0,
    attempts: int = MAX_ATTEMPTS,
) -> tuple[dict | None, int | None]:
    """GET an OpenAlex URL -> (JSON body, x-ratelimit-remaining); (None, None) on 404.

    Retries 429 (Retry-After, capped), 5xx and network/truncation errors up to
    `attempts` times with exponential backoff; other HTTP errors raise at once.
    Errors name the status only: the URL carries the API key.
    """
    for attempt in range(attempts):
        delay: float = 2**attempt
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "citescout-index"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                remaining = r.headers.get("x-ratelimit-remaining")
                return json.load(r), int(remaining) if remaining else None
        except urllib.error.HTTPError as e:  # str(e) never reaches the caller
            if e.code == 404:
                return None, None
            if e.code == 429:
                delay = retry_after_seconds((e.headers or {}).get("Retry-After"))
            elif e.code < 500:
                raise RuntimeError(f"OpenAlex HTTP {e.code}") from None
        except (
            urllib.error.URLError,
            http.client.HTTPException,
            json.JSONDecodeError,
            TimeoutError,
            OSError,
        ):  # truncated/dropped responses are transient
            pass
        if attempt < attempts - 1:
            sleep(delay)
    raise RuntimeError("OpenAlex unreachable after retries")


def openalex_page_fetcher(
    api_key: str, sleep: Callable[[float], None] = time.sleep
) -> FetchPage:
    """GET any OpenAlex list endpoint (`sources`, `works`) with the same retry rules."""

    def fetch(path: str, params: dict[str, str]) -> tuple[dict, int | None]:
        url = BASE + path + "?" + urllib.parse.urlencode({**params, "api_key": api_key})
        body, remaining = get_json(url, sleep=sleep)
        if body is None:
            raise RuntimeError(f"OpenAlex HTTP 404 ({path})")
        return body, remaining

    return fetch


def openalex_fetcher(
    api_key: str, sleep: Callable[[float], None] = time.sleep
) -> FetchWorks:
    def fetch(dois: list[str]) -> tuple[list[dict], int | None]:
        url = build_url(dois, api_key)
        for attempt in range(MAX_ATTEMPTS):
            last = attempt == MAX_ATTEMPTS - 1
            delay: float = 2**attempt
            try:
                req = urllib.request.Request(
                    url, headers={"User-Agent": "citescout-index"}
                )
                with urllib.request.urlopen(req, timeout=60) as r:
                    remaining = r.headers.get("x-ratelimit-remaining")
                    return json.load(r)["results"], int(
                        remaining
                    ) if remaining else None
            except (
                urllib.error.HTTPError
            ) as e:  # str(e) never reaches the caller: it has the URL
                if e.code == 400:
                    body = b""
                    with contextlib.suppress(Exception):
                        body = e.read() or b""
                    if b"too long" in body.lower() and len(dois) > 1:
                        mid = len(dois) // 2
                        w1, r1 = fetch(dois[:mid])
                        w2, r2 = fetch(dois[mid:])
                        rem = [r for r in (r1, r2) if r is not None]
                        return w1 + w2, min(rem) if rem else None
                    raise RuntimeError("OpenAlex HTTP 400") from None
                if e.code == 429:
                    delay = retry_after_seconds((e.headers or {}).get("Retry-After"))
                elif e.code < 500:
                    raise RuntimeError(f"OpenAlex HTTP {e.code}") from None
            except (
                urllib.error.URLError,
                http.client.HTTPException,
                json.JSONDecodeError,
                TimeoutError,
                OSError,
            ):  # truncated/dropped responses are transient
                pass
            if not last:
                sleep(delay)
        raise RuntimeError("OpenAlex unreachable after retries")

    return fetch


def oa_pdf_link(work: dict) -> str | None:
    """The open-access PDF link OpenAlex gives a work (its best location), if any."""
    loc = work.get("best_oa_location") or {}
    url = (loc.get("pdf_url") or "").strip()
    return url if url.startswith(("http://", "https://")) else None


def _select_todo(
    db: sqlite3.Connection,
    tiers: list[str],
    areas: list[str],
    limit: int,
    venues: list[str] | None = None,
):
    track, targs = searchable_sql(extra_tiers=["workshop"])
    if venues:
        scope = f"venue_abbr IN ({','.join('?' * len(venues))})"
        sargs = list(venues)
    else:
        scope = (
            f"ccf_tier IN ({','.join('?' * len(tiers))})"
            f" AND area IN ({','.join('?' * len(areas))})"
        )
        sargs = [*tiers, *areas]
    q = f"""SELECT id, doi FROM papers
            WHERE {track} AND COALESCE(non_paper, 0) = 0
              AND doi IS NOT NULL AND oa_status IS NULL
              AND {scope}
              AND doi NOT LIKE '%|%' AND doi NOT LIKE '%,%'
            ORDER BY ccf_tier IS NULL, ccf_tier, year DESC"""
    todo = db.execute(q, [*targs, *sargs]).fetchall()
    return todo[:limit] if limit else todo


def enrich_openalex(
    db: sqlite3.Connection,
    fetch: FetchWorks,
    tiers: list[str],
    areas: list[str],
    limit: int = 0,
    workers: int = 4,
    stop_below: int = 300,
    *,
    venues: list[str] | None = None,
) -> EnrichStats:
    todo = _select_todo(db, tiers, areas, limit, venues)
    batches = pack_batches(todo)
    done = got_abs = got_refs = got_links = 0
    credits: int | None = None
    stopped = False
    # Network calls run in worker threads; every database write happens on this thread.
    with ThreadPoolExecutor(workers) as pool:
        for start in range(0, len(batches), workers * 4):
            chunk = batches[start : start + workers * 4]
            results = list(pool.map(lambda b: fetch([d for _, d in b]), chunk))
            for batch, (works, remaining) in zip(chunk, results, strict=True):
                if remaining is not None:
                    credits = remaining if credits is None else min(credits, remaining)
                by_doi = {
                    (w.get("doi") or "").lower().removeprefix("https://doi.org/"): w
                    for w in works
                }
                for pid, doi in batch:
                    w = by_doi.get((doi or "").lower())
                    if w is None:
                        db.execute(
                            "UPDATE papers SET oa_status='notfound' WHERE id=?", (pid,)
                        )
                        continue
                    abstract = abstract_from_index(w.get("abstract_inverted_index"))
                    refs = w.get("referenced_works") or []
                    link = oa_pdf_link(w)
                    if link:
                        db.execute(
                            "UPDATE papers SET pdf_url=COALESCE(pdf_url, ?) WHERE id=?",
                            (link, pid),
                        )
                        got_links += 1
                    db.execute(
                        """UPDATE papers SET oa_status='ok', openalex_id=?, cited_by=?, pub_date=?,
                               abstract=COALESCE(abstract, ?),
                               abstract_src=CASE WHEN abstract IS NULL AND ? IS NOT NULL
                                                 THEN 'openalex' ELSE abstract_src END,
                               refs_status=CASE WHEN ? > 0 THEN 'openalex' ELSE refs_status END
                           WHERE id=?""",
                        (
                            w["id"].rsplit("/", 1)[-1],
                            w.get("cited_by_count"),
                            w.get("publication_date"),
                            abstract,
                            abstract,
                            len(refs),
                            pid,
                        ),
                    )
                    db.executemany(
                        "INSERT OR IGNORE INTO refs (citing, cited_openalex, src) VALUES (?, ?, 'openalex')",
                        [(pid, r.rsplit("/", 1)[-1]) for r in refs],
                    )
                    got_abs += abstract is not None
                    got_refs += bool(refs)
                done += len(batch)
            db.commit()
            if credits is not None and credits < stop_below:
                stopped = True
                break
    return EnrichStats(done, got_abs, got_refs, stopped, got_links)
