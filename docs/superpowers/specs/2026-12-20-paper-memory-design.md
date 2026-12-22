# Paper memory and the shared prompt prefix (design, 2026-12-20)

## Why
Finding references for a whole paper (a scan, or Finds section by section) was a series
of unrelated API calls: the `.bib` was re-read per request, the authors were barely used,
nothing the user decided was remembered, and every DeepSeek call paid full price for
context the paper's other calls share. A paper should have one memory, used by every
step, and put at the front of every prompt so DeepSeek's prefix cache serves it.

Measured: DeepSeek reports `prompt_cache_hit_tokens`; a repeated 738-token prompt hit 512
tokens from cache on the second call. Our client recorded only `total_tokens`.

## Goals
- One `PaperMemory` per project, built from the LaTeX source without a model call:
  title, abstract, authors, the system's own names, section headings, the `.bib`
  (each entry matched once to an index paper), the authors' own earlier papers.
- Every DeepSeek call of a paper starts with the same text: the paper context. Only the
  call's instructions and its sentence / spot follow. The prefix is byte-identical across
  a paper's calls (stable order, no per-spot content), so the prefix cache serves it.
- Steps use it: slot analysis (own observation vs claim needing a citation), retrieval
  (bibliography channel, own-work channel labelled "your own work", rejected papers not
  suggested again for the spot), the ReAct agent (sees the bibliography and own papers).
- User decisions feed back: inserted papers count as in the bibliography at once;
  rejected ones are not offered again for the same spot.
- Token accounting records cache hits and misses; cost uses the hit price for hits.
- The memory survives server restarts (stored per project on the user's machine).

## Non-goals
- Remembering answers to open claims across spots (the "same claim twice" gap): measured
  first in the whole-paper test, built later only if worth it.
- Sending anything new to DeepSeek beyond the paper context (title, abstract, author
  names, bibliography titles: text the user's own draft already contains).

## Approach (chosen)
1. `citescout.pipeline.paper_memory`: `PaperMemory` (pydantic) + `build_paper_memory(ctx,
   index)`; `render()` -> the stable context text (title, abstract, authors, own names,
   bibliography titles sorted by key, capped at 150, the authors' own papers capped at
   30). Built once per project version (hash of the files), cached in RAM and on disk
   (`~/.local/share/citescout/papers/<project-hash>.json`).
2. A context variable `paper_prefix` set by `find_slots` / the scan for the duration of
   the request. `OpenAICompatLLM.complete_json` and `complete_tools` put it first in the
   system message: `prefix + "\n\n" + system`. The local LLM response cache key includes
   it. Evaluation items without a project have no prefix (unchanged behaviour).
3. Usage: `count_tokens` also sums `prompt_cache_hit_tokens` / `prompt_cache_miss_tokens`;
   `EvalConfig` gains the hit price; reports show the hit share.
4. Own-work channel: index papers whose author list contains a paper author (surname +
   first initial) and shares a co-author or the field; added as candidates with the tag
   `own_work` (shown as "your own work"), never forced into results.
5. Decisions: the feedback records (`insert` / `reject`, already stored locally per
   request) are folded into the project's memory: inserted -> bibliography set,
   rejected -> excluded for that spot's anchor in this paper.
6. Agent: the prefix gives it the bibliography and own papers; `search_bib` becomes one
   of its tools.

Alternatives considered: per-spot "closest bibliography entries" in the prompt (more
focused, but different per spot, so no prefix caching); a separate model call to
summarise the paper (costs a call, and the abstract already does this).

## Measure
Whole-paper test: one SOSP '26 paper with its real arXiv LaTeX source, every `\cite`
removed, a random half of the real `.bib` kept; whole-file scan with and without the paper
memory. Report spots detected, existing entries reused, missing papers found, own papers,
reasonable alternatives, invented (0), time, DeepSeek cost, cache hit share.
