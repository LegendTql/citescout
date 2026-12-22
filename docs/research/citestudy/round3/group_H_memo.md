# Group H memo: what makes a reference the right one for a spot

Sample: 210 citation instances from eRPC (NSDI'19), Kangaroo (SOSP'21) and Barrier-Enabled IO Stack (FAST'18); 208 usable, 2 unusable (an enumeration "(2)", a figure step number). Counts are computed by script from `group_H_labels.jsonl`. The 208 rows form 144 bracket groups and cite 135 distinct references.

## a. Scheme

Nine fields per row (n = 208).

**function** (what the citation does at this spot)

| category | definition | rows | groups |
|---|---|---|---|
| exemplar | one member of a class the sentence says exists ("RDMA systems […]") | 91 | 38 |
| fact_support | evidence for a specific fact, number or property | 45 | 40 |
| design_comparison | a named prior system's design or result is described to compare with ours (baselines included) | 26 | 26 |
| entity_pointer | identifies a named system, technique or concept; no claim rests on it | 18 | 13 |
| borrowed_idea | term, algorithm, parameter or modelling assumption the paper adopts | 12 | 11 |
| artifact_used | code, benchmark, trace or tool the authors actually ran | 10 | 10 |
| attributed_view | a belief, hypothesis or discussion attributed to others | 6 | 6 |

**anchor** (what the bracket attaches to): class_phrase 86, proper_name 47, claim 36, term 23, number 16.

**source_kind**: research_paper 153, software_or_docs 16, measurement_study 14, theory_model 8, spec_or_vendor_doc 5, news_blog_corporate 5, position_or_vision 3, patent 2, thesis_or_techreport 2.

**substitutability**: unique 59 (only this work fits), few_alternatives 75 (a handful could), open_set 74 (arbitrary pick from many).

**evidence_needed** (least reading that confirms the fit): title 39, abstract 62, body_detail 71, non_paper 28, not_checkable 8 (the cited document does not show what the sentence says).

**discovery** (most plausible route to the pairing): field_canon 73, own_work 36, name_lookup 35, practitioner_source 22, targeted_search 18, deep_reading_recall 13, network_neighbour 11 (citers, sibling papers, same institution).

**self_cite**: 36 true. **section_role**: intro 62, design 42, background 37, related_work 31, evaluation 28, appendix 8. **fit**: exact 185, loose 21, questionable 2. **group_size**: 1 for 80 rows; computed from the sentence.

## b. Rules

**R1. The anchor's grammar predicts the function, how replaceable the reference is, and how many are needed.**
- class_phrase (86): 82 are exemplars; 68 open_set, none unique; 67 sit in groups of four or more.
- proper_name (47): 40 unique; 40 stand alone in their bracket.
- number (16): 14 stand alone; the reference is whichever document printed the number.
- claim (36): 29 fact_support; 29 few_alternatives; 34 in groups of at most three.

Examples: "including RDMA [18,25,26,38,50,51,58,64,66,69]" → *C-hint: An effective and reliable cache management for RDMA-accelerated key-value stores* (open set). "Masstree [49] is an ordered in-memory key-value store" → *Cache craftiness for fast multicore key-value storage* (unique). Exception: term anchors are mixed (5 unique, 12 few, 6 open): "in soft-update [42,63]" has an origin paper, "the multi-bits per cell (MLC, TLC, and QLC) [5,11]" does not.

**R2. How many: one, unless the sentence asserts a class.** Of 144 groups, 80 (56%) hold one reference, 41 hold two or three, 23 hold four or more. Mean group size by function: exemplar 4.1 (max 10), borrowed_idea 1.9, fact_support 1.5, entity_pointer 1.5, attributed_view 1.3, artifact_used 1.2, design_comparison 1.0. Fact groups: 25 singles, 11 pairs, 3 triples, one of five. Evaluation rows are 25/28 singles; the introduction holds the long lists (exemplar groups there run 2–10). Exceptions: a small class shrinks the list to one ("in-network caching [36]" → *NetCache*); a modelling assumption can attract a list ("the commonly used independent reference model [11,17,31,32,40,44]").

**R3. A paper's bibliography is a small working set, reused for different jobs.** 40 of 135 references were sampled more than once; 21 served more than one function. *Flashield* appears 7 times in 4 functions (exemplar, term source, fact, four comparisons such as "30 b per object in Flashield [35]"); *CacheLib* 7 times; *Optimistic Crash Consistency* 6 times. Whole lists are recycled: Kangaroo's "[20,35,47,63,64,67]" appears in the introduction and again in related work; eRPC regroups the same RDMA papers under three different headings. So the first candidate pool for any spot is what the draft already cites.

**R4. Exemplar lists are assembled from the expected canon plus the authors' own work plus filler; exact fit is not required.** Of 91 exemplar rows: 44 field_canon, 23 own_work, 9 practitioner sources; 16 are loose or questionable against 7 of the other 117 rows. Example of own-work filler: "Log-structured caches write objects to flash sequentially and keep an index" → *AdaptSize: Orchestrating the hot object memory cache in a content delivery network* (a memory-cache admission paper). Overall 10 of 36 self-citations are loose versus 13 of 172 others.

**R5. A specific fact is cited to wherever the authors met it, which is often a paper about something else.** 25 of 45 fact_support rows need a body detail and 10 a non-paper source; only 10 are confirmable from title or abstract.
- "In TPC-C workload, 90% of IOs are created by fsync() [51]" → *A high performance file system for non-volatile main memory*
- "It is not possible in some real deployments to fine-tune server configuration for caching [66]" → *Twine: A unified cluster management system for shared infrastructure*
- "adds up to 400 ns to request latency [56]" → *The RAMCloud storage system*

Exception: textbook facts get a canonical measurement paper whose title says it ("flash has limited write endurance" → *Write endurance in flash drives: Measurements and analysis*).

**R6. A named thing gets its canonical reference, and the title often omits the name.** Of 47 proper_name rows only 9 are confirmable from the title; 18 need the abstract, 12 the body, 8 are not papers. "Raft [14,54]" → *In search of an understandable consensus algorithm* plus a GitHub URL; "xsyncfs [49]" → *Rethink the Sync*. A system with several papers leaves a choice only the authors can make ("we reuse existing code from MICA [45]" → the ISCA paper, not the NSDI one).

**R7. Non-paper sources are a regular minority.** 28 rows (13%): repositories and manuals 16, vendor documents or standards 5, news or corporate reports 5, patents 2. They serve facts (10), exemplars (9), artifacts (4), pointers (4) and one comparison: "CX5's switch adds 300 ns to every layer-3 packet [12]" → *Tolly report: Mellanox SX1016 and SX1036*; "most flash caches use FIFO eviction [2,5,7,…]" → *Apache traffic server*, *Fatcache*; "the average tweet is less than 33 characters [57]" → a TechCrunch article. Software is sometimes preferred to the paper: "compaction in log-structured merge trees [6,8]" cites LevelDB and RocksDB, not the LSM-tree paper.

## c. Evidence needed to confirm a candidate

| what must be read | rows | typical case |
|---|---|---|
| title | 39 (19%) | class word in title (*X-FTL: Transactional FTL…*), named technique's origin |
| abstract | 62 (30%) | system belongs to a class; name appears only in abstract |
| a specific part of the body | 71 (34%) | numbers, implementation choices (polling, FIFO), assumptions, a remark in related work |
| a non-paper document | 28 (13%) | repo, datasheet, kernel patch, press item |
| cannot be confirmed from the cited document | 8 (4%) | loose or wrong citations |

By function: exemplars are the most checkable (53/91 by title or abstract); fact_support the least (10/45); borrowed_idea 8/12 body; design_comparison splits 15 title/abstract against 10 body (for example "OptFS [9] relies on Transfer-and-Flush in enforcing the order between the journal commit and the associated checkpoint"). Self-citations need the body more often (19/36) than others (52/172). The database had an abstract for 146 of 208 rows and no venue rank for 63 (30 of them non-research sources).

## d. Discovery

- **field_canon (73)**: works any active researcher in the niche carries in their head (FaRM, DrTM, RIPQ, soft updates). An expert writes these lists from memory; a newcomer must reconstruct them from neighbouring papers' related work.
- **own_work (36, 15 distinct references)**: the authors' platform, predecessor, benchmark or colleagues' studies. No search finds these better than the authors' publication lists.
- **name_lookup (35)**: once the sentence names the system, finding the reference is mechanical; the risk is the wrong paper for the name.
- **practitioner_source (22)**: GitHub, LWN, datasheets, engineering blogs. These come from doing the work, not from searching literature.
- **targeted_search (18)**: the sentence was written first and a source sought afterwards (device-physics papers for "finer manufacturing process", an NVMe study for "750 KIOPS", a patent for mfence). Twelve are in the Barrier paper.
- **deep_reading_recall (13)**: a detail remembered from close reading (R5 examples). An abstract-level search cannot recover these.
- **network_neighbour (11)**: papers that argued with the authors' earlier work ("Some researchers have hypothesized…" → *The end of a myth: Distributed transactions can scale*), sibling papers of a baseline, an institution-mate's workload study.

Writing these sentences today I would resolve names first, reuse the draft's bibliography, harvest class lists from the three or four closest papers, and search for facts directly, accepting web sources. The expert–newcomer gap is largest for deep_reading_recall, practitioner_source and network_neighbour (46 rows, 22%) and smallest for name_lookup.

## e. What a tool could do

**Reliably.**
- Classify the spot from its grammar (R1) and say how many references it needs (R2): one for a name, number or baseline; a list of three to six for a class in the introduction or related work.
- Resolve proper names to canonical references (47 rows), provided it matches names against abstracts and aliases, not titles (R6), and offers the artifact URL alongside the paper.
- Look in the draft's own bibliography first (R3) and flag a previously cited work that fits the new sentence.

**With caveats.**
- Propose members for class lists from title and abstract matches. This covers 53 of 91 exemplar rows; the remainder depend on implementation details ("uses userspace networking with polling") or on the authors' wish to include their own work. Present candidates as a pool; citation count will not separate must-cite from optional (median times-cited: 202 unique, 160 few, 189 open-set).
- For fact claims, retrieve candidates and mark them "verify in the paper body"; 35 of 45 such rows cannot be confirmed from metadata.
- Suggest the kind of non-paper source needed (datasheet, repository, kernel documentation) when the sentence concerns a product, a tool or a current statistic.

**Should not attempt.**
- Supplying a source for an exact number without full text ("90% of IOs", "400 ns", ".1%").
- Attributing a view to named or unnamed researchers (6 rows); a wrong match puts words in someone's mouth.
- Choosing among an entity's several papers, or deciding which of the authors' own works to add.
- Treating published reference lists as ground truth without filtering: 23 of 208 gold pairs are loose or questionable.

## f. Surprises and limits

- One third of citations rest on a detail inside the cited paper, and 13% are not papers at all.
- A probable wrong-paper error survives in an award paper: "transactional filesystem [50,18,54,35,68]" and "multi-block atomic write feature [18,35,54,68]" → *Wide-area Cooperative Storage with CFS*; the intended CFS is very likely the transactional-flash system also in the bibliography.
- Claims and sources can disagree at face value: "finer manufacturing process (sub-10 nm) [25,36]" cites 16 nm and 14 nm devices.
- References are young: median age 4 years (147 of 199 within 5); borrowed ideas are older (8.5), artifacts newest (1).

Limits. Three papers, one annotator, no second pass. Sampling is per citation, so lists are over-represented: exemplars are 44% of rows but 26% of groups. I did not open cited PDFs; evidence_needed rests on supplied abstracts where present and otherwise on memory, as do several fit judgments (F2FS paper lacking atomic writes, Redis on Flash and FIFO, the TPC-C fsync figure, TAO's associative cache). Discovery labels are inferences, not observations. The extracted `section` field was unreliable, so section_role is my assignment; one truncated sentence (Kangaroo #1) was completed from the PDF.
