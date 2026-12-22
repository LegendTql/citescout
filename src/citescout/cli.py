"""Command-line interface: `citescout find` and `citescout scan`."""

from __future__ import annotations

import asyncio
import datetime
import json
import logging
import os
import signal
import sys
import time
import tomllib
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

import typer
from pydantic import ValidationError

from citescout.api.adapters import find_result, find_result_from_slots
from citescout.api.schema import FindResult, json_schema
from citescout.api.service import NoIndexError, require_index, resolve_mode
from citescout.config import load_settings
from citescout.config_cli import config_app
from citescout.evaluation.cli import eval_app
from citescout.llm import count_tokens
from citescout.models import ClaimResult
from citescout.pipeline.context import build_project_context
from citescout.pipeline.memory import SlotMemory
from citescout.pipeline.run import (
    PaidClaimsCapError,
    TooManyClaimsError,
    build_deps,
    find_citations,
)
from citescout.pipeline.slot_run import SentenceSlots, find_slots
from citescout.render import claim_to_markdown, slot_to_markdown, slots_to_bib, to_bib
from citescout.session_cli import session_app
from citescout.trace import write_trace

app = typer.Typer(
    add_completion=False, help="Find and verify references for LaTeX papers."
)


try:
    from citescout.index.cli import index_app
except ImportError:  # the optional `index` extra (lxml, numpy, faiss) is missing
    HAS_INDEX_EXTRA = False

    @app.command(
        "index",
        context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
        add_help_option=False,
    )
    def _index_unavailable() -> None:
        """Local index commands (need: pip install 'citescout[index]')."""
        typer.echo("the index commands need: pip install 'citescout[index]'", err=True)
        raise typer.Exit(2)

else:
    HAS_INDEX_EXTRA = True
    app.add_typer(index_app, name="index")


app.add_typer(eval_app, name="eval")
app.add_typer(config_app, name="config")
app.add_typer(session_app, name="session")


@app.callback()
def _main() -> None:
    """Find and verify references for LaTeX papers."""


def _fail(msg: str, code: int) -> typer.Exit:
    typer.echo(msg, err=True)
    return typer.Exit(code)


def _configure_logging(debug: bool) -> None:
    """Library warnings (e.g. per-paper lookup failures) are hidden unless --debug."""
    level = logging.DEBUG if debug else logging.ERROR
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("citescout").setLevel(level)


def _slots_project(path: Path, body: str) -> tuple[dict[str, str], str | None]:
    """The draft for slots mode, read as `scan` reads a project. A lone .bib file is
    the bibliography of the text being searched."""
    if not path.exists():
        raise _fail(f"error: no such path: {path}", 2)
    warn = lambda m: typer.echo(f"warning: {m}", err=True)
    try:
        if path.is_file() and path.suffix == ".bib":
            main = "__find__.tex"
            tex = f"\\documentclass{{article}}\n\\begin{{document}}\n{body}\n\\end{{document}}\n"
            text = path.read_text(encoding="utf-8", errors="replace")
            return {main: tex, f"__extra__/{path.name}": text}, main
        files = _read_project(path, None, warn)
    except OSError as e:
        raise _fail(f"error: cannot read {path}: {e}", 2) from None
    return files, (path.name if path.is_file() and path.suffix == ".tex" else None)


