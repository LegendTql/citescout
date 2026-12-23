# How top systems papers cite, second wave: synthesis of eleven analyses

**Sources.** 11 memos (G1-G11), 50 papers (2024-2025). INTRO G1-G4: 16 papers, 1,444 labelled
intro/background sentences. SELECT G5-G6: 10 papers, 399 brackets (387 without one paper's 12
duplicate renderings). BODY G7-G9: 12 papers, 4,358 body sentences, 1,067 labels (cited sentences
and uncited ones naming an outside thing). RELATED G10-G11: 12 papers, 298 sentences. Reference
statistics: 7,068 citations of 56 first-wave papers (`ref_stats`). Agreement per task (INTRO k/4,
SELECT k/2, BODY k/3, RELATED k/2) or "k of 11". † = my count from the label files. R1-R41 = the
first wave's rules (`docs/research/citestudy_v3/SYNTHESIS.md`). Quotes verbatim as in the memos.

| part | sentences cited | works per cited sentence | first wave |
|---|---|---|---|
| introduction | 196/805 (24%)† | 2.65† | 23%, 3.06 |
| background | 109/639 (17%)† | 2.13† | 20%, 2.45 |
| design, implementation, evaluation, discussion | 340/4,358 (7.8%) | 1.83† | 8-15%, 1.65-2.08 |
| related work | 132/298 (44%)† | 2.96† | 43%, 3.15 |
| captions, all sections | about 12 of 535 lines (2%) | 1-2 | 36/1,397 (3%) |

- Intro sentences cited by paragraph P1..P10+†: 57, 45, 46, 33, 16, 13, 19, 7, 17, 7% (first wave
  56, 41, 35, 24, 17, 19, 10, 7, 8); the first intro sentence is cited in 11 of 16 papers†.
- A paper's citations (`ref_stats`): intro 25%, background 17%, design 19%, implementation 2%,
  evaluation 13%, discussion 2%, related 22%: body and related work hold 58% (about 73 of 126).
- Uncited intro/background: OWN 781, COMMON 130, COVERED 96, GENERIC 46, FORWARD 45, MISSING 9†.
  Body cited†: USE 97, EVIDENCE 61, ORIGIN 50, BASELINE 35, EXAMPLES 30, PRECEDENT 28, NUMBER 15,
  CONTRAST 13, POINTER 12; body uncited: REPEAT 401, HOUSEHOLD 131, COVERED 72, COMMON 65, MISSING 17.

---

## 1. What the second wave confirms, revises or adds

### 1.1 Confirmed
- **R6 own content bare** (all 11). Cited intro/background: OWN_IDEA 7/247, OWN_CLAIM 12/125, OWN_OBS
  9/123, RESULT 4/55, DEF 1/78, ROADMAP 0/47†, each for an outside item inside (G1, G3, G4). Body
  RESULT 9/141†, each identifying a measured system or taking an outside explanation. Related-work
  positioning bare 41/43. **R7/R8** outside items and facts inside own sentences get a slot (INTRO 4/4).
- **R15 one bracket per list item** (all 11): "online conferences [20, 3], cloud gaming [11, 17],
  interactive virtual reality [6, 18], and IoT applications [19, 16]" (G5, 2305.12333 I1.1).
- **R18 one source at the number** (G2 5/5, G4 6/6 NUMBER sentences; fact brackets n=1 in 15/17†); a
  number about a named system rides on its citation (G5, G6, G7, G9), but a third party's figure has
  its own slot: "training GPT-3 [8] reportedly consumed 1.3 GWh [63]" (G2, 2312.06902 I1.2).
- **R19-R21, R23 explanations, continuations, forward and textbook sentences bare**: COVERED 96 / 72
  / 21 (intro-background / body / related), FORWARD 45 / 16 / 37, COMMON 130 / 65 / 9†. "Chop Chop
  uses Merkle trees [58] to hash batches", then D48.2-D48.4 bare (G9, 2304.07081 D48.1).
- **R24 testbed and household names bare** (BODY 3/3): 0 of about 60 (G7), 0 of 11 hardware sentences
  (G8), 0 of 69 HOUSEHOLD labels (G9); the line: B3. **R5 run-in labels bare**: related 0/21, even
  "PagedAttention." (G11, 2412.03131 R6.1); body 4/4 naming a just-cited system (G7); intro 14/14 (G1).
- **R9/R13 precedents and prior-work groups from the paper's own pool** (INTRO 4/4, SELECT 2/2): G2
  29/35 works recur elsewhere, G3 6/7 brackets two-thirds pool, G4 24/26, G5 19/27, G6 26/34; named
  precedent 1 work (G9 10/10). Exception: one paper's 11 group works recur nowhere (G1, MAS).
- **R34 a work hidden in a group bracket is cited again where first named** (8 of 11 groups, over 40
  cases, none against; G6 14 brackets in 5/5 papers, G10 11/11): "Recent work [25, 69, 82] ..." then
  "Punica [25] and S-LoRA [69] propose unmerged inference" (G3, 2411.00915 I3.2-I3.3).
- **R31/R32 once per paragraph unless a new claim**: LoRA cited three times in one paragraph for three
  facts, the mechanics sentences between bare (G3, 2411.00915 B3.1, B3.2, B3.5). **R1** abstract: 1
  exception (G5).

