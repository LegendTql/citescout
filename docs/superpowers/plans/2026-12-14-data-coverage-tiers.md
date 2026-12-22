# Data Coverage: PACM Venues, Workshop and Preprint Tiers (Implementation Plan)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the PACM-format CCF venues (SIGMOD, FSE, SIGMETRICS, CoNEXT, PLDI/POPL/OOPSLA/ICFP), a `workshop` tier and a `preprint` tier (arXiv CS) to the local index, fix three title-matching misses, and make all of it searchable (keyword, vector, graph) with a switch to measure it.

**Architecture:** A new `papers.tier` column (`ccf` / `workshop` / `preprint`) and one shared SQL predicate decide what is searchable; `IndexConfig.extra_tiers` and `AblationConfig.use_extra_tiers` control it. DBLP import gains a PACM venue map and a workshop venue list; a new `index import-arxiv` command loads deduplicated arXiv rows. The title key gets Unicode NFKC, and a `norm_tail` column (the key after the first colon) lets references that lost their "System:" prefix resolve.

**Tech Stack:** Python ≥ 3.11, SQLite (FTS5), lxml, typer; existing Qwen3-Embedding-8B server for vectors.

**Spec:** `docs/superpowers/specs/2026-12-14-data-coverage-tiers-design.md`

## Global Constraints
- **Tier values:** `tier` is `'ccf'` for every existing main-track row, `'workshop'` for the listed DBLP workshops, `'preprint'` for arXiv rows. Existing co-located CCF workshop rows (`main_track = 0`, `tier` NULL) stay unsearchable.
- **Searchable rule:** `(main_track = 1 OR tier IN (<enabled extra tiers>)) AND COALESCE(non_paper, 0) = 0`. With `extra_tiers = []` or `use_extra_tiers = False` it equals today's rule exactly.
- **Ranking:** new tiers get `ccf_tier` NULL and `kind` `'workshop'` / `'preprint'`, both worth 0 in ranking; no ranking weight changes.
- **Graph:** citing edges stay main-track only (`_CITING_OK` unchanged).
- **Workshop DBLP prefixes:** exactly `conf/hotnets, conf/hotos, conf/hotstorage, conf/hotcloud, conf/apsys, conf/apnet, conf/hotedge, conf/ebpf, conf/plos, conf/hotcarbon, conf/hotpower, conf/hoti`.
- **PACM map:**
  - `journals/pacmmod` → SIGMOD;
  - `journals/pacmse` → FSE;
  - `journals/pomacs` → SIGMETRICS;
  - `journals/pacmnet` → CoNEXT;
  - `journals/pacmpl` by DBLP `<number>`: PLDI, POPL, OOPSLA, OOPSLA1, OOPSLA2 → tier A; ICFP → B.

  All rows are kind `conference`, with the conference's area; PACMPL rows get area `se`.
- **arXiv rows:**
  - `dblp_key = "arxiv:<id>"`, `type = kind = 'preprint'`, `venue_abbr = 'arXiv'`;
  - `pub_date` = the record's `created`, `year` from it;
  - `doi` = the record's DOI if any, else `10.48550/arxiv.<id>` (lowercase);
  - `arxiv_id`, `abstract_src = 'arxiv'`, `main_track = 0`, `tier = 'preprint'`.
- **Dedupe:** an arXiv record is skipped if its arXiv id, DOI, or title key already belongs to a non-preprint row. That row gets the `arxiv_id` if NULL.
- **`index build` never deletes `tier = 'preprint'` rows** (they are not in the DBLP dump).
- **Tests:** offline (fixtures, fakes). `uv run pytest -q` and `uv run ruff check src tests && uv run ruff format --check src tests` clean. No GPU, no network, no keys in tests. Never `git stash`.
- **Existing behaviour unchanged unless a task says so:** all 941 tests stay green, except where a task names the test whose expectation it changes.

## Review Focus
1. **A later `index build` must not delete preprint rows or reset their tier.** Task 3 test `test_rebuild_keeps_preprint_rows`.
2. **An arXiv twin of an evaluated paper must never be recommended.** Same title key → removed by `exclude_keys`. Task 6 test `test_preprint_twin_excluded_by_title_key`.
3. **`extra_tiers = []` must behave exactly like before for search, FTS and vectors.** Task 2 test `test_no_extra_tiers_equals_old_scope`.
4. **The arXiv import is resumable:** a second run inserts 0 rows and changes nothing. Task 5 test `test_import_arxiv_idempotent`.
5. **NFKC changes keys of existing rows:** `recompute-title-keys` must update `norm_title` and `norm_tail` together. Task 1 test `test_recompute_updates_tail`.