@app.command()
def find(
    text: Annotated[
        str | None, typer.Argument(help="Text to cite; '-' or omitted reads stdin.")
    ] = None,
    file: Annotated[
        Path | None, typer.Option("--file", help="Read the text from a file.")
    ] = None,
    k: Annotated[
        int | None, typer.Option("--k", min=1, help="References per claim.")
    ] = None,
    hops: Annotated[
        int | None, typer.Option("--hops", min=0, help="Citation-graph hops.")
    ] = None,
    json_out: Annotated[
        bool, typer.Option("--json", help="Print JSON instead of Markdown.")
    ] = False,
    bib: Annotated[
        Path | None,
        typer.Option(
            "--bib",
            help="Write BibTeX to this file (slots mode: of the `found` slots only).",
        ),
    ] = None,
    project: Annotated[
        Path | None,
        typer.Option(
            "--project",
            help="Slots mode only (an error in other modes): your draft, a .tex or "
            ".bib file or a project directory, read so that references already in "
            "your bibliography are reused. Never written.",
        ),
    ] = None,
    before: Annotated[
        str | None, typer.Option("--before", help="Only papers before YYYY-MM-DD.")
    ] = None,
    config: Annotated[
        Path | None, typer.Option("--config", help="Path to a config file.")
    ] = None,
    mode: Annotated[
        Literal["web", "pipeline", "agent", "slots"] | None,
        typer.Option(
            "--mode",
            help="Engine mode (default: slots; without a local index: web, with a "
            "warning). slots = one answer per citation spot (default); "
            "pipeline = fixed local pipeline; agent = Crawler; "
            "web = v1 baseline, web search only.",
            show_default=False,
        ),
    ] = None,
    escalate: Annotated[
        bool | None,
        typer.Option(
            "--escalate/--no-escalate",
            help="Slots mode: send spots the first route could not fill to the "
            "search agent (default: on).",
            show_default=False,
        ),
    ] = None,
    trace: Annotated[
        Path | None,
        typer.Option("--trace", help="Write a Markdown trace (and .json next to it)."),
    ] = None,
    no_llm_cache: Annotated[
        bool,
        typer.Option("--no-llm-cache", help="Do not reuse cached LLM answers."),
    ] = False,
    debug: Annotated[
        bool, typer.Option("--debug", help="Show tracebacks and debug logs.")
    ] = False,
) -> None:
    """Find verified references for the claims in TEXT."""
    _configure_logging(debug)
    published_before: date | None = None
    if before is not None:
        try:
            published_before = date.fromisoformat(before)
        except ValueError:
            raise _fail(
                f"error: --before must be YYYY-MM-DD, got {before!r}", 2
            ) from None

    if file is not None:
        try:
            body = file.read_text(encoding="utf-8")
        except OSError as e:
            raise _fail(f"error: cannot read {file}: {e}", 2) from None
    elif text is None or text == "-":
        body = sys.stdin.read()
    else:
        body = text
    if not body.strip():
        raise _fail("error: no input text", 2)

    if bib is not None and not bib.parent.is_dir():
        raise _fail(
            f"error: directory for --bib does not exist: {bib.parent}", 2
        ) from None
    if project is not None and mode is None:
        mode = "slots"  # a draft only means something to slots mode
    if project is not None and mode != "slots":
        raise _fail("error: --project is only used with --mode slots", 2)
    project_files: tuple[dict[str, str], str | None] | None = None
    if project is not None:
        project_files = _slots_project(project, body)
    try:
        settings = load_settings(config)
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as e:
        raise _fail(
            f"error: invalid config: {type(e).__name__}: {e}".splitlines()[0], 2
        ) from None
    if k is not None:  # every mode: Settings.k overrides the per-kind k as well
        settings = settings.model_copy(
            update={"k": k, "ranking": settings.ranking.model_copy(update={"k": k})}
        )
    if hops is not None:
        settings = settings.model_copy(
            update={"budget": settings.budget.model_copy(update={"hops": hops})}
        )

    if no_llm_cache:
        settings = settings.model_copy(update={"llm_cache": False})
    if escalate is not None:
        settings = settings.model_copy(
            update={"slots": settings.slots.model_copy(update={"escalate": escalate})}
        )

    if trace is not None and not trace.parent.is_dir():
        raise _fail(
            f"error: directory for --trace does not exist: {trace.parent}", 2
        ) from None

    try:
        deps = build_deps(settings)
    except RuntimeError as e:
        raise _fail(f"error: {e}", 2) from None
    except Exception as e:  # noqa: BLE001 - e.g. OSError creating the cache dir
        raise _fail(f"error: {type(e).__name__}: {e}".splitlines()[0], 2) from None

    chosen = mode is not None
    mode = resolve_mode(mode, deps.index is not None, fallback="web")
    if not chosen and mode == "web":
        typer.echo(
            "no local index: using web search; build one with `citescout index …` "
            "for slots mode",
            err=True,
        )
    if mode == "slots":
        for opt, given in (
            ("--trace", trace is not None),
            ("--hops", hops is not None),
        ):
            if given:
                typer.echo(f"warning: {opt} is ignored in slots mode", err=True)
        try:
            require_index(deps, settings)
        except NoIndexError as e:
            raise _fail(f"error: {e}", 2) from None
    elif mode != "web" and deps.index is None:
        if not HAS_INDEX_EXTRA:
            why = "index extra not installed (pip install 'citescout[index]')"
        else:
            why = f"local index not found at {settings.index.path}"
        typer.echo(f"{why}; using web mode", err=True)
        mode = "web"

    def on_result(res: ClaimResult) -> None:
        if not json_out:
            typer.echo(claim_to_markdown(res))

    async def run() -> tuple[list[ClaimResult], int, float]:
        start = time.monotonic()
        try:
            with count_tokens() as counter:
                found = await find_citations(
                    body, deps, settings, published_before, on_result, mode=mode
                )
            return found, counter.tokens, time.monotonic() - start
        finally:
            await deps.aclose()

    async def run_slots() -> tuple[FindResult, list[SentenceSlots]]:
        def show(out: SentenceSlots) -> None:
            if not json_out:
                for r in out.slots:
                    typer.echo(slot_to_markdown(r))

        start = time.monotonic()
        try:
            with count_tokens() as counter:
                sentences = await find_slots(
                    body,
                    deps,
                    settings,
                    project=(
                        build_project_context(*project_files)
                        if project_files is not None
                        else None
                    ),
                    published_before=published_before,
                    on_result=show,
                    memory=SlotMemory(),
                )
            return (
                find_result_from_slots(
                    body,
                    sentences,
                    tokens=counter.tokens,
                    seconds=time.monotonic() - start,
                ),
                sentences,
            )
        finally:
            await deps.aclose()

    if mode == "slots":
        try:
            slot_res, sentences = asyncio.run(run_slots())
        except (TooManyClaimsError, PaidClaimsCapError) as e:
            raise _fail(f"error: {e}", 2) from None
        except Exception as e:
            if debug:
                raise
            raise _fail(f"error: {type(e).__name__}: {e}".splitlines()[0], 1) from None
        if not slot_res.slots:
            typer.echo("No claims found in input.", err=True)
        if json_out:
            typer.echo(slot_res.model_dump_json(indent=2))
        if bib is not None:
            try:
                bib.write_text(slots_to_bib(sentences), encoding="utf-8")
            except OSError as e:
                raise _fail(f"error: cannot write {bib}: {e}", 2) from None
        return

    try:
        results, tokens, seconds = asyncio.run(run())
    except (TooManyClaimsError, PaidClaimsCapError) as e:
        raise _fail(f"error: {e}", 2) from None
    except Exception as e:
        if debug:
            raise
        raise _fail(f"error: {type(e).__name__}: {e}".splitlines()[0], 1) from None

    if not results:
        typer.echo("No claims found in input.", err=True)
    if json_out:
        v1 = find_result(body, results, settings.k, tokens=tokens, seconds=seconds)
        typer.echo(v1.model_dump_json(indent=2))
    if trace is not None:
        try:
            write_trace(results, trace)
        except OSError as e:
            raise _fail(f"error: cannot write {trace}: {e}", 2) from None
    if bib is not None:
        try:
            bib.write_text(to_bib(results), encoding="utf-8")
        except OSError as e:
            raise _fail(f"error: cannot write {bib}: {e}", 2) from None


