# Group 4, Task TERMS: memo

Papers, each read in full:
- ServerlessLLM (OSDI'24, `2401.14351`): 79 labels
- Minder (NSDI'25, `2411.01791`): 57 labels
- SVT with exponential noise (VLDB'24, `2407.20068`, a differential-privacy theory paper): 55 labels
- Stragglers in LLM training (OSDI'25, `2505.05713`): 74 labels

That makes 265 labels: 261 first mentions (in I, B or D) plus 4 later mentions where the citation arrives late. Those 4 are marked `"first": false`.

**Caveat on `2505.05713`.** Its citation brackets come through empty (`[]`) and its reference list is missing. So for that paper I know *whether* each mention is cited, but not *what* is cited. Its 23 cited labels carry `n: null`, `works: ""` and `works_known: false`. All statements below about works, counts and years use the other three papers only.

**Extra field `attach`.** Each label also says where the bracket sits:
- `term`: right after the term;
- `named`: on a named instance or user of the term in the same clause ("X, such as A [1]");
- `clause`: at the end of a clause that makes a claim about the term;
- `none`: no bracket for this term.

## 1. Which terms are cited at their first mention?

Overall, 77 of 261 first mentions are cited (30%).

| Breakdown | Cited / total |
|---|---|
| Section I | 20/62 |
| Section B | 30/88 |
| Section D | 27/111 |
| Level: course | 14/76 (18%) |
| Level: field | 44/149 (30%) |
| Level: niche | 15/31 (48%) |
| Level: other_field | 4/5 |
| Use: listed | 31/59 (53%) |
| Use: mentioned | 22/81 |
| Use: core | 7/31 |
| Use: used | 9/42 |
| Use: explained | 8/48 (17%) |
| Type: category | 26/45 |
| Type: technique | 27/84 |
| Type: concept | 9/79 |
| Type: phenomenon | 7/23 |
| Type: protocol | 2/11 |

**Rule 1.1. Level and use decide little; what the sentence does with the term decides.** I tried a rule built only on level, use and type, plus "cited before → no". It gets 77% right, against 70% for "never cite". Where the 77 cited first mentions put their bracket:
- 16 on a named instance or user of the term (`named`);
- 12 on a claim about the term (`clause`);
- 49 on the term itself. 31 of these 49 are items of a list.

**Rule 1.2. A course-level term is cited for itself in only 6 of 76 cases.** The other 8 cited course-level mentions carry a bracket that serves something else:
- 5 sit on a named instance: search engines → Bing, mmap → Safetensors, key-value store → etcd/ZooKeeper, greedy algorithm → DistTrain, heatmap → Pingmesh;
- 2 are applications of the paper's own technique (feature selection, twice);
- 1 is a cause claim (garbage-collection stalls).

The 6 genuine cases:
- 4 are in Minder's design, all methods from statistics or ML used as a step of a networking paper: Z-score, decision tree, Euclidean distance, LSTM;
- 1 is a problem formulation (multiway number partitioning, in Stragglers);
- 1 is ECN, which shares one spec bracket with CNP.

Course-level terms from the paper's own discipline are almost never cited for themselves: 2 of about 60, both exceptions listed above (ECN, multiway number partitioning):
- ServerlessLLM: 0 of 28 (caching, RAID, mmap, page cache, memory pool, fragmentation, dynamic programming, PCIe, ...);
- SVT: 0 of its own mathematical tools at first mention (CDF, Lipschitz condition, law of large numbers, convolution, FFT);
- Stragglers: garbage collection, Clos topology, memory leak, Pearson correlation and linear model are all bare.

Examples:
- "To identify the most sensitive metrics, Minder utilizes the Z-score [23], because it depicts the dispersion of data distribution." (Minder D23.2, cited)
- "We utilize pinned memory to eliminate redundant data copying between DRAM and GPU." (ServerlessLLM D17.6, bare, although a reason is given)
- "Figure 11 shows the Pearson correlation factor for a pipeline stage in each straggling job" (Stragglers D62.5, bare)

**Rule 1.3. Field-level terms that a sentence explains stay bare (27 of 32).**
- "Data parallelism (DP) operates by splitting data equally among GPUs ..." (Minder D3.1). It is bare because Megatron-LM was cited one sentence earlier.
- "The Laplace mechanism is one of the most classic additive-noise mechanisms ..." (SVT B9.1). It is never credited.
- "PP partitions the model across multiple workers ..." (Stragglers B4.1). It was cited in the introduction.

The 5 explained field-level terms that are cited each carry a claim or belong to the paper's narrow area: KV cache [42, 56], autoregressive generation [55] (claim of non-deterministic time), additive-noise mechanism [Geng], bias subtraction [4 works], loss layer [] (cost claim).

**Rule 1.4. The paper's core terms are mostly bare (24 of 31).**
- Bare: stragglers (in I, B and D), faulty machine detection, exponential noise, serverless inference in D.
- Bare, and a reviewer could ask for a citation: **live migration** is never cited anywhere in ServerlessLLM. **What-if analysis**, Stragglers' method, is credited to Ousterhout et al. only in related work.
- Cited: SVT (origin plus textbook), differential privacy (origin), cold start (evidence that it is frequent), serverless inference (named platforms), VAE (claim).

**Rule 1.5. Protocols and hardware: 2 of 11 cited.** The only two are ECN and CNP, which share the RoCEv2 spec. PCIe is explained in a parenthesis with no citation ("PCIe is an intra-host, high-speed serial bus ...", Minder B5.2). PFC, RDMA, NVMe and InfiniBand are bare.

**Rule 1.6. Coined technique names with one introducing work, at first mention in I or B: 9 cited, 11 bare.**
- Cited: LoRA, SVT, DP (B2.1), Rényi DP, 1F1B, VPP, expert parallelism (in a footnote), (α,β)-accuracy, CNP. These are used, listed as alternatives, or defined in the preliminaries of their own field.
- Bare: MFU, PFC, RDMA, ECC, MoE (twice), live migration, 3D parallelism, Laplace mechanism, Gaussian mechanism, what-if analysis. Most are infrastructure vocabulary, setup, or the paper's own method.

## 2. When a term is cited, with what?

58 cited labels have known works (papers 1-3, all mentions), holding 92 works:

| Kind of work | Labels |
|---|---|
| own_area_users | 22 |
| docs | 10 |
| landmark | 7 |
| mixed | 6 |
| canonical | 4 |
| origin | 3 (4 counting SVT, filed under mixed) |
| recent_instances | 3 |
| textbook | 2 |
| survey | 1 |

Bracket sizes:
- 1 work in 38 labels, 2 in 14, 3-6 in 6.
- Techniques: 1 work in 13 of 18.
- Across the cited works: median 455 citations today, median year 2020 (range 1982-2024). 9 of 59 works with a known count have fewer than 50 citations.

**Rule 2.1. The origin is cited only for coined concepts with a single introducing paper.** There are 4 such cases:
- LoRA [Hu 2022];
- "The differential privacy (DP) was first introduced by Dwork et al. [Dwork (2006)]";
- Rényi DP [Mironov 2017];
- SVT [Dwork 2009, Dwork-Roth 2014].

The origin is never cited for textbook mechanisms:
- VAE gets two time-series anomaly-detection papers, not Kingma & Welling;
- LSTM gets the VAE-LSTM paper (2020), not Hochreiter & Schmidhuber;
- decision tree gets a SIGCOMM'20 paper that uses it plus a survey, not Quinlan or Breiman;
- All-reduce gets the bandwidth-optimal algorithm paper (2009), not MPI;
- KV cache gets vLLM and Pope et al.;
- the Laplace mechanism and live migration get nothing.

**Rule 2.2. The most common choice (22 of 58) is the work that uses the technique for the same purpose as this paper.**
- "Variational autoencoder (VAE) and other generative probabilistic models are recognized for learning time-series data patterns and features [52, 70]." (Minder D7.2)
- "such as the Laplacian [Lyu et al. (2017)] or Gaussian [Zhu and Wang (2020)] noise" (SVT I2.5). Each noise gets the SVT variant that uses it.
- "A naïve solution is to directly subtract the bias from each q_i(D) ... [Wang et al. (2017), Ye et al. (2019), Liu et al. (2022), Liu et al. (2023)]" (SVT D29.1)

**Do authors cite, for a well-known technique, recent papers that merely work on it? Yes: 11 labels.**
- additive-noise mechanism → Geng 2019 (43 citations);
- VAE, 3 labels;
- LSTM;
- decision tree;
- Z-score → a 2003 microarray paper;
- Laplacian noise;
- Gaussian noise;
- KV cache → vLLM and Pope et al.;
- "fault-tolerant techniques [36]" → Unicron 2023 (50 citations).

They are always papers applying the technique in the paper's own setting, not arbitrary recent papers.

**Rule 2.3. The other kinds of work, and when they appear.**
- *Landmark* (7): an infrastructure category or data structure in I or B. Examples: distributed model training [PyTorch DDP 1299, Megatron-LM 4166]; KV cache [vLLM 12101, Pope 1242]; Donut (1373) for unsupervised anomaly detection.
- *Docs* (10): industry categories in ServerlessLLM, given by the product pages of named platforms (serverless inference, model-loading tools, object store, the application types), and the RoCEv2 spec in Minder.
- *Survey or textbook* (4): course-level or theory items. Euclidean distance gets a survey of distance measures; (α,β)-accuracy gets the Dwork-Roth textbook; FFT gets a 1982 book, at its second mention; decision tree's bracket includes a survey.

## 3. Lists of terms in one sentence

33 sentences hold listed terms:
- every item cited in 13;
- no item cited in 19;
- some items cited in 1.

**Rule 3.1. A cited list gets one bracket per item, never one bracket for the whole list (12 of 13).** The 13th, "ECN received and CNP sent [17]", has a single bracket because one spec defines both items. Examples:
- "advancements in distributed model training [49, 68], high-performance collective communication [48, 65], and fault-tolerant techniques [36]" (Minder I1.5)
- "such as feature selection [Bassily et al. (2018)], stream data analysis [Hasidim et al. (2020)], and top-c selection [Lyu et al. (2017)]" (SVT I1.1)
- "including pipeline parallelism (PP) [] and data parallelism (DP) []" (Stragglers I2.2)

**Rule 3.2. Lists of alternatives from the literature are cited; inventories are not.** Cited lists name alternatives, applications, approaches or causes, each with a different source. Bare lists are inventories:
- hardware: "PCIe, NVMe, and network connections";
- process steps: "file deserialization, memory allocation, and tensor shape parsing";
- features: "auto-scaling and auto-failure-recovery";
- system components and metric definitions;
- the paper's own results (eligible distributions);
- setup lists: "dense and mixture-of-experts (MoE) models";
- items cited before: "DP, PP, TP and CP" in Stragglers D5.2.

**Rule 3.3. What each item gets.** An application item gets one paper that applies the paper's technique (SVT) or one product page (ServerlessLLM). A technique item gets 1-2 landmark or canonical works. The one partial list, "such as LLM training [40] or multi-modal training", cites only the item the paper is about.

## 4. Category terms

45 category labels: 26 cited (58%), 19 bare.

**What stays bare:**
- the broad context word: "LLMs" is bare in all 5 first mentions across 3 papers;
- the paper's own problem;
- a general sentence whose examples follow ("adaptive data analysis", "parallelization strategies");
- categories in setup or inventory lists;
- repeats in D.

**How the 26 cited categories are cited:** through named instances (13), with their own bracket (11), or through a claim (2).

**How many works:** 1 in 13 (mostly items of an application list), 2 in 6, 3 in 1, 4 in 2, 5 in 1, 6 in 1.

**Which works, by role:**
- *Opening of the introduction:* landmarks. Distributed training gets 1299 and 4166 citations; collective communication 697 and 577.
- *A category the paper contrasts itself with:* works from the paper's own pool. "Unlike many supervised learning-based anomaly detection approaches [27, 45, 21, 53]" (Minder D5.2): all 4 are cited again in related work, 2 have under 50 citations (38, 28), and all come from the paper's own venues.
- *The paper's ecosystem:* named products and repositories, plus vLLM (serverless platforms, inference libraries, model-loading tools).
- *A list of results in the paper's sub-area:* 2 landmarks plus 3 recent works. Advanced composition theorems [1268, 537, 70, 25, 183].

**Little-cited works (under 50 citations).** 4 of the 28 category-bracket works with a known count (3 under 50, plus Unicron at exactly 50):
- 38 and 28 in the supervised anomaly detection contrast;
- 25 (Zhu 2020, the paper's main prior work) in advanced composition;
- 50 (Unicron) for "fault-tolerant techniques".

Narrow technique brackets add 5 more: 49 (host-memory caching), 41 (VAE compression), 43 (additive noise), and 44 and 27 (bias subtraction). Little-cited works appear in contrast lists drawn from the paper's pool and in narrow brackets of its own sub-area, never as the sole work for a broad category.

**Cited elsewhere in the paper:** 23 of 47 category works (49%). For contrast categories it is all of them (4/4, 2/2).

## 5. The same term in a later section

24 later-section first mentions are of a term cited earlier in the paper. 5 are cited again (21%), 4 of the 8 that fall in B and only 1 of the 16 that fall in D (D2.1: "parallel distributed training [68]", a claim, with a subset of the intro bracket).

**The 5 re-citations:**
- serverless inference, I → B: a different set of named providers;
- cold start, I → B: [64] again, now as the source of the numbers;
- feature selection, I → B: the same application list with the same works;
- streaming data analysis, I → B: likewise;
- distributed training, I → D.

The works are the same or a subset in 4 of the 5.

**Stayed bare when repeated:** KV cache, autoregressive generation, SVT, DP, Laplacian and Gaussian noise, PP/DP/TP/CP, (α,β)-accuracy, garbage collection, critical path, streaming data analysis (in D).

**Bare first, cited later (7 terms):**
- KV cache: I → B;
- autoregressive generation: I → B;
- DP: I → B (only the acronym appears in I);
- supervised anomaly detection: bare in I and B, cited in D5.2's "why not supervised" paragraph;
- (α,β)-accuracy: D13.1 → D18.1 ("following the convention [...]");
- FFT: D41.3 → D42.6 (the step-by-step description);
- garbage collection: I → B10.4 (a cause claim) and D68.2 (Python docs).

The citation lands where the term is explained, used as a step, or carries a claim, not where it is first named in passing.

## 6. A test a program could apply

**(a) Whether to cite.** Cite a term at a mention only if:
- it was not cited earlier in the paper, unless this sentence takes a new claim or number from it;
- the context is not a setup, testbed or inventory;
- and one of A1-A6 holds. My tallies of right and wrong cases were done by hand.

| Case | When it applies | Right | Wrong on my papers |
|---|---|---|---|
| A1 | A named instance follows ("such as/e.g./including X"): cite the instances, not the term | 13 | 1: MapReduce bare in the Stragglers intro |
| A2 | The term is an item in a list of alternatives, applications, approaches or causes: one bracket per item. Inventories stay bare. | 31 of 33 list sentences | 2: Minder B11.4 (ECN/CNP counters, cited with a spec); Minder D4.1 (multi-modal training bare) |
| A3 | The sentence states a non-obvious property of the term ("is recognized for", "is quadratic", "is frequent", "is widely used for"): cite a source of the claim | 12 | 3: hybrid parallelism "better than any individual strategy" (B6.1) bare; "dirty-page migration not supported in GPU containers" (D29.4) bare; the mmap property, whose bracket sits on Safetensors |
| A4 | A coined technique with one introducing work that the paper uses, lists as an alternative, or defines in its own field's preliminaries: cite its origin | 9 | 5: live migration, what-if analysis, 3D parallelism, Laplace mechanism, Gaussian mechanism |
| A5 | The design adopts a method from another discipline as a step (statistics or ML in a networking paper), or formulates its problem as a known problem: cite a paper using it the same way, or a survey | 6: Z-score, decision tree, Euclidean distance, LSTM, FFT (second mention), multiway partitioning | 3: Pearson correlation, linear model, Min-Max normalization are bare |
| A6 | A category the paper contrasts itself with ("Unlike X approaches", "X falls short"): 2-5 works from its own pool | 4 | 1: supervised anomaly detection is bare in I and B and cited only in D |

A4 does not count infrastructure vocabulary (PFC, RDMA, ECC, MFU, PCIe) or setup mentions such as MoE. Of its 5 misses, the first two are arguably MISSING.

**Never cite:**
- course-level terms of the paper's own discipline: 2 of about 60 cited for themselves (ECN, multiway number partitioning);
- explained textbook mechanisms right after a citation that covers them;
- protocols or hardware;
- the paper's subject word (LLMs, stragglers) or its own problem;
- a D-section mention of a term already met in I or B: 2 of 31 such D mentions are cited (1 of the 16 already cited earlier).

**(b) Which kind of work.**
- A coined name with a single inventor: the origin (plus the textbook in theory papers).
- A well-known technique used for a purpose: 1-2 papers that apply it for that same purpose, in the paper's own community.
- A broad category opening the intro: 2 landmarks.
- A contrast category, or one the paper belongs to: 2-4 works from its own related-work pool (little-cited allowed).
- An industry category: product pages of the named instances.
- Course-level math or an algorithm, when cited at all: a textbook or survey.

Where (b) fails on my papers:
- Z-score is cited with a biology paper, not a textbook.
- Decision tree is cited with a networking user plus a survey; that is consistent with (b) only if "same purpose" means interpretable networking monitors.
- All-reduce gets the bandwidth-optimal algorithm paper, a canonical work, not its origin.
- Cold start gets trace studies (evidence), not an origin.

## Part C: the tool's current rules (revision 2) against my four papers

### Rules my papers contradict, or cases they miss

- **Rule: "technique: a named technique or concept with an origin. One work: its origin". Revision 2 adds: "A list item that is one specific technique gets its origin".**
  - What authors do: the origin appears in only 4 of the 58 term brackets with known works, all coined names with a single inventor (LoRA, differential privacy, Rényi DP, SVT). For a well-known technique the authors cite one or two papers that use it for the same purpose as their own paper. This is the commonest kind: 22 of 58. Landmark systems come next (7).
  - Evidence:
    - VAE: [52, 70], two time-series anomaly-detection papers.
    - LSTM: [52], the VAE-LSTM paper.
    - Decision tree: [60, 32], a SIGCOMM paper that uses it plus a survey.
    - KV cache: vLLM and Pope et al.
    - All-reduce: the 2009 bandwidth-optimal algorithm paper.
    - Laplacian and Gaussian noise as list items: the SVT variants that use them (Lyu 2017, Zhu 2020).
    - Additive-noise mechanism: Geng 2019 (43 citations).
  - Missing case: "a well-known technique used for a purpose → the work(s) that apply it to that same purpose in the paper's area". The origin should be kept for coined names with a single inventor.
  - Confidence: high for papers 1-3 (paper 4's works are unknown).

- **Rule: "A category is cited again at its first appearance in each section". The general per-section re-mention rule says the same.**
  - What authors do: 24 later-section first mentions are of a term already cited; 5 are cited again.
    - Into the design section: 1 of 16.
    - Into background after the introduction: 4 of 8 (serverless inference with new providers; cold start, for its numbers; feature selection and streaming data analysis, where the same application list is repeated).
  - Bare in D after being cited in I or B: KV cache, SVT, DP, Laplacian and Gaussian noise, PP/DP/TP/CP, (α,β)-accuracy, streaming data analysis, critical path.
  - Suggested change: re-cite a term in a later section only when the sentence takes a new claim or number from it, or repeats a list of applications. Do not re-cite at a D mention.
  - Confidence: medium-high.

- **Rule (Step 2): "A technique gets its citation where the paragraph first names it".**
  - What authors do: field mechanisms are often named and explained in one sentence with no bracket at all. The rule should not fire when any of these holds:
    - (a) the term was cited in an earlier section. Example: PP and DP are cited in Stragglers I2.2 and bare when explained in B3.1 and B4.1.
    - (b) the paragraph's first sentence cites an umbrella work. Example: Minder D2.1 "parallel distributed training [68]", after which DP, PP and TP are explained bare.
    - (c) the mechanism is a textbook item of the paper's own field. Examples: the Laplace and Gaussian mechanisms in a DP paper; all-reduce, reduce-scatter and all-gather in an LLM-training paper.
  - Evidence: 27 of 32 explained field-level terms are bare.
  - Confidence: high for (a) and (b), medium for (c).

- **Missing case: a method from another discipline adopted as a step of the design.**
  - What authors do: Minder, a networking paper, cites each statistics or ML method it uses as a design step: "Minder utilizes the Z-score [23], because ...", "a decision tree [60, 32]", "Euclidean distances ... [76]", "LSTM ... [52]". The cited works are application papers or a survey, never the origin.
  - The rules have no such case. Step 2 would treat these as course-taught and leave them bare; Step 3 would ask for the origin.
  - Counter-cases: Stragglers leaves "Pearson correlation" and "linear model" bare, and Minder leaves "Min-Max normalization" bare. A justification clause ("because/as it ...") or a dedicated design step separates the cited cases from these.
  - Confidence: medium, since most of the evidence is one paper.

- **Rule (Lists): "Only a list of the authors' own components needs none". A related rule says general statements illustrated by phenomena get one slot per item.**
  - What authors do: 19 of 33 list sentences are bare, and most are not the authors' components. They are:
    - hardware ("PCIe, NVMe, and network connections");
    - process steps ("file deserialization, memory allocation, and tensor shape parsing");
    - platform features ("auto-scaling and auto-failure-recovery");
    - generic parts of a system class ("the request router and the model loading scheduler");
    - metric definitions;
    - collectives inside an explanation;
    - setup lists ("dense and mixture-of-experts (MoE) models");
    - mathematical objects.
  - Minder B19.2, a list of noise causes ("jitters, inaccurate sensors, temperature, timestamp misalignment, network interruptions"), is bare. Stragglers B10.4, a list of straggler causes, is cited per item.
  - Suggested change: cite per item only for lists of alternatives, approaches, applications or causes that come from the literature. Treat inventories of parts, steps, features and metrics as bare.
  - Confidence: medium-high.

- **Rule (revision 2): "category examples up to 3 outside the introduction and related work".**
  - What authors do: 2 of the 7 category brackets outside the introduction that are not lists of names hold more than 3 works:
    - Minder D5.2, a contrast list of supervised anomaly detectors: 4;
    - SVT B14.2, advanced composition theorems: 5.
  - Category brackets with a single work also occur outside lists: "object store (e.g., S3 [12])", "parallel distributed training [68]", "unsupervised anomaly detection [78]".
  - Suggested change: allow 4-5 for contrast categories and for lists of theory results; allow 1 for a category exemplified once.
  - Confidence: low-medium (n is small).

- **Rule (Step 2): no citation for "an unnamed object of 'compared to', 'unlike' ... in the paper's own claim".**
  - What authors do: "Unlike many supervised learning-based anomaly detection approaches [27, 45, 21, 53], Minder uses unsupervised learning" is cited with 4 works, all cited again in related work. The category had only been mentioned bare before (I4.4, B17.5).
  - Note that the rules contradict each other here: Step 3 says "'unlike log-structured designs, ...' [is] a category".
  - Suggested change: the unlike-object gets a category slot when its works have not been cited earlier in the paper. It stays bare only when it points back to works cited earlier.
  - Confidence: medium (one clear case; it agrees with Stragglers B12.4, "Traditional critical path analysis [] falls short", which cites the contrasted technique).

- **Rule (revision 2): "A group phrase together with the technique it uses ... is one spot, on the technique".**
  - What authors do: the single spot is right, but its placement is usually on the group phrase, with the systems that use the technique as its works. 3 of 4 cases:
    - "The prevalent solutions [13, 84] ... involve over-subscribing GPUs";
    - "Several solutions [39, 33] have been developed that cache model checkpoints in host memory";
    - "traditional straggler-mitigation approaches [] that rely on backup workers".
  - On the technique: "approaches that use asynchronous SGD [] or drop updates from slow workers []", which is a list of two.
  - Confidence: medium.

- **Rule: household names stay bare "unless the paper builds on, measures or makes a claim about them".**
  - What authors do: Minder measures and builds its case study on PCIe degradation, PFC packet rates and RDMA traffic. All three stay bare, and PCIe is explained in a parenthesis.
  - What does get a source: the measured counters and errors get vendor docs (NVLink error [5], tensor core usage [7], NCCL timeout [12]), and ECN/CNP get the RoCEv2 spec.
  - Suggested change: for a bus or protocol the paper measures, cite the doc of the measured counter, not the protocol itself.
  - Confidence: low-medium.

- **Possible rule error the other way: coined techniques left bare.**
  - Cases: live migration (never cited in ServerlessLLM, though it is a core technique) and what-if analysis (Stragglers' method, credited only in related work).
  - The rules would cite these, and I think a careful reviewer would ask for it. So I would keep the rule and expect these to count as "extra" citations against the authors.
  - Confidence: medium.

- **Rule: names are cited "where the reader meets the name (its first mention in the paper ...)".**
  - Counter-case, outside the TERMS scope: Stragglers names MapReduce in the introduction ("unlike previous ... workloads such as MapReduce") with no citation and cites it only in related work.
  - Confidence: low (one case).

### Rules my papers confirm

- **Textbook explanations and sentences that go on describing a technique named earlier stay bare.** 27 of 32 explained field-level terms. Examples: Minder D3.1-D3.3; SVT B15 (the SVT algorithm explained bare).
- **One slot per list item.** 12 of 13 cited lists; the 13th is one spec that defines both items.
  - Lists of applications get one spot per item: ServerlessLLM I1.1 (one product page each); SVT I1.1 and B27.3 (one SVT application paper each); Minder D19.3 (one VAE application each).
  - The phrase that introduces a list stays bare when its items are cited: "adaptive data analysis", "parallelization strategies", "microbatch scheduling approaches".
  - The cap of 2 per item holds: 16 of 18 items with known works have 1 work and 2 have 2.
- **A trend sentence cites instances.** "LLM service operators are turning to serverless inference, as demonstrated in platforms such as Amazon SageMaker [63], Azure [50], KServe [16], and HuggingFace [35]". The generic opener stays bare ("Large-language models (LLMs) have been widely adopted ...", Stragglers I1.1). "LLMs" is never cited as a category: 0 of 5 first mentions.
- **Household names stay bare.** Protocols and hardware: 9 of 11 bare. The testbed and setup lists are bare.
- **"A category member with fewer than 50 citations is written only when the paper cites it elsewhere too."** 6 of 9 little-cited works are also cited elsewhere in the paper. The exceptions are Geng 2019 (43), Liu 2023 (27) and Unicron (50, at the threshold).
- **"Category: well-cited works first."** Broad categories in the introduction get landmarks: 1299 and 4166 citations; 697 and 577.
- **Roadmaps are bare.** SVT B1.1-B1.6 names DP, post-processing, composition and SVT bare; B2.1 then cites DP's origin.
- **Footnotes are cited.** Stragglers B7.1: expert parallelism [].
- **A precedent cites the works followed.** SVT D18.1: "following the convention [Dwork et al. (2014), Lyu et al. (2017)], (α,β)-accuracy is adopted". One counter-case: D23.3 "following convention" has no bracket.
- **Claims carry the citation at the end of the clause.** 12 term labels are cited through a claim about the term:
  - "cold starts, a frequent issue in serverless workloads, as demonstrated by public traces [64, 92]";
  - "the algorithmic complexity of the self-attention layer is quadratic []";
  - "VAE can enhance the accuracy and robustness of anomaly detection where labeling is absent [78]".
