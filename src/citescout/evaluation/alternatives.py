"""A second measure next to strict recall: how many shown papers that are not the
authors' own choice are still tied to it by the citation record, and how many shown
papers match a reader's preference (CCF-A, recent, highly cited).

Definitions (frozen 2026-12-19, before any engine change was tuned against them):

- author: the shown node is one of the authors' citations (any node of a gold set).
- linked: it cites, or is cited by, one of the authors' citations.
- co_cited: at least `min_co` indexed papers cite both it and one of the authors'
  citations.
- other: none of the above (not necessarily wrong: no citation evidence either way).

The engine's own consensus, co-citation and bibliography stages use the same links,
so "linked"/"co_cited" partly reward the method that ranks by them; strict recall
stays the headline number.
"""

from __future__ import annotations

import sqlite3
from typing import Literal

from pydantic import BaseModel

Kind = Literal["author", "linked", "co_cited", "other"]
MIN_CO = 3
RECENT_YEARS = 3
HIGH_CITES_PER_YEAR = 20


class AltRow(BaseModel):
    item: str
    shown: list[str]  # nodes, in shown order
    gold: list[set[str]]  # one node set per author citation
    cutoff_year: int


class AltCounts(BaseModel):
    items: int = 0
    shown: int = 0
    author: int = 0
    linked: int = 0
    co_cited: int = 0
    other: int = 0
    gold: int = 0
    gold_found: int = 0
    pref_shown: dict[str, int] = {}
    pref_gold: dict[str, int] = {}
    gold_with_flags: int = 0


def _pid(node: str) -> int | None:
    kind, _, ident = node.partition(":")
    return int(ident) if kind == "p" and ident.isdigit() else None


def _cites(db: sqlite3.Connection, node: str) -> set[str]:
    p = _pid(node)
    if p is None:
        return set()
    out: set[str] = set()
    for cp, co in db.execute(
        "SELECT cited_paper, cited_openalex FROM refs WHERE citing = ?", (p,)
    ):
        if cp is not None:
            out.add(f"p:{cp}")
        elif co:
            out.add(f"x:{co}")
    return out


def _citers(db: sqlite3.Connection, node: str) -> set[int]:
    kind, _, ident = node.partition(":")
    if kind == "p" and ident.isdigit():
        q = db.execute("SELECT citing FROM refs WHERE cited_paper = ?", (int(ident),))
    elif kind == "x" and ident:
        q = db.execute("SELECT citing FROM refs WHERE cited_openalex = ?", (ident,))
    else:
        return set()
    return {r[0] for r in q}


def classify(
    rec: str, gold: list[set[str]], db: sqlite3.Connection, min_co: int = MIN_CO
) -> Kind:
    """See the module docstring."""
    gold_nodes = set().union(*gold) if gold else set()
    if rec in gold_nodes:
        return "author"
    rec_cites = _cites(db, rec)
    if rec_cites & gold_nodes:
        return "linked"
    if any(rec in _cites(db, g) for g in gold_nodes):  # a gold paper cites it
        return "linked"
    rec_citers = _citers(db, rec)
    if rec_citers and any(
        len(rec_citers & _citers(db, g)) >= min_co for g in gold_nodes
    ):
        return "co_cited"
    return "other"


def preference_flags(
    node: str, db: sqlite3.Connection, cutoff_year: int
) -> dict[str, bool]:
    """CCF-A venue, published within RECENT_YEARS of the cutoff, and at least
    HIGH_CITES_PER_YEAR citations a year since publication (indexed papers only)."""
    flags = {"ccf_a": False, "recent": False, "high_cited": False}
    p = _pid(node)
    if p is None:
        return flags
    row = db.execute(
        "SELECT year, ccf_tier, cited_by FROM papers WHERE id = ?", (p,)
    ).fetchone()
    if row is None:
        return flags
    year, tier, cited_by = row[0], row[1], row[2]
    flags["ccf_a"] = tier == "A"
    if year:
        age = cutoff_year - int(year)
        flags["recent"] = 0 <= age <= RECENT_YEARS
        flags["high_cited"] = (cited_by or 0) / max(1, age) >= HIGH_CITES_PER_YEAR
    return flags


