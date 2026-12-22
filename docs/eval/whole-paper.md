# Whole-paper test results

One row per run of the whole-paper test (procedure: `.claude/skills/whole-paper-test/SKILL.md`;
commands: `docs/cli.md`). The test copy has every citation removed and an empty `.bib`
unless the row says otherwise; `citescout cite` writes the citations; each one is
judged against the authors' citations of the same sentence.

Columns: **written** = citations inserted; **author** = the authors' own choice;
**linked** = cites one of the authors' works or is cited by one; **co-cited** = often
cited together with one; **other** = no citation evidence; **extra** = at a sentence the
authors left uncited; **works** = the authors' cited works written at their sentence, of
all (of those in the index).

| Date | Commit | Paper | Sentences with citations | Written | Author | Linked | Co-cited | Other | Extra | Works | Left for the author | Cost | Time | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-21 | `25da9a4` (first part `909e31e`) | TensorDex (6 body sections, 299 sentences; 106 cited works, 82 in the index, 21 web pages) | 63 | 188 (33 certain, 130 likely, 25 tool pages) | 23 | 41 | 14 | 42 | 61 | 19 of 106 | 56 | $2.14 | 41 min | First complete run. Cutoff 2026-09-28. Forced last step on. Continued once: the GPU server was killed 5 minutes in, the run stopped itself (212 analyses, 2 spots kept, $0.22, 10 min) and was continued without the GPU (queries embedded by the fallback API, reranker on the CPU: $1.92, 31 min). 34 of the 63 cited sentences got a citation. 12 spots got 5 to 10 citations each and hold 100 of the 188. 5 spots not searched (limit 150). 7 written citations could not be judged (no paper id). **Found later: the spot limit ended this run after 212 of the 299 sentences, so nearly all of the evaluation section was never read (review K8).** |
| 2026-12-21 | `77e6f14` | TensorDex, run 2 (6 body sections, 284 sentences, all read; 106 cited works, 82 in the index, 21 web pages); search through the embedding API (GPU 1 taken), CPU reranker | 63 | 171 (55 certain, 99 likely, 17 tool pages) | 42 | 13 | 6 | 18 | 87 | 25 of 106 | 74 | $2.25 | 39 min | After the fixes of the line-by-line and independent reviews. 42 of the authors' 63 cited sentences got a citation (run 1: 34). Name memory answered 54 spots; 63% of prompt tokens from DeepSeek's cache; 11 preprints got full author names. Not comparable in 'extra' with run 1, which read only 212 of 299 sentences. |
