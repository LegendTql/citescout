"""Blind labels for the citations CiteScout wrote: right, too much or wrong.

    python scripts/eval/label_pack.py pack <labels.json> <out-dir> <run-dir> [<run-dir> ...]
    python scripts/eval/label_pack.py merge <labels.json> <answers.json> [...]
    python scripts/eval/label_pack.py count <labels.json> <run-dir>

A run dir is a test copy after `citescout cite` and `eval cite-score` (its sections,
its .bib, `.citescout/result.json` and `.citescout/cite-score.json`).

`pack` writes the citations of the runs that have no label yet as batches
(`batch-NN.json`) for independent reviewers. An item is one (sentence, work): the same
citation written by two engine versions is one item, labelled once. A reviewer sees
the sentence, its paragraph without any citation, where the bracket stands, and the
work (title, authors, year, venue, abstract or address); not which run or version
wrote it, not the engine's reason or quote, not the score against the authors.

A reviewer answers `{"<id>": {"label": "right|too_much|wrong|unsure", "note": "..."}}`;
`merge` adds the answers to `labels.json` (the first label of an item stays). `count`
gives the labels of one run, split by the engine's group (certain, tool page, likely)
and by whether the authors cite that work there (their choices are a check on the
reviewers: they should be "right").
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_pack import ABSTRACT_CHARS, bib

CITE_CMD = re.compile(r"~?\\cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{[^}]*\}")
BATCH = 40
AUTHORS_CHOICE = ("author", "author_other_place")


def fold(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def item_id(paper: str, sentence: str, title: str, url: str) -> str:
    work = fold(url) if url else fold(title)
    raw = "|".join([paper, fold(CITE_CMD.sub("", sentence)), work])
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def paragraph(lines: list[str], line: int) -> str:
    """The paragraph around a 1-based line, without comments or citations."""
    i = j = line - 1
    while i > 0 and lines[i - 1].strip():
        i -= 1
    while j + 1 < len(lines) and lines[j + 1].strip():
        j += 1
    text = " ".join(re.sub(r"(?<!\\)%.*", "", ln).strip() for ln in lines[i : j + 1])
    return re.sub(r"\s+", " ", CITE_CMD.sub("", text)).strip()[:2500]


def abstract(db: sqlite3.Connection | None, title: str, node) -> str:
    if db is None:
        return ""
    row = None
    if isinstance(node, str) and node.startswith("p:") and node[2:].isdigit():
        row = db.execute(
            "select abstract from papers where id=?", (int(node[2:]),)
        ).fetchone()
    if (row is None or not row[0]) and title:
        row = db.execute(
            "select abstract from papers where norm_title=? and abstract is not null "
            "limit 1",
            (fold(title).replace(" ", ""),),
        ).fetchone()
    return ((row or [""])[0] or "")[:ABSTRACT_CHARS]


def run_items(run: Path, db: sqlite3.Connection | None) -> list[dict]:
    """Every citation the run wrote, with what a reviewer sees and what we count."""
    res = json.loads((run / ".citescout" / "result.json").read_text())
    score = json.loads((run / ".citescout" / "cite-score.json").read_text())
    paper = json.loads((run / "ground_truth.json").read_text())["title"]
    bib_path = run / res["bib_file"] if res.get("bib_file") else None
    entries = bib(bib_path) if bib_path and bib_path.exists() else {}
    kind = {(c["file"], c["line"], c["key"]): c["kind"] for c in score["citations"]}
    texts: dict[str, list[str]] = {}
    out = []
    for ins in res["inserted"]:
        f = ins["file"]
        if f not in texts:
            texts[f] = (run / f).read_text(errors="replace").splitlines()
        e = entries.get(ins["key"], {})
        out.append(
            {
                "id": item_id(paper, ins["sentence"], ins["title"], ins.get("url", "")),
                "paper": paper,
                "section": Path(f).stem,
                "paragraph": paragraph(texts[f], ins["line"]),
                "sentence": CITE_CMD.sub("", ins["sentence"]),
                "bracket_after": ins["anchor"],
                "work": {
                    "title": ins["title"],
                    "authors": e.get("author", ""),
                    "year": e.get("year", ""),
                    "venue": e.get("booktitle")
                    or e.get("journal")
                    or e.get("howpublished", ""),
                    "url": ins.get("url") or e.get("url", ""),
                    "abstract": abstract(db, ins["title"], ins.get("node")),
                },
                "_group": ins["reason"],
                "_kind": kind.get((f, ins["line"], ins["key"]), "unknown"),
            }
        )
    return out


def public(it: dict) -> dict:
    return {k: v for k, v in it.items() if not k.startswith("_")}


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pack")
    p.add_argument("labels", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("runs", type=Path, nargs="+")
    p.add_argument("--index", type=Path, default=Path("data/index/papers.sqlite"))
    m = sub.add_parser("merge")
    m.add_argument("labels", type=Path)
    m.add_argument("answers", type=Path, nargs="+")
    c = sub.add_parser("count")
    c.add_argument("labels", type=Path)
    c.add_argument("run", type=Path)
    c.add_argument("--index", type=Path, default=Path("data/index/papers.sqlite"))
    a = ap.parse_args()

    labels = json.loads(a.labels.read_text()) if a.labels.exists() else {}
    if a.cmd == "merge":
        added = 0
        for path in a.answers:
            for k, v in json.loads(path.read_text()).items():
                if k not in labels and v.get("label") in (
                    "right",
                    "too_much",
                    "wrong",
                    "unsure",
                ):
                    labels[k] = v
                    added += 1
        a.labels.write_text(json.dumps(labels, indent=1, sort_keys=True))
        print(f"{added} labels added; {len(labels)} in {a.labels}")
        return

    db = sqlite3.connect(f"file:{a.index}?mode=ro", uri=True) if a.index else None
    if a.cmd == "pack":
        todo: dict[str, dict] = {}
        for run in a.runs:
            for it in run_items(run, db):
                if it["id"] not in labels:
                    todo.setdefault(it["id"], public(it))
        items = list(todo.values())
        random.Random(0).shuffle(items)  # no order of run, file or version
        a.out.mkdir(parents=True, exist_ok=True)
        for n in range(0, len(items), BATCH):
            path = a.out / f"batch-{n // BATCH + 1:02d}.json"
            path.write_text(json.dumps(items[n : n + BATCH], indent=1))
        print(f"{len(items)} citations to label in {-(-len(items) // BATCH)} batches")
        return

    items = run_items(a.run, db)
    table: dict[tuple[str, str], Counter] = {}
    for it in items:
        lab = labels.get(it["id"], {}).get("label", "not labelled")
        side = "authors' choice" if it["_kind"] in AUTHORS_CHOICE else "other"
        for key in ((it["_group"], side), ("all", side), ("all", "all")):
            table.setdefault(key, Counter())[lab] += 1
    cols = ["right", "too_much", "wrong", "unsure", "not labelled"]
    print("| group | which | " + " | ".join(cols) + " |")
    print("|---|---|" + "---|" * len(cols))
    for (g, side), cnt in sorted(table.items()):
        print(f"| {g} | {side} | " + " | ".join(str(cnt[x]) for x in cols) + " |")
    wrong = [it for it in items if labels.get(it["id"], {}).get("label") == "wrong"]
    for it in wrong:
        note = labels[it["id"]].get("note", "")
        print(
            f"wrong ({it['_group']}): {it['section']}: after {it['bracket_after']!r}: "
            f"{it['work']['title'][:70]} | {note[:160]}"
        )


if __name__ == "__main__":
    main()
