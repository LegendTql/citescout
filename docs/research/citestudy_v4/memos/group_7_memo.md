# Group 7 memo: Task BODY (design, implementation, evaluation, discussion)

Papers (4), all read whole:

| paper | venue | style | body sentences (no captions) | cited | captions (cited) | labels written |
|---|---|---|---|---|---|---|
| 2312.11742 ACCL+ | OSDI'24 | numeric | D 149, E 142 | D 7, E 10 | 35 (0) | 81 (17 cited, 64 uncited) |
| 2404.16393 Dirigent | SOSP'24 | numeric `[(n)]` | D 125, M 37, E 155 | D 7, M 9, E 21 | 21 (0) | 86 (37 cited, 49 uncited) |
| 2401.06145 Minuet | EuroSys'24 | numeric | D 230, E 74 | D 25, E 10 | 41 (1) | 62 (36 cited, 26 uncited) |
| 2309.15641 GNN-PE | VLDB'24 | author-year | D 419, E 154 | D 28, E 18 | 99 (0) | 64 (46 cited, 18 uncited) |

In total: 1,485 non-caption body sentences, 135 of them cited (9%), plus 1 cited caption line out of
196. I labelled all 136 cited body lines and 157 uncited ones that name something from outside the
paper or state a fact the authors did not measure (293 labels).
Reasons for the 136 cited lines: USE 45, EVIDENCE 25, BASELINE 24, EXAMPLES 14, ORIGIN 11, PRECEDENT 9,
POINTER 4, CONTRAST 2, NUMBER 2. Reasons for the 157 uncited lines I labelled: REPEAT 85, HOUSEHOLD 38,
COMMON 18, COVERED 9, OWN 4, FORWARD 3, MISSING 0.
None of the four papers has an `X` section. Dirigent's "Future Directions" carries `D26` ids and I
treat it as discussion.

Two structural facts matter for everything below:
- **Section labels mislead.** Minuet §2 "Sparse Convolution" and §3 "Existing SC Engines" are tagged
  design but are background and motivation. GNN-PE §2 "Problem Definition" contains application
  lists. ACCL+'s case study (§6, tagged evaluation) opens like an introduction. These parts cite the
  way introductions and backgrounds do (trend sentences, groups of prior work, claims). The true
  design, implementation and evaluation text cites far less, and differently.
- **Community style differs.** The VLDB theory-style paper (GNN-PE) cites textbook items (one-hot
  encoding, ReLU, sigmoid, readout layer, a textbook for "models need capacity") and re-cites a
  theory source in every sentence that takes a result from it. The three systems papers leave
  classical algorithms bare (eager/rendezvous, recursive doubling, ring, binomial tree, CREW PRAM,
  BFS, hash join).

---

## 1. What is cited in design, implementation, evaluation and discussion, and what is never cited

**Rule 1a: a named building block, library, tool, algorithm or model the paper uses is cited where
the body first names it (USE, 45 cited lines).** Each paper cites:
- ACCL+: Coyote (D7.5), XRT (D9.2), XDMA and Data Movers (D9.3), ZMQ (D10.2), the UDP/TCP stacks
  (D13.1), MicroBlaze (D17.1), Eigen (E34.5).
- Dirigent: Raft (M1.3), Redis (M1.4), containerd and Firecracker (M3.2), Hermod and CH-RLU (M4.5),
  the Knative and K8s policy docs (M4.3, M4.4, M4.6), CloudLab (E8.2), Istio/K8s/HAProxy/keepalived
  (E9.2-E9.8), InVitro (E10.3), K3s (E14.7), the Azure trace (E19.1).
- Minuet: cuBLAS (D11.2), CUB (D45.2), CUDA streams (D64.6), Nsight Compute (E13.2), voxelization (E5.3).
- GNN-PE: METIS, aR-tree and R*-tree, GAT, one-hot encoding, ReLU, sigmoid, readout layer,
  multi-head attention, left-deep join, NetworkX, the Newman-Watts-Strogatz model, GIN, GCN, GraphSAGE.

That is about 47 named things cited. About 28 named things the papers use stay uncited, and they fall
into recognisable groups:
- languages and runtimes: C++, Go, Go channels, YAML;
- OS facilities: systemd, iptables, cgroups;
- standard protocols: TCP/UDP as protocols, RDMA verbs, gRPC/HTTP, RoCE;
- classical algorithms: eager/rendezvous, ring, recursive doubling, binomial tree, in-cast, BFS, MBR,
  multi-way hash join, CREW PRAM;
