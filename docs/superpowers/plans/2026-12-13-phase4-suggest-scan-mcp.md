# Phase 4 — Verified LLM Suggestions, Query Instruction, `scan`, MCP — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a verified LLM-suggestion retrieval source, the Qwen3 query instruction, a whole-paper `citescout scan`, and an MCP server.

**Architecture:** The title matcher moves from the evaluation package into `citescout.index.match`; a new `suggest_papers` Toolbox tool asks DeepSeek for papers and admits only index matches as candidates (same filters/exclusions as every tool); the pipeline and agent use it; embeddings get a separate query model name; `citescout.scan` reuses the LaTeX extractor, claim detector, per-claim pipeline and judge; `citescout.mcp_server` wraps the engine as MCP tools.

**Tech Stack:** Python ≥ 3.11, typer, pydantic, httpx, SQLite; DeepSeek via the existing `LLM`; new optional dependency `mcp` (extra `mcp`).

**Spec:** `docs/superpowers/specs/2026-12-13-phase4-suggest-scan-mcp-design.md`

## Global Constraints
- Only verified index records (papers or external works) can be recommended; suggestions that do not match are dropped and counted, never shown.
- Evaluation filters (`published_before`, `exclude`, `exclude_keys`) apply to `suggest_papers` exactly as to the other tools (candidates enter through `Toolbox._run` / `_candidates`).
- Suggest k = 10 proposals per claim; matching rules identical to the evaluation's (`citescout.evaluation.fabrication` today): exact key, article variants, prefix/suffix ≥ 20 chars, pre-colon head ≥ 20 chars, ratio ≥ 0.9; exact key no year check, fuzzy ±2 years; short titles (< 15 key chars or < 3 words) need year+author corroboration.
- `AblationConfig.use_suggest` defaults to True; evaluation presets A1–A5 keep it False (cumulative ablation unchanged); new presets `A6-nosuggest` and `B-agent-nosuggest`.
- Query embeddings use `embedding.query_model` when set, documents use `embedding.model`; the vector manifest is checked against `embedding.model`.
- `scan` prints the planned number of LLM claims before running and respects `--max-claims` (default 50) and `max_paid_claims`.
- MCP server: stdio transport; `mcp` is an optional extra; importing `citescout.cli` must not require it.
- Tests offline (fakes); `uv run pytest -q` and `uv run ruff check src tests && uv run ruff format --check src tests` clean. No GPU, no network in tests.

## Review Focus
1. A suggestion matching the evaluated paper or a post-cutoff paper must be dropped (leak) → Task 2 test `test_suggest_respects_exclusions_and_cutoff`.
2. LLM output with junk/duplicate titles or invalid JSON must not crash the claim (suggest degrades, pipeline continues) → Task 2 test `test_suggest_llm_failure_degrades`.
3. LaTeX with no cites at all, or cites whose keys are missing from the .bib → scan reports "unresolved key" instead of crashing → Task 5 test `test_audit_missing_bib_key`.
4. A huge paper (hundreds of sentences) must not silently spend: scan stops at `--max-claims` and says how many were skipped → Task 6 test `test_scan_respects_max_claims`.
5. MCP tool errors (no index, LLM down) return a JSON error object, not a crashed server → Task 7 test `test_mcp_tool_error_is_json`.

---

### Task 1: Shared title matcher `citescout.index.match`
**Files:** Create `src/citescout/index/match.py`; Modify `src/citescout/evaluation/fabrication.py` (import from match, no behaviour change); Test `tests/index/test_match.py`.
**Interfaces — Produces:** `title_variants(title) -> tuple[str, list[str]]`, `match_titles(a_key, b_key) -> Literal["exact","fuzzy"] | None`, `year_ok(x, y) -> bool`, `is_short(title) -> bool`, `index_candidates(db, title, *, ext=None) -> list[IndexCand]` where `IndexCand` has `node, title, year, authors, doi`; `best_index_match(db, title, year, authors, *, ext=None) -> IndexCand | None | Literal["unverified"]` (applies year/short-title rules; "unverified" for short uncorroborated titles).
- [ ] Step 1: tests — the existing fabrication tests still pass unchanged; new direct tests: exact, article variant, prefix ≥ 20, pre-colon head, ratio, fuzzy year ±2 rejection at 3, short title "Paxos" without year → "unverified", with year+author → match.
- [ ] Step 2: run → FAIL (module missing). Step 3: move the code (fabrication keeps thin wrappers / imports). Step 4: full suite PASS. Step 5: commit `refactor(index): shared title matcher used by evaluation and suggestions`.

