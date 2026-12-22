# Why recall is low: data or search? (2026-12-19)

Sample: SOSP '26 random sample (9 papers, 24 sentences, 256 author citations), the slots-engine run of 2026-12-16 (answer key fixed). No DeepSeek calls; vector ranks from Qwen3-Embedding-8B on GPU 1, exact search over 3,203,332 papers; keyword ranks from the FTS index (BM25, sentence words OR-ed).

## Where the 256 author citations stand
| Group | Citations | Found |
|---|---|---|
| Not in the index | 31 | 0 |
| Indexed, thin data (no abstract, title-only external work, or no citation links) | 26 | 5 |
| Indexed with full data (abstract + vector + citation links) | 199 | 58 |

Data explains about 27% of the 193 misses (31 not indexed + ~21 thin). The other ~73% are papers with full data that the search did not surface.

## The 199 full-data citations, by how close the sentence text is to the paper
Best rank of the paper over the whole index, by vector search or keyword search on the sentence:

| Best rank | Citations | Found | In the rest of the paper's bibliography | One citation link from it |
|---|---|---|---|---|
| 1–100 | 79 | 45 | 33 | 44 |
| 101–1000 | 54 | 11 | 18 | 33 |
| beyond 1000 | 66 | 2 | 16 | 42 |

- Vector alone: 38 in top 20, 78 beyond 1000. Keyword alone: 26 in top 20, 96 beyond 1000.
- More context in the query helps little: + section title 40 in top 20; + paper title 44; + the citing paper's abstract makes it worse (21 in top 20, 105 beyond 1000).
- Hard cases are papers the sentence does not describe, e.g. "…inference workloads across chatbots, search, recommendation, copilots…" citing "Evaluating large language models trained on code"; "…cannot be built by reusing existing microservice systems for analytics…" citing "Resilient distributed datasets".

## Conclusion: three causes of the 193 misses
| Cause | Misses | Fix |
|---|---|---|
| Data: not indexed (31) or thin data (~21) | ~52 | ML venues; web pages / tool docs |
| Ranking: text search has the paper in the top 100, the engine does not show it | 34 | consensus places (built), learned ranker |
| The sentence does not describe the paper (best text rank 101–1000: 43; beyond 1000: 64) | ~107 | signals beyond the sentence's words: the paper's own bibliography, or model knowledge of a field's standard papers (suggest_papers, an imagined abstract as the query) |

- A bigger or better embedding would not fix the third group: every one of these papers has a vector and an abstract.
- Reachable from the bibliography: 58 of the 66 hardest are in, or one citation link from, the rest of the paper's bibliography. A 70–100-paper bibliography is one hop from many thousands of papers, so whether this ranks them high is not measured yet (offline ranking test on the dev spots pending).
- Recall against the authors' list undercounts usable results: other suitable papers count as misses.

## Caveats
- The diagnostic searches ignore the 2026-09-28 cutoff, do not exclude the citing paper and do not limit the search scope, so ranks are slightly pessimistic.
- The one-hop counts look at up to 150 bibliography papers per sentence (an arbitrary subset for larger bibliographies): an undercount.
- Tune on the development spots only; SOSP '26 stays the final measurement (this note already uses its sentences as examples).

## Offline bibliography test (40 broad dev spots, 132 author papers, warm bibliography)
Gold in the rest of the paper's bibliography: 98 (cited at another spot). Hybrid top 10 today: 12; the bibliography's papers ranked by keyword match, top 10: 45; reaching the 50 scored candidates: 31 today, 52 with 20 places for bibliography-linked papers; papers merely linked to the bibliography (≥2 links, 297k in the neighbourhood): 1 — not used.

