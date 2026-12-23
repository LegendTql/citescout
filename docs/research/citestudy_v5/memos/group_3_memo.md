# Group 3 memo: Task TERMS (wave 3, analyst 3)

Papers, each read whole:

| file | paper | venue | labels | term cited |
|---|---|---|---|---|
| 2401.12428 | CIM-MLC, compilation stack for computing-in-memory accelerators | ASPLOS 2024 | 68 | 29 |
| 2505.01435 | AdaParse, adaptive parallel PDF parsing | MLSys 2025 | 57 | 19 |
| 2407.00088 | T-MAC, table-lookup kernels for low-bit LLMs on CPUs | EuroSys 2025 | 60 | 7 |
| 2403.17665 | View- and conflict-robustness for MVCC | SIGMOD 2024 | 54 | 12 |
| **total** | | | **239** | **67** |

By section: I 70 labels (20 cited), B 73 (32), D 96 (15).

**How I labelled.** A term counts as `cited` when a bracket in its sentence is about the term: the bracket either credits the term, points to it or gives its examples, or it backs a claim whose subject is the term. Each note opens with an `attach=` tag:
- `term`: the bracket credits or exemplifies the term (51).
- `precedent`: the bracket names works whose assumption or approach is followed (2).
- `claim`: the bracket backs a claim about the term (14 cited, plus 1 bare where the claim bracket is not about the term).
- `forward`: no bracket here, but the next sentence or two carry it (11).
- `covered`: the previous sentence's bracket covers the term (3).
- `other`: the sentence has a bracket, but it is for another name (19).
- `none`: no bracket at all (138).

Below, "credit-cited" means `term` + `precedent` (53) and "claim-cited" means `claim` with `cited` true (14). The years, citation counts and the `elsewhere` field were filled in by script from each pack's reference list. `elsewhere` counts a bracket's works that are cited in another section.

## 1. Which terms are cited at first mention, which stay bare

| level | labels | credit-cited | claim-cited | bare |
|---|---|---|---|---|
| course | 104 | 9 | 4 | 91 |
| field | 59 | 6 | 2 | 51 |
| niche | 63 | 34 | 7 | 22 |
| other_field | 13 | 4 | 1 | 8 |

| use | labels | cited (credit+claim) |
|---|---|---|
| core | 63 | 23 |
| used | 41 | 14 |
| mentioned | 76 | 21 |
| listed | 31 | 6 |
| explained | 28 | 3 |

| type | labels | cited |
|---|---|---|
| operator | 22 | **0** |
| data_structure | 3 | 0 |
| protocol | 8 | 1 |
| phenomenon | 7 | 1 |
| concept | 94 | 22 |
| technique | 47 | 11 |
| algorithm | 8 | 5 |
| category | 50 | 27 |

Rules:

- **R1.1 Operators are never cited (0 of 22).** This covers MAC, convolution, matrix multiplication, MVM, GEMM/GEMV/mpGEMM, activation functions, pooling, ReLU at first mention, and the instructions TBL/PSHUF. The same holds in the paper about matrix-multiplication kernels (T-MAC: GEMM, GEMV, mpGEMM, dequantization are all bare).
  - "The convolution operator in DNN is decomposed into a sequence of matrix-vector multiplications in the XBM." (CIM-MLC D9.4)
  - "This necessitates a shift from standard matrix multiplication operations (i.e., GEMM, GEMV) to mixed-precision ones (i.e., mpGEMM, mpGEMV)." (T-MAC B9.2)
- **R1.2 A term defined or explained in its own sentence stays bare (25 of 28).** All 18 definition sentences in the database-theory paper leave their term bare (schedule, conflict-equivalence, view-equivalence, serialization graph, dirty write, snapshot, ...). So are explanations of field concepts: "prefill and decode", "computation graph", "dequantization". The 3 exceptions are an eponym (Levenshtein distance) and two definitions illustrated with one "e.g." example each (CIM-MLC B1.10).
  - "Indeed, conflict-serializability can be characterized through the absence of cycles in a so-called conflict-graph which in turn gives rise to a very natural and efficient polynomial time decision algorithm." (robustness I3.6, bare)
  - "The inference process of the LLM can be divided into two stages: the prefill and decode." (T-MAC B4.3, bare)
