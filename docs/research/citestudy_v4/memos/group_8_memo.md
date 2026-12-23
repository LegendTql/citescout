# Group 8 memo: Task BODY (design, implementation, evaluation, discussion)

Papers (each read whole):

- **Hummingbird** (2308.09959, SIGCOMM 2025): inter-domain bandwidth reservations. Numbered by author-year.
- **SCR** (2309.14647, NSDI 2025): multi-core packet processing. Numeric brackets.
- **METIS** (2412.10543, SOSP 2025): RAG configuration adaptation. Numeric brackets.
- **LithOS** (2504.15465, SOSP 2025): GPU OS. Author-year. Its Section 3 (characterization) is not in the pack.

## Counts

- Body sentences (D/M/E/X, captions and footnotes included): 1,481. Sentences with a bracket: 104 (7.0%).
  Hummingbird 29 of 443, SCR 27 of 318, METIS 36 of 359, LithOS 12 of 361.
- Labels: 234 (104 cited, plus 130 uncited that name an outside thing or state an unmeasured fact).
  Per paper: 65, 59, 63, 47.
- Works in the 104 cited sentences: 186 (Hummingbird 43, SCR 48, METIS 75, LithOS 20).
- `why` for the 104 cited: USE 32, EVIDENCE 18, NUMBER 12, ORIGIN 11, PRECEDENT 8, EXAMPLES 8,
  CONTRAST 6, BASELINE 5, POINTER 4.
- `why` for the 130 uncited: REPEAT 45, HOUSEHOLD 24, COMMON 22, COVERED 15, MISSING 12, FORWARD 8,
  OWN 3, GENERIC 1.
- Works per cited sentence: 1 in 58, 2 in 25, 3 in 15, 4 in 2, 5 in 1, 6 in 2, 8 in 1. Mean works by
  `why`: EXAMPLES 3.75, PRECEDENT 2.0, CONTRAST 2.0, EVIDENCE 1.9, BASELINE 1.8, ORIGIN 1.7, USE 1.5,
  NUMBER 1.25, POINTER 1.0. Every sentence with more than 3 works holds more than one bracket
  (one per name or list item), except EVIDENCE D85.2 (4 works, one bracket).
- By section: D 57 cited of 119 labeled, M 8 of 13, E 36 of 99, X 3 of 3.

## 1. What is cited in these sections, and what is never cited

**Cited** (counts are sentences):

