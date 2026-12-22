"""Per-spot evaluation data: citation spots of real papers, with gold from the extraction.

A spot is one bracket group of citation markers in a sentence. The markers of the
group are removed from the sentence (other groups stay as `[n]`), the group's
references are the gold, resolved to index nodes (the work and its same-work
versions, e.g. an arXiv/conference pair).
"""

from __future__ import annotations

import json
import random
import re
import sqlite3
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from citescout.index.db import title_key
from citescout.index.match import (
    IndexCand,
    best_index_match,
    external_index,
    index_candidates,
    match_titles,
    year_ok,
)
from citescout.scan import is_non_paper


class PaperMeta(BaseModel):
    """What the extraction rows do not carry about the citing paper."""

    title: str
    date: date
    doi: str | None = None
    arxiv_id: str | None = None
    node: str | None = None  # index node of the citing paper, e.g. "p:123"


class UnresolvedPapersError(ValueError):
    """Papers whose citing paper cannot be excluded (no metadata, or no node/DOI/arXiv id)."""

    def __init__(self, stems: list[str]) -> None:
        self.stems = stems
        super().__init__(
            "citing paper cannot be resolved (no metadata, index node, DOI or arXiv id) "
            "for: " + ", ".join(stems)
        )


class GoldRef(BaseModel):
    title: str
    raw_reference: str
    # index nodes of the work and its same-work versions; nodes[0] is the
    # reference's own node; empty when the work is outside the index
    nodes: list[str] = []
    is_page: bool = False
    ref_id: str | None = None  # id in the paper's reference list (<stem>.refs.json)
    doi: str | None = None  # of the index record, when resolved
    # ids of the paper's other references that are the same work (versions)
    twin_ref_ids: list[str] = []


class SpotLabel(BaseModel):
    designated: bool
    attaches_to: str = ""
    form: str = ""


class Spot(BaseModel):
    id: str
    paper: str  # stem of the extraction file
    paper_date: date
    split: Literal["dev", "test"]
    sentence: str  # the group's markers removed; other citations stay as `[n]`
    previous: str = ""
    following: str = ""
    gold: list[GoldRef]
    label: SpotLabel | None = None
    removed_at: int = 0  # where the markers were, in `sentence`
    # the citing paper, to keep it out of its own results (as for an EvalItem)
    exclude: list[str] = []
    exclude_keys: list[str] = []
    # gold ref ids whose work is cited at another spot of the paper
    cited_elsewhere: list[str] = []
    # reference ids (gold and same-work twins) left out of the warm bibliography: the
    # work is not cited at any other spot
    bib_drop: list[str] = []


# --- markers ---------------------------------------------------------------------------


def marker_groups(markers: list[str]) -> list[list[int]]:
    """Indices of consecutive markers that share one bracket: a marker starting with
    "[" opens a group, one ending with "]" closes it; a lone "[37]" is a group."""
    groups: list[list[int]] = []
    cur: list[int] | None = None
    for i, m in enumerate(markers):
        m = m.strip()
        if m.startswith("[") or cur is None:
            cur = [i]
            groups.append(cur)
        else:
            cur.append(i)
        if m.endswith("]"):
            cur = None
    return groups


def find_group(
    sentence: str, markers: list[str], start: int = 0
) -> tuple[int, int] | None:
    """(start, end) of the group's markers in the sentence, searched from `start`."""
    parts = [re.escape(m.strip()) for m in markers if m.strip()]
    m = re.compile(r"\s*".join(parts)).search(sentence, start) if parts else None
    return (m.start(), m.end()) if m else None


def cut(sentence: str, a: int, end: int, floor: int = 0) -> tuple[str, int]:
    """The sentence without [a, end) and the spaces before it ("latency [14]," ->
    "latency,"); also the position of the cut."""
    while a > floor and sentence[a - 1] == " ":
        a -= 1
    return sentence[:a] + sentence[end:], a


