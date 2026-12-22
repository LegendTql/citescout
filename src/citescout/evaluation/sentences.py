"""Sentence-level evaluation items: citation sentences from a paper's arXiv LaTeX source."""

from __future__ import annotations

import io
import random
import re
import sqlite3
import tarfile
import zlib
from datetime import date
from pathlib import Path, PurePosixPath

import httpx

from citescout.evaluation.items import EvalItem, TruthRef
from citescout.evaluation.latex import (
    citation_sentences,
    find_main_tex,
    flatten,
    parse_bbl,
    parse_bib,
)
from citescout.evaluation.papers import _date
from citescout.index.db import title_key
from citescout.index.match import ExternalIndex, external_index
from citescout.text import strip_author_prefix

EPRINT_URL = "https://arxiv.org/e-print/{}"
KEEP_SUFFIXES = (".tex", ".bib", ".bbl")
MAX_TEXT_BYTES = 20 * 1024 * 1024  # extracted text per paper
MAX_RAW_BYTES = 200 * 1024 * 1024  # decompressed archive
PREFERRED_SECTIONS = ("related", "background", "motivation")


# --- download -------------------------------------------------------------


def cache_path(arxiv_id: str, cache_dir: Path) -> Path:
    return Path(cache_dir) / (re.sub(r"[^A-Za-z0-9._-]", "_", arxiv_id) + ".src")


def _safe_name(name: str) -> str | None:
    if not name or "\\" in name or "\x00" in name:
        return None
    p = PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts:
        return None
    parts = [x for x in p.parts if x != "."]
    return "/".join(parts) if parts else None


def _decode(b: bytes) -> str:
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("latin-1")


def _gunzip(raw: bytes) -> bytes | None:
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        out = d.decompress(raw, MAX_RAW_BYTES)
    except (zlib.error, EOFError):
        return None
    return out


def _extract(raw: bytes) -> dict[str, str] | None:
    """Source files from raw e-print bytes, detected by content; None when no source."""
    if raw[:4] == b"%PDF":
        return None
    if raw[:2] == b"\x1f\x8b":
        data = _gunzip(raw)
        if data is None:
            return None
    else:
        data = raw
    files: dict[str, str] = {}
    try:
        tf = tarfile.open(fileobj=io.BytesIO(data), mode="r:")  # noqa: SIM115 (closed below)
    except tarfile.TarError:
        if raw[:2] == b"\x1f\x8b" and b"\x00" not in data[:4096]:
            return {"main.tex": _decode(data)[:MAX_TEXT_BYTES]}  # single gzipped .tex
        return None
    total = 0
    with tf:
        try:
            for m in tf:
                name = _safe_name(m.name)
                if (
                    name is None
                    or not m.isreg()
                    or not name.lower().endswith(KEEP_SUFFIXES)
                ):
                    continue
                if total + m.size > MAX_TEXT_BYTES:
                    continue
                f = tf.extractfile(m)
                if f is None:
                    continue
                total += m.size
                files[name] = _decode(f.read())
        except (tarfile.TarError, EOFError):
            pass
    return files or None


async def fetch_source(
    arxiv_id: str, client: httpx.AsyncClient, cache_dir: Path
) -> dict[str, str] | None:
    """The .tex/.bib/.bbl files of an arXiv paper, or None (404 / PDF-only / unreadable).

    The raw download (or a 404 marker) is cached in `cache_dir`; callers space requests.
    """
    path = cache_path(arxiv_id, cache_dir)
    missing = path.with_suffix(".404")
    if missing.exists():
        return None
    if path.exists():
        raw = path.read_bytes()
    else:
        resp = await client.get(EPRINT_URL.format(arxiv_id))
        if resp.status_code == 404:
            path.parent.mkdir(parents=True, exist_ok=True)
            missing.touch()
            return None
        resp.raise_for_status()
        raw = resp.content
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return _extract(raw)


# --- key resolution -------------------------------------------------------


PAPER_DOI_SQL = "SELECT id, title, doi FROM papers WHERE doi = ? ORDER BY id LIMIT 1"


