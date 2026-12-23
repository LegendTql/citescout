# How top systems papers place citations: synthesis of eight analyses

**Sources.** 8 memos (G1-G8), 39 papers, 3,132 labelled intro/background sentences
(`label_stats.txt`); section statistics over 82 papers, quoted from the 56 HTML papers unless marked
PDF (`section_stats.txt`). **k/8** = memos that state or clearly support a rule. † = my count from
the label files (`n` = works in the sentence). Quotes are verbatim from the memos (memo, paper, id).

- Introduction: 387 of 1,956 labelled sentences cited (20%), 1,156 works†. HTML set: 552/2,428
  (23%), 3.06 works per cited sentence; distinct works per introduction median 23 (range 8-57),
  against a median reference list of 64.5.
- Intro works by reason†: EXAMPLES 590 (51%), EVIDENCE 261 (23%), ORIGIN 135 (12%), POINTER 64, USE
  62, CONTRAST 23, NUMBER 21. By role†: PRIOR 258 (22%), WORLD 256 (22%), FIELD 241 (21%), TECH 138
  (12%), own roles (OWN_IDEA/CLAIM/OBS, DEF) 145 (13%), PROBLEM 66, VERDICT 37.
- Uncited, all 3,132: OWN 1,558, COMMON 468, COVERED 223, FORWARD 98, GENERIC 98, MISSING 67, HEDGED
  16. Only 68 uncited sentences are marked "a careful author would cite". The authors seldom leave
  gaps; what sets the counts is which sentences are cited and how many works each one gets.

| section (HTML) | sentences cited | works per cited sentence | cited sentences with 5+ works |
|---|---|---|---|
| abstract | 2/407 (0%) | 2.5 | 0 |
| introduction | 552/2,428 (23%) | 3.06 | 111 |
| background | 462/2,365 (20%) | 2.45 | 61 |
| design | 689/9,052 (8%) | 1.84 | 34 |
| implementation | 100/1,025 (10%) | 1.65 | 5 |
| evaluation | 458/5,708 (8%) | 1.77 | 25 |
| discussion | 65/444 (15%) | 2.08 | 4 |
| related work | 500/1,165 (43%) | 3.15 | 94 |
| conclusion | 10/300 (3%; PDF 0/153) | 1.50 | 0 |
| captions / table cells / footnotes | 36/1,397 / 175/8,178 / 15/110 units | | in 19 / 19 / 8 of 56 papers |

---

## 1. Consolidated rules: a decision procedure for one sentence

