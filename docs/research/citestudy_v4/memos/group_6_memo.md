# Group 6 memo: Task SELECT (which works authors choose)

Analyst 6, second wave. Labels: `out/group_6_labels.jsonl` (one line per citation bracket of
every cited `I`/`B` sentence; besides the guide's fields each line carries `works` (the keys),
`kinds` (my classification: paper, report, doc, repo, blog, issue, web, book) and `cites` (the
index's citation counts, null when not in the index)).

## Papers and counts

| paper | venue | cited I/B sentences | brackets | work slots |
|---|---|---|---|---|
| 2303.06324 DFCCL (deadlock-free collectives) | EuroSys 2025 | 25 | 29 | 59 |
| 2503.17924 WLB-LLM (Meta) | OSDI 2025 | 17 | 29 | 38 |
| 2404.19429 Lancet (MoE overlap) | MLSys 2024 | 17 | 24 | 42 |
| 2510.24051 Pie (programmable serving) | SOSP 2025 | 26 | 60 (48 unique) | 76 |
| 2406.18820 Universal Checkpointing (DeepSpeed team) | ATC 2025 | 33 | 58 | 88 |
| **total** | | **118** | **200 (188 unique)** | **303** |

Notes on method.
- Pie's HTML renders its three requirement paragraphs twice (I3.x and I4.x/I5.x/I6.x). The 12
  duplicate brackets are labelled (the check requires it) but marked "duplicate rendering" and left
  out of every count below, which therefore use 188 brackets and 303 work slots.
- Year = the earliest year known for the work (cited version or index year), so an arXiv paper
  counts from its arXiv year. Age = venue year minus that year.
- `elsewhere` counts the works of a bracket that the paper also cites in a section other than the
  sentence's own (introduction for `I`, background/motivation for `B`), from the ⟨cited in⟩ lists.
- Citation counts: 180 of 303 work slots have a count. Pie is mostly "not in the index" (its vLLM,
  SGLang, ToT papers have no count), and the index shows 0 for DeepSpeed Ulysses and Check-N-Run,
  which are well-cited works: index misses, not little-cited works.

### Overview: spot x principle (188 brackets)

| spot | brackets | papers | n (mean / median / max) | main principles | works cited elsewhere |
|---|---|---|---|---|---|
| technique | 61 | 5 | 1.41 / 1 / 3 | ORIGIN 33, OWN_POOL 9, LANDMARK 8, MIXED 4, NEWEST 4, SELF 3 | 67/86 (78%) |
| name | 52 | 5 | 1.12 / 1 / 2 | ORIGIN 48, other 4 | 36/58 (62%) |
| claim | 25 | 5 | 2.16 / 2 / 5 | SOURCE 17, LANDMARK 4, OWN_POOL 3, NEWEST 1 | 31/54 (57%) |
| list_item | 18 | 2 | 1.44 / 1 / 3 | NEWEST 9, LANDMARK 6, OWN_POOL 2, CLOSEST 1 | 15/26 (58%) |
| category | 16 | 5 | 2.19 / 2 / 3 | OWN_POOL 7, LANDMARK 4, SOURCE 2, other 3 | 23/35 (66%) |
| prior_work | 8 | 4 | 4.25 / 4 / 8 | CLOSEST 4, LANDMARK 2, OWN_POOL 2 | 26/34 (76%) |
| fact | 6 | 3 | 1 / 1 / 1 | SOURCE 6 | 3/6 |
| precedent | 2 | 1 | 2 / 2 / 3 | OWN_POOL 1, SOURCE 1 | 4/4 |

Overall: ORIGIN 81, SOURCE 27, LANDMARK 25, OWN_POOL 24, NEWEST 14, CLOSEST 6, MIXED 6, SELF 3,
SURVEY 2.

---

## 1. For each spot, how do authors choose the works?

### Names (52 brackets, 5 of 5 papers): the defining document, one work

- **Rule N1. A named system, model, tool or term gets the document that defines it: ORIGIN in 48
  of 52 brackets, a single work in 46 of 52.** Two works only when the thing has two defining
  documents: Megatron-LM = original paper + SC21 paper (DFCCL B37.1, B19.2, B44.2); "Pathways
  [Barham 2022, Chowdhery 2023]" = system + the model trained on it (DFCCL B40.2); "Random [Zuo,
  Chen]" gating proposed by two papers (Lancet B12.7); "CUDA-aware MPI [Kraus 2013, Team 2023]" =
  NVIDIA blog + the MVAPICH homepage (DFCCL B1.2).
- **Rule N2. When the defining document is not a paper, the official page is cited**: 20 of the 58
  name works are not research papers (doc 5, repo 4, model report 4, web/product page 3, blog 2,
  issue 1, book 1), in 4 of 5 papers. Examples: "ChatGPT [42] and GPT-4 [1]" = product pages
  (UCP I1.2); "TGI [Hugging-Face (2023)]" = GitHub repo (Pie I7.1); "CUDA stream [NVIDIA (2023b)]"
  = runtime API docs (DFCCL B8.2); "PyTorch Distributed Elastic [11]" = docs page (UCP I4.4);
  "PyTorch lightning [45]" = repo (UCP I9.5).
- **Rule N3. When a framework's name stands for one of its features, the feature's page is
  cited, not the framework's paper** (1 paper, 2 cases): "Popular DL frameworks, such as PyTorch
  [20], Megatron [41], and DeepSpeed [47], already have their checkpointing systems" (UCP I3.5):
  [20] is the PyTorch Distributed Checkpoint tutorial, [41] a README section of the Megatron-LM
  repo; only DeepSpeed (the authors' own) gets its paper.
- **Rule N4. Names are re-cited where the sentence uses them again as a subject or example, but
  bare re-mentions are left uncited.** UCP cites ZeRO [46] in I3.3, I4.4, I7.2 and again in B2.4,
  B8.4, and MT-NLG [51] in consecutive sentences B11.2 and B11.5; yet "3D parallelism and
  ZeRO-style data parallelism" in I7.6 and "Megatron-LM and DeepSpeed" in B6.2 are bare. DFCCL's
  first intro mention of NCCL (I9.2) is bare; NCCL is cited where it is introduced as the baseline
  (I10.2). Within-section repeats are common: of the works cited in an introduction, 14/39 (UCP),
  6/13 (Lancet), 8/31 (Pie), 3/26 (DFCCL), 3/17 (WLB) are cited in two or more of its sentences.
- **Rule N5. Adopters named in an impact claim are cited however obscure** (UCP I9.1:
  SmileyLlama [8], 0 citations; YuLan-Mini [17], 16 citations; with BLOOM and Phi-3.5-MoE).

### Techniques (61 brackets, 5 of 5): origin for specific techniques, a fixed canon for generic ones

- **Rule T1. A specific, recent technique gets the paper that introduced it, usually alone** (n=1
  in 41 of 61; n=2 in 15, n=3 in 5): "two-phase blocking manner [Feitelson 1992, Ousterhout
  1982]" (DFCCL I7.2); "hash-based [Roller 2021] or random expert assignment [Zuo 2022, Chen 2023]
  and expert-choice routing [Zhou 2022]" (Lancet B3.2); "attention sink [Xiao 2024]" (Pie B4.5);
  "1F1B [37] and interleaved 1F1B [38]" (UCP B4.5); "watermarking [Kirchenbauer 2023]" (Pie B5.8).
- **Rule T2. A generic or old technique with no single origin gets the best-known modern system,
  not an origin.** Data parallelism is cited as a technique in 4 brackets of 3 papers and never
  with an origin: ZeRO (WLB I4.2, B2.2), PyTorch DDP (UCP I7.2), PyTorch DDP + Horovod (DFCCL I1.2). "beam search
  [Freitag 2017]" (Pie B4.5, beam search is decades older); "top-k routing [GShard, Switch]" rather
  than Shazeer 2017 (Lancet B3.1); "collective communication [24]" = the NCCL product page (WLB
  B14.3).
- **Rule T3. The parallelism vocabulary has a stable canon across papers.** Every TP bracket
  contains Megatron-LM [Shoeybi 2019], in all 3 papers that cite TP in I/B (DFCCL I1.2 with two
  variants; WLB I4.2/B2.2 and UCP I7.2/B3.2 alone) and in Lancet's related work. PP -> GPipe and/or PipeDream (DFCCL I1.2, WLB I4.2/B2.2, UCP I7.2/B4.1).
  3D parallelism -> Megatron-LM SC21 (DFCCL B19.2, UCP I3.3, I4.4, I7.2, B6.2, B8.4). CP -> the
  Megatron Core docs page (WLB I4.2, B2.2), a non-paper origin.
- **Rule T4. In the authors' own lineage the self version is chosen.** UCP (DeepSpeed team): SP
  -> Li et al. + DeepSpeed Ulysses [30, 21] (I7.2, B5.1), 3D -> Megatron SC21 + MT-NLG [38, 51]
  (I7.2). WLB (Meta) credits the load-balanced CP sharding and all-gather CP to the Llama 3 report
  (B13.6, B5.3); that report is WLB's reference for every practice of Meta's training stack (6
  brackets in I/B).
- **Rule T5. A technique that the paper's design names is cited with the system it borrows it
  from**: "busy-waiting [NVIDIA (2023d)]" = the NCCL repository (DFCCL I8.1).

### Claims (25 brackets, 5 of 5): the document the claim is about, or instances

- **Rule C1. A claim about particular systems or documents cites those systems or documents**
  (3 of 5 papers): "The documentation of fundamental distributed DNN training tools merely alerts
  developers ... [5 documentation pages]" (DFCCL B3.1); "existing checkpointing mechanisms are
  highly coupled to specific parallelism strategies [36, 60, 20, 33]" = the four systems discussed
  in sections 4 and 6 (UCP I4.2); "such techniques are often implemented as system-wide toggles
  [SGLang, TGI, vLLM]" (Pie B5.5).
- **Rule C2. A trend or scale claim is usually backed by instances (flagship model reports), not
  by a document that states the trend** (4 papers, 5 brackets): "a competition among big tech
  companies to train LLMs ... [2, 35, 6]" = GPT-4, Gemini, Llama 3 reports (WLB I1.2); "billions
  to even trillion-scale parameters [54, 22, 62, 3, 9]" = Llama 3, Mistral 7B, Grok-2 blog, Phi-3,
  PaLM (UCP I1.3); "several days or even months on highly optimized GPU clusters [53, 2]" = Gemini
  report + Claude product page (UCP I2.1); "scaling model parameters to the trillion-level [M6-T,
  M6-10T, Switch, HetuMoE]" (Lancet I1.4). Trend analyses appear in 2 papers: DFCCL I1.1 (three
  blog analyses: AI and memory wall, parameter counts, AI and compute) and WLB I1.3 (AI Index
  Report 2024). One trend sentence is left bare: "Recent research has prompted a continuous trend
  of constructing larger DNN models across application domains" (Lancet I1.1).
