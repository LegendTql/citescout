"""Packs for the second and third waves of the citation study: one markdown file per paper, every
sentence a line, citations shown as [12, 40], the cited references listed at the end.

    python make_packs_v4.py <mode> <out dir> <parsed dir> <paper ids file>

mode:
  intro    introduction and background/motivation sentences carry ids (I, B), as in the
           first wave; related work whole; elsewhere the citing paragraphs and neighbours
  body     design (D), implementation (M), evaluation (E) and discussion (X) sentences
           carry ids, those sections whole; the introduction whole for context
  related  related-work sentences carry ids (R), that section whole; the introduction
           whole for context
  terms    introduction (I), background (B) and design (D) carry ids, references
           annotated as in select
  select   as intro, and each listed reference carries what is known of it: its year,
           its citations today (from a local index; missing when not found there),
           its kind, and the other sections of this paper that cite it
"""

import json
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

from unidecode import unidecode

mode, out, src, ids_file = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
out.mkdir(parents=True, exist_ok=True)
wanted = [x.strip() for x in ids_file.read_text().split() if x.strip()]
PREFIX = {
    "intro": {"introduction": "I", "background": "B"},
    "select": {"introduction": "I", "background": "B"},
    "terms": {"introduction": "I", "background": "B", "design": "D"},
    "body": {"design": "D", "implementation": "M", "evaluation": "E", "discussion": "X"},
    "related": {"related": "R"},
}[mode]
WHOLE = set(PREFIX) | ({"related"} if mode in ("intro", "select", "terms") else {"introduction"})
db = sqlite3.connect("file:data/index/papers.sqlite?mode=ro", uri=True)


def norm(t):
    return re.sub(r"[^a-z0-9]+", "", unidecode(t).lower())


def title_of(ref):
    q = re.search(r"[\u201c\"](.{12,300}?)[,.]?[\u201d\"]", ref.get("text", ""))
    if q:
        return q.group(1).strip(" .,")
    b = [x for x in ref.get("blocks", []) if x]
    if len(b) >= 2:
        return (b[1] if not b[1].lower().startswith("http") else b[0]).strip(" .,")
    return (b[0] if b else ref.get("text", "")).strip(" .,")


def meta(ref, year):
    text = ref.get("text", "").lower()
    links = " ".join(ref.get("links", [])).lower()
    if "github.com" in text or "github.com" in links:
        kind = "repository"
    elif re.search(r"https?://", text) and len(ref.get("blocks", [])) < 3:
        kind = "web page"
    elif "arxiv" in text and len(ref.get("blocks", [])) < 3:
        kind = "arXiv preprint"
    else:
        kind = "paper"
    key = norm(title_of(ref))
    hit = None
    if len(key) >= 12:
        rows = db.execute(
            "select year, cited_by, venue_abbr from papers where norm_title = ?", (key,)
        ).fetchall()
        rows = [r for r in rows if not r[0] or r[0] <= year]
        hit = max(rows, key=lambda r: r[1] or 0) if rows else None
    if hit:
        return f"{kind}; {hit[0]}; {hit[1] or 0} citations today; {hit[2] or 'venue unknown'}"
    return f"{kind}; not in the index"


index = []
for pid in wanted:
    f = src / f"{pid}.json"
    if not f.exists():
        continue
    p = json.loads(f.read_text())
    units = [u for u in p["units"] if u["kind"] in ("para", "item", "footnote", "caption", "abstract")]
    if sum(len(u["sentences"]) for u in units) < 100:
        continue
    where = defaultdict(set)
    for u in units:
        for s in u["sentences"]:
            for g in s["groups"]:
                for r in g["refs"]:
                    where[r].add(u["type"])
    lines = [f"# {p['title']} ({p['venue']} {p['year']})", ""]
    cited_refs = set()
    last_sec = None
    counters = defaultdict(int)
    keep = set()
    for i, u in enumerate(units):
        if u["type"] in WHOLE or u["kind"] == "abstract":
            keep.add(i)
        elif any(s["groups"] for s in u["sentences"]):
            keep.update({i - 1, i, i + 1})
    prev_kept = True
    n_ids = 0
    for i, u in enumerate(units):
        if i not in keep:
            prev_kept = False
            continue
        sec = " > ".join(u["sec"]) if u["sec"] else u["type"]
        if sec != last_sec:
            lines += ["", f"## {sec}  [{u['type']}]", ""]
            last_sec = sec
        elif not prev_kept:
            lines.append("(...)")
        prev_kept = True
        tag = {"item": "(list item) ", "footnote": "(footnote) ", "caption": "(caption) "}.get(u["kind"], "")
        pre = None
        if u["type"] in PREFIX and u["kind"] in ("para", "item", "caption", "footnote"):
            counters[u["type"]] += 1
            pre = PREFIX[u["type"]] + str(counters[u["type"]])
        for k, s in enumerate(u["sentences"], 1):
            text = s["raw"]
            gi = iter(s["groups"])

            def rep(_m):
                g = next(gi, None)
                if g is None:
                    return ""
                cited_refs.update(g["refs"])
                nums = [p["refs"].get(r, {}).get("n") or r.replace("bib.bib", "") for r in g["refs"]]
                return "[" + ", ".join(nums) + "]"

            if "⟦" in text:
                text = re.sub(r"⟦\d+⟧", rep, text)
            else:
                for g in s["groups"]:
                    cited_refs.update(g["refs"])
            sid = f"`{pre}.{k}` " if pre else ""
            n_ids += bool(pre)
            lines.append(f"- {sid}{tag}{text}")
        lines.append("")
    lines += ["", "## References cited above", ""]
    for rid, ref in p["refs"].items():
        if rid not in cited_refs:
            continue
        extra = ""
        if mode in ("select", "terms"):
            others = sorted(where[rid])
            extra = f"  ⟨{meta(ref, p['year'])}; cited in: {', '.join(others)}⟩"
        lines.append(f"- [{ref.get('n') or rid}] {ref['text'][:300]}{extra}")
    (out / f"{pid}.md").write_text("\n".join(lines) + "\n")
    index.append({"paper": f"{pid}.md", "title": p["title"], "venue": p["venue"], "year": p["year"], "ids": n_ids})
json.dump(index, open(out / "index.json", "w"), indent=1)
print(f"{mode}: {len(index)} packs, {sum(x['ids'] for x in index)} sentences with ids")