- field platforms: MPI, CUDA, PyTorch, HLS, Verilog;
- MPI libraries used as baselines: MPICH, Open MPI, UCX.

What the work cited is depends on the thing:
- With a paper: cite the paper (Raft, Firecracker, METIS, GAT, ZMQ book).
- Without one: cite the homepage, docs page, vendor product guide or GitHub repo. Dirigent cites 14
  homepages or docs pages, ACCL+ 5 vendor or web pages, Minuet 4 NVIDIA pages.
- The citation sits right after the name, mid-sentence.
- When a sentence names several, each gets its own bracket:
  "A XRT-controlled XDMA IP core [101] moves data between host and FPGA memory, while FPGA memory is
  accessed by FPGA kernels through Data Movers [100]." (ACCL+ D9.3)

**Rule 1b: never cited (0 cited in 4 of 4 papers):**
- testbed hardware: CPUs, GPUs, FPGA cards, NICs, switches, SSDs; about 20 mentions;
- operating systems;
- the paper's own metrics: slowdown, scheduling latency, L2 hit ratio, pruning power, wall-clock
  time, padding overhead;
- the authors' own measurements, including measurements of other systems that name the system;
- own code URLs (ACCL+ D2.1 footnote, GNN-PE E3.1).

**Rule 1c: workloads, datasets, traces and models are cited at the setup, with their papers.**
- Minuet cites each dataset (E5.2: 4 datasets, 5 works) and each model (E4.2: 3 models, 4 works).
- Dirigent cites the Azure trace by its characterization paper (E19.1) and the trace sampler InVitro
  (E10.3, E19.2).
- ACCL+ cites the model configuration's source (E31.2 "industrial-level recommendation model [51]").
- GNN-PE is the exception: its 7 real datasets are not cited one by one. They are covered by one
  precedent bracket: "We used seven real-world graph data used by previous works [12 works]" (E16.2).
- So 9 of 16 dataset and model names are cited one by one, and the other 7 through one 12-work group.

**Rule 1d: methodology precedents are cited in the setup with many works.**
- "We followed existing common practice [43, 49, 48, 17, 13] to develop methodology" (Minuet E1.1, 5 works)
- "Similar to previous works [8 works], for each graph data set G, we randomly extract/sample 100
  connected subgraphs" (GNN-PE E18.2)
- E16.2 (12 works).

**Rule 1e: claims in design text are cited the way background claims are, but rarely (EVIDENCE, 25 lines).**
- "Since vertex degrees in real-world graphs usually follow the power-law distribution [5 works]"
  (GNN-PE D46.1)
- "Because of Linux network stack performance issues on parallel network interface creations [(66),
  (83)]" (Dirigent M3.5)
- "Staging creates performance penalty when ACCL+ collectives target host memory, as observed by
  related work on collective offload on DPUs [87]." (ACCL+ D9.6)

Authors leave such claims bare a second time: GNN-PE D162.6 restates the power-law claim without a
citation, and Minuet D9.2 states the kernel-launch claim bare that D19.2 later cites with 3 works.
They also leave bare claims they treat as protocol folklore: ACCL+ D24.2 "Eager protocol is sometimes
favored, especially with small messages" and D26.7.

**Rule 1f: discussion and future work cite the works a direction would build on (Dirigent: 3 of 5
Future Directions sentences, 7 works).**
- "such as at-least-once or exactly-once [(77), (54), (92), (70), (59)]" (D26.3)
- "We plan to integrate additional sandbox runtimes [(60)]" (D26.4)
- Also in design: "Dirigent can serve as a basis for providing stronger request-level guarantees
  [(54), (92), (70)]" (D21.7). These are the same three works as background B2.1: the paper's own pool.

## 2. Baselines: where they are cited and how often again

**Rule 2a: each baseline is cited in the setup paragraph or list, once per name (18 of 20 baseline
names cited).**
- GNN-PE: a list with one bracket per baseline (E5.1, repeated in list items E6.1-E13.1): "GraphQL
  (GQL) [He and Singh (2008)] is a ...".
- Dirigent: "We compare Dirigent to two open-source K8s-based FaaS platforms: Knative [(21)] and
  OpenWhisk [(4)]." (E7.2). Even a baseline tried and dropped is cited: "OpenFaaS [(30)]" (E7.3).
- Minuet: E3.2.
- ACCL+: E1.10 (ACCL) and E36.10 (the CPU implementation [51]).
- The 2 uncited names are the software MPI baselines in ACCL+, given with versions instead: "MPICH
  4.0.2 with TCP and OpenMPI 4.1.3 compiled with RDMA using OpenUCX 1.13.1" (E1.14). In HPC these are
  household names.

