# Group M rules memo (230 citation instances)

Data: three best papers only: NSDI 2023 DOTE (WAN traffic engineering, 100 rows), VLDB 2023 DBSP (incremental view maintenance, 66 rows), FAST 2024 EBS-at-Alibaba (64 rows). Everything below is grounded in these rows; it may not generalise to other fields. Labels are my own judgement from the row text plus memory (no abstract was available for many refs, so abstract_sufficient is partly guessed; confidence is lowered where so).

## 1. Counts (N = 230)

| anchor_type | n | role | n | granularity | n | substitutable | n | abstract_sufficient | n |
|---|---|---|---|---|---|---|---|---|---|
| named_entity | 69 | example_in_list | 97 | phrase | 152 | some | 118 | partial | 100 |
| technique | 59 | support_claim | 37 | clause | 39 | no | 97 | yes | 70 |
| topic | 50 | use_or_build_on | 30 | word | 36 | yes | 15 | na | 42 |
| claim | 28 | compare_contrast | 24 | sentence | 3 | | | no | 18 |
| other | 12 | baseline_or_eval | 18 | | | | | | |
| term | 8 | background | 12 | | | | | | |
| fact_number | 4 | credit_origin | 8 | | | | | | |
| | | other | 4 | | | | | | |

Other counts: not_a_paper 35 (27 of them in the FAST paper: vendor docs, JIRA tickets, product pages); originator=yes 47 (all with substitutable=no); extraction errors 4; findability: known_classic 79, chained 49, name_lookup 44, own_or_group_work 40, keyword_search 16. Support location: abstract 114, title 41, not_a_paper 34, body_only 26.

## 2. Candidate rules