- **Artifacts the paper uses (USE, 32).** Datasets and traces: always cited, 9 of 9 distinct
  datasets/traces (METIS's 4 datasets, SCR's 3 traces, LithOS's Azure trace and MLPerf). Libraries,
  engines and platforms the implementation is built on: vLLM, FAISS, LangChain, Cohere, OpenAI API,
  HF Transformers, PyTorch (METIS M1.1-M3.1); Sui and DPDK (Hummingbird E2.2, E16.1); Tofino,
  NetFPGA-PLUS, RSS, symmetric RSS, Intel PCM (SCR); Triton (LithOS E3.2). Also models (LithOS E3.4,
  6 brackets), algorithms (First Fit, Hummingbird E3.3) and a methodology ("MLFFR [5]", SCR E5.2).
- **Facts that a design argument rests on (EVIDENCE 18, NUMBER 12).** "Dispatch often dominates
  the per-packet CPU work [47]." (SCR D6.4); "the host interconnect ... is lossless by design [31, 56]"
  (SCR D41.2); "(a common link size in the current Internet [PeeringDB (2023)])"
  (Hummingbird D88.1).
- **Named techniques that are borrowed or invoked and are not textbook knowledge (ORIGIN 11).**
  "aggregate MAC [Katz and Lindell (2008)]" (D73.5); "Vickrey-Clarke-Groves (VCG) auctions
  [Vickrey (1961), Clarke (1971), Groves (1973)]" (D117.3); "eclipse [Heilman 2015, Wüst 2016]"
  (D101.3); "PFC [6]" (SCR D41.3); "the lost-in-the-middle problem [51]" (METIS D9.3).
- **Methods followed (PRECEDENT 8)**, e.g. "adapted from the algorithm presented by Wyss et al. [x]"
  (Hummingbird D91.2), "We implement standard configurations to benchmark high-speed packet
  processing [47]" (SCR E4.10).
- **Category examples (EXAMPLES 8)**, mostly in design asides and the discussion: SCR D21.3 (3
  brackets, 8 instances), METIS D69.2 (2/2/1 per list item), D70.1 "LLM routing [64, 32, 13, 61]",
  METIS X2.1-X4.1 (3 each).
- **A specific prior work the design departs from (CONTRAST 6)**: "in contrast to systems like
  Colibri [x]" (D83.2); "Recent work explored the design of ring buffers ... [50]" (SCR D37.1);
  "unlike prior CUDA API interposition systems [Yu et al. (2020)]" (LithOS M2.9).
- **Documentation pointers (POINTER 4)**: Tofino registers doc, a kernel patch, the BPF helper man
  page, the CUDA occupancy API page.

**Never cited** (0 brackets in 4 of 4 papers):

- Testbed hardware: 0 of 11 hardware sentences (Xeon CPUs in 4 papers, A100, A40, ConnectX-5,
  Alveo U250, Spirent SPT-N4U, Ethernet links).
- OS, languages, toolchains, version lists: Ubuntu, Linux, Rust, Python, Golang, Verilog, CUDA and
  its calls, cuDNN, TensorRT, ONNX Runtime, JAX, TensorFlow (no bracket on any of them, about
  12 sentences). LithOS E1.4 lists 8
  software versions bare, including PyTorch and Triton.
- Textbook techniques: token bucket, ring buffer, replicated state machine, Amdahl's law, Taylor
  approximation, PRF/MAC, BFT, Sybil attack, cuckoo hashing, priority inversion, binary search,
  Poisson arrivals (13 labeled sentences, 0 cited).
- Metric definitions: F1 (METIS D13.2), IPC and L2 hit ratio (SCR E14.3), goodput, P99. What is
  cited is a metric's *adoption* ("This metric is widely used in prior works [75, 78, 10]", METIS
  D13.3) or a benchmarking *methodology* (MLFFR from RFC 2544).
- The paper's own analysis. Hummingbird's security analysis (§5, 125 sentences) has 4 brackets,
  all for outside concepts or facts (eclipse, VCG, SCIERA measurements, Helia/Colibri). Results
  paragraphs cite only outside reference numbers (Hummingbird E9.3 payment fees, E12.1 card
  authorization time), never the tools or baselines they name.

Rule: in the body, a bracket marks a thing taken from outside *at that spot*: an artifact used, a
fact the argument needs, a non-textbook technique, a method followed. Infrastructure and textbook
knowledge stay bare. Density varies a lot: LithOS cites 12 sentences, none for its own mechanisms
(MPS, MIG and DVFS mentions are all bare). Hummingbird cites heavily for numbers. METIS cites most
for datasets, tools and examples.

## 2. Baselines

- **Where:** in the setup's baseline paragraph or list, one bracket per baseline at its name:
  "TGS [Wu et al. (2023)], ... REEF [Han et al. (2022)], ... Orion [Strati et al. (2024)]" (LithOS
  E2.3); "Parrot*: We implement Parrot's [48] configuration-based batching" (METIS E23.1);
  "AdaptiveRAG's [35]" (E24.1); "eBPF spinlocks [10] ... sharding using RSS++ [34, 59]" (SCR E8.2).
  3 of 3 papers with research baselines cite them there, even when intro and related work already
  cited them (LithOS 3 of 3, METIS 2 of 2).
- **Not re-cited in the list when the setup or implementation already cited them (3 cases):**
  "vLLM:" label bare (cited at M1.1); "classic RSS" bare in E8.2 (cited at E4.12, two paragraphs
  earlier); LithOS's NVIDIA baselines "Time slicing, MPS, stream Priority, and MIG" (E2.2) bare (doc
  pages cited in intro and related work). Hummingbird's only baseline (a SCION-only data plane, E15.4)
  is bare.
- **Results text: never.** About 35 results sentences name a baseline, with 0 brackets (for example
  SCR E13.2-E13.8, METIS E25-E34, LithOS E14-E26).
