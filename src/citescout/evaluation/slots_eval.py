"""Per-spot evaluation of the slots engine against today's pipeline/agent baselines.

Designated spots (a named thing) and open spots (a class or a claim) are scored
separately; no number pools them. Outcomes with no paper are reported as a status
distribution, not as misses.
"""

from __future__ import annotations

import asyncio
import dataclasses
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from citescout.config import Settings
from citescout.evaluation.items import EvalItem
from citescout.evaluation.runner import excluded_leaks
from citescout.evaluation.score import RecRow, rec_row
from citescout.evaluation.slots_dataset import Spot, bib_key
from citescout.index.db import title_key
from citescout.llm import count_tokens
from citescout.models import ClaimResult
from citescout.pipeline.context import ProjectContext
from citescout.slot_models import FORM_COUNTS, NOT_FOCUSED_NOTE, SlotResult

Mode = Literal["slots", "pipeline", "agent"]
Setting = Literal["cold", "warm"]


class LeakError(RuntimeError):
    """A result is the paper under evaluation: the run is invalid and stops."""


class RunAborted(RuntimeError):
    """A spot failed in a way every later spot would too (the paid-claims cap, a
    rejected API key, an unknown model, no index): the run stops instead of
    writing error rows."""


def _is_fatal(e: BaseException) -> bool:
    """Errors that abort the run: the paid-claims cap, no index, and every API
    error the pipeline treats as fatal (`llm.is_fatal_llm_error`: bad key, no
    balance, no permission, unknown model, bad request)."""
    from citescout.api.service import NoIndexError
    from citescout.llm import is_fatal_llm_error
    from citescout.pipeline.run import PaidClaimsCapError

    return isinstance(e, PaidClaimsCapError | NoIndexError) or is_fatal_llm_error(e)


def spot_deps(deps):
    """The deps of one spot: shared clients, a fresh paid-claim count (as the MCP
    server does per call), so `max_paid_claims` caps each spot, not the run. The
    tool lookup (Wikidata / GitHub) is not cutoff-aware, so it is never used here."""
    if dataclasses.is_dataclass(deps) and not isinstance(deps, type):
        return dataclasses.replace(deps, paid_claims=0, tools=None)
    return deps


class CandRow(BaseModel):
    rec: RecRow
    confirmed: bool | None = None  # slots: the property was confirmed


class SpotOutcome(BaseModel):
    spot_id: str
    paper: str = ""
    split: str = ""
    mode: str
    setting: str
    designated: bool | None = None  # from the label; None: unlabelled
    form: str = ""
    status: str = "none_found"  # baselines: found / none_found
    cands: list[CandRow] = []
    n_pages: int = 0
    gold_nodes: list[list[str]] = []  # per gold reference: nodes[0] is its own node
    gold_page: bool = False
    gold_keys: list[str] = []  # bib keys of the gold (warm reuse check)
    existing_key: str | None = None
    reuse_correct: bool | None = None  # reuse_existing: the entry is the gold or a twin
    gold_in_bib: bool = False  # warm: the bibliography holds the gold (or a twin)
    tokens: int = 0
    seconds: float = 0.0
    error: str | None = None
    # the scored slot's route (see SlotResult.route) and agent use; rows written
    # before escalation existed have none of these
    route: list[str] = []
    agent_steps: int = 0
    agent_tools: list[str] = []
    agent_rejections: int = 0
    agent_effort: str = ""
    agent_stopped: str = ""  # how the agent's run ended (answer, give_up, steps, ...)
    agent_last_step: bool = False  # it got the forced last turn


# --- running one spot -----------------------------------------------------------------


def _eval_item(spot: Spot) -> EvalItem:
    """The spot's exclusions in the form `runner.excluded_leaks` checks."""
    return EvalItem(
        id=spot.id,
        kind="sentence",
        text=spot.sentence,
        truth=[],
        published_before=spot.paper_date,
        exclude=spot.exclude,
        exclude_keys=spot.exclude_keys,
    )


def _distance(slot: SlotResult, at: int, offset: int) -> int:
    a, b = (offset + x for x in slot.slot.span)
    return 0 if a <= at <= b else min(abs(at - a), abs(at - b))


