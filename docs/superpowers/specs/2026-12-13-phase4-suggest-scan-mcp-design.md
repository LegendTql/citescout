# Phase 4 — Verified LLM suggestions, query instruction, `scan`, MCP server — Design

Date: 2026-12-13. Approved direction: the user agreed (2026-12-13) that the engine additions and product layers proposed in the overview proceed in parallel while they review the SOSP '26 results.

## Why
The SOSP '26 comparison (docs: data/eval/run-sosp26/report.md) showed the two strongest approaches fail in opposite places: DeepSeek alone recalls well-known classics (microkernel 0.39, KV cache 0.32 R@10) but fabricates ~26 % of its references; the pipeline finds recent specialist work (GPU 0.24 vs 0.06) with 0 % fabrication. Their hits barely overlap. Separately, the tool is still CLI-only for single sentences: the user's goal is to use it while writing (VS Code, Overleaf, AI editors), on whole papers, including checking existing `\cite`s.

## Goals
1. **Verified LLM suggestions** — a retrieval source where DeepSeek proposes papers it believes should be cited; a proposal enters the candidate board only if it matches a real record in the local index (or a known outside work). Nothing unverified can reach the output, so 0 % fabrication holds.
2. **Query instruction for Qwen3 embeddings** — queries are embedded with the model's query prompt (server model name `qwen3-embedding-8b-query`) while papers stay embedded with the document name; the vector manifest check stays on the document model.
3. **`citescout scan paper.tex`** — whole-paper mode: find sentences that need a citation and suggest references; audit every existing `\cite{}` (does the paper exist, is the bib metadata right, does it support the sentence).
4. **MCP server** — `citescout mcp` exposes the engine as MCP tools so Claude Code, Cursor and VS Code Copilot can call it.

## Non-goals (this phase)
VS Code / Overleaf extensions (next phase), full-text reading for fact claims, workflow C, CPU embedding fallback (needs the 15 GB model copied here; revisit when the user decides on GPU use).

## Design

### 1. Verified LLM suggestions (`suggest`)
- New module `citescout.pipeline.suggest`: `async def suggest_candidates(claim, analysis, llm, idx, *, k=10, filters, exclude, exclude_keys) -> tuple[list[Candidate], SuggestStats]`.
- One JSON-mode DeepSeek call: "List up to k published papers that should be cited for this claim" → `{title, authors, year, venue}` (same shape as the evaluation's L0 baseline, `citescout.evaluation.fabrication`).
- Verification reuses the evaluation's matching rules (title key exact / article variant / prefix range / ratio ≥ 0.9 with year ±2; short titles need year+author corroboration) against **index papers and external works only** — not Crossref/titles.sqlite, because a candidate must be an index record to be judged and ranked like any other. Move the shared matcher from `evaluation/fabrication.py` into `citescout.index.match` (evaluation keeps importing it).
- Matched records become `Candidate`s with `found_by={"suggest"}`; evaluation filters (`published_before`, `exclude`, `exclude_keys`) apply exactly as for other tools (via `Toolbox`). Unmatched proposals are dropped and counted (`SuggestStats.proposed / matched / dropped`), recorded in the trace.
- Pipeline: runs right after claim analysis, in parallel with search; candidates join the board before rerank. Agent: a new tool `suggest_papers` the crawler can call (counted in steps/budget).
- Switch: `AblationConfig.use_suggest` (default True). New eval presets: `A7-+suggest` (pipeline with suggest) and `B-agent+suggest`... (B-agent already includes it once the default is on; add `A6-pipeline-nosuggest` so the previous A6 stays reproducible).

### 2. Query instruction
- `LLMConfig` for embeddings gains optional `query_model: str | None`. `OpenAICompatEmbedder` gets `embed_query(texts)` using `query_model or model`; `Toolbox.search_index` and the relevance prefilter call `embed_query`. Documents keep `embed`. Manifest check unchanged (document model).
- Local config sets `query_model = "qwen3-embedding-8b-query"` (server already serves it).

### 3. `citescout scan`
- `citescout scan PAPER.tex [--bib refs.bib] [--mode pipeline|agent] [--max-claims N] [--out report.md|json] [--no-audit] [--no-suggest-cited]`.
- Reads the LaTeX project (directory or main file), flattens with `evaluation.latex.flatten`, splits into sentences (reuse `citation_sentences` machinery, extended to also return sentences **without** cites).
- **Suggest:** for sentences without a cite, run the existing claim detector (`detect_claims`) over each paragraph to pick sentences that need one; run `find_for_claim_*` per claim; report top-k with reasons and BibTeX.
- **Audit:** for each `\cite{key}`: resolve the key via `.bib`/`.bbl` (`parse_bib`/`parse_bbl`) → index record (DOI, title key) or Crossref; report: exists (yes / not found), metadata mismatches (title, year, authors, venue vs the authoritative record), and support (the existing judge on the sentence vs the cited paper's abstract: supports / partial / no / no abstract). Optional: suggestions for cited sentences too (`--no-suggest-cited` to skip).
- Cost control: `--max-claims` (default 50) and the paid-claims cap; prints the planned number of LLM claims before starting.
- Output: Markdown report grouped by section (sentence, line number, suggestions, audit flags) and JSON for tools.

### 4. MCP server
- Optional extra `mcp` (`mcp` Python SDK, FastMCP). `citescout mcp` runs a stdio server.
- Tools: `find_citations(text, k=5, mode="pipeline")`, `verify_reference(title|doi|bibtex)` (existence + authoritative metadata + BibTeX), `search_papers(query, k, tiers, areas, year_min)`, `scan_latex(path, max_claims)`. Each returns compact JSON (title, venue, year, reason, evidence quote, cite key, BibTeX).
- README section with config snippets for Claude Code, Cursor, VS Code.

## Evaluation
- Re-run the SOSP '26 set (21 sentences) with vectors in the same state for both arms: `A6-pipeline-nosuggest` vs `A6-pipeline` (with suggest), and `B-agent` with suggest. Report R@10, MRR, P@10 (judge), fabricated (must stay 0 %), tokens. Expected: classics recovered (microkernel / KV cache rows up) without losing recent work.
- `scan` tested on a fixture project and on one real SOSP '26 / OSDI '26 LaTeX source (from the arXiv cache).

## Constraints
- DeepSeek only; no new paid services. GPU not used without the user's permission (vector search stays off unless the embedding server is restarted).
- Guarantees unchanged: only verified index records can be recommended; quotes verbatim; BibTeX from authoritative metadata; evaluation filters on every route (including `suggest`).
- Tests offline; ruff clean.

## Approaches considered
- **Suggestions as a separate retrieval source verified against the index (chosen)** — keeps one judging/ranking path and the 0 % guarantee.
- Merging the L0 list into the output after verification against Crossref — rejected: non-index papers have no abstract/graph signals for judging and ranking, and would bypass the quote check.
- Asking the LLM to rerank instead of suggest — rejected: does not add recall for classics that retrieval never surfaces.

## Calls made by Claude (user delegated design)
Suggest k = 10 per claim; index-only verification; scan default max 50 claims; MCP via stdio only; query instruction via a second server model name.
