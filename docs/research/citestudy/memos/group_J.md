# Group J rules memo (CiteScout citation study)

Data: 246 citation instances from three papers: ICDE 2022 "Evaluating Complex Queries on Streaming Graphs" (100 rows, database), SIGCOMM 2023 "Memory Management in ActiveRMT" (96, programmable networks) and OSDI 2023 "Triangulating Python Performance Issues with Scalene" (50, profiling tool). Three papers only, so everything below is tentative. 55 rows are extraction errors; their stats are noted separately where it matters.

## 1. Counts

| field | counts (n=246) |
|---|---|
| anchor_type | named_entity: 72, other: 44, technique: 42, topic: 35, claim: 34, fact_number: 14, term: 5 |
| role | example_in_list: 55, support_claim: 48, other: 41, background: 33, compare_contrast: 27, use_or_build_on: 25, baseline_or_eval: 13, credit_origin: 4 |
| granularity | phrase: 151, word: 58, clause: 37 |
| substitutable | some: 98, no: 97, yes: 51 |
| abstract_sufficient | yes: 87, na: 83, partial: 67, no: 9 |
| extraction_error | true: 55 (mostly GROBID reading intervals, figure numbers, code line numbers as citations) |
| not_a_paper | true: 47 (38 of 50 in the OSDI Scalene paper) |

## 2. Candidate rules

**R1. When the anchor is a capitalised system/tool name directly before the marker (e.g. "dRMT", "NetCache", "Heap Layers"), the right citation is the paper that introduced that system; check by matching the name in title (or abstract) and the first author/venue.**
Examples: "For example, dRMT [12]" -> dRMT: Disaggregated Programmable Switching; "full-featured innetwork cache service like NetCache [26]" -> NetCache: Balancing Key-Value Stores...; "extends and uses code from the Heap Layers memory allocator infrastructure [5]" -> Composing high-performance memory allocators.
Exceptions: the name is often only in the abstract, not the title ("FlexCore [41]" -> Runtime Programmable Switches; "Chipmunk [18]" -> Switch Code Generation Using Program Synthesis; "CQELS [43]" -> A native and adaptive approach...). Title-only matching misses these.

**R2. When a software tool, library, web ranking or vendor product is named, expect a non-paper (docs, repo, blog, Wikipedia) and match on name/URL, not abstract.**
Examples: "Rich [20]", "py-spy [10]", "TIOBE [42]", "Intel Tofino-based switches [1]". In the Scalene paper 38 of 50 refs are not papers; abstract-based checking is impossible (abstract_sufficient = na). Exception: well-known libraries that also have a paper (SciKit-Learn, PyTorch, TensorFlow) where the paper is the expected target.

**R3. When the sentence has "e.g.," / "such as" / "include" followed by a list of names, each marker is an example; any member of the canonical family would fit, so check class membership (same kind of thing), not the specific content.**
Examples: "stream processing systems such as Storm [68], Heron [40], Flink [17]"; "Languages such as P4 [8] and Domino [34]"; "(e.g., STREAM [8], Aurora [2], Borealis [1])". 55 rows are example_in_list. Substitutability is still "no" for the entity itself (the list was written around that paper), but the slot as a whole tolerates swapping.

**R4. When the anchor is a topic phrase after "Prior research/work ... directions:" with grouped markers, the cited papers should be 2-5 papers that individually match the sub-phrase in title or abstract; verify by checking each paper against only its own sub-phrase.**
Examples: "software virtualization to enable multi-programming [20,45,46]" -> HyPer4, HyperV, P4Visor (all with "virtualiz*" in title); "dynamic resource allocation among a fixed set of services [23,47]" -> P4All paper, NetVRM.

**R5. When the sentence contains a quantitative or dated fact ("12K events/sec", "more than 99%", "tens of milliseconds", "63M interactions ... 8 years", "November 2022"), the right citation is the exact source of that number; check by body/evaluation content, not abstract, and abstract_sufficient is usually partial or no.**
Examples: "ingests 12K events/sec on average [31]" -> RecService; "RPQs that cover more than 99% of all recursive queries found in massive Wikidata query logs [15]" -> Navigating the Maze of Wikidata Query Logs; "blackout periods on the order of tens of milliseconds [5]" -> a Tofino fast-refresh talk. 14 fact_number rows; substitutable is almost always "no".

