# Group 4 memo: where top systems papers put citations

Papers (all read whole):
- **Papaya FA** (NSDI 2025, `2412.02340.md`): 101 intro + 47 background sentences
- **Nomad** (OSDI 2024, `2401.13154.md`): 44 intro sentences; motivation/RW in §2, shown in context
- **Coyote v2** (SOSP 2025, `2504.21538.md`): 31 intro + 80 background sentences (its §2 is mostly related work)
- **Sidekick** (NSDI 2024, `pdf172003.md`): 53 intro sentences; no related-work section in the pack
- **Jiagu** (ATC 2024, `pdf237446.md`): 75 intro sentences (they include §2.1 Motivation)

That makes 431 labelled sentences, 87 of them cited. Labelled sentences and how many carry a citation, by role:

| role | sentences | cited |
|---|---|---|
| OWN_IDEA | 130 | 8 (each one names an outside tool, algorithm or base system) |
| TECH | 69 | 8 |
| OWN_CLAIM | 46 | 3 (each one names a benchmark, baseline or tool) |
| PRIOR | 40 | 35 |
| PROBLEM | 32 | 5 |
| WORLD | 28 | 12 |
| VERDICT | 28 | 5 |
| ROADMAP | 15 | 0 |
| FIELD | 14 | 10 |
| DEF | 12 | 0 |
| EXAMPLE | 8 | 1 |
| OWN_OBS | 6 | 0 |

Why the 87 cited sentences carry their citation: ORIGIN 35, EXAMPLES 23, EVIDENCE 12, POINTER 7, USE 6, NUMBER 3, CONTRAST 1. Why the 344 uncited sentences carry none: OWN 216, COMMON 60, COVERED 26, GENERIC 18, FORWARD 14, MISSING 9, HEDGED 1. Eight of the 9 MISSING come from Papaya.

---

## 1. Which sentences carry citations, and which do not

Apply the steps below in order. The first step that fires decides.

**Step 0: skip zones.** No citation in the abstract (0 citations in 5 of 5 abstracts). No citation in roadmap sentences (0/15), definitions of the paper's own terms (0/12), or the authors' own observations (0/6).

**Step 1: own sentences (OWN_IDEA, OWN_CLAIM) are cited only for an outside named thing inside them.** That thing is a tool, the base system, an algorithm being modified, a benchmark or a baseline. The citation sits at that name and nowhere else in the sentence. This happened 11 times in 176 own sentences, in 5 of 5 papers.
- Sidekick I3.17 "We present a path-aware modification to the CUBIC congestion-control algorithm [27], which we call PACUBIC"
- Jiagu I4.18 "a prototype of JIAGU based on an open-source serverless system, OpenFaaS [6]"; I4.19 "ServerlessBench [75], FunctionBench [37], and applications with real-world traces from Huawei Cloud" (their own traces are not cited)
- Coyote I10.3 "integrating Coyote v2 with hls4ml [FastML Team (2025), Duarte et al. (2018)]"

A special case is the credit sentence inside the paper's own story. "A similar functional separation was first proposed by [67], but this paper presents the first concrete realization" (Sidekick I3.3) cites the earlier source of the idea, a self-citation. "We created an optimized implementation [65], building on related theoretical work [22, 35, 50]" (Sidekick I3.8) cites both the own repository and the theory the method builds on.

**Step 2: a named outside system, product, protocol, standard, law or algorithm, met for the first time in this section → cite it once, at the name.** PRIOR sentences are cited 35 times out of 40. The 5 uncited ones either continue a work cited in the sentence before (COVERED) or are a general lead-in to named works (FORWARD). Seen in 5 of 5 papers.
- Nomad I4.3-I4.5 "Nimble [54] improves...", "Transparent page placement (TPP) [44] extends...", "Memtis [37] and TMTS [24] use..."
- Sidekick I2.8 "QUIC [32] ... WebRTC/SRTP [54], Zoom [69], BitTorrent [4], and Mosh/SSP [63]"
- Coyote I1.4: one source for each production system (AzureBoost, Catapult, AQUA, Fidas, PolarDB, Kunlun)

*Named but never cited:* household technologies and tools. In these papers that covers DRAM, GPUs, TPUs, Linux, SQL, AES, TLS, SHA-256, Diffie-Hellman, AWS, tcpdump/ibdump, mininet, tc, iperf3, nginx, perf, Docker, XGBoost, Vitis/PYNQ, the AXI specification and PCIe BARs. Where the line falls is not consistent between papers. Kubernetes goes uncited in the Jiagu intro (I4.21) but is cited in its evaluation ([1, 5]). Federated Learning is never credited in the Papaya intro (I11.2, I21.x).
*(medium confidence)* A practical test: if the name is a general technology class, or a tool every systems reader has installed, leave it uncited.

**Step 3: a number or fact about the world that the authors did not measure → cite where it came from, at the end of the sentence (NUMBER/EVIDENCE).** Seen in 4 of 5 papers.
- Sidekick I2.3 "Roughly 20–40% of Internet paths cross at least one TCP PEP [21, 30]"
- Nomad I6.5 "...significantly lower (up to 95% lower) than the peak memory bandwidth [54]"
- Coyote I2.3 "A recent study [Li et al. (2025)] showed that approximately 75% of the total development effort..."

Numbers that are textbook knowledge stay uncited: Nomad I2.2 "DRAM and disks differ ... by 2-3 orders of magnitude".