- **Mechanism descriptions of a baseline in the evaluation** are bare (4 of 4: SCR E8.3 RSS++,
  LithOS E14.5 MPS, E19.3 TGS, E26.5 REEF). They count as covered by the setup bracket.
- **Captions:** 1 of 132 caption lines cites a baseline: "sharding with RSS++ [34]" (SCR E28.1).
  The other captions that name baselines are bare.
- **How often again:** a research baseline gets about 3 brackets per paper (intro, related work,
  setup list), and none after the setup.

## 3. Household names and hardware: where is the line?

- **Bare:** the machine the experiments ran on (11 of 11), OS, languages, compilers, CUDA and its
  APIs ("cuLaunchKernel", "CUDA events"), protocols (Ethernet, PCIe, IPv6, BGP, TCP, NTP, PTP,
  GNSS), AES-128, and the cloud provider ("1x A100 (SXM4) Lambda Labs GPU instance", E1.2).
- **Cited with a vendor page or doc:** hardware and platform features that the design depends on,
  or that support a capability claim. Tofino [23], NetFPGA-PLUS [12], RSS [4], Flow Director [7],
  DDIO [22], AES-NI [Gueron (2010)] (used for the MAC), ConnectX-6 DX datasheet ("support
  high-resolution hardware timestamping [26, 13]", SCR D51.5), the Blackwell whitepaper (a
  frequency-switching trend, LithOS D21.7).
- **Frameworks:** PyTorch is cited in METIS ("we use PyTorch's [5] library modules ... to implement
  the best-fit scheduling", M3.1) and bare in LithOS ("frameworks and libraries like PyTorch,
  TensorFlow, JAX, TensorRT", M2.6, and the E1.4 version list). Rule: cite a framework where the
  implementation *uses* it as a building block. Leave it bare where it is listed as supported or
  compatible, or in a version list. DPDK follows the same rule: cited as the implementation basis
  (Hummingbird E16.1) and bare as the traffic generator's library (SCR E4.6).
- **Models: split (1 of 2 papers).** LithOS cites each of its 6 inference models at its name, with
  the origin paper (E3.4), but leaves 2 training models bare (MobileNetV2, VGG-19; E3.6, E26.2).
  METIS cites no model (Mistral-7B, Llama-3.1-70B, GPT-4o, about 10 mentions). A careful author
  cites models at setup.
- **NVIDIA mechanisms (MPS, MIG, time slicing):** cited with doc pages in intro and related work,
  then bare in more than 8 body mentions, including "we build on top of MPS" (LithOS M1.3, a USE).
- Kubernetes is not mentioned in my papers. Cloud instance types are bare (1 case).

## 4. Borrowed techniques and precedents

- **Non-textbook techniques:** cited once, at their first use in the body (aggregate MAC D73.5,
  First Fit E3.3, symmetric RSS E9.9, MLFFR E5.2, PFC D41.3, eclipse D101.3, VCG D117.3). None is
  repeated in the same section: the follow-up sentences D85.3 and D117.4 (properties of the
  technique) are bare.
- **Re-cited when used again in a later section:** "online interval coloring ... [4 works]"
  (D85.2), then "online First Fit algorithm [2 of those 4]" (implementation E3.3). "lost-in-the-middle
  [51]" (METIS §2), then "[51, 29]" (§3).
- **Named precedent: 1 work.** "adapted from the algorithm presented by Wyss et al. [Wyss et al.
  (2022)]" (D91.2), repeated in the algorithm caption ("a slight adaptation of the algorithm
  presented in Appendix E of Wyss et al. [x]", D97.4). Also "graceful termination for common errors
  [Liu et al. (2024)]" (LithOS M3.4) and "standard configurations ... [47]" (SCR E4.10).
- **Unnamed precedent ("prior works", "other papers", "recent work"): 3 works each time** (3 of 3):
  "widely used in prior works [75, 78, 10]" (METIS D13.3), "similar to other RAG serving papers
  [48, 82, 76]" (E18.2), "Inspired by recent work in use of model confidence [90, 25, 20]" (D94.3).
  They come from the paper's own pool: [48, 82, 76] is the intro's scheduling group, used 3 times
  (D18.1, D37.4 with 2 of the 3, E18.2).
