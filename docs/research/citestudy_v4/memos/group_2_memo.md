# Group 2 memo: Task INTRO (introductions and background)

Analyst 2, second wave. Labels: `out/group_2_labels.jsonl`.

## What was read

| paper | venue | I sentences (cited) | B sentences (cited) | all labels (cited) |
|---|---|---|---|---|
| 2312.05652 AshN quantum gate scheme | ASPLOS 2024 | 42 (7) | 25 (2) | 67 (9) |
| 2510.10620 DCP dynamic context parallelism | SOSP 2025 | 45 (14) | 71 (12) | 116 (26) |
| 2312.06902 Perseus energy bloat | SOSP 2024 | 36 (12) | 48 (7) | 84 (19) |
| 2404.00966 GTS GPU tree index | SIGMOD 2024 | 83 (18) | 0 (0) | 83 (18) |
| **total** | | **206 (51)** | **144 (21)** | **350 (72)** |

Caveats, which limit some counts:
- 2312.05652 (AshN) renders every citation as an empty `[]` and has no reference list. I can see
  where the brackets are, but not how many works each holds or which ones. Its `n` is `null`.
- 2404.00966 (GTS) has no background section. Related work comes straight after the introduction.
- The packs leave out parts of the other sections (marked `(...)`). So "cited elsewhere in the paper" is a lower bound.
- Many B ids in DCP (B16-B29) and Perseus (B11-B21) are figure captions or bare sub-caption
  labels such as "(a)". Of the 144 B labels, 34 are captions, and none of them is cited. DCP also
  has 6 caption labels in the introduction (I12.x, I13.x), and 2 of those are cited.

Overall: 72 of 350 sentences are cited. Uncited reasons: OWN 183, COMMON 32, GENERIC 25,
COVERED 16, FORWARD 11, REPEAT 6, MISSING 3, HEDGED 1, HOUSEHOLD 1. Only 3 uncited sentences
are ones I think a careful reviewer would want cited (AshN B6.1, DCP B8.1, Perseus B9.2).

Where the bracket sits, over the 72 cited sentences:
- 32 have it only at the end of the sentence.
- 30 have it only mid-sentence, right after a name, a group phrase or a number.
- 10 have both.
- 15 sentences carry 2 or more brackets.

When the sentence has a name, a number or a list, the bracket goes right next to it. It does not
move to the end.

---

## 1. Trend and adoption sentences

There are 8 sentences whose role is FIELD (importance, trend or adoption): 6 are cited, 2 bare.

**Rule 1a: a trend sentence that names no instances is still cited with instances (systems,
models, application papers), not with a survey or a market report.** 4 of the 6 cited trend
sentences, in 3 of 4 papers, do this. No trend sentence in my papers cites a survey.
- DCP I1.1, "State-of-the-art AI systems have achieved remarkable performance across a diverse
  range of tasks [32, 11, 4, 19, 22]": 5 recent frontier-model reports (GPT-4o, DeepSeek-R1,
  Claude 3, Gemini 2.5, Nova), all from 2024-2025.
- Perseus B2.1, "Large model training is mostly dominated by 3D (data, tensor, and pipeline)
  parallelism [57, 72, 82, 45, 5]": 5 frameworks and training reports that use it (Megatron-LM,
  MT-NLG, BLOOM, Merak, Falcon), not the origin papers of each kind of parallelism.
- GTS I4.1, "Recent advancements in similarity search have turned towards GPU-accelerated methods
  [Zhou et al. (2018)]": a single instance.
- GTS I1.2, "significance across diverse domains, including multi-media retrieval, decision making,
  and visualization recommendation [4 works]": one application paper per domain, all 2019-2023.

**Rule 1b: the exception is a trend that a known paper states as a finding.** Then that paper is
cited. Seen once: Perseus I1.1, "As DNNs continue to grow in model and dataset size [40, 32]",
cites Kaplan et al. and Chinchilla (the scaling laws), placed right after the trend clause.

**Rule 1c: when an example sentence follows the trend sentence, the trend sentence stays bare
and each fact in the example sentence gets its own bracket.** Seen in 2 papers:
- DCP I1.2 ("A notable trend ... is the increasing context length") is bare. Then I1.3: "GPT-4o
  supports a 128K context window [32]; Claude 3.5 Sonnet ... 200K [4]; Gemini 2.5 Pro ... 2M tokens
  [19]". These 3 works were already cited in I1.1, and they are cited again because the sentence
  takes a new number from each.
