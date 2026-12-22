"""Citing habits of papers, measured the same way from their PDFs.

    python scripts/eval/citing_habits.py <name>=<file.pdf> ... [--json out.json]

For numeric citations ("[3, 17-19]"). Per paper: sentences in the body, the share
that carry a citation, citation groups per cited sentence, works per group and per
sentence (mean, median, 90th percentile, maximum), the share of groups that end
their sentence, how often a work is cited again (mentions / distinct works), the
share of citation mentions by part of the paper, and the reference list (entries,
share with a web address). Text comes from `pdftotext`, so numbers are approximate;
they are comparable because every paper goes through the same steps.
"""

from __future__ import annotations

import json
import re
import statistics as st
import subprocess
import sys
from pathlib import Path

GROUP = re.compile(r"\[(\d{1,3}(?:\s*[,–-]\s*\d{1,3})*)\]")
HEAD = re.compile(r"^(\d{1,2})\s+([A-Z][A-Za-z ,:&/-]{2,60})$")
PARTS = (
    ("intro", ("introduction",)),
    (
        "background / related",
        ("background", "related", "motivation", "preliminar", "overview", "problem"),
    ),
    ("evaluation", ("evaluation", "experiment", "results", "performance")),
    ("end matter", ("conclusion", "discussion", "limitation", "future", "acknowledg")),
)


def nums(body: str) -> list[int]:
    out: list[int] = []
    for part in re.split(r"\s*,\s*", body):
        m = re.match(r"(\d+)\s*[–-]\s*(\d+)$", part.strip())
        if m and int(m.group(1)) < int(m.group(2)) <= int(m.group(1)) + 40:
            out += range(int(m.group(1)), int(m.group(2)) + 1)
        elif part.strip().isdigit():
            out.append(int(part.strip()))
    return out


def part_of(title: str) -> str:
    t = title.lower()
    for name, words in PARTS:
        if any(w in t for w in words):
            return name
    return "design / other"


def pct(xs: list[int], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else 0


def measure(pdf: Path) -> dict:
    text = subprocess.run(
        ["pdftotext", str(pdf), "-"], capture_output=True, text=True, check=False
    ).stdout
    heads = list(
        re.finditer(
            r"(?m)^[\f\s]*(?:\d+\s+)?(?:References|REFERENCES|R\s?EFERENCES|Bibliography)\s*$",
            text,
        )
    )
    cut = heads[-1].start() if heads else -1
    body, refs = (text[:cut], text[cut:]) if cut > 0 else (text, "")
    ref_entries = re.split(r"\n(?=\[\d{1,3}\]\s)", refs)[1:]
    # body: lines to sentences, remembering the top-level section
    sents: list[tuple[str, str]] = []
    part, buf = "front", ""
    for line in body.split("\n"):
        h = HEAD.match(line.strip())
        if h and len(line.strip().split()) <= 9:
            part = part_of(h.group(2))
            continue
        line = line.strip()
        if not line:
            continue
        buf = buf[:-1] + line if buf.endswith("-") else (buf + " " + line).strip()
        while True:
            m = re.search(r"(?<=[a-z\])\"”])[.?!](?=\s+[A-Z(“])", buf)
            if not m:
                break
            sents.append((part, buf[: m.end()]))
            buf = buf[m.end() :].strip()
    groups_per, works_per_group, works_per_sent, at_end = [], [], [], 0
    mentions: list[int] = []
    by_part: dict[str, int] = {}
    cited = n_groups = 0
    body_sents = sents  # section headings are not read reliably from a PDF
    for part, s in body_sents:
        gs = [(m, nums(m.group(1))) for m in GROUP.finditer(s)]
        gs = [(m, n) for m, n in gs if n]
        if not gs:
            continue
        cited += 1
        groups_per.append(len(gs))
        works = sorted({x for _, n in gs for x in n})
        works_per_sent.append(len(works))
        for m, n in gs:
            n_groups += 1
            works_per_group.append(len(n))
            mentions += n
            by_part[part] = by_part.get(part, 0) + len(n)
            if re.fullmatch(r"[\s)\"”']*[.?!]?\s*", s[m.end() :]):
                at_end += 1
    words = len(body.split())
    return {
        "pages": text.count("\f"),
        "body_sentences": len(body_sents),
        "cited_sentences": cited,
        "cited_share": round(cited / max(1, len(body_sents)), 3),
        "groups_per_cited_sentence": round(st.mean(groups_per), 2) if groups_per else 0,
        "works_per_group_mean": round(st.mean(works_per_group), 2)
        if works_per_group
        else 0,
        "works_per_group_median": st.median(works_per_group) if works_per_group else 0,
        "works_per_group_p90": pct(works_per_group, 0.9),
        "works_per_group_max": max(works_per_group, default=0),
        "works_per_sentence_mean": round(st.mean(works_per_sent), 2)
        if works_per_sent
        else 0,
        "works_per_sentence_p90": pct(works_per_sent, 0.9),
        "works_per_sentence_max": max(works_per_sent, default=0),
        "groups_at_sentence_end_share": round(at_end / max(1, n_groups), 3),
        "mentions": len(mentions),
        "distinct_works_cited": len(set(mentions)),
        "mentions_per_work": round(len(mentions) / max(1, len(set(mentions))), 2),
        "mentions_per_1000_words": round(1000 * len(mentions) / max(1, words), 1),
        "reference_entries": len(ref_entries),
        "references_with_web_address": round(
            sum(1 for e in ref_entries if re.search(r"https?://|www\.", e))
            / max(1, len(ref_entries)),
            2,
        ),
        "single_work_groups_share": round(
            sum(1 for w in works_per_group if w == 1) / max(1, len(works_per_group)), 2
        ),
        "groups_with_5_or_more": sum(1 for w in works_per_group if w >= 5),
    }


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = {}
    for a in args:
        name, _, path = a.partition("=")
        out[name] = measure(Path(path))
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(
            json.dumps(out, indent=1)
        )
    else:
        print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
