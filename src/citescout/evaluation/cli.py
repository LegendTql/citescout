"""`citescout eval ...`: evaluation dataset building and runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from citescout.config import load_settings
from citescout.evaluation.items import save_items
from citescout.evaluation.papers import build_paper_items

eval_app = typer.Typer(add_completion=False, help="Evaluate CiteScout.")


@eval_app.command("build-papers")
def build_papers(
    venues: Annotated[list[str], typer.Option("--venues", help="Venue (repeatable).")],
    years: Annotated[
        tuple[int, int], typer.Option("--years", help="First and last year.")
    ] = (2022, 2026),
    n: Annotated[int, typer.Option("--n", min=1, help="Number of papers.")] = 60,
    out: Annotated[Path, typer.Option("--out")] = Path("data/eval/papers.jsonl"),
    seed: Annotated[int, typer.Option("--seed")] = 13,
    min_truth: Annotated[int, typer.Option("--min-truth")] = 10,
    config: Annotated[Path | None, typer.Option("--config")] = None,
) -> None:
    """Build paper-level items (title + abstract -> reference list) from the index."""
    from citescout.index.search import open_readonly  # needs the index extra

    settings = load_settings(config)
    if not settings.index.path.is_file():
        typer.echo(f"error: no index at {settings.index.path}", err=True)
        raise typer.Exit(2)
    db = open_readonly(settings.index.path)
    try:
        items = build_paper_items(
            db,
            venues=venues,
            years=years,
            n=n,
            seed=seed,
            heldout_after=settings.eval.heldout_after,
            min_truth=min_truth,
        )
    finally:
        db.close()
    save_items(items, out)
    held = sum(i.split == "heldout" for i in items)
    typer.echo(f"wrote {len(items)} items ({held} heldout) to {out}")


@eval_app.command("build-sentences")
def build_sentences(
    venues: Annotated[list[str], typer.Option("--venues", help="Venue (repeatable).")],
    years: Annotated[
        tuple[int, int], typer.Option("--years", help="First and last year.")
    ] = (2022, 2026),
    papers: Annotated[int, typer.Option("--papers", min=1, help="Source papers.")] = 40,
    per_paper: Annotated[int, typer.Option("--per-paper", min=1)] = 10,
    out: Annotated[Path, typer.Option("--out")] = Path("data/eval/sentences.jsonl"),
    cache: Annotated[Path, typer.Option("--cache")] = Path("data/eval/arxiv-src"),
    seed: Annotated[int, typer.Option("--seed")] = 13,
    config: Annotated[Path | None, typer.Option("--config")] = None,
) -> None:
    """Build sentence-level items from the arXiv LaTeX sources of indexed papers."""
    import asyncio
    import time

    import httpx

    from citescout.evaluation.sentences import (
        build_sentence_items,
        cache_path,
        fetch_source,
        select_arxiv_papers,
    )
    from citescout.index.search import open_readonly  # needs the index extra

    settings = load_settings(config)
    if not settings.index.path.is_file():
        typer.echo(f"error: no index at {settings.index.path}", err=True)
        raise typer.Exit(2)
    db = open_readonly(settings.index.path)
    try:
        rows = select_arxiv_papers(
            db,
            venues=venues,
            years=years,
            n=papers,
            seed=seed,
            heldout_after=settings.eval.heldout_after,
        )

        async def download() -> dict[int, dict[str, str]]:
            ua = "citescout/0.1 (evaluation dataset builder)"
            if settings.contact_email:
                ua = f"citescout/0.1 (mailto:{settings.contact_email})"
            sources: dict[int, dict[str, str]] = {}
            last = 0.0
            async with httpx.AsyncClient(
                timeout=60.0, follow_redirects=True, headers={"User-Agent": ua}
            ) as client:
                for r in rows:
                    cached = (
                        cache_path(r["arxiv_id"], cache).exists()
                        or cache_path(r["arxiv_id"], cache).with_suffix(".404").exists()
                    )
                    if not cached:
                        wait = last + 3.0 - time.monotonic()
                        if wait > 0:
                            await asyncio.sleep(wait)
                    try:
                        files = await fetch_source(r["arxiv_id"], client, cache)
                    except httpx.HTTPError as e:
                        typer.echo(
                            f"skip {r['arxiv_id']}: {type(e).__name__}", err=True
                        )
                        files = None
                    if not cached:
                        last = time.monotonic()
                    if files:
                        sources[r["id"]] = files
            return sources

        sources = asyncio.run(download())
        items = build_sentence_items(
            db,
            sources,
            heldout_after=settings.eval.heldout_after,
            per_paper=per_paper,
            seed=seed,
        )
    finally:
        db.close()
    save_items(items, out)
    held = sum(i.split == "heldout" for i in items)
    typer.echo(
        f"wrote {len(items)} items ({held} heldout) from {len(sources)}/{len(rows)}"
        f" papers to {out}"
    )


@eval_app.command("build-topics")
def build_topics(
    cases: Annotated[
        Path, typer.Option("--cases", help="Dir of benchmark case *.json files.")
    ] = Path("tests/regression/bench"),
    out: Annotated[Path, typer.Option("--out")] = Path("data/eval/topics.jsonl"),
) -> None:
    """Topic items from the regression benchmark cases (truth by title key)."""
    from citescout.bench import load_cases
    from citescout.evaluation.items import topic_items_from_bench

    found = load_cases(cases) if cases.is_dir() else []
    if not found:
        typer.echo(f"error: no *.json cases in {cases}", err=True)
        raise typer.Exit(2)
    items = topic_items_from_bench(found)
    save_items(items, out)
    typer.echo(f"wrote {len(items)} topic items to {out}")


@eval_app.command("build-titles")
def build_titles_cmd(
    dblp: Annotated[
        Path, typer.Option("--dblp", help="dblp.xml.gz (dblp.dtd beside it).")
    ] = Path("data/dblp/dblp.xml.gz"),
    arxiv_parts: Annotated[
        Path | None,
        typer.Option("--arxiv-parts", help="Dir of arXiv harvest part_*.jsonl.gz."),
    ] = None,
    out: Annotated[Path, typer.Option("--out")] = Path("data/index/titles.sqlite"),
) -> None:
    """Build the local title table used by the L0 baseline and the audit."""
    from citescout.evaluation.titles import build_titles

    if not dblp.is_file() or not (dblp.parent / "dblp.dtd").is_file():
        typer.echo(f"error: need {dblp} and dblp.dtd beside it", err=True)
        raise typer.Exit(2)
    if arxiv_parts is not None and not arxiv_parts.is_dir():
        typer.echo(f"error: no directory {arxiv_parts}", err=True)
        raise typer.Exit(2)
    counts = build_titles(out, dblp, arxiv_parts, progress=typer.echo)
    read = ", ".join(f"{k} {v:,}" for k, v in counts.items() if k != "titles")
    typer.echo(f"{counts['titles']:,} titles in {out} (records read: {read})")


@eval_app.command("run")
def run(
    configs: Annotated[
        list[str], typer.Option("--configs", help="Preset name (repeatable).")
    ],
    limit: Annotated[
        int, typer.Option("--limit", min=1, help="Items per dataset run.")
    ],
    dataset: Annotated[Path, typer.Option("--dataset")] = Path(
        "data/eval/sentences.jsonl"
    ),
    out: Annotated[Path, typer.Option("--out")] = Path("data/eval/run"),
    concurrency: Annotated[int, typer.Option("--concurrency", min=1)] = 4,
    retry_errors: Annotated[
        bool, typer.Option("--retry-errors", help="Re-run pairs that ended in error.")
    ] = False,
    seed: Annotated[
        int, typer.Option("--seed", help="Item sampling seed (with --limit).")
    ] = 13,
    use_llm_cache: Annotated[
        bool,
        typer.Option(
            "--use-llm-cache",
            help="Reuse cached LLM responses (cheaper reruns, but cached calls count "
            "0 tokens and ~0 s, so cost/latency columns are wrong).",
        ),
    ] = False,
    config: Annotated[Path | None, typer.Option("--config")] = None,
) -> None:
    """Run each (config, item) pair through the search engine; resumable.

    Items: each split shuffled with --seed, splits interleaved (seen, heldout, ...),
    the first --limit taken. Finished pairs are skipped, error rows too unless
    --retry-errors is given. The LLM response cache is off unless --use-llm-cache.
    Each invocation is recorded in <out>/run.json.
    """
    import asyncio

    from citescout.evaluation import runner as R
    from citescout.evaluation.items import load_items
    from citescout.pipeline import run as pipeline_run

    unknown = [c for c in configs if c not in R.PRESETS]
    if unknown:
        typer.echo(
            f"error: unknown config(s) {unknown}; known: {list(R.PRESETS)}", err=True
        )
        raise typer.Exit(2)
    if not dataset.is_file():
        typer.echo(f"error: no dataset at {dataset}", err=True)
        raise typer.Exit(2)
    settings = load_settings(config)
    if not use_llm_cache:
        settings = settings.model_copy(update={"llm_cache": False})
    titles_path = settings.eval.titles_path
    if R.LLM_ONLY in configs and not titles_path.is_file():
        typer.echo(
            f"warning: no title table at {titles_path} (citescout eval build-titles);"
            " L0 checks use the index and Crossref only",
            err=True,
        )
    needs_index = [
        c for c in configs if R.PRESETS[c][0] in ("llm", "pipeline", "agent")
    ]
    if needs_index and not settings.index.path.is_file():
        typer.echo(
            f"error: no index at {settings.index.path} (needed by {needs_index})",
            err=True,
        )
        raise typer.Exit(2)
    every = load_items(dataset)
    items = R.select_items(every, limit, seed)
    by_split = {s: sum(i.split == s for i in items) for s in R.SPLIT_ORDER}
    split_text = ", ".join(f"{s} {n}" for s, n in by_split.items() if n)
    typer.echo(
        f"{len(items)} of {len(every)} items ({split_text}; seed {seed}) x "
        f"{len(configs)} configs = {len(items) * len(configs)} runs"
        f"; LLM cache {'on' if settings.llm_cache else 'off'}"
    )
    R.append_run_meta(
        out,
        R.run_metadata(
            settings,
            configs=configs,
            seed=seed,
            limit=limit,
            datasets=[
                {
                    "path": str(dataset),
                    "bytes": dataset.stat().st_size,
                    "items": len(every),
                    "selected": len(items),
                }
            ],
        ),
    )

    def warn(msg: str) -> None:
        typer.echo(f"warning: {msg}", err=True)

    async def go() -> int:
        deps = pipeline_run.build_deps(settings)
        fab_db = titles_db = None
        try:
            llm_only = None
            if R.LLM_ONLY in configs:
                from citescout.evaluation.fabrication import make_llm_only_find
                from citescout.evaluation.titles import open_titles
                from citescout.index.search import open_readonly

                fab_db = open_readonly(settings.index.path)
                titles_db = open_titles(titles_path)

                async def lookup(title: str):
                    return await deps.crossref.search_title(title, limit=3)

                llm_only = make_llm_only_find(
                    deps.judge_llm, fab_db, lookup, titles=titles_db
                )
            rows = await R.run_eval(
                items,
                configs,
                R.make_find(settings, deps, llm_only),
                out,
                concurrency,
                retry_errors,
                warn=warn,
            )
        finally:
            for db in (fab_db, titles_db):
                if db is not None:
                    db.close()
            await deps.aclose()
        ids = {i.id for i in items}
        return sum(1 for r in rows if r.error and r.item_id in ids)

    errors = asyncio.run(go())
    typer.echo(f"results in {out / 'results.jsonl'} ({errors} error rows)")
    if errors and not retry_errors:
        typer.echo("hint: rerun with --retry-errors to retry the error rows")


DEFAULT_DATASETS = [Path("data/eval/sentences.jsonl")]


def _load_datasets(paths: list[Path], rows) -> list:
    """Items of every --dataset; warns about result rows matching none of them."""
    from citescout.evaluation.items import load_items
    from citescout.evaluation.report import unmatched_count

    missing = [p for p in paths if not p.is_file()]
    if missing:
        typer.echo(f"error: no dataset at {', '.join(map(str, missing))}", err=True)
        raise typer.Exit(2)
    items = [i for p in paths for i in load_items(p)]
    bad = unmatched_count(rows, items)
    if bad:
        typer.echo(
            f"warning: {bad} result rows had no matching item in the datasets "
            "(missing --dataset?)",
            err=True,
        )
    return items


@eval_app.command("judge")
def judge(
    out: Annotated[
        Path, typer.Option("--out", help="Run dir with results.jsonl.")
    ] = Path("data/eval/run"),
    dataset: Annotated[
        list[Path], typer.Option("--dataset", help="Items file (repeatable).")
    ] = DEFAULT_DATASETS,
    config: Annotated[Path | None, typer.Option("--config")] = None,
) -> None:
    """Label non-hit recommendations with the independent judge; resumable."""
    import asyncio

    from citescout.evaluation.judge import coverage, judge_rows
    from citescout.evaluation.runner import _load_done
    from citescout.index.search import open_readonly
    from citescout.pipeline import run as pipeline_run

    settings = load_settings(config)
    rows = _load_done(out / "results.jsonl")
    items = _load_datasets(dataset, rows)
    ids = {(i.id, i.kind) for i in items}
    rows = [r for r in rows if (r.item_id, r.kind) in ids]
    db = open_readonly(settings.index.path)

    async def go():
        deps = pipeline_run.build_deps(settings)
        try:
            return await judge_rows(
                rows,
                items,
                db,
                deps.judge_llm,
                settings.eval.judge_concurrency,
                out,
            )
        finally:
            await deps.aclose()

    try:
        labels = asyncio.run(go())
    finally:
        db.close()
    counts = {k: sum(v == k for v in labels.values()) for k in ("yes", "partial", "no")}
    typer.echo(f"{len(labels)} judged pairs {counts}; cache {out / 'judge.jsonl'}")
    pairs = {(r.item_id, key) for r in rows if not r.error for key in _need_keys(r)}
    missing = sum(p not in labels for p in pairs)
    have, need = coverage(rows, labels)
    if missing:
        typer.echo(
            f"{missing} pairs not labelled; rerun to retry "
            f"(coverage {have}/{need} recommendations)"
        )


def _need_keys(row) -> list[str]:
    from citescout.evaluation.judge import _top_non_hits, needs_label, rec_key

    return [rec_key(r) for r in _top_non_hits(row) if needs_label(r)]


@eval_app.command("label-sheet")
def label_sheet(
    out: Annotated[Path, typer.Option("--out", help="Run dir.")] = Path(
        "data/eval/run"
    ),
    dataset: Annotated[
        list[Path], typer.Option("--dataset", help="Items file (repeatable).")
    ] = DEFAULT_DATASETS,
    n: Annotated[int, typer.Option("--n", min=1)] = 100,
    seed: Annotated[int, typer.Option("--seed")] = 13,
    sheet: Annotated[Path | None, typer.Option("--sheet")] = None,
    config: Annotated[Path | None, typer.Option("--config")] = None,
) -> None:
    """Write the blind labelling CSV (fill human_label with yes/partial/no)."""
    from citescout.evaluation.judge import _load_cache, export_label_sheet
    from citescout.evaluation.runner import _load_done
    from citescout.index.search import open_readonly

    settings = load_settings(config)
    rows = _load_done(out / "results.jsonl")
    items = _load_datasets(dataset, rows)
    labels = {k: d["label"] for k, d in _load_cache(out / "judge.jsonl").items()}
    db = open_readonly(settings.index.path)
    path = sheet or out / "label_sheet.csv"
    try:
        count = export_label_sheet(
            labels, items, rows, n=n, seed=seed, path=path, db=db
        )
    finally:
        db.close()
    typer.echo(f"wrote {count} rows to {path} (answer key: labels_key.json beside it)")


@eval_app.command("kappa")
def kappa(
    sheet: Annotated[Path, typer.Option("--sheet")] = Path(
        "data/eval/run/label_sheet.csv"
    ),
    key: Annotated[Path | None, typer.Option("--key")] = None,
) -> None:
    """Cohen's kappa between the filled sheet and the judge."""
    from citescout.evaluation.judge import kappa_report

    rep = kappa_report(sheet, key or sheet.parent / "labels_key.json")
    (sheet.parent / "kappa.json").write_text(json.dumps(rep), encoding="utf-8")
    for k, v in rep.items():
        typer.echo(f"{k}: {v:.3f}" if isinstance(v, float) else f"{k}: {v}")