def pick_slot(parts: list, at: int) -> SlotResult | None:
    """The slot whose anchor is nearest to the removed markers (`SentenceSlots` list)."""
    best, best_d = None, None
    for part in parts:
        for s in part.slots:
            if NOT_FOCUSED_NOTE in s.notes:
                continue  # the engine did not search it (focus_at)
            d = _distance(s, at, part.offset)
            if best_d is None or d < best_d:
                best, best_d = s, d
    return best


def merge_recs(res: list[ClaimResult]) -> list:
    """Top recommendations of all claims merged in rank order (rank 1 of every claim,
    then rank 2, ...), without repeats."""
    out, seen = [], set()
    for rank in range(max((len(c.recommendations) for c in res), default=0)):
        for c in res:
            if rank < len(c.recommendations):
                r = c.recommendations[rank]
                k = rec_row(r)
                key = k.node or k.key
                if key not in seen:
                    seen.add(key)
                    out.append(r)
    return out


def base_outcome(spot: Spot, mode: str, setting: str) -> SpotOutcome:
    gold_keys = []
    for g in spot.gold:
        gold_keys += [bib_key(r) for r in [g.ref_id, *g.twin_ref_ids] if r]
    return SpotOutcome(
        spot_id=spot.id,
        paper=spot.paper,
        split=spot.split,
        mode=mode,
        setting=setting,
        designated=spot.label.designated if spot.label else None,
        form=spot.label.form if spot.label else "",
        gold_nodes=[g.nodes for g in spot.gold],
        gold_page=any(g.is_page for g in spot.gold),
        gold_keys=list(dict.fromkeys(gold_keys)),
    )


def reuse_matches(
    out: SpotOutcome, spot: Spot, entry: dict | None, rec_row_: RecRow | None
) -> bool:
    """The reused bibliography entry is the gold or a same-work twin: by reference id,
    then DOI / title key, then index nodes."""
    if out.existing_key in out.gold_keys:
        return True
    if entry:
        doi = (entry.get("doi") or "").lower()
        key = title_key(entry.get("title") or "")
        for g in spot.gold:
            if doi and g.doi and doi == g.doi.lower():
                return True
            if key and key == title_key(g.title):
                return True
    return bool(rec_row_ and rec_row_.node and rec_row_.node in _gold_nodes(out))


async def run_spot(
    spot: Spot,
    deps,
    settings: Settings,
    *,
    setting: Setting,
    mode: Mode,
    bib: dict[str, dict] | None,
    doc_title: str = "",
) -> SpotOutcome:
    """One spot through the engine; cutoff = the citing paper's date, the citing
    paper excluded as for an EvalItem. Raises LeakError when a result is the citing
    paper. `bib` (warm): the citing paper's other references. `doc_title`: the
    citing paper's title (slots mode: part of the open slots' vector query)."""
    exclude, keys = frozenset(spot.exclude), frozenset(spot.exclude_keys)
    if not exclude and not keys:
        raise ValueError(f"{spot.id}: refusing to run with an empty exclusion")
    deps = spot_deps(deps)  # paid claims are counted per spot
    out = base_outcome(spot, mode, setting)
    t0 = time.monotonic()
    recs: list = []
    confirmed: list[bool | None] = []
    all_recs: list = []
    with count_tokens() as tokens:
        if mode == "slots":
            from citescout.pipeline.slot_run import find_slots

            project = (
                ProjectContext(entries=bib or {}) if setting == "warm" and bib else None
            )
            parts = await find_slots(
                spot.sentence,
                deps,
                settings,
                project=project,
                published_before=spot.paper_date,
                exclude=exclude,
                exclude_keys=keys,
                context_before=spot.previous,
                context_after=spot.following,
                doc_title=doc_title,
                focus_at=spot.removed_at,
            )
            all_recs = [c.rec for p in parts for s in p.slots for c in s.candidates]
            slot = pick_slot(parts, spot.removed_at)
            if slot is not None:
                out.status = slot.status
                recs = [c.rec for c in slot.candidates]
                confirmed = [c.property_confirmed for c in slot.candidates]
                out.n_pages = len(slot.pages)
                out.route = list(slot.route)
                if slot.agent is not None:
                    out.agent_steps = slot.agent.steps
                    out.agent_tools = list(slot.agent.tools)
                    out.agent_rejections = slot.agent.rejections
                    out.agent_effort = slot.agent.effort
                    out.agent_stopped = slot.agent.stopped
                    out.agent_last_step = slot.agent.last_step
                out.existing_key = slot.existing_key
                if slot.status == "reuse_existing":
                    out.reuse_correct = reuse_matches(
                        out,
                        spot,
                        (bib or {}).get(slot.existing_key or ""),
                        rec_row(recs[0]) if recs else None,
                    )
        else:
            from citescout.pipeline.run import find_citations

            res = await find_citations(
                spot.sentence,
                deps,
                settings,
                spot.paper_date,
                mode=mode,
                exclude=exclude,
                exclude_keys=keys,
            )
            recs = all_recs = merge_recs(res)
            confirmed = [None] * len(recs)
            out.status = "found" if recs else "none_found"
    out.gold_in_bib = any(k in (bib or {}) for k in out.gold_keys)
    out.cands = [CandRow(rec=rec_row(r), confirmed=c) for r, c in zip(recs, confirmed)]
    out.seconds = time.monotonic() - t0
    out.tokens = tokens.tokens
    item = _eval_item(spot)
    leaked = [r for r in all_recs if excluded_leaks(item, [rec_row(r)])]
    if leaked:
        names = "; ".join(f"{r.paper.title!r} ({rec_row(r).node})" for r in leaked[:3])
        raise LeakError(
            f"spot {spot.id}: {len(leaked)} result(s) are the paper under evaluation: {names}"
        )
    return out


