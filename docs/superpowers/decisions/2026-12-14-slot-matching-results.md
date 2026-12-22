# Slot matching: pilot results and rulings (2026-12-14)

Plan: `docs/superpowers/plans/2026-12-14-slot-matching.md` · Spec: `docs/superpowers/specs/2026-12-14-slot-matching-design.md`
Branch `data-index`, last engine commit `db95db0` (1,485 tests pass). `slots` is the default mode (user decision, 2026-12-14).

## What was measured

A "spot" is one place in a published paper where the authors put a citation. We remove the
citation, hand the engine the sentence and the position, and check whether it gives back the
authors' reference. Papers published after the test paper are hidden from the index.

- 54 papers from the citation study; 20 are development papers (used for tuning), 34 are held out.
- 648 spots were built (12 per paper); an AI annotator labelled each as *named* (the citation
  belongs to a named system, a term, "X et al." or a described work) or *open* (a class of
  work, a claim, a fact).
- Pilot sample: 291 held-out spots (150 named, 141 open). The cost stop ended the run after
  235 of them: all 150 named and 85 open. 0 errors.
- "Cold" = the draft's bibliography is empty. "Warm" = the paper's own bibliography is given,
  minus the removed reference when it is cited nowhere else.
- Old engine (`pipeline` mode) for comparison: 111 of the same spots (56 named, 55 open), cold.

Cost: tuning runs ≈ $0.30, new-engine pilot $1.74, old-engine comparison ≈ $0.94; total ≈ $2.98
of the $3 limit (DeepSeek, $0.40 per million tokens measured).

## Results on held-out spots

Scores count only spots whose reference is in our index.

### Named spots (150; reference in the index for 107)

| | Top suggestion is the authors' reference | Confident and wrong | Tokens per spot | Seconds per spot |
|---|---|---|---|---|
| New engine, cold | 0.43 | 0.16 | 5.0k | 10 |
| New engine, warm | 0.47 | 0.13 | 4.8k | 9 |

- Warm: "you already cite this" was right 18 times out of 19 (precision 0.95) but fired for
  only 21% of the spots where the reference was already in the bibliography.
- Status counts, cold: found 66, check needed 29, nothing found 40, needs a non-paper source 8,
  needs the full text 7.
- 34 of the 150 references are web pages (manuals, product pages). The engine returned a page
  for 23 spots; half of those matched the authors' page (page precision 0.50).

By what the citation attaches to (cold, reference in the index):

| Attaches to | Spots | Top suggestion correct |
|---|---|---|
| A name (system, tool, benchmark) | 62 | 0.53 |
| A term | 18 | 0.44 |
| "X et al." | 14 | 0.29 |
| A described work, no name | 12 | 0.08 |

### Open spots (85; reference in the index for 74)

| | Authors' reference in the top 5 | Judge confirms the suggestion | Suggestions per spot | Tokens per spot | Seconds per spot |
|---|---|---|---|---|---|
| New engine, cold | 0.23 | 0.73 | 3.2 | 17.3k | 100 |
| New engine, warm | 0.27 | 0.73 | 3.2 | 17.3k | 102 |

The top-5 score counts only the authors' own pick. For "for example" citations many papers
would be equally right, so this score understates quality; the judge's 0.73 is the other view.

### New engine against the old one (same 111 spots, cold)

| | New engine (`slots`) | Old engine (`pipeline`) |
|---|---|---|
| Named, top suggestion correct (42 spots) | **0.43** | 0.21 |
| Named, a wrong paper shown first | 4 of 42 as "found" | 23 of 42 |
| Named, tokens per spot | **4.2k** | 17.9k |
| Open, authors' reference in the top 3 (49 spots) | 0.22 | **0.35** |
| Open, in the top 5 | 0.24 | **0.41** |
| Open, in the top 10 | 0.24 | **0.47** |
| Open, suggestions per spot | 3.2 | 10.6 |
| Open, tokens per spot | 17.0k | 24.8k |
| All 111 spots, tokens | **1.17M** | 2.37M |

- Named spots: the new engine is right twice as often, for a quarter of the tokens, and it
  rarely presents a wrong paper as found (it says "check needed" or "nothing found" instead).
- Open spots: the old engine is better. Of the 49 spots, 9 were hit only by the old engine
  (the reference was at rank 2–4) and 1 only by the new one.

## Why the new engine loses on open spots

The open path already calls the old engine's search (`find_for_claim_local`), with two changes:

1. it searches with the short "property" text the slot analysis wrote, not the sentence;
2. it keeps at most `need_max` suggestions (about 3).

Since the old engine wins even within the top 3 (0.35 against 0.22), the shorter list is not
the whole cause: the rewritten query loses information. Both changes should be undone or
softened, and measured on the development spots.

