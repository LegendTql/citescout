"""Fill abstracts and PDF links for USENIX papers (no DOIs) from usenix.org paper pages.

Usage:
    python3 scripts/index/enrich_usenix.py INDEX_SQLITE [--no-pdfs] [--limit N]

Respects usenix.org's robots.txt Crawl-delay (10 s between requests). Resumable:
pages already fetched are skipped. Unless --no-pdfs, also downloads each paper's open-access
PDF (for GROBID) into data/pdfs/usenix/ right after its page.
Order: FAST, OSDI, NSDI, USENIX ATC first, then the other USENIX venues; newest first.
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urljoin

from lxml import html as lhtml

UA = {"User-Agent": "citescout-index (open-source citation tool; respects robots.txt)"}
CRAWL_DELAY = 10.0
PRIORITY = ["FAST", "OSDI", "NSDI", "USENIX ATC", "USENIX Security", "HotOS", "LISA", "SOUPS"]
_last = 0.0


def polite_get(url: str) -> tuple[int, bytes]:
    global _last
    wait = CRAWL_DELAY - (time.time() - _last)
    if wait > 0:
        time.sleep(wait)
    _last = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception:
        return 0, b""


def parse(page: bytes, base: str) -> tuple[str | None, str | None]:
    doc = lhtml.fromstring(page)
    paras = doc.xpath("//div[contains(@class,'field-name-field-paper-description')]//p")
    abstract = " ".join(re.sub(r"\s+", " ", p.text_content()).strip() for p in paras).strip() or None
    pdf = None
    # Current pages: final-paper-pdf field or /system/files/ links. Old-conference pages:
    # presentation-paper field linking /publications/library/... or /legacy/... PDFs.
    hrefs = (doc.xpath("//div[contains(@class,'field-name-field-final-paper-pdf')]//a/@href")
             + doc.xpath("//div[contains(@class,'field-name-field-presentation-paper')]//a/@href")
             + doc.xpath("//a[contains(@href,'/system/files/') and contains(@href,'.pdf')]/@href")
             + doc.xpath("//a[contains(@href,'.pdf')]/@href"))
    for href in hrefs:
        if href.lower().split("?")[0].endswith(".pdf") and "slides" not in href.lower():
            pdf = urljoin(base, href)
            break
    return abstract, pdf


def abstract_known(db: sqlite3.Connection, pid: int) -> bool:
    return db.execute("SELECT abstract IS NOT NULL FROM papers WHERE id=?", (pid,)).fetchone()[0] == 1


def ensure_columns(db: sqlite3.Connection) -> None:
    cols = {r[1] for r in db.execute("PRAGMA table_info(papers)")}
    for col in ("usenix_status", "pdf_url", "pdf_path"):
        if col not in cols:
            db.execute(f"ALTER TABLE papers ADD COLUMN {col} TEXT")
    db.commit()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--no-pdfs", action="store_true", help="pages only")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--pdf-dir", default="data/pdfs/usenix")
    a = ap.parse_args()
    db = sqlite3.connect(a.db, timeout=120)
    ensure_columns(db)
    order = "CASE venue_abbr " + " ".join(f"WHEN '{v}' THEN {i}" for i, v in enumerate(PRIORITY)) + " ELSE 99 END"

    out = Path(a.pdf_dir)
    out.mkdir(parents=True, exist_ok=True)
    # Each paper: its page (if not fetched yet), then its PDF (unless --no-pdfs). One
    # request every CRAWL_DELAY seconds either way.
    rows = db.execute(f"""SELECT id, dblp_key, ee, usenix_status, pdf_url FROM papers
        WHERE main_track=1 AND non_paper=0 AND doi IS NULL AND ee LIKE '%usenix.org%'
          AND (usenix_status IS NULL OR (? AND pdf_url LIKE '%usenix.org%' AND pdf_path IS NULL))
          AND NOT (abstract IS NOT NULL AND refs_status IS NOT NULL)  -- already complete: skip (full text later, on demand)
        ORDER BY {order}, year DESC""", (int(not a.no_pdfs),)).fetchall()
    rows = rows[: a.limit] if a.limit else rows
    per = 1 if a.no_pdfs else 2
    print(f"{len(rows):,} USENIX papers to process (~{len(rows) * per * CRAWL_DELAY / 3600:.1f} h)", flush=True)
    n_abs = n_pdf = 0
    for i, (pid, key, ee, page_status, pdf) in enumerate(rows, 1):
        if page_status is None and abstract_known(db, pid) and pdf:
            db.execute("UPDATE papers SET usenix_status='skipped_known' WHERE id=?", (pid,))
            db.commit()
            page_status = "skipped_known"
        if page_status is None:
            url = next(u for u in re.findall(r'"([^"]+)"', ee) if "usenix.org" in u)
            status, body = polite_get(url)
            abstract = None
            if status == 200 and body:
                if url.lower().endswith(".pdf"):
                    pdf = url  # some DBLP links point straight at the PDF
                else:
                    try:
                        abstract, pdf = parse(body, url)
                    except Exception:  # noqa: BLE001 - malformed legacy page
                        pass
            db.execute("""UPDATE papers SET usenix_status=?, pdf_url=COALESCE(pdf_url, ?),
                              abstract=COALESCE(abstract, ?),
                              abstract_src=CASE WHEN abstract IS NULL AND ? IS NOT NULL THEN 'usenix' ELSE abstract_src END
                          WHERE id=?""",
                       (f"http{status}" if status != 200 else ("ok" if abstract else "noabstract"),
                        pdf, abstract, abstract, pid))
            db.commit()  # commit per request: never hold the write lock across the crawl delay
            n_abs += abstract is not None
        if not a.no_pdfs and pdf and "usenix.org" in pdf:
            status, body = polite_get(pdf)
            if status == 200 and body[:4] == b"%PDF":
                path = out / (key.replace("/", "_") + ".pdf")
                path.write_bytes(body)
                db.execute("UPDATE papers SET pdf_path=? WHERE id=?", (str(path), pid))
                n_pdf += 1
            else:
                db.execute("UPDATE papers SET pdf_path=? WHERE id=?", (f"error:{status}", pid))
            db.commit()
        if i % 25 == 0 or i == len(rows):
            print(f"{i:,}/{len(rows):,} papers  new abstracts {n_abs:,}  PDFs {n_pdf:,}", flush=True)
    db.commit()
    db.close()


if __name__ == "__main__":
    main()
