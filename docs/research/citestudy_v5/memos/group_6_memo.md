# Group 6 memo: Task SELECT (third wave)

Papers, each read whole: JaxPP (2412.14374, MLSys 2025), WRF/FSBM on GPUs with Codee
(2409.07232, SC 2024), RapidStore (2507.00839, VLDB 2025), quantum middle layer
(2510.07079, SC 2025), ExeGPT (2404.07947, ASPLOS 2024).

## What the labels cover, and two data problems

- 40 cited I/B sentences, 58 citation brackets, 58 labels (one per bracket; checked by
  script). Per paper: JaxPP 18, WRF 7, RapidStore 14, quantum 18, ExeGPT 1.
- **JaxPP's pack has empty brackets `[]` and no reference list.** Its 18 labels give
  only the place and the spot. `n`, years and `elsewhere` are null. `principle` is
  ORIGIN for the 7 brackets that sit right after a system name (inferred from the
  sentence) and null for the rest. All counts of works below leave JaxPP out:
  **40 brackets, 54 work slots, from 4 papers.**
- **ExeGPT's background is in a section titled "Background and Related Work", tagged
  `related`, so it has no ids.** Only one I/B sentence carries a citation (I3.1, ORCA).
  Its section 2 has the most useful technique and category brackets of all five
  papers, so I give it below as unlabelled supplementary evidence (marked "S").
- Only 22 of the 54 works are in the index (median 101 citations today). Many HPC,
  quantum and SIGMOD/OSDI works are "not in the index", so the counts of little-cited
  works are lower bounds.

Spot counts (all 58 brackets): name 33, technique 7, claim 6, prior_work 5, list_item 3,
category 2, precedent 1, other 1. With works known (40): name 26, technique 4, claim 3,
list_item 3, category 1, prior_work 1, precedent 1, other 1.
Principle (40): ORIGIN 23, CLOSEST 5, LANDMARK 4, SOURCE 2, OWN_POOL 2, MIXED 1, NEWEST 1,
SELF 1, SURVEY 1.

## 1. How authors choose the works, by spot

**name (26 known; 33 in all).** The bracket holds one work in 25 of 26. The one exception
is FSBM [2, 3]: the original model paper (Khain et al. 2004) plus the paper on the WRF
version the authors port (Shpund et al. 2019). In 22 of 26 the work is the thing's own
paper or official document (ORIGIN). The variants are the interesting part:
- No paper exists, so an official page is cited: Codee (twice), NERSC, Perlmutter.
  All 4 are in the SC/HPC paper WRF. "Codee[4] is a new static code analysis tool"
  (I4.2); "NERSC[5] supercomputer Perlmutter[6]" (I5.1).
- The description of the current version is cited, not the first paper: WRF v4.3
  technical note (2021), ADIOS 2 (2020, "ADIOS for I/O [Godoy et al. (2020)]"), and the
  updated BLAS standard (2002), which is also the only bracket for "BLAS and LAPACK".
  3 cases.
- No canonical paper exists, so a developer or third-party paper stands in: Qiskit gets
  the backend-specifications paper (McKay 2018) and Cirq gets the qsim+Cirq simulation
  paper. D-Wave Ocean gets a third-party "C to D-Wave" compilation framework (HPEC
  2019). 3 cases, all in the quantum paper, where the authors preferred any paper to a
  web page.
- A canonical book: MPI is cited with *Using MPI* (Gropp et al. 1999), not the standard.
- A recent paper about the thing: PETSc is cited with "Toward performance-portable
  PETSc for GPU-based exascale systems" (2021, 89 citations), not the manual.

Named things re-cited in a new section: Sortledton (I1.3, then B5.2 in section 2 and
B7.2 in section 3), FFTW (I3.5, then B2.1), GSPMD (I3.1, then B2.2). Not re-cited:
Teseo in section 4 (B32.2), Qiskit in section 2 (B3.1), PETSc in the design. Within one
section, Codee is re-cited one paragraph later when it turns from a mention into the
tool used (I4.2 to I5.3).

