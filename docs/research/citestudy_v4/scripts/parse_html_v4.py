"""Parse arXiv HTML renderings (LaTeXML) into sections, paragraphs, sentences and
citations, for the citation-logic study.

    uv run --with beautifulsoup4 --with lxml python parse_html.py <html dir> <papers.json> <out dir>
"""

import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString, Tag

html_dir, papers_json, out_dir = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
out_dir.mkdir(parents=True, exist_ok=True)
meta = {p["arxiv"]: p for p in json.loads(papers_json.read_text())}

ABBR = ["e.g.", "i.e.", "et al.", "Fig.", "Figs.", "Sec.", "Secs.", "vs.", "etc.", "cf.",
        "Eq.", "Eqs.", "No.", "approx.", "resp.", "Tab.", "al.", "w.r.t.", "a.k.a.", "Ref.",
        "Refs.", "Inc.", "Corp.", "Ltd.", "Dr.", "Prof.", "St.", "Jr.", "U.S.", "Mr.", "Ms."]
SPLIT = re.compile(r"(?<=[.!?])[\"')\]]?\s+(?=[A-Z0-9\[\(⟦“\"\\])")


def sec_type(title: str, n: int) -> str:
    t = title.lower()
    for key, words in [
        ("related", ["related work", "prior work", "related research", "previous work", "literature"]),
        ("conclusion", ["conclusion", "concluding", "summary"]),
        ("acknowledgment", ["acknowledg"]),
        ("background", ["background", "preliminar", "motivation", "primer", "overview of", "challenges"]),
        ("evaluation", ["evaluation", "experiment", "results", "performance", "case stud", "benchmark"]),
        ("implementation", ["implementation"]),
        ("discussion", ["discussion", "limitation", "future work", "lessons"]),
        ("introduction", ["introduction"]),
    ]:
        if any(w in t for w in words):
            return key
    return "introduction" if n == 1 else "design"


def text_of(node, cites: list, notes: list) -> str:
    """Text of a node; a <cite> becomes ⟦k⟧ (k indexes `cites`), a footnote ⟦fn⟧ (its
    text goes to `notes`), math its alttext."""
    out = []
    for ch in node.children:
        if isinstance(ch, NavigableString):
            out.append(str(ch))
            continue
        if not isinstance(ch, Tag):
            continue
        cls = ch.get("class") or []
        if ch.name == "cite":
            refs = [a["href"].lstrip("#") for a in ch.find_all("a", href=True) if a["href"].startswith("#bib")]
            cites.append(refs)
            out.append(f"⟦{len(cites) - 1}⟧")
        elif "ltx_note" in cls and "ltx_role_footnote" in cls:
            c = ch.find(class_="ltx_note_content")
            if c is not None:
                for m in c.find_all(class_=["ltx_note_mark", "ltx_tag"]):
                    m.decompose()
                notes.append(c)
            out.append("")
        elif "ltx_note" in cls:
            out.append("")
        elif ch.name == "math":
            out.append(" " + (ch.get("alttext") or "") + " ")
        elif ch.name in ("figure", "table") or "ltx_figure" in cls or "ltx_table" in cls:
            out.append("")
        elif ch.name == "a" and "ltx_ref" in cls and not ch.get("href", "").startswith("#bib"):
            out.append(ch.get_text())
        else:
            out.append(text_of(ch, cites, notes))
    return "".join(out)


def sentences(text: str, cites: list) -> list[dict]:
    t = re.sub(r"\s+", " ", text).strip()
    if not t:
        return []
    protected = t
    for i, a in enumerate(ABBR):
        protected = protected.replace(a, a.replace(".", f"§{i}§"))
    parts = SPLIT.split(protected)
    out = []
    for p in parts:
        for i, a in enumerate(ABBR):
            p = p.replace(a.replace(".", f"§{i}§"), a)
        p = re.sub(r"§\d+§", ".", p).strip()
        if not p:
            continue
        groups = []
        for m in re.finditer(r"⟦(\d+)⟧", p):
            groups.append({"at": m.start(), "refs": cites[int(m.group(1))]})
        out.append({"raw": p, "groups": groups})
    # a sentence that is only a citation marker belongs to the previous one
    merged = []
    for s in out:
        if merged and re.fullmatch(r"[\s.,;:()⟦⟧\d]*", s["raw"]):
            merged[-1]["raw"] += " " + s["raw"]
            merged[-1]["groups"] += s["groups"]
        else:
            merged.append(s)
    return merged