**R1. When a named system/tool appears immediately before the marker ("SMORE [37]", "Blizzard [37]", "Pangu [35]"), the right citation is the paper that introduced it (or the owner's canonical description); check by matching the name in the cited title, then abstract.** 39 of 39 named entities with originator=yes were non-substitutable. Examples: "tunnels from SMORE" -> *Semi-oblivious traffic engineering: the road not taken*; "mathlib" -> *The Lean Mathematical Library*; "Salus" -> *Robustness in the Salus scalable block store*. Exceptions: the name is often only in the abstract, not the title ("TexCP" -> *Walking the tightrope*; "Ursa" -> *Hybrid block storage...*; "CQL" -> *An Abstract Semantics and Concrete Language...*; "AJU", "LSVD"), so title-only matching misses about 40 percent. Also the cited paper may describe a successor or relative, not the origin: "Pangu" -> *More than capacity: performance-oriented evolution of Pangu*; "ksqlDB" -> the KSQL paper.

**R2. When a sentence has "such as / e.g. / for example / including" followed by a list, each marker needs only a paper that plainly instantiates the category; check by topic match against title+abstract, not by a specific claim.** 97 example_in_list rows, 59 "some" and 5 "yes" substitutable. Examples: "traffic engineering ... backbone WANs [11,22,24,28,37,39,57]" (SWAN, B4, Calendaring, FFC...); "Incremental view maintenance [15,16,24-26]" (Gupta/Mumick survey, Materialized Views, Griffin-Libkin...). Counter-example: when the list item is a named system ("Microsoft Azure [25]", "Salus [40]") the slot is non-substitutable (R1) even with "such as".

**R3. When a bare topic noun phrase is followed by a long citation group (5+ markers) and a generic predicate ("is a much studied problem", "has also received extensive attention"), any classic or survey on the topic fits; prefer completeness of the list and venue prestige over exact claim match.** Examples: "SDN-controlled WAN TE has also received extensive attention [11,22,24,35,37-39,59]"; "Incremental view maintenance ... is a much studied problem". Check by abstract topic overlap; do not require a quantitative match. Counter-example: when the group is attached to a sub-phrase ("DRed and its variants [8,13,35,36,46,49]") each item is specific and I could only guess at fit (abstract partial).

**R4. When the sentence defines an objective, term or technique and attaches a classic source ("minimizing the maximum link utilization (MLU) [8,14,27]", "Z-sets (also called z-relations) [22]", "Sample Average Approximation ... [51]"), the cited work should be the paper/textbook where the term originates or is standard; check by the term appearing in title/abstract, else treat as body-only.** Weak when it is a textbook (support_location unknown, abstract na). Exception: "maximizing network throughput [18,22,24,25]" cites a 1966 report and SWAN/B4, i.e. usage sites, not origin.

**R5. When the citation follows "in our implementation / we use / based on / builds on / formalized in" and a tool name, the cited item is the tool's paper, or often a software page; check not_a_paper first.** Examples: "the Pytorch [41]", "the ADAM stochastic gradient descent optimizer [30]", "based on the Apache Calcite [10]", "Lean proof assistant [14]" (GitHub repo). Evaluation tools follow the same pattern with a cue like "via ... with": "YCSB [26]" (paper), "Sysbench [33]", "FIO [21]", "Silesia Compression Corpus [27]" (software/dataset pages).

**R6. When a marker follows a quantified or factual practice claim ("reflect the current practice in private WANs", "latency is on par with results in recent studies", "a common threshold for defining the tail latency"), the support sits in the body or in a non-paper source; the tool should verify with full text, not abstract.** Of 7 fact/claim rows with known location, body_only or not_a_paper dominate (see counts: claim -> body_only 9, not_a_paper 5). Counter-example: qualitative claims about a known body of work ("RL suffers from ... brittle optimization" -> *Deep reinforcement learning that matters*) are confirmable from the abstract.

**R7. When the sentence says "our companion report", "our report", "we make these proofs available at", "the paper proofs in [12]", the citation is a self-cite pointer; check by author overlap with the citing paper.** Examples (DBSP): "a detailed analysis can be found in our companion report [12]". Also "our code at [2]", and Alibaba self-cites ("Luna, our user-space TCP stack [46]", "Solar [36]"). 40 rows were tagged own_or_group_work; note I could not always verify authorship, so some are medium confidence.

**R8. When "similar to / unlike / does not / focuses on / specially designed for" frames the citation, it is compare_contrast: the cited work must be the one described, and the described property (e.g. "foreign-key joins", "correlated aggregations") should be in the abstract.** Examples: "AJU [48] focuses on foreign-key joins" -> *Maintaining Acyclic Foreign-Key Joins under Updates*; "PAI maps [4] are specially designed for queries with correlated aggregations". Abstract-verifiable in most cases.

**R9. When an author-name cue precedes the marker ("Picallo et al. [7]", "Bonifati et al. [11]", "Racke's oblivious routing trees [42]"), match first-author surname + a topic phrase in the same sentence.** Name plus predicate (e.g. "implemented a verified IVM algorithm ... Regular Datalog") is highly specific; abstract suffices.


## 3. How authors chose which papers

- Classics dominate: known_classic 79 and chained 49 versus keyword_search 16. NSDI DOTE and VLDB DBSP cite old TE and IVM sources (Applegate-Cohen 2003, MATE 2001, Rabiner 1975, Gupta-Mumick 1993/1995). Recency is not the criterion in related-work lists.
- Venue: refs are mostly A-tier venues (SIGCOMM, NSDI, SIGMOD, VLDB) where indexed; in IVM lists the authors cited exhaustively (12-marker group for Datalog IVM), mirroring a "completeness over selection" style.
- Self/group citation is a major driver: DBSP cites McSherry-coauthored work (Differential Dataflow, Naiad, Shared Arrangements, Foundations of DD, Explaining outputs) and their own TR and Differential Datalog; the FAST paper cites Alibaba works for Pangu, Luna, Solar, GC placement, RDMA storage (19 of 64 rows); DOTE cites Learning to route (Schapira) and Lying your way (Chiesa, Schapira).
- Industry/web sources: the FAST paper is exceptional (27 of 64 not_a_paper) because the subject is a cloud product: AWS EBS and Nitro pages, HBase JIRA issues, Ceph and HDFS docs, vendor DPU pages. DOTE and DBSP cite almost none (4 each).

## 4. Hardest cases for an automatic tool

1. JIRA tickets, vendor product pages, and blogs have no abstract, e.g. "cases in HBase [4][5][6]", "AWS Nitro system", "Yitian 710 ARM CPU [9]". Only the name and URL are available.
2. Citations whose cited work does not literally contain the anchor: "hardware failures [43,44]" -> *FPGA-accelerated compactions*, *High-density multi-tenant bare-metal cloud*; "resource contentions [20]" -> FIDR; "the hardware-related issues are usually blamed [42,45]" -> FlashShare, Octopus+. Presumably cited for a loosely related observation; low confidence.
3. Name-in-abstract-not-title entities ("TexCP", "Ursa", "LSVD", "AJU", "Reactive Aggregator").
4. Same ref, different anchors: SWAN/B4 appear 7+ times in DOTE for objectives, practice, failure handling, baselines. The slot determines relevance, not the paper's own topic.
5. GROBID errors: marker "(32" in "(32 GiB each)" matched to *Metastable failures in the wild*; sentence fragments ("[25] which consider only one change.", "[23]."); figure-axis text before "[27]".
