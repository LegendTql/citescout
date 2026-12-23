# Group 1 memo: where citations go in five systems papers

Papers (labels in `group_1_labels.jsonl`, 346 sentences):

| pack | paper | labelled I / B | cited I / B | citations in intro (distinct works) |
|---|---|---|---|---|
| 2403.14097 | Parcae (NSDI 24) | 64 / 18 | 13 / 9 | 18 (15) |
| 2506.14813 | TrainCheck (OSDI 25) | 71 / 0 | 13 / 0 | 24 (22) |
| 2501.14794 | HeteroInfer (SOSP 25) | 43 / 0 | 8 / 0 | 32 (30) |
| pdf66387 | ONTAP read path (FAST 24, industry) | 26 / 79 | 6 / 7 | 20 (19) |
| pdf398448 | F2FSJ (OSDI 25) | 45 / 0 | 3 / 0 | 10 (10) |

43 of 249 intro sentences (17%) carry a citation, yet the five intros cite 104 works in all
(10-32 each). Cited share by role, all 346 sentences: PRIOR 14/18, WORLD 11/25, FIELD 4/10,
TECH 13/64 (of which ONTAP's 50 internals sentences have 7 cites), VERDICT 5/24 (always via a named
example inside the verdict), PROBLEM 2/21, OWN_IDEA 4/71, OWN_CLAIM 2/45, OWN_OBS 1/34, EXAMPLE 1/15,
ROADMAP 0/7, DEF 0/6. Of the 303 uncited sentences I put 242 down as OWN, 19 COMMON, 12 COVERED,
10 FORWARD, 1 GENERIC, 3 MISSING. So the authors almost never leave out a citation a reviewer
would ask for. What decides the count is *what* the cited sentences cite and *how many*
works each one gets.

---

## Part B

### 1. Which sentences carry citations: a decision procedure

Apply in order. Stop at the first rule that decides.

**Step 0: section filter.** No citation in abstract (0 of 5 abstracts) or conclusion (0 of 1
shown). Every other section can carry citations, including discussion and limitations
(TrainCheck §6: "such as the Flash Attention algorithm [11]", "existing research on hyperparameter
tuning [49] and numerical defect detection [24]").

**Step 1: the sentence names something outside the paper. Cite at the name.**
- R1.1 A proper name of an external system, tool, library, model, dataset, benchmark, named
  technique/term, product or hardware platform, met for the first time in the paper. 5 of 5 papers.
  Examples: "Varuna [8] periodically saves model states" (2403 I4.2); "existing tools such as Daikon
  [16]" (2506 I6.5); "Qualcomm's SoCs incorporate Adreno GPUs [44] and Hexagon NPUs [45]" (2501
  I1.5); "a model referred to as Waffinity [12]" (66387 B4.4); "filebench [9]" (398448 §2.3).
- R1.2 Exceptions: names that are left uncited in these papers. All are infrastructure the reader
  is assumed to know, or the test machine: languages, APIs and platforms (OpenCL, CUDA, Python,
  Linux in intros, S3, iSCSI, FCP, Fibre Channel, SCSI/NVMe/NFS/SMB); test-machine hardware (Intel
  Xeon, V100, p3.2xlarge, c5.4xlarge); textbook algorithm names (LOF, Isolation Forest, Z score) and
  generic libraries (Scipy, Scikit-learn). Seen in 4 of 5 papers. (Unsure: this is not consistent.
  F2FSJ does cite Linux [20], perf [22], top [19], free [17] in its evaluation.)
- R1.3 Commercial hardware or products are cited with the vendor page **when the sentence is about
  the product** (Snapdragon 8 Gen 3 [41], Adreno [44], Hexagon [45], Samsung 980pro [27,57],
  RK3588S [23], io1 EBS [1], FSxN [2], AWS spot [1], Azure grace period [2]). They are not cited
  when the product is just the machine the tests ran on. 4 of 5 papers.

**Step 2: unnamed prior work. Cite right after the phrase.**
- R2.1 A noun phrase that refers to earlier work without naming it ("Prior studies", "Some
  studies", "some ML systems", "Recent frameworks", "some researches", "Previous work", "previous
  approaches", "prior work") gets 1-3 works right after the phrase, before the verb. 4 of 5
  papers. Examples: "Prior studies [23, 17, 18] have proposed inference engines" (2501 I2.1); "Some
  studies [33, 15] combine data and pipeline parallelism" (2403 B3.1); "some ML systems [51]
  support opportunistically running training jobs" (2403 I2.4).
- R2.2 Exception: the topic sentence of a "line of work" paragraph whose next sentence is "For
  example, X [n] ..." stays uncited ("The first line of work uses checkpoints ...", 2403 I4.1, I5.1).

**Step 3: claims about the world.** These get EVIDENCE, at sentence end or right after the claim phrase.
- R3.1 A sentence that asserts something about practice, workloads, failures, developer experience,
  incidents or prices, and that is not the authors' measurement, gets 1-2 sources; 6-8 when the
  claim says "many / others / developers" have found or experienced it. 5 of 5 papers.
  Examples: "these components undergo frequent updates [13, 9]" (2506 I1.3, empirical studies);
  "training jobs are prone to errors from various sources [50]" (2506 I1.4); "Indeed, developers
  have expressed frustration with diagnosing these silent errors [45, 46, 37, 36, 20, 7]" (2506
  I4.5, six blog/forum posts); "Other legacy storage systems have similarly found software overhead
  out of proportion ... [8, 24, 32, 33, 40, 57, 62, 71]" (66387 I2.6); "Android smartphones may shut
  down in cold environments ... [1, 13]" (398448 I2.3, news articles).
