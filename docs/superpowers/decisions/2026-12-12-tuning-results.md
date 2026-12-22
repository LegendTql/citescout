# Topic-claim tuning — benchmark results (2026-12-12)

Setup: all LLM roles DeepSeek (`deepseek-chat`), embeddings bge-m3 (A100, Ollama), reranker bge-reranker-base (CPU), local index (518,702 CCF-A/B papers in 5 areas with vectors), k = 10.
Runner: `scripts/bench/run_bench.py`, cases in `tests/regression/bench/` (expected lists proposed by Claude; confirmation by the user pending).
Before = commit 1652f5f (no tuning); After = 317989b (topic + synonyms for judge/rerank, citation closure, graph-heavy topic weights). Each run from a frozen worktree.

| case | mode | recall@10 before | after |
|---|---|---|---|
| cache_eviction | pipeline | 0.25 | 0.25 |
| cache_eviction | agent | 0.33 | 0.25 |
| consensus | pipeline | 0.50 | 0.50 |
| consensus | agent | 0.33 | 0.50 |
| kernel_bypass | pipeline | 0.50 | 0.50 |
| kernel_bypass | agent | 0.38 | 0.62 |
| lsm_tree | pipeline | 0.12 | 0.75 |
| lsm_tree | agent | 0.12 | 0.75 |
| pm_fs | pipeline | 0.67 | 0.67 |
| pm_fs | agent | 0.33 | 0.33 |
| rdma_kv | pipeline | 0.67 | 0.83 |
| rdma_kv | agent | 0.50 | 0.83 |
| serverless_coldstart | pipeline | 0.40 | 0.40 |
| serverless_coldstart | agent | 0.40 | 0.40 |
| **mean, 7 topic cases** | **pipeline** | **0.44** | **0.56** |
| **mean, 7 topic cases** | **agent** | **0.34** | **0.53** |
| ssd_gc (Hu et al. rank) | pipeline / agent | #1 / #2 | #2 / #2 |

Cost: 14–36k DeepSeek tokens per claim (well under 1 cent); 9–60 s per claim.
Raw results: `data/bench/before-1652f5f/`, `data/bench/after-317989b/` (local, gitignored).

Observations: closure + topic judging lifted LSM-tree from 1/8 to 6/8 and RDMA to 5/6; cache eviction is unchanged (classics Belady/2Q/ARC still not in the top 10 — next target); the agent now nearly matches the fixed pipeline. Some pipeline rows in "before" were answered from the LLM cache (0 tokens); both runs use the same model.

## Rulings made during the tuning step (Claude, on the user's behalf)
1. Benchmark runner built first, so "before" could be measured — cost if wrong: none.
2. Benchmark expected lists are Claude's proposal pending the user's confirmation; reported as recall@10, not pass/fail — cost: an inaccurate list skews that case.
3. Closure seeds exclude external (`x:`) nodes, since the graph's co-citation ignores them — cost: none.
4. No closure when claim types are ablated (closure is topic-specific) — cost: the A4 ablation row lacks closure.
5. Uncertain claims (type confidence < 0.6) are judged as topic with topic = claim text — cost: closure may run on some method claims.
6. The reranker's low-score threshold (0.3) and truncation of long topic queries at 512 tokens are left for the Phase 3 evaluation to decide — cost: possibly weaker web fallback for topic claims until then.
7. All roles on DeepSeek instead of the plan's mixed Qwen + DeepSeek — the user's decision.

Final whole-range review (b2e64ca..5617c08): ready with fixes; the Task 3 docs commit had landed only in a benchmark worktree and was cherry-picked (14ebbec); six fixes in b7e8659, re-review clean (695 tests).