- **Bare:** textbook techniques at every use (13 sentences), and ML-serving techniques that METIS
  treats as features of vLLM (continuous batching D82.1, chunked prefill D84.1, AWQ quantization
  E6.6). I labeled those 3 MISSING.

## 5. Numbers and facts

- **Numbers that set a design parameter get a source** (Hummingbird does this every time, 7
  numbers): 100 Gbps "a common link size" [PeeringDB]; 100 kbps for VoIP and 4 Mbps for 1080p video
  [Zoom support] (D88.1, D89.1); about 50 ms "given current trends in router buffers" [APNIC blog]
  (D93.1); VoIP packets every 20 ms [Cisco] (D93.3); R=3 [Kierstead] (D87.1); NTP accuracy about
  10 ms [Wikipedia] (D16.3).
- **Source kind:** of 12 NUMBER sentences, 7 cite web or documentation pages (Wikipedia, PeeringDB,
  Zoom twice, Cisco, Forbes, Stripe, AWS and NVIDIA blogs) and 5 cite papers or tech reports (Sui
  report, SCIERA measurements, a theory paper, METIS D4.1 and D57.3).
- **Outside comparison points inside results are cited:** "Paypal or Square ... 0.49 and 0.30 USD,
  respectively [Leonard and Cassie (2023)]" (E9.3); "credit-card payments ('a few seconds' [Stripe
  (2023)])" (E12.1).