**Step 4: a FIELD claim about a technology's adoption, ubiquity, emergence or importance → cite.** 10 of 14 such sentences were cited.
- *Cite* when the subject is a named technology or class and the verb states adoption, emergence or ubiquity. Examples: "FPGAs have become ubiquitous in data centers [3 surveys]" (Coyote I1.3); "federated analytics (FA), has recently risen to prominence [5]" (Papaya I3.1); "As new memory devices, such as HBM [4, 30], ... continue to emerge" (Nomad I1.1); "Serverless computing [34] simplifies..." (Jiagu I1.1).
- *Do not cite* when the subject is people, companies or "motivations" and the predicate is a value judgement or a necessity. Examples: "Increasingly, there are strong motivations to ensure high levels of privacy" (Papaya I2.1); "Efficient page management in the OS is crucial" (Nomad I1.4).

**Step 5: a WORLD claim about how things behave in practice → cite when it is specific and checkable.** 12 of 28 were cited.
- Cited: Sidekick I1.4 "An appropriate retransmission or congestion-control scheme for a heavily-multiplexed wired network wouldn't be ideal for ... satellite ... Wi-Fi ... cellular [25, 42]"; Sidekick I2.6 "TCP PEPs have hindered ... ECN++, tcpcrypt, TCP extended options, and multipath TCP [30, 46, 56]"; Jiagu I5.23 "one of the top cloud initiatives [2]".
- Uncited, common sense: Papaya I1.2-I1.4 and I9.2 "A rapid iteration cycle is crucial for an effective analytics platform."

**Step 6: a PROBLEM is cited only when it is presented as known in the field and an outside source shows it.** This held for 5 of 32 problem sentences.
- Cited: Coyote I2.1 "integrating them in larger systems is challenging [Hoozemans et al. (2021), Vaishnav et al. (2020)]"; Sidekick I2.4 "protocol ossification [21, 53]"; Sidekick I2.10 "reducing ... the performance of opaque transport protocols [6, 7, 38, 42, 47]"; Jiagu I3.12 "introduces a new bottleneck [43]".
- Never cited: problems framed as the paper's own challenge. Examples: "One key technical challenge with this approach is..." (Sidekick I3.4); "Our system must tackle two aspects" (Papaya I10.1).

**Step 7: a VERDICT is cited only when its subject names the prior works it judges.**
- Cited forms: "most previous shells [4]" (Coyote B11.6); "many shells [4] provide such services, they are static" (B6.1); "Neither [Li et al. (2025)] nor [Miliadis et al. (2024)] are open-source" (B2.15); "Although prior predictor-based schedulers have made great progress [22, 48–50, 68, 73, 81], they fall short" (Jiagu I3.10).
- Uncited: a verdict whose subject points back to works just cited ("these approaches", "it", "these shells"). Examples: Nomad I5.1 "However, these approaches have two fundamental limitations"; Coyote B2.9, B2.12, B2.14, B4.2-B4.5. All 5 papers follow this pattern.
- Papaya is the exception. It leaves "Some systems suffer from low accuracy" (I5.3) and "Previous FA systems have struggled" (I7.1) uncited. I label those MISSING: the other papers attach the works to exactly this kind of noun phrase.

**Step 8: a TECH explanation is cited only on the sentence that first names the technique, or on a sentence that gives example systems for a capability.** 8 of 69 TECH sentences were cited.
- Cited: Papaya B1.4 "secure multiparty computation (MPC) [13] and trusted execution environments (TEEs) [36]"; Sidekick I1.5 "performance-enhancing proxies (PEPs) [26]"; Sidekick I1.6 "split an end-to-end connection ... [10, 17, 23, 28, 34], buffer and retransmit packets over a lossy link [2, 55]".
- Everything after the first naming goes uncited, whether COVERED or COMMON. Papaya B2.2-B6.1 explain TEE properties without a citation. Papaya B12.x lists the attestation steps without one. Nomad §2.2 explains Linux LRU lists, PG_referenced and kswapd across a whole paragraph with no citation, not even to kernel docs.

**Looks like it needs a citation, but the authors give none:**
- *General claim followed by a cited specific one (FORWARD), seen in 5 of 5 papers.* Nomad I2.4 "As new memory devices emerge, the performance gap ... narrows." is followed by I2.5 "Evaluations on ... [56] and ... [50] reveal...". Further cases: Nomad I4.1-I4.2 → I4.3; Sidekick I1.1 → I1.2, I1.3 → I1.4, I2.7 → I2.8; Coyote B8.1 → B8.2 ("For example, the recent AMD Alveo V80 [...]"); Jiagu I3.8 "it is a common practice to predict performance..." → I3.10.
  Test: if the next sentence starts with "For example", names systems with citations, or reports "Evaluations/A study [x] show", leave the general sentence uncited.
- *Continuing to describe a work cited one sentence earlier (COVERED).* Coyote B3.5 continues Nimblock; Papaya I3.2-I3.3 continue [5]; Jiagu I5.19-I5.20 continue the autoscaler documentation [4, 7].
- *A verdict right after the cited works* (Step 7).
- *Hedged statements.* Nomad I5.4 "...likely exceeds the capacity of the performance tier."
- *Definitions of own terms and own scope.* Papaya I1.5, B10.1-B10.3; Jiagu I5.15.

## 2. The introduction

**Structure.** All 5 papers follow the same arc. The table shows each paragraph type and where it carries citations.

