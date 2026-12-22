"""Fill Semantic Scholar ids and citation counts for papers without a DOI, matched by title.

Resumable (s2_status). One commit per paper; no transaction is held across a sleep or request.
The API key is read from S2_API_KEY by the real getter, sent as a header only, and never
appears in URLs, exceptions or logs.
"""

from __future__ import annotations

import http.client
import json
import os
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

from citescout.index.db import title_key

API = "https://api.semanticscholar.org/graph/v1"
FIELDS = "paperId,title,year,citationCount,externalIds"
MAX_ATTEMPTS = (
    40  # ~35 min of backoff at the 60 s cap before giving up (paper stays unmarked)
)

S2Get = Callable[[str, dict], tuple[int, dict | None, dict]]

VENUE_ORDER = ("FAST", "OSDI", "NSDI", "USENIX ATC", "USENIX Security")


@dataclass
class S2Stats:
    done: int = 0
    matched: int = 0
    nomatch: int = 0


def s2_getter() -> S2Get:
    """Real getter. Network failures are reported as status 0."""

    def get(path: str, params: dict) -> tuple[int, dict | None, dict]:
        key = os.environ.get("S2_API_KEY")
        headers = {"User-Agent": "citescout-index"}
        if key:
            headers["x-api-key"] = key
        url = API + path + "?" + urllib.parse.urlencode(params)
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.load(r), dict(r.headers)
        except urllib.error.HTTPError as e:  # str(e) is never passed on
            return e.code, None, dict(e.headers or {})
        except (
            urllib.error.URLError,
            http.client.HTTPException,
            json.JSONDecodeError,
            TimeoutError,
            OSError,
        ):
            return 0, None, {}

    return get


def _select_todo(db: sqlite3.Connection, usenix_only: bool, limit: int) -> list:
    order = ",".join(f"'{v}'" for v in VENUE_ORDER)
    scope = "AND ee LIKE '%usenix.org%'" if usenix_only else ""
    rows = db.execute(
        f"""SELECT id, dblp_key, title FROM papers
            WHERE main_track = 1 AND non_paper = 0 AND doi IS NULL AND s2_status IS NULL {scope}
            ORDER BY CASE WHEN venue_abbr IN ({order})
                THEN instr(',{",".join(VENUE_ORDER)},', ',' || venue_abbr || ',') ELSE 1000000 END,
                year DESC, id"""
    ).fetchall()
    return rows[:limit] if limit else rows


def _request(
    get: S2Get, title: str, sleep: Callable[[float], None]
) -> tuple[int, dict | None]:
    params = {"query": title, "fields": FIELDS}
    delay = 2.0
    for _ in range(MAX_ATTEMPTS):
        status, body, headers = get("/paper/search/match", params)
        if status in (200, 404):
            return status, body
        if status in (401, 403):
            raise RuntimeError(f"Semantic Scholar HTTP {status}")
        if status != 0 and status != 429 and status < 500:
            return (
                status,
                None,
            )  # per-paper client error (e.g. 400): caller marks 'error'
        wait = delay
        ra = {k.lower(): v for k, v in (headers or {}).items()}.get("retry-after")
        if status == 429 and ra:
            try:
                wait = min(max(float(ra), 0.0), 120.0)
            except ValueError:
                pass
        sleep(wait)
        delay = min(delay * 2, 60.0)
    raise RuntimeError("Semantic Scholar unreachable after retries")


def _best(body: dict | None, key: str, tkey: str) -> dict | None:
    for hit in (body or {}).get("data") or []:
        if (hit.get("externalIds") or {}).get("DBLP") == key or title_key(
            hit.get("title") or ""
        ) == tkey:
            return hit
    return None


def enrich_s2_titles(
    db: sqlite3.Connection,
    get: S2Get,
    limit: int = 0,
    min_interval: float = 1.1,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    usenix_only: bool = True,
) -> S2Stats:
    stats = S2Stats()
    last: float | None = None
    for pid, key, title in _select_todo(db, usenix_only, limit):
        if last is not None and clock() - last < min_interval:
            sleep(min_interval - (clock() - last))
        status, body = _request(get, title, sleep)
        last = clock()
        if status not in (200, 404):
            db.execute("UPDATE papers SET s2_status='error' WHERE id=?", (pid,))
            db.commit()
            stats.done += 1
            continue
        hit = _best(body, key, title_key(title)) if status == 200 else None
        if hit is None:
            db.execute("UPDATE papers SET s2_status='nomatch' WHERE id=?", (pid,))
            stats.nomatch += 1
        else:
            db.execute(
                "UPDATE papers SET s2_status='ok', s2_id=?, cited_by=COALESCE(cited_by, ?)"
                " WHERE id=?",
                (hit.get("paperId"), hit.get("citationCount"), pid),
            )
            stats.matched += 1
        db.commit()
        stats.done += 1
    return stats
