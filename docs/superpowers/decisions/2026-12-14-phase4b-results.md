# Phase 4b: re-measurement and decisions (2026-12-14)

Plan: `docs/superpowers/plans/2026-12-14-phase4b-suggest-fix-scan-quality.md`. Branch `data-index`, commits 7630f66..0148a4c. Every task review, the final review (opus) and the re-review of fix wave W1–W3 came back clean. 941 tests pass.

## SOSP '26 sentences
Setup: 21 sentences (`data/eval/curated_sosp26.jsonl`), k = 10, DeepSeek for all roles, vector search off in every arm. Run: `data/eval/run-sosp26-4b/`, 84 runs, 0 errors, about $0.95 in total.

| config | R@10 | MRR | hits | tokens/claim | 2026-12-13 R@10 / MRR / hits |
|---|---|---|---|---|---|
| A6-nosuggest (pipeline) | 0.188 | 0.460 | 37 | 20.2k | 0.153 / 0.40 / 30 |
| A7-suggest (pipeline + suggest) | **0.208** | 0.453 | 40 | 22.3k | 0.147 / 0.51 / 29 |
| B-agent-nosuggest | 0.200 | 0.440 | 40 | 33.4k | 0.231 / 0.52 / 44 |
| B-agent-suggest | **0.239** | **0.524** | 44 | 35.0k | 0.181 / 0.47 / 36 |
| ref: L0 DeepSeek alone (12-12) | 0.204 | 0.41 | 40 | 1.9k | |

**Per-item results:**
- A7 vs A6: 7 sentences better, 4 worse, 10 the same.
- B-suggest vs B: 6 better, 4 worse, 11 the same.

With n = 21, gaps of 1–3 points are within noise, but the direction now agrees across both modes and the per-item counts.

**Where the gain comes from:**
- **Cutoff-dated citation counts (Task 2)** raise every arm. A6-nosuggest went from 30 to 37 hits with no suggestions involved, so differences against the 12-13 numbers mix both changes.
- **Suggestion funnel (A7):** 209 proposed → 153 in the index → 152 judged → 106 accepted → 56 recommended → **17 author citations**. Before Task 1, almost none reached the judge.
- **Agent:** it called `suggest_papers` on only 7 of 21 sentences: 88 proposed, 71 in the index, 12 recommended, 4 hits.

**Remaining bias (final review I2, pre-existing):** graph-neighbour ordering (`expand`) and co-citation tie-breaks still use whole-graph in-field counts, which include citations made after the cutoff. Every arm shares this bias, so comparisons between arms stay fair, but absolute recall is somewhat inflated. The report now says so. Fixing it means time-filtered neighbour ordering, carried to a later plan.

## `citescout scan` on Llumnix (OSDI '24)
Command: `--max-claims 5 --max-audit 64`. Report: `data/eval/scan-llumnix-osdi24-4b.md`. 51k tokens, 81 s.

| False-alarm class (12-13) | Before | Now |
|---|---|---|
| (c) software/product entries reported ❌ not_found | FasterTransformer, NCCL, Ray Serve, ChatGPT, … | 16 keys ➖ `not_a_paper`, not checked |
| (d) real arXiv paper not found | yes | 0 not_found (title-table lookup) |
| (e) "Triton Inference Server" fuzzy-matched to another paper | ⚠ metadata_mismatch | `not_a_paper` |
| (f) repeated keys | per-use list | `## Citations by key`, header counts by key |
| Header | "107 checked (80 ok, 27 flagged)" | "107 uses of 68 keys (52 exist, 0 flagged, 16 not papers; 28 with doubtful support)" |

**Also new:**
- real `file:line` positions (e.g. `intro.tex:33`);
- the scanned paper is excluded from suggestions.

**Remaining:**
- **Self-title macros:** the paper's `\title` is `\Large \sysname: …`, and the macros are not expanded. The index match still excludes Llumnix itself (`p:397709`), but the title key carries the macro names.
- **Model releases as `@misc`:** `codellama` and `longllama` are `@misc` entries for models whose arXiv papers exist, so they are marked not papers.
- **Strict support judge:** 28 keys have doubtful support, many of them background sentences ("LLMs such as GPT-4 …"). This is a separate tuning item.

## Decisions
- **Ruling R5: `AblationConfig.use_suggest` now defaults to True.** The rule set before measuring was met: A7 ≥ A6 and B-suggest ≥ B on R@10, with no MRR drop beyond 0.03 (−0.007 in the pipeline, +0.084 in the agent). Cost: about 2k tokens per claim, under $0.001. Cost if wrong: that extra spend for no gain. The presets `A6-nosuggest` and `B-agent-nosuggest` measure the setting off, and A1–A5 keep it off.
- **Human review (`correctness_check.xlsx`, user, 12-14):**
  - DeepSeek alone invents 22.8% of its references (47 of 206), and another 2.9% are non-papers. Our "fabricated" verdict was right 53 of 54 times.
  - Of the authors' references we could not find: 15 real papers, of which 8 are outside the index (arXiv / workshops), 3 are matching misses (lost "Name:" prefix ×2, "𝜇") and 4 are nowhere.
  - Next: `docs/superpowers/specs/2026-12-14-data-coverage-tiers-design.md`.