| paragraph | roles | cited? | examples |
|---|---|---|---|
| 1. Context / trend | FIELD, WORLD, TECH | yes in 4/5 papers, densely | Nomad I1.1 (4 brackets, 9 works); Coyote I1.1-I1.6 (6 sentences, ~30 works); Sidekick I1.2-I2.1; Jiagu I1.1, I1.4. Papaya's context paragraph is generic and uncited |
| 2. Shift / problem in the field | WORLD, PROBLEM | yes: EVIDENCE and NUMBER | Nomad I2.5; Coyote I2.1, I2.3; Sidekick I2.3, I2.4, I2.6, I2.10; Jiagu I3.12 |
| 3. Existing approaches | PRIOR | yes: one citation per named system, or a category bracket | Nomad I4.3-I4.5 (1 each); Coyote I3.1 (13 works); Sidekick I2.11 (4); Jiagu I3.10 (7) |
| 4. Their limits | VERDICT | no (COVERED), except an example or number inside | Nomad I5.1-I6.4 uncited, I6.5 NUMBER; Jiagu I3.11 (1 example), I3.12 |
| 5. Insight / approach / design | OWN_IDEA | only for outside names | Sidekick I3.3, I3.8, I3.17; Coyote I4.2; Jiagu I4.18 |
| 6. Results / contributions | OWN_CLAIM | only for benchmarks, baselines and tools | Jiagu I4.19, I4.20; Sidekick I4.5; Coyote I10.3. Baselines named a second time in the intro are not re-cited (Nomad I9.5) |
| 7. Roadmap | ROADMAP | never | Sidekick I4.13 |

**How much the intros cite.**

| paper | cited sentences | distinct works |
|---|---|---|
| Nomad | 6/44 (14%) | 13 |
| Coyote v2 | 11/31 (35%) | about 45 |
| Sidekick | 15/53 (28%) | about 42 |
| Jiagu | 11/75 (15%) | about 18 |
| Papaya | 4/101 (4%) | 9, plus 3 footnote URLs; the outlier |

**Why an intro cites many works even though it is mostly about the paper.** The count comes from *how big a few brackets are*, not from many cited sentences.
- **Lists in the context paragraph.** Every listed technology, product or deployment gets its own bracket. Nomad I1.1 lists 4 devices with 9 works. Coyote I1.4 lists 6 production systems. Coyote I1.5-I1.6 list 6 use categories with 18 works.
- **"Prior work" category phrases cite every work the paper will engage with, not 2-5.** Coyote I3.1 "recent work, both commercial [6] and academic [7]" cites 13; Jiagu I3.10 cites 7.
- **Problem claims cite evidence.** Sidekick I2.10 cites 5 works.
- **Own design sentences cite** the algorithm, tool or theory they build on (Sidekick I3.8, I3.17).

The more careful intros (Coyote, Sidekick) spend 1-4 cited sentences on each claim in the context and problem paragraphs before the paper's own content begins.

**Number of works per kind of intro sentence:**
- Trend or ubiquity claim (FIELD): 1-3 surveys or overviews. Papaya I3.1: 1; Jiagu I1.1: 1; Coyote I1.3: 3; Coyote I1.1: 3, split into two brackets.
- List of technologies: one bracket per item, 1-3 works each (Nomad I1.1).
- Deployments, adoption by companies: one source per company or product. Papaya I5.1 "by Google ... [2, 45, 19] and by Apple ... [38, 1]"; Coyote I1.4.
- Use categories: 1-5 per category. Coyote I1.6: 5, 4, 1; Sidekick I1.6: 5, 2, 3.
- Number: 1-2 measurement studies.
- Problem evidence: 2-5 works.
- Named prior system: exactly 1.
- Prior-work category: 4-13, meaning the whole set discussed later.

## 3. Background and motivation

- **First naming of a technique carries the citation, and the explanation that follows does not.** This held in 3 of 3 papers with background exposition.
  - Papaya B1.4 cites MPC [13] and TEEs [36], both books. B2.2-B6.1 then explain TEEs with no citation, and B11.6-B16.1 list the attestation steps with none.
  - Nomad §2.2: "TPP [44] leverages Linux's PT scanning..." is cited at the start of its paragraph. The next 3 sentences about TPP are not.
  - Linux internals (Nomad §2.2, the LRU paragraph) and protocol basics (Papaya B12.5 Diffie-Hellman) are never cited.
- **A technique's paper can be swapped for a representative system that uses it.** Papaya B2.1 "MPC involves the use of techniques like secret sharing ... across multiple co-operating servers [7]" cites a secure-aggregation system, not the origin of MPC. Nomad §2.2 cites "PEBS [37, 24]" with the systems that use PEBS, not Intel's manual. *(medium confidence)*
- **A new section re-cites the component name** even if the intro cited it. Jiagu I5.18 "an autoscaler [4, 7]" repeats I1.4.
- **Own motivation measurements cite the system being measured, and nothing about the setup.**
  - Nomad: "We evaluate the performance of transparent page placement (TPP) [44]". The micro-benchmark (Zipfian), the 16GB/16GB testbed and the configuration are uncited ("More details ... in Section 4").
  - Jiagu: its own Huawei Cloud traces are uncited. External traces are cited: "AliCloud [68]", "the Azure trace [62]". A statistic from another paper's analysis is cited to that paper: "could be more than 10 [76] in the Azure trace [62]".
  - Sidekick's setup (AWS m4.xlarge, mininet, tc, iperf3, ThinkPad) carries no citation.
  - Seen in 3 of 3 papers with motivation measurements.
- **When "Background & Motivation" is really related work (Coyote §2),** the RW rules apply: one citation at each system name, category brackets at "many shells", "several shells", "most previous shells", and verdicts uncited.
- **Requirement / motivation paragraphs (Coyote B6-B15)** cite the counterexamples ("While many shells [4] provide such services, they are static"). They also cite a product page for a hardware trend example ("AMD Alveo V80 [AMD]" with its specs, B8.2). The requirement itself is never cited.

## 4. Related work

