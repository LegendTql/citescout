# How do top systems papers decide which sentences carry citations?

You are one of several independent analysts. Each reads a few recent papers from top
systems venues (OSDI, SOSP, NSDI, EuroSys, ASPLOS, ATC, FAST, MLSys, SIGCOMM; 2024-2025)
and works out, from what the authors actually did, the logic of where citations go.
Work only from your papers. Do not search the web and do not read any other file than
the ones named in your task.

The goal is a tool that adds citations to a draft the way a careful author of such a
paper would: the right sentences, the right place in the sentence, the right kind and
number of works, and no citation where a good author would put none.

## Your files

Each paper is a markdown file. Every sentence is a line. Citations appear as `[12, 40]`;
the cited references are listed at the end. Sentences of the introduction (`I3.2` =
paragraph 3, sentence 2) and of background or motivation sections (`B5.1`) carry ids.
Related work is shown whole; other sections show the paragraphs that cite and their
neighbours. The text comes from the arXiv HTML or from the PDF; a little noise (a
figure label, a broken sentence) can occur: skip what is unreadable.

## Part A: label every sentence with an id

One JSON object per line (JSONL), for every `I..` and `B..` sentence:

```json
{"paper": "<file name>", "id": "I3.2", "role": "...", "cited": true, "why": "...", "expected": "...", "anchor": "...", "n": 2, "works": "...", "note": "..."}
```

- `role`, what the sentence does (pick one):
  - `FIELD`: importance, adoption or trend of a field or technology ("LLMs now power ...").
  - `WORLD`: a claim or fact about the world: workloads, hardware, deployments, costs,
    industry practice ("GPU memory has grown slower than model size").
  - `TECH`: explains how an existing technique, system, model or concept works
    (textbook or background exposition: "the KV cache stores the keys and values ...").
  - `PRIOR`: what specific earlier work proposed, did or found (named or not).
  - `VERDICT`: the authors' assessment of earlier work (a limitation, a gap).
  - `PROBLEM`: a problem or challenge stated as true of the field (not the paper's own
    measurement).
  - `OWN_OBS`: the authors' own measurement, observation or analysis.
  - `OWN_IDEA`: the paper's insight, approach, design or system.
  - `OWN_CLAIM`: contributions, claims of novelty, summary of results.
  - `ROADMAP`: organisation of the paper or section.
  - `DEF`: definitions, notation, problem formulation.
  - `EXAMPLE`: an illustrative or hypothetical example.
  - `OTHER`.
- `cited`: whether the authors put a citation in the sentence (copy from the text).
- `why`:
  - when cited, the main reason (one): `ORIGIN` (credits a named system, technique or
    term), `EVIDENCE` (supports a claim or fact), `EXAMPLES` (representative instances of a
    class or list), `POINTER` (where to read more, a survey, a body of work), `NUMBER`
    (the source of a number), `USE` (a tool, dataset, model or baseline the paper uses),
    `CONTRAST` (work the paper compares itself with).
  - when not cited, the main reason (one): `OWN` (the paper's own content), `COMMON`
    (common knowledge in the field that nobody cites), `COVERED` (a citation earlier in
    the same paragraph already gives the source of what this sentence continues to
    describe), `FORWARD` (the next sentence carries the citation for it), `GENERIC`
    (too general or vague to cite), `HEDGED` (speculation, hypothetical), `MISSING` (a
    careful reviewer would ask for a citation here; the authors left it out).
- `expected`, only for uncited sentences: `yes` if a careful author would normally cite
  here, `no` otherwise. (`MISSING` implies `yes`.)
- `anchor`, only for cited sentences: the exact words the citation follows (a name, a
  phrase, the end of a clause, or "sentence end").
- `n`, only for cited sentences: how many works the sentence cites in total.
- `works`, only for cited sentences: what kind of works, e.g. "systems papers",
  "the original paper of the technique", "a survey", "product pages", "benchmark
  papers", "industry report", "measurement study", "models (papers or model cards)".
- `note`: optional, a few words.

## Part B: a memo of rules, with evidence

Write a markdown memo answering each question below with rules a tool could follow, and
for each rule 1-3 verbatim examples from your papers (sentence id or quote) and how
often you saw it ("in 4 of 5 papers"). Mark rules you are unsure of. Prefer concrete
tests ("a sentence whose subject is a technology class and whose verb states adoption
...") over vague advice.

1. **Which sentences carry citations, and which do not?** Give a decision procedure in
   order: what does a sentence have to contain to need a citation? What looks like it
   needs one but does not? (Common knowledge, the paper's own content, continuation of a
   described work, a general statement backed by the next sentence ...)
2. **The introduction.** How is it built, paragraph by paragraph (e.g. context,
   problem, limits of existing work, insight, design, results, contributions), and which
   paragraphs and sentence roles carry citations? How many works does each kind of
   sentence cite? Why does an introduction typically cite many works even though it is
   mostly about the paper?
3. **Background and motivation.** When does an explanation of an existing technique or
   system carry a citation (first mention, every sentence, only the first sentence of a
   paragraph)? Do the authors' motivation measurements cite anything (their setup,
   models, traces)?
4. **Related work.** How are paragraphs organised; how many works per sentence; what
   is cited at the paragraph's topic sentence vs the sentences that describe single
   works; how do the authors position themselves?
5. **Design, implementation, evaluation.** What gets cited there (techniques used,
   tools, libraries, baselines, datasets, models, hardware, numbers)? What is never
   cited? How are baselines, workloads and models cited (in the text, in a list, in a
   table)?
6. **Placement inside a sentence.** At a name, after a phrase, at the end of the clause
   or of the sentence? One bracket for several works or one per item?
7. **Repeats.** When is a work cited again (same paragraph, same section, later
   section)? When does a later mention of a cited work go uncited?
8. **Kinds and numbers of works.** For each sentence role, what kind of works and how
   many (one origin paper, 2-5 representative systems, product pages, surveys, recent vs
   classic, high-impact vs any)?
9. **Anything else** a tool must know to cite like these authors (tables, captions,
   footnotes, URLs in footnotes, citing models and datasets, self-citations).

## Part C: compare with the current rules (only after Parts A and B are written)

Then read `current_rules.md` (the rules the tool follows today). For each rule that
your papers contradict, or each case your papers show that the rules miss, write one
bullet: the rule, what your papers do instead, the evidence (ids or quotes), and how
sure you are. Also list the rules your papers confirm. Put this at the end of the memo
under the heading "Part C".
