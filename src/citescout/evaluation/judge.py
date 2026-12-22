"""Independent LLM judge, labelling sheet and Cohen's kappa.

Recommendations that are not in the original reference list may still be valid
citations, so a separate judge (different prompt from the pipeline's) labels them
yes / partial / no and precision@10 counts them. Precision also counts truth hits.

L0-llm-only rows: only recs with verdict "exists" go to the LLM. "fabricated" recs
are not citations at all: precision counts them as "no" from their own verdict (no
label, so no key collision with another config's rec of the same title).
"unverified" recs are skipped and excluded from the precision denominator.
"""

from __future__ import annotations

import asyncio
import csv
import json
import logging
import random
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from citescout.evaluation.items import EvalItem
from citescout.evaluation.runner import ResultRow
from citescout.evaluation.sentences import ExternalIndex, external_index

log = logging.getLogger(__name__)

JUDGE_PROMPT = (
    "A writer wants to cite a paper for this sentence. Given the paper's title and "
    "abstract, is it an appropriate citation? Answer yes, partial or no, with a "
    "one-sentence reason. Reply as JSON: "
    '{"label": "yes" | "partial" | "no", "reason": "<one sentence>"}.'
)

MAX_ABSTRACT = 2000
_WEIGHT = {"yes": 1.0, "partial": 0.5, "no": 0.0}
SHEET_COLUMNS = ["id", "sentence", "paper_title", "paper_abstract", "human_label"]


class JudgeOut(BaseModel):
    label: Literal["yes", "partial", "no"]
    reason: str = ""


def rec_key(rec) -> str:
    """Label key of a recommendation: first non-empty of node, doi, key."""
    return rec.node or rec.doi or rec.key


def _top_non_hits(row: ResultRow, k: int = 10):
    hits = set(row.hits)
    return [r for rank, r in enumerate(row.recs[:k], start=1) if rank not in hits]


NO_LABEL_VERDICTS = ("fabricated", "unverified")  # L0 recs that need no judge label


def needs_label(rec) -> bool:
    """A non-hit rec the judge must label (L0 fabricated/unverified recs need none)."""
    return rec.verdict not in NO_LABEL_VERDICTS


def coverage(rows: list[ResultRow], labels: dict, k: int = 10) -> tuple[int, int]:
    """(labelled, needing a label) over the top-k non-hit recs of non-error rows."""
    have = total = 0
    for row in rows:
        if row.error:
            continue
        for rec in _top_non_hits(row, k):
            if needs_label(rec):
                total += 1
                have += (row.item_id, rec_key(rec)) in labels
    return have, total


def _one(db, sql: str, arg) -> str | None:
    r = db.execute(sql, (arg,)).fetchone()
    return r[0] if r else None


def _abstract(db, rec, ext: ExternalIndex | None = None) -> str | None:
    """The rec's abstract from the index: by index id or x: node, else (web and
    title-table recs) by DOI or title key in papers, then external works."""
    if db is None:
        return None
    text = None
    if rec.index_id is not None:
        text = _one(db, "SELECT abstract FROM papers WHERE id = ?", rec.index_id)
    elif rec.node and rec.node.startswith("x:"):
        text = _one(db, _EXT_SQL, rec.node[2:])
    else:
        doi = (rec.doi or "").strip().lower()
        oid = None
        if doi:
            text = _one(db, "SELECT abstract FROM papers WHERE doi = ? LIMIT 1", doi)
            oid = ext.dois.get(doi) if ext else None
        if not text and rec.key:
            text = _one(
                db, "SELECT abstract FROM papers WHERE norm_title = ? LIMIT 1", rec.key
            )
            oid = oid or (ext.titles.get(rec.key) if ext else None)
        if not text and oid:
            text = _one(db, _EXT_SQL, oid)
    return text[:MAX_ABSTRACT] if text else None


_EXT_SQL = "SELECT abstract FROM external_works WHERE openalex_id = ?"