@eval_app.command("report")
def report(
    run_dir: Annotated[Path, typer.Option("--run", help="Run dir with results.jsonl.")],
    dataset: Annotated[
        list[Path], typer.Option("--dataset", help="Items file (repeatable).")
    ],
    no_audit: Annotated[
        bool, typer.Option("--no-audit", help="Skip the fabrication audit.")
    ] = False,
    kappa_path: Annotated[
        Path | None,
        typer.Option("--kappa", help="kappa.json (default <run>/kappa.json)."),
    ] = None,
    config: Annotated[Path | None, typer.Option("--config")] = None,
) -> None:
    """Write <run>/report.md: one comparison table per item kind."""
    import asyncio

    from citescout.evaluation.fabrication import audit_rows, stored_l0_counts
    from citescout.evaluation.items import load_items
    from citescout.evaluation.judge import _load_cache
    from citescout.evaluation.report import render_report
    from citescout.evaluation.runner import _load_done, load_run_meta

    settings = load_settings(config)
    if not (run_dir / "results.jsonl").exists():
        typer.echo(f"error: no results.jsonl in {run_dir}", err=True)
        raise typer.Exit(2)
    items = [i for d in dataset for i in load_items(d)]
    rows = _load_done(run_dir / "results.jsonl")
    labels: dict | None = {
        k: d["label"] for k, d in _load_cache(run_dir / "judge.jsonl").items()
    }
    labels = labels or None
    from citescout.evaluation.report import unmatched_count

    bad = unmatched_count(rows, items)
    if bad:
        typer.echo(
            f"{bad} result rows had no matching item in the datasets "
            "(missing --dataset?)",
            err=True,
        )
    kappa_path = kappa_path or run_dir / "kappa.json"
    kappa = json.loads(kappa_path.read_text("utf-8")) if kappa_path.exists() else None

    fabricated: dict = stored_l0_counts(rows)
    note = "skipped (--no-audit); L0 shows the verdicts stored at run time."
    if not no_audit:
        from citescout.evaluation.titles import open_titles
        from citescout.index.search import open_readonly
        from citescout.pipeline.run import build_deps

        db = open_readonly(settings.index.path)
        titles_db = open_titles(settings.eval.titles_path)
        chain = "local index" + (
            " plus the DBLP/arXiv title table" if titles_db is not None else ""
        )

        async def go() -> tuple[dict, str]:
            try:
                deps = build_deps(settings)
            except Exception:  # noqa: BLE001 - audit falls back to the index only
                deps = None
            if deps is None or getattr(deps, "crossref", None) is None:

                async def lookup(title: str):
                    raise RuntimeError("no outside lookup")

                text = (
                    f"{chain} only (Crossref lookup unavailable); titles missing "
                    "there are reported as unverified, not fabricated."
                )
            else:

                async def lookup(title: str):
                    return await deps.crossref.search_title(title, limit=3)

                text = f"{chain}, then Crossref title search."
            try:
                return await audit_rows(rows, db, lookup, titles=titles_db), text
            finally:
                if deps is not None:
                    await deps.aclose()

        try:
            fabricated, note = asyncio.run(go())
        finally:
            db.close()
            if titles_db is not None:
                titles_db.close()

    md = render_report(
        rows,
        items,
        labels,
        fabricated,
        settings.eval,
        audit_note=note,
        kappa=kappa,
        meta=load_run_meta(run_dir / "run.json"),
    )
    (run_dir / "report.md").write_text(md, encoding="utf-8")
    typer.echo(md)


