"""Write a human-review Markdown file for a curated evaluation run (eval ops script).

  review_sheet.py ITEMS.jsonl CANDIDATES.jsonl RUN_DIR PAGES.json OUT.md

For each item: source paper (+ page range in the proceedings PDF), the sentence as
extracted from the PDF and as used, every reference the authors cited (findable or not),
and each config's top-10 recommendations with authors'-citation match, judge label and
(L0) existence verdict.
"""

import difflib
import json
import sqlite3
import sys
from pathlib import Path

CONFIGS = ["L0-llm-only", "A1-keyword", "A6-pipeline", "B-agent"]
NAMES = {
    "L0-llm-only": "L0 · DeepSeek alone (no search)",
    "A1-keyword": "A1 · keyword search only",
    "A6-pipeline": "A6 · full pipeline",
    "B-agent": "B · agent",
}


def main() -> None:
    items_p, cands_p, run_dir, pages_p, out_p = sys.argv[1:6]
    items = [json.loads(line) for line in open(items_p)]
    cands = [json.loads(line) for line in open(cands_p)]
    pages = {d["id"]: d["pages"] for d in json.load(open(pages_p))}
    rows = {}
    for line in open(Path(run_dir) / "results.jsonl"):
        r = json.loads(line)
        rows[(r["config"], r["item_id"])] = r
    judge = {}
    jp = Path(run_dir) / "judge.jsonl"
    if jp.exists():
        for line in open(jp):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            judge[(d["item_id"], d["rec_key"])] = d
    db = sqlite3.connect("file:data/index/papers.sqlite?mode=ro", uri=True)

    def meta(rec: dict) -> str:
        node = rec.get("node") or ""
        if node.startswith("p:"):
            r = db.execute(
                "SELECT year, venue_abbr FROM papers WHERE id=?", (int(node[2:]),)
            ).fetchone()
            return f"{r[1]} {r[0]}" if r else ""
        if node.startswith("x:"):
            r = db.execute(
                "SELECT year, venue FROM external_works WHERE openalex_id=?",
                (node[2:],),
            ).fetchone()
            return f"{(r[1] or '')[:30]} {r[0] or ''}".strip() if r else ""
        return ""

    out = [
        "# SOSP '26 evaluation — material for manual review",
        "",
        "Source PDF: `/mnt/disk2/lyc/SpecOS/SOSP26_SESSION.pdf` (page numbers below are PDF pages).",
        "Legend: ✅ = one of the authors' own (findable) citations · judge = independent DeepSeek judge "
        "(yes / partial / no; it never saw the authors' list) · L0 verdict = exists / fabricated / unverified "
        "(checked against the index, the DBLP+arXiv title table and Crossref).",
        "",
    ]
    for it in items:
        src = it["source"]
        pid = src["paper_id"]
        truth_nodes = {t["node"] for t in it["truth"]}
        same = [c for c in cands if c["paper_id"] == pid]
        cand = (
            max(
                same,
                key=lambda c: difflib.SequenceMatcher(
                    None, c["text"], it["text"]
                ).ratio(),
            )
            if same
            else None
        )
        out += [
            f"## {it['id']} — {src['topic']}",
            "",
            f"**Source paper:** {src['paper']} (SOSP 2026, PDF pages {pages.get(pid, '?')}, index id {pid})",
            "",
        ]
        if cand and cand["text"] != it["text"]:
            out += [f"**Sentence as extracted from the PDF:** {cand['text']}", ""]
        out += [f"**Sentence used in the test:** {it['text']}", ""]
        if cand:
            out += [
                f"**References cited by the authors in this sentence ({len(cand['refs'])}):**",
                "",
            ]
            for n, r in enumerate(cand["refs"], 1):
                if r["resolved"] and r["node"]:
                    t = next(
                        (x["title"] for x in it["truth"] if x["node"] == r["node"]),
                        r["title"],
                    )
                    out.append(f"{n}. ✅ findable — {t}  (`{r['node']}`)")
                else:
                    out.append(
                        f"{n}. ✗ not findable — {r['title'] or '(GROBID could not read the title)'}"
                    )
            out.append("")
        for cfg in CONFIGS:
            row = rows.get((cfg, it["id"]))
            if row is None:
                continue
            hits = len([h for h in row["hits"] if h <= 10])
            out += [
                f"**{NAMES[cfg]}** — {hits} of {len(it['truth'])} findable citations found"
                + (f"; error: {row['error']}" if row.get("error") else ""),
                "",
                "| # | Suggested paper | Year / venue | Authors' citation? | Judge | "
                + ("L0 verdict |" if cfg.startswith("L0") else ""),
                "|---|---|---|---|---|" + ("---|" if cfg.startswith("L0") else ""),
            ]
            for rank, rec in enumerate(row["recs"][:10], 1):
                is_hit = rank in row["hits"] or (rec.get("node") in truth_nodes)
                key = rec.get("node") or rec.get("doi") or rec.get("key")
                j = judge.get((it["id"], key))
                jl = (
                    "—"
                    if is_hit
                    else (
                        j["label"]
                        if j
                        else (
                            "no (fabricated)"
                            if rec.get("verdict") == "fabricated"
                            else "n/a"
                        )
                    )
                )
                line = f"| {rank} | {rec['title']} | {meta(rec)} | {'✅' if is_hit else ''} | {jl} |"
                if cfg.startswith("L0"):
                    line += f" {rec.get('verdict', '')} |"
                out.append(line)
            out.append("")
        out.append("---")
        out.append("")
    Path(out_p).write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {out_p} ({len(out)} lines)")


if __name__ == "__main__":
    main()