**Rule 2b: in the results text, baselines are named bare.** About 45 bare baseline mentions in results:
- Dirigent: Knative about 25 times, AWS Lambda about 10 (E12.8, E13.4, E15.6, E18.3, E21.3, E24.2,
  E25.6, E27.7 ...).
- Minuet: 9 results sentences (E7.4, E7.6, E9.3, E12.2, E12.4, E14.2, E15.2, E17.4, E17.6).
- GNN-PE: "8 baseline methods" (E30.2, E43.2).

The only re-citations in results:
- a new comparison or variant introduced mid-evaluation: ACCL+ E9.3 re-cites ACCL where its results
  start; Dirigent E14.7 introduces Knative on K3s; GNN-PE E46.3 "Hybrid [Sun and Luo (2020)] (a
  baseline that provides exact subgraph matching results)";
- a baseline's paper used as evidence for an explanation: Minuet E12.3, E17.7.

**Rule 2c: setup paragraphs can cite a baseline twice.** Dirigent cites Knative and OpenWhisk in the
baselines paragraph (E7.2) and again one paragraph later in the versioned software list (E9.2
"Knative v1.13.1 [(21)] with Istio v1.20.2 [(18)] and OpenWhisk v1.0.1 [(4)]"). One baseline can also
be cited once per role:
- FleetRec [51] is cited as an example (ACCL+ E30.2), as the model source (E31.2) and as the CPU
  baseline (E36.10).

**Rule 2d: a motivation section that measures prior systems cites them in every measurement
sentence.** Minuet §3 (tagged design) does this in 5 sentences:
- "...the hash table implementation of TorchSparse [43], the hash table implementation of
  MinkowskiEngine [8], ... Open3D [14], and the implementation of our work Minuet." (D16.1)
- "on average 36% and 19% for the MinkowskiEngine [8] and TorchSparse [43], respectively" (D16.2,
  the very next sentence)
- D16.4, D20.5, D36.5.

The evaluation reports the same kind of numbers about the same systems bare. The motivation section
behaves like background (each mention is cited), the evaluation like results (setup only).

**Rule 2e: captions never cite baselines (0 of 196 body caption lines).**

## 3. Household names and hardware: where the line is

**Never cited (0 cited out of roughly 60 labelled mentions):**
- testbed CPUs, GPUs and FPGAs (AMD EPYC, Alveo-U55C, Xeon E5-2640, RTX 2070/2080 Ti/3090, A100,
  i9-12900K, RTX 4090);
- NICs and switches (Mellanox, Cisco Nexus) and SSDs;
- OSs (Ubuntu, Linux kernel v4.14) and languages (C++, Go);
- OS utilities (systemd, iptables, cgroups) and memory types (HBM, DDR, BRAM, PCIe);
- protocols (TCP, UDP, RDMA verbs, RoCE, gRPC, HTTP);
- cloud regions and instance types: "invoke functions from T3 EC2 instances in the same region"
  (Dirigent E8.6);
- hardware spec numbers: "16 GB HBM on AMD Alveo-U55C" (ACCL+ E30.5), "L2 (8 MB) or L3 (128 MB)" (E35.4).

**Cited, though a tool might call it household:**
- Kubernetes: Dirigent cites it in the intro and again in the software list, "Both baselines run on
  Kubernetes v1.29.1 [(25)]" (E9.3), because K8s is the substrate the paper studies. "K8s" is bare in
  20+ other body sentences.
- CloudLab, the testbed facility (Dirigent E8.2), while the node hardware in the next sentence is bare.
- Vendor components the design is built from: XDMA, Data Movers, MicroBlaze (ACCL+), cited with
  vendor product guides; the FPGA board they sit on is bare.
- Specific CUDA facilities: cuBLAS, CUB, CUDA streams, Nsight Compute, all cited with NVIDIA pages.
  CUDA itself is bare: "All GPU servers have CUDA 11.8.0 and PyTorch 2.0.0 installed." (Minuet E2.3)

**The line** (4 of 4 papers agree): the platform the experiment runs on is bare (hardware, OS,
language, CUDA, PyTorch, cloud instance, MPI). A specific component, library or IP block the design
is built from, or a system under study, is cited, with its docs page if it has no paper.
- Version numbers are no signal. Dirigent cites all 6 versioned items (E9.2-E9.8). ACCL+ (E1.14) and
  Minuet (E2.3) cite none of theirs. The difference is component versus platform.
- **PyTorch:** bare (2 of 2 mentions).
- **CUDA:** bare (2 of 2), though its specific libraries are cited (4 of 4).
- **An A100:** bare.
- **A cloud instance type:** bare.
- **Kubernetes:** bare as a word, cited when the paper's subject depends on it.

## 4. Borrowed techniques and precedents: cited at first use only, or each time?

**Rule 4a (most common): cited at first mention in the section, bare afterwards within the section.**
- ACCL+: Coyote cited at D7.5, then bare in D8.1-D8.9, D13.2, D14.1, D14.4 (8 sentences); ZMQ cited at
  D10.2, then bare in D10.4, D11.1, D11.2, D12.2.
- The TCP stack is cited at D13.1. Two paragraphs later its parameters ("supports up to 1,000
  connections") are stated bare (D15.2).
- Dirigent: Redis M1.4, then M1.5 bare. Knative's autoscaler is cited by its doc at M4.3 and
  explained again bare at E23.5.
- Paragraph labels that name a cited system are bare ("Integration with Coyote.", "TCP POE.", "GAT
  layer:"; 4 labels).

**Rule 4b: re-cited at its first mention in a new section.** 12 cases:
- Dirigent: containerd M3.2 then E9.4; Firecracker M3.2 then E9.5; Redis M1.4 then E9.7; Mesos/YARN
  in related work then M1.2; K3s in related work then E14.7.
- Minuet: CUB D45.2 then E15.3; TorchSparse §2 then §3 then §5 (D63.1, D63.4); MinkUNet42 E4.2, E18.2
  and the caption E27.2.
- GNN-PE: aR-tree D15.6 then D112.3; GAT §3 then E33.2.

**Rule 4c: re-cited in every sentence that takes a result from a theory source (GNN-PE).**
- Loukas (2020) in 4 sentences in a row (D58.2, D59.1 "According to", D62.1, D71.1 "based on").
- Garey&Johnson in the intro, D8.2 and D12.1 (the same section).
- the GNN cost result at D133.3 and D195.2; "dimensionality curse" at E22.6 and E23.4.
- GAT at D20.1 and D23.2, three paragraphs apart in the same subsection.

**Rule 4d: a descriptor that stands for specific works always gets the bracket; a repeated name does
not.** Minuet, 11 sentences:
- "existing implementations [8, 9, 43]" (D8.2), "existing frameworks [9, 43]" (D9.3),
  "state-of-the-art work [43]" (D10.6), "prior works [43]" (D18.1, D19.3), "prior SC engines [43]"
  (D63.1);
- "prior state-of-the-art SC work [43] incurs on average 11% padding overhead" (D20.5), whose
  identical numbers in E17.6 say "TorchSparse incurs on average 11% padding overhead" with no bracket.
- 1 exception: E18.7 "prior works use a fixed tile size (i.e., 4)" bare (cited at D18.1).
- "prior works" with a single work is common (D18.1, D19.3, D63.4: 3 of 11).

**Rule 4e: precedent phrases (9 cases).** A specific method gets 1 work (5 of 9):
- "similar to many production-grade load balancers [(12)]" (Dirigent D20.4, one Envoy doc)
- "with technique from [(41)]" (E9.11), "analogous to Borg cells [(88)]" (E17.1)
- "as proposed by prior works [43]" (Minuet D63.4), "similar to [Vaswani et al. (2017)]" (GNN-PE D29.1)

Two platforms' conventions get 2 docs: "similar to commercial cloud offerings [(35), (16)]" (E9.9).
A methodology ("common practice", "previous works") gets 5, 8 and 12 works (E1.1, E18.2, E16.2).
"Similar to X" where X is a name already cited is bare: "via HTTP, similar to Knative" (Dirigent M6.2).

## 5. Numbers and facts in these sections: which come with a source?

**With a source (6):**
- A vendor's own number, with its doc: "Knative claims to support clusters of up to 5K nodes [(28)]"
  (Dirigent E16.2).
- A dataset statistic, cited at the dataset: "in US Patents graph data [Sun and Luo (2020)], the
  average vertex degree is around 9" (GNN-PE D46.2).
- Theory results: the capacity bound (D59.1), the convergence rate (D73.1), the GNN cost
  O(|E(q)|+d^2) (D133.3, D195.2).
- A prior system's parameter, riding on that system's bracket: "(typically 128 bytes)" (Minuet D10.6).

**Without a source (6):**
- ACCL+ D15.2: 1,000 TCP connections; the stack's paper was cited two paragraphs earlier.
- ACCL+ E30.3: "(tens of milliseconds)" for GPU solutions; it leans on the previous sentence's 4 works.
- ACCL+ E30.5 and E35.4: hardware specs.
- Dirigent E16.4: a 40 ms Firecracker creation time, apparently their own measurement.
- Minuet E18.7: the prior works' fixed tile size of 4.

**Facts about how a baseline or outside system behaves, used to explain results: usually bare (11
of 14).**
- Bare: ACCL+ E1.15, E3.4, E9.6, E9.9; Dirigent D6.3, D9.1, M4.9, E18.5, E23.5; Minuet E3.4, E7.5;
  GNN-PE E33.5.
- Cited when the explanation is taken from another paper's analysis: "OpenWhisk's high latency
  originates from its architecture, where Apache Kafka [(3)] and CouchDB [(2)] are on each request's
  critical path [(48)]" (E15.7); Minuet E12.3 and E17.7 (TorchSparse's paper explains MinkowskiEngine).
- The same explanation can be bare once and cited later: Minuet E7.5 bare, then E12.3 cited.

**Facts about outside systems' guarantees in the design are cited with their docs**, one per platform:
"which is also the case with the Knative, OpenWhisk [(33)], and commercial FaaS platforms such as
AWS Lambda and Azure Functions [(6), (7), (16)]" (Dirigent D21.4).

## 6. Captions, tables and footnotes in these sections

- **Captions:** 1 of 196 body caption lines is cited: "...of each of the 42 layers in the MinkUNet42
  network [8] on different (a) GPU architectures and (b) datasets." (Minuet E27.2, a model name).
  Dirigent's intro and background captions (outside the labelled ids) cite 4 times. They cite the
  trace ("70K function Azure trace [(75)]"), a precedent ("the default for FaaS platforms [(35),
  (16)]", "based on insights from Brooker et al. [(41)]") and the trace sampler ("500-function Azure
  trace [(84), (75)]"). So captions do carry citations in 2 of 4 papers: for a dataset, trace or model
  named in them, or for a convention followed. They never cite baselines or results.
- **Tables:** table contents are not in the packs. No table caption is cited.
- **Footnotes in body sections:** 3 (ACCL+ D2.1 a code URL, Minuet E6.1 a definition, Minuet D56.1
  math). None cited. Dirigent's background footnote does cite ("OpenWhisk can run in a non-K8s
  Docker setup ... [(1)], but the K8s deployment is encouraged [(32)]"), so a footnote that states
  an outside fact is cited like a sentence.

## Errors in the papers that a tool comparing against them should know

- ACCL+ E1.10 prints "ACCL [16]" where [16] is Microsoft Brainwave; ACCL is [41] (as in E9.3).
- Minuet E3.2 swaps the numbers: "MinkowskiEngine [43], and (2) TorchSparse [8]".
- GNN-PE D73.1 attaches the Adam paper to "SGD".
- Dirigent's bibliography lists Borg twice ((87), (88)).
- ACCL+ never cites the DLRM model paper although E29-E37 rest on "DLRM".

---

## Part C: comparison with the tool's current rules (revision 1)

### Rules my papers contradict, or cases the rules miss

- **Rule: "A technique gets one work, its origin" (Step 3) and "the technique is cited where its
  paragraph first names it".** The three systems papers leave classical named algorithms and
  protocols uncited where they first appear, and nowhere else cite them either. 0 of about 12:
  - ACCL+ "eager and rendezvous" (D18.2, D24.1, D24.4), "ring and one-to-all" (D26.4), "tree or
    recursive doubling" (D26.6, D26.8), "binomial algorithm" (E8.7), "in-cast problem" (D26.11);
  - Minuet "Concurrent-Read-Exclusive-Write (CREW) as the Parallel RAM model" (D54.1);
  - GNN-PE "breadth-first search (BFS)" (D157.2), "minimum bounding rectangles" (D153.1),
    "multi-way hash join" (D132.2).

  The tool would give each of these a "technique" slot. Only the VLDB paper cites textbook items (4
  of 7: one-hot, ReLU, sigmoid, readout). Suggestion: a named algorithm or protocol taught in a
  standard course of the field (collective algorithms, sync protocols, BFS, hash join, MBR, PRAM
  models) gets no slot, just like a textbook explanation. Sure: fairly (3 of 4 papers, about 12 cases,
  0 cited).

- **Rule: household names are bare "unless the paper builds on, measures or makes a claim about
  them".** Read as "builds on", this exception over-cites platform frameworks:
  - "All GPU servers have CUDA 11.8.0 and PyTorch 2.0.0 installed." (Minuet E2.3) and "implemented
    by PyTorch" (GNN-PE E1.2) are bare, although both papers build on them (PyTorch 2 of 2 bare,
    CUDA as a platform 1 of 1 bare);
  - ACCL+ measures MPICH and Open MPI as baselines and leaves them bare (E1.14: "MPICH 4.0.2 with TCP
    and OpenMPI 4.1.3 compiled with RDMA using OpenUCX 1.13.1").

  What authors do cite is a specific component of a platform: cuBLAS, CUB, CUDA streams, Nsight
  Compute (4 of 4); the vendor IP blocks XDMA, Data Movers, MicroBlaze (3 of 3) on a bare Alveo
  board; Kubernetes when it is the system under study (Dirigent E9.3). Suggestion: replace "builds on"
  with "uses a specific library, component or IP block of it, or studies it as its subject". The
  platform or framework the code runs on stays bare, version number or not. Sure: fairly (4 of 4
  papers agree on the line). Version numbers are no signal: Dirigent cites all 6 versioned items,
  Minuet and ACCL+ none.

- **Rule: "a phrase pointing back to works named earlier in the paragraph or the section ... gets no
  slot" (Step 2), together with "a work is cited again only where the sentence takes something from
  it".** Minuet resolves this conflict in favour of the second rule. A descriptor that attributes a
  specific technique or property to earlier work is cited even right after the work was named in the
  same section (10 sentences):
  - "prior works [43] use a fixed tile size" (D18.1);
  - "prior works [43] propose a batched GEMM approach" (D19.3);
  - "prior SC engines [43] use zero-padding" (D63.1);
  - "prior state-of-the-art SC work [43] incurs on average 11% padding overhead" (D20.5, in an
    own-measurement sentence);
  - "hash table-based approach of prior SC engines [43, 8]" (D36.5).

  Vague back-references stay bare (GNN-PE D13.5 "Prior works usually trained and used GNNs...";
  Minuet E18.7). Suggestion: a back-reference stays bare only when it takes nothing specific. When it
  attributes a concrete mechanism or property to particular earlier work, cite those works again
  (usually 1, the one the property belongs to). Sure: moderately (1 paper, 10 cases; consistent with
  the "takes something" rule).

- **Rule: "Within a paragraph a work is cited once unless a later sentence takes a new claim from
  it."** In a motivation section that measures prior systems, Minuet re-cites each system in each
  measurement sentence:
  - D16.1 "TorchSparse [43] ... MinkowskiEngine [8] ... Open3D [14]";
  - D16.2 "MinkowskiEngine [8] and TorchSparse [43]";
  - D16.4 "Open3D [14]".

  The evaluation reports the same kind of numbers bare. Low priority: the rule is the safer choice,
  and this is one paper (2 sentences). Sure: low.

- **Rule: a mere mention is cited "in each further section".** Mostly right: I count about 29 names
  re-cited at their first mention in a new body section, against 10 left bare. The 10 bare cases
  cluster on the paper's central comparison targets inside design and implementation:
  - Dirigent §3-§4 name Knative, K8s, AWS Lambda and OpenWhisk bare (D1.2, D3.2, D5.2, D11.3, M4.2),
    though the intro and background cite them repeatedly; they are re-cited only in the evaluation
    setup (E7.2, E9.2, E9.3).
  - ACCL+ §4 names AMD Vitis bare (D7.5), and §5 names Coyote and XRT bare (E1.9, E1.10).

  Possible refinement: the system the paper compares against, already cited several times in the
  intro and background, is not re-cited in design or implementation text, only once more in the
  evaluation setup. Sure: moderately (2 papers, 10 cases).

- **Rule (evaluation): what counts as a "section".** Baselines are cited once in the setup and then
  named bare in about 45 results sentences across 4 papers. But a work used again in a new role in a
  later evaluation subsection is re-cited (4 cases):
  - ACCL+ E9.3 re-cites ACCL where its comparison begins;
  - Dirigent E19.2 re-cites InVitro for trace sampling;
  - Minuet E18.2 re-cites MinkUNet42 [8];
  - GNN-PE E46.3 re-cites Hybrid as the exactness reference.

  If the tool treats every subsection as a "section", it will re-cite baselines at each results
  subsection, which authors never do. Suggestion: in the evaluation, cite a baseline, dataset or
  tool at its setup mention. In results subsections, re-cite only when the sentence introduces a new
  use of it (a new experiment, variant or role), never for a comparison sentence. Sure: fairly (4 of
  4 papers).

- **Rule: "an outside fact inside the paper's own sentence is a claim too".** In results, the
  authors explain a baseline's or platform's behaviour without a citation in 11 of 14 cases:
  - ACCL+ E1.15 "MPI libraries self-configure for collective algorithms", E3.4, E9.6, E9.9;
  - Dirigent D6.3, D9.1, M4.9, E18.5 "Knative ascribes multiple abstractions to each function on
    registration", E23.5;
  - Minuet E3.4, E7.5; GNN-PE E33.5.

  They cite only when the explanation is taken from another paper's analysis (Dirigent E15.7 "...
  are on each request's critical path [(48)]"; Minuet E12.3, E17.7). The judge would probably find
  supporting quotes in the baselines' own papers or docs, so the tool would write these citations.
  Suggestion: a fact about how an already-cited system works, stated to explain the paper's own
  result, gets no slot unless the sentence attributes it to a source. Sure: moderately (4 of 4
  papers, 11 bare against 3 cited).

- **Rule: a restated claim or name.** Authors cite a claim once and leave its later restatement bare:
  - GNN-PE D46.1 cites the power-law claim with 5 works; D162.6 restates it bare;
  - Minuet D9.2 bare and D19.2 cited, the same claim in reverse order.

  But GNN-PE re-cites NP-completeness three times (intro, D8.2, D12.1). Per-sentence analysis will
  cite every restatement. Sure: low (mixed evidence); possibly a "claim already cited in the paper"
  check for sentences outside the intro.

- **Rule: precedent and "prior works" works, "up to 5 written".** Methodology precedents in the
  evaluation setup carry more works than that:
  - "used by previous works [12 works]" (GNN-PE E16.2);
  - "Similar to previous works [8 works]" (E18.2);
  - "followed existing common practice [5 works]" (Minuet E1.1).

  About half of GNN-PE's 12 appear nowhere else in the paper (Turboiso, Ren&Wang, Katsarou ...). In
  Minuet E1.1, 4 of 5 come from the paper's own pool. This is a cap the tool chose, not a mistake.
  Just note that authors go to 8-12 for "datasets/queries used by previous works". Sure: high that it
  happens (1 paper, 2 sentences), low that it matters.

- **Rule: in captions only the name of an outside system, model, dataset or technique gets a slot, at
  its first appearance in each figure or table; never a claim.** Both halves are off in my papers:
  - Over-citing names: body captions name an outside thing about 11 times (ACCL+ "Coyote" in D29.1
    and E12.1; Dirigent "K8s" D22.2; GNN-PE subfigure captions "(a) Yeast" ... "(g) USPatents", 7
    datasets; Minuet "MinkUNet42" E27.2), and authors cite 1 (E27.2). Captions that name a dataset
    in a subfigure label are never cited.
  - Claims do appear: Dirigent's background captions cite a convention and an insight. "Each sandbox
    processes 1 request at a time, the default for FaaS platforms [(35), (16)]." and "We pre-cache
    container images, based on insights from Brooker et al. [(41)]." are a claim and a precedent
    that the rules forbid.

  Suggestion: in captions, cite a name only when the caption is the first place the reader meets it
  in the paper. Subfigure labels and names cited in the text get nothing. A caption sentence that
  states a convention the experiment follows may carry the same precedent works as the text. Sure:
  moderately (4 papers, 1 of about 11 names cited; 2 claim captions in 1 paper).

- **Rule gap: the section type is decided by heading position.** The "up to 7 in the introduction
  and in related work" allowance and the category treatment assume section labels. But Minuet §2-§3
  ("Sparse Convolution", "Existing SC Engines"), GNN-PE §2 ("Problem Definition": application lists
  D4.1, D11.1-D11.3, NP-completeness D8.2) and ACCL+ §6's opening (E29.1-E30.4) are background-like
  text inside design and evaluation:
  - Minuet D1.2: a trend sentence with 7 works;
  - Minuet D13.1-D13.4: one sentence per prior engine;
  - ACCL+ E29.1: "widely used ... [32, 18, 108]";
  - ACCL+ E30.2: "GPU-based solutions [44, 37, 45, 51]".

  Suggestion: classify the section from its content (a heading like "Existing X", "Background",
  "Problem definition", or a use-case opening) and apply the background rules there. Sure:
  moderately (3 of 4 papers have such parts).

- **Rule: plans and future work are own content.** Dirigent's Future Directions and design both cite
  the works a future direction would build on:
  - "Dirigent can serve as a basis for providing stronger request-level guarantees [(54), (92),
    (70)]" (D21.7);
  - "such as at-least-once or exactly-once [(77), (54), (92), (70), (59)]" (D26.3);
  - "We plan to integrate additional sandbox runtimes [(60)]" (D26.4);
  - "exploring caching techniques ... at scale [(41)]" (D26.5).

  The rules allow this only if the analysis finds a category inside a "we"-plan sentence. They
  should say so explicitly, because a "we plan to ..." subject invites skipping. The works are the
  paper's own pool: D21.7 uses exactly the three works of background B2.1. Sure: moderately (1
  paper, 5 sentences, 12 citations).

