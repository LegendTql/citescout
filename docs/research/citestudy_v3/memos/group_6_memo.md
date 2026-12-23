# Group 6 memo: where top systems papers put citations

Papers (all read whole):

| pack | paper | venue | source |
|---|---|---|---|
| 2403.09967 | NR-Surface (mmWave metasurface) | NSDI 2024 | arXiv HTML |
| 2509.09439 | µFork (fork in a single-address-space OS) | SOSP 2025 | arXiv HTML |
| pdf66126 | File fragmentation on SSDs | FAST 2024 | PDF |
| pdf398018 | Beaver (partial distributed snapshots) | OSDI 2024 | PDF |
| pdf238030 | MP2 (free-roaming VR streaming) | ATC 2025 | PDF |

Plain counts from Part A. 293 labels. Once the duplicated list items are taken out (µFork B5-B10 repeat B4, NR-Surface I7-I9 repeat I6), 276 distinct sentences remain, and 77 of them carry a citation.

| paper | intro sentences (labelled) | cited | works cited | bg sentences | cited | works |
|---|---|---|---|---|---|---|
| NR-Surface | 28 | 4 | 17 | 15 | 1 | 5 |
| µFork | 37 | 13 | 37 | 70 | 25 | 60 |
| FAST (§1 + start of §2.1) | 35 | 8 | 15 | 0 | - | - |
| Beaver | 28 | 4 | 35 | 37 | 11 | 36 |
| MP2 (§1 + start of §2.1) | 26 | 3 | 8 | 0 | - | - |

Caveat: in the two PDF packs (FAST, MP2), and partly in Beaver, much of the intro and background text was extracted into "(caption)" lines, which carry no ids. Their real intros cite more than the table shows. For example, MP2's intro goes on with "virtual tourism [17], training [15], and education [13]", "with XLINK [110] ... and ALVR [2]", "[85]" and "double-control loop problem [24,50]". I used these unlabelled lines as evidence below, but they are not counted above.

Cited sentences by role (distinct sentences): PRIOR 18 of 22, WORLD 19 of 29, FIELD 5 of 11, TECH 9 of 46, DEF 2 of 17, PROBLEM 2 of 13, VERDICT 3 of 22, OWN_IDEA/OWN_CLAIM/OWN_OBS 10 of 85, ROADMAP 0 of 12, EXAMPLE 0 of 5, OTHER 1 of 14.
Reasons for the citations: EXAMPLES 23, EVIDENCE 20, ORIGIN 13, USE 5, POINTER 3, NUMBER 3, CONTRAST 2.
Reasons for leaving a sentence uncited: OWN 113, COMMON 39, COVERED 16, GENERIC 15, FORWARD 14, MISSING 9, HEDGED 1. So even careful authors leave about 9 places a reviewer could ask about, mostly world/trend claims and unsourced numbers.

---

# Part B: rules

## 1. Which sentences carry citations: a decision procedure

Apply in order. Steps 1-3 decide about the sentence as a whole. Step 4 applies to every sentence, including ones that steps 1-3 left uncited.

1. **Paper's own content: no citation for the sentence itself.** This covers its design, results, measurements, objectives and requirements, verdicts, contributions, roadmap, hypothetical examples and its own rhetorical questions. All 5 papers: 0 of 12 ROADMAP, 0 of 5 EXAMPLE, and 0 cited OWN sentences except those caught by step 4. Examples: µFork I3.1-I3.6 (the ideal objectives, none cited), Beaver I2.10 (the research question), NR-Surface I5.1-I9.1.
2. **Attribution to earlier work: cite.** A sentence whose subject is earlier work and whose verb says what that work did or found ("X proposed/used/argued", "Early SASOSes used ...", "Other efforts abandon ...", "recent studies have revealed ...", "previous studies have shown ...") is cited: 18 of 22 PRIOR, in 5 of 5 papers. The 4 uncited PRIOR sentences are continuations of a cited sentence (COVERED: µFork B12.2, B18.2) or umbrella sentences whose next sentence cites (FORWARD: µFork B15.1, Beaver B4.9).
   - Examples: µFork I4.4 "Other efforts abandon isolation [OSv Contributors (2016)]"; FAST I2.4 "recent studies have revealed that SSDs also experience a two to five times slower read performance when accessing fragmented files [4]"; Beaver B5.3 "previous studies have shown that inter-service traffic comprises 10–50% ... [21, 22, 50]".
3. **Specific claim about the world: cite evidence.** A specific, checkable claim about deployments, practice, hardware, workloads or adoption is cited: 19 of 29 WORLD, 5 of 11 FIELD. Concrete triggers:
   - a number that does not come from the paper's own experiment: Beaver B5.3 (10–50%), MP2 I5.2 (4 Gbps [30]), MP2 I5.5 (20 ms [5 works]);
   - a universal or deployment quantifier: "found in all of today's largest cloud data centers" (Beaver I4.5, 12 works), "is ubiquitous [10, 15, 63]" (B3.6), "are always routed through an SLB [6 works]" (B2.10);
   - "X such as A, B, C" naming real adopters, products or domains: µFork I1.4 "FaaS [3 works], edge computing [3], confidential computing [1]", µFork I2.4 "OpenSSH [..], Redis [..], Nginx [..] ...";
   - a history claim: µFork B2.1 "tracing its roots back to Project Genie in the 1960s [Nyman and Laakso]".

   What does not get a citation: a generality with no number, no named entity and no quantifier stronger than "typically", at the level of a textbook's first page. Examples: Beaver B2.1 "Today's cloud data centers are massive collections of servers ...", B3.12 "most cloud services take requests from and return responses to external clients", FAST I2.3 "SSDs eliminate mechanical movements". The words "is known for" also signal common knowledge: NR-Surface B2.1 "mmWave in NR is known for its high data rate" is uncited. But "is known to" can still carry a citation: FAST "request splitting is known to increase I/O execution time [13, 16, 17, 31, 32]". So the wording alone is not a test (unsure).