### Step A: where the sentence stands
- **R1 Abstract: none.** 8/8. HTML 2/407, PDF 2/216 sentences (SyzMini's own repository, G5).
  "MegaScale abstract names Megatron-LM uncited, cited in I9.4" (G2).
- **R2 Conclusion: none, except rare future-work sentences.** 3/8 confirm (G1, G3, G8); G4 saw 2 of 5
  conclusions cite. 10/300 sentences. Coyote §10 "collective communication [He et al. (2024)] ...
  PyTorch [Paszke et al. (2019)]" (G4). A Discussion section behaves like the body (G4).
- **R3 Captions and table cells: rare, names only.** 6/8 saw a cited caption (G1, G3-G5, G7, G8; 10
  of 39 papers); G2, G6 none. Table cells: G4 (Jiagu's comparison table cites each row). Always a named
  work shown or used (dataset, baseline, technique, data source), never a claim (G5). "Figure 1: RLHF
  workflow [4] ..." (G5, 2409); "Specifications [35] of Mobile-side Heterogeneous SoC" (G1, 2501).
- **R4 Footnotes: cited when they state an outside claim or name an outside work;** own
  clarifications and the artifact URL are not. 5/8 saw cited footnotes (G1-G4, G6); G6-G8 note
  uncited own ones; none contradicts. 15/110 (14%). Beaver footnote 6 "SLB stacks that are heavily
  optimized for minimal processing latency and jittering [15, 18, 22, 63]" (G6).
- **R5 Never cited:** roadmap (0/77 labels), contribution bullets, research questions, threat models
  (G7: 0/12), illustrative examples (8/118 cited), pseudo-code. 8/8. **Run-in
  topic labels** ("Data parallelism.", "Threat model.") stay bare; the first body sentence carries
  the citation: 6/8 (G2: 1 of 14 labels cited; G6: 0 of 14; G3, G5, G7, G8). A label that is one
  work's name is cited only when no body sentence cites it (G3 "PagedAttention [22].").

### Step B: the paper's own content
- **R6 The sentence as a whole gets nothing** when it states design, implementation, results, own
  measurements (also of other systems, with numbers), own observations, challenges of the own
  approach, goals, own definitions, claims to be first, contributions, conclusions from own results.
  8/8. Cited: OWN_IDEA 49/648, OWN_CLAIM 26/294, OWN_OBS 11/177, DEF 5/93; the 91 cited ones are USE 43,
  ORIGIN 19, CONTRAST 13, EVIDENCE 8, POINTER 5, EXAMPLES 3†, i.e. outside items inside (R7-R9). "the GPU achieves approximately 1 TFLOPS in
  practice" (G1, 2501 I3.2); "To our best knowledge, this work is the first ..." (G5, 2505 I8.1).
- **R7 Outside items inside an own sentence are cited at their name:** base system, tool, library,
  model, dataset, benchmark, baseline, borrowed technique or term. 8/8. "We present a path-aware
  modification to the CUBIC congestion-control algorithm [27], which we call PACUBIC" (G4, Sidekick
  I3.17); "we build Compass on Oblivious RAM [90], specifically Ring ORAM [101]" (G3, P5 I4.17).
- **R8 An outside claim or fact inside an own sentence also gets a slot** (an observation about
  others' practice, hardware or a language; a standard's requirement; a prior finding an own result
  agrees with). 7/8 (not G5); 8 EVIDENCE own sentences†. Decide by what is observed, not by the "we"
  (G3). "Our observation is that ... the LLM generates only one single token as output for each
  incoming request[43, 39, 25, 30, 24]" (G3, P3 I4.1); "reordering samples does not affect model
  accuracy [10]" (G1, 2403 I12.3).
- **R9 Precedent phrases** ("following / like / inspired by / consistent with / similar to prior
  work", "as suggested by previous research") **cite exactly the works followed, 1-4**, never search
  results; unknown ones go to the author. 8/8. "Like prior work [107,115], we provide an
  indistinguishability-based security definition" (G3, P5); "Following previous literature [9, 30,
  35, 12], we use perplexity on WikiText" (G2, DecDEC).
- **R10 An unnamed artifact the paper uses** cites the one work used (named later in the paper). 1/8
  (G7, 3 of 5 papers). "We implement InfiniGen on a modern offloading-based inference system [57]"
  (G7, InfiniGen I6.1).
- **R11 Verdicts** on works already cited: uncited. 8/8; 29/183 VERDICT sentences cited. Exceptions:
  (a) the verdict introduces its works, typically in a concessive clause: slot at the prior-work noun
  phrase, not on the verdict, 7/8 (not G2; 14 of 29 cited verdicts are EXAMPLES†); (b) the verdict
  repeats a third party's finding, 4/8 (G2, G3, G5, G7). (a) "Although prior predictor-based
  schedulers have made great progress [22, 48–50, 68, 73, 81], they fall short" (G4, Jiagu I3.10); (b)
  "CRIU ... incurs high overhead of (de)serializing snapshot of a process [4, 60]" (G7, REWIND B9.22).

### Step C: outside content that triggers a slot
- **R12 Named outside thing** (system, tool, library, model, dataset, benchmark, product, standard,
  protocol, named incident, borrowed term or metric): at the name, at first mention (Step G);
  "Surname et al. [n]" and a described study ("A recent study [x] showed") get 1. 8/8. "the infamous
  OpenSSL Heartbleed vulnerability [39]" (G2, Omniglot I2.5); "Varuna [8] periodically saves model
  states" (G1, 2403 I4.2).
- **R13 Unnamed prior-work phrase** introducing works not yet cited ("prior studies", "existing
  frameworks", "another line of work"): right after the phrase. 8/8. PRIOR cited 75/96 intro (78%),
  80/103 background; median 2 works, 20 of 155 above 5†. The works are the ones the phrase stands for,
  normally those the paper discusses elsewhere: 6/8 explicit (G1, G4-G8). "Prior studies [23, 17, 18]
  have proposed inference engines" (G1, 2501 I2.1); "Another line of work [27, 28, 109] assumes ..."
  (G3, P5 I2.8).
- **R14 FIELD sentence** (subject a technology or application class; verb states adoption, traction,
  emergence, effectiveness, deployment): cited. 8/8. 45/75 intro FIELD sentences cited (60%), 5.4
  works each, the most of any role; 21% of intro works†; the first intro sentence is cited in 17 of 39
  papers†; intro paragraph 1 has 56% of sentences cited. The works are **instances** that embody the
  trend (flagship systems, models, products, deployments), not sources that state it: 6/8 (G2, G3,
  G5-G8); cited FIELD sentences are EXAMPLES 33, EVIDENCE 13†. G1 and G4 saw 1-3 surveys for list-less
  trend sentences. "Near- and in-storage computing is getting traction for its advantage in
  performance, energy efficiency, and scalability [42, 71, 72, 76, 77]." (G5, pdf66664 I1.1: five
  systems, none whose abstract says "traction"); "FPGAs have become ubiquitous in data centers [3
  surveys]" (G4, Coyote I1.3). **Not cited:** a bare value judgement or necessity, 6/8 (G2-G6, G8):
  "The rise of LLMs marks a revolutionary leap in generative AI." (G5, 2409 I1.1).
- **R15 A list of applications, domains, technologies, products, deployments or consequences** in a
  context sentence: one bracket per item, 1-3 works each (4-14 per sentence). 8/8. Exception: names
  that only illustrate one claim share one bracket for the claim, 4/8 (G2, G4, G6, G7). "crashes [6,
  16, 29], privilege escalation [2, 31] and arbitrary code execution [25, 48]" (G5, pdf237874 I3.1);
  exception "TCP PEPs have hindered ... ECN++, tcpcrypt, TCP extended options, and multipath TCP [30,
  46, 56]" (G4, Sidekick I2.6).