@app.command("schema")
def schema_command() -> None:
    """Print the JSON Schema of the v1 result format."""

    typer.echo(json.dumps(json_schema(), indent=2))


@app.command("feedback")
def feedback_command(
    request_id: Annotated[str, typer.Option("--request-id", help="Result request_id.")],
    slot: Annotated[str, typer.Option("--slot", help="Slot id, e.g. s1.")],
    candidate: Annotated[str, typer.Option("--candidate", help="Candidate key.")],
    action: Annotated[Literal["accept", "reject", "insert"], typer.Option("--action")],
    reason: Annotated[str | None, typer.Option("--reason")] = None,
) -> None:
    """Record your verdict on a suggested reference (stored locally only)."""
    from citescout.api.feedback import record
    from citescout.api.schema import Feedback

    record(
        Feedback(
            request_id=request_id,
            slot_id=slot,
            candidate_key=candidate,
            action=action,
            reason=reason,
            client="cli",
        )
    )
    typer.echo("recorded")


MAX_FILE_BYTES = 5_000_000
MAX_PROJECT_FILES = 2000
MAX_PROJECT_DEPTH = 8
_SKIP_DIRS = {"node_modules", "__pycache__"}


def _read_project(
    path: Path,
    bib: Path | None,
    warn=lambda msg: None,
    skipped: dict[str, str] | None = None,
) -> dict[str, str]:
    """relative path -> text of the .tex/.bib/.bbl files under the project directory.

    Skips hidden and virtualenv directories, `node_modules`, symlinks that leave the
    root and files over 5 MB (each skip is reported through `warn`). Stops after
    `MAX_PROJECT_FILES` files and does not descend `MAX_PROJECT_DEPTH` levels."""
    root = (path.parent if path.is_file() else path).resolve()
    files: dict[str, str] = {}
    skipped = {} if skipped is None else skipped
    deep = False
    for dirpath, dirnames, names in os.walk(root):
        depth = len(Path(dirpath).relative_to(root).parts)
        if depth >= MAX_PROJECT_DEPTH:
            deep = deep or bool(dirnames)
            dirnames[:] = []
        dirnames[:] = sorted(
            d
            for d in dirnames
            if not d.startswith(".")
            and d not in _SKIP_DIRS
            and not (Path(dirpath, d) / "pyvenv.cfg").exists()
        )
        for name in sorted(names):
            p = Path(dirpath, name)
            if p.suffix not in (".tex", ".bib", ".bbl"):
                continue
            if len(files) >= MAX_PROJECT_FILES:
                warn(f"stopped after {MAX_PROJECT_FILES} files")
                return _with_extra(files, bib, deep, warn)
            rel = p.relative_to(root).as_posix()
            try:
                if not p.resolve().is_relative_to(root):
                    why = "symlink points outside the project"
                elif p.stat().st_size > MAX_FILE_BYTES:
                    why = "larger than 5 MB"
                else:
                    files[rel] = p.read_text(encoding="utf-8", errors="replace")
                    continue
            except OSError as e:
                why = f"unreadable ({type(e).__name__})"
            skipped[rel] = why
            warn(f"skipping {p}: {why}")
    return _with_extra(files, bib, deep, warn)


def _with_extra(files, bib, deep, warn):
    if deep:
        warn(f"skipping directories deeper than {MAX_PROJECT_DEPTH} levels")
    if bib is not None:
        files[f"__extra__/{bib.name}"] = bib.read_text(
            encoding="utf-8", errors="replace"
        )
    return files


PROGRESS_EVERY = 30.0  # seconds between progress lines of `cite`


