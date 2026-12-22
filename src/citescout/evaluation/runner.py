"""Resumable evaluation runner: every (config, item) pair through the search engine."""

from __future__ import annotations

import asyncio
import hashlib
import json
import random
import time
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

from pydantic import BaseModel, ValidationError

from citescout.config import Settings
from citescout.evaluation.items import EvalItem
from citescout.evaluation.score import RecRow, hit_ranks, rec_row
from citescout.models import Claim, ClaimResult
from citescout.pipeline.run import Deps, Mode, _CiteKeys

_A1 = {
    "use_vectors": False,
    "use_graph": False,
    "use_reranker": False,
    "use_claim_types": False,
    "use_closure": False,
    "use_suggest": False,
}
_A2 = {**_A1, "use_vectors": True}
_A3 = {**_A2, "use_graph": True}
_A4 = {**_A3, "use_reranker": True}
_A5 = {**_A4, "use_claim_types": True}

LLM_ONLY = "L0-llm-only"

PRESETS: dict[str, tuple[Mode | Literal["llm", "slots"], dict]] = {
    LLM_ONLY: ("llm", {}),
    # the slots engine on the whole sentence: every slot searched, results merged
    "S-slots": ("slots", {}),
    "A0-web": ("web", {}),
    "A1-keyword": ("pipeline", _A1),
    "A2-+vectors": ("pipeline", _A2),
    "A3-+graph": ("pipeline", _A3),
    "A4-+reranker": ("pipeline", _A4),
    "A5-+claimtypes": ("pipeline", _A5),
    "A6-nosuggest": ("pipeline", {"use_suggest": False}),
    "A6-pipeline": ("pipeline", {}),
    "A7-suggest": ("pipeline", {"use_suggest": True}),
    "B-agent-nosuggest": ("agent", {"use_suggest": False}),
    "B-agent": ("agent", {}),
    "B-agent-suggest": ("agent", {"use_suggest": True}),
    "B-agent-noselfcheck": ("agent", {"use_selfcheck": False}),
    "A6-ccfonly": ("pipeline", {"use_extra_tiers": False}),
    "B-agent-ccfonly": ("agent", {"use_extra_tiers": False}),
}


SUGGEST_FIELDS = (
    "proposed",
    "matched_index",
    "dropped",
    "unverified",
    "on_board",
    "judged",
    "accepted",
    "recommended",
    "recommended_hits",
)


class FindOutcome(BaseModel):
    recs: list[RecRow]
    tokens: int = 0
    steps: int = 0
    stop: str = ""
    dropped_by_gate: int = 0
    # sums over the claims' SuggestStats / SuggestFunnel; None: no claim had either
    suggest: dict | None = None
    suggested_nodes: list[str] = []  # nodes of recommendations that came from suggest


Find = Callable[[EvalItem, str], Awaitable["list[ClaimResult] | FindOutcome"]]


def _suggest_sums(res: list[ClaimResult]) -> tuple[dict | None, list[str]]:
    traces = [c.trace for c in res]
    if not any(t.suggest or t.suggest_funnel for t in traces):
        return None, []
    sums = dict.fromkeys(SUGGEST_FIELDS, 0)
    nodes: list[str] = []
    for t in traces:
        if t.suggest:
            sums["proposed"] += t.suggest.proposed
            sums["matched_index"] += t.suggest.matched
            sums["dropped"] += t.suggest.dropped
            sums["unverified"] += t.suggest.unverified
        if t.suggest_funnel:
            f = t.suggest_funnel
            sums["on_board"] += f.matched
            sums["judged"] += f.judged
            sums["accepted"] += f.accepted
            sums["recommended"] += f.recommended
            nodes += f.recommended_nodes
    return sums, nodes


def _recommended_hits(hits: list[int], recs: list[RecRow], nodes: list[str]) -> int:
    mine = set(nodes)
    return sum(
        1 for rank in hits if (recs[rank - 1].node or recs[rank - 1].key) in mine
    )


