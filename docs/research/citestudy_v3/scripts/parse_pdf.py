"""Parse local conference PDFs (numbered citations "[12]", "[3, 7-9]") into the same
form as parse_html.py: sections, paragraphs, sentences, citation groups, references.

    python parse_pdf.py <papers_pdf.json> <out dir>
"""

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

papers = json.loads(Path(sys.argv[1]).read_text())
out_dir = Path(sys.argv[2])
out_dir.mkdir(parents=True, exist_ok=True)
ROOT = Path(__file__).resolve().parents[4]  # the repository

HEAD = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,2})\.?\s+([A-Z][A-Za-z0-9 ,:&/()'’\-]{2,70})$")
NUM_ONLY = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,2})\.?$")
CITE = re.compile(r"\[(\d{1,3}(?:\s*[,–\-]\s*\d{1,3})*)\]")
NOISE = re.compile(r"(USENIX Association|Symposium on|Conference on|Proceedings of|ISBN|https?://www\.usenix|^\d{1,4}$|Open access to the)", re.I)
ABBR = ["e.g.", "i.e.", "et al.", "Fig.", "Figs.", "Sec.", "Secs.", "vs.", "etc.", "cf.",
        "Eq.", "No.", "approx.", "resp.", "Tab.", "w.r.t.", "a.k.a.", "Inc.", "U.S."]
SPLIT = re.compile(r"(?<=[.!?])[\"')\]]?\s+(?=[A-Z0-9\[\(“\"])")


def expand(s: str) -> list[str]:
    out = []
    for part in re.split(r"\s*,\s*", s):
        m = re.match(r"(\d+)\s*[–\-]\s*(\d+)$", part)
        if m and int(m.group(2)) - int(m.group(1)) < 40:
            out += [str(i) for i in range(int(m.group(1)), int(m.group(2)) + 1)]
        elif part.strip().isdigit():
            out.append(part.strip())
    return [f"bib.bib{n}" for n in out]


def sec_type(title: str, n: int) -> str:
    t = title.lower()
    for key, words in [
        ("related", ["related work", "prior work", "related research", "previous work"]),
        ("conclusion", ["conclusion", "concluding", "summary"]),
        ("acknowledgment", ["acknowledg"]),
        ("background", ["background", "preliminar", "motivation", "primer", "challenges"]),
        ("evaluation", ["evaluation", "experiment", "results", "case stud"]),
        ("implementation", ["implementation"]),
        ("discussion", ["discussion", "limitation", "future work", "lessons"]),
        ("introduction", ["introduction"]),
    ]:
        if any(w in t for w in words):
            return key
    return "introduction" if n == 1 else "design"


def sentences(text: str) -> list[dict]:
    t = re.sub(r"\s+", " ", text).strip()
    for i, a in enumerate(ABBR):
        t = t.replace(a, a.replace(".", f"§{i}§"))
    out = []
    for p in SPLIT.split(t):
        for i, a in enumerate(ABBR):
            p = p.replace(a.replace(".", f"§{i}§"), a)
        p = re.sub(r"§\d+§", ".", p).strip()
        if len(p) < 3:
            continue
        groups = [{"at": m.start(), "refs": expand(m.group(1))} for m in CITE.finditer(p)]
        groups = [g for g in groups if g["refs"]]
        raw = p
        for k, m in reversed(list(enumerate(CITE.finditer(p)))):
            pass
        out.append({"raw": raw, "groups": groups})
    return out


for meta in papers:
    pdf = ROOT / meta["pdf"]
    txt = subprocess.run(["pdftotext", "-enc", "UTF-8", str(pdf), "-"], capture_output=True, text=True).stdout
    lines = [ln.rstrip() for ln in txt.replace("\f", "\n").splitlines()]
    # the body starts at "Abstract"; references at the last "References"
    try:
        start = next(i for i, ln in enumerate(lines) if ln.strip().lower() == "abstract")
    except StopIteration:
        start = 0
    ref_at = max((i for i, ln in enumerate(lines) if ln.strip().lower() in ("references", "bibliography")), default=len(lines))
    body, reflines = lines[start:ref_at], lines[ref_at + 1:]
    # references "[12] Author ..."
    refs, cur = {}, None
    for ln in reflines:
        m = re.match(r"^\[(\d{1,3})\]\s*(.*)", ln.strip())
        if m:
            cur = f"bib.bib{m.group(1)}"
            refs[cur] = {"n": m.group(1), "text": m.group(2)}
        elif cur and ln.strip() and not NOISE.search(ln):
            if len(refs[cur]["text"]) < 400:
                refs[cur]["text"] += " " + ln.strip()
    for r in refs.values():
        r["text"] = re.sub(r"\s+", " ", r["text"]).strip()[:400]
    # paragraphs: blank-line separated blocks, headings detected, captions apart
    units, sec_title, stype, nsec, pending_num = [], "Abstract", "abstract", 0, None
    block: list[str] = []
    kind_now = "abstract"

    def flush():
        global block
        if block:
            text = " ".join(block)
            text = re.sub(r"(\w)- (\w)", r"\1\2", text)
            if len(text) > 40:
                k = kind_now
                if re.match(r"^(Figure|Fig\.|Table)\s+\d+[:.]", text):
                    k = "caption"
                ss = sentences(text)
                if ss:
                    units.append({"kind": k, "sec": [sec_title], "type": stype, "sentences": ss})
        block = []

    for ln in body[1:]:
        s = ln.strip()
        if not s:
            flush()
            continue
        m0 = NUM_ONLY.match(s)
        if m0 and ("." in m0.group(1) or int(m0.group(1)) <= 15):
            pending_num = m0.group(1)
            continue
        if NOISE.search(s):
            continue
        if pending_num is not None:
            if re.match(r"^[A-Z][A-Za-z0-9 ,:&/()'’\-]{2,70}$", s):
                flush()
                if "." not in pending_num:
                    nsec += 1
                    sec_title = f"{pending_num} {s}"
                    stype = sec_type(s, nsec)
                else:
                    sec_title = f"{pending_num} {s}"
                kind_now = "para"
                pending_num = None
                continue
            pending_num = None
        m = NUM_ONLY.match(s)
        if m:
            pending_num = m.group(1)
            continue
        m = HEAD.match(s)
        if m and len(s.split()) <= 9 and not s.endswith("."):
            flush()
            if "." not in m.group(1):
                nsec += 1
                stype = sec_type(m.group(2), nsec)
            sec_title = s
            kind_now = "para"
            continue
        # very short lines are figure or table fragments
        if len(s) < 25 and not s.endswith((".", ",", ";", ":")) and not block:
            continue
        block.append(s)
    flush()
    out = {"arxiv": meta["key"], "title": meta["title"], "venue": meta["venue"], "year": meta["year"],
           "source": "pdf", "refs": refs, "units": units}
    (out_dir / f"{meta['key']}.json").write_text(json.dumps(out, ensure_ascii=False))
    ns = sum(len(u["sentences"]) for u in units)
    nc = sum(1 for u in units for s in u["sentences"] if s["groups"])
    secs = sorted({u["type"] for u in units})
    print(f"{meta['key']}: {ns} sentences, {nc} cited, {len(refs)} refs, types {secs}")