- **Unsourced (left for the author):** vendor specs of the testbed (A100 "108 SMs with 40 GB",
  Alveo LUT counts), platform prices (Sui gas prices, E7.4-E7.6), the authors' own estimates (METIS
  D37.3 "~100x"), and two LithOS hardware facts (D21.6 "≈50ms" frequency switching, D10.7 "SLO ...
  low tens of milliseconds"). I labeled those two MISSING.
- **Placement:** the bracket comes right after the clause holding the number, often inside its
  parentheses: "(~100-1000x) [45]", "(sufficient for VoIP [Support (2023)])".
- 2 facts are sourced by a URL footnote instead of a bracket (Hummingbird D13.1 SCION ISPs, E10.1
  etherscan fee).

## 6. Captions, tables and footnotes

- **Captions:** 2 of 132 caption lines cite (1.5%). One is an algorithm caption repeating its
  precedent (D97.4). The other is a figure caption naming a baseline (SCR E28.1). Tool and platform
  names in captions are bare (Intel PCM E29.1, NetFPGA-PLUS E35.1, Tofino E36.1, SCION E19.3).
- **Tables:** cell contents are not in the packs.
- **Footnotes:** 8 body footnotes. 2 have a bracket, each for an outside number (D87.1 "R=3
  [Kierstead et al. (1981)]"; METIS D68.1 "retrieve 2-3x more chunks ... [24, 60]"). 2 give a URL
  as the source. 4 are the paper's own content. Footnotes are cited like body text when they carry
  an outside fact.

## Further patterns the engine should know

- **Re-citing across sections.** I counted the first mention, in a new section, of a work already
  cited earlier: 21 of 35 are re-cited (60%) and 14 are bare. Re-cited ones are uses, setups,
  contrasts and borrowings: Sui E1.5/E2.2, Colibri and Helia in §4 and §5, the METIS tools in §7
  after §6, Musique, AdaptiveRAG. Bare ones are passing mentions and NVIDIA built-ins: SCION E15.2,
  Tofino E21.1, vLLM E22.1, MIG/MPS (4), DLRM E3.6, Bert D67.4.
- **Within a section, an already-cited work is mostly not re-cited.** Exceptions are new
  subsections that re-introduce a platform: SCR D26.1, then D31.1 a few paragraphs later; SCION
  D33.1 and D73.5 in §4.
- **The first cite goes where the thing is used, not where the reader first meets it (3 cases):**
  QMSUM bare in D35.1 ("see §7.1") and cited at E12.1; vLLM bare in D82.1 and cited at M1.1; Llama
  bare in LithOS D16.4 and cited at E3.4. One counter-case: DLRM is cited at its first mention
  (D10.5) and not at the setup (E3.6).
- **"Name:" labels:** bare in SCR ("Tofino.", "NetFPGA.", D33.1 and D38.1, cited just before).
  Cited in METIS when the label carries the dataset's evaluation bracket ("Squad [71]:", E9.1).
  "vLLM:" (E22.1) is bare. For "Agentic RAG:" (X2.1) the bracket follows "New research directions
  in RAG", not the label.
- **Duplicated text duplicates brackets:** METIS bullet and list-item copies (E15.1/E16.1,
  E18.2/E19.2).
- **Claims before a cited sentence stay bare (FORWARD, 8):** "Despite the growth of model context
  length, using RAG ... is still significantly cheaper" (METIS D1.2), with the bracket two sentences
  later (D1.4). "In CPU-bound packet processing, smaller packets typically require the same
  computation" (SCR D5.3), with the bracket in D5.4.

## Part C: my papers against the tool's current rules (revision 1)

### Rules my papers contradict, or cases the rules miss

- **Captions: "only the name of an outside system, model, dataset or technique shown gets one,
  at its first appearance in that figure or table".** My papers cite 2 of 132 caption lines. Of 5
  outside names in captions, 4 are bare (Intel PCM SCR E29.1, NetFPGA-PLUS E35.1, Tofino E36.1,
  SCION Hummingbird E19.3). All 4 were cited in the body text before. Only "sharding with RSS++
  [34]" (SCR E28.1) is cited. The rule would write about 5 caption citations where the authors
  wrote 1. Proposal: a caption name gets a citation only when the body has not cited that work yet
  (or never in captions). The other citing caption repeats an algorithm's precedent ("adaptation
  of the algorithm presented in Appendix E of Wyss et al. [x]", D97.4). That is an "authors" slot,
  which the caption rule does not list. Confidence: medium-high (4 papers, but few names in
  captions).
- **Many claim and number sources are not papers.** The rules allow "a report or a web page" for a
  fact, but candidates come from a paper index plus web search. In my papers, 12 cited sentences
  across 4 of 4 papers source a fact or capability claim with a non-paper document: Wikipedia
  (D16.3), PeeringDB (D88.1), Zoom support (D88.1, D89.1), Cisco docs (D93.3), an APNIC blog
  (D93.1), Forbes (E9.3), Stripe (E12.1), an Anapaya product sheet (E16.1), AWS and NVIDIA blogs
  (METIS D68.1), the Tofino doc and ConnectX-6 datasheet (SCR D51.5), RSS and Flow Director pages
  (SCR D25.2), the Blackwell whitepaper (LithOS D21.7). Of 12 NUMBER sentences, 7 cite such pages.
  Unless web search is on and the judge accepts these, the tool will list them for the author
  rather than write them. That matches the rule, but authors do write them. Confidence: high on the
  pattern. Most of the number cases come from one paper (Hummingbird, 6 of 7).
- **Re-citing a mention "in each further section".** Of 35 first mentions, in a new section, of a
  work already cited, 21 are re-cited. All 21 take something from the work: a use, a baseline, a
  contrast, a claim. The 14 bare ones are mostly mentions (Bert D67.4, MIG D6.3, vLLM E22.1), but 6
  of them are uses too: "we build on top of MPS" (LithOS M1.3), the open-source SCION implementation
  (E15.2), the Tofino implementation (SCR E21.1), the DPDK burst-replay tool (SCR E4.6), the NVIDIA
  baselines (LithOS E2.2), DLRM as a training workload (LithOS E3.6). So authors re-cite in a new
  section when the sentence *takes* something. They do not re-cite a mere mention, contrary to the
  "first mention in each further section" clause. And even a use is not re-cited when the reference
  is a vendor doc page (MPS, MIG, Tofino) or was given in the section just before. Proposal: drop
  the per-section re-cite for mere mentions in design, implementation and evaluation. Keep it for
  uses, but skip vendor doc pages already cited. Confidence: medium.
- **"Mere mention cited where the reader meets the name".** In 3 cases the authors put a name's
  only citation at its setup use, not at its earlier first mention: QMSUM (bare in D35.1 "see
  §7.1", cited at E12.1), vLLM (bare in D82.1, cited at M1.1), Llama (bare in LithOS D16.4, cited at
  E3.4). One counter-case: DLRM is cited at its first mention (D10.5) and bare at setup (E3.6). The
  tool would cite both places, one extra citation per such name: small harm. If thinning is wanted:
  when the paper's own setup or implementation section cites the name later, a passing mention in
  the design can stay bare. Confidence: low-medium.
- **Named textbook techniques.** Step 3 "technique: a named technique or concept with an origin
  ... One work: its origin" conflicts with Step 2's textbook exception in practice. 13 of 13
  sentences that name a textbook technique are bare: token bucket (D84.1, D51.3), ring buffer
  (SCR D32.2), replicated state machine (SCR D4.1), cuckoo hash table (SCR E9.5, where the bracket is
  for the BPF helper next to it), Amdahl's law (LithOS D18.2), Taylor approximation, PRF, BFT,
  Sybil attack, priority inversion, binary search, Poisson arrivals. The techniques the authors did
  cite are cross-field or less widely known: VCG auctions, online interval coloring, First Fit,
  aggregate MAC, eclipse attacks, BGP-LU, PFC, symmetric RSS, MLFFR, lost-in-the-middle. A tool
  that sees "named concept with an origin" will cite cuckoo hashing, Amdahl's law, Sybil attacks and
  replicated state machines. Proposal: a test with examples. If an undergraduate OS, networking,
  security or algorithms course teaches it by that name, it is bare even when named. Imported from
  another field (economics, graph theory, cryptography variants) or newer than about 15 years:
  cite the origin. Confidence: high.
- **Unnamed contrast objects.** Step 2 says an unnamed object of "unlike / compared to" in the
  paper's own claim gets none. That holds when the phrase points back: "in contrast to existing
  solutions" (Hummingbird D6.3), "in contrast to previous bandwidth-reservation solutions" (D39.1),
  both bare. But "unlike prior CUDA API interposition systems [Yu et al. (2020)]" (LithOS M2.9)
  introduces a body of work never mentioned before and gets 1 work. Proposal: apply the "no slot"
  only to phrases pointing back to work discussed earlier. A new body of work behind "unlike"
  gets a prior_work slot of 1-2 works. Confidence: low-medium (1 positive case).
- **Adoption claims in the body get one deployment report, not 2-5 instances.** "high-speed
  programmable NICs are already common in some large production systems [43], as are programmable
  switch pipelines [57]" (SCR D21.4) cites one production-deployment paper per claim (Azure
  SmartNIC, Sailfish). The rule's trend sentence wants 2-5 instances as a category. Confidence: low
  (1 sentence, 2 brackets).
- **URL footnotes as sources (missed by the rules).** Hummingbird sources 2 facts with a footnote
  holding only a URL (D12.5 with footnote D13.1 "see https://www.scion.org/isps/"; E9.3's Ethereum
  fee with footnote E10.1, etherscan). A tool should treat `\footnote{\url{...}}` (or a footnote
  that is just a URL) as the sentence's existing source and add no bracket for that fact.
  Confidence: medium.
- **NVIDIA built-in mechanisms used as baselines or building blocks stay bare in the body.**
  MPS, MIG, time slicing and stream priority are cited (doc pages) in LithOS's intro and related
  work, then bare in more than 8 body mentions, including the baseline sentence E2.2 and "we build
  on top of MPS" (M1.3). The rules would write a "name" slot at E2.2 (baselines in the setup) and
  M1.3 (builds on). This is a case where authors under-cite by the rules' own standard. I would keep
  the rule, but expect these to count as extra rather than wrong in scoring. Confidence: medium.
- **Models (rule fine, authors split).** "model families ... named where the paper's own setup is
  described" get a name slot. LithOS cites 6 of 8 models at setup, each at its name (E3.4).
  METIS cites 0 of about 10 model mentions (Mistral-7B, Llama-3.1-70B, GPT-4o). Keep the rule.
  Scoring against METIS will show these as extra. Confidence: medium.
- **Precedent count.** The rule's "prior works" / precedent phrase takes the works the paper cites
  elsewhere on the topic, else search up to 5. In my papers every unnamed precedent has exactly 3
  works (3 of 3: METIS D13.3, E18.2, D94.3). One is fully from the paper's own pool (E18.2 = the
  intro's scheduling group), one is 2 of 3 from it (D13.3), and one is from nowhere else in the
  paper (D94.3, "Inspired by recent work in use of model confidence", including 2 surveys). A named
  precedent ("adapted from ... Wyss et al.") has 1. Proposal: a body-section precedent from search
  writes 3, not 5. Confidence: low (1 paper for the unnamed cases).

### Rules my papers confirm

- **No citation for results and measurements, also of another system.** About 35 results
  sentences naming a baseline, 0 brackets (4 of 4 papers). Mechanism descriptions of baselines in
  the evaluation are bare too (4 of 4).
- **Outside facts inside the paper's own sentences are claims.** Outside comparison numbers inside
  results are cited (Hummingbird E9.3 payment fees, E12.1 card authorization time).
- **Household names and testbed hardware are bare unless the paper builds on them.** None of about 23
  testbed hardware and software sentences cited. Cited when built on: PyTorch (METIS M3.1), DPDK
  (Hummingbird E16.1), Tofino and NetFPGA-PLUS (SCR D26.1), AES-NI (E16.2). Bare when only
  supported or listed: PyTorch (LithOS M2.6, E1.4).
- **Datasets, traces and setup tools get a name slot at the setup.** 9 of 9 datasets and traces
  are cited, one bracket per name, including "Name [x]:" list labels (METIS E9.1-E12.1).
- **Baselines.** The list's introduction is bare and each item carries its bracket (LithOS E2.3,
  METIS E23.1/E24.1, SCR E8.2). Research baselines are cited in the list even when intro and related
  work cited them (6 of 6, counting RSS++ in SCR).