def _outcome(res: list[ClaimResult] | FindOutcome) -> FindOutcome:
    if isinstance(res, FindOutcome):
        return res
    suggest, nodes = _suggest_sums(res)
    return FindOutcome(
        suggest=suggest,
        suggested_nodes=nodes,
        recs=[rec_row(r) for c in res for r in c.recommendations],
        tokens=sum(c.trace.llm_tokens for c in res),
        steps=sum(len(c.trace.steps) for c in res),
        stop=",".join(c.trace.stop_reason for c in res),
        dropped_by_gate=sum(len(c.trace.dropped_by_gate) for c in res),
    )


class ResultRow(BaseModel):
    config: str
    item_id: str
    kind: str
    split: str
    recs: list[RecRow]
    hits: list[int]
    tokens: int
    seconds: float
    steps: int
    stop: str
    dropped_by_gate: int
    error: str | None = None
    text_hash: str | None = None  # of item.text; None in rows written before it
    excluded_leaks: int = 0  # recs equal to the excluded paper (expected 0)
    suggest: dict | None = None  # suggestion funnel (SUGGEST_FIELDS); None: no data


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def excluded_leaks(item: EvalItem, recs: list[RecRow]) -> int:
    """Recommendations that are the paper under evaluation: its node, or a match under
    the Toolbox rule (DOI, title key, arXiv id / arXiv DOI, lenient preprint twin)."""
    from citescout.index.match import ARXIV_DOI, ExcludedKeys

    nodes = set(item.exclude)
    keys = ExcludedKeys(k.lower() for k in item.exclude_keys)
    return sum(
        1
        for r in recs
        if (r.node and r.node in nodes)
        or (r.key and r.key in keys.keys)
        or keys.matches(
            r.title,
            r.doi,
            r.arxiv_id,
            r.preprint or (r.doi or "").lower().startswith(ARXIV_DOI),
        )
    )


def merge_slot_recs(parts: list, shown_only: bool = False) -> list[RecRow]:
    """Candidates of every slot of every sentence (`SentenceSlots` list), merged in
    rank order (rank 1 of every slot, then rank 2, ...), without repeats.
    `shown_only`: only what a client shows before "show more" (`shown_count`)."""
    from citescout.slot_models import shown_count

    slots = [s for p in parts for s in p.slots]
    if shown_only:
        slots = [
            SimpleNamespace(candidates=s.candidates[: shown_count(s.slot.need_max)])
            for s in slots
        ]
    out: list[RecRow] = []
    seen: set[str] = set()
    for rank in range(max((len(s.candidates) for s in slots), default=0)):
        for s in slots:
            if rank < len(s.candidates):
                r = rec_row(s.candidates[rank].rec)
                k = r.node or r.doi or r.key
                if k not in seen:
                    seen.add(k)
                    out.append(r)
    return out


async def _find_slots_outcome(
    item: EvalItem, deps: Deps, settings: Settings, excluded: dict
) -> FindOutcome:
    from citescout.llm import count_tokens
    from citescout.pipeline import slot_run

    with count_tokens() as tokens:
        parts = await slot_run.find_slots(
            item.text,
            deps,
            settings,
            published_before=item.published_before,
            section=str(item.source.get("section") or ""),
            doc_title=str(item.source.get("paper") or ""),
            **excluded,
        )
    slots = [s for p in parts for s in p.slots]
    return FindOutcome(
        recs=merge_slot_recs(parts, shown_only=True),
        tokens=tokens.tokens,
        steps=sum(s.agent.steps for s in slots if s.agent is not None),
        stop=f"slots={len(slots)}",
    )