### Task 2: `suggest_papers` tool
**Files:** Create `src/citescout/pipeline/suggest.py`; Modify `src/citescout/agent/tools.py` (method `Toolbox.suggest_papers`), `src/citescout/config.py` (`AblationConfig.use_suggest: bool = True`); Test `tests/test_suggest.py`.
**Interfaces — Produces:** `class SuggestStats(BaseModel)`: `proposed, matched, dropped, unverified: int`; `async def propose(claim_text: str, analysis: ClaimAnalysis | None, llm: LLM, k: int = 10) -> list[Proposed]` (prompt includes the topic/synonyms when present); `Toolbox.suggest_papers(claim_text, analysis, llm, k=10) -> ToolResult` with `ToolResult.note` = stats JSON and candidates `found_by={"suggest"}`; disabled (returns empty, no LLM call) when `ablation.use_suggest` is False or there is no index.
- [ ] Step 1: tests (FakeLLM, `tiny_index`):
```python
async def test_suggest_admits_only_index_matches(): ...  # 3 proposals: 1 exact index title, 1 fuzzy, 1 invented -> 2 candidates, stats dropped=1
async def test_suggest_respects_exclusions_and_cutoff(): ...  # matching the excluded node / a post-cutoff paper -> dropped
async def test_suggest_llm_failure_degrades(): ...  # LLMOutputError -> empty result, "suggest" in degraded, no raise
async def test_suggest_disabled_by_ablation(): ...  # use_suggest False -> no LLM call
```
- [ ] Step 2: FAIL. Step 3: implement via `best_index_match` → nodes → `self._candidates(nodes)` inside `self._run("suggest_papers", ...)` so filters/exclusions/board apply. Step 4: PASS. Step 5: commit `feat: suggest_papers tool — LLM proposals verified against the index`.

### Task 3: Use `suggest` in the pipeline and the agent; presets
**Files:** Modify `src/citescout/pipeline/local.py` (`find_for_claim_local`: call `tools.suggest_papers` after analysis, concurrently with the searches, before rerank), `src/citescout/agent/crawler.py` (new action `suggest_papers` in the action schema/prompt, counted as a step), `src/citescout/models.py` (`ClaimTrace.suggest: SuggestStats | None`), `src/citescout/trace.py` (render it), `src/citescout/evaluation/runner.py` (A1–A5 dicts add `"use_suggest": False`; new presets `A6-nosuggest` = `("pipeline", {"use_suggest": False})`, `B-agent-nosuggest` = `("agent", {"use_suggest": False})`); Tests: `tests/test_local_pipeline.py`, `tests/test_agent_run.py`, `tests/test_eval_runner.py`.
- [ ] Step 1: tests — pipeline: a suggested classic not reachable by search is judged and can be recommended; trace has suggest stats; with `use_suggest=False` the LLM suggest prompt is never sent. Agent: a scripted crawler action `suggest_papers` adds candidates; budget counts it. Presets: `PRESETS["A3-+graph"][1]["use_suggest"] is False`, `"A6-nosuggest"` exists.
- [ ] Step 2: FAIL. Step 3: implement. Step 4: PASS. Step 5: commit `feat: verified suggestions in pipeline and agent; ablation presets`.

### Task 4: Query instruction for embeddings
**Files:** Modify `src/citescout/config.py` (`LLMConfig.query_model: str | None = None`), `src/citescout/llm.py` (`Embedder.embed_query`, implemented by `OpenAICompatEmbedder` with `query_model or model`, and `LocalEmbedder` = `embed`), `src/citescout/agent/tools.py` (`_query_vector` uses `embed_query`), `src/citescout/pipeline/relevance.py` (query side uses `embed_query`); README config snippet. Tests: `tests/test_llm.py`, `tests/agent/test_tools.py` (or existing tool tests).
- [ ] Step 1: tests — a fake OpenAI client records the model name: `embed_query` uses `qwen3-embedding-8b-query` when configured, `embed` uses `qwen3-embedding-8b`; without `query_model` both use the document model; `Toolbox.search_index` calls `embed_query`; the manifest check still uses the document model.
- [ ] Steps 2–5: FAIL → implement → PASS → commit `feat: separate query model for embeddings (Qwen3 query instruction)`.

