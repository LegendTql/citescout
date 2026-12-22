# Independent study: why do authors of top systems papers cite what they cite?

You are an experienced computer-systems researcher. We are designing a tool that, for a spot
in a LaTeX draft where a citation is needed, finds the right reference(s). To design it well we
need to understand, from real papers, what makes a particular reference the right one for a
particular spot. You are one of several analysts working independently on different papers.
Reach your own conclusions from the data; there is no expected answer.

## Your inputs
- `group_<X>.jsonl` (the file named in your task): a random sample of in-text citations from
  three award-winning papers. One JSON object per line:
  - `id`, `citing_paper`, `citing_pdf` (absolute path to the PDF), `section`
  - `sentence` — the citation under study is marked `【[n]】`; other citations in the sentence
    are left as they are
  - `previous_sentence`, `next_sentence`
  - `cited` — the reference: `title`, `year`, `venue`, `authors`, `raw_reference` (the
    reference-list entry), and, when our paper database has it, `abstract`, `venue_rank`
    (a conference/journal ranking, A highest) and `times_cited`
- Sentences and references were extracted from the PDFs automatically; some are garbled or are
  not citations at all (a number in brackets, a code line). Mark those and move on.
- Read the PDFs whenever the sentence alone is not enough (`pdftotext <pdf> -` works).
  You may use the web to look at a cited work when you need to.

## Independence rule
Work only from the inputs above, the PDFs and your own knowledge. Do NOT read anything else
under `/mnt/disk2/lyc/SpecOS/RAG/` — in particular not `docs/`, `data/citestudy/`,
`.superpowers/`, the git history, or other analysts' files in this folder (anything not named
`group_<your letter>*`). Do not spawn subagents. Do not modify any file except your outputs.

## What to do
1. Read the three papers' introductions and related-work sections to get context, then read
   the first ~40 rows closely. For each, work out: why did the authors cite this reference at
   exactly this spot; what in the sentence is the citation attached to; and what property of
   the cited work made it the right one — could the authors have cited something else instead?
2. From what you see, design YOUR OWN scheme for describing citations — whatever dimensions and
   categories you find actually matter for deciding which reference fits a spot. Define each
   category in a sentence. Revise it if later rows don't fit.
3. Label every row with your scheme. Output `group_<X>_labels.jsonl`: one JSON object per row
   with `id`, your scheme's fields, a free-text `why` (≤ 30 words: why this reference, here),
   `could_another_work_replace_it` in your own words (≤ 15 words), and `unusable: true` for
   garbled rows.
4. Write `group_<X>_memo.md` (1,200–2,000 words):
   a. Your scheme: dimensions, categories, definitions, and counts (compute counts from your
      label file with a script, not by hand).
   b. The rules you infer: given a spot in a draft, what determines which reference is right,
      and how many are needed? State each rule with its evidence (counts and 2–3 verbatim
      examples: sentence fragment → cited title) and its exceptions.
   c. Evidence: for each kind of citation, what would someone need to read to confirm that a
      candidate reference really fits (title? abstract? a specific part of the paper? something
      that is not a paper at all?), and how often each case occurs in your data.
   d. Discovery: how would the authors most plausibly have found each kind of reference, and
      how would you, writing that sentence today, go about finding suitable and sufficient
      references? Where do a newcomer and an expert differ?
   e. What an automatic tool could do reliably, what it could do only with caveats, and what
      it should not attempt — with examples from your rows.
   f. Anything surprising, and the limits of your analysis (sample, extraction quality,
      places you relied on memory).
Ground every claim in rows you labelled. Prefer a precise, modest claim over a sweeping one.

## When done
Reply with only: the number of rows labelled (and how many unusable), the two output paths,
and your five most important findings, one sentence each.
