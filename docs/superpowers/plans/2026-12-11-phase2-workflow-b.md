# Phase 2 — Workflow B (Agentic Retrieval over the Local Index) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Find references through a Crawler agent that chooses among local-index tools in a budgeted loop, with claim types, a cross-encoder reranker, a per-type Selector, a self-check round, per-type ranking and the existing hard verification — plus the fixed baseline A over the same tools.

**Architecture:** A `Toolbox` wraps the Phase 1 `LocalIndex` (hybrid search, graph neighbors, co-citation) and the v1 web sources behind uniform async tools that return candidates and never raise. Three entry points share the stages after retrieval (rerank → Selector → rank → gate): `--mode web` (v1 pipeline, baseline A0), `--mode pipeline` (fixed tool order, baseline A) and `--mode agent` (Crawler loop + self-check, workflow B). Every agent decision is a schema-validated JSON action; every guarantee (verbatim evidence, existence gate, BibTeX from authoritative metadata) stays code.

**Tech Stack:** Python ≥ 3.11, pydantic v2, existing `OpenAICompatLLM` (Qwen 2.5 14B via Ollama), `OpenAICompatEmbedder` (`bge-m3`), fastembed `TextCrossEncoder`, Phase 1 `citescout.index`, typer, pytest.

**Spec:** `docs/superpowers/specs/2026-12-11-local-index-agentic-retrieval-design.md` (v2, §6, §7, §8, §11) — extends `docs/superpowers/specs/2026-12-11-citation-agent-design.md`. **Depends on:** `docs/superpowers/plans/2026-12-11-phase1-local-index.md` (complete).

## Global Constraints

- Papers in results come only from tool results; evidence quotes are checked verbatim in code (≥ 3 whole words, or one word containing a digit, at word boundaries — v1 rule R19); the existence gate and BibTeX use only authoritative records. An index paper's DBLP record is authoritative; an external work is authoritative only through its OpenAlex record.
- Crawler budgets per claim (defaults, configurable): ≤ 8 steps, ≤ 200 candidates, ≤ 60 s wall time, ≤ 30,000 LLM tokens. Claims of one input run concurrently, at most 4.
- Claim types: `topic`, `method`, `fact`. Type confidence below 0.6 runs the `topic` and `method` strategies together and merges candidates.
- Corrective rule: if the best rerank score is below 0.3 after two `search_index` calls, the Crawler must call `rewrite`-style new queries or `web_search` before `stop` is accepted.
- Self-check: at most one extra Crawler round, at most 3 extra queries.
- Reranker: fastembed `TextCrossEncoder("BAAI/bge-reranker-base")` on CPU, ≤ 50 candidates per claim; disabled reranker = order by hybrid score.
- `web_search` costs OpenAlex credits (10 per keyword search) and is a fallback only.
- `read_fulltext` exists in the tool set and returns an "unavailable" note in this phase (full text is Phase 3).
- Unit tests never touch the network; live tests are marked `@pytest.mark.live`.
- DeepSeek comparison runs are capped by `Settings.max_paid_claims` (default 200).
- `uv run pytest` green and `uv run ruff check . && uv run ruff format --check .` clean after every task.

## Review Focus

1. The Crawler LLM returns invalid JSON, an unknown tool, or a paper id not on the board → one repair attempt, then the loop stops and later stages run on what was found; nothing raises — Task 8.
2. A budget (time or tokens) runs out in the middle of a step → that step's results are kept, the loop stops with `stop_reason` naming the budget — Task 8.
3. The local index returns nothing (a topic outside the index, or no index built) → `pipeline` mode falls back to `web_search`, `agent` mode is forced by the corrective rule to try `web_search`; with no index at all the CLI says so and runs `web` mode — Tasks 7, 8, 10.
4. An external work without DOI, year or venue reaches the gate → verified only if its OpenAlex record is found; BibTeX is `@misc` with the fields it has, never invented ones — Task 6.
5. A claim whose type the model is unsure about (confidence < 0.6) → both strategies run and duplicates are merged, not double-counted in co-citation — Tasks 1 and 9.

---

### Task 1: Claim types and claim analysis

**Files:**
- Modify: `src/citescout/models.py` (`ClaimKind = Literal["topic", "method", "fact"]`; new `ClaimAnalysis`), `src/citescout/pipeline/claims.py` (prompt with three kinds; `analyze_claim`), `src/citescout/pipeline/relevance.py` (`_RULES` per new kind)
- Test: `tests/test_claims.py`, `tests/test_relevance.py`, `tests/test_models.py`