**R6. When the text says "our previous work", "in [57] we", "Like ActiveRMT" or the ref shares authors with the citing paper, the citation is a self-citation to a specific paper; check author overlap with the citing paper, and require that the cited paper is the one containing the reused algorithm.**
Examples: "In contrast to our previous work [57]" -> Regular Path Query Evaluation on Streaming Graphs; "We present ... ActiveRMT [15]" -> Enabling Active Networking on RMT Hardware; "employs the automata-based streaming RPQ algorithm of [57]". 23 own_or_group_work rows, 21 in the ICDE paper (Pacaci, Bonifati and Ozsu; also Golab-Ozsu papers on window processing). 

**R7. When the sentence is a generic claim with a marker at the end ("X is non-trivial [18,23,27]", "Determining an appropriate utility function is not always straightforward [19]"), the right citation is any paper whose abstract discusses that difficulty; check by title+abstract keyword match, and tolerate weak fit.**
Examples: "Finding a feasible allocation on programmable RMT targets is non-trivial" -> Chipmunk, P4All, Compiling Packet Programs. Counter-example: "utility function is not always straightforward [19]" -> Dominant Resource Fairness, a loose fit; rate such matches "partial", not reject.

**R8. When the sentence says "Unlike", "In contrast", "similar in spirit", "comparable to", the cited paper is the specific competitor being compared; check that its own abstract describes the mechanism being contrasted (virtualization, hardware extensions, negative tuples).**
Examples: "Unlike prior approaches [47] we are able to dynamically partition memory" -> NetVRM; "resource overheads are much lower than in prior virtualization approaches [20,45]" -> HyPer4, HyperV. Exception: when the contrasted number or claim (prohibitive overhead) lives only in the evaluation, the abstract is "partial".

**R9. When a term of art is introduced with "known as", "classical", "the X approach", or an algorithm name like DRed or RDP, the citation is the originating paper when it exists, but classical citations are often the best-known exposition rather than the origin.**
Examples that match: "Ramer-Douglas-Peucker (RDP) algorithm [9,32]" -> both original papers (1972, 1973); "Symmetric hash join [71]". Exceptions: "Laplace's Rule of Succession [50]" -> a 1989 exposition, "worst-case optimal joins [55]" -> Skew strikes back (not the original), "progressive filling [32]" -> a 2007 max-min framework, "negative tuple approach [25,29]". Originator = yes for 45 of 119 named/technique/term rows.

**R10. When a marker is inside brackets of a number-like string (e.g. "[28,37)", "(11)", "lines [18][19]") do not treat it as a citation; check that the marker resolves to a reference whose topic is wildly off from the sentence.**
Examples: "sgts (y, RL, u, [28,37)" -> Sparkwave; "total number of instructions (11)" -> a news article about Intel's chip. 39 rows (figure and algorithm walk-throughs) are of this kind. A tool should reject on a topic mismatch score.

## 3. How authors chose which papers

- Classics and the canonical systems dominate for named entities (Aurora, Borealis, Flink, NetCache, count-min sketch); 37 rows are known_classic.
- Related-work lists are written by "chaining": 73 rows, mostly in SIGCOMM, with 3-5 papers per sub-direction; the same few papers (HyPer4, HyperV, NetVRM, P4All, Chipmunk, FlexCore/Runtime Programmable Switches) recur across rows. Recent (2020-2022) works fill the "prior research" group; older works appear only for classical concepts (active networking 1997-1999, max-min fairness).
- Self-citation is heavy where the paper builds on its own algorithm (ICDE: 21 of 100 rows).
- The Scalene (OSDI) paper cites industry sources (company blogs, ranking sites, docs, GitHub repos) for popularity and tool facts. Vendor news articles are used to back a market claim (Intel/Marvell chips halting). So industry and web sources are legitimate citation targets, not noise.

## 4. Hardest cases for an automatic tool

1. Extraction noise: 55 rows (22%) are not citations (interval brackets, code line numbers, figure numbers, fragments like "thread [31]." or "[16].") or have mangled refs (title "Hannes Voigt, and Nikolay Yakovets 2018", "Commun. Rev 2014", "Anirudh Sivaraman, and Aurojit Panda. 2022. Isolation Mechanisms..."). Needs a pre-filter.
2. Name-only-in-abstract systems (FlexCore, Chipmunk, GraphTau, SPARQLstream): title match fails.
3. Non-paper refs with blank or generic titles (Memray, Fil, AsyncProfiler, cloc): only the name to match.
4. Five-item groups for a loose phrase ("classical network resource allocation [14,28,29,31,32]"): verification is weak and selection unpredictable.
5. Loose-fit claims (DRF for utility functions; retrospectives for switch capability): a strict abstract check would wrongly reject them.
6. Dated or specific numbers cited to talks and posts (50 ms Tofino refresh, Python 3.12 perf support): content lives in the body or a web page.
