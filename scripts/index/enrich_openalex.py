"""Fill abstracts, citation counts and reference lists from OpenAlex, by DOI in batches.

Usage:
    OPENALEX_API_KEY=... python3 scripts/index/enrich_openalex.py INDEX_SQLITE \
        [--tiers A,B] [--areas arch,network,se,db,security] [--limit N] [--workers 4]

Resumable: papers with oa_status set are skipped. Stops before the daily OpenAlex
budget runs out (it resets at 00:00 UTC). The API key is read from the environment
and never printed or stored.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

API = "https://api.openalex.org/works"
BATCH = 100  # OpenAlex OR-filter limit
SELECT = "id,doi,abstract_inverted_index,cited_by_count,referenced_works,publication_date,ids"
STOP_BELOW = 300  # credits left when we stop


def abstract_from_index(inv: dict | None) -> str | None:
    if not inv:
        return None
    pos = [(i, w) for w, idx in inv.items() for i in idx]
    return " ".join(w for _, w in sorted(pos)) or None


def fetch(dois: list[str], key: str) -> tuple[list[dict], int | None]:
    params = {"filter": "doi:" + "|".join(dois), "per-page": BATCH, "select": SELECT, "api_key": key}
    url = API + "?" + urllib.parse.urlencode(params)
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "citescout-index"})
            with urllib.request.urlopen(req, timeout=60) as r:
                remaining = r.headers.get("x-ratelimit-remaining")
                return json.load(r)["results"], int(remaining) if remaining else None
        except urllib.error.HTTPError as e:  # message carries no URL, so no key leak
            if e.code == 429:
                time.sleep(int(e.headers.get("Retry-After", "10") or 10))
            elif e.code >= 500:
                time.sleep(2 ** attempt)
            else:
                raise RuntimeError(f"OpenAlex HTTP {e.code}") from None
        except (urllib.error.URLError, http.client.HTTPException, json.JSONDecodeError,
                TimeoutError, ConnectionError, OSError):  # truncated/dropped responses are transient
            time.sleep(2 ** attempt)
    raise RuntimeError("OpenAlex unreachable after retries")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--tiers", default="A,B")
    ap.add_argument("--areas", default="arch,network,se,db,security")
    ap.add_argument("--limit", type=int, default=0, help="max papers this run (0 = all)")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    key = os.environ.get("OPENALEX_API_KEY")
    if not key:
        sys.exit("OPENALEX_API_KEY is not set")

    db = sqlite3.connect(a.db, timeout=120)
    tiers, areas = a.tiers.split(","), a.areas.split(",")
    q = f"""SELECT id, doi FROM papers
            WHERE main_track = 1 AND non_paper = 0 AND doi IS NOT NULL AND oa_status IS NULL
              AND ccf_tier IN ({",".join("?" * len(tiers))}) AND area IN ({",".join("?" * len(areas))})
              AND doi NOT LIKE '%|%' AND doi NOT LIKE '%,%'
            ORDER BY ccf_tier, year DESC"""
    todo = db.execute(q, tiers + areas).fetchall()
    if a.limit:
        todo = todo[: a.limit]
    print(f"{len(todo):,} papers to enrich ({a.tiers} / {a.areas})", flush=True)
    # Bound batches by count and by encoded filter length: OpenAlex rejects URLs over 8,190 bytes.
    batches, cur, cur_len = [], [], 0
    for row in todo:
        add = len(urllib.parse.quote(row[1], safe="")) + 3  # '|' encoded
        if cur and (len(cur) >= BATCH or cur_len + add > 7000):
            batches.append(cur)
            cur, cur_len = [], 0
        cur.append(row)
        cur_len += add
    if cur:
        batches.append(cur)

    t0, done, got_abs, got_refs, credits = time.time(), 0, 0, 0, None
    with ThreadPoolExecutor(a.workers) as pool:
        for start in range(0, len(batches), a.workers * 4):
            chunk = batches[start:start + a.workers * 4]
            results = list(pool.map(lambda b: fetch([d for _, d in b], key), chunk))
            for batch, (works, remaining) in zip(chunk, results):
                if remaining is not None:
                    credits = remaining if credits is None else min(credits, remaining)
                by_doi = {(w.get("doi") or "").lower().removeprefix("https://doi.org/"): w for w in works}
                for pid, doi in batch:
                    w = by_doi.get(doi)
                    if w is None:
                        db.execute("UPDATE papers SET oa_status='notfound' WHERE id=?", (pid,))
                        continue
                    abstract = abstract_from_index(w.get("abstract_inverted_index"))
                    refs = w.get("referenced_works") or []
                    db.execute(
                        """UPDATE papers SET oa_status='ok', openalex_id=?, cited_by=?, pub_date=?,
                               abstract=COALESCE(abstract, ?),
                               abstract_src=CASE WHEN abstract IS NULL AND ? IS NOT NULL THEN 'openalex' ELSE abstract_src END,
                               refs_status=CASE WHEN ? > 0 THEN 'openalex' ELSE refs_status END
                           WHERE id=?""",
                        (w["id"].rsplit("/", 1)[-1], w.get("cited_by_count"), w.get("publication_date"),
                         abstract, abstract, len(refs), pid),
                    )
                    db.executemany(
                        "INSERT OR IGNORE INTO refs (citing, cited_openalex, src) VALUES (?, ?, 'openalex')",
                        [(pid, r.rsplit("/", 1)[-1]) for r in refs],
                    )
                    got_abs += abstract is not None
                    got_refs += bool(refs)
                done += len(batch)
            db.commit()
            rate = done / max(1e-9, time.time() - t0)
            print(f"{done:,}/{len(todo):,}  abstracts {got_abs:,}  refs {got_refs:,}  "
                  f"credits left {credits}  {rate:.0f} papers/s", flush=True)
            if credits is not None and credits < STOP_BELOW:
                print("Stopping: OpenAlex daily budget nearly used; rerun after 00:00 UTC.")
                break
    db.close()


if __name__ == "__main__":
    main()