- **Lists get one slot per item.** SCR D21.3 (3/2/3), Hummingbird D34.2 and D133.1, METIS D69.2
  (2/2/1), LithOS E3.4 (6 models, 6 brackets), SCR E6.3 (3 traces).
- **Claims get 1-3 works.** 17 of 18 EVIDENCE sentences have 3 works or fewer (the exception, D85.2,
  has 4). NUMBER sentences have 1-2 works. The bracket ends the clause holding the claim or number,
  often inside its parentheses.
- **Categories get 2-5 works.** Body category brackets hold 1-4 works (D70.1 with 4, X2.1-X4.1
  with 3 each, LithOS D6.8 with 2).
- **Sentences that continue a cited description are bare** (COVERED, 15: D85.3, D117.4, E5.3,
  SCR E8.3). **General sentences backed by the next ones are bare** (FORWARD, 8: METIS D1.2, SCR
  D5.3, Hummingbird D117.2).
- **Within a paragraph a work is cited once unless a new claim is taken.** The Zoom page is cited
  in two consecutive list items for two different numbers (D88.1, D89.1). Sentences that go on
  about a cited technique stay bare.
- **A technique is cited where it is first used and not in the explanation that follows**
  (D85.2 then D85.3; D117.3 then D117.4).
- **A precedent cites the followed work** ("adapted from the algorithm presented by Wyss et al.
  [x]", D91.2). An unnamed precedent draws on the paper's own pool where it has one (METIS E18.2).
- **Footnotes are cited when they carry an outside fact** (2 of 2 such footnotes: D87.1, D68.1).
  **No citation in conclusions or pseudo-code** (SCR and METIS conclusions are bare; algorithms
  are bare apart from the caption case above).
- **Topic labels ("Threat model."-style) are bare** (Hummingbird's about 35 property labels, e.g.
  "Time Synchronization.", "Efficient Policing."). A "Name:" label is cited only when it is the
  first mention in its section ("Squad [71]:"), and not when the name was just cited ("Tofino." in
  SCR D33.1, after D31.1).

### Calibration numbers for the engine

- The body is sparse: 104 of 1,481 sentences carry a bracket (7.0%), ranging from 3.3% (LithOS,
  12 of 361) to 10.0% (METIS, 36 of 359).
- Mean works per cited body sentence: 1.8 (186 works in 104 sentences).
- In the body, a citing sentence is most often a USE (31%), then EVIDENCE (17%), NUMBER (12%) and
  ORIGIN (11%). EXAMPLES is only 8%: category examples belong mostly to intro and related work.
- If the tool writes many category or prior-work citations in design or evaluation paragraphs, it
  is out of line with these authors.
