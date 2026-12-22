"""Export the index as a redistributable dataset (Parquet + embedding shards).

Only parts whose sources allow redistribution are written (see RELEASE_ABSTRACT_SOURCES
and the dataset card): paper records (DBLP, CC0), abstracts from arXiv metadata (CC0),
OpenAlex (CC0) and the Semantic Scholar bulk abstracts dataset (ODC-BY 1.0), the
citation graph as identifiers (OpenAlex CC0, Semantic Scholar ODC-BY, links resolved by
CiteScout), open-access PDF links and the abstract embeddings. Never written: local
file paths, full text, citation-context sentences, reference strings, and abstracts
from publisher pages or the Semantic Scholar API.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

RELEASE_ABSTRACT_SOURCES = ("arxiv", "openalex", "s2bulk")
ROWS_PER_GROUP = 100_000
# the released tiers: main-track CCF and other listed venues, workshops, arXiv CS
RELEASED_TIERS = ("ccf", "workshop", "preprint")


@dataclass
class ExportStats:
    papers: int = 0
    abstracts: int = 0
    abstracts_by_source: dict[str, int] = field(default_factory=dict)
    citations: int = 0
    citations_resolved: int = 0
    external_works: int = 0
    pdf_links: int = 0
    embeddings: int = 0
    files: dict[str, str] = field(default_factory=dict)  # name -> sha256


def _pa():
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as e:  # pragma: no cover - the extra is missing
        raise RuntimeError(
            "the dataset export needs pyarrow: uv sync --extra dataset"
        ) from e
    return pa, pq


PAPER_SCHEMA = [
    ("id", "int64"),
    ("dblp_key", "string"),
    ("type", "string"),
    ("title", "string"),
    ("authors", "list<string>"),
    ("year", "int32"),
    ("venue", "string"),
    ("ccf_tier", "string"),
    ("kind", "string"),
    ("area", "string"),
    ("tier", "string"),
    ("non_paper", "bool"),
    ("pages", "string"),
    ("doi", "string"),
    ("arxiv_id", "string"),
    ("openalex_id", "string"),
    ("s2_id", "string"),
    ("cited_by", "int64"),
    ("pub_date", "string"),
    ("pdf_url", "string"),
]


def _arrow_type(pa, name: str):
    return {
        "int64": pa.int64(),
        "int32": pa.int32(),
        "string": pa.string(),
        "bool": pa.bool_(),
        "list<string>": pa.list_(pa.string()),
    }[name]


def _schema(pa, cols: list[tuple[str, str]]):
    return pa.schema([(n, _arrow_type(pa, t)) for n, t in cols])


def _write(pq, pa, path: Path, cols, rows_iter) -> int:
    """Write rows (tuples in `cols` order) to Parquet in row groups; the row count."""
    schema = _schema(pa, cols)
    n = 0
    with pq.ParquetWriter(path, schema, compression="zstd") as w:
        batch: list[tuple] = []
        for row in rows_iter:
            batch.append(row)
            if len(batch) >= ROWS_PER_GROUP:
                w.write_table(
                    pa.Table.from_pylist(
                        [
                            dict(zip([c for c, _ in cols], r, strict=True))
                            for r in batch
                        ],
                        schema,
                    )
                )
                n += len(batch)
                batch = []
        if batch:
            w.write_table(
                pa.Table.from_pylist(
                    [dict(zip([c for c, _ in cols], r, strict=True)) for r in batch],
                    schema,
                )
            )
            n += len(batch)
    return n


def _web_link(url: str | None) -> str | None:
    """Only http(s) links leave the machine (never a local path)."""
    return url if url and url.startswith(("http://", "https://")) else None


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def export_dataset(
    db: sqlite3.Connection,
    out: Path,
    *,
    vectors: Path | None = None,
    version: str | None = None,
    venues_csvs: list[Path] = (),
) -> ExportStats:
    """Write the dataset to `out` (created; existing files are replaced). Returns
    counts; `out/manifest.json` records them with the checksums."""
    pa, pq = _pa()
    out.mkdir(parents=True, exist_ok=True)
    stats = ExportStats()
    tiers = ",".join(f"'{t}'" for t in RELEASED_TIERS)
    released = f"tier IN ({tiers})"

    def papers():
        q = db.execute(
            f"""SELECT id, dblp_key, type, title, authors, year, venue_abbr, ccf_tier,
                       kind, area, tier, non_paper, pages, doi, arxiv_id, openalex_id,
                       s2_id, cited_by, pub_date, pdf_url
                FROM papers WHERE {released} ORDER BY id"""
        )
        for r in q:
            try:
                authors = json.loads(r[4]) if r[4] else []
            except ValueError:
                authors = []
            link = _web_link(r[19])
            stats.pdf_links += link is not None
            yield (
                r[0],
                r[1],
                r[2],
                r[3],
                [str(a) for a in authors],
                r[5],
                r[6],
                r[7],
                r[8],
                r[9],
                r[10],
                bool(r[11]),
                r[12],
                r[13],
                r[14],
                r[15],
                r[16],
                r[17],
                r[18],
                link,
            )

    stats.papers = _write(pq, pa, out / "papers.parquet", PAPER_SCHEMA, papers())

    srcs = ",".join(f"'{s}'" for s in RELEASE_ABSTRACT_SOURCES)

    def abstracts():
        q = db.execute(
            f"""SELECT id, abstract, abstract_src FROM papers
                WHERE {released} AND abstract IS NOT NULL AND abstract_src IN ({srcs})
                ORDER BY id"""
        )
        for r in q:
            stats.abstracts_by_source[r[2]] = stats.abstracts_by_source.get(r[2], 0) + 1
            yield r[0], r[1], r[2]

    stats.abstracts = _write(
        pq,
        pa,
        out / "abstracts.parquet",
        [("id", "int64"), ("abstract", "string"), ("source", "string")],
        abstracts(),
    )

    def citations():
        # identifiers only: reference strings (from PDFs or the S2 API) stay out
        q = db.execute(
            f"""SELECT r.citing, r.cited_paper, r.cited_openalex, r.cited_doi, r.src
                FROM refs r JOIN papers p ON p.id = r.citing
                WHERE p.{released}
                  AND (r.cited_paper IS NOT NULL OR r.cited_openalex IS NOT NULL
                       OR r.cited_doi IS NOT NULL)"""
        )
        for r in q:
            stats.citations_resolved += r[1] is not None
            yield r[0], r[1], r[2], r[3], r[4]

    stats.citations = _write(
        pq,
        pa,
        out / "citations.parquet",
        [
            ("citing", "int64"),
            ("cited_paper", "int64"),
            ("cited_openalex", "string"),
            ("cited_doi", "string"),
            ("source", "string"),
        ],
        citations(),
    )

    def external():
        for r in db.execute(
            "SELECT openalex_id, title, year, venue, doi, cited_by FROM external_works"
        ):
            yield tuple(r)

    stats.external_works = _write(
        pq,
        pa,
        out / "external_works.parquet",
        [
            ("openalex_id", "string"),
            ("title", "string"),
            ("year", "int32"),
            ("venue", "string"),
            ("doi", "string"),
            ("cited_by", "int64"),
        ],
        external(),
    )

    vdir = out / "venues"
    vdir.mkdir(exist_ok=True)
    for p in venues_csvs:
        shutil.copyfile(p, vdir / Path(p).name)

    if vectors is not None and (vectors / "manifest.json").is_file():
        stats.embeddings = _export_vectors(db, vectors, out / "embeddings", released)

    for p in sorted(out.rglob("*")):
        if p.is_file() and p.name not in ("manifest.json", "SHA256SUMS"):
            stats.files[str(p.relative_to(out))] = _sha256(p)
    (out / "SHA256SUMS").write_text(
        "".join(f"{h}  {n}\n" for n, h in stats.files.items()), encoding="utf-8"
    )
    manifest = {
        "name": "citescout-cs-papers",
        "version": version or date.today().strftime("v%Y.%m"),
        "built": date.today().isoformat(),
        "abstract_sources": list(RELEASE_ABSTRACT_SOURCES),
        **{k: v for k, v in asdict(stats).items() if k != "files"},
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return stats


def _export_vectors(
    db: sqlite3.Connection, vectors: Path, out: Path, released: str
) -> int:
    """Copy the embedding shards (float16), keeping only released papers' rows."""
    import numpy as np

    out.mkdir(parents=True, exist_ok=True)
    keep = np.fromiter(
        (r[0] for r in db.execute(f"SELECT id FROM papers WHERE {released}")),
        dtype=np.int64,
    )
    keep.sort()
    n = 0
    for ids_path in sorted(vectors.glob("ids_*.npy")):
        vec_path = ids_path.with_name(ids_path.name.replace("ids_", "vec_"))
        if not vec_path.is_file():
            continue
        ids = np.load(ids_path)
        mask = np.isin(ids, keep)
        if not mask.any():
            continue
        vecs = np.load(vec_path, mmap_mode="r")
        np.save(out / ids_path.name, ids[mask])
        np.save(out / vec_path.name, np.asarray(vecs[mask], dtype=np.float16))
        n += int(mask.sum())
    shutil.copyfile(vectors / "manifest.json", out / "manifest.json")
    return n


