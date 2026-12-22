"""`citescout index ...`: thin wrappers around the index build steps."""

from __future__ import annotations

import asyncio
import os
import sqlite3
import tomllib
from datetime import date
from importlib import resources
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from citescout.config import Settings, load_settings
from citescout.index.arxiv_import import import_arxiv
from citescout.index.authors import build_author_index
from citescout.index.build import build_from_dblp, recompute_title_keys
from citescout.index.db import connect, searchable_sql
from citescout.index.enrich_openalex import (
    enrich_openalex,
    openalex_fetcher,
    openalex_page_fetcher,
)
from citescout.index.enrich_s2 import enrich_s2_titles, s2_getter
from citescout.index.enrich_usenix import crawl_usenix, usenix_get
from citescout.index.fts import build_fts
from citescout.index.graph import compute_scores
from citescout.index.grobid import extract_grobid, post_pdf
from citescout.index.resolve import (
    DEFAULT_LINK_VENUES,
    collect_external,
    link_external_to_index,
    link_openalex_by_source,
    make_fetch_works,
    resolve_refs,
)
from citescout.index.search import open_readonly, snapshot
from citescout.index.vectors import embed_papers
from citescout.pipeline.run import make_embedder

index_app = typer.Typer(
    add_completion=False, help="Build and maintain the local paper index."
)

ConfigOpt = Annotated[
    Path | None, typer.Option("--config", help="Path to a config file.")
]
LimitOpt = Annotated[
    int, typer.Option("--limit", min=0, help="Process at most N (0 = all).")
]
TiersOpt = Annotated[
    list[str] | None,
    typer.Option("--tiers", help="CCF tiers (repeatable); default all."),
]
AreasOpt = Annotated[
    list[str] | None, typer.Option("--areas", help="Areas (repeatable); default all.")
]
WorkersOpt = Annotated[int, typer.Option("--workers", min=1, help="Parallel workers.")]


def _fail(msg: str, code: int = 2) -> typer.Exit:
    typer.echo(msg, err=True)
    return typer.Exit(code)


def _settings(config: Path | None) -> Settings:
    try:
        return load_settings(config)
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as e:
        raise _fail(
            f"error: invalid config: {type(e).__name__}: {e}".splitlines()[0]
        ) from None


def _require_key(name: str, config: Path | None = None) -> str:
    """The key from the environment, after the config file's [keys] table was loaded."""
    _settings(config)  # puts the [keys] of env/config.toml into the environment
    key = os.environ.get(name)
    if not key:
        raise _fail(f"error: environment variable {name} is not set")
    return key


def _open(config: Path | None, create: bool = False):
    """Settings and a read-write connection; only `build` (create=True) may create the DB."""
    settings = _settings(config)
    path = settings.index.path
    if not path.is_file():
        if not create:
            raise _fail(
                f"error: no index database at {path.resolve()}; "
                "create it with `citescout index build`"
            )
        path.parent.mkdir(parents=True, exist_ok=True)
    return settings, connect(path)


def _tiers_areas(db, tiers: list[str] | None, areas: list[str] | None):
    if not tiers:
        tiers = [
            r[0] for r in db.execute("SELECT DISTINCT ccf_tier FROM papers") if r[0]
        ]
    if not areas:
        areas = [r[0] for r in db.execute("SELECT DISTINCT area FROM papers") if r[0]]
    return tiers, areas


def _ccf_csvs() -> list[Path]:
    data = resources.files("citescout") / "data"
    return [
        Path(str(data / n))
        for n in (
            "ccf.csv",
            "ccf_extra.csv",
            "pacm.csv",  # build only: PACM-format proceedings of CCF conferences
            "workshops.csv",
            "venues_extra.csv",  # top venues outside the CCF list (ICLR, MLSys)
        )
    ]