**technique (4 known, 3 unknown in JaxPP).** ART [Leis 2013]: the origin, for a data
structure the design builds on. "The adaptive radix tree (ART) [Leis et al. (2013)] is a
high-performance data structure…" (B3.2). QFT [Nielsen and Chuang 2001]: the standard
textbook. QEC [Wong 2022]: an introductory textbook. Teleportation for distributed
quantum computing [Cardama 2026, NetQIR]: a recent niche paper on the paper's own topic,
not the 1993 origin. So: 1 origin, 2 textbooks, 1 closest recent paper. The textbook and
closest choices all come from the quantum paper, whose concepts belong to another field
(physics) as seen from HPC.
S (ExeGPT section 2) has 10 technique brackets, 7 of them origins:
- Transformer encoder/decoder [44, Vaswani]; decoder-only [25, GPT-1]; tensor
  parallelism [34, Megatron-LM 2019]; polyblock algorithm [42]; Bayesian optimization
  [20, Močkus 1975].
- Pipeline parallelism [14, 16, 17, 21]: GPipe and PipeDream (origins/landmarks) plus
  Chimera and TeraPipe (variants), n=4.
- Credited to the system that proposed the technique: "fairseq [24] proposed
  incremental decoding techniques that memoize the keys and values"; "vLLM [15] proposed
  PagedAttention".
- Branch-and-bound [43] is cited with a paper that applies it to monotonic
  optimization, not with its origin: the closest application.

**category (1 known in I/B).** "these methods adopt concurrency control mechanisms
designed for relational database management systems (RDBMS) in the graph context
[Larson et al. (2011), Neumann et al. (2015)]" (I2.1): the two best-known main-memory
MVCC papers (LANDMARK), 10 and 14 years old. MVCC, named in the next sentence, stays bare.
S (other sections), in each case a mix of landmarks and works close to the paper:
- "garbage collection (GC) approaches in existing works [Silo, Hekaton, LiveGraph,
  Cicada]" (RapidStore design, n=4): the main-memory DB landmarks plus one baseline.
- ExeGPT "model compression techniques [4, 10, 11, 35, 46, 48, 49, 51, 45]" (n=9, more
  than 7): 2019-2022, 82 to 3589 citations.
- ExeGPT "kernel acceleration techniques [23, 19, 9]" (n=3): FasterTransformer docs,
  sparse tensor cores, FlashAttention.

**list_item (3).** "applications such as social networks [Gupta 2014, Song 2019, Sharma
2016], transaction networks [Qiu 2018], and transportation networks [Rathore 2015]"
(I1.1). Each item gets its own bracket, with application papers that run real-time
analysis on dynamic graphs in that domain (CLOSEST to the paper's problem), 3 of 5 from
VLDB. They are not landmarks of the domain (77, 101, 223 citations; one little-known
SITIS paper). The first item gets 3 works, the others 1 each.

**claim (3 known, 3 unknown in JaxPP).**
- "enabling real-time online graph data processing [Sahu et al. (2017)]" (I1.2): a user
  survey of graph-processing practice (SOURCE).
- "Previous studies [5 works] have shown that using integer vertex IDs within this
  range offers significant computational and storage advantages" (B1.7): five works
  that *use* dense IDs in their systems (PowerGraph, EmptyHeaded, SIMD set
  intersection, a bitmap-compression study, HERO 2024). They show the claim in their
  body; none states it in its abstract.
- "similar to typical FFT algorithm [Markidis (2024)]" (B3.4): a probable
  self-citation for a textbook fact.

**prior_work / precedent (1 + 1 known, 4 unknown in JaxPP).** Both brackets are the
paper's own pool. "existing works [LiveGraph, LLAMA, Teseo, Sortledton, Aspen] either
require vertex IDs to fall within [0,|V|)…" (B1.8) and "consistent with prior works
[Sortledton, LiveGraph, Teseo]" (B2.5): 7 of 8 work slots are evaluation baselines.

**other (1).** A figure credit in a caption: "Diagram from [7]" (WRF I7.2, lecture slides
by the WRF developers). The design has another: "Image from [15]".

## 2. Category examples: most cited, newest or closest? Little-cited works?

- For an established neighbouring technique family (main-memory MVCC, main-memory GC),
  authors take the landmarks of that family: Larson 2011, HyPer 2015, Silo, Hekaton,
  Cicada. For the paper's own family they take its own pool (dynamic graph systems,
  B1.8). For application domains they take application papers close to the paper's
  problem, not the domain's best-known works (I1.1).