---

### Task 1: Title-matching fixes (NFKC, tail key, author-list strip)
**Files:**
- Modify: `src/citescout/index/db.py` (`title_key`, `title_tail_key`, schema column `norm_tail` plus index, `ensure_schema` migration)
- Modify: `src/citescout/index/build.py` (insert and `recompute_title_keys` fill `norm_tail`)
- Modify: `src/citescout/index/resolve.py` (`_resolve_titles` falls back to `norm_tail`)
- Modify: `src/citescout/evaluation/sentences.py` (`resolve_key` falls back to `norm_tail`)
- Modify: `src/citescout/text.py` (`strip_author_prefix`)
- Test: `tests/index/test_title_keys.py`

**Interfaces — Produces:**
- `title_key(title)` applies `unicodedata.normalize("NFKC", …)` before the existing steps.
- `def title_tail_key(title: str) -> str | None`: `title_key` of the text after the first `:`, or None when that key is shorter than 20 characters or there is no colon.
- `papers.norm_tail TEXT` with index `papers_norm_tail`, filled for new and recomputed rows.
- `def strip_author_prefix(title: str) -> str` in `text.py`: removes a leading author list of the form `Name Name, Name Name, and Name Name. ` (comma-separated capitalised names ending in ". "). Returns the input unchanged when the rest is shorter than 15 characters.
- **Resolver fallback:** `_resolve_titles` and `resolve_key` try `norm_title = key` first, then `norm_tail = key`. A tail match must be unique; otherwise no match. Both apply `strip_author_prefix` to GROBID titles before keying.

- [ ] **Step 1: Write failing tests**
  - `test_nfkc_math_mu`: `title_key("Shinjuku: Preemptive Scheduling for 𝜇second-scale Tail Latency") == title_key("Shinjuku: Preemptive Scheduling for μsecond-scale Tail Latency")`.
  - `test_tail_key`: `title_tail_key("Eden: Developer-Friendly Application-Integrated Far Memory") == title_key("Developer-Friendly Application-Integrated far memory")`; `title_tail_key("M5: Short") is None`; `title_tail_key("No colon here") is None`.
  - `test_strip_author_prefix`: `"Dimitrios Skarlatos, Daniel Gruss, and Tianyin Xu. Programmable system call security with eBPF"` → `"Programmable system call security with eBPF"`; `"Paxos made simple"` is unchanged.
  - `test_resolve_titles_uses_tail`: fixture DB with index paper "Eden: Developer-Friendly Application-Integrated Far Memory" and a GROBID ref with `cited_text` "Developer-Friendly Application-Integrated far memory". After `resolve_refs`, the ref's `cited_paper` is that id. Two papers sharing the tail → no link.
  - `test_resolve_key_uses_tail_and_author_strip` (evaluation `resolve_key`).
  - `test_recompute_updates_tail`: a row with a stale `norm_tail` is fixed by `recompute_title_keys`.
- [ ] **Step 2: Run** `uv run pytest tests/index/test_title_keys.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** `ensure_schema` adds the column if missing (`ALTER TABLE`) and the index.
- [ ] **Step 4: Run** the tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(index): NFKC title keys, after-colon tail keys, author-prefix strip`.

### Task 2: `tier` column and the shared searchable predicate
**Files:**
- Modify: `src/citescout/index/db.py` (column `tier TEXT` plus index `papers_tier`; migration sets `tier = 'ccf'` where `main_track = 1`; `searchable_sql`)
- Modify: `src/citescout/index/search.py` (`_allowed_ids`, `LocalIndex(..., extra_tiers)`)
- Modify: `src/citescout/index/fts.py` (rebuild scope)
- Modify: `src/citescout/index/vectors.py` (`embed_papers` scope; parameter `extra_tiers`)
- Modify: `src/citescout/index/cli.py` (`stats` counts per tier)
- Modify: `src/citescout/config.py` (`IndexConfig.extra_tiers: list[str] = ["workshop", "preprint"]`, `AblationConfig.use_extra_tiers: bool = True`)
- Modify: `src/citescout/pipeline/run.py` (`build_deps` passes the effective tiers)
- Modify: `src/citescout/evaluation/runner.py` (presets `A6-ccfonly`, `B-agent-ccfonly` = `{"use_extra_tiers": False}`)
- Test: `tests/index/test_tiers.py`

