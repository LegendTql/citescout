"""Extract reference lists (and missing abstracts) from downloaded PDFs with a local GROBID.

Each reference is stored in `refs` with src='grobid': its DOI if GROBID found one, and
`cited_text` = GrobidRef JSON, which the resolution step matches to index papers by
normalized title. Resumable: papers with grobid_status set are skipped.
"""

from __future__ import annotations

import re
import sqlite3
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from lxml import etree
from pydantic import BaseModel

from citescout.names import name_before

TEI = {"t": "http://www.tei-c.org/ns/1.0"}
Post = Callable[[str, Path, dict], tuple[int, bytes]]


class GrobidRef(BaseModel):
    title: str
    authors: list[str] = []
    year: int | None = None
    venue: str | None = None
    doi: str | None = None


@dataclass
class GrobidStats:
    done: int = 0
    refs: int = 0
    abstracts: int = 0


def post_pdf(url: str, pdf: Path, fields: dict) -> tuple[int, bytes]:
    """Real poster: multipart upload to the local GROBID (no proxy); retries 503/network errors."""
    boundary = uuid.uuid4().hex
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, v in fields.items()
    ]
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="input"; filename="{pdf.name}"\r\n'
        f"Content-Type: application/pdf\r\n\r\n".encode()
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
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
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


def parse_tei_refs(tei: bytes) -> list[GrobidRef]:
    root = etree.fromstring(tei)
    out = []
    for b in root.iter("{http://www.tei-c.org/ns/1.0}biblStruct"):
        title = _t(b.find("t:analytic/t:title", TEI)) or _t(
            b.find("t:monogr/t:title", TEI)
        )
        if not title:
            continue
        venue = (
            _t(b.find("t:monogr/t:title", TEI))
            if b.find("t:analytic/t:title", TEI) is not None
            else None
        )
        date = b.find(".//t:imprint/t:date", TEI)
        year = (date.get("when") or "")[:4] if date is not None else ""
        authors = []
        names = b.findall("t:analytic/t:author/t:persName", TEI) or b.findall(
            "t:monogr/t:author/t:persName", TEI
        )
        for a in names:
            sur = _t(a.find("t:surname", TEI))
            if sur:
                authors.append(
                    " ".join(filter(None, [_t(a.find("t:forename", TEI)), sur]))
                )
        doi = _t(b.find(".//t:idno[@type='DOI']", TEI))
        out.append(
            GrobidRef(
                title=title,
                authors=authors[:8],
                year=int(year) if year.isdigit() else None,
                venue=venue,
                doi=doi.lower() if doi else None,
            )
        )
    return out


def parse_tei_abstract(tei: bytes) -> str | None:
    root = etree.fromstring(tei)
    el = root.find(".//t:profileDesc/t:abstract", TEI)
    if el is None:
        return None
    paras = [_t(p) for p in el.iter("{http://www.tei-c.org/ns/1.0}p")]
    return " ".join(p for p in paras if p) or _t(el)  # paragraphs must not run together


def _work(post: Post, grobid: str, pid: int, pdf: str, need_abstract: bool):
    p = Path(pdf)
    if not p.is_file():
        return pid, "nofile", [], None
    st, body = post(
        f"{grobid}/api/processReferences",
        p,
        {"consolidateCitations": "0", "includeRawCitations": "0"},
    )
    if st != 200:
        return pid, f"http{st}", [], None
    try:
        refs = parse_tei_refs(body)
    except etree.XMLSyntaxError:
        return pid, "badxml", [], None
    abstract = None
    if need_abstract:
        st2, body2 = post(
            f"{grobid}/api/processHeaderDocument", p, {"consolidateHeader": "0"}
        )
        if st2 == 200:
            try:
                abstract = parse_tei_abstract(body2)
            except etree.XMLSyntaxError:
                pass
    return pid, "ok", refs, abstract