def _load_cache(path: Path, repair: bool = False) -> dict[tuple[str, str], dict]:
    """Parse judge.jsonl; a partial trailing line is ignored, and with `repair` (the
    writer, `judge_rows`) the file is rewritten without it."""
    if not path.exists():
        return {}
    lines = path.read_text(encoding="utf-8").splitlines()
    good: list[dict] = []
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            d = json.loads(line)
            JudgeOut.model_validate({"label": d["label"]})
            d["item_id"], d["rec_key"]
            good.append(d)
        except (ValueError, KeyError, ValidationError):
            if any(x.strip() for x in lines[i + 1 :]):
                raise
            break
    text = "".join(json.dumps(d) + "\n" for d in good)
    if repair and text != path.read_text(encoding="utf-8"):
        path.write_text(text, encoding="utf-8")
    return {(d["item_id"], d["rec_key"]): d for d in good}


async def judge_rows(
    rows: list[ResultRow],
    items: list[EvalItem],
    db,
    llm,
    concurrency: int = 4,
    out: Path | None = None,
) -> dict[tuple[str, str], str]:
    """Label every top-10 recommendation that is not a truth hit.

    Keyed by (item_id, node or doi or key); each pair is judged once across configs
    and cached in `<out>/judge.jsonl` (resumable). Without `out` nothing is cached.
    """
    by_id = {i.id: i for i in items}
    ext = external_index(db) if db is not None else None
    path = out / "judge.jsonl" if out is not None else None
    cache = _load_cache(path, repair=True) if path else {}
    labels = {k: d["label"] for k, d in cache.items()}
    todo: dict[tuple[str, str], tuple[str, object]] = {}
    for row in rows:
        item = by_id.get(row.item_id)
        if item is None:
            continue
        for rec in _top_non_hits(row):
            pair = (row.item_id, rec_key(rec))
            if pair in labels or pair in todo or not needs_label(rec):
                continue
            todo[pair] = (item.text, rec)
    if not todo:
        return labels
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(concurrency)
    f = open(path, "a", encoding="utf-8") if path else None  # noqa: ASYNC230, SIM115

    async def one(pair, sentence: str, rec, abstract: str | None) -> None:
        user = (
            f"Sentence: {sentence}\n\nPaper title: {rec.title}\n"
            f"Paper abstract: {abstract or '(not available)'}"
        )
        async with sem:
            try:
                res = await llm.complete_json(JUDGE_PROMPT, user, JudgeOut)
            except Exception as e:  # noqa: BLE001 - one bad pair must not stop the rest
                log.warning("judge failed for %s: %s", pair, e)
                return
        labels[pair] = res.label
        if f:
            d = {
                "item_id": pair[0],
                "rec_key": pair[1],
                "label": res.label,
                "reason": res.reason,
            }
            f.write(json.dumps(d) + "\n")
            f.flush()

    try:
        await asyncio.gather(
            *(one(p, s, r, _abstract(db, r, ext)) for p, (s, r) in todo.items())
        )
    finally:
        if f:
            f.close()
    return labels


def precision_at(row: ResultRow, labels: dict, k: int = 10) -> float | None:
    """(truth hits + yes + 0.5 partial) / recommendations in the top k.

    "unverified" non-hit recs (L0) leave the denominator and "fabricated" ones count
    as "no" (their own verdict, not a label); unlabelled recs count as 0 (the report
    shows P@10 only at full judge coverage). None when every top-k rec was
    unverified (no precision to measure); 0.0 for a row without recommendations.
    """
    hits = set(row.hits)
    score = 0.0
    n = 0
    for rank, rec in enumerate(row.recs[:k], start=1):
        if rank in hits:
            score += 1.0
        elif rec.verdict == "unverified":
            continue
        elif rec.verdict != "fabricated":
            score += _WEIGHT.get(labels.get((row.item_id, rec_key(rec))), 0.0)
        n += 1
    if n == 0:
        return None if row.recs[:k] else 0.0
    return score / n