- **R1.3 Course-level terms are bare (91 of 104).** Examples: dynamic programming, self-attention (bare in both papers that use it), tiling, pipelining, load balancing, batching and prefetching, LLMs (bare at first mention in all 4 of its first mentions across 2 papers), serializability, RC, SI.
  - "We use dynamic programming to search for all operators’ duplication numbers under the core_number constraint." (CIM-MLC D25.3)
  - "Its memory footprint grows substantially when document pages are converted into image patches for the self-attention mechanism." (AdaParse D21.3)

  The 13 course-level terms that are cited fall into four kinds:
  - A **named or coined** thing with one origin (3): "memory wall" (flagged as "the famous"), Levenshtein distance, AdaBoost.
    - "Advancements in computer performance have been trapped by the famous “memory wall” problem for decades [45]."
    - "For example, the Levenshtein distance reports the minimum number of character edits required to transform one text into the other [Levenshtein (1966)]."
  - A **specific variant, definition or assumption** taken from a work (3):
    - isolation levels, for Adya's cycle-based definitions: "(see, e.g., [Adya (1999)])"
    - lock-based RC: [Berenson et al. 1995]
    - the recovery assumption: "consistent with the common assumption [Fekete (2005), Bernardi and Gotsman (2016)]"
  - The term **applied to the paper's own problem**, citing the closest work, not the origin (3):
    - "A promising method to implement bit-wise calculation is by table lookups [30]." The cited work is LUT-GEMM 2023, the closest prior work, not a lookup-table reference.
    - SRAM [26]: the authors' own SRAM-CIM paper, 4 cites.
    - DNNs [32]: a survey, cited where the term first appears as the paper's workload.
  - A **claim** whose subject is the term (4): loop unrolling, twice, with a DL-compiler survey; malware, with a survey; metric hyperparameters, with Post 2018.