def remove_group(
    sentence: str, markers: list[str], start: int = 0
) -> tuple[str, int, int]:
    """(sentence without the group's markers, position of the removal, end of the
    match in the original sentence); position -1 when the group is not found."""
    span = find_group(sentence, markers, start)
    if span is None:
        return sentence, -1, start
    out, a = cut(sentence, span[0], span[1], start)
    return out, a, span[1]


def sentence_groups(
    sentence: str, markers: list[str]
) -> list[tuple[list[int], int, int]]:
    """Spots of one sentence: (marker indices, start, end) per bracket group, in
    order. Brackets that touch each other ("[21][23]", "[1], [2]": only whitespace
    or commas between them) form one group. Groups not found in the text are dropped."""
    out: list[tuple[list[int], int, int]] = []
    cursor = 0
    for idxs in marker_groups(markers):
        span = find_group(sentence, [markers[i] for i in idxs], cursor)
        if span is None:
            continue
        cursor = span[1]
        if out and re.fullmatch(r"[\s,]*", sentence[out[-1][2] : span[0]]):
            prev = out[-1]
            out[-1] = (prev[0] + idxs, prev[1], span[1])
        else:
            out.append((idxs, span[0], span[1]))
    return out


# --- gold ------------------------------------------------------------------------------


def resolve_work(
    db: sqlite3.Connection,
    title: str,
    year: int | None,
    authors: list[str],
    ext=None,
) -> tuple[list[str], str | None]:
    """Index nodes of the work (first) and of its same-work versions, and the DOI of
    the matched record."""
    if not title_key(title or ""):
        return [], None
    ext = ext or external_index(db)
    best = best_index_match(db, title, year, authors, ext=ext)
    if not isinstance(best, IndexCand) or not best.node:
        return [], None
    nodes = [best.node]
    for c in index_candidates(db, title, ext=ext):
        if (
            c.node
            and c.node not in nodes
            and match_titles(best.title, c.title)
            and year_ok(best.year, c.year)
        ):
            nodes.append(c.node)
    return nodes, best.doi


def resolve_nodes(db, title, year, authors, ext=None) -> list[str]:
    return resolve_work(db, title, year, authors, ext)[0]


def _year(s) -> int | None:
    s = str(s or "")
    return int(s) if s.isdigit() else None


def _gold(db, ref: dict, raw: str, ext) -> GoldRef:
    title = ref.get("title") or ""
    nodes, doi = resolve_work(
        db, title, _year(ref.get("year")), ref.get("authors") or [], ext
    )
    page = not nodes and is_non_paper(
        {
            "type": "misc",
            "url": raw if "http" in raw.lower() else "",
            "venue": ref.get("venue"),
        }
    )
    return GoldRef(
        title=title,
        raw_reference=raw,
        nodes=nodes,
        is_page=page,
        ref_id=ref.get("id"),
        doi=doi,
    )


def _citing(db, meta: PaperMeta, ext) -> tuple[list[str], list[str], bool]:
    """(exclusion nodes, exclusion keys, resolved). Resolved: the citing paper has an
    index node, a DOI or an arXiv id (the title key alone is no protection)."""
    keys = [title_key(meta.title)] if title_key(meta.title or "") else []
    if meta.doi:
        keys.insert(0, meta.doi.lower())
    if meta.arxiv_id:
        keys.insert(0, f"arxiv:{meta.arxiv_id.lower()}")
    nodes: list[str] = [meta.node] if meta.node else []
    if not nodes and meta.doi:
        row = db.execute(
            "SELECT id FROM papers WHERE lower(doi) = ?", (meta.doi.lower(),)
        ).fetchone()
        if row:
            nodes.append(f"p:{row['id']}")
    if not nodes and meta.title:
        nodes = resolve_nodes(db, meta.title, meta.date.year, [], ext)[:1]
    if nodes:  # its versions in the index
        for n in resolve_nodes(db, meta.title, meta.date.year, [], ext):
            if n not in nodes:
                nodes.append(n)
    return nodes, keys, bool(nodes or meta.doi or meta.arxiv_id)


# --- build -----------------------------------------------------------------------------