- **R16 WORLD claim** (deployment, practice, workload, hardware, cost, incident), specific, checkable,
  not measured by the authors: 1-3 sources at the end of its clause. 8/8. 86/157 intro (55%), 47/104
  background (45%); median 2 works; 22% of intro works†. **Practice claims** ("class + typically /
  usually / commonly + verb", "developers have found X") get the instances, often 5-8: 4/8 (G1, G3,
  G6, G7). Generalities and facts about the authors' own deployment: uncited (8/8). "Roughly 20–40% of
  Internet paths cross at least one TCP PEP [21, 30]" (G4, Sidekick I2.3); "serverless platforms
  typically reuse these containers [6,18,19,33,37,53,58]" (G7, REWIND I2.12).
- **R17 PROBLEM:** cited only when presented as known in the field and shown by outside evidence;
  challenges of the own approach are not. 8/8; 23/159 intro sentences. "building crash-consistent
  file systems is challenging [40, 17]" (G3, P2 I1.2); uncited "One key technical challenge with this
  approach is..." (G4, Sidekick I3.4).
- **R18 Number not from the paper:** its one source right after it; a number about a named system
  rides on that system's citation (3/8: G1, G3, G7); own and derived numbers never. 8/8. Sources are
  often product pages, model reports, news (6/8). "BilbyFS [12] required 13k lines of proof" (G3, P2
  B4.5); "1008 ports at $100 per port [70]" (G3, P4, a product page).
- **R19 TECH (how an existing technique works):** cite at the sentence that first names it, usually
  the first of its paragraph; later explaining sentences get nothing unless one adds an element or
  claim with its own source. 8/8. TECH cited 52/282 intro, 49/397 background; uncited TECH is COMMON
  343, COVERED 133†. "TLA+ [47, 45] is a formal modeling language ...", then B2.1-B2.10 uncited (G3,
  P1 B1.1); "model alignment using the PPO algorithm [21]", then eight uncited (G5, 2409 B2.1).

### Step D: suppressors (outside content that still gets no slot)
- **R20 FORWARD:** a general or umbrella sentence whose instances or evidence follow in the next 1-3
  sentences ("For example", "First", a cited name, "Evaluations [x] show"). 8/8; 98 labels. "many
  efforts have been devoted to train large models ..." → "For example, GPT-3 [4] ..." (G2, MegaScale
  I2.3/I2.4); "As new memory devices emerge, the performance gap ... narrows." → "Evaluations on ...
  [56] and ... [50] reveal..." (G4, Nomad I2.4/I2.5).