**Interfaces — Produces:**
- `def searchable_sql(alias: str = "", extra_tiers: Sequence[str] = ()) -> tuple[str, list]`: the WHERE fragment and its arguments.
- `effective_tiers(settings) -> list[str]`: `settings.index.extra_tiers` if `settings.ablation.use_extra_tiers` else `[]`. Every searcher uses it.
- **FTS** holds every row that is searchable with all extra tiers. A query filters by the effective tiers through a join on `papers`, so `use_extra_tiers = False` needs no rebuild.
- **Vectors** are embedded for every row searchable with all tiers. The vector search masks rows outside the effective tiers, so `_allowed_ids` returns a mask whenever the effective tiers differ from all tiers.
- **Paper record:** `row_to_paper` sets `venue_kind` from `kind` (`workshop` / `preprint` pass through).

- [ ] **Step 1: Write failing tests**
  - `test_migration_sets_ccf_tier`.
  - `test_searchable_sql_variants`.
  - `test_no_extra_tiers_equals_old_scope`: the FTS hits, `_allowed_ids` and `embed_papers` selection with `[]` equal the old `main_track = 1` scope on a fixture holding ccf, workshop, preprint and co-located rows.
  - `test_preprint_found_only_when_enabled`: hybrid search for a preprint-only phrase finds it with defaults, not with `use_extra_tiers = False`.
  - `test_colocated_workshop_never_searchable`.
  - `test_ccfonly_presets`.
- [ ] **Step 2: Run.** Expected: FAIL. **Step 3: Implement.** **Step 4: Run** the suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(index): tier column; workshop/preprint tiers searchable behind a switch`.

### Task 3: PACM venues and the workshop tier in the DBLP import
**Files:**
- Modify: `src/citescout/data/ccf.csv` (PACM rows)
- Create: `src/citescout/data/workshops.csv` (same columns as `ccf.csv`, `tier` empty, `kind` `workshop`, `area` `arch` / `network` per venue)
- Modify: `src/citescout/index/build.py` (`load_venues` accepts the workshops CSV; PACMPL split by `<number>`; workshop rows get `main_track = 0`, `tier = 'workshop'`; CCF main-track rows get `tier = 'ccf'`; stale deletion skips `tier = 'preprint'`)
- Modify: `src/citescout/index/cli.py` (`build` includes `workshops.csv`)
- Test: `tests/index/test_build_pacm_workshops.py` (small DBLP XML fixture in `tests/fixtures/`)

**Interfaces — Produces:**
- `def pacmpl_venue(number: str | None) -> dict | None`: the venue row (abbr, tier, kind, area) for a PACMPL issue number, matched case-insensitively. Unknown numbers return None, and the record is kept as the existing "PACM PL" C journal row.
- PACM rows use the conference abbreviation as `venue_abbr`: `SIGMOD`, `FSE`, `SIGMETRICS`, `CoNEXT`, `PLDI`, `POPL`, `OOPSLA`, `ICFP`.
- **Areas:** SIGMOD `db`, FSE `se`, SIGMETRICS `arch`, CoNEXT `network`. Tiers are copied from the existing `conf/` rows in `ccf.csv`.
- [ ] **Step 1: Write failing tests** with a fixture XML holding:
  - one `journals/pacmmod` article;
  - pacmpl articles with numbers PLDI, OOPSLA2, ICFP and "XYZ";
  - one `conf/hotos` and one `conf/ebpf` inproceedings;
  - one non-listed venue.

  Tests:
  - `test_pacmmod_is_sigmod_tier_a_main_track`;
  - `test_pacmpl_split_by_number` (PLDI→A, OOPSLA2→OOPSLA A, ICFP→B, XYZ→PACM PL C);
  - `test_workshop_rows_tier_workshop_not_main_track`;
  - `test_unlisted_venue_skipped`;
  - `test_rebuild_keeps_preprint_rows` (insert an `arxiv:` row with tier preprint, rebuild, the row is still there).
- [ ] **Step 2: Run.** Expected: FAIL. **Step 3: Implement.** **Step 4: Run** the suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(index): PACM-format CCF venues and systems workshops from DBLP`.

### Task 4: OpenAlex enrichment scope for the new rows
**Files:**
- Modify: `src/citescout/index/enrich_openalex.py` (selection uses `searchable_sql(extra_tiers=["workshop"])` instead of `main_track = 1`; `tiers` / `areas` filters unchanged)
- Modify: `src/citescout/index/cli.py` (`enrich-openalex --venues` option, repeatable, filters `venue_abbr`)
- Test: `tests/index/test_enrich_openalex.py` (add cases)

**Interfaces — Produces:** `enrich_openalex(db, fetch, tiers, areas, *, venues: list[str] | None = None, limit=0, workers=4)`. Workshop rows with a DOI are enriched; preprint rows never are (they already have abstracts).
- [ ] **Step 1: Write failing tests**
  - `test_enrich_includes_workshop_rows`;
  - `test_enrich_skips_preprints`;
  - `test_enrich_venues_filter`.
