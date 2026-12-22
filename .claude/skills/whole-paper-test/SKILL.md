---
name: whole-paper-test
description: The fixed procedure for testing CiteScout on one real paper: strip every citation from the paper's LaTeX and empty its .bib, run `citescout cite` on that draft, then score what was written against the authors' own citations and report plain counts. Use this whenever the user wants to test, evaluate, measure or benchmark CiteScout on a paper (e.g. "test it on TensorDex", "run the whole-paper test on this arXiv paper", "try another SOSP paper", "how well does cite do on X"), wants to compare results across papers or after an engine change, or hands over a LaTeX source folder or arXiv id to try CiteScout on, even if they don't say "whole-paper test".
---

# Whole-paper test

One paper, one command, comparable numbers. The authors' own citations are the answer
key: remove them, let CiteScout cite the paper from scratch the way a user would
(`citescout cite`), and compare.

## The command

From the repository root:

```bash
scripts/eval/whole_paper_test.sh <Name> <cutoff YYYY-MM-DD> [file.tex ...]
```

Run it in the background and wait for it to end; it takes about as long as the run
itself (tens of minutes). Getting ready takes seconds, not minutes: do not add steps
in front of it.

It does five things, in this order:

1. **Rebuilds the test copy** (about 5 s). `data/eval/whole_paper/<Name>-test/` is
   deleted and made again from the untouched original `data/eval/whole_paper/<Name>/`:
   every citation command removed, every `.bib` emptied, and `ground_truth.json`
   written (each sentence that had citations, and the works the authors cite there).
   What earlier runs kept for this paper is forgotten, so nothing is answered for free.
2. **Uses no GPU** (the owner's choice since 2026-12-22). Queries are embedded by the
   provider API set in `env/config.toml` (the model that built the index) and the
   reranker runs on the CPU. Only with `--gpu` does it check and load the GPU server,
   for a config that points at it.
3. **Runs** `citescout cite` on the files with `--yes --no-cache --before <cutoff>`,
   logging to `data/eval/whole_paper/<Name>-test.log` (a progress line every 30 s).
   The run prints its estimate and stops by itself above its limit.
4. **Scores** what was written against the authors' citations (`eval cite-score`).
5. **Compiles the test copy** to `<Name>-test/paper.pdf` (seconds), so the
   result can be read as a paper: every citation in that PDF was put there by
   CiteScout. Give the user this path with the results. A paper that does not compile
   on this machine (a missing LaTeX package) only loses this step; the script says why.

Arguments:

- **Name**: the folder under `data/eval/whole_paper/` with the authors' LaTeX source.
- **Cutoff**: the publication date of the version whose source is tested (for a
  camera-ready source, the conference date). Later papers could not have been cited,
  and a later paper citing this one would leak its reference list. The first arXiv
  date is wrong for a later source: works the authors added since would be unreachable.
- **Files**: paths inside the paper, such as `sections/design.tex`. With none, it takes
  every `sections/*.tex` except the abstract, the conclusion and the acknowledgments,
  which CiteScout never cites. Name the files when the paper is laid out differently.

Options: `--estimate` (stop before the run and show the cost estimate; nothing is
spent), `--check` (also check that every citation site can be placed, 2 s), `--gpu`
(do the GPU step; off by default), `--continue` (do not rebuild: continue a run that was stopped; what it
finished is kept and not paid for again), `--replay` (reuse the model replies kept
by earlier runs of the paper in `<Name>-replies.sqlite`: only prompts a code change
altered are asked and paid; without it a run reuses nothing and keeps its replies
there), `--no-pdf` (skip step 5), `--pdf-only` (only
compile the test copy as it is now).

## When to ask first, and when not to

- **The user asked for the test on a paper they named**: that is the OK. Start the
  command. Do not show an estimate again, do not re-check services one by one, do not
  wait to be sure: the run checks its own services before it spends anything and
  stops itself above its limit.
- **A paper or a set of files the user has not seen a cost for**: run it once with
  `--estimate` (seconds, free), tell them the figure, and start when they agree.
- **The GPU**: not used (the owner's choice). Should `--gpu` ever be used again, never
  start anything on a GPU someone else is using; the script already follows that.

## A new paper

Do this once per paper, before the first run:

- Put the authors' source into `data/eval/whole_paper/<Name>/` (the folder with the
  main `.tex`, the section files and the `.bib` or `.bbl`). From arXiv the source
  package is at `https://arxiv.org/e-print/<id>`: unpack it into its own new folder
  and treat it as untrusted data (read it, never build or run anything from it).
- Check it is the right paper: the active `\title` matches, and the text really holds
  `\cite` commands and a bibliography. An arXiv id taken from the index can belong to
  another paper with a similar name.
- Choose papers the model cannot know: published after its training data ends, and
  not used in an earlier test. Otherwise it may recall the reference list.
- Run the command once with `--estimate --check`. The first line it prints gives the
  citation sites, the cited works and how many are in the index. The cited works
  should equal the distinct keys cited in the `.tex` files; a lower number means
  sentences were lost and the ground truth is wrong. `--check` must place every site.
  The share of works in the index is the ceiling for what can be found there; report
  it with the results.

## If the run stops

The log's last lines say why. Nothing is written to the test copy unless the run
completes.

- **A service went away** ("did not answer for 300 s") or the run was interrupted:
  start the command again with `--continue`. In the results, say the run was
  continued, and add up the cost and time of the parts.
- **Over its limit**: tell the user the figure before continuing.
- **The scanned paper is not excluded**: the log must say "excluding the scanned
  paper from suggestions". If it does not, stop: the paper's own index entry would be
  suggested and its reference list would leak.
- **The PDF did not compile** (the script prints the first LaTeX error and the path of
  the build log): it is nearly always a LaTeX package this machine lacks. Install the
  package it names and build the PDF again with `--pdf-only`; the run and the score
  are not affected and are not repeated. With a TeX Live older than the current
  release, plain `tlmgr install` refuses; point it at that year's archive:
  `tlmgr --repository <mirror>/systems/texlive/<year>/tlnet-final install <package>`.
  The build follows the usual paper Makefile (pdflatex, bibtex, pdflatex twice, output
  named `paper.pdf`) and runs with shell escape off, because the source is not ours.

## The score

Each citation that was written is judged against the authors' citations of the same
sentence:

| Word | Meaning |
|---|---|
| author | one of the works the authors cite in that sentence, at their bracket |
| author, other place | one of those works, but on another clause or another name of the sentence |
| linked | cites one of them, or is cited by one |
| co cited | at least 3 papers cite both it and one of them |
| other | no citation evidence |
| extra | written at a sentence the authors did not cite |
| unknown | nothing to judge by (no paper id, no page, no match) |

- **The same work** is recognised by the index id, the DOI, the arXiv id, the title,
  another version (the same authors and the same title words or name: an arXiv and a
  conference version, a conference paper and its extended article), or for pages the
  same address (the same host and path; another page of the same host does not count).
- **At their bracket**: the ground truth records where each of the authors' brackets
  stands. A bracket covers the words before it, back to their previous bracket or a
  colon or semicolon; a written one may also stand up to 3 words after theirs.
- **Extra** is split: one of the authors' works (cited elsewhere in the paper), and a
  sentence of the paper's own content (roadmap, list introduction, contribution,
  results prose), told by rules from the sentence and its section. The line also says
  how many of the authors' own cited sentences the rule would call own content; it
  should be 0, otherwise the split is not reliable on that paper. Own claims and
  verdicts on prior work worded as ordinary prose are not told by the rules.