@eval_app.command("slots-build")
def slots_build(
    extraction: Annotated[
        list[Path],
        typer.Option("--extraction", help="Extraction directory (repeatable)."),
    ],
    meta: Annotated[
        Path,
        typer.Option(
            "--meta",
            "--papers-meta",
            help='JSON {stem: {"title", "date", "doi"?, "arxiv_id"?, "node"?, ...}} '
            "of the citing papers.",
        ),
    ],
    out: Annotated[Path, typer.Option("--out")] = Path("data/eval/slots/spots.jsonl"),
    dev_papers: Annotated[
        Path | None, typer.Option("--dev-papers", help="JSON list of dev paper stems.")
    ] = None,
    per_paper: Annotated[
        int | None,
        typer.Option("--per-paper", min=1, help="Sample this many per paper."),
    ] = None,
    seed: Annotated[int, typer.Option("--seed")] = 13,
    skip_unresolved: Annotated[
        bool,
        typer.Option(
            "--skip-unresolved",
            help="Leave out papers whose citing paper cannot be resolved (listed) "
            "instead of failing.",
        ),
    ] = False,
    config: Annotated[Path | None, typer.Option("--config")] = None,
) -> None:
    """Build citation spots (one bracket group each) from extraction rows.

    Fails (exit 2) when a paper has no metadata or its citing paper cannot be
    resolved to an index node, DOI or arXiv id, so it could not be excluded.
    """
    from citescout.evaluation.slots_dataset import (
        PaperMeta,
        UnresolvedPapersError,
        build_spots,
        sample_spots,
        save_spots,
    )
    from citescout.index.search import open_readonly

    settings = load_settings(config)
    if not settings.index.path.is_file():
        typer.echo(f"error: no index at {settings.index.path}", err=True)
        raise typer.Exit(2)
    papers = {
        k: PaperMeta.model_validate(v)
        for k, v in json.loads(meta.read_text(encoding="utf-8")).items()
    }
    dev = (
        set(json.loads(dev_papers.read_text(encoding="utf-8"))) if dev_papers else set()
    )
    skipped: list[str] = []
    db = open_readonly(settings.index.path)
    try:
        spots = build_spots(
            extraction, db, papers, dev, skipped if skip_unresolved else None
        )
    except UnresolvedPapersError as e:
        typer.echo(f"error: {e}", err=True)
        typer.echo("hint: --skip-unresolved leaves these papers out", err=True)
        raise typer.Exit(2) from e
    finally:
        db.close()
    if skipped:
        typer.echo(f"skipped (unresolved): {', '.join(skipped)}", err=True)
    if per_paper:
        spots = sample_spots(spots, per_paper, seed)
    save_spots(spots, out)
    outside = sum(1 for s in spots if not any(g.nodes for g in s.gold))
    typer.echo(
        f"wrote {len(spots)} spots ({outside} with gold outside the index) to {out}"
    )


