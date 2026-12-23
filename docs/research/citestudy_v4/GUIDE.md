# How do top systems papers cite? Second wave

You are one of several independent analysts. Each reads a few recent papers from top
systems venues (OSDI, SOSP, NSDI, EuroSys, ASPLOS, ATC, FAST, SIGCOMM, MLSys, PPoPP, SC,
VLDB, SIGMOD; 2024-2025) and works out, from what the authors actually did, the logic of
their citations. Work only from your papers. Do not search the web and do not read any
file other than the ones named in your task.

The goal is a tool that adds citations to a draft the way a careful author of such a
paper would: the right sentences, the right place in the sentence, the right kind and
number of works, the right works, and no citation where a good author would put none.
A first wave of eight analysts studied introductions and background sections; this wave
goes further: the other sections, and how authors choose the works they cite.

## Your files

Each paper is a markdown file. Every sentence is a line. Citations appear as `[12, 40]`;
the cited references are listed at the end. Sentences you label carry ids (the prefix
says the section: `I` introduction, `B` background or motivation, `D` design, `M`
implementation, `E` evaluation, `X` discussion, `R` related work; `E3.2` = paragraph 3,
sentence 2 of the evaluation). The text comes from arXiv's HTML rendering; a little
noise (a figure label, a broken sentence) can occur: skip what is unreadable.

## Codes (the same as in the first wave)