- Perseus I1.1's second clause ("the energy consumption ... is increasing as well") gets its
  sources in I1.2 and I1.3: "1.3 GWh [63]", "11.9 GWh [29]", "for a year [2]".

**Rule 1d: claims about practice (costs, datacenter constraints) cite source documents, mostly
non-papers.** Perseus I1.4 "made power delivery a primary challenge in building datacenters
today [11, 53, 12, 52, 9]": 5 documents. Two are CBRE reports, one a McKinsey report, one a
HotChips keynote, and one a Joule commentary.

**Rule 1e: the paper's first sentence is cited in 3 of 4 papers** (DCP: 5 works, Perseus: 2,
GTS: 1 landmark survey). It is bare only when it is generic: AshN I1.1, "With the advent of
quantum computing, ... has become a critical factor".

The sixth cited trend sentence is GTS I3.5, "heightened the demand for managing ... large-scale
dynamic data, as seen in the exponential growth of DNA data generation ... [Gupta et al. (2021)]".
It cites one systems paper that documents the example it names.

How many works: 1-5 for instances. 1 when the trend is narrow (GTS I4.1, I3.5), 4-5 when it is
broad (DCP I1.1, Perseus B2.1, GTS I1.2).

## 2. Unnamed groups of earlier work

19 sentences hold a phrase such as "existing CP approaches", "recent works", "some researchers",
"Most methods" or "previous instruction sets". 10 are cited and 9 are bare.

**Rule 2a: cite the group where it is introduced, or where the sentence makes a specific claim
about it.** Leave it bare when the sentence points back to a group cited in the previous sentence
or paragraph (6 cases: AshN I9.2 and I10.5; DCP I3.1 and B7.2; GTS I5.3 and I7.2). Leave it bare
too when the next sentences name the members with citations (3 cases: DCP I5.4 and B6.1, Perseus
I6.3 "Existing works fall short on both fronts." followed by "EnvPipe [15] ..." and "Zeus [86] ...").

**Rule 2b: how many works.** The 10 cited group brackets hold 4, 3, 4, 4, 3, 5, 3, 5, 3 and 1
works (median 3.5, maximum 5). A named category (not a "prior works" phrase) can hold more: GTS
I4.4 "Distance table-based methods [6 works]".

**Rule 2c: the works come from the paper's own pool.** 29 of the 35 works in these brackets are
cited again in design, evaluation or related work. The 6 that are not are 3 works from Perseus
(one in I2.3, two in B8.3) and 2 GPU approximate-search works from GTS I6.1, which may be
artefacts of the cut packs, plus Ulysses in DCP, which reappears only in background.
Examples:
- DCP I2.1, "recent approaches adopt context parallelism (CP) ... [23, 28, 14, 20]": all 4 come
  back in background B6.2-B6.5, 3 in related work, and LoongTrain is a baseline.
- GTS I3.4, "Existing CPU-based methods, such as MVP-tree [..], ... and EGNAT [..], often fall
  short": all 5 works come back in related work; MVPT and EGNAT are baselines.
- Perseus I2.1, "recent works on accelerating large model training [57, 90, 45]": Megatron-LM
  (background, eval), Alpa (related work), Merak (the framework the paper builds on).

**Rule 2d: a later claim about part of the group cites only the members it is true of.**
- DCP I5.3, "Existing static context parallelization schemes are primarily designed for causal
  attention [28, 14, 20]": I2.1's set minus Ulysses (head-parallel).
- DCP B6.5, "Most methods [49, 14, 20, 30] use a placement that optimizes ... causal mask":
  the bracket sits right after "Most methods" and uses the implementation RFA [49] instead of
  RingAttention [28].

**Rule 2e: "recent works show that ..." brackets include the authors' own work.** Perseus I2.3:
3 of 5 works are by the authors (Zeus, the carbon-aware training paper, a workshop paper). GTS
twice lets its own survey stand for a group: I11.2 "Existing CPU-based approaches rely on
pre-computed distances ... [Chen et al. (2023)]", and I1.3.

**Rule 2f: a verdict sentence about the group carries the group's citations when it is the
paper's first statement of that verdict.** DCP B10.6, "These sparse masks are not supported by
current context parallelism frameworks [49, 14, 20, 30]". GTS I3.4 (above). After that, verdicts
on the same group are bare (DCP I3.2, I3.3, B7.3; GTS I4.5, I5.3, I6.2).

