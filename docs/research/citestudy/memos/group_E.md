# Rules memo, group E (199 citation instances)

Papers: Anvil (OSDI'24, rows 0-129), Basilisk (OSDI'25, rows 130-198). Both are formal-verification papers, so the findings below may not generalise to other systems subfields. 32 rows are extraction errors (mostly code line numbers or figure callouts parsed as citations, plus missing refs); 45 refs are not papers (K8s docs, blogs, software repos). Labels for the error rows are low value.

## 1. Counts (n = 199)

| anchor_type | n | role | n | granularity | n | substitutable | n | abstract_sufficient | n |
|---|---|---|---|---|---|---|---|---|---|
| named_entity | 64 | support_claim | 48 | phrase | 115 | no | 93 | yes | 78 |
| claim | 43 | background | 38 | word | 42 | some | 74 | partial | 51 |
| topic | 34 | compare_contrast | 32 | clause | 41 | yes | 32 | na | 38 |
| term | 22 | example_in_list | 24 | sentence | 1 | | | no | 32 |
| other | 17 | use_or_build_on | 17 | | | | | | |
| technique | 16 | other | 16 | | | | | | |
| fact_number | 3 | credit_origin | 13 | | | | | | |
| | | baseline_or_eval | 11 | | | | | | |

Other counts: originator yes 51 / no 21 / na 127. Findability: known_classic 48, own_or_group_work 40, name_lookup 36, keyword_search 26, chained 23, unknown 26. Support location: title 52, abstract 49, body_only 35, not_a_paper 36, unknown 27.

## 2. Candidate rules

**R1. Named system before the marker (named_entity, word/phrase) -> the cited work is the paper that introduced it; check by matching the name or its expansion in the title.**
- "built on top of Verus [61]" -> Verus: Verifying Rust Programs Using Linear Ghost Types
- "Recently, Kondo [40]" -> Inductive invariants that spark joy (Kondo)
- "recent frameworks like Aneris [16] and Grove [31]" -> Aneris: A mechanised logic...; Grove: A separation-logic library...
- Exceptions: the name is not always in the title (Dafny -> "An Automatic Program Verifier for Functional Correctness"; Ivy -> "Safety Verification by Interactive Generalization"; LVR, ConsL, Sieve, Acto). A tool must also match against abstract and known aliases, not just titles. For software (Kubernetes, etcd, RabbitMQ, kube-rs, FluentBit) the cite is a docs page or repo, not a paper.

**R2. "such as / like / Examples include" before a name -> an example_in_list slot; the cited work must be that item's own origin paper, and any one list member is individually non-substitutable.**
- "cluster managers such as Kubernetes [12], Borg [89], ECS [73] and Twine [87]" -> Borg, Twine, Snowflake ECS papers
- "Examples include Pretend Synchrony [35], PSync [6], ... ConsL [22]" -> each named system's own paper
- Check by name lookup; the list as a whole can be swapped, each item cannot.

**R3. "Recent/prior work [x]" + a limitation, or "X is the most recent and related work" -> a specific paper that is the closest competitor or predecessor; check by confirming the cited abstract states the capability the sentence says is missing.**
- "Prior work [10,40] required the user to manually derive such properties" -> IronFleet; Kondo
- "Recent work [85] applied extensive fault-injection testing on this controller but failed to find this bug" -> Sieve
- "The most recent and related work to Basilisk is Kondo [40]" -> Kondo
- Compare_contrast rows were 21 of 32 non-substitutable. The claim being contrasted usually lives in the body (e.g., "months to prove"), so abstract-only checking gives partial support.

**R4. "introduced in / originally introduced / the notion of / in the spirit of" + a term -> the work that coined the term; check by confirming the term appears in the cited abstract or is defined in its body.**
- "Monotonicity Invariants and Ownership Invariants are originally introduced in Kondo [40]" -> Kondo
- "Regular Invariants ... introduced in Kondo's invariant taxonomy [40]" -> Kondo
- "in the spirit of partial synchrony [40]" -> Consensus in the Presence of Partial Synchrony
- Exception: "history-preservation [40]" is a concept defined in the body, invisible from the abstract.