- **R21 COVERED:** a sentence that keeps describing a work cited earlier in the paragraph, with or
  without a pointer word. 8/8; 223 labels. "Specifically, XRP proposed placing compute ..." (G5,
  pdf66664 I2.11); MegaScale B2.6-B2.8 after "Zero Redundancy Optimizer (ZeRO) [11]" (G2).
- **R22 Back-pointer or comparison object:** a prior-work phrase recapping works cited earlier in the
  section (intro: earlier in the intro), or the object of "unlike / compared to / in contrast to" in
  an own claim or result: no slot, no search. 7/8 (G4 notes "Unlike hardware-assisted approaches [37,
  24, 42]"). "To address the performance and scalability limitations of existing approaches" (G1,
  2403 I6.1); "Compared to state-of-the-art solutions, RLHFuse improves the throughput up to 3.7×."
  (G5, 2409 I8.3). A back-pointer that picks a subset or adds a property re-cites the subset (G3, G6).
- **R23 COMMON:** course-level mechanisms and facts of the field (prefill/decode, KV cache, DP/TP/PP,
  fork/CoW, SVD, Rust ownership, SEV-SNP internals, ring allreduce): no slot for the explanation, at
  most one citation at the term's first mention. 8/8; 468 labels (15% of all). The line varies (G2:
  Tenplex cites DP/TP/PP at the term; G7: DistServe cites the KV cache). "the well-known copy-on-write
  (CoW) technique" uncited (G7, REWIND §3.2.1); DRust's 15-sentence ownership background: 0 citations
  (G8).
- **R24 Household names:** general-purpose languages, OSes and versions, ubiquitous protocols and
  buses, cloud providers in passing, everyday tools, testbed hardware. No slot unless the paper builds
  on it, measures it, or the claim is about it; unfamiliar platforms and prototype parts get vendor
  pages. 8/8 (testbed CPUs and OS versions never; a GPU product page in 2 papers, G3, G7). "the Linux
  kernel [34]" cited where REWIND builds on it
  (G7, REWIND I4.1); "Kubernetes goes uncited in the Jiagu intro (I4.21) but is cited in its
  evaluation ([1, 5])" (G4).
- **R25 GENERIC and HEDGED** (vague framing, speculation): no slot. 6/8; 98 and 16 labels.

### Step E: placement (8/8 for each)
- **R26** At the name, one bracket per name, before an appositive, after an acronym's expansion:
  "srsRAN [73], an open-source software implementation ..." (G6); "Transparent page placement (TPP)
  [44]" (G4).
- **R27** Right after a category or prior-work noun phrase, before the verb: "Modern LLMs [37, 51]
  predict ..." (G7, DistServe B3.1).
- **R28** At the end of the borrowed clause when the rest is the authors' own: "Due to their high
  cost [Hobbhahn and Besiroglu (2022)], organizations must..." (G2, Tenplex I3.1); "abandon isolation
  [OSv Contributors (2016)], which raises security concerns" (G6, µFork I4.4).
- **R29** At the sentence end when the whole sentence is the claim (185 of 604 cited labels†). **R30**
  One bracket per point, never shared by different items; a name and a claim get two brackets: "GPT-3
  [12] ... costs $4.6 million ... [37]" (G1, 2403 I1.3).

### Step F: which works, how many
| spot | kind of work | how many | k/8 |
|---|---|---|---|
| named system, tool, model, dataset | its paper; repo, product or doc page if none | 1 (2: paper+repo, conf.+journal) | 8/8 (2: 4/8) |
| named algorithm, protocol | origin paper or RFC | 1 | 8/8 |
| broad concept or term | textbook, monograph, survey, or a well-known system using it | 1 | 6/8 |
| FIELD trend, adoption | instances; surveys when there is no list | 3-7, median 4; 19 of 53 >5† | 6/8 / 2/8 |
| list item in a context sentence | landmark or recent works of that item | 1-3 per item | 8/8 |
| WORLD claim | measurement study, operator paper, vendor/doc page, blog, news | 1-3, median 2 | 8/8 |
| practice / "many have found" | systems that do it, reports of it | 4-8 | 4/8 |
| number | the document that states it | 1-2 | 8/8 |
| unnamed prior-work group | the works it stands for, from the paper's own pool | 2-4 in intro/background | 8/8 |
| category in a RW topic sentence | the whole set discussed | 5-12, up to 30 | 8/8 |
| precedent ("following ...") | the works followed | 1-4 | 8/8 |
| claim (EVIDENCE) | works that state or show it | 1-3, median 2; 25 of 158 >3† | 8/8 |
| pointer ("we refer readers to") | the system's own papers; original paper + textbook | 1-8 | 4/8 |