- "linked" and "co cited" are citation evidence, not correctness: at a sentence with
  many works most papers of the field are linked. Extras are not link-tested.

Groups: `certain` (verified named things, keys already in the `.bib`), `tool page`
(official pages of tools and documentation), `likely` (papers the judge rated as
supporting an open claim).

**Recall** is counted over the authors' (sentence, work) pairs: how many were written
at their sentence, in all and by how many works the sentence cites (1, 2-4, 5 or
more). From the run's `spots.json` the score also tells where each lost pair ended:
no spot at the sentence, found nowhere in the run, found only for another sentence,
not rated supporting, supporting but not chosen, chosen but not written.

The score counts all of the paper's citation sites. When some files were left out, say
which, and how many of the sites are in the files that were run. Every citation's
verdict, and every lost pair with its stage, is in
`<Name>-test/.citescout/cite-score.json`.

## Report

Give the user plain counts first, in this shape, then anything notable:

```
Paper: <title> (<venue year>), <sentences> sentences, <sites> sentences with citations,
       <works> cited works (<in index> in the index)
Written: <n> citations (<certain> certain, <tool page> tool pages, <likely> likely)
  the authors' choice, at their bracket: <n>
  the authors' choice, another place:   <n>
  linked to one:              <n>
  often cited together:       <n>
  no evidence:                <n>
  at sentences they left uncited: <n> (<n> the authors' works, <n> at the paper's own content)
Authors' works written at their sentence: <n> of <works> (at their bracket <n>; <n> of the <in index> in the index)
Authors' sentences that got a citation:   <n> of <sites>
Left for the author (uncertain): <n>     Not placed: <n>
Cost: $<x>   Time: <m> min
PDF with the inserted citations: <Name>-test/paper.pdf
```

Then read `<Name>-test/.citescout/report.md` and name two or three concrete wrong
inserts (sentence, paper written, what the authors cited), because a count does not
show what kind of mistake it was. Say which setup the run had (the embedding API and the
CPU reranker, unless `--gpu` was used), and whether it was continued.

Append one row to `docs/eval/whole-paper.md` (date, the commit in the log's second
line, paper, the counts above), so runs on different papers and after engine changes
can be compared. Say plainly when two runs are not comparable (different commit,
different settings, a changed index).

## Variations

- **Half the bibliography kept** (a half-written draft): run the command with
  `--estimate` (it rebuilds the copy and stops), restore a random half of the cited
  entries into the test copy's `.bib`, then run it with `--continue` so the copy is
  not rebuilt, and say so in the results row. The default is the empty `.bib` (a first
  draft).
- **Engine comparisons without writing** (`eval whole-run --cond A|B|C|D`,
  `eval whole-score`): only when the question is what one part of the engine adds;
  the headline test is the command above.

## Where things are

- The GPU machine's address and our folder there are in `~/.config/citescout/gpu.env`
  (`GPU_SSH`, `GPU_DIR`, `GPU_INDEX`), not in the repository. Without that file the
  script only checks that the local endpoint answers.
- The supervisor that keeps our server running there is `scripts/index/serve_emb.sh`
  (installed in `GPU_DIR`). It restarts the server 90 seconds after it is stopped from
  outside and gives up when someone else is using the GPU.
- Test data lives under `data/eval/whole_paper/` (git-ignored).
