"""Superseded by `citescout index fulltext-warm` (keeps the text and the link, not the PDF).

Ops: download in advance the PDFs of index papers that have an arXiv copy, from the public
bulk mirror of arXiv (Google Cloud Storage bucket `arxiv-dataset`, the channel arXiv points bulk
users to; arxiv.org itself is not crawled). Sets `papers.pdf_path` so full-text reading finds them.

    uv run python scripts/index/fetch_arxiv_pdfs.py data/index/papers.sqlite --tier A --max-gb 80

Resumable: a paper whose file exists is only linked; misses are logged and skipped next time.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BUCKET = "arxiv-dataset"
LIST = f"https://storage.googleapis.com/storage/v1/b/{BUCKET}/o"
GET = f"https://storage.googleapis.com/{BUCKET}/"
UA = "citescout-index/0.1 (bulk mirror client)"
MAX_BYTES = 30 * 1024 * 1024
AREAS = ("arch", "network", "se", "db", "security")
NEW = re.compile(r"^(\d{4})\.(\d{4,5})$")
OLD = re.compile(r"^([a-z\-]+(?:\.[A-Z]{2})?)/(\d{4})(\d{3})$")


def prefix(arxiv_id: str) -> str | None:
    """Object-name prefix of every version of `arxiv_id` in the mirror."""
    if m := NEW.match(arxiv_id):
        return f"arxiv/arxiv/pdf/{m.group(1)}/{arxiv_id}v"
    if m := OLD.match(arxiv_id):
        archive = m.group(1).split(".")[0]
        return f"arxiv/{archive}/pdf/{m.group(2)}/{m.group(2)}{m.group(3)}v"
    return None


def _open(url: str, timeout: int = 60):
    return urllib.request.urlopen(
        urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout
    )


def latest(arxiv_id: str) -> str | None:
    """Name of the highest version's object, or None when the mirror has none."""
    pre = prefix(arxiv_id)
    if pre is None:
        return None
    q = urllib.parse.urlencode(
        {"prefix": pre, "fields": "items(name)", "maxResults": 50}
    )
    with _open(f"{LIST}?{q}") as r:
        items = json.load(r).get("items", [])
    best, best_v = None, -1
    for it in items:
        m = re.fullmatch(re.escape(pre) + r"(\d+)\.pdf", it["name"])
        if m and int(m.group(1)) > best_v:
            best, best_v = it["name"], int(m.group(1))
    return best


def fetch(name: str, dest: Path) -> int:
    """Download object `name` to `dest`; returns its size. Raises ValueError when it is
    not a PDF or too large."""
    tmp = dest.with_suffix(".part")
    n = 0
    with _open(GET + urllib.parse.quote(name)) as r, tmp.open("wb") as f:
        head = r.read(5)
        if not head.startswith(b"%PDF"):
            raise ValueError("not a PDF")
        f.write(head)
        n = len(head)
        while chunk := r.read(1 << 16):
            n += len(chunk)
            if n > MAX_BYTES:
                raise ValueError("larger than 30 MB")
            f.write(chunk)
    tmp.replace(dest)
    return n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("db", type=Path)
    ap.add_argument("--tier", default="A", help="CCF tier(s), e.g. A or AB")
    ap.add_argument("--out", type=Path, default=Path("data/pdfs/arxiv"))
    ap.add_argument("--max-gb", type=float, default=80.0)
    ap.add_argument("--min-free-gb", type=float, default=60.0)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()

    db = sqlite3.connect(a.db, timeout=120)
    tiers = ",".join(f"'{t}'" for t in a.tier if t in "ABC")
    rows = db.execute(
        f"""SELECT id, arxiv_id FROM papers
            WHERE tier='ccf' AND main_track=1 AND coalesce(non_paper,0)=0
              AND area IN ({",".join("?" * len(AREAS))}) AND ccf_tier IN ({tiers})
              AND arxiv_id IS NOT NULL AND (pdf_path IS NULL OR pdf_path NOT LIKE '%.pdf')
            ORDER BY year DESC, id""",
        AREAS,
    ).fetchall()
    a.out.mkdir(parents=True, exist_ok=True)
    miss_path = a.out / "misses.jsonl"
    missed = set()
    if miss_path.exists():
        missed = {json.loads(line)["id"] for line in miss_path.open()}
    rows = [r for r in rows if r[0] not in missed]
    if a.limit:
        rows = rows[: a.limit]
    have = sum(p.stat().st_size for p in a.out.rglob("*.pdf"))
    print(
        f"{len(rows)} papers to fetch; {have / 1e9:.1f} GB already in {a.out}",
        flush=True,
    )

    lock = threading.Lock()
    stats = {"ok": 0, "linked": 0, "miss": 0, "error": 0, "bytes": have}
    stop = threading.Event()
    done: list[tuple[str, int]] = []
    t0 = time.time()

    def work(row: tuple[int, str]) -> None:
        if stop.is_set():
            return
        pid, aid = row
        sub = aid.split("/")[-1][:4]
        dest = a.out / sub / (aid.replace("/", "_") + ".pdf")
        rel = str(dest)
        try:
            if dest.exists():
                with lock:
                    done.append((rel, pid))
                    stats["linked"] += 1
                return
            name = latest(aid)
            if name is None:
                with lock:
                    stats["miss"] += 1
                    with miss_path.open("a") as f:
                        f.write(
                            json.dumps(
                                {"id": pid, "arxiv_id": aid, "why": "not in mirror"}
                            )
                            + "\n"
                        )
                return
            dest.parent.mkdir(parents=True, exist_ok=True)
            size = fetch(name, dest)
            with lock:
                done.append((rel, pid))
                stats["ok"] += 1
                stats["bytes"] += size
        except ValueError as e:
            with lock:
                stats["miss"] += 1
                with miss_path.open("a") as f:
                    f.write(
                        json.dumps({"id": pid, "arxiv_id": aid, "why": str(e)}) + "\n"
                    )
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            with lock:
                stats["error"] += 1
            print(f"error {aid}: {type(e).__name__}", flush=True)
            time.sleep(2)

    def flush() -> None:
        with lock:
            batch, done[:] = list(done), []
        if batch:
            db.executemany("UPDATE papers SET pdf_path=? WHERE id=?", batch)
            db.commit()

    with ThreadPoolExecutor(a.workers) as ex:
        futs = []
        for i, row in enumerate(rows):
            futs.append(ex.submit(work, row))
            if len(futs) >= 60:
                for f in futs:
                    f.result()
                futs = []
                flush()
                free = shutil.disk_usage(a.out).free / 1e9
                if stats["bytes"] / 1e9 >= a.max_gb or free < a.min_free_gb:
                    stop.set()
                    print(
                        f"stopping: {stats['bytes'] / 1e9:.1f} GB stored, {free:.0f} GB free",
                        flush=True,
                    )
                    break
                if (i + 1) % 300 < 60:
                    el = time.time() - t0
                    print(
                        f"{i + 1}/{len(rows)} {stats} {stats['bytes'] / 1e9:.1f} GB {el / 60:.0f} min",
                        flush=True,
                    )
        for f in futs:
            f.result()
    flush()
    print(
        f"done {stats} {stats['bytes'] / 1e9:.1f} GB in {(time.time() - t0) / 60:.0f} min",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
