# Verified LLM suggestions — first measurement (2026-12-13)

Set: 21 SOSP '26 sentences (data/eval/curated_sosp26.jsonl), 206 findable citations, k = 10, DeepSeek for all roles, **vector search off for every arm** (GPU released). Run: data/eval/run-sosp26-suggest/.

| config | R@10 | MRR | found | tokens/claim |
|---|---|---|---|---|
| A6-nosuggest (pipeline) | 0.153 | 0.40 | 30 | 20.0k |
| A6-pipeline (+ suggest) | 0.147 | 0.51 | 29 | 22.2k |
| B-agent-nosuggest | 0.231 | 0.52 | 44 | 33.3k |
| B-agent (+ suggest) | 0.181 | 0.47 | 36 | 37.2k |
| ref: L0 DeepSeek alone (12-12) | 0.204 | 0.41 | 40 | 1.9k |

Result: suggestions as built do **not** raise recall (pipeline −0.006, agent −0.05; n = 21, differences of this size are within run-to-run noise, the agent especially).

Diagnosis (trace of sosp-12, kernel-bypass dataplanes; L0 found 5 of 8):
1. Suggest matched 8 of 10 proposals to index records (IX, ZygOS, Shenango, Arrakis, …), but only 2 of the authors' citations reached the judge: suggested candidates enter the board with hybrid 0 and lose to search candidates in rerank, so they are cut before judging.
2. Under the evaluation cutoff, `citations` and `in_field` are disabled (ruling R9 of Phase 3), removing 45 % of the topic ranking weight; classics judged "supports" (Shenango, NSDI '19) then tie with 2021–24 papers and recency puts them below.

Next: (a) suggested candidates are always judged (like closure candidates; ≤ 10 per claim); (b) under a cutoff, use citation counts as of the cutoff (citing papers dated before it, from the refs graph) instead of disabling the signal. Re-measure on the same set.

## `citescout scan` on a real paper (Llumnix, OSDI '24, arXiv 2406.03243)
`--max-claims 5 --max-audit 30`: 445 sentences, 107 citations checked (80 ok, 27 flagged), 254 claims detected / 5 searched, 161k tokens, 2.5 min. Report: data/eval/scan-llumnix-osdi24.md (local).
Works: on-target suggestions (vLLM, Splitwise, DistServe, Sarathi-Serve with verbatim evidence); venue differences only as notes; cost cap held.
False alarms to fix: (c) software/product entries (FasterTransformer, NCCL, Ray Serve, ChatGPT, …) reported ❌ not_found → classify non-paper bib entries as "not a paper, not checked"; (d) a real arXiv paper not found → also look up the DBLP+arXiv title table; (e) "Triton Inference Server" fuzzy-matched to another paper and flagged year/author → metadata_mismatch only on exact title matches, fuzzy → unverified with "closest record"; (f) repeated keys → summary by unique key first.
