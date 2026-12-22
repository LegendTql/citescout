"""Harvest arXiv metadata for the cs set via OAI-PMH (ops script, runs on the GPU server).

Writes out/arxiv_cs.jsonl.gz-style parts: one JSON per record
{arxiv, title, abstract, authors: [keyname...], doi, journal_ref, created}.
Polite: one request at a time, honours 503 Retry-After, 3 s between pages.
Resumable: the last resumptionToken is saved in out/token.txt after each page.
"""

import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

OUT = sys.argv[1]
BASE = "https://oaipmh.arxiv.org/oai"
NS = {
    "oai": "http://www.openarchives.org/OAI/2.0/",
    "a": "http://arxiv.org/OAI/arXiv/",
}
UA = {"User-Agent": "citescout-index/0.1 (open-source citation tool; polite OAI-PMH harvest)"}
os.makedirs(OUT, exist_ok=True)
TOKEN = os.path.join(OUT, "token.txt")


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def fetch(params: dict) -> bytes:
    url = BASE + "?" + urllib.parse.urlencode(params)
    delay = 10
    for _ in range(30):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            wait = int(e.headers.get("Retry-After") or delay) if e.code == 503 else delay
            log(f"HTTP {e.code}; waiting {wait}s")
            time.sleep(wait)
        except Exception as e:
            log(f"{e!r}; waiting {delay}s")
            time.sleep(delay)
        delay = min(delay * 2, 300)
    raise RuntimeError("giving up on " + url)


def text(el, path: str) -> str | None:
    x = el.find(path, NS)
    return " ".join(x.text.split()) if x is not None and x.text else None


token = open(TOKEN).read().strip() if os.path.exists(TOKEN) else None
page = len([f for f in os.listdir(OUT) if f.startswith("part_")])
total = 0
while True:
    params = {"verb": "ListRecords", "resumptionToken": token} if token else {
        "verb": "ListRecords", "metadataPrefix": "arXiv", "set": "cs"}
    root = ET.fromstring(fetch(params))
    recs = []
    for rec in root.iterfind(".//oai:record", NS):
        m = rec.find("oai:metadata/a:arXiv", NS)
        if m is None:
            continue
        authors = [text(a, "a:keyname") for a in m.iterfind("a:authors/a:author", NS)]
        recs.append({
            "arxiv": text(m, "a:id"), "title": text(m, "a:title"),
            "abstract": text(m, "a:abstract"), "authors": [a for a in authors if a],
            "doi": text(m, "a:doi"), "journal_ref": text(m, "a:journal-ref"),
            "created": text(m, "a:created"),
        })
    with gzip.open(os.path.join(OUT, f"part_{page:05d}.jsonl.gz"), "wt") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")
    page += 1
    total += len(recs)
    rt = root.find(".//oai:resumptionToken", NS)
    token = rt.text.strip() if rt is not None and rt.text else None
    size = rt.get("completeListSize") if rt is not None else "?"
    log(f"page {page}: {len(recs)} records (this run {total:,}; list size {size})")
    if not token:
        if os.path.exists(TOKEN):
            os.remove(TOKEN)
        log("ALL DONE")
        break
    with open(TOKEN, "w") as f:
        f.write(token)
    time.sleep(3)
