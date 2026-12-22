"""Extract reference lists (and missing abstracts) from downloaded PDFs with a local GROBID.

Usage:
    python3 scripts/index/extract_grobid.py INDEX_SQLITE [--grobid http://127.0.0.1:8070] [--workers 4] [--limit N]

Start GROBID first, e.g.:
    docker run -d --name citescout-grobid --init -p 127.0.0.1:8070:8070 grobid/grobid:0.9.1-crf

Each reference is stored in `refs` with src='grobid': its DOI if GROBID found one, and
`cited_text` = JSON {title, authors, year, venue}, which the resolution step matches to
index papers by normalized title. Resumable: papers with grobid_status set are skipped.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import time
import uuid
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from lxml import etree

TEI = {"t": "http://www.tei-c.org/ns/1.0"}


def post_pdf(url: str, pdf: Path, fields: dict[str, str]) -> tuple[int, bytes]:
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="input"; filename="{pdf.name}"\r\n'
                 f"Content-Type: application/pdf\r\n\r\n".encode() + pdf.read_bytes() + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(url, data=b"".join(parts), method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # local service: no proxy
    for attempt in range(4):
        try:
            with opener.open(req, timeout=300) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            if e.code == 503:  # GROBID busy: back off
                time.sleep(2 * (attempt + 1))
                continue
            return e.code, b""
        except Exception:  # noqa: BLE001
            time.sleep(2 * (attempt + 1))
    return 0, b""


def _t(el) -> str | None:
    if el is None:
        return None
    s = " ".join("".join(el.itertext()).split())
    return s or None


def parse_refs(tei: bytes) -> list[dict]:
    root = etree.fromstring(tei)
    out = []
    for b in root.iter("{http://www.tei-c.org/ns/1.0}biblStruct"):
        title = _t(b.find("t:analytic/t:title", TEI)) or _t(b.find("t:monogr/t:title", TEI))
        if not title:
            continue
        venue = _t(b.find("t:monogr/t:title", TEI)) if b.find("t:analytic/t:title", TEI) is not None else None
        date = b.find(".//t:imprint/t:date", TEI)
        year = (date.get("when") or "")[:4] if date is not None else ""
        authors = []
        for a in b.findall("t:analytic/t:author/t:persName", TEI) or b.findall("t:monogr/t:author/t:persName", TEI):
            sur = _t(a.find("t:surname", TEI))
            if sur:
                authors.append(" ".join(filter(None, [_t(a.find("t:forename", TEI)), sur])))
        doi = _t(b.find(".//t:idno[@type='DOI']", TEI))
        out.append(dict(title=title, authors=authors[:8], year=int(year) if year.isdigit() else None,
                        venue=venue, doi=doi.lower() if doi else None))
    return out


def parse_abstract(tei: bytes) -> str | None:
    root = etree.fromstring(tei)
    return _t(root.find(".//t:profileDesc/t:abstract", TEI))


def work(grobid: str, pid: int, pdf: str, need_abstract: bool):
    p = Path(pdf)
    if not p.is_file():
        return pid, "nofile", [], None
    st, body = post_pdf(f"{grobid}/api/processReferences", p, {"consolidateCitations": "0", "includeRawCitations": "0"})
    if st != 200:
        return pid, f"http{st}", [], None
    refs = parse_refs(body)
    abstract = None
    if need_abstract:
        st2, body2 = post_pdf(f"{grobid}/api/processHeaderDocument", p, {"consolidateHeader": "0"})
        if st2 == 200:
            try:
                abstract = parse_abstract(body2)
            except etree.XMLSyntaxError:
                pass
    return pid, "ok", refs, abstract


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--grobid", default="http://127.0.0.1:8070")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    db = sqlite3.connect(a.db, timeout=120)
    if "grobid_status" not in {r[1] for r in db.execute("PRAGMA table_info(papers)")}:
        db.execute("ALTER TABLE papers ADD COLUMN grobid_status TEXT")
        db.commit()
    rows = db.execute("""SELECT id, pdf_path, abstract IS NULL FROM papers
                         WHERE pdf_path LIKE '%.pdf' AND grobid_status IS NULL ORDER BY id""").fetchall()
    rows = rows[: a.limit] if a.limit else rows
    print(f"{len(rows):,} PDFs to process", flush=True)
    t0, done, nrefs = time.time(), 0, 0
    with ThreadPoolExecutor(a.workers) as pool:
        for pid, status, refs, abstract in pool.map(lambda r: work(a.grobid, *r), rows):
            db.executemany(
                "INSERT OR IGNORE INTO refs (citing, cited_doi, cited_text, src) VALUES (?, ?, ?, 'grobid')",
                [(pid, r["doi"], json.dumps(r, ensure_ascii=False)) for r in refs])
            db.execute("""UPDATE papers SET grobid_status=?,
                              refs_status=CASE WHEN ? > 0 THEN COALESCE(refs_status || ',grobid', 'grobid') ELSE refs_status END,
                              abstract=COALESCE(abstract, ?),
                              abstract_src=CASE WHEN abstract IS NULL AND ? IS NOT NULL THEN 'grobid' ELSE abstract_src END
                          WHERE id=?""", (status, len(refs), abstract, abstract, pid))
            db.commit()
            done += 1
            nrefs += len(refs)
            if done % 25 == 0 or done == len(rows):
                print(f"{done:,}/{len(rows):,} PDFs  refs {nrefs:,}  {done / (time.time() - t0):.1f} PDFs/s", flush=True)
    db.close()


if __name__ == "__main__":
    main()