- **Rule C3. A cost or bottleneck claim in the motivation cites the systems papers that measured
  it, which the paper discusses again later** (3 papers): "This round-trip incurs network latency
  [InferCept]" (Pie B6.5); "a costly re-prefill of the interaction history [HCache, Pensieve]" (Pie
  B6.7); "the reconfiguration time can be constrained by the bandwidth of the persistent storage
  [14, 60]" (UCP B11.4).
- Count: 1 work in 12 of 25 brackets, 2 in 4, 3 in 4, 4 in 3, 5 in 2. The 4-5 work brackets are
  all C1 or C2 (documents or instances), never a single statement backed five times.
- Loose fits occur: I judged 4 of 25 claim brackets weak (UCP I1.2 scaling laws for "instruction
  following, commonsense reasoning, and few-shot generalization"; Lancet B11.1 the Glow compiler
  paper for kernel-launch overhead; Lancet I1.4 Tutel and DeepSpeed KDD'20 for "superior
  performance compared to dense counterparts"; UCP I2.1 the Claude product page for training
  time). These are habits to avoid, not to copy.

### Facts and numbers (6 brackets, 3 papers): exactly one document, the one that reports it

- **Rule F1. One work per fact (6/6), always SOURCE (6/6), never a peer-reviewed paper (0/6)**:
  the Llama 3 report for "16K H100 GPUs for several months" (WLB I1.4) and for "419 failures"
  (UCP I2.4); a blog post for "GPT-4 is reportedly trained on ~25,000 NVidia A100 GPUs over 90-100
  days" (UCP I2.2); a vLLM GitHub RFC issue for "support for beam search was considered for removal
  from vLLM (v0.6.3)" (Pie B4.7); PyTorch docs and the Megatron README for what those tools support
  (UCP B9.4).