- R3.2 A real incident (a named organisation's training run, an outage) is cited to the
  organisation's report, blog or log (2506 I3.1 [4], I5.5 [6, 4]). Its continuation sentences,
  including the incident's own numbers ("went undetected for 10 days"), stay uncited (2506 I3.2-3.3).
  1 paper, but strong.
- R3.3 An outside number (price, cost, GPU hours, grace period, another system's throughput) gets
  its one source: "costs $4.6 million ... [37]" (2403 I1.3); "up to 90% lower ... [1]" (2403 I2.2);
  "30s on Azure [2]"; "llm.npu [56] attains only 564 tokens/s" (2501 §5.3.1). 2 of 5 papers.
- R3.4 Industry practice is cited to the tool that embodies it: "Current practices rely on ...
  loss, accuracy, and gradient norms [5, 1]" (W&B, TensorFlow; 2506 I5.1); "as per industry
  practice [5]" (2506 §5.1). 1 paper.

**Step 4: field importance/adoption (FIELD).**
- R4.1 The first sentence of the introduction, if it claims importance or adoption, is cited in 4 of
  5 papers (ONTAP is the exception). It is usually cited through its list: each listed application
  or technology gets its own bracket of landmark works (2403 I1.1: CV [18], NLP [14], games [44],
  generation [46]; 2501 I1.1: ChatGPT [4 works], AI agents [4], video generation [4]). Without a
  list it gets 2-3 overview or survey works (2506 I1.1 [23, 17, 8]), or adoption evidence
  plus the origin of the named system (398448 I2.1 [10, 36, 39]).
- R4.2 Later trend sentences are often left uncited ("The problem is further compounded by the
  trend of training large models", 2506 I4.3; "growing trend towards executing model inference on
  local devices", 2501 I1.2, which I count as MISSING).

**Step 5: background technique (TECH).**
- R5.1 A named technique or concept gets one citation where the reader first meets it, usually the
  first sentence of its paragraph, at the term: "Pipeline parallelism [19] partitions ..." (2403
  B2.1); "Data parallelism [36, 7] is the most widely used ..." (B1.1); "consistency point (or CP)
  [13, 25]" (66387 B5.6). The sentences that explain it further stay uncited (2403 B1.2, B2.2, B2.3).
  3 of 5 papers.
- R5.2 A background fact that the paper's own design relies on is cited even inside an OWN_IDEA
  paragraph: "reordering samples does not affect model accuracy [10]" (2403 I12.3).

**Step 6: things that look citable but are not.**
- R6.1 Own measurements, even of other systems and even with exact numbers: "the GPU achieves
  approximately 1 TFLOPS in practice" (2501 I3.2; only the platform name is cited); "GPU-NPU
  synchronization ... can take around 400 microseconds" (2501 I3.4); "worst-case latencies ... up to
  293 ms" (398448 I2.7); "Parcae outperforms Bamboo and Varuna by 2.4x" (2403 I15.3). 5 of 5
  papers, 0 exceptions.
- R6.2 Verdicts on prior work ("it struggles to make progress when preemptions are frequent",
  2403 I4.3) are uncited. When the verdict sentence names the work ("Checkpoint-based systems (e.g.,
  Varuna [8]) omit ..."), the citation sits at the name, never after the verdict clause (2403 I11.2,
  I11.4; 2506 I5.6, I10.5). 4 of 5 papers.
- R6.3 Umbrella sentences that the next sentence(s) back with citations stay uncited (FORWARD, 10
  cases in 4 papers): "Modern cloud platforms provide a variety of cheap preemptible instances"
  followed by First [1] / Second [35] / Third [51] (2403 I2.1); "The concept of invariants is not new
  and has been widely studied" followed by Daikon [16] (2506 I6.4); "power failure remains a
  significant concern" followed by "For instance ... [1, 13]" (398448 I2.2).
- R6.4 Continuation sentences about a work cited earlier in the same paragraph stay uncited (12
  COVERED cases): 2403 I5.3, I5.7; 66387 B4.5-B4.6.
- R6.5 Common knowledge about the field stays uncited (19 cases in 5 papers): "NAND-based SSDs
  provided orders of magnitude lower latency" (66387 I1.3); "the decoding phase is inherently
  memory-intensive" (2501 I3.5); the explanation of LLM prefill/decode and of TTFT/TPOT (2501 §2.1,
  all uncited); journaling as an approach (398448 I2.8).
- R6.6 Research questions, the challenges of the paper's own design, roadmap sentences,
  contributions, own design and own results: of 163 such sentences (roles OWN_IDEA, OWN_CLAIM,
  OWN_OBS, ROADMAP, DEF) 7 carry a citation, each at an outside name inside them (the next rule).
- R6.7 Exception to R6.6: inside OWN_IDEA/OWN_CLAIM sentences, outside things the system
  uses or compares against are still cited at their names: "popular frameworks such as PyTorch [2]
  and DeepSpeed [39]" (2506 I11.1); "PyTorch examples [34]" (2506 I14.3); "Qualcomm's QNN [43]"
  (2501 I10.2); "training GPT-3 [12] with 6.7 billion parameters" (2403 I15.7); "over PI-2 [34]
  (NPU) and ... MNN [55] (GPU)" (2501 I11.2). 3 of 5 papers.
- R6.8 A repeat of a claim cited earlier in the intro is not cited again: "Deep learning frameworks
  and training practices evolve rapidly" (2506 I9.4 repeats I1.3, which carried [13, 9]).

### 2. The introduction

**Structure seen** (paragraph roles, with cited / total sentences per paragraph):
- Parcae (19 paragraphs): P1 importance and cost (2/4) → P2 opportunity, First/Second/Third (3/5) →
  P3 taxonomy of existing systems (0/2) → P4, P5 one line of work each: topic, "For example, X [n]",
  verdict (1/4, 1/7) → P6-P7 insight and design (0/11) → P8-P14 three challenge+idea pairs (challenge
  paragraphs 3/4, 1/3, 1/3; idea paragraphs 0) → P15 headline results (1/7, only a model name) →
  contributions (0/4).
- TrainCheck (20): P1 context (3/4) → P2 problem definition (0/2) → P3 a real incident (1/3) → P4
  difficulty (2/5) → P5 current practice and its limits (3/6) → P6 insight vs prior tool (1/5) →
  P7-P9 design and research questions (0/19) → P10 challenge (1/5) → P11-P14 design (2/12) →
  results and contributions (0/10).
- HeteroInfer (11): P1 context (3/5) → P2 prior work and verdict (2/4) → P3 three challenges with own
  numbers (1/7) → P4-P7 observations (0/10) → P8-P9 design (0/8) → P10 implementation (1/3) → P11
  results (1/6).
- ONTAP (3 long paragraphs): context and own-system history (2/7) → history, problem, other
  systems, approach, other changes (4/14) → contributions (0/5).
- F2FSJ (4): context, problem, verdict, prior journaling, approach (3/16) → design (0/17) →
  design, implementation, results (0/11).

**Rules**
- I-1 Citations go mainly to the first 2-5 paragraphs (context, problem, existing work): 31 of
  the 43 cited intro sentences. 5 of 5 papers.
- I-2 Later paragraphs (insight, design, results, contributions) are cited only at outside names:
  the competitors used as examples in a challenge paragraph (2403 I11.2-I11.4, I13.2), the
  frameworks or SDKs built upon (2506 I11.1, 2501 I10.2), models and baselines named in results
  (2403 I15.7, 2501 I11.2), and the background fact a design relies on (2403 I12.3).
- I-3 Works per cited sentence in the intro: FIELD opener 3-12; WORLD claim 1-2 (6-8 for "many have
  found"); unnamed prior-work group 1-3; named system 1; product 1; per-item lists 1-4 per item.
- I-4 Why intros cite many works although they are mostly about the paper: own content
  (OWN_IDEA, OWN_CLAIM, OWN_OBS, ROADMAP, DEF: 141 of 249 intro sentences, 57%) carries 7
  citations. The context sentences (FIELD, WORLD, PRIOR, TECH, PROBLEM, VERDICT: 97 of 249, 39%)
  carry 35 cited sentences with 92 works, several works each: list items each get works (12 in 2501
  I1.1); "many have found" claims get 6-8 (2506 I4.5, 66387 I2.6); each line of prior work gets
  its exemplar; the main competitors are re-cited in every paragraph where they serve as an
  example. A tool that gives one work per citable sentence under-cites by a factor of 2-3:
  18-32 citations from 8-13 cited sentences in the three ML-systems papers.
- I-5 Intros vary a lot. F2FSJ cites only 3 of 45 intro sentences (10 works), against 13 of 64
  and 13 of 71 in Parcae and TrainCheck. The length of the context/related part decides the
  count; the design part adds nothing.

### 3. Background and motivation

- B-1 Technique paragraph: one citation at the technique name in its first sentence; the explaining
  sentences stay uncited (2403 B1.1-B1.3, B2.1-B2.3). A sub-element named in the middle of the
  paragraph gets its own citation at its name ("(e.g., All-Reduce [4])", 2403 B1.3, cited to
  the NCCL page). 3 of 5 papers.
- B-2 Prior-systems paragraph: "group then each". The topic sentence cites the group ("Recent
  frameworks [6, 8, 47]"), then each system is cited again at the start of the sentence that
  describes it ("Torch-Elastic [6] focuses ...", "Bamboo [47] keeps ...", "Varuna [8] introduces
  ..."; 2403 B4.1-B4.6). The same happens across paragraphs in HeteroInfer §2.3 ("llm.npu [56],
  PowerInfer2 [60], MNN-LLM [55], MLC [34], etc [6 more]", then "MLC [34] and MNN-LLM [55] ...
  PowerInfer [60] and llm.npu [56] ..."). 2 of 5 papers.
- B-3 Background that explains the authors' own (company's) existing system: one section-level
  pointer ("We refer readers looking for a deeper understanding of WAFL to prior work [12, 13, 15,
  19, 25, 26, 28, 29]", 66387 B1.2; "Detailed descriptions are available elsewhere [15, 19]", B4.2),
  plus a citation at each named sub-mechanism (Waffinity [12], CP [13, 25], compaction [27]). The
  other 60+ sentences of internals stay uncited. 1 paper (industry), sure for that genre.
- B-4 Well-known background (LLM prefill/decoding; F2FS layout; the three journaling modes) is
  explained with no citation, except for one fact inside it ("it is the default journaling mode
  in EXT4 [24]", 398448 §2.1; "to exploit IO parallelism [28-30, 42]"). 2 of 5 papers.
- B-5 Motivation measurements: tools, datasets and models used in the study are cited at first use
  (filebench [9], poweroff [18] in 398448 §2.3; CodeParrot dataset [10] in 2506 §2.2; sources
  "GitHub issues ... PyTorch [35] and DeepSpeed [12]", forums [40, 33]). Test hardware (66387 B11.3-B11.5)
  and all results (66387 B11.11-B11.17; 398448 §2.3) stay uncited. Own traces (2403) stay uncited.
  4 of 5 papers.
- B-6 Background verdicts ("However, they can not be applied on spot instance with dynamic device
  membership", 2403 B3.4) stay uncited.

### 4. Related work

- RW-1 Organisation: one topic per paragraph, often with a run-in heading. TrainCheck has 5
  topics, Parcae 2. F2FSJ has one paragraph per competing system, titled with its name ("NOVA.",
  "WineFS.", "Z-journal."). ONTAP has one long section ordered by approach. 4 of 4 papers that
  have a related-work section.
- RW-2 The topic sentence is one of three kinds: (a) an uncited general statement ("There is a
  trend of using preemptible instances on modern clouds for cheap service"; "I/O path optimization
  for low-latency SSD drives is an area of substantial study"; "Kernel bypass is another popular
  approach."; "Inferring rules is a general approach for bug detection."); (b) a list of named works,
  each cited at its name ("CRADLE [32], AUDEE [18], LEMON [43], and NNSmith [26] employ differential
  testing"); (c) a category with a cluster citation ("Fault-tolerance mechanisms have been proposed,
  such as elastic resource scaling, ... [21, 41, 3, 25]"; "Many systems optimize for predictable
  latency from SSD drives [12 works], some using machine learning [18]"). All three kinds in 3 of 4
  papers.
- RW-3 A single-work sentence has the form "Name [n] verb ...": one citation, at the name, at
  the start of the sentence. Every related-work section does this. Further sentences about the same
  work stay uncited ("Oobleck introduces pipeline reinstantiation ...", after "Oobleck [20] and
  Gemini [50] are concurrent works"; "With only 21us software overhead, ReFlex is fast.").
- RW-4 Author-name form: "Shin, et al. [57]", "Oh, et al. [48]", "Engler et al. [15]": the
  citation follows the author name. 2 of 4 papers.
- RW-5 Positioning sentences close each paragraph and stay uncited: "These approaches make
  meaningful explorations ... but are still suffering ...", "Both are reactive approaches.",
  "They are orthogonal to TrainCheck ...", "These approaches are largely orthogonal to our work",
  "In contrast, F2FSJ ...". 4 of 4 papers.
- RW-6 Works already cited in the intro are cited again at their name in related work (Varuna [8],
  Bamboo [47]; PyTea [22], NeuRI [27]; Daikon [16]). 3 of 4 papers.
- RW-7 Works per sentence: 1 for single-work sentences, 2-4 for list sentences, up to 12 for a
  cluster. Lists of technique kinds get one citation per kind ("RAID optimizations [63], CPU-scalable
  drive access [45], transparent zero-copy [59], and overlapping processing with device access
  [40]"). Only once (2506 Fault-tolerance) is a list of kinds cited with one bracket at the end.

### 5. Design, implementation, evaluation

- D-1 Cited: libraries and frameworks the system is built on (PyTorch [25], etcd [5], DeepSpeed
  [40]; QNN [43]); adopted techniques at their name (ARIMA [11], Adam [23], FP16 [41], α-β model
  [49], W4A16 quantization [8, 30, 27, 7, 39], ACID property [25], "knee" of the latency curve [50],
  multi-level LRU [14]); "similar to ... prior work (e.g., Varuna [8], Bamboo [47])"; "follow prior
  work [43, 39]"; "Inspired by Bamboo [47]". 5 of 5 papers.
- D-2 Evaluation setup: every model and dataset at its first mention, one citation each (2403
  "ResNet-152 [18] and VGG-19 [45] ... CIFAR-100 [24]. BERT [14], GPT-2 [38], and GPT-3 [12] ...
  WikiText-2 [28]"); workloads named by task ("multi-turn dialogue [29], simple QA [37], and
  long-text processing [5]"); benchmarks and tools (SPC-1 [11], SLOB2 [9], Geriatrix [34],
  CrashMonkey [43], flame [12], perf [22], bcc-tools [3]); the hardware under study (Samsung 980pro
  [27, 57], RK3588S [23], eMMC [6]). 5 of 5 papers. Exception: HeteroInfer names Llama-7B and
  InternLM-1.8B without a citation.
- D-3 Baselines are cited in the running text at their first mention in the evaluation ("existing
  SOTA spot-instance training systems including Bamboo [47] (redundancy-based) and Varuna [8]
  (checkpoint-based)"), or in an itemized list ("PyTea[22] and NeuRI[27] are two recent research
  artifacts"). HeteroInfer's baseline list ("llama.cpp (CPU), MLC (GPU), MNN (GPU), llm.npu (NPU),
  and powerinfer-2 (NPU)") is uncited because all were cited in §2. After that, the result text
  never cites them. 4 of 5 papers.
- D-4 A number reported by another paper is cited ("llm.npu [56] attains only 564 tokens/s";
  "its performance is degraded to half ... [56]"). So is a prior finding that matches an own
  result ("the performance of all filesystems begins to degrade when the number of threads exceeds
  eight [32, 46, 49]"). 2 of 5 papers.
- D-5 Never cited: own results and ratios; own implementation details; test machines; generic
  platforms (see R1.2); a plain "common approach" with no name ("a common approach is to select a
  set of predefined tensor shapes ... and pad", 2501 §4.2.2).

### 6. Placement inside a sentence

- P-1 At the name, immediately after it, for any named thing; one bracket per name in "e.g., A [x],
  B [y], C [z]" (2403 B3.3, I13.2; 2501 §2.3; 2506 RW). 5 of 5 papers.
- P-2 After an unnamed-group noun phrase, before the verb ("Prior studies [23, 17, 18] have
  proposed"; "Recent frameworks [6, 8, 47] exploit"; "These accelerators [8 works] enhance").
  2 of 5 papers, 7 instances.
- P-3 After the claim phrase, mid-sentence, when an elaboration clause follows ("frequent updates
  [13, 9] due to ..."; "a trial-and-error approach [52], such as tweaking ..."; "into sequential
  I/O [13, 30], and wrote blocks ..."). 2 of 5 papers.
- P-4 At the sentence end when the claim, fact or number spans the whole sentence (2403 I2.2,
  I2.3, I1.3 number; 2506 I1.4, I4.5, I5.5; 66387 I2.6; 398448 I2.3). 4 of 5 papers.
- P-5 In an application or feature list, one bracket per item (2403 I1.1; 2501 I1.1, 4 works per
  item; 66387 I1.7, where the "availability" item has no citation because no paper exists for it).
  3 of 5 papers.
- P-6 In "category, such as example [n], verdict", the citation goes at the example and covers the
  category ("A few static solutions exist ..., such as tensor shape mismatches [22], but they fail
  ..."; "Journaling mechanisms are well studied for in-place-update filesystems (e.g., JBD2 for
  EXT4 [7, 44, 45, 52, 53])").
- P-7 A sentence can carry two kinds at two places: an origin citation at a model name plus a number
  source at the end ("GPT-3 [12] ... costs $4.6 million ... [37]", 2403 I1.3).

### 7. Repeats

- RP-1 Same paragraph, plain mention: not cited again (2403 I4.3, I5.4, I5.7; 66387 B4.6). 3 of 5 papers.
- RP-2 Same paragraph, but the sentence now describes that work on its own after a group citation:
  cited again (group then each, 2403 B4.2/B4.4/B4.6). Also cited again when the same work stands for
  a second named concept ("3D parallelism [30] ... Megatron-style tensor parallelism [30]", 2506
  §2.2).
- RP-3 A new paragraph in the same section that uses the work as an example or contrast: cited
  again ("Checkpoint-based systems (e.g., Varuna [8])", 2403 I11.2, after I4.2; Daikon [16] in 2506
  I10.5, after I6.5; baselines in the results paragraph, 2501 I11.2). 3 of 5 papers.
- RP-4 A new section that takes something from the work (related work, a design comparison,
  baselines, technique reuse): cited again at the name (Waffinity [12] in 66387 §6.4; compaction
  [27] in B5.7, B9.5 and the evaluation setup; Varuna and Bamboo in design, evaluation and related
  work). 5 of 5 papers.
- RP-5 Not cited again: names used as result labels ("Parcae outperforms Bamboo and Varuna",
  "outperforms MNN and llm.npu"); names in own-design text, even in a new section ("Our approach
  ... follows Varuna and Bamboo", 2403 B3.5, uncited, though both are cited again in the next
  subsection); repeated claims (2506 I9.4).
- RP-6 The first mention is sometimes uncited when it sits inside a passage covered by another
  source ("DeepSpeed's BF16Optimizer was used", 2506 I3.2, inside the incident cited to a blog;
  DeepSpeed is cited later at I11.1). The first mention of GPT-2 in Parcae's intro is cited only
  in the figure caption.

### 8. Kinds and numbers of works, by role

| role | kind of work | how many |
|---|---|---|
| FIELD opener with a list | landmark model or system paper per item; product pages for commercial AI products | 1-4 per item (4-12 total) |
| FIELD opener without a list | overview, survey, review articles | 2-3 |
| WORLD practice or fact | product page (prices, offerings), industry paper, documentation page | 1-2 |
| WORLD "many have found / experienced" | empirical studies, systems papers, grey literature (blogs, Reddit, StackOverflow) | 6-8 |
| WORLD incident | organisation blog, training log, news article | 1-2 |
| PROBLEM in the field | empirical study | 1 |
| PRIOR unnamed group | representative systems papers, mostly recent | 1-3 (intro, background); up to 10 in related work |
| PRIOR named | the system's paper; a GitHub URL when no paper exists (Torch-Elastic [6], MLC [34], llama.cpp [11]) | 1 |
| TECH named technique | origin paper (GPipe), or 1-2 frameworks implementing it (PyTorch, TF for data parallelism), a library page (NCCL for All-Reduce), Wikipedia or a glossary (copy-on-write [5], ACID [25]), a textbook (ARIMA [11]) | 1-2 |
| TECH fact relied on | classic paper or book (Bottou SGD tricks [10]) | 1 |
| hardware or product | vendor page or spec site | 1 |
| tool, benchmark, dataset | its paper, else URL or man page | 1 |
| model | model paper or report | 1 |
| outside number | the report or paper with the number | 1 |
| own earlier work (industry) | self-citations | 1-8 (pointer) |

Recency: origin citations are often old (Valiant 1990 for the α-β model, the Box-Jenkins textbook,
Hitz 1994 for WAFL). Category citations are recent systems (2022-2024). I saw no
high-impact/recent alternation; the authors pick the closest works.

### 9. Anything else

- Captions do carry citations in 2 of 5 papers: "Comparing Parcae and prior work for training GPT-2
  [38]" (2403 Fig. 2) and "Specifications [35] of Mobile-side Heterogeneous SoC" (2501 Table 2, the
  data source of the table).
- Footnotes carry citations (66387 footnote 2: three citations, one per clause).
- URL references are common for products, GitHub projects, man pages, Wikipedia, news and blogs.
  They are listed as bibliography entries, not inline URLs. The only inline URL is the authors' own
  repository (2506 I15.5). F2FSJ cites its own source code as a reference [8] in the contributions
  list.
- Self-citation: the industry paper (ONTAP) cites its company's earlier papers for every feature it
  names (I1.6, I1.7, I2.3, B1.2, B4.2, B4.4, B5.6, B5.7, B9.5) and its own technical reports for
  product features (Flash Cache [54], Flash Pool [55]).
- A discussion section can carry a claim that goes unsupported ("W4A16 quantization is the most widely used
  approach in real-world deployments", 2501 §6), alongside cited prior work ("existing research
  [9, 63]", "Some prior approaches [49, 22], such as AccPar").
- The papers contain wrong keys (2501 "PI-2 [34]", where [34] is MLC-LLM; 398448 Z-journal listed
  twice; I-journaling "not found"). Do not learn mappings from them.
- The same claim can be cited with different sets of works in different sections: 398448 "journaling
  methods are well-studied ... (such as JBD2 for EXT4)" carries 5 works in the intro and 7 others
  in §2.4.1.

---

## Part C: comparison with `current_rules.md`

### Rules my papers contradict or that miss cases

- **"A phrase that only points back to works the previous sentence cited gets no slot" and
  `prior_work` (named works, then search, up to 5).** In my papers a back-pointing phrase gets no
  citation even when the works were cited paragraphs earlier, not just in the previous sentence:
  "To address the performance and scalability limitations of existing approaches" (2403 I6.1),
  "without introducing redundant computation as done by prior work" (2403 I12.1), "Unlike
  traditional invariant inference tools" (2506 I14.1), "Compared with existing centralized approaches
  such as that employed by JBD2" (398448 I3.8), "existing journal mechanisms such as JBD2" (398448
  I3.2). 6 cases in 4 papers. Proposed rule: a "prior work / existing approaches" phrase inside an
  OWN_IDEA, OWN_CLAIM or VERDICT sentence that refers to works already cited in the same section gets
  no slot, and no search. **Sure.**
- **`prior_work`: works found by search, recent and high-impact alternating, up to 5.** When authors
  do cite such a phrase they give 1-3 works (8 instances: "Prior studies [23, 17, 18]", "some
  researches [55, 34, 56]", "Some studies [33, 15]", "Recent frameworks [6, 8, 47]", "some ML
  systems [51]", "Previous work [60]", "prior work [43, 39]", "previous approaches [60, 56, 42]").
  The works are ones the paper discusses elsewhere (related work, baselines), not new ones found by
  search. Prefer works already in the paper's own pool; 3 is the usual number, 5 the
  ceiling. **Fairly sure.**
- **Umbrella claim followed by "For example/For instance" (case missing).** The rule exempts only
  "the introduction of a list whose items come next". The papers also leave uncited a general claim
  whose next sentence gives a cited example: "The success of DNNs is associated with progressively
  increasing energy and financial costs." followed by "For example, ... GPT-3 [12] ... [37]" (2403
  I1.2); "power failure remains a significant concern" followed by "For instance ... [1, 13]"
  (398448 I2.2); "The concept of invariants is not new and has been widely studied" followed by
  "Daikon [16]" (2506 I6.4); "The first line of work uses checkpoints" followed by "For example,
  Varuna [8]" (2403 I4.1, I5.1). 10 FORWARD cases in 4 papers. Proposed rule: if the next sentence
  starts with "For example / For instance / e.g." or is the first item of First/Second/Third, and
  carries a citation for the same subject, give the claim no slot. **Sure.**
- **"Inside such a sentence [own content] only an outside name, technique or category gets a
  slot" (case missing: an outside claim inside an own sentence).** Own-design and own-result
  sentences can carry an outside *claim*: "This approach preserves model accuracy by leveraging the
  stochastic nature of DNN training — ... reordering samples does not affect model accuracy [10]"
  (2403 I12.3); "the performance of all filesystems begins to degrade when the number of threads
  exceeds eight [32, 46, 49]" (398448 §5.3.3, an own result that agrees with earlier findings); "Lock
  contention for them becomes one of the performance bottlenecks in JBD2 [53]" (398448 §2.4.2, in a
  motivation paragraph). 3 cases in 2 papers. Add "claim" to the slots allowed inside own sentences,
  when the clause states a general fact the design relies on, or a prior finding. **Fairly sure.**
- **Own measurements of another system vs a number reported by another paper.** The rule ("X
  saturates at 40 Gb/s" gets no citation) is right for the authors' own measurements (2501 I3.2,
  I3.4; 2403 I15.3), but the papers do cite numbers taken from the other system's paper: "llm.npu
  [56] attains only 564 tokens/s"; "its performance is degraded to half when the sequence length is
  shortened to 256 [56]" (2501 §5.3). The test: the paper did not measure it (no "we", no own
  figure); words like "reported by", "attains" with a name and no own setup. 1 paper, 2 instances.
  **Fairly sure.**
- **`claim`: 1-3 works that state it, written only with an abstract quote.** Claims of the form
  "many / others / developers have found or experienced X" are backed by *instances*, 6-8 of them,
  often grey literature without an abstract: "Indeed, developers have expressed frustration with
  diagnosing these silent errors [45, 46, 37, 36, 20, 7]" (blogs, Reddit, StackOverflow; 2506 I4.5);
  "Other legacy storage systems have similarly found software overhead out of proportion to
  low-latency device access times [8, 24, 32, 33, 40, 57, 62, 71]" (66387 I2.6). The 3-work cap and
  the abstract-quote test both fail here. Each work shows one instance; none states the general
  claim. Treat such sentences as a category (instances), not a claim. 2 papers. **Fairly sure** about
  the pattern; the owner's caps decide how much of it to write.
- **Real-world incidents and outside facts (case missing).** Incidents are cited to an
  organisation's blog or log, or to news ("HuggingFace's training of BLOOM-176B [4]", "took
  developers 12 days ... [6, 4]", 2506 I3.1, I5.5; "Android smartphones may shut down in cold
  environments [1, 13]", news, 398448 I2.3). Prices and limits are cited to product or documentation
  pages ("up to 90% lower ... [1]", AWS spot page, 2403 I2.2; "30s on Azure [2]"). The `fact` rule (1
  only when a paper's quote states the number) would write none of these: 4 of 6 outside-fact
  citations in my papers point to web pages, not papers. **Sure** about what authors do; whether to
  write them is the owner's call.
- **FIELD opener (case missing).** 4 of 5 papers cite their first sentence. When the opener has a
  list, each item (an application domain or a technology) gets its own landmark works: "computer
  vision [18], natural language progressing [14], game playing [44], and content generation [46]"
  (2403 I1.1); "ChatGPT [38, 32, 3, 12], AI agents [15, 62, 52, 53], and video generation [61, 54,
  14, 65]" (2501 I1.1). Without a list it gets 2-3 overview or survey works (2506 I1.1, [23, 17, 8]).
  This contradicts "A general claim illustrated by a list whose items are only its subject gets one
  slot". In these openers every item got its own works, and application domains count as items
  with a literature. **Fairly sure** (2 of 2 list openers; 66387 I1.7 does the same with a feature list).
- **Re-citing inside a section (case missing).** "A mere mention is cited only where the reader meets
  it: first in the paper and in each further section." Within one introduction, the papers cite a
  competitor again when a later paragraph uses it as an example or a contrast: "Checkpoint-based
  systems (e.g., Varuna [8])" and "(e.g., Bamboo [47])" (2403 I11.2, I11.4, first cited in I4.2 and
  I5.2); "traditional invariant inference tools like Daikon [16]" (2506 I10.5, first cited in I6.5);
  "over PI-2 [34] (NPU) and ... MNN [55] (GPU)" (2501 I11.2). 5 instances in 3 papers. Within the
  *same paragraph* they never re-cite a plain mention, nor even a sentence that keeps describing the
  work (2403 I5.3, I5.7; 66387 B4.5-B4.6; "Oobleck introduces ..." in 2403's related work). Proposed
  rule: re-cite a name at its first mention in each paragraph where it serves as "e.g. / like /
  such as" or as a contrast; never within the paragraph where it was just cited. **Medium.**
- **"Each further section" is not always honoured.** "Our approach ... follows Varuna and Bamboo"
  (2403 B3.5, first mention in Background) is uncited. HeteroInfer's baseline list in §5.1 ("llama.cpp
  (CPU), MLC (GPU), MNN (GPU), llm.npu (NPU), and powerinfer-2 (NPU)") is uncited, since all were
  cited in §2. F2FSJ's related-work paragraph headed "JBD2." never cites JBD2. Parcae's evaluation
  and ONTAP's §6.4 do re-cite. 2 papers confirm, 3 contradict. When the name appears in an
  own-design sentence ("follows X") or a baseline list cited just before, authors skip it. **Unsure**;
  I would keep the rule but not count these as errors.
- **`category`: "most-cited first, at least 50 citations each, one recent".** The authors pick the
  closest, mostly recent works, including workshop papers and preprints: HotStorage'17 papers in
  66387 I2.6; a HotOS'23 paper and a 2024 arXiv preprint in 2501 I1.4; 2024 arXiv agent and video
  models in 2501 I1.1; GitHub projects (MLC, llama.cpp, NCNN) in 2501 §2.3. The ≥50-citation filter
  would drop many of them. **Medium** (I cannot see citation counts; this is judged from venue and
  year).
- **Caps (3 per claim, 5 per examples, 7 per slot).** Exceeded in 5 of the 70-odd cited sentences I
  saw: 66387 I2.6 (8), 2501 I1.4 (8), 2501 §2.1 (2 + 8), 2501 §2.3 (4 + 6), 66387 related work (12).
  No sentence exceeds 15. These are the owner's caps; the papers show they cost a few works in
  intros and in related-work clusters. **Sure** about the counts.
- **Never in captions.** 2 of 5 papers cite in captions: "training GPT-2 [38]" (2403 Fig. 2, the
  only citation of GPT-2 in the intro's part of the paper) and "Specifications [35]" (2501 Table 2,
  the data source). This is the owner's rule; the cost is small (2 citations in 5 papers).
- **`technique`: 1, its origin.** Mostly right (GPipe for pipeline parallelism; ARIMA, Adam, Valiant's
  α-β model). But some techniques are cited to implementations or reference pages instead: "Data
  parallelism [36, 7]" (PyTorch and TensorFlow papers, 2 works), "All-Reduce [4]" (NCCL page), "ACID
  property [25]" (a glossary page), "copy-on-write trees [5]" (Wikipedia). And some named
  techniques stay uncited ("run-to-completion execution model", 66387 I2.9; "monkey-patching" and
  "proxy-based approach", 2506 I11.3). **Medium**: origin first, but a framework or page is
  acceptable, and very common engineering techniques get nothing.
- **`name`: every named outside thing (case missing: infrastructure names).** Generic platforms,
  languages, protocols and the test machines stay uncited in 4 of 5 papers: OpenCL, CUDA, Python, S3,
  iSCSI, FCP, Fibre Channel, Intel Xeon, V100, p3.2xlarge, c5.4xlarge, Scipy, Scikit-learn, LOF,
  Isolation Forest. A hardware product is cited only when the sentence is about it (Snapdragon
  [41], Samsung 980pro [27, 57]). **Medium**: F2FSJ does cite Linux, perf, top and free with URL
  pages, so authors differ.
- **"A general term or a category is cited once in the paper".** Holds for general terms (pipeline
  and data parallelism are cited once in Parcae). It fails for a claim-category that a motivation
  section develops again: "journaling methods are well-studied for in-place-update filesystems (such
  as JBD2 for EXT4)" carries 5 works in 398448 I2.10 and 7 others in §2.4.1. Named techniques are also
  cited again in later sections (compaction [27] in B5.7, B9.5 and the evaluation; Waffinity [12] in
  B4.4 and §6.4), which matches the name rule. **Medium.**
- **Section-level pointer to the authors' own earlier papers (case missing, genre-specific).** "We
  refer readers looking for a deeper understanding of WAFL to prior work [8 self-citations]" and
  "Detailed descriptions are available elsewhere [15, 19]" (66387 B1.2, B4.2). Under `prior_work`, the
  tool would add searched related works. Here only the authors' own papers about the system belong.
  **Fairly sure**, 1 paper.

### Rules my papers confirm

- No citation for the paper's own results, measurements, design, insights, challenges, roadmap,
  first-claims and contributions: of 163 sentences with roles OWN_IDEA, OWN_CLAIM, OWN_OBS, ROADMAP
  and DEF, 7 are cited, all at an outside name inside them (5 of 5 papers).
- Verdicts on prior work are not cited; when such a sentence names the work, the citation goes at the
  name (2403 I4.3-I4.4 vs I11.2; 2506 I5.6).
- The introduction of a list whose items come next gets no citation; the items carry it (2403 I2.1
  with First [1] / Second [35] / Third [51]).
- `name`: 1 work, the introducing paper or the official page; GitHub URLs for projects without a paper
  (Torch-Elastic [6], MLC [34], llama.cpp [11]), vendor pages for products.
- `authors`: 1 work right after "Surname et al." (66387 related work "Shin, et al. [57]", "Oh, et al.
  [48]"; 2506 "Engler et al. [15]").
- `study`: 1 work for an unnamed specific study or solution ("such as tensor shape mismatches [22]",
  "Previous work [60] also tries").
- A list gets one slot per item: "e.g., FlexFlow [48], Alpa [55], Galvatron [30]"; "RAID
  optimizations [63], CPU-scalable drive access [45], transparent zero-copy [59], and overlapping
  processing with device access [40]"; the feature list in 66387 I1.7.
- `category` in intros and background: 2-3 representative works is the norm (2403 B3.1, B4.1;
  2501 I2.1, I2.3), within 2-5.
- No citations in abstracts (5 of 5) or the conclusion (1 of 1 shown). Footnotes are cited (66387
  footnote 2).
- First mention in each further section: "group then each" in 2403 B4 (Bamboo and Varuna cited again
  at the start of Background), related work citing intro systems again (3 of 4), baselines cited
  again at their first evaluation mention (2403 §10.2).
- Placement follows the anchor: at the name; after the unnamed-group noun phrase ("Prior studies
  [..] have proposed"); after the claim's clause when an elaboration follows ("frequent updates
  [13, 9] due to ..."); at the sentence end when the claim spans it.
- Back-pointing phrases get no slot: "these approaches", "Both are reactive approaches", "These
  approaches are largely orthogonal" (all uncited).
