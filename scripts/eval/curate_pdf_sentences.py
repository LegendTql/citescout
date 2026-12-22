"""Extract citation sentences from conference PDFs via GROBID, for hand curation (eval ops script).

  curate_pdf_sentences.py DB OUT.jsonl PAPER_ID[=PDF_PATH] [...] [--grobid URL]

PAPER_ID=PDF_PATH uses that PDF (e.g. a paper split from a proceedings volume) instead of papers.pdf_path.

For each source paper (PDF already downloaded by the usenix crawler, or an arXiv PDF):
GROBID full text with sentence segmentation -> sentences that carry bibliography
references -> each reference resolved to the index (DOI, then title key) with the same
rules as the LaTeX route (`citescout.evaluation.sentences.resolve_key`); references dated
on/after the source paper's cutoff and copies of the source paper itself are dropped.
Writes one candidate per line: {paper_id, venue, title, section, text, refs:[{title, node,
resolved}], all_resolved, cutoff}. A human then picks the items to keep.
"""

import json
import re
import sqlite3
import sys
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

from citescout.evaluation.papers import _date
from citescout.evaluation.sentences import external_index, resolve_key
from citescout.index.db import title_key

TEI = {"t": "http://www.tei-c.org/ns/1.0"}
GROBID = "http://127.0.0.1:8070/api/processFulltextDocument"


def grobid_fulltext(pdf: Path, url: str) -> bytes:
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in (("segmentSentences", "1"), ("consolidateCitations", "0")):
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        )
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="input"; filename="{pdf.name}"\r\n'
        "Content-Type: application/pdf\r\n\r\n".encode()
        + pdf.read_bytes()
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(
        url,
        data=b"".join(parts),
        method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(req, timeout=600) as r:
        return r.read()


def text_of(el) -> str:
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip()


def bibliography(root) -> dict[str, dict]:
    out = {}
    for b in root.iterfind(".//t:listBibl/t:biblStruct", TEI):
        bid = b.get("{http://www.w3.org/XML/1998/namespace}id")
        t = b.find("t:analytic/t:title", TEI)
        if t is None:  # Element truthiness is len(children): never use `or` here
            t = b.find("t:monogr/t:title", TEI)
        doi = b.find(".//t:idno[@type='DOI']", TEI)
        d = b.find(".//t:imprint/t:date", TEI)
        year = (d.get("when") or "")[:4] if d is not None else ""
        out[bid] = {
            "title": text_of(t) if t is not None else "",
            "doi": text_of(doi).lower() if doi is not None else "",
            "year": year,
        }
    return out


def sentences(root):
    """(section, sentence text without ref markers, [bib ids]) for body sentences with bibr refs."""
    for div in root.iterfind(".//t:text/t:body/t:div", TEI):
        head = div.find("t:head", TEI)
        section = text_of(head).lower() if head is not None else ""
        for s in div.iterfind(".//t:s", TEI):
            ids = [
                r.get("target", "").lstrip("#")
                for r in s.iterfind("t:ref[@type='bibr']", TEI)
                if r.get("target")
            ]
            if not ids:
                continue
            parts = [s.text or ""]
            for child in s:
                if not (child.tag.endswith("ref") and child.get("type") == "bibr"):
                    parts.append("".join(child.itertext()))
                parts.append(child.tail or "")
            text = re.sub(r"\s+", " ", "".join(parts))
            text = re.sub(
                r"\s*\[\s*[,;\s–-]*\]", "", text
            )  # empty [ , ] left by removed markers
            text = re.sub(r"\(\s*[,;\s]*\)", "", text)
            text = re.sub(r"\s+([,.;:])", r"\1", text).strip()
            yield section, text, list(dict.fromkeys(ids))


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    url = sys.argv[sys.argv.index("--grobid") + 1] if "--grobid" in sys.argv else GROBID
    db = sqlite3.connect(f"file:{args[0]}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    ext = external_index(db)
    out = open(args[1], "w")
    for arg in args[2:]:
        pid_s, _, given = arg.partition("=")
        pid = int(pid_s)
        p = db.execute("SELECT * FROM papers WHERE id=?", (pid,)).fetchone()
        cutoff: date = _date(p["pub_date"], p["year"])
        own = {title_key(p["title"])} | ({p["doi"]} if p["doi"] else set())
        pdf = Path(given or p["pdf_path"] or "")
        if not pdf.is_file():
            print(f"{pid}: no PDF", file=sys.stderr)
            continue
        root = ET.fromstring(grobid_fulltext(pdf, url))
        bib = bibliography(root)
        n = 0
        for section, text, ids in sentences(root):
            refs = []
            for bid in ids:
                entry = bib.get(bid, {"title": "", "doi": "", "year": ""})
                tr = (
                    resolve_key(entry, db, ext)
                    if (entry["title"] or entry["doi"])
                    else None
                )
                ok = tr is not None and tr.key not in own and (tr.doi or "") not in own
                if ok:
                    row = None
                    if tr.node and tr.node.startswith("p:"):
                        row = db.execute(
                            "SELECT year, pub_date FROM papers WHERE id=?",
                            (int(tr.node[2:]),),
                        ).fetchone()
                    ref_date = (
                        _date(row["pub_date"], row["year"]) if row is not None else None
                    )
                    if (
                        ref_date is not None and ref_date >= cutoff
                    ):  # unknown dates are kept
                        ok = False
                refs.append(
                    {
                        "title": entry["title"],
                        "node": tr.node if ok else None,
                        "resolved": ok,
                    }
                )
            out.write(
                json.dumps(
                    {
                        "paper_id": pid,
                        "venue": p["venue_abbr"],
                        "year": p["year"],
                        "title": p["title"],
                        "section": section,
                        "text": text,
                        "refs": refs,
                        "all_resolved": all(r["resolved"] for r in refs),
                        "cutoff": cutoff.isoformat(),
                    }
                )
                + "\n"
            )
            n += 1
        print(f"{pid}: {n} citation sentences ({p['title'][:60]})", file=sys.stderr)
    out.close()


if __name__ == "__main__":
    main()
