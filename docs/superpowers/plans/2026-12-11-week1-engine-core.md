# CiteScout Week 1 — Engine Core + CLI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A working `citescout find "<sentence or paragraph>"` that returns, per claim, real verified papers (abstract-level) ranked by the user's preferences, with BibTeX, reasons and evidence quotes.

**Architecture:** A fixed async pipeline (claims → queries → seed search → citation-graph expansion → embedding prefilter → LLM relevance judge → ranking → existence gate → BibTeX) over pluggable paper sources (OpenAlex, Semantic Scholar, arXiv) and resolvers (Crossref, DBLP). All HTTP goes through one rate-limited, SQLite-cached client. LLM and embedding calls go through OpenAI-compatible clients (DeepSeek / Qwen defaults); every LLM output is a validated Pydantic object.

**Tech Stack:** Python ≥3.11 (dev on 3.13), uv, httpx, pydantic v2, openai SDK (OpenAI-compatible endpoints), rapidfuzz, unidecode, typer, pytest + pytest-asyncio + respx.

**Spec:** `docs/superpowers/specs/2026-12-11-citation-agent-design.md` (week 1 row of §8; pipeline §6.2 steps 1–5, 7, 8; §6.3; §6.4 CLI; §6.5).

## Global Constraints

- Package name `citescout`, src layout, MIT license, `requires-python = ">=3.11"`.
- No reference may reach output unless it passed the existence gate (Task 13). The LLM never produces bibliographic fields (title, authors, year, venue, DOI, BibTeX); those come only from API records.
- An LLM evidence quote must occur in the paper's abstract (whitespace- and case-normalized), otherwise the judgment counts as `"no"`.
- Default LLMs: DeepSeek (`deepseek-chat` at `https://api.deepseek.com`, key env `DEEPSEEK_API_KEY`); default embeddings: Qwen (`text-embedding-v3` at `https://dashscope.aliyuncs.com/compatible-mode/v1`, key env `DASHSCOPE_API_KEY`). Model names are config values; verify they are current when first running live.
- Contact email for polite API pools comes only from config/env (`CITESCOUT_EMAIL`), never hard-coded.
- Per-host minimum request interval: `api.openalex.org` 0.1 s, `api.semanticscholar.org` 1.0 s, `export.arxiv.org` 3.0 s, `api.crossref.org` 0.1 s, `dblp.org` 1.0 s.
- Interactive budget defaults: max 4 queries/claim, 10 seeds/query, 1 hop, expand top 5 seeds, 20 neighbors per direction per seed, 50 candidates max, prefilter keeps top 20, judge batch 10, k = 5.
- Ranking default weights (user's order): recency 0.30, venue kind 0.20, CCF tier 0.20, citations 0.15, local citations 0.15; recency horizon 10 years.
- Every claim result is labelled with verification depth; in week 1 always `"abstract"`.
- Unit tests never touch the network (respx mocks + fakes). Live tests are marked `@pytest.mark.live` and skipped unless `-m live`.

## Review Focus

1. **LaTeX pasted as input** (`\cite{..}`, `\emph{..}`, `~`, `%` comments, `$..$` math): claims are detected on cleaned text, existing `\cite` keys don't leak into queries. → test in Task 9.
2. **A source fails or rate-limits persistently** (429/5xx after retries): the claim still completes using the other sources, and the failing source is listed in `trace.degraded_sources`. → test in Task 10 and Task 14.
3. **Candidate with no abstract** (common in OpenAlex/S2): never recommended (can't be checked), counted in the trace, no crash. → test in Task 11.
4. **Same paper as arXiv preprint and published version**: merged into one candidate that keeps the published venue (so CCF tier applies) and the DOI. → test in Task 10.
5. **LLM returns malformed JSON or judgments for unknown paper IDs**: one corrective retry, unknown IDs ignored, second failure skips that batch instead of aborting the run. → tests in Task 7 and Task 11.

---

## File Structure

```
pyproject.toml                      # deps, scripts entry `citescout = citescout.cli:app`, pytest config
LICENSE                             # MIT
README.md                           # install, config, usage (Task 15)
citescout.example.toml              # documented example config (Task 1)
src/citescout/
  __init__.py
  models.py                         # all shared Pydantic models
  config.py                         # Settings, Budget, RankingWeights, LLMConfig, load_settings
  cache.py                          # SQLite JSON cache
  http.py                           # rate-limited, retrying, cached async HTTP client
  text.py                           # normalize_title, clean_latex, normalize_ws, title_similarity
  llm.py                            # LLM/Embedder protocols + OpenAI-compatible implementations
  ccf.py                            # CCF venue lookup
  data/ccf.csv                      # CCF venue table
  sources/
    __init__.py
    base.py                         # PaperSource protocol, SourceError
    openalex.py
    semantic_scholar.py
    arxiv.py
    crossref.py                     # resolver only (by_doi, search_title)
    dblp.py                         # resolver + BibTeX
  pipeline/
    __init__.py
    claims.py                       # detect_claims, plan_queries
    retrieve.py                     # merge_papers, retrieve_seeds, expand, CandidatePool
    relevance.py                    # prefilter, judge
    rank.py                         # score, rank
    gate.py                         # verify_existence
    bibtex.py                       # make_cite_key, bibtex_for
    run.py                          # Deps, build_deps, find_for_claim, find_citations
  render.py                         # to_json, to_markdown, to_bib
  cli.py                            # typer app
tests/
  conftest.py                       # shared fixtures, `live` marker skip logic
  fakes.py                          # FakeLLM, FakeEmbedder, FakeSource
  fixtures/                         # trimmed real API responses (JSON / Atom XML / .bib)
  test_*.py                         # one per module
```

---

### Task 1: Project scaffold, models, config

**Files:**
- Create: `pyproject.toml`, `LICENSE`, `citescout.example.toml`, `src/citescout/__init__.py`, `src/citescout/models.py`, `src/citescout/config.py`, `src/citescout/text.py`, `tests/conftest.py`
- Test: `tests/test_models.py`, `tests/test_config.py`

**Interfaces:**
- Produces (`models.py`):
  - `VenueKind = Literal["conference", "journal", "preprint", "other"]`
  - `Paper(BaseModel)`: `title: str`, `authors: list[str] = []`, `year: int | None`, `publication_date: date | None`, `venue: str | None`, `venue_kind: VenueKind | None`, `abstract: str | None`, `doi: str | None` (lower-cased, no `https://doi.org/` prefix), `arxiv_id: str | None` (no version suffix), `openalex_id: str | None` (`W…`), `s2_id: str | None`, `dblp_key: str | None`, `citation_count: int | None`, `found_by: set[str] = set()`; property `key -> str` = first present of `doi:…`, `arxiv:…`, `openalex:…`, `s2:…`, else `title:<normalize_title(title)>`.
  - `ClaimKind = Literal["conceptual", "factual"]`; `Claim(BaseModel)`: `id: str`, `text: str`, `kind: ClaimKind`.
  - `QueryPlan(BaseModel)`: `queries: list[str]`, `hypothetical_abstract: str`.
  - `Verdict = Literal["supports", "partial", "no"]`; `Judgment(BaseModel)`: `paper_key: str`, `verdict: Verdict`, `reason: str`, `evidence: str`.
  - `ScoreBreakdown(BaseModel)`: `recency`, `venue_kind`, `ccf_tier`, `citations`, `local_citations`, `total: float`.
  - `Recommendation(BaseModel)`: `paper: Paper`, `cite_key: str`, `bibtex: str`, `verdict: Verdict`, `reason: str`, `evidence: str`, `depth: Literal["abstract", "fulltext"]`, `score: ScoreBreakdown`.
  - `StageTrace(BaseModel)`: `name: str`, `seconds: float`, `count_in: int`, `count_out: int`.
  - `ClaimTrace(BaseModel)`: `stages: list[StageTrace] = []`, `llm_tokens: int = 0`, `no_abstract: int = 0`, `dropped_by_gate: list[str] = []`, `degraded_sources: list[str] = []`.
  - `ClaimResult(BaseModel)`: `claim: Claim`, `recommendations: list[Recommendation]`, `cite_command: str` (e.g. `\cite{a,b}`; empty string if none), `trace: ClaimTrace`.
- Produces (`config.py`): `LLMConfig(base_url: str, model: str, api_key_env: str)`; `Budget(max_queries=4, seeds_per_query=10, hops=1, expand_top=5, neighbors_per_seed=20, max_candidates=50, prefilter_top=20, judge_batch=10)`; `RankingWeights(recency=0.30, venue_kind=0.20, ccf_tier=0.20, citations=0.15, local_citations=0.15, k=5, recency_horizon_years=10)`; `Settings(contact_email: str | None, fast_llm: LLMConfig, judge_llm: LLMConfig, embedding: LLMConfig, s2_api_key_env: str = "S2_API_KEY", cache_path: Path, budget: Budget, ranking: RankingWeights)`, `load_settings(path: Path | None = None) -> Settings`.

- [ ] **Step 1: Create `pyproject.toml`** with hatchling build, deps `httpx`, `pydantic>=2`, `openai`, `rapidfuzz`, `unidecode`, `typer`; dev group `pytest`, `pytest-asyncio`, `respx`, `ruff`; `[tool.pytest.ini_options] asyncio_mode = "auto"`, `markers = ["live: hits real APIs"]`, `addopts = "-m 'not live'"`; script `citescout = "citescout.cli:app"`. Run `uv sync` — expected: environment created, no errors.
- [ ] **Step 2: Write failing tests**
  - `test_paper_key_prefers_doi`: `Paper(title="X", doi="10.1/abc", arxiv_id="2301.00001").key == "doi:10.1/abc"`.
  - `test_paper_key_falls_back_to_title`: `Paper(title="  The FAST  File-System ").key == "title:the fast file system"`.
  - `test_doi_is_normalized`: `Paper(title="x", doi="https://doi.org/10.1145/ABC").doi == "10.1145/abc"`.
  - `test_load_settings_defaults`: with cwd and `HOME` pointed at an empty `tmp_path` and `CITESCOUT_EMAIL` unset, `s.fast_llm.model == "deepseek-chat"`, `s.embedding.model == "text-embedding-v3"`, `s.budget.hops == 1`, `s.ranking.recency == 0.30`, `s.ranking.k == 5`.
  - `test_load_settings_toml_and_env(tmp_path, monkeypatch)`: TOML with `[budget] hops = 2` and env `CITESCOUT_EMAIL=a@b.c` → `s.budget.hops == 2`, `s.contact_email == "a@b.c"`.
- [ ] **Step 3: Run** `uv run pytest tests/test_models.py tests/test_config.py -v` — expected: FAIL (import errors).
- [ ] **Step 4: Implement** `models.py` (DOI normalization in a field validator; `key` uses `text.normalize_title`, so create `text.py` with `normalize_title(t: str) -> str`: unidecode, lowercase, non-alphanumerics → space, collapse spaces) and `config.py` (`load_settings` lookup order: explicit path, `./citescout.toml`, `~/.config/citescout/config.toml`; `tomllib`; env `CITESCOUT_EMAIL` overrides `contact_email`; default `cache_path = ~/.cache/citescout/cache.sqlite`). Write `citescout.example.toml` showing every field with comments. Add MIT `LICENSE`.
- [ ] **Step 5: Run** the same tests — expected: PASS.
- [ ] **Step 6: Commit** `feat: project scaffold, shared models and settings`.

### Task 2: Cache and rate-limited HTTP client

**Files:**
- Create: `src/citescout/cache.py`, `src/citescout/http.py`, `src/citescout/sources/base.py`
- Test: `tests/test_cache.py`, `tests/test_http.py`

**Interfaces:**
- Produces: `Cache(path: Path)` with `get(key: str) -> Any | None`, `set(key: str, value: Any, ttl_seconds: int | None = None) -> None` (JSON values, expired entries return `None`).
- Produces: `SourceError(Exception)` with attributes `source: str`, `status: int | None` (in `sources/base.py`).
- Produces: `HttpClient(cache: Cache, contact_email: str | None, min_interval: dict[str, float] | None = None, max_retries: int = 4)` with `async get_json(url: str, params: dict | None = None, headers: dict | None = None, ttl: int = 7 * 86400) -> Any` and `async get_text(...) -> str` (same params); `async aclose()`. User-Agent `citescout/0.1 (mailto:<email>)` when email set, else `citescout/0.1`. Cache key: SHA-256 of method + URL + sorted params (headers excluded). Raises `SourceError(host, status)` after retries are exhausted.

- [ ] **Step 1: Write failing tests**
  - `test_cache_roundtrip_and_expiry(tmp_path)`: set `{"a": 1}`, get returns it; set with `ttl_seconds=-1`, get returns `None`.
  - `test_get_json_uses_cache` (respx): two identical calls → route called once.
  - `test_retries_on_429_then_succeeds`: route returns 429 (header `Retry-After: 0`) then 200 → result returned, route called twice.
  - `test_raises_source_error_after_retries`: always 503 with `max_retries=2` → `SourceError` with `status == 503`, route called 3 times.
  - `test_min_interval_enforced`: `min_interval={"example.org": 0.2}`, two uncached calls → elapsed ≥ 0.2 s.
  - `test_errors_not_cached`: 503 then 200 across two separate top-level calls (`max_retries=0`) → second call returns 200 body.
- [ ] **Step 2: Run** `uv run pytest tests/test_cache.py tests/test_http.py -v` — expected: FAIL.
- [ ] **Step 3: Implement.** SQLite table `(key TEXT PRIMARY KEY, value TEXT, expires REAL NULL)`. HTTP: one `httpx.AsyncClient` (timeout 30 s); per-host `asyncio.Lock` + last-request timestamp; backoff `min(2**attempt, 30)` s unless `Retry-After` is given; retry on 429, 500–599, and `httpx.TransportError`. Defaults for `min_interval` are the Global Constraints table.
- [ ] **Step 4: Run** tests — expected: PASS.
- [ ] **Step 5: Commit** `feat: sqlite cache and rate-limited http client`.

### Task 3: OpenAlex source

**Files:**
- Create: `src/citescout/sources/openalex.py`, `tests/fixtures/openalex_search.json`, `tests/fixtures/openalex_work.json`, `tests/fixtures/openalex_cites.json`
- Modify: `src/citescout/sources/base.py` (add protocol)
- Test: `tests/test_openalex.py`

**Interfaces:**
- Produces (`base.py`): `class PaperSource(Protocol)`: `name: str`; `async search(query: str, limit: int) -> list[Paper]`; `async references(paper: Paper, limit: int) -> list[Paper]`; `async citations(paper: Paper, limit: int) -> list[Paper]`.
- Produces: `OpenAlexSource(http: HttpClient)`, `name = "openalex"`, implementing `PaperSource` plus `async by_id(openalex_id: str) -> Paper | None` and `async resolve(paper: Paper) -> Paper | None` (via `openalex_id`, else `doi`, else `10.48550/arxiv.<arxiv_id>`).

- [ ] **Step 1: Record fixtures.** Fetch once by hand (curl) `https://api.openalex.org/works?search=log-structured%20file%20system&per-page=2`, one work by ID, and `works?filter=cites:<id>&per-page=2`; trim to 2 results each; commit as fixtures.
- [ ] **Step 2: Write failing tests** (respx serving the fixtures)
  - `test_search_maps_fields`: first result has non-empty `title`, `openalex_id` starting with `"W"`, `abstract` rebuilt from `abstract_inverted_index` equals the expected first 8 words of the fixture's abstract, `"openalex" in found_by`, `venue_kind` is `"conference"` when `primary_location.source.type == "conference"` and `"journal"` for `"journal"`, `"preprint"` for `"repository"`.
  - `test_references_batches_ids`: a work with 3 `referenced_works` → one request with `filter=openalex_id:W1|W2|W3`; returns 3 papers.
  - `test_citations_sorted_by_count`: request has `filter=cites:<id>` and `sort=cited_by_count:desc`.
  - `test_resolve_by_arxiv_doi`: paper with only `arxiv_id="2301.00001"` → requests `/works/doi:10.48550/arxiv.2301.00001`.
  - `test_missing_abstract_is_none`: work with `abstract_inverted_index: null` → `abstract is None`.
- [ ] **Step 3: Run** `uv run pytest tests/test_openalex.py -v` — expected: FAIL.
- [ ] **Step 4: Implement** against `https://api.openalex.org`; pass `mailto` param when the email is set; `per-page` = `limit` (max 200); batch reference IDs 50 per request.
- [ ] **Step 5: Run** tests — expected: PASS.
- [ ] **Step 6: Commit** `feat: openalex paper source`.

### Task 4: Semantic Scholar source

**Files:**
- Create: `src/citescout/sources/semantic_scholar.py`, fixtures `tests/fixtures/s2_search.json`, `tests/fixtures/s2_refs.json`
- Test: `tests/test_semantic_scholar.py`

**Interfaces:**
- Consumes: `HttpClient`, `PaperSource`.
- Produces: `SemanticScholarSource(http: HttpClient, api_key: str | None)`, `name = "semantic_scholar"`. Paper id used in URLs: `s2_id`, else `DOI:<doi>`, else `ARXIV:<arxiv_id>`. Requested fields: `title,abstract,year,publicationDate,venue,publicationVenue,externalIds,citationCount,authors,publicationTypes`.

- [ ] **Step 1: Record fixtures** from `/graph/v1/paper/search` and `/graph/v1/paper/{id}/references` (2 results each).
- [ ] **Step 2: Write failing tests**
  - `test_search_maps_external_ids`: `doi`, `arxiv_id` (from `externalIds.DOI` / `externalIds.ArXiv`), `s2_id`, `citation_count`, `venue_kind == "conference"` when `publicationTypes` contains `"Conference"`, `"journal"` for `"JournalArticle"`.
  - `test_api_key_header_sent`: with `api_key="k"` → request header `x-api-key: k`; without → header absent.
  - `test_references_unwraps_citedPaper` and `test_citations_unwraps_citingPaper`.
  - `test_paper_id_fallback_order`: paper with only `doi` → URL contains `/paper/DOI:<doi>/references`.
- [ ] **Step 3: Run** `uv run pytest tests/test_semantic_scholar.py -v` — expected: FAIL.
- [ ] **Step 4: Implement** against `https://api.semanticscholar.org/graph/v1`.
- [ ] **Step 5: Run** tests — expected: PASS.
- [ ] **Step 6: Commit** `feat: semantic scholar paper source`.

### Task 5: arXiv source

**Files:**
- Create: `src/citescout/sources/arxiv.py`, fixture `tests/fixtures/arxiv_search.xml`
- Test: `tests/test_arxiv.py`

**Interfaces:**
- Produces: `ArxivSource(http: HttpClient)`, `name = "arxiv"`; `search` via `http://export.arxiv.org/api/query?search_query=all:<terms>&max_results=<limit>`; `references`/`citations` return `[]`; `async by_id(arxiv_id: str) -> Paper | None` via `id_list=`. Papers get `venue_kind="preprint"`, `doi = "10.48550/arxiv.<id>"` unless the entry has `arxiv:doi` (published DOI), in which case that DOI is used.

- [ ] **Step 1: Record fixture** (Atom XML, 2 entries, one with `<arxiv:doi>`).
- [ ] **Step 2: Write failing tests**
  - `test_search_parses_atom`: titles whitespace-collapsed; `arxiv_id` without `v2` suffix; authors list; `year` from `<published>`; `abstract` from `<summary>`.
  - `test_published_doi_preferred`: the entry with `<arxiv:doi>` keeps that DOI.
  - `test_graph_methods_empty`: `references`/`citations` return `[]` without any HTTP call.
- [ ] **Step 3: Run** `uv run pytest tests/test_arxiv.py -v` — expected: FAIL.
- [ ] **Step 4: Implement** with `xml.etree.ElementTree` (namespaces `atom`, `arxiv`).
- [ ] **Step 5: Run** tests — expected: PASS.
- [ ] **Step 6: Commit** `feat: arxiv paper source`.

### Task 6: Crossref and DBLP resolvers

**Files:**
- Create: `src/citescout/sources/crossref.py`, `src/citescout/sources/dblp.py`, fixtures `tests/fixtures/crossref_work.json`, `tests/fixtures/dblp_search.json`, `tests/fixtures/dblp_rec.bib`
- Test: `tests/test_crossref.py`, `tests/test_dblp.py`

**Interfaces:**
- Produces: `Crossref(http)` with `async by_doi(doi: str) -> Paper | None` (404 → `None`) and `async search_title(title: str, limit: int = 3) -> list[Paper]` (`query.bibliographic`). `venue_kind`: `proceedings-article` → conference, `journal-article` → journal, `posted-content` → preprint.
- Produces: `Dblp(http)` with `async search_title(title: str, limit: int = 3) -> list[Paper]` (`https://dblp.org/search/publ/api?q=…&format=json`; sets `dblp_key`, `venue`, `year`, `authors` with DBLP's trailing ` 0001`-style disambiguation numbers stripped; `venue_kind` from `type`: "Conference and Workshop Papers" → conference, "Journal Articles" → journal, "Informal and Other Publications" → preprint) and `async bibtex(dblp_key: str) -> str` (`https://dblp.org/rec/<key>.bib`).

- [ ] **Step 1: Record fixtures** (one Crossref work, one DBLP search with 2 hits, one DBLP `.bib`).
- [ ] **Step 2: Write failing tests**
  - `test_crossref_by_doi_maps_fields` and `test_crossref_404_returns_none`.
  - `test_dblp_search_strips_author_numbers`: `"Wei Wang 0001"` → `"Wei Wang"`.
  - `test_dblp_venue_kind_mapping` for all three types.
  - `test_dblp_bibtex_returns_text`: starts with `@inproceedings{DBLP:` (or `@article{DBLP:`).
- [ ] **Step 3: Run** `uv run pytest tests/test_crossref.py tests/test_dblp.py -v` — expected: FAIL.
- [ ] **Step 4: Implement.**
- [ ] **Step 5: Run** tests — expected: PASS.
- [ ] **Step 6: Commit** `feat: crossref and dblp resolvers`.

### Task 7: LLM and embedding clients

**Files:**
- Create: `src/citescout/llm.py`, `tests/fakes.py`
- Test: `tests/test_llm.py`

**Interfaces:**
- Produces: `LLMOutputError(Exception)`; `class LLM(Protocol)`: `tokens_used: int`; `async complete_json(system: str, user: str, schema: type[T]) -> T` where `T` is a `BaseModel`. `class Embedder(Protocol)`: `async embed(texts: list[str]) -> list[list[float]]`.
- Produces: `OpenAICompatLLM(cfg: LLMConfig, client: openai.AsyncOpenAI | None = None)` and `OpenAICompatEmbedder(cfg: LLMConfig, batch_size: int = 10, client=None)`. Missing API key env var → `RuntimeError` naming the variable.
- Produces (`tests/fakes.py`): `FakeLLM(handler: Callable[[str, str, type], BaseModel | str])` (a `str` return is fed through validation, so malformed output can be simulated; records calls); `FakeEmbedder()` (deterministic hashed bag-of-words vectors, so texts sharing words have higher cosine); `FakeSource(name, search_results: dict[str, list[Paper]], refs: dict[str, list[Paper]], cites: dict[str, list[Paper]], fail: bool = False)` (raises `SourceError` when `fail`).

- [ ] **Step 1: Write failing tests** (mock `client.chat.completions.create` / `client.embeddings.create` with simple async stubs)
  - `test_complete_json_validates`: stub returns `{"queries": ["a"], "hypothetical_abstract": "b"}` → `QueryPlan` instance; request used `response_format={"type": "json_object"}`; system message contains the schema's JSON.
  - `test_complete_json_retries_once_on_invalid`: first reply `"not json"`, second valid → success; the second request contains the validation error text.
  - `test_complete_json_raises_after_second_failure` → `LLMOutputError`.
  - `test_tokens_accumulate` from `usage.total_tokens`.
  - `test_embedder_batches`: 25 texts with `batch_size=10` → 3 calls, 25 vectors in input order.
  - `test_missing_key_message`: env unset → `RuntimeError` mentioning `DEEPSEEK_API_KEY`.
- [ ] **Step 2: Run** `uv run pytest tests/test_llm.py -v` — expected: FAIL.
- [ ] **Step 3: Implement.** Temperature 0.
- [ ] **Step 4: Run** tests — expected: PASS.
- [ ] **Step 5: Commit** `feat: openai-compatible llm and embedding clients with fakes`.

### Task 8: CCF venue table and lookup

**Files:**
- Create: `src/citescout/data/ccf.csv`, `src/citescout/ccf.py`
- Test: `tests/test_ccf.py`

**Interfaces:**
- Produces: `VenueInfo(BaseModel)`: `abbr: str`, `name: str`, `tier: Literal["A", "B", "C"]`, `kind: Literal["conference", "journal"]`. `ccf_lookup(paper: Paper) -> VenueInfo | None`: first by DBLP stream prefix (first two segments of `dblp_key`, e.g. `conf/osdi`), then by `normalize_title(venue)` equal to the normalized abbr or full name, then by the abbr appearing as a whole word in the venue string (e.g. "Proceedings of the 2023 USENIX Conference on File and Storage Technologies (FAST 23)" → FAST).
- CSV columns: `dblp_prefix,abbr,name,tier,kind,area`.

- [ ] **Step 1: Build `ccf.csv`** from the latest official CCF recommended list (ccf.org.cn), all tiers, for the areas *Computer Architecture / Parallel & Distributed Computing / Storage Systems*, *Computer Networks*, and *Software Engineering / System Software / Programming Languages*. Every row is copied from the official list, with the DBLP prefix taken from the list's DBLP link. These rows must be present (tier A): `conf/osdi` OSDI, `conf/sosp` SOSP, `conf/fast` FAST, `conf/asplos` ASPLOS, `conf/isca` ISCA, `conf/micro` MICRO, `conf/hpca` HPCA, `conf/usenix` USENIX ATC, `conf/eurosys` EuroSys, `conf/ppopp` PPoPP, `conf/sc` SC, `conf/nsdi` NSDI, `conf/sigcomm` SIGCOMM, `journals/tocs` TOCS, `journals/tos` TOS, `journals/tc` TC, `journals/tpds` TPDS.
- [ ] **Step 2: Write failing tests**
  - `test_lookup_by_dblp_prefix`: `Paper(title="x", dblp_key="conf/fast/LiW23")` → `abbr == "FAST"`, `tier == "A"`, `kind == "conference"`.
  - `test_lookup_by_long_venue_string`: the FAST proceedings string above → FAST.
  - `test_lookup_journal`: `venue="ACM Transactions on Storage"` → TOS, kind journal.
  - `test_unknown_venue_none`: `venue="Some Workshop"` → `None`.
  - `test_no_false_word_match`: `venue="Breakfast Symposium"` → not FAST (whole-word, case-sensitive abbr match).
- [ ] **Step 3: Run** `uv run pytest tests/test_ccf.py -v` — expected: FAIL.
- [ ] **Step 4: Implement** (load the CSV once with `importlib.resources`; include `data/*.csv` in the wheel).
- [ ] **Step 5: Run** tests — expected: PASS.
- [ ] **Step 6: Commit** `feat: ccf venue table and lookup`.

### Task 9: Claim detection and query planning

**Files:**
- Create: `src/citescout/pipeline/claims.py`
- Modify: `src/citescout/text.py` (add `clean_latex`, `normalize_ws`)
- Test: `tests/test_text.py`, `tests/test_claims.py`

**Interfaces:**
- Consumes: `LLM`, `Claim`, `QueryPlan`.
- Produces: `clean_latex(text: str) -> str`; `normalize_ws(text: str) -> str` (collapse whitespace, lowercase); `async detect_claims(text: str, llm: LLM) -> list[Claim]`; `async plan_queries(claim: Claim, llm: LLM, max_queries: int) -> QueryPlan`.
- Behavior: `detect_claims` cleans LaTeX first and asks the LLM for `{"claims": [{"text", "kind"}]}`. Claims whose text is not a substring of the cleaned input (after `normalize_ws`) are dropped. If none remain, the whole cleaned input becomes one claim `Claim(id="c1", text=cleaned, kind="conceptual")`. IDs are `c1, c2, …` in input order. `plan_queries` truncates to `max_queries` and removes duplicate queries case-insensitively.

- [ ] **Step 1: Write failing tests**
  - `test_clean_latex`: `r"Log-structured FS~\cite{rosenblum92} improve \emph{write} throughput % note"` → `"Log-structured FS improve write throughput"`. Also: `\citep{a,b}` and `\citet[p.~3]{a}` removed; `$O(n)$` kept as `O(n)`; `\%` kept as `%`.
  - `test_detect_claims_drops_invented_text`: FakeLLM returns one claim that is in the text and one that isn't → only the first kept, id `c1`.
  - `test_detect_claims_fallback_single_claim`: FakeLLM returns `{"claims": []}` → one claim with the cleaned text.
  - `test_detect_claims_no_cite_keys_in_claims`: input with `\cite{rosenblum92}` → no claim text contains `rosenblum92`.
  - `test_plan_queries_truncates_and_dedupes`: LLM returns 6 queries with a case-duplicate → at most 4, no duplicates.
- [ ] **Step 2: Run** `uv run pytest tests/test_text.py tests/test_claims.py -v` — expected: FAIL.
- [ ] **Step 3: Implement.** Prompts are module constants. The query prompt asks for keyword-style queries suited to scholarly search engines (short, distinctive terms, no full sentences) plus a one-paragraph hypothetical abstract of an ideal supporting paper.
- [ ] **Step 4: Run** tests — expected: PASS.
- [ ] **Step 5: Commit** `feat: claim detection and query planning`.

### Task 10: Seed retrieval, merging and graph expansion

**Files:**
- Create: `src/citescout/pipeline/retrieve.py`
- Test: `tests/test_retrieve.py`

**Interfaces:**
- Consumes: `PaperSource`, `Paper`, `QueryPlan`, `Budget`, `SourceError`, `FakeSource`.
- Produces:
  - `merge_papers(papers: Iterable[Paper]) -> list[Paper]`: two papers are the same if they share a DOI, an arXiv ID, an OpenAlex ID or an S2 ID, or have `title_similarity ≥ 95` (add `title_similarity(a: str, b: str) -> float` to `text.py`: `rapidfuzz.fuzz.token_sort_ratio` on normalized titles). Merging keeps the first non-null value per field, except: `venue`/`venue_kind` prefer conference/journal over preprint; a published DOI is preferred over a `10.48550/arxiv.` DOI; `citation_count` takes the max; `found_by` takes the union; `abstract` takes the longest.
  - `CandidatePool(BaseModel)`: `papers: dict[str, Paper]`, `edges: set[tuple[str, str]]` (citing key, cited key); method `local_citations(key: str) -> int` = in-degree within the pool.
  - `async retrieve_seeds(plan: QueryPlan, sources: list[PaperSource], per_query: int, published_before: date | None = None) -> tuple[list[Paper], list[str]]` → (merged seeds, names of sources that raised `SourceError`).
  - `async expand(seeds: list[Paper], priority: dict[str, float], sources: list[PaperSource], budget: Budget, published_before: date | None = None) -> tuple[CandidatePool, list[str]]`: expands the `budget.expand_top` seeds with the highest `priority[key]`, using references and citations (`budget.neighbors_per_seed` each) from every source that supports them, for `budget.hops` hops (each next hop expands the `expand_top` newly added nodes that are cited most within the pool). The pool is capped at `budget.max_candidates` (seeds first, then neighbors in discovery order). Papers with `publication_date` (or `year`) on or after `published_before` are excluded. Edges are recorded with keys after merging.

- [ ] **Step 1: Write failing tests**
  - `test_merge_preprint_and_published`: arXiv paper (`venue_kind="preprint"`, `doi="10.48550/arxiv.2301.1"`, `arxiv_id="2301.1"`) + OpenAlex paper (same title with different casing, `venue="FAST"`, `venue_kind="conference"`, `doi="10.5555/x"`) → one paper with `venue_kind == "conference"`, `doi == "10.5555/x"`, `arxiv_id == "2301.1"`, `found_by == {"arxiv", "openalex"}`.
  - `test_merge_keeps_distinct_titles`: "Paxos Made Simple" vs "Paxos Made Live" → 2 papers.
  - `test_retrieve_seeds_survives_failing_source`: one `FakeSource(fail=True)` + one working → seeds returned; degraded list `== ["broken"]`.
  - `test_expand_builds_edges_and_local_citations`: seeds S1, S2 whose references both contain R → `pool.local_citations(R.key) == 2`.
  - `test_expand_respects_budget`: `max_candidates=5` with 20 neighbors available → `len(pool.papers) == 5`.
  - `test_published_before_filters`: neighbor with `year=2024` and `published_before=date(2023, 1, 1)` → absent.
- [ ] **Step 2: Run** `uv run pytest tests/test_retrieve.py -v` — expected: FAIL.
- [ ] **Step 3: Implement** with `asyncio.gather(..., return_exceptions=True)` per source; only `SourceError` is converted into a degraded entry, other exceptions propagate.
- [ ] **Step 4: Run** tests — expected: PASS.
- [ ] **Step 5: Commit** `feat: seed retrieval, paper merging and citation-graph expansion`.

### Task 11: Relevance prefilter and LLM judge

**Files:**
- Create: `src/citescout/pipeline/relevance.py`
- Test: `tests/test_relevance.py`

**Interfaces:**
- Consumes: `Embedder`, `LLM`, `Claim`, `Paper`, `Judgment`, `normalize_ws`, `LLMOutputError`.
- Produces:
  - `async similarities(query_text: str, papers: list[Paper], embedder: Embedder) -> dict[str, float]`: cosine between the embedding of `query_text` and of `title + ". " + abstract` (title only when there is no abstract). Also used by the orchestrator to set expansion priority.
  - `async prefilter(claim: Claim, plan: QueryPlan, papers: list[Paper], embedder: Embedder, top: int) -> tuple[list[Paper], int]` → (top papers by similarity to `claim.text + "\n" + plan.hypothetical_abstract`, number excluded for having no abstract).
  - `async judge(claim: Claim, papers: list[Paper], llm: LLM, batch: int) -> list[Judgment]`: papers are shown to the LLM as `P1…Pn` with title and abstract. The LLM returns `{"judgments": [{"id", "verdict", "reason", "evidence"}]}`; IDs are mapped back to `paper.key`. Unknown IDs are ignored. A judgment whose `evidence` is not a substring of the abstract (after `normalize_ws`) is set to `verdict="no"`. A batch that raises `LLMOutputError` is skipped (its papers get no judgment). Papers the LLM omitted get no judgment.

- [ ] **Step 1: Write failing tests**
  - `test_prefilter_excludes_no_abstract`: 3 papers, one with `abstract=None` → it's not returned, count `== 1`.
  - `test_prefilter_orders_by_similarity` (FakeEmbedder): the paper sharing the claim's words ranks first; `top=1` returns one paper.
  - `test_judge_maps_ids_and_ignores_unknown`: LLM returns judgments for `P1` and `P9` (only 2 papers) → one judgment, for paper 1's key.
  - `test_judge_rejects_unquoted_evidence`: `verdict="supports"` with evidence not in the abstract → `verdict == "no"`.
  - `test_judge_accepts_whitespace_case_variant`: evidence differing only in case and spacing → stays `"supports"`.
  - `test_judge_skips_failing_batch`: `batch=2`, 4 papers, first batch always malformed → judgments only for papers 3–4, no exception.
- [ ] **Step 2: Run** `uv run pytest tests/test_relevance.py -v` — expected: FAIL.
- [ ] **Step 3: Implement.** The judge prompt defines `supports` (the abstract directly backs the claim), `partial` (backs part of it or a closely related statement), `no`; it requires `evidence` to be an exact quote from the abstract; it states the claim kind so that a factual claim whose number isn't in the abstract is at most `partial`. Batches run concurrently.
- [ ] **Step 4: Run** tests — expected: PASS.
- [ ] **Step 5: Commit** `feat: embedding prefilter and evidence-checked llm relevance judge`.

### Task 12: Ranking

**Files:**
- Create: `src/citescout/pipeline/rank.py`
- Test: `tests/test_rank.py`

**Interfaces:**
- Consumes: `ccf_lookup`, `CandidatePool`, `RankingWeights`, `Judgment`, `ScoreBreakdown`.
- Produces:
  - `score(paper: Paper, local: int, max_cites: int, max_local: int, w: RankingWeights, this_year: int) -> ScoreBreakdown`. Component values (each in [0, 1], then multiplied by its weight; `total` is the sum):
    - recency = `max(0, 1 - (this_year - year) / w.recency_horizon_years)`, 0 if the year is unknown;
    - venue_kind = conference 1.0, journal 0.5, other or unknown 0 (the CCF `kind` overrides the paper's `venue_kind` when available);
    - ccf_tier = A 1.0, B 0.66, C 0.33, none 0;
    - citations = `log1p(c) / log1p(max_cites)` (0 when `max_cites == 0`);
    - local_citations = `local / max_local` (0 when `max_local == 0`).
  - `rank(judged: list[tuple[Paper, Judgment]], pool: CandidatePool, w: RankingWeights, this_year: int) -> list[tuple[Paper, Judgment, ScoreBreakdown]]`: drops `verdict == "no"`; sorts by (`supports` before `partial`, then `total` descending); returns **all** survivors in order (the gate in Task 14 takes them in order until `k` pass). `max_cites` and `max_local` are computed over the survivors.

- [ ] **Step 1: Write failing tests**
  - `test_score_components`: paper from 2026 at FAST (`dblp_key="conf/fast/X26"`) with 100 citations, `max_cites=100`, `local=2`, `max_local=2`, `this_year=2026`, default weights → `total == pytest.approx(1.0)`.
  - `test_recency_horizon`: year 2016, `this_year=2026` → `recency == 0`.
  - `test_journal_half_credit`: journal paper → `venue_kind == pytest.approx(0.5 * 0.20)`.
  - `test_rank_supports_before_partial`: a `partial` paper with a higher score still comes after a `supports` paper.
  - `test_rank_drops_no`.
  - `test_relevance_not_rescued`: a CCF-A, highly cited paper judged `no` is absent.
- [ ] **Step 2: Run** `uv run pytest tests/test_rank.py -v` — expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** tests — expected: PASS.
- [ ] **Step 5: Commit** `feat: preference-weighted ranking`.

### Task 13: Existence gate and BibTeX

**Files:**
- Create: `src/citescout/pipeline/gate.py`, `src/citescout/pipeline/bibtex.py`
- Test: `tests/test_gate.py`, `tests/test_bibtex.py`

**Interfaces:**
- Consumes: `Crossref`, `Dblp`, `ArxivSource.by_id`, `OpenAlexSource.by_id`, `title_similarity`, `merge_papers`.
- Produces:
  - `async verify_existence(paper: Paper, *, crossref: Crossref, dblp: Dblp, arxiv: ArxivSource, openalex: OpenAlexSource) -> Paper | None`. Fetch an authoritative record: by non-arXiv DOI from Crossref; else by `arxiv_id` from arXiv; else by `openalex_id` from OpenAlex; else by Crossref title search. Accept only if `title_similarity ≥ 90`, the year differs by ≤ 1 when both are known, and the first author's last name matches (unidecoded, lowercased) when both author lists are non-empty. Then look up DBLP by title (similarity ≥ 90) to add `dblp_key` and, if missing, `venue`/`venue_kind`. Return the authoritative record merged with the candidate (authoritative fields win). `SourceError` during verification → `None`.
  - `make_cite_key(paper: Paper, taken: set[str]) -> str`: `<first author last name><year><first title word that is not a stopword>`, ASCII lowercase (`"Mendel Rosenblum", 1992, "The Design and Implementation of a Log-Structured File System"` → `rosenblum1992design`). On collision append `b`, `c`, …; adds the key to `taken`.
  - `async bibtex_for(paper: Paper, cite_key: str, dblp: Dblp) -> str`: if `dblp_key`, fetch DBLP's BibTeX and replace its entry key with `cite_key`; otherwise build `@inproceedings` (conference), `@article` (journal) or `@misc` (preprint/other) from the metadata, escaping LaTeX specials (`& % $ # _ { }`) in title and venue and wrapping the title in double braces.

- [ ] **Step 1: Write failing tests** (resolvers stubbed with simple fake objects)
  - `test_gate_accepts_matching_record`: Crossref returns the same title, year and first author → a Paper is returned.
  - `test_gate_rejects_title_mismatch`: Crossref returns a different title for the DOI → `None`.
  - `test_gate_rejects_missing_doi`: `by_doi` returns `None` → `None`.
  - `test_gate_rejects_author_mismatch`.
  - `test_gate_year_tolerance`: preprint year 2022 vs published 2023 → accepted.
  - `test_gate_source_error_is_rejection`.
  - `test_gate_adds_dblp_key`.
  - `test_cite_key_and_collision`: the example above; a second identical paper → `rosenblum1992designb`; `"José Núñez"` → starts with `nunez`.
  - `test_bibtex_from_dblp_rekeyed`: the fixture's `DBLP:…` key is replaced with the cite key.
  - `test_bibtex_built_escapes`: title `"R&D at 100% speed_up"` → contains `R\&D at 100\% speed\_up` and `title = {{`.
- [ ] **Step 2: Run** `uv run pytest tests/test_gate.py tests/test_bibtex.py -v` — expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** tests — expected: PASS.
- [ ] **Step 5: Commit** `feat: existence gate and bibtex generation`.

### Task 14: Pipeline orchestrator

**Files:**
- Create: `src/citescout/pipeline/run.py`
- Test: `tests/test_run.py`

**Interfaces:**
- Consumes: every pipeline function above, `Settings`.
- Produces:
  - `@dataclass Deps`: `sources: list[PaperSource]`, `openalex: OpenAlexSource`, `arxiv: ArxivSource`, `crossref: Crossref`, `dblp: Dblp`, `fast_llm: LLM`, `judge_llm: LLM`, `embedder: Embedder`, `http: HttpClient | None = None`.
  - `build_deps(settings: Settings) -> Deps` (real clients; `sources = [openalex, semantic_scholar, arxiv]`).
  - `async find_for_claim(claim: Claim, deps: Deps, settings: Settings, published_before: date | None = None, this_year: int | None = None) -> ClaimResult`.
  - `async find_citations(text: str, deps: Deps, settings: Settings, published_before: date | None = None, on_result: Callable[[ClaimResult], None] | None = None) -> list[ClaimResult]`: detects claims, processes them concurrently, calls `on_result` as each finishes, and returns the results in claim order.
- Flow inside `find_for_claim`: `plan_queries` → `retrieve_seeds` → `similarities` on seeds (expansion priority) → `expand` → `prefilter` → `judge` → `rank` → for each ranked paper in order: `verify_existence`; on failure, record its key in `trace.dropped_by_gate` and continue; stop at `settings.ranking.k` verified → `make_cite_key` (a `taken` set shared across claims within one `find_citations` call) → `bibtex_for` → `Recommendation(depth="abstract", …)`. `cite_command = "\\cite{" + ",".join(keys) + "}"`, or `""` if there are none. One `StageTrace` per stage, with names `queries, seeds, expand, prefilter, judge, rank, gate`. `trace.llm_tokens` = token delta of both LLMs for this claim. Degraded sources from seeds and expansion are combined, without duplicates.

- [ ] **Step 1: Write failing tests** (all fakes; gate resolvers are fakes that accept papers whose title starts with "Real")
  - `test_end_to_end_with_fakes`: one claim → recommendations non-empty; every recommendation's paper title starts with "Real"; `cite_command` starts with `\cite{`; the stage names are exactly the 7 above, in order.
  - `test_fabricated_candidate_dropped`: the judge says `supports` for a paper titled "Fake…" that the gate rejects → absent from recommendations, its key is in `trace.dropped_by_gate`.
  - `test_k_limit_after_gate`: 8 supported papers, gate rejects the first 2, k = 5 → exactly 5 recommendations, none of them the rejected ones.
  - `test_degraded_source_reported`: one failing source → result still has recommendations; `"broken" in trace.degraded_sources`.
  - `test_cite_keys_unique_across_claims`: two claims recommending the same paper → the same paper keeps one key; different papers never share a key.
  - `test_on_result_called_per_claim`.
- [ ] **Step 2: Run** `uv run pytest tests/test_run.py -v` — expected: FAIL.
- [ ] **Step 3: Implement.** If the same paper is recommended for two claims within one call, it reuses its cite key and BibTeX (cache by `paper.key` inside the call).
- [ ] **Step 4: Run** `uv run pytest -v` (full suite) — expected: all PASS.
- [ ] **Step 5: Commit** `feat: pipeline orchestrator with tracing`.

### Task 15: Rendering, CLI, live smoke test, README

**Files:**
- Create: `src/citescout/render.py`, `src/citescout/cli.py`, `tests/test_live.py`
- Modify: `README.md`
- Test: `tests/test_render.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: `find_citations`, `build_deps`, `load_settings`, `ClaimResult`.
- Produces:
  - `to_json(results: list[ClaimResult]) -> str`; `to_bib(results) -> str` (unique entries by cite key, in first-appearance order); `to_markdown(results) -> str` (per claim: the claim text, kind, `cite_command`, then a numbered list of `**Title** (Venue Year, CCF tier if any) — reason`, the quoted evidence, and `verified: abstract`; a final line with stage counts, tokens and degraded sources).
  - CLI `citescout find [TEXT] [--file PATH] [--k N] [--hops N] [--json] [--bib PATH] [--before YYYY-MM-DD] [--config PATH]`: TEXT `-` or omitted with no `--file` → read stdin. Markdown goes to stdout by default; `--json` prints JSON instead; `--bib` writes the BibTeX file. Claims are printed as they finish (`on_result`). Missing API keys → exit code 2 with a one-line message naming the env var.

- [ ] **Step 1: Write failing tests**
  - `test_to_bib_dedupes`.
  - `test_markdown_contains_evidence_and_depth`.
  - `test_cli_find_markdown` (typer `CliRunner`, with `build_deps` monkeypatched to return fakes) → exit code 0, output contains `\cite{`.
  - `test_cli_bib_written(tmp_path)` → the file exists and contains `@`.
  - `test_cli_missing_key_exit_2`: `DEEPSEEK_API_KEY` unset, real `build_deps` → exit code 2 and output mentions `DEEPSEEK_API_KEY`.
- [ ] **Step 2: Run** `uv run pytest tests/test_render.py tests/test_cli.py -v` — expected: FAIL.
- [ ] **Step 3: Implement** `render.py` and `cli.py` (`asyncio.run`; close the HTTP client in `finally`).
- [ ] **Step 4: Run** tests — expected: PASS.
- [ ] **Step 5: Write `tests/test_live.py`** (`@pytest.mark.live`, skipped when the keys are missing): `citescout find "Log-structured file systems improve small-write performance by buffering writes sequentially."` → at least one recommendation; every recommendation has a DOI or arXiv ID; and a known-real paper check: one result's title has `title_similarity ≥ 90` against "The Design and Implementation of a Log-Structured File System" **or** the result list is non-empty and all passed the gate (log which, since search results vary).
- [ ] **Step 6: Run live** `uv run pytest -m live -v` with real keys — expected: PASS. Record the wall time and tokens from the trace in the commit message. If the first useful result takes > 30 s on a warm cache, note it as an issue for week 3 tuning; do not change the budgets now.
- [ ] **Step 7: README** — install (`uv tool install` / `pip install -e .`), the env vars (`DEEPSEEK_API_KEY`, `DASHSCOPE_API_KEY`, optional `S2_API_KEY`, `CITESCOUT_EMAIL`), the example config, a `find` example with real output pasted, and the "every reference is verified; abstract-level only in v0" note.
- [ ] **Step 8: Run** `uv run pytest -v && uv run ruff check .` — expected: all PASS, no lint errors.
- [ ] **Step 9: Commit** `feat: cli, renderers, live smoke test and readme`, then `git push`.