def export_label_sheet(
    labels: dict[tuple[str, str], str],
    items: list[EvalItem],
    rows: list[ResultRow],
    n: int = 100,
    seed: int = 13,
    path: Path = Path("data/eval/label_sheet.csv"),
    db=None,
) -> int:
    """Write the blind CSV (and `labels_key.json` beside it); returns rows written.

    Samples evenly from truth hits and judged non-hits, deduplicated by
    (item_id, rec-key). Fabricated recs (no judge call) are not sampled.
    """
    path = Path(path)
    by_id = {i.id: i for i in items}
    ext = external_index(db) if db is not None else None
    pool: dict[tuple[str, str], dict] = {}
    for row in rows:
        if row.item_id not in by_id:
            continue
        hits = set(row.hits)
        for rank, rec in enumerate(row.recs[:10], start=1):
            pair = (row.item_id, rec_key(rec))
            is_hit = rank in hits
            if not is_hit and (
                rec.verdict in ("fabricated", "unverified") or pair not in labels
            ):
                continue
            e = pool.setdefault(pair, {"rec": rec, "configs": [], "truth": False})
            e["truth"] = e["truth"] or is_hit
            if row.config not in e["configs"]:
                e["configs"].append(row.config)
    rng = random.Random(seed)
    truth = sorted(p for p, e in pool.items() if e["truth"])
    other = sorted(p for p, e in pool.items() if not e["truth"])
    rng.shuffle(truth)
    rng.shuffle(other)
    half = n // 2
    take_t = min(len(truth), max(half, n - len(other)))
    take_o = min(len(other), n - take_t)
    chosen = truth[:take_t] + other[:take_o]
    rng.shuffle(chosen)
    key: dict[str, dict] = {}
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(SHEET_COLUMNS)
        for i, pair in enumerate(chosen, start=1):
            sid = f"s{i:03d}"
            e = pool[pair]
            rec = e["rec"]
            w.writerow(
                [sid, by_id[pair[0]].text, rec.title, _abstract(db, rec, ext) or "", ""]
            )
            key[sid] = {
                "item_id": pair[0],
                "rec_key": pair[1],
                "configs": e["configs"],
                "judge_label": "truth" if e["truth"] else labels[pair],
            }
    (path.parent / "labels_key.json").write_text(
        json.dumps(key, indent=2), encoding="utf-8"
    )
    return len(chosen)


def cohen_kappa(a: list[str], b: list[str]) -> float:
    """Cohen's kappa of two equal-length label lists (0.0 when empty)."""
    if len(a) != len(b):
        raise ValueError("label lists differ in length")
    n = len(a)
    if n == 0:
        return 0.0
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in set(a) | set(b))
    if pe >= 1.0:
        return 1.0 if po == 1.0 else 0.0
    return (po - pe) / (1 - pe)


def kappa_report(sheet_csv: Path, key_json: Path) -> dict:
    """Agreement between the filled sheet and the judge (truth hits count as yes);
    the `*_judged` entries cover only pairs the judge labelled (key label not
    "truth"), the honest check on the judge itself."""
    key = json.loads(Path(key_json).read_text(encoding="utf-8"))
    human: list[str] = []
    judge: list[str] = []
    truth: list[bool] = []
    skipped = 0
    with open(sheet_csv, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            h = (r.get("human_label") or "").strip().lower()
            if not h:
                skipped += 1
                continue
            if h not in _WEIGHT:
                raise ValueError(f"bad human_label {h!r} for {r['id']}")
            j = key[r["id"]]["judge_label"]
            human.append(h)
            judge.append("yes" if j == "truth" else j)
            truth.append(j == "truth")

    def binary(xs: list[str]) -> list[str]:
        return ["no" if x == "no" else "yes" for x in xs]

    def stats(h: list[str], j: list[str], suffix: str = "") -> dict:
        n = len(h)
        agree = sum(x == y for x, y in zip(h, j, strict=True)) / n if n else 0.0
        return {
            f"agreement{suffix}": agree,
            f"kappa_3class{suffix}": cohen_kappa(h, j),
            f"kappa_binary{suffix}": cohen_kappa(binary(h), binary(j)),
        }

    jh = [h for h, t in zip(human, truth, strict=True) if not t]
    jj = [j for j, t in zip(judge, truth, strict=True) if not t]
    return {
        "n": len(human),
        "skipped": skipped,
        **stats(human, judge),
        "n_judged": len(jh),
        **stats(jh, jj, "_judged"),
    }