def make_find(settings: Settings, deps: Deps, llm_only: Find | None = None) -> Find:
    """Per-pair search function: one claim per item (no claim detection).

    `llm_only` serves the L0-llm-only preset (see fabrication.make_llm_only_find).
    """
    from citescout.agent.run import find_for_claim_agent
    from citescout.pipeline.local import find_for_claim_local
    from citescout.pipeline.run import find_for_claim

    funcs = {
        "web": find_for_claim,
        "pipeline": find_for_claim_local,
        "agent": find_for_claim_agent,
    }

    async def find(item: EvalItem, config: str):
        mode, preset = PRESETS[config]
        if mode == "llm":
            if llm_only is None:
                raise ValueError(f"{config} needs an llm_only find")
            return await llm_only(item, config)
        cfg = settings.model_copy(
            update={"ablation": settings.ablation.model_copy(update=preset)}
        )
        excluded: dict = {}  # passed only when set, as find_citations does
        if item.exclude:
            excluded["exclude"] = frozenset(item.exclude)
        if item.exclude_keys:
            excluded["exclude_keys"] = frozenset(item.exclude_keys)
        if mode == "slots":
            return await _find_slots_outcome(item, deps, cfg, excluded)
        claim = Claim(id="c1", text=item.text, kind="topic")
        cutoff = item.published_before
        res = await funcs[mode](
            claim,
            deps,
            cfg,
            cutoff,
            this_year=cutoff.year if cutoff else None,  # recency as of the cutoff
            cite_keys=_CiteKeys(),
            **excluded,
        )
        return [res]

    return find


SPLIT_ORDER = ("seen", "heldout", "none")


def select_items(items: list[EvalItem], limit: int, seed: int) -> list[EvalItem]:
    """The first `limit` items after shuffling each split with `Random(seed)` and
    interleaving the splits (seen, heldout, none, seen, ...).

    The ids chosen depend only on the dataset (as a set), `seed` and `limit`, so
    configs run separately on the same dataset compare on the same items.
    """
    pools: dict[str, list[EvalItem]] = {}
    for it in sorted(items, key=lambda i: i.id):
        pools.setdefault(it.split, []).append(it)
    rng = random.Random(seed)
    order = [s for s in SPLIT_ORDER if s in pools]
    for s in order:
        rng.shuffle(pools[s])
    out: list[EvalItem] = []
    for rank in range(max((len(p) for p in pools.values()), default=0)):
        out += [pools[s][rank] for s in order if rank < len(pools[s])]
    return out[:limit]


def run_metadata(
    settings: Settings,
    *,
    configs: list[str],
    seed: int,
    limit: int,
    datasets: list[dict],
) -> dict:
    """What `eval run` ran with, for `<run>/run.json` (see `append_run_meta`)."""
    idx = settings.index.path
    mtime = (
        datetime.fromtimestamp(idx.stat().st_mtime).isoformat(timespec="seconds")
        if idx.is_file()
        else None
    )

    def resolved(name: str) -> dict:
        mode, preset = PRESETS.get(name, ("unknown", {}))
        flags = settings.ablation.model_copy(update=preset)
        return {"mode": mode, "ablation": flags.model_dump()}

    return {
        "started": datetime.now().isoformat(timespec="seconds"),
        "configs": list(configs),
        # per config: the mode and every ablation flag actually used
        "config_settings": {c: resolved(c) for c in configs},
        "models": {
            "fast_llm": settings.fast_llm.model,
            "judge_llm": settings.judge_llm.model,
        },
        "embedding_model": settings.embedding.model,
        "reranker_model": settings.reranker.model,
        "llm_cache": settings.llm_cache,
        "seed": seed,
        "limit": limit,
        "heldout_after": settings.eval.heldout_after.isoformat(),
        "index": {"path": str(idx), "mtime": mtime},
        "datasets": datasets,
    }


def append_run_meta(out: Path, meta: dict) -> None:
    """Add one invocation to `<out>/run.json` ({"invocations": [...]})."""
    path = Path(out) / "run.json"
    data = load_run_meta(path) or {"invocations": []}
    data["invocations"].append(meta)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def load_run_meta(path: Path) -> dict | None:
    path = Path(path)
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data.get("invocations"), list) else None


