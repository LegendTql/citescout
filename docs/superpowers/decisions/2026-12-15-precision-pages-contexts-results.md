# Content check, page answers, citation-context retrieval: results (2026-12-15)

Plan: `docs/superpowers/plans/2026-12-15-precision-pages-contexts.md`. Engine commits `05a1ec7`..`2d5a2ae`
(1,637 tests at `3b70447`). User, 2026-12-15: "you should go on with these three engine changes"
(DeepSeek limit $2 for measurement; about $1.04 used).

## What was built

1. **Citation-context retrieval** for open spots: a full-text index over the phrases that precede
   citation markers in 6,201 parsed papers (555,983 contexts; about 33 ms per query), queried with
   the sentence and with the last 8 words before the citation position; the works cited there join
   the candidate board.
2. **Content check** on `found` named results: one small model call asks whether the paper fits what
   the sentence says; a clear mismatch makes the result `check_needed` (and so sends it to the
   agent); after a rejection only an explicit "yes" for another candidate keeps `found`. Author
   spots with several equally matching works are `check_needed`.
3. **Page answers**: the agent can answer with a web page that earlier papers cited for the name.
4. Also in this round: up to 10 candidates for an open spot (was 5), and the scan no longer asks
   for citations in the abstract.

## Clean result: the same 168 fresh held-out spots, three engine versions

Contents of these spots are still unread. Scores count spots whose reference is in the index.
0 errors in every run.

| | Before routing | Routing | This round |
|---|---|---|---|
| Named: top suggestion correct (69) | 0.36 | **0.46** | 0.43 |
| Named: "found" but wrong | 0.19 (13) | 0.26 (18) | 0.22 (15) |
| Named: ended as a web-page answer (of 112) | 7 | 8 | 11 |
| Spots whose reference is a web page, answered with a page (37) | not measured | 11 | 14 |
| Open: authors' reference in top 5 (42) | **0.31** | 0.24 | 0.19 |
| Open: in top 10 | 0.31 (≤ 5 returned) | 0.24 (≤ 5 returned) | 0.29 |
| Tokens per named / open spot | 4.6k / 15.1k | 8.5k / 18.9k | 8.8k / 18.2k |

Routing → this round, spot by spot: named 1 gained, 3 lost; open (top 5) 1 gained, 3 lost.
By type (hits routing → now): name 26 → 26 of 45 (found-but-wrong 9 → 7); authors 2 → 2 of 7
(found-but-wrong 4 → 1); class 8 → 8 of 26; claim 2 → 0 of 12; term 1 → 0 of 9; described work
3 → 2 of 8. The agent ran on 68 spots (was 62): 9 found, 4 page answers, 24 check needed, 31 nothing
found; 35 used all six steps (was 38).

## Development spots (tuned on; 60 spots)

Named top-1 0.72 → 0.72; "found" without a hit 10 → 8 of 43; web-page answers 0 → 5 (page precision
0.80); agent runs at the step limit 13 → 9. Open top-5 0.57 → 0.64, top-10 0.71 (14 spots).
Free check without a model: the phrase search alone has the authors' reference in its top 20 for
17% of open development spots with the sentence as the query, 22% with the words before the spot
added.

## What the numbers say

1. **Confident wrong answers on named spots fell** from 26% to 22%, most clearly for "X et al."
   (4 → 1 of 7). That was the aim of the content check, and it is a modest step, not a fix.
2. **Top-1 accuracy on named spots did not improve** (0.46 → 0.43, within the spot-by-spot noise of
   1 gained / 3 lost). Some correct answers are now "check needed" instead of "found".
3. **Page answers help a little**: three more of the 37 page-reference spots end with a page.
4. **Open spots did not improve, on two rounds of trying.** The citation-context retrieval adds
   little measurable recall, and top-5 is below the engine from before routing on this set
   (0.19 against 0.31), though on the other held-out set the order was reversed (0.24 → 0.35), so
   the differences are of the size of the noise. Returning ten results recovers part of it (0.29).
5. **The development set overstates again**: +7 points for open spots there, −5 on fresh spots.

## Recommendation

- Keep the content check, the author rule and page answers on: they make the answers more honest
  at no real token cost.
- Keep the citation-context retrieval on (it costs 30 ms) but do not count it as an improvement.
- Stop tuning open spots against "the authors' own reference in the top 5". Many valid papers
  exist for a general statement; the user's own review of 100 suggestions (2026-12-14) found the
  judge's "supports" verdicts almost always right. Measure open spots by whether the suggestions
  are acceptable (a human-labelled sample, as in `2026-12-14-human-labels-sosp26.md`), and treat
  exact-match recall as a secondary number.
- Next engineering steps should be chosen from what users hit in the extension tests, and from the
  release work (final test on the SOSP '26 sentences, README and docs, v0.1).

## Limits

- Model calls are not deterministic: on 42 open spots a difference of 2–3 hits is noise.
- Labels (named / open) are from an AI annotator; 38% of named and 25% of open fresh spots have
  their reference outside the index.
- The fresh spots have now been run three times (never read); they are still unseen in content but
  no longer a first-time test.
- This round's fresh run was much slower per spot in wall-clock time at equal token counts (API
  latency), which does not affect the scores.

## Rulings

- **R1** Tasks one after another in the shared working tree; reviews in parallel with the next task.
- **R2** The open path also queries the context index with the last 8 words before the spot (free
  check: +5 points of candidate recall).
- **R3** After a content-check rejection, `found` needs an explicit "yes" from another candidate.
- **R4** The scan skips abstract sentences for missing-citation detection, with a note; a heading
  ends an unterminated abstract.
- **R5** `open_k` default 10 at the user's request ("add show more and upper limit").

## Files

Runs (not in git): `data/eval/slots/run-dev5`, `run-fresh-r3` (paired with `run-dev4`,
`run-final-fresh`, `run-fresh-v1`).
