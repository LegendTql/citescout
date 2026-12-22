# Group F memo: what makes a reference the right one for a spot

Sample: 196 in-text citations from PANE (VLDB 2021, 70 rows), Delos (OSDI 2020, 70) and log-structured memory (FAST 2014, 56). Four rows are unusable (equation labels such as "(12)" read as citations). The 192 usable rows cover 123 distinct references, 109 distinct sentences and 152 distinct bracket groups. All counts below come from `group_F_labels.jsonl` by script.

## a. Scheme

Seven hand-labelled dimensions plus two computed ones (`group_size` = references in the same bracket; `section_type`).

**anchor** – what the citation mark is attached to.
- `named_system` (81): a proper-named system, method, dataset or benchmark.
- `named_concept` (39): a term of art for a technique, property or result.
- `category` (36): a described class or trend; the citations are its members.
- `claim` (16): a factual, quantitative or historical assertion.
- `practice` (12): an experimental choice (dataset, metric, parameter) credited to "prior work".
- `pointer` (8): an explicit "see [x]" or "[x]'s Figure 5-6".

**function** – why the authors cite here.
- `exemplify` (43): instance of a general statement or trend.
- `attribute` (26): credit the origin of something mentioned in passing.
- `differentiate` (26): position the paper against prior work (similar to / unlike / first).
- `characterize` (21): one-line description of what a prior work does.
- `setup_precedent` (17): source or precedent for an experimental choice.
- `build_on` (16): technique, definition or component adopted or adapted.
- `baseline` (16): system measured against.
- `evidence` (14): backs a claim.
- `defer` (7): pushes detail to another document.
- `scope_limit` (6): what is unsupported or left to future work.

**choice** – how constrained the reference is.
- `unique` (91): only one source is right (the thing's own paper or home page, the authors' own report).
- `small_set` (40): a handful qualify (versions of one work, or the 2–5 standard sources of a concept).
- `open_set` (44): many qualify; the cited ones are a sample.
- `fact_bearing` (15): must contain a particular number, anecdote or figure.
- `proxy` (2): the named thing has no source of its own; an adjacent paper stands in.

**cited_type**: paper 156, software_or_web 15, survey_or_book 11, thesis_or_tr 9, dataset 1.
**relation**: none 158, self (shared author) 25, same_org 9.
**verify_with** (least reading that confirms fit): title 82, body 49, abstract 40, non_paper 16, citing_side (only the citing authors can know) 5.
**discovery** (most plausible route): field_canon 81, topic_search 42, own_lineage 30, artifact_home 19, via_other_papers 11, textbook 9.
**group_size** (rows): 1 → 119, 2 → 34, 3 → 12, 4 → 11, 5 → 4, 6 → 6, 7 → 6. **section_type**: related 69, intro 43, design 36, eval 31, background 13.

## b. Rules inferred

**R1. A name in the sentence pins the reference, and one is enough.** 120 of 192 rows have a named anchor; their choice is unique 84, small_set 34, proxy 2, never open. Of 79 distinct `named_system` groups, 77 hold one reference.
- "etcd [2] runs on Raft 【[39]】" → *In Search of an Understandable Consensus Algorithm*
- "HyperDex 【[18]】 offers similar durability and consistency" → *Hyperdex: a distributed, searchable key-value store*
- "linearizable 【[18]】" → *Linearizability: A Correctness Condition for Concurrent Objects*

Exceptions: (i) version picks (8 `named_system` rows): "Viewstamped Replication 【[32,】38]" cites both the 1988 paper and the 2012 revisit; "RAMCloud 【[30]】" → *The case for RAMCloud*; "Kafka 【[23]】" → a bulletin article, not Kafka's own paper; "MultiPaxos 【[45]】" → *Paxos Made Moderately Complex*. (ii) Proxies (2): "a key-value service called ZippyDB 【[5]】" → *Sharding the Shards: Managing Datastore Locality at Scale with Akkio*. (iii) Software without a paper (15 rows) gets a URL: "Redis 【[3]】".

**R2. A described class gets a sample, sized 2–7.** 34 of 36 `category` rows are open_set; only 3 of 16 distinct category groups have a single reference. The sample looks like: canonical heads first, then recent work (open_set median age 3 years), then the authors' own.
- "much attention from both academia (e.g., 【[14,】31,35])" → *node2vec*
- "or can be wrapped as a Loglet 【[14,】15,22,24,31,35,39]" → *PigPaxos* (a months-old arXiv paper next to Raft)
- "DRAM has long been used … in main-memory database systems 【[17,】21]" → a 1984 paper plus a 1992 overview

Exception: narrowly defined classes are closed ("multiplexing homogenous streams over a single shared log 【[8,】48]": Tango and vCorfu are essentially the whole set).

**R3. A claim needs the source that carries the fact; 1–3 suffice.** 14 of 16 `claim` rows are fact_bearing; 12 need the body. Distinct claim groups: 7 single, 3 pairs, 1 triple.
- "typically require 1.5-5x as much space … 【[39,】23]" → *The measured cost of conservative garbage collection*
- "was forced to introduce special-purpose cache eviction code 【[28]】" → *Scaling memcache at facebook*
- "failure detection is typically multiple seconds … 【[30]】" → *Detecting failures in distributed systems with the FALCON spy network*

Exception: when the claim is "X is controversial", the references are the controversy itself ("Efficiency has been a controversial topic 【[34,】35]", small_set).

**R4. Experimental choices cite precedent lists taken from the baselines.** All 12 `practice` rows need the cited paper's experiment section; 10 are open_set. In "benchmark datasets used in prior work [15,25,27,30,41,51]" five of the six references are PANE's own baselines; in "Akin to prior work [17,27,43], we use Micro-F1" two of three are. Datasets and tools themselves follow R1: "YCSB 【[15]】", "TWeibo 【[21]】" → a Kaggle page.