**Interfaces:**
- Produces:
  - `ClaimAnalysis(kind: ClaimKind, confidence: float, aspects: list[str], queries: list[str], hypothetical_abstract: str)` — `aspects` 1–4 short noun phrases; `queries` ≤ `max_queries`.
  - `async analyze_claim(claim: Claim, llm: LLM, max_queries: int) -> ClaimAnalysis` — one LLM call; transient LLM error → `ClaimAnalysis(kind=claim.kind, confidence=0.0, aspects=[claim.text], queries=[claim.text], hypothetical_abstract="")`.
  - `detect_claims` emits the three kinds; legacy values in cached LLM answers (`conceptual`, `factual`) map to `topic` and `fact`.
  - `plan_queries` unchanged (used by `--mode web`).

- [ ] **Step 1: Write failing tests:** `test_detect_claims_three_kinds`; `test_legacy_kinds_mapped` (a cached reply with `"conceptual"` → `topic`); `test_analyze_claim_parses` (FakeLLM reply → all fields); `test_analyze_claim_transient_error_fallback`; `test_queries_capped`; `test_judge_rules_cover_all_kinds` (every `ClaimKind` has a rule string).
- [ ] **Step 2:** Run `uv run pytest tests/test_claims.py tests/test_relevance.py tests/test_models.py -v` — expect FAIL.
- [ ] **Step 3:** Implement. Prompt examples: topic = "Extensive literature has explored cache eviction"; method = "LSM-trees reduce write amplification through compaction"; fact = "NVMe SSD read latency is tens of microseconds".
- [ ] **Step 4:** Run tests, then the full suite — expect PASS.
- [ ] **Step 5:** Commit `feat: claim types topic/method/fact and claim analysis`.

### Task 2: Cross-encoder reranker

**Files:**
- Create: `src/citescout/pipeline/rerank.py`
- Modify: `src/citescout/config.py` (`RerankerConfig`, `Settings.reranker`), `tests/fakes.py` (`FakeReranker`)
- Test: `tests/test_rerank.py`

**Interfaces:**
- Produces:
  - `Reranker` protocol: `async rerank(query: str, papers: list[Paper]) -> list[float]` (one score in [0, 1] per paper, same order).
  - `CrossEncoderReranker(model: str = "BAAI/bge-reranker-base", cache_dir: Path | None = None)` — fastembed `TextCrossEncoder`, run in a worker thread, sigmoid of raw scores; paper text = `paper_text(title, abstract)` (Phase 1 Task 8).
  - `RerankerConfig(enabled: bool = True, model: str = "BAAI/bge-reranker-base", max_candidates: int = 50)`.
  - `FakeReranker` — score = word-overlap ratio between query and paper text.

- [ ] **Step 1: Write failing tests:** `test_fake_reranker_orders_by_overlap`; `test_scores_in_unit_interval_and_aligned` (uses FakeReranker through the protocol); `test_config_defaults`; `test_cross_encoder_live` (live: "cache eviction" scores the S3-FIFO title above an unrelated title).
- [ ] **Step 2:** Run — expect FAIL. **Step 3:** Implement. **Step 4:** Run — expect PASS.
- [ ] **Step 5:** Commit `feat: cross-encoder reranker`.

### Task 3: Toolbox and candidate board

**Files:**
- Create: `src/citescout/agent/__init__.py`, `src/citescout/agent/tools.py`
- Test: `tests/agent/test_tools.py`, fixture builder `tests/agent/conftest.py` (`tiny_index` fixture: builds a 12-paper index with refs, FTS and vectors using Phase 1 functions and `FakeEmbedder`)

