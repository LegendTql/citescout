# How top systems papers cite, third wave: synthesis of six analyses

**Sources.** TERMS (G1-G4): 16 papers, 1,112 labels, **1,103 first mentions** of a term in a
section (I, B, D): G1 262, G2 341, G3 239, G4 261. SELECT (G5-G6): 9 papers, 134 brackets in cited
I/B sentences (G5 76 after one duplicate, G6 58), 116 with known works (180 work slots). Gaps:
G4's 2505.05713 and G6's JaxPP have no reference list (they count for *whether*, not *what*);
ExeGPT has one labelled bracket. G1's 2507.19254 is a survey, kept in the pooled counts.

**How I pooled.** The analysts counted "cited" differently: G2 and G4 count a bracket on a named
member ("X such as A [1]") and a claim bracket about the term; G1 and G3 do not count members.
So I use one strict measure everywhere: **T = a bracket placed for the term itself** (G1/G2
`bracket_for=term`, G3 `attach=term|precedent`, G4 `attach=term`). Claim brackets (54 first
mentions) and named-member brackets (23, G2/G4 only) are reported apart. "Any" = the analyst's
own `cited`. "k/4" or "k/2" = how many analysts' own labels show the pattern. I also flagged
each non-category term by name kind (my reading of the term):
**eponym** (named after a person: A*, Levenshtein, Merkle, Laplace), **coined** (a proper name
or acronym one work gave one method: LoRA, SUMMA, ZNS, BLEU, roofline), **standard** (protocol,
bus, hardware or vendor feature: PCIe, CXL, PEBS, ECN), **descriptive** (everything else).
The pooling scripts were scratch work and are not kept.

Headline: **241 of 1,103 first mentions carry a bracket for the term (22%)**, 322 (29%) any
bracket tied to it; T by section: I 89/323 (28%), B 82/315 (26%), D 70/465 (15%).

---

## 1. Which terms get a citation

| level | T cited | per analyst (G1 G2 G3 G4) | | use | T cited | per analyst |
|---|---|---|---|---|---|---|
| course | **39/416 (9%)** | 8/101 15/135 9/104 7/76 | | core | 56/187 (30%) | 15/37 18/56 21/63 2/31 |
| field | 97/426 (23%) | 34/95 28/123 6/59 29/149 | | used | 50/194 (26%) | 15/36 20/75 11/41 4/42 |
| niche | 85/207 (41%) | 19/41 21/72 34/63 11/31 | | mentioned | 45/355 (13%) | 17/86 4/112 14/76 10/81 |
| other_field | 20/54 (37%) | 7/25 7/11 4/13 2/5 | | listed | 75/196 (38%) | 17/66 27/40 4/31 27/59 |
| | | | | explained | **15/171 (9%)** | 4/37 2/58 3/28 6/48 |

| type | T cited | | name kind (first time in the paper) | T cited | per analyst |
|---|---|---|---|---|---|
| category | 84/207 (41%) | | eponym | 14/35 (40%) | 4/8 6/12 1/2 3/13 |
| protocol | 16/35 (46%) | | coined | **42/66 (64%)** | 10/14 19/31 6/8 7/13 |
| algorithm | 23/64 (36%) | | standard | 5/33 (15%) | 1/2 1/11 1/9 2/11 |
| technique | 62/274 (23%) | | descriptive | **84/648 (13%)** | 20/146 19/212 21/149 24/141 |
| data_structure | 8/37 (22%) | | category | 80/184 (43%) | 25/55 20/43 24/48 11/38 |
| phenomenon | 5/47 (11%) (+7 claim) | | | | |
| concept | 38/370 (10%) (+20 claim) | | | | |
| operator | **5/69 (7%)** | | | | |