4. **Imported items inside any sentence, own sentences included: cite at the item.** 10 of 85 own sentences are cited, every time for an imported item:
   - a tool, platform or system the paper uses: NR-Surface I3.7 "srsRAN [73]", FAST I3.5 "NVMeVirt [22]", µFork I6.1 "CHERI [..] on the ARM Morello platform [..] using as a basis the Unikraft SASOS [..]";
   - a baseline it compares with: µFork I6.5 "Nephele [Lupu et al. (2023)]";
   - a requirement taken from a standard: NR-Surface I3.2 "(i) 260ns timing synchronization with the BS [10, 13] and (ii) ... beam management procedure [12, 11]";
   - a term coined by another work: FAST I2.7 "die-level collisions [18]" (a self-citation);
   - an outside fact the design relies on: Beaver I4.5; µFork I3.3 "exploited for fast IPC [2 works] and I/O [1]".
5. **Explanations of existing techniques (TECH, 9 of 46 cited).** Cite the sentence that names and introduces the technique or system, or the one that points to where details can be read. The explanatory sentences after it stay uncited (COVERED). Textbook mechanisms that any reader of the venue knows are never cited: what fork does (µFork I2.3, B2.2), what a snapshot is (Beaver B4.3), that a file is an array of blocks (FAST I4.5-I4.7).