- The sentence often names the reporter ("Meta reports", "reportedly", "Issue #31095 reported in
  PyTorch"), and the bracket can sit at a name while serving the number: "the 54-day training of
  LLaMA 3.1 [54] on 16,000 GPUs encountered 419 failures" (UCP I2.4).
- Numbers the authors measured or derived stay bare: "(up to 40% of training time)" (Lancet I2.3),
  "approximately 12x the parameter count" (UCP B11.3), "it takes 42 minutes to checkpoint ... MT-NLG
  [51]" (UCP B11.5: the bracket is the name's, the number has no source).

### Category examples (16 brackets, 5 of 5): two or three, from the paper's own pool when possible

- **Rule K1. Examples of a class are the members the paper uses or discusses elsewhere** (OWN_POOL
  7 of 16): "existing distributed deep learning frameworks [OneFlow, PyTorch, TensorFlow]" = the
  integration targets (DFCCL I9.2); "attention variants [StreamingLLM, Longformer], constrained and
  speculative decoding [...], deliberate prompting strategies [ToT, GoT]" = the techniques Pie
  implements as inferlets (Pie I11.2); "dedicated converters [20, 33]" = the two baselines (UCP
  I5.3).
- **Rule K2. Otherwise the canonical members** (LANDMARK 4): "communication scheduling [P3,
  ByteScheduler]" (Lancet I3.1); "Most MoE models [Shazeer, GShard]" (Lancet B1.1).
- n: 2 in 11 of 16, 3 in 4, 1 in 1; never more than 3.

### List items (18 brackets, 2 papers): one or two recent works per item