### Task 5: `citescout.scan` core
**Files:** Create `src/citescout/scan.py`; Modify `src/citescout/evaluation/latex.py` (add `all_sentences(tex) -> list[CiteSentence]` returning sentences with and without cites, with `line` numbers); Tests: `tests/test_scan.py`, fixtures reuse `tests/fixtures/latex/`.
**Interfaces — Produces:** `class AuditResult(BaseModel)`: `key, title, status: Literal["ok","not_found","unresolved_key","metadata_mismatch"], mismatches: list[str], support: Literal["supports","partial","no","no_abstract","skipped"], matched: Paper | None`; `class ScanItem(BaseModel)`: `line, section, sentence, cites: list[AuditResult], suggestions: list[Recommendation], needs_citation: bool`; `async def scan_paper(files: dict[str,str], deps, settings, *, max_claims=50, audit=True, suggest_cited=False, mode="pipeline") -> ScanReport` (`ScanReport`: items, planned_claims, skipped_claims, cost tokens).
- Audit: key → `.bib`/`.bbl` entry → index (`best_index_match` / DOI) → else Crossref `search_title`; mismatches compare title key, year (±0), first-author surname, venue; support = the pipeline's judge on (sentence, matched paper) with its abstract (`no_abstract` when missing).
- Suggest: paragraphs → `detect_claims` → sentences needing a citation without one (and cited ones when `suggest_cited`) → per-claim pipeline; stop at `max_claims`, count skipped.
- [ ] Step 1: tests — `test_audit_ok_and_mismatch` (bib year wrong → metadata_mismatch "year"), `test_audit_missing_bib_key` (unresolved_key, no crash), `test_scan_suggests_for_uncited_claims` (FakeLLM detect_claims returns one claim → suggestions present), `test_scan_stops_at_max_claims`.
- [ ] Steps 2–5: FAIL → implement → PASS → commit `feat: scan core — audit existing citations and suggest missing ones`.

### Task 6: `citescout scan` CLI and report
**Files:** Modify `src/citescout/cli.py` (command `scan PATH [--bib] [--mode] [--max-claims] [--out] [--no-audit] [--suggest-cited] [--config]`); Create `src/citescout/scan_report.py` (`render_markdown(report) -> str`, `to_json(report) -> dict`); Tests `tests/test_scan_cli.py`.
- PATH is a directory (main file found with `find_main_tex`) or a .tex file; `.bib` auto-discovered from `\bibliography{}` if `--bib` not given. Prints "N sentences, M claims planned (max --max-claims)" before running. Markdown grouped by section: line, sentence, ⚠ audit flags, suggestions (title, venue/year, reason, quote, \cite key), BibTeX appendix of suggested entries.
- [ ] Step 1: tests — `test_scan_respects_max_claims` (CLI prints planned vs skipped), `test_scan_report_markdown_has_flags_and_bibtex`, `test_scan_json_shape`.
- [ ] Steps 2–5: FAIL → implement → PASS → commit `feat: citescout scan command with Markdown/JSON report`.

### Task 7: MCP server
**Files:** Create `src/citescout/mcp_server.py`; Modify `pyproject.toml` (extra `mcp = ["mcp>=1.2"]`), `src/citescout/cli.py` (command `mcp`, lazy import with a friendly error if the extra is missing), README (Claude Code / Cursor / VS Code config snippets); Tests `tests/test_mcp_server.py` (call the tool functions directly; skip if `mcp` not installed for the FastMCP wiring test).
**Interfaces — Produces:** plain async functions `find_citations_tool(text, k=5, mode="pipeline")`, `verify_reference_tool(title=None, doi=None, bibtex=None)`, `search_papers_tool(query, k=10, tiers=None, areas=None, year_min=None)`, `scan_latex_tool(path, max_claims=20)`, each returning a JSON-serialisable dict; `build_server(deps, settings) -> FastMCP` registering them; errors → `{"error": "..."}`.
- [ ] Step 1: tests — each tool on `tiny_index` + FakeLLM returns the expected keys; `test_mcp_tool_error_is_json` (no index → error object); importing `citescout.cli` works without `mcp` installed.
- [ ] Steps 2–5: FAIL → implement (install the extra with `uv add --optional mcp mcp`) → PASS → commit `feat: MCP server exposing find/verify/search/scan tools`.

### Task 8: Measure (controller, live)
- [ ] SOSP '26 set, vector search in the same state for every arm (currently off): `A6-nosuggest`, `A6-pipeline` (with suggest), `B-agent`, plus the stored L0 rows; judge; report; record in `docs/superpowers/decisions/<date>-suggest-results.md`.
- [ ] `citescout scan` on one real arXiv LaTeX source from `data/eval/arxiv-src` (an OSDI/SOSP paper) with `--max-claims 10`; spot-check the audit flags.
