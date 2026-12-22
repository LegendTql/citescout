"""Semantic Scholar batch lookups for index papers with an arXiv id or a DOI: the
abstract, the reference list, the arXiv id and an open-access PDF link.

ML venues (NeurIPS, ICML, ICLR, MLSys) have no DOIs in DBLP, so OpenAlex gives them no
reference lists; Semantic Scholar's batch endpoint takes arXiv ids. One request per
`interval` seconds (the key allows one a second), BATCH ids each. Existing values are
never overwritten. References are stored as `refs` rows (src 's2': the DOI when known,
else a JSON {title, year, arxiv} in `cited_text`) for `index resolve` to link.
"""

from __future__ import annotations

import http.client
import json
import os
import sqlite3
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

API = "https://api.semanticscholar.org/graph/v1/paper/batch"
FIELDS = (
    "paperId,externalIds,abstract,openAccessPdf,citationCount,"
    "references.title,references.year,references.externalIds"
)
BATCH = 100
MAX_ATTEMPTS = 30

# (ids, fields) -> (HTTP status, list aligned with ids (None = not found), headers)
S2Post = Callable[[list[str], str], tuple[int, list | None, dict]]


@dataclass
class S2BatchStats:
    done: int = 0  # papers asked about
    found: int = 0
    abstracts: int = 0  # abstracts filled
    with_refs: int = 0  # papers that got a reference list
    refs: int = 0  # reference rows stored
    links: int = 0  # PDF links filled
    arxiv: int = 0  # arXiv ids filled


def s2_poster() -> S2Post:
    """Real poster. Network failures are reported as status 0."""

    def post(ids: list[str], fields: str) -> tuple[int, list | None, dict]:
        headers = {"User-Agent": "citescout-index", "Content-Type": "application/json"}
        key = os.environ.get("S2_API_KEY")
        if key:
            headers["x-api-key"] = key
        req = urllib.request.Request(
            f"{API}?fields={fields}",
            data=json.dumps({"ids": ids}).encode(),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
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

    return post


def _todo(db: sqlite3.Connection, venues: list[str], limit: int) -> list[tuple]:
    q = f"""SELECT id, arxiv_id, doi FROM papers
            WHERE venue_abbr IN ({",".join("?" * len(venues))})
              AND COALESCE(non_paper, 0) = 0 AND s2b_status IS NULL
              AND (arxiv_id IS NOT NULL OR doi IS NOT NULL)
            ORDER BY year DESC, id"""
    rows = db.execute(q, venues).fetchall()
    return rows[:limit] if limit else rows


def _s2_id(arxiv: str | None, doi: str | None) -> str:
    return f"ARXIV:{arxiv}" if arxiv else f"DOI:{doi}"


def _ask(post: S2Post, ids: list[str], sleep: Callable[[float], None]) -> list | None:
    delay = 2.0
    for _ in range(MAX_ATTEMPTS):
        status, body, headers = post(ids, FIELDS)
        if status == 200 and isinstance(body, list) and len(body) == len(ids):
            return body
        if status in (401, 403):
            raise RuntimeError(f"Semantic Scholar HTTP {status}")
        if status == 400:
            return None  # a malformed id in the batch: the caller splits it
        wait = delay
        ra = {k.lower(): v for k, v in (headers or {}).items()}.get("retry-after")
        if ra:
            try:
                wait = min(max(float(ra), 0.0), 120.0)
            except ValueError:
                pass
        sleep(wait)
        delay = min(delay * 2, 60.0)
    raise RuntimeError("Semantic Scholar unreachable after retries")


def _store(
    db: sqlite3.Connection, pid: int, w: dict | None, stats: S2BatchStats
) -> None:
    if not w:
        db.execute("UPDATE papers SET s2b_status='notfound' WHERE id=?", (pid,))
        return
    stats.found += 1
    before = db.execute(
        "SELECT abstract IS NULL, pdf_url IS NULL, arxiv_id IS NULL FROM papers WHERE id=?",
        (pid,),
    ).fetchone()
    abstract = (w.get("abstract") or "").strip() or None
    link = ((w.get("openAccessPdf") or {}).get("url") or "").strip() or None
    arxiv = ((w.get("externalIds") or {}).get("ArXiv") or "").strip() or None
    refs = []
    for r in w.get("references") or []:
        title = (r.get("title") or "").strip()
        ext = r.get("externalIds") or {}
        doi = (ext.get("DOI") or "").strip().lower() or None
        if not title and not doi:
            continue
        info = {"title": title, "year": r.get("year")}
        if ext.get("ArXiv"):
            info["arxiv"] = ext["ArXiv"]
        refs.append((pid, doi, None if doi else json.dumps(info, ensure_ascii=False)))
    db.execute(
        """UPDATE papers SET s2b_status='ok', s2_id=COALESCE(s2_id, ?),
               abstract=COALESCE(abstract, ?),
               abstract_src=CASE WHEN abstract IS NULL AND ? IS NOT NULL THEN 's2'
                                 ELSE abstract_src END,
               pdf_url=COALESCE(pdf_url, ?), arxiv_id=COALESCE(arxiv_id, ?),
               refs_status=CASE WHEN refs_status IS NULL AND ? > 0 THEN 's2'
                                ELSE refs_status END
           WHERE id=?""",
        (w.get("paperId"), abstract, abstract, link, arxiv, len(refs), pid),
    )
    if refs:
        db.executemany(
            "INSERT OR IGNORE INTO refs (citing, cited_doi, cited_text, src)"
            " VALUES (?, ?, ?, 's2')",
            refs,
        )
        stats.with_refs += 1
        stats.refs += len(refs)
    stats.abstracts += bool(before[0] and abstract)
    stats.links += bool(before[1] and link)
    stats.arxiv += bool(before[2] and arxiv)


def enrich_s2_batch(
    db: sqlite3.Connection,
    post: S2Post,
    venues: list[str],
    limit: int = 0,
    *,
    sleep: Callable[[float], None] = time.sleep,
    interval: float = 1.1,
    on_batch: Callable[[S2BatchStats], None] | None = None,
) -> S2BatchStats:
    """Look up the papers of `venues` not tried yet (see the module docstring)."""
    stats = S2BatchStats()
    todo = _todo(db, venues, limit)
    for start in range(0, len(todo), BATCH):
        batch = todo[start : start + BATCH]
        ids = [_s2_id(a, d) for _, a, d in batch]
        body = _ask(post, ids, sleep)
        if body is None:  # a bad id: ask one by one
            body = []
            for i in ids:
                one = _ask(post, [i], sleep)
                body.append(one[0] if one else None)
                sleep(interval)
        for (pid, _, _), w in zip(batch, body, strict=True):
            _store(db, pid, w, stats)
        stats.done += len(batch)
        db.commit()
        if on_batch is not None:
            on_batch(stats)
        sleep(interval)
    return stats