What decides it (all agreements are on the analysts' own labels):

- **Level rules citations out, it does not rule them in (4/4).** Course-level terms are the
  lowest in every analyst (8-11%); niche terms the highest or second highest. Descriptive
  course-level terms: 15/298 (5%). The 39 course-level term brackets fall into five frames, each
  named by at least one analyst: the paper rests on it as its formal basis ("fair queueing",
  "roofline model", "transformer" in G2; Merkle hash tree, column stores in G1: course core
  9/40); a method from another discipline adopted as a design step (G4: Z-score, decision tree,
  Euclidean distance, LSTM in a networking paper); a specific variant or definition taken from a
  work (G3: Adya's isolation levels, lock-based RC); an eponym or coined phrase ("memory wall",
  Levenshtein, AdaBoost; G3); the source of a formula or number (G2: bloom-filter sizing). Agrees
  with the second wave's B5 ("course-level names used in passing are bare", G7 0/12, G8 0/13).
- **Eponyms and coined names are the strongest positive signal (4/4).** Coined names 42/66 and
  eponyms 14/35, against 84/648 descriptive terms; in every analyst the eponym/coined share is at
  least twice the descriptive share (G1 14/22 vs 20/146, G2 25/43 vs 19/212, G3 7/10 vs 21/149,
  G4 10/26 vs 24/141). The name is not enough on its own: course-level eponyms and coined names
  are 11/35 (Bloom filter, PageRank, quicksort, Adam, FFT, Pearson correlation, De Morgan bare);
  used or core ones 32/52 vs mentioned 7/24. Coined names left bare are repeats, course-level
  ones, setup vocabulary (MoE, LayerNorm, 1F1B), or ones a reviewer would ask for (DPO; G4's
  live migration and what-if analysis).
- **Operators and data structures (4/4).** Operators 5/69, and none of the 5 is cited for its own
  origin: 3 sit in one pointer bracket after a list of collectives (G1), 1 in a bracket for the
  system that defined a set of operators (G1), 1 is an item of a list of alternatives (G4,
  All-reduce). GEMM, convolution, softmax, joins, prefix sum, AllGather stay bare even in papers
  about matrix kernels (G3) or collectives (G1). Data structures 8/37: only named ones the design
  builds on (MHT, MB-tree, LSM-tree, counting bloom filter).
- **Explained terms stay bare (4/4)**: 15/171 at every level (course 2/62, field 8/71, niche
  5/35), so "taught in a standard course" is too narrow a test; the bracket, if any, is on the
  sentence that names the term.
- **Phenomena are rarely categories (3/4 at 0-1 cited; G4 4/23, three in one list of causes).**
  They get a claim bracket (7) or are backed a sentence later by a measurement report (G2).
- **The paper building on the term** raises the share (core 30%, used 26% vs mentioned 13%), but
  it is not decisive: G4's core terms are 2/31 (its subject words), and the paper's own umbrella
  topic is bare at its opening mention in all four. Density varies by paper (T-MAC 7/60 vs
  CIM-MLC 29/68, G3; the survey 11/88, G1).

## 2. Lists of terms

The analysts disagreed (G1: never per item, 0 of 26 lists; G4: per item, 12 of 13 cited lists;
G2: per item when items have their own literature; G3: only names and application lists). Pooled,
the disagreement disappears once lists are split by kind. Counts are lists (items cited / items);
I classified each of the 113 TERMS lists by kind; the SELECT row adds the I/B lists G5 and G6
describe (G5 3 cited lists and 2 bare openers, G6 RapidStore's domain list and JaxPP's pair).

| kind of list | lists | one bracket per item | one bracket at end, one work per item | one bracket at end, one source for all | partial | none | items cited |
|---|---|---|---|---|---|---|---|
| named variants, protocols, metrics, formats | 9 (+1 SELECT) | 7 (+1) | 0 | 1 (one spec defines both) | 0 | 1 | 18/19 |
| approaches of the paper's area (alternatives with their own literature), first time | 16 (+3) | 8 (+2) | 0 | 2 (+1) | 1 | 5 | 24/38 |
| applications, domains, workloads, causes | 18 (+4) | 9 (+1) | 4 | 0 | 1 | 4 (+3) | 34/42 |
| generic vocabulary (operators, algorithms, data structures, model classes) | 47 | 0 | 0 | 3 | 0 | **44** | 5/91 |
| inventories (hardware, steps, components, features, metrics, setup) | 17 | 0 | 0 | 3 | 0 | **14** | 8/33 |

- **Settled (all four TERMS analysts agree once split):** generic vocabulary and inventories get
  no per-item citation, 58 of 64 lists bare (G1 13/18, G2 11/12, G3 17/17, G4 17/17 counting
  both kinds); the 6 exceptions carry *one* bracket for the whole list, and in all 6 one source
  covers every item (a pointer to a figure, the system or spec that defines the items, the
  canonical description of an organization, a claim source, the tool that generates both
  inputs). Named variants are cited per item (8/10 lists). Approaches and application lists are
  cited with works per item when cited (26 of 29 cited lists, TERMS + SELECT), one or two works
  per item.
- **When approach lists stay bare** (5): a background menu of alternatives the next sentences
  explain (G2: TEE/MPC/FHE, garbled circuits/secret sharing; the adopted item is cited where it is
  adopted), research directions named as activity (G1 FDP), a practice sentence (G1). Repeat
  lists in a later section are bare (4 of 4).
- **When application lists stay bare** (7 of 22 with SELECT): openers, adoption sentences or
  workload labels whose items show reach or setup, not the paper's subject (VTC's product uses,
  the survey's workload kinds, HybridTier's CDN workloads, G5's "containers, microservices, and
  serverless" and "book summarization, article writing, and coding", ExeGPT's NLP tasks). Domain
  lists that are the paper's own subject are cited per item (SC'24's five scientific domains,
  SVT's applications, RapidStore's graph domains, AdaParse's document types).
- **Placement**: right after each item in 30 of 34 lists cited with per-item works; the other 4
  (application lists, G3 3, G1 1) put one bracket at the end with the works in item order.
- **Works per item**: one in most cases (TERMS: 23 of 31 cited application items with known
  works have 1, 5 have 2; named items 15 of 16 have 1; SELECT: 11 of 12 list_item brackets n=1).
  More than 2: 4 application items, all in introductions (SC'24's NLP 5, CV 3, SciML 3;
  RapidStore's "social networks" 3), and 2 approach items in ORQ's introduction (3, 5).

## 3. Kind of work for a cited term

Works of the 225 term brackets with known works (counts of labels):

| | n | origin | canonical | landmark | survey | textbook | own-area users | recent instances | docs | mixed |
|---|---|---|---|---|---|---|---|---|---|---|
| eponym + coined | 60 | **41** | 2 | 1 | 0 | 0 | 5 | 1 | 5 | 5 |
| standard | 8 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | **7** | 0 |
| descriptive non-category | 74 | 15 | 8 | 5 | 1 | 5 | **23** | 7 | 3 | 7 |
| category | 83 | 5 | 1 | **24** | 6 | 1 | 11 | **20** | 3 | 12 |
| level course (all types) | 37 | 12 | 2 | 2 | 3 | 4 | 6 | 2 | 5 | 1 |
| level field | 88 | 25 | 9 | 11 | 3 | 1 | 21 | 2 | 5 | 11 |
| level niche | 80 | 20 | 0 | 13 | 0 | 1 | 10 | 18 | 7 | 11 |
| use listed | 64 | 9 | 7 | 9 | 0 | 0 | 19 | 10 | 9 | 1 |
| use used | 49 | **25** | 2 | 5 | 2 | 2 | 4 | 1 | 4 | 4 |

Most frequent kind per analyst: origin G1 22/68, G2 23/71; recent instances G3 14/53 (mostly
categories); own-area users G4 14/33.

- **The disagreement (origin vs papers using it for the same purpose) is a split by kind of
  term, not a conflict.** A term that names one identifiable contribution (eponym, coined name,
  "the X proposed by") gets its origin: 43 of 60 (72%) origin or canonical (technique-like
  terms of any kind: n=1 in 76 of 103). A descriptive technique the paper's area *practises*
  gets the systems of that area that do it: 23 own-area users + 12 landmark/mixed vs 23
  origin/canonical of 74. G4's 22 user brackets (memo count) are this case (VAE, LSTM, decision
  tree adopted as steps; noise mechanisms as SVT variants), as are G2's 13 (EMA, page faults:
  practice and precedent frames), G3's 6 and G1's network-flow formulation with SWAN/B4.