async def _embed(db, settings: Settings, **kw) -> int:
    embedder = make_embedder(settings)
    # LocalEmbedder has .model, OpenAICompatEmbedder .cfg.model (recorded in manifest.json).
    model = getattr(embedder, "model", None) or getattr(
        getattr(embedder, "cfg", None), "model", None
    )
    try:
        return await embed_papers(
            db,
            embedder,
            settings.index.vectors,
            model=model,
            extra_tiers=settings.index.extra_tiers,
            **kw,
        )
    finally:
        close = getattr(embedder, "aclose", None)
        if close is not None:
            await close()


@index_app.command()
def build(
    dblp_dir: Annotated[
        Path, typer.Argument(help="Directory with dblp.xml.gz and dblp.dtd.")
    ],
    config: ConfigOpt = None,
) -> None:
    """Build or refresh the papers table from a DBLP dump."""
    _, db = _open(config, create=True)
    stats = build_from_dblp(dblp_dir, db, _ccf_csvs())
    typer.echo(
        f"papers={stats.papers} venues={stats.venues} removed={stats.removed}"
        f" reconciled={stats.reconciled}"
    )


@index_app.command("import-arxiv")
def import_arxiv_cmd(
    parts: Annotated[
        Path, typer.Option("--parts", help="Directory with part_*.jsonl.gz.")
    ] = Path("data/arxiv"),
    limit: LimitOpt = 0,
    config: ConfigOpt = None,
) -> None:
    """Load arXiv CS metadata as the 'preprint' tier, skipping papers already indexed."""
    _, db = _open(config)
    typer.echo(str(import_arxiv(db, parts, limit=limit)))


@index_app.command("recompute-title-keys")
def recompute_title_keys_cmd(config: ConfigOpt = None) -> None:
    """Rewrite norm_title for every paper with the current title_key."""
    _, db = _open(config)
    typer.echo(f"rewrote {recompute_title_keys(db)} title keys")


@index_app.command("conf-dates")
def conf_dates_cmd(
    dblp_dir: Annotated[
        Path, typer.Argument(help="Directory with dblp.xml.gz.")
    ] = Path("data/dblp"),
    config: ConfigOpt = None,
) -> None:
    """Fill `conf_date` (the first day of each paper's conference) from the DBLP
    proceedings titles, and `volume` / `number` of journal articles. A publication
    cutoff uses the date where no publication date is on record; the .bib entries
    use volume and number. Free and local; run it again after a newer DBLP dump."""
    from citescout.index.conf_dates import fill_conf_dates

    xml = dblp_dir / "dblp.xml.gz"
    if not xml.is_file():
        raise _fail(f"error: no {xml}")
    _, db = _open(config)
    for k, v in fill_conf_dates(db, xml).items():
        typer.echo(f"{k.replace('_', ' ')}: {v}")


@index_app.command("enrich-openalex")
def enrich_openalex_cmd(
    tiers: TiersOpt = None,
    areas: AreasOpt = None,
    limit: LimitOpt = 0,
    workers: WorkersOpt = 4,
    venues: Annotated[
        list[str] | None,
        typer.Option(
            "--venues",
            help="venue_abbr to enrich (repeatable); overrides --tiers/--areas.",
        ),
    ] = None,
    config: ConfigOpt = None,
) -> None:
    """Fetch abstracts and reference lists from OpenAlex (needs OPENALEX_API_KEY)."""
    key = _require_key("OPENALEX_API_KEY", config)
    _, db = _open(config)
    t, a = _tiers_areas(db, tiers, areas)
    s = enrich_openalex(
        db,
        openalex_fetcher(key),
        t,
        a,
        limit=limit,
        workers=workers,
        venues=venues,
    )
    typer.echo(
        f"done={s.done} abstracts={s.abstracts} refs={s.refs} links={s.links} "
        f"stopped_for_budget={s.stopped_for_budget}"
    )


