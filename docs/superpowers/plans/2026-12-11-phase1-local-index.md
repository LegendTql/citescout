# Phase 1 — Local Paper Index Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the prototype data scripts into a tested `citescout.index` package that builds, enriches and resolves the local paper index, and builds the three retrieval indexes (keyword, vector, citation graph) with a hybrid search API.

**Architecture:** One SQLite database (`papers`, `refs`, `external_works`, plus new `node_scores` and an FTS5 table) holds the metadata and the citation graph; a FAISS flat inner-product index plus an id file holds the embeddings. Each data step is a function taking an open connection and injected fetchers (so tests run without network); `citescout index <step>` CLI commands wrap them. The prototype scripts in `scripts/index/` keep working against the same schema until the running background jobs finish.

**Tech Stack:** Python ≥ 3.11, sqlite3 (FTS5), lxml, numpy, faiss-cpu, httpx (existing `HttpClient` not required here: the index steps use small sync fetchers), typer, pytest.

**Spec:** `docs/superpowers/specs/2026-12-11-local-index-agentic-retrieval-design.md` (v2, §4, §5, §11) — extends `docs/superpowers/specs/2026-12-11-citation-agent-design.md`.

## Global Constraints

- Schema changes are additive only (new tables/columns, never rename or drop): background jobs are writing to `data/index/papers.sqlite` with the prototype scripts.
- Every connection: `sqlite3.connect(path, timeout=120)`, `PRAGMA journal_mode=WAL`. Crawlers commit after every request; never hold a write transaction across a sleep or a network call.
- API keys come from the environment only: `OPENALEX_API_KEY`, `S2_API_KEY`. Never logged, cached, written to the database, or passed in a subprocess argument; error messages name the variable, never the value.
- Rate limits: OpenAlex stops when fewer than 300 credits remain (`x-ratelimit-remaining`); Semantic Scholar ≥ 1.1 s between requests, exponential backoff on 429 (start 2 s, max 60 s, honor `Retry-After`); usenix.org 10 s between requests (robots.txt Crawl-delay).
- Unit tests never touch the network or the real database; live tests are marked `@pytest.mark.live`.
- New dependencies go in a `index` optional extra and the `dev` group: `lxml`, `numpy`, `faiss-cpu>=1.16`.
- Paths: default index `data/index/papers.sqlite`, vectors `data/index/vectors/`, snapshots `data/index/snapshots/`; configurable through `Settings.index` (Task 1).
- Embedding model: `bge-m3` through an OpenAI-compatible endpoint (Ollama `http://127.0.0.1:11434/v1`, via the existing `OpenAICompatEmbedder`), configured as `Settings.embedding`.
- External works are kept when cited by ≥ 3 index papers (spec §4.2).
- `uv run pytest` green and `uv run ruff check . && uv run ruff format --check .` clean after every task.

## Review Focus

1. FTS5 queries containing syntax characters (`S3-FIFO`, `"quoted"`, `C++`, `key:value`, `AND`, a lone `*`) must return results or an empty list, never raise — Task 7.
2. Titles with accents or LaTeX/HTML entities (`Müller`, `&amp;`, `{\"u}`) must produce the same title key in the index build and in reference resolution — Tasks 2 and 5.
3. Reads (search, graph lookups) while another connection holds a write transaction must succeed (WAL) — Task 1.
4. Papers with no abstract must still be searchable by title in both keyword and vector indexes — Tasks 7 and 8.
5. A Semantic Scholar 429 storm (every request refused for a while) must slow down and resume, not crash or mark papers as "not found" — Task 9.

---

### Task 1: Index database module and settings

**Files:**
- Create: `src/citescout/index/__init__.py`, `src/citescout/index/db.py`
- Modify: `src/citescout/config.py` (add `IndexConfig`, `Settings.index`), `src/citescout/models.py` (Paper gains `source`, `index_id`), `pyproject.toml` (extra `index`, dev deps)
- Test: `tests/index/test_db.py`, `tests/test_config.py`

