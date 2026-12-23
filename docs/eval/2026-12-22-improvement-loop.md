# The improvement loop: goal, measures, budget

Status: agreed 2026-12-22. The owner set the budget at about 15 full paper runs ($30)
and asked for honest results only (see "Integrity").

The loss analysis of TensorDex run 3 and LLM-42 run 1 showed where the authors'
citations are lost and where the wrong or unneeded ones come from. This document turns
that into a goal, a way to measure each change cheaply, and a fixed loop. The state of
the loop (what was tried, what it cost, what it changed) is kept in the ledger at the
end. That ledger is what a new session reads to go on.

## Goal

On papers CiteScout has not seen, write more of the citations the authors chose, at
the sentence where they chose them, and fewer citations the authors would not write.
Wrong citations should not appear at all.

## Measures

One scorecard per run, computed from `eval cite-score`:

| Measure | Definition | TensorDex run 3 | LLM-42 run 1 |
|---|---|---|---|
| **Recall** (main) | the authors' (sentence, work) pairs written at that sentence (verdict "author" or "author, other place") | 46 of 148 | 13 of 73 |
| Extras | citations written at sentences the authors left uncited | 53 | 84 |
| No evidence | citations at the authors' sentences with no citation link to their works | 18 | 14 |
| Wrong | citations labeled wrong: the wrong person, the wrong work for a name, or a quote that does not support the sentence | at least 2 known ("He et al.") | not labeled |
| Written | all citations written | 143 | 127 |
| Cost | DeepSeek, one fresh run | $1.38 | $2.01 |

The scorecard also gives the stage where each lost pair was lost (no spot, never
retrieved, retrieved only for another sentence, rejected by the judge, supporting but
not chosen, chosen but not written) and recall by how many works the authors cite in
the sentence (1, 2 to 4, 5 or more). Today these come from scratch scripts that
disagree by up to 3 pairs on LLM-42. The scorecard fixes one definition.

## Targets

On the two development papers:

- **Recall:** at least half of the authors' pairs on each paper (the owner's target,
  2026-12-22): TensorDex at least 74 of 148, LLM-42 at least 37 of 73. LLM-42 is the
  harder one: 23 of its 73 pairs are web pages and 16 of its 48 works are not in the
  index, so it needs about 30 of its 50 paper pairs and some of the pages.
- **Extras:** TensorDex at most 30, LLM-42 at most 45.
- **Wrong:** none among the "certain" citations.

On two unseen papers, measured once at the end: recall higher and extras no higher
than the engine as of 2026-12-22 gives on them.

## Budget

- **Envelope:** $30 of DeepSeek in total, set by the owner as about 15 full paper runs
  (one run of one paper costs $1.40-2.25). A replay that calls no model costs nothing
  and does not count.
- The ledger adds up the spend after every run. Every run carries `--max-usd`.
- The loop stops when the envelope is used up.

Most rounds should cost little because model replies are recorded and replayed (see
"Harness"): a round pays only for the prompts its change alters.

