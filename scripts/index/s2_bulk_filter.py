"""Stream Semantic Scholar bulk datasets and keep only records for our index (ops script).

Runs on the GPU server (fast network). Reads the S2 API key from the S2_API_KEY environment variable.
Phase 1 (papers): keep records whose externalids.DBLP or DOI is in keys.tsv.gz
  -> out/papers_match.jsonl: {id, corpusid, match, title, year, citationcount, doi, dblp, arxiv}
Phase 2 (abstracts): keep abstracts whose corpusid was matched in phase 1
  -> out/abstracts.jsonl: {corpusid, abstract}
Each dataset file is streamed (never stored); finished files are recorded in out/done_*.txt
so a restart resumes. Pre-signed URLs expire, so the file list is re-fetched per file.
"""

import gzip
import io
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

OUT = sys.argv[1]
KEYS = sys.argv[2]
WORKERS = int(os.environ.get("S2B_WORKERS", "4"))
API = "https://api.semanticscholar.org/datasets/v1/release/latest/dataset/"
KEY = os.environ.pop("S2_API_KEY", "")
if not KEY:
    sys.exit("S2_API_KEY not set")
os.makedirs(OUT, exist_ok=True)
lock = threading.Lock()
api_lock = threading.Lock()


def log(msg: str) -> None:
    with lock:
        print(time.strftime("%H:%M:%S"), msg, flush=True)


def file_urls(dataset: str) -> list[str]:
    """Current pre-signed file URLs (one API call at a time, with backoff on 429)."""
    delay = 5.0
    with api_lock:
        for _ in range(20):
            try:
                req = urllib.request.Request(API + dataset, headers={"x-api-key": KEY})
                return json.load(urllib.request.urlopen(req, timeout=60))["files"]
            except Exception as e:  # 429s are common on this key
                log(f"file list {dataset}: {e}; retry in {delay:.0f}s")
                time.sleep(delay)
                delay = min(delay * 2, 120)
    raise RuntimeError(f"cannot list {dataset}")


def done_set(dataset: str) -> set[int]:
    p = os.path.join(OUT, f"done_{dataset}.txt")
    return {int(x) for x in open(p)} if os.path.exists(p) else set()


def mark_done(dataset: str, i: int) -> None:
    with lock, open(os.path.join(OUT, f"done_{dataset}.txt"), "a") as f:
        f.write(f"{i}\n")


_url_cache: dict[str, list[str]] = {}


def cached_urls(dataset: str, refresh: bool = False) -> list[str]:
    with lock:
        cached = _url_cache.get(dataset)
    if cached is None or refresh:
        cached = file_urls(dataset)
        with lock:
            _url_cache[dataset] = cached
    return cached


def stream_lines(dataset: str, i: int):
    try:
        resp = urllib.request.urlopen(cached_urls(dataset)[i], timeout=300)
    except urllib.error.HTTPError as e:
        if e.code not in (400, 403):
            raise
        resp = urllib.request.urlopen(cached_urls(dataset, refresh=True)[i], timeout=300)  # link expired
    with gzip.GzipFile(fileobj=resp) as gz:
        for raw in io.BufferedReader(gz, buffer_size=1 << 20):
            yield raw


# ---- keys from the local index: id \t dblp_key \t doi(lower)
by_dblp: dict[str, int] = {}
by_doi: dict[str, int] = {}
with gzip.open(KEYS, "rt") as f:
    for line in f:
        pid, dblp, doi = line.rstrip("\n").split("\t")
        if dblp:
            by_dblp[dblp] = int(pid)
        if doi:
            by_doi[doi] = int(pid)
log(f"keys: {len(by_dblp):,} DBLP, {len(by_doi):,} DOI")

RE_DBLP = re.compile(rb'"DBLP":"([^"]+)"')
RE_DOI = re.compile(rb'"DOI":"([^"]+)"')
RE_CID = re.compile(rb'^\{"corpusid":(\d+)')


def papers_file(i: int) -> None:
    hits = []
    n = 0
    for raw in stream_lines("papers", i):
        n += 1
        m1 = RE_DBLP.search(raw)
        m2 = RE_DOI.search(raw)
        pid, how = None, None
        if m1 and m1.group(1).decode() in by_dblp:
            pid, how = by_dblp[m1.group(1).decode()], "dblp"
        elif m2 and m2.group(1).decode().lower() in by_doi:
            pid, how = by_doi[m2.group(1).decode().lower()], "doi"
        if pid is None:
            continue
        r = json.loads(raw)
        ext = r.get("externalids") or {}
        hits.append({
            "id": pid, "corpusid": r.get("corpusid"), "match": how,
            "title": r.get("title"), "year": r.get("year"),
            "citationcount": r.get("citationcount"),
            "doi": ext.get("DOI"), "dblp": ext.get("DBLP"), "arxiv": ext.get("ArXiv"),
        })
    with lock, open(os.path.join(OUT, "papers_match.jsonl"), "a") as f:
        for h in hits:
            f.write(json.dumps(h) + "\n")
    mark_done("papers", i)
    log(f"papers file {i}: {n:,} records, {len(hits):,} matched")


def abstracts_file(i: int, wanted: set[int]) -> None:
    hits = []
    n = 0
    for raw in stream_lines("abstracts", i):
        n += 1
        m = RE_CID.match(raw)
        if not m or int(m.group(1)) not in wanted:
            continue
        r = json.loads(raw)
        if r.get("abstract"):
            hits.append({"corpusid": r["corpusid"], "abstract": r["abstract"]})
    with lock, open(os.path.join(OUT, "abstracts.jsonl"), "a") as f:
        for h in hits:
            f.write(json.dumps(h) + "\n")
    mark_done("abstracts", i)
    log(f"abstracts file {i}: {n:,} records, {len(hits):,} kept")


def run(dataset: str, fn) -> None:
    total = len(cached_urls(dataset))
    todo = [i for i in range(total) if i not in done_set(dataset)]
    log(f"{dataset}: {total} files, {len(todo)} to do")

    def safe(i: int) -> None:
        for attempt in range(4):
            try:
                return fn(i)
            except Exception as e:
                log(f"{dataset} file {i} attempt {attempt + 1} failed: {e!r}")
                time.sleep(30)
        log(f"{dataset} file {i} GAVE UP")

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(safe, todo))


run("papers", papers_file)
wanted = set()
p = os.path.join(OUT, "papers_match.jsonl")
if os.path.exists(p):
    wanted = {json.loads(line)["corpusid"] for line in open(p)}
log(f"corpus ids to keep abstracts for: {len(wanted):,}")
run("abstracts", lambda i: abstracts_file(i, wanted))
log("ALL DONE")