Four papers have RW in the pack: Papaya §6, Nomad §2.3, Coyote §2.1, Jiagu §8.
- **Paragraphs are organised by topic,** under a bold or italic label: "Lightweight memory access tracking.", "Page migration optimizations.", "FPGA virtualization:", "Commercial products:", "Resource schedulers.", "Request schedulers.", "Other optimizations." Seen in 3 of 4 papers; Papaya uses unlabeled topic paragraphs.
- **The topic sentence cites the whole class,** often in one very large bracket. Seen in 3 of 4 papers.
  - Coyote B3.1 "A significant body of work [7 works] focuses on virtualizing..."
  - Nomad "A long line of pioneering work ... built upon SSDs and HDDs [9], DRAM and disks [4], HBM and DRAMs [3], ... multiple tiers [5]": one bracket per sub-category, about 40 works in one sentence.
  - Jiagu "the online resource scheduler [30 works]", then "Many of them are designed for long-running services [16 works]", then "There are many related serverless optimizations [8 works]".
  - Papaya's first topic sentence is uncited ("has been studied widely in the distributed systems and networking communities").
- **Then one sentence per work:** name + 1 citation at the name, a verb of what the work does, and follow-on sentences uncited. Seen in 4 of 4.
  - "Hotbox [19] employs two separate scanners..."
  - "Atoll [65] overcomes...", "Hermod [36] analyzes..."
  - "FSRF [Landgraf et al. (2023)] virtualizes FPGA I/O..."
- **Group mentions.** Usually one citation per organisation or name: "Systems implementing federated learning (FL) have been described by Google [8], Apple [31], LinkedIn [41], Snap [32], Meta [27]". Sometimes one bracket at the end: "Systems such as Honeycrisp and Orchard use ... [34, 35]".
- **Verdict sentences in RW are uncited** (COVERED): "Neither of them considers resource interference." (Jiagu); "While these approaches balance ..., an always-on profiling component does not seem practical" (Nomad).
- **Positioning closes the paragraph and is uncited.** "In contrast, Nomad aims to achieve prompt, on-demand page migration..."; "For our implementation, we adopt TEEs for aggregation..."; "All of these systems can benefit from JIAGU". The exception is when it contrasts with a class: "Unlike hardware-assisted approaches [37, 24, 42], Nomad does not require..."; "The most related work is [20], which...".
- **Works already cited in the intro or earlier in §2 are cited again in RW** (Nomad TPP, Memtis, Nimble, TMTS; Papaya [5]). Seen in 4 of 4.
- **The classic foundation of a line of work gets its origin paper:** "the classical technique of randomized response [42]" (Warner 1965).

## 5. Design, implementation, evaluation

**Cited** (5 of 5 papers unless noted):
- **The base system or method extended,** at its name each time the design leans on it: "We build upon Coyote's [K] shared virtual memory model"; "We base our execution environment on Coyote [K]"; "a solo-run approach motivated by Gsight [81]"; "TPP in Linux [44]".
- **Algorithms and techniques used,** cited to the origin paper, an RFC or a monograph: Montgomery modular multiplication [51] (1985); "the 3-duplicate ACK rule in TCP [5, 60]" (RFCs); RACK-TLP [11]; CUBIC [27], re-cited 3 times in §4.3.2; "adding zero-mean Gaussian noise ... gives (ε,δ)-DP [17]"; "curse of dimensionality [14]" (Bellman); "sample-and-threshold approach [5]".
- **Hardware IP, devices and ISA features,** cited to vendor product guides: "AMD XDMA core [Xilinx (2019)]", "ICAP [AMD (2023)]", "AXI HWICAP [AMD (2025)] and MCAP [Xilinx (2016)]" (Coyote); "Agilex-7 FPGA-based CXL memory device [6]"; "broadcast-based [18, 17] or micro-coded RPC-like [28] TLB shootdowns" (Nomad).
- **Libraries and tools:** libcurl [45], quiche [13], PEPsal [10] (Sidekick); sklearn [9], Prometheus [8], K8s Deployment/Service [3, 10] (Jiagu); the ACS library [44, 26] (Papaya).
- **Workloads, benchmarks, datasets and models,** cited when listed and again at their own evaluation paragraph:
  - Nomad: "Redis [10], PageRank [9], and Liblinear [5]", then "Key-value store ... Redis [10]", "We used PageRank [9]"; YCSB [11]; GAPBS [8].
  - Jiagu: ServerlessBench [75], FunctionBench [37], "existing open source traces [35]".
  - Coyote: the intrusion-detection network [Murovič and Trost (2019), Umuroglu (2021)]; the HLS kernel for HyperLogLog [Kulkarni et al. (2020)].
- **Baselines,** cited again in the evaluation where they are listed: "We compared Nomad with ... TPP [44] and Memtis [37]"; "Kubernetes, Gsight [81] and Owl [68]" followed by "Kubernetes scheduler is one of the mostly used ... in production [1, 5]"; "As a baseline, we use Coyote [K]".
- **Methodology precedents** (Jiagu only): "The QoS constraint is chosen to be 120% ..., consistent with previous work [20, 68, 81, 82]"; "we use methods similar to prior works [69, 82]".
- **Outside facts used to explain results:** "it is very difficult to reach it due to design congestion and timing closure issues [Shi et al. (2022)]" (Coyote); "the local model of privacy, as previously deployed at scale [1, 19]" (Papaya).
- **Future work in discussion and conclusion,** in 2 of 5 papers: Papaya "more sophisticated privacy accounting tools [28, 15]"; Coyote "collective communication [He et al. (2024)] ... PyTorch [Paszke et al. (2019)]".

**Never cited:**
- the paper's own results and comparisons ("Nomad outperformed TPP ...")
- CPU and laptop models (Sapphire Rapids, Xeon E5, ThinkPad)
- OS and kernel versions
- everyday tools (mininet, tc, iperf3, nginx, perf, Docker, XGBoost, Vitis/PYNQ, TLS, SHA-256)
- own design decisions

Own code repositories are cited, though: Sidekick [65], [66]; Coyote's footnote URL.