- A large family in a background survey sentence (ExeGPT model compression, S) gets
  well-cited works first. It still includes three works with 82, 115 and 123 citations.
- Little-cited works (under 50 today) in I/B brackets: **1 of 22 works in the index**
  (HERO, 2024, 9 citations, one of 5 works in a claim bracket, one year old when cited).
  Elsewhere in the papers, little-cited works appear only as:
  - the paper's own technical report (5);
  - new direct competitors in the evaluation (Spruce 31, LSMGraph 34, both 2024);
  - a dataset (SciXGen 37);
  - narrow categories in related work ("continuous graph algorithms [Li 2020: 13,
    Zhang 2022: not in index]");
  - a review that stands for a named IR ("QIR … [Cardama et al. (2025)]", 16);
  - a brand-new related system (CQ, 2025, 0).

## 3. Claims and facts: papers or documents? Abstract or body?

- Of the 3 known claim brackets, 1 is a study that states practice (the VLDB user
  survey), 1 is a group of systems that show the practice in their body (B1.7), and 1
  is a self-citation. None is a page or a report.
- Documents (pages, reports, slides) appear only in WRF: product, institution and
  machine pages for names (4), a technical note for the model (1), and lecture slides
  for a reproduced figure (1). ExeGPT (S) cites FasterTransformer as "NVIDIA.
  Fastertransformer, 2021". The other three papers cite only papers and books.
- Numeric facts in the introduction go uncited in these papers: "generating a single
  token in LLMs can require hundreds of billions of FLOPs" and "LLMs can have hundreds
  of billions of parameters" (ExeGPT I1.2, I2.2). The same goes for a claim the
  authors mark as well known: "It is well-known that scaling high-bandwidth links to
  larger device meshes quickly becomes infeasible" (JaxPP I4.3).
- Claims in evaluation (S) are sourced from papers that show them in the body: "some
  tasks are known to work well with small LLMs while others require larger ones [5, 8,
  26, 28]" cites the GPT-3, PaLM, GPT-2 and T5 papers. "with any minor differences
  resulting in the same amount of computation [33]" cites the GLU-variants paper.

## 4. How often are a bracket's works cited elsewhere in the paper?

21 of 54 work slots (39%). By spot:

| spot | slots cited elsewhere |
| --- | --- |
| name | 14 / 27 |
| prior_work | 4 / 5 |
| precedent | 3 / 3 |
| list_item | 0 / 5 |
| claim | 0 / 7 |
| category | 0 / 2 |
| technique | 0 / 4 |
| other | 0 / 1 |

A tool can pick the works for "existing works" and "following prior work" from the
paper's own other citations (7 of 8 slots, all evaluation baselines). The same holds for
a name when the name's paper is cited elsewhere. It cannot for claims, categories,
domain items or techniques (0 of 18 slots): those works appear nowhere else in the
paper and have to be searched for.

## 5. Recency by spot

Age is the paper's year minus the work's year.
- **name:** the thing's own paper, 0 to 27 years old. Pages carry the access year
  (age 0). Libraries from the 1990s are cited with their original paper (FFTW 1998) or
  their canonical book (MPI 1999) unless a newer version exists (ADIOS 2, WRF 4.3).
- **list_item:** 6-11 years. **category:** 10-14 (landmarks). **claim:** 1-13.
  **prior_work:** 3-10. **precedent:** 3-6. **technique:** textbooks 24 and 3 years,
  origin 12, a 2026 forthcoming paper.
- **"recent" in the sentence:** "several systems have been proposed recently such as
  Sortledton [2022], Teseo [2021], and LiveGraph [2019]" (a 2025 paper: 3-6 years) and
  "Recently, vLLM [15] proposed PagedAttention" (S: 1 year). "Recent" means within
  about 6 years. The works are still the area's main systems (the paper's baselines),
  not the newest ones available: the newer Spruce and LSMGraph (2024) appear only in
  the evaluation.

## Uncited first mentions a tool would get wrong

- **ExeGPT's introduction has one cited sentence out of about 40.** FasterTransformer
  (I5.6), T5, OPT and GPT-3 (I10.2) and branch-and-bound (I9.4) are named bare there and
  cited at their first mention in section 2, the design and the evaluation. So in a
  contributions/overview paragraph, a named system can stay bare when a later section
  cites it.
