# Group 9 memo: Task BODY (design, implementation, evaluation, discussion)

Papers (each read whole):

| paper | venue | kind | body sentences labeled | cited | uncited |
|---|---|---|---|---|---|
| 2501.04250 Publish on Ping | PPoPP 2025 | algorithm + evaluation | 89 | 15 | 74 |
| 2304.07081 Chop Chop | OSDI 2024 | system + large evaluation | 163 | 31 | 132 |
| 2503.01801 TUNA | EuroSys 2025 | system + measurement | 66 | 17 | 49 |
| 2408.14090 GPU-to-GPU interconnects | SC 2024 | characterization study | 222 | 38 | 184 |
| total | | | 540 | 101 | 439 |

All 101 cited D/M/E/X sentences are labeled. Uncited sentences were labeled when they name an
outside system, tool, library, dataset, hardware product or technique, or state a fact the
authors did not measure. Notes on the packs:
- Chop Chop's section 2 ("Atomic Broadcast") is tagged design but is background; one of its
  headings carries a citation ("Properties [13]") that covers four definition sentences.
- In 2408.14090, section VI (network noise) is tagged design but is evaluation, section VII
  "State of the Art" (D29-D33) is related work, and the artifact appendix (D34-D64) is tagged
  design too. I kept the ids as given and say where it matters.
- TUNA E4.2 ends "a good candidate for autotuning ." with a space before the period: probably a
  citation lost in rendering. I counted it as uncited (MISSING).

Overall counts. Cited sentences by `why`: ORIGIN 28, USE 20, EVIDENCE 18, PRECEDENT 11,
EXAMPLES 8, BASELINE 6, CONTRAST 5, POINTER 4, NUMBER 1. Works per cited sentence: 1 work in
59 of 101, 2 in 23, 3 in 6, 4 in 7, 5 or more in 6. Uncited by `why`: REPEAT 271, HOUSEHOLD
69, COVERED 48, COMMON 25, OWN 9, GENERIC 5, MISSING 5, FORWARD 5, HEDGED 2.

---

## 1. What is cited in the body sections, and what never is

The body is cited much less densely than the introduction: 101 of 540 labeled sentences.
Measured against every D/M/E/X sentence it is 101 of 1392 (15/205, 31/465, 17/320, 38/402).
What does get cited, in order of frequency:

**a. A building block or technique the design uses, at the place where it is introduced.**
That is often a small "Background:" paragraph inside the design. 4 of 4 papers. 1 work,
usually the origin paper, sometimes a standard or the authors' tutorial of choice.
- Chop Chop D21.1 "Chop Chop makes use of multi-signature schemes [38]" (1983 origin paper);
  D48.1 "Chop Chop uses Merkle trees [58] to hash batches" (Merkle 1987); D22.2 "BLS
  multi-signatures [10]"; D14.2 "indexed directory [2]" (a tutorial, not the first work).
- TUNA D5.3 "We implement this policy using Successive Halving [Jamieson and Talwalkar
  (2015)], a well-known multi-fidelity policy." It is cited even though "well-known".
- 2408.14090 E37.2 "edge forwarding index [31]"; E41.3 "the Rabenseifner algorithm, with a
  ring reduce-scatter followed by a ring allgather [33]".
- Exceptions (named technique, no citation): Chop Chop D56.3 "akin to Nagle's buffering
  algorithm for TCP"; TUNA D4.2 "we leverage multi-fidelity sampling" (the concept is never
  cited, only the policy in D5.3); TUNA D14.1 "one-hot encoding"; TUNA D15.5 random forest is
  cited, but for a claim about its properties ([Segal (2004)], a technical report), not to its
  origin.

**b. Workloads, benchmarks, datasets and testbeds, where they are chosen in the setup.**
3 of 3 papers that have workloads. One citation per name.
- Publish on Ping E1.3: "Brown's (a,b)-tree (ABT) [Brown (2017)], ... (DGT) [David et al.
  (2015)], the Harris-Michael list (HML) [Michael (2004)], a lazy list (LL) [Heller et al.
  (2005)], and a hashtable (HMHT) based on HML". The derived HMHT is uncited.
- TUNA E4.3 "TPC-C [..], and TPC-H [..] as in prior work [..], and additionally evaluate
  epinions [..], and mssales" (mssales was cited to a web page in the intro and is not
  re-cited); E13.1 "YCSB-C [Cooper et al. (2010)]"; E11.1 "CloudLab [Duplyakin et al.
  (2019)]".

**c. Baselines, in the setup paragraph or list** (question 2).

**d. Precedents for methodology choices**: "as in prior work [x]", "we follow methodology from
[x]", "similar to the one in [x]", "as suggested in the documentation [x]" (question 4).
11 sentences, 4 of 4 papers.