def _source_map(pairs: list[str] | None) -> dict[str, list[str]] | None:
    if not pairs:
        return None
    out: dict[str, list[str]] = {}
    for pair in pairs:
        venue, sep, sid = pair.partition("=")
        if not sep or not venue.strip() or not sid.strip():
            raise _fail(f"error: --source expects VENUE=SOURCE_ID, got {pair!r}")
        out.setdefault(venue.strip(), []).append(sid.strip())
    return out


def _link_line(s) -> str:
    line = (
        f"venues={s.venues} works={s.works} linked={s.linked} refs={s.refs} "
        f"stopped_for_budget={s.stopped_for_budget}"
    )
    if s.unmatched_venues:
        line += f" no_source={','.join(s.unmatched_venues)}"
    return line


@index_app.command("link-openalex")
def link_openalex_cmd(
    venues: Annotated[
        list[str] | None,
        typer.Option(
            "--venues",
            help=f"venue_abbr to link (repeatable); default {', '.join(DEFAULT_LINK_VENUES)}.",
        ),
    ] = None,
    source: Annotated[
        list[str] | None,
        typer.Option(
            "--source",
            help="Explicit OpenAlex source, VENUE=SOURCE_ID (repeatable); skips the search.",
        ),
    ] = None,
    config: ConfigOpt = None,
) -> None:
    """Give papers without a DOI (USENIX) their OpenAlex ids by venue and title."""
    key = _require_key("OPENALEX_API_KEY", config)
    sources = _source_map(source)
    _, db = _open(config)
    s = link_openalex_by_source(
        db, openalex_page_fetcher(key), venues=venues or None, source_ids=sources
    )
    n = link_external_to_index(db)
    typer.echo(f"{_link_line(s)} external_linked={n}")


@index_app.command("fulltext-warm")
def fulltext_warm_cmd(
    tier: Annotated[
        str, typer.Option("--tier", help="CCF tier(s): A or AB (default A).")
    ] = "A",
    limit: LimitOpt = 0,
    workers: Annotated[
        int, typer.Option("--workers", min=1, help="Papers read concurrently.")
    ] = 3,
    config: ConfigOpt = None,
) -> None:
    """Cache the full text of priority-field CCF papers from the arXiv bulk mirror.

    Only the extracted text and the verified link (`papers.pdf_url`) are kept, not the
    PDF. Resumable: cached and "none"-marked papers are skipped."""
    from citescout.cache import Cache
    from citescout.fulltext import FullTextStore
    from citescout.http import HttpClient
    from citescout.index.fulltext_warm import warm

    tiers = tuple(dict.fromkeys(tier.upper()))
    if not tiers or any(t not in "ABC" for t in tiers):
        raise _fail("error: --tier must be A, AB, ... (letters A-C)")
    settings, db = _open(config)
    cache = Cache(settings.cache_path)
    http = HttpClient(cache, settings.contact_email)
    store = FullTextStore(settings.fulltext, http=http)

    def show(s) -> None:
        typer.echo(
            f"processed={s.processed} cached={s.cached} missed={s.missed} "
            f"linked={s.linked}"
        )

    async def run():
        try:
            return await warm(
                db, store, tiers=tiers, limit=limit, workers=workers, progress=show
            )
        finally:
            await http.aclose()

    try:
        s = asyncio.run(run())
    finally:
        cache.close()
        db.close()
    show(s)
    if s.stopped:
        typer.echo(s.stopped, err=True)
        raise typer.Exit(1)


@index_app.command("enrich-usenix")
def enrich_usenix_cmd(
    pdfs: Annotated[
        bool, typer.Option("--pdfs/--no-pdfs", help="Download PDFs.")
    ] = True,
    limit: LimitOpt = 0,
    config: ConfigOpt = None,
) -> None:
    """Crawl usenix.org for abstracts and PDFs (10 s between requests)."""
    settings, db = _open(config)
    pdf_dir = settings.index.path.parent / "pdfs"
    s = crawl_usenix(db, usenix_get, pdf_dir, with_pdfs=pdfs, limit=limit)
    typer.echo(
        f"papers={s.papers} pages={s.pages} abstracts={s.abstracts} pdfs={s.pdfs}"
    )