- **Rule L1. In an opening list of applications or methods each item gets 1-2 recent ML papers**
  (n=1 in 12 of 18; NEWEST 9, LANDMARK 6; 22 of 26 works at most 2 years old): "coding assistants
  [39, 23], language translation [42], and chatbots [3, 26]" (WLB I1.1); "audio [Qwen2.5-VL] and
  vision [Gemma] ... code execution environments [CodeAct, AlphaGeometry, LEVER]" (Pie I1.3).
- The fit is often loose (Pie: a vision-language report for "audio", Gemma for "vision", XGrammar
  for "assisted decoding", LM cascades for "MCTS-based generation"; WLB: a program-repair paper for
  "coding assistants"). Authors accept "a recent paper in that area".
- **Rule L2. A systems paper may fill a list item with the closest systems instead of ML
  papers**: "integrating with external tools [InferCept, Pensieve, HCache]" (Pie I1.3), all three
  discussed again in background and related work.

### Prior work groups (8 brackets, 4 papers): the closest works, discussed again later

- **Rule P1. "Existing studies/systems/work" cites the closest works, which reappear in
  background, related work or evaluation** (CLOSEST 4, OWN_POOL 2): "existing studies [Tutel,
  FasterMoE, Wang 2022, Li 2023b]" (Lancet I3.3); "some research work has also proposed efficient
  methods for checkpointing [14, 36, 60]" (UCP I3.5) and "work optimizing the checkpoint saving and
  loading overhead [36, 14, 60, 59]" (UCP I6.4); "In existing systems (e.g., [Tutel, FasterMoE])"
  (Lancet B7.1).
- **Rule P2. A broad group of frameworks or systems gets 4-8 landmark systems** (LANDMARK 2,
  OWN_POOL 1): "existing LLM training frameworks [30, 32, 22, 33, 19]" (WLB I4.1, 5 works);
  "Existing LLM serving systems [Orca, FlexGen, ServerlessLLM, vLLM, TGI, Sarathi-Serve]" (Pie
  B2.1, 6); "advanced distributed systems and parallelism technologies ... [48, 18, 37, 21, 28,
  46, 38, 51]" (UCP I1.5, 8).
- n = 2, 2, 3, 4, 4, 5, 6, 8 (median 4). Every one of the 8 brackets contains at least one work
  cited elsewhere in the paper (26 of 34 works) and at least one work at most 2 years old.

### Precedents (2 brackets, 1 paper)

"Our simulation is driven by real-world distributed DNN training practices and profiling
[Megatron-LM x2, OneFlow]" (DFCCL B12.1) and "inspired by the training configuration of GPT-3
[Narayanan 2021]" (DFCCL B23.1): the configuration is credited to the Megatron SC21 paper that
ran it, not to the GPT-3 paper.

---

## 2. Category examples: most cited, newest or closest? When a little-cited work?

Across the three example-type spots (category 16, list_item 18, prior_work 8 = 42 brackets, 95
work slots) the principles are LANDMARK 12, OWN_POOL 11, NEWEST 9, CLOSEST 6, SOURCE 2, MIXED 1,
SURVEY 1. So:
- **Category examples in the paper's own topic are the paper's pool** (members it uses, compares
  with or describes later): OWN_POOL or CLOSEST in 17 of 42.
- **Generic categories are filled with the best-known members** (LANDMARK 12 of 42), e.g. Pie B2.1,
  WLB I4.1, Lancet I3.1.
- **Opening application lists take the newest** (NEWEST 9 of 18 list items, all in WLB I1.1 and
  Pie).