- **RapidStore:**
  - The MV2PL protocol is never cited ("the classical MV2PL protocol", B27.4; also I4.5
    and B5.5).
  - CSR (I1.4), copy-on-write, PageRank, breadth-first search, triangle counting and
    the radix tree are bare.
  - MVCC is bare because the category bracket just before it covers it.
  - Teseo is bare in section 4.
- **Quantum paper:**
  - Bare: the DFT next to a cited QFT; the Shor algorithm, the Ising Hamiltonian and
    Max-Cut (design and implementation); "measurement-in-the-middle and dynamic
    feedback".
  - QAOA is cited only in the implementation, and with a textbook (Hidary 2021).
  - QIR, a named IR, is cited with a review in related work, not with its spec.
- **JaxPP:**
  - SPMD and MPMD are defined in the text and stay bare. NVSwitch and ICI are bare.
  - The conclusion cites MLIR [].
  - A named testbed cluster is cited ("NVIDIA EOS cluster []"), as is WRF's Perlmutter;
    generic GPUs (H100, A100) are not.
- **WRF:** OpenMP, MPI, finite differences and the 3D Euler equations are bare.

## The five rules I am most confident of

1. **A name gets one work, the thing's own paper or official document.** n=1 in 25 of 26
   name brackets. The work is the introducing paper/page in 22 of 26. The rest are the
   current version's description (3), a canonical book (1) or a stand-in paper when no
   paper exists (3); these overlap with the 22.
2. **"Existing works" and "following prior works" are the paper's own compared systems.**
   7 of 8 work slots are evaluation baselines (B1.8: 4/5, B2.5: 3/3).
3. **Claims, category examples, domain items and techniques bring works found nowhere
   else in the paper.** 0 of 18 slots are cited in another section, so the pool cannot
   supply them.
4. **Each item of a list of named things or application domains gets its own bracket.**
   9 cited I/B sentences name 2 or more systems, libraries, places or domains, and 23 of
   their 24 items get their own bracket. The only shared bracket is "BLAS and LAPACK",
   which takes one work. The sentences: RapidStore I1.1, I1.3; quantum I1.3, I1.4,
   I1.6, I3.5; JaxPP I6.2, B2.2; WRF I5.1. The one sentence pairing two technique
   names, "data parallelism and tensor parallelism to minimize latency []" (JaxPP
   I3.4), has a single bracket at its end.
5. **Little-cited works are almost never chosen in I/B.** 1 of 22 works in the index is
   under 50 citations, and that one is a one-year-old paper inside a 5-work claim
   bracket. Elsewhere, under-50 works are the paper's own report, 2024 competitors,
   datasets or narrow related-work items.

## Part C: comparison with the current rules (revision 2)

Counts are from the 4 papers with reference lists unless JaxPP is named. "S" is
unlabelled evidence from sections other than I/B.

### Rules my papers contradict, or cases the rules miss

- **Rule: "technique" means one work, its origin; examples of a technique include
  "copy-on-write snapshots", and of a category "lock contention".** RapidStore, a
  database paper, leaves its field's course-level concurrency concepts bare in every
  section:
  - copy-on-write: 3 mentions (B28.1, B30.3, B30.4), plus "Aspen applies copy-on-write"
    in the evaluation;
  - lock contention: I3.2, B9.5, B9.8;
  - "the classical MV2PL protocol" (B27.4; also I4.5, B5.5);
  - MVCC (I2.2), bare because the category bracket in the sentence before covers it;
  - CSR (I1.4), PageRank, BFS, triangle counting, radix tree.

  It cites only the named, non-course data structure it builds on (ART). The rule's two
  examples are exactly what this paper treats as common knowledge. Suggested change:
  drop those examples, and let a term taught in a DB/OS course (copy-on-write, 2PL/MV2PL,
  MVCC, lock contention, CSR) stay bare unless the paper builds on a specific variant.
  Sure: medium-high (one paper, 10+ instances, no counter-case in my set).
- **Rule: "a category: up to 3 outside the introduction and related work"; "2 per list
  item everywhere".**
  - RapidStore design: "garbage collection (GC) approaches in existing works [4 works]".
  - ExeGPT's background-and-related section: "model compression techniques [9 works]",
    more than the cap of 7.
  - RapidStore I1.1: the first domain item, "social networks", gets 3 works.

  So the caps are about one work too tight. The 9-work case is better left capped at 7.
  Sure: low-medium (3 cases).