@app.command("cite")
def cite(
    paths: Annotated[
        list[Path] | None,
        typer.Argument(
            help="The .tex files to cite (one or more), or the paper's folder for "
            "the whole paper. The abstract, the conclusion and the acknowledgments are always skipped."
        ),
    ] = None,
    bib: Annotated[
        Path | None,
        typer.Option(
            "--bib",
            help="The .bib file new entries go to (needed when the paper has several).",
        ),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Show the changes; write nothing."),
    ] = False,
    yes: Annotated[
        bool, typer.Option("--yes", help="Do not ask before spending on the model.")
    ] = False,
    apply_only: Annotated[
        bool,
        typer.Option(
            "--apply",
            help="After an interrupted run: write what is already finished, without "
            "doing (or spending) anything more.",
        ),
    ] = False,
    undo_last: Annotated[
        bool, typer.Option("--undo", help="Restore the files of the latest run.")
    ] = False,
    force: Annotated[
        bool,
        typer.Option(
            "--force", help="With --undo: restore files changed since the run too."
        ),
    ] = False,
    max_spots: Annotated[
        int | None,
        typer.Option(
            "--max-spots",
            min=1,
            help="Citation spots searched at most (default: by paper size).",
        ),
    ] = None,
    escalate: Annotated[
        bool,
        typer.Option(
            "--escalate/--no-escalate",
            help="Send spots the first route could not fill to the search agent.",
        ),
    ] = True,
    max_usd: Annotated[
        float | None,
        typer.Option(
            "--max-usd",
            min=0.0,
            help="Stop (keeping the finished work) once the run has used this much. "
            "Default: 1.5 times the estimate shown.",
        ),
    ] = None,
    before: Annotated[
        str | None,
        typer.Option(
            "--before",
            help="Experiments: suggest only papers published before this date "
            "(YYYY-MM-DD).",
        ),
    ] = None,
    no_cache: Annotated[
        bool,
        typer.Option(
            "--no-cache",
            help="Experiments: do not reuse saved model replies, so the cost and "
            "time are those of a first run.",
        ),
    ] = False,
    record: Annotated[
        Path | None,
        typer.Option(
            "--record",
            help="Experiments: keep every model reply of this run in this file, "
            "reusing none (the cost and time stay those of a first run).",
        ),
    ] = None,
    replay: Annotated[
        Path | None,
        typer.Option(
            "--replay",
            help="Experiments: reuse the model replies kept in this file by "
            "--record; only prompts that changed are asked (and added to it).",
        ),
    ] = None,
    fresh: Annotated[
        bool,
        typer.Option(
            "--fresh",
            help="Search every citation spot again: do not reuse what earlier runs "
            "of this paper kept (finished or interrupted).",
        ),
    ] = False,
    config: Annotated[
        Path | None, typer.Option("--config", help="Path to a config file.")
    ] = None,
    debug: Annotated[
        bool, typer.Option("--debug", help="Show tracebacks and debug logs.")
    ] = False,
) -> None:
    """Find references for a paper and write them in: \\cite{...} at the right place
    of each sentence and the entries in the .bib. Backs up every file it changes and
    writes a report (.citescout/report.md) of each citation and why."""
    import math

    from citescout import apply as ap
    from citescout import llm as llm_mod
    from citescout import runs
    from citescout.api.sessions import open_run
    from citescout.evaluation.latex import flatten
    from citescout.evaluation.slots_eval import estimate_usd
    from citescout.pipeline.context import build_project_context
    from citescout.preflight import check_embedder, check_sources, check_web_search
    from citescout.scan import (
        TOKENS_PER_CLAIM,
        agent_bound_per_claim,
        estimate_dollars,
        estimate_text,
        plan_scan,
    )

    _configure_logging(debug)
    paths = list(paths or [])
    if undo_last:
        root = ap.find_project_root(paths) if paths else Path.cwd()
        restored, kept, backup = ap.undo(root, force=force)
        if backup is None:
            raise _fail(f"error: no CiteScout backup under {root}", 2)
        for rel in restored:
            typer.echo(f"restored {rel}")
        for rel in kept:
            typer.echo(
                f"left alone (changed since the run; --force restores it anyway): {rel}",
                err=True,
            )
        typer.echo(f"Undone from {backup}." if not kept else "Partly undone.")
        raise typer.Exit(0 if not kept else 1)
    if not paths:
        raise _fail("error: give the .tex files to cite, or the paper's folder", 2)
    for p in paths:
        if not p.exists():
            raise _fail(f"error: no such path: {p}", 2)
    dirs = [p for p in paths if p.is_dir()]
    if dirs and len(paths) > 1:
        raise _fail("error: give either one folder or one or more .tex files", 2)
    if not dirs and any(p.suffix != ".tex" for p in paths):
        raise _fail("error: the files to cite must be .tex files", 2)
    cutoff = None
    if before is not None:
        try:
            cutoff = datetime.date.fromisoformat(before)
        except ValueError:
            raise _fail("error: --before must be a date like 2026-04-20", 2) from None
    root = ap.find_project_root(paths)
    only = None if dirs else [p.resolve().relative_to(root).as_posix() for p in paths]
    bib_rel = None
    if bib is not None:
        try:
            bib_rel = bib.resolve().relative_to(root).as_posix()
        except ValueError:
            raise _fail(
                f"error: --bib must be inside the paper's folder {root}", 2
            ) from None
    skipped: dict[str, str] = {}
    try:
        files = _read_project(
            root, None, lambda m: typer.echo(f"warning: {m}", err=True), skipped
        )
    except OSError as e:
        raise _fail(f"error: cannot read project: {e}", 2) from None
    if not any(p.endswith(".tex") for p in files):
        raise _fail(f"error: no .tex file found under {root}", 2)
    try:
        settings = load_settings(config)
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as e:
        raise _fail(
            f"error: invalid config: {type(e).__name__}: {e}".splitlines()[0], 2
        ) from None
    settings.slots.auto_cite = True
    # a batch run waits for an embedding server that went away (it may be restarted)
    # instead of going on without vector search
    settings.embedding.wait_seconds = max(settings.embedding.wait_seconds, 300.0)
    # the same for the models: an unreachable DeepSeek pauses the run (and stops it,
    # with everything kept, if it stays away) instead of weakening every answer
    for m in (settings.fast_llm, settings.judge_llm):
        m.wait_seconds = max(m.wait_seconds, 300.0)
    if no_cache:
        settings.llm_cache = False
    if record is not None and replay is not None:
        raise _fail("error: give --record or --replay, not both", 2)
    try:
        deps = build_deps(settings)
    except RuntimeError as e:
        raise _fail(f"error: {e}", 2) from None
    except Exception as e:  # noqa: BLE001
        raise _fail(f"error: {type(e).__name__}: {e}".splitlines()[0], 2) from None
    replies = None
    if record is not None or replay is not None:
        from citescout.llm import ReplyLog

        replies = ReplyLog(record or replay, reuse=replay is not None)
        for llm in {
            id(deps.fast_llm): deps.fast_llm,
            id(deps.judge_llm): deps.judge_llm,
        }.values():
            if hasattr(llm, "replies"):
                llm.replies = replies
        from citescout.llm import RecordedEmbedder
        from citescout.pipeline.rerank import RecordedReranker

        deps.embedder = RecordedEmbedder(deps.embedder, replies)
        if deps.reranker is not None:
            deps.reranker = RecordedReranker(deps.reranker, replies)
    try:
        require_index(deps, settings)
    except NoIndexError as e:
        asyncio.run(deps.aclose())
        raise _fail(f"error: {e}", 2) from None

    async def run():
        try:
            plan = await plan_scan(files, deps, settings, audit=False, only=only)
            plan.before = cutoff
            for note in plan.notes:
                typer.echo(f"note: {note}", err=True)
            candidates = sum(len(c) for c in plan.chunks)
            if candidates == 0:
                raise _fail(
                    "nothing to do: no sentence without a citation was found", 0
                )
            # by default enough for the whole paper: a paper has fewer citation spots
            # to search than sentences (0.5 per sentence, the earlier default, ended
            # a run after 212 of a paper's 299 sentences)
            spots = max_spots or min(600, max(20, candidates))
            tokens = plan.estimate_tokens(0, spots, "slots", escalate=escalate)
            shown_usd = estimate_dollars(tokens, settings)
            limit_usd = (
                max_usd if max_usd is not None else runs.default_limit(shown_usd)
            )
            per_file: dict[str, int] = {}
            for chunk in plan.chunks:
                for n in chunk:
                    f = plan.positions[n][0] if n < len(plan.positions) else "?"
                    per_file[f] = per_file.get(f, 0) + 1
            scope = "the files given" if only else "the whole paper"
            typer.echo(
                f"{root.name}: {scope}; {candidates} sentences to analyse, up to {spots} "
                f"citation spots searched (--max-spots).\nFiles:\n"
                + "\n".join(f"  {f} ({n} sentences)" for f, n in per_file.items())
                + f"\nCost: {estimate_text(tokens, settings)}. The run stops by "
                f"itself, keeping its work, above ${limit_usd:.2f} (--max-usd).",
                err=True,
            )
            # the .bib is settled before anything is spent, not after the run
            try:
                bib_file, bib_new, _note = ap.choose_bib(
                    files, flatten(files, plan.main), bib_rel
                )
                if not bib_new and ap.read_raw(root, bib_file) is None:
                    raise ValueError(f"{bib_file} is not readable as UTF-8")
            except ValueError as e:
                raise _fail(f"error: {e}", 2) from None
            # the paper's session and the journal of an unfinished run, if any
            ctx = build_project_context(files, plan.main)
            session_run = open_run(str(root), ctx, settings, llm=deps.fast_llm)
            journal = runs.open_journal(
                session_run,
                list(ctx.entries),
                settings,
                plan,
                cutoff=cutoff,
                escalate=escalate,
                frozen=apply_only,
                fresh=fresh,
            )
            if journal is not None:
                state["journal"] = journal
                done_a, done_s = journal.kept
                if done_a or done_s:
                    typer.echo(
                        f"Kept from earlier runs of this paper: {done_a} sentence "
                        f"analyses and {done_s} citation spots. They are reused; only "
                        "the rest is done (and paid for). --fresh searches everything "
                        "again.",
                        err=True,
                    )
                if journal.set_aside:
                    typer.echo(
                        f"{journal.set_aside} kept citation spots are searched again: "
                        "the paper index has new papers since they were searched.",
                        err=True,
                    )
            if apply_only:
                if journal is None or journal.kept == (0, 0):
                    raise _fail(
                        "error: nothing is kept for this paper; run it without --apply",
                        2,
                    )
                typer.echo(
                    "--apply: writing what is finished; nothing more is run.", err=True
                )
            elif not yes:
                try:
                    ok = typer.confirm("Run it?", default=False, err=True)
                except typer.Abort:  # no terminal to answer on
                    ok = False
                if not ok:
                    raise _fail("cancelled; nothing was spent", 1)
            # the confirmation is the consent to this run's size: lift the safety cap
            # to what was shown (the cap charges every spot the agent's bound)
            bound = plan.estimate_tokens(0, spots, "slots")
            if escalate:
                bound += spots * agent_bound_per_claim(settings)
            need = math.ceil(bound / TOKENS_PER_CLAIM["pipeline"]) + deps.paid_claims
            settings.max_paid_claims = max(settings.max_paid_claims, need)
            if not apply_only:
                # ask every outside service one question before spending anything
                if settings.ablation.use_vectors:
                    down = await check_embedder(deps)
                    if down is not None:
                        raise _fail(
                            f"error: the embedding server does not answer ({down}); "
                            "vector search needs it. Nothing was spent.",
                            2,
                        )
                for line in await check_sources(deps):
                    typer.echo(f"outside source {line}", err=True)
                web_line = await check_web_search(deps)
                if web_line is not None:
                    typer.echo(f"outside source {web_line}", err=True)
            started = time.monotonic()

            state["run"] = session_run

            def tick(spent: float, _counter) -> None:
                done = len(session_run.session.events) if session_run else 0
                mins = (time.monotonic() - started) / 60
                typer.echo(
                    f"  {mins:.0f} min: {done} spots done, ${spent:.2f} used", err=True
                )

            def dump_tasks() -> None:
                """`kill -USR1 <pid>`: what every unfinished task is waiting on."""
                rows: dict[str, int] = {}
                for t in asyncio.all_tasks():
                    frames = t.get_stack(limit=3)
                    where = " < ".join(
                        f"{Path(f.f_code.co_filename).name}:{f.f_lineno} {f.f_code.co_name}"
                        for f in reversed(frames)
                    )
                    rows[where or "(not started)"] = (
                        rows.get(where or "(not started)", 0) + 1
                    )
                typer.echo(f"-- {len(asyncio.all_tasks())} tasks:", err=True)
                for where, n in sorted(rows.items(), key=lambda x: -x[1]):
                    typer.echo(f"  {n:3} x {where}", err=True)

            try:
                asyncio.get_running_loop().add_signal_handler(
                    signal.SIGUSR1, dump_tasks
                )
            except (NotImplementedError, ValueError, RuntimeError):
                # no signal handlers here (Windows, or not the main thread)
                pass
            try:
                report, c = await runs.guarded_scan(
                    plan, deps, settings, limit_usd=limit_usd, on_tick=tick,
                    every=PROGRESS_EVERY, max_claims=spots, max_audit=0, mode="slots",
                    escalate=escalate, session_run=session_run, journal=journal,
                )  # fmt: skip
            except runs.OverBudget as e:
                state["stop"] = f"{e} (--max-usd)"
                raise
            prompt = c.cache_hit + c.cache_miss
            cached = (
                f", {100 * c.cache_hit / prompt:.0f}% of prompt tokens from the "
                "provider's cache"
                if prompt
                else ""
            )
            cost = (
                f"${estimate_usd(c.tokens, settings, c.cache_hit, c.cache_miss):.2f} "
                f"({c.tokens:,} tokens, {(time.monotonic() - started) / 60:.0f} min"
                f"{cached}"
                + (f"; {replies.summary()}" if replies is not None else "")
                + ")"
            )
            searches = getattr(deps.tools, "searches", 0)
            if searches:
                from citescout.sources.websearch import search_fee

                fee, via = search_fee(
                    getattr(deps.tools, "web", None), searches, settings.web_search
                )
                cost += f" + {searches} web searches (${fee:.2f}" + (
                    f"; {via})" if via else ")"
                )
            return plan, report, cost
        finally:
            await deps.aclose()
            if replies is not None:
                replies.close()

    state: dict = {}
    try:  # a kill (SIGTERM) is an interruption like Ctrl-C
        signal.signal(signal.SIGTERM, signal.default_int_handler)
    except ValueError:  # not the main thread
        pass

    def stop_reason(e: BaseException) -> BaseException | None:
        """The interruption inside `e` (task groups wrap it), if it is one."""
        if isinstance(e, (KeyboardInterrupt, llm_mod.ServiceGone)):
            return e
        if isinstance(e, BaseExceptionGroup):
            for sub in e.exceptions:
                found = stop_reason(sub)
                if found is not None:
                    return found
        return None

    try:
        plan, report, cost = asyncio.run(run())
    except (TooManyClaimsError, PaidClaimsCapError, ValueError) as e:
        raise _fail(f"error: {e}", 2) from None
    except BaseException as e:
        stop = stop_reason(e)
        over = isinstance(e, runs.OverBudget) and state.get("stop")
        if stop is None and not over:
            raise
        j = state.get("journal")
        kept = j.kept if j is not None else (0, 0)
        if over:
            why = f"Stopped: {state['stop']}."
        elif isinstance(stop, llm_mod.ServiceGone):
            why = f"Stopped: {stop}."
        else:
            why = "Interrupted."
        typer.echo(
            f"\n{why} Nothing was written to your paper.\n"
            f"Kept: {kept[0]} sentence analyses and {kept[1]} citation spots.\n"
            "Run the same command again to continue where it stopped, or add --apply "
            "to write what is finished now.",
            err=True,
        )
        raise typer.Exit(130) from None
    try:
        cplan = ap.plan_citations(
            report,
            root,
            files,
            flatten(files, plan.main),
            bib=bib_rel,
            mentions=ap.mentions_of(plan),
        )
    except ValueError as e:
        raise _fail(f"error: {e}", 2) from None
    if cplan.bib_file and cplan.bib_file in cplan.texts:
        # preprints known by surnames only get their authors' full names (arXiv API)
        from citescout.bib_names import complete_preprint_authors
        from citescout.cache import Cache
        from citescout.http import HttpClient
        from citescout.sources.arxiv import ArxivSource

        async def names() -> tuple[str, int]:
            cache = Cache(settings.cache_path)
            http = HttpClient(cache, settings.contact_email)
            try:
                return await complete_preprint_authors(
                    cplan.texts[cplan.bib_file],
                    {i.key for i in cplan.inserted if i.new_entry},
                    ArxivSource(http).by_id,
                )
            finally:
                await http.aclose()
                cache.close()

        try:
            text, n_named = asyncio.run(names())
        except Exception as e:  # noqa: BLE001 - names are a nicety, never a failure
            text, n_named = cplan.texts[cplan.bib_file], 0
            cplan.notes.append(
                f"preprint author names not completed: {type(e).__name__}"
            )
        cplan.texts[cplan.bib_file] = text
        if n_named:
            cplan.notes.append(
                f"{n_named} preprint entries got their authors' full names from arXiv"
            )
    # what the engine did: the routes the spots took (also for the owner's checks)
    routes = [r.route for it in report.items for r in it.slot_results if r.route]
    if routes:
        first = Counter(r[0] for r in routes)
        cplan.notes.append(
            f"engine: {len(routes)} spots searched; first step: "
            + ", ".join(f"{k} {n}" for k, n in sorted(first.items()))
            + f"; to the search agent: {sum(1 for r in routes if 'agent' in r)}"
            + f"; answered from the paper's name memory: {first.get('memory', 0)}"
        )
    # a last look at the planned files, before anything is written
    cplan.notes += ap.check_plan(
        cplan, {f: t for f, t in files.items() if f.endswith(".bib")}
    )
    off = deps.http.switched_off() if getattr(deps, "http", None) is not None else []
    if off:
        cplan.notes.append(
            "outside sources switched off during the run (they kept failing): "
            + ", ".join(off)
        )
    if report.unread_sentences:
        cplan.notes.append(
            f"**{report.unread_sentences} of {report.candidate_sentences} sentences "
            "were not read**: the run reached its limit of citation spots. Run the "
            "same command again with a higher --max-spots; the finished work is kept "
            "and only the rest is done"
        )
    if report.skipped_claims:
        cplan.notes.append(
            f"{report.skipped_claims} citation spots were not searched (limit --max-spots)"
        )
    if dry_run:
        typer.echo(ap.diff_text(cplan))
        written, changed, backup = [], [], None
    else:
        written, changed, backup = ap.write_plan(cplan)
        if state.get("run") is not None and written:
            # only now do the chosen papers become "inserted" in the paper's session
            state["run"].commit_inserts(
                {i.key for i in cplan.inserted if i.file in written}
            )
            state["run"].note_written({i.key for i in cplan.inserted if i.new_entry})
        if state.get("journal") is not None and not changed:
            # The run is complete and written. Its work stays, so the same command
            # later pays only for what is new or changed: a spot left open is answered
            # from here, a sentence that got its citation is no longer a candidate. The
            # entries just written do not change the scope (`SessionRun.scope_of`).
            state["journal"].compact()
    text = ap.report_md(cplan, written, changed, backup, dry_run=dry_run, cost=cost)
    state_dir = root / ap.STATE_DIR
    state_dir.mkdir(exist_ok=True)
    if not (state_dir / ".gitignore").exists():
        (state_dir / ".gitignore").write_text("*\n")
    report_path = state_dir / ("report-dry-run.md" if dry_run else "report.md")
    report_path.write_text(text, encoding="utf-8")
    (state_dir / ("result-dry-run.json" if dry_run else "result.json")).write_text(
        ap.result_json(
            cplan, written, cost, before=cutoff.isoformat() if cutoff else ""
        ),
        encoding="utf-8",
    )
    (state_dir / ("spots-dry-run.json" if dry_run else "spots.json")).write_text(
        ap.spots_json(report), encoding="utf-8"
    )
    for line in text.splitlines()[2:12]:
        if line.startswith("- "):
            typer.echo(line[2:].replace("**", ""))
    typer.echo(f"Report: {report_path}")
    if changed:
        raise typer.Exit(1)