| Tier | What changed | How it is measured | Cost of one round (both papers, estimate) |
|---|---|---|---|
| 0 | selection, order, counts, writing rules | replay: every reply comes from the recording | $0 |
| 1 | what the judge sees (author spots, the paper's pool of works) | replay: only the new judge calls are paid | $0.10-0.40 |
| 2 | retrieval (page search, citation graph, queries for list items) | replay: the judge calls for new candidates are paid | $0.20-0.80 |
| 3 | the sentence analysis prompt | replay: the analysis and the sentences whose spots changed are paid | $0.60-1.60 |
| 4 | confirmation | a fresh run, nothing reused | $1.40-2.00 per paper |

## Harness: built first, at no cost

1. **Recorded replies.**
   - A fresh test run records every model reply, the search agent's turns included,
     into `data/eval/whole_paper/<Name>-replies.sqlite`
     (built: `cite --record` / `--replay`, the test script's `--replay`). It reuses none of
     them, so its cost and time are still those of a first run.
   - A replay run reuses the recorded replies and asks the model only for prompts
     that changed. It reports how many replies it reused, how many it asked for, and
     what they cost.
   - The recording key leaves out the session's running view and the bibliography
     delta. Both depend on the order in which spots finish, so with them in the key
     every rerun would miss.
   - Search-query vectors are recorded too (`RecordedEmbedder`). The provider returns
     slightly different vectors for the same text from call to call (up to 0.002 in a
     dimension, measured 2026-12-22), which moved the papers at the edge of a search's
     top results; two replays of the same code then judged different batches and
     asked about 1 batch in 6 again (13 of 113 calls in one section).
   - The judge's verdict on each paper is kept on its own as well, and a replay takes
     it from there: a change that adds or removes one paper of a claim no longer
     makes every later batch of that claim new. A verdict reused this way was given
     in another batch of the same claim; replays are compared with replays, and fresh
     runs confirm.
   - Reranker scores are recorded too (`RecordedReranker`): a replay that asked the
     model nothing still took about 25 minutes a paper and 12 cores of a shared
     machine, mostly the CPU reranker. A replay now takes about 11 minutes.
   - The test script and the replays run with a fixed hash seed (`PYTHONHASHSEED=0`):
     with a random one, the order of Python sets broke ties between equal scores
     differently in each process, and one paper at the edge of a spot's candidates
     changed between two replays of the same code (9 of 10 in common at several
     LLM-42 spots).
   - Two replays side by side compete for the CPU; a spot that needs 95-105 s on a
     quiet machine then passes its 150 s limit and ends with no search (3 TensorDex
     spots in the reference replay, round 4). Replays are compared only when neither
     has such a spot.
2. **Scorecard** in `eval cite-score`: the measures above, the stage of each lost
   pair, and recall by sentence size (built: runs write `.citescout/spots.json`; the
   re-score of the baseline runs gives the same counts as before: TensorDex 46 of 148
   pairs, by size 25 of 38, 7 of 38, 14 of 72; LLM-42 13 of 73, by size 7 of 16, 5 of
   43, 1 of 14).
3. **Labels.** An independent reader, a Claude subagent that costs no DeepSeek money,
   labels each written citation as right, too much, or wrong. Labels are kept per
   (sentence, work) in `<Name>-review/labels.json` and reused; each round labels only
   the citations that are new (built: `scripts/eval/label_pack.py pack|merge|count`,
   the rubric the readers get is `scripts/eval/label_rubric.md`). A
   reader sees the sentence, its paragraph without citations, where the bracket stands
   and the work (title, authors, year, venue, abstract or address); not the run, the
   version, the engine's reason or the score. The authors' own choices are labelled
   too, unannounced, as a check on the readers: of the first 63, 62 were "right" and
   1 "too much".
4. **The "in the index" count of the ground truth** also checks the arXiv id and other
   versions of a work. Today it checks the title only, so 3 of LLM-42's works were
   reported missing that are in the index under another title (32 of 48, not 29).
   This changes the reported ceiling only: the scorer already matched those works by
   version, so recall does not move.
5. **A local git branch** with one commit per kept change, so a rejected change is
   undone cleanly. It is not pushed.

## The loop

Each round:

1. Take the largest open loss from the scorecard (the stage and the pattern).
2. Write the hypothesis and the expected change in counts in the ledger before
   touching code.
3. Change the code and add a unit test. The full suite and ruff must pass.
4. Replay both development papers at the cheapest tier that exercises the change.
5. Keep the change if recall rises while extras and wrong do not. Otherwise revert
   it, and note why.
6. Add a ledger row: the change, its tier, the cost, the measures before and after,
   kept or reverted, and the commit.

After every 5 kept changes, or every $8 spent, run one development paper fresh. That
shows whether the replayed numbers hold with new model replies. At the end, run the
unseen papers.

**Integrity** (asked for by the owner; it comes before every target)

- Every number comes from a run that was really made, with its log and
  `cite-score.json` archived. Reverted and failed rounds are recorded too.
- The authors' citations recorded in `ground_truth.json`, the `--before` cutoff, the
  exclusion of the scanned paper and the scorer's definitions are never changed to
  raise a number. A scorer bug is fixed only with a test, said in the ledger, and
  every earlier run is re-scored with the same scorer.
- Nothing from the test papers goes into prompts, code, config, the index or
  CiteScout's memory: no names, keys, titles or sentences of them, and no special case
  for one paper or one sentence (`tests/test_prompts_quote_no_test_paper.py` must
  pass). Only general fixes, which follow from a pattern seen on both papers or from a
  rule.
- The labels (right, too much, wrong) come from independent Claude subagents who are
  not told which version wrote a citation.
- The unseen papers' citations are not looked at before the final measurement.
- A change that raises the counts but makes the output worse for a user (wrong,
  misleading, harder to check) is not kept.

**Rules**

- The owner's rules in `CLAUDE.md` apply unchanged. A change to one of them is asked
  for, not made.
- No GPU (the owner's choice since 2026-12-22): queries are embedded by the provider
  API and the reranker runs on the CPU, as in the baseline runs.

**Stop** when the targets are met, the budget is used up, or 4 rounds in a row keep
nothing. Then report to the owner.

## Queue

The starting order, from the loss analysis:

1. **Fixes A-D:**
   - author spots go to the judge;
   - fix `key_words` and use the member test for prior-work phrases;
   - order by citation count and put the paper's own works first;
   - cite a name the paper only mentions at its first mention in each section.
2. **The paper's pool of works** for claim, category and prior-work spots. Up to 35
   pairs were retrieved, but only for another sentence.
3. **General techniques as categories**, and dense background lists.
4. **Page search** for named software, products and datasets: 50 of the authors'
   citations are pages, and 7 were written.
5. **Classic origins** through the citation graph.
6. **Analyzer gate (E)** and the count for each reason.
7. **`.bib` escaping** of non-ASCII characters in titles (the raw "σ" that stopped
   LLM-42 from compiling).
8. **Representative members** (from the labels of rounds 0 and 1a): category picks
   the readers called wrong have a median of 11 citations (16 of 20 under 50); right
   ones 301 (11 of 62 under 50); every category work the authors chose has 189 or
   more. A category ("2-5 representative works") writes members with real impact.
9. **The scope of a "prior works" phrase**: the analysis words it without the paper's
   domain ("works demonstrating that delta compression can be highly effective in
   reducing storage footprint" in a paper on model storage), so the judge accepts
   delta compression of backup data; the readers call those wrong (TensorDex
   problem definition, 3-4 per run).
10. **Basic field concepts** in LLM-42's background (normalization, FFN, GEMM,
   AllReduce, prefill/decode, greedy decoding) get recent papers that only use the
   concept: most of its wrong "likely" citations, all at sentences the authors left
   uncited.

No recording exists yet: the earlier runs used `--no-cache`, which saves nothing. So
the first measurement is one fresh, recorded run of both development papers after
the harness and round 1 (about $3.50). From then on, rounds replay.

## The instruction that runs the loop

The owner starts the loop with Claude Code's `/goal` command and the text below
(3,297 characters; the limit is 4,000). After each turn a small model checks the
condition, so every turn ends with the ledger row and the scorecard. If the goal is
cleared (by `/clear`, or a context overflow), giving the same command again goes on
from the ledger.

```text
/goal CiteScout's whole-paper results reach the targets of docs/eval/2026-12-22-improvement-loop.md, measured honestly by its scorecard: recall of at least 50% on each paper, that is on TensorDex at least 74 of 148 authors' sentence-work pairs written at their sentence and at most 30 extras, on LLM-42 at least 37 of 73 and at most 45 extras; no wrong "certain" citation; then, measured once at the end, on two unseen papers recall higher and extras no higher than the engine of 2026-12-22. Stop early and report when the trace shows that a target cannot be reached by general fixes (give the evidence; never bend a rule to reach it), when the next paid run would take this goal's DeepSeek spend past $30 (about 15 full paper runs; a replay that calls no model is free), when 4 rounds in a row keep nothing, or when a decision is mine (a CLAUDE.md rule, or trading recall against extras).

Integrity comes before every target:
- every number comes from a run that was really made, with its log and cite-score.json archived; reverted and failed rounds are recorded too;
- never change the authors' citations recorded in ground_truth.json, the --before cutoff, the exclusion of the scanned paper, or the scorer's definitions to raise a number; a scorer bug is fixed only with a test, said in the ledger, and every earlier run is re-scored with the same scorer;
- nothing from the test papers goes into prompts, code, config, the index or CiteScout's memory: no names, keys, titles or sentences of them, no special case for one paper or one sentence (tests/test_prompts_quote_no_test_paper.py must pass); only general fixes that follow from a pattern on both papers or from a rule;
- the labels right / too much / wrong come from independent Claude subagents who are not told which version wrote a citation;
- the unseen papers' citations are not looked at before the final measurement;
- a change that raises the counts but makes the output worse for a user (wrong, misleading, harder to check) is not kept.

How to work: start every turn by reading that document; its ledger says what was done and what comes next. Order: (1) the free harness: recorded model replies keyed without the session view and the bibliography delta, the scorecard in eval cite-score, the labels; (2) round 1, fixes A-D; (3) one fresh recorded run of both papers; (4) the queue, each round at the cheapest tier that tests it. Each round: hypothesis and expected counts in the ledger first; code change plus test; full suite and ruff pass; replay both papers; keep only if recall rises and extras and wrong citations do not, otherwise revert and say why; ledger row with change, tier, cost, before and after, kept or reverted, commit. A fresh run of one paper after every 5 kept changes or every $8 spent.

Allowed: code changes; local commits on the branch improve-loop (never push or merge); picking two recent systems papers with LaTeX source on arXiv as the unseen ones; paid runs within the budget, each with --max-usd and its cost added to the ledger; embedding through the provider API and the reranker on the CPU, never the GPU. The owner's rules in CLAUDE.md stay as they are.

End every turn with the latest ledger row, the total spent so far and the current scorecard in plain counts, so the goal can be checked.
```

## Ledger

| Round | Date | Change | Tier | Cost | TensorDex recall / extras / wrong | LLM-42 recall / extras / wrong | Kept | Commit |
|---|---|---|---|---|---|---|---|---|
| 0 | 2026-12-22 | baseline: TensorDex run 3, LLM-42 run 1 | 4 | $3.39 | 46/148, 53, wrong 6 (certain 0), too much 18 | 13/73, 84, wrong 23 (certain 2), too much 7 | - | 188371e |
| 1a | 2026-12-22 | Fixes A-D, measured by a free replay of the baseline runs' kept work (frozen journal, today's selection and writing; the judge asked only for the author spots kept in memory): A author and study spots go to the judge (`ORIGIN_WORK_SYSTEM`, authors shown); B key words join word forms and split hyphens, a prior-work paper needs one key word of the phrase; C categories and old prior work by citation count; D a name the paper uses or measures against is cited once per top section, labels ("Name vanilla:") always | 0 | $0.00 (LLM-42: 16,539 tokens) | 48/148 (1: 25/38, 2-4: 7/38, 5+: 16/72), 40, wrong 7 (certain 0), too much 14 | 15/73 (1: 7/16, 2-4: 5/43, 5+: 3/14), 79, wrong 25 (certain 0: "He et al." x2 gone, Song/Yuan/Zhang kept), too much 5 | not as it is: wrong +1 and +2. The new wrong ones: three speculative-decoding papers as members of the "decode" phase (B: "decode" and "decoding" are one word now), PM-LSH for "tree-based" (B: hyphen split), another backup-storage paper for a model "prior works" phrase (C), TokenWeave for AllReduce. Parts tested one by one next (1c) | 263d7c4 |
| 1b | 2026-12-22 | Fresh recorded run of both papers with round 1 as committed (263d7c4); replies kept in `<Name>-replies.sqlite`, run archived in `<Name>-review/r1b/` | 4 | $3.06 (TensorDex $1.33 + $0.01 search, 37 min, 825 replies; LLM-42 $1.71 + $0.01, 42 min, 1,016 replies) | 45/148 (1: 23/38, 2-4: 5/38, 5+: 17/72), 49, wrong 9 (certain 0), too much 4, right 132 | 12/73 (1: 7/16, 2-4: 3/43, 5+: 2/14), 71, wrong 19 (certain 0, tool page 1), too much 2, right 85 | (measurement) | 263d7c4 |
| 1c | 2026-12-22 | The parts of round 1 one at a time: free replays of the baseline runs' kept work, each with one part switched off (worktree switches, never committed). Without word forms: 48/44/8 and 15/76/23; without the hyphen split: 46/41/6 and 14/79/25; without one key word for prior work: 48/40/7 (7 fewer right) and 14/78/24; without the citation order: 47/40/6 and 15/79/26; citation order for categories only: 48/40/6 and 15/79/25 (recall/extras/wrong, TensorDex then LLM-42) | 0 | $0.00 | see change | see change | the hyphen split (PM-LSH, a hashing method, written as "tree-based" because its index is a PM-tree) and the citation order of older prior work (much-cited backup-storage papers first at a model "prior works" phrase) are dropped; the rest kept, see 1d | - |
| 2 | 2026-12-22 | A category writes representative members only: at least 50 citations (`MIN_MEMBER_CITES`; the others are listed). Applied to the engine of round 0 and replayed on its kept work. The floor comes from the labels, not tuned per paper: members called wrong had a median of 11 citations (16 of 20 under 50), right ones 301, every member the authors chose 189 or more. Floors of 30 and 100 were replayed too: 30 left more wrong ones (LLM-42 10), 100 removed more right ones | 0 | $0.00 | 46/148 (=), 43 (-10), wrong 5 (-1), too much 10 (-8), right 113 (-5) | 13/73 (=), 64 (-20), wrong 9 (-14; certain 2), too much 5, right 87 (-9) | kept: recall the same, extras and wrong fewer (see the note on the keep rule) | 41e9d7d |
| 1d | 2026-12-22 | Round 1 narrowed, on top of round 2: A, B without the hyphen split (word forms joined; one key word for prior work), C for categories only, D | 0 | $0.00 (judge for author spots: a few thousand tokens) | 46/148 (=), 33 (-10), wrong 5 (=), too much 9 | 14/73 (+1), 58 (-6), wrong 9 (=; certain 0, was 2) | kept (LLM-42's ground truth now finds 2 more works in the index by arXiv id, harness item 4; re-scored, recall and extras of rounds 0, 2 and 1d are unchanged) | 41e9d7d |
| ref | 2026-12-22 | Reference replay of the 1b recordings with the code of rounds 2 and 1d (41e9d7d) and the harness that records query vectors (8f40c89): the base every later round is compared with on this sample. Its retrieval differs from 1b's own (the vectors of 1b were not recorded), so many prompts were new | 1 | $1.12 (TensorDex $0.50 + $0.01 search, 656 replies reused, 188 asked; LLM-42 $0.59 + $0.02, 778 reused, 255 asked) | 42/148, 41, wrong 7 (certain 0), too much 5, right 112, unsure 4 (128 written) | 12/73, 59, wrong 9 (certain 0), too much 2, right 82, unsure 2 (95 written) | (reference) | 8f40c89 |
| 4 | 2026-12-22 | A spot cut off by its time limit (150 s) is searched once more after the others are done. Found while comparing replays: a cut-off spot ends with no search at all ("check needed", nothing listed). The fresh run 1b lost 11 of TensorDex's 205 spots this way, 7 at sentences the authors cite (the 12-work ANN sentence, "prior works demonstrate that delta compression ...", the two named prior systems' clustering sentence), and 3 of LLM-42's 191; two runs side by side share the CPU reranker. A reliability fix: kept on that evidence; its effect on the counts shows in the next fresh runs, and replays now record reranker scores, so they rarely time out | 0 | $0.00 | (fresh run) | (fresh run) | kept | bdfb577 |
| ref3 | 2026-12-22 | The reference again, with the fixed hash seed (code bdfb577, the recording of 1b); no spot cut off by its time limit | 1 | $0.09 (TensorDex $0.04 + $0.01 search, 859 reused, 57 asked; LLM-42 $0.02 + $0.02, 1,040 reused, 7 asked) | 43/148, 42, wrong 7 (certain 0), too much 5, right 115, unsure 4 | 12/73, 60, wrong 9 (certain 0), too much 2, right 82, unsure 3 | (reference) | 3eeb9db |
| 3a | 2026-12-22 | The paper's pool first: at an open spot, the supporting papers the run writes for named things come first (`auto.paper_pool`) | 0 | $0.09 (TensorDex $0.03 + $0.01, 31 asked; LLM-42 $0.03 + $0.02, 11 asked) | 45/148 (+2), 41 (-1), wrong 5 (-2), too much 6 (+1), right 115 | 12/73 (=), 60 (=), wrong 9 (=), too much 3 (+1), right 81 | kept: the two pairs are the ones the hypothesis named (a prior system the paper names, written at "Recent works ..." and "While prior systems typically apply delta encoding ..."); on the frozen baseline work +2 and +1. LLM-42: its related-work "Recent advances" phrase writes other serving papers, none of them the authors' | f95a3f7 |
| 3b | 2026-12-22 | 3a, and the pool judged at open spots: each claim, fact, category or prior-work spot is offered at most 4 of the pool's works that share a key word of what it asks, rated with the spot's own question (`pipeline/pool.py`) | 1 | $0.14 (TensorDex $0.06 + $0.01, 55 asked; LLM-42 $0.05 + $0.02, 47 asked) | 46/148 (+1 on 3a), 41 (=), wrong 5 (=), too much 7 (+1), right 114 | 12/73 (=), 60 (=), wrong 9 (=), too much 3, right 81 | kept: the pair gained is the hypothesis's third sentence ("While prior works demonstrate that delta compression ..." now writes the named prior system); far below the +4 to +8 expected. LLM-42 unchanged: its pool works share no key word with its open spots' questions, or were not rated supporting. The other differences at TensorDex's line 72-73 categories are the run-to-run noise described under "How the counts are compared" | f95a3f7 |
| 3c | 2026-12-22 | 3b, and the pool at named spots without a reference: a name, term or study by its authors that found no reference is offered the pool's works whose title or abstract holds the name as a whole word (for authors, an author with that surname), and the origin judge chooses as for any named thing (`pool.origin_from_pool`) | 1 | $0.09 (TensorDex $0.03 + $0.01, 25 asked; LLM-42 $0.03 + $0.02, 24 asked) | 47/148 (+1 on 3b), 40 (-1), wrong 4 (-1), too much 7, right 114 | 13/73 (+1), 61 (+1), wrong 9 (=), too much 3, right 84 | not kept as it is: extras +1 on LLM-42. Gained, all labelled right: "Mistral" at its first mention in the evaluation (it was written at a later one, an extra), and "He et al." at the authors' sentence and again where the sentence takes their kernels. The extra: "attention" gets the Transformer paper (title "Attention Is All You Need") one sentence after it was written for "Transformer-based LLMs": the repeat rule counts a name or term once per section, not a work. Kept in the worktree for a rule that writes one work once per section for mere mentions | - |
| R1 | 2026-12-23 | Revision 1 from the placement study (3c27e3c; hypothesis below) | 3 | $2.72 (TensorDex $1.05 + $0.01, 798 asked; LLM-42 $1.65 + $0.01, 1,057 asked) | 44/148 (+1 on ref3), 35 (-7: 13 in captions and tables, 22 in text), wrong 6 (-1), too much 3, right 113 | 16/73 (+4), 91 (+31: 15 in captions and tables, 76 in text), wrong 35 (+26), too much 1, right 98 | not kept as it is: on LLM-42 extras in text and wrong citations rose. 31 of the 35 wrong are category examples at list items naming one technique or operator (top-k, top-p, temperature in one footnote: 14 works; attention, normalization, AllReduce: 12): later papers that work on the topic, 17 of them little-cited (revision 1 no longer cut those). The TensorDex introduction got fewer of the authors' sentences (4 of 127, ref3 6): its open spots ended uncertain, and 5 TensorDex spots and 1 LLM-42 spot timed out twice and were never searched. Revision 2 addresses these | - |
| R2 | 2026-12-23 | Revision 2 from the second study wave (5226e68; hypothesis below) | 3 | $2.74 (TensorDex $1.28 + $0.01, 861 asked; LLM-42 $1.44 + $0.01, 955 asked) | 42/148 (-1 on ref3, -2 on R1), 48 (14 in captions and tables, 34 in text, recounted from 12 and 36 by the part of each citation: -4 on ref3's 38, +12 on R1), wrong 7 (= ref3), too much 5, right 108 | 17/73 (+5 on ref3), 57 (14 in captions and tables, 43 in text: -17 on ref3), wrong 8 (-1 on ref3, -27 on R1), too much 4, right 84 | kept, revisions 1 and 2 together, with one caveat: TensorDex has 1 pair fewer than ref3. Of the 5 pairs it lost against R1, 1 is the predicted cost of 2 works per list item (a lossy-compression codec at its background list), 1 moved to the name's first mention in the evaluation (ZipNN), 3 are spots whose judge or analysis answered differently (LoRA, Cloudflare R2, SPFresh); it gained 4 elsewhere. Its 14 new extras in text are mostly two verdict or list-introduction sentences on "existing approaches" that got a body of earlier work (5 and 7 works), which the authors leave bare: revision 3. LLM-42's wrong citations at list items are gone (35 -> 8) | 5226e68 |
| R3 | 2026-12-23 | Revision 3 from the third study wave (c0aa4a1; hypothesis below) | 3 | $2.28 (TensorDex $0.95 + $0.01, 742 asked; LLM-42 $1.31 + $0.01, 908 asked) | 44/148 (+2), 35 (17 in captions and tables, 18 in text: -16), wrong 9 (+2), too much 5, right 90 | 18/73 (+1), 66 (16 in captions and tables, 50 in text: +7), wrong 10 (+2), too much 1, right 87 | not kept as it is: wrong rose on both papers and LLM-42's extras in text rose, against the hypothesis. What worked: TensorDex's two "existing approaches" sentences and its generic lists got nothing (extras in text 34 -> 18, the 2 wrong at a list of index kinds and at a verdict gone). What failed, from revision 3's own rules: an abbreviation of one technique in a list of baselines ("LSH") was read as an approach and got 3 later variants (3 wrong); a list introduction in the evaluation got 5 works (1 wrong); a contrast "whereas most X do Y" in the design got 5 (1 wrong), a premise stating how a well-known mechanism behaves got 3, and a general statement about sampling became a claim whose works do not state it (2 wrong). Revision 3b follows | c0aa4a1 |
| R3b | 2026-12-23 | Revision 3b (10a2ad5; hypothesis below) | 3 | $1.93 (TensorDex $0.87 + $0.01, 693 asked; LLM-42 $1.04 + $0.01, 762 asked) | 40/148 (-4 on R3, -2 on R2), 31 (19 in captions and tables or unplaced, 12 in text: -6 on R3), wrong 8 (-1 on R3, +1 on R2), too much 2, right 88 | 18/73 (= R3, +1 on R2), 53 (16 in captions and tables, 37 in text: -13 on R3, -6 on R2), wrong 5 (-5 on R3, -3 on R2), too much 4, right 80 | LLM-42 passes the written test on every count; TensorDex fails it by 1 wrong and 2 pairs against R2. Of TensorDex's 8 lost pairs, 4 are made up at the same sentences (SZ for ZFP and GPTQ for SmoothQuant at one list, ZipNN one line later, LoRA gained); of the rest, 1 is 3b's own (its contrast rule also dropped "Unlike an incremental vector index, where a split must ...", a contrast that takes a property from the other side: SPFresh), 1 spot was not found this time (S3 and R2 as storage backends), 2 are other picks at a body of work. The wrong that remain are mostly bodies of earlier work filled by search results (3 of 8 and 4 of 5): revision 3c | 10a2ad5 |
| R3c | 2026-12-23 | Revision 3c (2cf780b; hypothesis below): a body of earlier work takes the paper's own works only, when the judge rated one as supporting | 1 | $0.10 (43 asked per paper, the rest from the recording) | 40/148 (=), 31 (12 in text, =), wrong 5 (-3), too much 2, right 85 (-3) | 18/73 (=), 53 (37 in text, =), wrong 5 (=), too much 4, right 79 (-1) | kept, as predicted: the 3 wrong at the delta compression phrase went, with 3 search results labelled right next to the paper's own works (at it and at one other such phrase); no pair lost. LLM-42's "common practice" precedent has no own work among its papers and keeps its search results (4 wrong), as the owner's rule allows. Revisions 1-3c together, against the engine before the studies (ref3): TensorDex 43 -> 40 pairs, extras in text 38 -> 12, wrong 7 -> 5; LLM-42 12 -> 18 pairs, extras in text 60 -> 37, wrong 9 -> 5 | 2cf780b |

Spent on this goal so far: about $15.26 of $30 ($5.49 before revision 1). The rows above, from 1b on, add up to
$4.59 (round 0 was before the goal); the rest went to replays that were stopped or
served only to find the replay noise: $0.03 and $0.34 (replays stopped while the query
vectors were not yet recorded), about $0.15 (single-section replays), $0.15 (3a before
the reranker scores were recorded, 8 spots cut off), $0.10 (ref2), $0.05 (dbg2, the
timing logs), $0.06 (3a again before the hash seed) and a few cents for two replays
stopped for the hash seed.

### The keep rule for a change aimed at extras

The goal says a change is kept "only if recall rises and extras and wrong citations do
not". A change that only stops wrong or needless citations (round 2) cannot raise
recall, and the targets ask for fewer extras. Such a change is kept when recall does
not fall, extras and wrong citations do not rise, and at least one of them falls.
This reading is stated here and in the report to the owner; it is not used to keep a
change that trades recall for extras (that decision is the owner's).

### How the counts are compared

Two fresh runs of the same engine differ: round 1 scored 48/40 (TensorDex) and 15/79
(LLM-42) replayed on the baseline runs' work, and 45/49 and 12/71 in its own fresh run
(1b), because the model answers differently each time. So a change is judged on
replays: the baseline runs' kept work (frozen journal, for changes to selection and
writing), which is exact, and the recording of run 1b (every kind of change). Fresh runs
confirm, they do not decide.

A replay of the recording is not exact either, even with the vectors, the reranker
scores and the hash seed fixed. The papers chosen at a spot count as part of the
bibliography for the spots searched after it (`SessionRun.note_auto`, by design), and
spots run side by side, so which picks a spot sees depends on timing. Two replays of the
same code then differ by one paper at the edge of about 10 of 200 spots, which moves a
written citation at a few of them. The comparison therefore names the pairs a change
gained or lost and checks that they are the ones its hypothesis predicts; a difference
of one pair at an unrelated spot is noise.

### Can the targets be reached? (2026-12-22, after round 3)

Every pair of the authors' that the 3a replay did not write at its sentence (TensorDex
103, LLM-42 63, a few of LLM-42's twice) was shown to independent Claude reviewers, two
separate passes per paper, with the sentence and paragraph, the work (abstract, venue,
address, whether it is in the index), where the engine lost it and what the engine did
at that sentence; not which version made the run. Each was put in one class: a general
change could plausibly write this work here (`fixable_general`, with the change named),
one of many works that would serve equally (`authors_pick`), not findable from the
sentence (a blog post, an issue thread, a page not named), excluded by the owner's
rules, or unclear. The second pass was told to be strict about `fixable_general`.
Rubric, items and answers: `data/eval/whole_paper/<Name>-review/reach/`.

| | TensorDex | LLM-42 |
|---|---|---|
| written at their sentence (3a) | 45 of 148 | 12 of 73 |
| lost pairs reviewed | 103 | 63 |
| `fixable_general`, pass 1 / pass 2 | 40 / 36 | 24 / 20 |
| `fixable_general` in both passes / in either | 33 / 43 | 18 / 26 |
| `authors_pick`, pass 1 / pass 2 | 38 / 41 | 28 / 25 |
| not findable, pass 1 / pass 2 | 12 / 15 | 7 / 8 |
| excluded by the rules, pass 1 / pass 2 | 12 / 9 | 4 / 9 |
| same class in both passes | 88 of 103 | 51 of 63 |
| ceiling if every agreed pair were fixed / every pair either pass names | 78 / 88 | 30 / 38 |
| target | 74 | 37 |

LLM-42's target of 37 cannot be reached by general fixes: the pairs both passes call
fixable would bring it to 30 (41%), and even every pair either pass names, with nothing
lost, to 38. TensorDex's 74 needs 29 of the 33 agreed pairs. The changes the reviewers
name are many and small (about 40 different ones on TensorDex, each for 1 or 2 pairs);
three rounds aimed at the largest group gained 4 pairs on TensorDex and 1 on LLM-42.

### Round 1b: hypothesis (written before the run)

A fresh, recorded run of both papers with fixes A-D. Expected against the baseline:
recall about +2 on each paper (HNSW, NSG and p-stable LSH at the graph- and
hashing-based categories; Yuan's paper and labels kept), extras down by about 13 on
TensorDex and 5 on LLM-42, no wrong "certain" author citation. The model's replies
differ from the baseline's, so a few pairs either way are noise; the replayed counts
of round 1a are the like-for-like comparison. Cost about $3.40 for both papers.

### Round 3: hypothesis (written before the replays)

Where the pairs of the fresh runs (1b) were lost: TensorDex 25 found only for another
sentence (19 index works), 10 rated supporting but not chosen, 48 never found;
LLM-42 18, 6 and 20. The clearest pattern: the works the paper discusses by name are
the ones its "prior works" phrases mean. On TensorDex the two prior systems it names
are lost at three such sentences ("Recent works have demonstrated ...", "While prior
works demonstrate that delta compression ...", "While prior systems typically apply
delta encoding ..."): found and written elsewhere, but at those phrases the run
chose other delta-compression papers.

- **3a, the paper's pool first** (tier 0): among an open spot's supporting papers, the
  works the run writes for named things come first (`auto.paper_pool`). On the
  baseline runs' kept work: TensorDex 48/148 (+2), extras 33 (=); LLM-42 15/73 (+1),
  58 (=); the same number written. Expected on the recording of 1b: +1 to +3 on
  each, extras the same, wrong not higher.
- **3b, the pool judged at open spots** (tier 1): each open spot (claim, fact,
  category, prior work) is offered at most 4 works of the pool that share a key word
  of what it asks, and the judge rates them with the spot's own question
  (`pipeline/pool.py`). Cost: one judge batch per offered spot, about $0.05-0.15 a
  paper. Expected: TensorDex +4 to +8, LLM-42 +2 to +5; extras +0 to +5 (a spot
  that wrote nothing may now write a pool work); wrong not higher.
- **3c, the pool at named spots without a reference** (tier 1): a name, a term or a
  study named by its authors that the judge found no reference for is offered the
  pool's works whose title or abstract holds the name as a whole word (or, for
  authors, whose author has that surname), and the origin judge chooses among them
  as for any named thing (`pool.origin_from_pool`). Seen in 1b: "BitX", a method
  introduced in a paper the run writes by name elsewhere, unsettled at 2 sentences
  of TensorDex; "He et al." at 1 of LLM-42. Expected: +2 to +4 in all; risk: a work
  that only mentions a name (a system paper mentioning "Hugging Face") chosen as its
  origin, which would be a wrong "certain" citation; every new one is labelled.

### Round 5: hypothesis (written before the replay)

The wrong citations of the reference replay gather at "prior works" phrases: on
TensorDex 4 of 7 at "While prior works demonstrate that delta compression can be
highly effective in reducing storage footprint, real-world model hubs exhibit ..."
(backup-storage delta papers; the sentence means prior work on model storage), and 1
at "all baselines"; on LLM-42 3 of 9 ("common practice in prior work": long-context
benchmarks; "existing LLM serving systems"). The search and the judge of such a spot
run on its property alone ("delta compression can be highly effective in reducing
storage footprint"), which drops the subject the sentence sets. Change: a "prior
works" phrase runs on the sentence and its property (the "both" form the other spots
can be set to). Tier 1: every such spot is searched and judged again, about $0.05-0.15
a paper. Expected: wrong citations at these phrases fewer (TensorDex -2 to -4), the
named prior systems found more often (TensorDex +0 to +3), extras the same or fewer.

### Revision 1 from the placement study: hypothesis (written before the replay)

After the loop stopped, the owner asked for a study of how top systems papers place
citations (`docs/research/2026-12-23-citation-placement-study.md`: 82 papers, 3,132
labelled sentences) and approved its rule changes (CLAUDE.md, 2026-12-23). Revision 1
(3c27e3c) changes the sentence analysis (trend, adoption and practice sentences cite
instances as a category; one spot per listed application or consequence; outside facts
inside the paper's own sentences; nothing for textbook explanations, continuations,
general sentences backed by the next one, back-pointers, unnamed comparison objects,
household names, testbed hardware, topic labels), the selection (category members
ordered by citations instead of cut at 50; prior work in ranking order; up to 7 works for
a category or prior work in the introduction and related work) and the writing (a
category once per section, a named work once per paragraph, "Name:" labels as ordinary
mentions; captions and tables cite the names they show).

Tier 3: a replay of the 1b recordings in which every analysis call and every spot whose
analysis changed is asked again. Expected cost: $0.6-1.6 per paper, at most $2 each
(the cap given to each run).

Expected, against ref3 (TensorDex 43/148, 42 extras, wrong 7; LLM-42 12/73, 60 extras,
wrong 9):
- introduction: more of the authors' sentences cited (TensorDex 15% -> about 20% of
  sentences, LLM-42 16% -> about 20%), more works per cited sentence;
- background, design, evaluation: fewer extras (LLM-42 60 -> 40-50; TensorDex 42 ->
  35-40), new extras in captions and tables counted apart (the TensorDex authors cite
  none there);
- pairs at their sentence: TensorDex +3 to +8, LLM-42 +2 to +5;
- wrong citations: possibly up a little (members with few citations are no longer cut).
Kept if pairs rise and extras outside captions and tables fall; wrong citations are
labelled by blind reviewers before deciding.

### Revision 2: hypothesis (written before the replay)

Revision 2 adds to revision 1 what the second study wave found
(`docs/research/2026-12-23-citation-study-wave2.md`: 50 new papers, 11 analysts, the
body, related work and which works authors choose) and what revision 1's replay showed:

- sentence analysis: a system or tool named in a results sentence only names it, and an
  explanation of a result by its behaviour gets nothing; three kinds of trend sentence
  (technology or research trend: instances; world, industry or quantity trend: 1-2
  documents stating it; generic opener: none); a group phrase with its technique is one
  spot on the technique, one spot per setting, a narrowing back-pointer re-cites the
  works it is true of; related work: labels, taxonomy lines, verdicts and positioning
  bare, a group-worded topic sentence cites the paragraph's works; future work: the
  outside technique a plan builds on; a list item that is one specific technique is a
  technique spot (its origin), not a category; a plain dependency list is bare;
- selection: examples up to 3 outside the introduction and related work, 2 for a list
  item everywhere (revision 1 gave a list item in the introduction up to 7); a
  little-cited category member only when the paper names it elsewhere (its niche);
- a spot that times out is retried with twice the time.

Tier 3 again (the analysis prompt changed): expected $0.6-1.2 per paper, at most $1.50
each.

Expected, against revision 1 (TensorDex 44/148, 35 extras, wrong 6; LLM-42 16/73, 91
extras, wrong 35) and ref3 before both revisions (43/148, 42, 7; 12/73, 60, 9):
- LLM-42: wrong 35 -> at most 12; extras 91 -> 60-70 (captions and tables unchanged at
  about 15); pairs 14-17;
- TensorDex: extras 35 -> 28-33; wrong at most 6; pairs 42-46 (3 examples instead of 5
  may drop an authors' work ranked 4th or 5th);
- no spot left unsearched by a time-out.
Kept (revisions 1 and 2 together, against ref3) if on both papers pairs do not fall,
extras in text and wrong citations do not rise, and at least one of them falls.

### Revision 3: hypothesis (written before the replay)

From the third study wave (`docs/research/2026-12-23-citation-study-wave3.md`: 25 new
papers, 6 analysts; 1,103 term first mentions and 134 brackets) and revision 2's replay,
inside the owner's rules:
- a list of common technical vocabulary or an inventory (operators, data structures,
  components, hardware, steps, features, metrics, a menu the next sentences explain)
  gets no slots (authors: 58 of 64 such lists bare); a list item that is an approach of
  the paper's area gets works that use it, an eponym or coined name its origin;
- a phenomenon or problem is not a category; a sentence saying it occurs is a claim; a
  general statement illustrated by problems is one claim, not one slot per item;
- a group phrase with the technique it uses is one prior_work spot on the group phrase,
  with systems that use the technique (revision 2 put it on the technique);
- a verdict gets a body of earlier work only when it presents that work as proposed or
  studied; a shortcoming of "existing approaches" and a list of shortcomings get none.
The examples in the prompt that came close to a test paper's wording were replaced
(the leak test caught one; two more were too close in topic).

Tier 3 (analysis prompt changed): about $1.3 per paper, at most $1.50 each.

Expected, against revision 2 (TensorDex 42/148, 36 extras in text, wrong 7; LLM-42
17/73, 43 in text, wrong 8):
- TensorDex: extras in text 36 -> 22-28 (the two "existing approaches" sentences, 12);
  pairs 41-44; wrong at most 7;
- LLM-42: extras in text 43 -> 35-42; pairs 15-18; wrong at most 8.
Kept if, on both papers, the pairs lost are noise or predicted (named), extras in text
and wrong citations do not rise, and at least one falls.

### Revision 3b: hypothesis (written before the replay)

Revision 3's replay (row R3) showed which of its rules failed. 3b keeps what worked and
corrects these, inside the owner's rules:
- an eponym, a coined name or the abbreviation of one technique is a technique slot (its
  origin), also in a list of baselines, never a category of its later variants;
- the unnamed group a sentence about the paper's own design sets itself against with
  "whereas", "while", "rather than" or "instead of" gets none (the owner's rule on the
  object of "compared to" and "unlike", extended to these words);
- a statement of how a well-known mechanism works or behaves gets none, also as the
  premise of the paper's own sentence (the owner's rule on textbook explanations);
- revision 3's group-phrase rule applies to others' practice, not to a group the paper
  compares itself with; an example of a list introduction in the evaluation.

Tier 3: about $1.1 per paper, at most $1.50 each.

Expected, against revision 3 (TensorDex 44/148, 18 extras in text, wrong 9; LLM-42 18/73,
50 in text, wrong 10):
- TensorDex: wrong 9 -> at most 6 (LSH's 3 variants and the list introduction's work go);
  extras in text 18 -> 12-16; pairs 43-45;
- LLM-42: wrong 10 -> at most 8; extras in text 50 -> 40-46 (the contrast, the premise
  and the sampling claim, 10 together); pairs 17-19.
Kept if, on both papers, wrong citations and extras in text are no higher than revision
2's (TensorDex 7 and 34, LLM-42 8 and 43) and the pairs lost are noise or predicted.

### Revision 3c: hypothesis (written before the replay)

The owner's rule says a "prior works" phrase or a precedent stands for the works the
paper names or cites elsewhere on that topic, "search results only when there are none".
The engine put those works first but filled the rest of the room (up to 5) with search
results. 3c writes only the paper's own works at such a phrase when the judge rated at
least one as supporting; search results only when none is. Tier 1 (selection only): the
replay of 3b's recording should be answered from it, about $0.

Expected, against 3b: fewer citations at bodies of earlier work where one of the paper's
own works is among the supporting ones (TensorDex's delta compression phrase: its 3
wrong go if its 2 right ones are the paper's own); LLM-42's "common practice" precedent
unchanged (no own work among its papers). Pairs: at most 1 lost (an authors' work found
only by search next to an own one). Kept if wrong and extras fall or stay on both papers
and no pair is lost that the rule does not explain.

### Revision 4a: the owner's counts back (written before the replay)

The owner compared the PDFs of every version and prefers revision 1's (2026-12-23). Of
the citations revision 1 writes and 3c does not, the blind labels call 47 of 57 right on
TensorDex (6 wrong) and 37 of 68 right on LLM-42 (30 wrong). The largest share on
TensorDex comes from revision 2's caps (3 works per category outside the introduction and
related work, 2 per list item): 21 right against 3 wrong. 4a removes the caps: a category
or a list item takes its form's count (2-5; 7 in the introduction and related work), the
owner's own rule. Everything else of 3c stays (its rules removed most of LLM-42's 30
wrong). Tier 1 (selection only): replay of 3c's recording, about $0.

Expected, against 3c (TensorDex 95 written, 40/148, 31 extras, wrong 5; LLM-42 89, 18/73,
53, wrong 5): TensorDex about +20 written at the spots that keep writing fewer (most
labelled right in revision 1, 3 wrong), pairs 40-43; LLM-42 about +6 (3 wrong). Extras
rise where those spots are at sentences the authors leave uncited. Kept if the new
citations are mostly labelled right (at most 1 wrong in 5).

| R4a | 2026-12-23 | Revision 4a (09fd15b): the owner's counts per category and list item again | 1 | $0.08 | 44/148 (+4 on 3c), 113 written (+18), 32 extras (12 in text), wrong 5 (=), right 103 (+18) | 19/73 (+1), 92 written (+3), 53 extras (37 in text), wrong 5 (=), right 82 (+3) | kept: the 18 and 3 new citations are all labelled right (8 and 1 needed new labels, all right) |

### Back to revision 1 (the owner's decision, 2026-12-23)

The owner compared the PDFs of every version and chose revision 1: "all you need to do is
go back to the R1 version ... it's already close to my goal". The citation logic is
revision 1's again (`pipeline/slots.py`, `pipeline/auto.py`, `slot_models.py` and their
tests as in 3c27e3c). Kept, because they are bug fixes that do not change which
citations are chosen: the `.bib` writer's handling of characters pdflatex cannot print
and of a record's inline math (799dd49, bb45a32), and the longer retry of a spot that
timed out (5226e68). Revisions 2-4a stay in the history and in the rows above; what they
learned is in the three study write-ups. Next: revision 1 with a stronger model
(deepseek-v4-pro), at the owner's request.

| R1 restored | 2026-12-23 | Revision 1's citation logic with the kept bug fixes (7fb3551), deepseek-flash, replay of revision 1's recording | 1 | $0.33 at peak rates (CNY 1.01 off-peak) | 48/148, 138 written, 36 extras, wrong 9, too much 3, right 121, unsure 5 | 17/73, 134 written, 89 extras (not labelled again) | the replay reused 820 and 1,071 of revision 1's replies: the prompts are revision 1's; TensorDex's 11 more citations are spots the longer retry now searches (8 new labels: 5 right, 3 wrong) | 7fb3551 |
| R1 pro | 2026-12-23 | The same code with deepseek-v4-pro for the analysis, the search agent and the judge (TensorDex only, the owner's request); spot limit 450 s, analysis 300 s, 32 calls at a time, so the slower model is not cut off | fresh (no reply of the flash recording applies) | CNY 21.70 real (about $3.00, off-peak), two parts: the first stopped after 196 analyses to give the model more time | 42/148, 126 written, 30 extras, wrong 13, too much 3, right 110, unsure 0; 65 min | not run | not better than flash on this paper: 6 fewer of the authors' pairs, 4 more wrong, 11 fewer right, at about 3-4 times the cost and 1.6 times the time. Its new wrong ones: a named technique checked "certain" against a general reference (primal-dual, 2), bodies of earlier work from search results (6), list items (2). The losses stay where they were with flash: works never found anywhere in the run (49 of 148 pairs) and sentences with many works | 7fb3551 |

Spent on this goal so far: about $18.70 of $30 (the balance fell by CNY 21.70 for the pro run).