def alt_counts(
    rows: list[AltRow], db: sqlite3.Connection, min_co: int = MIN_CO
) -> AltCounts:
    c = AltCounts()
    keys = ("ccf_a", "recent", "high_cited")
    c.pref_shown = dict.fromkeys(keys, 0)
    c.pref_gold = dict.fromkeys(keys, 0)
    for r in rows:
        c.items += 1
        seen: set[str] = set()
        for node in r.shown:
            if node in seen:
                continue
            seen.add(node)
            c.shown += 1
            setattr(c, k := classify(node, r.gold, db, min_co), getattr(c, k) + 1)
            for f, v in preference_flags(node, db, r.cutoff_year).items():
                c.pref_shown[f] += v
        for g in r.gold:
            c.gold += 1
            c.gold_found += bool(g & seen)
            p_nodes = [n for n in sorted(g) if n.startswith("p:")]
            if p_nodes:
                own = p_nodes[0]
                c.gold_with_flags += 1
                for f, v in preference_flags(own, db, r.cutoff_year).items():
                    c.pref_gold[f] += v
    return c


def _pct(a: int, b: int) -> str:
    return f"{a} ({100 * a / b:.0f}%)" if b else str(a)


def alt_report(
    rows: list[AltRow], db: sqlite3.Connection, title: str = "", min_co: int = MIN_CO
) -> str:
    c = alt_counts(rows, db, min_co)
    lines = [
        f"# Strict recall and reasonable alternatives{': ' + title if title else ''}",
        "",
    ]
    lines += [
        f"Items: {c.items}; author citations: {c.gold}; found: {_pct(c.gold_found, c.gold)}",
        "",
        "## Shown papers",
        "",
        "| Kind | Papers |",
        "|---|---|",
        f"| Shown (distinct per item) | {c.shown} |",
        f"| The authors' own choice | {_pct(c.author, c.shown)} |",
        f"| Reasonable alternatives: linked to an author citation | {_pct(c.linked, c.shown)} |",
        f"| Reasonable alternatives: co-cited with one (≥{min_co} papers) | {_pct(c.co_cited, c.shown)} |",
        f"| No citation evidence either way | {_pct(c.other, c.shown)} |",
        "",
        "## Preference (CCF-A / last 3 years / ≥20 citations a year)",
        "",
        "| | Shown papers | Author citations |",
        "|---|---|---|",
    ]
    names = {
        "ccf_a": "CCF-A venue",
        "recent": "Last 3 years",
        "high_cited": "≥20 citations a year",
    }
    for k, name in names.items():
        lines.append(
            f"| {name} | {_pct(c.pref_shown[k], c.shown)} | {_pct(c.pref_gold[k], c.gold_with_flags)} |"
        )
    return "\n".join(lines) + "\n"


class RunMetrics(BaseModel):
    """One slots run over a fixed set of spots (see `compare_runs`)."""

    name: str
    spots: int = 0
    gold: int = 0
    found: int = 0  # author citations among the shown papers
    at5: int = 0  # ... among the first 5 shown
    at10: int = 0
    mrr: float = 0.0  # mean over spots of 1 / rank of the first author citation
    spots_hit: int = 0
    counts: AltCounts = AltCounts()
    tokens: int = 0
    median_seconds: float = 0.0
    per_spot: dict[str, int] = {}  # spot -> author citations found