- **Canonical instead of origin** (11): the field's habitual reference, not the first paper:
  pipeline parallelism and its bubble formula to Megatron 2021, prefill/decode to Pope et al.,
  SSI to Fekete 2005 + PostgreSQL, All-reduce to the bandwidth-optimal algorithm paper, LSM write
  cost to Dostoevsky (G1, G2, G3, G4: 4/4). An `origin_check` that demands the first paper would
  reject these.
- **Docs** (18): standards, hardware and vendor features, implementation variants, formulas
  (CXL spec and vendor pages, IBS toolkit repo, RoCEv2 spec for ECN/CNP, blocked CBF to a blog
  and source line, NCCL cost model to a talk). 3/4 analysts (G3 none).
- **Textbook or survey** (13): optimization theory (G1, 4 textbooks), classical networking
  notions (G2, 2), DP theory (G4), broad concepts or "what compilers usually do" (G3: 7 surveys,
  0 textbooks). Mostly course or other-field concepts.
- **Recent papers that merely work on a well-known technique: rare.** 40 brackets cite
  course/field/other-field non-category terms with recent or user works; about 34 are users in
  the paper's own area doing the same thing. About 6 are papers that only work on the technique,
  outside the paper's purpose (Floyd-Warshall to a 2010 note, SMT solvers to a router-debugging
  paper, "MapReduce-style" to a dataflow paper, additive noise to Geng 2019; plus ReLU to an
  arXiv note and UDFs to three recent papers at later mentions); G1 and G3 judge most of them
  slips. G2 found 0 of 98. So: 4 of the 225 first-mention term brackets (2%), not a pattern to
  copy.

