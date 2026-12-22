"""Markdown report: one comparison table per item kind (and split) of an evaluation run."""

from __future__ import annotations

from collections import Counter
from statistics import fmean

from citescout.config import EvalConfig
from citescout.evaluation.items import EvalItem
from citescout.evaluation.judge import coverage, precision_at
from citescout.evaluation.runner import PRESETS, SUGGEST_FIELDS, ResultRow
from citescout.evaluation.score import mrr, recall_at

COLUMNS = (
    "config",
    "n",
    "R@5",
    "R@10",
    "R@20",
    "MRR",
    "P@10",
    "fabricated %",
    "steps/claim",
    "tokens/claim",
    "$/claim",
    "s/claim",
    "gate-dropped/claim",
    "errors",
)
INPUT_SHARE = 0.85
TOP_VENUES = 8
KIND_TITLES = {
    "topic": "Topic cases",
    "paper": "Paper-level items (title + abstract -> reference list)",
    "sentence": "Sentence-level items (one citing sentence -> its references)",
}
VERDICTS = ("exists", "fabricated", "unverified")

# fabricated: (config, item_id) -> {"exists", "fabricated", "unverified"} counts
Fabricated = dict[tuple[str, str], dict[str, int]]


def _config_order(configs: set[str]) -> list[str]:
    known = [c for c in PRESETS if c in configs]  # PRESETS lists L0-llm-only first
    return known + sorted(configs - set(PRESETS))


DASH = "—"


def _mean(xs: list[float]) -> float | None:
    return fmean(xs) if xs else None


def _fmt(x: float | None, spec: str) -> str:
    return DASH if x is None else format(x, spec)


def unmatched_count(rows: list[ResultRow], items: list[EvalItem]) -> int:
    """Result rows with no item of the same id and kind in `items`."""
    have = {(i.id, i.kind) for i in items}
    return sum((r.item_id, r.kind) not in have for r in rows)


def _fab_cell(rows: list[ResultRow], fabricated: Fabricated) -> str:
    """fabricated / (exists + fabricated) over the table's rows, unverified beside it."""
    entries = [
        fabricated[(r.config, r.item_id)]
        for r in rows
        if (r.config, r.item_id) in fabricated
    ]
    if not entries:
        return DASH
    tot = {v: sum(e.get(v, 0) for e in entries) for v in VERDICTS}
    den = tot["exists"] + tot["fabricated"]
    cell = f"{100 * tot['fabricated'] / den:.1f}%" if den else DASH
    return f"{cell} ({tot['unverified']} unv.)" if tot["unverified"] else cell


def _line(
    config: str,
    rows: list[ResultRow],
    by_id: dict[str, EvalItem],
    labels: dict | None,
    fabricated: Fabricated,
    cfg: EvalConfig,
) -> str:
    ok = [r for r in rows if not r.error]
    errors = len(rows) - len(ok)

    def over_all(f) -> str:  # error rows count as 0; None (no measure) is left out
        vals = [0.0 if r.error else f(r) for r in rows]
        return _fmt(_mean([v for v in vals if v is not None]), ".3f")

    def rec(r: ResultRow, k: int) -> float:
        return recall_at(by_id[r.item_id], r.recs, k)

    tokens = _mean([r.tokens for r in ok])
    price = INPUT_SHARE * cfg.price_per_mtok_in
    price += (1 - INPUT_SHARE) * cfg.price_per_mtok_out
    cost = None if tokens is None else tokens * price / 1e6
    if labels is None:
        p10 = DASH
    else:
        have, need = coverage(rows, labels)
        p10 = DASH if have < need else over_all(lambda r: precision_at(r, labels, 10))
    cells = [
        config,
        str(len(rows)),
        over_all(lambda r: rec(r, 5)),
        over_all(lambda r: rec(r, 10)),
        over_all(lambda r: rec(r, 20)),
        over_all(lambda r: mrr(by_id[r.item_id], r.recs)),
        p10,
        _fab_cell(rows, fabricated),
        _fmt(_mean([r.steps for r in ok]), ".1f"),
        _fmt(tokens, ",.0f"),
        _fmt(cost, ".4f"),
        _fmt(_mean([r.seconds for r in ok]), ".1f"),
        _fmt(_mean([r.dropped_by_gate for r in ok]), ".1f"),
        str(errors),
    ]
    return "| " + " | ".join(cells) + " |"


