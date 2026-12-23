# Group 3 memo: where citations go (5 papers)

Papers: P1 = 2406.17455 (CCF smart casual verification, NSDI'25); P2 = 2406.09649
(SquirrelFS, OSDI'24); P3 = 2505.07203 (PrefillOnly, SOSP'25); P4 = pdf171829
(direct-connect topologies, NSDI'25); P5 = pdf398484 (Compass, OSDI'25).

Part A: 428 labels in `group_3_labels.jsonl` (P1 76, P2 103, P3 128, P4 32, P5 89).

Plain counts from the labels:

| paper | intro sentences cited | background sentences cited | citation instances in intro | uncited, marked MISSING |
|---|---|---|---|---|
| P1 | 18 of 53 | 7 of 23 | 57 | 0 |
| P2 | 15 of 53 | 13 of 50 | 48 | 2 |
| P3 | 8 of 45 | 5 of 83 | 29 | 15 |
| P4 | 9 of 32 | (no B section) | 28 | 0 |
| P5 | 25 of 89 (I2-I4 proper: 16 of 47) | (background is inside the I ids) | 129 (I2-I4: 79) | 1 |

By role, over all 428 sentences: PRIOR cited 23 of 26; FIELD 9 of 10; WORLD 14 of 26
(7 of the 12 uncited are P3 gaps); PROBLEM 9 of 18; TECH 25 of 116; VERDICT 2 of 23;
OWN_IDEA 7 of 82; OWN_CLAIM 6 of 35; OWN_OBS 1 of 15; EXAMPLE 0 of 39; ROADMAP 0 of 12.
Uncited reasons: OWN 184, COVERED 57, COMMON 33, FORWARD 20, MISSING 18, HEDGED 9,
GENERIC 7.

P3 is the weakest-cited paper of the five (15 of my 18 MISSING labels). Where P3
differs from the other four I go with the other four.

---

## Part B

### 1. Which sentences carry citations: a decision procedure

Apply in order. Stop at the first rule that fires.

1. **Section gate.** Abstract and conclusion: never. None of the 5 abstracts and none of
   the conclusions (P3 §10, P4's final paragraph) has a citation. (5 of 5)
2. **Pure own content: no citation.** Roadmap, contribution bullets, own results, own
   measurements, own requirements or goals, own definitions, example prompts and
   hypothetical scenarios. 0 of 12 ROADMAP, 0 of 39 EXAMPLE and 0 of 15 OWN_OBS that
   report the authors' own measurements are cited. Examples: P3 B18.3 "using Llama
   3.1-8B-model and one NVIDIA H100, we measure that ... 1.5× slower"; P1 I7.2 "an
   average 16 pull requests merged every week"; P2 I15.1-I17.1 contribution bullets.
   (5 of 5)
3. **But an own sentence still cites the outside things it uses.** A tool, library,
   building block, baseline, testbed or borrowed term named inside an own-design or
   own-claim sentence is cited at its name. 15 own-role sentences are cited, and every
   one of them cites only such an outside thing. Examples: P3 I18.1 "We implement
   PrefillOnly on top of ... (vLLM [22])"; P5 I4.17 "we build Compass on Oblivious RAM
   [90], specifically Ring ORAM [101]"; P5 I4.4 "an encrypted RAG
   (Retrieval-Augmented Generation) [69] database"; P4 I3.3 "through the MSCCL [49] and
   oneCCL [26] runtimes". (5 of 5)
4. **"We observe" is not a stop word.** When an "our observation" sentence observes
   other people's practice, a hardware property or a language capability, it is cited.
   It is uncited only when it reports the authors' own measurement. Cited: P3 I4.1 "Our
   observation is that ... the LLM generates only one single token as output for each
   incoming request[43, 39, 25, 30, 24]"; P2 I7.1 "We observe that the low latency of
   persistent memory [59, 56] allows ..."; P2 I5.4 "we observe that Rust's type system
   can also statically enforce ... [38, 27]"; P2 B12.1 "our second observation: PM file
   systems support synchronous operations ... [58, 56]". (2 of 5 papers use the phrase,
   and both cite every such sentence)
5. **Prior work is attributed: cite.** The sentence says what earlier work did,
   proposed, assumed or found, either by name or as "a line of work", "prior efforts",
   "existing X systems" or "some works". 23 of 26 PRIOR sentences are cited (15 of 16 in
   intros). Examples: P4 I2.7 "Prior efforts reduce the search cost by optimizing only
   one or the other (e.g., schedules for a given topology [10, 65, 76] or ... [77])"; P5
   I2.8 "Another line of work [27, 28, 109] assumes ..."; P1 I8.1 "has been successfully
   applied in various research projects [91, 21, 24, 23]". (5 of 5)
   - Exceptions: an anaphor that points back to works cited just before ("Most of the
     works mentioned above have lower accuracy", P5 I3.2), and a "many X do Y" contrast
     clause inside an own-goal sentence (P1 I5.2 "While many verification efforts focus
     solely on checking the design ..."). (unsure how general the second one is)
6. **Field importance, adoption or trend: cite.** 9 of 10 FIELD sentences are cited.
   Test: the subject is a technology class or application class, and the verb states
   adoption, wide use, emergence or importance ("are widely used in", "have adopted",
   "an emerging approach", "has been successfully utilized to", "is one of the most
   important properties"). Examples: P3 I1.1, P5 I2.1, P4 I1.3, P1 I9.2, P2 I1.1. The
   only uncited one is too vague to cite: P5 I5.1 "Similarity search is a core component
   of large-scale retrieval tasks". (5 of 5)
7. **World facts (hardware, workloads, costs, industry practice): cite.** Examples: P1
   I4.5 "resource constraints on early TEEs [14]"; P5 I3.6 "State-of-the-art search
   systems such as Google products [47], Mac Spotlight [9] ... implement semantic
   search"; P2 B2.6 "soft updates is used in FreeBSD [44]". The exception is facts about
   the authors' own project (P1 I6.3, I7.2-I7.3). P3 leaves 7 world claims uncited
   (B22.1, B23.2, B24.2, B36.2 ...), which I count as gaps. (5 of 5 cite such facts when
   they cite at all)
8. **A problem stated as true of the field: cite it when it rests on outside evidence.**
   Examples: P1 I3.5 "distributed consensus protocols are notoriously hard to get right,
   and even well-known protocols ... have been found to contain subtle bugs [4, 72, 1, 2,
   90, 82, 55]"; P2 I1.2 "building crash-consistent file systems is challenging [40,
   17]"; P4 I1.2 "collective operations are a significant overhead ... [20,44,64,76]".
   Problems that are the paper's own framing of its challenges are uncited: P4 I2.6,
   I2.8, I2.9; P5 I4.25. 9 of 18 PROBLEM sentences are cited. (5 of 5)
9. **A verdict on prior work: uncited, with two exceptions.** 2 of 23 VERDICT sentences
   are cited, plus several verdicts whose grammatical subject is the set of prior works
   (labelled PRIOR).
   - (a) Cite when the subject of the verdict is the prior works themselves: P4 I1.6
     "Existing optical-circuit-based ML systems [30, 43, 73, 81] fit this direct-connect
     model but do not exploit ...".
   - (b) Cite when the verdict rests on someone else's report: P5 I3.1 "it has been shown
     to be very difficult to deploy such different trust domains [26, 73]"; P2 I6.2
     "complex and hard to implement [25, 13]" (an LWN article and a systems paper).
   - Otherwise no: P1 I8.2, P2 I3.2, B5.1-B5.4.
   (4 of 5)
10. **Explaining an existing technique: cite once per paragraph.** Cite at the
    sentence that first introduces or defines the technique (its name, or the descriptor
    that stands in for an unnamed tool). The explanatory sentences that follow in the same
    paragraph stay uncited: TECH is cited in only 25 of 116 sentences, and 57 sentences
    are COVERED. Examples: P1 B1.1 "TLA+ [47, 45] is a formal modeling language ...",
    then B2.1-B2.10 uncited; P5 I7.2 "Path ORAM [116] is ...", then I7.3-I7.6 uncited;
    I7.7 "Ring ORAM [101]", then 10 uncited sentences (I7.9-I7.18). A later sentence in
    the same paragraph gets its own citation only when it brings a new element with its
    own source (P1 B2.11 action composition [47]; B3.4-B3.6, each tool named) or a new
    claim (P5 I5.8, I7.8). (5 of 5)

**Things that look as if they need a citation but do not:**

- **A topic sentence that announces a list** of approaches, challenges or reasons that
  the next sentences cite one by one (FORWARD, 20 cases). Examples: P2 I2.1 "There are
  two main approaches to building file systems today"; P4 I2.5 "This question poses
  several challenges."; P5 I2.3 "two challenges remain"; P1 B3.3 (three methods, each
  tool cited in the next three sentences).
- **A general claim followed by a backing sentence.** P3 B6.2-B6.3 is backed by B6.4
  "This argument is supported by recent literature [12]". P2 B4.4 "7–13 lines of proof
  for every line of code" is backed by B4.5-B4.6, which cite each system's figure at its
  name.
- **Basics of the field** (COMMON, 33 cases):
  - P3 (LLM serving): KV cache, prefill and decode;
  - P4 (collectives): ring allreduce, double binary tree, rings, tori;
  - P5 (search): semantic search;
  - P2 and P1 (verification): undecidability, safety and liveness, "testing can only
    reveal bugs, not prove their absence".
  - Also a programming language named in passing: Rust in P2 I5.2.
- **A claim already cited in the introduction and restated in a later section.** It is
  often not cited again: P3 B8.2 (cited in I4.1), the second half of P3 B5.1 (cited in
  I1.2), P2 B3.2 (cited in I1.2). This is the reverse of how names behave: names are
  re-cited, restated claims often are not.
- **Generic hardware and environment:**
  - P2: Intel Optane, Debian, Linux 6.3;
  - P3: H100, A100, L4;
  - P4: Xeon, Rockport NIC, HPE adapter;
  - P5: GCP n2 instances, AES-256-CBC, SHA-256.

### 2. The introduction

**How the five are built** (paragraph by paragraph, with citation instances):

- **P1** (experience paper).
  - ¶1, context and deployments: 5 of 5 sentences cited, 15 works (the system itself,
    TEEs, products, applications).
  - ¶2, goal and the tool: TLA+ cited.
  - ¶3-7, five requirements: the own goals are uncited, but each requirement is backed
    by cited world facts (Raft [74]; Chubby and Paxos; 10 works on protocol bugs; SGX;
    AMD SEV-SNP).
  - ¶8, approach: prior full verification [4 works] against the own choice (uncited).
  - ¶9, why TLA+: adoption [5], prior specs [6], tools and community [6], a workshop [1].
  - ¶10, roadmap: uncited, except the artifact repository.
- **P2.**
  - ¶1, importance [7] and difficulty [2].
  - ¶2-3, two existing approaches: testing [6] plus examples [2]; verification [5]; their
    costs (with an unsourced number).
  - ¶4, goal: the testing difficulty is cited again with the same 6 works.
  - ¶5-9, enabling ideas, each cited at its name: Corundum, Rust books, soft updates and
    its complexity, PM latency, PM file systems, typestate.
  - ¶10, own design: uncited.
  - ¶11, evaluation: baselines and Alloy cited.
  - ¶12, limitations: FSCQ cited.
  - ¶13-18, contributions: uncited.
- **P3.**
  - ¶1, trend: 5 product pages for generative uses, plus 9 papers (3 per task) for
    discriminative uses.
  - ¶2-3, reasons: 3 + 3 + 1.
  - ¶4, own observation: backed by 5 works.
  - ¶5-17, opportunities and design: 1 cited sentence.
  - ¶18, implementation: vLLM cited.
- **P4.**
  - ¶1, context: the problem [4], an emerging trend [7], existing systems [4], specific
    algorithms [2].
  - Challenges: prior efforts [4], runtimes [2].
  - Contributions: uncited, except the runtimes and testbed used and the
    state-of-the-art tools compared against.
- **P5.**
  - Adoption of end-to-end encryption: 5 products.
  - Prior encrypted search: 16 works.
  - Security challenges: 8 + 7 + 8 + 3 + 2 works.
  - Accuracy: 9 works plus 5 industry products.
  - Prior secure embedding search: HERS, SANNS, 3 others, Tiptoe.
  - The chosen index: HNSW with benchmarks and vendor pages [5].
  - Building blocks: FHE and GarbledRAM [2], ORAM and Ring ORAM [2].
  - The rest, own design: uncited.

**General shape.** Context and trend → problem → classes of existing approaches and
their limits → (enablers) → own insight and design → results → contributions. Citations
pile up in the first part. Citation instances by thirds of the introduction:

| paper | first third | middle third | last third |
|---|---|---|---|
| P2 | 28 | 16 | 4 |
| P1 | 30 | 8 | 19 |
| P3 | 26 | 2 | 1 |
| P4 | 17 | 6 | 5 |
| P5 | 63 | 12 | 4 |

That is 164 of 241 instances in the first third (5 of 5). P1's last third is high only
because its "why TLA+" paragraph argues for the tool from outside evidence.

**Which roles carry the citations** (intros only, 230 sentences, 241 citation instances):

| role | sentences cited | share of intro citation instances |
|---|---|---|
| PRIOR | 15 of 16 | 31% |
| FIELD | 7 of 7 | 18% |
| WORLD | 11 of 13 | 18% |
| PROBLEM | 8 of 15 | 14% |
| TECH | 8 of 32 | 6% |
| OWN_IDEA + OWN_CLAIM | 12 of 100 | 7% |
| VERDICT | 2 of 15 | 2% |
| ROADMAP, EXAMPLE, DEF | 0 | 0% |

**How many works per cited sentence:**

- FIELD/trend opener: 4-9 (P2 I1.1 7; P3 I1.2 9 = 3 per task; P4 I1.3 7; P1 I9.2 5).
- "A (long) line of work" or "prior efforts": 3-16 (P5 I2.2 16, I2.5 8, I3.4 9; P2 I2.2
  6, I3.1 5; P1 I8.1 4; P5 I2.8 3).
- Named products in an adoption claim: one bracket per product, usually 1 work each,
  5 products per sentence (P3 I1.1, P5 I2.1, I3.6).
- Named system, technique or tool: 1, sometimes 2 (paper plus repository, or book plus
  paper).
- Claim: 1-3 (P1 I4.6 1; P3 I2.2 3; P5 I3.1 2).
- Baselines or compared tools named in the results paragraph: 1 each (P2 I11.1, P4 I3.7).

**Why the introduction cites a lot although it is mostly about the paper.** Four habits
together account for 28-79 citation instances per introduction:

- The opening states adoption and importance and backs them with 5-16 instances.
- The problem paragraph sorts prior work into 2-4 classes, each backed by 3-16 works.
- Each limitation or challenge is grounded in a cited fact (bugs found, attacks, costs).
- Even the own-design paragraphs cite every named building block, tool, baseline and
  borrowed term.

The own-content half of the introduction contributes few citations, but it is short in
citation-dense papers. A tool that cites only explicit names and "prior works" phrases
will miss the first two habits. Those are claim and trend sentences with no name in
them.

### 3. Background and motivation

- **Cite at the first sentence of a technique paragraph, then stop.** P1 B1.1; P2 B2.4,
  B8.2; P5 I5.9 (HNSW), I7.1 (ORAM), I7.2 (Path ORAM). The exposition sentences after it
  are uncited: P1 B2.1-B2.10; P5 I5.10-I6.1 (9 sentences), I7.3-I7.6 and I7.9-I7.18.
  (3 of 3 papers with a background section; P4 has none labelled)
- **A new paragraph that returns to the same technique cites again**, even within one
  section. P2 B2.2 cites soft updates [43] in a list, and B2.4 cites [43] again because
  it explains how it works. Within §2.2 of P2, though, B11.2-B11.4 ("With soft updates,
  file-system updates are applied to the page cache ...") are uncited. (unsure: the
  re-citation seems to depend on whether a paragraph opens with the technique as its
  subject)
- **Works already cited in the introduction are re-cited at their first mention in the
  background.** P1 TLA+ (I2.1 → B1.1) and TLC (I9.5 → B3.4); P2 Corundum (I5.3 → B6.1)
  and typestate (I9.2 → B8.2); P5 HNSW (I4.12 → I5.9), ORAM and Ring ORAM (I4.17 → I7.1,
  I7.7), benchmarks [12, 112] (I4.12 → I5.7). (3 of 3)
- **A list of tools: one bracket per named tool.** P2 B3.5 "tools like eXplode [59],
  CrashMonkey [46], Hydra [37], Chipmunk [41], or Vinter [36]". The intro had cited the
  same works as one unnamed bracket (I2.2).
- **A definition is cited to its sources**, and the elaboration after it is not. P2 B1.1
  "A file system is crash consistent if ... [20, 51, 16]"; P1 §2 "Formally, SMR
  guarantees the following (def. from [74])".
- **A number about another system is cited at that system's name**: P2 B4.5 "BilbyFS
  [12] required 13k lines of proof ...; VeriBetrKV [29] used 45K". A summarising number
  range just before it stays uncited (B4.4).
- **Motivation measurements are never cited**: P3 B18.3, B26.2, B28.4, B37.2. The models
  and GPUs used in them are not cited either (P3: Llama-3.1-8B, Qwen-32B, H100, A100,
  L4). In P4's evaluation, by contrast, GPT-2 [59] and the A100 [55] (a product page) are
  cited. So models and hardware are cited inconsistently. (unsure; 1 of 2 papers that
  name models cites them)
- **A motivation argument can be backed by a separate evidence sentence placed after
  it**: P3 B6.4 "This argument is supported by recent literature [12], which shows that
  ...".

### 4. Related work

- **Organisation.** Paragraphs carry a topic label in 3 of 5 papers:
  - P2: "Rust for PM.", "Soft updates for PM.", "Storage systems in Rust.";
  - P3: "LLM inference engines:", "LLM caching systems:" ...;
  - P5: "Lexical encrypted search:", "Encrypted semantic search systems:".
  P1 is organised by approach without labels; P4 has one long paragraph plus a section
  on the network fabric.
- **The topic sentence takes one of two forms:**
  - (a) A general statement with no citation: P1 "Validating the correctness of
    distributed systems is a widely studied problem ..."; P5 "Searching over encrypted
    data has been a rich and fruitful line of work."; P5 "Encrypted search over
    embeddings is a nascent line of work."
  - (b) A category sentence with one bracket per category: P3 "Beyond simple prefix
    caching [29, 19, 56], recent literature started to explore KV cache compression [31,
    17, 32, 20, 54] ... and KV cache blending [48, 18, 55]"; P4 "Several existing
    optical-circuit-based ML systems [30, 43, 73, 77, 81]"; P5 "Leaking access patterns
    [9 works], which can be exploited by leakage-abuse attacks [7 works]". Categories get
    3-9 works each.
  (5 of 5)
- **Then one work per sentence, cited at its name** (1-3 works per sentence): "Orca [50]
  introduces ...", "DistServe [57] disaggregates ...", "Tasiran et al. [84] were the
  first ...", "IronFleet [24] and Verdi [91] both proved ...", "Preco [109], Riazi et al.
  [103], and Wu et al. [125] weaken security ...". A work that appeared in the category
  bracket is cited again when its own sentence starts (P3 "CacheGen [31]", "CacheBlend
  [48]"). (5 of 5)
- **Later sentences about the same work are uncited**: P4 "The collective
  communications in TopoOpt still use existing ring collectives."; P1 "SandTable
  intercepts network communication at the POSIX layer ..."; P5 "Preco mentions the
  possibility ...". (5 of 5)
- **A concept used inside the description of a prior work gets its own citation**: P4
  "for hybrid data-parallel [15,37,38] and model-parallel [28,52,67] DNN training". (1 of
  5, but a clear pattern)
- **Positioning sentences are always uncited.** They close each paragraph or sit right
  after the description: "Unlike ShardStore, SquirrelFS uses ..." (P2); "PrefillOnly is
  compatible with these works" (P3); "Our work uniquely considers joint optimization ...
  while prior work either optimizes one or the other" (P4); "Unlike the CCF approach
  however ..." (P1); "... in contrast to Compass" (P5). (5 of 5)
- **Related work re-cites everything it discusses**, including works cited in the
  introduction: Corundum, HERS, Tiptoe, SANNS, vLLM, TopoOpt and others. (5 of 5)

### 5. Design, implementation and evaluation

**What gets cited** (all at the name, or after the borrowed phrase):

- **Borrowed techniques and models:**
  - P4: line graph [22], α-β cost model [24], reversal of allgather [11], hierarchical
    ring allreduce [74], torus schedule [62].
  - P5: PQ [58], PCA [60], BULKOR bulk loading [72], tree-top caching [101], Merkle tree
    on ORAM [102, 115].
  - P1: SMR [79], linearizability [25], fork-linearizability [52], Merkle tree [54],
    CheckQuorum [71], Q-Learning [67].
  - P2: original soft updates rules [26], backpointers "similar to NoFS [21]".
  (5 of 5)
- **Precedent for a design or method choice**, a phrase like "Like prior work [x]" or
  "Following prior work [x]". P5 "Like prior work [107,115], we provide an
  indistinguishability-based security definition"; "Like much prior work [51, 83, 126],
  Compass does not protect against DoS attacks"; "Following prior work [20, 109], we
  evaluate on two sets of network configurations"; "following [83], we truncate". (P5
  has 6 such phrases; P4 "The above torus schedule has appeared in previous literature
  [62]")
- **Evidence that a technique is sound or effective**: P5 "batching, a technique
  already shown to be effective [107, 126, 133]"; "Prior works have already shown that
  batching of ORAM requests doesn't reduce security [126, 133]"; P4 "This simple model
  has been shown to be appropriate for GPU interconnects [10, 35, 65]".
- **Similar ideas elsewhere**: P5 "DiskANN [57] uses a similar speculative approach";
  "In speculative execution [66], the processor ...".
- **Parameters and numbers taken from others**: P5 "We follow the instructions from
  Ring ORAM [101] and choose Z = 32"; "as mentioned in [101], ... 2 − 2.5× smaller";
  "OpenAI's latest text-embedding-3-large model generates embeddings up to 3072
  dimensions [89]"; "mobile phones typically have around 384 GB of storage [122]" (a
  techradar article); P4 "1008 ports at $100 per port [70]" (a product page).
- **Libraries and tools**: Faiss [34], OpenSSL EVP [2], Linux tc [1], Rust for Linux [8],
  xfstests [10], Chipmunk [41], MSCCL [49], NCCL [56], oneCCL [26], libfabric [39], the
  TLA+ debugger [41], PyTorch DDP [38]. (5 of 5)
- **Datasets, each at its name**: MS MARCO [22], TripClick [100], SIFT1M [58], LAION
  [108].
- **Benchmarks and applications**: Filebench [4], YCSB [22], RocksDB [7], LMDB [6].
- **Baselines**, each named and cited in the setup paragraph or the baseline list:
  - P2: ext4-DAX [3], NOVA [57], WineFS [34];
  - P3: PagedAttention [22], chunked prefill [3];
  - P4: ShiftedRing ("improves upon NCCL ring [56], is used by TopoOpt [77]"), DBT
    ("implemented in NCCL [27], uses the topology and schedule from [63]");
  - P5: Inv-ORAM [83, 126], OBI [126], Tiptoe [51].
  Systems the authors could not compare against are cited too: P2 "SoupFS [23] ... not
  open source", "ArckFS [60]". (5 of 5)
- **Models**: GPT-2 [59] and Switch Transformers [19] (P4). Algorithms used as
  reference points: TF-IDF [99], BM25 [105] (P5).
- **Testbeds outside the authors' lab**: Frontera [69], TACC [71], the Telescent patch
  panel [70], NVIDIA A100 [55] (P4).
- **The original paper, re-cited each time a specific rule, property or optimisation is
  taken from it**: P1 §7 cites Raft [74] 6 times ("as described in [74]", "fully
  explained in [74]", "an optimization proposed in [74]", "[74] implicitly states that",
  "defined in [74]").

**What is never cited:**

- own results, own numbers and own configuration;
- metrics (MRR@10);
- generic primitives (AES-256-CBC, SHA-256);
- OS versions and cloud instance types;
- the authors' own testbed;
- later mentions of a baseline in the results text (NOVA, WineFS, SCCL, TACCL after the
  setup paragraph).

One gap: P4's "Polatis 3D-MEMS switch has 384 ports at $520 per port" has no source,
while the sentence before it cites [70] for the patch-panel price.

### 6. Placement inside a sentence

- **At the name**: "Corundum [32]", "TLC [93]", "Tiptoe [51]". For a list of names, one
  bracket per item: P3 I1.1 "chatting (e.g., ChatGPT [34], Character.AI [1])"; P5 I2.1;
  P2 B3.5. (5 of 5)
- **Right after a category noun phrase, wherever it stands in the sentence:**
  - as subject: "leakage-abuse attacks [17, 55, ...] can reconstruct" (P5 I2.6);
    "Another line of work [27, 28, 109] assumes" (P5 I2.8); "Existing
    optical-circuit-based ML systems [30, 43, 73, 81] fit" (P4 I1.6); "existing LLM
    inference engines [23, 56] will not" (P3 B4.2);
  - as object: "applied in various research projects [91, 21, 24, 23], for instance,
    by ..." (P1 I8.1).
  (4 of 5)
- **At the end of the clause that states the claim**, before a comma, "and", "but" or a
  semicolon that continues with the authors' own words:
  - "general enough to obviate fine-tuning [12, 13, 40], allowing developers ..." (P3
    I2.2);
  - "intractable on large, high-dimensional datasets [21, 106] and many applications can
    tolerate ..." (P5 I5.4);
  - "correctly ordering writes to storage [20]; for example ..." (P2 B2.3);
  - "purely via ordering [43], but the traditional soft updates scheme is complex and
    hard to implement [25, 13]" (P2 I6.2).
  (4 of 5)
- **At sentence end** when the whole sentence is the claim or the category (most
  EVIDENCE and EXAMPLES sentences).
- **After an "e.g." parenthesis**: "(e.g., recursive-doubling, Bruck algorithm) [72, 79]"
  (P4 I2.2); "a long line of research (e.g., [8, 49])" (P3 B19.2). Or inside it, one
  bracket per sub-category: P4 I2.7.
- **A sentence that has both names and a claim** gets a bracket at each name plus one at
  the end for the claim. P1 I3.5: PBFT [9], Egalitarian Paxos [66], Zyzzyva [39] ...
  "contain subtle bugs [4, 72, 1, 2, 90, 82, 55]". Likewise P5 I5.8 and I4.12. (2 of 5)
- **Bracket form**: one bracket for several works, numbers sorted, ranges allowed ("[24,
  27, 31–33, 40, ...]"). Author-name forms also occur: "Tasiran et al. [84]", "the Chubby
  authors [8]", "Our companion paper [11]", "as noted in [101]", "recent literature
  [12]", "recent surveys [122]".

### 7. Repeats

- **Re-cite at the first mention in each new section**: TLA+ (P1 intro → §3); Corundum
  (P2 intro → §2 → related work); HNSW and Ring ORAM (P5 intro → §2 → §4); NOVA and
  WineFS (P2 intro → §3.4 → §5.1). (5 of 5)
- **Re-cite within a section, even in the next sentence or paragraph, when a new claim is
  taken from the same work**: P2 B2.2 → B2.4 [43]; P2 I6.2 → I8.1 [43, 13]; P5 [12, 112]
  in I5.7, I5.8 and I5.9; P1 Raft [74] six times in §7. (4 of 5)
- **Re-cite when a work hidden in an unnamed bracket is later named**: FSCQ (P2 I3.1 →
  I12.1); NOVA and WineFS (P2 I7.1 → I11.1); SCCL and TACCL (P4 I2.7 → I3.7); MSCCL and
  oneCCL (P4 I2.11 → I3.3); CacheGen (P3 related work). (4 of 5)
- **The same bracket can be repeated for the same class within one introduction**: P2
  I2.2 and I4.5, the same 6 testing tools two paragraphs apart.
- **A subset is re-cited to attribute a narrower property**: P5 I3.4 "some works above
  [3, 24, 27, 61, 62, 83, 114, 123, 126] implement an inverted index".
- **Not re-cited:**
  - further mentions in the same paragraph (P2 B6.3 Corundum, P5 I4.9 Tiptoe, P1
    related work "Wang et al. and SandTable");
  - explicit back-references ("the previously mentioned Raft and Chubby", P1 I3.5;
    "Most of the works mentioned above", P5 I3.2);
  - mentions in results or discussion after the setup paragraph;
  - restated claims in a later section (see §1).
  (5 of 5)

### 8. Kinds and numbers of works, by role

| role or reason | how many | kind |
|---|---|---|
| ORIGIN for a named system, technique or term (24 sentences) | median 2 per sentence, usually 1 per name | the original paper. For software without a paper: the repository or product page (oneCCL, MSCCL, Rust for Linux, LMCache). Sometimes paper plus repository (P1 [28, 61], [88, 15]), or a language book plus its paper (TLA+ [47, 45]; Alloy is cited to a book) |
| FIELD / adoption (products) | 1 page per product, ~5 products | product home pages, documentation pages, company blog posts (P3 I1.1, P5 I2.1, I3.6, P1 I1.4) |
| FIELD / trend (research) | 4-9 | recent papers; 3 per sub-area when the trend is split into tasks (P3 I1.2) |
| "line of work" / category (EXAMPLES, 29 sentences) | median 5, range 2-30 | a mix of classic and recent papers; taxonomy sentences give 5-11 per class (P5 I5.6) |
| claim (EVIDENCE, 27 sentences) | median 2, range 1-10 | measurement studies, bug reports, LWN or blog articles, a PhD thesis, critique papers, benchmark papers, vendor pages for "commonly used" (P5 I4.12: Pinecone, Qdrant) |
| a problem shown by failures | several | bug reports, mailing-list posts, term papers (P1 I3.5) |
| NUMBER | 1 | the system's own paper at its name (P2 B4.5); product pages and news articles (P4 [70], P5 [122], [89]) |
| USE (tools, building blocks) | 1 | |
| CONTRAST (baselines) | 1 per name | |
| POINTER | 1 | a survey, a companion paper, an extended description ("Interested readers can find a more comprehensive description of CCF in [28]"; "A more comprehensive description of Raft can be found elsewhere [74]") |

Self-citations: the studied system and the authors' companion paper (P1 [28], [11]), the
authors' own repository ([64]), and the group's own tools (P2 Chipmunk [41]; P3
CacheGen/CacheBlend). They are treated like any other work.

### 9. Anything else

- **Footnotes are cited**: P1 dictionary definition [18] and GitHub PR [65]; P4
  "Research prototypes [1, 48]". (2 of 5)
- **Captions: mostly uncited, but not always.** P4's Figure 11 caption cites
  "traditional torus scheduling [62] ... on Frontera [69] supercomputer". (1 of 5; P5's
  cited "captions" are body text the extraction misplaced near a figure)
- **The authors' own artifact** appears three ways: as an inline URL in the text (P2
  I18.1), as a footnote URL (P5), or as a numbered citation (P1 I10.7 [64]). (unsure what
  rule a tool should follow)
- **Discussion and lessons cite trends and future-work tools**: P1 "As interactive
  theorem provers continue to advance [13, 75], along with AI-assisted verification
  [44]"; P3 "solutions like LMCache [33]".
- **Limitations sections cite the stronger system they concede to**: P2 §3.5 "the FSCQ
  file system [19]".
- **GitHub issues and PRs serve as sources for design discussions**: P1 "a discussion
  regarding the linearizability of read-only transactions [60]".
- **Citation density varies a lot.** The tool should aim at the careful end (P1, P2, P5)
  and treat P3-style gaps as misses, not as a style to copy.

---

## Part C: comparison with `current_rules.md`

### Rules my papers contradict, or cases the rules miss

- **"No citation for ... its insights, observations and challenges"; inside such a
  sentence only a name, technique or category gets a slot.**
  - What the papers do: an observation about the outside world (others' practice, a
    hardware property, a language capability) is cited as a claim, even when phrased
    "we observe". A challenge that rests on outside evidence (bugs found, overheads
    measured by others, attacks) is cited too.
  - Evidence: P3 I4.1 "Our observation is that ... generates only one single token ...
    [43, 39, 25, 30, 24]" has no name in it at all. Also P2 I7.1, I5.4, B12.1 (3 of 4
    "observe" sentences in P2 are cited); P1 I3.5 (10 works); P2 I1.2; P4 I1.2.
  - Suggested fix: decide by what is observed, not by the "we" subject. Only the
    authors' own measurements and analyses stay uncited (P3 B18.3, B26.2, B37.2).
  - How sure: high (4 of 5 papers).
- **Field adoption and trend sentences.** The rules treat them as a `claim` (1-3 works
  that *state* it, written only when an abstract quote says it).
  - What the papers do: they back an adoption or trend claim with *instances* of the
    practice, the works or products that do it. That means 4-9 works, or one product
    page per product.
  - Evidence: P3 I1.2 (9 papers, 3 per task); P4 I1.3 "An emerging approach ... [7
    works]"; P1 I9.2 "TLA+ has been successfully utilized to verify ... production
    distributed systems [5 works]"; P2 I1.1 (7); P5 I2.1 and I3.6, and P3 I1.1 (5
    products each). FIELD sentences are cited 9 of 10.
  - Why it matters: these are the sentences that give introductions their density, and
    their first third (164 of 241 intro citation instances). Under the claim rule they
    get at most 3 works and only when an abstract happens to state the trend, so most
    would be left empty. This is probably the main reason the tool's introductions look
    thin.
  - How sure: high (5 of 5).
