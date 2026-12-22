# Phase 4b: Working Suggestions, Leak-Proof Citation Counts, Fewer Scan False Alarms (Implementation Plan)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make verified LLM suggestions reach the judge and ranking. Replace the disabled citation signals under an evaluation cutoff with counts as of the cutoff. Trace the suggestion funnel in evaluation runs. Remove the scan and verify false alarms found on Llumnix.

**Architecture:**
- **Pipeline:** the shared tail (`pipeline/local.py: shared_tail`, used by pipeline and agent) gets a protected "suggested" lane and cutoff-dated in-field counts from the refs graph.
- **Shared resolver:** a new `citescout.resolve` holds the one reference resolver (index DOI → index title → DBLP/arXiv title table → Crossref DOI → Crossref title). `scan` and the MCP `verify_reference` both use it.
- **Scan inputs and report:** `scan` learns non-paper entries, `\bibliography` discovery, self-exclusion, existing-key mapping, a per-key summary and real `file:line` positions.

**Tech Stack:** Python ≥ 3.11, SQLite, pydantic, typer; no new dependencies.

**Spec:** the measured diagnosis and carry-over list are the authority:
- `docs/superpowers/decisions/2026-12-13-suggest-results.md` (diagnosis 1–2, false alarms c–f);
- `docs/superpowers/decisions/2026-12-13-phase4-rulings.md` ("Carried to Phase 4b");
- background: `docs/superpowers/specs/2026-12-13-phase4-suggest-scan-mcp-design.md`.

## Global Constraints
- **Only verified records reach the user:** existence gate, evidence check and exclusions are unchanged for suggested candidates.
- **No look-ahead under an evaluation cutoff:** nothing published on or after `published_before`, and nothing citing from the evaluated paper or its twins (the `exclude` nodes), may influence any count.
- **Suggested candidates judged per claim:** at most `MAX_SUGGEST_JUDGED = 10` beyond the rerank selection.
- **`AblationConfig.use_suggest` stays `False`** in code. Task 9 decides from measurement whether to flip it, and records a ruling.
- **Resolver failures:** a failed lookup is never `not_found`; it is `unverified`. A fuzzy (non-exact) title-only match is `unverified`, with the closest record named, never `metadata_mismatch`.
- **Tests offline** (fakes, tiny SQLite fixtures). `uv run pytest -q` and `uv run ruff check src tests && uv run ruff format --check src tests` must be clean. No GPU, no network, no API keys in tests. Never `git stash`.
- **Existing behaviour unchanged unless a task says so:** all 885 existing tests stay green, except where a task names the test whose expectation it deliberately changes.

## Review Focus
1. **A suggested paper also found by search:** it must be judged once, not twice. Task 1 test `test_suggested_duplicate_of_search_hit_judged_once`.
2. **A candidate cited only by the evaluated paper's twins, or only after the cutoff:** its count must be 0. Task 2 test `test_in_field_before_ignores_twins_and_later_citers`.
3. **A `@misc` entry with an arXiv `eprint` or a DOI:** it is a paper and must still be checked. Task 5 test `test_misc_with_eprint_or_doi_is_checked`.
4. **`\bibliography{refs}` where `refs.bib` sits in a subfolder, or is missing:** use the subfolder file, or warn and fall back. Task 6 tests `test_bibliography_in_subfolder` and `test_bibliography_missing_falls_back`.
5. **An `\input` in the middle of a line, nested inputs, `%` comments:** reported `file:line` must point at the real source line. Task 8 test `test_file_line_map_nested_and_midline`.

---

### Task 1: Suggested candidates survive the board and are always judged
**Files:**
- Modify: `src/citescout/agent/tools.py` (`CandidateBoard._keep_score`)
- Modify: `src/citescout/pipeline/local.py` (`shared_tail`, new `suggested_extra`)
- Modify: `src/citescout/models.py` (`SuggestFunnel`, `ClaimTrace.suggest_funnel`)
- Modify: `src/citescout/trace.py` (render the funnel)
- Test: `tests/test_suggest_funnel.py`