## 4. Category terms

- **Which categories are cited** (first time in the paper): niche 33/55, other-field 12/20,
  field 28/82, course 7/27 (any bracket incl. named members: 42/55, 13/20, 39/82, 11/27). Bare:
  the paper's own umbrella topic, broad model classes ("LLMs": a term bracket in 1 of 11 first
  mentions across 8 papers), categories whose members the next 1-2 sentences name with brackets
  (G3 4 forward cases, G1, G2), workload labels, the authors' coinages, and a survey's taxonomy
  categories (G1: 10 bare).
- **Number of works** in the 83 category labels with a term bracket: n=1 **31**, 2: 22, 3: 13,
  4: 4, 5: 6, 7: 3, 9: 3, 11: 1 (median 2). By section: I median 2 (2 of 45 above 7), B median 2
  (2 of 26 above 7), D median 1.5 (0 of 12 above 4). n=1 comes from "e.g. X", "like X",
  "typical X", one survey for a broad class, or a list item (17 of 31). Above 7: ORQ's own-pool
  families (9 and 11; G2; its design-section adoption bracket of 11 is a claim bracket) and
  TE-CCL's one background bracket for two categories (9; G1); 7 works: CIM-MLC twice (G3) and the
  survey's VLM list (G1). SELECT adds Kivi's 9 and 14 (G5) and ExeGPT's 9 (G6, unlabelled).
- **Which works: the paper's own pool first (4/4 TERMS; SELECT: G5 3 of 4, G6 own family).** 136
  of 219 category works (62%) are cited in another section of the same paper (G1 53/81, 52/58 in
  its system papers; G2 35/63; G3 34/55; G4 14/20). The pool is the systems compared with or built
  on. Landmarks fill in for established families of the paper's area and for other-field or
  application categories (ISAAC/PRIME/PipeLayer, TVM, B4, PBFT, BERT/ViT, AlphaFold). New
  sub-fields take the newest papers (sub-4-bit LLMs, disaggregated inference). One representative
  per sub-family when the category splits (consensus: proof of work, proof of stake, BFT; G1).
- **Little-cited works (<50 citations today)**: 23 of 127 category works with a known count (18%),
  in 15 brackets (G1 2/23, G2 9/47, G3 9/37, G4 3/20). They sit in the category the paper competes
  in or contrasts itself with, in exhaustive own-pool brackets, self-citations added to a landmark
  bracket (G3: 5 of CIM-MLC's), and new or narrow categories with no landmark; never as the only
  work for an established broad category (no counter-case). Revision 2's filter (under 50 only
  when cited elsewhere) matches 12/14 (G2), 6/9 (G4), 3/5 (G5); it blocks closest-area works in
  the paper's own competing category (G3 LUT-on-GPU 7 cites, G5 two testing papers).
