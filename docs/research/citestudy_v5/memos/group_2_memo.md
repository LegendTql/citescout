# Task TERMS, group 2 (analyst 2, third wave)

Papers, each read whole: HybridTier (2312.04789, ASPLOS'25, CXL memory tiering), ORQ
(2509.10793, SOSP'25, MPC analytics), VTC (2401.00588, OSDI'24, fair LLM serving), and
transformer performance modelling (2410.00273, SC'24; no background section).

**Labels: 341 term labels** (HybridTier 97, ORQ 115, VTC 58, SC'24 71), one per term at
its first mention in each of I, B and D. Labels file: `out/group_2_labels.jsonl`.

How I labelled (two fields added to the schema):
- `cited` is true only when a bracket in the sentence belongs to the term. A bracket that
  credits a named system next to the term ("Memtis [41] maintains a histogram") leaves the
  term `cited: false`, and so does a bracket that supports some other claim in the sentence.
- `bracket_for` (extra field): `term` = the bracket sits on the term (its origin, a
  canonical work, examples, or the tool used); `name` = the term gets its works through
  named members ("such as X [n]"); `items` = a list head whose items carry the brackets;
  `claim` = the term is the subject of a claim the bracket supports (a practice, the
  existence of a phenomenon, a formula, a number).
- `deferred_to` (extra field): the first mention is bare and a later sentence of the same
  section gives the term its own citation (12 labels).
- 18 labels are proper-named algorithms, protocols or hardware features (ARC, 2Q, WFQ,
  SCFQ, SFQ, DRR, CFS, SUMMA (twice), FlashAttention, Hillis-Steele, Brent-Kung, ABY, Araki
  et al., Fantastic Four, PEBS (twice), IBS). They behave like system names. I report them
  apart and call the other **323** labels "generic terms".

Headline counts (generic terms): **82 of 323 carry a bracket at first mention** (63 of them
for the term itself, 19 claim brackets). Another 12 are cited later in the same section.
Proper names: 16 of 18 cited (12 with the origin, 3 with docs; PEBS is never cited).

---

## 1. Which terms are cited at their first mention, which stay bare

Cited / total at first mention (generic terms; deferred citations shown in brackets):

| level | cited | | use | cited | | type | cited |
|---|---|---|---|---|---|---|---|
| course | 20/133 | | mentioned | 12/112 | | operator | **0/30** |
| field | 28/112 (+6) | | explained | **2/56** (+2) | | concept | 13/122 (+2) |
| niche | 26/67 (+6) | | used | 21/64 | | algorithm | 2/25 (proper-named: 11/11) |
| other_field | 8/11 | | core | 24/55 (+9) | | technique | 31/74 (+5) |
| | | | listed | 23/36 | | category | 29/51 (+2) |

By section: I 33/96, B 16/85, D 33/142.

Rules:
- **R1. Explaining a term is not a reason to cite it.** 2 of 56 explained terms have a
  bracket. The tutorial background of ORQ explains TEEs, MPC, FHE, garbled circuits,
  replicated secret sharing, oblivious transfer and the one-time pad, and cites none of
  them at that point. VTC explains virtual time, start/finish tags and DRR's deficit counter
  bare: they are COVERED by the variant's bracket a sentence earlier.
  "Fully Homomorphic Encryption (FHE) bases secure computation on encryption schemes which
  are designed such that operations can be performed directly on ciphertexts ..." (no bracket)
- **R2. Operators and course algorithms stay bare, whether the paper uses them or not.**
  0/30 operators. Bare: matrix multiplication, softmax, LayerNorm, dropout, GELU,
  AllGather/ReduceScatter, prefix sum, XOR, multiplexer, quicksort, radixsort, BFS, PageRank,
  LRU, second-chance, FCFS, round robin, sort-merge join, hash table, page table, Adam, De
  Morgan, CRT. "Quicksort is typically considered to be the most efficient general sorting
  algorithm in practice." (bare; ORQ D33.1)
- **R3. Level alone does not decide.** Course 20/133 vs niche 26/67. Of the 20 cited
  generic course-level labels, 15 brackets are for the term itself and 5 are claim
  brackets. These cases fall into five frames:
  (a) The paper builds directly on the term: course-level core terms, **6/8 cited**. "The
  solution of choice ... has been fair queueing [30]"; "we employ the classic formulation of
  max-min fairness [5]"; "Transformers [2] have enabled ..."; "We use the simple roofline
  model [39]".
  (b) A practice sentence, with the area's systems that do it: "frequency-based systems
  typically implement exponential moving average (EMA) [41, 69]"; "utilizing page faults
  [48, 29] ... and hardware performance counters [41, 69]"; "no access to a Trusted Compute
  Base (TCB) [52, 40]".
  (c) The source of a formula or number: "well-established bloom filter formulas [30]" (an
  online calculator); "sorting networks require O(n log^2 n) comparisons ... [9]".
  (d) The workload or tool actually run: "graph analytic [5] and machine learning training
  [84]"; "Kronecker graph and uniform random graph [5]".
  (e) A category given through named members or landmark examples: "traditional caching
  algorithms: ARC [49] and TwoQ [34]"; "natural language processing (NLP) [3-7], computer
  vision (CV) [8, 9, 10]".
- **R4. Field and niche terms are cited when the paper adopts them or names the family of
  its own area.** Field/niche core and used terms: 34 of 89 cited at first mention, +9
  deferred. They stay bare when (i) the term is the paper's own umbrella topic at its
  opening mention ("memory tiering", "parallelization strategies", "secure computation",
  "oblivious analytics", "analytical performance model": 6 cases), or (ii) the design uses a
  standard engineering technique of the field in passing: mixed precision, activation
  recomputation, operator fusion, gradient accumulation, the ring algorithm, the 1F1B
  schedule, sequence parallelism, THP, oblivious transfer, output-length prediction (11
  cases). A reviewer might ask for a few of these (sequence parallelism, 1F1B).
- **R5. "Mentioned" terms are cited only through a frame**: 12/112. In all 12 the sentence
  is a resemblance ("resembling a MapReduce-style evaluation [68]", "like in plaintext query
  evaluation [43]"), a class or strand ("There exists a distinct strand of research [6, 3, 47] focusing on
  the fair scheduling of preemptible tasks"), a "such as" instance, a source for a property
  ("acts as a safeguard against misbehaving clients [10]"), or a "method introduced in
  [31]".
- **R6. Phenomena are introduced bare and cited one sentence later** with the report that
  shows them. Of 6 phenomenon labels, 2 are deferred this way, 2 are cited in their own
  sentence (which names the reporter or the evidence), and 2 are bare (the authors' own
  "cascading effect", and "resource contention"). "Prior studies have shown that many large memory workloads
  exhibit skewed memory access distribution." (bare) -> "Twitter and Meta both report that
  ... [88, 6, 9]."
- **R7. A term is cited where the paper adopts it, not where a list first names it.** ORQ
  B7.1 "two main kinds of multiparty computation: garbled circuits and secret sharing" is
  bare; B8.1 "By contrast, Orq protects data using secret sharing [75]" carries Shamir.
  Likewise "Beaver triples" is bare in the B29.1 list, and B30.1 opens "Beaver [15] made
  the simple but groundbreaking observation ...". SC'24 D4.5 explains TP bare; D12.2 "The
  standard form of tensor parallelism (TP) is 1D TP [23]" carries it.

## 2. When cited: what kind of work, how many

98 labels with a bracket (proper names included). Work kinds: origin 29, docs 18, mixed 14,
own_area_users 13, landmark 11, recent_instances 9, textbook 2, survey 1, canonical 1.
Number of works: 60 brackets hold 1 work, 19 hold 2, 11 hold 3, 1 holds 4, 4 hold 5, 1
holds 9, 2 hold 11. Every algorithm bracket has n=1 (13/13). Technique brackets: 21 of 33
have n=1, none more than 3. Only categories go above 3.

- **Origin** (29): for anything that is one identifiable contribution, at any age (1968 to
  2023). Covers 12 of 13 algorithms and the named techniques and concepts: counting bloom
  filter -> Fan et al. 1998; acyclic conjunctive queries -> Yannakakis 1981; black-box MPC
  functionality -> Damgård-Nielsen 2003; shuffle-then-sort -> Hamada et al. (+ a later
  user); continuous batching -> Orca; fair queueing -> Nagle 1987; transformer -> Vaswani;
  roofline -> Williams; scaling laws -> Kaplan. Low citation counts do not stop an origin
  being chosen: the piecewise-linear cost model -> [31] (16 cites).
- **Canonical / landmark instead of origin** (12), where the field cites a later
  well-known work. Prefill and decode stages -> Pope et al. MLSys'23 ("two stages: the
  initial prefilling stage, and the decoding stage [39]"). Pipeline parallelism, the
  microbatching it uses, and the bubble formula -> Megatron 2021 (not GPipe/PipeDream).
  Tensor parallelism -> Megatron-LM 2019 + 2021. Misbehaving clients -> Demers et al. 1989.
  Other-field categories -> their landmarks (BERT, T5, ViT, DeiT, AlphaFold, TinyDB).
- **Survey** (1): "Secure multiparty computation (MPC) [54] is a cryptographic technique
  that ..." cites a CACM overview, not Yao or GMW.
- **Textbook** (2), both in VTC, for classical networking notions: max-min fairness and
  "Fairness is a key metric ..." -> Bertsekas & Gallager, *Data Networks*.
- **Own-area users** (13): always in a practice or precedent frame, and the works are the
  paper's own pool: EMA -> Memtis, HeMem; page faults -> TPP, AutoNUMA; CXL emulation via a
  NUMA node -> TPP, Pond, Memtis ("Similar to recent works [48, 42, 41]"); butterfly
  networks -> two oblivious-algorithm papers; controlled leakage -> DJoin, Shrinkwrap, SAQE.
- **Docs** (18): hardware standards and vendor features (CXL -> spec + Micron, Samsung,
  Panmnesia pages; IBS -> a toolkit repo; NUMA migration -> a Microsoft page);
  implementation details (blocked CBF -> a blog post and a line of Caffeine source, not
  Putze et al.; bloom filter sizing -> a web calculator; context parallelism -> the
  Megatron repo; NCCL multi-ring and cost model -> a GTC talk and a GitHub doc); practices of
  products (RPM limit -> OpenAI rate-limit page).
- **Recent instances** (9): only (a) application-domain list items in the paper's own
  application area (SciML, weather, earthquake, fluids, materials: recent foundation
  models), (b) a sentence that itself says "recent" and names the works the design
  generalizes ("generalizes recent oblivious shuffling and sorting techniques [5, 70]"),
  and (c) one CONTRAST example ("one-bit leakage protocols, such as the protocol by Zhang
  et al. [84]").
- **Recent papers that merely work on a well-known technique: never, in 0 of the 98
  brackets.** When the bracket of a well-known course or field technique holds non-origin
  papers, these are the paper's own-pool systems in a practice frame (EMA [41, 69]), never
  a sample of the technique's recent literature.

## 3. Lists of terms in one sentence

59 list-item labels, 30 cited, from about 30 lists:
- **Per item, each item with its own bracket (10 lists).** "prior works have proposed
  various memory access tracking mechanisms, including utilizing page faults [48, 29], page
  table scanning [46], and hardware performance counters [41, 69]". "weather and climate
  modeling [12, 13], earthquake modeling [18], fluid dynamics simulations [19], protein
  structure predictions [20, 21], material sciences [22]". "studied extensively in the
  context of sensor networks [60] and dataflow systems [82]". Also WFQ/SCFQ/SFQ, the three
  protocols ORQ instantiates, IBS/NUMA, NLP/CV/SciML, TP/PP. The works are the area's
  systems for technique lists, landmarks or recent domain models for domain lists, and the
  origins for named variants.
- **One bracket for the whole list (1 list):** "Kronecker graph and uniform random graph
  [5]", where the source is the tool that generates both.
- **Not at all (about 19 lists):** course operators and algorithms (join types, SQL
  aggregations, BFS/CC/PageRank, LN/softmax/GELU/dropout, AllGather/ReduceScatter,
  ripple-carry and parallel-prefix adders, quicksort/radixsort); workload names
  (CDN/social graphs); threat-model vocabulary; a background list of alternatives that the
  following sentences explain (TEE / MPC / FHE; garbled circuits / secret sharing; Beaver
  triples / permutation correlations / oblivious shuffle); adoption colour in VTC: "e.g.,
  programming assistants, customer support, document search, and chatbots" (bare).
- **Mixed list:** "Data parallelism is effective but ... tensor parallelism [23, 16] ...
  and pipeline parallelism [16] ...". The textbook strategy stays bare and the two with
  identifiable sources are cited.
- Rule: a list is cited per item when each item has its own literature (named variants,
  technique families of the paper's area, application domains of the paper's own topic).
  It stays bare when the items are course operators or algorithms, workload names, or a
  menu of alternatives that the next sentences explain. The two application lists differ
  for this reason: SC'24's domains are its own topic (scientific foundation models); VTC's
  domains only show adoption.

## 4. Category terms

51 category labels, 29 cited. Works per cited category: 10 have n=1 (list items or one
"such as" instance), 5 have n=2, 7 have n=3, 4 have n=5, 1 has n=9, 2 have n=11. Median 2.

- **Families of the paper's own area take the paper's own pool, as exhaustively as the
  authors know it.** HybridTier: "One class of work adopts frequency-based tiering [41, 69,
  86]" and "Another class of prior works [52, 48, 46] is recency-based tiering" (all
  discussed elsewhere). ORQ: "studied in the context of peer-to-peer MPC [79, 72, 33, 11,
  12, 10, 71, 58, 80]" (9 works, all 9 cited again elsewhere); "MPC has also been deployed
  in the outsourced setting [11 works]" (10 of 11 elsewhere). The ORQ design section
  repeats that set in an adoption sentence split by adopter, "gained popularity in industry
  [64, 2, 59, 40, 50], academia [23, 26, 73, 52, 32], and non-profit organizations [78]".
  So 3 of 29 cited categories exceed 7 works, all in one paper, all its own pool.
- **Other-field and application categories take landmarks** (NLP: GPT-1, BERT, T5; CV:
  ViT, DeiT, XCiT; protein structure: AlphaFold, ESMFold; sensor networks: TinyDB). The
  paper's own application area takes the newest big models (FuXi, Aurora, ClimaX).
- **Category through named members** (6 labels, bracket_for name): "systems such as
  AutoNUMA [29] and TPP [48]", "similar to the ones provided by Apache Spark [83] and
  Conclave [79]", "Large Language Models (LLMs), such as ChatGPT-4 Turbo [36]".
- **Little-cited works (<50 citations today): 14 of the 92 works in cited category
  brackets** (22 more are not in the index). All 14 sit in categories of the paper's own
  narrow area, inside exhaustive brackets: peer-to-peer MPC 3 (16, 0, 0), data-ownership
  optimizations 2, outsourced MPC 3 (0, 17, 24), TEE oblivious analytics 2 (38, 1), one-bit
  leakage 1 (11), recency-based tiering 1 (a 0-cite characterization standing in for
  AutoNUMA, which has no paper). None appear in other-field or application categories.
- 22 categories stay bare: the paper's own umbrella topic (memory tiering, oblivious
  analytics, secure computation, parallelization strategies), workload labels
  (in-memory caches, CDN, in-memory database engine: the system next to them carries the
  bracket), the authors' own coinages ("exact data structures"), and repeats.

## 5. The same term in a later section

26 later-section mentions of a term already cited (term-level) earlier in the paper:
**re-cited in 12, bare in 14.**
- Re-cited, same works (7): blocked CBF in D (and again at D21.4 and D21.9, each sentence
  taking a property); oblivious shuffling in D ([5, 70]); RPM limit in B ([37]);
  transformer in D ([2]); SUMMA in D ([28]); fair queueing in B (the subsection heading
  "Fair Queueing [30]", plus origins for the variants); TP in D ([23], a subset, cited two
  sentences after the first mention).
- Re-cited, changed works (5): CXL in B with an entirely new set (spec + vendor pages
  instead of the consortium site); the butterfly network in D (+1 work); the outsourced
  setting in D (9 of 11 the same, 2 new); frequency- and recency-based tiering in B, only
  through named members (Memtis [41]; AutoNUMA [29], TPP [48]).
- Bare (14): MPC in D and B; continuous batching, prefill and work-conservation in VTC's
  design; EMA, frequency/recency classes and CBF in HybridTier's design; WFQ in VTC's
  design ("Similar to weighted fair queuing, ..."); oblivious shuffle and TEEs in ORQ's
  background; LLM serving systems in VTC's background; pipeline parallelism at SC'24's first
  design mention.
- When it happens: a term is re-cited when the later section either (a) is the term's
  proper introduction (a background subsection that defines CXL or fair queueing) or (b)
  takes something new from the work for the design (a property of blocked CBF, SUMMA's
  algorithm, the transformer's exact formulation). Passing mentions and "similar to X" stay
  bare. Counter-example: HybridTier's design section 4.2 "Counting Bloom Filter" explains
  CBF at length and never re-cites Fan et al.

## 6. A test a program could apply

(a) Whether to cite a term (apply in order):
1. A proper-named algorithm, protocol or technique (an eponym, or an acronym coined by one
   paper): cite, at every section's first mention where it is used. Wrong: PEBS (a vendor
   hardware feature, never cited); CFS and IBS get docs, not papers.
2. An operator, a course-level algorithm, or a sentence that explains how the term works:
   bare. Wrong: microbatching (D16.4, explained but cited [16]); OLE (explained bare, but
   credited two paragraphs later).
3. An item of a list: cite each item when the items are families of work, named variants or
   application domains of the paper's own topic; otherwise bare. Wrong: VTC's application
   list (bare); the menu of alternatives in ORQ's background (garbled circuits, FHE: bare).
4. A family of systems of the paper's own area ("one class of work", "line of work", "has
   been studied in the context of", "deployed in"): cite the paper's own pool, all of it.
5. A practice ("systems typically/commonly do X", "it is common to") or a precedent
   ("similar to recent works", "following"): cite the paper's own-pool systems that do it.
   Wrong: "it is also common to distribute the optimizer states" (bare; ZeRO cited one
   sentence later for a number); "Contemporary serving systems usually perform batching"
   (bare; the next sentence cites continuous batching).
6. A term the paper adopts as its basis ("we use the X", "we employ the classic X",
   "adopts X", "the X proposed by"): cite, at the sentence of adoption, even when it is
   course-level (fair queueing, max-min fairness, transformer, roofline). Wrong: none at
   first mention; in later sections the CBF case (adopted, explained, not re-cited).
7. A phenomenon: cite the report that shows it, in the sentence that states who found it
   (often the next one).
8. Otherwise bare, including the paper's own umbrella topic, repeats in a later section
   that take nothing new, and field techniques used in passing.

A crude baseline that uses only level, use, type, in_list and the proper-name flag
(course: cite only if core; field/niche: cite if core or used and not an operator or
concept; lists: cite unless course-level) agrees with the authors on **269 of 341 labels**
(cite-precision 70/102, cite-recall 70/110). A version with regex sentence frames scores
the same (266/341). Most of the 40 missed citations need the frame read semantically:
practice or class frames (11), the source of a formula, number or definition (8), a tool or
workload actually run (5), a category given through named members (5), phenomena whose
evidence is cited (3). Most of the 32 false citations are repeats (8), own umbrella topics (6), and field
techniques used in passing (11). So **the frame of the sentence and the repeat check
decide more than level does.**

(b) Which kind of work:
- one identifiable contribution -> its origin, at any age and citation count;
- a stage, mechanism or strategy the field attributes to a later well-known work
  (prefill/decode, pipeline parallelism) -> that canonical work (wrong for the tool unless
  it knows the field's habit: 4 cases);
- a classical networking or queueing notion in a networking-minded paper -> a textbook (2);
- a practice or precedent -> own-pool systems (13);
- a family of the paper's own area -> the whole own pool, little-cited members included;
- an other-field category or application domain -> 1-5 landmarks, or the newest big
  models when the domain is the paper's own application;
- a hardware standard, vendor feature, implementation detail, product practice, formula
  calculator or library behaviour -> docs (18 cases).
Cases this gets wrong in my papers: MPC -> a survey, not the origin; blocked CBF -> docs,
not the origin; fair queueing -> Nagle (origin) in one place but Demers et al. for a
property; "MapReduce-style evaluation [68]" -> a dataflow-optimization paper, not
MapReduce.

---

## Part C: comparison with the tool's current rules (revision 2)

### Rules my papers contradict, or cases the rules miss

- **"A technique gets its citation where the paragraph first names it" (Step 2), applied to
  course-level techniques.** Read literally, this cites LRU, hash tables, quicksort,
  softmax, Adam, BFS and PageRank where a paragraph first names them. The authors leave
  them bare at the naming too: course-level mentioned 2/66, course-level used 4/21,
  operators 0/30. A course-level term is cited only when the paper takes it as its formal
  basis (course-level core 6/8): "The solution of choice ... has been fair queueing [30]",
  "we employ the classic formulation of max-min fairness [5]", "We use the simple roofline
  model [39]". Proposed: a course-level technique or operator gets no slot at its naming
  either, unless the paper builds on it, adopts it as its model, or a practice, formula or
  number sentence takes something from a source. **Sure: high** (4 papers, 135
  course-level labels).

- **Lists "whose items each have their own literature get one slot per item" (Lists) vs
  background menus.** ORQ B2.2-B2.6 lists and explains TEEs, MPC and FHE, B7.1 garbled
  circuits and secret sharing, B29.1 Beaver triples, permutation correlations and the
  oblivious shuffle: all bare. Only the adopted items get their origin, and in the sentence
  of adoption, not in the list: "By contrast, Orq protects data using secret sharing [75]";
  "Beaver [15] made the simple but groundbreaking observation ...". SC'24 does the same: D4.5
  explains DP/TP/PP bare, and D12.2 "The standard form of tensor parallelism (TP) is 1D TP
  [23]" carries the origin. Proposed: a numbered or enumerated menu of alternatives that
  the following sentences explain is bare item by item; cite the item the paper adopts
  where it adopts it. **Sure: medium-high** (2 papers, 6 lists).

- **Revision 2: "A list item that is one specific technique gets its origin (one work)."**
  When the list names techniques that the paper's area uses for a purpose, the authors
  cite each item with the area's systems that use it, not with its origin. "memory access
  tracking mechanisms, including utilizing page faults [48, 29], page table scanning [46],
  and hardware performance counters [41, 69]" (TPP + an AutoNUMA patch; Multi-CLOCK;
  Memtis + HeMem). "introducing controlled leakage [65, 11, 12], offloading computation to
  trusted parties [79], or by applying optimizations tailored to specific data ownership
  schemes [33, 80, 58, 72, 10]". Origins appear only for named variants and protocols
  (WFQ/SCFQ/SFQ; ABY / Araki et al. / Fantastic Four). Proposed: in a list after
  "X such as / including" where X is a purpose of the paper's own area, treat each item
  as a practice and cite own-pool systems that use it (up to 2-3 each); keep "origin" for
  proper-named variants. **Sure: medium-high** (2 papers, 6 items, no counter-example).

- **"A category is cited again at its first appearance in each section."** Of 26
  later-section mentions of an already-cited term or category, 12 are re-cited and 14 are
  bare. Categories alone: re-cited 2 (outsourced MPC setting in ORQ D1.1, fair queuing in
  VTC's background subsection) plus 2 through named members (frequency- and recency-based
  tiering in HybridTier's background), bare 4 (the same two classes in HybridTier's design,
  LLM serving systems and TEEs in background). Re-citation follows what the section does
  with the term: a subsection that (re)introduces it or a sentence that takes something
  from the works gets the citation; a passing mention, or the design contrasting itself
  ("Frequency-based tiering can effectively capture ..., but cannot quickly adjust"),
  stays bare. The counter-example to a mechanical per-section rule for techniques:
  HybridTier's design subsection "4.2 Counting Bloom Filter" explains CBF at length and
  never re-cites Fan et al. Proposed: re-cite a category or technique in a later section
  only when that section defines or (re)introduces it or takes a property from the works;
  otherwise leave it bare as a REPEAT. **Sure: medium** (26 cases, 4 papers).

- **Counts: category examples 2-5, up to 7 in the introduction; revision 2: up to 3
  outside intro and related work.** ORQ cites the paper's whole own pool: I3.1 "peer-to-peer
  MPC [9 works]", I4.1 "deployed in the outsourced setting [11 works]", and in the design
  D1.1 "gained popularity in industry [5], academia [5], and non-profit organizations [1]"
  (11). Its background has B24.3 "data reconstruction attacks [5 works]". HybridTier and VTC
  stay within 3 per category. The owner's cap of 7 per spot should stay. But when a family
  of the paper's own area is introduced, the authors' choice is "all the own pool", so the
  extra works belong in the report, not discarded. A family split by adopter type, as in
  D1.1, should become one spot per group. **Sure: medium** (one paper exceeds the caps, 4
  brackets).

- **"A category's members: well-cited works first, little-cited ones only when too few
  well-cited ones fit."** In own-area families the authors do not rank by citations: ORQ
  I3.1 places two 0-cite arXiv preprints and a 16-cite VLDB paper next to SMCQL (218) and
  Conclave (190); I4.1 includes TVA (0), Rathee et al. (17), Asharov et al. (24). Revision
  2's filter matches better: 12 of the 14 little-cited category members are cited
  elsewhere in the same paper. The 2 exceptions are a CONTRAST "such as" example (Zhang et
  al., 11 cites) and a 0-cite characterization standing in for AutoNUMA, which has no paper.
  Proposed: for an own-area family, take the own pool regardless of citation count. Apply
  "well-cited first" only to other-field and application categories, which in my papers
  always take landmarks or big recent models. **Sure: medium.**

- **"technique: ... One work: its origin" vs canonical or doc references.** Of 33 cited
  technique labels, 8 take the origin. The others take: own-area users in practice frames
  (10), docs (7), recent instances (3), a canonical or landmark work (2), mixed (2), a
  survey (1). Cases the rule misses:
  (i) ML-systems techniques credited to the well-known later paper: pipeline parallelism,
  microbatching and the bubble formula -> Megatron 2021, not GPipe/PipeDream; prefill and
  decode -> Pope et al. MLSys'23.
  (ii) MPC -> a CACM overview.
  (iii) implementation-level variants and hardware or standard features -> docs: blocked
  CBF -> a blog post and Caffeine source; bloom filter sizing -> a web calculator; IBS -> a
  toolkit repo; CXL -> spec + vendor pages; context parallelism -> the Megatron repo; NCCL
  multi-ring and cost model -> a GTC talk and a GitHub doc.
  Risk for `origin_check`: requiring that the judge chose the paper as "the reference for
  the term" will reject Pope et al. or Megatron 2021 if the judge looks for the origin.
  Proposed: accept "the work the field cites for it" (canonical) as passing origin_check
  for stages and strategies, and allow an official doc or spec for hardware features,
  standards and implementation variants. **Sure: medium** (18 docs brackets in 3 of 4
  papers; canonical choices in 2 papers).

- **"a list of applications, domains or consequences gets one spot per item."** Confirmed
  in SC'24: I1.5, five scientific domains, each with its foundation models; I1.1, NLP/CV/
  SciML with landmark models. Contradicted in VTC's opener: "integrated into various
  application domains, e.g., programming assistants, customer support, document search, and
  chatbots" is bare. The difference is that SC'24's domains are its own subject (scientific
  foundation models), while VTC's are adoption colour. Revision 2's "a generic opener cites
  nothing" covers VTC only if the tool can tell a generic opener from a domain list.
  Proposed: one spot per item when the items are domains where the paper's subject has
  distinct literature; none in an adoption opener whose items are product uses. **Sure:
  low-medium** (3 lists).