- `role`, what the sentence does: `FIELD` (importance, adoption or trend of a field or
  technology), `WORLD` (a claim or fact about the world: workloads, hardware,
  deployments, costs, practice), `TECH` (explains how an existing technique, system,
  model or concept works), `PRIOR` (what specific earlier work proposed, did or found),
  `VERDICT` (the authors' assessment of earlier work), `PROBLEM` (a problem stated as true
  of the field), `OWN_OBS` (the authors' own measurement or observation), `OWN_IDEA` (the
  paper's insight, design or system), `OWN_CLAIM` (contributions, novelty, summary of
  results), `ROADMAP`, `DEF` (definitions, notation), `EXAMPLE` (illustrative or
  hypothetical), `SETUP` (evaluation setup: hardware, software, baselines, workloads,
  datasets, models, metrics), `RESULT` (the paper's own results), `OTHER`.
- `cited`: whether the authors put a citation in the sentence (copy from the text).
- `why` when cited (one): `ORIGIN` (credits a named system, technique or term),
  `EVIDENCE` (supports a claim or fact), `EXAMPLES` (instances of a class or list),
  `POINTER` (where to read more), `NUMBER` (the source of a number), `USE` (a tool,
  dataset, model, library or technique the paper uses), `BASELINE` (a system compared
  against), `CONTRAST` (work the paper sets itself apart from), `PRECEDENT` (a method or
  setting followed: "following [x]").
- `why` when not cited (one): `OWN` (the paper's own content), `COMMON` (common
  knowledge in the field), `COVERED` (a citation earlier in the paragraph or section
  already gives the source of what this sentence continues to describe), `FORWARD` (the
  next sentences carry the citation for it), `GENERIC` (too vague to cite), `HOUSEHOLD`
  (a name everyone knows: a language, operating system, protocol, everyday tool, the
  testbed's hardware), `REPEAT` (the work was cited before in the paper and this mention
  takes nothing new from it), `HEDGED`, `MISSING` (a careful reviewer would ask for a
  citation here).

## Tasks

Your task message names one task. Write the labels as JSONL (one object per line) and
the memo as markdown, to the paths your task message gives.

### Task INTRO: introductions and background (replication)

Label every `I..` and `B..` sentence:
`{"paper": "<file>", "id": "I3.2", "role": "...", "cited": true, "why": "...", "expected": "yes|no (uncited only)", "anchor": "words the citation follows", "n": 2, "works": "kind of works", "note": "..."}`

Memo: answer 1-4, each with rules, how often you saw them ("in 3 of 4 papers") and 1-3
verbatim examples (id or quote):
1. A trend or adoption sentence ("X has become popular for ..."): what do authors cite,
   instances of X (systems, models, products) or works that state the trend (surveys,
   reports)? When a trend sentence lists no instances, what then?
2. An unnamed group of earlier work ("prior systems ...", "existing approaches ..."):
   how many works, and are they the works the paper discusses elsewhere (related work,
   evaluation) or others?
3. The introduction's results and design paragraphs: are baselines, benchmarks and
   building blocks cited there when they are cited again later? Is a technique first
   named in the introduction's design summary cited there or only in the design section?
4. Which sentences of the introduction and background would a careful author cite that a
   tool might miss, and which might a tool cite that authors leave bare? Give concrete
   tests.

### Task BODY: design, implementation, evaluation, discussion

Label every `D..`, `M..`, `E..`, `X..` sentence that is cited, and every uncited one that
names an outside system, tool, library, model, dataset, benchmark, trace, hardware
product or named technique, or states a number or fact the authors did not measure
(skip the other uncited sentences):
`{"paper": "<file>", "id": "E2.1", "role": "...", "cited": false, "why": "HOUSEHOLD", "names": ["Linux", "A100"], "anchor": "...", "n": 0, "works": "...", "note": "..."}`
(`names`: the outside names in the sentence, cited or not.)

Memo: answer 1-6 with rules, counts and examples:
1. What is cited in design, implementation, evaluation and discussion, and what is never
   cited (techniques used, building blocks, libraries, tools, baselines, workloads,
   datasets, models, traces, hardware, numbers, metrics)?
2. Baselines: where are they cited (setup paragraph, list, table, results text, figure
   captions), and how often again after the first time?
3. Household names and hardware: which outside names go uncited, and where is the line
   (cite Kubernetes? PyTorch? CUDA? an A100? a cloud instance type?)
4. Borrowed techniques and precedents in the design: cited at first use in the section
   only, or each time? "Following [x]", "as in [x]", "similar to [x]": how many works?
5. Numbers and facts in these sections: which come with a source?
6. Captions, tables and footnotes in these sections: what do they cite?

### Task RELATED: related work

Label every `R..` sentence:
`{"paper": "<file>", "id": "R2.3", "role": "PRIOR|VERDICT|OWN_CLAIM|...", "cited": true, "why": "...", "anchor": "...", "n": 5, "works": "...", "intro": "yes|no|some", "note": "..."}`
(`intro`: are the works cited here also cited in this paper's introduction? Check the
numbers.)

Memo: answer 1-5 with rules, counts and examples:
1. How is a paragraph built (label, topic sentence, single works, positioning)? Which of
   these sentences carry citations, and how many works each?
2. A topic sentence for a category: how many works, which (the ones the paragraph then
   describes, or others too), one bracket or one per sub-category?
3. A sentence describing one work: one citation at its name; are follow-up sentences
   about the same work cited again?
4. Positioning sentences ("Unlike these, we ..."): cited or not?
5. How much of related work repeats works from the introduction, and does it add many
   works cited nowhere else?

### Task SELECT: which works do authors choose?

The references at the end of each file carry, between ⟨ ⟩, what is known of each: its
kind, its year, how many citations it has today (from a local index; "not in the index"
when it was not found, which says nothing about the work), and the other sections of
the paper that cite it. Citation counts are as of today, after the citing paper appeared.

For every cited sentence `I..` and `B..`, write one label per citation bracket:
`{"paper": "<file>", "id": "I2.1", "anchor": "...", "spot": "name|technique|category|claim|fact|prior_work|precedent|list_item|other", "n": 4, "principle": "...", "newest_year": 2024, "oldest_year": 2017, "elsewhere": 3, "note": "..."}`
- `spot`: what the bracket is for (a named thing, a technique, a category's examples, a
  claim, a fact or number, a group of earlier work, a method followed, a list item).
- `principle`, the main reason these works and not others (one): `ORIGIN` (the work
  that introduced it), `LANDMARK` (the best-known works of the area), `NEWEST` (recent
  works), `CLOSEST` (works closest to this paper's own problem), `OWN_POOL` (works this
  paper discusses or compares with elsewhere), `SELF` (the authors' own earlier work),
  `SOURCE` (the document that states the fact: a report, a product page, a measurement
  study), `SURVEY` (an overview), `MIXED`.
- `elsewhere`: how many of the bracket's works are cited in another section too.

Memo: answer 1-5 with rules, counts and examples:
1. For each `spot`, how do authors choose the works: origin, landmark, newest, closest,
   the paper's own pool, self, source documents? How many?
2. Category examples: are they the most cited works of the category, or the newest, or
   the ones closest to the paper? How often is a little-cited work (below about 50
   citations today) chosen, and when?
3. Claims and facts: papers or other documents (product pages, reports, blogs)? A paper
   that states the claim in its abstract, or one that shows it in its body?
4. How often are the works of a bracket cited elsewhere in the same paper? Could a tool
   pick them from the paper's own other citations?
5. Recency: how old are the works, by spot? Does "recent" in the sentence change it?

## Part C (all tasks): compare with the tool's current rules

Only after your labels and memo are written, read `current_rules.md` (next to this
guide). For each rule your papers contradict, or each case they show the rules miss,
write one bullet: the rule, what your papers do instead, the evidence, and how sure you
are. Also list the rules your papers confirm. Put it at the end of the memo under
"Part C".
