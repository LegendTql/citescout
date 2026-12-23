# How top systems papers cite, second wave: the body, related work, and which works

Second wave of the study in
[`2026-12-23-citation-placement-study.md`](2026-12-23-citation-placement-study.md).
That first wave labelled introductions and background in 82 papers. This one repeats it
on new papers, adds the sections the first wave did not label (design, implementation,
evaluation, discussion, related work), and asks which works authors choose for each
citation. All material is in [`citestudy_v4/`](citestudy_v4/): the guide, the 11 label
files and memos, the merged synthesis (`SYNTHESIS.md`, with agreement counts, verbatim
examples and proposals), the revision 1 rules the analysts compared against, and the
scripts.

## Method

- **Papers.** 64 picked at random (seed 20261224) among 2024-2025 papers of 13 venues
  with an arXiv HTML rendering; 60 fetched (at the 15 s crawl delay of arXiv's
  robots.txt), 50 analysed: SOSP 8, NSDI 7, OSDI 6, EuroSys 6, MLSys 5, ATC 4, ASPLOS 3,
  SIGCOMM 3, PPoPP 3, SC 2, SIGMOD 2, VLDB 1. None is a paper CiteScout is tested on.
- **Analysts.** 11 Claude subagents, each on 4-6 papers it alone read, in four tasks:
  - INTRO (4 analysts, 16 papers, 1,444 sentences): the first wave's task on new papers;
  - BODY (3 analysts, 12 papers, 4,358 body sentences, 1,067 labels: every cited
    sentence and every uncited one that names an outside thing);
  - RELATED (2 analysts, 12 papers, 298 sentences);
  - SELECT (2 analysts, 10 papers, 399 citation brackets with each work's kind, year,
    citations today and where else the paper cites it).
- Each wrote its labels and a memo of rules with counts and quotes before comparing with
  the current rules (Part C). A twelfth agent merged the memos. Every label file was
  checked: it parses, covers its pack and has no duplicates (3,208 labels).

## Findings

| part | sentences cited | works per cited sentence | first wave |
|---|---|---|---|
| introduction | 196 of 805 (24%) | 2.65 | 23%, 3.06 |
| background | 109 of 639 (17%) | 2.13 | 20%, 2.45 |
| design, implementation, evaluation, discussion | 340 of 4,358 (7.8%) | 1.83 | 8-15% |
| related work | 132 of 298 (44%) | 2.96 | 43%, 3.15 |
| captions, all sections | about 12 of 535 lines (2%) | 1-2 | 3% |

**The introduction and background** (the first wave's rules hold on new papers):
- The first paragraphs carry most citations (57%, 45%, 46% of sentences in paragraphs
  1-3), and the paper's own content is almost never cited (own ideas 7 of 247, own claims
  12 of 125, roadmap 0 of 47, each exception for an outside item inside).