@eval_app.command("slots-run")
def slots_run(
    spots: Annotated[Path, typer.Option("--spots")],
    labels: Annotated[Path, typer.Option("--labels", help="Spot labels (JSONL).")],
    extraction: Annotated[
        list[Path],
        typer.Option(
            "--extraction", help="Extraction directory, for the warm bibliography."
        ),
    ],
    out: Annotated[Path, typer.Option("--out")] = Path("data/eval/slots/run"),
    modes: Annotated[list[str], typer.Option("--modes")] = ["slots", "pipeline"],  # noqa: B006
    settings_opt: Annotated[
        list[str], typer.Option("--setting", help="cold or warm (repeatable).")
    ] = ["cold", "warm"],  # noqa: B006
    bib_fraction: Annotated[
        float,
        typer.Option(
            "--bib-fraction",
            min=0.0,
            max=1.0,
            help="warm: share of the paper's other references kept in the bibliography.",
        ),
    ] = 1.0,
    max_spots: Annotated[
        int | None,
        typer.Option("--max-spots", min=1, help="Stop after this many runs."),
    ] = None,
    max_usd: Annotated[
        float | None,
        typer.Option(
            "--max-usd", min=0.0, help="Stop when the estimated cost exceeds this."
        ),
    ] = None,
    split: Annotated[str, typer.Option("--split", help="dev, test or all.")] = "all",
    concurrency: Annotated[int, typer.Option("--concurrency", min=1)] = 2,
    retry_errors: Annotated[bool, typer.Option("--retry-errors")] = False,
    escalate: Annotated[
        bool,
        typer.Option(
            "--escalate/--no-escalate",
            help="Slots mode: unanswered spots go to the search agent.",
        ),
    ] = True,
    agent_mode: Annotated[
        str, typer.Option("--agent-mode", help="single or pair (slots mode).")
    ] = "single",
    config: Annotated[Path | None, typer.Option("--config")] = None,
) -> None:
    """Run labelled spots through the engine (resumable); unlabelled spots are skipped.

    Baseline modes (pipeline, agent) run once, cold. A leaked citing paper, the
    paid-claims cap (counted per spot) or a configuration error stops the run.
    """
    import asyncio

    from citescout.evaluation import slots_dataset as D
    from citescout.evaluation import slots_eval as E
    from citescout.evaluation.runner import append_run_meta, load_run_meta
    from citescout.pipeline import run as pipeline_run

    bad = [m for m in modes if m not in ("slots", "pipeline", "agent")]
    if split not in ("dev", "test", "all"):
        bad.append(split)
    bad += [s for s in settings_opt if s not in ("cold", "warm")]
    if agent_mode not in ("single", "pair"):
        bad.append(agent_mode)
    if bad:
        typer.echo(f"error: unknown mode/setting {bad}", err=True)
        raise typer.Exit(2)
    settings = load_settings(config).model_copy(update={"llm_cache": False})
    # Wikidata / GitHub pages are not cutoff-aware: never part of the evaluation
    settings = settings.model_copy(
        update={"tools": settings.tools.model_copy(update={"enabled": False})}
    )
    settings = settings.model_copy(  # slots mode only; the old pipeline ignores them
        update={
            "slots": settings.slots.model_copy(
                update={"escalate": escalate, "agent_mode": agent_mode}
            )
        }
    )
    if not settings.index.path.is_file():
        typer.echo(f"error: no index at {settings.index.path}", err=True)
        raise typer.Exit(2)
    try:
        E.check_resume(load_run_meta(out / "run.json"), settings)
    except ValueError as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(2) from e
    labelled = [s for s in D.load_spots(spots) if split == "all" or s.split == split]
    lab = D.load_labels(labels)
    for s in labelled:
        s.label = lab.get(s.id)
    configs = []
    for m in modes:
        for st in settings_opt if m == "slots" else ["cold"]:
            configs.append((m, st))
    append_run_meta(
        out,
        E.slots_run_metadata(
            settings,
            configs=configs,
            spots=len(labelled),
            split=split,
            max_usd=max_usd,
            max_spots=max_spots,
            concurrency=concurrency,
            spots_path=str(spots),
        ),
    )
    refs: dict[str, dict] = {}
    meta_path = spots.parent / "papers_meta.json"
    titles = (
        {k: v.get("title") or "" for k, v in json.loads(meta_path.read_text()).items()}
        if meta_path.is_file()
        else {}
    )

    async def go() -> E.RunSummary:
        deps = pipeline_run.build_deps(settings)

        async def one(spot, mode, setting):
            bib = None
            if setting == "warm":
                if spot.paper not in refs:
                    refs[spot.paper] = D.load_refs(extraction, spot.paper)
                bib = D.warm_bib(spot, refs[spot.paper], bib_fraction)
            return await E.run_spot(
                spot,
                deps,
                settings,
                setting=setting,
                mode=mode,
                bib=bib,
                doc_title=titles.get(spot.paper, ""),
            )

        try:
            return await E.run_spots(
                labelled,
                configs,
                one,
                out,
                settings=settings,
                concurrency=concurrency,
                retry_errors=retry_errors,
                max_spots=max_spots,
                max_usd=max_usd,
            )
        finally:
            await deps.aclose()

    try:
        s = asyncio.run(go())
    except E.LeakError as e:
        typer.echo(f"error: LEAK: {e}", err=True)
        raise typer.Exit(3) from e
    except E.RunAborted as e:
        typer.echo(f"error: run aborted: {e}", err=True)
        raise typer.Exit(3) from e
    typer.echo(
        f"ran {s.ran} ({s.errors} errors), {s.skipped_done} already done, "
        f"{s.skipped_unlabelled} unlabelled spots skipped; ~${s.usd:.2f} so far"
    )
    if s.stopped:
        typer.echo(f"stopped: {s.stopped} reached; rerun to continue")


@eval_app.command("slots-report")
def slots_report(
    run: Annotated[
        Path, typer.Option("--run", help="Run directory of slots-run.")
    ] = Path("data/eval/slots/run"),
    split: Annotated[str, typer.Option("--split", help="dev, test or all.")] = "all",
) -> None:
    """Markdown report per split and mode x setting; dev and test, designated and
    open spots never pooled. Compared runs use their common spots."""
    from citescout.evaluation import slots_eval as E

    path = run / "spots.jsonl"
    if not path.is_file():
        typer.echo(f"error: no results at {path}", err=True)
        raise typer.Exit(2)
    text = E.render_report(E.score(E.load_outcomes(path), split=split))
    (run / "report.md").write_text(text, encoding="utf-8")
    typer.echo(text)


@eval_app.command("alt-report")
def alt_report_cmd(
    run_dir: Annotated[
        Path, typer.Option("--run", help="Run dir (results.jsonl or spots.jsonl).")
    ],
    dataset: Annotated[
        list[Path] | None,
        typer.Option(
            "--dataset", help="Items file of a results.jsonl run (repeatable)."
        ),
    ] = None,
    spots: Annotated[
        Path | None, typer.Option("--spots", help="Spots file of a slots run.")
    ] = None,
    min_co: Annotated[int, typer.Option("--min-co", min=1)] = 3,
    config: Annotated[Path | None, typer.Option("--config")] = None,
) -> None:
    """Write <run>/alternatives.md: strict recall next to reasonable alternatives
    (papers linked to or co-cited with an author citation) and preference shares."""
    from datetime import date

    from citescout.evaluation.alternatives import AltRow, alt_report
    from citescout.index.search import open_readonly

    settings = load_settings(config)
    db = open_readonly(settings.index.path)
    groups: dict[str, list[AltRow]] = {}
    try:
        if (run_dir / "results.jsonl").exists():
            from citescout.evaluation.items import load_items

            items = {i.id: i for d in dataset or [] for i in load_items(d)}
            for line in (
                (run_dir / "results.jsonl").read_text(encoding="utf-8").splitlines()
            ):
                if not line.strip():
                    continue
                r = json.loads(line)
                it = items.get(r["item_id"])
                if it is None:
                    continue
                by_id = {}
                for t in it.truth:
                    for k in (t.node, t.doi, t.key):
                        if k:
                            by_id[k] = t.node or t.key
                shown = []
                for rec in r.get("recs", []):
                    hit = next(
                        (
                            by_id[k]
                            for k in (rec.get("node"), rec.get("doi"), rec.get("key"))
                            if k in by_id
                        ),
                        None,
                    )
                    shown.append(hit or rec.get("node") or rec.get("key") or "")
                gold = [{t.node or t.key} for t in it.truth]
                cutoff = it.published_before or date.today()
                groups.setdefault(r["config"], []).append(
                    AltRow(
                        item=it.id,
                        shown=[s for s in shown if s],
                        gold=gold,
                        cutoff_year=cutoff.year,
                    )
                )
        elif (run_dir / "spots.jsonl").exists():
            from citescout.evaluation.slots_dataset import Spot

            dates = {}
            if spots is not None:
                for line in spots.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        s = Spot.model_validate_json(line)
                        dates[s.id] = s.paper_date.year
            for line in (
                (run_dir / "spots.jsonl").read_text(encoding="utf-8").splitlines()
            ):
                if not line.strip():
                    continue
                o = json.loads(line)
                if o.get("error") or not o.get("gold_nodes"):
                    continue
                gold = [set(g) for g in o["gold_nodes"] if g]
                shown = [
                    c["rec"].get("node")
                    for c in o.get("cands", [])
                    if c["rec"].get("node")
                ]
                groups.setdefault(f"{o['mode']}/{o['setting']}", []).append(
                    AltRow(
                        item=o["spot_id"],
                        shown=shown,
                        gold=gold,
                        cutoff_year=dates.get(o["spot_id"], date.today().year),
                    )
                )
        else:
            typer.echo(f"error: no results.jsonl or spots.jsonl in {run_dir}", err=True)
            raise typer.Exit(2)
        text = "\n".join(
            alt_report(rows, db, title=name, min_co=min_co)
            for name, rows in sorted(groups.items())
        )
    finally:
        db.close()
    (run_dir / "alternatives.md").write_text(text, encoding="utf-8")
    typer.echo(text)