def _rows(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _twin_groups(
    refs: dict[str, dict], gold_by_id: dict[str, GoldRef], db, ext
) -> dict[str, set[str]]:
    """ref id -> ids of the paper's references that are the same work (itself
    included): equal title key, or a shared index node."""
    works: dict[str, GoldRef] = {}
    for rid, r in refs.items():
        if not (r.get("title") or "").strip():
            continue
        works[rid] = gold_by_id.get(rid) or _gold(db, {**r, "id": rid}, "", ext)
    out: dict[str, set[str]] = {rid: {rid} for rid in works}
    ids = list(works)
    for i, a in enumerate(ids):
        for b in ids[i + 1 :]:
            ga, gb = works[a], works[b]
            if title_key(ga.title) == title_key(gb.title) or set(ga.nodes) & set(
                gb.nodes
            ):
                out[a].add(b)
                out[b].add(a)
    return out


def _paper_spots(
    stem: str,
    rows: list[dict],
    refs: dict[str, dict],
    db: sqlite3.Connection,
    meta: PaperMeta,
    split: str,
    ext,
) -> list[Spot]:
    nodes, keys, _ = _citing(db, meta, ext)
    cache: dict = {}
    # rows of one sentence, in order
    sentences: list[list[dict]] = []
    for r in rows:
        if sentences and sentences[-1][0]["sentence"] == r["sentence"]:
            sentences[-1].append(r)
        else:
            sentences.append([r])
    spots: list[Spot] = []
    for si, srows in enumerate(sentences):
        text = srows[0]["sentence"]
        for gi, (idxs, a, end) in enumerate(
            sentence_groups(text, [r["marker"] for r in srows])
        ):
            sent, at = cut(text, a, end)
            gold = []
            for r in (srows[i] for i in idxs):
                if not r.get("ref"):
                    continue
                ck = (r["ref"].get("id"), r["ref"].get("title"))
                if ck not in cache:
                    cache[ck] = _gold(db, r["ref"], r.get("ref_raw") or "", ext)
                gold.append(cache[ck])
            if not gold:
                continue
            spots.append(
                Spot(
                    id=f"{stem}#{si}.{gi}",
                    paper=stem,
                    paper_date=meta.date,
                    split=split,  # type: ignore[arg-type]
                    sentence=sent,
                    previous=srows[0].get("prev") or "",
                    following=srows[0].get("next") or "",
                    gold=gold,
                    removed_at=at,
                    exclude=list(nodes),
                    exclude_keys=list(keys),
                )
            )
    # works: a reference and its same-work twins among the paper's references
    by_id = {g.ref_id: g for s in spots for g in s.gold if g.ref_id}
    twins = _twin_groups(refs, by_id, db, ext)
    cited_at: dict[str, set[str]] = {}  # ref id -> spots whose gold it is
    for s in spots:
        for g in s.gold:
            if g.ref_id:
                cited_at.setdefault(g.ref_id, set()).add(s.id)
    for s in spots:
        drop: set[str] = set()
        elsewhere: list[str] = []
        for g in s.gold:
            if not g.ref_id:
                continue
            work = twins.get(g.ref_id, {g.ref_id})
            g.twin_ref_ids = sorted(work - {g.ref_id})
            for t in g.twin_ref_ids:  # a twin counts as the gold
                tg = by_id.get(t) or _gold(db, {**refs[t], "id": t}, "", ext)
                g.nodes = list(dict.fromkeys([*g.nodes, *tg.nodes]))
            other = any(cited_at.get(w, set()) - {s.id} for w in work)
            if other:
                elsewhere.append(g.ref_id)
            else:
                drop |= work
        s.cited_elsewhere = elsewhere
        s.bib_drop = sorted(drop)
    return spots


def build_spots(
    extraction_dirs: list[Path],
    db: sqlite3.Connection,
    papers_meta: dict[str, PaperMeta],
    dev_papers: set[str],
    skipped: list[str] | None = None,
) -> list[Spot]:
    """Spots of every extraction file (`<stem>.jsonl`).

    Rows without a reference are dropped; markers of one bracket group (touching
    brackets too) make one spot. Every spot gets a non-empty exclusion of its citing
    paper. A paper with no metadata, or whose citing paper has no index node, DOI or
    arXiv id, raises `UnresolvedPapersError` listing the stems; with a `skipped` list
    those papers are left out and their stems appended to it instead.
    """
    ext = external_index(db)
    spots: list[Spot] = []
    unresolved: list[str] = []
    for d in extraction_dirs:
        for path in sorted(Path(d).glob("*.jsonl")):
            stem = path.stem
            meta = papers_meta.get(stem)
            if meta is None or not _citing(db, meta, ext)[2]:
                unresolved.append(stem)
                continue
            spots += _paper_spots(
                stem,
                _rows(path),
                load_refs(extraction_dirs, stem),
                db,
                meta,
                "dev" if stem in dev_papers else "test",
                ext,
            )
    if unresolved:
        if skipped is None:
            raise UnresolvedPapersError(unresolved)
        skipped += unresolved
    return spots


def load_refs(extraction_dirs: list[Path], stem: str) -> dict[str, dict]:
    """`refs` of `<stem>.refs.json` (id -> reference), {} when there is none."""
    for d in extraction_dirs:
        p = Path(d) / f"{stem}.refs.json"
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8")).get("refs", {})
    return {}


def warm_bib(
    spot: Spot, refs: dict[str, dict], fraction: float = 1.0
) -> dict[str, dict]:
    """The citing paper's other references as bib-like entries, keyed `ref<id>`. The
    spot's gold and its same-work twins are left out unless the work is cited at
    another spot (`Spot.bib_drop`). `fraction` < 1 keeps that share of the entries
    (a draft whose bibliography is not finished); the choice is fixed per paper and
    reference, so every spot of a paper sees the same partial bibliography."""
    drop = set(spot.bib_drop)
    bib: dict[str, dict] = {}
    for rid, r in refs.items():
        if rid in drop or not (r.get("title") or "").strip():
            continue
        if fraction < 1.0 and _keep_share(f"{spot.paper}|{rid}") >= fraction:
            continue
        e = {"title": r["title"], "year": str(r.get("year") or "")}
        if r.get("authors"):
            e["author"] = " and ".join(r["authors"])
        if r.get("doi"):
            e["doi"] = r["doi"]
        bib[bib_key(rid)] = e
    return bib


def _keep_share(key: str) -> float:
    """A stable number in [0, 1) for `key`."""
    import hashlib

    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big") / 2**64


def bib_key(ref_id: str) -> str:
    return f"ref{ref_id}"


# --- labels, sampling, files --------------------------------------------------------------


def load_labels(path: Path) -> dict[str, SpotLabel]:
    """JSONL `{"id", "designated", "attaches_to", "form"}` -> id -> label."""
    out: dict[str, SpotLabel] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                d = json.loads(line)
                out[d["id"]] = SpotLabel(
                    designated=bool(d["designated"]),
                    attaches_to=d.get("attaches_to") or "",
                    form=d.get("form") or "",
                )
    return out


def sample_spots(spots: list[Spot], per_paper: int, seed: int) -> list[Spot]:
    """Up to `per_paper` spots of each paper, chosen by `Random(seed)` (the same
    spots for the same input), in the input order."""
    by_paper: dict[str, list[Spot]] = {}
    for s in spots:
        by_paper.setdefault(s.paper, []).append(s)
    keep: set[str] = set()
    for paper in sorted(by_paper):
        group = sorted(by_paper[paper], key=lambda s: s.id)
        random.Random(f"{seed}:{paper}").shuffle(group)
        keep.update(s.id for s in group[:per_paper])
    return [s for s in spots if s.id in keep]


def save_spots(spots: list[Spot], path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(s.model_dump_json() + "\n" for s in spots)


def load_spots(path: Path) -> list[Spot]:
    with open(path, encoding="utf-8") as f:
        return [Spot.model_validate_json(line) for line in f if line.strip()]
