# Group 8 memo: where citations go (4 papers)

Papers: DRust (OSDI 24, `2406.02803`), PhoenixOS/PhOS (SOSP 25, `2405.12079`), Silhouette
(FAST 25, `pdf66567`), VeriSMo (OSDI 24, `pdf397886`). In VeriSMo the background sections
(2.1, 2.2) carry `I6`-`I9` ids; Silhouette has no separate background (it is merged into
related work and shown only as context).

Label counts (Part A, 356 sentences):

| paper | I sentences | I cited | citation slots in I | B sentences | B cited | slots in B |
|---|---|---|---|---|---|---|
| DRust | 69 | 8 | 45 | 61 | 4 | 13 |
| PhOS | 62 | 21 | 44 | 35 | 11 | 24 |
| Silhouette | 45 | 6 | 36 | 0 | 0 | 0 |
| VeriSMo | 84 (incl. 32 background) | 11 | 18 | 0 | 0 | 0 |

Cited share by role (all 356): WORLD 16 of 21, PRIOR 15 of 18, FIELD 3 of 9, TECH 9 of 101,
OWN_IDEA 6 of 74, OWN_CLAIM 4 of 26, OWN_OBS 4 of 22, PROBLEM 2 of 28, VERDICT 1 of 8,
DEF 1 of 8, EXAMPLE 0 of 16, ROADMAP 0 of 3, OTHER 0 of 22.
Reasons when uncited: OWN 160, COMMON 92, GENERIC 18, COVERED 13, FORWARD 8, MISSING 4
(DRust I6.4, I15.3, B1.3; VeriSMo I1.1; plus VeriSMo I2.4 which I marked FORWARD but
expected=yes).

---

## 1. Which sentences carry citations, and which do not?

Decision procedure, applied in this order (first match wins):

1. **Section filter.** Abstract and conclusion: never (0 citations in 4 abstracts and the 1
   conclusion shown). Paragraph labels ("State of the art.", "Insights.", "Results.",
   "Contributions."), roadmaps, contribution bullets, artifact URLs: never
   (all 4 papers; e.g. DRust I15.5, PhOS I17.1, Silhouette I3.23).