- [ ] **Step 2: Run.** Expected: FAIL. **Step 3: Implement.** **Step 4: Run** the suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(index): OpenAlex enrichment covers workshop rows; --venues filter`.

### Task 5: `index import-arxiv`
**Files:**
- Create: `src/citescout/index/arxiv_import.py`
- Modify: `src/citescout/index/cli.py` (command `import-arxiv --parts data/arxiv [--limit N]`)
- Test: `tests/index/test_arxiv_import.py` (fixture `part_00000.jsonl.gz` written in `tmp_path`)

**Interfaces — Produces:**
- `@dataclass ImportStats(read: int, inserted: int, dup_arxiv: int, dup_doi: int, dup_title: int, skipped_bad: int)`.
- `def import_arxiv(db, parts_dir: Path, *, limit: int = 0, batch: int = 5000) -> ImportStats`.
- **Record format:** `{"arxiv","title","abstract","authors","doi","journal_ref","created"}`. `authors` may be a list or its `str()` repr; `doi` may be the string "None".
- **Validation:** records without a title or abstract count as `skipped_bad`.
- **Commits:** one per batch.
- **Idempotent:** an existing `arxiv:<id>` key is skipped without counting as a duplicate.
- [ ] **Step 1: Write failing tests**
  - `test_import_inserts_preprint_row_fields` (all Global Constraints fields, including the `10.48550/arxiv.<id>` DOI);
  - `test_import_skips_and_tags_duplicates` (by arXiv id → the existing row keeps its data, gains `arxiv_id`; by DOI; by title key);
  - `test_import_parses_str_author_list_and_none_doi`;
  - `test_import_arxiv_idempotent`;
  - `test_import_respects_limit`.
- [ ] **Step 2: Run.** Expected: FAIL. **Step 3: Implement.** Stream the gz parts, pre-load the existing arxiv-id / DOI / title-key sets from SQL once, and insert with `executemany`. **Step 4: Run** the suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(index): import deduplicated arXiv CS papers as the preprint tier`.

### Task 6: Evaluation safety for the new tiers
**Files:**
- Modify: `src/citescout/agent/tools.py` (`Toolbox` exclusion checks `paper.arxiv_id` against `exclude_keys` entries `arxiv:<id>`, besides DOIs and title keys)
- Modify: `src/citescout/evaluation/sentences.py` (the `exclude_keys` of new items also hold `arxiv:<id>` when the source has one)
- Test: `tests/test_eval_tiers.py`

**Interfaces — Produces:** `exclude_keys` entries of the form `arxiv:<id>` are honoured by every tool. `published_before` applies to preprint rows through `pub_date`. The existing `SearchFilters` path already does this; it is checked here, not changed.
- [ ] **Step 1: Write failing tests**
  - `test_preprint_twin_excluded_by_title_key`: fixture with a ccf source paper and a preprint row of the same title; `exclude_keys` holds its title key; `search_index` and `suggest_papers` never return it.
  - `test_preprint_excluded_by_arxiv_key`.
  - `test_preprint_after_cutoff_filtered`.
- [ ] **Step 2: Run.** Expected: FAIL (the arxiv-key case at least). **Step 3: Implement.** **Step 4: Run** the suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(eval): arXiv-id exclusions; preprint tier respects cutoffs`.

### Task 7: Build, enrich, embed and measure (controller, not a subagent)
- [ ] **Backup:** copy `data/index/papers.sqlite` to `data/index/papers.pre-tiers.sqlite`. Disk check first; this needs about 6 GB, with 328 GB free.
- [ ] **Import and link:** `index build`, then `index recompute-title-keys`, then `index import-arxiv --parts data/arxiv`, then `index enrich-openalex --venues SIGMOD FSE SIGMETRICS CoNEXT PLDI POPL OOPSLA ICFP` plus the workshop venues, then `index resolve`, `index graph`, `index fts`. Record the counts.
- [ ] **Vectors:** start `emb_server` on GPU 1 (`CUDA_VISIBLE_DEVICES=1`) with the tunnel on port 8090. Run `index embed` (new CCF rows first, then workshop, then preprint) in the background. Set `use_vectors = true` in the local config once the CCF rows are embedded.
- [ ] **Truth and measurement:** re-resolve the truth of `data/eval/curated_sosp26.jsonl` with the new rules into `curated_sosp26_v2.jsonl` and report how many references became findable. Re-run `A6-pipeline, A6-ccfonly, B-agent, B-agent-ccfonly` on 21 sentences (about $1). Write `docs/superpowers/decisions/2026-12-xx-data-coverage-results.md`.