**Interfaces:**
- Consumes: `LocalIndex`, `Hit`, `SearchFilters`, `node_to_paper` (Phase 1), `Embedder`, `PaperSource`, `merge_papers` (v1 `pipeline/retrieve.py`).
- Produces:
  - `Candidate(node: str, paper: Paper, found_by: set[str], hybrid: float = 0.0, rerank: float | None = None, co_citation: int = 0)`.
  - `CandidateBoard(max_size: int)`: `add(cands: list[Candidate], via: str) -> int` (returns new count; merges by node, then by DOI/title key for web papers; keeps the best scores); `top(n: int, by: str = "hybrid") -> list[Candidate]`; `get(node) -> Candidate | None`; `__len__`; `full -> bool`.
  - `ToolResult(candidates: list[Candidate], note: str = "")`.
  - `Toolbox(index: LocalIndex | None, embedder: Embedder, web_sources: list[PaperSource], filters: SearchFilters | None)` with async tools: `search_index(query: str, k: int = 20, use_vector: bool = True)`, `expand(node: str, direction: Literal["refs", "cited_by"], k: int = 20)`, `co_cited(nodes: list[str], k: int = 10)`, `web_search(query: str, k: int = 10)`, `read_fulltext(node: str, question: str)`. Web results get nodes `w:<paper.key>` and `source="web"`. Unknown node, missing index, or a `SourceError` → `ToolResult([], note=…)`; tools never raise.
  - `Toolbox.calls: list[ToolCallTrace]`; `ToolCallTrace(tool: str, args: dict, returned: int, new: int, seconds: float, note: str)` is defined in `src/citescout/models.py` (so `ClaimTrace` can hold it without importing the agent package); the board fills `new`.

- [ ] **Step 1: Write failing tests:** `test_search_index_returns_candidates`; `test_expand_refs_and_cited_by`; `test_co_cited_counts`; `test_unknown_node_note_not_raise`; `test_no_index_note`; `test_web_search_failure_note` (FakeSource with `fail=True`); `test_board_merges_and_caps` (same node twice keeps one with merged `found_by`; adding beyond `max_size` drops lowest hybrid); `test_read_fulltext_unavailable`.
- [ ] **Step 2:** Run — expect FAIL. **Step 3:** Implement. **Step 4:** Run — expect PASS.
- [ ] **Step 5:** Commit `feat(agent): toolbox and candidate board`.

### Task 4: Selector per claim type, with title-only judging for topic claims

**Files:**
- Modify: `src/citescout/pipeline/relevance.py`, `src/citescout/models.py` (`Recommendation.depth: Literal["abstract", "title", "fulltext"]`; `Judgment.depth` same)
- Test: `tests/test_relevance.py`

**Interfaces:**
- Produces: `async judge(claim: Claim, papers: list[Paper], llm: LLM, batch: int, kind: ClaimKind | None = None) -> tuple[list[Judgment], int]` (signature extended, default keeps v1 behavior). Per-kind judge questions (spec §6.1). For `topic` claims, a paper with no abstract is judged on its title and venue; its evidence must be verbatim from the title and `depth="title"`. For `method` and `fact`, papers without an abstract are skipped (as in v1).

- [ ] **Step 1: Write failing tests:** `test_topic_title_only_judged` (evidence from title accepted, `depth == "title"`); `test_method_title_only_skipped`; `test_title_evidence_not_in_title_rejected`; `test_kind_specific_prompt` (the system prompt sent to FakeLLM contains the topic question for topic claims).
- [ ] **Step 2:** Run — expect FAIL. **Step 3:** Implement. **Step 4:** Run — expect PASS.
- [ ] **Step 5:** Commit `feat: per-type selector with title-only topic judging`.

### Task 5: Ranking per claim type with graph signals

**Files:**
- Modify: `src/citescout/config.py` (`RankingWeights` gains `in_field: float = 0.0`, `co_citation: float = 0.0`; `Settings.ranking_by_kind: dict[ClaimKind, RankingWeights]`), `src/citescout/models.py` (`ScoreBreakdown` gains `in_field: float = 0.0`, `co_citation: float = 0.0`), `src/citescout/pipeline/rank.py`
- Test: `tests/test_rank.py`, `tests/test_config.py`

**Interfaces:**
- Produces:
  - Default weights [call, spec §6.1]: `topic` = recency 0.05, venue_kind 0.10, ccf_tier 0.20, citations 0.10, local_citations 0.0, in_field 0.25, co_citation 0.30; `method` = recency 0.10, venue_kind 0.15, ccf_tier 0.20, citations 0.15, in_field 0.25, co_citation 0.15; `fact` = recency 0.30, venue_kind 0.15, ccf_tier 0.15, citations 0.10, in_field 0.15, co_citation 0.15. `Settings.ranking` (v1) stays the `web`-mode weights.
  - `rank_candidates(judged: list[tuple[Candidate, Judgment]], weights: RankingWeights, this_year: int, in_field: dict[str, int]) -> list[tuple[Candidate, Judgment, ScoreBreakdown]]` — `in_field` normalized as `log1p(x)/log1p(max)`; `co_citation` normalized by the maximum on the board; ordering: supports before partial, then total; `verdict == "no"` dropped.
  - v1 `rank` keeps working for `web` mode.