**How baselines and workloads are cited:** in running text, at the name, usually in one sentence that lists them ("three representative real-world applications ...: Redis [10], PageRank [9], and Liblinear [5]"). Jiagu also cites the systems inside table cells (Table 1, the comparison table; Table 2, the startup-latency table).

## 6. Placement inside a sentence

- **At the name, for every named system, product, protocol, tool or person-named work** (5 of 5). "Nimble [54] improves"; "QUIC [32], found in"; "AWS Inferentia [Amazon ([n. d.])]"; "Miliadis et al. [Miliadis et al. (2024)] have proposed". With an acronym, the citation goes after the parenthesis: "Transparent page placement (TPP) [44]", "performance-enhancing proxies (PEPs) [26]".
- **After the phrase it supports, mid-sentence,** when the sentence goes on with a verdict or a second claim (5 of 5):
  - Sidekick I2.11 "permitting assistance from credentialed middleboxes [19, 24, 33, 59], but challenging to do so..."
  - Jiagu I3.10 "...have made great progress [22, 48–50, 68, 73, 81], they fall short..."
  - Sidekick I1.2 "...without regard to their payloads or flow membership [12, 58]; only hosts thought about..."
  - Jiagu I5.23 "one of the top cloud initiatives [2], as every 1% increase..."
- **After each category in a list of categories:** "accelerators for network functions [3] or user applications [3], or as prototyping platforms [2]" (Coyote I1.5); "split ... connections [5], buffer and retransmit ... [2], virtualize congestion control [3]" (Sidekick I1.6-I2.1).
- **At the reporting phrase:** "A recent study [Li et al. (2025)] showed..."; "first proposed by [67]"; "as proposed in [Wang et al. (2022)]".
- **At sentence end** for a single whole claim or number: Sidekick I2.3, I2.6, I2.10; Coyote I1.3, I2.1; Papaya B11.3.
- **One bracket per named item, never one pooled bracket for a list of different names** (5 of 5): Nomad I1.1; Sidekick I2.8; Coyote I1.4, B10.2. There are two exceptions:
  - Papaya RW "Honeycrisp and Orchard ... [34, 35]" pools at the end.
  - Sidekick I2.6 names ECN++, tcpcrypt and others, but its one end bracket supports the *claim* (measurement papers), not the names. When the names only illustrate a claim, the claim gets the citation and the names get none. *(medium confidence)*
- **Several works in one bracket** are used for EXAMPLES and EVIDENCE.
- **The citation stands as a noun** when the work has no short name: "Neither [Li et al. (2025)] nor [Miliadis et al. (2024)]"; "Strawman 1a, similar to [41, 44]"; "The most related work is [20]"; "(Figure 5(a) in [62])".

## 7. Repeats

