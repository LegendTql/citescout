"""Markdown and JSON reports for a `citescout scan`."""

from __future__ import annotations

import re
from itertools import groupby

from citescout.scan import AuditResult, ScanItem, ScanPlan, ScanReport

_ICON = {
    "exists": "✅ exists",
    "metadata_mismatch": "⚠ metadata_mismatch",
    "unverified": "❓ unverified",
    "not_found": "❌ not_found",
    "unresolved_key": "❌ unresolved_key",
    "not_a_paper": "➖ not a paper (website/software); not checked",
}


def _one_line(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


_SUPPORT = {
    "no": "⚠ support: no — the cited paper's abstract does not support this sentence",
    "partial": "◐ support: partial",
}
_SUPPORT_ORDER = ("supports", "partial", "no", "no_abstract", "skipped")


def _attention(c: AuditResult) -> bool:
    """A citation worth listing: not found as given, or its support is doubtful."""
    return c.status not in ("exists", "not_a_paper") or c.support in _SUPPORT


def _flagged(item: ScanItem) -> bool:
    return (
        bool(item.suggestions)
        or any(r.pages for r in item.slot_results)
        or any(_attention(c) for c in item.cites)
    )


_SETTLED = ("found", "reuse_existing")
_CHECK_WHY = {
    "check_needed": "could not confirm which work is meant",
    "needs_full_text": "not confirmed from the abstract",
    "needs_non_paper_source": "usually cited as a page",
}


def _unsettled(item: ScanItem) -> dict[str, list[str]]:
    """Slots mode: cite_key -> the notes of a suggestion whose slot is not settled
    (`check_needed`, `needs_full_text`, `needs_non_paper_source`)."""
    out: dict[str, list[str]] = {}
    for r in item.slot_results:
        if r.status in _SETTLED:
            continue
        notes = [n for n in r.notes if not n.startswith("existing key: ")]
        for c in r.candidates:
            out[c.rec.cite_key] = notes or [_CHECK_WHY.get(r.status, r.status)]
    return out


def _audit_line(c: AuditResult) -> str:
    parts = [f"- {_ICON.get(c.status, '•')} `{c.key}`"]
    if c.title:
        parts.append(f"“{_one_line(c.title)}”")
    if c.mismatches:
        parts.append("mismatch: " + ", ".join(c.mismatches))
    if c.notes:
        parts.append("notes: " + "; ".join(c.notes))
    if c.support in _SUPPORT:
        parts.append(_SUPPORT[c.support])
    elif c.support != "skipped":
        parts.append(f"support: {c.support}")
    return " — ".join(parts)


def _suggestion_lines(item: ScanItem) -> list[str]:
    out = []
    check = _unsettled(item)
    for r in item.suggestions:
        p = r.paper
        venue = " ".join(str(x) for x in (p.venue, p.year) if x)
        mapped = item.bib_keys.get(r.cite_key)
        cite = f"`\\cite{{{mapped or r.cite_key}}}`" + (
            " (already in your .bib)" if mapped else ""
        )
        out.append(f"- 💡 **{_one_line(p.title)}** ({venue or 'n/a'}) {cite}")
        if r.cite_key in check:
            out.append(f"  - check: {_one_line('; '.join(check[r.cite_key]))}")
        out.append(f"  - reason: {_one_line(r.reason)}")
        if r.evidence:
            out.append(f"  - evidence: “{_one_line(r.evidence)}”")
    for res in item.slot_results:
        for pg in res.pages:
            out.append(
                f"- 🌐 usually cited as a page: **{_one_line(pg.title)}** {pg.url}"
            )
    return out


def _bibtex(report: ScanReport) -> list[str]:
    seen: set[str] = set()
    out = []
    for it in report.items:
        check = _unsettled(it)
        for r in it.suggestions:
            if r.cite_key in check:  # not ready to paste: the author must check it
                continue
            if r.cite_key not in seen and r.cite_key not in it.bib_keys:
                seen.add(r.cite_key)
                out.append(r.bibtex.strip())
    return out


def _loc(it: ScanItem) -> str:
    return f"{it.file}:{it.line}" if it.file else f"Line {it.line}"


def _key_rows(report: ScanReport) -> list[dict]:
    """One row per cited key (flagged first, then by first use)."""
    rows: dict[str, dict] = {}
    for it in report.items:
        for c in it.cites:
            r = rows.setdefault(
                c.key,
                {
                    "key": c.key,
                    "status": c.status,
                    "uses": 0,
                    "where": [],
                    "support": {},
                    "flagged": False,
                },
            )
            r["uses"] += 1
            r["where"].append(_loc(it))
            if c.support != "skipped":
                r["support"][c.support] = r["support"].get(c.support, 0) + 1
            r["flagged"] = r["flagged"] or _attention(c)
    return sorted(rows.values(), key=lambda r: not r["flagged"])


def _where(locs: list[str]) -> str:
    more = f", +{len(locs) - 5} more" if len(locs) > 5 else ""
    return ", ".join(locs[:5]) + more


def _counts(report: ScanReport) -> dict:
    cites = [c for it in report.items for c in it.cites]
    keys = _key_rows(report)
    keys_by_status: dict[str, int] = {}
    for r in keys:
        keys_by_status[r["status"]] = keys_by_status.get(r["status"], 0) + 1
    uses_by_status: dict[str, int] = {}
    for c in cites:
        uses_by_status[c.status] = uses_by_status.get(c.status, 0) + 1
    return {
        "checked_citations": len(cites),
        "checked_keys": len(keys),
        # per key: a partition by status, plus doubtful support counted apart
        "keys_total": len(keys),
        "keys_by_status": keys_by_status,
        "keys_doubtful_support": sum(
            any(k in _SUPPORT for k in r["support"]) for r in keys
        ),
        # per use (as before the per-key summary): `exists`/`flagged` by status only
        "uses_total": len(cites),
        "uses_by_status": uses_by_status,
        "exists": sum(c.status == "exists" for c in cites),
        "flagged": sum(c.status not in ("exists", "not_a_paper") for c in cites),
        "not_a_paper": sum(c.status == "not_a_paper" for c in cites),
        "support": {
            v: n for v in _SUPPORT_ORDER if (n := sum(c.support == v for c in cites))
        },
        "sentences_with_suggestions": sum(bool(it.suggestions) for it in report.items),
        "suggestions": sum(len(it.suggestions) for it in report.items),
    }


def _key_header(n: dict) -> str:
    by = n["keys_by_status"]
    e, p = by.get("exists", 0), by.get("not_a_paper", 0)
    m = n["keys_total"] - e - p
    return (
        f"{n['uses_total']} uses of {n['keys_total']} keys ({e} exist, {m} flagged, "
        f"{p} not papers; {n['keys_doubtful_support']} with doubtful support)"
    )


def render_markdown(report: ScanReport, plan: ScanPlan, file: str = "") -> str:
    n = _counts(report)
    lines = ["# CiteScout scan report", ""]
    if file:
        lines.append(f"File: `{file}`")
    lines += [
        f"- Sentences: {len(plan.sentences)}",
        f"- Citations checked: {_key_header(n)}",
        "- Support: "
        + (
            ", ".join(f"{k} {v.replace('_', ' ')}" for v, k in n["support"].items())
            or "none judged"
        ),
        (
            f"- Claims planned: {report.planned_claims} "
            f"(skipped {report.skipped_claims}, unmapped {report.unmapped_claims}); "
            f"{n['suggestions']} suggestions; claim-detection chunks not run: "
            f"{report.detection_chunks_skipped}"
        ),
        f"- Audits skipped (over --max-audit): {report.skipped_audits}",
        *(
            [
                f"- Citation spots only the authors can supply: {report.author_supply_slots}"
            ]
            if report.author_supply_slots
            else []
        ),
        f"- Tokens: {report.tokens}",
        "",
    ]
    if plan.suggestions_skipped:
        lines += [
            "Suggestions skipped: no local index (citation checks used Crossref only)",
            "",
        ]
    lines += [f"Note: {m}" for m in plan.notes if "no local index" not in m]
    if plan.notes:
        lines.append("")
    rows = _key_rows(report)
    if rows:
        lines += [
            "## Citations by key",
            "",
            "| key | status | uses | where |",
            "|---|---|---|---|",
        ]
        for r in rows:
            sup = ", ".join(
                f"{k} {v}" for k, v in r["support"].items() if k in _SUPPORT
            )
            status = r["status"] + (f" (support {sup})" if sup else "")
            lines.append(
                f"| `{r['key']}` | {status} | {r['uses']} | {_where(r['where'])} |"
            )
        lines.append("")
    shown = [it for it in report.items if _flagged(it)]
    quiet = len(report.items) - len(shown)
    for section, group in groupby(shown, key=lambda it: it.section):
        lines += [f"## {section or '(no section)'}", ""]
        for it in group:
            lines.append(f"**{_loc(it)}:** {it.sentence}")
            lines.append("")
            lines += [_audit_line(c) for c in it.cites if _attention(c)]
            lines += [_audit_line(c) for c in it.cites if not _attention(c)]
            lines += _suggestion_lines(it)
            lines.append("")
    if not shown:
        lines += ["No flagged citations and no suggestions.", ""]
    if quiet:
        lines += [f"{quiet} sentence(s) with only verified citations not listed.", ""]
    bib = _bibtex(report)
    if bib:
        lines += ["## BibTeX for suggested references", "", "```bibtex"]
        lines += ["\n\n".join(bib), "```", ""]
    return "\n".join(lines)


def to_json(report: ScanReport, plan: ScanPlan, file: str = "") -> dict:
    return {
        "file": file,
        "line_numbers": "source file:line",
        "summary": {
            "sentences": len(plan.sentences),
            "planned_claims": report.planned_claims,
            "skipped_claims": report.skipped_claims,
            "skipped_audits": report.skipped_audits,
            "unmapped_claims": report.unmapped_claims,
            "detection_chunks_skipped": report.detection_chunks_skipped,
            "tokens": report.tokens,
            **(
                {"author_supply_slots": report.author_supply_slots}
                if report.author_supply_slots
                else {}
            ),
            **_counts(report),
            **(
                {"suggestions": "skipped: no local index"}
                if plan.suggestions_skipped
                else {}
            ),
        },
        "notes": list(plan.notes),
        "keys": [
            {
                "key": r["key"],
                "status": r["status"],
                "uses": r["uses"],
                "where": r["where"],
                "support": r["support"],
            }
            for r in _key_rows(report)
        ],
        "items": [it.model_dump(mode="json") for it in report.items],
        "bibtex": _bibtex(report),
    }