def heading(sec: Tag) -> str:
    h = sec.find(re.compile("^h[1-6]$"), recursive=False)
    return re.sub(r"\s+", " ", h.get_text(" ")).strip() if h else ""


for f in sorted(html_dir.glob("*.html")):
    aid = f.stem
    soup = BeautifulSoup(f.read_text(errors="replace"), "lxml")
    refs = {}
    for li in soup.select("li.ltx_bibitem"):
        tag = li.find(class_="ltx_tag")
        num = tag.get_text().strip("[] \n") if tag else ""
        if tag:
            tag.decompose()
        blocks = [re.sub(r"\s+", " ", b.get_text(" ")).strip() for b in li.select(".ltx_bibblock")]
        links = [a.get("href", "") for a in li.select("a[href]")]
        refs[li.get("id")] = {"n": num, "text": re.sub(r"\s+", " ", li.get_text(" ")).strip()[:400],
                              "blocks": [b[:300] for b in blocks if b], "links": links[:4]}
    units = []
    order = {"n": 0}

    def add(kind, node, sec_path, stype):
        cites, notes = [], []
        txt = text_of(node, cites, notes)
        ss = sentences(txt, cites)
        if ss:
            units.append({"kind": kind, "sec": sec_path, "type": stype, "sentences": ss})
        for nt in notes:
            c2, n2 = [], []
            s2 = sentences(text_of(nt, c2, n2), c2)
            if s2:
                units.append({"kind": "footnote", "sec": sec_path, "type": stype, "sentences": s2})

    ab = soup.select_one("div.ltx_abstract")
    if ab:
        for p in ab.find_all("p", class_="ltx_p"):
            add("abstract", p, ["Abstract"], "abstract")
    top = [s for s in soup.select("section.ltx_section") if "ltx_bibliography" not in (s.get("class") or [])]
    for n, sec in enumerate(top, 1):
        if sec.find_parent("section", class_="ltx_appendix"):
            continue
        stitle = heading(sec)
        stype = sec_type(stitle, n)
        for para in sec.find_all("div", class_="ltx_para"):
            if para.find_parent(["figure", "table"]) or para.find_parent(class_=["ltx_figure", "ltx_table", "ltx_note"]):
                continue
            # nearest titled ancestors
            path = []
            for anc in reversed(list(para.parents)):
                if anc is sec or (isinstance(anc, Tag) and anc.name == "section" and anc.find_parent("section") is not None and sec in anc.parents):
                    h = heading(anc)
                    if h:
                        path.append(h)
            # run-in paragraph headings (\paragraph{...})
            pp = para.find_parent("div", class_="ltx_paragraph")
            if pp is not None:
                h = pp.find(class_="ltx_title")
                if h is not None:
                    path.append(re.sub(r"\s+", " ", h.get_text(" ")).strip())
            kind = "item" if para.find_parent("li", class_="ltx_item") else "para"
            for p in para.find_all("p", class_="ltx_p", recursive=False) or [para]:
                add(kind, p, path or [stitle], stype)
        for fig in sec.find_all(["figure"]):
            cap = fig.find("figcaption")
            if cap is not None:
                add("caption", cap, [stitle], stype)
            if "ltx_table" in (fig.get("class") or []):
                for td in fig.find_all(["td", "th"]):
                    add("table_cell", td, [stitle], stype)
    m = meta.get(aid, {})
    title = soup.select_one("h1.ltx_title_document")
    out = {"arxiv": aid, "title": re.sub(r"\s+", " ", title.get_text(" ")).strip() if title else m.get("title"),
           "venue": m.get("venue"), "year": m.get("year"), "refs": refs, "units": units}
    (out_dir / f"{aid}.json").write_text(json.dumps(out, ensure_ascii=False))
    ns = sum(len(u["sentences"]) for u in units)
    nc = sum(1 for u in units for s in u["sentences"] if s["groups"])
    print(f"{aid}: {len(units)} units, {ns} sentences, {nc} with citations, {len(refs)} refs")