- **Re-citation in later sections.** Analysts' manual counts of later-section mentions of an
  already cited term: re-cited in that section 38 of 87 (G1 13/25, G2 12/26, G3 8/12, G4 5/24);
  categories 17 of 25 (G1 4/6, G2 4/8 incl. 2 via named members, G3 5/5, G4 4/6). Into design
  sections it is rarer (G4: 1 of 16 design mentions; my automatic match: 10 of 40 design vs 4
  of 18 background first mentions of an earlier-cited term carry a bracket). Re-cited works are
  the same or a subset in 26 of 38. What decides it (4/4): the later sentence re-introduces the
  term (a subsection defining it), adopts or follows it ("Following the column-based design
  [4, 36]"), or takes a property or number from the works; definitional restatements, "similar
  to X", design-goal lists and re-explanations are bare.

## 5. Selection of works (SELECT, G5-G6), compared with the second wave

| spot | v5 brackets with works | n 1/2/3+ (max) | main principles | works cited elsewhere | median age (newest-oldest) | v4 (387 brackets) |
|---|---|---|---|---|---|---|
| name | 55 | 53/1/1 (4) | ORIGIN 51 | 39/59 (66%) | 3.5 | 109; 101/8/0; ORIGIN 105; 66% |
| technique | 13 | 10/3/0 (2) | ORIGIN 6, SURVEY 2, LANDMARK 2 | 8/16 (50%) | 5.5-8 | 98; 60/28/10; ORIGIN 41, OWN_POOL 13; 68% |
| claim | 13 | 6/4/3 (7) | OWN_POOL 4, LANDMARK 3, SOURCE 2, SELF 2 | 16/31 (52%) | 1-2 | 53; 26/13/14; SOURCE 28; 52% |
| list item | 12 | 11/0/1 (3) | CLOSEST 7, ORIGIN 3, LANDMARK 2 | 5/14 (36%) | 6.5-8 | 35; 20/11/4; NEWEST 12, SOURCE 10; 33% |
| fact | 8 | 7/1/0 | SOURCE 8 | 4/9 | 1.5 | 17; 15/1/1; SOURCE 16 |
| prior work | 7 | 5/1/1 (5) | ORIGIN 4, OWN_POOL 2, SELF 1 | 10/12 (83%) | 1 | 21; 5/6/10; CLOSEST 11; 74% |
| category | 5 | 0/2/3 (14) | OWN_POOL 3, CLOSEST 1, LANDMARK 1 | 23/34 (68%) | 1-9 | 51; 10/19/22; LANDMARK 16; 61% |
| precedent | 1 | 0/0/1 | OWN_POOL | 3/3 | 3-6 | 3 |

All 116: ORIGIN 64, SOURCE 11, CLOSEST 11, OWN_POOL 11, LANDMARK 10, SELF 4, SURVEY 2, MIXED 2,
**NEWEST 1**. Works cited elsewhere 108/180 (60%; G5 87/126, G6 21/54); v4 61%.

- **Names (2/2, confirms v4):** one work, its own paper or official page (53 of 55 n=1; 10 of 59
  works are pages or repos); new: the document of the version used (WRF v4.3, ADIOS 2), a
  canonical book for a standard (MPI), stand-in papers when none exists (G6 3; refuse them).
- **Techniques (2/2):** origin when there is one; **two co-origins give n=2** (PIT: Schwartz and
  Zippel; speculative decoding: two 2023 papers; G5 2 of 9); "X used in Y" cites the user Y
  (grouped-query attention cited with Llama 3); a textbook for another field's concept (G6 QFT,
  QEC). Fewer 2-3-work technique brackets than v4 (3 of 13 vs 38 of 98).
- **List items (2/2):** one work each, chosen for closeness to the paper's topic (FP4/FP6/FP8
  with works applying each format to KV caches, not the format spec; graph domains with papers
  on real-time analysis in that domain), origin for classic techniques (KD to Hinton, pruning to
  LeCun). **v4's NEWEST is not reproduced** (0 of 12; v4 12 of 35; v5 items 6-8 years old in
  median): the common rule is "closest to the paper's topic", recent where the field is young.
