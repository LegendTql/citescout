"""Statistics of where top systems papers cite: per section type, per introduction
paragraph, repeats, kinds of cited work.   python study_stats.py <parsed dir>"""

import collections
import json
import re
import statistics
import sys
from pathlib import Path

papers = [json.loads(p.read_text()) for p in sorted(Path(sys.argv[1]).glob("*.json"))]
TYPES = ["abstract", "introduction", "background", "design", "implementation", "evaluation",
         "discussion", "related", "conclusion"]


def body(u):
    return u["kind"] in ("para", "item")


print(f"papers: {len(papers)}")
# 1. per section type, the share of sentences with a citation, and citations per sentence
rows = collections.defaultdict(lambda: collections.Counter())
per_paper = collections.defaultdict(list)
for p in papers:
    loc = collections.defaultdict(lambda: [0, 0, 0])
    for u in p["units"]:
        if not (body(u) or u["kind"] == "abstract"):
            continue
        for s in u["sentences"]:
            r = rows[u["type"]]
            r["sent"] += 1
            nref = sum(len(g["refs"]) for g in s["groups"])
            if s["groups"]:
                r["cited"] += 1
                r["refs"] += nref
                r[f"n{min(nref, 5)}"] += 1
            loc[u["type"]][0] += 1
            loc[u["type"]][1] += bool(s["groups"])
            loc[u["type"]][2] += nref
    for t, (a, b, c) in loc.items():
        per_paper[t].append((a, b, c))
print("\n1. Body sentences (paragraphs and list items) by section type")
print(f"{'section':15} {'papers':>6} {'sentences':>9} {'cited':>6} {'share':>6} {'median share':>12} {'cites/cited sent':>16} {'1':>4} {'2':>4} {'3':>4} {'4':>4} {'5+':>4}")
for t in TYPES:
    r = rows.get(t)
    if not r:
        continue
    shares = [b / a for a, b, c in per_paper[t] if a]
    print(f"{t:15} {len(per_paper[t]):6} {r['sent']:9} {r['cited']:6} {r['cited'] / r['sent']:6.0%} {statistics.median(shares):12.0%} {r['refs'] / max(1, r['cited']):16.2f} "
          + " ".join(f"{r[f'n{k}']:4}" for k in (1, 2, 3, 4, 5)))

# 2. introduction: per paragraph position
print("\n2. Introduction paragraphs: share of sentences cited, by paragraph position")
pos = collections.defaultdict(lambda: [0, 0, 0, 0])
intro_refs = []
for p in papers:
    paras = [u for u in p["units"] if u["type"] == "introduction" and body(u)]
    refs = set()
    for i, u in enumerate(paras):
        k = min(i, 9)
        pos[k][0] += len(u["sentences"])
        pos[k][1] += sum(1 for s in u["sentences"] if s["groups"])
        pos[k][2] += 1
        pos[k][3] += bool(any(s["groups"] for s in u["sentences"]))
        for s in u["sentences"]:
            for g in s["groups"]:
                refs.update(g["refs"])
    intro_refs.append(len(refs))
for k in sorted(pos):
    a, b, n, w = pos[k]
    print(f"   paragraph {k + 1}{'+' if k == 9 else ' '}: {n:3} paragraphs, {w:3} with a citation, {b}/{a} sentences cited ({b / max(1, a):.0%})")
print(f"   distinct works cited in the introduction per paper: median {statistics.median(intro_refs)}, range {min(intro_refs)}-{max(intro_refs)}")
tot_refs = [len(p["refs"]) for p in papers]
print(f"   reference list length: median {statistics.median(tot_refs)}, range {min(tot_refs)}-{max(tot_refs)}")

# 3. where else citations stand
print("\n3. Citations outside body text")
k = collections.Counter()
for p in papers:
    for u in p["units"]:
        c = sum(1 for s in u["sentences"] if s["groups"])
        k[(u["kind"], "units")] += 1
        k[(u["kind"], "units cited")] += bool(c)
for kind in ("abstract", "caption", "table_cell", "footnote", "item"):
    print(f"   {kind:10}: {k[(kind, 'units')]} units, {k[(kind, 'units cited')]} with a citation")
papers_with = collections.Counter()
for p in papers:
    for kind in ("abstract", "caption", "table_cell", "footnote"):
        if any(u["kind"] == kind and any(s["groups"] for s in u["sentences"]) for u in p["units"]):
            papers_with[kind] += 1
print("   papers with at least one citation in: " + ", ".join(f"{k} {v}" for k, v in papers_with.items()))

# 4. repeats: the same work cited again in the same paragraph, the same section, a later section
print("\n4. A work cited again")
rep = collections.Counter()
for p in papers:
    seen_sec = collections.defaultdict(set)
    seen_any = set()
    for u in p["units"]:
        if not body(u):
            continue
        in_par = collections.Counter(r for s in u["sentences"] for g in s["groups"] for r in g["refs"])
        for r, n in in_par.items():
            rep["citations"] += n
            if n > 1:
                rep["again in the same paragraph"] += n - 1
            sec = u["sec"][0] if u["sec"] else u["type"]
            if r in seen_sec[sec]:
                rep["again in the same section (other paragraph)"] += 1
            elif r in seen_any:
                rep["again in a later section"] += 1
            seen_sec[sec].add(r)
            seen_any.add(r)
for key, v in rep.items():
    print(f"   {key}: {v}")

# 5. what kind of work: a URL-only entry (web page, docs, repo), arXiv, venue paper
print("\n5. Kinds of cited works (from the reference text)")
kinds = collections.Counter()
for p in papers:
    for r in p["refs"].values():
        t = r["text"].lower()
        if re.search(r"\b(proceedings|conference|symposium|workshop|journal|transactions|in [a-z]+ ?'?\d{2}|usenix|acm|ieee|vldb)\b", t):
            kinds["venue paper"] += 1
        elif "arxiv" in t or "corr" in t:
            kinds["arXiv preprint"] += 1
        elif "github" in t:
            kinds["code repository"] += 1
        elif re.search(r"https?://", t):
            kinds["web page / documentation / blog"] += 1
        else:
            kinds["other (book, report, thesis, unknown)"] += 1
tot = sum(kinds.values())
for key, v in kinds.most_common():
    print(f"   {key}: {v} ({v / tot:.0%})")