**e. Evidence for claims inside design rationales.** 18 EVIDENCE sentences, 4 of 4 papers,
mostly 1-2 works.
- Publish on Ping D12.3 "In practice, signal delivery occurs in bounded time, as demonstrated
  by prior signal-based techniques [5 works] and verified by studies on the timeliness of
  signal delivery [1 work]."
- Chop Chop D6.2 "The well-known strategy of batching ... is ... effective at amortizing the
  agreement cost ... [17, 67]"; D17.1 "Authenticating a batch ... is a computationally
  intensive task for a server [17, 70]"; D22.1 "s can be verified in constant time ... [10,
  56]".
- TUNA D15.5 "random forest regressor ... as it has been shown to satisfy all of these
  properties [Segal (2004)]".

**f. Contrasts in the design**, re-naming the works the design differs from (5 sentences, 2
papers). Publish on Ping D25.4 "This approach contrasts with techniques like neutralizing in
NBR [..] or ejecting in PEBR [..] and HP-BRCU [..]"; D26.2 "Unlike ... Qsense [..]"; TUNA
D12.6 "while such predictive approaches have been utilized for performing outlier detection
[2 works], they have not been used ...".

**g. Hardware products, but only in the characterization paper**, where the hardware is the
subject: 2408.14090 D3.1 "GH200 Grace Hopper Superchip [15]" (whitepaper), D6.1 "NVIDIA A100
TensorCore GPUs [19]", D9.2 "AMD MI250X GPUs [22]", D4.2 "Dragonfly topology [16] ...
Slingshot-11 network [12, 17]", D7.4 "Dragonfly+ [20]", and the systems' web pages (D2.2,
D2.4, D8.2).

**Never cited** in these sections (0 citations in every class below, 4 of 4 papers):
- The paper's own results, and the baselines and tools named in results text: 0 of 93
  RESULT sentences naming an outside system.
- Captions: 0 of 54 caption sentences naming outside things, and no caption in the four
  papers carries any citation.
- Programming languages (Rust, Python, C++14, Java); operating systems (Linux, Ubuntu 20.04);
  protocols (TCP, UDP); everyday tools and APIs (scp, numactl, Slurm, sbatch, pthread_kill,
  POSIX signals, MPI_Wtime, LD_LIBRARY_PATH, environment variables).
- Cloud providers, regions and instance types in the evaluation (AWS c6i.8xlarge, t3.small,
  OVH, Azure centralus, D8s_v5 in the evaluation); CPUs (Intel CascadeLake, Skylake SP, Xeon
  Platinum 8375C, Xeon 8358, AMD EPYC 7A53); NICs and buses (Cassini-1, Connect-X6, PCIe
  Gen4).
- Metrics and statistics (CoV, relative range, goodput, percentile latency, interquartile
  range), and the authors' own parameter choices.
- Boxed observations and takeaways: 2408.14090 has 8 "Observation N" boxes and TUNA has 4
  takeaway bullets in its motivation; none is cited.
- The artifact appendix of 2408.14090: 0 citations in 30+ sentences naming Python, numpy,
  pandas, seaborn, Slurm, MPI, NCCL and Frontier.

**Discussion sections** are nearly bare: 1 cited sentence out of the X sentences of 2 papers.
That one is TUNA X2.2 "This is something that has been studied in economics [5 works]": an
outside field's literature, 5 works cited nowhere else. 2408.14090's discussion (X1-X2)
cites nothing.

**Implementation sections** cite only what the implementation takes from outside, and not the
plumbing: 3 cited M sentences in 2 papers.
- Chop Chop M2.2 names six Rust crates with versions (tokio, rayon, serde, blake3,
  ed25519-dalek, blst). None is cited; only the standards they implement are ("EdDSA
  signatures on Curve25519 [39]", "BLS12-381 curve [12]").
- TUNA M1.2 cites SMAC plus a study that says it is better; M1.3 cites the authors' own
  Nautilus and MLOS papers.

## 2. Baselines

**Where.** Every baseline is cited once at its name where the setup introduces it: in the setup
paragraph (Publish on Ping E1.1) or in a list of baselines, one item each (Chop Chop E4.1-E6.1).
6 of 6 baseline-introducing sentences, 3 of 3 papers with baselines.
- Publish on Ping E1.1 cites the benchmark's source and each algorithm at its name: "Hazard
  Pointers (HP) [Michael (2004)], Hazard Eras (HE) [Ramalhete and Correia (2017)], NBR+ [..],
  IBR and EBR (RCU-style as in IBR) [Wen et al. (2018)]". The extra comparison in the
  appendix is cited at its name too, with the newer full version of the work: E2.2 "the
  recent Crystalline [Nikolaev and Ravindran (2024)] algorithm".
- Chop Chop: the lead sentence E3.1 names HotStuff and BFT-SMaRt bare (FORWARD), and the list
  items cite them: E4.1 "HotStuff [79]: ...", E5.1 "BFT-SMaRt [9]: ..., similar to PBFT
  [17]", E6.1 "Bullshark [68] with ... Narwhal [25]". The derived baseline
  "Narwhal-Bullshark-sig" (E7.1) is uncited.
- TUNA's baseline is a methodology. E3.1 "we compare against the sampling technique used in
  prior state-of-the-art works [4 works]": the tuners from the paper's own pool.

**A second, different citation for the code.** Chop Chop E8.2 "We evaluate Chop Chop on top of
the same implementations of HotStuff [21] and BFT-SMaRt [20]". Those are GitHub repositories,
cited two sentences after the papers. 2408.14090 does the same for its tools: E5.1 "NCCL [8,
24] ... RCCL [9, 25]" gives a product page plus a repository for each.