- **"A general claim illustrated by a list whose items are only its subject gets one
  slot (the claim)."**
  - What the papers do: they cite each listed item, and add a separate claim bracket
    only when the claim has its own evidence (as P1 I3.5 does).
  - Evidence: P5 I2.1 "user data systems, including WhatsApp [30], iCloud Backups [10],
    Telegram [121], Signal [110], and PreVeil [97], have adopted end-to-end encryption";
    P5 I3.6; P3 I1.1; P1 I1.4; P1 I3.5 (each protocol cited, plus 7 works for "have been
    found to contain subtle bugs").
  - How sure: high (4 of 5).
- **"A general term or a category is cited once in the paper, where it first stands."**
  - What the papers do: categories and terms are re-cited like names, at their first
    mention in each section, and sometimes twice within the introduction.
  - Evidence: P2 testing tools [59, 46, 37, 36, 41, 47] in I2.2 and again I4.5; the PM
    file systems bracket in I7.1, B12.2 and §3.1; soft updates [43] in the intro,
    background, design and §4.1; P5 leakage-abuse attacks [7 works] in I2.6, §3.1 and
    related work; P4 recursive halving/doubling [72, 79] in I2.2, §2.1 and related work,
    and MoE [19, 34, 36, 60] in §3.1 and §8.4.
  - How sure: high (5 of 5).
- **Category counts: "2-5 representative works (most-cited first, at least 50 citations
  each, one recent)", and the caps of 5 for examples and 7 per slot.**
  - What the papers do: "line of work" and category brackets have median 5 and range
    2-16 per slot. Introductions and related work regularly go above 5.
  - Evidence: P5 I2.2 16, I2.5 8, I2.6 7, I3.4 9; P5 I5.6 has 5-11 per class (30 in one
    sentence, over the 15-per-sentence cap); P4 I1.3 7 and its related work [3, 8, 11,
    12, 18, 23, 58]; P2 I2.2 6.
  - On the 50-citation floor: the cited works for recent trends are often 2023-24 arXiv
    preprints and ePrints (P3 I1.2, I4.1; P5 [52], [70], [78]), which surely fail it.
  - Suggestion: the caps can stay as a precision choice, but the count authors use for
    a "line of work" is 5-10, and recency matters more than citation counts for an
    emerging trend.
  - How sure: high for the counts; medium for the citation-count part (I infer the
    counts from venues and years).