Things that look as if they need a citation but did not get one:
- **Umbrella sentences followed by cited sentences.** "Over the past decades, several solutions to this problem have been proposed, yet all trade off ..." (µFork I4.1); "The ability to capture a consistent, global view of a system is a powerful tool." (Beaver I1.1, backed by 14 works in I1.2); "metasurface has emerged as an economic solution" (NR-Surface I2.1, examples in I2.2). Seen in 5 of 5 papers. Rule: if the next sentence (or the same paragraph's next 1-3 sentences) cites the instances of the umbrella claim, the umbrella sentence stays uncited.
- **Continuation of a cited description** (COVERED, 16 sentences in 4 of 5 papers): µFork B21.2-B21.4 after "Capability Hardware Enhanced RISC Instructions [..] (CHERI)"; Beaver I1.5-I1.6 after the Chandy-Lamport sentence.
- **Verdicts on prior work** (19 of 22 uncited). The exception: a verdict sentence that attributes a hypothesis or a property to specific works cites them. FAST I2.5 "hypothesized that its primary cause is request splitting ... [13, 31]"; µFork B17.4 "Some of these works also do not implement any form of isolation between applications [Kivity et al. (2014), Fried et al. (2024)]". Rule: cite a verdict only if it names or newly identifies which works it is about. A verdict on works just cited ("These 'OS-as-a-process' approaches come with limitations", µFork B18.4) is not cited.
- **Everyday named things used in passing:** copy-on-write (µFork I3.6), Bash (B4.2), vfork/spawn (B17.1), x86-64 fs/gs (B16.7), Amazon SNS as an example (Beaver I2.5), Linux kernel (FAST I3.5), iperf, Linux tc, eBPF, RSS, PTP (Beaver §6-7), hiredis/tokio-rs/redis-py (MP2 §5). A name alone does not trigger a citation. A name gets one when the paper uses the thing as an artifact, compares with it, describes its design, or presents it as an example of a claim the paper makes (µFork cites Redis/Nginx/Apache with homepages because they are its evidence of fork's popularity and its workloads). Seen in 4 of 5 papers. Unsure about the exact border.
- **Paragraph run-in labels**, e.g. "NR beam management procedure.", "NB-IoT.", "Software Load Balancers (SLBs).", "(U1) fork + exec to start a new program.": 0 of 9 labels cited, in 3 papers. The citation comes in the first or second body sentence.
- **Hypothetical or illustrative examples:** Beaver I2.5-I2.8 (SNS, chatbot user), µFork B4.2.

## 2. The introduction

Build seen in all 5 papers (paragraph roles and their citation load):

| intro part | carries citations? | per sentence | evidence |
|---|---|---|---|
| P1 Context: field, its importance and adoption | yes; the opener is often uncited (FORWARD) and the next 1-3 sentences cite domains, tasks or examples | 2-14 works (median about 7) | Beaver I1.2 (14), µFork I1.2-I1.4 (2, 2, 7), NR-Surface I1.3 (9), MP2 I1.3 (2) + "virtual tourism [17], training [15], and education [13]", FAST I1.1-I1.2 (2, 1) |
| P2 Problem or obstacle stated as true of the field | yes when it is a claim others made; no when it follows by definition | 1-5 | µFork I2.2 (5: papers, project wiki, blog), I2.4 (5 apps); Beaver I2.2 (Lamport [35]); NR-Surface I1.2 none (path loss is common knowledge) |
| P3 Existing approaches and their limits | the approach sentences yes, the verdict sentences no | 1-3 per approach; 9 in one 3-category sentence | µFork I4.2 (2), I4.4 (1), I4.5 (1), I4.6 (3), verdicts I4.3 and I4.1 uncited; NR-Surface I1.3 (9), I2.2 (3), verdict I1.4 uncited; FAST I2.4 (4), I2.5 (2) |
| P4 Our system: insight and design | almost never; only imported items (tools, standards, terms, outside facts) | 1 per tool; 2 spec documents per requirement; up to 12 for outside facts | NR-Surface I3.2, I3.7; µFork I6.1 (4), I6.3, I6.5; FAST I2.7, I3.5; Beaver I4.5 (12) |
| P5 Results, contributions, roadmap | never (5 of 5 papers, 0 citations) | 0 | NR-Surface I5-I9, µFork I6.6-I10.1, FAST I3.6-I3.11, Beaver contributions, MP2 I4.9-I4.13 |

Why an introduction cites many works although it is mostly about the paper:
- P1 backs importance with lists. One sentence lists domains or tasks and gives 1-3 works per domain (Beaver I1.2 alone has 14; Beaver's two cited intro sentences I1.2 and I4.5 carry 26 of its 35 intro works).
- P3 cites every prior approach where its limitation is described. Every approach gets its works even when the verdict is the point (µFork has 4 cited sentences in P3).
- P4 imports facts, standards, tools and baselines and cites them at the name.
- The intro is where the reader first meets the key earlier systems (Nephele, Opal, Mungi, Chandy-Lamport, Lamport's happened-before), so origin citations land there.

A tool that cites only names and claims inside own-design sentences will miss P1 and P3, which carry most of the intro's works. Rule: in the first 2-3 intro paragraphs, every sentence that lists domains, tasks, applications, approaches or "existing solutions" must get works per list item. An approach sentence (P3) gets 1-3 works, even when the sentence goes on to criticise the approach.

Intro density: 4 of 28 (NR-Surface), 13 of 37 (µFork), 8 of 35 (FAST), 4 of 28 (Beaver) labelled intro sentences are cited. The work counts are higher than the sentence counts: 17, 37, 15 and 35 works. So the number of cited sentences is small, but each cited context or approach sentence carries several works.

## 3. Background and motivation

- **First sentence of a technique's paragraph or subsection: cite at its name. The explanation after it: no citation.** µFork B21.1 "Capability Hardware Enhanced RISC Instructions [Watson et al. (2015), Woodruff et al. (2014)] (CHERI) extends RISC ISAs ...", then B21.2-B21.4 uncited; B16.1 "Angel [..] and Mungi [..] leveraged segment-relative addressing", then B16.2 uncited; B18.1 "Nephele [..] and KylinX [..]", then B18.2 uncited. Beaver B4.6 "(Consistent Snapshot [11, 56])", then B4.7-B4.8 uncited. In 3 of 5 papers (µFork, Beaver, FAST §2.1: "Sato proposed an online defragmentation tool ... [35]" followed by an uncited description).
- **A pointer citation instead of the origin:** "We refer interested readers to prior work [15, 50] for full details, but at a high level ..." (Beaver B2.6); "We refer the interested readers to the original paper [11] or a distributed systems textbook [33,56]" (B4.10). After it the exposition is uncited. Seen in 1 of 5 papers (Beaver, twice).
- **A new citation within an explanation only when a sentence adds a claim beyond the origin work:** µFork B21.5 "the tag also allows easy pointer tracking in memory at runtime [Filardo et al. (2020), Patel et al. (2023)]"; B13.4 "costly hardware cache flushes [Amit et al. (2020)]"; B2.4/B2.6 [Baumann et al. (2019)] twice in one paragraph for two different claims. Seen in 3 of 5 papers.
- **Re-cite at the first mention in the background section,** even when the intro cited it: µFork B16.1 (Angel, Mungi), B21.1 (CHERI), B4.4 (Nginx, Apache); Beaver B4.2 (a subset of I1.2's tasks); FAST I4.1 ([7] again). 4 of 5 papers. The exception: NR-Surface did not repeat the 3GPP spec ([12,11], cited in I3.2) when it explained the beam-management procedure in B1.2.
- **Standard procedures explained from the spec** (NR-Surface B1.2-B1.5, B3.2-B3.5) went uncited: 0 of 8 sentences. I marked B1.2 and B3.2 MISSING (weak). A careful wireless author treats 3GPP basics as known, but a tool would do no harm citing the spec once, at the first explanatory sentence.
- **Background numbers without a source:** Beaver B2.8 "∼7–20 [SLBs], including replication" and MP2 I5.3 "140/80 Mbps on Oculus Pro and Quest 2" are uncited. These are MISSING, or possibly the authors' own measurements; a tool should list them for the author, not cite them.
- **Motivation measurements cite their sources, never their findings.** They cite the data source (µFork B11.2 "popcon [Authors (2025)]"), the systems measured (MP2 "with XLINK [110] ... and ALVR [2]"), the tools and the metric's definition (FAST "ext4 [28]", "filefrag [26]", "blktrace [24]", "degree of fragmentation (DoF) ... [17]"). The finding itself is never cited (µFork B11.2's 46% and 50%; FAST's whole §3). Commodity hardware in the setup is not cited (FAST Table 1 CPUs and SSDs; Beaver "Intel(R) Xeon(R) CPU E5-2640 v4 ... ConnectX-4 Lx NICs"). Seen in 4 of 5 papers.

## 4. Related work

- **Organisation.** Run-in topic labels (Beaver "Distributed snapshots." / "Cloud data centers."; MP2 "Reducing latency during handover." / "Streaming optimizations for mobile VR." / "Multi-AP coordination for load-balancing.") or subsections (µFork). NR-Surface uses plain paragraphs. The labels themselves are uncited (0 of 5).
- **Paragraph pattern** (5 of 5 papers):
  1. A topic sentence with a bracket for the whole body of work: NR-Surface "on which extensive research has been conducted [33, 54, 16, 27, 38]"; Beaver "builds on the large array of classic distributed snapshot algorithms [11, 26, 33, 34, 41, 56, 57, 60]"; µFork "The lack of fork in SASOSes is a well-known issue that attracted significant research efforts [6 works]"; MP2 "represents a significant challenge [74]". 1-8 works, placed after the phrase that names the body ("extensive research", "large array of ... algorithms", "significant research efforts") or at the end of the claim.
  2. Then either named systems, each cited at its name (MP2: "Smartassoc [97], NEMOx [109], SWAN [54], ... OpenCarrier [101]", 11 names and 11 brackets; µFork "Opal [..], Nemesis [..], Angel [..], and Mungi [..]"), or categories with 2-7 works each ("dense deployment of base stations (BS) [63, 41], dual-band ... [80], relays [65, 61, 21], and distributed antennas [51, 75, 60, 62]").
  3. A short description of one or two works, cited once, the next sentence uncited (FAST "Geriatrix is a tool ... [20]" then "Using Geriatrix, the authors demonstrated ..." uncited).
  4. An uncited positioning sentence: "These systems primarily focus on single-user perspectives while MP2 targets ..." (MP2), "Unlike µFork these approaches reintroduce multiple address spaces" (µFork), "NR-Surface uniquely implements the low power Rx ..." (NR-Surface), "Beaver presents a unique design ..." (Beaver). 5 of 5.
- **Works per sentence:** 1 per named system; 2-11 per category sentence (µFork unikernels 6, Beaver clock services 10, NR-Surface antenna arrays 7).
- **Related work repeats the intro**, often nearly verbatim with the same brackets: NR-Surface I1.3 equals related-work sentence 3 (plus [80]); µFork's related work re-cites Angel, Mungi, Nephele, KylinX and Graphene. 3 of 5. Beaver's related work is short (2 cited sentences with 8 and 16 works) because the background already did the job.
- **Recent-vs-classic.** "Recent works [45, 40]", "A recent metasurface, mmWall [25]" (NR-Surface), "Recent advancements including MuV2 [61]" (MP2): "recent" is followed by 1-2 works from the last 1-2 years.

## 5. Design, implementation, evaluation

Cited (all 5 papers):
- **Techniques adopted, at the name or right after "a technique known as X":** "a technique known as the Equivalent-Time Sampling [64]" and "matched filtering ... [66]" (NR-Surface); "we adopt GMM [64]", "Expectation-Maximization (EM) algorithm [69]", "Jensen-Shannon (JS) divergence [57]" (MP2); "prior snapshot algorithms [34, 60] that piggyback 'marker' information" (Beaver); "CHERI uses a sealing mechanism [Watson et al. (2023b)]" (µFork).
- **Standards and specifications:** 3GPP TS 38.104/38.133/36.213/22.261/38.901 (NR-Surface), "SATA [34] or NVMe [9]" (FAST), "the IETF draft of QUIC [59]" (MP2).
- **Tools, libraries, platforms, benchmarks and workloads, one bracket at each name:** srsRAN, GNURadio, MATLAB 5G Toolbox, HFSS; DPDK, XDP, CloudLab [14], YCSB, Cassandra; filefrag, blktrace, SQLite, Filebench; Mininet Wi-Fi [37], Mininet [51], MahiMahi [71], Steam [14], Monado [8], Redis [11]; Unikraft, tinyalloc, CheriBSD, Unixbench, FunctionBench. Mostly project homepages, or the tool's paper when one exists.
- **Baselines, each at its name in the baselines paragraph:** "MPQUIC [32, 60] with four state-of-the-art schedulers ...: minRTT ... [78], fully redundant (RE) [36], Earliest Completion First (ECF) [56], and XLINK [110]" (MP2); "CheriBSD [CheriBSD Contributors (2024)] ... and Nephele [Lupu et al. (2023)]" (µFork).
- **Hardware components whose datasheet values the design depends on:** NR-Surface cites about 15 datasheets ("MAVR-011020-1411 varactor diode [5]", "MCP6G03 [58] amplifiers", "USRP X300 series [30]", "RO4003C substrate [6]"); Beaver "COTS PCIe NIC [46]" and "DELL EMC PowerSwitch S4048-ON [1]".
- **Outside numbers used in a computation or comparison:** NR-Surface "NB-IoT Rx that consumes 75mW [43] ... on a single AA [4]", "typical clock drift <20 ns [7, 3]"; µFork "50% of functions taking less than 1s to execute [Shahrad et al. (2020)]"; Beaver "clock uncertainty range of 1–7 ms [13]"; MP2 "it consumes up to 750 mW when active and 25 mW when idle [68]", "5–13 W [66, 67]"; FAST "Both NVMe SSDs use a 16 KB page size [15,36]".
- **Claims that justify a design decision:** µFork "pointer tracking is a hard problem [Lu et al. (2016b)], as regular integers can be misidentified as memory references [Wang et al. (2017)]", "a major source of security vulnerabilities in commodity OSes [5 works]".
- **"Emulating prior work [15,28]" / "aligns with a production setup [15, 28, 50]"** (Beaver): an implementation that copies a known design cites it.

Never cited (all 5 papers): the paper's own results, design steps and numbers; commodity compute hardware in the testbed (Xeon CPUs, RTX 3070, ConnectX-4, Intel AX211, Asus APs in the implementation paragraph of MP2); kernel defaults ("the default maximum request size for the Linux kernel is 1 MB", "1023, which is the Linux default"); everyday commands and features (iw, iperf, Linux tc, eBPF, RSS, PTP, fallocate); language bindings (hiredis, tokio-rs, redis-py); the prototype's own URL (Beaver footnote 3); results discussion that names baselines already introduced.

Unsure: "NVMe SSDs offer 65,535 command queues, each capable of queueing 65,536 commands" (FAST §2.2) is an uncited spec number, although the spec [9] is in the reference list.

## 6. Placement inside a sentence

- **At the name, before any appositive** (5 of 5): "srsRAN [73], an open-source software implementation ...", "NVMeVirt [22], an SSD emulator", "Nephele [Lupu et al. (2023)], a virtualization-based approach", "Lamport's 'happened-before' relation [35]". For an expanded name with an acronym the bracket goes after the expansion, before the acronym: "Capability Hardware Enhanced RISC Instructions [..] (CHERI)".
- **One bracket per list item** in "such as A [..], B [..] and C [..]" and in category lists "including X [..], Y [..], and Z [..]" (5 of 5): µFork I2.4, B12.4 (5 categories, 5 brackets); NR-Surface I1.3; FAST I2.1 "various techniques [35], such as delayed allocation [23] and preallocation of data blocks [2]"; MP2 related work (11 brackets). In the last example the category word carries a pointer bracket and each item its own.
- **One bracket for a whole list** when the items are task types or uses whose sources overlap: Beaver I1.2 "For many tasks—deadlock detection, checkpoints and failure recovery, network telemetry, debugging ..., and many others [3–5, 8, 9, 17, 33, 37, 39, 52,54,55,58,60]" and B4.2 (at sentence end). Only Beaver does this (1 of 5). Treat per-item brackets as the default.
- **At the end of the borrowed clause,** before a following clause that is the authors' own consequence, verdict or extension (3 of 5): "constraints on OS design [Baumann et al. (2019)], and makes it fundamentally difficult to implement in SASOSes" (µFork B2.6); "abandon isolation [OSv Contributors (2016)], which raises security concerns" (I4.4); "duplicate the entire OS and application [3 works], which sacrifices lightweightness" (I4.6); "The optimal motion-to-photon latency should be 20 ms or less [52, 89–91, 103], which poses significant challenges ..." (MP2 I5.5); "also passes through SLBs [6 works], which still need to perform ..." (Beaver B3.2). Rule: if the sentence is "outside claim + own consequence", put the bracket at the end of the outside claim, not at sentence end.
- **Sentence end** when the whole sentence is the borrowed claim (5 of 5): FAST I1.1, I1.2; Beaver B2.3, B3.6; µFork B12.1.
- **After the phrase that names a body of work:** "We refer interested readers to prior work [15, 50]"; "various techniques [35]"; "extensive research has been conducted [5 works]". In the definition title: "(Consistent Snapshot [11, 56])".
- **Author-named works:** sometimes right after the name ("Sheriff et al. [83]", "Croitoru et al. [29]", MP2), sometimes at sentence end ("Sato proposed an online defragmentation tool for the Linux ext4 file system [35]", "Conway et al. empirically observed ... [4,5]", FAST). FAST once put it in the next sentence: "Zhu et al. proposed a scheme ...", then "This approach improved defragmentation time ... [42]". Both styles are acceptable; at the name is safer.
- **Several works for one claim share one bracket;** works for different items never share a bracket (5 of 5).

## 7. Repeats

- **Same paragraph, same work, different claim: cite again** (3 of 5): µFork B2.4 and B2.6 [Baumann]; B12.1 and B12.3 [Koldinger]; Beaver B2.10 and B3.2 (the same 6-work bracket on consecutive claims). Same paragraph, same claim continued: no (COVERED).
- **New section: cite again at the first mention** (5 of 5, most consistently in µFork). CHERI is cited in I6.1, B21.1, §3.4, §4 and §6 (with other works); Nephele in I4.6, I6.5, B18.1, two evaluation paragraphs and related work; Redis in I2.4, B4.8 and §5.1. Beaver re-cites [15, 50] in §2.1, §4, §6. NR-Surface re-cites the 3GPP specs [10, 13] in I3.2 and §4, and [15] three times for the same SNR claim (§4.2, §6.1, §7.5).
- **Exactly the same claim with the same citations in a later section** is repeated: µFork I3.3 and B20.3 "fast IPC [Vilanova, Blandford-Baker] and I/O [Belay]".
- **Later mentions that stay uncited:**
  - inside the same section after the first citation: µFork I6.3 names Redis and Nginx, cited in I2.4;
  - in contribution bullets: µFork I10.1 "with CHERI and Unikraft";
  - in roadmap sentences: µFork B1.4 "background on CHERI";
  - in results prose: "Redis uses fork and its on-demand CoW ...", after "Redis [Redis Contributors (2024)]" in the paragraph's first sentence;
  - in captions.
- **The first mention is not always the cited one** (3 of 5). When a technique is first named in an intro summary of the paper's own design, the citation waits until the section that explains or uses it: NR-Surface I4.4 "Equivalent time sampling is applied" is uncited and §4.2 "a technique known as the Equivalent-Time Sampling [64]" is cited; MP2 I4.1 "multipath QUIC" uncited, §3 "MPQUIC [59]"; MP2 I4.7 "Gaussian Mixture Modeling (GMM)" uncited, §4.2 "GMM [64]"; FAST I3.1 "NVMe protocol" uncited, §2.1 "NVMe [9]". Unsure whether a tool should copy this. Citing at the intro mention is not wrong, but these authors chose not to.

## 8. Kinds and numbers of works, by role

| role / reason | works | kind | evidence |
|---|---|---|---|
| FIELD, importance with domains or tasks (EXAMPLES) | 2-14, 1-3 per domain | systems papers mixed with product or company pages, workshop papers; classic and recent mixed (µFork I1.3: 2013 and 2021) | µFork I1.4 (7), Beaver I1.2 (14, including a news article on Ticketmaster double-selling), MP2 product pages |
| WORLD, deployment or practice (EVIDENCE) | 1-8 per claim | papers by the operators (Maglev, Ananta, Duet, Spanner), GitHub projects (Katran), engineering blogs (Meta PTP), product pages, standards, vendor briefs | Beaver B2.10 (6), I4.5 (4+8); NR-Surface B2.2 (GSMA report + 4 Qualcomm/MediaTek briefs) |
| WORLD number (NUMBER) | 1-5 | the paper or document that states the number | MP2 I5.2 (1), I5.5 (5); Beaver B5.3 (3) |
| PRIOR, named system (ORIGIN) | 1 per name; 2 when a conference and a journal version exist (KylinX) or two founding papers (CHERI) | original paper; for software without a paper, its homepage, wiki or commit | µFork I1.2, B18.1, B19.1 |
| PRIOR, approach or category (EXAMPLES) | 2-4 per approach; all known instances when there are few | systems papers; GitHub commits and patches when the "effort" is a project change | µFork I4.2 (2), I4.4 (1 commit), I4.6 (3); NR-Surface I1.3 (2-4 per category) |
| "recent studies show" (EVIDENCE) | 1-8 | measurement studies | FAST I2.4 (1 + 3 schemes); MP2 "Recent studies [33, 41, 46, 65, 79, 80, 110, 112]" (8) |
| PROBLEM stated as true of the field (EVIDENCE) | 1-5 | papers plus practitioner sources (blog "Unikernels are unfit for production", project wiki) | µFork I2.2 |
| TECH origin of a concept | 1 original paper; 2-3 founding papers for "first proposed in ..." | classic original papers | Beaver I2.2 (Lamport [35]); µFork B12.1 (3 papers from 1992-1994) |
| TECH pointer | 1-3 | original paper + textbook or survey | Beaver B4.10, B2.6 |
| USE tool or platform | 1 per item | homepage or tool paper; datasheet for hardware | 5 of 5 papers |
| CONTRAST baseline | 1 per baseline | the baseline's paper | µFork, MP2 |
| A belief held by practitioners | 4 | vendor FAQs and forum posts | FAST "Most researchers and SSD manufacturers initially claimed ... [10, 12, 39, 41]" |

- Non-paper sources are common in all 5 papers: about 30 URLs in µFork (GitHub commits, project homepages, a blog), about 30 datasheets, product pages and specs in NR-Surface, about 20 product pages in MP2 (including Amazon and eBay listings for radio prices [3, 4, 10] and Wikipedia for "a linear combination of Gaussian distribution is also Gaussian distributed [16]"), forum posts and vendor FAQs in FAST.
- "State of the art" baselines: the paper describing the baseline, 1 each.

## 9. Anything else

- **Abstract:** 0 citations (5 of 5). **Acknowledgments:** 0 (2 papers have them).
- **Captions:** no citations in the captions of the arXiv-HTML papers (NR-Surface, µFork). The PDF packs mix body text into caption lines, so I cannot judge them.
- **Footnotes:** cited when they state an outside claim. Beaver footnote 6 "SLB stacks that are heavily optimized for minimal processing latency and jittering [15, 18, 22, 63]"; footnote 9 "originally absent in [50]". Footnotes with own clarifications, trivia or the prototype URL are uncited (Beaver footnotes 1, 2, 3, 7; µFork's POSIX-process footnote).
- **Self-citations** (3 of 5): as the origin of a term (FAST I2.7 [18]), in context lists (Beaver [37, 58-62]), and unrelated self-citations for generic claims (MP2 "containerized cloud [28, 98, 99]", "RSSI strikes a balance ... [102]"). A tool cannot and should not reproduce the last kind.
- **Standards are cited as documents** with the TS number and version (NR-Surface), several specs for one requirement (2 per requirement).
- **Two versions of one draft are cited separately** (MP2 [59], [60]): the version used for the implementation, and the current one for the baseline.
- **A named math or statistics technique** is cited with a reference paper (GMM [64] review, EM [69] tutorial, JS divergence [57]) even though it is textbook material (1 of 5, MP2). NR-Surface cites a textbook for matched filtering [66].
- **Definition boxes** cite their source in the title: "(Consistent Snapshot [11, 56])".
- **Numbers the paper derives itself** (estimates, back-of-envelope) are uncited even when they rest on cited inputs: MP2 "we estimate that each AP can reliably serve up to three users", after "modern Wi-Fi [7]".

---

# Part C: comparison with the current rules

## Rules my papers contradict, or cases the rules miss

- **Rule: "Inside [an own-content] sentence only an outside name, technique or category gets a slot."** What my papers do: own-design sentences also cite an imported requirement or an outside fact or claim the design rests on.
  - NR-Surface I3.2 "tackles the challenges imposed by the NR standard ...: (i) 260ns timing synchronization with the BS [10, 13] and (ii) in-time metasurface reconfiguration following the beam management procedure [12, 11]" (requirements from 3GPP specs).
  - Beaver I4.5 "Relying on two features found in all of today's largest cloud data centers: (a) Layer-4 Software Load Balancers (SLBs) that interpose on a subset of inbound traffic [15, 28, 49, 50] and (b) servers with low time strata or otherwise stable clocks [8 works]".
  - µFork I3.3 (a requirement sentence) "a single address space is critical to the performance advantages which have been exploited for fast IPC [2 works] and I/O [1]".

  Allow claim, fact and standard-requirement slots inside own sentences when the clause states something about the world or a standard. Seen in 3 of 5 papers. Sure.

- **Rule: prior_work ("existing approaches", "many systems ...") gets the named works it stands for plus search-found related works, up to 5.** Two contradictions.
  - (a) Umbrella sentences whose instances are cited in the next sentences stay uncited: µFork I4.1 "Over the past decades, several solutions to this problem have been proposed, yet all trade off ..." (I4.2-I4.6 cite each); µFork B15.1; Beaver I1.1 / B4.1 "... is a powerful tool" (the next sentence cites 14 or 6 works); Beaver B4.9 "The seminal Chandy-Lamport algorithm was the first ..." (B4.10 cites "the original paper [11]"); NR-Surface I2.1; MP2 I1.1. Seen in 4 of 5 papers. New rule: if the same paragraph or subsection cites the instances in the next 1-5 sentences, the umbrella phrase gets no slot. Fairly sure.
  - (b) An unnamed approach described by what it did cites exactly the works that did it, not search-found representatives. µFork I4.4 "Other efforts abandon isolation [OSv Contributors (2016)]" cites a GitHub commit; I4.6 "Other attempts have leveraged virtualization hardware ... [Lupu, Zhang, Tsai]" cites the same 3 systems that background §2.3 and related work discuss by name; NR-Surface I1.3's three approaches. Seen in 3 of 5 papers. A search-filled list would bring in look-alike works the paper never discusses. Prefer the works the paper itself names elsewhere (the "paper's own pool"). Sure.
  - (c) Count: in related work, "body of work" phrases get 5-8 works: NR-Surface "extensive research has been conducted [5]", "Another line of research [7]"; Beaver "large array of classic distributed snapshot algorithms [8]"; MP2 "Recent studies [8]"; µFork "attracted significant research efforts [6]". Seen in 4 of 5 papers. The cap of 5 is below what these authors write. Medium (the cap may still be the right trade-off for precision).

- **Rule: "A phrase that only points back to works the previous sentence cited ('these methods') gets no slot."** Mostly confirmed (µFork B18.4 "These 'OS-as-a-process' approaches come with limitations", I5.2 "Unlike existing approaches"). Exception: when the back-pointer selects a subset, or attributes a new claim or hypothesis to those works, the authors cite the subset. FAST I2.5 "However, these studies ... hypothesized that its primary cause is request splitting ... [13, 31]" (I2.4 cited [4], [13, 31, 42]); µFork B17.4 "Some of these works also do not implement any form of isolation ... [Kivity et al. (2014), Fried et al. (2024)]". Seen in 2 of 5 papers. Medium.

- **Rule: "a mere mention of a name is cited ... its first mention in the paper and in each further section".** Two contradictions.
  - (a) Everyday names used in passing are never cited: copy-on-write (µFork I3.6), Bash (B4.2), vfork/spawn (B17.1), x86-64 fs/gs (B16.7), Linux kernel (FAST I3.5), Amazon SNS as a hypothetical example (Beaver I2.5), iperf, Linux tc, eBPF, RSS, PTP (Beaver §6-7), hiredis, tokio-rs, redis-py (MP2 §5), and commodity CPUs, GPUs and NICs in testbeds (Beaver, MP2, FAST). Seen in 4 of 5 papers. A name is cited when the paper uses it as an artifact, compares with it, describes its design, or offers it as evidence for a claim (µFork cites Redis, Nginx and Apache because they show fork's popularity). Fairly sure about the pattern, unsure where exactly the border lies; a "well-known everyday item" test would need a list or a judge.
  - (b) The first mention is not always the cited one. When a technique is first named in the intro's summary of the paper's own design, the citation is deferred to the section that explains or uses it: NR-Surface I4.4 "Equivalent time sampling is applied ..." uncited, §4.2 "a technique known as the Equivalent-Time Sampling [64]"; MP2 I4.1 "multipath QUIC" uncited, §3 "MPQUIC [59]"; MP2 I4.7 "Gaussian Mixture Modeling (GMM)" uncited, §4.2 "GMM [64]"; µFork I3.6 "copy-on-write" uncited, §3.8 "Copy-on-Write (CoW) is a common optimization ... [Kulkarni et al. (2012), Smith and Jr (1988)]". Seen in 3 of 5 papers. Citing at the intro mention is not wrong, but it is not what these authors do. Low-medium.

- **Rule: "every 'Name:' label" is cited.** Run-in paragraph labels were never cited: 0 of 9 in background ("NR beam management procedure.", "NB-IoT.", "Software Load Balancers (SLBs).", "The path of packets in public clouds.", "(U1) fork + exec ..."), 0 of 5 related-work topic labels, and the evaluation label "Mininet Wi-Fi Emulation Testbed: Our emulation testbed is based on Mininet Wi-Fi [37]" carries its citation in the body, not on the label. Seen in 4 of 5 papers. None of my labels names one specific prior system, so this may not contradict the rule for "SystemX:" labels. For topic or category labels the citation belongs in the first body sentence. Medium.

- **Rule: "A general term or a category is cited once in the paper, where it first stands."** Categories and claims are cited again in later sections, especially in related work, often with the same bracket.
  - µFork cites "unikernels [6 works]" in B12.4, in related work and in §4.5, and "fast IPC [..] and I/O [..]" in both I3.3 and B20.3.
  - Beaver cites the SLB family [15, 21, 22, 43, 50, 63] in B2.10, B3.2 and related work.
  - NR-Surface I1.3's category list reappears in related work with the same brackets.

  Seen in 3 of 5 papers. Sure. At least allow a category to be cited again in related work and wherever a sentence takes the claim again.

- **Rule: claim gets 1-3 works; fact gets 1; caps of 3 / 5 / 7 per slot.** Authors cite more.
  - Deployment and practice claims: Beaver B2.10 and B3.2 have 6 each, I4.5 has 4 + 8; µFork I2.2 has 5; NR-Surface B2.2 has 5.
  - Numbers: MP2 I5.5 "20 ms or less [5 works]"; Beaver "±100 ppm ... [13, 25, 36, 38, 44]"; Beaver B5.3 "10–50% [21, 22, 50]"; NR-Surface "<20 ns [7, 3]".
  - Single slots above 7: Beaver I1.2 (14, a task list ending "and many others"), Beaver "clock services [10]", MP2 "Recent studies [8]".

  More than 3 for a claim in 4 of 5 papers; more than 7 in one slot in 2 of 5. The caps are a precision choice, but a claim about industry deployments typically gets 3-6. Medium.

- **Rule: a claim is written only when a quote from the work's abstract says it; a fact only when a paper's quote states that number.** Many evidence sources in my papers have no abstract, or carry the evidence only in the body:
  - vendor product briefs (NR-Surface B2.2, Qualcomm/MediaTek);
  - an industry report (GSMA [8]);
  - a practitioner blog and a project wiki (µFork I2.2);
  - forum posts and vendor FAQs as the source of a belief (FAST "SSD manufacturers initially claimed ... [10, 12, 39, 41]");
  - product spec sheets for numbers (MP2 "5–13 W [66, 67]", "750 mW ... [68]");
  - datasheets (NR-Surface "75mW [43]", "AA [4]");
  - an engineering blog (Beaver "Meta PTP [42]");
  - deployment facts from the body of operator papers (Maglev, Ananta).

  Seen in 5 of 5 papers. The abstract-quote test will miss most WORLD and NUMBER citations. Allow body or page quotes and non-paper sources for claim, fact and name slots. Sure about the pattern, unsure how to verify it cheaply.

- **Rule (technique): 1 work, its origin.** The authors often cite an accessible reference or a system that uses the technique instead:
  - "a technique known as the Equivalent-Time Sampling [64]" is cited to an NI product document;
  - "Direct Server Return (DSR) [15, 50]" to two load-balancer papers that use it;
  - matched filtering to a textbook [66];
  - Zygote pre-warming to SOCK [Oakes] and to FaaSnap/Fireworks;
  - Copy-on-Write to two papers on CoW for fork, 2 works.

  Seen in 4 of 5 papers. Accepting "a standard reference that describes it" when the origin is obscure would match them. Medium.

- **Rule (name): 1 work.** Two works occur when a system has two defining papers (KylinX conference + journal, B18.1; CHERI [Watson 2015, Woodruff 2014], I6.1 and B21.1; "MPQUIC [32, 60]", a paper + the IETF draft) and for an author pair with two papers ("Conway et al. ... [4,5]"). Seen in 3 of 5 papers. Low-medium: allow up to 2.

- **Missing case: pointer citations.** "We refer interested readers to prior work [15, 50] for full details" (Beaver B2.6) and "the original paper [11] or a distributed systems textbook [33,56]" (B4.10). Here "prior work" means the specific works the paragraph is about, not a search-filled set. "The original paper" gets the origin, "a textbook" a textbook. Seen in 1 of 5 papers. Medium.

- **Missing case: the first body sentence after a technique's subsection heading** gets the origin citation even though the intro cited it already, and the explanation sentences after it get none (µFork B21.1 to B21.4; B16.1 to B16.2). This is consistent with "first mention in each further section", so a confirmation, but the rules do not say the follow-up explanation sentences must stay uncited unless they add a new claim (µFork B21.5 cites [Filardo, Patel] for a new claim). Fairly sure.

- **Missing case: definition environments** cite their source in the title: "(Consistent Snapshot [11, 56])" (Beaver B4.6). Seen in 1 of 5 papers. Low.

- **Missing case: footnotes.** "Footnotes are cited" holds only for footnotes that state an outside claim (Beaver footnote 6 [15, 18, 22, 63], footnote 9 [50]). Own clarifications, trivia and the prototype URL footnote are not cited (Beaver footnotes 1, 2, 3, 7; µFork's POSIX footnote). Seen in 2 of 5 papers. Probably already covered by the own-content rule.

## Rules my papers confirm

- No citation for results, design, contributions, roadmaps or claims to be first: 0 of 12 roadmap and 0 of about 75 pure own sentences cited (5 of 5 papers).
- Verdicts on works just described stay uncited: µFork B18.4-B18.6, B19.2; NR-Surface I1.4; FAST related work "they did not conduct an in-depth analysis" (5 of 5).
- The introduction of a list whose items come next gets no slot: µFork B3.1 "whose uses typically match the following patterns:", I7.1 (2 of 5).
- One slot per list item for names and for categories with their own literature: µFork I2.4, B12.4; NR-Surface I1.3; FAST I2.1; MP2 related work (5 of 5).
- A general claim illustrated by a list of its own subject gets one slot: Beaver I1.2, B4.2 (1 of 5).
- name: 1 work, the introducing paper or the official page; product and company pages are fine (Zero Latency VR [18], Redis homepage, srsRAN page) (5 of 5).
- authors ("Sato proposed ...", "Park and Eom argued ...", "Sheriff et al. [83]"): 1 work (2 of 5).
- study ("recent studies have revealed ... [4]"): 1 when singular in substance (FAST).
- Never in the abstract (5 of 5), the acknowledgments (2 of 2), or the captions of the HTML papers (2 of 2).
- A work is cited again in the same paragraph only when the sentence takes a different claim from it (µFork B2.4/B2.6, B12.1/B12.3), and again at the first mention in each later section (µFork CHERI, Nephele, Redis; Beaver [15, 50]; FAST [7]) (4-5 of 5).
- No re-citation for later mentions in the same section, contribution bullets, roadmaps and results prose (µFork I6.3, I10.1, B1.4).
- Anchors at the name, the term, or the end of the borrowed clause before the authors' own consequence clause (µFork B2.6, I4.4, I4.6; MP2 I5.5; Beaver B3.2) (5 of 5).
- Facts whose source only the author knows are left unsourced rather than invented (Beaver B2.8 "∼7–20" SLBs; MP2 I5.3 "140/80 Mbps"). Listing them for the author, as the tool does, is right.
