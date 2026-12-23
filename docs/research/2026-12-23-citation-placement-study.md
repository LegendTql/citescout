# Which sentences carry citations in top systems papers, and how many works

Date: 2026-12-23 · Branch `improve-loop`
Raw material: `research/citestudy_v3/` (guide, the eight memos, labels, statistics, the
merged rules in `SYNTHESIS.md`, the scripts, the list of papers).

## Question

The study of 2026-12-14 looked at citations that exist: what a bracket attaches to and
what kind of work it names. It did not look at the sentences without a citation, nor
at how citing differs between sections. The owner's observation that CiteScout's
introductions carry far fewer citations than a normal paper's asks exactly that: which
sentences does a careful author cite, where in the sentence, which works and how many,
and which sentences does the author leave bare?

## Method

- **Papers.** 82 papers from OSDI, SOSP, NSDI, EuroSys, ASPLOS, ATC, FAST, MLSys and
  SIGCOMM, 2024-2025, drawn at random per venue from the index: 56 from arXiv's HTML
  renderings (made from the authors' LaTeX; fetched at one request every 16 s, as
  arXiv's robots.txt allows for `/html`; `/e-print` and `/src` are disallowed there)
  and 26 from the PDFs we hold (OSDI, NSDI, ATC, FAST), read with `pdftotext`. None is
  a test paper of the improvement loop, and no 2026 paper was used, so the unseen test
  papers can still come from 2026.
- **Statistics** over all 82 (`section_stats.txt`): per section type, the share of
  sentences with a citation, works per cited sentence, citations in captions, tables
  and footnotes, repeats, kinds of cited work. The PDF set agrees with the HTML set at
  the section level; its paragraph boundaries are less reliable.
- **Labels.** Eight Claude analysts, working independently, read 4-5 papers each (39
  papers) and labelled every sentence of the introduction and of background or
  motivation sections: what the sentence does (13 roles), whether the authors cited it,
  why (7 reasons) or why not (7 reasons), and for cited ones the anchor words, the
  number and kind of works. 3,132 labels (`label_stats.txt`). Each analyst then wrote a
  memo of rules with verbatim evidence and, only after that, compared them with the
  tool's current rules (`current_rules.md`). A ninth agent merged the memos
  (`SYNTHESIS.md`, with how many of the eight support each rule); its counts were
  checked against the labels.

## Findings

| Section (56 HTML papers) | Sentences cited | Works per cited sentence |
|---|---|---|
| abstract | 2 of 407 (0%) | |
| introduction | 552 of 2,428 (23%) | 3.06 (111 sentences with 5 or more) |
| background, motivation | 462 of 2,365 (20%) | 2.45 |
| design | 689 of 9,052 (8%) | 1.84 |
| implementation | 100 of 1,025 (10%) | 1.65 |
| evaluation | 458 of 5,708 (8%) | 1.77 |
| discussion | 65 of 444 (15%) | 2.08 |
| related work | 500 of 1,165 (43%) | 3.15 |
| conclusion | 10 of 300 (3%) | |

1. **Introductions are dense because a few sentences carry many works.** By paragraph,
   56%, 41%, 35%, 24% of the sentences of paragraphs 1-4 are cited, then 7-19%. A
   median introduction cites 23 different works. Half of its works (590 of 1,156 in the
   labels) are examples: one bracket per listed application, domain or consequence,
   instances of a trend, groups of prior work.
2. **A trend or adoption sentence** ("X has become the standard way to ...") is cited in
   45 of 75 cases with 5.4 works each, the most of any kind of sentence: the systems,
   models or products that are instances of the trend, not a work that states it (6 of
   8 analysts; 2 saw surveys where no instances are listed). A bare value judgement is
   not cited.
3. **A claim about the world** (deployments, practice, workloads, hardware, costs) is
   cited in 55% of introduction sentences, with a median of 2 sources; "systems
   typically do Y" claims get the systems that do Y. A third of the evidence comes from
   sources without an abstract: product and price pages, datasheets, vendor blogs, news.
4. **What earlier work did** is cited in 78% of cases, right after the noun phrase
   ("Prior studies [..] have proposed ..."), with the works the paper discusses
   elsewhere, not new ones (6 of 8). "Following prior work [..]" cites exactly the works
   followed (8 of 8).
5. **The paper's own content is never cited as a whole** (8 of 8): of 1,212 own
   sentences, the 91 cited carry a citation only at an outside name inside them (a base
   system, tool, model, dataset, baseline, borrowed technique) or at an outside fact the
   design relies on.
6. **What stays bare though it is outside content** (8 of 8): a textbook explanation of
   a well-known mechanism (468 labels; a technique is cited once, where its paragraph
   first names it); a sentence that keeps describing a work cited earlier in the
   paragraph (223); a general sentence whose examples or evidence follow in the next
   1-3 sentences (98); household names (general-purpose languages, operating systems,
   ubiquitous protocols, testbed hardware) unless the paper builds on or measures them;
   a "prior work" phrase that points back to works cited earlier in the section.
7. **Repeats:** 6% of citations repeat a work in the same paragraph (only when the
   sentence takes a new claim from it), 14% one from another paragraph of the section,
   25% one from an earlier section (at its first mention in the section).
8. **Places the tool never cites:** abstracts, roadmaps and contribution lists are never
   cited. Captions (36 of 1,397, in 19 of 56 papers) and table cells (175 of 8,178, in
   19 papers) carry citations only for a named dataset, baseline or technique shown;
   conclusions 10 of 300 sentences.

## CiteScout against these figures

Share of sentences cited, the authors and CiteScout's latest replay (round 3), counted
with a rough sentence splitter on the drafts:

| Section | TensorDex authors / CiteScout | LLM-42 authors / CiteScout |
|---|---|---|
| introduction | 22% / 15% | 23% / 16% |
| background | 56% / 68% | 8% / 25% |
| design | 12% / 16% | 7% / 14% |
| evaluation | 21% / 19% | 3% / 9% |

Too few in introductions, too many in background and design (LLM-42), as the study
predicts from the current rules: trend and practice sentences go to `claim` (a quote
stating the claim, at most 3 works) and most get nothing; a list illustrating a claim
gets one slot; and there is no test for common knowledge, for continuation of a cited
work without a pointer word, or for a general sentence backed by the next one.

## Proposed changes (details and generic examples in `SYNTHESIS.md`, section 3)

Within the owner's rules:

- **P1** A trend or adoption sentence gives its technology term a `category` slot
  (instances of it), not a `claim`.
- **P2** Each listed application, domain, technology or consequence in a context
  sentence gets its own slot; names that only illustrate one claim keep one.
- **P3** "X typically does Y" and "practitioners have found Z" cite instances.
- **P4** An outside fact inside an own sentence gets a claim or fact slot; a verdict that
  introduces its works gets a slot at the prior-work noun phrase, the judgement none.
- **P5** `prior_work`, precedents and unnamed used artifacts take the draft's own works
  first; back-pointers and comparison objects get no slot.
- **P6** A common-knowledge test: no slot for explaining a mechanism taught in a standard
  course of the field; the technique is cited where its paragraph first names it.
- **P7** Look behind and ahead within the paragraph: no slot for a continuation of a
  cited work, nor for a general statement whose instances follow.
- **P8** No name slot for household names and testbed hardware unless the paper builds
  on, measures or makes a claim about them.
- **P9** Repeat bookkeeping per paragraph and section, as in finding 7.
- **P10** Small fixes: a number about a named system rides on the name's citation;
  topic run-in labels ("Threat model.") get nothing.

Evidence against rules the owner set (the owner decides; the study only reports):
claims written only with an abstract quote (a third of the authors' evidence has no
abstract); the caps of 3 and 5 (exceeded by 36 of 120 example sentences in
introductions, and by related-work topic sentences in every analyst's papers); the
50-citation floor for category members (7 of 8: authors pick the closest and newest);
prior work topped up by search with recent and high-impact works alternating (nobody saw
it); a category cited once per paper (8 of 8 see it again per section); no citations in
captions and tables (a third of the papers cite named works there); every "Name:" label
cited (authors leave a label bare when the first sentence after it cites).

## Limits

- The analysts are Claude models, as is the merging agent; the labels were not checked
  by a second analyst per paper. Rules carry the number of analysts (of 8) who saw them.
- 39 papers were labelled, intros and background only; design, evaluation and related
  work rules come from reading and the statistics over 82 papers.
- Text from PDFs loses some paragraph breaks; the HTML set gives the paragraph figures.