- **Trend sentences come in three kinds** (settles the first wave's disagreement): a
  technology or research activity spreading cites instances; a trend about the world, an
  industry or a quantity cites 1-2 documents that state it (14 sentences in 5 analyses);
  a generic opener, or a trend whose instances the next sentences give, stays bare (15).
- **Prior-work groups are sized by the phrase**: median 2 works; a stated number exactly;
  "the competitors" exactly the baselines; a broad line of research 5-8. 74% of their
  works are cited again elsewhere in the paper.
- **A work first cited inside a group bracket is cited again where it is first named**
  (8 of 11 analyses, over 40 cases, none against).
- A back-pointer that narrows to some works or gives them a property re-cites those works
  ("Most of these works [4 works] focus on ...").

**Design, implementation, evaluation, discussion** (all 3 BODY analysts):
- Sparse: 7.8% of sentences, mostly one work each.
- **Results text never cites**: about 173 results sentences name a baseline, 0 brackets.
  Each baseline is cited once, in the setup's list.
- **Platform versus component**: the platform the code runs on stays bare even when the
  paper builds on it (45 of 54 mentions: PyTorch, CUDA, MPI, Linux, cloud instances); a
  specific library, component or hardware feature the design uses is cited, with its
  documentation page when it has no paper. Dependency lists are bare.
- **Course-level techniques stay bare** where named (0 of about 25: ring allreduce,
  token bucket, cuckoo hashing, Amdahl's law); techniques from another field or a narrower
  literature, and a building block adopted by name, get their reference.
- Precedents: a named one 1 work (10 of 10), plural "prior works" 3 from the paper's own
  works. Explanations of a baseline's behaviour in results: bare in 11 of 14.
- Captions: 3 of 382 body caption lines cited.
- Background-like parts under design or evaluation headings cite like background.

**Related work** (both RELATED analysts):
- Paragraph shape: label (cited 0 of 21) → topic sentence → "Name [x] does ..." sentences
  → verdict (3 of 33) → positioning (2 of 43).
- A topic sentence with group wording ("has been widely studied") is cited (11 of 13),
  with the works the paragraph then names plus 0-3 more; one that defines the category
  before cited instances is bare (21 of 22).
- 56-61% of related-work works appear nowhere else in the paper.

**Which works** (SELECT, 387 brackets):

| spot | works: 1 / 2 / 3+ | chosen as | cited elsewhere in the paper |
|---|---|---|---|
| name, 109 | 101 / 8 / 0 | its reference (105) | 66% |
| technique, 98 | 60 / 28 / 10 | origin 41; own-area systems, landmark, overview | 68% |
| claim, 53 | 26 / 13 / 14 | the document stating it (28) | 52% |
| category, 51 | 10 / 19 / 22 (max 7) | landmark 16, closest 9, own pool 9 | 61% |
| list item, 35 | 20 / 11 / 4 (max 4) | newest 12, stating source 10 | 33% |
| prior work, 21 | 5 / 6 / 10 (max 8) | closest same-problem works (11) | 74% |
| fact, 17 | 15 / 1 / 1 | the document stating the number (16) | 14 of 21 |

- A name's work is the reference the field uses, not always the first; a third of name
  works in one analysis are official pages, not papers.
- Category examples: the paper's own niche or a very new category takes its community's
  works whatever their impact (41% under 50 citations in one analysis); a broad field
  outside the niche takes landmarks (0 under 50 in the other). No analyst saw recent and
  high-impact works alternating.
- Non-paper sources (documentation, repositories, reports, blogs) are normal in every
  section.

## Revision 2 (what follows from this inside the owner's rules)

Sentence analysis (`pipeline/slots.py`, new generic examples 40-44):
- a system compared with, or a tool used, in a results sentence only names it ("describes":
  false), and an explanation of a result by such a system's behaviour gets nothing;
- the three kinds of trend sentence;
- a group phrase with the technique it uses is one slot on the technique; one slot per
  setting; a back-pointer narrowing to some works re-cites those works;
- related work: labels, taxonomy lines, verdicts and positioning bare; a group-worded
  topic sentence cites the works the paragraph names; a defining one does not;
- future work: the outside technique or system a plan would build on gets its slot;
- a plain list of dependencies is bare; a component used for a stated role gets its slot;
- a list item that is one specific technique ("nucleus sampling") is a technique spot
  (its origin), not a category.

Selection: examples are written up to 3 outside the introduction and related work, and
2 for an item of a list everywhere; a body of earlier work keeps up to 5, wide sections
7 (`slot_models.py`). A little-cited category member (under 50 citations) is written
only when the paper names it elsewhere, its own niche (`pipeline/auto.py`): revision 1
wrote them for broad terms, and 17 of LLM-42's 35 wrong citations in its replay were such
works.

## Evidence on the owner's rules (for the owner to decide; not changed)

1. **Captions and table cells**: authors cite about 12 of 535 caption lines; revision 1
   cites each outside name shown at its first appearance in a figure or table.
2. **Household names "unless the paper builds on, measures or makes a claim about them"**:
   authors leave the platform bare even when built on or measured (45 of 54), and the
   testbed hardware always.
3. **A named technique is cited where its paragraph first names it**: course-level names
   stay bare (0 of about 25).
4. **A mere mention cited at its first mention in each further section**: holds in
   related work; in body sections about 86 cited and 53 bare, the bare ones mere mentions.
5. **Caps** (3 / 5 / 7, 15 per sentence): fit about 97% of brackets; exceeded by broad
   research-line groups (up to 8) and some related-work brackets (6 of 24 above 7).
6. **Never in the conclusion**: 3 of 7 visible conclusions cite (future work, baselines).
7. **A fact only from a source's quote**: facts and numbers often come from documentation
   and web pages (7 of 12 body numbers in one analysis).

## Limits

- Claude analysts, one per paper; agreement is across analysts reading different papers.
  The selection counts rest on the works matched to the index (about 60%), and two index
  counts were wrong (0 citations for well-cited works).
- arXiv HTML renderings lose some citations (one paper's references were empty; two have
  duplicated paragraphs, left out of the counts).
- 50 papers of systems venues, 2024-2025; other fields cite differently.
