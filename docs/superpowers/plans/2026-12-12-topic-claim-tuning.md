# Topic-Claim Tuning Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Raise recall on topic claims ("extensive literature has explored X") by judging and reranking against the topic, pulling in works co-cited by the accepted papers, weighting graph signals in ranking, and measuring it with a small benchmark.

**Architecture:** Changes live in the claim analysis (topic + synonyms), the judge prompt for topic claims, the rerank query, a new citation-closure step inside `shared_tail` (used by pipeline and agent), and the topic ranking weights; a benchmark runner script drives the CLI entry points over JSON cases.

**Tech Stack:** existing CiteScout code (Python 3.11+, pydantic, pytest); DeepSeek judge via the existing OpenAI-compatible client.

**Spec:** `docs/superpowers/specs/2026-12-12-topic-claim-tuning-design.md` (extends `docs/superpowers/specs/2026-12-11-local-index-agentic-retrieval-design.md`).

## Global Constraints
- Every v2 guarantee holds: papers only from tool results; each Recommendation's evidence is a verbatim span of that exact Paper's abstract or title (≥ 3 whole words or one word with a digit); only gate-verified papers; BibTeX from authoritative records.
- Method and fact claims behave exactly as before (tests prove it).
- New judge/LLM calls go through the existing LLM clients and per-claim token counters; no new network dependencies.
- Unit tests use fakes only; `uv run pytest` green and `uv run ruff check src tests && uv run ruff format --check src tests` clean.

## Review Focus
1. A model reply with empty/missing `topic` or `synonyms` (old cached analysis replies, transient errors) → fall back to the claim text; nothing raises.
2. Citation closure adds candidates the search never saw → they must still pass the judge (evidence on their own text) and the gate; excluded/filtered nodes (evaluation) must not enter.
3. Citation closure on an empty accepted set → no extra judge call.
4. Synonyms containing quotes/braces → the judge prompt stays well-formed (JSON-safe formatting).
5. Benchmark runner with a paid judge → respects `max_paid_claims` and reports cost (tokens) per case.

---

### Task 1: Topic and synonyms in the claim analysis; topic-aware judging and reranking

**Files:** Modify `src/citescout/models.py` (`ClaimAnalysis.topic: str = ""`, `synonyms: list[str] = []`), `src/citescout/pipeline/claims.py` (analysis prompt asks for topic + ≤ 5 synonyms for topic claims), `src/citescout/pipeline/relevance.py` (`judge(..., topic: str | None = None, synonyms: list[str] | None = None)`), `src/citescout/pipeline/local.py` (`rerank_top` query for topic claims = topic + synonyms + hypothetical abstract; pass topic/synonyms to the judge in `judge_candidates`), `src/citescout/agent/run.py` (same for the preview judge), tests in `tests/test_claims.py`, `tests/test_relevance.py`, `tests/test_local_pipeline.py`.

**Interfaces:** `ClaimAnalysis(kind, confidence, aspects, queries, hypothetical_abstract, topic="", synonyms=[])`; `judge(claim, papers, llm, batch, kind=None, topic=None, synonyms=None)`; topic judge rule text: "Is this paper a contribution to {topic} (also called: {synonyms})? A paper that proposes, analyses or evaluates such work supports the claim."

- [ ] Step 1: failing tests — `test_analysis_parses_topic_and_synonyms` (≤ 5 synonyms kept, deduped); `test_analysis_missing_topic_falls_back_to_claim_text`; `test_topic_judge_prompt_contains_topic_and_synonyms` (FakeLLM captures the system prompt; synonyms with quotes/braces render safely); `test_method_and_fact_judge_prompts_unchanged`; `test_topic_rerank_query_uses_topic_synonyms_and_hyde` (FakeReranker records the query).
- [ ] Step 2: run — FAIL. Step 3: implement. Step 4: run — PASS (full suite + ruff).
- [ ] Step 5: commit `feat: topic and synonyms drive judging and reranking for topic claims`.

### Task 2: Citation closure in the shared tail

**Files:** Modify `src/citescout/pipeline/local.py` (`shared_tail` / a helper `citation_closure(board, accepted, toolbox, ...)`), `src/citescout/agent/run.py` if the agent tail needs the same toolbox handle, `src/citescout/config.py` (`ClosureConfig(enabled=True, max_accepted=15, k=10)` under `Settings.closure`; also an ablation flag `AblationConfig.use_closure: bool = True`), `src/citescout/trace.py` (closure stage in the trace), tests in `tests/test_local_pipeline.py`, `tests/agent/test_agent_run.py`.

**Behaviour:** after the main judge, take the accepted candidates (supports/partial; index or external nodes), call `toolbox.co_cited(nodes[:max_accepted], k)` (same filters/exclusions as every tool), drop nodes already judged, rerank and judge the new ones in one batch (same evidence rules), merge into the judged set before ranking; record a `closure` stage (count_in = accepted, count_out = new judged accepted). Skip entirely when nothing was accepted, the graph ablation is off, or `use_closure` is False.