Recency follows role and wording, not alternation: classics for origins and "seminal / since the
1980s"; the newest closest works (2024 preprints, workshop papers, repos) for systems and "recent".
7/8; nobody saw alternation (G1, G4 say so). Non-paper sources are normal (8/8): references are venue
papers 48%, other 20%, web/doc/blog 16%, arXiv 12%, repos 5%; 63 of 158 EVIDENCE labels name a
non-paper source (keyword count†).

### Step G: repeats
- **R31** Same paragraph, plain mention or continuation: not again. 8/8. 398 of 6,795 citations (6%)
  repeat a work in the same paragraph.
- **R32** Same paragraph, a new claim, term or fact from the same work: again. 8/8 (G4: style varies
  for a name opening a new sentence). CAPA [33] in I3.4 ("Following [33]") and I3.8 ("Going well
  beyond [33]") (G2).
- **R33** New section (G4: also subsection): again at first mention, for names the section uses,
  describes or compares. 8/8. 1,715 citations (25%) repeat a work from an earlier section, 940 (14%)
  one from another paragraph of the same section. "Jiagu Gsight [81]: intro, §2.2, §4, §6, §7" (G4).
- **R34** Group then each: a work first hidden in a group bracket is cited again where it is named.
  5/8 (G1, G3, G4, G7, G8; G5 1 counter-case). "Recent frameworks [6, 8, 47]", then "Torch-Elastic [6]
  focuses ...", "Bamboo [47] keeps ..." (G1, 2403 B4.1-B4.6).
- **R35** Not again: names as result labels, in results prose after the setup paragraph, in
  contribution bullets, roadmaps and own-design sentences; the core technology a background section
  explains when the intro cited it. 8/8 name some. "Parcae outperforms Bamboo and Varuna" (G1); "with
  CHERI and Unikraft" (G6, µFork I10.1).
- **R36** Categories of prior work are cited again per section (intro, background, related work),
  often with a partly different set: 8/8. Restated general claims and credited concepts often are not:
  4/8 (G3, G5, G7, G8). "P2 testing tools [59, 46, 37, 36, 41, 47] in I2.2 and again I4.5" (G3).

### Step H: per-section behaviour
- **R37 Introduction.** 8/8 share the arc context/trend → problem → existing approaches → limits →
  insight → design → results → contributions → roadmap. Sentences cited by paragraph (HTML): P1 56%,
  P2 41%, P3 35%, P4 24%, P5 17%, P6 19%, P7 10%, P8 7%, P10+ 8%. G3: 164 of 241 citation instances in
  the first third; G5: 70-95% of slots in the first 2-3 paragraphs.

  | paragraph | what is cited | works per cited sentence |
  |---|---|---|
  | context, trend | FIELD and WORLD sentences, every list item | 3-14 |
  | problem | WORLD/PROBLEM evidence, outside numbers | 1-5 |
  | existing approaches | each approach, each named system, group brackets | 1 per name, 2-16 per group |
  | limits | verdicts uncited; an example, number or third-party finding only | 0-2 |
  | insight, design | outside items only (technique, tool, base system, fact relied on) | 1-3 |
  | results | baselines, benchmarks, integration targets at their names | 1 per name |
  | contributions, roadmap | none | 0 |

  Why introductions cite many works (8/8): a few sentences carry many works. 23% of sentences are
  cited, with 3.06 works each; 111 of 552 cited intro sentences have 5+ works; EXAMPLES slots (lists,
  trends, groups) give 51% of intro works, own-content paragraphs 13%†.
- **R38 Background and motivation** (8/8): cite the technique at its first naming in a paragraph; the
  topic sentence placing a concept in its literature (history or family, 4-6 works); a term
  attributed to a literature; a specific attack, study or measurement; vendor artifacts named in an
  "e.g.". Explanations uncited. Pointer brackets for in-house or long-explained systems, 4/8 (G1, G2,
  G3, G6): "We refer readers looking for a deeper understanding of WAFL to prior work [12, 13, 15, 19,
  25, 26, 28, 29]" (G1, 66387 B1.2). Motivation studies cite the measured system, external traces,
  datasets, tools, metric definitions; never results, own traces, testbed (8/8; models mixed, G3,
  G7): "LLaMA-3-8B-Instruct model [16], quantized using the state-of-the-art method AWQ [35], with a
  text sample from the C4 dataset [47]" (G2, DecDEC §3.2).
