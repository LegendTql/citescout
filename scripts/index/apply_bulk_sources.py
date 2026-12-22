"""Import abstracts / citation counts from bulk sources into the index, with validation (ops script).

  apply_bulk_sources.py s2 DB PAPERS_MATCH.jsonl ABSTRACTS.jsonl [--apply]
  apply_bulk_sources.py arxiv DB PART_DIR [--apply]

Without --apply it only reports. Quality rules:
- Semantic Scholar records are matched by exact DBLP key or DOI (done upstream) and must
  also agree on the title (same title key, or >= 0.85 similarity).
- arXiv records are matched by DOI, or by identical title key AND a shared author
  surname AND a year within [year-3, year+1].
- Abstracts shorter than 100 characters are ignored. Existing abstracts are never
  overwritten; citation counts only fill empty `cited_by`.
- arXiv ids (S2 externalids.ArXiv / the matched arXiv record) are written to
  `papers.arxiv_id` for every matched paper that passed the checks above (not only those
  whose abstract was missing), never overwriting an existing value. The column is added
  with ALTER TABLE when --apply is used on a database that lacks it.
- Validation: for papers that already have an abstract, the share of matches whose
  new abstract agrees with the existing one (word overlap >= 0.6) is reported.
"""

import difflib
import gzip
import json
import os
import re
import sqlite3
import sys
import unicodedata

from citescout.index.db import title_key

MIN_ABSTRACT = 100