- **Facts (G5 only):** the document stating the number, 7 of 9 works non-paper (AWS docs, OCP
  spec, vendor blogs); 2 of 8 are counts the authors made from a cited artifact's page.
- **Claims (2/2):** 1-2 works in 10 of 13; from the pool for claims about the paper's own setting
  (G5 4), the field's landmarks for broad intro claims (G5 3, all >7,000 citations), a user survey
  (G6). 5 of 9 G5 claim brackets and G6's B1.7 (5 systems) show the claim in the body, not the
  abstract (v4: about half).
- **Categories:** own pool or closest (4 of 5), not ranked by citations (Kivi's 14 include
  Aragog 20 and AtomFS 38 while Verdi 379 stays in related work). Little-cited: G5 5 of 24
  indexed category works, G6 1 of 22 indexed I/B works. v4's "whose field it is" rule holds.
- **Pool share depends on the paper (2/2 disagree on level, agree on cause):** G5 69% vs G6 39%.
  The pool supplies names, prior work and precedents (G6 7 of 8 slots are evaluation baselines);
  claims, techniques, list items and non-pool categories need a search (G6 0 of 18 slots).
- **Recency:** "recent" did not pick newer members of an older category (Mirage: Halide, TVM).

## 6. Where revision 2 is wrong, ranked by effect

Effect is measured on the 1,103 TERMS first mentions where possible. A narrow literal reading of
revision 2 (a slot for every technique-like term, category, eponym or coined name at its first
naming in a section, unless explained, a standard, a repeat of a non-category, or an inventory
list item) would write **566 term slots where the authors placed 241** (180 matching, 386
extra, 61 missed; agreement 656/1,103 = 59.5%; "never cite" scores 862/1,103 = 78.2%).

### (a) Changes inside the owner's rules

1. **No technique slot for course-level and descriptive field vocabulary named, used or
   mentioned in passing** (largest effect: the narrow reading writes 202 course-level slots, of
   which the authors placed 26, and 210 field-level ones, of which they placed 70; 4/4). The
   owner's rule already excludes "what a reader of the field already knows"; the sentence
   analysis departs from it by giving every named technique "its origin" and by its examples
   "copy-on-write snapshots" and "lock contention" (both bare in RapidStore, 3 mentions each).
   Slot only for an eponym or coined name the paper uses (non-course), a course-level term the
   paper takes as its formal basis or as a design step from another discipline, a variant or
   definition taken from a work, or a formula or number taken from a source.
2. **Operators, instructions and data structures by name: no slot** unless coined or eponymous
   and built on (operators 5/69, none for their own origin; 4/4).
3. **Lists of generic vocabulary and inventories: no per-item slots** (77 generic list items the
   narrow reading would cite, authors 2; 58 of 64 such lists bare; 4/4). Per-item slots only for
   named variants, approaches of the paper's area and domain lists of the paper's subject. A
   background menu of alternatives that the next sentences explain is bare; the adopted item gets
   its origin where it is adopted (G2).
4. **Kind of work for a descriptive technique: the area's systems that practise it**, not the
   origin (23 users + 12 landmark/mixed vs 23 origin/canonical of 74; 4/4 once split by name
   kind). Revision 2's "a list item that is one specific technique gets its origin" fails for
   approach lists (G2 6 items, G4 Laplacian/Gaussian noise, G5 FP4/6/8). Keep the origin for
   eponyms and coined names (43/60).
5. **Phenomena are not category slots** (5/47 term brackets; 3/4). A phenomenon gets a claim slot
   on the sentence that says who observed it (7 claim brackets), works = measurement studies or
   production reports. Drop "lock contention" and "tail-latency spikes" as category examples.
6. **`origin_check` must accept the canonical reference and official docs**: 11 canonical and 18
   docs brackets of 225 (Megatron 2021 for pipeline parallelism, Pope et al. for prefill/decode,
   specs and vendor pages for hardware features and standards; 4/4 canonical, 3/4 docs).