- **R39 Design, implementation, evaluation** (8/8): borrowed techniques, base systems, tools,
  libraries, specs and manuals for exact semantics, precedents (R9), outside numbers and claims that
  justify a step, baselines at their first evaluation mention (setup paragraph or bullet list, with
  version or commit), models, datasets, benchmarks, traces. Never own results and parameters, testbed
  hardware, OS versions, later baseline mentions. 8-10% of sentences cited, 1.7-1.8 works each. "we
  adopt FlashAttention-2 [16]" (G2, MegaScale); "• vLLM [32]: ..." (G7).
- **R40 Related work** (8/8): bare label → topic sentence, uncited ("Searching over encrypted data has
  been a rich and fruitful line of work.", G3, P5) or a category bracket, often one per sub-category,
  5-12 works, up to 30 ("A number of research work [5, 8, 9, 11, 17, 18, 39, 45] has been devoted to
  ...", G5) → "Name [n] verb" per work, follow-ups uncited → uncited positioning. Intro works cited
  again. 43% of sentences cited, 3.15 works each; the usual home of >7 per bracket, >15 per sentence.
- **R41 Discussion, limitations:** like the body (trends, future-work tools, a stronger system
  conceded to). 4/8 (G1, G3, G4, G5); 15% of sentences. "As interactive theorem provers continue to
  advance [13, 75], along with AI-assisted verification [44]" (G3, P1).

### Where analysts disagree
| point | position A | position B |
|---|---|---|
| list-less trend sentence | instances (G2, G3, G5-G8) | 1-3 surveys or overviews (G1, G4) |
| prior-work group size in the intro | 2-4 (G1, G2, G5-G8) | every work the paper discusses, 4-16 (G3, G4) |
| intro results paragraph re-cites baselines | yes (G1; G3 when first named there; G8 2 of 3) | not if cited earlier in the intro (G4); none (G6) |
| a name again in another paragraph of a section | when example, contrast or new claim (G1, G2, G4-Coyote, G5-SODE) | once per section (G4-Nomad, G7, G8) |
| first mention in the intro's design summary | cite there (default) | defer to the section explaining it (G6, G8; 4 papers) |
| caps in introductions | exceeded by context categories (G1, G3, G6, G8) | hold (G2, G4, G5, G7) |
| where household names end | Kubernetes, PyTorch, Linux, KV cache cited by some authors only (G1, G4, G7, G8) | |

---

## 2. Where the current rules are wrong or missing

Ranked by effect on a normal paper, using the shares above (intro works: EXAMPLES 51%, EVIDENCE 23%;
FIELD 21%, WORLD 22%, PRIOR 22%; uncited labels: COMMON 468, COVERED 223, FORWARD 98).

### (a) Changes inside the owner's rules
Why introductions come out thin:
1. **Trend and adoption sentences go to `claim`** (a quote stating the trend, at most 3), so most get
   nothing; authors cite instances of the technology. 8/8 cite them (6/8 instances, 2/8 surveys).
   FIELD = 21% of intro works; paragraph 1 has 56% of sentences cited. The largest single cause. The
   owner's `category` reason (2-5 representative works) fits.
2. **"A general claim illustrated by a list ... gets one slot"** drops per-item brackets for
   applications, domains, consequences, deployments. 8/8 per item (4/8 keep one bracket when names
   only illustrate a claim). Lists are a large part of the EXAMPLES half of intro works.
3. **Practice and "many have found" claims go to `claim`;** authors give the instances. 4/8; 31 of 133
   cited WORLD sentences are EXAMPLES†.
4. **Outside claims inside own sentences, and verdict sentences that introduce their works,** get no
   slot under "only an outside name, technique or category". 7/8 and 7/8; 8 EVIDENCE own sentences, 14
   EXAMPLES verdicts†. The verdict clause stays uncited; only the noun phrase gets the slot.
5. **No reason for an unnamed used artifact** (would become a 2-5-work category or nothing). 1/8, 3
   papers.
6. **A number belonging to a named system** can ride on the name's citation. 3/8.

Why background and design come out over-cited:
7. **No common-knowledge test:** textbook exposition opens technique or claim slots. 8/8; COMMON 468;
   TECH cited in 15% of sentences; design and evaluation 8%.
8. **Continuations without a pointer word** (COVERED 223) and **umbrella sentences backed by the
   next sentences** (FORWARD 98) are exempt only in narrow forms ("these methods" → previous sentence;
   "introduction of a list"). 8/8 each.
9. **Back-pointers reach past the previous sentence;** comparison objects in own claims get a
   searched `prior_work` slot instead of nothing. 7/8. **Household names and testbed hardware** fall
   under `name`. 8/8.
10. **`prior_work` and precedents are not filled from the draft's own pool** (works the draft names
   or cites for the topic elsewhere), which is how "the named works it stands for" reads in these
   papers. 8/8 for precedents, 6/8 in general.
11. **Repeats:** results prose, contribution bullets, own-design mentions and a background's core
   technology are not re-cited; same paragraph only for a new claim; group members where named. 8/8;
   group-then-each 5/8.
12. **Topic run-in labels** ("Threat model.") are not "Name:" labels; the body carries the citation. 6/8.

### (b) Evidence against rules the owner set (neutral; the owner decides)
1. **Claim only with an abstract quote; fact only with a paper quote of the number.** 7/8 report
   sources with no abstract or with the evidence in the body: price and product pages, datasheets, news
   for incidents, vendor blogs, project wikis, model reports. 63 of 158 EVIDENCE labels note a
   non-paper source†; web/doc/blog 16% and repositories 5% of references. CLAUDE.md says "the judge's
   quote says what it claims" without naming the abstract; `current_rules.md` names it.
2. **Caps 3 / 5 / 7 / 15.** EVIDENCE >3 in 25 of 158; EXAMPLES >5 in 36 of 120 intro and 13 of 63
   background labels; >7 works in 26 of 387 cited intro sentences; >15 in 5 of 604†. Intros mostly fit
   (G2, G4, G5, G7 saw no slot above 7); 4/8 saw intro context sentences above 7 works (8 to 23); related-work topic
   sentences exceed the caps in all 8.
3. **Category members with at least 50 citations, most-cited first.** 7/8 contradict: the closest and
   newest works are chosen (2024 preprints, workshop papers, repositories, course pages).
4. **`prior_work` topped up by search, recent and high-impact alternating, up to 5.** No analyst saw
   alternation; 6/8 say the works come from the paper's own discussion; G4 sees the whole set (4-13).
5. **A category cited once per paper.** 8/8 see categories cited again per section, most in related
   work; 4/8 add that restated claims and credited concepts are not.
6. **Never in captions or table cells.** 6/8 saw cited captions (10 of 39 papers; 19 of 56 HTML papers,
   36 of 1,397 captions); table cells 175 of 8,178 in 19 papers. Always names (dataset, baseline,
   technique shown).
7. **Every "Name:" label cited.** When the first body sentence names and cites the item, authors leave
   the label bare (G2: 1 of 14 labels cited; G3 "YCSB on RocksDB."; G6 "Mininet Wi-Fi"). 3/8.
8. **Named technique → "the work that introduced it".** Broad concepts go to a textbook, monograph,
   survey or well-known user (serverless → Berkeley View, DP → Dwork & Roth, KV cache → vLLM). 6/8.
9. **Never in the conclusion.** G4 saw future-work citations; 10 of 300 sentences. Small.

---

## 3. Proposals for the tool

SA = sentence analysis, SEL = selection; examples are generic. Checks: whole-paper-test counts per
section and intro paragraph against the authors' citations and the figures above (intro P1-P3 56/41/35%,
3.06 works per cited sentence; background 20%, 2.45; design and evaluation 8%, 1.8).