- [ ] **Step 1: Write failing tests:** `test_topic_prefers_classic` (Belady-like external work with `in_field=40`, `co_citation=5`, year 1966 outranks a 2025 paper with `in_field=0` under topic weights); `test_fact_prefers_recent`; `test_supports_before_partial`; `test_ranking_by_kind_defaults_complete` (all three kinds present, all weights non-negative).
- [ ] **Step 2:** Run — expect FAIL. **Step 3:** Implement. **Step 4:** Run — expect PASS.
- [ ] **Step 5:** Commit `feat: per-type ranking with in-field citation and co-citation signals`.

### Task 6: Existence gate and BibTeX for index and external papers

**Files:**
- Modify: `src/citescout/pipeline/gate.py`, `src/citescout/pipeline/bibtex.py`
- Test: `tests/test_gate.py`, `tests/test_bibtex.py`

**Interfaces:**
- Produces:
  - `check_existence(paper, *, crossref, dblp, arxiv, openalex)` (unchanged signature): `paper.source == "index"` → `GateOutcome("verified", paper)` without network (DBLP record), DOI kept only from the index row; `source == "external"` → `openalex.by_id(paper.openalex_id)`; found → verified with OpenAlex metadata, missing → `rejected`, error → `unverified`; `source == "web"` → v1 behavior.
  - `bibtex_from_index(paper: Paper, cite_key: str, venue_name: str | None) -> str` — offline: `@inproceedings` (conference, `booktitle` = CCF full name or `venue`) / `@article` (journal, `journal`), `pages` when known, `doi` when known; `bibtex_for` uses it for index papers instead of calling DBLP.
  - External works with missing fields → `@misc` with only the fields present (title always; author/year/howpublished/doi when present).

- [ ] **Step 1: Write failing tests:** `test_index_paper_verified_offline` (fake sources assert not called); `test_external_verified_via_openalex`; `test_external_missing_rejected`; `test_external_lookup_error_unverified`; `test_bibtex_from_index_conference_and_journal`; `test_bibtex_external_partial_fields_misc` (no year/venue → `@misc` without `year`).
- [ ] **Step 2:** Run — expect FAIL. **Step 3:** Implement. **Step 4:** Run — expect PASS.
- [ ] **Step 5:** Commit `feat: offline existence gate and BibTeX for index and external papers`.

### Task 7: Baseline A — fixed pipeline over the local tools

**Files:**
- Create: `src/citescout/pipeline/local.py`
- Modify: `src/citescout/pipeline/run.py` (`Deps` gains `index: LocalIndex | None = None`, `reranker: Reranker | None = None`; `build_deps` opens them from `Settings.index` when the database exists), `src/citescout/models.py` (`ClaimResult` gains `kind: ClaimKind | None = None`)
- Test: `tests/test_local_pipeline.py`

**Interfaces:**
- Consumes: Tasks 1–6.
- Produces:
  - `shared_tail(claim, analysis, board, deps, settings, trace) -> list[Recommendation]` — rerank top `reranker.max_candidates` by hybrid → judge (per kind) → rank per kind → gate → BibTeX. Used by Tasks 7 and 9.
  - `async find_for_claim_local(claim: Claim, deps: Deps, settings: Settings, published_before: date | None = None) -> ClaimResult` — analyze → `search_index` for each query and for the hypothetical abstract → `expand` refs and cited_by of the top 5 → `co_cited` of the top 10 (k=10) → if fewer than 3 candidates, `web_search` for each query → `shared_tail`. Low type confidence: run the method queries too (Task 1 rule). Stage timings in `ClaimTrace`.

- [ ] **Step 1: Write failing tests** on the `tiny_index` fixture with FakeLLM/FakeReranker: `test_finds_co_cited_classic` (an external work cited by three seeds reaches the results); `test_falls_back_to_web_when_index_empty`; `test_published_before_respected`; `test_trace_has_stages` (`analyze, search, expand, co_cited, rerank, judge, rank, gate`).
- [ ] **Step 2:** Run — expect FAIL. **Step 3:** Implement. **Step 4:** Run — expect PASS.
- [ ] **Step 5:** Commit `feat: baseline A fixed pipeline over local tools`.

### Task 8: Crawler agent loop

