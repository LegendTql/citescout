"""Topic-claim benchmark: case loading, recall/rank scoring, run loop, summary table."""

from __future__ import annotations

import json
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from citescout.index.db import title_key

Find = Callable[[str, str], Awaitable[list]]


def load_cases(directory: Path) -> list[dict]:
    """Load every `*.json` case in `directory`, sorted by name; adds a `name` key."""
    cases = []
    for path in sorted(Path(directory).glob("*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        case.setdefault("name", path.stem)
        cases.append(case)
    return cases


def _label(p: dict) -> str:
    return p.get("name") or p["title"]


def rank_expected(case: dict, returned_titles: list[str]) -> dict[str, int | None]:
    """1-based rank of each expected paper in `returned_titles` (None if absent)."""
    keys = [title_key(t) for t in returned_titles]
    out: dict[str, int | None] = {}
    for p in case["papers"]:
        k = title_key(p["title"])
        out[_label(p)] = keys.index(k) + 1 if k in keys else None
    return out


def recall_at(case: dict, returned_titles: list[str], k: int) -> float:
    ranks = rank_expected(case, returned_titles)
    if not ranks:
        return 0.0
    return sum(1 for r in ranks.values() if r is not None and r <= k) / len(ranks)


async def run_bench(
    cases: list[dict],
    modes: list[str],
    find: Find,
    k: int = 10,
    on_row: Callable[[list[dict]], None] | None = None,
) -> list[dict]:
    """Run each case in each mode through `find(text, mode)`; one row per pair.

    Any exception from `find` is recorded in the row's `error` (recall 0). `on_row`
    is called with all rows so far after each row."""
    rows = []
    for case in cases:
        for mode in modes:
            row = {
                "case": case["name"],
                "mode": mode,
                "recall": 0.0,
                "ranks": {},
                "returned": [],
                "tokens": 0,
                "seconds": 0.0,
                "stop": "",
                "error": None,
            }
            t0 = time.monotonic()
            try:
                results = await find(case["input"], mode)
            except Exception as e:  # noqa: BLE001 - one failed row must not abort a paid run
                row["error"] = f"{type(e).__name__}: {e}"
            else:
                titles = [r.paper.title for res in results for r in res.recommendations]
                titles = titles[:k]
                row["returned"] = titles
                row["ranks"] = rank_expected(case, titles)
                row["recall"] = recall_at(case, titles, k)
                row["tokens"] = sum(res.trace.llm_tokens for res in results)
                row["stop"] = "; ".join(
                    res.trace.stop_reason for res in results if res.trace.stop_reason
                )
            row["seconds"] = time.monotonic() - t0
            rows.append(row)
            if on_row is not None:
                on_row(rows)
    return rows


def render_summary(rows: list[dict], k: int = 10) -> str:
    lines = [
        f"| case | mode | recall@{k} | ranks | tokens | seconds | stop reason |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        ranks = ", ".join(
            f"{n}:{v if v is not None else '-'}" for n, v in r["ranks"].items()
        )
        stop = f"ERROR {r['error']}" if r["error"] else r["stop"]
        stop = stop.replace("|", "\\|")
        lines.append(
            f"| {r['case']} | {r['mode']} | {r['recall']:.2f} | {ranks} "
            f"| {r['tokens']} | {r['seconds']:.1f} | {stop} |"
        )
    return "\n".join(lines) + "\n"
