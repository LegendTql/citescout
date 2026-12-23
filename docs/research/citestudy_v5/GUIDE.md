# How do top systems papers cite? Third wave

You are one of several independent analysts. Each reads a few recent papers from top
systems venues (OSDI, SOSP, NSDI, EuroSys, ASPLOS, ATC, FAST, SIGCOMM, MLSys, PPoPP, SC,
VLDB, SIGMOD; 2024-2025) and works out, from what the authors actually did, the logic of
their citations. Work only from your papers. Do not search the web and do not read any
file other than the ones named in your task.

The goal is a tool that adds citations to a draft the way a careful author of such a
paper would: the right sentences, the right place in the sentence, the right kind and
number of works, the right works, and no citation where a good author would put none.
Two earlier waves (19 analysts, 132 papers) studied which sentences carry citations in
every section and, on 10 papers, which works authors choose. This wave looks closer at
two things the tool still gets wrong: which named techniques, concepts and category
terms get a citation and with what kind of work, and which works authors choose.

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

### Task TERMS: named techniques, concepts and category terms

Sentences in the introduction (`I`), background (`B`) and design (`D`) carry ids; the
references carry what is known of them, as in Task SELECT below.

Go through these sections and find every term that names a technique, algorithm,
operator, protocol, data structure, concept, phenomenon, or a category of systems,
techniques, models or problems ("speculative decoding", "attention", "AllReduce",
"consistent hashing", "LSM-trees", "serverless computing", "tail latency",
"vector databases"). Leave out names of single systems, products, models, datasets and
tools (those are always cited at first mention; earlier waves settled them), and the
paper's own components. For each term, label its first mention in each of these
sections (I, B, D), cited or not:
`{"paper": "<file>", "id": "B3.2", "term": "...", "type": "technique|algorithm|operator|protocol|data_structure|concept|phenomenon|category", "level": "course|field|niche|other_field", "use": "core|used|mentioned|listed|explained", "cited": true, "n": 2, "works": "origin|canonical|landmark|survey|textbook|own_area_users|recent_instances|docs|mixed", "years": "2017, 2023", "cites_today": "120000, 40", "elsewhere": 1, "in_list": false, "note": "..."}`
- `level`: `course` (taught under that name in an undergraduate systems, networking,
  databases, security, ML or algorithms course: LRU, two-phase commit, attention,
  gradient descent, hash table), `field` (known to every researcher of the paper's
  field but not taught in courses), `niche` (the paper's own narrow topic), `other_field`
  (from another field than the paper's).
- `use`: `core` (the paper builds on it or is about it), `used` (the design uses it),
  `mentioned` (named in passing), `listed` (one item of a list), `explained` (the
  sentence explains how it works).
- `works`: what kind of work the bracket holds: `origin` (the work that introduced it),
  `canonical` (the reference the field cites for it, not the first), `landmark`
  (best-known works using or defining it), `survey`, `textbook`, `own_area_users`
  (systems of the paper's own area that use it), `recent_instances` (recent papers that
  work on it), `docs`, `mixed`. Use `n` 0 and leave `works` empty when not cited.
- `in_list`: the term is an item of a list of terms in one sentence
  ("matrix multiplication, attention and normalization"; "top-k, top-p or temperature").

Memo: answer 1-6 with rules, counts ("cited 4 of 31 course-level terms") and 1-3 verbatim
examples each:
1. Which terms are cited at their first mention and which stay bare? How do `level` and
   `use` decide it? Is a course-level term ever cited, and when?
2. When a term is cited, what kind of work and how many? When the origin, when a
   canonical or landmark work, when a survey, when the systems of the paper's area that
   use it, when recent papers? Do authors ever cite, for a well-known technique, recent
   papers that merely work on it?
3. Lists of terms in one sentence: cited per item, once for the whole list, or not at
   all? With what?
4. Category terms (a family of systems or techniques): how many works, and which (most
   cited, newest, closest to the paper, the paper's own pool)? How often little-cited
   works (under about 50 citations today), and for which categories?
5. The same term in a later section: cited again? With the same works?
6. Give a test a program could apply to decide, for a term, (a) whether to cite it and
   (b) which kind of work to cite, with the cases it gets wrong in your papers.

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
