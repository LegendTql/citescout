"""Readable packs for the study's reviewers: one markdown file per paper, every sentence
numbered, citations shown as [12, 40], the cited references listed at the end.

The introduction and background/motivation sections are given whole (their sentences
are labelled one by one); related work is given whole; the other sections give the
paragraphs that cite, with the paragraph before and after, so a reader sees both.

    python make_packs.py <out dir> <parsed dir> [<parsed dir> ...]
"""

import json
import re
import sys
from pathlib import Path

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
LABEL = {"introduction", "background"}
WHOLE = LABEL | {"related"}
index = []
for d in sys.argv[2:]:
    for f in sorted(Path(d).glob("*.json")):
        p = json.loads(f.read_text())
        units = [u for u in p["units"] if u["kind"] in ("para", "item", "footnote", "caption", "abstract")]
        if sum(len(u["sentences"]) for u in units) < 100:
            continue
        lines = [f"# {p['title']} ({p['venue']} {p['year']})", "",
                 "Sentences marked with an id like `I3.2` (introduction) or `B1.4` (background, "
                 "motivation) are to be labelled one by one. Other sections are shown for context "
                 "(related work whole; elsewhere the paragraphs that cite and their neighbours).", ""]
        cited_refs = set()
        last_sec = None
        counters = {"introduction": 0, "background": 0}
        keep = set()
        for i, u in enumerate(units):
            if u["type"] in WHOLE or u["kind"] == "abstract":
                keep.add(i)
            elif any(s["groups"] for s in u["sentences"]):
                keep.update({i - 1, i, i + 1})
        prev_kept = True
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
            if u["type"] in LABEL and u["kind"] in ("para", "item"):
                counters[u["type"]] += 1
                pre = ("I" if u["type"] == "introduction" else "B") + str(counters[u["type"]])
            else:
                pre = None
            for k, s in enumerate(u["sentences"], 1):
                text = s["raw"]
                for m in reversed(list(re.finditer(r"⟦(\d+)⟧", text))):
                    pass
                # replace the markers in order of the groups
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
                lines.append(f"- {sid}{tag}{text}")
            lines.append("")
        lines += ["", "## Cited references", ""]
        def num(r):
            n = p["refs"].get(r, {}).get("n") or r.replace("bib.bib", "")
            return int(n) if str(n).isdigit() else 10**6
        for r in sorted(cited_refs, key=num):
            t = p["refs"].get(r, {}).get("text", "(not found)")
            n = p["refs"].get(r, {}).get("n") or r.replace("bib.bib", "")
            lines.append(f"- [{n}] {t[:220]}")
        name = f"{p['arxiv']}.md"
        (out / name).write_text("\n".join(lines))
        index.append({"file": name, "title": p["title"], "venue": p["venue"], "year": p["year"],
                      "intro": counters["introduction"], "background": counters["background"],
                      "source": p.get("source", "html")})
(out / "index.json").write_text(json.dumps(index, indent=1))
print(len(index), "packs")