**Interfaces:**
- Produces:
  - `MAX_SUGGEST_JUDGED = 10` in `pipeline/local.py`.
  - `def suggested_extra(board: CandidateBoard, selected: list[Candidate], limit: int = MAX_SUGGEST_JUDGED) -> list[Candidate]`: board candidates with `"suggest" in found_by` whose node and paper key are not in `selected`, in board insertion order, at most `limit`.
  - `class SuggestFunnel(BaseModel)` in `models.py`, fields:
    - `matched: int = 0` (suggested candidates on the board after search);
    - `judged: int = 0`;
    - `accepted: int = 0` (verdict != "no");
    - `recommended: int = 0`;
    - `recommended_nodes: list[str] = []`.
  - `ClaimTrace.suggest_funnel: SuggestFunnel | None = None` (None when no candidate came from suggest).

- [ ] **Step 1: Write failing tests**
  - `test_board_never_evicts_suggested_first`: `CandidateBoard(3)`; add one candidate with `found_by={"suggest"}`, hybrid 0.0, via "suggest"; then add 5 search candidates with hybrid 0.1–0.5. The suggested node is still on the board, and `len(board) == 3`.
  - `test_shared_tail_judges_suggested_outside_rerank_top`: settings `reranker.max_candidates = 2`, fake reranker scoring suggested papers 0.0 and others 0.9; 4 search candidates and 2 suggested ones on the board. The fake judge receives both suggested papers. `trace.suggest_funnel.judged == 2`.
  - `test_suggested_duplicate_of_search_hit_judged_once`: a paper on the board with `found_by={"search","suggest"}` that is also in the rerank top. The judge sees it once, and `funnel.judged == 1`.
  - `test_funnel_counts_recommended`: one suggested candidate judged "supports" passes the (faked) existence gate. Expect `recommended == 1` and `recommended_nodes == [node]`.
  - `test_no_funnel_without_suggestions`: `trace.suggest_funnel is None`.
- [ ] **Step 2: Run** `uv run pytest tests/test_suggest_funnel.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement**
  - **Board:** `_keep_score` returns `(is_suggested, protected, score)`, so suggested candidates are evicted only after every other candidate.
  - **Shared tail:** after `rerank_top`, call `extra = suggested_extra(board, selected)`. Rerank `extra` (unscored ones) with `_rerank`, append it to `selected`, then judge. `one_per_key` already dedupes keys.
  - **Funnel:** fill it from `board`, `judged` and `recs`. A recommendation counts when its candidate node was suggested.
  - **Trace rendering:** one line, `suggest funnel: matched M → judged J → accepted A → recommended R`.
- [ ] **Step 4: Run** the new tests, then the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(pipeline): suggested candidates are protected on the board and always judged`.

### Task 2: Citation counts as of the cutoff
**Files:**
- Modify: `src/citescout/index/graph.py` (`in_field_before`, module docstring)
- Modify: `src/citescout/index/search.py` (`LocalIndex.in_field_before`)
- Modify: `src/citescout/pipeline/rank.py` (`cutoff_weights`)
- Modify: `src/citescout/pipeline/local.py` (`shared_tail` uses it; docstring)
- Test: `tests/index/test_in_field_before.py`, `tests/test_rank_cutoff.py`

**Interfaces:**
- Consumes: `Toolbox.exclude` (index nodes of the evaluated paper and its twins).
- Produces:
  - `def in_field_before(db, nodes: list[str], published_before: date, exclude: Iterable[str]) -> dict[str, int]`. For each `p:<id>` node, count the distinct citing index papers through `refs.cited_paper`; for each `x:<openalex>` node, through `refs.cited_openalex`. Citing papers must:
    - be main-track and not non-paper (`_CITING_OK`);
    - be published before the cutoff (`_published_before("c")`: `pub_date` if set, else `year <`);
    - have a citing node (`'p:' || c.id`) not in `exclude`.

    Every requested node is a key; missing ones map to 0.
  - `LocalIndex.in_field_before(nodes, published_before, exclude) -> dict[str, int]`, taken under the lock.
  - `CUTOFF_COUNTS_NOTE = "citations counted as of the cutoff"` in `rank.py`; it replaces both `CITATIONS_CUTOFF_NOTE` and `IN_FIELD_CUTOFF_NOTE`. Keep both old names as aliases of the new string, so imports do not break.
  - `cutoff_weights(weights, trace)` returns weights with `in_field = weights.in_field + weights.citations` and `citations = 0.0`, and appends `CUTOFF_COUNTS_NOTE` once.
