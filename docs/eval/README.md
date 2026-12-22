# Evaluation guide

`citescout eval` measures how well CiteScout finds the references a paper really cites, and how much of what it recommends is real. It compares the ablation presets on three kinds of items and writes one Markdown table per kind.

All commands take `--config <file>` (default settings otherwise). Datasets and runs live under `data/eval/`.

## 1. Build the datasets

```bash
# Paper-level: title + abstract -> reference list (from the index)
citescout eval build-papers --venues OSDI --venues SOSP --years 2022 2026 --n 60 \
    --out data/eval/papers.jsonl

# Sentence-level: citing sentences from arXiv LaTeX sources of indexed papers
# (at most 1 download per 3 s; sources are cached in data/eval/arxiv-src)
citescout eval build-sentences --venues OSDI --venues SOSP --years 2022 2026 \
    --papers 40 --per-paper 10 --out data/eval/sentences.jsonl

# Topic cases: tests/regression/bench/*.json (citescout.bench.load_cases)
citescout eval build-topics --cases tests/regression/bench --out data/eval/topics.jsonl

# Title table for the L0 baseline and the fabrication audit (one-off, ~1 GB parse):
# every DBLP record (CoRR and USENIX included) plus, optionally, the arXiv OAI
# harvest parts (part_*.jsonl.gz); dblp.dtd must sit beside dblp.xml.gz
citescout eval build-titles --dblp data/dblp/dblp.xml.gz \
    [--arxiv-parts DIR] --out data/index/titles.sqlite
```

