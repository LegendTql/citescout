"""Trace output: a readable Markdown file and the same data as JSON next to it."""

from __future__ import annotations

import json
from pathlib import Path

from citescout.models import ClaimResult, ToolCallTrace

ABSTRACT_CHARS = 200
BOARD_ROWS = 20


def _short(text: str, width: int = ABSTRACT_CHARS) -> str:
    text = " ".join(text.split())
    return text if len(text) <= width else text[: width - 1] + "…"


def _cell(text: str) -> str:
    return _short(text, 70).replace("|", "\\|")


def _num(v: float | None) -> str:
    return "-" if v is None else f"{v:.3f}"


def _call_line(c: ToolCallTrace) -> str:
    args = ", ".join(f"{k}={_short(str(v), 60)}" for k, v in c.args.items())
    note = f" ({c.note})" if c.note else ""
    return (
        f"`{c.tool}({args})` returned {c.returned}, new {c.new}, {c.seconds:.2f}s{note}"
    )


def _claim_section(i: int, res: ClaimResult) -> list[str]:
    t = res.trace
    kind = res.kind or res.claim.kind
    conf = "" if t.kind_confidence is None else f" (confidence {t.kind_confidence:.2f})"
    out = [f"## Claim {i}: {_short(res.claim.text, 300)}", "", f"- type: {kind}{conf}"]
    if t.topic:
        out.append(f"- topic: {_short(t.topic, 300)}")
        if t.synonyms:
            out.append(f"- synonyms: {', '.join(t.synonyms)}")
    queries = [
        str(c.args.get("query", ""))
        for c in t.tool_calls
        if c.tool in ("search_index", "web_search")
    ]
    if queries:
        out.append("- queries: " + "; ".join(f"`{_short(q, 80)}`" for q in queries))
    if t.stop_reason:
        out.append(f"- stop reason: {t.stop_reason}")
    if t.notes:
        out.append("- notes: " + "; ".join(t.notes))
    if t.suggest is not None:
        s = t.suggest
        out.append(
            f"- suggest: proposed {s.proposed}, matched {s.matched}, "
            f"dropped {s.dropped}, unverified {s.unverified}"
        )
    out.append(f"- tokens: {t.llm_tokens}; no abstract: {t.no_abstract}")
    out.append(f"- cite: `{res.cite_command}`" if res.cite_command else "- cite: none")
    if t.budget is not None:
        b = t.budget
        out += [
            "",
            "### Budgets used",
            "",
            (
                f"- crawler steps: round 1 {b.steps_round1}/{b.max_steps}, "
                f"round 2 {b.steps_round2}/{b.max_steps_round2}"
            ),
            f"- candidates: {b.candidates}/{b.max_candidates}",
            f"- crawl time: {b.crawl_seconds:.1f}s/{b.max_seconds:.0f}s",
            f"- crawl tokens: {b.crawl_tokens}/{b.max_tokens}",
            f"- whole claim: {b.claim_seconds:.1f}s wall, {t.llm_tokens} tokens",
        ]
    if t.stages:
        out += ["", "### Timings", ""]
        out += [
            f"- {s.name}: {s.seconds:.2f}s ({s.count_in} -> {s.count_out})"
            for s in t.stages
        ]
    if t.steps:
        out += ["", "### Crawler steps", ""]
        for n, st in enumerate(t.steps, 1):
            act = st.action or {}
            line = f"{n}. [round {st.round}] "
            line += (
                f"{act.get('tool', 'invalid')}: {_short(str(act.get('why', '')), 120)}"
            )
            if st.raw_error:
                line += f" -- error: {_short(st.raw_error, 160)}"
            out.append(line)
            if st.tool is not None:
                out.append(f"   - {_call_line(st.tool)}")
    elif t.tool_calls:
        out += ["", "### Tool calls", ""]
        out += [f"- {_call_line(c)}" for c in t.tool_calls]
    if t.closure is not None:
        out += ["", "### Citation closure", "", f"- {_call_line(t.closure)}"]
        stage = next((s for s in t.stages if s.name == "closure"), None)
        if stage is not None:
            out.append(
                f"- {stage.count_in} accepted papers used -> {stage.count_out} accepted"
            )
    if t.selfcheck is not None:
        sc = t.selfcheck
        out += ["", "### Self-check", ""]
        out.append(f"- missing aspects: {'; '.join(sc.missing_aspects) or 'none'}")
        out.append(f"- issues: {'; '.join(sc.issues) or 'none'}")
        out.append(f"- new queries: {'; '.join(sc.queries) or 'none'}")
    if t.suggest_funnel is not None:
        f = t.suggest_funnel
        out.append(
            f"- suggest funnel: matched {f.matched} → judged {f.judged} → "
            f"accepted {f.accepted} → recommended {f.recommended}"
        )
    if t.board:
        out += [
            "",
            f"### Board (top {min(len(t.board), BOARD_ROWS)})",
            "",
            "| # | node | title | source | hybrid | rerank | co-cited |",
            "|---|---|---|---|---|---|---|",
        ]
        for n, b in enumerate(t.board[:BOARD_ROWS], 1):
            out.append(
                f"| {n} | {b.node} | {_cell(b.title)} | {b.source} | "
                f"{_num(b.hybrid)} | {_num(b.rerank)} | {b.co_citation} |"
            )
    if t.judged:
        out += ["", "### Judgments", ""]
        for j in t.judged:
            ev = f' evidence: "{_short(j.evidence)}"' if j.evidence else ""
            out.append(
                f"- {j.verdict} ({j.depth}) {_short(j.title, 80)}: "
                f"{_short(j.reason)}{ev}"
            )
    out += ["", "### Recommendations", ""]
    if not res.recommendations:
        out.append("none")
    for n, r in enumerate(res.recommendations, 1):
        s = r.score
        out.append(
            f"{n}. **{_short(r.paper.title, 120)}** [{r.cite_key}] verdict "
            f"{r.verdict}, depth {r.depth}, source {r.paper.source}"
        )
        out.append(
            f"   - score {s.total:.3f}: recency {s.recency:.2f}, venue "
            f"{s.venue_kind:.2f}, ccf {s.ccf_tier:.2f}, citations {s.citations:.2f}, "
            f"in-field {s.in_field:.2f}, co-citation {s.co_citation:.2f}"
        )
    out += [
        "",
        "### Gate",
        "",
        "- dropped (not found in authoritative sources): "
        + (", ".join(t.dropped_by_gate) or "none"),
        f"- unverified: {', '.join(t.unverified) or 'none'}",
        f"- skipped judge batches: {t.skipped_batches}; degraded sources: "
        + (", ".join(t.degraded_sources) or "none"),
        "",
    ]
    return out


def write_trace(results: list[ClaimResult], path: Path) -> None:
    """Markdown to `path` and the same data as JSON to `path.with_suffix('.json')`.

    A `.json` path gets the JSON, and the Markdown goes to `path.with_suffix('.md')`.
    """
    md_path, json_path = path, path.with_suffix(".json")
    if path.suffix.lower() == ".json":
        md_path, json_path = path.with_suffix(".md"), path
    lines = ["# CiteScout trace", ""]
    for i, res in enumerate(results, 1):
        lines += _claim_section(i, res)
    md_path.write_text("\n".join(lines), encoding="utf-8")
    data = [r.model_dump(mode="json") for r in results]
    json_path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )
