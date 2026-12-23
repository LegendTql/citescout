# Group 7 memo: where citations go (5 papers)

Papers: InfiniGen (OSDI'24, `2406.19707`), Proto (SOSP'25, `2504.17984`), AegonKV
(FAST'25, `pdf66320`), DistServe (OSDI'24, `pdf397738`), REWIND (ATC'24, `pdf238088`).
Labels: 586 sentences (146 / 113 / 54 / 99 / 174) in `group_7_labels.jsonl`.

Plain counts from the labels:

| paper | intro sent. | intro cited | intro works (sum of n) | bg sent. | bg cited | bg works |
|---|---|---|---|---|---|---|
| InfiniGen | 28 | 5 | 15 | 118 | 11 | 26 |
| Proto | 57 | 9 | 15 | 56 | 15 | 61 |
| AegonKV* | 49 | 17 | 37 | 5 | 0 | 0 |
| DistServe** | 36 | 3 | 4 | 63 | 6 | 12 |
| REWIND | 51 | 11 | 23 | 123 | 20 | 40 |

\* AegonKV's "2.1 Background" was tagged as introduction (ids I4.x, 13 sentences, 5 cited);
its "B" ids are only the motivation setup and table noise. \*\* DistServe's first intro
paragraphs were parsed as captions (one of them cites [41]), so its intro is undercounted.

Cited rate by role, all 586 sentences: FIELD 6/9, PRIOR 23/37, WORLD 30/61, PROBLEM 5/27,
TECH 16/127, VERDICT 5/43, EXAMPLE 2/10, OWN_IDEA 7/105, OWN_OBS 2/49, OWN_CLAIM 1/35,
DEF 0/27, ROADMAP 0/18, OTHER 0/38.
Why, for the 97 cited sentences: EVIDENCE 40, EXAMPLES 27, ORIGIN 19, NUMBER 5, USE 4,
CONTRAST 1, POINTER 1. Why, for the 489 uncited ones: OWN 306, COMMON 85, COVERED 60,
FORWARD 17, GENERIC 9, MISSING 8, HEDGED 4.
Anchor: 47 of 97 cited sentences put the bracket at the end of the sentence. The other 50
put it at a name, at a category noun or at the end of a clause.

---

# Part B: rules, with evidence

## 1. Which sentences carry citations? A decision procedure

Apply these steps in order. A sentence can hold more than one outside thing. Each one gets
its own bracket (see 6).

**Step 0: places that are never cited.** Abstract (0 of 5 abstracts cite), contribution
bullets, roadmap sentences, threat models (REWIND B3.x, B7.x: 12 sentences, 0 cited),
pseudo-code, run-in labels ("Summary.", "C1: ...", "(2) Availability."), and author,
affiliation or funding footnotes (AegonKV I1.3, I1.4; REWIND I1.2). Seen in 5 of 5 papers.

**Step 1: the sentence states the paper's own content.** This covers OWN_IDEA, OWN_OBS,
OWN_CLAIM, DEF and ROADMAP: 18 cited of 234. Such a sentence is not cited **unless it
contains an outside entity**. Then only that entity is cited, at its phrase:
- a system or engine the work is built on, uses or measures: InfiniGen I6.1 "We implement
  InfiniGen on a modern offloading-based inference system [57]". DistServe I1.8 "using
  existing systems [32]". REWIND I4.1 "Open-Whisk [42] ... and the Linux kernel [34]".
- benchmarks it uses: REWIND I4.2 "a few benchmark workloads with diverse characteristics
  [9, 29, 62]".
- an outside technology named inside the design: REWIND I3.20 "overlay file systems [44]
  popularly used by containers".
- an outside threat or fact the design relies on: REWIND I3.19 "exploitation like a rootkit
  [22, 57]". AegonKV I3.2 "...alleviate the host computational pressure [22]".
- a compared system named in a results sentence: Proto I13.3 "overheads similar to xv6
  [46]". Linux and FreeBSD in the same sentence stay uncited.
- the paper's own artifact: AegonKV I3.11 "we introduce AegonKV [24]" (its GitHub repo).
  Only 1 paper does this; the others put the repo URL in a footnote or inline.

Seen in 5 of 5 papers. Test: a sentence whose subject is "we" or the system's name gets a
citation only for a noun phrase that names something made outside the paper.

**Step 2: a named outside system, tool, model, dataset, product or term.** Cite it at its
name (ORIGIN or USE), 1 work per name: H2O [78] (InfiniGen B21.3), CRIU [11] and Groundhog
[4] (REWIND B9.20, B9.23), Claude 3 [6] and Gemini 1.5 [53] (InfiniGen I1.4), "called HATs
[12]" (Proto B11.11), "SSTables [26]" (AegonKV I4.3). Seen in 5 of 5. Exceptions, never
cited: household names used in passing (Linux and FreeBSD in Proto I13.4, NVLINK in
DistServe B5.9, InfiniBand, "e.g., AWS Lambda" in REWIND B1.1 and B3.1, DOOM in Proto
I13.4). The same household name *is* cited when the paper builds on it (REWIND I4.1 "the
Linux kernel [34]"). Unsure where the line is: the KV cache is named but uncited in
InfiniGen (I2.1, B6.1) and cited in DistServe (B3.12).

**Step 3: a claim about the world.** WORLD, FIELD or PROBLEM, stated as true and not
measured by the paper: cite 1-3 works that state it (EVIDENCE). 41 of 97 such sentences
are cited, and most of the rest are FORWARD, COVERED or COMMON. Strong cues that always
got a citation in my papers:
- "It is widely recognized that ..." (InfiniGen B19.2, 5 works), "as also observed in prior
  work" (B14.7, 4 works), "Prior work has shown that" (B7.4, 2 works), "it is reported
  that" (REWIND B1.3), "Industry practitioners believe" (REWIND B2.5), "A recent survey
  suggests" (Proto B4.1).
- "X typically / usually / commonly does Y", where X is a class of systems: "serverless
  platforms typically reuse these containers [6,18,19,33,37,53,58]" (REWIND I2.12, 7
  works), "existing LLM serving systems typically colocate ... [31, 54]" (DistServe I1.6),
  "FaaS platforms usually process requests ... [39]" (REWIND I2.4).
- adoption or importance ("assumes a pivotal role ... [1, 2]", AegonKV I1.1;
  "extensively embraced optimization ... [3–9]", AegonKV I2.1).
- a limitation or cost stated as a fact about a technique: "the integration of GC
  mechanism introduces additional I/O and computational overhead [4]" (AegonKV I2.8),
  "the FPGA embedded within SmartSSD is inherently limited [23]" (AegonKV I3.9).

Counter-cues, never cited: "it is well known that" for maths (InfiniGen B10.3), SVD
"a widely used matrix factorization technique" (B9.1), "GPU memory ... relatively scarce
and expensive" (B14.8). Test: if the claim is textbook material of the field (maths,
OS basics, the Transformer layer), do not cite, whatever the cue word.