- **Same paragraph:** a later mention is usually uncited.
  - Nomad §2.2: the TPP sentences after "TPP [44] leverages..."
  - Coyote B2.21 "While TaPaSCo focuses on..."
  - Coyote B11.4: the second AmorphOS in the sentence
  - Coyote I10.5 "the hls4ml baseline"
  - The exception is a name that becomes the grammatical subject of a new claim sentence; Coyote re-cites those. B2.19 "Neither OPTIMUS [..] nor AmorphOS [..]" comes right after B2.17-B2.18 cited both. B4.4 "except Microsoft Catapult [..] and SDAccel [..]" re-cites what B4.1 cited.
  - So: re-cite in the same paragraph only when the name opens a new sentence that states something about that work. *(medium confidence; author-dependent: Coyote does it, Nomad and Papaya don't)*
- **Same section, new paragraph:** re-cited when the work is named again as the subject. Coyote cites Coyote [K] at B2.8, B3.2, B10.2 and B11.4; Nomad cites TPP [44] in several §2 paragraphs. Seen in 3 of 3 papers where it applies.
- **Within the intro:** not re-cited in the results/contributions paragraph. Nomad I9.5 names TPP and Memtis without citations; Sidekick I3.13 names QUIC without one.
- **New section:** re-cited, at the first mention in that section.
  - Nomad TPP [44]: the §2 lead, §2.1, §2.2, §3, §4.
  - Sidekick CUBIC [27]: intro, then §4.3.2 three times. WebRTC/SRTP [54]: intro and §2.1. libcurl [45] and quiche [13]: intro and §5.1. PEPsal [10]: §5.1, §6.1 and §7.
  - Jiagu Gsight [81]: intro, §2.2, §4, §6, §7. OpenFaaS [6]: intro and §6. ServerlessBench and FunctionBench: intro and §7.
  - Seen in 5 of 5 papers.
- **The evaluation re-cites a workload at the start of its own paragraph,** even when the overview sentence just cited it (Nomad: Redis, PageRank, Liblinear).
- **Always uncited:** result claims that mention a baseline ("Nomad outperformed TPP ..."), and captions (Nomad and Coyote captions carry no citations).

## 8. Kinds and numbers of works

| what is cited | kind of work | how many |
|---|---|---|
| Named research system | its paper | 1 |
| Named product, standard, protocol, law | product page, RFC, white paper, official site, GitHub (QUIC → RFC 9000; Zoom → white paper; CXL → consortium site; GDPR → footnote URL) | 1 |
| Tool used | repository + paper (hls4ml) | 1-2 |
| Technology in a trend list | product page + 1-2 papers that characterise or use it, not the origin (Nomad I1.1 HBM [news, IMW paper], PM [Intel page, ATC paper]) | 1-3 |
| Term or concept | the canonical reference, not necessarily the first paper: serverless → Berkeley View [34]; PEP → RFC 3135; MPC → textbook; TEE → Springer book; DP → Dwork & Roth; k-anonymity → STAR (2023, not Sweeney); curse of dimensionality → Bellman | 1 |
| Classic principle | the classic paper (Saltzer et al. 1984, Clark 1988, Warner 1965, Montgomery 1985) | 1-2 |
| Adoption, deployment | industry papers, company blogs, product pages (Coyote I1.4; Papaya I5.1, the Apple overview) | 1 per company |
| Trend, ubiquity | surveys, magazine overviews, CACM essays (Coyote I1.1-I1.3) | 1-3 |
| Number | the measurement study that reported it (Sidekick [21, 30], Nomad [56], [50], [54]) | 1-2 |
| Problem in the field | evaluation papers, measurement studies, sometimes an IETF presentation (Sidekick I2.10) | 2-5 |
| Category of prior work in intro or RW topic sentence | **every** relevant system the paper discusses, not a sample | 4-13 in intro, up to 30 in RW |
| Examples of a use category | recent research papers, often the authors' own group | 1-5 |
| Representative instances for "some prior works" | 1 work per verdict (Jiagu I3.11 [81]; §2.2 [73], [49], [22]) | 1 |

- **Recency:** classics for principles, the newest work for systems. There is no visible "alternate high-impact and recent" pattern. Authors pick the works they compare against.
- **Self-citations are frequent and placed like any other citation** (5 of 5):
  - Papaya: [5], [11], [24] (Cormode)
  - Coyote: Korolija, He, Wang, Kulkarni, Sidler (the Alonso group)
  - Sidekick: [67], [65], [66]
  - Jiagu: [25], [43], [75]

## 9. Anything else a tool must know

- **Footnotes as citations.**
  - Laws get footnote URLs instead of brackets (Papaya I2.3: GDPR, ePD, CCPA).
  - Own repositories get a footnote URL (Coyote I4.1).
  - Footnotes themselves carry bracket citations: Sidekick fn 3 "A kernel-bypass system like Retina [62] can achieve 25 Gbps ... (Figure 5(a) in [62])", with a figure-level pointer.
- **Tables cite** (Jiagu Table 1, the comparison of schedulers, and Table 2, the startup-latency systems, both have bracket citations in cells and in the caption: "We use 21.78ms ..., the average result of our ported Gsight [81] model"). In 1 of 5 papers; the other tables in the packs show no cells.
- **Conclusions cite in future-work sentences** (2 of 5).
- **Abstracts cite nothing** (5 of 5).
- **Unreliable sources do occur and should not be imitated:** Nomad cites the PageRank Wikipedia page [9] and a news site for HBM [4]. Nomad's reference list also has duplicate entries ([39] = [40], [55] = [56]).
- **URL references for products** carry "[Accessed dd-mm-yyyy]" (Coyote); a tool writing such entries should add an access date.
- **Industry papers (Papaya, Jiagu) cite less in the intro** and lean on their own production data. Papaya's intro has 4 cited sentences out of 101 and 8 MISSING spots. The academic papers (Coyote, Sidekick) are the better model of a careful intro.
- **Parse noise** (flattened bullet lists that repeat sentences: Papaya I16/I17-I19, B3/B4-B6, B12/B13-B16; Coyote B11/B12-B13) duplicates citations. A tool should de-duplicate list items before counting citations per sentence.

---

## Part C: comparison with the current rules

### Rules my papers contradict, or cases the rules miss

- **No rule for common knowledge or textbook exposition (missed case; high confidence, 5 of 5 papers).** The rules ask "what comes from outside the paper?", but they have no category for outside content that nobody cites. In my papers, 60 of 344 uncited sentences are COMMON (0 cited).
  - Explanations of how a well-known mechanism works: Papaya B2.2-B6.1 (TEE properties), B12.4-B12.6 (attestation quote, Diffie-Hellman); Nomad §2.2 (a whole paragraph on Linux LRU lists, PG_referenced, kswapd); Nomad I6.2 (3-step page migration).
  - Textbook definitions: Papaya B1.3 (secure computation); Jiagu I5.2-I5.3, I5.9.
  - Textbook numbers: Nomad I2.2 (DRAM vs disk, 2-3 orders of magnitude).
  - Each of these sentences states something from outside the paper, so the tool could open a claim or technique slot. **Proposed rule:** a sentence that explains the working of a technique, mechanism or protocol gets no slot unless it *names* something not yet cited in this section. The same holds for a sentence that defines a standard term. The first naming of the technique carries the citation; everything after it does not (Papaya B1.4 → B2.2ff; Nomad "TPP [44] leverages ..." → the next 3 sentences).

- **"Introduction of a list" is too narrow; it should cover every general claim whose evidence or example comes in the next sentence (high, 5 of 5).**
  - Nomad I2.4 "As new memory devices emerge, the performance gap in the memory hierarchy narrows." → I2.5 "Evaluations on ... [56] and ... [50] reveal ..."
  - Sidekick I1.1 → I1.2 [12, 58]; I1.3 → I1.4 [25, 42]; I2.7 → I2.8 (QUIC [32] ...)
  - Coyote B8.1 → B8.2 "For example, the recent AMD Alveo V80 [...]"
  - Jiagu I3.8 "it is a common practice to predict performance" → I3.10 [7 works]
  - Nomad I4.1-I4.2 → I4.3-I4.5
  - **Proposed:** if the next sentence starts with "For example"/"e.g.", names systems with citations, or reports "Evaluations/a study [x] show", the general sentence gets no slot.

- **A continuation without a pointer phrase also gets no slot (medium-high, 4 of 5).** The current rule covers only phrases like "these methods". But authors also leave uncited the follow-on sentences that keep describing the work cited one sentence earlier, even when there is no pointer word.
  - Coyote B3.5 "Leveraging pipeline parallelism, user applications are split into tasks ..." (continues Nimblock B3.4)
  - Papaya I3.2-I3.3 (continue [5])
  - Jiagu I5.19-I5.20 (continue the autoscaler docs)
  - Papaya RW "Google's described solution uses interactions between clients ..." (continues [7, 4])

- **Household names are never cited, but the "name" rule would cite them (high, 5 of 5).** DRAM, GPUs, TPUs, Linux, SQL, AES, TLS, SHA-256, Diffie-Hellman, AWS, tcpdump, mininet, tc, iperf3, nginx, perf, Docker, XGBoost, Vitis/PYNQ, CPU models (Sapphire Rapids, Xeon E5), laptops and kernel versions are all uncited. Every paper has several.
  - The rule needs an exclusion: generic technology classes, everyday tools, hardware SKUs and OS versions.
  - The line varies between papers: Kubernetes is uncited in the Jiagu intro but cited [1, 5] in its evaluation; the AXI specification is uncited while the XDMA core is cited.

- **prior_work: the works chosen are the paper's own pool, and *all* of them, not search results alternating recent and high-impact, up to 5 (high, 4 of 5).**
  - Coyote I3.1 "recent work, both commercial [6] and academic [7] has focused on improving FPGA shells" cites 13 works. They are exactly the shells compared in §2 and Table 1.
  - Coyote B3.1 "A significant body of work [7]" cites exactly the 7 works described in the next sentences.
  - Jiagu I3.10 "prior predictor-based schedulers [22, 48–50, 68, 73, 81]" cites exactly the schedulers in its Table 1 and §2.2.
  - Nomad "State-of-the-art tiered memory systems, such as TPP [44], Memtis [37], Nimble [54], and AutoTiering [32]" cites the systems discussed in RW.
  - None of these brackets brings in a work the paper does not discuss elsewhere. **Proposed:** fill a prior_work slot first from works the draft cites or discusses in its related work and background, and use search only when that pool is empty.

- **category: "most-cited first, at least 50 citations each" contradicts what authors pick (medium-high, 3 of 5).** Example and category brackets are full of 2023-2025 works with few citations, chosen because they are the closest or newest relevant work.
  - Coyote I1.6: Jang 2024, He 2024, Lin 2024, Dann 2023, Hong 2023.
  - Coyote I1.3: A et al. 2024, a small conference survey.
  - Jiagu §2.2: cold-start systems from 2018-2023.
  - Only foundations get classics (Saltzer 1984, Clark 1988, Warner 1965). The citation floor would exclude many of the works the authors actually chose.

- **technique: "1: its origin" holds for algorithms, but broad concepts get a canonical book or overview instead (medium-high, 3 of 5).**
  - Origins: CUBIC [27], Montgomery multiplication [51], randomized response [42] (1965), RACK-TLP [11] (RFC).
  - Canonical works instead of origins: MPC → a 2015 textbook [13]; TEEs → a 2024 Springer book [36]; DP → the Dwork & Roth monograph [17]; serverless → the Berkeley View [34]; k-anonymity → STAR 2023 [14], not Sweeney.
  - A representative system can stand in: PEBS → the systems that use it [37, 24]; MPC with secret sharing → Bonawitz secure aggregation [7].
  - **Proposed:** a named algorithm or protocol cites its defining paper or RFC. A broad field or concept cites a textbook, monograph, survey or widely cited overview.

- **Caps of 7 per slot and 15 per sentence hold in intros but not in RW or motivation brackets (high for the facts, 2 of 5).**
  - In all 5 intros: at most 7 works per slot and 13 per sentence (Coyote I3.1 = 6 + 7).
  - Jiagu RW: one bracket of 30 ("online resource scheduler"), then 16, then 8. Jiagu §2.2: "a few milliseconds or even sub-milliseconds [10 works]".
  - Nomad RW: about 40 works in one sentence, 9 in a single slot.
  - The caps are a sensible limit for writing. The report should list the rest of a class, because authors do cite the whole class in RW topic sentences.

- **"Never in the conclusion": contradicted in 2 of 5 papers (high for the facts).** Future-work sentences cite the tools or works they would build on.
  - Papaya §7 "Discussion and Concluding Remarks": "more sophisticated privacy accounting tools [28, 15]"
  - Coyote §10 Conclusion: "collective communication [He et al. (2024)] ... PyTorch [Paszke et al. (2019)]"
  - This is an owner rule and I do not argue for changing it. But the tool should at least treat a "Discussion" section (Papaya §7 mixes discussion and conclusion) as a body section, not as a conclusion.

- **"Never in table cells or captions": contradicted in 1 of 5 papers (medium).** Jiagu's comparison table (Table 1: Aquatope [82], Cilantro [15], Sinan [79], FIRM [55], Orion [45], Heracles [44]) and its startup table (Table 2: AWS Snapstart [16], Replayable [71], Fireworks [64] ...) cite each row's system, and the Table 2 caption cites Gsight [81]. Nomad and Coyote captions are uncited. Comparison tables of prior systems are a common place for citations, and a tool could at least report them.

- **Re-citing a mere mention: "each further section" should count subsections, and a work that becomes the subject of a new paragraph is re-cited (medium, 3 of 5).**
  - Nomad cites TPP [44] again in §2 (lead sentence), §2.1, §2.2 and §2.3.
  - Coyote cites Coyote [K] again at B2.8, B3.2, B10.2 and B11.4, all within §2.
  - Coyote also re-cites at the name in consecutive sentences of one paragraph when the name opens a new claim (B2.19 "Neither OPTIMUS [..] nor AmorphOS [..]" right after B2.17-B2.18; B4.4 "except Microsoft Catapult [..] and SDAccel [..]" after B4.1). This style is author-dependent: Nomad and Papaya do not do it.
  - The evaluation re-cites each workload at its own paragraph (Nomad Redis [10], PageRank [9], Liblinear [5]).

- **"A general term or a category is cited once in the paper": contradicted (medium, 3 of 5).** Terms and categories are cited again when a later section takes up the topic.
  - Jiagu "an autoscaler [4, 7]" in I1.4 and again in I5.18.
  - Jiagu's predictor-based schedulers, intro I3.10 and again in §2.2 ("[68, 81] compared with schedulers [22, 48–50, 73]").
  - Papaya "federated computation [5]": intro and RW.
  - Papaya DP [17]: twice in §4.2, for two different results taken from it.
  - The same once-per-section rule as for names would fit better.

- **A claim to be first can concede an earlier proposal (medium, 1 of 5).** Sidekick I3.3 "A similar functional separation was first proposed by [67], but this paper presents the first concrete realization". A tool that treats the sentence as a claim to be first, and therefore uncited, loses the citation the authors give at "first proposed by". The concession clause is a *study* slot inside an own-claim sentence.

- **A verdict whose subject is a prior-work phrase keeps its slot, mid-sentence (confirmation with a nuance; high, 3 of 5).** "most previous shells [4] only provide one data stream" (Coyote B11.6); "Although prior predictor-based schedulers have made great progress [7], they fall short" (Jiagu I3.10); "While many shells [4] provide such services, they are static" (Coyote B6.1).
  - The own-content rule ("verdicts on prior work it has just described") must not swallow these: the works were not just described. The citation goes right after the noun phrase or its clause, not at sentence end.
  - Papaya leaves "Some systems suffer from low accuracy ..." (I5.3) and "Previous FA systems have struggled ..." (I7.1) uncited. I count that as an omission, not a pattern.

- **Methodology precedent inside the paper's own design or evaluation sentences (missed case; low-medium, 1 of 5).** "The QoS constraint is chosen to be 120% ..., consistent with previous work [20, 68, 81, 82] and in-production practice"; "we use methods similar to prior works [69, 82]" (Jiagu §7.1). The rule "no citation for its design" could suppress these. They are prior_work slots inside own sentences.

- **"A general claim illustrated by a list whose items are only its subject gets one slot": half confirmed, half contradicted (low-medium).**
  - Confirmed by Sidekick I2.6: "TCP PEPs have hindered ... ECN++, tcpcrypt, TCP extended options, and multipath TCP [30, 46, 56]", one bracket at the end for the claim.
  - Contradicted when the items are products or companies in an "e.g." or "such as by" phrase. Each item then gets its own citation *and* the claim gets one: Coyote I1.2 "(e.g., AWS Inferentia [Amazon], Microsoft Maia 100 [Siegel]) are used to overcome the limitations of general-purpose CPUs [Thompson and Spanuth]"; Papaya I5.1 "by Google ... [2, 45, 19] and by Apple ... [38, 1]".
  - A possible test: proper-noun products or deployments get their own slot; names of ideas or extensions that only illustrate the claim do not.

- **Where the intro's citation density comes from (missed emphasis; high, 4 of 5).** The density is not spread over many sentences: 4-35% of intro sentences are cited. It comes from a few sentences carrying large brackets:
  - one bracket per listed technology, product or deployment (Nomad I1.1: 9 works; Coyote I1.4: 6)
  - 1-5 examples per use category (Coyote I1.5-I1.6: 18 works)
  - the exhaustive prior-work phrase (Coyote I3.1: 13; Jiagu I3.10: 7)
  - 2-5 evidence works per problem claim (Sidekick I2.10: 5)

  If the tool's intro has few citations, the likely causes are:
  - context sentences that list technologies or deployments with no slot per item
  - "recent work has focused on X" phrases capped at a few searched works instead of the draft's own pool
  - FIELD sentences ("X has become ubiquitous in data centers") not given a claim slot with 1-3 surveys

### Rules my papers confirm

- No citation in the abstract (5 of 5 abstracts uncited).
- No citation for own results, design, insights, own challenges, claims to be first, roadmaps or own definitions. Of 176 OWN_IDEA/OWN_CLAIM sentences, 11 are cited, and only at an outside name inside them (5 of 5).
- Inside own sentences, only the outside name gets a slot (CUBIC [27], OpenFaaS [6], hls4ml [...], libcurl [45], ServerlessBench [75]).
- A phrase pointing back to the works just cited gets no slot ("these approaches", "these shells", "it lacks"; 5 of 5).
- A list "A, B and C" gets one slot per item (Nomad I1.1, Sidekick I2.8, Coyote I1.4-I1.5, Sidekick I1.6; 5 of 5).
- name → 1 work, its paper or official page (product docs, RFCs, white papers, GitHub). "Surname et al." → 1 (Coyote B2.13, B3.8). A described study → 1 at "A recent study [x]" (Coyote I2.3).
- fact/number → the measurement study that states it (Sidekick I2.3, Nomad I6.5, I2.5; 1-2 works).
- claim → 1-3 works, sometimes up to 5 for problem evidence (Sidekick I2.10).
- Placement follows the anchor: at the name, after the acronym, or at the end of the clause the citation supports, including mid-sentence before "but/they fall short" (5 of 5).
- A mere mention is cited at first meeting and again in each further section (5 of 5; see the nuance on subsections above). It is not re-cited in the intro results paragraph (Nomad I9.5, Sidekick I3.13).
- Footnotes are cited (Sidekick fn 3 "Retina [62] ... (Figure 5(a) in [62])"; Papaya footnote URLs for GDPR, ePD and CCPA).
- Category of examples → 2-5 per category in context sentences (Coyote I1.6: 5/4/1; Sidekick I1.6: 5/2/3).