# --- scoring --------------------------------------------------------------------------


def _gold_nodes(o: SpotOutcome) -> set[str]:
    return {n for ns in o.gold_nodes for n in ns}


def _own_nodes(o: SpotOutcome) -> set[str]:
    return {ns[0] for ns in o.gold_nodes if ns}


def _first_node(o: SpotOutcome) -> str | None:
    return o.cands[0].rec.node if o.cands else None


def _mean(xs: list[float]) -> float | None:
    return sum(xs) / len(xs) if xs else None


def _rate(n: int, d: int) -> float | None:
    return n / d if d else None


def _thing(o: SpotOutcome) -> bool:
    if o.status == "reuse_existing":
        return bool(o.reuse_correct)
    return bool(o.cands) and _first_node(o) in _gold_nodes(o)


def _document(o: SpotOutcome) -> bool:
    if o.status == "reuse_existing":
        return bool(o.reuse_correct)
    return bool(o.cands) and _first_node(o) in _own_nodes(o)


def _hit_at(o: SpotOutcome, k: int) -> bool:
    return any(c.rec.node in _gold_nodes(o) for c in o.cands[:k])


def _wrong(o: SpotOutcome) -> bool:
    if o.status == "reuse_existing":
        return not o.reuse_correct
    return o.status == "found" and bool(o.cands) and not _thing(o)


ROUTE_HIT_K = 5  # the open-spot hit of the "By route" table


class RouteStats(BaseModel):
    """One route of a group: its spots, those with the gold in the index, the hits
    (thing@1 for designated spots, hit@5 for open ones) and tokens per spot."""

    route: str
    spots: int = 0
    gold_in_index: int = 0
    hits: int = 0
    tokens_per_spot: float | None = None


class GroupStats(BaseModel):
    split: str
    mode: str
    setting: str
    kind: Literal["designated", "open"]
    spots: int = 0  # every spot of the group, failed ones included (as misses)
    errors: int = 0
    gold_outside_index: int = 0
    statuses: dict[str, int] = {}
    tokens_per_spot: float | None = None
    seconds_per_spot: float | None = None
    by_route: list[RouteStats] = []
    # designated (denominator: gold in the index, or a reuse of a draft entry)
    thing_at_1: float | None = None
    document_at_1: float | None = None
    wrong_thing_rate: float | None = None
    page_outcome_precision: float | None = None
    page_outcome_recall: float | None = None
    # open
    hit_at_k: dict[int, float | None] = {}
    confirmed_share: float | None = None
    list_size_error: float | None = None
    # warm
    reuse_precision: float | None = None
    reuse_recall: float | None = None


class PairComparison(BaseModel):
    """Two runs (mode/setting) compared on the spots both have a row for."""

    split: str
    a: str  # "mode/setting"
    b: str
    common: int
    groups: list[GroupStats]


class SlotsReport(BaseModel):
    groups: list[GroupStats]  # each run on all of its own spots
    # each pair of runs of a split on the spots common to the pair
    pairs: list[PairComparison] = []
    # per split: spots common to every run, and the number of runs
    common_spots: dict[str, int] = {}
    runs: dict[str, int] = {}