Little-cited works (below 50 citations today) are rare: 3 of the 180 work slots with a count
(SmileyLlama 0 and YuLan-Mini 16 in UCP I9.1, adopters of the system; FastPersist 35 in UCP I6.4,
the authors' group's own work). Between 50 and 100: 10 slots, each with a reason: the work states
the specific claim (M6-T 76, M6-10T 58, HetuMoE 63: "trillion-level", Lancet I1.4), it is a
framework the paper builds on (OneFlow 87, 3 brackets in DFCCL), it is a variant listed for
completeness (2D/3D TP papers 71 and 77, DFCCL I1.2), or a long-context system named among
frameworks (BPT 78, WLB I4.1). **In the category examples proper, 0 works are below 50.** A
little-cited work is chosen when it is the source of the exact statement, a named user, the
paper's own building block, or the authors' own; never as a generic representative. (Caveat: 48
of Pie's 76 slots have no count.)

## 3. Claims and facts: papers or other documents? Abstract or body?

- Claims: 54 works, 25 research papers and 29 other documents (reports 11: 10 model technical
  reports, 8 of them as instances, and the AI Index; documentation 8; blogs 4; GitHub issues 4; repo 1; web page 1). Facts: 6 works, 0
  research papers (2 model reports, 1 blog, 1 issue, 1 doc, 1 repo README).
- Non-paper documents dominate when the claim is about software practice (DFCCL B3.1, I4.2: docs
  and GitHub issues; UCP B9.4: docs and README) or about a number from industry (UCP I2.2 blog,
  I2.4 and WLB I1.4 the Llama 3 report).
- Abstract or body (my judgement from knowledge of the cited works; not verified, no web): of the
  claim and fact brackets backed by research papers that state the claim (not instances, not
  documents), about 7 rest on what the cited paper says in its title or abstract (Alpa for manual
  parallelism tuning, WLB B2.1; Switch and the M6/HetuMoE titles for "trillion", Lancet I1.4;
  Switch's speedup over dense, Lancet I1.4; expert-choice's load imbalance and FasterMoE's
  topology-aware gate, Lancet B3.3; HCache and Pensieve on re-prefill, Pie B6.7; Gemini and
  Check-N-Run on storage bandwidth, UCP B11.4) and about 7 on details only in the body (the Llama
  3 report for document masking, the fixed-length requirement and the failure count; GShard's
  static-shape requirement, Lancet B2.4; Glow on kernel-launch overhead, Lancet B11.1; MegaScale on
  hang diagnosis, DFCCL I4.3; InferCept's round-trip latency, Pie B6.5), plus 2 loose (scaling
  laws, WLB I1.3 and UCP I1.2). A tool that only reads abstracts would find about half.

## 4. How often are a bracket's works cited elsewhere in the paper?

- **205 of 303 work slots (68%) are cited in another section of the same paper.** Per paper:
  DFCCL 39/59, WLB 23/38, Lancet 25/42, Pie 55/76, UCP 63/88.
- By spot: technique 67/86 (78%), prior_work 26/34 (76%), category 23/35 (66%), name 36/58 (62%),
  list_item 15/26 (58%), claim 31/54 (57%), fact 3/6, precedent 4/4.
- 118 of 188 brackets have every work cited elsewhere; 48 have none (names met only once such as
  BytePS, ChatGPT, GPT-4, PyTorch Elastic, the UCP adopters; trend claims and facts from blogs and
  reports; opening list items; vendor doc pages).
- 53 works are cited in both the introduction and the background of the same paper (DFCCL 10,
  WLB 5, Lancet 5, Pie 18, UCP 15). WLB repeats the whole "DP [30], PP [21], CP [25], TP [32]"
  sequence verbatim in I4.2 and B2.2.
- **Could a tool pick them from the paper's own other citations?** Yes for about two thirds of the
  slots and for almost all prior-work groups (8/8 contain a pool work, 4/8 entirely), techniques
  (46/61 brackets entirely from the pool) and named systems that reappear as baselines or
  building blocks (e.g. DFCCL's evaluation baselines Horovod, KungFu and OneFlow are all cited,
  with BytePS, in B36). No for facts, trend claims, opening list items and doc pages: those need
  search. Caution: the pool is the authors' finished bibliography; in a stripped draft the usable
  signal is the names that the draft mentions elsewhere (baselines, building blocks, related-work
  systems).
- The same concept can get different works in different sections (5 cases): FSDP = blog [27] in
  background, FSDP paper [43] in related work (WLB); "API calls" = Toolformer + ViperGPT in the
  introduction, Gorilla in background, and "agentic workflows" = survey + blog in the introduction,
  DSP + ReAct in background (Pie); GQA = Llama 3 blog [4] in the introduction, the GQA paper [5] in
  design, and "sparse MoE" = Mistral 7B [22] (a mis-cite) in the introduction, Mixtral [23] in
  design (UCP). Pool reuse is strong but not absolute.

## 5. Recency

- Median age of all 302 dated work slots: 2 years. By spot (median age; share at most 2 years
  old): fact 1 (6/6), list_item 1.5 (22/26), claim 2 (35/54), category 2 (18/35), prior_work 2
  (18/34), name 3 (27/58), technique 4 (37/85), precedent 4 (0/4).
- Works older than 10 years appear only as origins: Ousterhout 1982 and Feitelson 1992 for
  two-phase blocking (DFCCL I7.2), Garey and Johnson 1982 for number partitioning (WLB B15.7), the
  2013 CUDA-aware MPI blog (DFCCL B1.2). A name or technique is credited to its origin whatever
  its age.
- Recency words: in the 17 brackets whose sentence says "recent", "emerging" or "increasingly"
  (Lancet B3.2; Pie I1.3, I3.7, I7.3, B5.3; DFCCL I1.1), the newest work is at most 2 years old in
  14; the exceptions are DFCCL I1.1 ("Recent years have witnessed ...", newest 2021, age 4), hash
  routing [Roller 2021] under Lancet's "Recent works also propose" (age 3) and Holtzman 2020 among
  Pie's "Emerging decoding methods" (I3.7, age 5). Without such words the median age
  of the newest work is also 2: in these LLM-era papers the whole field is recent, so the word
  changes little. "Recent works also propose ..." (Lancet B3.2, a 2024 paper) cites 2021-2023.
- Prior-work groups always include something new: 8/8 contain a work at most 2 years old.

---

## Other observations useful for the tool

- **Organisational self-citation**: the WLB paper (Meta) cites the Llama 3 report in 6 I/B
  brackets as the source of practices (document masks I3.3, chunk assignment B13.6, all-gather CP
  B5.3, fixed-length requirement B15.2) and a number (I1.4). UCP (DeepSpeed team) cites its group's
  ZeRO, Ulysses, MT-NLG, FastPersist and the company's Phi-3 throughout. Pie cites the authors'
  Prompt Cache at "workflow-level" (I1.2) and "prompt caching" (B4.2). Self works enter as origins
  of names and techniques and as members of prior-work groups.
- **Captions are cited when they credit a technique**: "Example Grouping of GPUs in 4-way Tensor,
  2-way Data, and 4-way Pipeline Hybrid Parallelism [Shoeybi 2019, Narayanan 2021]" (DFCCL B44.2).
  UCP's Figure 8 caption also cites DCP [20] and MCP [33] (evaluation).
- **Footnote URLs instead of brackets**: UCP gives PyTorch DCP and Megatron Dist Checkpointing as
  footnote URLs at their first mention in background (B15.1, B16.1) while the same documents are
  bracket citations in the introduction.
- **Bracket placement**: at the name for names, techniques and list items; at the end of the
  sentence for claims, facts and for a technique explained over a whole sentence (UCP B3.2 "...
  to ensure consistent states [48]").

---

## Part C: comparison with the tool's current rules

(Written after reading `current_rules.md`.)

Counts below use my 188 unique brackets (5 papers, 118 cited I/B sentences, 303 work slots).

### Rules my papers contradict or cases the rules miss

- **List items get 1-2 works, not a category's 2-5.** Rule: "a list of applications, domains
  or consequences gets one spot per item", each a "category" of 2-5 works (one-click up to 5, 7
  in the introduction). My papers: 1 work in 12 of 18 list-item brackets, 2 in 4, 3 in 2 (mean
  1.44), and recent ones (22 of 26 works at most 2 years old). Evidence: "coding assistants [39,
  23], language translation [42], and chatbots [3, 26]" (WLB I1.1); "audio [Bai 2025] and vision
  [Team 2024]" (Pie I1.3); "assisted decoding [Dong 2024], MCTS-based generation [Gupta 2024]),
  stateful sampling strategies [Holtzman 2020], and safety grounding [Kumar 2023]" (Pie I3.7);
  "API calls [Patil 2024], symbolic solvers [Trinh 2024]" (Pie B6.3). Suggest: one slot per item
  as now, but 1-2 works per item (3 at most), recent and well-cited alternating. Sure: medium-high
  (2 papers, 18 brackets, no counter-example).