7. **Category members: the paper's own pool first, then landmarks; one per sub-family** (62% of
   category works elsewhere in the paper; 4/4). Little-cited members only from the pool or the
   paper's own competing category (18% of category works are under 50).
8. **Explained terms bare at every level**, not only course-taught mechanisms (field 8/71, niche
   5/35; G3, G4).
9. **Group phrase + technique: put the one spot on the group phrase, with the systems that use
   the technique** ("The prevalent solutions [13, 84] ... involve over-subscribing GPUs"; G3 6,
   G4 3 of 4); revision 2 puts it on the technique.
10. **Smaller cases** (1-2 papers each): two co-origins give 2 works (G5 2 of 9 technique
    brackets); "X used in Y" cites Y (G5 1); a formula or cost model the paper follows is a
    precedent slot with one source document (G2 4 cases in 3 papers); a survey paper's taxonomy
    categories are bare (G1 10); a list item takes one work, not two (11 of 12 SELECT list items,
    23 of 31 TERMS application items with known works).

### (b) Evidence on rules the owner set (stated neutrally; the owner decides)

1. **"The technique is cited where its paragraph first names it."** Where authors cite a term,
   the bracket is at the first naming in most cases, but in 22 cases it sits at a later sentence
   of the section that adopts, uses or explains the term (G1 3, G2 12, G4 7), e.g. a menu item
   named bare and cited where the paper adopts it (G2). G3's 11 forward cases (a category named
   bare, its members cited in the next sentence) fit the owner's forward rule. Course-level terms
   carry no bracket for the term in 377 of 416 first mentions.
2. **"A list of applications, domains or consequences gets one spot per item."** 15 of 22 such
   lists (TERMS + SELECT) carry works per item (10 with a bracket per item, 4 with one bracket
   whose works map to items, 1 partial); 7 are bare: openers, adoption sentences or workload
   labels whose items are not the paper's subject.
3. **"A category is cited again at its first appearance in each section."** Re-cited somewhere in
   the later section in 17 of 25 category cases (analysts' counts); at the exact first mention in
   5 of 14 (my automatic match). Into design sections it is rarer (G4 1 of 16 terms; G2 two
   tiering classes bare in design). The re-cite happens where the section re-introduces the
   category or takes something from its works.
4. **Household names "unless the paper builds on, measures or makes a claim about them."**
   Standards, buses and hardware features the paper is about or uses carry a term bracket in 4
   of 18 core/used labels (FDP twice and CXL with specs and vendor pages; SRAM with the authors'
   own paper); PEBS, THP, PCIe, PFC, PDF, TBL/PSHUF stay bare (G2, G3, G4; G4's Minder measures
   PCIe, PFC and RDMA; G6 adds OpenMP). A source, when given, is the doc of the specific feature
   or counter (ECN/CNP spec, IBS repo) or backs a claim about the thing (MPI, Blackwell's FP4
   cores). A named cluster or supercomputer run on gets its page (G6 3 of 3).
5. **Category counts 2-5 (7 in introduction and related work).** Of 83 category labels with a
   term bracket, 31 hold one work, 45 hold 2-5, 7 hold more than 5 (max 11); SELECT adds 9 and 14
   (Kivi) and 9 (ExeGPT). More than 7 occurs in 6 brackets (3 TERMS, 3 SELECT), all
   exhaustive own-pool families or a broad research-line group.
6. **"A category's members: well-cited works first."** Authors choose by pool and closeness, not
   by citation rank (G2 ORQ, G5 Kivi); 23 of 127 category works are under 50 citations. Where the
   paper has no pool (application domains, other-field categories), well-cited landmarks.
7. **"A fact: 1 only when a source's quote states that very number."** 2 of 8 facts are counts
   the authors made from the cited artifact's page (G5).
8. **"A claim is written only when the judge's quote says what it claims."** In about 6 claim
   brackets the works show the claim in their body (G5 5 of 9; G6 "previous studies have shown"
   with 5 systems that use dense vertex IDs).
9. **Captions only names; names at first mention; nothing in the conclusion.** Figure credits
   in captions (G6 2); 4 names first used in a motivating measurement cited only at setup (G5),
   ExeGPT's intro names 5 bare; JaxPP cites MLIR in its conclusion (G6).

## 7. A test for a term

**(a) Cite it here?** Apply in order to a term at its first mention in a section; the first
rule that fires decides.

1. **Earlier section met it** (cited or not): bare, unless this sentence adopts or follows it,
   re-introduces it as the topic of a subsection, or takes a property or number from its works.
   *"In the design, the B-tree index from §2 keeps one node per page."* bare.
2. **Operator, instruction or phenomenon**: bare. A phenomenon whose observer the sentence names
   gets a claim slot with that report. *"Joins and aggregations dominate the plan."* bare.
   *"Operators of large fleets report that hot shards cause most timeouts [report]."*
3. **Item of a list**: by kind of list. Named variants: one bracket per item, its origin.
   Approaches of the paper's area: one bracket per item, 1 work (users of the approach, or the
   origin of a named one). Domains of the paper's own subject: one per item. Generic vocabulary,
   inventories, a menu explained in the next sentences, an adoption opener: bare.
   *"Placement schemes include rendezvous hashing [origin], range partitioning [2 systems] and
   directory lookup [1 system]."* *"Each node has two NICs, a local SSD and 512 GB of DRAM."* bare.