- **Household names "unless the paper builds on it".** HybridTier builds its whole
  tracking on Intel PEBS and never cites it (B24.3, D10.2, D16.5). AMD IBS gets a toolkit
  repo only in an availability sentence (D25.5). Linux THP, LD_PRELOAD and /proc are bare
  although the design relies on them. Vendor hardware features the paper uses as given stay
  uncited. A doc link is the most an author adds. **Sure: low** (1 paper).

- **Missing case: the source of a formula or cost expression the paper follows.** "we
  compute the size of the CBF m using well-established bloom filter formulas [30]" (a
  calculator); "modeled as t_bubble = (n_p-1)(t_f+t_b) ... [16]"; "we have followed the
  theoretical time expressions ... given by NCCL performance models [41]"; "sorting
  networks require O(n log^2 n) comparisons ... [9]". The rules have "claim" and "fact", but
  no reason for "the formula we use comes from X", which authors cite even for
  course-level notions. Proposed: treat a formula or cost model the paper adopts as a
  precedent slot whose single work is the document that states it (paper or official doc).
  **Sure: medium** (4 cases, 3 papers).

- **Missing case: phenomena.** A phenomenon is named bare and cited in the next sentence,
  which says who reported it. The rules cover this (Step 2, general sentence + evidence), so
  this is a confirmation, but the evidence works are measurement studies and production
  reports (Twitter cache study, CacheLib, Meta's report), never a paper that merely
  mentions the phenomenon.

### Rules my papers confirm
- Explanations of known mechanisms stay bare (Step 2): 54 of 56 explained terms are bare.
  The two cited exceptions are a technique explained in the same sentence as its source
  (microbatching [16]) and an example sourced to API docs.
- A sentence that goes on describing a technique named before is bare: DRR's deficit
  counter, virtual time and start/finish tags, AutoNUMA's hint-fault latency, HybridTier's
  "cooling".
- A general sentence whose evidence the next sentence gives is bare: both bare-then-cited
  phenomena (HybridTier B3.1 -> B3.2, B4.1 -> B4.2) and VTC B12.1 -> B12.2.
- Practice -> systems that do it (13 own-area brackets, nearly all from the paper's own
  pool): "frequency-based systems typically implement exponential moving average (EMA)
  [41, 69]".
- A group phrase with the technique it uses is one spot, on the technique, whose works are
  the group's members: "One class of work adopts frequency-based tiering [41, 69, 86]".
- Precedent -> exactly the works followed: "Similar to recent works [48, 42, 41], we use a
  remote NUMA node ..."; "Following Hamada et al. [39], ... we append its index"; "Like in
  prior works [79, 72, 52, 32]".
- Trend or adoption of a technology -> instances: ORQ I4.1 and D1.1; SC'24 I1.1.
- Named variants or protocols in a list -> the origin of each (WFQ/SCFQ/SFQ; ABY / Araki et
  al. / Fantastic Four).
- A broad concept may take a textbook or survey: max-min fairness and "fairness is a key
  metric" -> Bertsekas & Gallager; MPC -> a CACM overview.
- One work per technique: all 13 algorithm brackets have n=1; technique brackets have n=1
  in 21 of 33 and never more than 3.
- Within a paragraph a work is re-cited only for a new claim: blocked CBF [61, 63] in D21.4
  (the layout) and again in D21.9 (the higher false-positive rate).
- Revision 2, little-cited members only when cited elsewhere: 12 of 14.
- The object of "unlike"/"not equivalent to" in the paper's own claim is bare ("It is also
  not equivalent to a sort-merge join"). A named contrast example is cited ("such as the
  protocol by Zhang et al. [84]").
- Household protocols and tools stay bare: PCIe, InfiniBand/Ethernet, LD_PRELOAD, /proc.