def _designated(rows: list[SpotOutcome], g: GroupStats) -> None:
    scored = [o for o in rows if _gold_nodes(o) or o.status == "reuse_existing"]
    g.thing_at_1 = _rate(sum(map(_thing, scored)), len(scored))
    g.document_at_1 = _rate(sum(map(_document, scored)), len(scored))
    g.wrong_thing_rate = _rate(sum(map(_wrong, scored)), len(scored))
    flagged = [o for o in rows if o.status == "needs_non_paper_source"]
    g.page_outcome_precision = _rate(
        sum(1 for o in flagged if o.gold_page), len(flagged)
    )
    pages = [o for o in rows if o.gold_page]
    g.page_outcome_recall = _rate(
        sum(1 for o in pages if o.status == "needs_non_paper_source"), len(pages)
    )


def _open(rows: list[SpotOutcome], g: GroupStats, ks: tuple[int, ...]) -> None:
    scored = [o for o in rows if _gold_nodes(o)]
    for k in ks:
        g.hit_at_k[k] = _rate(
            sum(1 for o in scored if _hit_at(o, k)),
            len(scored),
        )
    cands = [c for o in rows for c in o.cands if c.confirmed is not None]
    g.confirmed_share = _rate(sum(1 for c in cands if c.confirmed), len(cands))
    errs = []
    for o in rows:
        if o.status in ("found", "none_found") and o.form in FORM_COUNTS:
            lo, hi = FORM_COUNTS[o.form]  # type: ignore[index]
            n = len(o.cands)
            errs.append(max(lo - n, n - hi, 0))
    g.list_size_error = _mean(errs)


def _by_route(rows: list[SpotOutcome], kind: str) -> list[RouteStats]:
    buckets: dict[str, list[SpotOutcome]] = {}
    for o in rows:
        buckets.setdefault(" → ".join(o.route) or "(none)", []).append(o)
    out = []
    for name, rs in sorted(buckets.items()):
        scored = [
            o
            for o in rs
            if _gold_nodes(o) or (kind == "designated" and o.status == "reuse_existing")
        ]
        hit = _thing if kind == "designated" else (lambda o: _hit_at(o, ROUTE_HIT_K))
        out.append(
            RouteStats(
                route=name,
                spots=len(rs),
                gold_in_index=sum(1 for o in rs if _gold_nodes(o)),
                hits=sum(1 for o in scored if hit(o)),
                tokens_per_spot=_mean([o.tokens for o in rs]),
            )
        )
    return out


def _run_name(mode: str, setting: str) -> str:
    return f"{mode}/{setting}"


def _groups(sp: str, srows: list[SpotOutcome], ks: tuple[int, ...]) -> list[GroupStats]:
    buckets: dict[tuple[str, str, str], list[SpotOutcome]] = {}
    for o in srows:
        key = (o.mode, o.setting, "designated" if o.designated else "open")
        buckets.setdefault(key, []).append(o)
    groups: list[GroupStats] = []
    for (mode, setting, kind), brows in sorted(buckets.items()):
        g = GroupStats(
            split=sp,
            mode=mode,
            setting=setting,
            kind=kind,  # type: ignore[arg-type]
            spots=len(brows),
            errors=sum(1 for o in brows if o.error),
            gold_outside_index=sum(1 for o in brows if not _gold_nodes(o)),
            statuses=dict(Counter("error" if o.error else o.status for o in brows)),
            tokens_per_spot=_mean([o.tokens for o in brows]),
            seconds_per_spot=_mean([o.seconds for o in brows]),
        )
        (_designated(brows, g) if kind == "designated" else _open(brows, g, ks))
        if mode == "slots":
            g.by_route = _by_route(brows, kind)
        if setting == "warm" and mode == "slots":
            reuse = [o for o in brows if o.status == "reuse_existing"]
            g.reuse_precision = _rate(
                sum(1 for o in reuse if o.reuse_correct), len(reuse)
            )
            avail = [o for o in brows if o.gold_in_bib]
            g.reuse_recall = _rate(
                sum(
                    1 for o in avail if o.status == "reuse_existing" and o.reuse_correct
                ),
                len(avail),
            )
        groups.append(g)
    return groups