**Step 4: a category ("modern LLMs", "current serving systems", "several recent works",
"a number of prior instructional OSes").** Cite 2-5 representative works right after the
category noun (EXAMPLES). Examples: "Modern LLMs [37, 51]" (DistServe B3.1), "Current
serving systems [9, 32, 54]" (B4.4), "modern request batching techniques [71, 57]"
(InfiniGen B13.2), "a number of prior instructional OSes were built with incremental
prototyping [26, 19, 59]" (Proto I7.4). Seen in 5 of 5.

**Step 5: a number about the world.** Cite 1 source for each number, right after it
(NUMBER): "512 tokens [51]" and "50 pages of text [3]" (InfiniGen I1.3), "Containers require
hundreds of milliseconds to launch [17]" (REWIND I2.11), Pi sales and price [51] (Proto
B11.5). Uncited world numbers occur and look like omissions: "250 words/min" (DistServe
I1.3), "typical serverless functions take 50 milliseconds" (REWIND B11.4). 4 of 5 papers.

**Step 6: a sentence that describes how an existing technique works (TECH).** 16 cited of
127. Cite only when:
- (a) it is the **first sentence of a paragraph** that introduces the technique or system:
  InfiniGen B2.1 "...Transformer blocks ... [61]" (the next 6 sentences are uncited);
  AegonKV I4.2 "Keys and values are stored separately in KV separated systems [3]";
- (b) it states a **specific, non-obvious fact** about an implementation: REWIND B9.7 "the
  current fork implementation does not copy page tables for such memory pages [10]" (an
  LWN article), B10.7 soft-dirty uses the page-fault handler [55], B10.8 needs
  CAP_SYS_ADMIN [4, 21];
- (c) it takes a **classification or a property** from the literature: DistServe B5.6
  "divided as intra- and inter-operator parallelisms [33, 46, 59]".

Textbook mechanics are never cited: prefill and decoding (InfiniGen B4.x, 4 sentences;
DistServe B3.x, 10 sentences), the attention formula (InfiniGen B3.1), fork and CoW
(REWIND B8.5, B9.5-B9.6), SVD (InfiniGen B9-B10). In 3 of 5 papers, whole background
paragraphs carry no citation at all.

**Uncited sentences that look as if they need a citation** (in order of frequency):
1. **COVERED (60 sentences).** The sentence continues to describe a work cited earlier in
   the paragraph: H2O in B21.4 and B25.2-B25.3, "Prior works aiming to reduce ..." in B26.2
   (InfiniGen), CRIU in B9.21 and Groundhog in B9.24, B9.26-B9.27 (REWIND). A recap of a
   cited claim in a later section also stays uncited (DistServe B3.14 repeats I1.6). Same
   for back-references ("As discussed in Section 2.2", InfiniGen B13.1).