def words(t: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", t.lower()))


def agree(a: str, b: str) -> bool:
    wa, wb = words(a), words(b)
    return bool(wa and wb) and len(wa & wb) / min(len(wa), len(wb)) >= 0.6


def same_title(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    ka, kb = title_key(a), title_key(b)
    return ka == kb or difflib.SequenceMatcher(None, ka, kb).ratio() >= 0.85


def fold(name: str) -> str:
    n = unicodedata.normalize("NFKD", name)
    return "".join(c for c in n if not unicodedata.combining(c)).lower().strip()


def surnames(authors_json: str | None, k: int = 3) -> set[str]:
    try:
        names = json.loads(authors_json or "[]")
    except ValueError:
        return set()
    out = set()
    for n in names[:k]:
        n = re.sub(r"\s+\d{4}$", "", n)  # DBLP homonym suffix, e.g. "Wei Zhang 0002"
        if n.split():
            out.add(fold(n.split()[-1]))
    return out


def has_arxiv_column(db: sqlite3.Connection, apply: bool) -> bool:
    """True if papers.arxiv_id exists; with --apply, add it first when missing."""
    if "arxiv_id" not in {r[1] for r in db.execute("PRAGMA table_info(papers)")}:
        if not apply:
            return False
        db.execute("ALTER TABLE papers ADD COLUMN arxiv_id TEXT")
        db.commit()
    return True


def existing_arxiv(db: sqlite3.Connection, has_col: bool) -> dict[int, str | None]:
    if not has_col:
        return {}
    return dict(db.execute("SELECT id, arxiv_id FROM papers"))


def report(
    name: str, checked: int, agreed: int, filled: int, cites: int, arxiv: int, apply: bool
) -> None:
    rate = f"{100 * agreed / checked:.1f}%" if checked else "n/a"
    verb = "filled" if apply else "would fill"
    print(f"[{name}] validation: {agreed}/{checked} agree with existing abstracts ({rate})")
    print(f"[{name}] {verb}: {filled:,} abstracts, {cites:,} citation counts, {arxiv:,} arXiv ids")


def run_s2(db: sqlite3.Connection, match_path: str, abs_path: str, apply: bool) -> None:
    rows = {r[0]: r for r in db.execute("SELECT id, title, abstract, cited_by FROM papers")}
    best: dict[int, dict] = {}
    rejected = 0
    for line in open(match_path):
        m = json.loads(line)
        row = rows.get(m["id"])
        if row is None or not same_title(row[1], m.get("title")):
            rejected += 1
            continue
        if m["id"] not in best or m["match"] == "dblp":
            best[m["id"]] = m
    print(f"[s2] matched papers: {len(best):,} (title check rejected {rejected:,})")
    by_cid = {m["corpusid"]: pid for pid, m in best.items()}
    checked = agreed = filled = cites = 0
    updates: list[tuple] = []
    for line in open(abs_path):
        a = json.loads(line)
        pid = by_cid.get(a["corpusid"])
        text = (a.get("abstract") or "").strip()
        if pid is None or len(text) < MIN_ABSTRACT:
            continue
        existing = rows[pid][2]
        if existing:
            checked += 1
            agreed += agree(existing, text)
        else:
            filled += 1
            updates.append((text, pid))
    cite_updates = [
        (m["citationcount"], str(m["corpusid"]), pid)
        for pid, m in best.items()
        if rows[pid][3] is None and m.get("citationcount") is not None
    ]
    cites = len(cite_updates)
    has_col = has_arxiv_column(db, apply)
    have_ax = existing_arxiv(db, has_col)
    arxiv_updates = [
        (m["arxiv"].strip(), pid)
        for pid, m in best.items()
        if (m.get("arxiv") or "").strip() and not have_ax.get(pid)
    ]
    report("s2", checked, agreed, filled, cites, len(arxiv_updates), apply)
    if apply:
        for i in range(0, len(updates), 2000):
            db.executemany(
                "UPDATE papers SET abstract=?, abstract_src='s2bulk' WHERE id=? AND abstract IS NULL",
                updates[i : i + 2000],
            )
            db.commit()
        for i in range(0, len(cite_updates), 2000):
            db.executemany(
                "UPDATE papers SET cited_by=?, s2_id=COALESCE(s2_id, ?) WHERE id=? AND cited_by IS NULL",
                cite_updates[i : i + 2000],
            )
            db.commit()
        for i in range(0, len(arxiv_updates), 2000):
            db.executemany(
                "UPDATE papers SET arxiv_id=? WHERE id=? AND arxiv_id IS NULL",
                arxiv_updates[i : i + 2000],
            )
            db.commit()


def run_arxiv(db: sqlite3.Connection, part_dir: str, apply: bool) -> None:
    by_doi: dict[str, int] = {}
    by_key: dict[str, list[int]] = {}
    info: dict[int, tuple] = {}
    for pid, title, doi, year, authors, abstract in db.execute(
        "SELECT id, title, doi, year, authors, abstract FROM papers WHERE main_track=1 AND non_paper=0"
    ):
        info[pid] = (year, surnames(authors), abstract)
        if doi:
            by_doi[doi.lower()] = pid
        if title:
            by_key.setdefault(title_key(title), []).append(pid)
    checked = agreed = filled = 0
    updates: dict[int, str] = {}
    ids: dict[int, str] = {}
    for fn in sorted(os.listdir(part_dir)):
        if not fn.startswith("part_"):
            continue
        with gzip.open(os.path.join(part_dir, fn), "rt") as f:
            for line in f:
                r = json.loads(line)
                text = (r.get("abstract") or "").strip()
                cands = []
                if r.get("doi") and r["doi"].lower() in by_doi:
                    cands = [by_doi[r["doi"].lower()]]
                elif r.get("title"):
                    ay = int((r.get("created") or "0")[:4] or 0)
                    names = {fold(a) for a in r.get("authors") or []}
                    for pid in by_key.get(title_key(r["title"]), []):
                        year, sn, _ = info[pid]
                        if year and ay and year - 3 <= ay <= year + 1 and sn & names:
                            cands.append(pid)
                if len(cands) != 1:  # ambiguous or none: skip
                    continue
                pid = cands[0]
                if (r.get("arxiv") or "").strip():
                    ids.setdefault(pid, r["arxiv"].strip())
                if len(text) < MIN_ABSTRACT:
                    continue
                existing = info[pid][2]
                if existing:
                    checked += 1
                    agreed += agree(existing, text)
                elif pid not in updates:
                    updates[pid] = text
    filled = len(updates)
    has_col = has_arxiv_column(db, apply)
    have_ax = existing_arxiv(db, has_col)
    arxiv_items = [(a, pid) for pid, a in ids.items() if not have_ax.get(pid)]
    report("arxiv", checked, agreed, filled, 0, len(arxiv_items), apply)
    if apply:
        items = [(t, pid) for pid, t in updates.items()]
        for i in range(0, len(items), 2000):
            db.executemany(
                "UPDATE papers SET abstract=?, abstract_src='arxiv' WHERE id=? AND abstract IS NULL",
                items[i : i + 2000],
            )
            db.commit()
        for i in range(0, len(arxiv_items), 2000):
            db.executemany(
                "UPDATE papers SET arxiv_id=? WHERE id=? AND arxiv_id IS NULL",
                arxiv_items[i : i + 2000],
            )
            db.commit()


if __name__ == "__main__":
    mode, dbp = sys.argv[1], sys.argv[2]
    apply = "--apply" in sys.argv
    conn = sqlite3.connect(dbp, timeout=300)
    if mode == "s2":
        run_s2(conn, sys.argv[3], sys.argv[4], apply)
    elif mode == "arxiv":
        run_arxiv(conn, sys.argv[3], apply)
    else:
        sys.exit("mode must be s2 or arxiv")