def score(
    outcomes: list[SpotOutcome],
    ks: tuple[int, ...] = (5, 10),
    *,
    split: str = "all",
    pairwise: bool = True,
) -> SlotsReport:
    """Metrics per (split, mode, setting, designated | open); never pooled across
    splits or across the kinds. Unlabelled spots are not scored. Failed spots stay in
    the denominators as misses (counted in `errors`). `groups`: every run on all of
    its own spots. With `pairwise`, every pair of runs of a split is also compared
    on the spots common to that pair (`pairs`), so a run on a subset (agent mode on
    60 spots) never shrinks the comparison of two other runs.
    `split`: "dev", "test" or "all" (both, reported separately).
    """
    rows = [
        o
        for o in outcomes
        if o.designated is not None and (split == "all" or o.split == split)
    ]
    by_split: dict[str, list[SpotOutcome]] = {}
    for o in rows:
        by_split.setdefault(o.split, []).append(o)
    groups: list[GroupStats] = []
    pairs: list[PairComparison] = []
    common: dict[str, int] = {}
    runs: dict[str, int] = {}
    for sp, srows in sorted(by_split.items()):
        ids: dict[tuple[str, str], set[str]] = {}
        for o in srows:
            ids.setdefault((o.mode, o.setting), set()).add(o.spot_id)
        configs = sorted(ids)
        common[sp] = len(set.intersection(*ids.values())) if ids else 0
        runs[sp] = len(configs)
        groups += _groups(sp, srows, ks)
        if not pairwise:
            continue
        for i, a in enumerate(configs):
            for b in configs[i + 1 :]:
                shared = ids[a] & ids[b]
                prow = [
                    o
                    for o in srows
                    if (o.mode, o.setting) in (a, b) and o.spot_id in shared
                ]
                pairs.append(
                    PairComparison(
                        split=sp,
                        a=_run_name(*a),
                        b=_run_name(*b),
                        common=len(shared),
                        groups=_groups(sp, prow, ks),
                    )
                )
    return SlotsReport(groups=groups, pairs=pairs, common_spots=common, runs=runs)


def _fmt(x) -> str:
    return "n/a" if x is None else (f"{x:.2f}" if isinstance(x, float) else str(x))


def _tables(out: list[str], gs: list[GroupStats], sp: str, level: str) -> None:
    for kind in ("designated", "open"):
        kg = [g for g in gs if g.kind == kind]
        if not kg:
            continue
        out += [f"{level} {kind.capitalize()} spots ({sp})", ""]
        if kind == "designated":
            cols = [
                ("thing@1", "thing_at_1"),
                ("document@1", "document_at_1"),
                ("wrong-thing rate", "wrong_thing_rate"),
                ("page precision", "page_outcome_precision"),
            ]
        else:
            ks = sorted({k for g in kg for k in g.hit_at_k})
            cols = [(f"hit@{k}", ("hit", k)) for k in ks] + [
                ("confirmed share", "confirmed_share"),
                ("list size error", "list_size_error"),
            ]
        head = ["mode", "setting", "spots", "errors", "gold outside index"]
        head += [c for c, _ in cols]
        head += ["reuse precision", "reuse recall", "tokens/spot", "s/spot"]
        out.append("| " + " | ".join(head) + " |")
        out.append("|" + "---|" * len(head))
        for g in kg:
            vals = [
                g.hit_at_k.get(a[1]) if isinstance(a, tuple) else getattr(g, a)
                for _, a in cols
            ]
            row = [g.mode, g.setting, g.spots, g.errors, g.gold_outside_index, *vals]
            row += [g.reuse_precision, g.reuse_recall]
            row += [g.tokens_per_spot, g.seconds_per_spot]
            out.append("| " + " | ".join(_fmt(v) for v in row) + " |")
        out += ["", "Status distribution:", ""]
        for g in kg:
            dist = ", ".join(f"{k} {v}" for k, v in sorted(g.statuses.items()))
            out.append(f"- {g.mode}/{g.setting}: {dist or 'none'}")
        out.append("")
        hit = "thing@1" if kind == "designated" else f"hit@{ROUTE_HIT_K}"
        for g in kg:
            if not g.by_route:
                continue
            out += [f"By route: {g.mode}/{g.setting}, {kind} spots ({sp})", ""]
            head = ["route", "spots", "gold in index", hit, "tokens/spot"]
            out.append("| " + " | ".join(head) + " |")
            out.append("|" + "---|" * len(head))
            for r in g.by_route:
                row = [r.route, r.spots, r.gold_in_index, r.hits, r.tokens_per_spot]
                out.append("| " + " | ".join(_fmt(v) for v in row) + " |")
            out.append("")