- **R1.4 Field-level techniques are bare even when core or used (0 of 11 field+used; 3 of 14 field+core cited, and those 3 are categories or SSI).** Bare examples: DPO (AdaParse's core training technique, credited nowhere in the paper), KV cache, polyhedral model, OCR, ViT, weight quantization at its first mention, activation outliers, network-on-chip, rw-antidependency. Field terms that *are* cited are categories of systems (DNN accelerators, NN compilers, ML compilers), one named protocol (SSI) and one formalism (Adya's abstract isolation specifications).
  - "We allow the predictive model to learn this assignment directly from user input through direct preference optimization (DPO)." (AdaParse D10.4, bare: MISSING by any reviewer's standard)
  - "However, once the key-value (KV) cache is generated, the decode stage becomes the bottleneck." (T-MAC B4.5, bare)
- **R1.5 Niche terms are mostly cited (41 of 63), and niche+used always (9 of 9: 8 credit, 1 claim).** The 22 bare niche terms are:
  - forward cases, where the next sentence gives the examples (6)
  - the paper's own operators (5): mpGEMM ×2, mixed-precision operations/GEMM, shift-accumulate
  - the paper's own problem objects or techniques (6): lightweight parsers, high-quality parsing software, text extraction, the LUT method, operator duplication, graph or MVM-level scheduling
  - definitions (4)
  - one descriptive word ("layout-driven")
- **R1.6 Density depends a lot on the paper.** T-MAC cites 7 of 60 terms, CIM-MLC 29 of 68. In T-MAC's background, whole technique paragraphs carry no bracket (prefill/decode, KV cache, dequantization); the brackets go only to system and model names and to the recent quantization papers.

## 2. Kind and number of works when a term is cited

Kinds of work, over the 67 cited labels:

| kind | labels |
|---|---|
| recent_instances | 19 |
| landmark | 15 |
| origin | 13 |
| survey | 7 |
| mixed | 6 |
| own_area_users | 6 |
| canonical | 1 |
| textbook | 0 |
| docs | 0 |

The 2 labels whose works are GitHub repositories are counted under own_area_users.

- **R2.1 Origin is cited for named single-origin terms and for formal notions in a theory paper (13 labels; n=1 in 11).** The exception is robustness, labelled twice (I5.1, D66.1) with n=3: the work that coined "robustness" plus the 2 that called it "acceptability".
  - Named metrics and algorithms, 4 of 4: Levenshtein 1966, BLEU (Papineni 2002), ROUGE (Lin 2004), AdaBoost (Freund 1996).
  - Coined phrase: memory wall (Wulf & McKee 1995).
  - Parser selection by predicted accuracy: Ravi et al. 2008 (an NLP paper with 50 cites).
  - Theory notions, 7: robustness (twice), view/conflict-safety (Yannakakis 1984), dangerous structures (Cahill 2008), multiversion split schedules (own 2023a), abstract specifications (Adya 2000), cycle-based isolation levels (Adya 1999).
  - Examples:
    - "For this, recall the concept of dangerous structures from [Cahill et al. (2008)]"
    - "In essence, AdaParse is a meta-strategy that adaptively ensembles multiple parsers ... loosely inspired by AdaBoost [Freund et al. (1996)]."
- **R2.2 Canonical rather than origin (1):** "lock-based implementations [Berenson et al. (1995)]". This is the field's standard reference for SQL isolation levels.
- **R2.3 Landmark works are cited for established categories (15).**
  - CIM designs → ISAAC (974 cites), PRIME (895), PipeLayer (981), PUMA (575)
  - typical DNN accelerators → Eyeriss
  - neural network compilers → "such as TVM [9]"
  - science-specialized LLMs → SciBERT (4552), Galactica (1541)
  - "LLMs are increasingly being released with a 4-bit version [33, 37]" → Gemini, Yi
  - SSI → Fekete et al. 2005 + Ports & Grittner 2012. This is a landmark pair instead of the origin: Cahill 2008 appears only later, in D, for dangerous structures.
- **R2.4 A survey is cited for a broad concept without a single origin, or for "what DL compilers usually do" (7).**
  - "data-intensive workloads, like DNNs [32]": a DNN-architecture survey
  - "the popular loop unrolling and unfolding approaches in the traditional compilation tools are for improving data locality [31]"
  - One DL-compiler survey [31] is reused 3 times in CIM-MLC: B2.5, D28.2, D47.2.
  - AdaParse backs 3 claims with surveys or reviews: born-digital PDF contents, PDF malware, BLEU validity.
- **R2.5 The systems of the paper's area are cited for a technique as practised by peers (6).**
  - "some of them [2, 4, 22] support the pipeline inter-network layers"
  - "the CIM to optimize the power cost or alleviate the variation by closing partial rows of one crossbar [27, 47]"
  - "numerous LLM-on-Edge systems and implementations are actively employing low-bit techniques [5, 2]" (two repos)
  - "dequantization-based kernels in [8, 7]" (two repos)
- **R2.6 Recent papers are cited for young sub-fields and for the closest prior work (19).**
  - "Beyond 4-bit, 3-bit, 2-bit and even 1-bit models are emerging [19, 36, 34, 14]": 2023-2024 papers
  - "the LUT-based approach has been explored on GPUs [30, 27]"
  - CIM compilation tools [2, 17, 22]
  - transaction programs: the authors' own line of work, 2021-2023
  - 10 of the 19 are AdaParse's dataset lists and claim sources.
- **R2.7 Recent papers that merely work on a well-known technique: yes, but rarely (4 cases), and always works that apply it in the paper's own context or self-citations.**
  - table lookups → LUT-GEMM 2023
  - SRAM → own SRAM-CIM 2022 (4 cites)
  - ReLU, later at D40.3 → "Convolution-Relu [1]", Agarap 2018 (an arXiv note on ReLU in deep learning, not the origin)
  - fastText word embeddings (outside the label set, being a named model) → Xu & Du 2019 (30 cites), not the fastText paper

  No textbook is cited for any term in the 4 papers. The database paper cites Papadimitriou's 1986 book, but for a complexity result, not for a term.

Number of works: origin 1 (12 of 13); claim 1-2; category 1-7 (see 4); technique-as-practised 2-3.

## 3. Lists of terms in one sentence

44 list items in 22 lists. 9 items are cited, in 5 lists.

- **R3.1 Lists of common terms are never cited (0 of 35 items in 17 lists).** These are operators, memory devices, hardware, implementation techniques, model classes and formats:
  - "SRAM, ReRAM, and FLASH are included in the dimension of the memory device." (CIM-MLC B1.3)
  - "The integrated design of batching, prefetching, parallel execution, and scheduling ..." (AdaParse I7.1)
  - "... leverage the hardware-specific instructions (e.g., TBL on ARM CPUs and PSHUF on x86 CPUs) ..." (T-MAC D13.2)
  - Also: "rule-based approaches or classical ML models", "(OCR or ViT)", "CPUs, GPUs, and NPUs", RC/SI/SSI in the D definitions.
- **R3.2 In a list of named metrics, each item gets its own origin, placed right after the item (1 list, 2 items):** "Modern metrics such as BLEU (Bilingual Evaluation Understudy) [Papineni et al. (2002)] and ROUGE (Recall-Oriented Understudy for Gisting Evaluation) [Lin (2004)] ..."
- **R3.3 A list of applications, document types or contents gets one bracket at the end of the sentence, with one work per item, in item order (3 lists, 6 labelled items):**
  - "They may even hold hidden information or malware [Kuribayashi & Wong (2021), Singh et al. (2020)]."
  - "Early datasets focused on specific applications such as license plate or business card recognition [Bulan et al. (2017), Saiga et al. (1993)]."
  - "... including handwritten notes, scanned documents, and layout-rich publications [Shaffi & Hajamohideen (2021), Jaume et al. (2019), Zhu et al. (2022), Paudel et al. (2024)]." Here 4 works cover 3 items.
- **R3.4 Only the item met for the first time gets the bracket (1):** "RC, SI, and serializable snapshot isolation (SSI) [Fekete et al. (2005), Ports and Grittner (2012)]". RC and SI were named earlier without a citation.

## 4. Category terms

There are 50 category labels; 27 are cited (24 credit, 3 claim).

Number of works per cited category:

| n | labels |
|---|---|
| 1 | 11 |
| 2 | 10 |
| 3 | 2 |
| 4 | 2 |
| 7 | 2 |

The median is 2. The two 7-work brackets are both in CIM-MLC (I1.4 CIM architectures in the introduction, B2.2 ML compilers in the background), and the forward bracket at B1.2 holds 19 designs for a summary figure. n=1 occurs when a single "such as X" or "like X" example is given (TVM, Eyeriss, the DNN survey), when the category is one item of a list (R3.3), or when the bracket backs a claim.

- **R4.1 Why the 23 bare categories are bare:**
  - **Forward (4):** the next sentence names cited members.
    - "As a promising technology to combat the memory wall, computing-in-memory (CIM) has garnered significant attention ..." → I1.4 cites 7 designs.
    - "A new trend in the computation of quantized models is the adoption of Lookup Table (LUT)-based methods." → B12.2-3 cite DeepGEMM, MADDNESS, LUT-NN.
  - **Course-level model classes and household categories (8):** LLMs ×4, CNNs, ML models, relational database systems, NPUs.
  - **The paper's own problem objects or own measurements (3):** lightweight parsers, high-quality parsing software, graph or MVM-level scheduling.
  - **List items (2)** (rule-based approaches, classical ML models), the bracket going to another name (2: data-intensive workloads, neural translations), generic ones (2: I/O-intensive workloads, leadership-class HPC systems), and ViT, used without credit (1).
  - **One a reviewer would flag:** "Moreover, recent strategies for aligning LLMs with human preferences can allow such a model to infer an accuracy measure" (AdaParse D13.3), bare.
- **R4.2 Which works:**
  - **Established category: the most-cited members.** CIM designs: ISAAC 974, PipeLayer 981, PRIME 895, PUMA 575, Neural Cache 476. NN compilers: TVM 3159.
  - **Young sub-field: the newest papers.** Sub-4-bit LLMs (2023-2024); LUT on GPUs (2023).
  - **The category the paper competes in: every known member, however little cited.** CIM compilers: Ambrosi 2018 and TC-CIM 2020 (both unindexed), Poly-Schedule (13 cites).
- **R4.3 The works come from the paper's own pool in 3 of 4 papers.** Share of the bracket works of cited labels that are cited in another section too:

  | paper | works also cited elsewhere |
  |---|---|
  | CIM-MLC | 40 of 60 |
  | robustness | 15 of 21 |
  | T-MAC | 11 of 16 |
  | AdaParse | 2 of 21 |

  - In CIM-MLC, I1.4 has 6 of its 7 works cited elsewhere, D10.1 4 of 4, I6.2 3 of 3, B5.3 3 of 3.
  - In T-MAC, I2.3 has 3 of 4, B7.3 3 of 3.
  - AdaParse's dataset and claim works are used once each.
- **R4.4 Little-cited works (under 50 cites today): 17 of 118 bracket works** (50 more are unindexed), **in 15 labels.** They come from three sources:
  - **Self-citations added to a category bracket.** In CIM-MLC, 5 own works of 4-17 cites:
    - "existing machine learning compilers ... [14, 37, 38, 44, 7, 10, 20]" adds 3 own compilers of 60, 13 and 12 cites to 4 landmark ones.
    - "[4, 19, 43, 49, 36]" adds an own paper of 9 cites.
    - "[39, 25]" adds own TARE (17 cites).
  - **The closest prior work in a small niche:** Poly-Schedule (13 cites, cited 3 times in I and B), Look-up mAI GEMM (7), Vandevoort 2021 (20).
  - **Recent datasets and claim sources in document analysis** (AdaParse), with 0, 0, 9, 10, 12 and 44 cites.

## 5. The same term in a later section

- **R5.1 A term bare at first mention stays bare in later sections (about 20 pairs, 2 exceptions).** Bare in every section: crossbar, convolution, LLMs (in 2 papers), tiling, axis reordering, interleaving/swizzling, mpGEMM, RC, SI, conflict-/view-serializability, conflict-/view-equivalence, conflicting operations, transactions. The exceptions:
  - MVM, bare in I6.5, becomes in B1.11 the category of "MVM-grained" designs [4, 19, 43, 49, 36].
  - Low-bit weight quantization, bare in I2.1, gets its landmark works in B7.1, the sentence after its first B mention.
- **R5.2 A term cited at first mention is cited again in a later section in 8 of 12 cases: where the later sentence takes something new from it.**
  - Same works (4):
    - loop unrolling [31] in B2.5 and D47.2
    - robustness [Bernardi & Gotsman 2016, Fekete 2005, Fekete et al. 2005] in I5.1 and D66.1 (the formal definition)
    - sub-4-bit models [19, 36, 34, 14] in I2.3 → [19, 36, 34] in B7.3
    - CIM compilation tools [2, 17, 22] in I6.2 → [17, 22] in B3.1
  - Overlapping works (2):
    - CIM architectures [4, 6, 11, 13, 18, 39, 42] in I1.4 → 19 designs in B1.2 (5 of the 7 among them) → [4, 39, 42, 51] in D10.1
    - table lookups [30] in I7.1 → "the LUT-based approach has been explored on GPUs [30, 27]" in B13.1
  - Different works (2):
    - ML compilers: "such as TVM [9]" and a 7-work list in B → "primitives used in the current ML compiler [31]" (survey) in D
    - BLEU: [Papineni 2002] (origin) in B5.1 → "accuracy measures like BLEU or ROUGE are designed to be strongly correlated with human preferences [Reiter (2018)]" in D10.3, a claim with a review
  - Not cited again (4): SRAM and ReRAM (listed in B1.3), ROUGE (D10.2), SSI (D33.1 list).
- **R5.3 Within the database paper's D section, each definition is credited where its formal version is given:** robustness at D66.1, safety at D68.2, dangerous structures at D48.2, multiversion split schedules at D107.2, the RC/SI definitions at D47.2 ("correspond to the ones in the literature (see, e.g., [Fekete (2005), Vandevoort et al. (2021)])"). The informal first mentions in I are partly bare.

## 6. A test a program could apply

**(a) Cite the term at its first mention in a section?**

1. **No** if it is an operator, instruction or data structure (0 of 25 cited).
2. **No** if the sentence defines or explains it (3 of 28 cited).
3. **No** if it is one item in a list of common terms (0 of 35).
4. **No** if the next 1-2 sentences carry brackets that name its members or give its explanation. In that case put the citation there (11 forward cases).
5. **Yes, with the origin**, if it is a named method with one identifiable origin. Signals: an eponym; a proper or acronym name coined for one specific metric, algorithm or protocol; a phrase in quotes or called "famous" or "so-called"; in a theory paper, a formal notion "from [x]" (13 of 16 such labels are cited; bare: DPO, ViT, SI).
6. **Yes, with members**, if it is a category of systems or methods in the paper's niche or field, and the sentence asserts something about the members: "various X emerge", "X have been proposed", "X such as", "some X do Y", trends (24 of 37 niche or field category labels are cited; the bare ones are forward cases, the paper's own objects, or generic terms).
7. **Yes, with the source**, if the sentence takes a specific variant, assumption or definition from works: "see, e.g.", "common assumption", "as considered in", "following" (6 of 6).
8. **Otherwise no** for course-level and field-level terms (bare: course 91 of 104, field 51 of 59), unless the sentence makes a claim about the term (then the claim rule applies).