**How often again.** Results, captions and baseline-description paragraphs never re-cite:
- 0 of 93 RESULT sentences naming a baseline or tool; 0 of 54 captions.
- The paragraph that describes a baseline after the list is bare too: Chop Chop E9.1-E9.4
  ("Servers in Narwhal scale out following a primary-workers model ...") and E10.3 (the
  baseline's default 500 KB batches).
- A baseline or a competing work is re-cited only when the sentence takes something new
  from its paper:
  - Publish on Ping cites HP-BRCU (a competitor it does not run) three more times in the
    evaluation: E9.4 for a finding
    ("first shown by Kim, Jung and Kang in HP-BRCU [..]"), E10.1 for an experiment followed
    ("similar to the one in [..]"), E12.1 for a description of what it does.
  - Chop Chop E21.3 "We reproduced Narwhal-Bullshark's original experiments [68]".
  - Counter-case: Chop Chop E35.2 "which matches their non-authenticated evaluation" takes a
    result from the Narwhal paper and is not re-cited.

## 3. Household names and hardware: where the line is

69 HOUSEHOLD labels, none cited. The line I see:

| class | cited? | evidence |
|---|---|---|
| language, OS, protocol, shell tool, scheduler | never | Rust (Chop Chop M2.1), Python (TUNA M1.1), Linux/Ubuntu (Chop Chop E22.4, PoP E3.1), TCP/UDP (Chop Chop M4.1-M4.6), Slurm (2408.14090 E9.1, D23.7, D43.2), scp, numactl |
| MPI implementations | never as names | MPICH (2408.14090 E10.1, E10.2, E43.3), UCX (E10.4, in the same sentence as cited GDRCopy) |
| MPI implementation, for a claim about how it works | yes, to its source code | E43.4 "Open MPI runs the allreduce on the host [34]" (a GitHub source file) |
| cloud instance types, regions, providers in the evaluation | never | c6i.8xlarge, t3.small, OVH, AWS regions (Chop Chop E11.1, E18.1, E22.1-E22.3), Azure centralus (TUNA E10.1) |
| cloud product docs when variability of that product is the paper's subject | yes, in the background only | TUNA cites Standard_D8_v5 and SSDv2 docs in §3.2, but not in its evaluation setup E2.2 |
| CPUs, NICs, buses of the testbed | never | Intel CascadeLake (PoP E2.1), Xeon 8358 next to a cited A100 (2408.14090 D6.1), EPYC 7A53 (D9.1), Cassini-1 (D4.1), PCIe (D6.4), InfiniBand HDR (D7.1) |
| GPUs and interconnects that are the object of study | yes, to vendor whitepapers | GH200 [15], A100 [19], MI250X [22], Dragonfly [16], Dragonfly+ [20], Slingshot [12, 17] |
| libraries listed as dependencies | no | Chop Chop's six crates (M2.2); Folly is named 4 times in Publish on Ping and never cited (E1.2) |
| a library whose role the sentence explains or justifies | yes | mimalloc (PoP E3.3: cited in the sentence that says why it fixes the problem, after two bare mentions), jemalloc cited even as the rejected option (E3.2), psutil as the source of all metrics (TUNA D14.2, GitHub URL), GDRCopy (2408.14090 E10.4) |
| application systems under test | mixed | PostgreSQL cited once in TUNA's intro (to POSTGRES 1986), not in the evaluation; Redis and NGINX never cited |

So a name is cited when the paper takes something specific from it: its design, its numbers,
its behaviour, or its role as the object of study. It is left bare when it is just the
platform the work runs on. In the characterization paper the GPU products themselves are the
subject, so their whitepapers are cited. A CPU in the same sentence is not (D6.1).

## 4. Borrowed techniques and precedents in the design

**Cited at the place where the technique is introduced. The sentences that explain it next
are bare.** 48 COVERED labels; 4 of 4 papers.
- Chop Chop D48.1 [58], then D48.2-D48.4 bare (how Merkle proofs work). D17.2 "Red Belly
  [22] and Mir [70] showed ...", then six bare sentences (D17.3-D19.1) on pooled
  verification. D8.1 "batching is orchestrated by a broker as follows [25]", then three bare
  sentences.
- Publish on Ping D22.2 "Hazard Eras [..] has similar interface ...", then four bare
  sentences (D22.3-D22.6).
- 2408.14090 E37.2 [31], then the definition E37.3 bare. In the system description, each
  hardware cite is followed by bare spec sentences (17 COVERED in §II).

**The citation goes on the sentence that introduces the thing, not always on its first
mention.** 5 cases in 4 papers:
- Publish on Ping: mimalloc is bare in E3.1 and E3.2, cited in E3.3. Hazard Eras is bare in
  D22.1, cited in D22.2.
- 2408.14090: D2.1 "Alps is a 270 PFlop/s supercomputer ..." is bare; D2.2 "It is deployed
  by CSCS [13]" cites the system's web page.
- TUNA: D4.2 "we leverage multi-fidelity sampling" is bare; D5.3 cites the concrete policy.
- Chop Chop: E3.1 names the baselines bare; the list items cite them.

**The paper's core building blocks are not re-cited in the design.** Publish on Ping builds on
hazard pointers and EBR. They are cited 8 or more times in the intro and background, then
named in about 30 design sentences without a citation (D4.1-D9.5, D23-D33). They are cited
again in the evaluation setup (E1.1). Chop Chop's "Atomic Broadcast" is cited in D1.1 [18],
then named bare in about 20 design sentences.

**Re-citation within the design happens when the sentence takes something new:**
- Chop Chop BLS: D22.1 is evidence ("verified in constant time [10, 56]"), D22.2 is use
  ("Chop Chop uses BLS multi-signatures [10]").
- Chop Chop Ed25519: D12.6 is a size example ("2 × 32 B using Ed25519 [8, 39]"), D32.4 is
  the scheme used ("We use Ed25519 [39] ... and BLS12-381 [12]"), M2.2 is the implemented
  standard.
- Publish on Ping: the contrast works NBR and PEBR are bare in D3.2 (the short overview
  section 3) and cited in D25.4 (section 4), where the sentence describes their mechanism.

**"Following / as in / similar to [x]": 1 work. "Prior works": 3 works.**
- A named or singular precedent always gets exactly 1 work: 10 of 10. The cases:
  - PoP E3.2 "as suggested by Brown et al. [x]"; PoP E10.1 "similar to the one in [x]".
  - TUNA D10.3 "as in prior work [x]"; TUNA E13.6 "we follow methodology from [x]"; TUNA
    E2.4 "as in OtterTune [x]"; the "as in prior work [x]" part of TUNA E4.3.
  - 2408.14090 E2.4 "[23]" (a reporting method); 2408.14090 E39.2 "as suggested in the
    documentation [32]".
  - Chop Chop E20.3 "TCP buffer sizes [36]" (a vendor guide); Chop Chop E21.3.
- A plural "prior works" phrase gets 3 works from the paper's own pool: 2 of 2. TUNA D2.3
  "Similar to prior works [3]"; Chop Chop D40.6 "closely resembles prior batch-based Atomic
  Broadcast implementations [25, 68, 33]" (the same three as the intro's mempool cite).
- Once the phrase is left bare: TUNA E3.6 "evaluated for 5 minutes (as in prior work)"
  (MISSING).

## 5. Numbers and facts in these sections

**Sourced:**
- Specification numbers of a standard or product, at the name, once:
  - Chop Chop D12.6 "(2 × 32 B using Ed25519 [8, 39]) ... a signature (64 B)"; D32.4
    "Ed25519 [39] ... (32 B public keys, 64 B signatures) and BLS12-381 [12] ... (192 B
    uncompressed signatures)".
  - 2408.14090: whitepaper at the product, then the specs in the next sentences bare (D3.1
    then D3.2-D3.3, D9.2 then D9.3-D9.6).