## Dev run: current defaults vs new options (2026-12-19)
40 broad dev spots, warm (the paper's other references as the .bib), slots mode; each run capped at $0.15 and stopped there (16 and 17 spots); 16 spots paired. New = use_bib + category_suggest + rerank_pool_topic 80.

| | Defaults | New options |
|---|---|---|
| Author citations found (of 51) | 15 | 19 |
| Shown papers: author's choice / linked / co-cited / no evidence | 15 / 47 / 28 / 30 | 19 / 54 / 30 / 17 |
| Shown: CCF-A / last 3 years / ≥20 cites a year (of 120) | 76 / 56 / 71 | 78 / 52 / 86 |
| Tokens | 423k | 399k |

4 spots better, none worse. Small sample; the full bibliography held the gold for 14 of 16 spots (optimistic: a draft's .bib is partial). Title-in-query check on all dev spots (vector top 50: 106 → 98 with the title) — kept off.

## Extended dev runs and the decision (2026-12-19)
32 paired broad dev spots (warm, full .bib): defaults 24 / 97 author citations found, new options 29 / 97; 5 spots better, none worse; shown papers with no citation evidence 74 -> 53 (of ~222); tokens 805k -> 790k; median time per spot 40 s -> 47 s. Half the .bib (17 spots): 19 -> 23 of 68. Decision: use_bib, category_suggest and rerank_pool_topic=80 on by default (commit 5569d0c). DeepSeek for these runs: ~$0.84.

## Complete comparison (all 40 broad dev spots, full .bib) — data/eval/slots/compare-recall-40.md
Before → after: author citations found 29 → 33 of 132 (Recall@10 22% → 25%), MRR 0.285 → 0.326, spots with ≥1 hit 16 → 19, 5 spots better / 1 worse; author's choice or reasonable alternative 69% → 75% of shown, no citation evidence 31% → 25%; CCF-A 65% → 70%, ≥20 cites/yr 47% → 54%, last 3 years 25% → 24%; $0.40 → $0.39; median 40 → 50 s per spot.

## Preference presets (17 broad dev spots, new defaults) — data/eval/slots/compare-pref-17.md
| | no preference | Recommended | Recent top venues |
|---|---|---|---|
| Author citations found (of 68) | 25 | 21 | 22 |
| MRR | 0.494 | 0.480 | 0.569 |
| Spots better / worse vs none | — | 2 / 5 | 1 / 4 |
| Author's choice or reasonable alternative | 84% | 83% | 85% |
| CCF-A / last 3 years of shown | 70% / 45% | 75% / 49% | 78% / 52% |
Decision: no preset becomes the default (both lower strict recall); the preference stays a user option, off by default. Run-to-run noise: the same configuration gave 23 and 25 on these spots.

## Second random SOSP '26 sample on the current engine (2026-12-20) — data/eval/run-sosp26-random2/
10 new papers (drawn at random from the 27 not used before), 27 sentences (up to 3 per paper; ≥5 citations, ≥3 in the index), 202 author citations, 187 in the index. LLM cache off; all of 2026-12-19/20 defaults (bibliography channel without a .bib here, category question, pool 80, GPU reranker, per-thread search, 8 slots at once).

| | Dec 16 sample (older engine) | Dec 20 sample (current) |
|---|---|---|
| Papers / sentences | 9 / 24 | 10 / 27 |
| Author citations / in index | 256 / 225 | 202 / 187 |
| Found | 63 (28%) | 49 (26%) |
| Recall@5 / @10 | 0.189 / 0.272 | 0.192 / 0.267 |
| MRR | 0.565 | 0.423 |
| Shown papers | 506 | 241 |
| Author's choice / reasonable alternative / no evidence | 12% / 48% / 40% | 20% / 52% / 28% |
| Invented | 0 | 0 |
| Seconds per sentence (mean) | 139 | 66 (median 63, p90 122) |
| DeepSeek per sentence | $0.0229 | $0.0207 |

Different papers: recall is not comparable spot for spot. Two sentences returned nothing: s26b-18 (an engine miss: "high-level frameworks" treated as the authors' own observation) and s26b-04 (garbled GROBID text, a test defect). Shown CCF-A 75% (authors 85%), last 3 years 19% (authors 31%).
