"""Run the topic-claim benchmark. See docs/bench/README.md."""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

from citescout.bench import load_cases, render_summary, run_bench
from citescout.config import load_settings
from citescout.pipeline.run import build_deps, find_citations


async def _main(args: argparse.Namespace) -> None:
    cases = load_cases(args.cases)
    if args.dry_run:
        for c in cases:
            print(f"{c['name']}: {len(c['papers'])} papers, modes {args.modes}")
        return
    settings = load_settings(args.config).model_copy(update={"k": args.k})
    out = args.out or Path("data/bench") / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out.mkdir(parents=True, exist_ok=True)
    deps = build_deps(settings)
    try:

        async def find(text: str, mode: str):
            return await find_citations(text, deps, settings, mode=mode)

        def save(rows: list[dict]) -> None:  # after every row: survive a crash
            (out / "results.json").write_text(
                json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
            )

        rows = await run_bench(cases, args.modes, find, k=args.k, on_row=save)
    finally:
        await deps.aclose()
    save(rows)
    summary = render_summary(rows, k=args.k)
    (out / "summary.md").write_text(summary, encoding="utf-8")
    print(summary)
    print(f"wrote {out}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cases", type=Path, default=Path("tests/regression/bench"))
    p.add_argument("--modes", nargs="+", default=["pipeline", "agent"])
    p.add_argument("--config", type=Path, default=None)
    p.add_argument("--k", type=int, default=10)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--dry-run", action="store_true")
    asyncio.run(_main(p.parse_args()))


if __name__ == "__main__":
    main()
