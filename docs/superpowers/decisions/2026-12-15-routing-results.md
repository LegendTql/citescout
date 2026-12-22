# Routing and escalation: results and rulings (2026-12-15)

Plan: `docs/superpowers/plans/2026-12-14-routing-escalation.md` · Spec: `docs/superpowers/specs/2026-12-14-routing-escalation-design.md`
Branch `data-index`, engine commits `2acfeba`..`fc83941` (1,562 tests at `fc83941`).
User decision (2026-12-14): "route by slot type, escalate by outcome"; DeepSeek limit $3 for measurement.

## What was built

- An author-surname index (12.1M rows, built in 99 s) and its use for "X et al." spots.
- Route recording on every result (`context`, `lookup`, `search`, `agent`).
- Open search: queried with the sentence, top 5 kept; a term whose lookup finds nothing falls back to search.
- A ReAct agent for one spot (`agent/slot_agent.py`): ten tools, 6 steps / 15k tokens / 45 s;
  it can only answer with records it was shown.
- Escalation: spots ending `none_found` or `check_needed` go to the agent; its answer passes the
  existence check, the cutoff and exclusion guard, and the identity check or the judge before it
  can be `found`. On for `find`, off for whole-paper `scan` unless `--escalate`.
- A two-agent variant (`agent_mode = "pair"`): a sceptical verifier may reject the searcher's answer.
- Vector search switched on for the final runs (the embedding job finished: 3.2M vectors).

## The clean result: previous version against this one, same 168 fresh held-out spots

These spots were never run or read before; their contents are still unread. "Previous" is commit
`db95db0` (the slots engine before this round, vectors off). Scores count spots whose reference is
in the index. 0 errors in every run.

| | Previous | Routing + agent + vectors |
|---|---|---|
| Named spots: top suggestion correct (69) | 0.36 | **0.46** |
| Named spots: "found" but wrong | 0.19 (13) | 0.26 (18) |
| Named spots: tokens per spot | 4.6k | 8.5k |
| Open spots: authors' reference in top 5 (42) | **0.31** | 0.24 |
| Open spots: in top 3 | 0.26 | 0.19 |
| Open spots: tokens per spot | 15.1k | 18.9k |
| Open spots: seconds per spot | 182 | 65 |

- Named: 8 gained, 1 lost. Seven of the eight gains came through `lookup → agent`.
- Open: 3 gained, 6 lost, all on the `search` route. The open-search change did not help here.
- By type (hits previous → now, of those in the index): name 20 → 26 of 45; class 11 → 8 of 26;
  claim 2 → 2 of 12; term 0 → 1 of 9; described work 3 → 3 of 8; authors 2 → 2 of 7; fact 0 → 0 of 4.
- Per route, this version: `lookup` alone 51 spots, 20 of 34 right, 2.5k tokens; `lookup → agent`
  40 spots, 9 of 21 right, 9.7k tokens; `search` 37 spots, 9 of 30 right, about 21k tokens.
- The agent ran on 62 of 168 spots: 6 ended `found`, 24 `check_needed`, 32 `none_found`;
  38 used all 6 steps.

## The other measurements, and how much to trust them

| Set | Named top-1: before → after | Open top-5: before → after | Trust |
|---|---|---|---|
| 60 development spots (tuned on) | 0.55 → 0.72 | 0.57 → 0.57 | low: tuned on these |
| 111 comparison spots (old engine 0.21 / 0.41) | 0.43 → 0.48 | 0.24 → 0.35 | medium: I studied the failures of this set to design the fixes |
| 168 fresh spots | 0.36 → 0.46 | 0.31 → 0.24 | high |

Open spots over the two held-out sets together (91 with the reference in the index): 25 hits
before, 27 after. The open-search change is, on this evidence, no improvement.

## Single agent against the two-agent variant (51 escalated fresh spots)

| | Single | Pair (searcher + sceptical verifier) |
|---|---|---|
| Correct (29 with the reference in the index) | 10 | 9 |
| Ended as `found` | 4 | 8 |
| "found" but wrong | 1 | 2 |
| Verifier rejections | n/a | 1 |
| Tokens per spot | 13.3k | 15.1k |