4. **Eponym or coined name**: cite its origin (or canonical reference) unless it is course-level
   and the paper does not build on it. *"We place replicas with rendezvous hashing [origin]."*
   *"The planner sorts candidates with quicksort."* bare.
5. **Explained in this sentence, or a standard, bus, protocol or hardware feature**: bare (a
   feature the design reads or configures may get its doc). *"An LRU list evicts the coldest
   page first."* bare.
6. **Category**: niche or other-field, cite 1-5 instances; field-level, cite unless only
   mentioned in passing. Not when it is the paper's own topic word, when the next 1-2 sentences
   name its members with brackets, or in a survey's taxonomy. *"Disaggregated memory pools
   [3 pool systems] expose remote DRAM over the fabric."*
7. **Descriptive technique or concept**: cite only if niche-level and used by the design; also
   (not computable from labels) when the sentence is a practice, precedent or attribution
   ("systems typically", "following", "as shown by"), with the systems that do it.
   *"Like most stream engines [2 systems], we checkpoint operator state asynchronously."*

**Agreement on the pooled labels** (rules 1-7 computed from level, use, type, list kind and name
kind; rule 7's frames not used): **910 of 1,103 (82.5%)**, 138 of 241 author brackets found, 90
extra (precision 0.61, recall 0.57), per analyst 81-84%. Never cite: 862 (78.2%); the narrow
literal reading of revision 2: 656 (59.5%). Adding a forward and an own-topic check (from the
analysts' notes) gives 922. The rest needs the sentence frame (practice, adoption, attribution):
the analysts' semantic tests reached 0.86 (G1, system papers); field-only tests 79% (G2), 77% (G4).

**(b) Which kind of work?**

| term (first matching row) | work |
|---|---|
| standard, bus, hardware or vendor feature | its spec or official doc |
| category, or item of an approach or domain list | instances: own pool first, then landmarks; newest for a young sub-field; one per sub-family |
| eponym or coined name | origin, or the field's canonical reference |
| other item of a list | instances |
| course or other-field concept | textbook or survey |
| other descriptive technique | niche-level: origin; otherwise the area's systems that use it for the same purpose |

Coarse agreement (origin / instances / overview / docs): **161 of 225 (72%)**, per analyst 48/68,
55/71, 34/53, 24/33; "origin for every term, instances for every category" scores 133 (59%). By
the authors' kind: instances 97 of 122, origin/canonical 53 of 72, docs 7 of 18 (the rest are
implementation variants and formulas the test cannot tell from techniques), overview 4 of 13.
*"We bound staleness with hybrid logical clocks [origin]"* (coined, used: origin). *"Detectors in
this area flag drift with an exponential moving average [2 monitoring systems]"* (descriptive,
practised: users). *"Tensor cores of the newest GPUs support 4-bit formats [vendor page]"*
(hardware feature: doc).