- **Category examples stop at 3 in introduction and background.** Rule: 2-5, up to 7 in the
  introduction. My papers: n=2 in 11 of 16 category brackets, 3 in 4, 1 in 1, never more than 3
  (5 of 5 papers), e.g. "existing distributed deep learning frameworks [OneFlow, PyTorch,
  TensorFlow]" (DFCCL I9.2), "communication scheduling [P3, ByteScheduler]" (Lancet I3.1). Only
  prior-work groups go higher. Suggest: write 2-3 for a category in I/B by default; keep the
  larger caps for prior-work groups and related work. Sure: medium (16 brackets).

- **Prior-work groups: larger than 5 outside related work, and topped up beyond the pool.** Rule:
  "the works the paper names or cites elsewhere on that topic; search results only when there are
  none ... up to 5 written (7 in related work)". My papers: 2 of 8 groups exceed 5 outside related
  work ("Existing LLM serving systems", 6 works, Pie B2.1; "advanced distributed systems and
  parallelism technologies", 8 works, UCP I1.5). In 4 of 8 groups the pool works are joined by 1-3
  works cited nowhere else (8 of 34 slots): Wang 2022 and Li 2023b in Lancet I3.3; MT-NLG and BPT
  in WLB I4.1; Orca, FlexGen, ServerlessLLM in Pie B2.1; Korthikanti in UCP I1.5. The pool part
  is confirmed (8 of 8 groups contain pool works, 26 of 34 slots). Suggest: pool first, then up to
  2-3 searched works when the phrase is broad ("existing systems", "frameworks"); allow 7 in the
  introduction as for categories. Sure: medium-low (8 brackets).

- **A technique or name often gets 2 works.** Rule: name, technique: "1 (the work that
  introduced it)". My papers: technique brackets with 2-3 works: 20 of 61 (33%); name brackets
  with 2: 6 of 52. Patterns: concurrent introducers (PP = GPipe + PipeDream, UCP B4.1; random
  routing [Zuo 2022, Chen 2023], Lancet B3.2; parallel decoding [Santilli 2023, Gloeckle 2024],
  Pie B5.3; SP [30, 21, 31], UCP B5.1); origin + the paper that defined the version used
  (Megatron-LM + its SC21 paper, DFCCL B19.2, B37.1; expert capacity [GShard, Switch], Lancet
  B2.4; speculative decoding [Leviathan 2023, Saxena 2023 prompt-lookup], Pie B5.3); a classic
  pair ("two-phase blocking manner [Feitelson 1992, Ousterhout 1982]", DFCCL I7.2). Suggest: keep
  1 as the default; allow a second work when the judge marks two works as co-introducers or as
  origin + defining follow-up (else list it in the report). Sure: medium (5 papers).

