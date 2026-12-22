# SOSP '26 on the current build (slots engine), 2026-12-16

Set: the 21 SOSP '26 sentences of `data/eval/curated_sosp26.jsonl` (206 citations in the index; oracle R@10 0.896).
New config `S-slots` (commit dd634be): the slots engine on the whole sentence, every slot searched, candidates of all slots merged in rank order.
Run: `data/eval/run-sosp26-slots/` (DeepSeek, Qwen3-Embedding-8B vectors on, native tool calls, 0 errors, 648k tokens ≈ $0.26).
Scored with the same report code as the 2026-12-12 run (`eval report --no-audit`); the older rows are the 12-12 run, on the index of that day.

| config | R@5 | R@10 | MRR | hits in top 10 | tokens/sentence | s/sentence |
|---|---:|---:|---:|---:|---:|---:|
| L0 DeepSeek alone (12-12) | 0.129 | 0.204 | 0.415 | 40 | 1.9k | 16 |
| A1 keyword (12-12) | 0.089 | 0.153 | 0.335 | — | 15.8k | 39 |
| A6 pipeline (12-12) | 0.135 | 0.206 | 0.513 | 39 | 18.8k | 47 |
| B agent (12-12) | 0.108 | 0.168 | 0.456 | — | 29.7k | 57 |
| **S-slots (12-16)** | 0.133 | **0.228** | **0.514** | **44** | 30.9k | 59 |

Per sentence vs A6: slots better on 7, A6 better on 3, tie on 11. All slot results are index records (no invented references).

R@10 by topic (A6 / L0 / S-slots): eBPF 0.14 / 0.14 / 0.22; microkernel 0.21 / 0.39 / 0.29; KV cache 0.05 / 0.32 / 0.27; CXL 0.24 / 0.17 / 0.21; GPU profiling 0.24 / 0.06 / 0.19.

## Reading
- Best R@10 and MRR so far on this set, but n = 21: a gain of +0.02 R@10 (5 more hits) is within run-to-run noise. The index also grew since 12-12 (workshop and preprint tiers, more abstracts), so the gain is not the engine's alone.
- The slots engine was built for one citation spot at a time; these items are whole sentences with 5–20 citations. Three weaknesses show:
  1. **Missed slot:** sosp-14 ("Any inefficiency … straggler GPUs, or network bottlenecks …", 7 citations) got no slot at all; sosp-03 one slot with one result.
  2. **Enumerations under-split:** 11 of 21 sentences got a single slot even when they list several systems or topics (sosp-17: 20 citations, 1 slot, 0 hits), so one slot's ~10 candidates must cover the whole list.
  3. **Escalation rarely fires:** the agent ran on 5 of 21 sentences; slots that found something weak are not escalated.
- Where the sentence names concrete systems (eBPF, KV cache), slots beats the pipeline clearly; on broad "body of work" sentences (GPU profiling, CXL) the pipeline's single wide search still does a little better.

## Next
- Slot analysis: one slot per enumerated item or system family; a "background claim" slot for sentences like sosp-14 instead of no slot.
- Escalate weak open slots (few judged-supporting candidates), not only none_found.
- Same-day A6 rerun to separate engine gain from index growth (≈ $0.16).

## Leakage check of the model (2026-12-16)
The DeepSeek API now lists `deepseek-flash` and `deepseek-v4-pro`; requests to `deepseek-chat` are answered by `deepseek-flash`.
- Self-reported knowledge cutoff: "October 2023" (self-reports are unreliable; the probes below are the evidence).
- Title probes (temperature 0, "do not guess"), script `scratchpad/sosp26/probe.py`:
  - Controls: XRP (OSDI '22), Pond (ASPLOS '23), PagedAttention (SOSP '23) and ghOSt (SOSP '21) are known, with correct venue, year and first author. LithOS (SOSP '25, Oct 2025) is not known.
  - All 11 SOSP '26 source papers: not known.
- Reading: the model's knowledge ends before late 2025, so the SOSP '26 papers (Sept 2026) are not in its training data. The index side is controlled separately (cutoff 2026-09-28 and the source paper excluded).
- Caveat: the 12-12 runs called `deepseek-chat` too; whether the alias pointed to the same model then is not recorded, so old-vs-new comparisons should be rerun on the same day.

## Random SOSP '26 sample on the fixed engine (2026-12-16, commits 1fa0e6a, 762fab2)
New set `data/eval/sosp26_random.jsonl`: 10 papers drawn at random (seed 2026) from the 37 SOSP '26
papers never used before (the 15 of the first set are excluded: their sentences were read while
designing the fixes); per paper up to 3 sentences with the most citations (>= 5, >= 3 in the index),
GROBID extraction from the proceedings PDF split by DOI. 24 sentences (one dropped: wrong page range),
256 author citations, 209 in the index (oracle R@10 0.92). Run `data/eval/run-sosp26-random/`, 0 errors,
1.40M tokens ≈ $0.55, 139 s per sentence.

| | R@5 | R@10 | all results | MRR |
|---|---:|---:|---:|---:|
| S-slots (fixed engine) | 0.168 | 0.245 | 0.282 (55 of 209 found) | 0.460 |

By kind of sentence:
- Lists of named systems: s26r-22 (fuzzers: LangFuzz, Jsfunfuzz, ...) 8 of 9; s26r-18 (verification at several layers) 6 of 6; Lion's "verified kernels, file systems, ..." 4–5 of 12–26.
- Broad "prior work on X improved Y" sentences: s26r-14 (model serving, 25 citations) 1; s26r-08 (LLM inference workloads, 16) 0; s26r-05/06 (LLM kernel generation) 0.
- Cost grows with the number of slots: s26r-20 made 12 slots and 15 agent steps for 1 hit.
No baseline was run on this set (L0 / A6), so these numbers stand alone.