def _table(
    rows: list[ResultRow],
    by_id: dict[str, EvalItem],
    labels: dict | None,
    fabricated: Fabricated,
    cfg: EvalConfig,
) -> list[str]:
    out = [
        "| " + " | ".join(COLUMNS) + " |",
        "|" + "|".join("---" if i == 0 else "---:" for i in range(len(COLUMNS))) + "|",
    ]
    for config in _config_order({r.config for r in rows}):
        out.append(
            _line(
                config,
                [r for r in rows if r.config == config],
                by_id,
                labels,
                fabricated,
                cfg,
            )
        )
    return out


def _truth_share(item: EvalItem) -> float | None:
    """Share of the item's reference list that resolved to index records."""
    s = item.source
    if s.get("refs_total"):
        return 1 - s.get("unresolved", 0) / s["refs_total"]
    if s.get("keys_total"):
        return s.get("keys_resolved", 0) / s["keys_total"]
    return None


def _table_notes(
    rows: list[ResultRow], by_id: dict[str, EvalItem], labels: dict | None
) -> list[str]:
    items = [by_id[i] for i in dict.fromkeys(r.item_id for r in rows)]
    notes = []
    oracle = _mean(
        [min(10, len(i.truth)) / len(i.truth) if i.truth else 0.0 for i in items]
    )
    notes.append(
        f"- Oracle R@10: {_fmt(oracle, '.3f')} (the most any config can reach with "
        "10 recommendations)."
    )
    shares = [s for s in (_truth_share(i) for i in items) if s is not None]
    if shares:
        notes.append(
            f"- Truth coverage: on average {100 * fmean(shares):.0f} % of an item's "
            f"references resolved to index records ({len(shares)} items); the rest "
            "are not in the truth set, so no config is credited for finding them."
        )
    venues = Counter(str(i.source.get("venue") or "unknown") for i in items)
    if venues:
        top = ", ".join(f"{v} {n}" for v, n in venues.most_common(TOP_VENUES))
        more = len(venues) - TOP_VENUES
        notes.append(
            f"- Venues ({len(items)} items): {top}"
            + (f" (+{more} more)" if more > 0 else "")
            + "."
        )
    leaks = sum(r.excluded_leaks for r in rows)
    notes.append(
        f"- Recommendations equal to the excluded source paper: {leaks} (expected 0)."
    )
    if labels is not None:
        gaps = []
        for config in _config_order({r.config for r in rows}):
            have, need = coverage([r for r in rows if r.config == config], labels)
            if have < need:
                gaps.append(f"{config} {have}/{need} ({100 * have / need:.0f} %)")
        if gaps:
            notes.append(
                "- Judge coverage below 100 % (P@10 shown as "
                f"{DASH}; rerun `citescout eval judge`): " + ", ".join(gaps) + "."
            )
    return notes + [""]


def _section(
    title: str,
    srows: list[ResultRow],
    by_id: dict[str, EvalItem],
    labels: dict | None,
    fabricated: Fabricated,
    cfg: EvalConfig,
) -> list[str]:
    """The table over items every config ran; plus a per-config table on all of each
    config's own items when the configs ran different item sets."""
    configs = _config_order({r.config for r in srows})
    ids = {c: {r.item_id for r in srows if r.config == c} for c in configs}
    common = set.intersection(*ids.values()) if ids else set()
    main = [r for r in srows if r.item_id in common]
    out = [f"### {title}", ""]
    if main:
        out += _table(main, by_id, labels, fabricated, cfg) + [""]
        out += _table_notes(main, by_id, labels)
    else:
        out += ["No item was run by every config; see the per-config table.", ""]
    if any(s != common for s in ids.values()):
        out += [
            (
                "The configs ran different item sets: the table above uses the "
                f"{len(common)} items common to all of them; below, each config on "
                "all of its own items (not comparable across configs)."
            ),
            "",
            f"#### {title}: each config on all of its own items",
            "",
        ]
        out += _table(srows, by_id, labels, fabricated, cfg) + [""]
        out += _table_notes(srows, by_id, labels)
    return out