- **Claims about a set of documents or systems cite all of them (3-5 works).** Rule: "A claim:
  1-3 works that state it"; the "practice" category covers "systems typically do Y". My papers:
  when the claim's subject is a set of tools, documents or systems, the citations are those
  documents or systems themselves: "The documentation of fundamental distributed DNN training
  tools merely alerts developers ... [5 documentation pages]" (DFCCL B3.1); "GPUs to show 100%
  utilization with no progress ... [4 GitHub issues]" (DFCCL I4.2); "existing checkpointing
  mechanisms are highly coupled to specific parallelism strategies [36, 60, 20, 33]" (UCP I4.2);
  "such techniques are often implemented as system-wide toggles [SGLang, TGI, vLLM]" (Pie B5.5).
  20 of 25 claim brackets have 1-3 works; the 5 with 4-5 are these document/system sets or trend
  instances. Suggest: treat "claims about what a set of tools/documents/systems do or say" like a
  practice (category, the members themselves, up to 5). Sure: medium (3 papers, 4 brackets).

- **Quantitative trend claims cite analyses, not instances.** Rule: a trend or adoption sentence
  cites instances. Confirmed for adoption and scale trends (5 brackets, 4 papers: WLB I1.2, UCP
  I1.3, I2.1, Lancet I1.4). But a trend stated as a comparison or quantity cites analyses: "the
  parameter count of DNN models grow faster than the memory capacity and computational power of a
  single GPU [3 blog analyses]" (DFCCL I1.1); "the training of LLMs consumes a significant amount
  of computing power [AI Index Report 2024]" (WLB I1.3). Suggest: "X grows faster than Y", "X
  consumes much Z" = a claim sourced by reports and analyses; "X has become popular" = instances.
  Sure: low-medium (2 cases).

- **A framework name that stands for one of its features gets the feature's page.** Rule: a name
  gets "the one that introduced it, or its official page". My papers: "Popular DL frameworks, such
  as PyTorch [20], Megatron [41], and DeepSpeed [47], already have their checkpointing systems"
  (UCP I3.5): [20] is the PyTorch Distributed Checkpoint tutorial, [41] a README section of the
  Megatron-LM repo; "FSDP [27]" is the FSDP blog post in WLB B3.3 (the paper [43] only in related
  work). Suggest: when the sentence is about a named framework's specific feature, search for that
  feature's documentation. Sure: low-medium (2 papers, 3 cases).

- **Official pages are a third of name references; origin_check must accept them.** Rule: the
  name slot allows "its official page", but writing requires that the judge chose "its paper"
  (`origin_check`). My papers: 20 of 58 name works are not research papers (docs 5, repos 4, model
  reports 4, product pages 3, blogs 2, an issue, a book) in 4 of 5 papers: ChatGPT and GPT-4
  product pages (UCP I1.2), the TGI repo (Pie I7.1), CUDA stream docs (DFCCL B8.2), PyTorch
  Distributed Elastic docs (UCP I4.4); also the term "context parallelism" credited to the
  Megatron Core docs page (WLB I4.2, B2.2). If search or origin_check only accept papers, a third
  of name spots stay empty. Sure: high for the pattern; whether the tool loses them depends on the
  implementation.

- **Broad concepts: the well-known system is the norm, and origin_check must allow it.** Rule:
  "for a broad concept a textbook, survey or well-known system may stand". Confirmed: data
  parallelism is cited as a technique in 4 brackets of 3 papers and never with an origin (ZeRO,
  PyTorch DDP, Horovod); "beam search [Freitag 2017]" (Pie B4.5); "collective communication [NCCL
  page]" (WLB B14.3); "top-k routing [GShard, Switch]" not Shazeer 2017 (Lancet B3.1). Risk: an
  origin_check that asks "did this work introduce the term?" would reject all of these. Sure:
  medium.