## 3. The introduction's results and design paragraphs

**Rule 3a: baselines and workloads named in the introduction are cited there, at the name, even
though they are cited again in the evaluation.** 3 of 3 cases where a name appears (2 papers).
- DCP I11.1, "against state-of-the-art CP frameworks including TransformerEngine [30] and
  LoongTrain [20]": 2 of 2 named baselines. The third baseline, RFA, is not named and not cited.
- Perseus I9.1, "Evaluation on large models (GPT-3 [8], BERT [19], T5 [66], Bloom [82], and a
  scaled-up version of Wide-ResNet [87])": 5 of 5 workload models. GPT-3 is cited a second time in
  the introduction (it was already cited in I1.2).
- Perseus I6.4 and I6.5 cite the two baselines EnvPipe [15] and Zeus [86] at their names in the
  positioning paragraph. Both had already been cited inside a group bracket (I2.3), so a name gets
  its own bracket at its first mention by name.

Baselines referred to without a name are bare: GTS I17.3, "outperforms existing CPU baselines by
up to two orders of magnitude and even surpasses GPU-based general methods".

**Rule 3b: a technique first named in the introduction's design summary is not cited there.
The citation waits for the design section.** 0 of 4 cases are cited:
- DCP I6.4, "formulating it as a hypergraph partitioning problem"; cited in design 4.2 and eval
  (KaHyPar [38]).
- Perseus I7.4, "a graph cut-based algorithm".
- GTS I8.2, "built using iteratively chosen pivots"; the pivot algorithm (FFT [Hochbaum and Shmoys])
  is cited only in design 4.3.
- GTS I11.7, the cache-table update; the LSM-tree it is modelled on [Luo and Carey (2020)] is cited
  only in design 4.4.

The one exception is a contribution bullet that cites the solver it relies on: DCP I9.1,
"enabling efficient solutions using established algorithms [38]".

**Rule 3c: other building blocks (FlashAttention, Triton, NCCL, Megatron-LM, Redis, QFactor,
Cirq) are not mentioned in the introduction at all.** So there is nothing to cite there.

**Rule 3d: a result the paper borrows can appear as "We show" in the introduction and be credited
only later.** Perseus I7.1, "We show that characterizing the optimal time–energy Pareto frontier is
NP-hard not only to solve, but also to approximate", is bare. B6.4 says the same thing with
"[74]" (Svensson 2012). A tool should not treat the introduction's "We show" as proof that the
result is the paper's own.

## 4. What a tool might miss, and what it might cite that authors leave bare

### Sentences authors cite that a tool might miss