**R5. Standard techniques get one generic authority.** 11 rows cite a textbook or survey: "block matrix multiplication 【[11]】" → *Matrix computations*; "TF/IDF 【[32]】" → *Introduction to Modern Information Retrieval*; "copying garbage collectors … 【[24,】37]" → a handbook plus a classic survey. Any standard text would do. Exception: concepts with one originating paper cite it (13 `named_concept` rows are unique: EM → Dempster et al., "flexible quorums" → Flexible Paxos, "sticky bit" → Plotkin 1989).

**R6. Own work is a distinct channel.** 34 rows (18%) are self or same-org, but they come from only 15 distinct references (LFS cited 5 times, CORFU 4). All 8 pointer rows are self or same-org: "for a more complete discussion of the balancer, see 【[33]】" → the first author's thesis.

**R7. Section predicts function.** All 21 `characterize` rows are in related work; all 43 `exemplify` rows are in intro or related work; 27 of 33 baseline/setup rows are in evaluation; 12 of 14 `evidence` rows are in background or design.

**R8. The right reference is often already in the bibliography.** 192 rows use 123 references; 34 of those references appear with more than one function. CAN is cited six times as origin of an idea, dataset precedent, metric precedent, baseline (twice) and related work.

## c. What must be read to confirm a candidate

- **Reference-list entry (title) – 82 rows (43%).** Enough when the name or its expansion is in the title. A literal string match is weaker than this suggests: for the 81 `named_system` rows the name occurs in the database title in about 24; in 15 more it occurs only in the raw reference because parsing dropped it ("ZooKeeper: Wait-free…" stored as "Wait-free Coordination…") or the entry is a bare URL; the rest need acronym expansion (BANE = Binarized Attributed Network Embedding).
- **Abstract – 40 rows (21%).** Names that appear only there (TADW, GATNE, Raft, Spark, jemalloc) and class membership ("employ deep neural networks").
- **Body – 49 rows (26%).** 37 of the 64 unnamed-anchor rows: numbers, an anecdote, a design detail ("within the last configuration 【[34]】" → SMART), a specific figure, or which datasets a paper used.
- **Not a paper – 16 rows (8%).** Project sites, a repository, documentation ("LevelDB's generational garbage collection mechanism 【[5]】"), a competition page. The database has no abstract for any of them.
- **Citing side only – 5 rows (3%).** Own technical report or thesis, and which randomized SVD the code calls.

For named anchors, confirming the *citation* is cheap (title or abstract in 95 of 120 rows) even though writing the *sentence* about the system required reading it.

## d. Discovery

- **field_canon (81):** recalled, not searched; 41 of Delos's 70 rows. Sometimes deep theory ("sticky bit", "a-windows").
- **topic_search (42):** 29 are PANE's sweep of attributed-embedding papers, including a short CIKM paper with 8 citations and a paper from an unranked venue. Delos says so outright: "we did an informal survey of recent replication protocols". The RAMCloud authors, outside their field, cite a handbook, a survey, two measurement studies and three collector papers for garbage collection (7 rows, two of them labelled textbook).
- **own_lineage (30)** and **artifact_home (19):** known, not found.
- **via_other_papers (11):** dataset and metric precedents lifted from baselines; an SVD routine reused from the authors' previous paper (from memory).
- **textbook (9).**

Writing these sentences today I would: resolve every name to its own paper or home page first; for a class, start from two or three canonical members and follow citations forward for the last three years; for a claim, search full text for the number; for experimental precedent, read the baselines' setup sections. A newcomer can reproduce topic_search, artifact_home and via_other_papers. A newcomer cannot reproduce recall of old theory, insider knowledge ("replicated MySQL service 【[13]】" → a RocksDB workload study) or tool lineage ("Further evidence can be found in 【[26]】, which was based on a descendant of the original LFS simulator").

## e. What a tool could do

**Reliably.** Resolve a named system, concept or benchmark to its canonical source (unique in 84 of 120 named rows), including URLs for software; prefer entries already in the draft's bibliography (R8); reject bracketed equation numbers.

**With caveats.**
- Category lists: propose canonical plus recent members, but the authors' sample is one of many valid ones; I judged 44 rows replaceable.
- Version picks: offer the alternatives ("Viewstamped Replication [32,38]").
- Generic techniques: suggest one standard text.
- Claims: only with full-text search, and show the supporting passage.
- Practice precedents: mine the baselines' experiment sections.

**Should not attempt.**
- Pointers to the authors' own unpublished material ("technical report 【[47]】").
- Proxies for internal systems.
- Citations fixed by what the code runs ("an efficient randomized SVD algorithm 【[29]】").
- Judgements such as "can be wrapped as a Loglet" or priority claims ("Shared logs were first introduced by CORFU 【[7]】").

## f. Surprises and limits

- The cited reference is not always the best one. "asymmetric transitivity 【[50]】" cites APP, though HOPE coined the term (my memory); Hyder is cited through a 2015 follow-up; WPaxos sits under "commutativity". Scoring a tool against these would penalise defensible answers.
- Prestige is a weak filter: 57 rows have no venue rank (URLs, books, reports, arXiv), and related-work coverage pulls in obscure papers.
- Group-size figures are biased: rows were sampled per citation, so large groups are over-represented and I often saw only some members.
- Three papers, three subfields, one annotator. `discovery` is inference, not observation. `verify_with` and most "could be replaced" judgements rest on my memory of the cited works; I read the supplied abstracts but opened no cited PDF.
- Metadata errors exist: Rosenblum's thesis [31] is matched to the SOSP paper; the *Deep Learning* book is given venue SIGKDD; 11 rows have empty titles.
