# TensorDex: six independent reviewers on the first whole-paper result

Date: 2026-12-21. Status: findings and proposals; nothing in the engine was changed
for this document. What CiteScout writes into a paper is the owner's to rule on.

**What was reviewed.** The paper of run 1 (commit `25da9a4`), the only paper CiteScout
has produced. It was made before the fixes of the same day (K1 to K9 in
[`2026-12-21-tensordex-written-files-review.md`](2026-12-21-tensordex-written-files-review.md)),
so every finding below is tagged **fixed** (built and tested the same day), **built,
not measured**, or **new**.

**How.** Six reviewers (subagents with fresh contexts), none shown the earlier verdicts
or the list of known problems. Their input was a neutral pack made by
`scripts/eval/review_pack.py`: both versions of the sources, both `.bib` files and a
table of every key with title and abstract. The same pack can be made for a later run.

| Reviewer | Saw | Judged |
|---|---|---|
| Citation choice 1 and 2 | both `.tex` versions, both `.bib`, the key table | each of the authors' 157 citations and each of our 188 |
| Placement | both `.tex` versions | each of our 87 `\cite` commands |
| Bibliography | both `.bib`, both PDFs, four best papers | each of our 152 entries |
| Blind reader 1 and 2 | the two PDFs unlabelled, four award papers (FAST '24, two FAST '25, OSDI '25) | which version cites like the best papers; defects with page and quote |

Their reports and row files: `data/eval/whole_paper/TensorDex-review/independent/`
(git-ignored). Samples of every report were checked against the files; one side note
was wrong and is dropped (a suspected broken `\url`, an artefact of the key table).
The reviewers saw only what was written. Where this document says why something
happened, that comes from the run's own kept results (`run1/journal.jsonl`), not from
a reviewer's guess.

## Verdicts in plain counts

**The two blind readers** both trusted the authors' version. Reader 1 listed 46
places where the versions differ: the authors' is right in 39, ours in 3, neither in
2, and 2 have no clear verdict. 4 of the 46 are in the part of the evaluation the run
never read; in the part it read, the count is 35 to 3. Both readers also found slips
in the authors' version (two reference entries swapped; 28 works in two sentences).

**Citation choice.** The two reviewers did not read each other's files (their work
logs show only a folder listing, and 95% of each one's note phrases do not occur in
the other's log). They gave the same verdict on 156 of the authors' 157 citations
and on 170 of our 188. Both are the same model reading the same pack, so this shows
that the verdicts are stable, not that they are right.

| The authors' 157 citations | Reviewer 1 | Reviewer 2 |
|---|---|---|
| The same work written by us | 28 | 28 |
| An acceptable substitute | 33 | 32 |
| A wrong substitute | 8 | 9 |
| Nothing of ours | 76 | 76 |
| In the part the run never read | 12 | 12 |

| Our 188 citations | Reviewer 1 | Reviewer 2 |
|---|---|---|
| Same as the authors | 28 | 28 |
| Justified | 72 | 69 |
| Weak | 80 | 72 |
| Wrong | 8 | 19 |

Both: 46 of our citations, on 20 lines, sit where no citation is needed.

**Placement** (87 commands): 55 good, 12 acceptable, 16 awkward, 4 wrong; 40 stand
exactly where the authors put theirs. Typing (`~\cite`, before the punctuation): 87
of 87 as the authors do.

**Bibliography** (152 entries): 46 clean, 59 minor, 47 must be fixed before print.
Of the 23 works both files hold, the authors' entry is better in 13, ours in 6.

**Citing habits from the PDFs** (`scripts/eval/citing_habits.py`; 29 award papers):

| | Best papers, median (range) | Authors | Ours |
|---|---|---|---|
| Works per bracket, mean | 1.58 (1.00–3.37) | 1.55 | 2.02 |
| Works per bracket, 90th percentile | 3 (1–8) | 3 | 6 |
| Brackets with 5 or more works | 3 (0–18) | 5 | 12 |
| Most works in one sentence | 11 (5–47) | 19 | 41 |
| Times a work is cited | 1.79 (1.00–3.14) | 1.53 | 1.33 |
| Reference entries | 62 (32–246) | 106 | 152 |

## Shortcomings, most damaging first

### 1. Lists are filled to the limit (new; the limits of K5 only cap it)

100 of our 188 citations sit in 12 commands of 5 to 10 works; both reviewers judged
55 of those weak. The first works of a list fit; the tail is whatever is on topic.
The authors put one work in 73 of their 99 commands; in the best papers three
quarters of all brackets hold one work and the 90th percentile is 3.

Cause, from the kept results: the sentence analysis already says how many works a
spot wants (1 to 3 for a claim that needs support, 2 to 5 for examples of a class).
The rule that writes ignored it and wrote every paper the judge accepted, up to 10.
11 of those 12 spots got more than they asked for (9 asked for at most 5, 3 for at
most 3), and over the whole paper 54 citations were written beyond what their spot
asked for. The owner's limits of 7 per spot and 15 per sentence stay as the ceiling;
this is a second, lower bound from the spot itself.

### 2. A work is chosen by a word, not by what the sentence claims (new for claims; built, not measured, for names)

- "…remains NP-hard" got eight delta-compression systems papers; none is about
  complexity. The spot's requirement was right ("choosing which tensors to serve as
  bases is NP-hard"), and the judge rated the papers "supports" on quotes that say
  nothing about hardness ("we propose DeepSketch, a new reference search
  technique…"). One paragraph earlier the same claim had real hardness papers among
  its candidates and the judge rated all of them "partial".
- The bare term "delta compression" got a citation five times, with four different
  works. The authors cite the term once in 28 mentions.
- Same name, other thing: R2, FM++, CountSketch, Mistral (the origin check of K2
  targets these; not measured).

The judge accepts "on the topic" where the test should be "states or proves this".

### 3. Citations on the paper's own statements (partly built, not measured)

46 citations on 20 lines: the key insight, an observation drawn from the paper's own
experiment, two takeaway boxes, a heading, a contribution bullet. Boxes and the
heading are handled since K3 and K4. A bare claim that is the paper's own thesis is
not: one sentence does not show whose claim it is. "FM++" was also not recognised as
the paper's own codec.

### 4. Whole kinds of citable spots get nothing (new)

Of the authors' 145 citations in the text the run read, 76 have nothing of ours:

- **40 are items of a list after a category word** ("dictionary-based and entropy
  coding … lossy scientific codecs … inference-time quantization": 28 works by the
  authors in one sentence, 0 by us). In that sentence the analysis made a spot for 2
  of the 5 category clauses: one result was found and not written (6 works of the
  authors), one was not kept (5 works); the other 3 clauses got no spot (17 works).
- **17 are later mentions of a system already cited once.** The authors cite ZipLLM
  16 times, at the first mention in each section and where it is defined as a
  baseline; the best papers do the same. We cite once or twice and stop.
- **10 are sources that are not papers**: a blog post, a LinkedIn post or a GitHub
  issue behind a number or a reported fact. Both blind readers noticed the unsourced
  figures ("0.28 PB in 2023 to over 76 PB").
- **9 are specific papers** for a specific claim.

By what the run did (reviewer 1's 76, matched to the kept results sentence by
sentence): 8 are ZipLLM, hidden by the date rule (**fixed**, K1); 13 are not in the
index; 14 were found for a spot of their sentence and not written; 25 are in a
sentence one of whose spots was made but has no kept result; 11 are in a sentence
that got other spots; 5 are in a sentence with no spot at all.

### 5. Lists are cited unevenly, and umbrella brackets double them (new)

- The authors cite a parallel list all or nothing: 8 of 8 model families, 4 of 4
  systems. We cited 7 of 8, 2 of 4 and 3 of 5, leaving bare names between cited ones.
- In the nearest-neighbour sentence we cited the general term with 10 works and then
  each of its four families again: 41 numbers where the authors have 12.

### 6. The bracket is not on the name (partly fixed)

- Fixed (K4): two brackets dropped at a line end in a sentence cut by a comment line,
  two inside a name, two after a closing parenthesis, one in a heading.
- New: a work hangs on a general phrase while its own name stands bare in the same
  sentence (the FastCDC paper on "rolling hashes", the Git LFS page on "file-level
  hashing", SPFresh and Quake in a group before the colon that names them). And
  brackets scattered over single words of a list where the claim comes after it; the
  authors put one bracket where the claim ends.
- New: the same reference twice within a few lines (5 places).

### 7. The bibliography is below the floor of a top paper (mostly new)

Fixed or partly fixed by K6 and K7: the 14 web pages (placeholder date, scraped
titles, bad addresses) and exact duplicates. New, checked against the `.bib`:

- **Preprints (19):** authors printed as bare surnames; the arXiv number is in the
  entry but the style does not print it ("arXiv, 2023").
- **Wrong venue from the DOI (9 by the reviewer):** four Findings papers printed as
  the ACL main conference (checked); a workshop volume as its main conference
  (the reviewer's suspicion, not checked).
- **Journal-first venues printed as conferences (11):** PVLDB and Proc. ACM Manag.
  Data papers appear as "In ACM SIGMOD Conference … pages 344:1–344:26". 15 entries
  print an article number as a page range.
- **Journal articles without volume and number:** 19 of 19.
- **18 venue names are wrong as names** ("…Operating Systems Design and
  Implementations", "Symposium on Network System Design and Implementation"), and
  none of the 97 conference entries says which edition it was (no ordinal, year or
  acronym). The wrong names stand in our venue table (`data/ccf.csv`).
- **Wrong entry type:** 14.
- **Web pages have no organisation as author**, so they sort first as [1] to [14].
- **Very long author lists:** six entries print 58 to 561 names; one runs 68 lines.
  The owner ruled on 2026-12-21 that every author is listed. All three reviewers who
  saw the PDF flagged it without knowing of the ruling; the authors' file and two of
  the best papers cut after about ten names.

### 8. Baselines in the evaluation (fixed, not measured)

2 of 13 baseline definitions carry a citation in ours, 13 of 13 in the authors'. The
run never read that part (K8).

## What the reviewers found done well

- A named research system that has a paper is nearly always resolved to that paper
  and cited at its name: all 28 "same as the authors" are of this kind.
- The published version is preferred to the preprint (ZipNN), and some substitutes
  are as good as or better than the authors' choice ("The Llama 3 Herd of Models"
  where the authors cite blog posts; a classic survey for the facility-location
  problem; "Model Cards for Model Reporting").
- A few claims the authors left bare got apt support.
- Nothing in the abstract, the conclusion, the acknowledgments, a figure, a table or
  pseudo-code. No record looks invented.
- One venue string per venue: 39 strings for 97 conference entries, where the
  authors' file spells the same venue two or three ways.

## Proposals (for the owner to rule on)

| | Change | Answers |
|---|---|---|
| P1 | Write at most what the spot itself asks for: 3 for a claim that needs support, 5 for examples of a class (the analysis already decides this per spot). The owner's limits of 7 per spot and 15 per sentence stay as the ceiling above it. On run 1 this alone removes 54 of the 188. | 1 |
| P2 | Make the judge test the claim, not the topic: "supports" only when the quote it gives states what the sentence says (for "NP-hard", a quote about hardness), checked in code against the quote; otherwise "partial", which is never written. | 2 |
| P3 | One concept, one source: a general term is cited at most once per paper, with the same work, or not at all. | 2 |
| P4 | A list of parallel items is one unit: every item gets its own spot, also a category word without a name ("entropy coding"); when the items are cited, the general term before them is not. An uncertain item is never written just to complete a list: the report says which items are left. | 4, 5 |
| P5 | Cite a named system again at its first mention in each section and where it is defined as a baseline, with the key it already has (no new search). | 4 |
| P6 | When the chosen work's own name stands in the sentence, the bracket goes on the name; a claim gets one bracket where the claim ends. | 6 |
| P7 | Bibliography from the DOI: the DOI decides type and venue (Findings, PVLDB and PACMMOD as what they are); volume, number and article number for journals; the arXiv number printed; full author names for preprints; the edition in conference names; the 18 wrong venue names corrected in our table; an organisation as author for web pages. | 7 |
| P8 | Report, without writing, the sentences that give a number or a reported fact and have no source ("Hugging Face reports that…"): the author must supply these. | 4 |
| P9 | The author-list ruling of 2026-12-21 stands (every author). The evidence, once, for the owner: three reviewers flagged the six long entries; none of the four best papers prints more than 21 names. | 7 |
| P10 | A last check before writing: compile, then scan for placeholder words, entries longer than ten lines, a bracket above the limit, a key cited twice within three sentences. | 1, 6, 7 |

Not proposed: citations inside table cells (two best papers do it; the owner's rule
excludes tables and the authors here do not).

## What was built (2026-12-21)

The owner approved all ten proposals. Built and tested (2,380 tests), no model call:

| | Built |
|---|---|
| P1 | An open claim gets at most what its spot asks for (3 for support, 5 for examples, 7 for "all well-known ones"). Also found: a class "named" only by its role ("prior systems", compared with) needed a verified identity it could never get; 8 such spots with accepted papers were never written. Fixed. |
| P2 | A claim or a fact is written only when the judge's quote shares at least two of the claim's key words. The judge's question itself is unchanged: it is chosen by the claim analysis, and changing it needs a paid measurement. |
| P3 | A general term is cited once in a paper; no reference is repeated within two cited sentences. |
| P4 | Writing: the phrase that introduces a list whose items are cited gets no citation of its own. Analysis prompt: technique names in a list are one spot each; items that are the subject of a following claim give one spot on the claim (not measured). |
| P5 | A named system that was cited is cited again at its first mention in each further section and where it is defined, with its key. |
| P6 | When the chosen paper's own name stands elsewhere in the sentence, the citation goes on the name. |
| P7 | Entries from what the work is: journal articles (also PVLDB, Proc. ACM Manag. Data) with volume, number and article number (`index conf-dates` now reads volume and number from DBLP); Findings from the DOI; conference names with their edition; the arXiv number printed; full names for preprints from the arXiv API at writing time; teams braced; nine venue names corrected. |
| P8 | Numbers, reported facts and the paper's own artefacts are listed "for you to supply" in the report. |
| P9 | Nothing: every author is listed (owner's ruling). |
| P10 | A last check of the planned files adds notes to the report. |

**Replayed for free** (`scripts/eval/replay_written.py`): run 1's kept results
written again with today's rules, and scored with the reviewers' own verdicts on the
188 citations run 1 wrote. The origin check (K2) is off in this replay, because run
1's kept results were made before it and carry no answer.

| Of run 1's 188 citations, as judged by | Same as the authors | Justified | Weak | Wrong |
|---|---|---|---|---|
| Reviewer 1: kept / gone | 26 / 2 | 53 / 19 | 26 / 54 | 6 / 2 |
| Reviewer 2: kept / gone | 26 / 2 | 51 / 18 | 26 / 46 | 8 / 11 |

41 citations are new (repeats of named systems, the work's own name, items of lists).
The 19 justified ones that go are mostly the lower bound of P1, which also cuts good
papers beyond the third or fifth.

| From the compiled PDF | Authors | Run 1 | Replay |
|---|---|---|---|
| Works per bracket, mean | 1.55 | 2.02 | 1.60 |
| Works per bracket, 90th percentile | 3 | 6 | 4 |
| Brackets with 5 or more works | 5 | 12 | 6 |
| Most works in one sentence | 19 | 41 | 15 |
| Times a work is cited | 1.53 | 1.33 | 1.43 |
| Reference entries | 106 | 152 | 103 |

Not measured, because they need model calls: the origin check, the prompt changes
(K3, P4) and what a fresh run finds for the 76 citations run 1 missed. Two scripts
are ready: `TensorDex-review/replay_origin.py` (about $0.03) and
`TensorDex-review/replay_prompt.py` (about $0.10); then the full rerun.

## Paid replays (2026-12-21, about $0.13)

Scripts and outputs: `data/eval/whole_paper/TensorDex-review/replay_origin.*`,
`replay_prompt.*`, log `replays.log`.

**Origin check** on run 1's 52 named spots (judge: DeepSeek, 45,377 tokens):

| | Spots | Of them |
|---|---|---|
| Kept as written | 22 | all the authors' work or accepted by both reviewers |
| Another paper chosen | 1 | CountSketch: "Beating CountSketch" replaced by the authors' original paper |
| No longer written | 14 | 10 judged weak or wrong by both reviewers (R2, Mistral → Llama 2, FM++, "delta compression" four times, "delta encoding", "element-wise difference", "To this end, we present"); 1 harmless (FastCDC on "rolling hashes": it stays on its own name); 3 good ones lost (Indyk–Motwani for "curse of dimensionality", the authors' own choice; a facility-location survey; the Transformers paper for "Hugging Face") |
| Written now, was left for the author | 11 | 5 the authors' own choice (HNSW, CountSketch twice, LoRA, Beyer et al.); 4 reasonable (ZipLLM, Llama 2, the Data Domain paper, Cover & Thomas); **2 wrong: "TensorSketch" is the paper's own component, and a 2013 paper named TensorSketch was chosen** |

**Sentence analysis with the new rules** (506,757 tokens):

- The paper's own claims (5 sentences): 3 no longer ask for a citation ("This
  mismatch imposes…", "Model-level compression therefore…", "Consequently, pair
  selection…"); 2 still do ("Model storage redundancy exists at…", "To this end, we
  present TensorDex…").
- The authors' cited sentences: 78 of 89 still ask for a citation (run 1, same
  sentences: 61 of 71). Three no longer do, among them the bold baseline label
  "ZipLLM:" (P5 cites it there again anyway).
- Lists: "via dictionary-based and entropy coding" now gives one spot per technique.
  "Models fine-tuned for reasoning, safety or coding exhibit…" gives one spot on the
  claim, as the authors cite. But "Lossy scientific codecs and inference-time
  quantization cannot guarantee exact recovery" also became one claim spot, where
  the authors cite each kind of technique: the rule is too broad for subjects that
  are classes of techniques with their own literature.

New findings:
- **The paper's own names are not all known.** `\tensorsketch` is defined by the
  paper like `\system`, but only the system's name is treated as its own.
- **The list-as-subject rule needs narrowing** to subjects that are not themselves
  citable techniques.

Both fixed the same day (owner's approval), not yet measured:
- The paper's own names now include its components: a macro whose name shares the
  leading word part of the system's name (TensorID, TensorSketch, TensorX,
  TensorPred, TensorStore, TensorDedup for TensorDex). Macros for the systems a
  paper compares against (ZipNN, ZipLLM, BitX, FM-Delta) never share it and stay
  citable. A spot on an own name is never searched, whatever the analysis says.
- The list-as-subject rule applies only when the items are not themselves citable
  techniques; "Lossy scientific codecs and inference-time quantization cannot…"
  gives one spot per item again. Kept work is not reused (scope journal-7).

## Run 2 (2026-12-21, commit `77e6f14`)

The second complete run, after everything above. GPU 1 was in use by another user, so
search queries were embedded through the API and reranking ran on the CPU (the same
models). Files: `data/eval/whole_paper/TensorDex-review/run2/`.

| | Run 1 | Run 2 | Authors |
|---|---|---|---|
| Sentences read | 212 of 299 | 284 of 284 | |
| Citations written | 188 | 171 | 157 |
| The authors' own choice | 23 | 42 | |
| Cites one of theirs or is cited by one | 41 | 13 | |
| Often cited together with one | 14 | 6 | |
| No citation evidence | 42 | 18 | |
| At a sentence the authors left uncited | 61 | 87 | |
| Authors' cited sentences that got a citation | 34 of 63 | 42 of 63 | |
| Authors' works written at their sentence | 19 of 106 | 25 of 106 | |
| Left for the author (uncertain) | 56 | 74 | |
| Works per bracket: mean / 90th percentile | 2.02 / 6 | 1.52 / 3 | 1.55 / 3 |
| Most works in one sentence | 41 | 15 | 19 |
| Reference entries | 152 | 103 | 106 |
| Cost / time | $2.14 / 41 min | $2.25 / 39 min | |

The engine at work (from the run's records): 210 spots searched; 54 answered from the
name memory (run 1: 0); 63 went to the search agent (1.04 M tokens, the forced last
step 29 times); the origin check chose 73 papers and refused 83; 63% of prompt tokens
came from DeepSeek's cache; 11 preprint entries got full author names.

Still wrong or weak in what was written:
- Web pages: "Git LFS" got a Hugging Face blog post, "rolling hashes" a page titled
  "rolling hash", "Amazon S3" twice a "Public Data Sets on AWS" page whose title keeps
  a spaced-out address ("http : / / aws . amazon . com"). Of 17 pages written, 2 are
  the authors' own address and 3 another address of the same site.
- "Prior works demonstrate that delta compression can be highly effective" got five
  deduplication papers; the authors cite ZipLLM and FM-Delta.
- 87 citations at sentences the authors left uncited (the whole paper was read this
  time); their quality is not judged by the score. 2 citations could not be placed.