- **Verdicts on prior work: no citation.**
  - What the papers do: mostly confirmed (21 of 23 verdicts are uncited), with one case
    the rules miss. A verdict that rests on someone else's report is cited with that
    report.
  - Evidence: P2 I6.2 "the traditional soft updates scheme is complex and hard to
    implement [25, 13]" (an LWN article and a SOSP paper); P5 I3.1 "it has been shown to
    be very difficult to deploy such different trust domains [26, 73]". Trigger phrases:
    "it has been shown", "has been found", "is known to".
  - How sure: medium-high (2 of 5).
- **"A phrase that only points back to works the previous sentence cited gets no
  slot."**
  - What the papers do: confirmed for pure anaphors, with one miss. When the
    back-pointing phrase picks a subset and gives it a narrower property, the subset is
    re-cited.
  - Evidence: P5 I3.4 "some works above [3, 24, 27, 61, 62, 83, 114, 123, 126]
    implement an inverted index".
  - How sure: medium (1 of 5).
- **Precedent citations inside own-design and evaluation sentences.**
  - What the papers do: "Like prior work [x]", "Following prior work [x]", "following
    [x], we ...", "as in [x]" cite exactly the specific works whose method is copied
    (2-3 works). They do not cite search-found related work.
  - Evidence: P5 "Like prior work [107,115], we provide an indistinguishability-based
    security definition"; "Like much prior work [51, 83, 126], Compass does not protect
    against DoS"; "Following prior work [20, 109], we evaluate on two sets of network
    configurations"; P1 "(def. from [74])".
  - The gap: the `prior_work` reason would fill these with up to 5 search results,
    which is wrong here. The source is the specific prior work, and if it is unknown it
    belongs in the author's report.
  - How sure: medium-high (P5 has 6 such phrases; P1 and P4 have one each).
