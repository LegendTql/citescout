# Citation-intent annotation guide (CiteScout citation study)

Goal: learn WHY authors of top systems papers cite each reference, at the level of the exact
word/phrase/clause the citation attaches to, so we can design how an automatic tool decides
"does this paper fit this citation slot?". You are analysing, not judging the paper's quality.

Each input row (JSONL) is ONE in-text citation instance: `id`, `paper`, `section`, `sentence`,
`prev`/`next` (neighbouring sentences), `marker` (e.g. "[37]"), `anchor_window` (the ~10 words
right before the marker), `cites_in_sentence`, `adjacent_markers`, `ref` (cited work: title,
year, venue, authors; `ref.index` = our local index record with venue, CCF tier, citation count,
abstract when we have it), `ref_raw` (raw reference string). Text came from GROBID; a few
sentences/references may be mangled: mark those `extraction_error: true` and move on.

## Output: one JSON object per input row, same `id`, these fields exactly

- `anchor_text`: the exact word(s) in the sentence this citation attaches to (copy verbatim; e.g.
  "Memcached", "quick demotion", "object popularity follows a power-law distribution",
  "Most works on cache eviction algorithms"). For a citation at the end of a clause supporting
  the whole clause, copy the clause.
- `granularity`: `word` (single token/name) | `phrase` (multi-word noun/technique phrase) |
  `clause` | `sentence`.
- `anchor_type`:
  - `named_entity` — a specific named system, tool, algorithm, protocol, product, dataset,
    benchmark, language, company/service (e.g. "ARC", "Memcached", "PBFT", "YCSB", "Twitter").
  - `technique` — an unnamed method/mechanism/idea ("quick demotion", "TLA+-style refinement proofs").
  - `fact_number` — a specific quantitative or factual statement (numbers, measurements, dates).
  - `claim` — a qualitative claim/observation ("X is widely used", "workloads are skewed").
  - `topic` — a research area / body of work ("prior work on Byzantine consensus").
  - `term` — a term or concept being defined or introduced.
  - `other`.
- `role` (why it is cited): `background` | `example_in_list` | `use_or_build_on` (we use / adopt /
  extend it) | `compare_contrast` (differs from / limitation of / improves over) | `baseline_or_eval`
  (baseline, workload, dataset, tool in evaluation) | `support_claim` (evidence for a statement) |
  `credit_origin` (credits who introduced an idea/term) | `other`.
- `cue`: the lexical cue in the sentence that signals the role, if any ("such as", "e.g.,",
  "prior work", "we use", "unlike", "is based on", "reported", a number, a name right before the
  marker...). "" if none.
- `support_location`: where in the CITED work the supporting content most likely lives:
  `title` (the name/topic is in the title) | `abstract` | `body_only` (e.g. a number in an
  evaluation table, a design detail) | `not_a_paper` (web page, docs, software, blog, dataset page)
  | `unknown`. Use `ref.index.abstract` when present; otherwise your own knowledge of the work.
- `abstract_sufficient`: could a reader confirm the citation fits from the cited work's TITLE +
  ABSTRACT alone? `yes` | `partial` | `no` | `na` (not a paper / no abstract known).
- `originator`: is the cited work the ORIGIN of the named entity/technique/term (the paper that
  introduced it)? `yes` | `no` | `na` (not entity/technique/term).
- `substitutable`: could a DIFFERENT paper serve this slot equally well? `no` (this exact work is
  required, e.g. the paper that introduced the named system, the source of a specific number) |
  `some` (a few specific works would do, e.g. the 2-3 canonical papers on a topic) | `yes`
  (any reasonable paper on the topic would do).
- `not_a_paper`: true if the reference is software, docs, a web page, blog, standard, dataset page.
- `findability`: your best guess how a writer would most plausibly have found it: `name_lookup`
  (searched the name) | `known_classic` (well-known to anyone in the field) | `keyword_search`
  | `chained` (from another reference's related work / cited-by) | `own_or_group_work`
  (self-citation; check author surnames vs the citing paper if you know them) | `unknown`.
- `confidence`: `high` | `medium` | `low` for your labels overall.
- `extraction_error`: true/false.
- `note`: <= 25 words, only when something is notable (an exception to a pattern, a surprising
  choice, a citation that would be hard for a tool to get right and why).

## After labelling: the rules memo

Write a memo (markdown, 600-1200 words) with:
1. Counts per anchor_type, role, granularity, substitutable, abstract_sufficient (a small table).
2. 6-12 candidate RULES a tool should follow to decide whether a paper fits a citation slot, each
   phrased as "When <observable condition in the sentence>, the right citation is <property of the
   cited paper>; check it by <how>", each backed by 2-3 verbatim examples (sentence fragment +
   cited title) from your rows, and with counter-examples/exceptions where they exist.
3. How these authors chose WHICH papers among many candidates (recency, venue, classics vs
   recent, completeness of lists, self-citation, industry/web sources) — with evidence.
4. The hardest cases for an automatic tool, with examples.
Ground every claim in rows you labelled; do not generalise beyond your data without saying so.