@eval_app.command("slots-compare")
def slots_compare(
    runs: Annotated[
        list[str],
        typer.Option(
            "--run", help="name=run_dir (repeatable); the first is the reference."
        ),
    ],
    spots: Annotated[Path, typer.Option("--spots", help="Spots file of the runs.")],
    out: Annotated[
        Path | None, typer.Option("--out", help="Write the report here.")
    ] = None,
    title: Annotated[str, typer.Option("--title")] = "",
    config: Annotated[Path | None, typer.Option("--config")] = None,
) -> None:
    """Compare slots runs on the spots every run finished without error: strict recall
    (found, Recall@5/10, MRR), reasonable alternatives, preference shares, cost, time."""
    from citescout.evaluation.alternatives import compare_report, run_metrics
    from citescout.evaluation.slots_dataset import Spot
    from citescout.evaluation.slots_eval import estimate_usd
    from citescout.index.search import open_readonly

    settings = load_settings(config)
    cutoff = {}
    spot_gold: dict[str, list[set[str]]] = {}
    for line in spots.read_text(encoding="utf-8").splitlines():
        if line.strip():
            s = Spot.model_validate_json(line)
            cutoff[s.id] = s.paper_date.year
            spot_gold[s.id] = [set(g.nodes) for g in s.gold if g.nodes]
    loaded: list[tuple[str, dict]] = []
    for spec in runs:
        name, _, d = spec.partition("=")
        rows = {}
        for line in (Path(d) / "spots.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip():
                o = json.loads(line)
                if not o.get("error") and o.get("gold_nodes"):
                    # the spots file may know more ids for a gold reference (e.g. the
                    # published version a preprint was merged into): count them too
                    o["gold_nodes"] = [
                        sorted(
                            set(g)
                            | next(
                                (
                                    sg
                                    for sg in spot_gold.get(o["spot_id"], [])
                                    if sg & set(g)
                                ),
                                set(),
                            )
                        )
                        for g in o["gold_nodes"]
                    ]
                    rows[o["spot_id"]] = o
        loaded.append((name, rows))
    shared = sorted(set.intersection(*(set(r) for _, r in loaded))) if loaded else []
    db = open_readonly(settings.index.path)
    try:
        metrics = [
            run_metrics(name, [rows[s] for s in shared], cutoff, db)
            for name, rows in loaded
        ]
    finally:
        db.close()
    text = compare_report(metrics, estimate_usd(1_000_000, settings), title)
    if out is not None:
        out.write_text(text, encoding="utf-8")
    typer.echo(text)


@eval_app.command("whole-prep")
def whole_prep(
    src: Annotated[Path, typer.Argument(help="The paper's LaTeX source folder.")],
    out: Annotated[
        Path,
        typer.Argument(
            help="Test folder to write: the paper without citations, and "
            "ground_truth.json."
        ),
    ],
    config: Annotated[Path | None, typer.Option("--config")] = None,
) -> None:
    """Whole-paper test, step 1 (free): the cold-start draft (every citation removed,
    empty .bib) and the answer key, with each cited work resolved to the index."""
    from citescout.evaluation.whole_paper import prepare
    from citescout.index.search import open_readonly

    settings = load_settings(config)
    db = open_readonly(settings.index.path)
    gold = prepare(src, out, db)
    n_in = sum(1 for w in gold.works.values() if w.node)
    typer.echo(
        f"{gold.title}: {len(gold.sites)} citation sites, {len(gold.works)} cited "
        f"works, {n_in} in the index ({n_in / max(len(gold.works), 1):.0%}).\n"
        f"Test copy: {out}; ground truth: {out / 'ground_truth.json'}"
    )


@eval_app.command("whole-run")
def whole_run(
    out: Annotated[Path, typer.Argument(help="Test folder from whole-prep.")],
    condition: Annotated[
        str,
        typer.Option(
            "--cond",
            help="A: no memory, B: paper memory, C: session, D: C + author inserts.",
        ),
    ] = "C",
    max_claims: Annotated[int, typer.Option("--max-claims")] = 400,
    estimate: Annotated[
        bool, typer.Option("--estimate", help="Plan only: no model call.")
    ] = False,
    reuse_replies: Annotated[
        bool,
        typer.Option(
            "--reuse-replies", help="Keep the run's saved replies (debugging only)."
        ),
    ] = False,
    config: Annotated[Path | None, typer.Option("--config")] = None,
) -> None:
    """Whole-paper test, step 2: scan the draft under one condition."""
    import asyncio

    from citescout.evaluation.whole_paper import CONDITIONS, run_condition

    if condition not in CONDITIONS:
        raise typer.BadParameter(f"--cond must be one of {', '.join(CONDITIONS)}")
    settings = load_settings(config)
    got = asyncio.run(
        run_condition(
            out,
            condition,
            settings,
            max_claims=max_claims,
            estimate_only=estimate,
            reuse_replies=reuse_replies,
        )
    )
    typer.echo(json.dumps(got, indent=1))


@eval_app.command("whole-score")
def whole_score(
    out: Annotated[Path, typer.Argument(help="Test folder from whole-prep.")],
    config: Annotated[Path | None, typer.Option("--config")] = None,
) -> None:
    """Whole-paper test, step 3: plain counts for every finished run."""
    from citescout.evaluation.latex import find_main_tex
    from citescout.evaluation.whole_paper import load_gold, read_project, score
    from citescout.index.search import open_readonly
    from citescout.pipeline.context import build_project_context
    from citescout.pipeline.paper_memory import _own_papers

    settings = load_settings(config)
    db = open_readonly(settings.index.path)
    gold = load_gold(out)
    files = read_project(out)
    ctx = build_project_context(files, find_main_tex(files))
    own: set[str] = set()
    try:
        from citescout.pipeline.run import _open_index

        idx = _open_index(settings)
        if idx is not None:
            own = {
                p.node
                for p in _own_papers(idx, list(ctx.own_authors), None, set(), ctx.title)
            }
    except Exception:  # noqa: BLE001 - own papers are optional in the score
        own = set()
    rows = []
    for run_dir in sorted((out / ".citescout" / "runs").glob("*")):
        rep, use = run_dir / "report.json", run_dir / "usage.json"
        if not rep.exists():
            continue
        s = score(
            gold,
            json.loads(rep.read_text()),
            db,
            condition=run_dir.name,
            own_nodes=own,
            usage=json.loads(use.read_text()) if use.exists() else None,
        )
        rows.append(s)
    if not rows:
        typer.echo("no finished runs")
        return
    fields = list(rows[0].model_dump())
    typer.echo("| " + " | ".join(fields) + " |")
    typer.echo("|" + "---|" * len(fields))
    for r in rows:
        typer.echo("| " + " | ".join(str(v) for v in r.model_dump().values()) + " |")


@eval_app.command("place-check")
def place_check_cmd(
    out: Annotated[Path, typer.Argument(help="Test folder from whole-prep.")],
) -> None:
    """Whole-paper test, free: place the authors' own key at every citation site of
    the draft with the command line's placer and check where it lands."""
    from citescout.evaluation.whole_paper import place_check, spot_check

    got = place_check(out)
    problems = got.pop("problems")
    typer.echo("authors' sites: " + json.dumps(got))
    for p in problems:
        typer.echo("  " + p)
    # every sentence a run would analyse, with made-up spots, placed as `cite` does
    got = spot_check(out)
    problems = got.pop("problems")
    typer.echo("every sentence, made-up spots: " + json.dumps(got))
    for p in problems[:40]:
        typer.echo("  " + p)
    if len(problems) > 40:
        typer.echo(f"  ... and {len(problems) - 40} more")


@eval_app.command("cite-score")
def cite_score(
    out: Annotated[
        Path,
        typer.Argument(
            help="Test folder from whole-prep, after `citescout cite` ran on it."
        ),
    ],
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Score result-dry-run.json.")
    ] = False,
    json_out: Annotated[
        Path | None,
        typer.Option(
            "--json",
            help="Also write the whole score, with the verdict for every citation, "
            "to this file.",
        ),
    ] = None,
    config: Annotated[Path | None, typer.Option("--config")] = None,
) -> None:
    """Judge what `citescout cite` wrote against the authors' citations."""
    from citescout.evaluation.whole_paper import (
        COLUMNS,
        LABELS,
        OWN_CONTENT,
        SIZES,
        STAGE_LABELS,
        STAGES,
        load_gold,
        read_project,
        score_written,
    )
    from citescout.index.search import open_readonly

    settings = load_settings(config)
    db = open_readonly(settings.index.path)
    gold = load_gold(out)
    name = "result-dry-run.json" if dry_run else "result.json"
    result = json.loads((out / ".citescout" / name).read_text())
    # the run's spots (written by runs since 2026-12-22): where each pair was lost
    spots_file = (
        out / ".citescout" / ("spots-dry-run.json" if dry_run else "spots.json")
    )
    spots = json.loads(spots_file.read_text()) if spots_file.exists() else None
    # the written copy: where each bracket stands, and the written .bib entries
    s = score_written(
        gold, result, db, None if dry_run else read_project(out), spots=spots
    )
    typer.echo(f"Citations written: {s['inserted']}   cost: {s['cost']}")
    typer.echo("| group | " + " | ".join(LABELS[c] for c in COLUMNS) + " |")
    typer.echo("|---|" + "---|" * len(COLUMNS))
    for g, row in sorted(s["groups"].items()):
        typer.echo(f"| {g} | " + " | ".join(str(row[c]) for c in COLUMNS) + " |")
    typer.echo("| **all** | " + " | ".join(str(s["total"][c]) for c in COLUMNS) + " |")
    sp = s["extra_split"]
    own = ", ".join(f"{k.replace('_', ' ')} {sp[k]}" for k in OWN_CONTENT)
    typer.echo(
        f"Extra ({s['total']['extra']}): one of the authors' works cited elsewhere "
        f"in the paper {sp['authors_work']}; at sentences of the paper's own content "
        f"{sp['own_content']} ({own})"
        + (
            f"; the rule calls {s['authors_sentences_called_own_content']} of the "
            "authors' cited sentences own content"
            if s["authors_sentences_called_own_content"] is not None
            else ""
        )
    )
    if s["sites_with_brackets"] == 0 and s["sites"]:
        typer.echo(
            "The ground truth records no bracket positions (written before "
            "2026-12-22): every place in a sentence counts as the authors'. "
            "Prepare the test folder again to score places."
        )
    typer.echo(
        f"Authors' sentences with a citation written: {s['sites_with_an_insert']} of "
        f"{s['sites']} ({s['sites_not_prose']} of them in captions, tables or "
        "pseudo-code, where CiteScout does not cite)\n"
        "Authors' works written at their sentence: "
        f"{s['works_written_at_their_sentence']} of {s['works']}, at their bracket "
        f"{s['works_written_at_their_bracket']} ({s['works_in_index']} in the index"
        + (
            f", {s['works_reachable']} of them published before {s['before']}"
            if s["before"]
            else ""
        )
        + f"; {s['works_with_a_web_address']} web pages)\n"
        f"Left for the author: {s['left_for_the_author']}   not placed: {s['not_placed']}"
    )
    bs = s["pairs_by_size"]
    typer.echo(
        "Recall, the authors' (sentence, work) pairs written at their sentence: "
        f"{s['pairs_written_at_their_sentence']} of {s['pairs']}; by works the "
        "sentence cites: "
        + ", ".join(
            f"{b}: {bs[b]['written']} of {bs[b]['pairs']} ({bs[b]['sentences']} "
            "sentences)"
            for b in SIZES
        )
    )
    if s["stages"] is not None:
        c = s["stages"]["counts"]
        typer.echo(
            "Where each pair ended: "
            + "; ".join(f"{STAGE_LABELS[st]} {c[st]}" for st in STAGES)
        )
    pg = s.get("pages") or {}
    if sum(pg.values()):
        typer.echo(
            f"Web pages written: {sum(pg.values())}: the authors' page "
            f"{pg['same_page']}, another page where they cite one "
            f"{pg['other_page']}, at a sentence where they cite no page "
            f"{pg['no_page_cited_there']}"
        )
    for e in s["examples"]:
        typer.echo("  " + e)
    if json_out is not None:
        json_out.write_text(json.dumps(s, indent=1, ensure_ascii=False))
        typer.echo(f"Score with every citation's verdict: {json_out}")