@index_app.command()
def grobid(
    url: Annotated[
        str, typer.Option("--url", help="GROBID server.")
    ] = "http://127.0.0.1:8070",
    limit: LimitOpt = 0,
    workers: WorkersOpt = 4,
    config: ConfigOpt = None,
) -> None:
    """Extract references and abstracts from downloaded PDFs with GROBID."""
    _, db = _open(config)
    s = extract_grobid(db, post_pdf, grobid_url=url, workers=workers, limit=limit)
    typer.echo(f"done={s.done} refs={s.refs} abstracts={s.abstracts}")


@index_app.command()
def contexts(
    url: Annotated[
        str, typer.Option("--url", help="GROBID server.")
    ] = "http://127.0.0.1:8070",
    limit: LimitOpt = 0,
    concurrency: Annotated[
        int, typer.Option("--concurrency", min=1, help="Parallel GROBID requests.")
    ] = 4,
    config: ConfigOpt = None,
) -> None:
    """Extract in-text citation contexts (how papers cite a name) with GROBID full text."""
    from citescout.index.contexts import GrobidUnavailable, build_contexts

    settings, db = _open(config)
    db.close()
    try:
        s = asyncio.run(
            build_contexts(
                settings.index.path, url, limit=limit or None, concurrency=concurrency
            )
        )
    except GrobidUnavailable as e:
        raise _fail(f"error: {e}", 1) from None
    typer.echo(
        f"done={s.done} failed={s.failed} contexts={s.contexts} untried={s.skipped}"
    )


@index_app.command()
def resolve(config: ConfigOpt = None) -> None:
    """Resolve stored references to index papers."""
    _, db = _open(config)
    s = resolve_refs(db)
    typer.echo(
        f"by_openalex={s.by_openalex} by_doi={s.by_doi} by_title={s.by_title} "
        f"unresolved={s.unresolved}"
    )


@index_app.command()
def external(
    min_citations: Annotated[int, typer.Option("--min-citations", min=1)] = 3,
    limit: LimitOpt = 0,
    config: ConfigOpt = None,
) -> None:
    """Store works outside the index that are cited by enough index papers."""
    key = _require_key("OPENALEX_API_KEY", config)
    _, db = _open(config)
    s = collect_external(
        db,
        fetch_batch=make_fetch_works(key),
        min_citations=min_citations,
        limit=limit,
    )
    typer.echo(
        f"external works added: {s.added} linked_to_index={s.linked} missing={s.missing}"
        + (" (stopped: credit budget)" if s.stopped_for_budget else "")
    )


@index_app.command()
def graph(config: ConfigOpt = None) -> None:
    """Compute citation counts and PageRank."""
    _, db = _open(config)
    typer.echo(f"scored {compute_scores(db)} nodes")


@index_app.command()
def authors(
    rebuild: Annotated[
        bool, typer.Option("--rebuild", help="Drop and recreate the table.")
    ] = False,
    config: ConfigOpt = None,
) -> None:
    """Build the author-surname table (incremental: only papers above the highest indexed id)."""
    settings, db = _open(config)
    db.close()
    typer.echo(
        f"indexed {build_author_index(settings.index.path, rebuild=rebuild)} rows"
    )


@index_app.command()
def fts(config: ConfigOpt = None) -> None:
    """Rebuild the keyword index."""
    settings, db = _open(config)
    typer.echo(f"indexed {build_fts(db, settings.index.extra_tiers)} papers")


@index_app.command("contexts-fts")
def contexts_fts(config: ConfigOpt = None) -> None:
    """Rebuild the full-text index over citation-context anchors."""
    from citescout.index.contexts import build_context_fts

    settings = _settings(config)
    typer.echo(f"indexed {build_context_fts(settings.index.path)} contexts")