### 1.2 Revised
- **R14 trend sentences: three kinds** (INTRO 4/4, SELECT 2/2, RELATED 2/2 contribute). FIELD 26/36
  cited (72%), 4.3 works per cited sentence†.
  (a) Research activity or a technology spreading: instances, often from the pool. G1 5/5, G2 4/6, G3
  8/10, G4 4/4, G6 5 brackets. "There has been extensive research and design for HTAP [6 works]" (G4,
  2508.02309 I1.2).
  (b) A trend about the world, an industry or a quantity ("X has become crucial", "X grows faster
  than Y", "growing interest in using X for Y"): 1-2 documents that state it (position paper, survey,
  analysis, report, announcement). G4 6/6, G3 3, G6 2, G5 2 of 3, G10 1. "Energy efficiency has become
  a crucial factor in the design and operation of data centers [43]" (G4, 2212.12842 I1.1).
  (c) A generic opener, adoption of a household technique, or instances in the next 1-2 sentences:
  bare. G1 4, G3 3, G4 5, G10 1, G11 2. "Mixture-of-Experts (MoE) has emerged as a promising
  solution." (G3, 2504.02658 I1.3; I1.4 cites 6 models). The forward test beats the trend test.
- **R11 verdicts** are cited when they are the paper's first statement about a group not yet cited
  ("These sparse masks are not supported by current context parallelism frameworks [49, 14, 20, 30]",
  G2, 2510.10620 B10.6; G4 4 sentences) or argued clause by clause with evidence (G11, 2406.07215
  R4.4-R4.6); otherwise bare (13/78 intro-background, 3/33 related cited†).
- **R22 back-pointers**: one that narrows to a subset or attributes a concrete property re-cites the
  members it is true of (G2, G7, G11; first-wave G3, G6). "Existing static context parallelization
  schemes are primarily designed for causal attention [28, 14, 20]" (G2, 2510.10620 I5.3); "prior works
  [43] use a fixed tile size" (G7, 2401.06145 D18.1, 1 of 10); "Most of these works [59, 42, 41, 33]
  focus on prefix-only caching" (G11, 2405.16444 R2.2). Vague back-pointers stay bare (all).
- **R12 a name's work is the reference the field uses**, not always the first (SELECT 2/2, INTRO 3/4,
  RELATED 1/2): GCC to a 2016 analysis, B+tree to Bayer 1972 (G5); ZFP to a 2020 paper in related work
  and Lindstrom 2014 elsewhere (G10); Multi-Paxos to "Paxos Made Simple" (G1); a framework named for
  one feature to that feature's page (G6, 2406.18820 I3.5). 2 works in 8/109 name brackets†.
- **R19 techniques**: a specific technique gets its origin (G6 33/61 ORIGIN); a family or old generic
  one gets the systems of the paper's area using it, a canonical system or an overview (G5 29/37 not
  origin; G6 data parallelism never with an origin; G2, G3, G11). "the Alias method [Yang et al.
  (2019), Wang et al. (2021), Wang et al. (2023)]" (G5, 2504.10233 B16.3: three samplers, not Walker).
- **R16 practice claims**: a claim about a set of tools, documents or systems cites the members, 3-5
  (G6 4 brackets, e.g. "[5 documentation pages]", 2303.06324 B3.1).
- **R17 PROBLEM**: a difficulty stated as a fact about the field, hardware or prior work gets a claim
  slot; the paper's own "Challenge N:" list is bare (G2, 7 cases in 3 papers).

### 1.3 Added
- **An intro claim made concrete later** is often bare in the intro (G3 1, G4 3 cases); harmless.
- **Restated claims**: bare when restated as a premise (G1 2401.09670 B4.3; G4 2508.02309 B10.6,
  B11.4; G7 2309.15641 D162.6; G10 2 related-work openers); re-cited with a slightly changed set when
  the background makes the claim its topic again (G2, 4 sentences in 2 papers; G7, G11 1 each).
- **A category keeps its works when it recurs** (SELECT 2/2): the same 5 works at I4.1, B12.1, B17.1
  (G5); "DP [30], PP [21], CP [25], TP [32]" verbatim in I4.2 and B2.2 (G6). Related work may change it.
- **Attribution phrases** ("as pointed out by", "according to", "known as") always carry the bracket
  right after them (G1 8 cases, G2 5).
- **Self and organisation works back practice claims** (SELECT 2/2): a company's earlier system paper
  in 10 I/B brackets (G5), its model report in 6 (G6). Self-citation is 11% of all citations, 18% in
  design, 40% of POINTER citations (`ref_stats`).
