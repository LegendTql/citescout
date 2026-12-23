# Group 5 memo: where five 2025 systems papers put their citations

Papers (all read whole):
- `2409.13221.md`: RLHFuse (NSDI 2025): 46 intro + 79 background sentences
- `2505.02146.md`: QiMeng-Xpiler (OSDI 2025): 37 intro + 43 background
- `pdf66664.md`: SODE, on-device data-dependent reads (FAST 2025): 59 intro, background not split out (it sits under a mislabelled "design" heading)
- `pdf172125.md`: Locate3D, UWB localization (NSDI 2025): 41 intro
- `pdf237874.md`: SyzMini, kernel-fuzzing minimization (ATC 2025): 52 intro + 12 background (most of SyzMini's background and part of its intro were extracted as "caption" lines, so they have no ids)

Part A: 369 labels in `group_5_labels.jsonl`. 61 sentences cited, 308 uncited. Of the uncited
ones: 181 OWN, 72 COMMON, 18 COVERED, 18 GENERIC (most of them PDF noise or run-in headings),
8 FORWARD, 1 HEDGED and 10 MISSING (a careful author would have cited).

Plain counts per paper (intro only):

| paper | intro sentences | cited | works cited in total (sum of n) | works per cited sentence |
|---|---|---|---|---|
| RLHFuse | 46 | 8 | 23 | 2.9 |
| QiMeng-Xpiler | 37 | 12 | 27 | 2.3 |
| SODE | 59 | 13 | 26 | 2.0 |
| Locate3D | 41 | 6 | 26 | 4.3 |
| SyzMini | 52 | 8 | 24 | 3.0 |
| total | 235 | 47 (20%) | 126 | 2.7 |

So every intro has 23-27 citation slots, whatever its length. Only 1 sentence in 5 carries
them, but each of those carries 2-3 works on average and up to 11.

How often each role was cited, all sections pooled (cited / all):
FIELD 10/13, PRIOR 16/25, WORLD 11/27, VERDICT 6/27, TECH 7/79, OWN_IDEA 6/65,
OWN_CLAIM 3/36, OWN_OBS 2/44, EXAMPLE 0/15, PROBLEM 0/14, ROADMAP 0/6.

---

## Part B

### 1. Which sentences carry citations? A decision procedure

Apply the steps in order. The first step that fires decides.

**Step 0: the paper's own content is never cited, unless step 1 fires inside it.**
A sentence whose subject is "we", the system's name, "our design/approach/evaluation" or the
paper's own figure, and that states an observation, an idea, a design, a result, a claim to be
first or a roadmap, gets no citation (181 uncited OWN labels, in 5 of 5 papers). The only
exception is step 1.
- Claims to be first are never cited: 2505 I8.1 "To our best knowledge, this work is the first ...",
  pdf66664 I4.16, pdf237874 I5.12 (3 of 3 such sentences).
- The authors' own measurement is not cited even when it is about the field: 2409 B13.1-B13.4,
  2505 B8.1-B8.4, pdf237874 B4.3-B4.7.
- Even "state-of-the-art solutions" in a results sentence is left bare when no name is given:
  2409 I8.3 "Compared to state-of-the-art solutions, RLHFuse improves the throughput up to 3.7×."

**Step 1: an outside artifact named or used in the sentence is cited at its name (any role, own sentences included).**
A named system, tool, model, dataset, benchmark, library, technique or term from outside the paper
gets a citation where the reader meets it. This holds even inside the paper's own design and
results sentences (11 cited OWN_* sentences, 5 of 5 papers):
- model used: 2505 I5.1 "via both LLM (i.e., GPT-4 [20])"
- technique used: 2505 I6.4 "uses MCTS (Monte Carlo Tree Search) [19]"
- substrate: pdf66664 I4.11 "a state-of-the-art storage emulator, NVMeVirt [33]"
- borrowed design: pdf66664 I4.9 "... following the design of prior works [25, 47, 72]"
- baselines and benchmarks in a results sentence: 2505 I7.2 "libraries including cuDNN/cuBLAS [11, 1] and oneDNN [14]"; pdf66664 I4.14 "from the prior work, XRP [77], ... WiredTiger on YCSB [9] C"
- positioning against named competitors: 2409 I5.3 "This is orthogonal to current RLHF frameworks [5, 6, 7] ..."; pdf66664 I4.15 "... as λ-IO [72]"
- dataset in a motivation study: 2409 B11.2 "LMSYS-Chat-1M dataset [23]"
- tool in a motivation study: pdf237874 B4.2 "Syzkaller [15], the most popular kernel fuzzing tool"

What is not cited even though it is named:
- household platforms and languages: CUDA C, HIP, Linux, Linux 5.15, PCIe, NVLINK, NTP, Ubuntu (2505 B1.1, 2409 B8.6, pdf237874 B4.2)
- the testbed's own CPUs and GPUs (2409 §7 "8 NVIDIA Hopper GPUs"; pdf66664 §5 "Intel Xeon Gold 6136")

By contrast, specific hardware components of a prototype are cited to product pages: Raspberry
Pi [63], Intel Realsense [36], NXP SR150 [54], Vicon [83], Zynq board [70] and Intel Optane [23]
(2 of 5 papers; unsure how general this is).

**Step 2: a phrase that points to earlier work is cited right there.**
Phrases such as "many studies", "existing frameworks", "prior works", "recent studies", "a
pioneering study", "an earlier work", "researchers have studied", "some recent papers" and
"numerous optimization techniques". 5 of 5 papers, 12 sentences.
- Singular phrase: 1 work. pdf66664 I2.5 "A pioneering study [64] suggested ..."; pdf66664 I4.2 "learning from an observation made by an earlier work [77]"
- Plural phrase: 2-5 works. 2409 I1.2 "many studies [1, 2, 3] have shown ..."; 2409 I2.1 "existing frameworks [5, 6, 7]"; 2505 B2.1 "Researchers have studied ... [27, 17, 46, 18]"
- Plural phrase with only one work: pdf172125 I3.11 "some recent papers [51]" (1 case)

**Step 3: a FIELD sentence is cited when it makes a checkable claim or lists examples. A bare value judgement is not cited.**
- Uncited openers (3 of 5 papers): 2409 I1.1 "The rise of LLMs marks a revolutionary leap in generative AI."; pdf237874 I1.1 "The reliability and security of an operating system (OS) kernel are of paramount importance."; pdf172125 I1.1 "A swarm of connected nodes is the underlying architecture for many emerging applications."
- Cited (10 of 13 FIELD sentences, 5 of 5 papers). The test: the subject is a technology or class and the verb states traction, adoption, emergence, effectiveness or deployment ("is getting traction for", "has emerged as one of the most effective", "are being increasingly used", "have been deployed in"), or the sentence lists applications or instances.
  - pdf66664 I1.1 "Near- and in-storage computing is getting traction for its advantage in performance, energy efficiency, and scalability [42, 71, 72, 76, 77]." (5 recent systems papers)
  - pdf237874 I3.2 "coverage-guided kernel fuzzing [8, 9, 19, 22, 38, 40, 44] has emerged as one of the most effective approaches" (7)
  - 2505 B3.1 "LLMs such as Codex [21] and StarCoder [31] are being increasingly used to assist in programming."
- The uncited opener is followed by heavily cited example sentences: pdf172125 I1.1 is bare, then I1.2-I1.5 carry 22 works.

**Step 4: a WORLD claim is cited when it is specific and checkable.**
Cited: 11 of 27 WORLD sentences (5 of 5 papers). Examples:
- deployment practice: 2409 I4.3 "it is quite common for PP size to reach a few dozen [15, 16]"
- trend with a time direction: 2409 I3.7 "as the maximum output length of LLMs continues to grow [13, 14]"
- a count: pdf237874 I3.4 "uncovered over five thousand bugs in Linux [43]"
- a date or capability: pdf172125 I2.6 "released for commercial applications in 2002 [19], off-the-shelf UWB sensors can now sense the angle ... [65, 66]"
- a product exists: pdf66664 I3.6 "existing commercial devices that can run such on-device compute [62]"

Not cited:
- the general "growth" premise: 2409 I4.2 and B14.2 "With the explosive/exponential growth in the size of LLMs ..." (2 of 2)
- widely known technical facts: pdf66664 I1.5 "PCIe, whose round-trip time is at a microsecond scale"
- practice from the authors' own deployment: 2409 B11.5 "In practice, it is common to generate over 1,000 samples in each iteration"

**Step 5: TECH exposition is cited once, where the technique or term is introduced. The explaining sentences after it are not cited.**
7 of 79 TECH sentences were cited, all at the first introduction of a named technique, term or
origin (details in §3).

**Step 6: a VERDICT is cited only when the sentence itself names the works it judges.**
If the works were given in an earlier sentence, the verdict ("However, these techniques ...",
"the above transcompilation techniques are not applicable") stays bare: 21 of 27 verdicts were
uncited, 5 of 5 papers.

Cited verdicts carry the bracket on the noun phrase of the concessive clause:
- 2409 I3.6 "Although numerous optimization techniques [8, 9, 10, 11, 12] are proposed ..., they cannot alter ..."
- 2409 I4.6 "Despite that various approaches have been proposed to reduce pipeline bubbles when training individual models [17, 18, 19, 20], the remaining bubbles ..."
- 2409 B17.1 "Other works [18, 20] aim to ...; however, they either violate the synchronous training semantics [18] or rely on specific assumptions [20]."
- a verdict resting on another paper's number: 2505 I3.5 "the translation accuracy only achieves 29.6% [32]"

**Step 7: a continuation is not cited.**
A sentence that goes on describing the work cited in the previous sentence (same paragraph,
same subject, "Specifically, X ...", "It ...", "This approach ...") is not cited again: 18 COVERED
sentences, 5 of 5 papers.
- pdf66664 I2.11 "Specifically, XRP proposed placing compute ..."
- 2409 B16.2 "As shown in Figure 3 (bottom), it divides ..."
- 2505 B2.2-B2.3

**Step 8: a general sentence backed by the next sentence is not cited.**
A topic sentence followed by a cited example or category sentence stays bare: 8 FORWARD cases,
4 of 5 papers.
- 2505 I2.2 "Existing transcompilation efforts fall into three categories ...", followed by one cited sentence per category
- 2409 I4.2 → I4.3
- 2409 B11.1 "This long-tail phenomenon is prevalent ..." → B11.2 (dataset)
- pdf172125 I2.5 → I2.6

**Things that look as if they need a citation but did not get one, and should still not:**
- run-in headings ("RLHF models.", "Generation stage.")
- worked examples (pdf237874 I3.14-I3.18, I4.7-I4.11)
- problem statements derived from the authors' own measurement (2409 I3.1, B10.2)
- the challenges of the authors' own approach (2505 I4.2)

**Things the authors left uncited but a careful author would cite (10 MISSING labels, 5 of 5 papers):**
- a strong claim about a whole body of work: pdf172125 I1.8 "MDS has been the essence of nearly all large-scale localization algorithms"
- a category phrase with no example: pdf172125 I3.8 "A class of solutions for network localization resort to multimodal data"
- named tools on their first mention: pdf237874 I5.10 "SyzVegas ..., CountDown ..., and SyzDirect ..." (cited only in §5.5)
- general claims about the limits of LLMs: 2505 B3.5, B3.7
- a fact that the paper cites later anyway: 2409 B10.5 "the decoding phase ... is memory-bandwidth-bound", cited to [28, 29] in §4
- an outside claim hidden behind a cross-reference: 2409 I3.2 "this data diversity is critical to the robustness of RL training"

A tool should cite these.

### 2. The introduction

**The usual build (5 of 5 papers):**

| ¶ | content | citations |
|---|---|---|
| 1 | context: the field matters, plus its applications or deployments | 0-22 works; the heaviest paragraph in 3 of 5 papers |
| 2-3 | existing approaches: categories, named systems and what they do | the second-heaviest |
| 3-4 | limits of the existing approaches (verdicts) and the problem | cited only when the verdict names the works |
| 4-6 | own insight, design and techniques | almost no citations: only USE of a named technique or model, or CONTRAST |
| 7-8 | evaluation summary | cites named baselines, benchmarks and libraries only |
| last | contributions list | never cited (0 of 5) |

Citation slots per paragraph (cited sentences / sentences (works)):
- RLHFuse: I1 2/7(4), I2 1/3(3), I3 2/7(7), I4 2/6(6), I5 1/6(3), I6-I12 0
- QiMeng: I1 1/3(7), I2 6/8(13), I3 2/6(2), I5 1/3(1), I6 1/4(1), I7 1/3(3), the rest 0
- SODE: I1 1/6(5), I2 6/13(12), I3 1/22(1), I4 5/18(8)
- Locate3D: I1 4/8(22), I2 1/11(3), I3 1/19(1), I4 0
- SyzMini: I3 6/18(18), I4 1/18(5), I5 1/13(1)

So 70-95% of an intro's citation slots fall in its first 2-3 paragraphs.

**Works per sentence, by kind of sentence in the intro:**
- An application or deployment list: one bracket per item, 1-3 works each, 4-11 per sentence.
  - pdf172125 I1.2 "scattered like seeds [37, 79] or carried by insects [7, 8, 38] ... toward border protection [10], animal migration tracking [44], or precision agriculture [23,24,81]" (11)
  - pdf237874 I3.1 "crashes [6, 16, 29], privilege escalation [2, 31] and arbitrary code execution [25, 48]" (7)
  - 2505 I1.1, 7 hardware or cloud items, one bracket each (7)
- A field trend or traction claim: 2-7 works (pdf66664 I1.1: 5; pdf237874 I3.2: 7; 2505 I2.7: 3).
- A category of earlier work: 2-5 (2409 I2.1: 3; 2505 I2.3: 2; pdf66664 I2.2: 4, I2.6: 3).
- Named systems: 1 each (2505 I2.8 4 names → 4; pdf66664 I2.10 2 → 2).
- A claim or fact: 1-3 (2409 I3.7: 2, I4.3: 2; pdf237874 I3.10: 1; pdf66664 I2.4: 1).
- A verdict naming a class: 4-5 (2409 I3.6: 5, I4.6: 4).
- USE or CONTRAST in the second half: 1-3.

**Why an intro cites many works although it is mostly about the paper.** The first third of an
intro is not about the paper. It sets the context and surveys existing work. Its sentences are
FIELD, WORLD and PRIOR, which are cited at high rates (10/13, 11/27 and 16/25) and with several
works each, because of three habits:
1. lists of applications or instances, with one bracket per item (3 of 5 papers)
2. "existing X [a, b, c]" phrases, with 3-5 works per phrase (5 of 5)
3. verdict sentences that name the class they criticise, with 4-5 works (2 of 5)

On top of that, the paper's half of the intro still cites every named outside artifact
(technique, model, emulator, baseline, benchmark). That adds 3-8 slots per paper. A tool that
gives 1 work per claim, skips application lists, or skips named baselines in the results
paragraph will end up with about a third of the 23-27 slots these intros have.

### 3. Background and motivation

- **Explaining an existing technique: cite once, at the sentence that introduces the named technique, algorithm or term.** The following explanatory sentences are uncited (72 of 79 TECH sentences uncited; 3 of 3 papers with a background section).
  - 2409 B2.1 "model alignment using the PPO algorithm [21]"; the eight sentences after it about the PPO models (B3.2-B3.10) are uncited.
  - 2409 B15.2 "the most commonly used 1F1B pipeline schedule [18]" (the bubble formula itself is uncited); B16.1 "Interleaved 1F1B scheduling [15] is proposed to mitigate ..."
  - pdf237874 B1.1 "Fuzzing is an automated software testing technique first introduced by Miller [34]." The definition is then backed by a survey: B1.2 "[14, 33]".
- **Textbook definitions can stay uncited when a closing sentence gives examples instead.** 2409 B8.3-B8.8 define DP, TP and PP without a citation. B8.9 then cites the systems that use them all: "such as Megatron-LM [15] and MegaScale [16] in pre-training [15] as well as ReaLHF [6] and HybridFlow [5]". (1 paper; unsure.)
- **A concept credited in the intro is not re-cited in the background's long exposition.** RLHF [4] is cited in the intro and its caption, and the background (B3-B7) explains RLHF with no citation. This differs from named systems, which are re-cited per section (§7).
- **A paragraph-opening "Researchers have studied X [..]" sentence carries the body of work.** The rest of the paragraph explains and judges it without citations: 2505 B2.1 [27, 17, 46, 18], then B2.2-B2.6 bare.
- **Motivation measurements cite the dataset and the tool used, and nothing else.**
  - Cited: 2409 B11.2 LMSYS-Chat-1M [23]; pdf237874 B4.2 Syzkaller [15].
  - Not cited: the authors' own internal model or traces (2409 B12.1 "a proprietary model"), the kernel version (Linux 5.15) and the LLM used (2505 B4.1 "GPT-4", already cited in the intro).
  - 3 of 3 papers with motivation studies.
- **A trend that makes the problem urgent is cited at the end of the motivation**, with the intro's sources repeated and one added: 2409 B13.5 "As user applications increasingly demand lengthy outputs [13, 14, 24]".
- **Verdicts inside the background follow §1 step 6**: 2409 B17.1 is cited (it names the works), B16.3-B16.4 and B18.2-B18.3 are not.

### 4. Related work

- **Organisation.** Paragraphs open with a run-in topic label: "RLHF training systems.", "Rule-based approaches.", "Near-Storage Computing.", "Infrastructure-based systems:", "Kernel Fuzzing." (5 of 5). There are 3-4 labelled paragraphs, plus at times a summary paragraph (2505).
- **The topic sentence** is one of two kinds:
  - (a) an uncited general sentence: 2409 "As RLHF gradually becomes the primary approach ..., many frameworks are specifically designed for RLHF training."; "LLM training has been studied by many works from various aspects."; pdf237874 "There are some research work to accelerate kernel fuzzing."
  - (b) a class sentence with 3-8 works at sentence end: 2505 "using expert-defined rules [13, 5, 7, 47]"; 2409 "Many systems focus on optimizing the LLM generation performance [9, 30, 10, 12, 48]"; pdf237874 "A number of research work [5, 8, 9, 11, 17, 18, 39, 45] has been devoted to ...". Kind (b) appears in 5 of 5 papers.
- **Taxonomy sentences** (2 of 5): one long sentence that splits a field by application or hardware, with a bracket per sub-class.
  - pdf66664: "revisited with SSDs ... [8, 11, 15, 17, 30, 35, 64, 67], for applications such as database operations [7, 10, 26, 69], graph processing [28, 40, 50], file systems [4, 48, 73], and deep learning [34, 38, 43] with ... FPGAs [18, 61, 66], and ASICs [41, 42, 45, 49, 63]" (about 30 works)
  - pdf172125: "Motion tracking cameras (OptiTrack [1], Vicon [3]), passive markers (ARTags [41, 55], AprilTags [39, 87, 93]), and beacon-based solutions (UWB [57, 60, 75], ...)"
- **Single-work sentences**: "Name [n] verb ...", one work per sentence, with the bracket right after the name (5 of 5). Examples: "OpenRLHF [38] uses Ray [47] ... vLLM [8]"; "Horus [32] improves ..."; "SALMA [29] uses only one anchor ...". When two works do the same thing, they share a sentence: "Splitwise [49] and DistServe [28] split the prefill and decoding phases".
- **The closing positioning sentence is never cited** (every paragraph in 5 of 5 papers). It takes one of two forms:
  - a verdict on the class: "These solutions do not consider subtask-level optimization opportunities ..."; "These works are orthogonal to RLHFuse ..."
  - a contrast: "In contrast, Locate3D is an infrastructure-free system ..."; "Different from these existing work, our work SyzMini ..."
- **A name already cited in the same paragraph is bare when it is contrasted again**: pdf172125 "Unlike Cappella [51], ..." is cited, but pdf66664 "Delilah proposes ..." after "Delilah [18]" is not.
- **Origins in related work**: pdf237874 "Zeller et al. [47] first propose the concept of delta debugging"; pdf66664 "The research on in-storage computing has a long history, predating the invention of SSDs [3,22,31,60]" (classic 1997-1998 works).

### 5. Design, implementation, evaluation

What is cited (5 of 5 papers):
- **The substrate the system is built on**: 2409 "We implement RLHFuse based on Megatron-LM [15]"; pdf66664 "NVMeVirt [32,33] is a recently developed software-based emulator"; pdf237874 "in Syzkaller (commit 1759857fa9bd [15])".
- **Techniques integrated or followed**: 2409 "continuous batching [9], prefix sharing [10], and chunked-prefill [40]", "Generalized Advantage Estimation [41]", "following the approach in ReaLHF [6] and HybridFlow [5]", "Inspired by the bi-directional pipeline schedule [19] from Chimera"; pdf237874 "by following Healer [40]".
- **Classic algorithms or results applied**: "simulated annealing [31]" (1983); "Laman's condition [42]" (1970); "the Minimum Spanning Tree problem found in graph theory [28]"; "the rotation matrix [76]"; "Roll, Pitch and Yaw [89]"; "a BM25 search engine [45]". Kruskal's algorithm, however, is uncited (pdf172125 §2.2.1).
- **"X is well-studied" sentences get 2-4 works**: 2409 §4.2 "the simulation technique for LLM training [25, 26] and inference [27, 28] is well-studied"; §6 "Optimizing the parallel strategy for LLM training task is a well-studied problem [26, 15, 34, 6]".
- **Tools and libraries used**: MPI [36] (a paper), NCCL [37] (GitHub), numactl [12] (a man page), Syzlang [42] (a doc page), MPK [46] (kernel docs).
- **Evaluation method**: pdf237874 "Following the general guidelines for fuzzing evaluation [24, 37]" and "These two metrics are widely used in evaluating fuzzing techniques [4,7,41]"; 2409 "we measure the sample throughput following previous work [7]" and "following the LLaMA technical report [45]".
- **Baselines**, cited where introduced, usually in a bullet list or an inline list: DeepSpeed-Chat [39], ReaLHF [6], PPCG [47], HIPIFY [7], Cappella [51], ULoc [94], SyzVegas [44], CountDown [3], SyzDirect [41]. They are re-cited in figure captions and when re-introduced in a new subsection (Locate3D §5.1.1 and §5.3.1).
- **Models, datasets and benchmarks** where introduced: "the LLaMA models [43]", "HH-RLHF [44] dataset", "YCSB [9]", "WiredTiger [57]", "NYC transportation dataset [59]", "GPT [36], LLaMA-2 [44], DAT [51], BERT [23], ResNet [25], MobileNet [26], VGG [42]" (2505, the models whose shapes form the benchmark: one bracket each).
- **Ground-truth equipment and prototype hardware**: Vicon [83], AprilTags [87], Raspberry Pi 3 [63], Intel Realsense T261 [36], NXP SR150 [54], "Zynq ZCU120 development board [70]".
- **Security context**: a list of CVE entries, "[24, 51–56]" (pdf66664 §3.5).

What is never cited (5 of 5):
- the system's own algorithm steps, parameters, thresholds and design rationale
- testbed specifications (GPU counts, network, CPU model, OS version)
- the paper's own numbers and results
- the paper's own baseline variant ("RLHFuse-Base", "Syzkaller–")
- research questions and metric definitions the authors coin themselves (2505 "Computation accuracy is introduced in this paper")

Baselines that are GPT-4 or o1 prompting are named without a citation in the evaluation, having
been cited in the intro (2505 §6).

### 6. Placement inside a sentence

1. **At the name.** For every named system, tool, model, dataset or product, the bracket goes right after the name, one bracket per name, also in "X [a] and Y [b]" and "such as A [a], B [b], C [c]" (5 of 5; e.g. 2409 B2.2, B8.9; 2505 I1.1, I2.8; pdf66664 I2.10).
   - Exception (1 case): 2505 I2.4 "For example, a CUDA-to-FPGA translator, i.e., FCUDA, defines a set of transformation rules ... [37]" puts it at sentence end.
   - Exception (1 case): pdf66664 I2.6 "most recent studies [42,61,72] such as λ-IO or Insider": the names that follow a cited class phrase get no brackets of their own.
2. **At the class or "prior work" noun phrase, even mid-sentence before the verb**: "many studies [1, 2, 3] have shown", "existing frameworks [5, 6, 7] have proposed", "Other works [18, 20] aim to", "numerous optimization techniques [8, ...] are proposed" (4 of 5).
3. **At the term being introduced**: "coverage-guided kernel fuzzing [..] has emerged"; "often referred to as influence relation [8, 13, 17, 35, 40]"; "a workload pattern named resubmission of I/Os [77]"; "guided by the scaling law [22]" (4 of 5).
4. **At the end of the clause that states the outside claim**, when the sentence has a second clause that is the authors' own: 2409 I3.7 "as the maximum output length of LLMs continues to grow [13, 14], this long-tail phenomenon will become more significant"; 2409 I4.6; pdf172125 I2.6 (two clauses, two brackets) (3 of 5).
5. **At sentence end** when the whole sentence is the outside claim or category description: 2505 I2.3, I2.7, B2.1; pdf66664 I1.1, I2.2, I2.4; 2409 I4.3 (5 of 5).
6. **Right after a number from another paper**: 2505 I3.5 "only achieves 29.6% [32]".
7. **After an author name for an origin**: pdf237874 B1.1 "first introduced by Miller [34]"; "Zeller et al. [47] first propose".
8. **Items of a list each get their own bracket**, even when the list has 4-7 items (pdf172125 I1.2: five brackets; I1.5: four). Several works for one item go in one bracket.
9. **One limitation clause per work** inside a cited verdict: 2409 B17.1 "... violate the synchronous training semantics [18] or rely on specific assumptions [20]".

### 7. Repeats

- **Re-cite when a new sentence takes something new from the work, even in the same paragraph**:
  - pdf66664 I2.10 "XRP [77]" → I2.12 "a workload pattern named resubmission of I/Os [77]" (a coined term)
  - pdf237874 I3.3 "Syzkaller [15]" → I3.11 "it adopts a one-by-one minimization strategy [15]" (a fact about the tool)
  - 2409 B17.1, inside one sentence
  - 3 of 5 papers.
- **Re-cite the competitor set in the intro's positioning sentence**: 2409 I2.1 [5,6,7] → I5.3 "orthogonal to current RLHF frameworks [5, 6, 7]".
- **Re-cite a named system at its first mention in each section**, and often at every new paragraph that introduces it as a referent (5 of 5):
  - Megatron-LM [15]: 2409 I4.3, B2.2, B8.9, B16.1, §6 twice
  - StarCoder [31]: 2505 I2.8 and B3.1
  - Syzkaller [15]: pdf237874 I3.3, I3.11, B4.2, §4.3, Fig 2
  - XRP [77]: in SODE nearly every paragraph that brings it up (§1, §2, §3.1, §3.3, the Fig 4 caption, §6, §7)
- **Re-cite the same fact in the background when the intro already cited it**: 2409 I3.7 [13,14] → B13.5 [13,14,24]; I4.3 [15,16] → B2.2 [15,16].
- **No re-citation**:
  - continuation sentences with the same subject (18 COVERED)
  - possessives and short back-references: "XRP's verifier", "In Chimera, the bi-directional pipeline ..." after "Chimera [19]" in the previous paragraph of the same subsection, "λ-IO's design choice"
  - summary verdicts using "existing systems" (2409 B18.3)
  - once a concept (not a named system) has been credited in the intro, its exposition in the background (RLHF)
  - the closing positioning sentence of a related-work paragraph
- **Unsure**: whether "each new paragraph" or "each new section" is the right granularity for named systems. SODE re-cites XRP within the same section in different paragraphs; RLHFuse does not re-cite Chimera across two adjacent paragraphs of §5.1 but does in §5.2.

### 8. Kinds and numbers of works

| sentence role / reason | kind of works | how many | evidence |
|---|---|---|---|
| FIELD traction or effectiveness | recent systems papers from top venues (not surveys), at times plus a tool repo | 3-7 | pdf66664 I1.1 (5), pdf237874 I3.2 (7), 2505 I2.7 (3) |
| FIELD application list | any papers in the application area (Nature, MobiCom, IEEE journals, workshops, a company page), self-citations common | 1-3 per item, 4-11 per sentence | pdf172125 I1.2-I1.5, pdf237874 I3.1 |
| WORLD deployment examples | product pages (hardware, cloud providers) plus a paper where one exists (TPU) | 1 per item | 2505 I1.1 |
| WORLD trend in model capability | vendor product announcements (OpenAI) and model tech reports | 2-3 | 2409 I3.7, B13.5 |
| WORLD practice or configuration | systems papers that report the practice | 2 | 2409 I4.3 |
| WORLD count or date | dashboard, consortium report, datasheet | 1 each | pdf237874 I3.4, pdf172125 I2.6 |
| WORLD fact about hardware internals | one recent paper describing it | 1 | pdf66664 I2.4 |
| PRIOR category | systems papers of that category, recent ones mostly | 2-5 | 2409 I2.1, 2505 I2.3, pdf66664 I2.2 |
| PRIOR named | the origin paper; a GitHub repo for tools without a paper (C2Rust, cxgo, HIPIFY, Syzkaller, AFL, Trinity) | 1 per name | 2505 I2.8, pdf66664 I2.10 |
| PRIOR described unnamed study | the origin paper | 1 | pdf66664 I2.5 |
| TECH origin | the classic origin paper (PPO, Kaplan scaling law, simulated annealing 1983, Laman 1970); at times a survey (MCTS) or a manual (BANG C guide, eBPF docs) | 1 | 2409 B2.1, B8.2, 2505 I6.4, I3.3 |
| TECH definition | a survey plus a classic paper | 2 | pdf237874 B1.2 |
| term in use | the works that use the term | 5 | pdf237874 I4.5 |
| VERDICT naming a class | systems papers of the class | 4-5 | 2409 I3.6, I4.6 |
| VERDICT number | the paper reporting the number | 1 | 2505 I3.5 |
| USE (model) | tech report or a paper about the model (inconsistent: GPT-4 is cited to the tech report [15] in one place and to "Sparks of AGI" [20] in another) | 1 | 2505 I2.8, I5.1 |
| USE (library) | vendor product page or repo | 1 per library | 2505 I7.2 |
| USE (dataset / benchmark) | the dataset or benchmark paper; a web page for open data | 1 | 2409 B11.2, pdf66664 I4.14, pdf172125 §5 |
| CONTRAST | the competitor systems' papers | 1-3 | 2409 I5.3, pdf66664 I4.15 |

Recent works dominate in field, category and verdict slots (mostly 2019-2024). Classic works appear
only for origins: PPO 2017, Kaplan 2020, simulated annealing 1983, Laman 1970, Active Disks 1997-98,
delta debugging 2002, Miller's fuzzing.

### 9. Anything else a tool must know

- **Captions are cited in 4 of 5 papers**, always for a named outside work shown in the figure or table:
  - 2409 "Figure 1: RLHF workflow [4] ..." and "Figure 3: The timeline of 1F1B [18] and interleaved 1F1B [15] ..."
  - pdf66664 "Table 1 ... reported from XRP [77] ... NVMeVirt [33]"
  - pdf172125 "Figure 15: ... infrastructure baseline [94]"
  - "Fig. 7: Throughput of WiredTiger with YCSB [9]"
- **Footnotes and URLs**: the paper's own code URL is given as a footnote or inline URL without a reference (2409 FlexFusion footnote; pdf66664 I4.18). SyzMini instead cites its own repository as reference [1] (I5.6, and the abstract "available at [1]"). Outside tools without a paper are cited as references whose entry holds the URL (GitHub, vendor pages, man pages, dashboards). None of the five papers puts outside URLs in footnotes.
- **Abstracts carry no citations**, except a self-artifact "[1]" in SyzMini (1 of 5). Discussion sections cite sparingly, for named outside items only (pdf237874 §6 "generating system call description [8, 9, 39], mutating the seeds [13, 40] ...").
- **Self-citations** are frequent in Locate3D's application lists (Garg/Roy works in I1.2, I1.5) and absent in the others' intros.
- **References for named tools are often repositories or vendor pages, not papers**: 14 of the 52 cited references in QiMeng-Xpiler are URLs. A tool that only searches scholarly indexes will miss these slots.
- **Products and hardware components** are cited to vendor pages or datasheets: Samsung SmartSSD, Qorvo DWM1000, Intel Optane.
- **One work stands for a whole system family in a list**: "Megatron-LM [15] ... in pre-training [15]" (the same reference twice in one sentence).
- **Bullet lists of baselines** (2409 §7.1) cite each baseline at its name in its own bullet.
- **PDF extraction noise** (author footnotes, affiliations, figure text) shows up as id'd sentences. A tool should skip it, not cite it.

---
## Part C: comparison with `current_rules.md`

### Rules my papers contradict, or cases the rules miss

1. **Application, consequence and deployment lists in FIELD/WORLD sentences: per-item slots, not "one slot (the claim)".** *(Sure. 3 of 5 papers. Probably the largest single cause of thin intros.)*
   - Current rule: "A general claim illustrated by a list whose items are only its subject gets one slot (the claim)", or one slot per item only when the items are names or techniques "that each have their own literature".
   - What the papers do: they give each application or consequence item its own bracket with 1-3 works, even though the items are application areas, not techniques.
   - Evidence: pdf172125 I1.2 "scattered like seeds [37, 79] or carried by insects [7, 8, 38] ... border protection [10], animal migration tracking [44], or precision agriculture [23,24,81]" (5 brackets, 11 works); I1.3 (2 brackets, 4 works); I1.5 (4 brackets, 6 works); pdf237874 I3.1 "crashes [6, 16, 29], privilege escalation [2, 31] and arbitrary code execution [25, 48]" (7 works); 2505 I1.1 (7 items, 7 brackets: hardware plus the cloud companies Microsoft [10], Google [6], Amazon [4]).
   - Suggested rule: in a context or motivation sentence, each item of an "applications such as / consequences such as / e.g., deployed by" list is an example slot with 1-3 works.

2. **A FIELD traction or adoption sentence is a category slot (3-7 representative recent systems papers), not a claim slot (1-3 works with an abstract quote).** *(Fairly sure. 3 of 5 papers.)*
   - Evidence: pdf66664 I1.1 "Near- and in-storage computing is getting traction for its advantage in performance, energy efficiency, and scalability [42, 71, 72, 76, 77]" (5 recent ISCA/FAST/OSDI/ASPLOS systems, none of whose abstracts states "getting traction"); pdf237874 I3.2 "coverage-guided kernel fuzzing [8, 9, 19, 22, 38, 40, 44] has emerged as one of the most effective approaches" (7, bracket at the term); 2505 I2.7 "The data-driven approaches ... have emerged recently [16, 50, 41]" (3).
   - Under the current rules these become claims (at most 3, written only with a quote) or get nothing. The papers cite them as examples of the field.

3. **A prior-work phrase inside a verdict sentence still gets a slot.** *(Sure. 2 of 5 papers, 3 sentences.)*
   - Current rule: inside the paper's own sentences (which include "its verdicts on prior work"), "only an outside name, technique or category gets a slot". A "prior_work" phrase is not in that list.
   - What the papers do: verdicts introduced by "Although / Despite / Other works ..." cite the class they judge, with 4-5 works, on the noun phrase of the concessive clause.
   - Evidence: 2409 I3.6 "Although numerous optimization techniques [8, 9, 10, 11, 12] are proposed ..., they cannot alter the inherent long-tail phenomenon"; I4.6 "Despite that various approaches have been proposed to reduce pipeline bubbles when training individual models [17, 18, 19, 20], ..."; B17.1 "Other works [18, 20] aim to ...; however, they either violate ... [18] or rely on specific assumptions [20]".
   - Suggested rule: a verdict sentence is uncited only when its subject points back to works already cited ("these techniques", "the above approaches": 21 of 27 verdicts). When the verdict sentence itself introduces the works, they get a prior_work slot.

4. **"Never in figure and table captions" is contradicted by 4 of 5 papers.** *(Sure about the papers. The rule was set by the owner, so this is reported, not proposed as a change.)*
   - Captions cite the named outside work they show: 2409 "Figure 1: RLHF workflow [4]", "Figure 3: The timeline of 1F1B [18] and interleaved 1F1B [15]", "Figure 6: ... used in Chimera [19]"; pdf66664 "Table 1: ... reported from XRP [77] ... NVMeVirt [33]", "Fig. 7: Throughput of WiredTiger with YCSB [9]"; pdf172125 "Figure 15: ... infrastructure baseline [94]", "Figure 11: ... AprilTags [87]"; pdf237874 "Figure 2: ... Syzkaller [15] ... Syzlang [42]".
   - They are always names, never claims.

5. **"A general term or category is cited once in the paper" is contradicted for categories of prior work.** *(Fairly sure. 3 of 5 papers.)*
   - What the papers do: the same category is cited again in the intro, the background and the related work, each time with a partly different set of representative works.
   - Evidence: pipeline-bubble methods appear in 2409 I4.6 [17, 18, 19, 20], then B17.1 [18, 20], then RW "[17, 50, 51, 20]". LLM generation optimizations appear in I3.6 [8-12], then RW [9, 30, 10, 12, 48]. Search-based synthesis appears in 2505 I2.5 [38], [49], then B2.1 [27, 17, 46, 18], then RW. Kernel fuzzing improvements appear in pdf237874 I3.2, then RW [5, 8, 9, 11, 17, 18, 39, 45], then §6 [8, 9, 39], [13, 40], [20].
   - The rule does hold for textbook concepts and techniques: RLHF and PPO are credited once and explained uncited afterwards.
   - Suggested rule: re-cite a prior-work category at its first appearance in each section, as named systems are.

6. **The category filter ("at least 50 citations each, most-cited first") does not match fast-moving systems fields.** *(Medium.)*
   - What the papers do: the works cited for the closest category are the direct competitors, often 2024 arXiv preprints or this year's papers.
   - Evidence: 2409 I2.1 / I5.3 "existing frameworks [5, 6, 7]" = HybridFlow (arXiv 2024), ReaLHF (arXiv 2024) and PUZZLE (ATC 2024); pdf237874 I3.2 includes SyzGen++ (2025); pdf66664 I1.1 cites ISCA'23, ASPLOS'24, FAST'23, FAST'24 and OSDI'22.
   - Suggested rule: when the category is the paper's own problem area, take the newest directly competing systems regardless of citation count. The ≥50 filter fits only older, broader categories, which these papers do cite with classics (in-storage computing "[3, 22, 31, 60]", 1997-1998).

7. **Claims are often backed by sources whose abstract does not state the claim: product pages, datasheets, dashboards, or the body of a systems paper.** *(Medium. 4 of 5 papers.)*
   - Evidence: 2409 I3.7 "maximum output length of LLMs continues to grow [13, 14]" (OpenAI product pages); I4.3 "it is quite common for PP size to reach a few dozen [15, 16]" (Megatron-LM and MegaScale configurations, not their abstracts); pdf172125 I2.6 (FiRa report, Qorvo datasheets); pdf237874 I3.4 "over five thousand bugs [43]" (syzbot dashboard); pdf66664 I2.4 "an SSD is a separate computer system with processors and memory ... [65]" (LeaFTL).
   - The "quote from the abstract" gate is safe, but it will leave most WORLD claims of this kind for the author.
   - Suggestion (unsure): allow non-paper sources (vendor pages, datasheets, dashboards) as the sources of claims and facts, and send them to the report rather than discarding them.

8. **"following / inspired by / as in prior work" inside the paper's own sentences means the specific works followed, without search padding.** *(Medium. 3 of 5 papers.)*
   - Current rule: the prior_work reason would add "related works found by search ... up to 5".
   - What the papers do: they cite exactly what was followed.
   - Evidence: pdf66664 I4.9 "following the design of prior works [25, 47, 72]"; 2409 §7 "Following previous work [7], we choose the LLaMA models" (1 work) and "following the LLaMA technical report [45]"; 2409 §3 "following the approach in ReaLHF [6] and HybridFlow [5]"; pdf237874 §5.2 "Following the general guidelines for fuzzing evaluation [24, 37]".
   - Suggested rule: in an own sentence, prior_work with a following/inspired-by verb is filled only with the works the paper names or cites nearby. If none can be identified, list it for the author.

9. **A back-reference to a set cited earlier in the same section, but not in the previous sentence, re-cites that same set.** *(Medium. 1 clear case, plus SODE's repeated re-citing of XRP and λ-IO.)*
   - Current rule: only phrases pointing back to the previous sentence's works get no slot. Anything else would become a fresh prior_work slot with search padding.
   - Evidence: 2409 I5.3 "This is orthogonal to current RLHF frameworks [5, 6, 7] ...", three paragraphs after I2.1 "existing frameworks [5, 6, 7]": the same three works, nothing new.
   - Suggested rule: a positioning sentence that names "current X frameworks" after X was cited in the same section repeats those citations instead of searching.

10. **Household platforms, languages, standards and the testbed's hardware are not cited.** *(Medium. 4 of 5 papers.)*
    - Current rule: "name" covers "platform, standard".
    - Not cited in the papers: CUDA C and HIP (2505 B1.1), NVLINK and RoCEv2 (2409 B8.6, §7), PCIe (pdf66664 I1.5), Linux 5.15 (pdf237874 B4.2), NTP and UDP (pdf172125 §4), the testbed GPUs and CPUs ("8 NVIDIA Hopper GPUs", "Intel Xeon Gold 6136").
    - Cited: less familiar platforms (BANG C → developer guide [2]; Cambricon MLU [3]; GraphCore IPU [9]) and specific prototype components (Raspberry Pi [63], NXP SR150 [54], Zynq board [70], Intel Optane [23]).
    - Suggested rule: skip names a systems reader knows without a reference, and testbed machines. Cite unfamiliar platforms and prototype components to vendor pages.

11. **Pure value-judgement openers and generic growth premises stay uncited.** *(Medium. 3 of 5 openers, 2 of 2 growth premises.)*
    - Evidence: 2409 I1.1 "The rise of LLMs marks a revolutionary leap in generative AI."; pdf237874 I1.1 "... are of paramount importance."; pdf172125 I1.1; 2409 I4.2 and B14.2 "With the explosive/exponential growth in the size of LLMs ...".
    - The rules have no explicit "too generic to cite" test. A claim slot would fire here, but the papers cite the next sentence instead (FORWARD).
    - Suggested test: a FIELD sentence with no checkable predicate (no adoption, effectiveness, deployment or trend verb with an object) gets no slot.

12. **Textbook techniques explained in the background are often uncited.** *(Low to medium. 1-2 of 5 papers.)*
    - Current rule: "technique" gives one origin at first use.
    - What the papers do: 2409 B8.3-B8.8 define data, tensor and pipeline parallelism with no citation (examples of systems follow in B8.9); B5.3-B5.5 prefill/decode, B3.6 KL regularisation, the KV cache in §4.2 and Kruskal's algorithm (pdf172125 §2.2.1) are all uncited.
    - Named, attributable techniques are cited (PPO [21], 1F1B [18], interleaved 1F1B [15], simulated annealing [31], MCTS [19], Laman's condition [42]).
    - Suggested rule (unsure): cite the origin when the technique has a recognisable inventor or paper name. Allow skipping generic course-level concepts (DP/TP/PP, prefill/decode, KV cache).

13. **A term "often referred to as X" is backed by several works that use it, not by one origin.** *(Low. 1 case.)*
    - pdf237874 I4.5 "often referred to as influence relation [8, 13, 17, 35, 40]".

14. **Caps.** *(Low.)*
    - A related-work taxonomy sentence can carry about 30 works (pdf66664 RW "revisited with SSDs [8 works], for applications such as database operations [4], graph processing [3], file systems [3], and deep learning [3] with ... FPGAs [3], and ASICs [5]"). One related-work bracket holds 8 (pdf237874 "[5, 8, 9, 11, 17, 18, 39, 45]").
    - The intro maxima fit the caps: at most 7 per slot (pdf237874 I3.2) and 11 per sentence (pdf172125 I1.2). The caps of 7 per slot and 15 per sentence fit intros and background, but are tight for related-work topic sentences.

### Rules my papers confirm

- **No citation for the paper's own results, design, insights, challenges, claims to be first, roadmaps, contributions, or verdicts on just-described work.** 5 of 5 papers; 181 OWN labels, 0 exceptions except outside names inside them. Claims to be first: 3 of 3 uncited (2505 I8.1, pdf66664 I4.16, pdf237874 I5.12).
- **Inside own sentences, only outside names, techniques or categories get a slot**: 11 cited OWN_* sentences, all for a named model, tool, baseline, benchmark or library (2505 I5.1, I6.4, I7.2; pdf66664 I4.11, I4.14). Exception: item 3 above.
- **The introduction of a list whose items come next is uncited, and the items are cited**: 2505 I2.2 "fall into three categories", then I2.3-I2.8 cited.
- **name → 1 work, the origin paper or its official page.** 5 of 5. GitHub repositories and vendor pages are common: C2Rust, cxgo, HIPIFY, Syzkaller, AFL, NCCL, Samsung SmartSSD.
- **study → 1**: pdf66664 I2.5 "A pioneering study [64]", I4.2 "an earlier work [77]".
- **authors → 1**: pdf237874 B1.1 "first introduced by Miller [34]", RW "Zeller et al. [47]".
- **technique → 1 origin, at first introduction**: 2409 B2.1 PPO [21], B8.2 scaling law [22], B15.2 1F1B [18], §5 simulated annealing [31].
- **prior_work → 2-5 for plural phrases** (3, 3, 4, 3, 4, 4, 5 in my papers), with any named members inside the bracket (pdf66664 I2.6 "most recent studies [42,61,72] such as λ-IO or Insider").
- **"these methods" back-references get no slot**: 18 COVERED sentences, 5 of 5 papers.
- **A list of names gets one slot per item, one bracket per name**: 2409 B2.2, B8.9; 2505 I2.8; pdf66664 I2.10.
- **Never in the abstract** (5 of 5; the only bracket is SyzMini's own repository).
- **A work is re-cited where the sentence takes something new from it; a name is re-cited at its first mention in each section**: pdf66664 I2.12 (a coined term); pdf237874 I3.11 (a tool fact); Megatron-LM, Syzkaller and StarCoder re-cited per section. The papers sometimes go further and re-cite per paragraph (SODE with XRP).
- **Fact → 1 source, only for a number that source states**: 2505 I3.5 "29.6% [32]".
- **Anchor placement at the name, the term, or the end of the claim's clause**: 5 of 5. My papers add three anchors: the class noun phrase mid-sentence ("many studies [..] have shown"), right after a borrowed number, and after an author name.