- [ ] **Step 1: Write failing tests** with a tiny fixture DB, built via `ensure_schema` plus inserts. Paper A (id 1) is cited by:
  - B (`pub_date` 2018-05-01);
  - C (2022-01-01);
  - D (2017, a twin of the evaluated paper);
  - E (2016, `main_track = 0`).

  External work X is cited by B and C.
  - `test_in_field_before_counts_only_earlier_citers`: cutoff 2020-01-01, exclude `{}`. Expect `{"p:1": 2, "x:X": 1}` (B and D count; C is later; E is not main-track).
  - `test_in_field_before_ignores_twins_and_later_citers`: exclude `{"p:<D>"}`. Expect `p:1 == 1`.
  - `test_in_field_before_unknown_node_is_zero`.
  - `test_cutoff_weights_moves_citation_weight_to_in_field`: `RankingWeights(citations=0.2, in_field=0.25)` gives `citations == 0.0` and `in_field == 0.45`. The note is appended once over two calls.
  - `test_shared_tail_uses_cutoff_counts`: with `published_before` set and a fake index whose `in_field_before` returns `{"p:1": 50, "p:2": 0}`, two equally relevant "supports" papers rank `p:1` first. `trace.notes` contains `CUTOFF_COUNTS_NOTE`. The fake index's `scores()` (today's counts) is never called.
- [ ] **Step 2: Run** the tests. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - **Query:** one SQL statement per node kind, with `GROUP BY` over the requested nodes passed as `json_each`.
  - **Shared tail:** with `published_before` set and `use_graph` on, take `in_field = idx.in_field_before([c.node for c, _ in judged], published_before, toolbox.exclude if toolbox else ())`; otherwise behave as today.
  - **Docstrings:** update the `graph.py` module docstring and the `shared_tail` evaluation-rule paragraph.
  - **Existing tests:** update the ones that assert the old notes or `citations == 0` under a cutoff, and name them in the report.
- [ ] **Step 4: Run** the tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(rank): in-field citations counted as of the evaluation cutoff`.

### Task 3: Suggest funnel in evaluation runs and the report
**Files:**
- Modify: `src/citescout/evaluation/runner.py` (`ResultRow.suggest`)
- Modify: `src/citescout/evaluation/report.py` (funnel table)
- Test: `tests/test_eval_suggest_report.py`

**Interfaces:**
- Consumes: `ClaimTrace.suggest`, `ClaimTrace.suggest_funnel` (Task 1).
- Produces:
  - `ResultRow.suggest: dict | None = None`, holding `{"proposed","matched_index","dropped","unverified","on_board","judged","accepted","recommended","recommended_hits"}`. `recommended_hits` is the number of `recommended_nodes` that are in `hits`, i.e. author citations. Rows written before this field load unchanged.
  - Report section `## Suggestion funnel`: one row per config that has any non-null `suggest`, split `all / seen / held-out`, sums of each field per split.
- [ ] **Step 1: Write failing tests**
  - `test_runner_records_suggest_funnel`: fake find returns a trace with stats (10, 8, 2, 0) and a funnel (8, 6, 3, 2, nodes [n1, n2]), and n1 is a hit. Expect `row.suggest["recommended_hits"] == 1`.
  - `test_report_suggest_funnel_by_split`: two rows (seen, held-out) produce the table with per-split sums. A config with only `None` gets no row.
  - `test_old_rows_without_suggest_load`.