def render_report(report: SlotsReport) -> str:
    """Markdown: per split, every run on all its spots, then every pair of runs on
    the spots common to the pair. Dev and test, designated and open are never
    pooled. `wrong-thing rate` counts confident answers only (`found` and reuse);
    `check_needed` is in the status distribution."""
    out = ["# Per-spot evaluation", ""]
    for sp in sorted({g.split for g in report.groups}):
        out += [f"# Split: {sp}", ""]
        out.append(
            f"{report.runs.get(sp, 0)} runs; {report.common_spots.get(sp, 0)} spots "
            "are common to all of them. Each run is first shown on all its spots; "
            "comparisons use the spots common to each pair. Failed spots count as "
            "misses."
        )
        out.append("")
        out += [f"## Each run on all its spots ({sp})", ""]
        _tables(out, [g for g in report.groups if g.split == sp], sp, "###")
        for p in report.pairs:
            if p.split != sp:
                continue
            out += [f"## {p.a} vs {p.b}: {p.common} common spots ({sp})", ""]
            _tables(out, p.groups, sp, "###")
    return "\n".join(out)


# --- resumable run ---------------------------------------------------------------------


def load_outcomes(
    path: Path, retry_errors: bool = False, repair: bool = False
) -> list[SpotOutcome]:
    """Parse the results file; a trailing partial line is ignored (and, with `repair`,
    removed). Error rows are dropped with `retry_errors`."""
    path = Path(path)
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    rows: list[SpotOutcome] = []
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            rows.append(SpotOutcome.model_validate_json(line))
        except ValidationError:
            if any(x.strip() for x in lines[i + 1 :]):
                raise
            break
    if retry_errors:
        rows = [r for r in rows if r.error is None]
    if repair:
        text = "".join(r.model_dump_json() + "\n" for r in rows)
        if text != path.read_text(encoding="utf-8"):
            path.write_text(text, encoding="utf-8")
    return rows


def estimate_usd(
    tokens: int, settings: Settings, cache_hit: int = 0, cache_miss: int = 0
) -> float:
    """Dollars for `tokens`. With the prompt-cache split known (`cache_hit` /
    `cache_miss` prompt tokens), hits are priced at the hit rate and the rest of the
    tokens are output; otherwise an 85/15 input/output split at the miss rate."""
    from citescout.scan import INPUT_SHARE

    e = settings.eval
    if cache_hit or cache_miss:
        out = max(0, tokens - cache_hit - cache_miss)
        return (
            cache_hit * e.price_per_mtok_in_hit
            + cache_miss * e.price_per_mtok_in
            + out * e.price_per_mtok_out
        ) / 1_000_000
    price = INPUT_SHARE * e.price_per_mtok_in + (1 - INPUT_SHARE) * e.price_per_mtok_out
    return tokens * price / 1_000_000


class RunSummary(BaseModel):
    ran: int = 0
    skipped_done: int = 0
    skipped_unlabelled: int = 0
    errors: int = 0
    stopped: str | None = None  # "max_spots" | "max_usd" | "leak" | "aborted"
    tokens: int = 0
    usd: float = 0.0


