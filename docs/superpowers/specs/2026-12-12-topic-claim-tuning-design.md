# Topic-claim tuning — short design

**Status:** approved by the user on 2026-12-12 ("yes, change to DeepSeek" — judge on DeepSeek, Qwen for the rest, then this tuning step).
**Extends:** `2026-12-11-local-index-agentic-retrieval-design.md` (v2, §6.1 claim types, §7 ablations, §8 evaluation).

## Why
First live runs (2026-12-12) on the cache-eviction sentence: retrieval put 8 of the 12 expected papers into the 50 judged candidates, but

- the judge checked the sentence's wording ("cache eviction") and rejected classics phrased as "page replacement" / "buffer management" (Qwen: ARC, LIRS, LRU-K, 2Q, TinyLFU, LRB all "no"; DeepSeek better but still ARC "no");
- the reranker scored everything 0.01–0.14 against the vague sentence, so it could not separate classics from noise;
- ranking only sees judged papers, and classics cited by many accepted papers (Belady, 2Q, ARC) were never pulled in.

Measured (recall of the 12 in the top 10): Qwen judge 1/12 (pipeline), 0/12 (agent); DeepSeek judge 3/12, 5/12. SSD case: Hu et al. #1 (pipeline) / #2 (agent) with DeepSeek.

## Approach (topic claims only; method/fact unchanged)
1. **Topic-aware analysis:** `ClaimAnalysis` gains `topic` (a short noun phrase) and `synonyms` (≤ 5 alternative names, e.g. "cache replacement", "page replacement", "buffer management", "cache admission").
2. **Topic-aware judging:** the topic judge question becomes "Is this paper a contribution to <topic> (also called <synonyms>)?"; evidence rules unchanged (verbatim span, ≥ 3 words or a digit; title-only allowed for topic).
3. **Topic-aware reranking:** for topic claims the rerank query is `topic + synonyms + hypothetical abstract`, not the raw sentence.
4. **Citation closure:** after judging, the works co-cited by the accepted ("supports"/"partial") papers are added (`co_cited` over up to 15 accepted nodes, k = 10), judged in one extra batch, and ranked with the rest — classics cited by the accepted set enter even if search never found them.
5. **Topic ranking weights:** `partial` kept; co-citation is counted over the accepted set; default topic weights in_field 0.30, co_citation 0.30, ccf_tier 0.15, citations 0.15, venue_kind 0.05, recency 0.05.
6. **Benchmark:** a small runner and 6 more topic cases from the systems field (user to confirm the expected lists), reporting recall@10 per case, mode and model setup — used to tune and to report, not as pass/fail unit tests.

## Constraints
All v2 guarantees stay (papers only from tools, verbatim evidence on the exact paper, gate, BibTeX from records). Judge on DeepSeek costs money: the benchmark runner caps claims per run (`max_paid_claims`) and reuses one Deps.

## Calls
The six extra benchmark topics and their expected papers are Claude's proposal from the systems literature; the user confirms or edits them.