def resolve_key(
    entry: dict, db: sqlite3.Connection, ext: ExternalIndex | None = None
) -> TruthRef | None:
    """DOI -> paper or external work, else title key -> paper, else external work."""
    if ext is None:
        ext = external_index(db)
    doi = (entry.get("doi") or "").strip().lower()
    title = (entry.get("title") or "").strip()
    if doi:
        # papers.doi is stored lowercase, so the plain equality uses papers_doi.
        r = db.execute(PAPER_DOI_SQL, (doi,)).fetchone()
        if r:
            return TruthRef(
                node=f"p:{r['id']}",
                doi=doi,
                key=title_key(r["title"]),
                title=r["title"],
            )
        oid = ext.dois.get(doi)
        if oid:
            r = db.execute(
                "SELECT title FROM external_works WHERE openalex_id = ?", (oid,)
            ).fetchone()
            return TruthRef(
                node=f"x:{oid}", doi=doi, key=title_key(r["title"]), title=r["title"]
            )
    # the title as given first; cleaned variants only if that finds nothing
    for t in title_variants(title) if title else ():
        ref = _resolve_title_key(title_key(t), db, ext)
        if ref is not None:
            return ref
    return None


_LEAD_SURNAME = re.compile(r"^[A-Z][\w'\u2019-]+\.\s+(?=\S.{14})")
_LEAD_YEAR = re.compile(r"^(?:19|20)\d\d[a-z]?\.\s+")
# a venue tag glued to the end of a title: "(OSDI'18)", ". ICSE '24", ", SEC '25"
_VENUE_TAG = re.compile(
    r"(?:\s*\(\s*[A-Z][A-Za-z&]{1,15}\s*['\u2019]\s*\d{2}\s*\)"
    r"|[.,]\s+[A-Z][A-Za-z&]{1,15}\s*['\u2019]\s*\d{2})\s*\.?$"
)


def title_variants(title: str) -> list[str]:
    """The title, then cleaner readings of a badly extracted one (PDF extraction
    glue): without a leading author list and year ("A, B, and C. 2021. Title"), and
    without a trailing venue tag ("Title (OSDI'18)", "Title. ICSE '24")."""
    out = [title]
    t = strip_author_prefix(title)
    t2 = _LEAD_YEAR.sub("", t) if t != title else t
    t3 = _VENUE_TAG.sub("", t2).rstrip(" .")
    t4 = _LEAD_SURNAME.sub("", t3)  # last resort: "Sakallah. I4: ..."
    for v in (t, t2, t3, t4):
        if len(v.strip()) >= 10:
            out.append(v.strip())
    return list(dict.fromkeys(out))


def _resolve_title_key(
    key: str, db: sqlite3.Connection, ext: ExternalIndex
) -> TruthRef | None:
    """Title key -> paper (else the paper with this unique tail key) -> external work."""
    if not key:
        return None
    r = db.execute(
        "SELECT id, title, doi FROM papers WHERE norm_title = ? ORDER BY id LIMIT 1",
        (key,),
    ).fetchone()
    if r is None:  # the reference may have lost a "System:" prefix; unique tail only
        tail = db.execute(
            "SELECT id, title, doi FROM papers WHERE norm_tail = ? ORDER BY id LIMIT 2",
            (key,),
        ).fetchall()
        r = tail[0] if len(tail) == 1 else None
    if r:
        return TruthRef(
            node=f"p:{r['id']}",
            doi=r["doi"].lower() if r["doi"] else None,
            key=key,
            title=r["title"],
        )
    oid = ext.titles.get(key)
    if oid:
        r = db.execute(
            "SELECT title, doi FROM external_works WHERE openalex_id = ?", (oid,)
        ).fetchone()
        return TruthRef(
            node=f"x:{oid}",
            doi=r["doi"].lower() if r["doi"] else None,
            key=key,
            title=r["title"],
        )
    return None


def _node_date(db: sqlite3.Connection, node: str) -> date | None:
    kind, _, ident = node.partition(":")
    if kind == "p":
        r = db.execute(
            "SELECT pub_date, year FROM papers WHERE id = ?", (int(ident),)
        ).fetchone()
        return _date(r["pub_date"], r["year"]) if r else None
    r = db.execute(
        "SELECT year FROM external_works WHERE openalex_id = ?", (ident,)
    ).fetchone()
    return date(r["year"], 1, 1) if r and r["year"] else None


# --- items ----------------------------------------------------------------


def _bib_entries(files: dict[str, str]) -> dict[str, dict]:
    entries: dict[str, dict] = {}
    for name, text in files.items():
        if name.endswith(".bbl"):
            for k, v in parse_bbl(text).items():
                entries.setdefault(k, {"title": v["title"], "doi": ""})
    for name, text in files.items():  # .bib wins over .bbl
        if name.endswith(".bib"):
            entries.update(parse_bib(text))
    return entries