**(b) Which kind of work?**

| case | works to cite |
|---|---|
| rule 5 | the origin, n=1 (plus the origin of a stated alternative name) |
| rule 6, established category | the 2-4 most-cited members (up to 7 in I or B); include the paper's closest competitors from its own pool |
| rule 6, young sub-field (members from the last 2-3 years) | the newest papers |
| rule 6, the category the paper competes in | all known members, whatever their citation count |
| technique as practised in the area ("designs that do X") | the peer systems that do it, from the paper's own pool |
| broad concept that must be cited (a paper's workload, a general practice) | a survey; never a textbook in these papers |

**Where the test is wrong in my papers:**

- **The test misses (authors cite, rules 1-8 say no):**
  - DNNs [32], survey: course level, first sentence about the workload.
  - SRAM [26]: self-citation.
  - "table lookups [30]": course-level technique, closest prior work. Rule 7 would catch it only if "a promising method ... is by X" is read as taking the approach from [30].
  - The two "e.g." definitions in CIM-MLC B1.10.
- **The test over-cites (rules say cite, authors don't):**
  - DPO: an acronym-named method with one origin, core to the paper, bare.
  - ViT: a named model class, used, bare.
  - "recent strategies for aligning LLMs": a category with a claim, bare.
  - Snapshot Isolation: a named protocol with one origin (Berenson 1995), core, bare at I4.5 (the sentence's bracket goes to TPC-C) and never credited for SI.

  The first three would draw a reviewer's request. Field terms such as KV cache, prefill/decode, polyhedral model and vector quantization are correctly left bare by the test.
- **Wrong kind of work:**
  - SSI: the test says the origin (Cahill 2008); the authors use a landmark pair (Fekete 2005, Ports & Grittner 2012) in I.
  - BLEU in D: a review, because the sentence is a claim.
  - ReLU at D40.3: Agarap 2018, not the origin.
- **The test cannot predict density.** T-MAC leaves bare even the field techniques it builds on (weight quantization at first mention, dequantization, mixed precision), while CIM-MLC cites nearly every niche category.

## Part C

I read `current_rules.md` (revision 2) only after the labels and sections 1-6 were written. My evidence comes from 4 papers and 239 term labels.

### Rules my papers contradict, or cases the rules miss

- **C1. Step 3 "technique: a named technique or concept with an origin → its origin", with Step 2 "a technique gets its citation where the paragraph first names it".**
  - *What my papers do:* descriptive technique names at course or field level stay bare when they are named in passing, used or explained:
    - course level: dynamic programming, self-attention (in 2 papers), tiling, pipelining, load balancing, batching, prefetching
    - field level: KV cache, polyhedral model, weight quantization at first mention, dequantization, interleaving/swizzling, static/dynamic quantization, OCR, network-on-chip
  - *Evidence:*
    - course terms bare 91 of 104; field terms bare 51 of 59; field+used 0 of 11 cited.
    - The course terms that are cited are eponyms or coined names (memory wall, Levenshtein, AdaBoost), specific variants (Adya's cycle-based isolation levels, lock-based RC), or claims.
    - "We use dynamic programming to search for all operators’ duplication numbers ..." and "once the key-value (KV) cache is generated, the decode stage becomes the bottleneck" are both bare.
  - *Proposed narrowing:* a "technique" slot only when one of these holds; otherwise no slot:
    - the name is an eponym, a proper or acronym name coined for one method, or a "so-called"/"famous"/quoted phrase
    - it is a formal notion "from [x]"
    - the sentence takes a specific variant from a work
  - *Exceptions the authors leave bare that a reviewer would ask for:* DPO (core to AdaParse) and ViT, both proper names. Here the current rule is arguably better than the authors.
  - *Confidence:* high for course level, medium-high for field level. The direction holds in all 4 papers, though density varies (T-MAC 7 of 60 terms cited, CIM-MLC 29 of 68).
- **C2. Lists: "a list ... whose items each have their own literature gets one slot per item, reason category"; rev2 "a list item that is one specific technique gets its origin, a family gets examples".**
  - *What my papers do:* lists of common technical terms get no citation at all, even in the background and even when every item has a literature.
  - *Evidence:* 0 of 35 items in 17 lists, all 4 papers:
    - "SRAM, ReRAM, and FLASH ..."
    - "batching, prefetching, parallel execution, and scheduling"
    - "rule-based approaches or classical ML models"
    - "(OCR or ViT)"
    - "interleaving or swizzling"
    - "activation functions, pooling, and ... shift-accumulate"
    - "(i.e., GEMM, GEMV)"
    - "TBL on ARM CPUs and PSHUF on x86 CPUs"
  - Only three kinds of list are cited:
    - named metrics, each with its origin (BLEU, ROUGE)
    - lists of applications, document types or contents, with one work per item (3 lists)
    - a named protocol met for the first time (SSI)
  - *Proposed narrowing:* per-item slots only for items that are names, or for application/domain/consequence lists. A list of operators, hardware, memory devices, model classes or implementation techniques gets none.
  - *Confidence:* high.
- **C3. Missing rule: operators, instructions and data structures.**
  - *What my papers do:* never cited, 0 of 25: GEMM/GEMV/mpGEMM, convolution, MVM, MAC, ReLU at first mention, pooling, TBL/PSHUF, crossbar, serialization graph, KV cache. This holds even in a paper whose subject is a matrix-multiplication kernel.
  - *The gap:* nothing in Step 2 stops the analysis from making "matrix-vector multiplication" or "convolution" a technique slot.
  - *Proposed rule:* no slot for an operator, instruction or data structure unless it is an eponym or a coined name.
  - *Confidence:* high.
- **C4. Rev2 "category examples up to 3 outside the introduction and related work".**
  - *What my papers do:* CIM-MLC's background and design exceed this cap:
    - "existing machine learning compilers ... [14, 37, 38, 44, 7, 10, 20]" (7)
    - "decompose DNN operators and schedule MVM-grained operation in CIM crossbars [4, 19, 43, 49, 36]" (5)
    - "different CIM designs for executing MVM on crossbars [4, 39, 42, 51]" (4)
    - the Figure 1 summary with 19 designs
  - The other 3 papers stay within 3 outside I. CIM-MLC's 7 includes 3 self-citations, so its count is inflated.
  - *Confidence:* low-medium: the cap fits 3 of 4 papers. Do not raise it.
- **C5. "category: two to five representative works".**
  - *What my papers do:* a category gets a single work in 11 of 27 cited category labels:
    - "the common tiled PE-arrays of typical DNN accelerators [12]"
    - "data-intensive workloads, like DNNs [32]"
    - "SRAM-based CIM supports flexible data read and write updates on CIM memory [6]"
    - list items and claims
  - With a single "like X" or "typical X" cue, authors give one representative.
  - *Confidence:* low-medium. A minimum of 2 would add one work in such spots: harmless, but not what authors do.
- **C6. Rev2 "a category member with fewer than 50 citations is written only when the paper cites it elsewhere too".**
  - *What my papers do:* the filter lets through Poly-Schedule (13 cites; cited in I, B and E) and Vandevoort 2021 (20 cites; cited in I, D and related work). It correctly blocks CIM-MLC's 5 self-citations of 4-17 cites, which appear once each.
  - It also blocks two choices the authors made:
    - "the LUT-based approach has been explored on GPUs [30, 27]": [27] has 7 cites, is cited only there, and belongs to the category the paper competes in.
    - AdaParse's one-work-per-item dataset examples (0-44 cites, cited once each).
  - *Gap:* in the paper's own competing category, every known member is cited, however little cited.
  - *Confidence:* medium: the rule fits most cases and errs on the safe side.
- **C7. "Household names ... file formats ... unless the paper builds on, measures or makes a claim about them".**
  - *What my papers do:* AdaParse is entirely about PDF, builds on it and makes claims about it ("the PDF is layout-driven"), yet cites no PDF specification anywhere. Unicode and CPUs/GPUs/NPUs are bare too.
  - *Implication:* the "unless" clause would add a citation authors don't give.
  - *Confidence:* low (1 case).
- **C8. Rev2 "a group phrase together with the technique it uses is one spot, on the technique".**
  - *What my papers do:* the bracket goes on the group and holds the peer systems that use the technique, never the technique's origin (6 own_area_users labels):
    - "some of them [2, 4, 22] support the pipeline inter-network layers"
    - "numerous LLM-on-Edge systems and implementations are actively employing low-bit techniques [5, 2]"
    - "dequantization-based kernels in [8, 7]"
  - Where the systems are named, the technique word stays bare: "TC-CIM [17] and Polyhedral-based [22] harness polyhedral models".
  - *Proposed fix:* the spot's works should be the systems doing it, from the paper's own pool, not the technique's origin.
  - *Confidence:* medium.
- **C9. "technique: one work, its origin" for named protocols.**
  - *What my papers do:* "RC, SI, and serializable snapshot isolation (SSI) [Fekete et al. (2005), Ports and Grittner (2012)]" uses a precursor plus a well-known implementation. The origin (Cahill 2008) appears only in D, for "dangerous structures".
  - Two more non-origin choices: BLEU in D gets a review (Reiter 2018) because that sentence is a claim; "Convolution-Relu [1]" gets Agarap 2018.
  - *Confidence:* low. The tool's origin choice is defensible, and `origin_check` would rightly reject Agarap for ReLU.
- **C10. Missing case: a course-level technique applied to the paper's own problem is cited with the closest prior work that applies it.**
  - *What my papers do:* "A promising method to implement bit-wise calculation is by table lookups [30]" cites LUT-GEMM 2023, not a lookup-table origin. The analogous SRAM [26] case is a self-citation.
  - *What the rules do:* treat this as a bare course term (Step 2) or an origin slot (Step 3).
  - *Confidence:* low (1 clean case). Possibly a "prior_work" slot ("a promising method ... is X" = earlier work proposing X for this problem).
- **C11. "For a broad concept a textbook, survey or well-known system may stand".**
  - *What my papers do:* surveys are used (7 labels: DNNs, DL-compiler practices ×3, 3 claims) and well-known systems are used ("graph-level optimization ... [9]" = TVM). No term in the 4 papers gets a textbook (0 of 67).
  - *Implication:* when searching for a broad concept, prefer a survey over a textbook.
  - *Confidence:* low-medium.
- **C12. "Within a paragraph a work is cited once unless a later sentence takes a new claim from it".**
  - *What my papers do:* CIM-MLC repeats TVM [9] in adjacent sentences D47.3-D47.4 and ISAAC [39] in B1.5-B1.6.
  - *Implication:* an author habit, not one to copy; the rule should stay.
  - *Confidence:* low relevance.

### Rules my papers confirm

- **A general sentence whose examples follow gets no citation; the examples carry it.** 11 forward cases, for example:
  - "computing-in-memory (CIM) has garnered significant attention ..." → 7 designs in I1.4
  - "A new trend ... is the adoption of Lookup Table (LUT)-based methods." → DeepGEMM, MADDNESS, LUT-NN
  - "Weight quantization emerges as a key technique" → [18, 21, 26] in the next sentence
  - "read committed (RC), snapshot isolation (SI), and serializable snapshot isolation (SSI)" → definitions credited at D47.2
- **A textbook explanation gets no citation.**
  - 25 of 28 explaining or defining sentences leave the term bare, including all 18 definitions in the database-theory paper.
  - The rule's scope could widen from "taught in a standard course" to "any explanation or definition", since field-level explanations (prefill/decode, computation graph, dequantization) are bare too.
- **Named techniques with an origin get exactly that origin, one work.**
  - Eponyms and named metrics or algorithms, 4 of 4: Levenshtein, BLEU, ROUGE, AdaBoost.
  - Formal notions in the theory paper, 7 of 7, each credited where its formal version is taken: "recall the concept of dangerous structures from [Cahill et al. (2008)]".
- **Trend and adoption sentences cite instances; generic openers cite nothing.**
  - "A variety of CIM-based architectures emerge ... [4, 6, 11, 13, 18, 39, 42]"
  - "Beyond 4-bit, 3-bit, 2-bit and even 1-bit models are emerging [19, 36, 34, 14]"
  - "LLMs are increasingly being released with a 4-bit version [33, 37]"
  - Bare openers: T-MAC B1.1 "The advent of Large Language Models (LLMs) has revolutionized the field of natural language processing ..." and B1.2.
- **A practice cites the systems that do it.**
  - "some of them [2, 4, 22] support ..."
  - "closing partial rows of one crossbar [27, 47]"
  - "in the traditional scheduling [39]"
- **A list of applications, domains or document types gets one spot per item, and in practice 1 work per item** (5 of 6 items; within rev2's cap of 2 per item):
  - "license plate or business card recognition [Bulan et al. (2017), Saiga et al. (1993)]"
  - "hidden information or malware [..., ...]"
- **A precedent cites exactly the works followed, taken from the paper's pool.**
  - "The approach of [Vandevoort et al. (2021), (2022), (2023b)] that we follow"
  - "consistent with the common assumption [Fekete (2005), Bernardi and Gotsman (2016)]"
- **A work is cited again only where the sentence takes something from it.**
  - robustness is re-cited with the same 3 works where the formal definition is given (D66.1)
  - BLEU gets a new work for a new claim (D10.3)
  - ROUGE's bare re-mention (D10.2)
- **A category is cited again at its first appearance in each section.** All 5 categories cited at first mention are cited again in the next section that names them (I→B or B→D), with mostly the same works. A later verdict that points back is bare, as the back-pointer rule says: "Existing CIM compilation works have poor generality ..." (D1.2).
- **A category's members: well-cited first, taken from the paper's own pool.**
  - In established categories the most-cited members are chosen: ISAAC 974, PipeLayer 981, PRIME 895, TVM 3159.
  - The share of bracket works cited elsewhere in the paper is 40 of 60 (CIM-MLC), 11 of 16 (T-MAC) and 15 of 21 (robustness); AdaParse is the exception at 2 of 21.
- **Captions carry no term citations.** The BNF caption (CIM-MLC) and the failure-mode caption listing SMILES (AdaParse) are bare, consistent with "only names shown" in captions.
