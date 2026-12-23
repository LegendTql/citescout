# Group 2 memo: where citations go (5 papers)

Papers: MegaScale (NSDI'24, `2402.15627`), DecDEC (OSDI'25, `2412.20185`), Tenplex (SOSP'24,
`2312.05181`), CAPA (NSDI'24, `pdf172209`, Google experience paper), Omniglot (OSDI'25,
`pdf397773`, PL/security-flavoured systems paper).

Labels: 323 sentences (MegaScale 93, DecDEC 53, Tenplex 46, CAPA 91, Omniglot 40).
Cited sentences: 64 of 323. Uncited: 259 (OWN 153, COMMON 60, COVERED 21, GENERIC 12,
FORWARD 7, MISSING 6).

Plain counts per paper (sentences with an id, cited sentences, citation slots = sum of n):

| paper | intro sent. | intro cited | intro slots | distinct works in intro | bg sent. | bg cited | bg slots |
|---|---|---|---|---|---|---|---|
| MegaScale | 62 | 8 | 11 | 10 | 31 | 3 | 5 |
| DecDEC | 33 | 7 | 24 | 22 | 20 | 8 | 38 |
| Tenplex | 46 | 16 | 55 | 39 | - | - | - |
| CAPA (I1-I4 intro) | 49 | 9 | 16 | 14 | - | - | - |
| CAPA (I5-I10 = §2 background, tagged intro) | 42 | 7 | 13 | 8 more | - | - | - |
| Omniglot | 26 | 5 | 18 | 15 | 14 | 1 | 1 |

The decisive split is not intro vs body but *outside content vs own content*:

| part of the intro | sentences | cited | rate |
|---|---|---|---|
| context, problem, existing work (before "In this paper") | 102 | 36 | 35% |
| own system, design, contributions, results | 114 | 10 | 9% |

(per paper, context part: MegaScale 6/30, DecDEC 7/16, Tenplex 14/15, CAPA 4/24, Omniglot 5/17;
own part: MegaScale 2/32, DecDEC 0/17, Tenplex 3/31, CAPA 5/25, Omniglot 0/9.)

---

## 1. Which sentences carry citations, and which do not?

Decision procedure, in order (first rule that fires wins):

**Step 0. Skip-zones and noise.** Abstract, captions, code listings, table text: never cited
(5 of 5; e.g. MegaScale abstract names Megatron-LM uncited, cited in I9.4). Run-in paragraph
labels ("Data parallelism.", "Failure domain containment.", "LAMB optimizer.") are uncited in
13 of 14 cases I saw; the citation goes on the first full sentence that names the thing
(MegaScale B2.1/B3.1/B4.1/B5.1, §3.1 "LAMB optimizer." then "The LAMB optimizer [9] has been
demonstrated..."; CAPA I7.3, I8.4, I8.9, I8.13, I8.17; Tenplex §2.4 "Elastic DL systems.").
The one exception: MegaScale §3.1 "Parallel transformer block [14]." (sure).

**Step 1. The sentence is the paper's own content -> no citation** (153 OWN labels, 5 of 5).
Tests: subject is "we / our / this paper / <system name>"; verb is design/implement/propose/
show/achieve/observe/find; or it is a research question, a contribution bullet, a roadmap,
a definition introduced with "we define / we term / we refer to", a verdict on prior work
("This approach is suboptimal", DecDEC I6.3; "Unfortunately, memory isolation alone is
insufficient", Omniglot I2.7), an "In our experience" statement (CAPA I2.2-I2.15, 0 of 14
cited), or a logical consequence ("This implies ...", CAPA I5.5; "As a result, PTQ ... has
become the preferred method", DecDEC B5.3). **Exception**: an own-content sentence that names
a borrowed component cites that component (Step 2) — see I7.4 MegaScale
"incorporate ... parallel transformer block [5], sliding window attention [8] and LAMB
optimizer [9]", Tenplex I10.2 "(implemented using Linux' FUSE interface [Vangoor et al.
(2017)])", I11.3, I14.2, CAPA I3.4 "Following [33], CAPA introduces...". And a result sentence
cites the baseline it beats: MegaScale I9.4 "compared to ... Megatron-LM [10]" (2 papers do
this in the intro; the others name no baseline there).

**Step 2. The sentence names a specific outside thing -> cite its origin at the name**
(5 of 5). "Thing" = system, model, algorithm, named technique/concept, metric defined
elsewhere, dataset, benchmark, standard/protocol, named incident, borrowed term.
Examples: "The scaling law [3]" (MegaScale I2.2), "training a model like ResNet [6]" (I3.3),
"Zero Redundancy Optimizer (ZeRO) [11]" (B2.5), "the infamous OpenSSL Heartbleed
vulnerability [39]" (Omniglot I2.5), "the dedicated instance of the Borg [63] cluster
scheduler" (CAPA I6.2), "tussle between safety stakeholders ... [12]" (CAPA I4.3, a borrowed
term), "Model FLOPs utilization (MFU) is the ratio ... [7]" (MegaScale I4.2, a borrowed metric).
This fires even when the thing is a passing example in a sentence about something else
(ResNet, GPT-3, PaLM). Names NOT cited (vocabulary of the field): programming languages
(Swift, Go, Rust: Omniglot I1.2), BGP/ECMP/WCMP (CAPA I3.11, §5.2), PCIe, CUDA events, NCCL,
TCPStore, Redis (MegaScale §3.5), x86 MPK and RISC-V PMP in the intro (Omniglot I3.2; MPK gets
examples in §5.2), hardware SKUs in the setup (RTX 4090, A6000, EPYC, InfiniBand, NVLink: 3 of
3 papers with a setup), GPT-4o as a judge (DecDEC §5.2). Test: if the name is a product or
protocol every reader of the venue uses daily and there is no single paper that introduced
it, leave it.