class _Resolver:
    """Memoised bib-key -> TruthRef lookups for one paper."""

    def __init__(self, db, entries: dict[str, dict], ext: ExternalIndex) -> None:
        self.db, self.entries, self.ext = db, entries, ext
        self.memo: dict[str, TruthRef | None] = {}

    def __call__(self, key: str) -> TruthRef | None:
        if key not in self.memo:
            e = self.entries.get(key)
            self.memo[key] = resolve_key(e, self.db, self.ext) if e else None
        return self.memo[key]


def build_sentence_items(
    db: sqlite3.Connection,
    sources: dict[int, dict[str, str]],
    *,
    heldout_after: date,
    per_paper: int = 10,
    min_resolved: float = 0.5,
    seed: int = 13,
) -> list[EvalItem]:
    ext = external_index(db)
    items: list[EvalItem] = []
    for pid in sorted(sources):
        files = sources[pid]
        row = db.execute(
            "SELECT id, title, year, pub_date, doi, arxiv_id, venue_abbr FROM papers"
            " WHERE id = ?",
            (pid,),
        ).fetchone()
        main = find_main_tex(files)
        if row is None or main is None:
            continue
        cutoff = _date(row["pub_date"], row["year"])
        keys = [title_key(row["title"])]
        if row["doi"]:
            keys.insert(0, row["doi"].lower())
        if row["arxiv_id"]:
            keys.insert(0, f"arxiv:{row['arxiv_id'].lower()}")
        entries = _bib_entries(files)
        resolved = _Resolver(db, entries, ext)

        cands: list[tuple[bool, str, str, list[TruthRef], int, int]] = []
        for s in citation_sentences(flatten(files, main)):
            refs = [(k, resolved(k)) for k in s.keys]
            hit = [r for _, r in refs if r is not None]
            if not hit or len(hit) / len(s.keys) < min_resolved:
                continue
            truth: dict[str, TruthRef] = {}
            for r in hit:
                if r.node == f"p:{pid}" or r.node in truth:
                    continue
                if r.key == keys[-1] or (
                    r.doi and row["doi"] and r.doi == row["doi"].lower()
                ):
                    continue  # the paper itself under another row (twin/duplicate)
                when = _node_date(db, r.node)
                if cutoff is not None and when is not None and when >= cutoff:
                    continue
                truth[r.node] = r
            if not truth:
                continue
            pref = any(w in s.section for w in PREFERRED_SECTIONS)
            cands.append(
                (pref, s.text, s.section, list(truth.values()), len(hit), len(s.keys))
            )

        rng = random.Random(seed * 1_000_003 + pid)
        pref = [c for c in cands if c[0]]
        rest = [c for c in cands if not c[0]]
        rng.shuffle(pref)
        rng.shuffle(rest)
        chosen = (pref + rest)[:per_paper]
        split = "heldout" if cutoff is not None and cutoff >= heldout_after else "seen"
        for n, (_, text, section, truth, nres, ntot) in enumerate(chosen):
            items.append(
                EvalItem(
                    id=f"sent-{pid}-{n}",
                    kind="sentence",
                    text=text,
                    truth=truth,
                    published_before=cutoff,
                    exclude=[f"p:{pid}"],
                    exclude_keys=keys,
                    split=split,
                    source={
                        "paper_id": pid,
                        "venue": row["venue_abbr"],
                        "arxiv": row["arxiv_id"],
                        "section": section,
                        "keys_total": ntot,
                        "keys_resolved": nres,
                    },
                )
            )
    return items


def select_arxiv_papers(
    db: sqlite3.Connection,
    *,
    venues: list[str],
    years: tuple[int, int],
    n: int,
    seed: int,
    heldout_after: date,
) -> list[sqlite3.Row]:
    """Up to `n` main-track papers with an arXiv id, half heldout when possible."""
    marks = ",".join("?" * len(venues))
    rows = db.execute(
        f"""SELECT id, arxiv_id, year, pub_date FROM papers
            WHERE main_track = 1 AND COALESCE(non_paper, 0) = 0
              AND venue_abbr IN ({marks}) AND year BETWEEN ? AND ?
              AND arxiv_id IS NOT NULL AND arxiv_id != '' ORDER BY id""",
        (*venues, years[0], years[1]),
    ).fetchall()
    pools: dict[str, list] = {"heldout": [], "seen": []}
    for r in rows:
        d = _date(r["pub_date"], r["year"])
        pools["heldout" if d is not None and d >= heldout_after else "seen"].append(r)
    rng = random.Random(seed)
    for p in pools.values():
        rng.shuffle(p)
    half = n // 2
    held = pools["heldout"][:half]
    seen = pools["seen"][: n - len(held)]
    if len(held) + len(seen) < n:
        held = pools["heldout"][: n - len(seen)]
    return sorted(held + seen, key=lambda r: r["id"])