CARD = """---
license: odc-by
pretty_name: CiteScout CS papers
language:
- en
tags:
- scholarly
- citation-graph
- computer-science
- retrieval
size_categories:
- 1M<n<10M
configs:
- config_name: papers
  data_files: papers.parquet
- config_name: abstracts
  data_files: abstracts.parquet
- config_name: citations
  data_files: citations.parquet
- config_name: external_works
  data_files: external_works.parquet
---

# CiteScout CS papers ({version})

The paper index behind CiteScout, a citation-finding agent for
LaTeX papers in computer systems: {papers:,} computer-science papers (the CCF-listed
venues, ICLR and MLSys, systems workshops and arXiv CS), {abstracts:,} abstracts,
{citations:,} citation links and Qwen3-Embedding-8B vectors of the abstracts.
Built {built}.

## Files

| File | Rows | Content |
|---|---|---|
| `papers.parquet` | {papers:,} | id, DBLP key, title, authors, year, venue, CCF tier, area, tier (ccf / workshop / preprint), DOI, arXiv id, OpenAlex id, Semantic Scholar id, citation count, open-access PDF link ({pdf_links:,}) |
| `abstracts.parquet` | {abstracts:,} | id, abstract, source |
| `citations.parquet` | {citations:,} | citing paper id → cited paper id ({citations_resolved:,} resolved inside the dataset), OpenAlex id or DOI; source |
| `external_works.parquet` | {external_works:,} | works outside the dataset cited by many of its papers (OpenAlex metadata) |
| `embeddings/` | {embeddings:,} | `ids_*.npy` (paper ids) and `vec_*.npy` (float16, 1024-d, normalised) from Qwen3-Embedding-8B over title + abstract |
| `venues/` | | venue lists (DBLP prefix → venue, CCF tier, area) |

Abstracts by source: {by_source}.

## Sources and licences

| Part | Source | Licence |
|---|---|---|
| Paper records | [dblp](https://dblp.org) | CC0 1.0 |
| Abstracts `arxiv` | [arXiv](https://arxiv.org) metadata | CC0 1.0 |
| Abstracts `openalex`, citations `openalex`, external works | [OpenAlex](https://openalex.org) | CC0 1.0 |
| Abstracts `s2bulk`, citations `s2` | [Semantic Scholar](https://www.semanticscholar.org) Academic Graph datasets | ODC-BY 1.0 |
| Citation links `grobid`, resolved ids, embeddings | built by CiteScout | ODC-BY 1.0 |
| CCF tiers | China Computer Federation list | public list |

Use of the Semantic Scholar parts requires attribution: *Kinney et al., The Semantic
Scholar Open Data Platform, 2023.* Not included: full text, reference strings,
citation-context sentences, and abstracts from publisher pages or the Semantic Scholar
API.

## Known gaps

Abstract and reference coverage is uneven across venues (best for systems and ML
venues). Citation counts are as of the build date. PDF links point to open-access
copies and may break.
"""


def write_card(out: Path) -> None:
    """README.md (the dataset card) from `out/manifest.json`."""
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    by = m.get("abstracts_by_source") or {}
    by_source = ", ".join(f"{k} {v:,}" for k, v in sorted(by.items())) or "none"
    (out / "README.md").write_text(
        CARD.format(by_source=by_source, **m), encoding="utf-8"
    )