- **P1 (SA) Trend and adoption → instances.** "If the subject is a technology or application class
  and the verb states adoption, growth, emergence, effectiveness or deployment, give the class term a
  category slot (3-5 well-known systems, models, products or deployments that are instances of it), not
  a claim." *Serverless platforms have become a popular way to run event-driven code.* → slot at
  "serverless platforms"; the judge asks "is this an instance of X?". A bare value judgement (*Reliable
  storage is of paramount importance.*) gets none. Check: intro P1-P2 FIELD sentences with a slot
  (authors 60%), works each (median 4).
- **P2 (SA) Per-item slots in context lists.** "Each listed application, domain, technology, product,
  deployment or consequence gets its own example slot (1-3 works)." *... used for fraud detection, route
  planning and drug discovery* → three slots. Names that only illustrate one claim (*middleboxes have
  blocked extensions such as A, B and C*) → one claim slot. Check: brackets per item in intro P1-P3.
- **P3 (SA) Practice claims → instances.** "'X typically / commonly does Y' and 'practitioners have
  found Z' cite the systems that do Y or reports of Z as examples, not as a claim." *Cloud databases
  commonly separate storage from compute.* → 2-5 systems built that way; judge: "does this work do Y?".
  Check: practice sentences written vs left for the author.
- **P4 (SA) Scan own sentences and verdicts.** "In an own sentence, a clause stating a fact about the
  world, others' practice, hardware or a standard gets a claim or fact slot. In a verdict, a prior-work
  noun phrase not yet cited in the paragraph gets a category slot at the phrase; the judgement gets
  nothing." *We observe that most NICs expose only a few queues per port* → claim slot; *Although many
  caching schemes have been proposed, they ignore write bursts* → slot after "caching schemes". Check:
  no bracket after a verdict clause.
