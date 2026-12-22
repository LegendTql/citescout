"""Replay the writing stage of a kept run with today's rules, without any model call.

    python scripts/eval/replay_written.py <review folder> <out folder> [--origin]

<review folder> holds `run1/` as kept by the whole-paper review: `journal.jsonl` (the
run's kept spot results), `sentences-and-analyses.json` (its sentence list with the
kept analyses) and `sections-stripped/` (the draft before writing), next to the
reviewers' row verdicts in `independent/selection_{1,2}.jsonl`.

It rebuilds the scan report from the kept results, marks what would be written under
today's rule (`pipeline.auto`) and places it with today's `plan_citations`, writes the
result to <out folder>, and scores it against the reviewers' verdicts on the
citations the run wrote: how many weak or wrong ones are gone and how many justified
ones it costs. `--origin`: require the judge's choice for named things (the kept rows
of a run made before the origin check have none, so nothing named is written).
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import shutil
from pathlib import Path

from citescout import apply as ap
from citescout.evaluation.latex import find_main_tex, flatten
from citescout.journal import spot_key
from citescout.pipeline.auto import mark_auto
from citescout.scan import ScanItem, ScanReport
from citescout.slot_models import CiteSlot, SlotResult

CITE = re.compile(r"\\cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{([^}]*)\}")


def cited(text: str) -> dict[int, list[str]]:
    out = {}
    for n, line in enumerate(text.split("\n"), 1):
        live = re.split(r"(?<!\\)%", line)[0]
        keys = [k.strip() for m in CITE.finditer(live) for k in m.group(1).split(",")]
        if keys:
            out[n] = keys
    return out


def fresh_entries(res: SlotResult, db) -> None:
    """Rebuild the .bib entry of every index candidate with today's entry rules (the
    kept rows hold the entries the run made then)."""
    from citescout.ccf import ccf_lookup
    from citescout.index.db import row_to_paper
    from citescout.pipeline.bibtex import bibtex_from_index

    for c in res.candidates:
        pid = c.rec.paper.index_id
        if pid is None or db is None:
            continue
        row = db.execute("SELECT * FROM papers WHERE id = ?", (pid,)).fetchone()
        if row is None:
            continue
        p = row_to_paper(row)
        info = ccf_lookup(p)
        c.rec.bibtex = bibtex_from_index(
            p, c.rec.cite_key, info.name if info else None, info.abbr if info else None
        )


def build_report(review: Path, origin: bool, db=None) -> ScanReport:
    rows = {}
    for line in (review / "run1/journal.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r["t"] == "s":
            rows[r["k"]] = r["r"]
    items = []
    for s in json.loads((review / "run1/sentences-and-analyses.json").read_text()):
        results = []
        for raw in s["slots"] or []:
            slot = CiteSlot.model_validate(raw)
            row = rows.get(spot_key(s["text"], slot))
            if row is None:
                continue
            res = SlotResult.model_validate(row)
            res.slot = slot
            fresh_entries(res, db)
            results.append(mark_auto(res, True, origin))
        if results:
            items.append(
                ScanItem(
                    file=s["file"], line=s["line"], section="", sentence=s["text"],
                    needs_citation=True, slot_results=results,
                )
            )  # fmt: skip
    return ScanReport(items=items)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("review", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--origin", action="store_true")
    p.add_argument("--source", type=Path, help="the paper folder the draft belongs to")
    a = p.parse_args()
    src = a.source or a.review.parent / "TensorDex-test"
    if a.out.exists():
        shutil.rmtree(a.out)
    shutil.copytree(src, a.out, ignore=shutil.ignore_patterns(".citescout", "paper.pdf"))
    shutil.copytree(
        a.review / "run1/sections-stripped", a.out / "sections", dirs_exist_ok=True
    )
    for b in a.out.glob("*.bib"):
        b.write_text("")
    files = {
        str(f.relative_to(a.out)): f.read_text(errors="replace")
        for f in a.out.rglob("*")
        if f.suffix in (".tex", ".bib", ".bbl")
    }
    main_tex = find_main_tex(files) or "main.tex"
    import sqlite3

    index = Path("data/index/papers.sqlite")
    db = sqlite3.connect(f"file:{index}?mode=ro", uri=True) if index.is_file() else None
    if db is not None:
        db.row_factory = sqlite3.Row
    report = build_report(a.review, a.origin, db)
    sents = json.loads((a.review / "run1/sentences-and-analyses.json").read_text())
    # each section file is one top-level section in the papers tested so far
    mentions = [(s["file"], s["line"], s["text"], s["file"]) for s in sents]
    plan = ap.plan_citations(
        report, a.out, files, flatten(files, main_tex), mentions=mentions
    )
    plan.notes += ap.check_plan(
        plan, {f: t for f, t in files.items() if f.endswith(".bib")}
    )
    for rel, text in plan.texts.items():
        (a.out / rel).write_text(text)
    (a.out / "replay_report.md").write_text(
        ap.report_md(plan, list(plan.texts), [], None)
    )
    by = collections.Counter(i.reason for i in plan.inserted)
    print(f"written: {len(plan.inserted)} citations {dict(by)} | left uncertain: "
          f"{len(plan.skipped)} | cut by a limit: {sum(len(t.suggestions) for t in plan.trimmed)}")  # fmt: skip
    for note in plan.notes:
        print("  note:", note[:150])

    # score against the reviewers' verdicts on what the run itself wrote
    now = collections.defaultdict(set)
    for rel, text in plan.texts.items():
        if rel.endswith(".tex"):
            for n, keys in cited(text).items():
                now[(Path(rel).name, n)] |= set(keys)
    was_bib = (a.review / "run1/reference.bib").read_text()
    for n in (1, 2):
        f = a.review / f"independent/selection_{n}.jsonl"
        if not f.is_file():
            continue
        kept, gone = collections.Counter(), collections.Counter()
        seen = set()
        for line in f.read_text().splitlines():
            r = json.loads(line)
            if r["kind"] != "our_citation":
                continue
            seen.add((r["file"], r["line"], r["our_key"]))
            # a key may have moved to a neighbouring line (a sentence over two lines)
            here = set().union(
                *(now.get((r["file"], r["line"] + d), set()) for d in (-2, -1, 0, 1, 2))
            )
            (kept if r["our_key"] in here else gone)[r["verdict"]] += 1
        new = sum(
            1 for (f_, n_), keys in now.items() for k in keys if (f_, n_, k) not in seen
        )
        order = ("same_as_authors", "justified", "weak", "wrong")
        print(f"reviewer {n}: of the run's 188: "
              + "; ".join(f"{v}: {kept[v]} kept, {gone[v]} gone" for v in order)
              + f" | written now and not in the run (line by line): {new}")  # fmt: skip
    _ = was_bib


if __name__ == "__main__":
    main()