- **T1. One bracket right after each number, from the document that states it.** This happens in
  all 5 NUMBER sentences (DCP I1.3 with 3 brackets, I4.3; Perseus I1.2, I1.3, B8.2). The sources
  are often not papers: model system cards, a Google blog post, keynote slides (Hamilton CIDR'24),
  and a US government web page (EIA). Test: a sentence with a measured quantity (GWh, 0.11%, 128K
  tokens, 10-50%) that the paper did not measure needs a source document. The author usually has
  to supply it, but the place is certain.
- **T2. Captions that name a dataset.** DCP I12.2 and I13.2 cite LongAlign [5] and
  LongDataCollection [41] at their names inside figure captions. These are 2 of the 40 caption
  labels in my packs; every other caption is bare.
- **T3. Verdict sentences about named works or a named group.** 6 of 22 VERDICT sentences are
  cited: DCP I2.2, I5.3, B10.6; Perseus I6.4, I6.5; GTS I3.4. Test: the verdict's subject is a
  named system ("EnvPipe [15] is limited to ...") or a group not yet cited in this paragraph.
- **T4. Named techniques in background explanations get the origin paper at the name.** DCP B2.5
  "the online softmax trick [10, 34]", B6.2 ring [28, 49], B6.3 all-to-all [23], B10.3 causal
  blockwise mask [6], B10.4 "RLHF [33] or DPO [36]"; Perseus B3.2 "the 1F1B schedule [57]". Test:
  in a TECH sentence, a technique name (often "the X trick", "X mask", "X schedule") gets 1-2
  works right after the name. That includes names first said aloud here even though the intro
  hinted at them ("reinforcement learning-based post-training" was bare in DCP I5.5).
- **T5. "X is an important problem for Y [..]": the importance is shown by 4 works that tackle X.**
  Perseus I4.2 and again in B3.4.
- **T6. The background repeats the introduction's claims and re-cites them, with small changes
  to the set.**
  - Perseus B3.4 vs I4.2: PipeTransformer swapped for GPipe.
  - Perseus B8.2-B8.4 vs I5.2: same groups, plus MegaScale and the TPUv4 resiliency paper in B8.4.
  - DCP B10.2 vs I5.6: [27] swapped for the attention-sink origin [46].
  - DCP B10.4 re-cites FlashMask [43] from I5.5.

  Test: a claim restated in a new section is cited again.
- **T7. A "one way to ... is to ..." hypothetical that existing systems already do.** DCP B8.1,
  "One way to improve the communication efficiency is to allow dynamic adjustment of CP and DP
  degrees", is bare. The paper's own related work says ByteScale [18] and FlexSP [44] do exactly
  this. I mark it MISSING. Test: look for a match in the paper's own related-work pool.
- **T8. A named theorem or decomposition in the background.** AshN B6.1, "One useful
  decomposition ... is the KAK decomposition", is bare, and so is the theorem statement in B7.1.
  MISSING.
- **T9. Attribution phrases where the bracket stands in for the subject or follows the verb.**
  AshN I10.1 "Like [], we ...", I10.2 "As pointed out by [], ...", I10.6 "the experiment and
  numerical simulation performed in [] ...", I11.1 "the scheme in [] ...", I12.1 "a related paper
  [] was posted". Test: "as pointed out by", "like", "performed in", "the scheme in" followed by
  a work.
- **T10. Hardware or platform limitations backed by a systems paper, not a vendor document.**
  GTS I5.2 [Shahvarani and Jacobsen (2016)] and I11.5 [Winter et al. (2021)]. A tool looking only
  for hardware sources would miss these.

### Sentences a tool might cite that authors leave bare

- **O1. Textbook background in a mature field.** AshN B1.1-B5.3 is 14 sentences of quantum
  mechanics basics (Hilbert space, Hamiltonian, Pauli operators, SU(2^n)) with no textbook cited.
  DCP B2.1-B2.4 (attention notation) is bare too. Test: a definition, notation or derivation of a
  standard formalism.
- **O2. Common-knowledge claims, even when flagged.** AshN I2.3 "It is widely accepted that adding
  more instructions increases code density", I2.5 and I2.9 (classical chip cost) are all bare.
- **O3. Topic sentences whose next sentences carry the citations.** 11 FORWARD cases, for example
  DCP I1.2, I5.4, B6.1 and B10.1; Perseus I6.3 and B8.1; GTS I3.1 and I4.3 ("These methods can be
  categorized into distance table-based and tree index-based methods.").
- **O4. Sentences that continue about a just-cited work or group.** 16 COVERED cases, for example
  AshN I4.4 and I11.2; DCP B4.3; GTS I4.5 and I6.2.
- **O5. Technique names in the introduction's design summary.** See 3b: 4 cases, 0 cited.
- **O6. Names cited earlier, mentioned again in a new section without taking anything new.**
  - Perseus B3.1 "We profile GPT-3 1.3B on NVIDIA A100 GPUs" and B5.2 "For Wide-ResNet ..." are
    bare. Both names were cited in the introduction.
  - DCP B5.2 defines CP without re-citing it.
  - DCP sub-captions B24.1-B26.1 name the masks bare.

  The opposite cases: DCP B4.2 "libraries like FlashAttention [10]" and Perseus I6.4/I6.5 cite a
  work again because this is where the reader first meets its name, not because the section is
  new.
- **O7. Category or platform lists in footnotes.** AshN I3.1 "mainstream platforms such as
  superconducting circuits, trapped-ions, and neutral atoms" is bare.
- **O8. Testbed and cloud names.** DCP I12.2 "Amazon EC2 p4d.24xlarge", "8B GPT model"; Perseus
  B3.1 A100 and B10.3 A40: all bare.
- **O9. Terms the paper defines on the spot.** AshN B9.1 "is called the Weyl chamber" and B9.2
  "interaction coefficient" are defined by formula right there and left bare.
- **O10. A generic hardware fact inside a list item.** GTS I7.8 "GPU cores are typically optimized
  for parallelizing simple and similar tasks" is bare. The item closes with one citation at its
  last sentence, I7.10 ([Kim et al. (2018)]), rather than one per claim.

## Other regularities (all papers)

- **One bracket per item in a list of causes or examples.** Perseus I5.2 has 4 brackets (5, 3, 3
  and 3 works). GTS I3.4 has 3 brackets, one per named index. AshN I4.3 "the fSim gate family []
  and the XY interaction family []" has one per instance. Perseus I9.1 has 5 brackets, one per
  model.
- **A paragraph-closing pointer instead of cited technical sentences.** AshN B11.3 "More details
  can be found in []." covers B11.1-B11.2. AshN B10.2 is the only citation in its 4-sentence
  paragraph.
- **The same work is cited at the same claim inconsistently within a paper.** Perseus credits
  1F1B to [57] in B3.2 and to [56] in design 4.4. DCP cites the Claude 3 card [4] for "Claude 3.5
  Sonnet". These are the authors' own errors, and a tool cannot be scored against them.
- **SELF.** Perseus cites 3 of its own works in one group bracket (I2.3), and Zeus is also its
  baseline. GTS cites its group's survey 2 times in the introduction and 4 or more times overall.
  AshN's brackets cannot be checked.

---

## Part C: comparison with the tool's current rules

Sizes: 4 papers, 350 labelled sentences, 72 cited. For each bullet: the rule, what my papers do,
the evidence, and how sure I am.

### Rules my papers contradict, or cases the rules miss

- **C1. A technique name inside the paper's own design sentence gets a slot (Step 1: "Inside such
  a sentence only an outside name, technique or category gets a slot").** My papers do not do
  this in the introduction's design summary: 0 of 4 such technique names are cited there. They
  are cited in the design section instead.
  - DCP I6.4 "formulating it as a hypergraph partitioning problem" (cited in design 4.2).
  - Perseus I7.4 "a graph cut-based algorithm".
  - GTS I8.2 "iteratively chosen pivots" (FFT cited in design 4.3).
  - GTS I11.7, the cache-table update (LSM-tree cited in design 4.4).

  The only exception is one contribution bullet that cites the solver used, DCP I9.1 "using
  established algorithms [38]". Proposal: in introduction paragraphs whose subject is "we" or the
  system, skip technique slots for building blocks, unless the sentence names a specific tool.
  *Fairly sure: 4 cases in 3 papers.*
- **C2. "Its insights, observations and challenges" are own content, and a verdict on prior work
  gets no citation.** My papers cite a field difficulty when it is stated as a fact about the
  field, hardware or prior work, with evidence from others. 7 cases in 3 papers:
  - DCP I2.2 "These methods ... incur additional communication overhead [13, 47]": the drawback
    of the cited CP methods is backed by reports from others who used them (Llama 3, LongVILA).
  - Perseus I2.1 "energy optimization remains an open challenge [68, 63]".
  - GTS I3.2 "The absence of coordinate information in metric spaces restricts ... [Mao et al.
    (2012)]", I3.3, I5.2, I7.10 and I11.5.

  What stays bare is the paper's own challenge list: GTS I7.1, I10.1 and I11.1 ("Challenge I:
  ..."), DCP B13-B15. Test: "Challenge N:", "we must", or "our goal" is own; an impersonal
  present-tense statement that a property of the field, hardware or existing systems causes a
  difficulty gets a claim slot. *Fairly sure.*
- **C3. "A number about a named system rides on the name's slot."** This holds when the system's
  own document states the number: DCP I1.3 (3 numbers from vendor cards and a blog) and I4.3
  (Llama 3 report). It fails when a third party reported the number: Perseus I1.2 "training GPT-3
  [8] reportedly consumed 1.3 GWh [63]" has a name slot plus a separate fact slot (the Patterson
  et al. measurement study). Even when the number rides on the name's work, the authors put the
  bracket after the number, not after the name: "GPT-4o supports a 128K context window [32]".
  The signals for a separate slot: "reportedly", and a cost or energy figure about a model.
  *Moderately sure: 1 contradicting case, 4 agreeing.*