@index_app.command()
def embed(
    tiers: TiersOpt = None,
    areas: AreasOpt = None,
    limit: LimitOpt = 0,
    concurrency: Annotated[int, typer.Option("--concurrency", min=1)] = 4,
    config: ConfigOpt = None,
) -> None:
    """Embed papers into the vector index (resumable)."""
    settings, db = _open(config)
    n = asyncio.run(
        _embed(
            db, settings, limit=limit, tiers=tiers, areas=areas, concurrency=concurrency
        )
    )
    typer.echo(f"embedded {n} papers")


@index_app.command()
def s2(
    limit: LimitOpt = 0,
    all_venues: Annotated[
        bool, typer.Option("--all", help="Not only papers without a DOI (USENIX).")
    ] = False,
    config: ConfigOpt = None,
) -> None:
    """Semantic Scholar citation counts by title (S2_API_KEY optional)."""
    _, db = _open(config)
    s = enrich_s2_titles(db, s2_getter(), limit=limit, usenix_only=not all_venues)
    typer.echo(str(s))


@index_app.command("snapshot")
def snapshot_cmd(config: ConfigOpt = None) -> None:
    """Copy the database and vectors to a dated snapshot directory."""
    settings = _settings(config)
    if not settings.index.path.is_file():
        raise _fail(f"error: no index at {settings.index.path}")
    out = snapshot(
        settings.index.path,
        settings.index.vectors,
        settings.index.snapshots,
        date.today(),
    )
    typer.echo(str(out))


@index_app.command()
def stats(config: ConfigOpt = None) -> None:
    """Per-area and tier counts with abstract and reference coverage."""
    settings = _settings(config)
    if not settings.index.path.is_file():
        raise _fail(f"error: no index at {settings.index.path}")
    db = open_readonly(settings.index.path)
    rows = db.execute(
        """SELECT COALESCE(p.area, '-'), COALESCE(p.ccf_tier, '-'), COUNT(*),
                  SUM(p.abstract IS NOT NULL AND p.abstract != ''),
                  SUM(r.citing IS NOT NULL)
           FROM papers p LEFT JOIN (SELECT DISTINCT citing FROM refs) r ON r.citing = p.id
           WHERE p.main_track = 1 AND COALESCE(p.non_paper, 0) = 0
           GROUP BY 1, 2 ORDER BY 1, 2"""
    ).fetchall()
    typer.echo(f"{'area':<10}{'tier':<6}{'papers':>9}{'abstract':>10}{'refs':>8}")
    tot = [0, 0, 0]
    for area, tier, n, ab, rf in rows:
        ab, rf = ab or 0, rf or 0
        typer.echo(
            f"{area:<10}{tier:<6}{n:>9}{100 * ab / n:>9.1f}%{100 * rf / n:>7.1f}%"
        )
        tot = [tot[0] + n, tot[1] + ab, tot[2] + rf]
    if tot[0]:
        typer.echo(
            f"{'total':<16}{tot[0]:>9}{100 * tot[1] / tot[0]:>9.1f}%{100 * tot[2] / tot[0]:>7.1f}%"
        )
    scope, sargs = searchable_sql(extra_tiers=settings.index.extra_tiers)
    per_tier = db.execute(
        f"SELECT COALESCE(tier, '-'), COUNT(*) FROM papers WHERE {scope}"
        " AND COALESCE(non_paper, 0) = 0 GROUP BY 1 ORDER BY 1",
        sargs,
    ).fetchall()
    if per_tier:
        typer.echo("searchable by tier: " + ", ".join(f"{t} {n}" for t, n in per_tier))
    ext = db.execute("SELECT COUNT(*) FROM external_works").fetchone()[0]
    typer.echo(f"external works: {ext}")
    try:
        ctx = db.execute("SELECT COUNT(*) FROM cite_contexts").fetchone()[0]
    except sqlite3.OperationalError:  # index not migrated yet
        ctx = 0
    typer.echo(f"citation contexts: {ctx}")