- **"name: a named outside system, tool, library, model, dataset, platform ... 1".**
  - What the papers do: names in the basic vocabulary of the field, and generic hardware
    and environment, are left uncited: Rust (P2 I5.2), PyTorch (P4 I3.3), Intel Optane
    (P2 I11.2), H100/L4/A100 and Llama/Qwen in P3's motivation, Xeon and the Rockport NIC
    (P4), GCP instances, AES-256-CBC, SHA-256 (P5), Debian/Linux 6.3 (P2).
  - What they do cite: tools, libraries, datasets, benchmarks, baselines and models in
    the evaluation (all 5 papers), and sometimes a GPU (P4 A100 [55]).
  - Also: origin citations are often 2 works, the paper plus the repository or the book
    plus the paper (P1 I1.1 [28, 61], B3.6 [88, 15], B1.1 [47, 45]).
  - How sure: medium.
- **Technique and concept names that are basics of the field** are not cited (KV cache,
  prefill/decode, ring allreduce, semantic search, journaling in the P2 intro; COMMON in
  33 sentences). The `technique` reason would cite them. How sure: medium. Where the
  line falls depends on the field; P3's omission of chunked prefill and tensor/pipeline
  parallelism, by contrast, is a gap.
- **"every 'Name:' label" is cited.** Mixed in my papers:
  - A label cites only when the item itself is a cited work and no body sentence cites
    it: P3 "PagedAttention [22].", "Chunked prefill [3]."
  - Topic labels stay uncited: P2 "Rust for PM.", P1 §2.1 "Partition leader step down"
    (CheckQuorum [71] is cited in the body).
  - When the next sentence names and cites the item, the label stays uncited: P2 "YCSB
    on RocksDB." followed by "We evaluate the four systems on RocksDB [7] using YCSB
    workloads [22]".
  - How sure: medium-low.
