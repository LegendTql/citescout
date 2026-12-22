"""Build a neutral pack for independent reviewers of one whole-paper result.

    python scripts/eval/review_pack.py <original> <written> <out> [--index papers.sqlite]

<original>: the authors' untouched LaTeX folder. <written>: the test copy after
`citescout cite` (its sections, its .bib, ground_truth.json, .citescout/result.json).
<out> gets: both versions of the section files and the .bib files, `works.json` (every
cite key of either side with title, authors, venue, year and the start of the
abstract) and `lines.jsonl` (one row per source line of live text where either side
cites: both lines and both key lists). No judgement of ours is in it: reviewers judge.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sqlite3
from pathlib import Path

CITE = re.compile(r"\\cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{([^}]*)\}")
ENTRY = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,(.*?)(?=\n@|\Z)", re.DOTALL)
ABSTRACT_CHARS = 700


def live(line: str) -> str:
    m = re.search(r"(?<!\\)%", line)
    return line if not m else line[: m.start()]


def keys(line: str) -> list[str]:
    return [
        k.strip()
        for m in CITE.finditer(live(line))
        for k in m.group(1).split(",")
        if k.strip()
    ]


def bib(path: Path) -> dict[str, dict]:
    out = {}
    for m in ENTRY.finditer(path.read_text(errors="replace")):
        f = {"type": m.group(1).lower()}
        for name in (
            "title",
            "author",
            "year",
            "booktitle",
            "journal",
            "howpublished",
            "url",
            "note",
        ):
            x = re.search(
                rf"\b{name}\s*=\s*[{{\"](.*?)[}}\"]\s*,?\s*(?:\n|$)",
                m.group(3),
                re.DOTALL,
            )
            if x:
                f[name] = re.sub(r"[{}\s]+", " ", x.group(1)).strip()
        out[m.group(2)] = f
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("original", type=Path)
    ap.add_argument("written", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--index", type=Path, default=Path("data/index/papers.sqlite"))
    a = ap.parse_args()
    out = a.out
    for side, root in (("orig", a.original), ("ours", a.written)):
        (out / side).mkdir(parents=True, exist_ok=True)
        shutil.copytree(root / "sections", out / side / "sections", dirs_exist_ok=True)
        for b in root.glob("*.bib"):
            shutil.copy(b, out / side / b.name)
    ob = {k: v for b in a.original.glob("*.bib") for k, v in bib(b).items()}
    nb = {k: v for b in a.written.glob("*.bib") for k, v in bib(b).items()}
    gold = json.loads((a.written / "ground_truth.json").read_text())
    res = json.loads((a.written / ".citescout/result.json").read_text())
    node = {k: w.get("node") for k, w in gold["works"].items()}
    node.update({i["key"]: i.get("node") for i in res["inserted"] if i.get("node")})
    url = {i["key"]: i.get("url") for i in res["inserted"] if i.get("url")}
    db = (
        sqlite3.connect(f"file:{a.index}?mode=ro", uri=True)
        if a.index.is_file()
        else None
    )

    def from_index(n: str | None) -> dict:
        if db is None or not n or not n.startswith("p:"):
            return {}
        r = db.execute(
            "SELECT title, authors, venue_abbr, year, abstract FROM papers WHERE id = ?",
            (int(n[2:]),),
        ).fetchone()
        if r is None:
            return {}
        authors = json.loads(r[1]) if r[1] else []
        return {
            "title": r[0], "authors": authors[:6] + (["..."] if len(authors) > 6 else []),
            "venue": r[2], "year": r[3], "abstract": (r[4] or "")[:ABSTRACT_CHARS],
        }  # fmt: skip

    works = {"authors_keys": {}, "our_keys": {}}
    for side, table in (("authors_keys", ob), ("our_keys", nb)):
        for k, f in table.items():
            info = {
                "bib": f,
                **({"index": x} if (x := from_index(node.get(k))) else {}),
            }
            if k in url:
                info["url"] = url[k]
            works[side][k] = info
    (out / "works.json").write_text(json.dumps(works, indent=1, ensure_ascii=False))

    rows = []
    for f in sorted((a.original / "sections").glob("*.tex")):
        g = a.written / "sections" / f.name
        if not g.is_file():
            continue
        x, y = f.read_text().split("\n"), g.read_text().split("\n")
        for n, (lo, ln) in enumerate(zip(x, y, strict=False), 1):
            ko, kn = keys(lo), keys(ln)
            if ko or kn:
                rows.append(
                    {"file": f.name, "line": n, "authors_line": live(lo).strip(),
                     "our_line": live(ln).strip(), "authors_keys": ko, "our_keys": kn}
                )  # fmt: skip
    with open(out / "lines.jsonl", "w") as fh:
        fh.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    print(
        f"{out}: {len(rows)} lines with citations; {len(ob)} authors' entries, {len(nb)} ours"
    )


if __name__ == "__main__":
    main()