- **Rule: related work "positioning sentences are bare".** ExeGPT S: "While various
  approaches exist, including model compression techniques [9] and kernel acceleration
  techniques [3], we primarily focus on resource scheduling". The categories set aside
  get examples, and none of these 12 works is discussed again. Topic sentences are
  mixed:
  - WRF cites the works the paragraph then describes ("Previous efforts … include [8],
    [9], and [10]"), as the rule says.
  - JaxPP cites "There are numerous works to facilitate scaling the training of large
    models []".
  - The quantum paper leaves both of its group-worded topic sentences bare (the next
    sentences name XACC, QCOR, etc.).

  Suggested change: a category named in a positioning sentence ("while X and Y exist, we
  focus on Z") gets examples. Sure: medium on the positioning case (1 clear case), low
  on topic sentences (2 vs 2).
- **Rule: "name" means one work, the one that introduced it or its official page.**
  Confirmed for n (25 of 26), but the rule misses which document authors take when there
  are several:
  - the description of the current version, not the first paper: WRF v4.3 note 2021,
    ADIOS 2 (2020), the updated BLAS standard (2002);
  - a canonical book for a standard: MPI, *Using MPI*;
  - the original paper plus the version actually used, n=2: FSBM [Khain 2004, Shpund
    2019];
  - when no paper exists, the quantum paper takes a developer or third-party paper
    (Qiskit, Cirq, D-Wave Ocean). `origin_check` would rightly refuse the Cirq and Ocean
    stand-ins.

  Suggested change: prefer the paper or document of the version the paper uses or of
  the current version, and allow the canonical book of a standard. Sure: medium (5
  cases).
- **Missed case: a named supercomputer, cluster or facility the paper runs on is cited**
  with its official page: "NERSC[5] supercomputer Perlmutter[6]" (WRF I5.1) and "NVIDIA
  EOS cluster []" (JaxPP evaluation). Generic GPUs and nodes (H100, A100, A40, DGX) stay
  bare. The household rule lists "the testbed's … instances", which a tool may read as
  covering a named machine. Suggested change: a named machine, cluster or computing
  centre gets its official page; hardware models stay bare. Sure: medium-high (3
  brackets, 2 papers, no counter-case).
- **Missed case: a figure credit in a caption.** "Diagram from [7]" (WRF I7.2), "Image
  from [15]" (WRF design). The caption rule allows only names. A reproduced figure must
  name its source, which usually only the author knows. Suggested change: when a
  caption says "from" or "adapted from", list a source slot for the author rather than
  write one. Sure: high that the case exists (2 in 1 paper); the right handling is the
  report.
- **Rule: "a list of applications, domains … one spot per item", whose works are
  "instances".** Confirmed for the count (RapidStore I1.1: 3 items, 3 brackets). But
  the works are application papers that tie the domain to the paper's own topic: real-time
  analysis on dynamic graphs at Twitter, Alibaba transaction cycles, transport IoT. They
  have 77-223 citations, are mostly from VLDB, and none is cited elsewhere. They are not
  the domain's best-known works. Suggested change: search for the item together with the
  paper's topic ("social network" + "dynamic graph"), and rank well-cited works among
  those. Counter-case: ExeGPT S, "LLMs are increasingly used in various NLP tasks, such
  as language translation, text summarization, and more", leaves its domain list bare.
  Sure: medium.
- **Rule: "claim" means 1-3 works whose finding states it, and the judge's quote must
  say it.** "Previous studies [5 works] have shown that using integer vertex IDs within
  this range offers significant computational and storage advantages" (RapidStore B1.7)
  cites 5 systems that *use* dense IDs in their body (PowerGraph, EmptyHeaded, …). None
  states the advantage in its abstract. This is a prior_work/claim hybrid, and the
  "quote says what it claims" test would reject all 5. Sure: low-medium (1 case, but a
  common phrasing). Suggested change: treat "previous studies have shown that X" as a
  prior_work slot (up to 5) whose works must exhibit X, not state it.
- **Rule: household names stay bare "unless the paper builds on it".** WRF builds on
  OpenMP offloading (it is in the title) and leaves OpenMP and MPI bare. The quantum
  paper cites MPI [Gropp] because it makes a claim about it ("replaced all other
  initial efforts"), which fits the rule. JaxPP leaves "e.g. NVSwitch for GPUs and ICI
  for TPUs" bare inside a claim about them. So authors leave even built-on household
  programming models bare, and hardware given as e.g. examples too. Sure: low (2 cases).
- **Rule: "Do not add a slot for the general phrase that introduces such a list when the
  items get their own".** JaxPP I3.4: "various intra-operator parallelism strategies []
  such as data parallelism and tensor parallelism to minimize latency []". The family
  term gets its own bracket and the two examples share one. Sure: low (1 case, works
  unknown).
- **Rule: "technique" gets one work.** For the paper's own core technique family
  authors give several: ExeGPT S "pipeline parallelism [14, 16, 17, 21]" is GPipe and
  PipeDream (origins) plus Chimera and TeraPipe (variants). Branch-and-bound is cited
  with its application to monotonic optimization [Tuy 2006], not its origin.
  Teleportation is cited with a 2026 paper on IRs for distributed quantum computing,
  the work closest to the paper's topic. Sure: low-medium (3 cases).
- **Rule: a name is cited at its first mention in the paper.** ExeGPT's introduction
  names FasterTransformer, T5, OPT, GPT-3 and branch-and-bound bare. It cites them at
  their first mention in later sections; ORCA is its only cited introduction sentence.
  I would keep the rule: a reviewer would ask, and ExeGPT is the outlier among my five.
  Sure the rule is right: medium.
- **Rule: never a citation in the conclusion.** JaxPP cites MLIR [] in its future-work
  sentence, MLIR's only mention in the paper. 1 case; I would keep the rule.

### Rules my papers confirm

- **A name gets one work** (25 of 26 name brackets). A list of names gets one bracket per
  name: 23 of 24 items in 9 sentences, the only shared bracket being "BLAS and LAPACK".
- **prior_work and precedent take the works the paper discusses elsewhere**: 7 of 8 work
  slots are the evaluation baselines (B1.8, B2.5). Up to 5 holds (n = 5 and 3).
- **Claims, categories, domain items and techniques need a search**: 0 of 18 of their work
  slots are cited elsewhere in the paper. Search results "only when there are none" is
  right for those spots.
- **A technique is cited where the paragraph first names it, and the explanation after it
  stays bare.** ART at B3.2, then 9 bare sentences on radix trees, node types, path
  compression and lazy expansion. ExeGPT's attention paragraph (S) is bare.
- **For a broad concept a textbook may stand**: QFT [Nielsen and Chuang], QEC [Wong],
  QAOA [Hidary] (implementation), MPI [*Using MPI*].
- **A work is re-cited at the first mention of the name in a further section**: 8 cases
  against 3 bare re-mentions.
  - Re-cited: Sortledton (twice), FFTW, GSPMD, and in other sections ORCA, MPI, ADIOS2
    and Codee.
  - Bare: Teseo, Qiskit, PETSc.

  Within a paragraph a work is cited once: the Sortledton and ART paragraphs.
- **Compared systems in result sentences are only named.** ExeGPT evaluation ("FT's
  performance is higher than those of DSI, vLLM, and ORCA"), JaxPP evaluation (NeMo,
  FSDP), RapidStore motivation results ("Sortedlton is approximately 3.26x slower than
  CSR"): all bare.
- **A general sentence whose instances follow stays bare.** Quantum I1.2, "several
  programming frameworks have rapidly emerged", is followed by the named frameworks,
  each cited.
- **A named object of "unlike" is a name slot**: "Unlike other systems such as Megatron []
  and DeepSpeed []" (JaxPP I6.2).
- **Category members: well-cited works first, little-cited ones rarely.** 1 of 22 works in
  the index under 50 in I/B, and that one is in a claim bracket. The rule "a member under
  50 citations is written only when the paper cites it elsewhere" fits: the paper's
  2024 competitors (Spruce 31, LSMGraph 34) are cited elsewhere and would pass. The
  under-50 works it would block (Li 2020 with 13 citations, for "continuous graph
  algorithms" in related work) are weak choices anyway.
- **Numbers whose source only the author knows are left for the author**: ExeGPT's
  "hundreds of billions of FLOPs" and "hundreds of billions of parameters" are bare in
  the paper itself.