def extract_grobid(
    db: sqlite3.Connection,
    post: Post,
    grobid_url: str = "http://127.0.0.1:8070",
    workers: int = 4,
    limit: int = 0,
) -> GrobidStats:
    rows = db.execute(
        """SELECT id, pdf_path, abstract IS NULL FROM papers
           WHERE pdf_path LIKE '%.pdf' AND grobid_status IS NULL ORDER BY id"""
    ).fetchall()
    if limit:
        rows = rows[:limit]
    stats = GrobidStats()
    # GROBID calls run in worker threads; every database write happens on this thread.
    with ThreadPoolExecutor(workers) as pool:
        for pid, status, refs, abstract in pool.map(
            lambda r: _work(post, grobid_url, *r), rows
        ):
            db.executemany(
                "INSERT OR IGNORE INTO refs (citing, cited_doi, cited_text, src)"
                " VALUES (?, ?, ?, 'grobid')",
                [(pid, r.doi, r.model_dump_json()) for r in refs],
            )
            db.execute(
                """UPDATE papers SET grobid_status=?,
                       refs_status=CASE WHEN ? > 0
                           THEN COALESCE(refs_status || ',grobid', 'grobid') ELSE refs_status END,
                       abstract=COALESCE(abstract, ?),
                       abstract_src=CASE WHEN abstract IS NULL AND ? IS NOT NULL
                                         THEN 'grobid' ELSE abstract_src END
                   WHERE id=?""",
                (status, len(refs), abstract, abstract, pid),
            )
            db.commit()
            stats.done += 1
            stats.refs += len(refs)
            stats.abstracts += abstract is not None
    return stats


# --- in-text citation contexts (full-text TEI) ----------------------------------------

_T = "{http://www.tei-c.org/ns/1.0}"
_XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
MAX_ANCHOR_WORDS = 6
_URL = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)
_LIST_PUNCT = " \t\n,;:()[]{}-\u2013\u2014/&"
_CONNECTORS = frozenset(
    ["and", "or", "e.g.", "e.g.,", "i.e.", "i.e.,", "eg", "ie", "including", "like"]
)
# a number right after one of these words is an equation/step/line number, not a citation
_NUMBERED = frozenset(
    [
        "line",
        "lines",
        "eq",
        "eqs",
        "equation",
        "equations",
        "step",
        "steps",
        "figure",
        "fig",
        "table",
        "section",
        "sec",
        "algorithm",
        "alg",
        "listing",
        "appendix",
        "page",
        "pages",
        "chapter",
        "theorem",
        "lemma",
        "rule",
    ]
)
_LEAD_IN = re.compile(
    r"^(?:such\s+as|for\s+example|for\s+instance|compared\s+(?:to|with)|including|"
    r"e\.g\.?,?|i\.e\.?,?|like|and|or)\s+",
    re.IGNORECASE,
)
_ABBREV = re.compile(r"\b(?:e\.g|i\.e)\.,?", re.IGNORECASE)
_INTERVAL = re.compile(r"\[[^\]]*\)|\([^)]*\]")
NAME_WINDOW = 80  # characters before the marker examined for the name
_GROUP_GAP = re.compile(r"[\s,;\[\]()–—-]*")


@dataclass
class RawContext:
    sentence: str
    anchor_raw: str
    name_like: bool
    ref_title: str
    ref_raw: str
    ref_url: str | None
    ref_year: int | None
    ref_venue: str = ""
    ref_doi: str | None = None
    name: str = ""  # normalised name before the marker ("" unless name_like)


@dataclass
class _Bib:
    title: str
    raw: str
    url: str | None
    year: int | None
    venue: str
    doi: str | None


def _bibliography(root) -> dict[str, _Bib]:
    out: dict[str, _Bib] = {}
    for b in root.iter(_T + "biblStruct"):
        bid = b.get(_XML_ID)
        if not bid:
            continue
        analytic = _t(b.find("t:analytic/t:title", TEI))
        mono = _t(b.find("t:monogr/t:title", TEI))
        raw = _t(b.find("t:note[@type='raw_reference']", TEI)) or ""
        url = None
        for el in b.iter(_T + "ptr", _T + "idno"):
            if el.tag == _T + "idno" and el.get("type", "").lower() not in ("url", ""):
                continue
            cand = el.get("target") or _t(el) or ""
            if cand.lower().startswith("http"):
                url = cand
                break
        if url is None:
            m = _URL.search(raw)
            url = m.group(0).rstrip(".,;") if m else None
        date = b.find(".//t:imprint/t:date", TEI)
        year = (date.get("when") or "")[:4] if date is not None else ""
        doi = _t(b.find(".//t:idno[@type='DOI']", TEI))
        out[bid] = _Bib(
            title=analytic or mono or "",
            raw=raw or " ".join(filter(None, [analytic, mono, url])),
            url=url,
            year=int(year) if year.isdigit() else None,
            venue=mono or "" if analytic else "",
            doi=doi.lower() if doi else None,
        )
    return out