- **P5 (SEL) Pool first.** Fill `prior_work`, precedents and used artifacts from works the draft names
  or cites for that topic elsewhere (related work, background, evaluation, `.bib`); search only for an
  opening group with an empty pool. "Following / like / inspired by prior work" and an unnamed used
  artifact (*We build on a widely used key-value store*) take only pool works, else go to the report.
  Back-pointers to works cited earlier in the section (intro: earlier in the intro) and comparison
  objects (*compared to existing schedulers*) get no slot. Check: written works that appear nowhere
  else in the draft (authors: almost none).
- **P6 (SA) Common-knowledge test.** "A sentence that explains a mechanism taught in a standard course
  of the paper's field, or states a textbook fact, gets no slot unless it names something not yet cited
  in this section; a technique is cited once, where its paragraph first names it." No slot: *A hash
  table maps each key to a bucket.*; *The scheduler preempts a thread when its time slice expires.*
  Check: slots after the first sentence of a background paragraph (authors about 0); background
  sentences cited (authors 20%).
- **P7 (SA) Paragraph look-behind and look-ahead.** "If the previous sentence cited W and this one keeps
  describing W (same subject, a pronoun, 'Specifically', no new claim), no slot. If one of the next
  three sentences cites instances or evidence of this sentence's general statement, no slot here."
  *Many tools detect races at runtime. For instance, ToolA [x] instruments ...* → none on the first.
  Check: slots in sentences right after a cited sentence about the same work.
- **P8 (SA) Household-name filter.** "No name slot for general-purpose languages, operating systems and
  versions, ubiquitous protocols and buses, cloud providers in passing, everyday command-line tools, or
  testbed CPUs, GPUs, NICs and instances, unless the paper builds on it, measures it, or the claim is
  about it; unfamiliar platforms and prototype parts get the vendor page." *Our testbed has two 32-core
  servers with 100 Gb/s NICs running Linux* → none. Check: slots at hardware or OS names in setup
  paragraphs (authors: almost none).
- **P9 (SEL) Repeat bookkeeping.** Track names per paragraph and section: again at first mention in a
  section that uses, describes or compares it; in the same paragraph only for a new claim; when first
  named after a group bracket; never in results prose after the setup paragraph, contribution bullets,
  roadmaps, or for the core technology the section explains. Check: written repeats in the same
  paragraph / section / later section (authors 6% / 14% / 25%).
- **P10 (SA) Small fixes.** A number about a named system rides on the name slot (*SystemX serves 2M
  requests per second* → SystemX's paper, number in its quote). Topic labels (*Threat model.*) get
  nothing. A described unnamed technique (*an advanced variant of batching that ...*) gets its origin,
  like `study`.
- **Options for the owner** (each changes a rule in 2(b)): accept quotes from a paper's body and from
  official pages (vendor, documentation, operator blog) for WORLD claims and numbers, else list them
  with the candidate source; up to 7 instances for practice claims and context categories in the first
  intro paragraphs and related-work topic sentences; the 50-citation floor only as a tie-breaker when
  the category is the paper's own problem area; a category again at its first appearance per section;
  caption citations for the dataset, baseline or technique shown. Check each with the same counts plus
  wrongly written works per section, before and after.