**Files:**
- Create: `src/citescout/agent/crawler.py`
- Modify: `src/citescout/config.py` (`AgentBudget(max_steps=8, max_candidates=200, max_seconds=60.0, max_tokens=30_000, low_score=0.3)`, `Settings.agent`)
- Test: `tests/agent/test_crawler.py`

**Interfaces:**
- Consumes: `Toolbox`, `CandidateBoard` (Task 3), `ClaimAnalysis` (Task 1), `Reranker` (Task 2).
- Produces:
  - `Action` — pydantic model `{"tool": Literal["search_index", "expand", "co_cited", "web_search", "read_fulltext", "stop"], "args": dict, "why": str}` with per-tool argument validation (`expand` needs `node` on the board and `direction`; `co_cited` needs 1–20 board nodes; queries non-empty, ≤ 200 chars).
  - `summarize_state(board, analysis, calls, budget_left) -> str` — ≤ 1,500 characters: candidate count; for each aspect, the best rerank score and the titles of the top 2 matches; the last 3 tool calls with new-candidate counts; remaining steps/seconds/tokens; the 10 best nodes with short titles (so the model can name them).
  - `async run_crawler(claim, analysis, toolbox, board, llm, reranker, budget: AgentBudget, clock=time.monotonic) -> CrawlResult` with `CrawlResult(steps: list[StepTrace], stop_reason: Literal["model", "steps", "time", "tokens", "candidates", "invalid_action"])`, `StepTrace(action: dict | None, raw_error: str | None, tool: ToolCallTrace | None)` defined in `src/citescout/models.py` (`action` is `Action.model_dump()`). After each tool call, new candidates are reranked against the claim (rerank scores feed the summary). Invalid action → one repair prompt containing the validation error; second failure → stop. `stop` is refused once (with a message) when the corrective rule applies.

- [ ] **Step 1: Write failing tests** with a scripted FakeLLM (a list of replies) and a fake clock:
  - `test_search_expand_stop` (three actions executed in order; `stop_reason == "model"`).
  - `test_invalid_action_repaired_once` (invalid JSON then a valid action → continues).
  - `test_invalid_twice_stops` (`stop_reason == "invalid_action"`, results so far kept).
  - `test_unknown_node_rejected_by_validation`.
  - `test_step_budget` (`max_steps=2`), `test_time_budget` (fake clock passes 60 s during a tool call: its candidates kept, then stop), `test_token_budget`.
  - `test_corrective_rule_refuses_early_stop` (low scores after two searches; first `stop` refused; next action `web_search` executed).
  - `test_summary_length_bound` (≤ 1,500 chars with 200 candidates).
- [ ] **Step 2:** Run — expect FAIL. **Step 3:** Implement. **Step 4:** Run — expect PASS.
- [ ] **Step 5:** Commit `feat(agent): crawler loop with budgets and corrective rule`.

### Task 9: Self-check and the agent entry point

**Files:**
- Create: `src/citescout/agent/selfcheck.py`, `src/citescout/agent/run.py`
- Test: `tests/agent/test_selfcheck.py`, `tests/agent/test_agent_run.py`

**Interfaces:**
- Consumes: Tasks 1–8 (`shared_tail` from Task 7).
- Produces:
  - `SelfCheck(missing_aspects: list[str], issues: list[str], queries: list[str])` (`queries` ≤ 3).
  - `async self_check(claim, analysis, preview: list[tuple[Candidate, Judgment]], llm) -> SelfCheck` — sees aspects and the judged top 10 (title, venue, year, verdict, first author); flags uncovered aspects, near-duplicates, and one author group holding more than half of the top 5. Transient error → empty `SelfCheck`.
  - `async find_for_claim_agent(claim, deps, settings, published_before=None) -> ClaimResult` — analyze → crawler → rerank/judge the top 50 → self-check → if `missing_aspects` or `queries`: one more crawler round seeded with those queries (fresh step budget of 4, same time/token budget) → `shared_tail` on the union → result with `kind` and trace (crawl steps included).
  - Low type confidence: the analysis queries include the method strategy (Task 1 rule); co-citation counts are taken from the merged board once.

- [ ] **Step 1: Write failing tests:** `test_selfcheck_flags_missing_aspect`; `test_selfcheck_error_empty`; `test_agent_runs_second_round_when_missing`; `test_agent_no_second_round_when_covered`; `test_agent_end_to_end_tiny_index` (scripted LLM; result contains the co-cited classic and a verified index paper with BibTeX); `test_low_confidence_merges_without_double_count`.
- [ ] **Step 2:** Run — expect FAIL. **Step 3:** Implement. **Step 4:** Run — expect PASS.
- [ ] **Step 5:** Commit `feat(agent): self-check and agent entry point`.