- 1 paper each (G4): a third party's statement about the paper's own system cites that party (2407.14538
  I7.1); a list introduction whose items come jointly from earlier works is cited ("An ideal HTAP
  system should meet the following three design goals [3 works]", 2508.02309 I1.6).

### 1.4 The first wave's open disagreements, settled
| point | second-wave evidence | settled |
|---|---|---|
| list-less trend sentence | both, by kind of trend (1.2) | instances for research or technology trends; 1-2 stating documents for world, industry, quantity trends; bare when the next 1-2 sentences give instances |
| size of an intro prior-work group | SELECT prior_work n: 1:5, 2:6, 3:3, 4:4, 5+:3†, median 2; broad lines 5-8 (G4 4 of 5, G6 2 of 8) | set by the phrase: a stated number exactly (G5); "e.g." 1-2; a narrow claim the 1-3 works it is true of (G1); "the competitors" exactly the baselines (G4); a broad "line of research / existing X systems" 5-8 |
| source of a prior-work group | pool in 6/6 INTRO+SELECT groups; 4 of 8 G6 groups add 1-3 searched works; related work 56-61% of works appear nowhere else | the pool, narrowed to works cited for that very technique or claim; in related work the paragraph's named works plus up to 3 |
| intro results paragraph re-cites baselines | already cited in the intro: bare in 3 papers, re-cited in 2; first met there: cited in 6 papers (MAS 9/9, DCP 2/2, Perseus 5/5, SoC 8 brackets, Alea, LServe 2/4), bare in 3 (Tiga, MiLo, TurboFFT) | no slot for a name already cited; a name slot for a name first met there |
| technique first named in the intro's design summary | cited 9 of 22 (G1 3/3, G4 6/8; G2 0/4, G3 0/7) | cite when attributed ("from SWAN [30]", "inspired by X") or a one-origin algorithm used by name; none for a formulation ("formulating it as a hypergraph partitioning problem", 2510.10620 I6.4) or an own component; citing all costs about 1 extra per paper |
| a name again in another paragraph of a section | G5 3 of 5 papers re-cite; G6 about 15 of 188 brackets are pure re-mentions (11 in one paper); G7, G9 bare; G4, G11 re-cite when the name opens a new paragraph as subject | re-cite when a new paragraph makes it the subject or a sentence takes something new; style varies, score as optional |
| caps in introductions | largest I/B: category 7 (G5), prior_work 8 (G4, G6), one opener 16 (G1), one sentence 15 (G3); >7 works in 10 of 296 cited I/B sentences† | caps fit about 97%; exceeded by broad research-line groups and flagship openers |
| where household names end | BODY 3/3 | platform vs component, B3 |

---

## 2. Rules for the sections the first wave did not label

### 2A Design, implementation, evaluation, discussion (BODY 3/3 unless noted)
- **B1-B2 Density and content**: 7.8% of sentences (3.3-10% per paper), 1.83 works each; 199 of 341
  cited sentences have 1 work, only 30 are EXAMPLES†. Cited: artifacts used, facts a design step rests
  on, non-course techniques, methods followed, works departed from (CONTRAST 13), doc pointers. Never:
  testbed, OS, languages, own metrics, parameters and measurements, own code URLs, boxed observations
  (G9 12), artifact appendices (G9 30+ sentences).
- **B3 Platform vs component.** The platform the code runs on is bare even when built on (PyTorch,
  CUDA, MPI, Linux, cloud instances): 45 of 54 platform mentions†. "All GPU servers have CUDA 11.8.0
  and PyTorch 2.0.0 installed." (G7, 2401.06145 E2.3). Cited, with a doc page if there is no paper: a
  specific library, component, IP block or hardware feature used (cuBLAS, CUB, XDMA, Tofino, RSS); the
  platform as object of study ("Both baselines run on Kubernetes v1.29.1 [(25)]", G7, 2404.16393 E9.3);
  a library where the sentence says what it provides ("we use PyTorch's [5] library modules ...", G8,
  2412.10543 M3.1). Versions are no signal (G7). Dependency lists are bare (G9: six crates; G8: 8
  versions); G9's mimalloc is bare twice, cited where the sentence explains the fix.
- **B4 Hardware**: bare (G7 about 20 mentions, G8 11 sentences, G9 all) unless the object of study (G9: a
  characterization paper cites its GPUs' whitepapers, not the CPU in the same sentence) or a feature a
  capability claim relies on (G8: a NIC datasheet for "support high-resolution hardware timestamping
  [26, 13]", 2309.14647 D51.5).
- **B5 Textbook vs less familiar techniques.** Course-level names used in passing are bare: G7 0 of
  about 12 (ring, recursive doubling, BFS, hash join, CREW PRAM), G8 0 of 13 (token bucket, cuckoo
  hashing, Amdahl's law, Sybil attack, priority inversion), "akin to Nagle's buffering algorithm for
  TCP" (G9, 2304.07081 D56.3). Cited: techniques from another field or a narrower literature (VCG
  auctions, interval coloring, aggregate MACs, eclipse attacks: G8 11 ORIGIN sentences) and a building
  block adopted by name, even a well-known one: "We implement this policy using Successive Halving
  [Jamieson and Talwalkar (2015)], a well-known multi-fidelity policy." (G9, 2503.01801 D5.3). A
  theory-style VLDB paper cites ReLU and one-hot encoding (G7): community style.
- **B6 Baselines**: one bracket each at the setup paragraph or list (G7 18/20, G8 6/6, G9 6/6), even
  when intro and related work cited them; the list's lead sentence bare. Never in results: about 173
  results sentences name a baseline, 0 brackets (G7 about 45, G8 about 35, G9 93); descriptions of a
  baseline after the list are bare (G8 4/4, G9). Re-cited only for a new role (G7 4 cases; "We
  reproduced Narwhal-Bullshark's original experiments [68]", G9, 2304.07081 E21.3). A second reference
  for the code run is normal (G3, G9); MPI libraries as baselines are named by version, bare (G7).
- **B7 Workloads, datasets, traces, models**: one bracket per name at the setup (G8 9/9; G7 9 of 16,
  the other 7 via one bracket "used by previous works [12 works]", 2309.15641 E16.2). Models split:
  cited at setup in Minuet (G7) and LithOS (G8, 6 of 8), 0 of about 10 in METIS (G8).
- **B8 Precedents**: named or singular ("as in [x]", "similar to the one in [x]", "as suggested in the
  documentation [x]") 1 work (G9 10/10, G7 5/9); plural "prior works" 3 from the pool (G8 3/3, G9
  2/2: "similar to other RAG serving papers [48, 82, 76]", 2412.10543 E18.2); methodology for datasets,
  queries or practice 5-12 (G7: 5, 8, 12). Label n†: 1 in 17 of 28, 3 in 6, 5+ in 3. "Similar to X"
  with X cited earlier in the section is bare (G7).
- **B9 Numbers and facts.** Cited: numbers that set a design parameter, often web pages (G8 7/7 in
  one paper: "(a common link size in the current Internet [PeeringDB (2023)])", 2308.09959 D88.1); a
  vendor's own claim (G7); theory results; a spec at the product's cited name (G9); outside comparison
  points in results (G8 2); a tool's behaviour, to its code or docs (G9 2). Bare: testbed specs, prices,
  provider behaviour (G9 5/5), a baseline's defaults, own estimates, and a baseline's behaviour used to
  explain own results, 11 of 14 (G7: "Knative ascribes multiple abstractions to each function on
  registration", 2404.16393 E18.5), unless taken from another work's analysis (2404.16393 E15.7).
- **B10 Re-citation across sections.** First mentions, in a new body section, of works cited before:
  about 86 cited, 53 bare (G7 29/10, G8 21/14, G9 36/29). The sentence taking something (use, choice,
  description, fact) decides: G8's 21 re-cites all do, its 14 bare are mostly mere mentions and vendor
  doc pages already given. Core building blocks and central comparison targets go bare in design (G9:
  hazard pointers and EBR in about 30 design sentences; G7: Knative, K8s in §3-§4). Evaluation
  subsections are not new sections (G7, G9 explicit; G8 none after setup).
- **B11 Within a section**: cited where introduced or described, then bare (G7: Coyote at D7.5, then 8
  bare sentences), sometimes 1-2 sentences after a passing first mention (G9 5, G8 3, 1 against). A
  theory source is re-cited per result taken (G7); a motivation study cites each measured system in
  each sentence (G7, 2401.06145 D16.1-D16.4), while the evaluation reports the same numbers bare.
- **B12 Captions**: 3 of 382 body caption lines cited (G7 1/196, G8 2/132, G9 0/54): a model, a
  baseline, an algorithm caption repeating its precedent; names already cited, subfigure dataset labels
  and tools run are bare (G8 4 of 5, G7 about 10 of 11). Intro/background captions: 9 of about 150.
- **B13 Footnotes, URLs, headings**: footnotes cited when they carry an outside fact (G8 2/2, G9 2/2);
  a URL-only footnote is itself the source (G8 2); a cross-reference to where the work was cited
  stands in for a re-citation (G9 3); a heading may carry the citation for its sentences (G9 1).
- **B14 Discussion and future work**: a direction cites the works it would build on, mostly from the
  pool: Dirigent 3 of 5 future-direction sentences ("We plan to integrate additional sandbox runtimes
  [(60)]", G7, 2404.16393 D26.4), METIS 3 of 3 (G8), one economics bracket (G9). Otherwise nearly bare.
- **B15 Section type by content**: background-like parts tagged design or evaluation ("Existing SC
  Engines", "Problem Definition", "State of the Art") cite like background (G7 3 of 4 papers, G9 2).

### 2B Related work (RELATED 2/2 unless noted)
- **W1 Paragraph**: label (bare, 0/21) → topic sentence (cited 22 of 45) → 1-5 "Name [x] verb"
  sentences (75 ORIGIN sentences, 52 with one work†) → verdict (3 of 33 cited†) → positioning (2 of
  43). 44% of sentences cited, 2.96 works each.
- **W2 Topic sentences: two house styles, one tie-break.** Style A puts a group bracket on the topic
  sentence ("Reusing KV$ ... has been widely studied [28, 62, 16, 17, 68, 61] and used in commercial
  LLM serving [39, 18, 2, 36]", G10, 2506.02634 R1.2); style B defines the category bare and the next
  sentence brings instances ("Rule-based compression methods rely on mathematical models to reduce
  data size ...", G10, 2507.02129 R2.1). Tie-break: group wording ("has been widely studied", "Several
  recent works") cited 11/13 (G10) and in every group-noun opener (G11); a defining or mechanism
  sentence followed by cited instances bare 12/13 (G10), 9/9 (G11).
- **W3 Topic bracket content**: a superset of the works the paragraph then describes plus 0-3 extras
  (G11 5/5, G10 3 cases), or a broad-field bracket sharing almost no works with the ones named next
  (G10 6 cases: a funnel). Described works are cited again at their names (G10 11/11, G11 8 sentences).
- **W4 Lists**: sub-categories joined by "and/or" get one bracket each, 1-3 works (G10 9/9, G11 6/6):
  "disaggregated storage [38, 33], accelerators [50, 75, 63], network [60], and memory [59, 25]" (G11,
  2406.16005 R1.4); an instance list one bracket per name (G10 9 of 10, the exception miscited).
- **W5 Single-work sentences**: one bracket right after the name (G10 39 of 41 mid-sentence); a
  limitation fused in ("..., but ...") keeps only that bracket (G11 14 of 26). Author-year papers may
  make the bracket the subject (`\citet`; G10, 2507.02129 R3.3).
- **W6 Follow-ups bare** (G10 22/26, G11 11 COVERED, 1 counter-case), even with a number from the work;
  re-cited only for a quote used as evidence, a comparison with the paper, a specific detail, or a
  name opening a new paragraph as subject.
- **W7 Verdicts bare**, except one paragraph arguing its verdict clause by clause ("some require MAC
  vectors [24] others require MAC matrices [5]; ...", G11, 2406.07215 R4.4). **Taxonomy or roadmap
  lines** whose items become the next paragraphs are bare (G10 2/2, 2507.02129 R1.3).
- **W8 Positioning bare** ("Cassini's contribution is complementary to these approaches ...", G10,
  2308.00852 R2.6), unless it brings in work not yet cited: "We continue the line of research in
  optimizing the performance of LLM serving systems [8 works]" (G10, 2506.02634 R4.2; also G11 R2.6).
- **W10 Little overlap with the introduction**: 40 of 176 distinct works in the intro (G10), 40 of 140
  (G11); 61% and 56% appear only in related work; 77 of 132 cited sentences share no intro work†.
  Related-work citations are least often cited elsewhere (45%) and most often under 50 citations (20%)
  (`ref_stats`). Field claims the intro backed are bare when restated (G10 2).
- **W11 Bracket sizes**: group brackets median 4; G11 2-6, G10 2-19 (6 of 24 above 7); 11 of 132
  cited sentences above 7 works, 1 above 15†. Background-like text inside related work is cited
  sparsely (G11: 2 of 13 TECH/DEF sentences, both at a named architecture).

---

## 3. How authors choose works

| spot (387 brackets†) | n: 1 / 2 / 3+ | main principles | works cited elsewhere | median age G5 / G6 |
|---|---|---|---|---|
| name, 109 | 101 / 8 / 0 | ORIGIN 105 | 77/117 (66%) | 5 / 3 |
| technique, 98 | 60 / 28 / 10 | ORIGIN 41, OWN_POOL 13, LANDMARK 11, MIXED 10, CLOSEST 8, SURVEY 5 | 100/148 (68%) | 11 / 4 |
| claim, 53 | 26 / 13 / 14 | SOURCE 28, CLOSEST 8, LANDMARK 4, SELF 3, NEWEST 3 | 54/103 (52%) | 3-4 / 2 |
| category, 51 | 10 / 19 / 22 (max 7) | LANDMARK 16, CLOSEST 9, OWN_POOL 9, MIXED 8, NEWEST 5 | 85/139 (61%) | 3 / 2 |
| list item, 35 | 20 / 11 / 4 (max 4) | NEWEST 12, SOURCE 10, LANDMARK 8 | 18/55 (33%) | 5.5 / 1.5 |
| prior work, 21 | 5 / 6 / 10 (max 8) | CLOSEST 11, ORIGIN 4 (a described study), OWN_POOL 3 | 45/61 (74%) | 4 / 2 |
| fact, 17 | 15 / 1 / 1 | SOURCE 16 | 14/21 | 2 / 1 |
| precedent, 3 (28 in body) | 2 / 0 / 1 | OWN_POOL | 5/5 | 4 / 4 |

- **Name**: the defining document, one work; the official page when there is no paper (G6: 20 of 58
  name works; G7: one paper cites 14 homepages or doc pages); the canonical version (1.2). Two works
  for paper + repo when the code is used (G3, G9), conference + journal (G2, G11), co-introducers (G6).
- **Technique**: origin for a specific technique; for families, the systems of the paper's area using
  it (G5 12 brackets), a stable canon (every tensor-parallelism bracket holds Megatron-LM, G6), the
  authors' lineage (G6), or an overview (G5 5). 38 of 98 hold 2-3 works†. A sentence claiming a
  property of a technique cites the evidence, not the origin (G9, 2503.01801 D15.5).
- **Category: closest or landmark depends on whose field it is** (SELECT 2/2, different fields). The
  paper's niche or a very new category → its community's works whatever their impact (G5: 25 of 61
  category works with a count are under 50, e.g. a 6-citation paper among "handcrafted heuristics");
  a broad field outside the niche → landmarks (G5 flagship LLMs; G6 0 category works under 50; pool
  first, OWN_POOL 7 of 16, 2-3 works). The venue community beats another field's landmarks (G5).
- **List item**: 1-2 documents of use in that domain (G5: two blog or vendor pages per domain, each
  adopter's own deployment paper) or one recent paper per item, loose fit accepted (G6: 22 of 26 at
  most 2 years old). Rarely in the pool (33%†). Items with no clear representative stay bare (G1 3, G4 1).
- **Claim**: the document stating it, 1-2 (26/53 one work): company technical reports and industry
  papers for practice, same-niche papers that made the point, a standard, the paper proving a theorem;
  surveys 1 of 28 (G5). Non-papers: 1 of 49 claim works in G5, 29 of 54 in G6 (model reports, docs,
  blogs, GitHub issues). About half of paper-backed claims are stated only in the source's body, not
  its abstract (G6 about 7 of 14; G5 all known cases; analysts' judgement, unverified).
- **Fact**: one document stating the number: papers and technical reports in G5 (15/15), 0 of 6
  peer-reviewed papers in G6, web or doc pages for 7 of 12 body NUMBER sentences in G8. A range may
  pool several sources (G2, G5).
- **Prior work and precedent**: the closest same-problem works, which reappear in related work or
  evaluation (74%†); a described study gets its one paper; each G6 group holds a work at most 2 years
  old. A precedent is exactly the work followed; a configuration goes to the paper that ran it
  ("inspired by the training configuration of GPT-3 [Narayanan 2021]", G6, 2303.06324 B23.1).
- **Cited elsewhere in the same paper**: 398 of 649 work slots (61%)† (G5 56%, 36% in a later section;
  G6 68%); `ref_stats` 57% (background 65%, intro 61%, design 57%, related 45%, discussion 37%; CONTRAST
  100%, VERDICT 90%, USE 76%, FIELD and WORLD 42%). The pool supplies names, groups, techniques, niche
  categories; not trend evidence, use-case items, claims, facts or broad landmarks; and almost nothing
  in a paper without related work (G5: 1 of 25).
- **Little-cited works (<50 today)**: 17% of matched citations, EXAMPLES 19%, PRIOR-role 22%, POINTER
  40% (self 40%), USE 0%, VERDICT 4% (`ref_stats`). Chosen for a niche or very new category, as the
  exact source of a statement, a named adopter, a building block, or self-work (G5, G6 agree); never
  as a generic representative of a broad field (G6).
- **Age**: median 4 years, 49% at most 3; ORIGIN 5.5, discussion 2 (`ref_stats`); the field sets it
  more than the spot (G5: an LLM-systems paper 2 years, an automata paper 16). "Recent" means newer
  than the list's other items: G5's 14 "recent" brackets are 0-9 years old (median 3), G4's include
  2012 works; G3, G6 saw only 2023-2024 in fields where all is recent. Alternation: 0 of 11 saw it.
- **Non-paper sources are normal in every section** (all 11): G1 30 of 175 intro work slots, G4 7 of
  27 claims, G6 29 of 54 claim works, G8 7 of 12 numbers, G9 20 of 101 cited body sentences (repos,
  docs, whitepapers, talks).

---

## 4. Where revision 1 is wrong, too broad or missing something

Ranked by effect on a normal paper (about 126 citations: intro 31, background 21, body 45, related 28).

### (a) Changes inside the owner's rules
1. **Results text and evaluation subsections over-cite** (BODY 3/3). Per-subsection first mentions and
   "an outside name inside an own sentence gets a slot" bracket each baseline in each results
   subsection; authors: 0 in about 173 results sentences, re-cites only for a new role (B6, B10).
2. **The household exception "builds on, measures or makes a claim about" is too broad** (BODY 3/3;
   INTRO G1: testbed GPUs bare in own measurements). Platforms bare even when built on (45 of 54†), MPI
   libraries measured as baselines bare (G7); cite a specific component used or the platform studied (B3).
3. **Named course-level techniques get a "technique" slot** (BODY 3/3, INTRO G3, G4): 0 of about 25 in
   G7, G8. Step 3's "named technique with an origin" overrides Step 2's textbook test (B5).
4. **The caption allowance writes several times what authors write** (BODY 3/3, INTRO 4/4): about 12
   of 535 caption lines cited; G7 would get about 11 caption citations for the authors' 1, G8 5 for 1,
   G9 several for 0. Revision 1 relaxed the owner's "never": see (b) 2.
5. **"Within a paragraph a work is cited once" can swallow the first naming of a work hidden in a group
   bracket** (8 of 11 groups, about 40 cases, 0 against). Key the mention rule to the name's text and
   let group brackets not count as a citation of the name (1.1 R34).
6. **Related-work topic sentences and their pool** (RELATED 2/2; 22% of citations). The forward and
   prior_work rules conflict on topic sentences (tie-break W2); the paper's other citations are the
   wrong pool there (56-61% of related-work works appear nowhere else; W3).
7. **All trend sentences go to instances** (INTRO 4/4, SELECT 2/2, RELATED 2/2): world, industry and
   quantity trends cite 1-2 stating documents (about 14 sentences, 5 groups); generic openers and trends
   whose instances follow are bare (15 sentences, 5 groups) (1.2).
8. **Default counts too high** (INTRO 4/4, SELECT 2/2). List items: 1 work in 20 of 35, max 4†, where
   revision 1 makes them 2-5 categories (7 in the intro). I/B categories: median 2, 3 or fewer in 38 of
   51† (G6 never above 3). Prior-work groups: median 2, sized by the phrase (1.4). Caps can stay.
9. **Origin-only selection and origin_check** (SELECT 2/2, INTRO 3/4, RELATED 2/2): families go to
   own-area systems or an overview (G5 29/37 not origin), names to the field's reference, a third of
   them official pages (G6); an origin_check asking "did this work introduce it?" refuses these.
10. **"Well-cited first" for category members** fits broad fields outside the paper's niche (G6) and
   misfits the niche and very new categories (G5: 41% under 50): rank by closeness there (§3).
11. **Prior-work refinements** (INTRO 4/4, BODY 2/3, RELATED 2/2): group + technique → one slot on the
   technique (G1 5 cases: "Current serving systems [54, 32, 9] utilize a batching technique known as
   continuous batching.", 2401.09670 B6.2); one bracket per sub-setting (G4 5, G9 3, G10 9, G11 6
   sentences); competitors = the baselines (G4 3); a stated number exactly (G5); subset back-pointers
   (R22); the forward test for group phrases and verdict subjects too (G2 3, G3 5, G11 9 cases); Step
   3's "the paragraph has not named" should say "paragraph or section", like Step 2 (G1).
12. **Body precedents** (BODY 3/3): named 1, plural 3, methodology 5-12, from the pool (B8); revision 1
   has one "up to 5, else search" rule.
13. **"Plans" as own content** drops future-work citations (BODY 3/3 saw some; G7 5 sentences, 12
   citations): the outside technique or line a direction builds on gets its slot (B14).
14. **Section type from heading position** (G7, G9, G11): background-like parts inside design or
   evaluation need background rules (B15).
15. **Smaller**: describing sentence vs passing mention (B11); restated claims (1.3); design-summary
   formulations (1.4); baseline behaviour (B9); a third party's number (1.1); feature pages (1.2); list
   introductions from works (1.3); URL footnotes, cross-references (B13); positioning with new work (W8).

### (b) Evidence on rules the owner set (stated neutrally; the owner decides)
1. **A mere mention cited at its first mention in each further section.** Holds in related work (0
   exceptions in 12 papers) and mostly in background (INTRO 3/4). Body first mentions: about 86 cited,
   53 bare, the bare ones mostly mere mentions (G8: its 21 re-cites all take something). Intro own
   paragraphs leave names bare even at their first mention in the paper (G3 72/74 labels; G1). Writing
   them costs precision, not correctness.
2. **Never in captions or table cells.** Caption citations are rare (about 12 of 535 lines here, 36 of
   1,397 in the first wave): a dataset, trace, model, baseline or technique shown, or a followed
   convention, mostly where the text has not cited it. "Never" loses about 0.4 citations per paper;
   revision 1's allowance over-writes several-fold ((a) 4); a middle option: only a dataset, trace or
   model first met in the caption.
3. **Caps 3 / 5 / 7 / 15, and "up to 5" for prior work.** Claims above 3: 8 of 76 intro EVIDENCE
   sentences†, 6 of 53 claim brackets (sets of documents, trend instances). I/B categories never above
   7. Prior-work groups above 5: 4 of 5 broad intro lines in G4 (one of 8), 2 of 8 in G6 (6, 8); body
   methodology precedents 8 and 12 (G7); related-work brackets above 7: 6 of 24 (G10), 0 (G11).
   Sentences above 15: 2 (19 in related work, 16 in an intro opener).
4. **Never in the conclusion or abstract.** 3 of 7 visible conclusions cite (7 own works for future
   work, G3; baselines, G5; 9 works, G5), 4 are bare (G7, G8); 1 abstract cites its baselines (G5).
5. **Every "Name:" label cited (CLAUDE.md).** Labels naming a system cited in an adjacent sentence are
   bare (G7 4/4, G8 2, G10 0/14, G11 0/7); a label is cited when it is the first mention in its section
   ("Squad [71]:", G8, 2412.10543 E9.1). `current_rules.md` (a label counts as a mention) matches this.
6. **Prior work topped up by search, recent and high-impact alternating (CLAUDE.md).** 0 of 11 saw
   alternation; groups come from the pool, closest first (1.4).
7. **Fact only from "a paper's quote" (CLAUDE.md; revision 1 adds official pages).** G6: 0 of 6 facts
   from peer-reviewed papers; G8: 7 of 12 body numbers from web or doc pages; a tool's behaviour from its
   code or docs (G9); about half of paper-backed claims only in the source's body (G6).
8. **Only the 5 newest own papers in prompts.** Self-citation is 11% (design 18%); organisation works
   back practice claims in 6-10 brackets of single papers (G5, G6), unreachable through the author list.
9. **Footnotes are cited**: confirmed (G2, G3, G4, G8, G9; no counter-case).

---

## 5. Proposals for revision 2

SA = sentence-analysis guidance (new generic examples); SEL = rules a program applies. Check = what to
count on a whole-paper-test draft against the authors (targets from the tables above).

### Sentence analysis
- **SA1 Section role.** Give the analysis the part's role from heading and content: intro context /
  approaches / own paragraphs; background; motivation study; design; implementation; evaluation setup /
  results; discussion; related work ("Existing ...", "Problem definition" parts are background). Check:
  cited share per role (intro P1-P3 about 50%, background 17-20%, body 7.8%, results 0, related 44%).
- **SA2 Results and own paragraphs.** "In an evaluation-results sentence, and in the introduction's
  results and contribution sentences, a name already cited in the paper gets no slot; nor does an
  explanation of the paper's result by how a cited system behaves, unless it names a source." None:
  *Under the skewed mix the baseline stops scaling at 16 clients, because its single compaction thread
  blocks writers.* Check: brackets in results sentences (authors: 9 in 12 papers, each a new role).
- **SA3 Platform vs component.** "No slot for the platform the code runs on (languages, OS, GPU
  toolkits, deep-learning frameworks, MPI, cloud instances, testbed hardware), versions included, nor
  for listed dependencies. A slot for a specific library, component or hardware feature the design
  uses, a platform the paper studies, and a library whose role the sentence states." None: *The
  controller is about 4,000 lines of Go on Ubuntu 22.04 with Kubernetes 1.29.* Slot: *Events reach
  user space through the eBPF ring-buffer map.* Check: slots at platform and hardware names
  (authors: 9 of 54 platform mentions, 0 testbed parts).
- **SA4 Course-level techniques.** "A named algorithm, protocol or phenomenon taught under that name in
  an undergraduate systems, networking, security or algorithms course gets no slot where it is used or
  mentioned (LRU, two-phase commit, consistent hashing, Amdahl's law). A technique from another field
  or a narrower literature, or a named building block the design adopts, gets its canonical
  reference." None: *Free pages are kept in a min-heap keyed by last access time.* Slot: *We bound
  replica staleness with hybrid logical clocks.* Check: technique slots in design (authors: ORIGIN in
  50 of 341 cited body sentences).
- **SA5 Three kinds of trend sentence.** "(a) A technology or research activity spreading: category
  slot, instances. (b) A trend about the world, an industry or a quantity: claim slot, 1-2 documents
  stating it. (c) A generic opener, a household technique, or instances in the next 1-2 sentences:
  none." (a) *Vector databases have become a standard part of retrieval pipelines.* (b) *Datacenter
  power demand is growing faster than grid capacity.* (c) *Storage matters more than ever.* before a
  cited example. Check: FIELD sentences with a slot (authors 72%); (b) written with documents.
- **SA6 Group phrases.** "A group phrase with the technique it uses: one slot, on the technique. A
  stated number: that many works. Split by setting: one slot per setting. A back-pointer narrowing to a
  subset or attributing a concrete property: the members it is true of. A group phrase or verdict
  subject whose members the next 1-3 sentences cite: none." *Existing LSM stores cut write
  amplification with tiered compaction* → slot at "tiered compaction"; *Two recent systems relax
  ordering for commutative updates* → 2; *Most of these schemes assume a static key distribution*
  (after a 5-work bracket) → the subset. Check: works per group sentence (authors median 2).
- **SA7 Related-work paragraph.** "A run-in label, a taxonomy or roadmap line, a verdict on works just
  described and a positioning sentence get none. A topic sentence with group wording ('has been studied
  extensively', 'several recent systems') gets a slot; one defining the category, followed by cited
  instances, gets none. Each described work gets a name slot, also when it sat in the topic bracket;
  follow-ups get none; positioning that brings in a line of work not yet cited gets a slot." *Elastic
  scaling of stream processors has been studied extensively.* → slot; *Elastic scaling moves operators
  between machines as load changes.* before *For example, A [x] ...* → none; *Unlike these systems,
  our controller ...* → none. Check: brackets on labels, verdicts, positioning (authors 0, 3/33, 2/43).
- **SA8 Discussion and design summary.** "A future-work sentence naming an outside technique, system or
  line of work it would build on gets a slot for it, the plan none. In the intro's design summary a
  technique gets a slot only when attributed ('from X', 'inspired by X') or a one-origin algorithm used
  by name; a formulation ('we cast placement as a min-cost flow problem') none." *Our scheduler could
  adopt deterministic replay to survive leader crashes.* → slot at "deterministic replay". Check:
  discussion and intro own-paragraph slots vs authors (B14, 1.4).
- **SA9 Small cases.** A claim already cited and restated as a premise outside the background: none.
  A list introduction whose items are taken from earlier works: 1-3 works (*A practical lease service
  must meet three requirements:*). A third party's statement about the paper's system: that party's
  document. A "reportedly" figure: its own fact slot beside the name slot. "X has been shown to ..."
  about a technique: a claim slot, not the origin.

### Selection and writing
- **SEL1 Names by text.** Keep per section and paragraph the name strings already bracketed; a name's
  first appearance gets its bracket even when its work sat in a group bracket. Check: first namings
  after group brackets written (authors: every time, 8 of 11 groups).
- **SEL2 Section scoping.** The evaluation, all subsections, is one section; no name slot in a results
  sentence for a name cited in the setup; a re-mention in a new body section is written when the
  sentence uses, chooses, describes or takes a fact from the work (mere mentions: (b) 1). Check:
  repeats per section (authors: 86 re-cited, 53 bare body first mentions).
- **SEL3 Default counts.** List item 1 (2 if both strong); I/B category 2-3; group by phrase (stated
  number; "e.g." 1-2; narrow 1-3; competitors = baselines; broad line up to the cap, rest reported);
  related topic up to the cap, paragraph's named works first; precedent named 1, plural 3, methodology
  up to the cap; claim 1-2; fact 1. Check: works per bracket by spot vs §3.
- **SEL4 Pool scoping.** For a group or precedent, first the works the draft cites at sentences on the
  same technique or claim (shared key terms), then other pool works; in related work, first the works
  named in the same paragraph; search only when empty or for a broad field phrase. Check: written group
  works found elsewhere in the draft (authors 61-74%; related work 39-45%).
- **SEL5 Category memory.** When a category recurs, reuse the works written at its earlier appearance
  (a subset is fine) instead of a new search. Check: overlap of repeated category sets.
- **SEL6 Ranking by field distance.** If the category's terms overlap the draft's title, abstract or
  related-work headings, rank by closeness and venue community and drop the 50-citation floor; else
  well-cited first. Check: written category works under 50 citations (authors 19%; 41% niche, 0% broad).
- **SEL7 Canonical references in origin_check.** Accept the reference the field cites for a name (a
  later, journal or accessible version, the official page, the standard, a feature's documentation);
  for a technique family, an overview or the draft's own-area systems using it. A second work for
  co-introducers, or paper + repository when the code is used. Check: name slots left empty for want of
  a paper (authors: a third of name works are not papers).
- **SEL8 Body sources.** A tool's behaviour: its docs and repository; a design-parameter number:
  official and reference pages; written only under the owner's quote rule, else listed. Check: listed
  vs written numbers per section.
- **SEL9 Existing sources.** A URL-only footnote, a cross-reference to the section that cited the work
  ("see §2.2") and a cited heading count as the sentence's source: add nothing.
- **SEL10 Captions per the owner's choice** ((b) 2): none, or only a dataset, trace or model not yet
  named in the text. Check: caption brackets (authors about 0.4 per paper).
- **SEL11 Recency.** No window, no alternation: "recent" means newer than the list's other items; the
  draft's own reference ages set the scale. Check: median age of written works vs the draft's others.