def _load_done(
    path: Path, retry_errors: bool = False, repair: bool = False
) -> list[ResultRow]:
    """Parse the results file; a trailing partial line is ignored.

    Only the writer (`run_eval`) passes `repair`, which rewrites the file without the
    partial line (and, with `retry_errors`, without error rows); readers never
    change the file.
    """
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    rows: list[ResultRow] = []
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            rows.append(ResultRow.model_validate_json(line))
        except ValidationError:
            if i != len(lines) - 1 and any(x.strip() for x in lines[i + 1 :]):
                raise
            break
    if retry_errors:
        rows = [r for r in rows if r.error is None]
    if repair:
        _rewrite(path, rows)
    return rows


def _rewrite(path: Path, rows: list[ResultRow]) -> None:
    text = "".join(r.model_dump_json() + "\n" for r in rows)
    if text != path.read_text(encoding="utf-8"):
        path.write_text(text, encoding="utf-8")


async def run_eval(
    items: list[EvalItem],
    configs: list[str],
    find: Find,
    out: Path,
    concurrency: int = 4,
    retry_errors: bool = False,
    warn: Callable[[str], None] | None = None,
) -> list[ResultRow]:
    """Run every (config, item) pair not yet in results.jsonl.

    Error rows count as done (skipped) unless `retry_errors`, which removes them
    from the file first so the pairs run again. A row whose `text_hash` differs from
    its item's current text is stale: it is removed and the pair runs again (`warn`
    gets a message). Rows without a hash (older files) count as done.
    """
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "results.jsonl"
    rows = _load_done(path, retry_errors, repair=True)
    hashes = {i.id: text_hash(i.text) for i in items}
    stale = [
        r
        for r in rows
        if r.text_hash is not None
        and r.item_id in hashes
        and r.text_hash != hashes[r.item_id]
    ]
    if stale:
        gone = {id(r) for r in stale}
        rows = [r for r in rows if id(r) not in gone]
        _rewrite(path, rows)
        if warn is not None:
            warn(
                f"{len(stale)} result rows were for a different item text "
                "(dataset changed); they run again"
            )
    done = {(r.config, r.item_id) for r in rows}
    lock = asyncio.Lock()
    sem = asyncio.Semaphore(concurrency)
    f = open(path, "a", encoding="utf-8")  # noqa: ASYNC230, SIM115

    async def one(config: str, item: EvalItem) -> None:
        async with sem:
            t0 = time.monotonic()
            try:
                oc = _outcome(await find(item, config))
                recs = oc.recs
                hits = hit_ranks(item, recs)
                suggest = oc.suggest
                if suggest is not None:
                    suggest = {
                        **suggest,
                        "recommended_hits": _recommended_hits(
                            hits, recs, oc.suggested_nodes
                        ),
                    }
                row = ResultRow(
                    config=config,
                    item_id=item.id,
                    kind=item.kind,
                    split=item.split,
                    recs=recs,
                    suggest=suggest,
                    hits=hits,
                    tokens=oc.tokens,
                    seconds=time.monotonic() - t0,
                    steps=oc.steps,
                    stop=oc.stop,
                    dropped_by_gate=oc.dropped_by_gate,
                    text_hash=text_hash(item.text),
                    excluded_leaks=excluded_leaks(item, recs),
                )
            except Exception as e:  # noqa: BLE001 - one bad pair must not stop the run
                row = ResultRow(
                    config=config,
                    item_id=item.id,
                    kind=item.kind,
                    split=item.split,
                    recs=[],
                    hits=[],
                    tokens=0,
                    seconds=time.monotonic() - t0,
                    steps=0,
                    stop="error",
                    dropped_by_gate=0,
                    error=f"{type(e).__name__}: {e}",
                    text_hash=text_hash(item.text),
                )
        async with lock:
            f.write(row.model_dump_json() + "\n")
            f.flush()
            rows.append(row)

    try:
        pairs = []
        for c in dict.fromkeys(configs):
            for i in items:
                if (c, i.id) not in done:
                    done.add((c, i.id))
                    pairs.append((c, i))
        await asyncio.gather(*(one(c, i) for c, i in pairs))
    finally:
        f.close()
    return rows