@app.command("mcp")
def mcp_command(
    config: Annotated[
        Path | None, typer.Option("--config", help="Path to a config file.")
    ] = None,
) -> None:
    """Run the MCP server on stdio (Claude Code, Cursor, VS Code Copilot)."""
    try:
        import mcp.server.fastmcp  # noqa: F401 - the optional extra

        from citescout.mcp_server import serve
    except ImportError:
        typer.echo("the mcp command needs: pip install 'citescout[mcp]'", err=True)
        raise typer.Exit(2) from None
    try:
        settings = load_settings(config)
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as e:
        raise _fail(
            f"error: invalid config: {type(e).__name__}: {e}".splitlines()[0], 2
        ) from None
    try:
        serve(settings)
    except RuntimeError as e:
        raise _fail(f"error: {e}", 2) from None


@app.command("serve")
def serve_command(
    port: Annotated[
        int, typer.Option("--port", min=1, max=65535, help="Port on 127.0.0.1.")
    ] = 47321,
    show_token: Annotated[
        bool,
        typer.Option(
            "--show-token", help="Print the API token for the extensions and exit."
        ),
    ] = False,
    config: Annotated[
        Path | None, typer.Option("--config", help="Path to a config file.")
    ] = None,
) -> None:
    """Run the local HTTP API for the VS Code and Overleaf extensions (127.0.0.1 only)."""
    from citescout.api.auth import load_or_create_token

    if show_token:
        typer.echo(load_or_create_token())
        return
    try:
        import starlette  # noqa: F401 - the optional extra
        import uvicorn  # noqa: F401

        from citescout.api.server import PortInUseError, serve
    except ImportError:
        typer.echo("the serve command needs: pip install 'citescout[serve]'", err=True)
        raise typer.Exit(2) from None
    try:
        settings = load_settings(config)
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as e:
        raise _fail(
            f"error: invalid config: {type(e).__name__}: {e}".splitlines()[0], 2
        ) from None
    try:
        serve(settings, load_or_create_token(), port=port)
    except PortInUseError as e:
        raise _fail(f"error: {e}", 1) from None
    except RuntimeError as e:
        raise _fail(f"error: {e}", 2) from None