The verifier rejected one answer in 51 spots; the differences are within run-to-run noise. The
two-agent variant costs 14% more tokens and shows no benefit. Default stays `single`.

## What the numbers say

1. **Escalating named spots to the agent works**: +10 points on clean spots, for about 4k more
   tokens per named spot. The gain is real but smaller than the development set suggested
   (0.55 → 0.72), a reminder that tuned-on numbers overstate.
2. **Confident wrong answers went up** (0.19 → 0.26 on named spots). The author index and the
   agent produce more `found` results, and not all are right: "X et al." has 4 of 7 found-but-wrong.
3. **The open-search change did not help**, and open spots remain the weakest part: about one in
   four of the authors' own picks is in the top 5. The judge confirms 66% of the suggestions as
   supporting the sentence, so many misses are other valid papers, but that is the judge's view.
4. **The two-agent variant is not worth its cost here.**
5. **The agent wastes steps** where the answer is a web page or not in the index (38 of 62 runs
   reached the step limit).

## Recommended next steps

1. Cut confident wrong answers on named spots: check that the chosen paper matches what the
   sentence says (one small call on `found` results), and for "X et al." require a content match
   or a single candidate before `found`. Measure on development spots first.
2. Let the agent answer with a web page (from "how others cite it") and stop early when the
   lookups return only pages.
3. Open spots: the route is not the problem, retrieval and ranking are. Try the reranker on the
   merged candidate list and the citation-context evidence ("papers cited for this kind of
   claim") before changing prompts again; revert `open_query`/`open_k` only if a development run
   says so.
4. Keep the fresh spots unread and use them once more as the paired check after 1–3.

## Costs

Development runs $0.51, smoke tests $0.02, comparison run $0.78, fresh run $0.80, previous-version
baseline $0.54, pair run $0.30: about $2.95 of the $3 limit.

## Limits

- Labels (named / open) are from an AI annotator. 38% of the fresh named spots and 25% of the open
  ones have their reference outside the index and are not scored.
- "Previous" ran with vector search off and "now" with it on, so the table measures the whole
  round, not routing alone. On the development spots vectors added 3 points for named spots.
- The USENIX relink rebuilt the keyword index while one development run was in progress.
- 42 open spots is a small sample: 13 against 10 hits is not a significant difference by itself.
- DeepSeek may have seen the papers in training.

## Rulings made during the build

- **R1** `scan` does not escalate by default (about 150 spots per paper); `find` does.
- **R2** `route` / `agent` fields stay off the API schema; the extensions needed no rebuild.
- **R3** Web-search answers are carried as records and verified like index records, so a web
  record can be `found` only after the existence check, the guard and the identity / judge check.
- **R4** The 235 pilot spots were used for error analysis, so the final measurement was split into
  a paired run on the comparison spots and a clean run on fresh spots.
- **R5** Final runs with vector search on.
- **R6** The remaining budget went to a previous-version baseline on the fresh spots (a git
  worktree at `db95db0`) and the single-against-pair run, instead of more tuning.
- Controller fixes outside the task loop: batch commits when building the author table (a crawler
  was writing to the same database); the `authors` source label missing from an ordering table
  (found by a real-index smoke test, crashed author spots); an author spot with several works and
  no content match is `check_needed`.

## Deferred items

- No full-text tool: `needs_full_text` spots are not escalated.
- `check_resume` refuses to resume run directories made before the escalation flags existed.
- Re-embed abstracts added after their rows were embedded; extend the context index to the new
  USENIX workshop PDFs; rebuild `titles.sqlite`.
- Minor review findings are listed per task in the build ledger.

## Files

Runs (not in git): `data/eval/slots/run-dev3`, `run-dev4`, `run-final-cmp`, `run-final-fresh`,
`run-fresh-v1`, `run-fresh-pair`; spot files `spots_fresh.jsonl`, `spots_fresh_escalated.jsonl`,
`spots_pilot_cmp.jsonl`.