**Interfaces:**
- Produces:
  - `SCHEMA: str` — the prototype schema from `scripts/index/build_dblp_index.py` plus the columns the prototype scripts add at run time (`usenix_status`, `pdf_url`, `pdf_path`, `grobid_status` TEXT) and new: `papers.s2_status TEXT`, table `node_scores(node TEXT PRIMARY KEY, in_field_cites INTEGER, pagerank REAL)`.
  - `connect(path: Path) -> sqlite3.Connection` — WAL, timeout 120, `row_factory = sqlite3.Row`, then `ensure_schema`.
  - `ensure_schema(db) -> None` — `CREATE … IF NOT EXISTS` plus `ALTER TABLE ADD COLUMN` for any missing column; idempotent; safe on the live database.
  - `title_key(title: str) -> str` — `normalize_title(title).replace(" ", "")` after HTML-unescape and removal of LaTeX braces/accents commands.
  - `row_to_paper(row: sqlite3.Row) -> Paper` — `source="index"`, `index_id=row["id"]`, `dblp_key`, `doi`, `openalex_id`, `s2_id`, `venue=row["venue_abbr"]`, `venue_kind` from `kind`, `citation_count=row["cited_by"]`, `publication_date` from `pub_date`, authors from JSON.
  - `Paper.source: Literal["index", "external", "web"] = "web"`; `Paper.index_id: int | None = None`.
  - `IndexConfig(path: Path = Path("data/index/papers.sqlite"), vectors: Path = Path("data/index/vectors"), snapshots: Path = Path("data/index/snapshots"))`; `Settings.index: IndexConfig`.

- [ ] **Step 1: Write failing tests** in `tests/index/test_db.py`:
  - `test_ensure_schema_idempotent(tmp_path)`: `connect` twice on the same file; tables `papers, refs, external_works, node_scores, meta` exist; `PRAGMA journal_mode` returns `wal`.
  - `test_ensure_schema_adds_missing_columns(tmp_path)`: create `papers` with only the prototype's original columns, call `ensure_schema`, assert `usenix_status, pdf_url, pdf_path, grobid_status, s2_status` exist and the pre-existing row is intact.
  - `test_title_key_unicode_and_entities`: `title_key("Müller: A &amp; B")== title_key("Muller: a & b") == "mulleranb"`; `title_key('{\\"u}ber caches') == "ubercaches"`.
  - `test_read_during_write(tmp_path)`: connection A begins `BEGIN IMMEDIATE` and inserts a row without committing; connection B can `SELECT count(*) FROM papers`.
  - `test_row_to_paper`: a row with authors JSON, `kind='conference'`, `cited_by=7`, `pub_date='2023-10-23'` maps to the expected `Paper` with `source == "index"`.
  - In `tests/test_config.py`: `test_index_config_defaults` and `test_index_config_rejects_unknown_key`.
- [ ] **Step 2:** Run `uv run pytest tests/index/test_db.py tests/test_config.py -v` — expect FAIL (module missing).
- [ ] **Step 3:** Implement the interfaces above. Add `[project.optional-dependencies] index = ["lxml", "numpy", "faiss-cpu>=1.16"]` and the same three to the `dev` group; `uv sync`.
- [ ] **Step 4:** Run the tests — expect PASS; run the full suite — expect PASS.
- [ ] **Step 5:** Commit `feat(index): database module, schema and settings`.

### Task 2: DBLP build step

