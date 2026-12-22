"""Paper-level evaluation items: a paper's title + abstract, truth = its resolved references."""

from __future__ import annotations

import random
import sqlite3
from datetime import date

from citescout.evaluation.items import EvalItem, TruthRef
from citescout.index.db import title_key
from citescout.index.match import to_date as _date


def _item(
    db: sqlite3.Connection, row: sqlite3.Row, cutoff: date, split: str, min_truth: int
):
    pid = row["id"]
    refs = db.execute(
        "SELECT cited_paper, cited_openalex FROM refs WHERE citing = ?", (pid,)
    ).fetchall()
    own_key = title_key(row["title"])
    own_doi = row["doi"].lower() if row["doi"] else None
    truth: dict[str, TruthRef] = {}
    unresolved = 0
    for r in refs:
        if r["cited_paper"] is not None:
            node = f"p:{r['cited_paper']}"
            if r["cited_paper"] == pid:
                continue
            p = db.execute(
                "SELECT title, doi, year, pub_date FROM papers WHERE id = ?",
                (r["cited_paper"],),
            ).fetchone()
            if p is None:
                unresolved += 1
                continue
            when = _date(p["pub_date"], p["year"])
        elif r["cited_openalex"]:
            node = f"x:{r['cited_openalex']}"
            p = db.execute(
                "SELECT title, doi, year FROM external_works WHERE openalex_id = ?",
                (r["cited_openalex"],),
            ).fetchone()
            if p is None:
                unresolved += 1
                continue
            when = date(p["year"], 1, 1) if p["year"] else None
        else:
            unresolved += 1
            continue
        if when is not None and when >= cutoff:
            continue
        if not p["title"]:
            unresolved += 1
            continue
        doi = p["doi"].lower() if p["doi"] else None
        key = title_key(p["title"])
        if key == own_key or (doi and doi == own_doi):
            continue  # the paper itself under another row (twin/duplicate)
        truth[node] = TruthRef(node=node, doi=doi, key=key, title=p["title"])
    if len(truth) < min_truth:
        return None
    keys = [title_key(row["title"])]
    if row["doi"]:
        keys.insert(0, row["doi"].lower())
    if row["arxiv_id"]:
        keys.insert(0, f"arxiv:{row['arxiv_id'].lower()}")
    return EvalItem(
        id=f"paper-{pid}",
        kind="paper",
        text=f"{row['title']}. {row['abstract']}",
        truth=list(truth.values()),
        published_before=cutoff,
        exclude=[f"p:{pid}"],
        exclude_keys=keys,
        split=split,
        source={
            "paper_id": pid,
            "venue": row["venue_abbr"],
            "year": row["year"],
            "refs_total": len(refs),
            "unresolved": unresolved,
        },
    )


def build_paper_items(
    db: sqlite3.Connection,
    *,
    venues: list[str],
    years: tuple[int, int],
    n: int,
    seed: int,
    heldout_after: date,
    min_truth: int = 10,
) -> list[EvalItem]:
    """Sample up to `n` papers (half heldout, half seen when both exist) with enough truth."""
    marks = ",".join("?" * len(venues))
    rows = db.execute(
        f"""SELECT id, title, abstract, year, pub_date, venue_abbr, doi, arxiv_id FROM papers
            WHERE main_track = 1 AND COALESCE(non_paper, 0) = 0
              AND venue_abbr IN ({marks}) AND year BETWEEN ? AND ?
              AND abstract IS NOT NULL AND abstract != '' ORDER BY id""",
        (*venues, years[0], years[1]),
    ).fetchall()
    pools: dict[str, list] = {"heldout": [], "seen": []}
    for r in rows:
        d = _date(r["pub_date"], r["year"])
        pools["heldout" if d >= heldout_after else "seen"].append((r, d))
    rng = random.Random(seed)
    for pool in pools.values():
        rng.shuffle(pool)

    def take(split: str, quota: int) -> list[EvalItem]:
        out: list[EvalItem] = []
        for r, d in pools[split]:
            if len(out) >= quota:
                break
            it = _item(db, r, d, split, min_truth)
            if it:
                out.append(it)
        return out

    held = take("heldout", n // 2)
    seen = take("seen", n - len(held) if len(held) < n // 2 else n - n // 2)
    if len(held) + len(seen) < n and len(held) == n // 2:
        held = take("heldout", n - len(seen))
    return sorted(held + seen, key=lambda i: i.source["paper_id"])