## Why named spots fail

From the 24 held-out named spots with status "nothing found" and the reference in the index:

- **"X et al." (6 of 14 such spots found nothing):** lookup by author surname is weak.
- **The name is not in the paper's title:** BFTSim → "BFT protocols under fire", LSVD →
  "Beating the I/O bottleneck: a case for log-structured virtual disks", Kondo, LimaRec. The
  "how others cite it" index helps only when earlier papers cited the work by that name.
- **Terms and described work labelled as named:** "filling holes left in a predefined
  skeleton", "tunnel heads". These need an open search by content.

None of these was tuned on; the held-out set is still clean.

## Recommendation

1. Keep `slots` as the default. It is the better engine for named spots, which are the
   majority, and it is honest when unsure.
2. Fix the open path on the development spots: search with the sentence plus the property,
   and return the top 5 with confirmed papers first (the slot's `form` still says how many
   to insert). Expected cost to measure: about $0.30.
3. Send named spots that find nothing, and all term / described-work spots, to the open
   search as a fallback, marked "check needed".
4. Add an author-surname lookup for "X et al." spots (surname + publication before the
   cutoff + cited by the draft's neighbours).
5. Re-run the same 235 held-out spots once after 2–4 (about $1.50). After that the set is
   no longer unseen; the SOSP '26 / OSDI '26 sentences remain as the final test.

## Limits of this measurement

- Labels (named / open, attaches-to) are by an AI annotator; they were not human-checked.
- Rules V1–V8 came from all 54 papers, including the 34 held-out ones. The engine's tuning
  used only the 20 development papers. SOSP '26 / OSDI '26 are the only fully unseen test.
- 29% of named and 13% of open references are outside the index (web pages, books, venues
  we do not hold) and are excluded from the scores.
- Scoring artefacts counted as misses: the same work under another title or as an ungrouped
  preprint twin; a later paper about the named thing.
- 56 open spots of the sample were not run (cost stop). The with / without "how others cite
  it" index comparison was not run (no budget left).
- DeepSeek may have seen these papers in training.

## Rulings made during the build

- **R1** Build order T1–T6, T8 (scan), T7 (extensions), so the API types were generated once.
- **R2** A bibliography title matches a name only on the whole title, the title head, or the
  cite key. Precision over recall, because this step answers without searching.
- **R3** A named thing is ranked by evidence that a paper *introduces* the name (title head,
  "we present X", how others cite it, cited by the other candidates), not by how many
  sources agree.
- **R4** The context index excludes the paper under test and its twins.
- **R5** Resolver round 2: expand with the references most cited by name-hit papers; title
  acronyms; same-head later paper is a follow-up; weak-only evidence returns nothing.
- **R6** Software names with no introducing paper are left to the model proposal and to pages.
- **R7** In slots mode `--bib FILE` still writes BibTeX; the draft is given with `--project`.
- **R8** An existing citation is flagged "names X, entry is Y" only if the cited paper does
  not cite X and is not a survey. Misses over false accusations.
- **R9** The indexed name is the run of up to three name-like tokens before the marker.
- **R10** `find_slots` takes `context_before` / `context_after` for the first and last sentence.
- **R11** New status `check_needed`; "found" on the named path needs a verified identity.
- **R12** A fact is confirmed only if the quoted evidence contains the sentence's number.
- **R13** One extra targeted fix pass after the final review (four findings on the default path).
- **R14** In slots mode the paid-scan guard compares estimated tokens, not call counts.
- **R15** `focus_at`: only the sentence and slot at the given position are filled. Cut the
  pilot cost several-fold; also what "cite at cursor" needs.
- **R16** Per-sentence limit: 8 open slots, 24 named slots, the focused slot always filled.
- **R17** Old-engine comparison on an interleaved 150-spot file with a $0.90 stop (111 spots
  ran), to stay inside the $3 limit.

## Deferred small items

- `load_labels` should ignore rows marked `skip`.
- The ready-made `\cite{}` command lists only the first candidate of an "examples" slot.
- Scoring: group preprint twins and same-work-other-title before counting a miss.
- Misspelt names ("Leval" for "L-Eval") are not matched.
- OpenAlex lookups during search hit the rate limit ("circuit open"); open spots take ~100 s.

## Files

- Spots and labels: `data/eval/slots/spots.jsonl`, `labels.jsonl`, `spots_pilot.jsonl`,
  `spots_pilot_cmp.jsonl` (not in git).
- Runs: `data/eval/slots/run-pilot-slots/`, `run-pilot-pipeline/`, `run-dev1/`, `run-dev2/`.
- Re-compute: `citescout eval slots-report --run data/eval/slots/run-pilot-slots --run data/eval/slots/run-pilot-pipeline --split test`.