def _header(meta: dict | None) -> list[str]:
    if not meta or not meta.get("invocations"):
        return ["Run metadata: none (no run.json in the run directory).", ""]
    out = ["Runs (`eval run` invocations, from run.json):", ""]
    for m in meta["invocations"]:
        ds = "; ".join(
            f"{d.get('path')} ({d.get('selected')} of {d.get('items')} items)"
            for d in m.get("datasets", [])
        )
        models = m.get("models", {})
        idx = m.get("index", {})
        details = m.get("config_settings", {})

        def label(c: str, details: dict = details) -> str:
            abl = details.get(c, {}).get("ablation", {})
            if "use_suggest" not in abl:
                return c
            return f"{c} (suggest {'on' if abl['use_suggest'] else 'off'})"

        names = ", ".join(label(c) for c in m.get("configs", []))
        out.append(
            f"- {m.get('started')}: {names} on {ds}; "
            f"limit {m.get('limit')}, seed {m.get('seed')}, LLM cache "
            f"{'on' if m.get('llm_cache') else 'off'}; models "
            f"{models.get('fast_llm')} (fast) / {models.get('judge_llm')} (judge), "
            f"embedding {m.get('embedding_model')}; held-out after "
            f"{m.get('heldout_after')}; index {idx.get('path')} "
            f"(modified {idx.get('mtime')})."
        )
    return out + [""]


def render_report(
    rows: list[ResultRow],
    items: list[EvalItem],
    labels: dict | None,
    fabricated: Fabricated,
    cfg: EvalConfig,
    *,
    audit_note: str | None = None,
    kappa: dict | None = None,
    meta: dict | None = None,
) -> str:
    """One table per item kind; each repeated per split (seen / heldout) when present.

    Each table covers the items every config in it ran (plus a per-config table when
    the item sets differ). `fabricated` maps (config, item_id) to that row's audit
    counts (`audit_rows`); `audit_note` says how the audit was done or skipped;
    `kappa` is kappa.json; `meta` is run.json (`load_run_meta`).
    """
    by_id = {i.id: i for i in items}
    unmatched = unmatched_count(rows, items)
    have = {(i.id, i.kind) for i in items}
    rows = [r for r in rows if (r.item_id, r.kind) in have]
    out = ["# CiteScout evaluation report", ""] + _header(meta)
    start = len(out)
    for kind in ("topic", "paper", "sentence"):
        krows = [r for r in rows if r.kind == kind]
        if not krows:
            continue
        out += [f"## {KIND_TITLES[kind]}", ""]
        splits = {r.split for r in krows}
        sections = [("all items", krows)]
        if {"seen", "heldout"} <= splits:
            sections += [
                (s, [r for r in krows if r.split == s]) for s in ("seen", "heldout")
            ]
        for title, srows in sections:
            out += _section(f"{kind}: {title}", srows, by_id, labels, fabricated, cfg)
    if len(out) == start:
        out += ["No results.", ""]
    out += _suggest_section(rows)
    out += _footnotes(cfg, audit_note, kappa, labels is None, unmatched, meta)
    return "\n".join(out) + "\n"


SUGGEST_COLUMNS = [
    "config",
    "split",
    "items",
    "proposed",
    "in index",
    "dropped",
    "unverified",
    "on board",
    "judged",
    "accepted",
    "recommended",
    "hits",
]


def _suggest_section(rows: list[ResultRow]) -> list[str]:
    """Verified-LLM-suggestion funnel, summed per config and split (all / seen /
    held-out); only configs with any suggest data."""
    have = [r for r in rows if r.suggest is not None]
    if not have:
        return []
    out = [
        "## Suggestion funnel",
        "",
        "| " + " | ".join(SUGGEST_COLUMNS) + " |",
        "|"
        + "|".join("---" if i < 2 else "---:" for i in range(len(SUGGEST_COLUMNS)))
        + "|",
    ]
    for config in _config_order({r.config for r in have}):
        mine = [r for r in have if r.config == config]
        for label, split in (("all", None), ("seen", "seen"), ("held-out", "heldout")):
            sel = [r for r in mine if split is None or r.split == split]
            if not sel:
                continue
            sums = [
                str(sum((r.suggest or {}).get(f, 0) for r in sel))
                for f in SUGGEST_FIELDS
            ]
            out.append("| " + " | ".join([config, label, str(len(sel)), *sums]) + " |")
    notes = (
        "Per-item counts summed over items; `hits` are recommendations from "
        "suggestions that are author citations. Rows without suggest data "
        "(other configs, older runs) are left out."
    )
    return out + ["", notes, ""]