@app.command()
def scan(
    path: Annotated[Path, typer.Argument(help="A .tex file or a project directory.")],
    bib: Annotated[
        Path | None, typer.Option("--bib", help="A .bib file to use or add.")
    ] = None,
    mode: Annotated[
        Literal["pipeline", "agent", "slots"] | None,
        typer.Option(
            "--mode",
            help="Engine mode (default: slots; without a local index: pipeline). "
            "slots = one answer per citation spot (default); "
            "pipeline = fixed local pipeline; agent = Crawler.",
            show_default=False,
        ),
    ] = None,
    max_claims: Annotated[
        int, typer.Option("--max-claims", min=0, help="Claims to search.")
    ] = 20,
    max_audit: Annotated[
        int, typer.Option("--max-audit", min=0, help="Citations to support-check.")
    ] = 50,
    out: Annotated[
        Path | None, typer.Option("--out", help="Report file: .md or .json.")
    ] = None,
    json_out: Annotated[
        bool, typer.Option("--json", help="Print the v1 JSON result, not Markdown.")
    ] = False,
    no_audit: Annotated[
        bool, typer.Option("--no-audit", help="Do not audit existing citations.")
    ] = False,
    suggest_cited: Annotated[
        bool,
        typer.Option("--suggest-cited", help="Also suggest for already-cited claims."),
    ] = False,
    yes: Annotated[
        bool, typer.Option("--yes", help="Accepted for scripts; never prompts.")
    ] = False,
    escalate: Annotated[
        bool,
        typer.Option(
            "--escalate/--no-escalate",
            help="Slots mode: send spots the first route could not fill to the "
            "search agent (on by default; --no-escalate turns it off).",
        ),
    ] = True,
    config: Annotated[
        Path | None, typer.Option("--config", help="Path to a config file.")
    ] = None,
    debug: Annotated[
        bool, typer.Option("--debug", help="Show tracebacks and debug logs.")
    ] = False,
) -> None:
    """Audit the citations of a paper and suggest references for uncited claims."""
    from citescout.api.adapters import scan_result
    from citescout.scan import CALLS_PER_SLOT, estimate_text, plan_scan, run_scan
    from citescout.scan_report import render_markdown

    _configure_logging(debug)
    if not path.exists():
        raise _fail(f"error: no such path: {path}", 2)
    if out is not None:
        if out.suffix not in (".md", ".json"):
            raise _fail("error: --out must end in .md or .json", 2)
        if not out.parent.is_dir():
            raise _fail(f"error: directory for --out does not exist: {out.parent}", 2)
    skipped: dict[str, str] = {}
    try:
        files = _read_project(
            path, bib, lambda m: typer.echo(f"warning: {m}", err=True), skipped
        )
    except OSError as e:
        raise _fail(f"error: cannot read project: {e}", 2) from None
    if path.is_file() and path.name in skipped:
        raise _fail(f"error: main file {path.name} skipped: {skipped[path.name]}", 2)
    if not any(p.endswith(".tex") for p in files):
        raise _fail(f"error: no .tex file found under {path}", 2)
    try:
        settings = load_settings(config)
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as e:
        raise _fail(
            f"error: invalid config: {type(e).__name__}: {e}".splitlines()[0], 2
        ) from None
    try:
        deps = build_deps(settings)
    except RuntimeError as e:
        raise _fail(f"error: {e}", 2) from None
    except Exception as e:  # noqa: BLE001
        raise _fail(f"error: {type(e).__name__}: {e}".splitlines()[0], 2) from None

    mode = resolve_mode(mode, deps.index is not None)
    if mode == "slots":
        try:
            require_index(deps, settings)
        except NoIndexError as e:
            raise _fail(f"error: {e}", 2) from None

    async def run():
        try:
            plan = await plan_scan(
                files,
                deps,
                settings,
                audit=not no_audit,
                suggest_cited=suggest_cited,
                main=path.name if path.is_file() else None,
            )
            for note in plan.notes:
                typer.echo(f"warning: {note}", err=True)
            claims = 0 if plan.suggestions_skipped else max_claims
            slots_mode = mode == "slots"
            audits = min(
                plan.audit_sentences if slots_mode else plan.audit_judgements,
                max_audit,
            )
            calls = plan.llm_calls_upper_bound(max_audit, claims, mode)
            detection = plan.detection_chunks if claims else 0
            tokens = plan.estimate_tokens(max_audit, claims, mode, escalate=escalate)
            if slots_mode:
                head = (
                    f"{len(plan.sentences)} sentences; estimated model calls: "
                    f"{audits} analyses of cited sentences (--max-audit counts cited "
                    "sentences in slots mode, not individual citations) + "
                    f"{plan.audit_records(max_audit)} support judgements + up to "
                    f"{plan.slot_analyses(claims)} analyses of uncited sentences + up "
                    f"to {claims * CALLS_PER_SLOT} for the citation spots searched "
                    f"(--max-claims {max_claims}).\n"
                )
            else:
                head = (
                    f"{len(plan.sentences)} sentences; {audits} existing citations "
                    f"to check; at most {detection} claim-detection calls; max "
                    f"claims to search: {claims} (--max-claims {max_claims}).\n"
                )
            typer.echo(
                head + f"Cost: {estimate_text(tokens, settings)}; "
                f"{calls} model calls ({'upper' if slots_mode else 'lower'} bound).",
                err=True,
            )
            started = time.monotonic()
            session_run = None
            if slots_mode:
                from citescout.api.sessions import open_run
                from citescout.pipeline.context import build_project_context

                ctx = build_project_context(
                    files, path.name if path.is_file() else plan.main
                )
                # the paper's session continues across scans: keyed by the main file
                session_run = open_run(
                    str(path.resolve()), ctx, settings, llm=deps.fast_llm
                )
            report = await run_scan(
                plan,
                deps,
                settings,
                max_claims=claims,
                max_audit=max_audit,
                mode=mode,
                escalate=escalate,
                session_run=session_run,
            )
            return plan, report, time.monotonic() - started
        finally:
            await deps.aclose()

    try:
        plan, report, seconds = asyncio.run(run())
    except ValueError as e:
        raise _fail(f"error: {e}", 2) from None
    except PaidClaimsCapError as e:
        raise _fail(f"error: {e}", 2) from None
    except Exception as e:
        if debug:
            raise
        raise _fail(f"error: {type(e).__name__}: {e}".splitlines()[0], 1) from None

    typer.echo(
        f"{report.planned_claims} claims planned, "
        f"{report.planned_claims - report.skipped_claims} searched, "
        f"{report.skipped_claims} skipped (over --max-claims)",
        err=True,
    )
    name = str(path)
    if json_out or (out is not None and out.suffix == ".json"):
        text = scan_result(report, plan, seconds=seconds).model_dump_json(indent=2)
    else:
        text = render_markdown(report, plan, name)
    if out is None:
        typer.echo(text)
        return
    try:
        out.write_text(text + "\n", encoding="utf-8")
    except OSError as e:
        raise _fail(f"error: cannot write {out}: {e}", 2) from None