2. **A named external thing appears for the first time in this paper (or first time in
   this section, see 7):** a system, tool, library, language, product, hardware
   architecture, API family, benchmark, named concept or logic. Cite at the name, one
   work. This applies even inside OWN_IDEA / OWN_CLAIM sentences.
   - DRust I6.3 "aligns seamlessly with ownership types, ... programming languages like
     Rust [75]"; DRust I11.1 "based on the idea of partitioned global address space [21]".
   - PhOS I8.3 "(e.g., CUDA [(50)])", I9.1 "provided by the vendors like cuBLAS [(53)]".
   - VeriSMo I4.4 "verified using Verus [22]"; I5.2 "Linear Logic [13] and Separation
     Logic [36]".
   - Seen in 4 of 4 papers. Exceptions (names left uncited): very common tools and
     languages that the field treats as infrastructure: LLVM (Silhouette I3.10), PyTorch
     (PhOS I2.5), Rust in VeriSMo (never cited), RDMA (DRust I3.5), API function names
     (cudaMemcpy, PhOS B2.3), model names (Llama2-13B, PhOS B7.4), Floyd-Hoare reasoning
     (VeriSMo I4.10). Unsure where the line is; a tool could treat "language/compiler/
     framework that every reader uses daily" as COMMON.
   - Counter-case: a name met first in an example before its formal introduction is
     not cited there; the cite comes at the formal mention (Silhouette I3.14 "NOVA inode's
     log tail" uncited, cited at I3.20 "NOVA-fortis [46]"). VeriSMo I2.4 names AMD SVSM
     uncited and cites it in I2.5/I2.8 (I count that as a lapse).

3. **A claim or fact about the world (WORLD), industry practice, adoption, need, or a
   cause/effect stated as true of the field:** cite 1-4 works that show it. 16 of 21 WORLD
   sentences are cited.
   - PhOS I1.5 "Cloud providers implement periodic checkpointing to provide fault
     tolerance against failures [(64), (74)]."
   - PhOS I2.3 "Since these jobs operate as black boxes to the providers [(56)], migration
     can only be performed at the OS level."
   - PhOS I7.4 "GPUs lack the necessary hardware support [(27)] and bypass the OS ...";
     VeriSMo I9.4 "'unsafe' blocks, which can cause bugs and memory safety issues [28]".
   - Uncited WORLD claims are history or folklore ("The initial enthusiasm for DSM was
     tempered by ... low network speeds", DRust I2.1), hardware specs ("a typical 32 GBps
     PCIe 4.0 CPU-GPU link", PhOS B7.5), or latency truisms (DRust I3.5).

4. **A sentence about a category of prior work or technology ("several new DSM systems",
   "various efforts ... PM indices", "OS researchers have investigated X for decades",
   "recent advances in hardware and networking"):** cite a list of representative works,
   usually 4-23. Seen in 4 of 4 papers.
   - DRust I2.3 "Several new DSM systems [14, 60, 81, 88, 45, 77] were proposed ...".
   - Silhouette I1.2 "PM indices [5-7, 17, ... 48] and PM file systems [3, 21, ... 47]".
   - PhOS B5.2 "OS researchers have investigated concurrent CPU checkpointing and
     restoration for decades [(74), (67), (14), (73), (20), (70)]".

5. **A statement of what a specific earlier work did (PRIOR, named or "a recent study"):**
   cite it. 15 of 18 PRIOR sentences cited; the 3 uncited are topic sentences whose next
   sentence carries the citation (DRust I4.1, Silhouette I2.5) and VeriSMo I2.4.
   - VeriSMo I7.20 "a recent research [38] demonstrates that #VC interrupts can leak ...".
   - Silhouette I2.6 "Yat [27], a seminal exhaustive testing tool, injects failures ...".

6. **A technique the paper borrows or a practice it follows ("inspired by", "similar to",
   "following", "as suggested by previous research", "in accordance with common
   practices"):** cite the works the technique comes from, even in design and
   evaluation sentences. 4 of 4 papers; about 15 such sentences in the shown text.
   - VeriSMo I5.1 "we adopt permission-based reasoning, as suggested by previous research
     [8, 22, 31, 37]".
   - DRust design "a pointer-coloring technique, inspired by the designs of many
     concurrent garbage collectors [1, 52]"; DRust eval "in accordance with common
     practices [69, 72]".
   - PhOS eval "Following existing works [(72), (28)], we compare ... with the following
     metrics"; "Unlike previous work [(76), (6)], PhOS achieves so transparently."

7. **Otherwise do not cite.** What looks citable but is not:
   - **Own content** (160 sentences): insight, design, results, own measurement, own
     challenges, verdicts on prior work. Verdicts are uncited even right after the
     cited system (DRust I2.4, I4.3, I6.2; Silhouette I2.7, I2.10). 1 exception: PhOS I5.2
     "Existing systems like NVIDIA cuda-checkpoint [(64), (57)] cannot perform ..." where
     the verdict sentence is also the first naming of the systems.
   - **Textbook exposition of a well-known technology** (TECH: 9 of 101 cited). Whole
     paragraphs explaining Rust ownership (DRust B2.4-B5.3, 15 sentences, 0 cites),
     AMD SEV-SNP mechanisms (VeriSMo I6.1-I8.6, 30 sentences, 1 cite), or GPU basics
     (PhOS B1.1, B1.3) carry no citation. A TECH sentence is cited only when it names a
     specific vendor artifact in an e.g. (SASS, CUcontext, CUDA), credits a mechanism to
     particular systems (PhOS I7.2), or states a non-obvious fact (PhOS B3.5 "kernel
     objects like network connections [(17), (67)]").
   - **Continuation (COVERED, 13):** the sentences after a cited topic sentence that keep
     describing the same work or approach (DRust I3.3-I3.4 after I3.2; B17.2-B17.3 "GAM
     runs a directory-based protocol" after GAM was cited in B16.2; PhOS B5.3, B5.5,
     B5.6).
   - **Forward-backed topic sentence (FORWARD, 8):** a general opener whose evidence or
     instances come in the next sentence(s): DRust I1.1 then I1.2 "seminal works such
     as [13 works]"; Silhouette I2.5 "there is a rich body of work and tools" then Yat
     [27]; PhOS I4.1 "is becoming increasingly important" then 3 cited sentences.
   - **Illustrative examples and listings** (EXAMPLE: 0 of 16 cited).
   - **Generic framing** ("numerous programming languages have been designed ...",
     DRust B1.1).

---

## 2. The introduction

Structure seen (4 of 4 papers follow it, with different lengths):

| block | role mix | cited? |
|---|---|---|
| 1. Context / field | FIELD, WORLD, history | yes, densely; category lists |
| 2. Why it matters / need | WORLD, NUMBER | yes, nearly every sentence (PhOS) |
| 3. Existing work and its limits | PRIOR (cited), VERDICT (uncited), PROBLEM | PRIOR yes, verdicts no |
| 4. Key insight / challenge | OWN_OBS, PROBLEM | no, except a named thing (Rust, CUDA) |
| 5. Design overview | OWN_IDEA | no, except borrowed techniques/tools (PGAS, Verus, logics, a library) |
| 6. Results | OWN_CLAIM | baselines and evaluation targets cited at their names (2-3 of 3) |
| 7. Contributions, artifact URL | OWN_CLAIM | never |

Where the citations sit (sentences / citation slots):
- DRust: paragraphs 1-4 (context, revival, state of the art, Spark) have 5 of 18 sentences
  cited but 41 of the 45 slots; paragraphs 5-15 have 3 cited sentences out of 51
  (AIFM/Midas, Rust, PGAS).
- PhOS: paragraphs 1-5 (applications, need, usability, importance, existing systems):
  15 of 24 sentences cited, 35 slots; paragraphs 6-17: 6 of 38 sentences, 9 slots.
- Silhouette: paragraph 1 and the first 10 sentences of paragraph 2: 4 of 13 sentences,
  31 of 36 slots; the remaining 32 sentences: 2 cited (evaluated file systems, compared
  tools).
- VeriSMo is the outlier: its context (I1.1-I2.6) has 2 of 8 sentences cited (5 slots)
  and its design part has 5 cited sentences (9 slots: Verus, permission reasoning, two
  logics, a crypto library).

Numbers per sentence kind in the intro:
- Category of prior systems or technologies: 4-23 works (DRust I1.2: 13, I2.2: 17,
  I2.3: 6, I3.2: 4; Silhouette I1.2: 23, I2.8: 5).
- Application / adoption / need claim: 1-3 works (PhOS I1.3: 3, I1.4: 3, I1.5: 2, I2.4: 1).
- Claim backed by works that tackle the problem: 3-4 (PhOS I3.2: 3, I4.4: 4).
- Named system, product, tool, concept: 1 per name (2-3 per sentence when several are
  named, each with its own bracket).
- Number from outside: 1 (PhOS I4.2 "Microsoft reports that over 3.9% ... [(26)]").

Why an introduction cites many works although it is mostly about the paper (rule a tool
can follow): the first third of the introduction is not about the paper. It is context
(FIELD/WORLD) and existing work (PRIOR), and those roles are cited at rates of 16/21 and
15/18; category sentences there carry long lists (13, 17, 23 works). The rest of the
introduction is about the paper and is almost uncited, except that every external name
met there (a language, tool, borrowed technique, baseline) is cited once. A draft whose
introduction has few citations has usually (a) left out the category lists in the
context paragraphs, (b) left adoption and need claims bare, (c) skipped names inside
design and results sentences. Seen in 3 of 4 papers clearly (DRust, PhOS, Silhouette);
VeriSMo's context is thinner (its I1.1 adoption claim is uncited, which I count as
MISSING).

---

## 3. Background and motivation

- **Exposition of an existing technique the community knows well is not cited, sentence
  by sentence or at all.** DRust "Background in Ownership": 61 B sentences, 4 cited; the
  cited ones are the paragraph topic sentences that place the concept in literature
  (B2.2 "long history in pursuit of memory-safe language designs and type systems [6
  works]", B2.3 "inspired many systems for safe and efficient resource management [4
  works]") and a term attribution (B7.1 "commonly called the SWMR property in the DSM
  literature [57]"). VeriSMo 2.1 on AMD SEV-SNP: 30 sentences, the only citation is an
  attack paper (I7.20). Rule: in background, cite (a) the topic sentence that states a
  history or a family of works (with 4-6 works), (b) a term attributed to a literature,
  (c) a specific attack, study or measurement mentioned, (d) a vendor artifact named in
  an e.g.; explain the mechanism itself without citations. (4 of 4 papers.)
- **First mention in the background section: mixed.** Re-cited at first mention in the
  background: CUDA (PhOS B2.2), Verus (VeriSMo I9.5), Singularity and cuda-checkpoint
  (PhOS B4.1, B6.2). Not re-cited: Rust in DRust (B12.2 "Rust offers a practical
  implementation of ownership", no bracket; cited only in the intro), AMD SEV in VeriSMo
  (I6.1), DSM in DRust Motivation (B15.1). Pattern I think holds (unsure): tools and
  systems used or compared with are re-cited per section; the subject technology that
  the whole background section is about is not re-cited when the intro cited it.
- **Motivation measurements cite what they ran: the application, the system measured,
  the tool feature used.** DRust B16.2 "running a real-world application DataFrame [67]
  with a state-of-the-art DSM system GAM [14]"; PhOS B6.2 "We evaluate Singularity
  [(64)] ... cuda-checkpoint [(57)]", B6.3 "using CRIU's incremental dump and restore
  [(19)]". Hardware, server specs, model names and the measured numbers are not cited
  (DRust B16.3-B16.5, PhOS B7.3-B7.4). 2 of 2 papers with a motivation study.
- **An explanatory claim of cause in motivation cites a paper when one exists:** PhOS
  B8.4 "GPU context initialization exceeds CPU context creation time due to complex
  hardware configuration and driver state loading [(43)]".

---

## 4. Related work

- **Organisation:** short paragraphs with a run-in label ("Software DSM Systems.",
  "Checkpoint and restore.", "Trusted execution environments."), 2-4 per paper; each:
  topic sentence with a category list, then one sentence per named work or sub-group,
  then one uncited positioning sentence. 4 of 4 papers.
- **Topic sentence: one long bracket (6-12 works).** DRust "extensively studied since
  1980s [49, 50, 17, 18, 80, 56, 31, 16, 62, 63, 61, 36]"; PhOS "specifically focusing
  on efficient OS-level GPU C/R [10 works]"; PhOS "Many existing works analyze GPU
  programs ... [8 works]".
- **Single-work sentences cite at each name, one bracket per name:** "Munin [10] and
  TreadMarks [6] proposed ..."; "Clio [35], StRoM [79], and RMC [5] reduce ...";
  VeriSMo "Examples include Keystone [23], Komodo [11], and the Intel TDX module [18]".
- **Sub-categories in one sentence get one bracket each:** DRust "accessed by
  applications via OS kernel [76, 4, 86, 69] or software runtimes [73, 84, 85, 52, 34,
  87]"; VeriSMo "Model checking tools (e.g., SPIN[17], Tamarin[30]) ... abstract model
  of a system design (e.g., [15, 20])".
- **A work in a category bracket is cited again when the next sentence names it:**
  Silhouette "uses manual code annotations ... [11, 31, 32]. PMTest [32] requires ...
  XFDetector [31] looks ... PMDebugger [11] requires ..."; same in the intro (I2.8 ->
  I2.9 Vinter [23], Chipmunk [28]).
- **Positioning is uncited:** "However, they do not provide cache coherence." "Unlike
  DRust, they require effort to port applications"; "In contrast, our work enables ...";
  "Different from those works, We use the permission-based method". 4 of 4 papers.
- **Works per sentence:** topic 6-12; named-works sentences 1 per name (2-3 names);
  sub-category brackets 2-7.
- Related work re-cites works already cited in the intro freely (Arm CCA [6], AMD SVSM
  [2, 4, 39] in VeriSMo; Munin [10] twice inside DRust related work).

---

## 5. Design, implementation, evaluation

Cited there (all 4 papers):
- **Borrowed techniques and their origin**: write-ahead logging [34] (ARIES) and
  log-structured file systems [41] (Silhouette 3.1, 3.2); PGAS [21] again in DRust 4.1.1;
  pre-copy live migration [(14)] (PhOS); pointer coloring [1, 52] (DRust).
- **Practices followed, with "similar to / following / like prior work"**: PhOS "similar
  to prior CPU systems [(73), (20), (70)]", "similar to prior work [(28)]", "We currently
  follow Singularity [(64)]"; Silhouette "similar to previous approaches [14, 23, 28]";
  DRust "Similarly to other systems [60, 65, 82]".
- **Tools and libraries used**: CRIU [(18)], clang [(13)], Tokio [82], QEMU [1], Witcher's
  simulator [14], HACL [35], CUDA 11.3 [(49)] (a download page).
- **Baselines**: at their names in the methodology sentence ("We compared DRust with ...
  GAM [14] and Grappa [60]"; "cuda-checkpoint [(57)]", "Singularity [(64)]"); also an
  excluded baseline is cited ("a recent work CRIUgpu [(65)] ... we omit a comparison").
- **Workloads, benchmarks, applications**: in the text at each name: Polars [67],
  DeathStarBench [32], BLAS [11], Memcached [55], YCSB [22], ACE [35], Rodinia [(10)],
  Parboil [(66)], TVM [(11)], vLLM [(36)], FlashInfer [(3)]; also "similar to Spark [91]
  and Pandas [90]" for comparison.
- **Facts and numbers used as parameters**: "one GPU failure per hour reported by various
  industry reports [(79), (47)]"; "GPUs have a limited number of DMA engines [(7)]";
  "Intel discontinued the Optane PM product line [19]" (an earnings statement).
- **Specs and manuals for exact semantics**: AMD manual [3] (VeriSMo 5.1), x86 manual
  [20] and persistency semantics [40] (Silhouette 2.1), PTX ISA [(52)], NCCL docs [(48)].
- **Self-citations to extended versions**: "A complete coherence protocol and its proof
  ... are available in [53]" (DRust's own arXiv); PhOS I10.2 own arXiv for priority.

Never cited (all 4 papers): the paper's own numbers, own prototypes used as baselines
("c-sm", "linux-sm" in VeriSMo; "a C-based implementation"), hardware of the testbed
(A800, Xeon, ConnectX-3, Optane 100 series, Dell host), OS versions (Ubuntu, Linux
v5.1), API function names, generic tools like UnixBench (VeriSMo 8.2, uncited) and LLVM,
model names in the text (Llama2-13B, ResNet-152 in PhOS; the table may cite them, not
visible). Unsure: models might be cited in PhOS Table 2.

---

## 6. Placement inside a sentence

- **At the name** for every named system/tool/product/concept, one bracket per name, even
  mid-sentence: "Apache Spark [91] utilizes ..."; "(e.g., AMD SEV-SNP [1], Intel TDX
  [19], and Arm CCA [6])". 4 of 4 papers, about 30 instances.
- **Right after the category noun phrase**, mid-sentence, before the verb: "Recent
  advances in hardware and networking technologies [17 works] have revitalized ...";
  "The majority of existing DSM systems [6, 45, 14, 88] adopt ...". DRust (4 times),
  Silhouette (2), PhOS (1: "Existing systems like NVIDIA cuda-checkpoint [..] cannot").
- **At the end of the supported clause** when the sentence goes on with the authors'
  consequence: PhOS I1.3 "migrate tenant jobs [(64), (75), (56)] by first checkpointing
  ..."; I2.3 "black boxes to the providers [(56)], migration can only be performed at
  the OS level"; I3.1 "superior usability [(64), (46)], which is why ..."; I7.4
  "hardware support [(27)] and bypass the OS". Typical in PhOS (5 times), once in
  Silhouette.
- **After the subject** for "a recent study [x] shows ...": VeriSMo I7.20 "a recent
  research [38] demonstrates".
- **Sentence end** for plain claims and adoption sentences (PhOS I1.4, I1.5, I2.2, I2.4,
  I2.6, I3.2, I4.4; DRust B2.2).
- **One bracket per category** when a sentence lists two categories (Silhouette I1.2,
  I2.8; DRust related work); one shared bracket when the works are an undifferentiated
  set.
- Two brackets in one sentence for two reasons: PhOS I3.1 (claim + named example), I3.3
  (Megatron's commit + the paper that proposed the optimization), I4.3 (measured system
  + serverless field).

---

## 7. Repeats

- **Cited again at a new section's first mention when the work is used or compared
  with**: Verus (intro I4.4, background I9.5, design 5.3.4); Singularity (intro I4.3,
  I5.2, I12.5; background B4.1, B6.2; design and evaluation several times); Vinter and
  Chipmunk (intro I2.9, I3.21; related work; 4.3.1; evaluation in two consecutive
  sentences). 3 of 4 papers.
- **Cited again in the intro's results paragraph** even though cited earlier in the
  intro: Silhouette I3.21 Vinter [23], Chipmunk [28]; PhOS I12.5 Singularity [(64)].
- **Cited again right after a category bracket when now named**: Silhouette I2.8 -> I2.9;
  related work [11, 31, 32] -> PMTest [32], XFDetector [31], PMDebugger [11].
- **Cited again when the sentence takes a new thing from it**: PhOS I2.2 repeats I1.3's
  bracket for a different claim (need vs application); VeriSMo I9.10 re-cites Verus in
  the same paragraph to attribute an old term; DRust re-cites [1, 52] for pointer
  coloring in two subsections.
- **Not cited again**: later mentions in the same paragraph (PhOS I12.7 "Compared to
  Singularity"; DRust I4.4 Spark; B17.2 GAM); later mentions in the intro's own-design
  paragraphs (VeriSMo I4.16, I5.9 Verus); the background's core technology already cited
  in the intro (Rust in DRust, SEV in VeriSMo, see 3).
- **Lapse**: DRust I15.3 names GAM and Grappa in the results paragraph without brackets;
  their first by-name citation is B16.2 and Section 7. I count it MISSING.

---

## 8. Kinds and numbers of works

| sentence kind | kind of work | how many |
|---|---|---|
| Era / history ("seminal works", "since 1980s", "for decades") | classic papers spanning the era, plus recent ones for "for decades" | 6-13 |
| Recent trend of a technology (hardware advances) | research papers + consortium specs + vendor product pages | 17 (DRust I2.2) |
| Category of systems ("several new X", "existing X") | systems papers, mostly top venues, recent | 4-6 (up to 23 for a field-size claim) |
| Industry adoption / need | industry pages and blogs (Alibaba, AWS, Microsoft, NVIDIA) + 1-2 systems papers | 1-3 |
| Claim of a world fact | systems papers that measured or exploited it; empirical studies; vendor pages for vendor facts | 1-4 |
| Number from outside | the empirical study or industry report that gives it | 1-2 |
| Named system | its paper; if none, official repo or doc page (cuda-checkpoint repo, Memcached site, Polars site, Tokio site) | 1 |
| Named language or product | official web page / white paper / spec (rust-lang.org, AMD SEV-SNP white paper, CXL specs) | 1 |
| Named concept, logic, technique | origin paper when classic (Girard 1987, Reynolds 2002, ARIES, LFS); else a textbook (Primer on consistency, B7.1) or a representative evaluation paper (PGAS) | 1 |
| Technique credited to a body of work ("as suggested by previous research") | origin paper + tools + a survey | 3-4 |
| Mechanism used by known systems (CoW, recopy, on-demand restore) | systems papers using it, classic and recent mixed | 1-3 per mechanism |
| Tool or library used | its paper if one exists (Verus, QEMU, YCSB, EverCrypt), else docs | 1 |
| Baseline | its paper or repo | 1 |
| Benchmark / workload | the suite's paper | 1 |
| Fact proven in code | a GitHub commit (PhOS I3.3 Megatron, VeriSMo security fix [5]) | 1 |

Recency: lists that support "recent" claims use recent works; history claims use
classic works; "for decades" lists mix (PhOS B5.2 2005-2023). Product pages and repos
are common (PhOS cites about 20 web pages; DRust about 15; VeriSMo about 9).

---

## 9. Anything else

- **URLs live in the bibliography, not footnotes.** Product pages, docs, repos, commits,
  blogs and earnings statements are bib entries with URLs (all 4 papers). The paper's
  own artifact URL is inline text, never a citation.
- **Footnotes** shown (DRust "A transition from M to S ...", "The term copy ...") are
  uncited; no evidence either way for cited footnotes.
- **Captions**: PhOS Figure 5 caption cites the source of the shown kernel ("the GPU
  kernel [(25)]", FasterTransformer). Silhouette "(caption)" lines with citations are
  body text mis-extracted from the PDF; do not learn from them.
- **Self-citations**: an earlier/extended arXiv version of the same paper (PhOS I10.2,
  DRust [53]); own group's prior systems as related approaches (DRust Midas [68]).
- **Two citations of different kinds in one sentence** are common in PhOS: the claim gets
  a paper, a named industrial example gets a blog (I3.1).
- **Code-proven facts** cite commits, not papers (PhOS I3.3: the Megatron citation is a
  GitHub commit, because the sentence states a fact about Megatron's code, not Megatron
  itself).
- **Vendor-specific vocabulary in background** (SASS, CUcontext, PTX ISA, NCCL
  ncclCommSplit) is cited to the vendor documentation at its first use; generic
  vocabulary (kernels, buffers, page tables) is not.

---

## Part C: comparison with current_rules.md

### Rules my papers contradict, or cases the rules miss

- **Category: "2-5 representative works (most-cited first, at least 50 citations each,
  one recent)" and the caps "5 for examples, 7 per slot, 15 per sentence".** Authors cite
  far more for categories in the context paragraphs of the introduction and in related
  work topic sentences: DRust I1.2 "seminal works such as [13 works]", I2.2 "Recent
  advances in hardware and networking technologies [17 works]", I2.3 "Several new DSM
  systems [6]"; Silhouette I1.2 "PM indices [16 works] and PM file systems [7 works]";
  related work topic sentences with 12 (DRust), 10 and 8 (PhOS). 6 of the 18 EXAMPLES
  sentences cite more than 5 works. The lists are not ordered by citation count and
  include recent low-cited work (arXiv 2024 SquirrelFS, CoRR GPU papers). Sure that
  authors do this (3 of 4 papers); whether the tool should go past its caps is the
  owner's choice. A middle way: allow up to about 10 for a category stated in the first
  paragraphs of the introduction or as a related-work topic sentence, keep 2-5 elsewhere.
- **Category: "cited once in the paper, where it first stands".** Authors cite the same
  category again in background and related work, usually with the same or a longer list:
  PhOS copy-on-write/recopy I7.2 [(62),(74)]/[(14)] and again B5.4 [(74),(67)]/[(14)];
  DRust "existing DSM systems" I2.3/I3.2 and again in related work "Recent DSM systems
  leveraged ... RDMA [60, 45, 77, 14, 81, 92]", the classic DSM list of I1.2 again in
  related work; VeriSMo "the security module [2, 4, 39]" in related work after I2.5.
  Fairly sure (3 of 4 papers): at least related work, and a background paragraph whose
  topic it is, should re-cite the category.
- **prior_work: "the named works it stands for, then related works found by search,
  recent and high-impact alternating, up to 5".** Authors point to the specific works the
  phrase stands for, almost always works already cited in the paper, 2-4 of them, and do
  not top up with new works: "similar to prior CPU systems [(73), (20), (70)]",
  "Following existing works [(72), (28)]", "Unlike previous work [(76), (6)]",
  "similar to previous approaches [14, 23, 28]", "as suggested by previous research
  [8, 22, 31, 37]". Fairly sure (4 of 4 papers). Topping up with search results is
  likely to add works the authors would not cite there.
- **prior_work opener followed by sentences that name the works.** "As a result, there is
  a rich body of work and tools for finding bugs in PM software." (Silhouette I2.5) and
  "Thus many tools have been developed for finding bugs in PM software." (Silhouette
  2.2) are uncited because the next sentences cite Yat, Vinter, Chipmunk one by one; same
  for DRust I1.1 and I4.1. When no named works follow, the opener carries the list ("Many
  existing works analyze GPU programs ... [8 works]", PhOS related work). The current rule
  treats any "many systems ..." as a slot. Fairly sure (3 of 4 papers). Rule: no slot when
  the next 1-3 sentences cite the instances; else a list.
- **"A phrase that only points back to works the previous sentence cited gets no slot":
  the window is wider in the introduction.** Silhouette I3.6 "similar to previous
  systems" and I3.17 "While previous approaches test all combinations" point back one
  paragraph (to I2.8-I2.9) and stay uncited; VeriSMo I4.3 "Unlike other security
  modules" points back 3 sentences. But in later sections the same kind of phrase is
  re-cited ("similar to previous approaches [14, 23, 28]", Silhouette 4.3). Medium
  confidence: within the introduction, back-pointers to works cited earlier in the
  introduction get no slot; in another section they get the specific works.
- **Re-citation "only at the first mention in the paper and in each further section":
  the introduction's results paragraph re-cites the baselines and evaluation targets.**
  Silhouette I3.21 "two state-of-the-art PM file-system bug-detection tools, Vinter [23]
  and Chipmunk [28]" (already cited in I2.9); PhOS I12.5 "Singularity [(64)] and NVIDIA's
  official checkpoint and restore utility (cuda-checkpoint) [(57)]" (already in I4.3,
  I5.2). DRust I15.3 leaves GAM and Grappa uncited, which I count as a lapse. Medium
  confidence (2 of 3). Also the evaluation section re-cites them in consecutive sentences
  (Silhouette 5: "Vinter [23] and Chipmunk [28]" twice in a row).
- **Re-citation at each further section: not for the core technology of a background
  section.** DRust's background on Rust ownership never re-cites Rust (B12.2 "Rust offers
  a practical implementation of ownership ..."; cited only at I6.3); VeriSMo 2.1 on AMD
  SEV-SNP has no citation of the vendor documents (I6.1-I8.6); DRust Motivation does not
  re-cite DSM (B15.1). But CUDA (PhOS B2.2) and Verus (VeriSMo I9.5) are re-cited.
  Unsure; the pattern I see is: tools and systems used or compared with are re-cited per
  section; the platform the section explains is not.
- **Background mechanisms of a cited platform get no slot (missing rule).** Named
  mechanisms inside an exposition of a known technology are not cited: Rust lifetimes,
  borrowing, Box<T>, thread::spawn (DRust B3-B14, 45 sentences, 0 citations); AMD RMP,
  VMPL, VMSA, VMPCK, #HV, restricted interrupts (VeriSMo I6-I8, 30 sentences, 1 citation,
  which is an attack paper). The "technique" reason as written could fire on each of
  these. Sure (2 of 2 papers with such sections). Exception: vendor-specific artifacts
  named in an "e.g." at first use do get the vendor doc (SASS, CUcontext, CUDA, PTX ISA
  in PhOS).
- **Technique: "1: its origin".** For classic concepts this holds (write-ahead logging
  [34] ARIES; log-structured file systems [41]; Linear Logic [13] Girard 1987;
  Separation Logic [36] Reynolds 2002). But a technique used in the paper's context is
  often credited to 1-3 systems that apply it, not the origin: copy-on-write for
  checkpointing [(62), (74)] (EROS, TreeSLS), on-demand restore [(73), (20), (70)],
  pointer coloring "inspired by ... concurrent garbage collectors [1, 52]" (ZGC page and
  Mako), PGAS [21] (an evaluation paper), the SWMR term [57] (a textbook). Medium
  confidence (3 of 4 papers). Also some named classic techniques get no citation at all
  where they are only mentioned in passing (Floyd-Hoare reasoning, VeriSMo I4.10;
  journaling in Silhouette I2.12, cited only where Section 3.1 explains it).
- **Claim: "1-3 works that state it (written only when a quote from the work's abstract
  says it)".** Counts agree (1-4), but the kind of work differs: authors back industry
  and adoption claims with industry pages and blogs that have no abstract (PhOS I1.4
  Alibaba article and AWS Lambda SnapStart blog; I2.4 Alibaba "Serverless gpu overview";
  I3.1 Microsoft blog; I2.3 NVIDIA product page), and back claims with systems that
  exemplify them rather than state them (PhOS I1.5 "Cloud providers implement periodic
  checkpointing [(64), (74)]" where TreeSLS is a microkernel). Medium confidence (PhOS
  mainly; DRust I2.2 also mixes consortium and product pages). The abstract-quote
  requirement will under-cite this kind of sentence; a tool could accept official
  vendor/industry pages for claims about industry practice.
- **Methodology choices justified by prior practice (missing case).** Own evaluation or
  design sentences carry citations when they say the choice follows others: "in
  accordance with common practices [69, 72]" (DRust setup), "Following existing works
  [(72), (28)], we compare ... with the following metrics", "one GPU failure per hour
  reported by various industry reports [(79), (47)]", "considering both startup and
  application function execution time [(5), (20)]" (PhOS). The "own content" rule could
  suppress these. Fairly sure (2 of 4 papers, 5 sentences).
- **Temporal qualifier sets the kind of works (missing case).** "early years", "seminal
  works", "since 1980s" get classic works only (DRust I1.2: 1987-1996); "recent
  advances", "new ... in recent years" get recent works only (DRust I2.2, I2.3); "for
  decades" mixes (PhOS B5.2, 2005-2023). The current recent/high-impact alternation
  ignores the qualifier. Medium confidence (2 papers).
- **Captions: never.** One exception: a caption that shows someone else's code cites
  its source (PhOS Figure 5 "An illustration of the GPU kernel [(25)] written by the
  user", FasterTransformer). Low confidence (1 instance); the rule is otherwise
  confirmed (DRust, PhOS other captions uncited).
- **Names that authors leave uncited.** The name rule would cite LLVM (Silhouette I3.10),
  PyTorch (PhOS I2.5), Rust (never cited in VeriSMo), UnixBench (VeriSMo 8.2), model
  names in the text (Llama2-13B), testbed hardware (A800, Xeon, ConnectX-3, Optane 100
  series) and OS versions. Sure about testbed hardware and OS versions (3 of 3 papers
  with a testbed: never cited); unsure about infrastructure tools (other papers do cite
  them), so maybe leave them as optional rather than skipping.
- **A fact about a codebase cites a commit (missing case).** PhOS I3.3 cites Megatron
  through the GitHub commit that adds the feature, and VeriSMo cites the AMD fix commit
  [5]. Low confidence, rare.
- **Claims to be first get no citation.** PhOS I10.2 cites the paper's own earlier arXiv
  version for "the first OS service ...". A self-citation of a preprint; not something
  the tool can or should do. Note only.

### Rules my papers confirm

- No citation for the paper's own results, measurements, design, insights, challenges,
  verdicts on prior work, contributions and roadmaps (4 of 4 papers; 160 uncited OWN
  sentences; verdicts DRust I2.4, I4.3, I6.2, Silhouette I2.7, I2.10).
- Inside an own sentence only an outside name, technique or category gets a slot (DRust
  I6.3 Rust, I11.1 PGAS; PhOS I8.3 CUDA, I9.1 cuBLAS; VeriSMo I4.4 Verus, I5.2 logics,
  I5.7 a library; 4 of 4 papers).
- Motivation measurements cite only the outside systems, applications and tool features
  they ran (DRust B16.2; PhOS B6.2, B6.3), not the numbers.
- Name: one work, its paper or its official page (rust-lang.org, AMD white papers, CUDA
  docs, cuda-checkpoint repo, Polars, Memcached, Tokio).
- A list "A, B and C" gets one slot per item (VeriSMo I2.2; Silhouette I3.20; related
  work "Clio [35], StRoM [79], and RMC [5]").
- Study: "a recent research [38] demonstrates ..." gets 1 work (VeriSMo I7.20; DRust
  related work "A recent study [9]").
- Fact: a number is cited only to a source that gives it (PhOS I4.2 "Microsoft reports
  that over 3.9% ... [(26)]"); hardware specs and own numbers stay uncited (PhOS B7.5).
- A phrase pointing back to the works just cited gets no slot (DRust I2.4 "these
  systems"; Silhouette I3.6, I3.17).
- First mention of a name after it appeared only as a number in a category bracket is
  cited at the name (Silhouette I2.8 -> I2.9; related work [11, 31, 32] -> PMTest [32],
  XFDetector [31], PMDebugger [11]).
- Tools and systems used or compared with are cited again at their first mention in each
  further section (Verus in 3 sections; Singularity, Vinter, Chipmunk in 4-5 sections).
- Never in the abstract or the conclusion (4 abstracts, 1 conclusion: 0 citations).
- Anchor placement: at the name; for a claim at the end of its clause, before a
  consequence clause (PhOS I2.3 "black boxes to the providers [(56)], migration can only
  ..."); for a category right after the noun phrase (DRust I2.2, I2.3, I3.2).