@index_app.command()
def update(
    dblp_dir: Annotated[
        Path, typer.Argument(help="Directory with a newer dblp.xml.gz.")
    ],
    tiers: TiersOpt = None,
    areas: AreasOpt = None,
    limit: LimitOpt = 0,
    workers: WorkersOpt = 4,
    concurrency: Annotated[int, typer.Option("--concurrency", min=1)] = 4,
    config: ConfigOpt = None,
) -> None:
    """Incremental refresh: build, enrich-openalex, link-openalex, resolve, external, graph, fts, embed.

    Refreshing already-enriched papers through OpenAlex from_updated_date is deferred.
    """
    key = _require_key("OPENALEX_API_KEY", config)
    settings, db = _open(config)
    b = build_from_dblp(dblp_dir, db, _ccf_csvs())
    typer.echo(
        f"build: papers={b.papers} removed={b.removed} reconciled={b.reconciled}"
    )
    t, a = _tiers_areas(db, tiers, areas)
    e = enrich_openalex(db, openalex_fetcher(key), t, a, limit=limit, workers=workers)
    typer.echo(f"enrich-openalex: done={e.done}")
    lk = link_openalex_by_source(db, openalex_page_fetcher(key))
    typer.echo(f"link-openalex: {_link_line(lk)}")
    typer.echo(f"link-external: {link_external_to_index(db)}")
    r = resolve_refs(db)
    typer.echo(f"resolve: unresolved={r.unresolved}")
    x = collect_external(db, fetch_batch=make_fetch_works(key))
    typer.echo(
        f"external: added={x.added} linked={x.linked} missing={x.missing}"
        + (" (stopped: credit budget)" if x.stopped_for_budget else "")
    )
    typer.echo(f"graph: {compute_scores(db)} nodes")
    typer.echo(f"fts: {build_fts(db, settings.index.extra_tiers)} papers")
    m = asyncio.run(
        _embed(
            db, settings, limit=limit, tiers=tiers, areas=areas, concurrency=concurrency
        )
    )
    typer.echo(f"embed: {m} papers")


@index_app.command("enrich-s2-batch")
def enrich_s2_batch_cmd(
    venues: Annotated[
        list[str],
        typer.Option("--venue", help="Venue abbreviation (repeatable)."),
    ] = ["NeurIPS", "ICML", "ICLR", "MLSys"],  # noqa: B006
    limit: Annotated[int, typer.Option("--limit", min=0)] = 0,
    config: ConfigOpt = None,
) -> None:
    """Semantic Scholar batch: abstracts, reference lists, arXiv ids and open-access
    PDF links for papers with an arXiv id or a DOI (S2_API_KEY; one request a second)."""
    from citescout.index.enrich_s2_batch import enrich_s2_batch, s2_poster

    _, db = _open(config)

    def progress(s) -> None:
        typer.echo(
            f"done={s.done} found={s.found} abstracts={s.abstracts} "
            f"with_refs={s.with_refs} refs={s.refs} links={s.links} arxiv={s.arxiv}"
        )

    s = enrich_s2_batch(db, s2_poster(), venues, limit, on_batch=progress)
    progress(s)


@index_app.command("export")
def export_cmd(
    out: Annotated[Path, typer.Argument(help="Output directory of the release.")],
    version: Annotated[str | None, typer.Option("--version")] = None,
    vectors: Annotated[
        bool, typer.Option("--vectors/--no-vectors", help="Include the embeddings.")
    ] = True,
    config: ConfigOpt = None,
) -> None:
    """Write the redistributable dataset (Parquet, embeddings, card, checksums)."""
    from citescout.index.export import export_dataset, write_card

    settings, db = _open(config)
    s = export_dataset(
        db,
        out,
        vectors=Path(settings.index.vectors) if vectors else None,
        version=version,
        venues_csvs=_ccf_csvs(),
    )
    write_card(out)
    typer.echo(
        f"papers={s.papers} abstracts={s.abstracts} citations={s.citations} "
        f"external={s.external_works} pdf_links={s.pdf_links} embeddings={s.embeddings}"
    )