- [ ] Step 1: failing tests — `test_closure_adds_cocited_classic` (tiny_index: an external work cited by three accepted papers, never found by search, is judged and recommended with evidence from its own abstract); `test_closure_skipped_when_nothing_accepted` (no extra judge call); `test_closure_respects_exclude_and_published_before`; `test_closure_off_by_ablation`; `test_closure_trace_stage`.
- [ ] Step 2: run — FAIL. Step 3: implement. Step 4: run — PASS.
- [ ] Step 5: commit `feat: citation closure over accepted papers for all modes`.

### Task 3: Topic ranking — accepted-set co-citation and new default weights

**Files:** Modify `src/citescout/pipeline/rank.py` / `src/citescout/pipeline/local.py` (co-citation for ranking = number of accepted papers citing the candidate, computed from the closure's co-citation counts; falls back to board co-citation), `src/citescout/config.py` (topic defaults: recency 0.05, venue_kind 0.05, ccf_tier 0.15, citations 0.15, in_field 0.30, co_citation 0.30), tests in `tests/test_rank.py`, `tests/test_config.py`, `tests/test_local_pipeline.py`.

- [ ] Step 1: failing tests — `test_topic_defaults_updated` (exact values; method/fact unchanged); `test_accepted_set_cocitation_ranks_classic_first` (a 1966 work cited by 5 accepted papers outranks a 2025 paper with none); `test_partial_kept_for_topic`.
- [ ] Step 2: run — FAIL. Step 3: implement. Step 4: run — PASS.
- [ ] Step 5: commit `feat: topic ranking uses accepted-set co-citation and graph-heavy weights`.

### Task 4: Benchmark runner and cases

**Files:** Create `scripts/bench/run_bench.py`, `tests/regression/bench/*.json` (cache_eviction and ssd_gc moved/copied + 6 new topic cases), `docs/bench/README.md` (how to run, how results are recorded); tests `tests/test_bench_runner.py` (runner logic with fakes).

**Interfaces:** `python scripts/bench/run_bench.py --cases tests/regression/bench --modes pipeline agent [--config PATH] --k 10 --out data/bench/<timestamp>/` → per case and mode: recall@10 (matched by `title_key`), rank of each expected paper, tokens, wall seconds, stop reason; writes `results.json` and a Markdown table `summary.md`; one Deps per run (paid cap applies); `--dry-run` lists cases without calling models.

**New cases (user to confirm; topic claims):**
- `lsm_tree.json` — "Log-structured merge trees are the dominant storage structure in modern key-value stores." → The log-structured merge-tree (O'Neil et al. 1996), bLSM (SIGMOD'12), LSM-trie (ATC'15), WiscKey (FAST'16), PebblesDB (SOSP'17), Monkey (SIGMOD'17), Dostoevsky (SIGMOD'18), SILK (ATC'19).
- `consensus.json` — "Replicated services rely on consensus protocols to agree on the order of operations." → The Part-Time Parliament (TOCS'98), Viewstamped Replication (PODC'88), Chubby (OSDI'06), ZooKeeper (ATC'10), EPaxos — There is more consensus in egalitarian parliaments (SOSP'13), Raft — In Search of an Understandable Consensus Algorithm (ATC'14).
- `kernel_bypass.json` — "Kernel-bypass dataplanes achieve microsecond-scale latency for datacenter applications." → mTCP (NSDI'14), IX (OSDI'14), Arrakis (OSDI'14), ZygOS (SOSP'17), Shinjuku (NSDI'19), Shenango (NSDI'19), Snap (SOSP'19), Caladan (OSDI'20).
- `rdma_kv.json` — "RDMA has been used to build fast in-memory key-value stores and transactional systems." → Pilaf (ATC'13), FaRM (NSDI'14), HERD (SIGCOMM'14), DrTM (SOSP'15), FaSST (OSDI'16), eRPC (NSDI'19).
- `pm_fs.json` — "Several file systems have been designed specifically for byte-addressable persistent memory." → BPFS (SOSP'09), PMFS (EuroSys'14), NOVA (FAST'16), Strata (SOSP'17), SplitFS (SOSP'19), ZoFS (SOSP'19).
- `serverless_coldstart.json` — "Cold-start latency is a major problem for serverless computing platforms." → Peeking Behind the Curtains of Serverless Platforms (ATC'18), SOCK (ATC'18), Firecracker (NSDI'20), Catalyzer (ASPLOS'20), Serverless in the Wild (ATC'20).

- [ ] Step 1: failing tests for the runner (recall/rank computation, summary table, dry-run, paid-cap handling) with fakes.
- [ ] Step 2: run — FAIL. Step 3: implement runner + case files + docs. Step 4: run — PASS.
- [ ] Step 5: commit `feat: topic-claim benchmark runner and cases`.
- [ ] Step 6 (controller): run the benchmark before (base commit) and after (Tasks 1–3) with the mixed setup (Qwen + DeepSeek judge); record both tables in `docs/superpowers/decisions/2026-12-12-tuning-results.md`.