- **"Never in ... figure and table captions."** P4's Figure 11 caption cites "traditional
  torus scheduling [62] ... on Frontera [69]". This is rare (1 of 5), and keeping the
  rule costs little. How sure: low impact.
- **Facts: the rule allows a number only from a paper quote.**
  - What the papers do: they source numbers from product pages and news articles as
    well, and a number about another system is cited at that system's name.
  - Evidence: P4 "1008 ports at $100 per port [70]"; P5 "around 384 GB of storage [122]"
    (a techradar article); P5 "up to 3072 dimensions [89]" (a vendor announcement); P2
    B4.5 "BilbyFS [12] required 13k lines of proof"; P2 §5.6 "FSCQ [19] takes about 11
    hours".
  - Suggestion: "list for the author" stays the right fallback, but the tool should
    recognise "number about named system X → X's paper at the name".
  - How sure: medium.
- **A restated claim in a later section is often not re-cited** (P3 B8.2, P3 B5.1's
  second half, P2 B3.2). This sits uneasily with "cite where the sentence takes something
  from it". I would not change the rule on this evidence: P3 is a weak citer. How sure:
  low.

### Rules my papers confirm

- No citation in the abstract or the conclusion (5 of 5). Footnotes are cited (P1 [18],
  [65]; P4 [1, 48]).