async def run_spots(
    spots: list[Spot],
    configs: list[tuple[Mode, Setting]],
    run_one: Callable[[Spot, Mode, Setting], object],
    out: Path,
    *,
    settings: Settings,
    concurrency: int = 4,
    retry_errors: bool = False,
    max_spots: int | None = None,
    max_usd: float | None = None,
) -> RunSummary:
    """Run every labelled (spot, mode, setting) not yet in `<out>/spots.jsonl`.

    `run_one(spot, mode, setting)` returns a SpotOutcome. Unlabelled spots are
    skipped. An ordinary failure becomes an error row; a LeakError stops the run and is
    raised once running spots finish (the run is invalid). The paid-claims cap and
    configuration errors (rejected key, unknown model, no index) stop the run too:
    no error row is written and `RunAborted` is raised with the reason. The estimated cost counts every row of the file (tokens x the
    configured price); when it exceeds `max_usd`, or `max_spots` new runs have
    started, no further run starts and the summary says why.
    """
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "spots.jsonl"
    rows = load_outcomes(path, retry_errors, repair=True)
    done = {(r.spot_id, r.mode, r.setting) for r in rows}
    summary = RunSummary(tokens=sum(r.tokens for r in rows))
    labelled = [s for s in spots if s.label is not None]
    summary.skipped_unlabelled = len(spots) - len(labelled)
    pairs = []
    for s in labelled:
        for mode, setting in dict.fromkeys(configs):
            if (s.id, mode, setting) in done:
                summary.skipped_done += 1
            else:
                pairs.append((s, mode, setting))
    lock, sem = asyncio.Lock(), asyncio.Semaphore(concurrency)
    f = open(path, "a", encoding="utf-8")  # noqa: ASYNC230, SIM115
    started = 0
    leaks: list[LeakError] = []
    aborts: list[BaseException] = []

    async def one(s: Spot, mode: Mode, setting: Setting) -> None:
        nonlocal started
        async with sem:
            if summary.stopped:
                return
            if max_spots is not None and started >= max_spots:
                summary.stopped = "max_spots"
                return
            if (
                max_usd is not None
                and estimate_usd(summary.tokens, settings) >= max_usd
            ):
                summary.stopped = "max_usd"
                return
            started += 1
            t0 = time.monotonic()
            try:
                row = await run_one(s, mode, setting)  # type: ignore[misc]
            except LeakError as e:
                leaks.append(e)
                summary.stopped = "leak"
                return
            except Exception as e:  # noqa: BLE001 - one bad spot must not stop the run
                if _is_fatal(e):
                    aborts.append(e)
                    summary.stopped = "aborted"
                    return
                row = base_outcome(s, mode, setting)
                row.status = "error"
                row.seconds = time.monotonic() - t0
                row.error = f"{type(e).__name__}: {e}"
        async with lock:
            f.write(row.model_dump_json() + "\n")
            f.flush()
            summary.ran += 1
            summary.errors += 1 if row.error else 0
            summary.tokens += row.tokens
            summary.usd = estimate_usd(summary.tokens, settings)

    try:
        await asyncio.gather(*(one(*p) for p in pairs))
    finally:
        f.close()
    if leaks:
        raise leaks[0]
    if aborts:
        e = aborts[0]
        raise RunAborted(
            f"{type(e).__name__}: {e} (spot runs already written are kept; fix the "
            "cause and rerun to continue)"
        ) from e
    summary.usd = estimate_usd(summary.tokens, settings)
    return summary


def git_commit() -> str | None:
    """`git rev-parse --short HEAD`, best effort."""
    import subprocess

    try:
        r = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() or None if r.returncode == 0 else None


def slots_run_metadata(
    settings: Settings,
    *,
    configs: list[tuple[str, str]],
    spots: int,
    split: str = "all",
    max_usd: float | None = None,
    max_spots: int | None = None,
    concurrency: int | None = None,
    spots_path: str | None = None,
) -> dict:
    return {
        "escalate": settings.slots.escalate,
        "agent_mode": settings.slots.agent_mode,
        "kind": "slots",
        "git_commit": git_commit(),
        "configs": [f"{m}/{s}" for m, s in configs],
        "modes": sorted({m for m, _ in configs}),
        "settings": sorted({s for _, s in configs}),
        "split": split,
        "max_usd": max_usd,
        "max_spots": max_spots,
        "concurrency": concurrency,
        "models": {
            "fast_llm": settings.fast_llm.model,
            "judge_llm": settings.judge_llm.model,
        },
        "llm_cache": settings.llm_cache,
        "ablation": settings.ablation.model_dump(),
        "index": {"path": str(settings.index.path)},
        "spots_path": spots_path,
        "spots": spots,
        "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def check_resume(meta: dict | None, settings: Settings) -> None:
    """Refuse to continue a run directory with other escalate / agent-mode values
    than its `run.json` recorded (a run made before these keys existed counts as
    escalate off, agent mode single). Raises ValueError."""
    for inv in (meta or {}).get("invocations", []):
        was = (bool(inv.get("escalate", False)), inv.get("agent_mode", "single"))
        now = (settings.slots.escalate, settings.slots.agent_mode)
        if was != now:
            raise ValueError(
                f"this run directory was made with escalate={was[0]}, "
                f"agent_mode={was[1]}; now escalate={now[0]}, agent_mode={now[1]}. "
                "Use a new --out directory or the same options."
            )