- **Re-citation: mostly as the rules say, with one paper re-citing at every mention.** Rule: a
  mere mention is cited at the first mention in the paper and in each further section; within a
  paragraph once unless a new claim is taken. My papers: 51 of 188 brackets cite only works cited
  earlier in the same section. Most take something new (a different fact or technique from the
  same work: the Llama 3 report in WLB I1.4, I3.3, B13.6, B15.2; GShard in Lancet B2.4, B3.1) or
  are the first appearance of the name after the work was cited inside a group bracket (14
  brackets, 5 of 5 papers: DFCCL B36.3 OneFlow, B37.1 Megatron-LM, I10.2 NCCL; Lancet I11.1
  DeepSpeed and Tutel, B12.7 Switch; WLB I4.2 DP and TP, B3.3 ZeRO; Pie I7.1 vLLM, I7.3 SGLang; UCP
  I3.3 ZeRO, I9.1 Phi-3.5-MoE, B11.2 MT-NLG). That second group fits the rule only if "first
  meeting" is keyed to the name, not to the work: the tool must not skip a name because its work
  was already cited in a group. Pure re-mentions against the rule: about 15 brackets, 11 in UCP
  (I4.4 x2, I7.2 x4, I8.1 x2, B8.4 x2, B11.5 one sentence after B11.2), plus Lancet I5.8, B7.1,
  B12.7 "Random" and Pie I11.2. Keep the rule; expect about 8% of authors' brackets to be such
  re-mentions when scoring recall. Sure: medium-high.

- **Claim sources often state the claim only in the body.** Rule: a claim is written only when
  the judge's quote says what it claims (facts: "a paper's abstract or full text, or an official
  page"). My papers (my judgement, not verified): of about 14 paper-backed claim/fact brackets,
  about 7 rest on details found only in the body (the Llama 3 report for document masks, the
  fixed-length requirement and the failure count; GShard's static shapes, Lancet B2.4; Glow on
  kernel launches, Lancet B11.1; MegaScale on hang diagnosis, DFCCL I4.3; InferCept's round trip,
  Pie B6.5). A judge that sees only abstracts would miss about half. Also 4 of 25 author claim
  brackets are loose fits (UCP I1.2, I2.1; Lancet I1.4, B11.1): the tool's strictness rightly
  refuses those. Sure: medium-low.

- **A model name labelling a configuration: cite the systems paper that ran it.** "inspired by
  the training configuration of GPT-3 [Narayanan 2021]" (DFCCL B23.1) credits Megatron SC21, not
  the GPT-3 paper. The precedent rule ("exactly the ones followed") covers it, but a name slot on
  "GPT-3" would pick Brown 2020. Sure: low (1 case).

- **Organisational self-citation is invisible to the tool.** The Meta paper (WLB) credits four
  practices of its training stack and one number to the Llama 3 report (6 I/B brackets); the
  DeepSpeed team (UCP) cites its group's ZeRO, Ulysses, MT-NLG, FastPersist; Pie cites its
  authors' Prompt Cache (I1.2, B4.2). The author-list prompt (5 newest own papers) can catch the
  last case, not the first. Sure: medium on the pattern, low impact.

### Rules my papers confirm

- Name: one work, the one that introduced it or its official page: ORIGIN 48 of 52 name brackets,
  1 work in 46 of 52, in 5 of 5 papers.
- Fact: one work, a report or web page: 6 of 6 fact brackets have 1 work, 0 of 6 is a research
  paper; numbers the authors measured or derived stay bare (Lancet I2.3, UCP B11.3, B11.5).
- A number about a named system rides on the name's slot: "the 54-day training of LLaMA 3.1 [54]
  on 16,000 GPUs encountered 419 failures" (UCP I2.4).
- Trend or adoption sentences cite instances of the class (5 brackets, 4 papers), 2-5 works.
- Prior-work phrases cite the works the paper discusses elsewhere: 8 of 8 groups contain such
  works, 26 of 34 slots; overall 205 of 303 I/B work slots (68%) are cited in another section.
- Category members are well-cited: no category-example work below 50 citations; little-cited works
  appear only as the source of a specific statement, a named user, the paper's building block or
  the authors' own.
- Claims: 1-3 works in 20 of 25 claim brackets.
- Broad concept: a well-known system stands in for the origin (data parallelism 4 of 4, beam
  search, collective communication).
- Captions cite only a name or technique shown: "Example Grouping of GPUs in 4-way Tensor, 2-way
  Data, and 4-way Pipeline Hybrid Parallelism [Shoeybi 2019, Narayanan 2021]" (DFCCL B44.2); UCP's
  Figure 8 caption cites the compared systems DCP [20] and MCP [33]. No caption carries a claim.
- Footnotes are cited: UCP gives the DCP and Megatron checkpointing pages as footnote URLs in
  background (B15.1, B16.1).
- A bare value judgement and the paper's own verdicts stay uncited (e.g. DFCCL B38.1 "Case-by-case
  collective orchestration at the application level is neither effective nor general", B39.1).