- No citation for own results, measurements, design, contribution lists or roadmaps.
  This holds even for measurements about other systems in the evaluation (P2 "Ext4-DAX
  has the highest latency ...", uncited) (5 of 5).
- No citation for the sentence that introduces a list whose items come next. FORWARD
  covers 20 sentences (P2 I2.1, P4 I2.5, P5 I2.3, P1 B3.3).
- One slot per item in a list of names or techniques: P2 B2.2 "journaling [48, 28],
  copy-on-write [1, 42, 31], or soft updates [43]"; P2 B3.5; P3 I1.2; P5 I5.6 (5 of 5).
- A pure back-pointing phrase gets no slot: P5 I3.2 "the works mentioned above"; P1 I9.4
  "the last of these"; P1 I3.5 "the previously mentioned Raft and Chubby".
- A work is re-cited at its first mention in each section, and wherever a sentence takes
  something from it. Examples: P1 Raft [74] six times in §7; TLA+, Corundum, HNSW, Ring
  ORAM and the baselines re-cited per section (5 of 5).
- A name first named after appearing in an unnamed bracket is cited where the reader
  meets the name: FSCQ, NOVA/WineFS, SCCL/TACCL, MSCCL/oneCCL (4 of 5). This is
  consistent with the rule, provided the tool tracks first mention by *name* and does not
  suppress a work because it was already cited.
- An outside name inside an own sentence gets a slot: P3 I18.1 vLLM, P5 I4.17 ORAM/Ring
  ORAM, P4 I3.3 MSCCL/oneCCL, P2 I11.4 Alloy (5 of 5).
- Named systems, tools and techniques cite 1 work, the origin paper or the official page
  (repository, product page) (5 of 5).
- Claims cite 1-3 works (EVIDENCE median 2). Opening importance claims are the exception,
  at 4-7.
- Placement after the anchor words (the name, the category noun phrase, or the end of
  the claim's clause) holds in 5 of 5. This includes a bracket right after a category
  subject at the start of a sentence: "Another line of work [27, 28, 109] assumes ..."
  (P5 I2.8); "Existing optical-circuit-based ML systems [30, 43, 73, 81] fit ..." (P4
  I1.6).
- "Prior work" phrases get the works they stand for: P4 I2.7, P5 I2.5, I2.8, P1 I8.1,
  P3 B4.2 (5 of 5). The exception is a "many X do Y" contrast clause inside an own-goal
  sentence (P1 I5.2), which stays uncited.