### Task 10: Modes, trace output and CLI

**Files:**
- Modify: `src/citescout/pipeline/run.py` (`find_citations(..., mode: Literal["web", "pipeline", "agent"] = "agent")`), `src/citescout/cli.py` (`--mode`, `--trace PATH`), `src/citescout/render.py` (verdict, claim type, depth and the source of each reference in Markdown), `src/citescout/config.py` (`Settings.max_paid_claims: int = 200`)
- Create: `src/citescout/trace.py`
- Test: `tests/test_cli.py`, `tests/test_render.py`, `tests/test_trace.py`

**Interfaces:**
- Produces:
  - `write_trace(results: list[ClaimResult], path: Path) -> None` — `path` gets Markdown (per claim: type and confidence, queries, each crawler step with tool, args, returned/new counts, the board's top 20 with hybrid/rerank/co-citation, judgments with evidence, ranking breakdown, gate outcomes, budgets used, tokens, timings) and `path.with_suffix(".json")` the same as JSON.
  - CLI: `citescout find --mode web|pipeline|agent` (default `agent`; if the index database is missing, prints "local index not found at <path>; using web mode" and runs `web`); `--trace PATH`.
  - `ClaimTrace` gains `steps: list[StepTrace] = []`, `tool_calls: list[ToolCallTrace] = []`, `stop_reason: str | None = None`.
  - A run whose LLM endpoint is a paid provider (base URL not localhost) refuses more than `max_paid_claims` claims with a clear message.
  - `Settings.ablation: AblationConfig(use_vectors: bool = True, use_graph: bool = True, use_reranker: bool = True, use_claim_types: bool = True, use_selfcheck: bool = True)` — read by `Toolbox` (vectors; graph tools return a "disabled" note), `shared_tail` (reranker), Tasks 1/4/5 callers (claim types off → every claim treated as `topic` with v1 judge rules and `Settings.ranking`), and `find_for_claim_agent` (self-check). These make the spec §7 ablation rows A1–A5 and B+ runnable from config.

- [ ] **Step 1: Write failing tests:** `test_ablation_switches` (each flag off changes the corresponding stage: no vector rank in `Hit.ranks`, graph tools return the disabled note, no rerank scores, all claims `topic`, no self-check call); `test_mode_dispatch` (each mode calls its entry point); `test_missing_index_falls_back_to_web_with_notice`; `test_trace_files_written` (Markdown and JSON, JSON round-trips); `test_markdown_shows_verdict_kind_depth`; `test_paid_claims_cap`.
- [ ] **Step 2:** Run — expect FAIL. **Step 3:** Implement. **Step 4:** Run — expect PASS.
- [ ] **Step 5:** Commit `feat: web/pipeline/agent modes, trace output and CLI`.

### Task 11: Regression cases and documentation

**Files:**
- Modify: `tests/test_live.py`, `README.md`, `citescout.example.toml`
- Create: `tests/regression/cache_eviction.json` (the 12 expected papers: title key, venue, year), `tests/regression/ssd_gc.json`

**Interfaces:**
- Consumes: everything above; the real index and Ollama through the tunnel.
- Produces:
  - `test_live_cache_eviction[pipeline]`, `test_live_cache_eviction[agent]` (live): input "Extensive literature have explored this field of cache eviction", `k=10` → at least 8 of the 12 expected papers (matched by title key) in the top 10.
  - `test_live_ssd_gc[pipeline|agent]` (live): Hu et al., "Write amplification analysis in flash-based solid state drives" (SYSTOR 2009) in the top 3.
  - README: building the index (`citescout index …` steps, data sources and their limits), modes, `--trace`, budgets, the GPU/tunnel setup; example config with Ollama `qwen2.5:14b-instruct` and `bge-m3`.

- [ ] **Step 1:** Write the live tests and the expected-paper files.
- [ ] **Step 2:** Run `uv run pytest -m live tests/test_live.py -k "cache_eviction or ssd_gc" -v` and record recall, rank of Hu et al., steps, tokens and wall time per mode. If a test fails, keep it failing and record the numbers (it is the target, not a formality).
- [ ] **Step 3:** Update README and the example config.
- [ ] **Step 4:** Commit `test: live regression cases; docs: index and agent modes` with the measured numbers in the message.