def _clean_anchor(before: str) -> str:
    """The 1-6 words before a marker without list punctuation, connectors and lead-ins."""
    words = before.split()
    while words:
        w = words[-1]
        stripped = w.strip(_LIST_PUNCT)
        if not stripped or stripped.lower() in _CONNECTORS:
            words.pop()
            continue
        if stripped != w:
            words[-1] = stripped
        break
    anchor = " ".join(
        w for w in (x.strip(_LIST_PUNCT) for x in words[-MAX_ANCHOR_WORDS:]) if w
    )
    while (m := _LEAD_IN.match(anchor)) is not None:
        anchor = anchor[m.end() :]
    return anchor


def _marker_is_number(marker: str, before: str) -> bool:
    """A numeral that is no citation: an interval ("[2,3)") or a number after
    "line", "Eq.", "Step" ... (marker and word are bracketed / punctuated as GROBID gives them)."""
    if _INTERVAL.fullmatch(marker.strip()):
        return True
    core = marker.strip(" []()")
    if not re.fullmatch(r"[\d,.\s\-\u2013]+", core):
        return False
    words = before.rstrip(" ,;([{").split()
    return bool(words) and words[-1].strip("()[]{}.,:;").lower() in _NUMBERED


def parse_citation_contexts(tei_xml: str | bytes) -> list[RawContext]:
    """Every in-text citation of a full-text TEI: the sentence, the words before the
    marker, and the cited reference. Markers that are not references are skipped."""
    if isinstance(tei_xml, str):
        tei_xml = tei_xml.encode()
    root = etree.fromstring(tei_xml)
    bibs = _bibliography(root)
    body = root.find(".//t:text/t:body", TEI)
    if body is None:
        return []
    out: list[RawContext] = []
    for p in body.iter(_T + "p"):
        for s in p.findall("t:s", TEI) or [p]:
            out.extend(_sentence_contexts(s, bibs))
    return out


def _sentence_contexts(s, bibs: dict[str, _Bib]) -> list[RawContext]:
    full: list[str] = []  # the sentence text
    plain: list[str] = []  # the same without the citation markers (for anchors)
    marks: list[tuple[int, str, str]] = []  # position in plain, marker text, target

    def walk(e) -> None:
        if e.tag == _T + "ref" and e.get("type") == "bibr":
            text = "".join(e.itertext())
            marks.append(
                (len("".join(plain)), text, (e.get("target") or "").lstrip("#"))
            )
            full.append(text)
        else:
            if e.text:
                full.append(e.text)
                plain.append(e.text)
            for c in e:
                walk(c)
        if e.tail and e is not s:
            full.append(e.tail)
            plain.append(e.tail)

    walk(s)
    if not marks:
        return []
    text = "".join(plain)
    sentence = " ".join("".join(full).split())
    out: list[RawContext] = []
    prev_pos = -1
    prev_anchor: tuple[str, str] | None = None
    for pos, marker, target in marks:
        before = text[:pos]
        gap = text[prev_pos:pos] if prev_pos >= 0 else None
        if gap is not None and prev_anchor is not None and _GROUP_GAP.fullmatch(gap):
            anchor, name = prev_anchor  # grouped marker: same anchor
        else:
            window = before if prev_pos < 0 else text[prev_pos:pos]
            anchor = _clean_anchor(window)
            cleaned = _ABBREV.sub(" ", window)  # "e.g." is no sentence end
            nwin = cleaned[-NAME_WINDOW:]
            start = prev_pos < 0 and len(window) <= NAME_WINDOW and cleaned == window
            name = name_before(nwin, sentence_start=start)
            prev_anchor = (anchor, name)
        prev_pos = pos
        bib = bibs.get(target)
        if bib is None or not (bib.title or bib.url) or not anchor:
            continue
        if _marker_is_number(marker, before):
            continue
        out.append(
            RawContext(
                sentence=sentence,
                anchor_raw=anchor,
                name_like=bool(name),
                name=name,
                ref_title=bib.title,
                ref_raw=bib.raw,
                ref_url=bib.url,
                ref_year=bib.year,
                ref_venue=bib.venue,
                ref_doi=bib.doi,
            )
        )
    return out