- A theorem (Chop Chop D7.1, footnote: "cannot be achieved with a bit complexity smaller than
  Θ(n²) [28]").
- A prior work's parameter (PoP E4.1, footnote: "The NBR [x] authors used retire list of
  32K").
- A forecast (PoP D12.4 "an order of magnitude faster with user space IPIs [Mehta (2021)]",
  talk slides).
- A hardware behaviour taken from another study (2408.14090 E14.4 "disabling SDMA enables
  GPUs to use more than one Infinity Fabric link at a time [5]"; E41.4 "four edge-disjoint
  bidirectional rings [22]").
- A tool's behaviour, sourced to its code: 2408.14090 E43.4 [34] and D30.4 "Because GPCNet
  allocates buffers on host memory [43]" (the repository, after D30.3 cited the GPCNet paper).

**Bare (5 of 5 such facts):**
- Prices and provider behaviour: Chop Chop E19.6 "21 TB at 0.08 USD per GB"; E19.4 "OVH is
  one of the few cloud providers with enough peering with AWS ... without charging for egress
  bandwidth"; E35.4 "AWS upload bandwidth is half the stated download bandwidth".
- Site policies: 2408.14090 E60.2 "users can only run jobs using up to 256 nodes"; E60.7.
- Specs reused later in the evaluation are not re-sourced: 2408.14090 E13.6 "four 200 Gb/s
  links (see Fig. 1(b))", E38.2 "each IF link has a 400 Gb/s bandwidth", E38.4 "each GCD on
  the MI250X GPUs has the same injection bandwidth as one A100 GPU".
- A baseline's defaults: Chop Chop E10.3 "the remaining parameters are the default ones,
  e.g., 500 KB batches".
- Parallel facts are cited unevenly. 2408.14090 gives each system's Top500 rank: D5.1 cites
  Top500 [2], D2.1 and D8.1 do not. Alps's instability is bare in E57.5 and cited to the
  operator page in E60.6.

**General claims in design rationales are often bare** (25 COMMON):
- Publish on Ping D15.2 "concurrent data structures tend to scale negatively as the number of
  threads grows beyond the number of CPUs"; D14.4 "modern schedulers are (somewhat) fair".
- Chop Chop D11.2 "signatures are among the most CPU-intensive items in the standard
  cryptographic toolbox".
- TUNA D16.4 "training random forest regressors is cheap"; E13.2 "Redis is often chosen to
  minimize latency".
- 2408.14090 D17.1-D17.4: four sentences on InfiniBand service levels and virtual lanes,
  with no citation to the specification.

Claims I would flag as MISSING (5): Chop Chop M9.4 (an impossibility claim: agreement without
synchrony needs infinite memory); TUNA E3.6 (bare "as in prior work"), E4.2 (the citation
apparently lost), E15.2 (the Wikipedia page-view data source), X3.4 (transfer of the surrogate
model, a known technique).

## 6. Captions, tables and footnotes

- **Captions: never cited.** 0 of 54 caption sentences naming outside things, 4 of 4 papers,
  and no caption carries a citation of any kind. Examples: Chop Chop D80.2 "an underlying
  instance of Atomic Broadcast such as BFT-SMaRt or HotStuff"; TUNA E34.2 "tuned PostgreSQL
  configs running TPC-C on bare-metal CloudLab Nodes"; PoP E15.1 "Hash Table with Harris
  Michael List (HMHT)". (The intro-level caption of TUNA's Figure 1 does cite three works,
  but that is outside my sections.)
- **Tables:** none of the body tables is rendered in the packs.
- **Footnotes: cited when they carry a fact taken from a work.** 2 of 6 body footnotes:
  PoP E4.1 (a prior paper's parameter) and Chop Chop D7.1 (a lower bound). The other four
  carry no citation: environment-variable instructions (2408.14090 E21.1, D19.1), a claim
  about the literature (Chop Chop D9.1 "In the literature, servers usually play the role of
  brokers", GENERIC), and an own design note (D9.2).
- **A heading can carry a citation:** Chop Chop "## 2 Atomic Broadcast > Properties [13]"
  covers the four definition sentences D2.1-D2.4.

## Other observations

- **Cross-references stand in for re-citation** (3 cases):
  - Chop Chop E31.1 "two techniques available in the literature ... (see § 2.2)".
  - 2408.14090 E62.6 "As discussed in Sec. IV-D, this is due to Open MPI copying the buffer
    ..." (the source-code cite [34] is not repeated).
  - 2408.14090 E13.6 "(see Fig. 1(b))" for the link specs.
- **A section boundary inside the body does not by itself trigger a re-citation.** By my tally
  (approximate) of names already cited and appearing for the first time in a new body section:
  - About 36 first mentions are cited. Examples: Narwhal in §2, §4 and §6 of Chop Chop;
    Ed25519 in §2, §3 and §5; TPC-C, epinions and CloudLab in TUNA §6; Slingshot in §II,
    §V and §VI of 2408.14090.
  - About 29 are not. Examples: Atomic Broadcast in Chop Chop §3-§6; hazard pointers and EBR
    in PoP §4; SMAC, PostgreSQL, D8s_v5 and mssales in TUNA §6; NCCL and MPI in 2408.14090
    §IV-§V; Ed25519 in Chop Chop §6 (E10.1).
  - What separates the two groups is whether the sentence takes something from the work
    (uses it, chooses it, describes it, takes a fact from it). Being the first mention in
    the section is not what decides it.
- **Sources other than papers are normal in body sections.** 20 of the 101 cited body
  sentences cite at least one repository, documentation page, guide, talk, product web page
  or vendor whitepaper, and 3 more cite an RFC or IETF draft:
  - GitHub repositories: Chop Chop E8.2; 2408.14090 E5.1, E7.2, E43.4, E43.5, E60.4, E60.8,
    D30.4; TUNA D14.2.
  - Documentation and guides: 2408.14090 E39.2; Chop Chop E20.3.
  - Talk slides: PoP D12.4.
  - System web pages and vendor whitepapers: 2408.14090 D2.2, D2.4, D5.1, D8.2, E60.6, D3.1,
    D6.1, D9.2.
  - Standards: Chop Chop D12.6, D32.4, M2.2.
- **Self-citation for own infrastructure:** TUNA M1.3 (Nautilus, MLOS); 2408.14090 E2.4 and
  the Slingshot analysis [12].

## Rules I am most confident of

1. Results text never carries a citation, even when it names a baseline, tool or workload
   that was cited in the setup: 0 of 93 RESULT sentences, 4 of 4 papers.
2. Captions in the body carry no citation: 0 of 54 caption sentences naming outside things,
   4 of 4 papers.
3. Each baseline is cited once, at its name, in the setup paragraph or the baseline list,
   with its origin paper: 6 of 6 baseline-introducing sentences, 3 of 3 papers. It is not
   re-cited unless a later sentence takes something new from it. Seen: Chop Chop E21.3
   (reproduced experiments) and E8.2 (the code, with different references); the
   non-compared competitor HP-BRCU 3 times in PoP.
4. A named precedent ("as in / following / similar to / as suggested by [x]") gets exactly 1
   work: 10 of 10. A plural "prior works" phrase gets 3 works from the paper's own pool: 2
   of 2.
5. A borrowed technique or building block is cited once where it is introduced; the sentences
   that go on to explain it are bare: 48 COVERED sentences, 4 of 4 papers. Languages, OSes,
   protocols, schedulers, cloud instance types and testbed CPUs are never cited: 69 HOUSEHOLD
   labels, 0 cited.

---

## Part C: comparison with the tool's current rules (revision 1)

### Rules my papers contradict, or cases the rules miss

- **Rule:** "a mere mention is cited ... in each further section and in each figure or table";
  captions: "only the name of an outside system, model, dataset or technique shown gets one,
  at its first appearance in that figure or table".
  **What my papers do:** the captions of body figures carry no citation at all.
  **Evidence:** 0 of 54 caption sentences naming an outside system, workload or benchmark,
  4 of 4 papers. Examples: Chop Chop D80.2 "an underlying instance of Atomic Broadcast such as
  BFT-SMaRt or HotStuff"; TUNA E34.2 "tuned PostgreSQL configs running TPC-C on bare-metal
  CloudLab Nodes"; PoP E15.1 "Hash Table with Harris Michael List (HMHT)"; 2408.14090 E27.1.
  The only cited caption in the four papers is TUNA's introduction Figure 1 ("Modern
  auto-tuning system design [3 works]"), where the drawn design pattern itself is taken from
  those works.
  **Proposal:** no citation in the caption of a results figure or table. Cite only when the
  caption says the figure is adapted from a work, or shows a design taken from one.
  **Confidence:** high.

- **Rule:** "first mention ... in each further section".
  **What my papers do:** results text is never cited, even at the first mention of a baseline
  or tool in a new results section or subsection.
  **Evidence:** 0 of 93 RESULT sentences, 4 of 4 papers. In 2408.14090, sections III, IV and
  V are separate top-level evaluation sections. NCCL and GPU-Aware MPI are cited in III
  (E5.1, E6.1) and not at their first mention in IV (E40.x, E42.x) or V (E51.4, E61.1). In
  TUNA, SMAC and PostgreSQL are bare at their first mention in §6 (E2.4, E4.2). In
  PoP, baselines are bare in §5.1 (E7.2-E8.2) after §5's setup cited them.
  **Proposal:** treat the whole evaluation (all its chapters) as one section for the mention
  rule, with the citation in the setup or the method list. Give no slot to a name in a
  RESULT sentence unless the sentence takes something new from the work (a finding, a
  method, a reproduced experiment).
  **Confidence:** high for results; medium for the general per-section rule.
  - Outside results, the per-section rule is also weak. By my tally, of names already cited
    and met again in a new body section, about 36 are cited there and about 29 are not.
    The ones left bare are mostly the paper's core building blocks: hazard pointers and EBR,
    about 30 bare design mentions in PoP; Atomic Broadcast, about 20 in Chop Chop.
  - What predicts a citation is whether the sentence takes something from the work: uses
    it, chooses it, describes it, or takes a fact from it.

- **Rule:** "a 'Name:' label counts as a mention"; "a sentence that goes on describing a work
  named earlier in the paragraph" is bare.
  **What my papers do:** a baseline subsection that follows the baseline list is bare, even
  though it is a new paragraph, sometimes under a name label.
  **Evidence:** Chop Chop's list items E4.1-E6.1 cite the baselines. The labeled paragraphs
  "HotStuff and BFT-SMaRt." (E8.1-E8.5) and "Narwhal-Bullshark." (E9.1-E9.4) then describe
  them with no citation: E9.2 "Servers in Narwhal scale out following a primary-workers
  model". The one exception, E8.2, cites a different reference, the code repository.
  **Proposal:** extend "goes on describing" across paragraph boundaries when the work was
  cited in the list or setup sentence just before (same section).
  **Confidence:** medium (1 paper with this structure, but clear).

- **Rule:** "household names ... unless the paper builds on it, measures it or says something
  about it".
  **What my papers do:** the exception is too broad. Authors cite the components that are the
  object of study and the ones whose design the paper takes. Testbed parts are left bare
  even when the paper measures them or states a fact about them.
  **Evidence:**
  - 2408.14090 cites the GPUs and the network topology it studies (GH200 [15], A100 [19],
    MI250X [22], Dragonfly [16], Slingshot [12, 17]). It leaves bare the CPU in the same
    sentence as the cited A100 (D6.1, Xeon 8358), the NICs it measures through (D4.1
    Cassini-1, D7.1 Connect-X6), PCIe (D6.4), and Slurm even where it says something about
    Slurm (D23.7).
  - MPICH is the subject of three claims (E10.2, E16.3, E43.3), all bare. Open MPI's claim
    is cited, but to a source file (E43.4).
  - Chop Chop states AWS facts (E19.3, E19.4, E35.4) with no source.

  **Proposal:** a household name gets a slot only when the paper studies it as its object or
  adopts its design (as in "We modify the Linux kernel's page cache"). A fact stated about it
  goes to the report rather than being written.
  **Confidence:** medium.

- **Rule:** "name": a named library gets one work.
  **What my papers do:** libraries listed as dependencies are not cited; a library is cited
  only where the sentence says what the paper takes from it.
  **Evidence:**
  - Chop Chop M2.2 names six crates with versions (tokio 1.12, rayon 1.5, serde 1.0, blake3
    1.0, ed25519-dalek 1.2, blst 0.3.5), all bare; only the standards they implement are
    cited.
  - Folly is named 4 times in PoP and never cited (E1.2).
  - The artifact appendix of 2408.14090 lists numpy, pandas, seaborn and scipy, all bare.
  - Cited, because the sentence says what is taken from the library: mimalloc (PoP E3.3, the
    sentence explaining why it is used), psutil (TUNA D14.2, the source of all metrics),
    GDRCopy (2408.14090 E10.4, explaining a performance bug).

  **Proposal:** in a list of dependencies or build and run requirements, a library gets no
  slot. It gets one where the sentence says what the paper takes from it.
  **Confidence:** medium-high (3 of 4 papers).

- **Rule:** "A technique gets its citation where the paragraph first names it".
  **What my papers do:** the citation often goes to the sentence that introduces or describes
  the thing, one or two sentences after a passing first mention.
  **Evidence (5 cases, 4 papers):**
  - PoP: mimalloc is bare in E3.1 (a setup list) and E3.2, cited in E3.3. Hazard Eras is
    bare in D22.1, cited in D22.2.
  - 2408.14090: Alps is bare in D2.1, its page is cited in D2.2.
  - TUNA: multi-fidelity sampling is bare in D4.2; D5.3 cites the policy.
  - Chop Chop: the baselines are bare in the list lead E3.1; the items cite them.

  **Proposal:** when the first mention is inside a setup enumeration or a lead sentence and
  the next sentences in the paragraph describe the thing, put the slot on the describing
  sentence. At the least, scoring should accept a one-sentence shift within the paragraph.
  **Confidence:** medium.

- **Rule:** a "claim" takes "1-3 works whose finding states it"; a "fact" takes a source quote
  from a paper or an official page.
  **Case the rules miss:** claims about how a tool behaves are sourced to its code or
  documentation, not to papers.
  **Evidence:**
  - 2408.14090 E43.4 "Open MPI runs the allreduce on the host [34]" (a GitHub source file);
    D30.4 "GPCNet allocates buffers on host memory [43]" (the repository, right after D30.3
    cited the GPCNet paper).
  - Precedents taken from documentation: 2408.14090 E39.2 "as suggested in the
    documentation [32]"; Chop Chop E20.3 "TCP buffer sizes [36]" (IBM tuning guide).
  - The same tool often gets two references, paper and code: Chop Chop E8.2 (the baselines'
    repositories, after their papers in E4.1-E5.1); 2408.14090 E5.1 (product page plus
    repository for NCCL and for RCCL).

  **Proposal:** accept official repositories and documentation as sources for claims about a
  tool's behaviour and for configuration precedents.
  **Confidence:** medium.

- **Rule:** "a named technique ... One work: its origin".
  **Case the rules miss:** when the sentence makes a claim about the technique, authors cite
  the evidence for the claim and not its origin.
  **Evidence:** TUNA D15.5 "We choose to use a random forest regressor ... as it has been shown
  to satisfy all of these properties [Segal (2004)]". The cited work is a technical report on
  RF regression, not Breiman. Also Chop Chop D22.1 "verified in constant time against p and m
  [10, 56]".
  **Proposal:** when the sentence's point is a property of the technique ("has been shown
  to"), make a claim slot at the end of the sentence and no origin slot.
  **Confidence:** medium (1-2 cases).

- **Named analogies** ("akin to X") are cited inconsistently: Chop Chop D77.5 "akin to gas fees
  in Ethereum [77]" is cited, D56.3 "akin to Nagle's buffering algorithm for TCP" is not. No
  rule change proposed; confidence low.

- **Case the rules miss: cross-references stand in for re-citation.** "(see § 2.2)" in Chop
  Chop E31.1; "As discussed in Sec. IV-D" in 2408.14090 E62.6; "(see Fig. 1(b))" in E13.6.
  **Proposal:** treat an explicit pointer to an earlier section where the work was cited like
  "a phrase pointing back to works cited before": no slot. **Confidence:** medium.

- **Case the rules miss: a heading can carry the citation for the sentences under it.** Chop
  Chop "Properties [13]" covers four definition sentences (D2.1-D2.4). **Proposal:** if the
  input includes the heading, count its citation as covering the paragraph. **Confidence:**
  low (1 case).

### Rules my papers confirm

- **No citation for the paper's own results and measurements, also of other systems:** 0 of
  93 RESULT sentences, 4 of 4 papers.
- **No citation in boxed takeaways:** 8 "Observation" boxes in 2408.14090 and 4 takeaways in
  TUNA, all bare.
- **Precedents:** "its works are exactly the ones followed". A named or singular precedent
  gets 1 work (10 of 10). A plural "prior works" / "prior X implementations" phrase gets the
  works the paper cites elsewhere: 3 works, 2 of 2 (TUNA D2.3, Chop Chop D40.6). These are
  the same tuners or mempools cited in the intro.
- **The technique is cited where it is introduced, and the sentences that explain it are
  bare** ("goes on describing"): 48 COVERED sentences, 4 of 4 papers. Examples: Merkle
  D48.1 then D48.2-D48.4; Hazard Eras D22.2 then D22.3-D22.6; pooled verification D17.2
  then D17.3-D19.1.
- **"A number about a named system rides on the name's slot":** the hardware specs in
  2408.14090 §II follow the whitepaper cite at the product (17 COVERED spec sentences).
  The sizes of Ed25519 and BLS12-381 are given in parentheses at the cited name (Chop Chop
  D12.6, D32.4).
- **Household names (languages, OS, protocols, everyday tools, testbed CPUs and instances)
  are bare:** 69 HOUSEHOLD labels, 0 cited.
- **"Within a paragraph a work is cited once unless a later sentence takes a new claim from
  it":**
  - BLS: D22.1 is evidence, D22.2 is use.
  - [12] appears twice in one sentence for two claims (2408.14090 E57.3).
  - HP-BRCU is re-cited in PoP E9.4, E10.1 and E12.1, each taking something different.
- **Lists: one bracket per item or sub-category:** 3 of 3 such sentences. Chop Chop D3.3
  "latency [55, 46] or communication complexity [54, 62]"; 2408.14090 D22.1 "simulations [40,
  37], or ... synthetic traffic [10, 12]"; D33.3 one bracket per application domain. Also
  per-name brackets in the baseline and setup lists (PoP E1.1, E1.3; Chop Chop E4.1-E6.1).
- **Claims get 1-3 works:** 17 of 18 EVIDENCE sentences. The exception is PoP D12.3, which
  has 2 brackets: 5 prior systems that relied on the fact, plus 1 study.
- **A claim to be first or "to our knowledge" gets no citation:** 2408.14090 D21.3.
- **A verdict on works just cited gets no citation:** 2408.14090 D29.3, D29.4, D30.2, D31.4,
  D32.2; PoP E12.3; Chop Chop E8.3.
- **Footnotes are cited** when they carry a fact taken from a work (2 of 2: PoP E4.1, Chop
  Chop D7.1). Footnotes with instructions or own notes are bare (4).
- **"name": the work that introduced it, or its official page.** 2408.14090 cites the
  systems' official pages (Alps D2.2, Santis D2.4, LUMI D8.2), vendor whitepapers for the
  GPUs, and repositories for tools (UCC E43.5, nccl-/rccl-tests E7.2).
- **Facts whose source only the author can give** (prices, provider behaviour, site
  job-size limits, a baseline's defaults) are bare in my papers, 5 of 5. Listing them in the
  report instead of writing them matches what the authors did.