def run_metrics(
    name: str,
    rows: list[dict],
    cutoff: dict[str, int],
    db: sqlite3.Connection,
    min_co: int = MIN_CO,
) -> RunMetrics:
    """`rows`: SpotOutcome dicts (slots-run spots.jsonl) of the spots to compare."""
    import statistics

    m = RunMetrics(name=name, spots=len(rows))
    alt_rows = []
    rr = 0.0
    secs = []
    for o in rows:
        gold = [set(g) for g in o["gold_nodes"] if g]
        shown = [c["rec"]["node"] for c in o.get("cands", []) if c["rec"].get("node")]
        alt_rows.append(
            AltRow(
                item=o["spot_id"],
                shown=shown,
                gold=gold,
                cutoff_year=cutoff.get(o["spot_id"], 2026),
            )
        )
        hits = [i for i, n in enumerate(shown) if any(n in g for g in gold)]
        m.gold += len(gold)
        found = sum(1 for g in gold if g & set(shown))
        m.found += found
        m.per_spot[o["spot_id"]] = found
        m.at5 += sum(1 for g in gold if g & set(shown[:5]))
        m.at10 += sum(1 for g in gold if g & set(shown[:10]))
        m.spots_hit += bool(hits)
        rr += 1 / (hits[0] + 1) if hits else 0.0
        m.tokens += o.get("tokens") or 0
        secs.append(o.get("seconds") or 0.0)
    m.mrr = rr / len(rows) if rows else 0.0
    m.median_seconds = statistics.median(secs) if secs else 0.0
    m.counts = alt_counts(alt_rows, db, min_co)
    return m


def compare_report(runs: list[RunMetrics], usd_per_mtok: float, title: str = "") -> str:
    """Markdown: one column per run, the first run is the reference for the
    better/worse spot counts."""

    def pct(a: int, b: int) -> str:
        return f"{a} ({100 * a / b:.0f}%)" if b else "0"

    ref = runs[0]
    head = "| | " + " | ".join(r.name for r in runs) + " |"
    sep = "|---|" + "---|" * len(runs)

    def row(label: str, f) -> str:
        return f"| {label} | " + " | ".join(f(r) for r in runs) + " |"

    def ch(r: RunMetrics) -> AltCounts:
        return r.counts

    lines = [
        f"# Run comparison{': ' + title if title else ''}",
        "",
        f"Spots: {ref.spots} (the same spots in every run); author citations: {ref.gold}",
        "",
        "## Strict recall (against the authors' own citations)",
        "",
        head,
        sep,
        row("Author citations found (any shown)", lambda r: pct(r.found, r.gold)),
        row("…in the first 5 shown (Recall@5)", lambda r: pct(r.at5, r.gold)),
        row("…in the first 10 shown (Recall@10)", lambda r: pct(r.at10, r.gold)),
        row("MRR (first author citation)", lambda r: f"{r.mrr:.3f}"),
        row("Spots with at least one", lambda r: pct(r.spots_hit, r.spots)),
        row(
            "Spots better / worse than " + ref.name,
            lambda r: (
                "—"
                if r is ref
                else (
                    f"{sum(r.per_spot.get(s, 0) > v for s, v in ref.per_spot.items())} / "
                    f"{sum(r.per_spot.get(s, 0) < v for s, v in ref.per_spot.items())}"
                )
            ),
        ),
        "",
        "## Shown papers: reasonable alternatives",
        "",
        head,
        sep,
        row("Shown (distinct per spot)", lambda r: str(ch(r).shown)),
        row("The authors' own choice", lambda r: pct(ch(r).author, ch(r).shown)),
        row("Linked to an author citation", lambda r: pct(ch(r).linked, ch(r).shown)),
        row(
            f"Co-cited with one (≥{MIN_CO} papers)",
            lambda r: pct(ch(r).co_cited, ch(r).shown),
        ),
        row(
            "Author's choice or reasonable alternative",
            lambda r: pct(ch(r).author + ch(r).linked + ch(r).co_cited, ch(r).shown),
        ),
        row("No citation evidence", lambda r: pct(ch(r).other, ch(r).shown)),
        "",
        "## Preference shares of the shown papers",
        "",
        head,
        sep,
        row("CCF-A venue", lambda r: pct(ch(r).pref_shown["ccf_a"], ch(r).shown)),
        row("Last 3 years", lambda r: pct(ch(r).pref_shown["recent"], ch(r).shown)),
        row(
            "≥20 citations a year",
            lambda r: pct(ch(r).pref_shown["high_cited"], ch(r).shown),
        ),
        "",
        "## Cost and time",
        "",
        head,
        sep,
        row("Tokens", lambda r: f"{r.tokens:,}"),
        row("DeepSeek (est.)", lambda r: f"${r.tokens * usd_per_mtok / 1e6:.2f}"),
        row("Median seconds per spot", lambda r: f"{r.median_seconds:.0f}"),
    ]
    return "\n".join(lines) + "\n"