**R5. A generic topic phrase backed by a bundle of 4+ citations -> any reasonable papers on the topic; check by topical match of title/abstract, not by identity.**
- "research on inductive invariant inference [42,48,68,69,78,79,91,93]" -> DistAI, DuoAI, I4, Sift, etc.
- "Many frameworks and algorithms rely on protocols and invariants expressed in EPR [8,14,...,38]"
- "turned to formal verification as an attractive alternative [2,16,24,30,31,33,36]"
- Bundles were mostly 'some' substitutability. Completeness matters more than any single item.

**R6. A quantitative or specific factual claim ("detected 70 bugs across 16 popular controllers", "report spending months") -> exactly one source whose evaluation or body contains the number; check by full text, not abstract.**
- Only 3 fact_number rows in total, but all were body_only. Abstract matching will fail on them.

**R7. "We use / built on / following / in the style of X" -> the cited work is X's defining paper, and the match is by name; verify the paper is where X is defined.**
- "We use TLA ... [58]" -> The Temporal Logic of Actions
- "following the IronFleet style [10]" -> IronFleet
- "We use Acto [44]", "an implementation of Sieve [85]" -> the Acto and Sieve papers (name not in title, found via the authors' own work)

**R8. A claim about real-world prevalence or incidents ("many production incidents", "thriving ecosystem", "common practice") -> grey literature: blog posts and docs, not papers; do not require a paper.**
- "Buggy controllers have caused many production incidents [45,57,71,74]" -> four blog posts
- "thriving ecosystem of thousands of domain-specific controllers [46,47,60,81,84]" -> five industry pages
- 45 of 199 refs are not papers, concentrated in Anvil.

**R9. "Introduced by authors" self-reference in the sentence ("we reported in [26]", "Kondo codebase [39]", Acto/Sieve from the same group) -> self or group work; check by author overlap with the citing paper.**

## 3. How authors chose which papers

- Own and group work is heavily cited: 40 of 199 rows (Anvil cites Acto, Sieve, Verus, the partial-histories HotOS paper; Basilisk cites Kondo 20+ times). Kondo is cited as the main competitor, the origin of three terms, and the evaluation baseline.
- Classics are used for foundations: TLA (1994), Hoare (1969), Pnueli (1977), Paxos (1998/2001), partial synchrony (1988), IronFleet (2015). 48 rows were labelled known_classic.
- Bundles of recent venue papers (OSDI, NSDI, POPL, PLDI, 2016-2024) represent topics. These look chained from related-work sections of each other: DistAI, DuoAI, I4, Sift and Ivy appear in both Anvil's and Basilisk's invariant-inference lists with near-identical membership.
- Industry and web sources dominate for software facts and for the "production incidents" argument.
- Bundles appear to aim at completeness rather than selectivity; each item is replaceable.

## 4. Hardest cases for an automatic tool

- Extraction-induced false citations: "(line [24][25][26])" is a code line range, not a reference; the ref matched by number is RabbitMQ. Rows 70-75 and 125-129. A tool must detect non-citation brackets and code-listing contamination (rows 28-33).
- Missing or garbled refs (Kubernetes, etcd, reference controllers, row 109's range): the correct citation is software or docs that no scholarly index holds.
- Title does not name the entity: Dafny, Ivy, Sieve, Acto, LVR, ConsL. The anchor name and the paper title share no tokens.
- Possible citation-number mismatch: row 195 maps [33] (Anvil) to an EPR list, and row 105 cites Twine for Kubernetes data-store bottleneck. Low confidence in the mapping.
- Body-only support: "authors report spending months" and "70 bugs across 16 controllers" cannot be checked from title and abstract.
- Multi-ref sentences where one marker supports one sub-claim ("Ivy [72,78] ... first-order logic [76,77]"): the anchor must be split per marker, not per sentence.
