# How top systems papers cite, third wave: named techniques, terms and lists

Third wave of the study begun in
[`2026-12-23-citation-placement-study.md`](2026-12-23-citation-placement-study.md) and
[`2026-12-23-citation-study-wave2.md`](2026-12-23-citation-study-wave2.md). Revision 1's
replay wrote 35 wrong citations on one test paper, nearly all at list items naming a
common operator or technique ("attention", "AllReduce", sampling methods). This wave asks
which named techniques, concepts and category terms authors cite at all, with what kind
of work, and how lists of terms are cited; and it adds selection data. Material in
[`citestudy_v5/`](citestudy_v5/): guide, labels, memos, the merged synthesis
(`SYNTHESIS.md`, with per-analyst agreement, examples and a test for terms), the rules
compared against (revision 2) and the pack script.

## Method

- **Papers.** 16 new papers picked at random (seed 20261225; 2024-2025; at most two per
  venue among OSDI, SOSP, NSDI, EuroSys, ASPLOS, ATC, FAST, SIGCOMM, MLSys, PPoPP, SC,
  VLDB, SIGMOD) and fetched at the 15 s crawl delay, plus 10 fetched in the second wave and
  not analysed then; one dropped (too short). 25 papers, none tested on.
- **Analysts.** 6 Claude subagents, each alone on 4-5 papers:
  - TERMS (4 analysts, 16 papers): every term naming a technique, algorithm, operator,
    protocol, data structure, concept, phenomenon or category, at its first mention in the
    introduction, background and design: cited or not, its level (course, field, niche,
    other field), its use (core, used, mentioned, listed, explained), the kind and number
    of works; 1,103 first mentions;
  - SELECT (2 analysts, 9 papers): which works each bracket holds; 134 brackets.
- A seventh agent merged the memos and pooled the labels. Every label file was checked
  (parses, covers its papers; 1,247 labels). Two papers' renderings lost their reference
  lists: they count for whether a term is cited, not for what.

## Findings

241 of 1,103 first mentions carry a citation for the term (22%): introduction 28%,
background 26%, design 15%.

| term | cited for itself |
|---|---|
| course-level (taught under that name in an undergraduate course) | 39 of 416 (9%) |
| field-level | 97 of 426 (23%) |
| the paper's niche | 85 of 207 (41%) |
| from another field | 20 of 54 (37%) |
| operators (GEMM, convolution, joins, AllGather) | 5 of 69, none for its own origin |
| terms the sentence explains | 15 of 171 |
| phenomena ("write stalls", "stragglers") | 5 of 47 (7 more get a claim citation) |
| coined names (one work's name for one method) | 42 of 66 |
| eponyms | 14 of 35 |
| descriptive terms | 84 of 648 |

All four TERMS analysts agree on each line's direction.
- **Course-level terms are cited only in five situations:**
  - the paper rests on the term as its formal basis;
  - a method from another discipline is adopted as a design step;
  - a variant or definition is taken from a work;
  - the term is an eponym or coined phrase;
  - a formula or number is taken from a source.
- **Lists, by kind:**

  | kind of list | lists | bare |
  |---|---|---|
  | generic vocabulary (operators, algorithms, data structures, model classes) | 47 | 44 |
  | inventories (hardware, steps, components, metrics) | 17 | 14 |

  - The 6 exceptions carry one bracket from a source that covers every item.
  - Named variants are cited item by item (8 of 10 lists).
  - Approaches of the paper's area and application domains get works per item when cited
    (26 of 29 cited lists), mostly one work per item.
  - Application lists stay bare as openers or setup labels (7 of 22).
- **Kind of work:**
  - Eponyms and coined names get their origin or the field's canonical reference (43 of
    60).
  - Descriptive techniques more often get the systems of the paper's area that practise
    them (23 such brackets, 12 landmark or mixed) than their origin (23).
  - Recent papers that merely work on a well-known technique: 4 of 225 brackets.
  - Specs and official pages stand for standards and hardware features (18 brackets).
- **Categories:** 80 of 184 cited.
  - The median is 2 works, and 31 of 83 hold a single work.
  - 62% of their works are cited elsewhere in the same paper.
  - 23 of 127 have under 50 citations, almost all from the paper's own works or its
    competing category.
- **Later sections:** a term is cited again where the section re-introduces it, adopts it
  or takes a property from it, not at every first mention (re-cited at the exact first
  mention in 5 of 14 matched cases, into design sections 1 of 16 in one analysis).
- **Selection:**
  - Names: their origin (51 of 55 brackets), one work (53 of 55).
  - List items: one work (11 of 12).
  - 60% of works are cited elsewhere in the paper.
  - "Newest" was the principle of 1 of 116 brackets.

A seven-step test on these labels (earlier section, operator or phenomenon, list kind,
eponym or coined name, explained or standard, category, descriptive technique) agrees with
the authors on 910 of 1,103 first mentions (82.5%). "Never cite" scores 78.2%, and a literal
reading of revision 2 (a slot for every named technique) scores 59.5%, writing 566 slots
where the authors put 241.

## Revision 3 (inside the owner's rules)

Sentence analysis (`pipeline/slots.py`):
- a list of common technical vocabulary or an inventory gets no slots; an approach in a
  list gets works that use it; an eponym or coined name gets its origin;
- a phenomenon or problem is not a category; a sentence saying that it occurs is a
  claim; a general statement illustrated by problems is one claim;
- a group phrase with the technique it uses is one spot on the group phrase, with systems
  that use the technique;
- a verdict gets a body of earlier work only when it presents that work as proposed or
  studied; a shortcoming of "existing approaches" and a list of shortcomings get none
  (from revision 2's replay, where two such sentences got 12 works the authors left out).

## Evidence on the owner's rules (for the owner to decide; not changed)

1. **"The technique is cited where its paragraph first names it"**: course-level terms
   carry no citation in 377 of 416 first mentions, operators in 64 of 69, explained terms
   in 156 of 171. Where authors do cite a term, the citation sits at a later sentence that
   adopts or uses it in 22 cases.
2. **"A list of applications, domains or consequences gets one spot per item"**: 15 of 22
   such lists carry works per item; the 7 bare ones are openers, adoption sentences or
   workload labels.
3. **"A category is cited again at its first appearance in each section"**: re-cited
   where the section takes something from it; at the exact first mention in 5 of 14.
4. **Household names "unless the paper builds on, measures or makes a claim about them"**:
   standards, buses and hardware features the paper uses carry a citation in 4 of 18.
5. **Category counts 2-5**: 31 of 83 cited categories hold one work; 7 hold more than 5.
6. **"Well-cited members first"**: authors choose by the paper's own works and closeness.
7. **Facts and claims from a quote**: 2 of 8 facts are counts the authors made from the
   cited page; about 6 claims are shown in the works' body, not stated.

## Limits

- Claude analysts, one per paper; level and name kind are the analysts' and the merger's
  judgement. Two papers without reference lists, one survey among the 16 TERMS papers.
- 25 papers of systems venues, 2024-2025.