def _kappa_note(kappa: dict | None) -> str:
    if not kappa:
        return "  Not yet calibrated against human labels (no kappa.json)."

    def k(name: str) -> str:
        v = kappa.get(name)
        return DASH if v is None else f"{v:.2f}"

    n_all = kappa.get("n") or 0
    if n_all == 0:
        return f"  Agreement with human labels: {DASH} (no labelled rows yet)."
    if "n_judged" not in kappa:  # kappa.json from before the judged-only split
        return (
            f"  Agreement with human labels (n={n_all}, truth hits included as yes): "
            f"kappa 3-class {k('kappa_3class')}, binary {k('kappa_binary')}."
        )
    nj = kappa.get("n_judged") or 0
    judged = (
        f"kappa 3-class {k('kappa_3class_judged')}, binary {k('kappa_binary_judged')}"
        if nj
        else DASH
    )
    return (
        f"  Agreement with human labels on judge-labelled pairs (n={nj}): {judged}; "
        f"with truth hits counted as yes (n={n_all}): kappa 3-class "
        f"{k('kappa_3class')}, binary {k('kappa_binary')}."
    )


def _cache_note(meta: dict | None) -> str:
    runs = (meta or {}).get("invocations") or []
    if not runs:
        state = "unknown (no run.json)"
    elif all(not m.get("llm_cache") for m in runs):
        state = "off in every run"
    else:
        on = sum(bool(m.get("llm_cache")) for m in runs)
        state = (
            f"ON in {on} of {len(runs)} runs (--use-llm-cache): cached calls count 0 "
            "tokens and almost 0 s, so tokens, $ and s per claim are too low there"
        )
    return (
        f"- LLM response cache: {state}. The HTTP cache of web sources is always on, "
        "so A0-web (and web fallbacks) can be faster on reruns."
    )


def _footnotes(
    cfg: EvalConfig,
    audit_note: str | None,
    kappa: dict | None,
    no_labels: bool = False,
    unmatched: int = 0,
    meta: dict | None = None,
) -> list[str]:
    notes = [
        "## Notes",
        "",
        (
            "- Each item runs as a single claim (no claim detection), so recall measures "
            "retrieval, not the claim splitter. Every search excludes the source paper."
        ),
        (
            "- Cutoff (source paper's date): search results, graph links (references, "
            "citing papers) and co-citation are limited to works published before it; "
            "in-field counts (`in_field`) count only citing papers dated before it "
            "(the source paper and its twins excluded), whole-graph citation counts "
            "(`citations`) are off and their weight moves to `in_field`, and recency "
            "is measured from the cutoff year. Graph-neighbour ordering (`expand`) "
            "and co-citation tie-breaks still use whole-graph in-field counts, which "
            "include later citations: an arm-neutral bias that inflates absolute "
            "recall somewhat."
        ),
        (
            "- Held-out = source paper dated on or after "
            f"{cfg.heldout_after}; seen = earlier. Metrics are means over the table's "
            "rows; error rows count as 0 and are listed under errors. Steps, tokens, "
            "seconds and gate-dropped (recommendations the existence gate rejected) "
            "are means over non-error rows."
        ),
        (
            "- $/claim covers the pipeline's own LLM (DeepSeek) calls only, not the "
            "evaluation judge and not paid web-search APIs; it splits tokens 85 % "
            f"input / 15 % output at ${cfg.price_per_mtok_in}/M in and "
            f"${cfg.price_per_mtok_out}/M out (`eval.price_per_mtok_*`)."
        ),
        _cache_note(meta),
        (
            "- P@10 = (truth hits + judge-approved) / recommendations in the top 10; "
            "yes = 1, partial = 0.5; L0 fabricated proposals count as wrong, "
            "unverified ones leave the denominator (a row with only unverified "
            "proposals has no P@10). P@10 is shown only when the judge labelled every "
            "non-hit recommendation of the config in that table."
        ),
        (
            "- R@20 exceeds R@10 only when a config returns more than 10 "
            "recommendations; with k = 10 they are equal."
        ),
        (
            "- fabricated % = fabricated / (exists + fabricated) over the table's "
            "recommendations; those that could not be checked are counted separately "
            "as `unv.`. Local and agent configs are 0 % by construction when every "
            "recommendation is an index record (the audit re-checks nodes and DOIs "
            "independently). A0-web recommendations verified through arXiv or DBLP "
            "may show as unverified or fabricated under the audit's lookup chain, so "
            "the rate is an upper bound."
        ),
        (
            "- The evaluation judge is the same model as the pipeline judge, with a "
            "different prompt and no access to the ground truth, so shared model bias "
            "can inflate P@10 for plausible non-truth papers."
        ),
    ]
    if no_labels:
        notes.append("- P@10 needs `citescout eval judge`.")
    if unmatched:
        notes.append(
            f"- {unmatched} result rows had no matching item in the datasets "
            "(missing --dataset?)."
        )
    notes.append(_kappa_note(kappa))
    if audit_note:
        notes.append(f"- Fabrication audit: {audit_note}")
    return notes