Sampling is deterministic (`--seed`, default 13). Each item carries a `split`: `heldout` when its source paper is dated on or after `eval.heldout_after` (default 2025-07-01, after the model's likely training data), otherwise `seen`. Topic cases have no split.

## 2. Run

```bash
citescout eval run --configs A1-keyword --configs A6-pipeline --configs B-agent \
    --limit 100 --dataset data/eval/sentences.jsonl --out data/eval/run
```

- Presets, in table order: `L0-llm-only` (LLM proposes titles from memory, then each is checked; shown first), `A0-web`, `A1-keyword`, `A2-+vectors`, `A3-+graph`, `A4-+reranker`, `A5-+claimtypes`, `A6-nosuggest`, `A6-pipeline`, `A7-suggest`, `B-agent-nosuggest`, `B-agent`, `B-agent-suggest`, `B-agent-noselfcheck` (14 presets). Verified LLM suggestions (the model names papers; only those matching an index record become candidates) are off by default (`use_suggest = false`): `A7-suggest` and `B-agent-suggest` turn them on and are the presets that measure them. `A6-pipeline` and `B-agent` run the defaults, so they match `A6-nosuggest` and `B-agent-nosuggest` (kept so older run commands still reproduce; for example the SOSP '26 run of 2026-12-12); `B-agent-noselfcheck` also follows the default (suggestions off). `A1`-`A5` keep `use_suggest = false`, so the cumulative ablation is unchanged. `run.json` records, per config, the resolved mode and all ablation flags, and the report header shows `suggest on/off` per config.
- `--limit` is required: runs use paid model calls and bypass `max_paid_claims`. The command prints items x configs before it starts.
- Item sample: each split is shuffled with `--seed` (default 13), the splits are interleaved (seen, heldout, seen, ...) and the first `--limit` items are taken, so the same dataset, seed and limit always give the same items, whichever configs you run. The command prints the split counts.
- The LLM response cache is off during `eval run` (a cached call counts 0 tokens and ~0 s, which would make tokens, $ and seconds depend on run order); `--use-llm-cache` turns it on for cheap reruns and the report says so.
- Every invocation is recorded in `<run>/run.json` (models, embedding model, LLM cache, seed, limit, held-out date, index path and modification time, dataset paths and sizes, start time); the report prints it.
- The dataset must exist, and `L0-llm-only`, the `A1`-`A6` presets (including `A6-nosuggest`) and the agent presets need the index (exit 2 otherwise). `L0-llm-only` checks each proposal against the index, then `eval.titles_path` (the title table, default `data/index/titles.sqlite`; a warning is printed when it is missing), then Crossref. A confirmed proposal carries the matched record (node, DOI, title key), so L0 is scored like the other configs; proposals that are the source paper or dated after its cutoff are dropped.
- Each item runs as a single claim (no claim detection).
- Runs are resumable: results append to `<run>/results.jsonl` and finished (config, item) pairs are skipped. Pairs that ended in an error are skipped too; use `--retry-errors` to run them again. A row whose item text changed since it ran (rebuilt dataset) is re-run, with a warning. Only `eval run` and `eval judge` ever rewrite their own files (to drop a half-written last line); `judge`, `label-sheet` and `report` only read `results.jsonl`.
- `--concurrency` (default 4) sets parallel pairs.

## 3. Judge

```bash
citescout eval judge --out data/eval/run \
    --dataset data/eval/papers.jsonl --dataset data/eval/sentences.jsonl
```

Labels every top-10 recommendation that is not a ground-truth hit as yes / partial / no (cache `<run>/judge.jsonl`, resumable). `--dataset` is repeatable (pass every dataset the run used; rows with no matching item are counted in a warning). Failed judge calls are not cached: the command prints "N pairs not labelled; rerun to retry". The judge is the same model as the pipeline judge, with a different prompt and no access to the ground truth; kappa against your labels is the check on it. L0 recommendations that were found fabricated count as wrong without a judge call; unverified ones are not judged.

## 4. Label sheet, labels, kappa

```bash
citescout eval label-sheet --out data/eval/run \
    --dataset data/eval/papers.jsonl --dataset data/eval/sentences.jsonl --n 100
# fill the human_label column (yes / partial / no) of <run>/label_sheet.csv
citescout eval kappa --sheet data/eval/run/label_sheet.csv
```

The sheet is blind (no judge label shown); the answer key is `labels_key.json` beside it. `kappa` prints agreement and Cohen's kappa (3-class and binary) and writes `<run>/kappa.json`, which the report then quotes. Truth hits are labelled "yes" by construction, so `kappa` also reports the same figures over only the pairs the judge labelled (`*_judged`); the report quotes those first.

## 5. Report

```bash
citescout eval report --run data/eval/run \
    --dataset data/eval/papers.jsonl --dataset data/eval/sentences.jsonl
```

Writes and prints `<run>/report.md`: the run metadata from `run.json`, then per item kind one row per config with n, R@5/10/20, MRR, P@10, fabricated %, steps, tokens, $ and seconds per claim, gate-dropped recommendations per claim, and errors; repeated for `seen` and `heldout` when both exist. Error rows count as 0 in the quality metrics.

- Each table uses only the items every config in it ran. When the configs ran different item sets, a second table shows each config on all of its own items (not comparable across configs) and the report names the common-set size.
- Under each table: the oracle R@10 (the most any config can reach with 10 recommendations), the truth coverage (the share of each item's references that resolved to index records), the venue mix, and the number of recommendations equal to the excluded source paper (expected 0).
- P@10 is shown only when the judge labelled every non-hit top-10 recommendation of that config in that table; otherwise an em dash and a coverage note. It needs `eval judge`.
- Fabricated % = fabricated / (exists + fabricated) over the table's recommendations, with unverified ones counted separately. The audit re-checks every non-L0 recommendation (index node or DOI, else the title through the index, the title table and Crossref) and keeps L0's run-time verdicts; `--no-audit` skips it (L0's stored verdicts are still shown). Local and agent configs are 0 % by construction when every recommendation is an index record. A0-web recommendations verified through arXiv or DBLP may appear unverified or fabricated under the audit's lookup chain, so the rate is an upper bound.
- `--kappa PATH` reads another kappa.json (default `<run>/kappa.json`).

R@20 exceeds R@10 only when a config returns more than 10 recommendations; with k = 10 they are equal. Result rows with no matching item in the given `--dataset` files are dropped and counted in a note.

## Leakage rules

- Every item is searched with `published_before` = the source paper's publication date (else 1 January of its year), so later work cannot be returned: search results, graph links (references, citing papers) and co-citation are cut off.
- Ranking under the cutoff: recency is measured from the cutoff year; the whole-graph citation counts (`citations`) and in-field counts (`in_field`) are disabled, because today's counts include later citations (trace notes `citations disabled: evaluation cutoff` and `in_field disabled: evaluation cutoff`). Graph-neighbour ordering still uses whole-graph in-field counts. Evaluation ranking therefore differs slightly from production ranking.
- The source paper itself is excluded by node, lowercase DOI and title key.
- Ground truth matches by node, DOI or title key; only recommendations that passed the existence gate are scored, and nothing is re-ranked or filtered by the evaluation.
- Report `heldout` separately from `seen`: a gap suggests memorised papers.
- The judge never sees the ground truth.

## Cost

Measured: about 15-35k DeepSeek tokens per claim for the pipeline and agent presets. The report estimates cost with 85 % input / 15 % output tokens at `eval.price_per_mtok_in` / `_out` (defaults $0.27 / $1.10 per million), about $0.39 per million tokens blended.

| per config | tokens per 100 claims | approx. cost |
|---|---|---|
| pipeline / agent presets | 1.5-3.5 M | $0.60-1.40 |

`$/claim` in the report covers the pipeline's own DeepSeek calls only: not the evaluation judge (a few cheap calls per non-hit recommendation, run once per pair across configs) and not any paid web-search API. `L0-llm-only` makes one call per claim, and `A0-web` and `A1`-`A5` skip parts of the pipeline, so they cost less per claim than `A6-pipeline` and the agent presets. The suggest presets (`A7-suggest`, `B-agent-suggest`) add one fast-model call per claim (more in the agent when it chooses `suggest_papers`). All fourteen presets over 100 claims therefore cost at most about 14 x $1.40 = $20 and in practice less; read `$/claim` for the real figure. Network use is limited to the model API, Crossref (L0 checks and the audit), the web sources (A0-web) and arXiv (dataset build).

## Changes

- Verified suggestions (`suggest_papers`): off by default (`use_suggest = false`) after the first measurement showed no gain for about 2k extra tokens per claim; they stay off until Phase 4b makes them effective. `A7-suggest` and `B-agent-suggest` measure them; `A6-pipeline`, `B-agent` and `B-agent-noselfcheck` follow the default (suggestions off), so `A6-pipeline` = `A6-nosuggest` and `B-agent` = `B-agent-nosuggest` again (the `-nosuggest` names stay for reproducibility). Rows labelled `A6-pipeline` / `B-agent` from runs made while suggestions were on by default (their `run.json` shows `suggest on`) correspond to the new `A7-suggest` / `B-agent-suggest`. New `run.json` files record `use_suggest` per config; older ones lack it and render without the suggest marker.