**Step 3. The sentence reports what earlier work proposed, did or found -> cite** (5 of 5,
11 of 13 PRIOR sentences cited; the 2 uncited are MegaScale B4.6 "sequence parallelism is
proposed", which I count as MISSING, and CAPA I2.1 which continues a cited sentence).
Phrases that trigger: "Previous works that ... [10, 32, 26, 35]" (DecDEC I6.2), "Recent
contributions propose isolating foreign code ... [4, 16, 29, 35]" (Omniglot I2.6), "Previous
research has recommended a number of best practices ... [1, 8, 25]" (CAPA I1.7), "several
studies have analyzed outage incidents [1, 8, 25, 44]" (CAPA I7.1), "Prior work [5] shows that"
(MegaScale §3.1), "prior work [Shukla et al. (2022)] reports that ... may take 122 secs"
(Tenplex §2.3), "Connor et al. show that ... [8]" (Omniglot §5.2). **Not triggered** when the
prior-work phrase is only the object of comparison inside an own claim: "in contrast to prior
work, Omniglot maintains ..." (Omniglot I2.14), "performs significantly better than related
work that copies ..." (I3.5), "reduces training time by 24% compared to approaches that only
scale along the data parallelism dimension" (Tenplex I14.3) — all uncited (3 of 3).

**Step 4. The sentence lists instances of a class ("such as", "e.g.", "including", a list of
domains/categories) -> cite each item** (4 of 5). "domains, including conversational AI
[OpenAI (2022)], natural language processing [Devlin..., Brown..., Hayashi...], computer
vision [He..., Szegedy...], and recommender systems [Sima..., Zhou..., Guo...]" (Tenplex I1.1);
"accelerators, such as GPUs [Raina...], NPUs [Esmaeilzadeh...], or TPUs [Jouppi...]" (I1.3:
even generic hardware classes get a seminal paper); "GPT-3 [4] has 175 billion parameters and
PaLM [5] has 540 billion" (MegaScale I2.4).

**Step 5. The sentence states a fact or claim about the world/field/practice that the
authors did not measure -> cite 1-3 sources** (5 of 5, but density varies a lot by author).
Cited examples: "deployment costs pose a significant challenge ... [60]" (survey, DecDEC
I1.2); "Due to their high cost [Hobbhahn and Besiroglu (2022)], organizations must..."
(industry blog, Tenplex I3.1); "low-precision arithmetic units ... available on modern GPUs
[1]" (datasheet, DecDEC B4.4); "single-zone and correlated multi-zone network failures take
place frequently (e.g., [6, 46, 71] in March 2022 alone)" (news, CAPA I1.5); "Manually
enforcing these invariants ... is error prone ... [25]" (study, Omniglot I2.10). Also FIELD
sentences: "LLMs ... have shown great potential to reshape our daily lives [7, 56, 43, 39, 55]"
(DecDEC I1.1), "Quantization is a promising solution ... [69, 27]" (I1.3). Uncited claims of
this kind that I judged MISSING: MegaScale I2.5 "Major players in this field build large-scale
AI clusters with tens of thousands of GPUs", I5.3 "Training an LLM with one trillion tokens can
take weeks", I5.5 "Failures and stragglers are the norm rather than the exception", I7.2
"Algorithm-system co-design ... has been applied widely in computer systems". MegaScale is an
industry paper that relies on its own authority; the academic papers (Tenplex, DecDEC) cite
almost every such sentence.

**Step 6. Everything else -> no citation**, with these sub-cases:
- COVERED (21): continues describing a work cited earlier in the paragraph (MegaScale B2.6-B2.8
  after ZeRO [11]; B3.5-B3.8 after "Megatron-LM [7] employs the interleaved 1F1B"; DecDEC I5.3
  after I5.2).
- FORWARD (7): a topic sentence whose support is the next sentence ("To achieve state-of-the-art
  model capability, many efforts have been devoted to train large models ..." then "For
  example, GPT-3 [4] ..." MegaScale I2.3->I2.4; "A clue ... comes from the well-known fact that
  not all channels ... are equally important" then I5.2 cites, DecDEC I5.1).
- COMMON (60): textbook explanation of a generic technique with no single origin (data/pipeline/
  tensor parallelism explained in MegaScale B2-B4; prefill/decode in DecDEC B2.1-B2.4; FFI in
  Omniglot B2.1-B2.3), and truisms ("Fast recovery limits outage duration", CAPA I8.18).
- GENERIC (12): vague framing ("Recent advancements in LLMs have significantly improved their
  capability", MegaScale I1.2).

**Looks like it needs none, but is cited:** "a well-known phenomenon in LLM inference [10,
32, 35, 26, 6, 24]" (DecDEC §3.2): "well-known" is not a reason to drop the citation; the
authors still give 6 works. The same fact phrased "the well-known fact that ..." (I5.1) is
left uncited only because I5.2 cites it.

**Looks like it needs one, but is not cited:** limitation/verdict sentences (6 of 8 VERDICT
uncited), the paper's thesis problem when the paper itself argues it (Omniglot I2.3, I2.8),
generic hardware facts (CAPA I3.2 "PCIe interconnect ... common architecture in desktops"),
arithmetic on numbers (CAPA I5.4 "99.9% ... ~4 minutes per month").

## 2. The introduction

**Shape** (5 of 5 follow this order; paragraph roles and their citation rates):

1. **Context / importance** (P1, sometimes P2): FIELD and WORLD sentences. Heavily cited
   when the paper is academic: Tenplex 3/3, DecDEC 4/5, Omniglot 2/6, MegaScale 2/4, CAPA
   3/8. Trend sentences cite 5-10 works (DecDEC I1.1 n=6, Tenplex I1.1 n=9, Omniglot I1.3
   n=10).
2. **Scale / practice / requirement** (P2-P3): WORLD claims with numbers or adoption. Cited
   with 1-5 works (Tenplex I2.1 n=4, I3.3 n=5; MegaScale I2.4 n=2). Industry papers leave
   their own practice uncited (MegaScale I3.2-I3.6, CAPA I1.6 "At Google, we find that ≥ 58%").
3. **Problem / challenges**: mostly uncited when phrased as the authors' challenges
   (MegaScale P4-P5: 1/14, and that one is a borrowed metric definition; CAPA P2: 1/16).
   Cited when a challenge rests on an outside mechanism (CAPA I2.7 "exchange routing messages
   through a wide area network (WAN) [29, 30]").
4. **Existing approaches and their limits**: PRIOR sentences cited (3-4 works for an unnamed
   group, one bracket per named system); verdict sentences uncited, except when the verdict
   cites the criticised system as evidence (Tenplex I5.4 "it requires complex virtualization
   at the GPU driver level [Shukla et al. (2022)] and does not support changes with
   multi-dimensional parallelization [Li et al. (2023a)]"). Tenplex P5 is a taxonomy of
   three solution types with 2-3 named systems each: 4/4 sentences cited, 15 slots.
5. **Insight / idea**: uncited (0 of ~20 insight sentences across papers), except the
   evidence for an outside phenomenon the insight builds on (DecDEC I5.2 "activation
   outliers [10, 6, 24]") and the credit for an adopted idea (CAPA I3.4 "Following [33]").
6. **System / design summary**: uncited except borrowed techniques, tools and components named
   in it (MegaScale I7.4 n=3; Tenplex I10.2, I11.3; CAPA I4.1 "end-host repathing
   mechanisms [52, 65]").
7. **Contributions list**: uncited (DecDEC I8-I12, Tenplex I9-I13 except the tools named).
8. **Results / implementation**: uncited except the baseline (MegaScale I9.4) or integration
   targets (Tenplex I14.2 "PyTorch [..], Megatron-LM [..] and DeepSpeed [..]").

**Why the intro cites many works although it is mostly about the paper:** the citations are
concentrated in paragraphs 1-2 and in the existing-approaches paragraph, and those sentences
cite *many works each*: (a) trend sentences carry 5-10 representative works; (b) every list
item gets its own bracket (Tenplex I1.1: 4 domains, 9 works); (c) every named system in the
existing-approaches taxonomy is cited, with 2-4 systems per category; (d) the paper's own
design sentences still cite every borrowed component; (e) the same work is cited again at each
sentence that uses it (Tenplex cites Singularity in 5 intro sentences, Megatron-LM in 5).
Tenplex's first 15 sentences carry 52 citation slots; DecDEC's first 8 carry 20. A tool that
treats FIELD/WORLD sentences as "common knowledge" and cites only named systems will produce
an intro with MegaScale's density (11 slots in 62 sentences), which is the sparsest of my five.

**Counts per sentence role in the intro and background (cited sentences only):** FIELD n =
1, 1, 2, 6, 9, 10; WORLD n = 1-5 (median 2); PRIOR n = 1-4 (median 3-4); TECH n = 1 (named
technique) or 8-18 (taxonomy); OWN_IDEA n = 1-3 (borrowed components); OWN_CLAIM n = 1
(baseline).

## 3. Background and motivation

- **Generic classic technique: no citation for its explanation**, even several sentences of it
  (MegaScale B2.2-B2.4 data parallelism, B3.2-B3.3 pipeline, B4.2-B4.5 tensor parallelism;
  DecDEC B2.1-B3.1 prefill/decode, memory-bound decode; Omniglot B2.1-B2.3 FFI/ABI). 3 of 3
  papers with a background section. (Tenplex §2.1 does cite data [Krizhevsky], tensor [Dean]
  and pipeline [Huang, Narayanan] parallelism at the term, so a citation at the *term's first
  mention* is acceptable; the explanatory sentences after it stay uncited.)
- **Specific named variant: cite at its name, once per paragraph**; the following sentences
  that explain it are uncited (MegaScale B2.5 ZeRO [11] then B2.6-B2.9 uncited, including the
  repeat "ZeRO is structured into three incremental stages"; B3.4 GPipe/PipeDream/Megatron-LM
  then B3.5-B3.8 uncited). 2 of 2 papers that explain named variants.
- **Taxonomy sentences** cite a survey at the classification and the members of each class
  after each class name: "can be categorized into two main types [69, 27]: weight-activation
  quantization [65, 10, 49, 64, 36, 33] and weight-only quantization [19, 35, 30, 12, 32, 9,
  57, 17, 11, 29]" (DecDEC B4.1, n=18), B5.1 (n=11). 1 of 5 papers, but strong.
- **Claims inside background about which approach is used where** are cited with a survey plus
  a method paper (DecDEC B4.5 "weight-only quantization is the preferred approach [69, 30]",
  B5.2) or the hardware datasheet (B4.4). Precise spec facts get the official reference
  (Omniglot B1.3 Rust strings are UTF-8 [40]).
- **Background on in-house systems**: "As described in [18, 49, 56], Google's software-defined
  network ... includes" (CAPA I6.1): one POINTER bracket opening the description, then the
  bullets are uncited except other named systems (Borg [63]).
- **Best-practice lists**: sources cited once at the section's opening ("several studies have
  analyzed outage incidents [1, 8, 25, 44] and proposed best practices", CAPA I7.1), then each
  practice described uncited, with an extra citation only for a specific claim (I8.10 [25],
  I8.11 [1]).
- **Motivation measurements** (the authors' own) cite their setup: models, datasets, methods,
  framework, but never the measured result. DecDEC §3.2: "LLaMA-3-8B-Instruct model [16],
  quantized using the state-of-the-art method AWQ [35], with a text sample from the C4 dataset
  [47]"; §3.3 "We use a subset of the Pile dataset [21] for calibration, following prior work
  [35]". Tenplex §2.3: "training BERT [Devlin et al. (2019)] and GPT-3 [Brown et al. (2020)]
  models using Megatron-LM [Shoeybi et al. (2020)] on 16 GPUs". MegaScale §3.5 measures
  Megatron-LM's init time without re-citing it, but cites "profiling of torch.distributed
  [17]". 3 of 3 papers with motivation measurements cite the models/datasets/frameworks.

## 4. Related work

- **Organisation**: run-in topic headings (4 of 5: "LLM training.", "Diagnosis tools in
  datacenters.", "GPU Implementations for Weight-Only Quantization.", "Layering for network
  management.", "Failure studies."); Omniglot uses unheaded paragraphs. 3-5 paragraphs.
- **Paragraph pattern A (enumeration)**: an uncited topic sentence, then one sentence per named
  system with one citation at its name, then an uncited positioning sentence. "Numerous
  studies have proposed efficient GPU implementations ... LUTGEMM [44] replaces ... Marlin
  [20] supports ... FLUTE [23] provides ... Any-Precision LLM [45] suggests ... These
  implementations can seamlessly integrate with DecDEC" (DecDEC); MegaScale "Many diagnosis
  tools have been developed ... Pingmesh [58] is ..."; Tenplex "Checkpointing systems store
  snapshots ... CheckFreq [Mohan..] ... Check-N-Run [Eisenman..]". 4 of 5.
- **Paragraph pattern B (category lists)**: a topic sentence that itself carries a long list,
  one bracket per category: "The literature on network analysis and testing [28, 55, 67],
  simulation and emulation [35, 38, 69], verification [10, 16, 19, 20, 31, 32, 50, 57] and
  synthesis [37, 39, 42, 45, 59, 64] can be applied to change management" (CAPA, 20 works in
  one sentence); "Omniglot employs intra-process isolation mechanisms similar to a range of
  contributions [3, 4, 14, 16, 17, 18, 23, 29, 35, 38, 46, 52]" (12 in one bracket);
  "proprietary ones such as GPT-3 [1], GPT-4 [23], GShard [24], PaLM [5], and many others [25,
  26, 27, 28, 29]" (MegaScale). 4 of 5. Related work is the only place where >7 works per
  bracket and >15 per sentence occur (CAPA 20 and 14; Omniglot 12; failure studies 13).
- **Follow-up sentences about the same system are uncited**: "NetBouncer leverages IP-in-IP
  tunnel techniques ... EverFlow requires mirroring ..." (MegaScale, after "EverFlow [59],
  LossRadar [60], NetBouncer [61]"); "It allows users to synchronize state ..." (Tenplex). 4
  of 5. A system cited in an earlier RW paragraph is mentioned uncited later ("TDE and Varuna
  follow a centralized approach", Tenplex; "Google XLA [Sabne (2020)] and MindSpore have
  resharding operators", MindSpore cited one paragraph earlier).
- **Positioning**: always uncited, usually the last sentence of the paragraph ("This paper
  fills this gap ...", "In contrast, Tenplex has a generic state abstraction ...", "We do not
  propose novel best practices", "Omniglot is the first system that ..."), and verdicts too
  ("However, the staleness may degrade the model performance", "However, these contributions
  assume that foreign code is internally correct"). 5 of 5.
- Author-name subjects are common in RW: "In a keynote lecture, Koley describes ZTN ... [33]",
  "Mergendahl et al. establishes the concept of Cross-Language Attacks ... [26]", "such as
  proposed by Li et al. [22]". 2 of 5.

## 5. Design, implementation, evaluation

Cited (5 of 5 papers cite at least four of these kinds):
- **Adopted techniques and prior designs**, at the name, with a verb of borrowing: "we adopt
  FlashAttention-2 [16]", "Inspired by PyTorch FSDP [15]" (MegaScale); "DecDEC uses a variant
  of the bucket-based Top-K algorithm [2]"; "types following the typestate paradigm [2, 37]",
  "two branded types [19, 50]" (Omniglot); "Following [33], CAPA imposes layering".
- **Prior findings used as justification**: "Prior work [5] shows that this modification does
  not degrade the quality", "Past work [8] and our micro-benchmark (§6.2) have shown"
  (MegaScale); "as it reliably reflects quantized LLM quality [35, 13]" (DecDEC).
- **Numbers taken from literature**: "the data block size should ideally be at least a few
  hundred KBs (e.g., 256 KB) [40, 46]" (DecDEC); "LAMB ... scaling of BERT's training batch
  size to 64K [9]" (MegaScale); "reducing the GPU allocation ... from 16 to 8 GPUs may take 122
  secs" [Shukla] (Tenplex).
- **Borrowed definitions and quotes**: "We adopt Dhurjati et al.'s definition of memory safety
  ... [10]", "Saraswat defines a language as type-safe if '...' [36]", "'the program produced by
  the compiler is essentially garbage.' [44]" (Omniglot).
- **Protocols, standards, platform features**: PFC [18] (IEEE spec), DCQCN [19], Swift [20]
  (MegaScale); BGP message filtering [13] (RFC), token-based authentication [26] (gRPC docs),
  end-to-end principle [53] (CAPA); CUDA zero-copy [41], cooperative group [42] (NVIDIA docs,
  DecDEC); Unicode code point [43] (Rust docs).
- **Tools/libraries/frameworks used**: torch.distributed [17], torch.compile [5], NumPy
  [Harris], FUSE [Vangoor], Kubernetes, Ray, JAX; cloud services Azure, S3 (product pages).
- **Baselines** cited in the methodology paragraph at their names, often with versions:
  "DeepSpeed v0.6 [Rasley et al. (2020)]", "Horovod-Elastic v0.28 [Horovod (2024)]" (Tenplex);
  "AWQ [35] and SqueezeLLM [30]" then the explanation sentences uncited (DecDEC); "Sandcrust
  [18], an IPC and serialization-based approach" (Omniglot); MegaScale adds a GitHub URL for
  the exact commit: "Megatron-LM (commit hash: 285068c8) on Github [21]".
- **Models, datasets, benchmarks, traces**: Llama-3 [16], Phi-3 [39], WikiText [38], BBH [54],
  BIG-Bench [52], MT-Bench [68], CoT [62] (DecDEC); OpenWebText, Wikipedia dumps (URL),
  ImageNet, Microsoft's Philly trace [Jeon et al. (2019)] (Tenplex).
- **Closed-source competitor numbers**: "Since Singularity [Shukla et al. (2022)] is a
  closed-source system, we report numbers from a similar experiment in its paper" (Tenplex).

Never cited (5 of 5): own measurements, results, observations, design steps, parameter
choices, the authors' cluster and hardware SKUs, internal pointers (§, Figure, Table). Often
uncited (mixed): models/libraries in the eval when cited earlier (Tenplex §6.1 "BERT-large ...
GPT-3 ... ResNet-50" uncited; Omniglot "Brotli", "Sodium", "libpng", "LittleFS" never cited;
"Torch Distributed Elastic v2.0" and "Megatron-LM v23.06" uncited in Tenplex's baseline list
while siblings in the same list are cited).

All baselines, models and datasets are cited in running text, none in tables (no table cell
carries a citation in my packs).

## 6. Placement inside a sentence

- **Right after the name** for a named thing (most common, 5 of 5): "ResNet [6]", "Megatron-LM
  [10]", "the Borg [63] cluster scheduler" (inside a noun phrase, before the head noun).
- **One bracket per list item**, right after each item (4 of 5): Tenplex I1.1, I1.3, I2.2;
  MegaScale I2.4 "GPT-3 [4] ... PaLM [5]"; Omniglot I1.3 "researchers [6, 21, 30, 31] and
  practitioners [7, 9, 47]".
- **After the category phrase** when the works are members of a category: "end-host repathing
  mechanisms [52, 65] as long as a working path exists" (CAPA I4.1); "a DL job scheduler
  [Shukla..., Li...], which allocates it to GPUs" (Tenplex I3.2); "weight-only quantization
  [19, 35, ...]".
- **At the end of the supported clause**, not the sentence, when the rest of the sentence is
  the authors' own or has another source (4 of 5): "Due to their high cost [Hobbhahn ...],
  organizations must manage GPU clusters efficiently" (Tenplex I3.1); "regardless of root
  cause as soon as the service behavior begins degrading [1] since they capture ..." (CAPA
  I8.11); "getting it wrong is commonplace [25] and leads to critical security
  vulnerabilities [1]" (Omniglot §2.3); "As legacy and new systems evolve to use newer, safer
  languages [7, 9], both old and new languages must co-exist" (Omniglot I1.5).
- **Sentence end** for a single claim or an unnamed-prior-work sentence (DecDEC I1.2, I1.3,
  I2.2, I5.2, I6.2; Omniglot I2.6, I2.10).
- **Bracket as a noun / with a framing verb**: "Following [33]", "Going well beyond [33]",
  "As described in [18, 49, 56]", "(e.g., [6, 46, 71] in March 2022 alone)" (CAPA).
- **Author names as subject** + bracket after the clause: "McCormack et al. explain these
  rules in great detail [25]", "Connor et al. show that ... [8]" (Omniglot).
- Several works supporting one point always share one bracket; I saw no case of one bracket
  per work for a single point.

## 7. Repeats

- **A work is cited again whenever a sentence takes something new from it**, even in the same
  paragraph (5 of 5): CAPA [33] in I3.4 ("Following [33]") and I3.8 ("Going well beyond
  [33]"), 4 sentences apart; Omniglot [7, 9] in I1.3 and again in I1.5; Omniglot [25]
  twice in one §2.3 paragraph (as the pointer "McCormack et al. explain ... [25]" and as
  evidence "commonplace [25]"); MegaScale [8] twice in one §3.1 paragraph (definition of SWA,
  then "Past work [8] ... have shown"); Tenplex I5.1/I5.2 cite Megatron-LM as a name and again
  as evidence for "specific transformer models".
- **Continuation sentences that keep describing the same cited work are not re-cited** (5 of
  5): MegaScale B2.6-B2.8, B3.5-B3.8; DecDEC §5.2 "AWQ is a uniform quantization method ..."
  right after "AWQ [35] and SqueezeLLM [30]"; Tenplex §2.4 "By changing the allocation of
  mini-batches, DeepSpeed ensures ..."; RW follow-ups.
- **New section -> cite again** at the first mention (4 of 5 mostly do): Transformer [59] in
  DecDEC I1.1 and B1.2; Survey [7] in CAPA I1.2 and I5.3; the accelerator triple in Tenplex
  I1.3 and §2.1; LUTGEMM [44] in every DecDEC eval subsection (5.1, 5.3, 5.5); MALT [43] in
  CAPA I4.5, §3.1, §4.1, §5.2, §6; GCP incident [24] at every mention in §5.3.1, §5.3.2, §5.4,
  §6. Exceptions: MegaScale §3.3 "Despite the optimization for GEMM operators in Megatron-LM"
  uncited; Tenplex §6.1 eval models uncited; CAPA "Orion" never cited in §5.3.1.
- **Author style varies**: Tenplex cites nearly every mention of a named system, even in
  consecutive intro sentences (Singularity in I3.2, I3.3, I5.1, I5.3, I5.4); MegaScale cites a
  name about once per section. A tool should follow the purpose rule (cite where the sentence
  takes something, and the first mention per section), not Tenplex's maximum.

## 8. Kinds and numbers of works

| role | kind of works | how many |
|---|---|---|
| FIELD trend/importance | flagship models or systems (papers, tech reports), product blog, surveys for "promising solution", news/industry blogs for practitioner adoption, government release for policy, classic papers for "understood for decades" | 1-10 (median 4); per domain/list item 1-3 |
| WORLD fact/practice | survey, measurement/workload study, vendor datasheet, cloud docs, news articles for incidents, industry analysis blog for cost | 1-3 (up to 5 when each list item gets its own) |
| WORLD number | the paper that reports the number (GPT-3 size from the GPT-3 paper; 122 s from Singularity) | 1 |
| TECH named technique | its original paper (ZeRO, GPipe, Transformer, scaling law) | 1 per name |
| TECH generic class | none, or the seminal paper at the term's first mention (Tenplex: data parallelism [Krizhevsky]) | 0-1 |
| TECH taxonomy | survey(s) for the classification + members per class | 2 + up to 10 per class |
| PRIOR unnamed ("previous works", "recent contributions", "several studies", "recent works", "some works") | method/system papers doing the described thing | 2-4 (seen 4, 4, 3, 4 in intros; 4, 4, 2 in body/RW) |
| PRIOR named | one per named work | 1 each |
| VERDICT | usually none; when cited, the criticised works' own papers | 0 (6 of 8) or 1-2 |
| OWN_IDEA | borrowed components only (technique/tool/idea source) | 1-3 |
| OWN_CLAIM | baseline system | 1 |
| DEF borrowed | origin of the definition/metric | 1 |

Recency: the papers mix classic and recent works freely: SPIN 1995 and Singularity 2007 for
"understood for decades" (Omniglot), Tussle 2002 and end-to-end 1984 (CAPA), BPF 1987/1993
cited for eBPF (Omniglot RW), Krizhevsky 2012 for data parallelism (Tenplex), next to 2023-2024
systems. The choice is "the work that introduced it" for names, "representative and visible"
for examples (GPT-3, GPT-4, Llama, Gemini).

## 9. Anything else

- **Non-paper sources are normal** (5 of 5 use at least one): product pages (ChatGPT blog,
  NVIDIA datasheet, Azure, S3, Google Cloud docs, Kubernetes), project docs (Elastic Horovod,
  Torch Elastic, Rust reference), GitHub repos (ExLlamaV2, MindSpore, Megatron-LM commit),
  news articles (TechRadar, The Verge, NY Post, The Register, LWN), an industry blog (Epoch AI),
  a government press release, an RFC, an IEEE spec, a CVE entry, a vendor incident page.
- **Self-citation**: industry papers cite their own company's prior systems freely and as
  sources for descriptions (CAPA: Jupiter, Orion, MALT, B4, ZTN keynote, repathing [52, 65];
  MegaScale: their own SOSP/EuroSys works in RW).
- **Footnotes**: own repository URLs go in footnotes, not the bibliography (MegaScale, Tenplex,
  Omniglot); libffi is a footnote URL (Omniglot fn 6). Omniglot's footnotes carry citations
  ([41], [44], [42]).
- **Models**: cited with the model paper or technical report (Llama 3 herd, Phi-3 report,
  GPT-4 report); a model used only as an LLM judge (GPT-4o) went uncited.
- **Errors happen**: MegaScale cites a commentary (Floridi & Chiriatti) for GPT-3 in I2.4 while
  Brown et al. is [1]; Tenplex cites PyTorch for elasticity in I3.3. The tool should not
  imitate these.
- **Captions and table cells**: none of the captions in my packs carries a citation.

---

# Part C: comparison with the current rules

## Rules my papers contradict, or cases the rules miss

- **Trend/importance sentences need an "examples" slot, not a "claim" slot (miss; sure).**
  Rule: a statement about the field is a *claim*: 1-3 works, written only when an abstract quote
  states it. Papers: the opening trend sentence is cited with 5-10 representative flagship
  works whose abstracts do not state the trend: "Recent advancements in Large Language Models
  (LLMs) based on the Transformer architecture [59] have shown great potential to reshape our
  daily lives [7, 56, 43, 39, 55]" (DecDEC I1.1: GPT-3, LLaMA, GPT-4, Phi-3, Gemini);
  "Deep learning (DL) has led to remarkable progress in many domains, including ..." (Tenplex
  I1.1, 9 works); Omniglot I1.3 (10 works, 4 brackets); MegaScale I1.1 "Large language models
  (LLMs) [1]". 4 of 5 papers. Under the claim rule (quote required, max 3) these sentences get
  nothing, which matches the owner's complaint that our introductions are thin. Suggested: a
  sentence whose subject is a technology/field and whose verb states progress, potential,
  adoption or spread gets a category-style slot at the technology term: 3-5 flagship works
  that embody it (models, systems), judged "is an instance of X", no claim quote needed.

- **Adoption and incident facts come from non-paper sources (miss; fairly sure).** Rule: claim
  and fact slots are written only from paper abstracts/quotes. Papers: practitioner adoption
  is backed by news articles and blogs ("practitioners [7, 9, 47]": The Register, LWN, Google
  security blog; government policy by a White House release [48], Omniglot I1.3/I1.5);
  outage frequency by three news articles (CAPA I1.5 "(e.g., [6, 46, 71] in March 2022
  alone)"); cost by an Epoch AI blog (Tenplex I3.1); GPU capability by an NVIDIA datasheet
  (DecDEC B4.4); deployment patterns by cloud docs (CAPA I5.3). 5 of 5 papers use at least one
  such source. If the tool cannot find or judge web pages for claims, these spots should at
  least be listed for the author (as numbers are today) rather than silently dropped.

- **"Many / numerous / several works have X" followed by the instances gets no slot (contradiction;
  sure).** Rule: prior_work ("many systems ...", "existing approaches") -> named works, then up
  to 5 searched works. Papers: when the next sentences name and cite the instances, the general
  sentence stays uncited: "many efforts have been devoted to train large models ..." -> "For
  example, GPT-3 [4] ... PaLM [5]" (MegaScale I2.3/I2.4); "Numerous studies have proposed
  efficient GPU implementations ..." -> "LUTGEMM [44] ...", "Several works address GPU memory
  limitations ..." -> "DeepSpeed-Inference [4] and FlexGen [50] ..." (DecDEC RW); "Many
  diagnosis tools have been developed ..." -> "Pingmesh [58] ...", "Many fault tolerance
  techniques have been proposed ..." (MegaScale RW); "A number of approaches have been
  proposed ..." (Tenplex §2.4); "Checkpointing systems store snapshots ..." (Tenplex RW);
  "Omniglot builds upon a significant body of work ..." (Omniglot RW). 5 of 5 papers, about 9
  cases, 0 counterexamples. The prior_work slot should fire only when the following 1-3
  sentences do not name instances (DecDEC I6.2, Omniglot I2.6, CAPA I1.7 and I7.1 are such
  cases, and there the authors cite 3-4 works).

- **"Prior work" as a comparison object inside an own claim gets no slot (contradiction; fairly
  sure).** Rule: prior_work phrases get up to 5 works. Papers: "By designing a safe FFI using
  these types, in contrast to prior work, Omniglot maintains ..." (Omniglot I2.14), "performs
  significantly better than related work that copies and (de)serializes shared data" (I3.5),
  "reduces training time by 24% compared to approaches that only scale along the data
  parallelism dimension" (Tenplex I14.3): all uncited; the works were cited where they were
  described. 3 of 3 cases, 2 papers. The own-content rule should win over prior_work when the
  phrase is the object of "in contrast to / better than / compared to" in a result or claim.

- **"Following / inspired by / as in prior work" inside own method sentences always gets a slot
  (miss or risk; sure).** Papers: "We use a subset of the Pile dataset [21] for calibration,
  following prior work [35]"; "statically select channels by Hessian-based ranking ...
  following prior work [32]"; "This follows a KL divergence-based sensitivity metric from prior
  work [8]"; "Following previous literature [9, 30, 35, 12], we use perplexity on WikiText"
  (DecDEC); "Following [33], CAPA introduces ..." (CAPA I3.4, §3); "Inspired by PyTorch FSDP
  [15]" (MegaScale). 3 of 5 papers, 7 cases, all cited. The works cited are the specific ones
  whose method is followed (1-4), not searched related work. The own-design filter must not
  swallow these.

- **Generic categories re-cited in a later section (contradiction; medium).** Rule: a general
  term or category is cited once in the paper. Papers: the outlier phenomenon is cited in
  DecDEC I5.2 [10, 6, 24] and again in §3.2 [10, 32, 35, 26, 6, 24]; the static-calibration
  group [10, 32, 26, 35] in I6.2 and again in §3.3; Tenplex cites data/pipeline/tensor
  parallelism with the same works in I2.2 and §2.1, and the accelerator triple GPUs/NPUs/TPUs
  in I1.3 and §2.1. 2 of 5 papers. Suggested: once in the introduction and once more in the
  section where the category is explained or measured.

- **Ubiquitous names are not cited (miss; sure).** Rule: a named system, tool, library,
  platform, standard -> 1. Papers leave these uncited: programming languages ("Swift, Go, and
  Rust", Omniglot I1.2), BGP, ECMP/WCMP (CAPA I3.11, §5.2), PCIe, NCCL, TCPStore, Redis,
  torch.distributed's default use (MegaScale §3.5), hardware SKUs in the setup (RTX 4090,
  A6000, H100, EPYC, InfiniBand, NVLink; 3 of 3 papers with a setup), GPT-4o as a judge
  (DecDEC), libraries used as eval workloads (Brotli, Sodium, libpng, LittleFS, Omniglot).
  5 of 5 papers. But specific protocols the design builds on are cited (PFC [18], DCQCN [19],
  Swift [20], BGP message filtering RFC [13]). Suggested test: skip a name when it is a
  general-purpose language, a hardware product in the setup, or a ubiquitous protocol used
  without engaging a specific mechanism of it.

- **Run-in labels: the citation goes in the first sentence that names the thing, not on the
  label (contradiction; medium, few named cases).** Rule: every "Name:" label is cited.
  Papers: "Sliding window attention (SWA)." uncited, then "Sliding window attention [8] is a
  sparse attention mechanism ..."; "LAMB optimizer." uncited, then "The LAMB optimizer [9]
  has been demonstrated ..." (MegaScale §3.1); category labels "Data parallelism.", "Pipeline
  parallelism.", "Failure domain containment.", "Elastic DL systems." all uncited (MegaScale,
  CAPA, Tenplex). Exception: "Parallel transformer block [14]." (MegaScale). 1 of 14 labels
  cited. Note: my papers have period-style labels, not "Name:" items; I did not see a
  "Name: description" list.

- **Domain lists can get one slot per domain (contradiction to "a general claim illustrated by
  a list whose items are only its subject gets one slot"; unsure).** MegaScale I1.3 follows the
  current rule ("such as machine translation, text summarization, and conversational agents
  [2]", one bracket at the end), but Tenplex I1.1 cites per domain with 1-3 landmark works
  each. 1 vs 1. Either is acceptable; per-domain slots give the denser intro authors expect.

- **A verdict can cite the criticised system's own paper as evidence (miss; medium).** Rule:
  verdicts on prior work get no citation. Papers: "it requires complex virtualization at the
  GPU driver level [Shukla et al. (2022)] and does not support changes with multi-dimensional
  parallelization [Li et al. (2023a)]" (Tenplex I5.4); "limited to supported DNN
  architectures, such as specific transformer models [Shoeybi et al. (2020)]" (I5.2). 1 of 5
  papers (6 of 8 verdicts uncited overall), so the current rule is right as a default.

- **The 50-citation floor for category works may exclude what authors pick (risk; medium).**
  DecDEC cites 2024 preprints as category members and evidence (Slim-LLM [26], the Llama-3
  quantization study [27] in I1.3, B4.1); Omniglot's key evidence is a 2024 arXiv study [25]
  (I2.10). In fast fields the representative set mixes recent preprints with classics.

- **Counts above the caps occur only in related work and taxonomy sentences (no change needed;
  sure).** Caps 5/7/15 hold in all intro sentences of my papers (max per bracket 5: DecDEC
  I1.1/I1.5; max per sentence 10: Omniglot I1.3). They are exceeded in DecDEC B4.1 (18; 10 in
  one bracket), CAPA RW (20 and 14 per sentence, 8 per bracket), Omniglot RW (12 in one
  bracket). The caps make the tool write fewer than these authors, which is safe; the rest
  belongs in the report.

- **Placement forms not named in the rules (minor; sure).** Bracket as the object of a framing
  word ("Following [33]", "Going well beyond [33]", "As described in [18, 49, 56]", "(e.g., [6,
  46, 71] ...)", CAPA); a citation right after a mid-sentence clause when the rest is the
  authors' ("Due to their high cost [..], organizations must ...", Tenplex I3.1; "commonplace
  [25] and leads to critical security vulnerabilities [1]", Omniglot). The anchor rule covers
  the second if the claim's clause is found correctly. Single-surname authors ("Saraswat
  defines ...", "Koley describes ...") should count as the authors reason too.

## Rules my papers confirm

- No citation for own content: design, results, contributions, roadmap, research questions,
  own definitions, "In our experience", conclusions ("As a result ..."): 153 OWN labels, 5 of
  5 papers; inside such sentences only borrowed names/techniques get a slot (MegaScale I7.4,
  Tenplex I10.2/I11.3/I14.2, CAPA I4.1). Results sentences cite only the baseline name
  (MegaScale I9.4).
- Verdicts on prior work just described: uncited in 6 of 8 cases (DecDEC I6.3, Omniglot I2.7,
  B1.6-B1.8, MegaScale RW "However, the staleness may degrade ...").
- Introduction of a list whose items follow gets no slot (MegaScale I3.7, DecDEC I7.6, CAPA
  I7.2).
- name / technique -> 1, the origin, at the name: 5 of 5 (scaling law, ResNet, ZeRO, Borg,
  Heartbleed, FUSE, Transformer).
- authors ("Surname et al.") -> 1: McCormack et al. [25], Connor et al. [8], Dhurjati et al.
  [10], Mergendahl et al. [26], Li et al. [22].
- study / number fact -> 1 from the work that reports it: "prior work [Shukla et al. (2022)]
  reports that ... may take 122 secs"; "GPT-3 ... 175 billion parameters ... [Brown et al.
  (2020)]" (one case, DecDEC's 256 KB, uses 2).
- category -> 2-5 representative works in intro/body: "batching together multiple queries [66,
  31]", "end-host repathing mechanisms [52, 65]", "pruning [18, 53, 37]", "a DL job scheduler
  [Shukla..., Li...]".
- A list "A, B and C" -> one slot per item: Tenplex I1.3, I2.2; MegaScale I2.4, I7.4; DecDEC
  B4.1, B5.1; Omniglot I1.3.
- A phrase pointing back to works just cited ("these implementations", "such approaches",
  "these techniques") gets no slot: 4 of 5 papers.
- Cited again only where the sentence takes something; mere mentions at first mention per
  section: confirmed in 4 of 5 (Tenplex cites more often, MegaScale sometimes less; see §7 of
  the memo), and re-citation inside one paragraph when a new thing is taken (CAPA [33] I3.4 and
  I3.8; Omniglot [7, 9] I1.3 and I1.5).
- Never in abstract or captions; footnotes are cited (Omniglot footnotes [41], [44], [42]); no
  table cell in my packs carries a citation.
- Several works for one point share one bracket after the anchor; I saw no counterexample.