- [ ] **Step 2: Run.** Expected: FAIL. **Step 3: Implement.** **Step 4: Run** the suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(eval): suggestion funnel recorded per item and reported by split`.

### Task 4: One shared reference resolver
**Files:**
- Create: `src/citescout/resolve.py`
- Modify: `src/citescout/index/match.py` (move `titles_candidates` here from `evaluation/fabrication.py`; fabrication imports it)
- Modify: `src/citescout/pipeline/run.py` (`Deps.titles`; `build_deps` opens `settings.eval.titles_path` read-only when the file exists)
- Modify: `src/citescout/scan.py` (`_resolve` / `_audit_key` use the resolver)
- Modify: `src/citescout/mcp_server.py` (`verify_reference_tool` uses the resolver)
- Modify: `src/citescout/index/db.py` (`ensure_schema` adds `CREATE INDEX IF NOT EXISTS external_works_doi ON external_works(doi)`)
- Test: `tests/test_resolve.py`, plus updates to scan and MCP tests

**Interfaces:**
- Produces:
  - `class TitleTable` in `index/match.py`: wraps the `open_titles` connection with a `threading.Lock`. Method `candidates(title) -> list[IndexCand]`, with `node=None` and `doi=None`.
  - `Deps.titles: TitleTable | None = None`.
  - `class Resolution(BaseModel)`, fields:
    - `status: Literal["found","doi_mismatch","unverified","not_found"]`;
    - `paper: Paper | None`;
    - `via: Literal["index_doi","index_title","titles","crossref_doi","crossref_title"] | None`;
    - `closest: Paper | None = None`;
    - `exact_title: bool = False`;
    - `notes: list[str] = []`.
  - `async def resolve_reference(title: str, doi: str, year: int | None, authors: list[str], deps: Deps) -> Resolution`. Order and rules:
    1. **Index DOI** (`by_doi`). If a title is given and `match_titles` is None, return `doi_mismatch`.
    2. **Index title** (`match_title`). `"unverified"` keeps going, remembering the closest record.
    3. **Title table** (`deps.titles`). Apply `Judge` from `index/match.py` to its candidates, with the same short-title and year rules. A match gives `Paper(title, year, authors=[surname], source="titles")`.
    4. **Crossref DOI.**
    5. **Crossref title,** with `Judge`.

    Any lookup that raises `SourceError` or `TimeoutError` marks the result failed. With no match, a failure gives `unverified` ("lookup failed: <source>"), otherwise `not_found`. A title-only match that is fuzzy and not exact gives `unverified` with `closest` set and the note `closest record: <title> (<year>)`. `exact_title` is True only when `match_titles(...) == "exact"`.
  - **Scan:** `metadata_mismatch` is raised only for `found` with `exact_title` True, or for `doi_mismatch`. A `found` with a fuzzy title becomes `unverified` with the closest-record note.
  - **MCP:** `verify_reference` maps `found`→`exists`, `doi_mismatch`→`mismatch`, `unverified`→`unverified`, `not_found`→`not_found`. Output keys are unchanged.
- [ ] **Step 1: Write failing tests**
  - `test_resolve_order_index_doi_first`;
  - `test_resolve_titles_table_finds_arxiv_only_paper` (index and Crossref empty, title table has it → `found` via `titles`);
  - `test_resolve_fuzzy_title_is_unverified_with_closest` ("Triton Inference Server" vs a different longer title);
  - `test_resolve_crossref_failure_is_unverified`;
  - `test_resolve_doi_points_elsewhere`;
  - `test_scan_fuzzy_match_not_metadata_mismatch`;
  - `test_mcp_verify_uses_titles_table`;
  - `test_ensure_schema_creates_external_works_doi_index`.
- [ ] **Step 2: Run.** Expected: FAIL. **Step 3: Implement.** Remove the duplicated resolution code from `scan.py` and `mcp_server.py`. **Step 4: Run** the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `refactor: one reference resolver for scan and verify (adds DBLP/arXiv title table)`.

### Task 5: Non-paper .bib entries are not checked as papers
**Files:**
- Modify: `src/citescout/evaluation/latex.py` (`parse_bib` keeps `"type"`, `"url"`, `"howpublished"`)
- Modify: `src/citescout/scan.py` (status `not_a_paper`, `is_non_paper`)
- Modify: `src/citescout/scan_report.py`
- Test: `tests/test_scan_nonpaper.py`

**Interfaces:**
- Produces:
  - `parse_bib` entries gain `"type"` (lowercase entry type), `"url"` and `"howpublished"` (`""` if absent). Existing keys are unchanged.
  - `def is_non_paper(entry: dict) -> bool`. True when `type` is in `{"misc","online","software","manual","electronic","www","webpage"}` and the entry has no `doi`, no `eprint` and no `venue`, or when `howpublished` or `url` is the only locator and the title contains none of the words `paper`, `proceedings` or `journal`. False for `.bbl`-only entries, which have no type.
  - `Status` gains `"not_a_paper"`. `_audit_key` returns it without any lookup. The report shows `➖ not a paper (website/software); not checked`; it is not counted as flagged, and gets its own count in the header.
- [ ] **Step 1: Write failing tests**
  - `test_misc_software_entry_not_checked` (`@misc{fastertransformer, title={FasterTransformer}, howpublished={\url{https://github.com/...}}}`): status `not_a_paper`, the fake resolver is never called.
  - `test_misc_with_eprint_or_doi_is_checked`.
  - `test_article_is_never_non_paper`.
  - `test_report_counts_not_a_paper_separately`.
- [ ] **Step 2: Run.** Expected: FAIL. **Step 3: Implement.** **Step 4: Run** the suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(scan): website and software .bib entries are reported as not papers, not as missing`.

### Task 6: Which .bib files a paper uses, and a bounded project walk
**Files:**
- Modify: `src/citescout/evaluation/latex.py` (`bib_resources`)
- Modify: `src/citescout/scan.py` (`_entries`, `plan_scan`)
- Modify: `src/citescout/cli.py` (`_read_project`)
- Test: `tests/test_scan_bibfiles.py`, plus updates to CLI tests

**Interfaces:**
- Produces:
  - `def bib_resources(tex: str) -> list[str]`: names from `\bibliography{a, b}` (".bib" appended if missing) and `\addbibresource[...]{x.bib}`, in order, deduplicated.
  - `def _entries(files: dict[str, str], main: str, notes: list[str]) -> dict[str, dict]`. Resolve each named resource:
    - first relative to `main`'s directory;
    - then as a project path;
    - then by unique basename anywhere in `files`.

    If at least one resolves, use only those `.bib` files plus the `.bbl` whose stem equals `main`'s stem; resources that don't resolve add the note `bibliography <name> not found`. If none is named, or none resolves, use every `.bib` as today, with the note `no \bibliography found; using all .bib files` when none is named. Files under `__extra__/` (from `--bib`) are applied last, so their keys win.
  - `_read_project` stops reading after `MAX_PROJECT_FILES = 2000` matching files, and does not descend more than `MAX_PROJECT_DEPTH = 8` directory levels below the root. Each limit warns once (`stopped after 2000 files`, `skipping directories deeper than 8 levels`).
- [ ] **Step 1: Write failing tests**
  - `test_bibliography_picks_named_file` (two .bib files, only `refs.bib` named, so keys from the other are unresolved);
  - `test_bibliography_in_subfolder`;
  - `test_bibliography_missing_falls_back` (note present, all .bib used);
  - `test_addbibresource`;
  - `test_extra_bib_overrides_project_key`;
  - `test_read_project_file_and_depth_limits` (with the constants monkeypatched small).
- [ ] **Step 2: Run.** Expected: FAIL. **Step 3: Implement.** **Step 4: Run** the suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(scan): use the .bib files the paper names; bounded project walk`.

### Task 7: Never suggest the scanned paper; reuse existing keys
**Files:**
- Modify: `src/citescout/evaluation/latex.py` (`document_title`)
- Modify: `src/citescout/scan.py` (`ScanPlan.exclude`, `exclude_keys`, `self_title`; `_search` passes them; `ScanItem.bib_keys`)
- Modify: `src/citescout/scan_report.py`
- Test: `tests/test_scan_self_and_keys.py`

**Interfaces:**
- Produces:
  - `def document_title(tex: str) -> str | None`: the plain text of the first `\title[...]{...}` (balanced braces, `\\` line breaks become spaces), or None.
  - `ScanPlan.self_title: str | None`, `ScanPlan.exclude: frozenset[str]`, `ScanPlan.exclude_keys: frozenset[str]`. `plan_scan` fills `exclude_keys` with `title_key(self_title)`. With an index, it also adds the `match_title` node to `exclude` and the matched DOI to `exclude_keys` (index only, no network), plus the note `excluding the scanned paper from suggestions: <title>`.
  - `_search` passes `exclude=` and `exclude_keys=` to `find_one`.
  - `ScanItem.bib_keys: dict[str, str] = {}`: suggested `paper.key` → existing .bib key. It is set when an entry's DOI equals the paper's DOI (case-insensitive), or `match_titles(entry.title, paper.title) == "exact"`. This is local only.
  - **Report:** such suggestions print `\cite{<bib key>}` plus "(already in your .bib)", and are left out of the BibTeX appendix.
- [ ] **Step 1: Write failing tests**
  - `test_document_title_parsing` (with `\title[short]{Long \\ Title}`);
  - `test_scan_excludes_own_paper` (fake `find_one` records the `exclude_keys` it got, which contain the title key);
  - `test_suggestion_mapped_to_existing_key_by_doi`;
  - `test_suggestion_mapped_by_exact_title`;
  - `test_mapped_suggestion_not_in_bibtex_appendix`.
- [ ] **Step 2: Run.** Expected: FAIL. **Step 3: Implement.** **Step 4: Run** the suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(scan): exclude the scanned paper and reuse existing .bib keys in suggestions`.

### Task 8: Per-key summary and real `file:line` positions
**Files:**
- Modify: `src/citescout/evaluation/latex.py` (`flatten_map`; `flatten` stays as a wrapper)
- Modify: `src/citescout/scan.py` (`ScanItem.file`; `plan_scan` maps lines)
- Modify: `src/citescout/scan_report.py` (per-key section, header counts by unique key, `file:line`, JSON `keys`)
- Test: `tests/test_scan_lines_keys.py`

**Interfaces:**
- Produces:
  - `def flatten_map(files: dict[str, str], main: str) -> tuple[str, list[tuple[str, int]]]`: the flattened text, plus for each of its lines (index 0 = line 1) the (source file, 1-based source line). Text after an `\input{}` on the same line maps to the parent line. `flatten(files, main) == flatten_map(files, main)[0]` for every existing test input.
  - `ScanItem.file: str = ""`; `ScanItem.line` becomes the source-file line.
  - **Markdown report:**
    - **Header:** "Citations checked: N uses of K keys (E exist, F flagged, P not papers)", counted by unique key.
    - **New section `## Citations by key`**, before the per-section listing, flagged keys first: key | status | uses | where (up to 5 `file:line`, then "+n more"). Support counts no/partial per key.
    - **Locations:** sentences are shown as `**file:line:**`.
    - **Removed:** the "Line numbers refer to the flattened document" note.
  - **JSON report:** `to_json` adds `"keys": [{"key","status","uses","where","support"}]`.
- [ ] **Step 1: Write failing tests**
  - `test_file_line_map_nested_and_midline`: main has `Intro.\n\input{sec/a}\nEnd.`, `sec/a.tex` has two lines and an `\input{sec/b}` mid-line. A sentence from `b.tex` line 2 reports `sec/b.tex:2`.
  - `test_flatten_unchanged` (every LaTeX fixture already used in `tests/` gives identical text).
  - `test_report_summary_by_unique_key` (one key cited 3 times counts once in the header and shows `uses 3`).
  - `test_json_has_keys_section`.
- [ ] **Step 2: Run.** Expected: FAIL. **Step 3: Implement.** **Step 4: Run** the suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(scan): per-key summary and source file:line positions`.

### Task 9: Re-measure (controller, not a subagent)
- [ ] Re-run `citescout eval run` on `data/eval/curated_sosp26.jsonl` with configs `A6-nosuggest,A7-suggest,B-agent-nosuggest,B-agent-suggest`, output `data/eval/run-sosp26-4b`, vectors off (GPU released). Budget about $0.6.
- [ ] Re-run `citescout scan` on the Llumnix source with `--max-claims 5 --max-audit 30`. Budget about $0.06. Compare the false-alarm classes c–f with `data/eval/scan-llumnix-osdi24.md`.
- [ ] Write `docs/superpowers/decisions/2026-12-14-phase4b-results.md`: the table against 2026-12-13, the funnel by split, scan before/after, and a ruling on the `use_suggest` default (flip to True only if A7 ≥ A6 and B-suggest ≥ B on R@10, with no MRR drop beyond 0.03). Commit.
