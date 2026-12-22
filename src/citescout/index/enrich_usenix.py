"""Fill abstracts and PDF links for USENIX papers (no DOIs) from usenix.org paper pages.

Respects usenix.org's robots.txt Crawl-delay: one request per `delay` seconds, page and PDF
requests alike. Resumable: pages already fetched are skipped. The database is committed after
every request, so no write lock is held across the delay.
"""

from __future__ import annotations

import contextlib
import re
import sqlite3
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from lxml import html as lhtml

UA = {"User-Agent": "citescout-index (open-source citation tool; respects robots.txt)"}
CRAWL_DELAY = 10.0
PRIORITY = [
    "FAST",
    "OSDI",
    "NSDI",
    "USENIX ATC",
    "USENIX Security",
    "HotOS",
    "LISA",
    "SOUPS",
]

Get = Callable[[str], tuple[int, bytes]]


@dataclass
class CrawlStats:
    papers: int = 0
    pages: int = 0
    abstracts: int = 0
    pdfs: int = 0


def usenix_get(url: str) -> tuple[int, bytes]:
    """Real fetcher: (status, body); network failures are status 0. Pacing is the caller's."""
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception:  # noqa: BLE001
        return 0, b""


def parse_usenix_page(html: bytes) -> tuple[str | None, str | None]:
    """Return (abstract, absolute PDF URL) from a usenix.org paper page; slides are ignored."""
    doc = lhtml.fromstring(html)
    paras = doc.xpath("//div[contains(@class,'field-name-field-paper-description')]//p")
    abstract = (
        " ".join(re.sub(r"\s+", " ", p.text_content()).strip() for p in paras).strip()
        or None
    )
    pdf = None
    hrefs = doc.xpath(
        "//div[contains(@class,'field-name-field-final-paper-pdf')]//a/@href"
    ) + doc.xpath(
        "//a[contains(@href,'/system/files/') and contains(@href,'.pdf')]/@href"
    )
    for href in hrefs:
        if href.endswith(".pdf") and "slides" not in href.lower():
            pdf = href if href.startswith("http") else "https://www.usenix.org" + href
            break
    return abstract, pdf


def crawl_usenix(
    db: sqlite3.Connection,
    get: Get,
    pdf_dir: Path,
    with_pdfs: bool = True,
    limit: int = 0,
    delay: float = CRAWL_DELAY,
    sleep: Callable[[float], None] = time.sleep,
) -> CrawlStats:
    order = (
        "CASE venue_abbr "
        + " ".join(f"WHEN '{v}' THEN {i}" for i, v in enumerate(PRIORITY))
        + " ELSE 99 END"
    )
    rows = db.execute(
        f"""SELECT id, dblp_key, ee, usenix_status, pdf_url FROM papers
            WHERE (main_track=1 OR tier='workshop') AND non_paper=0 AND doi IS NULL
              AND ee LIKE '%usenix.org%'
              AND (usenix_status IS NULL
                   OR (? AND pdf_url LIKE '%usenix.org%' AND pdf_path IS NULL))
            ORDER BY {order}, year DESC""",
        (int(with_pdfs),),
    ).fetchall()
    if limit:
        rows = rows[:limit]
    pdf_dir.mkdir(parents=True, exist_ok=True)
    stats = CrawlStats()
    requested = False

    def request(url: str) -> tuple[int, bytes]:
        nonlocal requested
        if requested:
            sleep(delay)
        requested = True
        return get(url)

    for pid, key, ee, page_status, pdf in rows:
        stats.papers += 1
        if page_status is None:
            url = next(u for u in re.findall(r'"([^"]+)"', ee) if "usenix.org" in u)
            abstract = None
            if url.lower().endswith(".pdf"):  # DBLP links straight at the PDF
                status, pdf = 200, pdf or url
            else:
                status, body = request(url)
                if status == 200 and body:
                    with contextlib.suppress(Exception):  # malformed legacy page
                        abstract, pdf = parse_usenix_page(body)
                stats.pages += 1
            db.execute(
                """UPDATE papers SET usenix_status=?, pdf_url=COALESCE(pdf_url, ?),
                       abstract=COALESCE(abstract, ?),
                       abstract_src=CASE WHEN abstract IS NULL AND ? IS NOT NULL
                                         THEN 'usenix' ELSE abstract_src END
                   WHERE id=?""",
                (
                    f"http{status}"
                    if status != 200
                    else ("ok" if abstract else "noabstract"),
                    pdf,
                    abstract,
                    abstract,
                    pid,
                ),
            )
            db.commit()  # per request: never hold the write lock across the delay
            stats.abstracts += abstract is not None
        if with_pdfs and pdf and "usenix.org" in pdf:
            status, body = request(pdf)
            if status == 200 and body[:4] == b"%PDF":
                path = pdf_dir / (key.replace("/", "_") + ".pdf")
                path.write_bytes(body)
                db.execute("UPDATE papers SET pdf_path=? WHERE id=?", (str(path), pid))
                stats.pdfs += 1
            else:
                db.execute(
                    "UPDATE papers SET pdf_path=? WHERE id=?", (f"error:{status}", pid)
                )
            db.commit()
    return stats