**Files:**
- Create: `src/citescout/index/build.py`, `src/citescout/data/ccf_extra.csv` (moved from `scripts/index/ccf_extra_categories.csv` via `git mv`; the script's default path updated)
- Test: `tests/index/test_build.py`, fixture `tests/fixtures/dblp/dblp.xml.gz` + `tests/fixtures/dblp/dblp.dtd` (tiny, hand-written: 8 records)

**Interfaces:**
- Consumes: `connect`, `title_key` (Task 1).
- Produces: `build_from_dblp(dblp_dir: Path, db: sqlite3.Connection, ccf_csvs: list[Path]) -> BuildStats` with `BuildStats(papers: int, venues: int, removed: int)`; helpers `load_venues`, `pick_venue`, `is_main_track` with the prototype's behavior (stream-aware venue rows, `MAIN_STREAM_ALIASES`, `NON_PAPER` regex, DBLP disambiguation suffix removal). Writes `norm_title = title_key(title)`.

- [ ] **Step 1: Write failing tests** using the fixture (records: a FAST main-track paper without DOI; a SOSP paper and a PLOS workshop record under `conf/sosp`; a CCS and an AsiaCCS record under `conf/ccs`; a TOS article "Introduction to the Special Section on FAST"; a record with title `M{\"u}ller &amp; caches`; a record in a non-CCF venue; one CCF record whose DOI appears in an `ee`):
  - `test_build_counts`: 7 papers inserted (non-CCF skipped), `venues` equals rows loaded.
  - `test_main_track_and_workshops`: SOSP → `main_track=1`; PLOS → `0`.
  - `test_stream_picks_venue`: AsiaCCS record gets `venue_abbr='AsiaCCS'`, `ccf_tier='C'`, `main_track=1`; CCS gets tier A.
  - `test_non_paper_flag`: the TOS editorial has `non_paper=1`.
  - `test_doi_from_ee_and_authors_cleaned`: DOI lower-cased from `https://doi.org/…`; `"Xiangqun Zhang 0002"` stored as `"Xiangqun Zhang"`.
  - `test_rebuild_keeps_enrichment(tmp_path)`: set `abstract='x'` on one row, rebuild, abstract still `'x'`.
  - `test_norm_title_uses_title_key`: the `M{\"u}ller` record's `norm_title == title_key(its title)`.
- [ ] **Step 2:** Run — expect FAIL.
- [ ] **Step 3:** Port `scripts/index/build_dblp_index.py` into `build.py` (iterparse with `load_dtd=True`, `chdir` to `dblp_dir` inside a `try/finally`, batch upsert 5,000 rows, stale-row removal, `meta.dblp_built`). Add a one-off `recompute_title_keys(db) -> int` that rewrites `norm_title` for all rows with `title_key` (used once on the live database; committed every 10,000 rows).
- [ ] **Step 4:** Run tests — expect PASS.
- [ ] **Step 5:** Commit `feat(index): DBLP build step`.

### Task 3: OpenAlex enrichment step

**Files:**
- Create: `src/citescout/index/enrich_openalex.py`
- Test: `tests/index/test_enrich_openalex.py`

**Interfaces:**
- Consumes: `connect` (Task 1).
- Produces:
  - `FetchWorks = Callable[[list[str]], tuple[list[dict], int | None]]` — DOIs in, (OpenAlex work dicts, credits remaining) out.
  - `openalex_fetcher(api_key: str) -> FetchWorks` — the prototype's `fetch` (batch ≤ 100, `select` fields, retries treating `HTTPException`/`URLError`/`JSONDecodeError`/`OSError`/5xx as transient, 429 honoring `Retry-After`; key passed as `api_key` query parameter and never included in exceptions).
  - `enrich_openalex(db, fetch: FetchWorks, tiers: list[str], areas: list[str], limit: int = 0, workers: int = 4, stop_below: int = 300) -> EnrichStats` with `EnrichStats(done: int, abstracts: int, refs: int, stopped_for_budget: bool)`.
  - `abstract_from_index(inv: dict | None) -> str | None`.

- [ ] **Step 1: Write failing tests** with a fake `fetch`:
  - `test_enrich_fills_fields`: two papers with DOIs; fake returns one work with inverted-index abstract, `cited_by_count=12`, 3 `referenced_works`; assert abstract text, `cited_by`, `oa_status='ok'`, `refs_status='openalex'`, 3 `refs` rows with `src='openalex'`; the other paper `oa_status='notfound'`.
  - `test_existing_abstract_not_overwritten`: a paper with `abstract_src='usenix'` keeps its abstract.
  - `test_stops_below_budget`: fake reports 250 credits remaining → `stopped_for_budget is True`, later batches not requested.
  - `test_skips_already_done_and_filters`: papers with `oa_status` set, `main_track=0`, `non_paper=1`, DOI containing `|`, or tier/area not selected are never requested.
  - `test_fetcher_never_leaks_key(monkeypatch)`: make `urlopen` raise `HTTPError` 403 for a URL containing the key; the raised `RuntimeError` message does not contain the key.
- [ ] **Step 2:** Run — expect FAIL.
- [ ] **Step 3:** Port `scripts/index/enrich_openalex.py` into the interfaces above (database writes only on the calling thread; commit per chunk).
- [ ] **Step 4:** Run tests — expect PASS.
- [ ] **Step 5:** Commit `feat(index): OpenAlex enrichment step`.

### Task 4: USENIX pages/PDFs and GROBID steps

**Files:**
- Create: `src/citescout/index/enrich_usenix.py`, `src/citescout/index/grobid.py`
- Test: `tests/index/test_enrich_usenix.py`, `tests/index/test_grobid.py`, fixtures `tests/fixtures/usenix_page.html` (a saved current-style presentation page, trimmed), `tests/fixtures/grobid_refs.tei.xml` (trimmed GROBID output with one full reference, one web reference with empty title, one with DOI)

**Interfaces:**
- Consumes: `connect` (Task 1).
- Produces:
  - `parse_usenix_page(html: bytes) -> tuple[str | None, str | None]` (abstract, absolute PDF URL; ignores slides PDFs).
  - `crawl_usenix(db, get: Callable[[str], tuple[int, bytes]], pdf_dir: Path, with_pdfs: bool = True, limit: int = 0, delay: float = 10.0, sleep=time.sleep) -> CrawlStats` — order FAST, OSDI, NSDI, USENIX ATC, USENIX Security, HotOS, LISA, SOUPS, then year descending; commits after every request.
  - `parse_tei_refs(tei: bytes) -> list[GrobidRef]` with `GrobidRef(title: str, authors: list[str], year: int | None, venue: str | None, doi: str | None)`; references without a title are skipped.
  - `parse_tei_abstract(tei: bytes) -> str | None`.
  - `extract_grobid(db, post: Callable[[str, Path, dict], tuple[int, bytes]], grobid_url: str = "http://127.0.0.1:8070", workers: int = 4, limit: int = 0) -> GrobidStats` — stores refs with `src='grobid'`, `cited_doi`, `cited_text=GrobidRef.model_dump_json()`; fills a missing abstract (`abstract_src='grobid'`); sets `grobid_status`.

- [ ] **Step 1: Write failing tests:**
  - `test_parse_usenix_page`: fixture → abstract starts with the known first words; PDF URL is absolute `https://www.usenix.org/system/files/…pdf`.
  - `test_crawl_respects_delay_and_commits`: fake `get` records call times via a fake `sleep`; with 2 papers and PDFs, sleep called with ≥ 10.0 between consecutive requests; after the first page the row is committed (visible from a second connection before the PDF request).
  - `test_crawl_direct_pdf_link`: a DBLP `ee` that is itself a `.pdf` → `pdf_url` set without page parsing.
  - `test_crawl_http_error_recorded`: 404 page → `usenix_status='http404'`, no PDF request.
  - `test_parse_tei_refs`: fixture → web reference skipped; full reference has title, 3 authors, year 2019, venue; DOI lower-cased.
  - `test_extract_grobid_writes_refs_and_abstract`: fake `post` returns the fixture for `processReferences` and a TEI with an abstract for `processHeaderDocument`; paper without abstract gets `abstract_src='grobid'`; a paper that already has an abstract does not trigger the header call.
- [ ] **Step 2:** Run — expect FAIL.
- [ ] **Step 3:** Port `scripts/index/enrich_usenix.py` and `scripts/index/extract_grobid.py` into these interfaces (real `get`/`post` implementations use urllib with no proxy for the local GROBID).
- [ ] **Step 4:** Run tests — expect PASS.
- [ ] **Step 5:** Commit `feat(index): USENIX crawl and GROBID extraction steps`.

### Task 5: Reference resolution and external works

**Files:**
- Create: `src/citescout/index/resolve.py`
- Test: `tests/index/test_resolve.py`

**Interfaces:**
- Consumes: `connect`, `title_key` (Task 1).
- Produces:
  - `resolve_refs(db, batch: int = 50_000) -> ResolveStats` with `ResolveStats(by_openalex: int, by_doi: int, by_title: int, unresolved: int)` — fills `refs.cited_paper` where NULL: OpenAlex id → `papers.openalex_id`; else DOI → `papers.doi`; else (GROBID rows) `title_key(cited_text.title)` → `papers.norm_title`, and when several papers share the key, the one whose year is within ± 1 of the reference's year, else none. Self-citations (`cited_paper == citing`) are left NULL.
  - `FetchWork = Callable[[str], dict | None]` (OpenAlex single-work lookup by id; free of credits).
  - `collect_external(db, fetch: FetchWork, min_citations: int = 3, limit: int = 0) -> int` — unresolved `cited_openalex` ids cited by ≥ `min_citations` distinct index papers and not yet in `external_works` → fetched and inserted (title, year, venue display name, DOI, cited_by, abstract). Returns rows inserted.

- [ ] **Step 1: Write failing tests:**
  - `test_resolve_by_openalex_doi_title`: three refs (one per route) resolve to the right papers; counts match.
  - `test_title_tiebreak_by_year`: two papers share a title key (2005 and 2019); a GROBID ref with year 2019 resolves to the 2019 paper; with year `None` it stays unresolved.
  - `test_title_key_matches_accents`: GROBID title `"Muller & caches"` resolves to the indexed `"Müller &amp; caches"`.
  - `test_self_citation_ignored`.
  - `test_resolve_is_incremental`: second run resolves nothing new and leaves earlier `cited_paper` values unchanged.
  - `test_collect_external_threshold`: `W1` cited by 3 papers, `W2` by 2 → only `W1` fetched and inserted; second run fetches nothing.
- [ ] **Step 2:** Run — expect FAIL.
- [ ] **Step 3:** Implement with set-based SQL `UPDATE … FROM` for the id and DOI routes and a Python pass for GROBID titles; commit per batch.
- [ ] **Step 4:** Run tests — expect PASS.
- [ ] **Step 5:** Commit `feat(index): reference resolution and external works`.

### Task 6: Citation-graph scores and graph queries

**Files:**
- Create: `src/citescout/index/graph.py`
- Test: `tests/index/test_graph.py`

**Interfaces:**
- Consumes: `connect`, `row_to_paper` (Task 1); resolved `refs` (Task 5).
- Produces:
  - Node ids: `"p:<papers.id>"` for index papers, `"x:<openalex id>"` for `external_works`. A view `graph_edges(src, dst)` over `refs` (cited side = `p:` when `cited_paper` set, else `x:` when the id is in `external_works`), citing side only main-track, non-editorial papers.
  - `compute_scores(db, damping: float = 0.85, iterations: int = 30) -> int` — fills `node_scores` (in-field citation count = distinct citing index papers; PageRank over `graph_edges`, scipy-free power iteration with numpy). Returns node count.
  - `neighbors(db, node: str, direction: Literal["refs", "cited_by"], k: int) -> list[str]` — ordered by `in_field_cites` descending.
  - `co_cited(db, nodes: list[str], k: int, exclude: set[str] = frozenset()) -> list[tuple[str, int]]` — works cited by the most of `nodes`, ties by `in_field_cites`.
  - `node_to_paper(db, node: str) -> Paper | None` — `p:` via `row_to_paper`; `x:` → `Paper(source="external", openalex_id, doi, title, year, venue, citation_count, abstract)`.

- [ ] **Step 1: Write failing tests** on a toy graph (5 papers, 1 external work cited by 3 papers):
  - `test_in_field_cites_and_pagerank`: the external work has `in_field_cites == 3` and the highest PageRank; scores sum to ≈ 1.0 (± 1e-6).
  - `test_neighbors_directions`.
  - `test_co_cited_finds_common_reference`: `co_cited([p1, p2, p3], k=1)` returns `[("x:W9", 3)]`.
  - `test_workshop_papers_do_not_count`: a citing paper with `main_track=0` adds no in-field citation.
  - `test_node_to_paper_external`.
- [ ] **Step 2:** Run — expect FAIL.
- [ ] **Step 3:** Implement (load edges with integer node indexes; sparse power iteration with dangling-node mass spread uniformly).
- [ ] **Step 4:** Run tests — expect PASS.
- [ ] **Step 5:** Commit `feat(index): citation-graph scores and queries`.

### Task 7: Keyword index (FTS5)

**Files:**
- Create: `src/citescout/index/fts.py`
- Test: `tests/index/test_fts.py`

**Interfaces:**
- Consumes: `connect` (Task 1).
- Produces:
  - `build_fts(db) -> int` — external-content FTS5 table `papers_fts(title, abstract, venue_abbr, content='papers', content_rowid='id', tokenize='porter unicode61')`, filled from main-track non-editorial papers; rebuild is idempotent. Returns rows indexed.
  - `SearchFilters(tiers: list[str] | None = None, areas: list[str] | None = None, year_min: int | None = None, year_max: int | None = None, published_before: date | None = None)` — in `src/citescout/index/__init__.py` (shared with Tasks 8 and 10).
  - `fts_query(text: str) -> str` — turns free text into a safe FTS5 query: words as quoted tokens joined by `OR`, hyphenated terms kept as quoted phrases (`"s3 fifo"`), stopwords dropped; never emits raw operators.
  - `search_fts(db, query: str, k: int, filters: SearchFilters | None = None) -> list[tuple[int, float]]` — (paper id, BM25 score, higher is better), title weighted 3× abstract.

- [ ] **Step 1: Write failing tests:**
  - `test_search_ranks_title_match_first`: "cache eviction" ranks a paper titled "FIFO queues are all you need for cache eviction" above one mentioning it only in the abstract.
  - `test_special_characters_never_raise` (parametrized over `S3-FIFO`, `"quoted"`, `C++`, `key:value`, `AND OR NOT`, `*`, `(`, empty string): no exception; empty string → `[]`.
  - `test_title_only_papers_searchable`: a paper with `abstract IS NULL` is found by a title word.
  - `test_filters`: tier, area, year range and `published_before` exclude the right papers.
  - `test_build_fts_idempotent`.
- [ ] **Step 2:** Run — expect FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run tests — expect PASS.
- [ ] **Step 5:** Commit `feat(index): FTS5 keyword index`.

### Task 8: Embeddings and vector index

**Files:**
- Create: `src/citescout/index/vectors.py`
- Test: `tests/index/test_vectors.py`

**Interfaces:**
- Consumes: `connect` (Task 1), `Embedder` protocol (`citescout.llm`), `SearchFilters` (Task 7).
- Produces:
  - `paper_text(title: str, abstract: str | None) -> str` — `"{title}. {abstract}"`, or the title alone; truncated to 2,000 characters.
  - `embed_papers(db, embedder: Embedder, out_dir: Path, batch: int = 64, limit: int = 0) -> int` — resumable: writes shards `vec_00000.npy` (float16, L2-normalized) + `ids_00000.npy` (int64 paper ids); skips ids already present in existing shards; same scope as the FTS index. Returns papers embedded this run.
  - `VectorIndex.load(out_dir: Path) -> VectorIndex`; `VectorIndex.search(query_vec: list[float], k: int, allowed: set[int] | None = None) -> list[tuple[int, float]]` — FAISS `IndexFlatIP` over float32; when `allowed` is given, over-fetch `k*10` and filter (fallback to brute force over `allowed` if fewer than `k` survive).
  - `VectorIndex.dim: int`, `len(VectorIndex)`.

- [ ] **Step 1: Write failing tests** with `FakeEmbedder` (`tests/fakes.py`):
  - `test_embed_and_search_roundtrip`: 20 papers; searching with the embedding of paper 7's text returns paper 7 first.
  - `test_embed_resumes`: run with `limit=10`, then again without limit → total 20 distinct ids, no duplicates.
  - `test_title_only_paper_embedded`.
  - `test_allowed_filter`: `allowed={3, 4}` returns only those ids.
  - `test_dimension_mismatch_raises`: query of wrong length raises `ValueError` naming both dimensions.
- [ ] **Step 2:** Run — expect FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run tests — expect PASS.
- [ ] **Step 5:** Commit `feat(index): embeddings and FAISS vector index`.

### Task 9: Semantic Scholar citation counts for papers without DOIs

**Files:**
- Create: `src/citescout/index/enrich_s2.py`
- Test: `tests/index/test_enrich_s2.py`

**Interfaces:**
- Consumes: `connect`, `title_key` (Task 1).
- Produces:
  - `S2Get = Callable[[str, dict], tuple[int, dict | None, dict]]` — (path, params) → (status, JSON, headers); the real one sends `x-api-key` from `S2_API_KEY` as a header.
  - `enrich_s2_titles(db, get: S2Get, limit: int = 0, min_interval: float = 1.1, sleep=time.sleep, clock=time.monotonic) -> S2Stats` — for main-track papers with `doi IS NULL AND s2_status IS NULL` (USENIX first): `GET /graph/v1/paper/search/match?query=<title>&fields=paperId,title,year,citationCount,externalIds`; accept only when `title_key` matches exactly, or the DBLP key in `externalIds.DBLP` equals the paper's `dblp_key`; store `s2_id`, `cited_by` (only if NULL), `s2_status='ok'|'nomatch'`; 404 → `'nomatch'`; 429 → backoff (2, 4, 8 … ≤ 60 s, `Retry-After` honored) and retry the same paper, never marking it.

- [ ] **Step 1: Write failing tests** with a fake `get`, fake `sleep` and fake `clock`:
  - `test_match_by_dblp_key_and_title`.
  - `test_title_mismatch_is_nomatch`.
  - `test_min_interval_between_requests`: consecutive requests are ≥ 1.1 s apart on the fake clock.
  - `test_429_storm_backs_off_then_succeeds`: first 5 responses 429, then 200 → paper ends `ok`; sleeps follow 2, 4, 8, 16, 32.
  - `test_existing_cited_by_kept`.
- [ ] **Step 2:** Run — expect FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run tests — expect PASS.
- [ ] **Step 5:** Commit `feat(index): Semantic Scholar citation counts by title`.

### Task 10: Hybrid search, snapshots and the `citescout index` CLI

**Files:**
- Create: `src/citescout/index/search.py`, `src/citescout/index/cli.py`
- Modify: `src/citescout/cli.py` (mount `index` sub-app)
- Test: `tests/index/test_search.py`, `tests/index/test_index_cli.py`, `tests/test_live.py` (new live test)

**Interfaces:**
- Consumes: Tasks 1–9.
- Produces:
  - `LocalIndex(db_path: Path, vectors_dir: Path | None)` — opens a read connection and (if present) the `VectorIndex`; `close()`.
  - `LocalIndex.hybrid_search(query: str, query_vec: list[float] | None, k: int, filters: SearchFilters | None = None, rrf_k: int = 60) -> list[Hit]` with `Hit(node: str, paper: Paper, score: float, ranks: dict[str, int])` — reciprocal rank fusion of `search_fts` and `VectorIndex.search` (each fetched at `k*3`); without vectors it is FTS only.
  - `LocalIndex.get(node: str) -> Paper | None`, `neighbors`, `co_cited` (delegating to Task 6), `scores(node) -> tuple[int, float]`.
  - `snapshot(db_path: Path, vectors_dir: Path, snapshots_dir: Path, today: date) -> Path` — `sqlite3` backup API copy to `papers-YYYYMMDD.sqlite` and a copy of the vectors dir; returns the snapshot directory.
  - CLI: `citescout index build|recompute-title-keys|enrich-openalex|enrich-usenix|grobid|resolve|external|graph|fts|embed|s2|snapshot|stats|update`, each a thin wrapper; `stats` prints per-area/tier counts with abstract and reference coverage.
  - `update` (spec §4.3.4): rebuild from a newer DBLP dump (`build`), then the incremental steps in order (`enrich-openalex` for new papers, `resolve`, `external`, `graph`, `fts`, `embed`); refreshing already-enriched papers through OpenAlex `from_updated_date` is deferred (noted in the command's help).

- [ ] **Step 1: Write failing tests:**
  - `test_rrf_merges_sources`: a paper ranked 1st by FTS and 3rd by vectors beats one ranked 2nd by FTS only; `ranks` records both.
  - `test_fts_only_without_vectors`.
  - `test_snapshot_copies_consistently(tmp_path)`: snapshot while another connection holds an open write transaction; snapshot opens and has the committed row count.
  - `test_cli_update_runs_steps_in_order(tmp_path, monkeypatch)`: step functions patched to record calls; order is build, enrich-openalex, resolve, external, graph, fts, embed.
  - `test_cli_stats(tmp_path)`: `CliRunner` on a tiny database prints the coverage table.
  - `tests/test_live.py::test_live_cache_papers_in_index` (live): on the real index, 11 of the 12 cache-eviction papers are found by `title_key` (all but Belady).
- [ ] **Step 2:** Run — expect FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run unit tests — expect PASS.
- [ ] **Step 5:** Run on the real data (after the OpenAlex job has finished): `uv run citescout index recompute-title-keys` (Task 2 helper, exposed here), `resolve`, `external`, `graph`, `fts`, `embed` (Ollama `bge-m3` pulled on the server first: `ollama pull bge-m3`), `stats`; then `uv run pytest -m live tests/test_live.py::test_live_cache_papers_in_index`. Record counts and timings in the commit message.
- [ ] **Step 6:** Commit `feat(index): hybrid search, snapshots and index CLI`.