- **C4. "A named technique: 1 (the work that introduced it)."** In DCP, 4 of 9 technique brackets
  hold 2 works: the origin plus the well-known system that implemented or popularized it.
  - B6.2 ring pattern [28 RingAttention, 49 Ring Flash Attention].
  - I5.6 lambda mask [21 LM-Infinite, 27 Infinite-LLM].
  - B10.2 [21, 46 StreamingLLM].
  - B2.5 online softmax [10 FlashAttention, 34 Rabe & Staats].

  Three brackets credit a work that is not the origin: B2.5 (above), Perseus B3.2 "1F1B
  schedule [57]" (Megatron SC'21, while design 4.4 credits [56]), and GTS I3.3 "like edit distance
  [Zeng et al. (2023)]" (a recent close paper, not Levenshtein). Proposal: allow up to 2, the
  origin plus the work the paper's community knows the technique from. Do not score a non-origin
  author choice as the truth. *Moderately sure.*
- **C5. "A claim: 1-3 works" (owner's rule).** Perseus gives 5 works to broad world or practice
  claims:
  - I1.4 power delivery: 5 reports.
  - I2.2's second bracket: 5.
  - B8.4 stragglers rise with scale: 5.
  - B8.2 "10-50% slowdown [5 works]", a range pooled over 5 sources, against the fact rule's 1.

  That is 4 sentences, all in one paper; the other 3 papers stay within 1-3 for claims. I only
  report this, because the owner set the rule. *Unsure whether it generalizes; it is one paper's
  style.*
- **C6. "A mere mention is cited ... at its first mention in each further section."** My packs
  show the opposite. Perseus B3.1 "We profile GPT-3 1.3B on NVIDIA A100 GPUs" and B5.2 "For
  Wide-ResNet, ..." are bare in §2, although both models were cited in §1. In my packs I found no
  case where a mere mention is cited again just because the section is new. Every re-citation I
  saw happens because the sentence takes something new (DCP B10.4 FlashMask's mask) or because
  this is where the reader first meets the name. Proposal: inside the paper's own measurement or
  setup sentences in the background, a name already cited is not cited again. *Moderately sure:
  2 cases, 1 paper, no counter-case.*
- **C7. Captions: "only the name of an outside system, model, dataset, benchmark or technique
  shown gets a slot".**
  - Datasets: confirmed. DCP I12.2 "LongAlign [5]" and I13.2 "LongAlign [5] and LongDataCollection
    [41]" (2 of 2 dataset names in captions are cited).
  - Techniques: contradicted. DCP B17.2 "causal mask" and B24.1-B26.1 "Λ-shaped", "Causal
    blockwise", "Shared question" are all bare (0 of 4).
  - Models: DCP I12.2 "8B GPT model" is bare.

  Proposal: in captions, cite datasets, benchmarks and systems used; do not cite technique or
  model names already cited in the text. *Moderately sure: 1 paper, 40 caption labels.*
- **C8. "A category: 2-5 representative works."** Three times, all in GTS, a category gets 1 work:
  - I2.1 "graph-based methods [Wang et al. (2021)]", a survey.
  - I4.1 "turned towards GPU-accelerated methods [Zhou et al. (2018)]", one instance.
  - I11.2 "Existing CPU-based approaches ... [Chen et al. (2023)]", the authors' own survey.

  A survey standing in for a category or a group is a real pattern. The rule allows it only for
  "a broad concept". *Unsure: 3 cases, 1 paper.*
- **C9. "A list of applications, domains or consequences gets one spot per item" (2-5 works
  each, as a category).**
  - Causes: confirmed. Perseus I5.2 has one bracket per item, with 5, 3 and 3 works, plus 3 for
    the trailing claim.
  - Application domains: GTS I1.2 has one bracket at the end with about 1 work per domain (4
    works for 3 domains).

  Proposal: an application domain needs 1 representative application paper, not 2-5. *Unsure:
  1 case.*
- **C10. A prior_work phrase "pointing back to works named earlier in the paragraph or the
  section" gets no slot.** DCP I5.3 "Existing static context parallelization schemes are
  primarily designed for causal attention [28, 14, 20]" comes 3 paragraphs after the group was
  cited (I2.1) in the same section, and it is cited because it makes a new, narrower claim. The
  bracket lists only the members the claim is true of (Ulysses dropped). DCP B6.5 "Most methods
  [49, 14, 20, 30]" is tailored the same way. Proposal: a back-pointing group phrase with a new
  checkable claim gets the subset of the paper's pool that the claim fits. *Moderately sure: 2
  cases.*
- **C11. Trend sentences cite instances.** Confirmed 4 of 6 (see below). The rules miss one case:
  a trend that a known paper states as its finding is cited with that paper. Perseus I1.1 "As
  DNNs continue to grow in model and dataset size [40, 32]" cites the scaling-law papers, not
  big models. *Unsure: 1 case.*
- **C12. The list rule (one category slot per item) would over-cite a footnote's platform
  list.** AshN I3.1 "mainstream platforms such as superconducting circuits, trapped-ions, and
  neutral atoms" is bare. An aside that only qualifies the main text (a footnote, "at least for
  ...") does not seem to need examples. *Unsure: 1 case.*
- **C13. Cases where the tool would be right and the authors are not.** Scoring should not count
  these as false positives:
  - AshN B6.1, the KAK decomposition, named and stated as a theorem with no citation.
  - DCP B8.1, "One way ... is to allow dynamic adjustment of CP and DP degrees", which ByteScale
    and FlexSP (cited in the paper's own related work) already do. The rules do not catch this
    one either. A possible check: an "one way to X is Y" hypothetical whose Y matches a system in
    the paper's pool.

  *Sure that these are author omissions; unsure how often they occur.*
- **C14. "Name: one work."** GTS cites conference and journal versions together for MVP-tree
  [Bozkaya and Özsoyoglu (1997), (1999)] and EGNAT [Marín et al. (2007), Navarro and Paredes
  (2011)]. It does so in the introduction (I3.4), related work and the baselines. *Unsure, minor:
  1 paper.*

### Rules my papers confirm

- No citation for the paper's own results, design, insights, claims to be first, roadmaps or
  list introductions: 0 of 61 OWN_IDEA and 0 of 17 ROADMAP sentences are cited. Claims to be
  first (AshN I8.1, GTS I14.2) are bare. List introductions (AshN I5.4, DCP B12.3, Perseus I10.1,
  GTS I12.1) are bare.
- Textbook explanations are bare: AshN B1.1-B5.3 (14 sentences); DCP attention notation B2.1-B2.4.
- A general sentence whose examples follow is bare: 11 FORWARD cases, for example DCP I1.2 ->
  I1.3, I5.4 -> I5.5/I5.6, Perseus I6.3 -> I6.4/I6.5.
- A sentence continuing about a just-cited work is bare: 16 COVERED cases. Back-pointing group
  phrases are bare: 6 cases.
- Trend and adoption sentences cite instances: 4 of 6 (DCP I1.1, Perseus B2.1, GTS I1.2, I4.1),
  and no surveys.
- A "prior works" phrase gets works from the paper's own pool: 29 of 35 works are cited again in
  design, evaluation or related work. Never more than 5 works.
- A named system gets one work at its name, and a list gets one bracket per name: GTS I3.4,
  Perseus I9.1, DCP I11.1, AshN I4.3.
- A name already cited inside a group bracket is cited again where the reader first meets the
  name: Perseus I6.4 EnvPipe, I6.5 Zeus; DCP B4.2 FlashAttention, I11.1 TE and LoongTrain. This
  is right as long as the tool tracks "name met" separately from "work already cited".
- Facts: one source per number, placed right after the number, often a non-paper (system card,
  vendor blog, keynote slides, EIA page): 5 sentences. A tool can rarely find these, so reporting
  them for the author is right.
- Within a paragraph a work is cited again only for a new claim: DCP I1.1 -> I1.3 (the same 3
  works, now for their numbers).
- A claim restated in a later section is cited again: Perseus B3.4 and B8.2-B8.4 repeat I4.2 and
  I5.2 with their citations.
- Footnotes are cited (AshN I11.1). Pseudo-code is bare (DCP B3.1). Household names, testbed
  hardware and cloud instances are bare (A100, A40, EC2 p4d.24xlarge).
- Precedent and attribution phrases get the followed or quoted work: AshN I10.1 "Like [], we ...",
  I10.2 "As pointed out by [], ...", I10.6 "performed in []".
- Category sizes in the introduction stay within the rule's limit of 7: the most in one bracket is
  6 (GTS I4.4).
- A technique is cited where its paragraph first names it, and the explaining sentences after it
  are bare: DCP B2.5 online softmax, B10.3 causal blockwise mask, B4.2-B4.3 FlashAttention.