2. **FORWARD (17).** A general sentence whose instances come next carries no citation
   itself: InfiniGen I1.2; Proto I4.4 "aligns with the historical roots of many
   influential systems projects" (the next sentence cites 3); Proto B2.1, B7.2, B8.1;
   REWIND B1.4 "is known to provide strong security for two reasons"; DistServe I1.2.
   In InfiniGen B7.1-B7.4 the citation is held back to the last sentence of the
   paragraph ("Prior work has shown that ... [65, 19]"). Test: if the next sentence (or
   the end of the same short paragraph) names the instances with citations, leave the
   general sentence uncited.
3. **VERDICT (38 uncited of 43).** The authors' own judgement of prior work stays
   uncited. The 5 cited verdicts carry either the works being judged (AegonKV I2.9
   "existing work in this area ... [13–16]") or a third-party finding that backs the
   verdict (REWIND B9.22 "CRIU ... incurs high overhead ... [4, 60]", B9.12 "fork cannot
   eliminate quasi-persistence of files [13]").
4. **HEDGED or hypothetical examples (4):** "attackers can ... leave rootkits"
   (REWIND B2.14-B2.16). Projections: InfiniGen I2.4.

## 2. The introduction

**Build, paragraph by paragraph** (the common shape in 5 of 5 papers):
1. *Context or field* (1 paragraph). Importance and adoption. **Heavily cited**: InfiniGen
   I1.1 (8 works: 2 for each of 4 applications), I1.3-I1.4 (4 works for model sizes and
   context lengths); AegonKV I1.1 [1, 2]; Proto I1.2 [47]; REWIND I2.1 [26, 36] and I2.3
   [31]. REWIND I1.1 is the exception: an uncited adoption claim (I label it MISSING).
2. *The technical problem* (1-2 paragraphs). Mostly textbook TECH plus 1-3 cited WORLD
   facts: REWIND I2.4 [39], I2.11 [17], I2.12 (7), I2.13 [4, 13]; AegonKV I2.4-I2.8 (5
   cited sentences of 8).
3. *Existing approaches and their limits.* The approach is cited and the verdict follows
   uncited: InfiniGen I3.1 [5, 57], then I3.3 uncited; REWIND I2.14-I3.2 (3 sentences
   describe C/R, [4] at the end), then I3.3-I3.5 verdicts uncited; AegonKV I2.9 (verdict
   with [13–16]).
4. *Own observation or measurement.* Uncited, except for the system that was measured
   (DistServe I1.8 [32]).
5. *Insight and design* (2-4 paragraphs). Uncited, except for outside entities named in
   them (REWIND I3.19 [22, 57], I3.20 [44]; Proto I7.4-I7.5, prior OSes and engineering
   projects used to justify a principle).
6. *Implementation and evaluation summary.* The platform, benchmarks and baselines are
   cited at their names (InfiniGen I6.1 [57], REWIND I4.1-I4.2, Proto I13.3 [46]); the
   result numbers are not.
7. *Contributions and roadmap.* Never cited (0 of about 35 sentences across 5 papers;
   Proto's one cited results sentence, I13.3, is counted in item 6).

**Counts.** Intro sentences with an outside-facing role (FIELD, WORLD, PROBLEM, TECH,
PRIOR, VERDICT, EXAMPLE): 70, of which 30 are cited and carry 71 works. Own-content
sentences: 138, of which 10 are cited and carry 14 works. Works per cited intro sentence:
FIELD about 3.8 (19 works in 5 sentences), WORLD 2.4 (29 in 12), PRIOR 2, TECH 1.25,
own-content 1.4.

**Why an introduction cites many works although it is mostly about the paper:**
- (a) Its first third consists of outside-facing sentences, and about half of those
  carry a citation.
- (b) Those sentences carry *several* works each: application lists with one bracket per
  item (InfiniGen I1.1, 8 works), a range of instances for an adoption claim (AegonKV I2.1,
  7), the instances of a practice claim (REWIND I2.12, 7), historical examples (Proto I4.5,
  3; I7.5, 3).
- (c) Every named outside entity gets its own citation, also inside own-content
  sentences: the platform built on, the compared system, the threat, the technology, the
  benchmarks.
- (d) Numbers about the world each get their source.

A tool that cites only explicit "prior work" phrases and named systems will miss (a),
(b) and (d), and so will put too few citations in the introduction.

## 3. Background and motivation

- **Technique exposition:** cite the origin at the **first sentence of the paragraph**
  that introduces it, then nothing for the rest of the paragraph (InfiniGen B2.1-B2.7;
  AegonKV I4.2-I4.7; DistServe B3.1 then B3.2-B3.11). New paragraphs about the same
  textbook topic stay uncited (InfiniGen B3-B6: 21 sentences, 0 cited). 4 of 5 papers.
- **Named prior systems** are re-cited at the sentence that names and describes them,
  even after earlier citations: H2O [78] in B21.3, after the group citation in B20.1;
  DeepSpeed [5] and FlexGen [57] in B15.2, after I3.1; Groundhog [4] in B9.23, after 4
  earlier citations. The sentences that continue the description stay uncited. 4 of 5.
- **A sentence with a new, specific fact** taken from a work is cited even in the middle
  of a description: REWIND B9.25, where the soft-dirty feature [55] is named halfway
  through Groundhog's description and Groundhog is re-cited at the end [4, 11].
- **Motivation measurements:** the numbers and plots are the authors' own and uncited
  (InfiniGen B21-B25: 30 sentences, 0 cited; DistServe B6.4-B6.6; AegonKV B1.1-B1.3).
  Their setup is cited inconsistently:
  - the system that was measured *is* cited in DistServe I1.8 [32];
  - in InfiniGen the dataset is cited in the figure caption ("a random sentence with 2000
    tokens from the PG-19 dataset [52]"), the model (OPT-6.7B) is not;
  - AegonKV's motivation names Titan, BlobDB, DiffKV, RocksDB and the hardware without
    citations (cited elsewhere).

  Rule (sure for systems, unsure for models): cite the measured system, dataset or trace
  at its first mention in the section; hardware and OS versions are not cited.
- **Background used as related work** (Proto §2): category sentences with one citation
  per name (B2.2, 8 names; B6.1, 8 names) and per-category brackets (B2.4, B7.3, B8.2).
  The paper's own position ("Proto instead ...") is uncited.

## 4. Related work

- **Organisation:** run-in topic labels ("DNN Serving Systems.", "KV Cache Management.",
  "Inference serving.", "Goodput-optimized systems.", "Serverless Security.", "Checkpoint
  and Restore."), in 4 of 5 papers (AegonKV has none). Each block runs: topic sentence →
  one sentence per notable work → positioning.
- **Topic sentence:** a category claim with 2-8 works, or one bracket per sub-category:
  "Some prior works focus on distributed systems with predictable latency for service-level
  objectives (SLOs) [16, 15, 25, 56]" and "through preemption [28, 75], fine-grained
  batching [17, 71, 21], or memory optimizations [18, 35, 58]" (InfiniGen); "from
  general-purpose production-grade systems like TorchServe [7] and NVIDIA Triton [19] to
  systems optimized specifically for Transformer-based LLMs [9, 18, 21, 33, 50, 53, 54,
  60]" (DistServe, 10 works); "Many studies have proposed ... [5,59]", "A few studies
  tried ... [12, 13]", "many studies proposed ... [2, 25, 41, 64]" (REWIND).
- **Single-work sentences:** "Name [n] verb ..." with exactly 1 citation at the name,
  even when the same work sat in the topic sentence's group just before (REWIND "REAP
  [59] and Faasnap [5]" after "[5,59]"; "Valve [12]" after "[12, 13]"; InfiniGen
  "Sparse Transformer [13]" after "[13, 34, 22, 66, 19]"). Further sentences about the
  same work are uncited. A name already cited many times earlier is not re-cited in
  related work (InfiniGen "H2O and Sparse Transformer [13]": only the new name is cited).
- **Positioning:** always uncited ("InfiniGen is orthogonal to FlexGen", "However, they
  all employ a colocation approach", "DistServe is the first work to ...", "REWIND is
  orthogonal to these approaches"). Concurrent work is named and cited at each name
  (DistServe "Splitwise [38], TetriInfer [27] and DéjàVu [49]").

## 5. Design, implementation, evaluation

**What gets cited:**
- *Borrowed techniques and data structures:* Bitmap [30] (AegonKV), M/D/1 queue [47] (a
  textbook) and pipeline bubbles [28, 36] (DistServe), FIFO [7, 69, 70] and LRU [2]
  (InfiniGen; LRU is cited to Memcached, a product that uses it).
- *Tools and libraries:* Vitis-HLS [32], YCSB-cpp [35], PowerTop [38], XRT [39], NCCL [6],
  Ray [35], newlib [17], SDL [29], musl [35], OpenOCD [36], USPi [13], doomgeneric [8].
- *Models:* OPT [77] and Llama-2 [60]; OPT [56] and LLaMA [51].
- *Datasets and benchmarks:* the harness and *each* task, "lm-evaluation-harness benchmark
  [23]: COPA [54], OpenBookQA [42], WinoGrande [55], PIQA [8], and RTE [62]"; WikiText-2,
  PTB and PG-19; ShareGPT [8], HumanEval [14], LongBench [13]; Twitter traces [36]; Azure
  trace [63]; FunctionBench [29].
- *Baselines:* at their names, in a "Baseline(s)." paragraph or bullet list ("• vLLM [32]:
  ...", "• DeepSpeed-MII [3]:", "• Groundhog (GH) [4,21]:").
- *Parameter choices taken from others:* "parameters of db_bench suggested by RocksDB
  [10]", "based on the experience of previous works [37]", "we follow previous work [32]
  to set intra-op", "following its original paper [32]".
- *Claims that justify a design step:* "the workload pattern over longer timescales ... is
  often predictable [33, 55]", "user prompts typically average over hundreds of tokens
  [8]", "high predictability of DNN workloads [23, 33]".
- *Hardware:* only InfiniGen cites a GPU product page (RTX A6000 [44]). CPUs, memory, OS
  versions and PCIe are never cited (0 of 5 papers).

**Never cited:** own numbers, LOC counts, own measurements and ablations, own algorithm
steps, verdicts in results ("DistServe consistently outperforms the current
state-of-the-art system"), household OS names in results. Inconsistent: "Inspired by
Linux's ftrace" (Proto) and "Extending the idea of delayed updates in PinK" (AegonKV) are
uncited, though the next AegonKV sentence cites PinK [31].

## 6. Placement inside a sentence

- **At a name:** directly after the name, one bracket per name (all 5 papers): "DeepSpeed
  [5] and FlexGen [57]", "Embedded Xinu [49] (a port of Xinu [45]), xv6 [46], ...".
- **At a category noun in subject position:** "Modern LLMs [37, 51] predict ...",
  "Current serving systems [9, 32, 54] utilize ...", "real-time chatbots [1] prioritize
  ..." (DistServe, 3 cases; InfiniGen B13.2).
- **Lists of categories:** one bracket per item, 2-4 works each (InfiniGen I1.1 and RW;
  Proto B2.4, B7.3, B8.2; DistServe RW). **Lists of named examples** that share one claim
  get one bracket at the end (Proto I7.5 "the Ford Model T, Boeing 747, and SpaceX rockets
  [43, 63, 18]"; REWIND B1.5 "such as containers or virtual machines (VMs) [1, 35]").
  Proto I4.5, whose examples each carry their own clause, gets one bracket per clause.
- **Concession + verdict:** the bracket closes the concession, before the authors'
  clause: InfiniGen B18.2 "...in offloading-based systems [57], it does not serve as a
  fundamental solution"; Proto I4.1 "...technical concepts [47], while often overlooking
  ..."; Proto B12.1; DistServe B5.3. Seen in 3 of 5.
- **Fronted clause or source noun:** REWIND I2.3 "Driven by ... CI/CD processes [31],
  serverless computing has become ..."; Proto B4.1 "A recent survey [47] suggests".
- **Two outside things in one sentence → two brackets:** InfiniGen B14.5 ("beam search
  [59] and parallel sampling [20] are widely used ... [24, 11]"); REWIND B9.25, B10.7,
  B11.16 (3 brackets).
- **Otherwise at the end of the sentence** (47 of 97): claims, practice statements,
  "prior work" phrases.
- Ranges are fine ([3–9], [13–16], [17–21] in AegonKV).

## 7. Repeats

- **Re-cited when the sentence takes something new** from the same work, even in the next
  sentence:
  - REWIND B2.11 → B2.13 ([4, 13, 27] twice);
  - Proto B7.3 → B7.4 ([26, 19, 59]);
  - AegonKV cites WiscKey [3] in I2.1, I2.5, I4.2, I4.9;
  - REWIND cites Groundhog [4] in about 9 sentences, each taking a new fact.

  Seen in 5 of 5.
- **Re-cited at a name in a new section or subsection** (5 of 5): InfiniGen B15.2, B21.3;
  Proto B6.1 (the same 8 systems as B2.2, now cited to their assignment pages: Embedded
  Xinu [2] instead of [49]); DistServe B6.7 [3,9] after B5.3 [9]; REWIND B1.1 repeats I2.1
  [26, 36] for the same claim.
- **Not re-cited:**
  - continuation sentences describing the work;
  - verdict or recap sentences ("prior work, especially xv6", Proto B3.1; "Prior works
    ...", InfiniGen B26.2);
  - a name in an own-measurement or results sentence (InfiniGen B21.2 "H2O" uncited, cited
    in B21.3; I6.3 "prior compression-based methods"; DistServe I3.15; REWIND I4.3);
  - contribution bullets (InfiniGen I10.1);
  - restatements of a claim already cited in the introduction (REWIND B2.7 "So called warm
    containers", B2.8; DistServe B3.14);
  - the evaluation sentence that follows the cited one ("H2O, a recent method ...").

  The repeat rule is "a new fact or a new section", not "every mention". Unsure: REWIND
  B2.7 shows that a named technique, cited with 7 works in the intro, can stay uncited at
  its first mention in background.

## 8. Kinds and numbers of works, by role

| reason | n (observed) | typical | kind of work |
|---|---|---|---|
| ORIGIN (name, term) | 1-4 | 1 per name (13 of 19) | original paper; for software: project site or GitHub (Titan, LevelDB, CRIU, OpenWhisk, Linux); for products: product page (Triton, Copilot); for kernel features: kernel docs (overlayfs, soft-dirty) |
| EXAMPLES (category) | 1-13 | 2-3, up to 7-8 for a practice or adoption claim | systems papers; course pages and repos (Proto); application papers mixed with product pages (FIELD) |
| EVIDENCE (claim) | 1-5 | 1-2 (31 of 40) | papers stating the claim, workload or trace characterisation studies (AegonKV I2.4), measurement studies (AegonKV I3.9), vendor whitepapers and case-study pages, industry blogs, news, LWN, surveys |
| NUMBER | 1-2 | 1 per number | model papers or technical reports, a ranking site, tech news, a systems paper |
| USE | 1-3 | 1 per artifact | the system paper or project site; benchmark papers |

- Terms are sometimes credited to a well-known recent paper rather than their true origin
  ("known as KV caches [32]" = vLLM, DistServe B3.12), or to a repo ("SSTables [26]" =
  LevelDB). 2 of 5.
- **Recent vs classic:** systems examples are recent (2018-2024); origins are classic when
  the thing is classic (Transformer 2017, beam search 2014, GPT-1 2018, Bitmap index 1998,
  queueing textbook, UNIX history book).
- **Non-paper references are common:** Proto cites about 37 URLs (course pages, GitHub,
  Wikipedia, news) out of about 63 references; REWIND cites vendor docs, a blog, LWN, a
  CCC talk and kernel docs. The tool must accept web pages as valid targets for ORIGIN,
  USE and some EVIDENCE.
- **A different paper for a different purpose:** Android cited to "Teaching operating
  systems using Android" (Proto B4.2), because the sentence is about its use in teaching.
  Embedded Xinu: system paper in B2.2, course page in B6.1.

## 9. Anything else

- **Captions:** InfiniGen (arXiv HTML, reliable) cites in 3 captions: the dataset ("PG-19
  dataset [52]", Fig. 4 and Table 1) and a technique ("position interpolation [12]",
  Fig. 19). In the PDF-parsed papers the caption lines are mostly misparsed body text, so
  there is no evidence either way. Rule (unsure, 1 paper): a caption may credit the
  dataset or model that produced the figure.
- **Footnotes:** definitions in footnotes stay uncited (InfiniGen). The own code repo goes
  in a footnote (DistServe), inline (Proto I15.7) or as a reference (AegonKV [24]).
- **Datasets:** cite the suite and each task separately (InfiniGen: 1 + 5 + 3 works in 3
  sentences).
- **Abstract:** 0 citations in 5 of 5.
- **Self-citations:** not visible in these papers apart from AegonKV's repo.
- **Paper-specific density varies a lot:** DistServe cites 9 of 99 labelled sentences,
  AegonKV 17 of 54. Don't aim for a fixed density; aim for the sentence roles above.

---

# Part C: comparison with `current_rules.md`

## Rules my papers contradict or that miss cases

- **Missed: an unnamed artifact the paper itself uses or measures.** The authors cite
  exactly the one work used, at the descriptive phrase:
  - "We implement InfiniGen on a modern offloading-based inference system [57]"
    (InfiniGen I6.1);
  - "using existing systems [32]" (DistServe I1.8);
  - "a few benchmark workloads with diverse characteristics [9, 29, 62]" (REWIND I4.2).

  The current rules have no reason for this. The phrase looks like a *category* (and
  would get 2-5 "representative" works, which is wrong) or like own content (and would
  get nothing). Suggested reason "used artifact": 1 work per artifact, taken from where
  the paper names it later (FlexGen in InfiniGen's evaluation, vLLM in DistServe's
  baselines), otherwise listed for the author. Sure (3 of 5 papers).
- **Contradicted: "a phrase that only points back to works the *previous sentence*
  cited gets no slot."** The authors also leave uncited the prior-work phrases that point
  back to works cited *paragraphs or sections earlier*, and every prior-work phrase in
  results or contribution sentences:
  - InfiniGen B26.2 "Prior works aiming to reduce the KV cache size ..." (cited in B20.1,
    6 paragraphs earlier);
  - InfiniGen I6.3 "prior compression-based methods lead to saturating speedups";
  - AegonKV I3.17 "insights gleaned from prior GC optimization endeavors" (cited in I2.9);
  - REWIND I4.5 "Different from previous works";
  - DistServe I3.15 "Compared to state-of-the-art solutions".

  Under the current prior_work rule the tool would fill these with up to 5 search
  results. Rule: no slot when the phrase recaps works already cited in the same section,
  or (in the introduction) earlier in the introduction, and none in results,
  contribution and verdict sentences. Sure (4 of 5 papers).
- **Contradicted: "technique: a named technique or concept with an origin → 1, its
  origin".** Textbook techniques go uncited, even when named:
  - REWIND "the well-known copy-on-write (CoW) technique" (§3.2.1), fork (B8.5);
  - InfiniGen SVD "a widely used matrix factorization technique" (B9.1), "it is well
    known that" (B10.3), the KV cache (I2.1, B6.1), prefill and decoding (B4.1);
  - DistServe prefill and decoding (B3.6-B3.7), NVLINK (B5.9).

  The rule's own example (copy-on-write) is uncited in REWIND. Suggested test: no slot
  for a technique taught in standard courses or textbooks of the field, and none where
  the sentence calls it "well-known"; cite only domain-specific techniques with a
  traceable recent origin (H2O, chunked prefill, soft-dirty PTEs, KV separation).
  Fairly sure (3 of 5 papers). The KV cache is uncited in InfiniGen but cited in
  DistServe B3.12, so the borderline cases differ between authors.
- **Contradicted: "a mere mention of a name is cited ... at its first mention in the
  paper and in each further section"**, for household names. Names used in passing stay
  uncited:
  - Linux and FreeBSD (Proto I13.3-I13.4), "Linux's ftrace" (Proto §5.1);
  - NVLINK and InfiniBand (DistServe B5.9, §3.3);
  - "e.g., AWS Lambda" (REWIND B1.1, B3.1);
  - DOOM (Proto I13.4);
  - CPU models and OS versions in every setup paragraph (5 of 5 papers).

  The same name *is* cited when the paper builds on it: "the Linux kernel [34]"
  (REWIND I4.1). Suggested rule: a household platform, OS, cloud service or hardware
  part gets a slot only when it is used (USE) or is the subject of the sentence's claim.
  Sure (4 of 5).
- **Partly contradicted: the repeat rule** ("first mention ... in each further section").
  Confirmed for prior systems that a section describes (InfiniGen H2O B21.3 and
  DeepSpeed/FlexGen B15.2; REWIND Groundhog B9.23; Proto B6.1). Not followed in three
  cases:
  - a name inside the authors' own measurement sentence stays uncited when the next
    sentence cites it (InfiniGen B21.2 → B21.3);
  - in related work, a name cited many times before is not re-cited ("H2O and Sparse
    Transformer [13]": only the new name gets the bracket);
  - REWIND B2.7 "So called warm containers ..." stays uncited in background, though the
    intro cited 7 works for the practice.

  Medium sure. The section rule over-cites somewhat; a rule "re-cite when the sentence
  *describes* the named work, or takes a new fact from it" fits better.
- **Contradicted: "a general term or a category is cited once in the paper".**
  Categories are re-cited:
  - when a sentence attributes a new property to them: Proto B7.3 → B7.4, "depth-oriented
    labs [59, 26, 19]" twice in adjacent sentences;
  - in a new section: DistServe I1.6 "existing LLM serving systems [31, 54]", then B4.4
    "Current serving systems [9, 32, 54]";
  - the KV-separation origin [3] four times in AegonKV (I2.1, I2.5, I4.2, I4.9).

  Medium sure (3 of 5).
- **Contradicted: the claim rule "written only when a quote from the work's abstract
  says it".** At least 9 of the 40 EVIDENCE citations in my papers go to sources without
  an abstract:
  - vendor whitepapers and case-study pages (REWIND I2.3 [31], B1.2 [36], B1.3 [31]);
  - an industry blog (REWIND B1.8 [56], B2.5 [56]);
  - LWN (REWIND B9.7 [10]);
  - kernel docs (REWIND B10.7 [55]);
  - a student newspaper (Proto I3.1 [27]);
  - official docs (Proto B11.7 [37]).

  Other claims are stated deep in a paper's body, not in its abstract: workload
  characterisation in AegonKV I2.4 [10, 11], hardware limits in AegonKV I3.9 [23]. A
  strict abstract-quote rule cannot write these, which is one reason the tool's
  introductions and backgrounds come out thin. Suggest accepting body text and web
  pages as quote sources for WORLD and industry claims, or at least listing such
  candidates for the author. Sure about the pattern (3 of 5).
- **Contradicted in part: "fact: 1, only when a paper's quote states that very number;
  otherwise listed for the author".** The authors cite numbers to:
  - model reports (InfiniGen I1.3 "512 tokens [51]", "50 pages of text [3]");
  - a ranking site (Proto I3.2 [15]);
  - tech news (Proto B11.5 [51]);
  - a systems paper (REWIND I2.11 [17]).

  Numbers about a named model or product ride on the name's citation (InfiniGen I1.4
  "Claude 3 [6] and Gemini 1.5 [53] can even process up to 1 million tokens"). The rule
  is safe, but it moves most intro numbers into the report. A cheap gain: when the number
  belongs to a named entity, the name slot already gives the right citation. Medium sure.
- **Contradicted: count caps for practice and adoption claims.** "Class + typically /
  usually + verb" and "extensively embraced" sentences carry 7-8 works in one bracket:
  - REWIND I2.12, 7 works;
  - AegonKV I2.1 [3–9], 7 works;
  - DistServe related work, 8 works for "systems optimized specifically for
    Transformer-based LLMs";
  - Proto B8.2: 16 citation slots (13 works) in one sentence, over the 15 cap.

  A claim gets at most 3 and examples at most 5 under the current rules. Suggest
  treating "class of systems + typically/usually/commonly + practice" as EXAMPLES (the
  systems that do it), with a cap of 7. Medium sure (3 of 5).
- **Contradicted: category "most-cited first, at least 50 citations each".** In niche
  areas the authors cite the works they discuss, many of them low-impact or not papers
  at all:
  - AegonKV [13–16] (RepKV, NVKVS, uCleaner, SineKV);
  - Proto course pages and GitHub repos (B7.3, B8.2);
  - REWIND workshop papers in I2.12.

  The 50-citation floor would replace them with off-topic famous works. Suggest using it
  only as a tie-breaker. Medium sure (3 of 5).
- **Missed: a citation held back to the end of a short paragraph.** InfiniGen B7.1-B7.3
  state a prior finding uncited and B7.4 closes with "Prior work has shown that ... [65,
  19]". REWIND B1.4 "is known to provide strong security for two reasons" is uncited and
  the reasons carry the citations. The current "introduction of a list" rule covers only
  lists. Suggest: when a later sentence of the same paragraph sources the same claim,
  the earlier general sentence gets no slot. Medium sure (2 of 5, plus 17 FORWARD cases
  overall).
- **Missed: a described but unnamed technique or system** gets 1 work, its origin, at
  the end of the description or at the describing phrase:
  - DistServe B5.3 "An advanced variant of continuous batching [9]";
  - REWIND I3.2 "this checkpoint-restore (C/R) approach ... [4]", after a 3-sentence
    description;
  - AegonKV I3.18 left one uncited (MISSING).

  The "study" reason covers described studies only; extend it to described techniques
  and systems. Medium sure (2 of 5).
- **Contradicted in part: "its verdicts on prior work → no citation".** A verdict the
  authors did not measure themselves, but that another paper reported, is cited:
  - REWIND B9.22 "CRIU ... incurs high overhead of (de)serializing snapshot of a process
    [4, 60]";
  - REWIND B9.12 "fork cannot eliminate quasi-persistence of files [13]";
  - a verdict over "existing work in this area" cites the works judged (AegonKV I2.9
    [13–16]).

  The rule is right for verdicts that follow the authors' own analysis (38 of 43 uncited).
  Medium sure.
- **Contradicted (owner's rule, so only reported): "never in figure and table captions".**
  InfiniGen cites datasets and a technique in 3 captions (Fig. 4 and Table 1 "PG-19
  dataset [52]"; Fig. 19 "position interpolation [12]"). The other papers' captions
  could not be told apart from body text. Low confidence (1 paper).
- **Missed, small: a source chosen for the sentence's purpose.** Android is cited to a
  paper on teaching with Android (Proto B4.2); Embedded Xinu goes to its system paper in
  B2.2 and to its course page in B6.1, where the topic is assignments. The name rule
  ("the work that introduced it, or its official page") would pick the wrong work here.
  Low-medium (1 paper).

## Why the tool's introductions come out thin (diagnosis from these papers)

Of 70 outside-facing intro sentences, 30 are cited and carry 71 works. Most of those works
come from sentence types that the current rules either do not write or would cap:
- FIELD lists with one bracket per application, 2 works each (InfiniGen I1.1, 8 works);
- adoption and practice claims with 7 instances (AegonKV I2.1, REWIND I2.12);
- numbers sourced to model reports and web pages (InfiniGen I1.3, Proto I3.2);
- WORLD facts sourced to vendor pages, workload studies or blogs (REWIND I2.3, AegonKV
  I2.4);
- unnamed used artifacts (InfiniGen I6.1, REWIND I4.2, DistServe I1.8);
- historical or engineering examples (Proto I4.5, I7.5).

Fixing the claim-source restriction, adding the used-artifact reason and allowing up to 7
instances for practice and adoption claims would recover most of these.

## Rules my papers confirm

- No citation for the paper's own content; only the outside name, technique or category
  inside such a sentence gets a slot (18 cited of 234 own-content sentences, all for
  embedded outside entities). 5 of 5.
- No citation in the abstract (5 of 5), the roadmap, contribution bullets or pseudo-code.
- The introduction of a list whose items come next carries no citation (Proto B2.1, B7.2,
  B8.1; InfiniGen I1.2; DistServe I1.2). 4 of 5.
- Name: 1 work, the origin paper or the official page (or repo) of the software. 13 of 19
  ORIGIN sentences have n=1; the others hold several names, one work each. 5 of 5.
- A list of names or of categories with their own literature gets one slot per item
  (Proto B2.2, B2.4, B8.2; InfiniGen I1.1; InfiniGen and DistServe related work). 4 of 5.
- A claim gets 1-3 works: 31 of 40 EVIDENCE sentences have n ≤ 2. The exceptions are
  "widely recognized" (5) and "as also observed in prior work" (4).
- "prior work" phrases that introduce a discussion get the works they stand for, 2-4
  (InfiniGen B20.1, B14.7; AegonKV I2.9; Proto I7.4).
- A work is cited again where the sentence takes something new from it (REWIND
  Groundhog about 9 times; AegonKV WiscKey 4 times).
- The citation follows the anchor words: at the name, at the category noun or at the end
  of the claim's clause. In concession+verdict sentences it closes the concession before
  the verdict (InfiniGen B18.2, Proto I4.1, B12.1).
- A phrase that points back to the previous sentence's works gets no slot ("these
  offloading-based inference systems", InfiniGen I3.2).
- Footnotes can be cited; nothing in my papers contradicts this, although their footnotes
  happen to hold no citations.