- **CLAUDE.md wording versus current rules on "Name:" labels.** CLAUDE.md says every "Name:" label
  gets a citation. current_rules says a label counts as a mention, cited only where the reader meets
  the name. My papers have 4 labels naming an outside system ("Integration with Coyote.", "Coyote
  RDMA POE.", "TCP POE.", "GAT layer:"). All are bare, and each comes right after that name was
  cited in the same section. So the current_rules version is right and the CLAUDE.md wording
  over-cites. Sure: moderately (2 papers, 4 cases).

### Rules my papers confirm

- **No citation for the paper's results and measurements, also of other systems.** All roughly 300
  RESULT and OWN_OBS sentences in the four evaluations are bare, except where a bracket identifies
  the measured system by name or descriptor (Minuet §3). Example: "Knative is slow at booting new
  sandboxes (~400 ms)" (Dirigent E13.4).
- **Household names and the testbed's hardware are bare.** 0 cited of about 60 mentions: CPUs, GPUs,
  FPGA boards, NICs, switches, SSDs, Ubuntu, Linux, C++, Go, systemd, iptables, cgroups, TCP, RDMA,
  gRPC, HTTP, EC2 instance types.
- **A name is cited where the reader first meets it, and bare on repetition within the section.**
  Coyote is cited at D7.5, then 8 bare sentences follow; ZMQ is cited at D10.2, then 4 bare
  sentences; Redis is cited at M1.4, then M1.5 bare. Re-citation at a new section happens about 29
  times against 10 bare cases.
- **A work is cited again where the sentence takes something from it.** GNN-PE re-cites Loukas (2020)
  in 4 consecutive sentences (D58.2, D59.1, D62.1, D71.1), each taking a new result. It also re-cites
  the GNN cost bound (D133.3, D195.2) and "dimensionality curse" (E22.6, E23.4).
- **A name gets one work, its paper or else its official page.** Dirigent cites 14 homepages or docs
  pages, ACCL+ 5 vendor guides or pages, Minuet 4 NVIDIA pages; papers are used when one exists
  (Raft, Firecracker, METIS, GAT).
- **A list of names gets one slot per name.** Examples: E5.1 (8 baselines), D9.3, M4.5, E4.2, E5.2,
  E9.2, E9.8, E17.2; one bracket placed right after each name.
- **A number about a named system rides on the name's slot.** "(typically 128 bytes)" in Minuet D10.6
  rides on [43]. "in US Patents graph data [Sun and Luo (2020)], the average vertex degree is around 9"
  (GNN-PE D46.2).
- **A fact is written only with a source stating the number; otherwise it is left for the author.** 6
  outside numbers are cited and 6 left bare (D15.2, E30.3, E30.5, E35.4, E16.4, E18.7).
- **A trend or adoption sentence cites instances.** "DLRM are widely used ... [32, 18, 108]" (ACCL+
  E29.1) cites three deployed systems.
- **A category gets 2-5 works.** 11 of 14 EXAMPLES lines have 1-5 works. The exceptions are a
  one-bracket-per-item list (D4.1, 6 works) and 1-work categories (D21.8, D26.4, D11.2).
- **A claim gets 1-3 works.** 22 of 25 EVIDENCE lines have 1-3 works. The exceptions are the power-law
  claim (5), a trend sentence (7) and a per-platform docs list (4).
- **A precedent cites exactly the works followed, drawn from the paper's own pool.** A specific
  method gets 1 work (5 of 9 precedents). "Similar to X", when X is already cited, is bare (Dirigent
  M6.2 "similar to Knative").
- **Footnotes are cited when they state an outside fact.** Dirigent's background footnote "[(1)] ...
  [(32)]". The 3 body footnotes state nothing from outside and are bare.
- **No citations in conclusions.** The conclusions of Minuet and GNN-PE, the two shown, are bare.
