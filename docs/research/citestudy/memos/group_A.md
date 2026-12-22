# Group A rules memo: citation intent in "The Bedrock of Byzantine Fault Tolerance" (NSDI'24)

Scope: all 160 rows in group_A come from ONE paper, a BFT design-space/framework paper with a ~257-entry bibliography. Everything below describes this paper's habits and may not generalise to other systems papers (e.g. cache or storage papers). About a quarter of labels are low confidence (no abstract for many refs).

## 1. Counts (n = 160)

| anchor_type | n | role | n | granularity | n | substitutable | n | abstract_sufficient | n |
|---|---|---|---|---|---|---|---|---|---|
| topic | 49 | example_in_list | 106 | phrase | 84 | some | 77 | partial | 72 |
| named_entity | 43 | support_claim | 32 | word | 47 | no | 48 | yes | 65 |
| technique | 32 | use_or_build_on | 13 | clause | 16 | yes | 35 | no | 15 |
| claim | 17 | credit_origin | 6 | sentence | 13 | | | na | 8 |
| fact_number | 11 | compare_contrast / background / other | 1 each | | | | | | |
| term | 8 | | | | | | | | |

support_location: abstract 81, body_only 37, title 33, not_a_paper 7, unknown 2. Findability: chained 55, known_classic 39, name_lookup 36, keyword_search 26, own 4. 7 rows flagged extraction_error (empty ref, mangled table/figure text, heading fragments). 7 not_a_paper (white papers/web pages and a draft).

Most striking: two thirds of citations are list members ("e.g.", "such as", or a bare bracket list of 5-55 refs), and only 30% are non-substitutable.

## 2. Candidate rules

**R1. When a named system/protocol sits immediately before the marker after "e.g.," / "such as" (cue + name), the right citation is the paper that introduced that system; check it by matching the name in the title or, failing that, the abstract.** Examples: "Speculative protocols, e.g., Zyzzyva [157]" -> *Zyzzyva: speculative byzantine fault tolerance*; "tools such as DistAlgo [180]" -> *A language for distributed algorithms* (name only in abstract); "e.g., Troxy [175]" -> *Troxy: Transparent access to BFT systems*. Exception: the name is often absent from the title: "Aardvark [86]" -> *Making BFT systems tolerate Byzantine faults*; "Scrooge [222]" -> *Scrooge: Reducing the costs...* (name in raw only); "Q/U [5]" -> *Fault-scalable BFT services*; "BFTSim [226]" -> *BFT protocols under fire*; "Chained-HotStuff [252]" -> *HotStuff* (variant defined in body). Tools must search abstracts/body and the ref_raw string, not titles alone.

**R2. When the anchor is a category/topic phrase followed by a long bracket list (>=5 refs), any paper whose title/abstract is about that topic is acceptable; check by topic match against title+abstract.** Examples: "multi-leader protocols [22,33,39,136,233,243]" -> *FnF-BFT*, *RCC*, *Mir-BFT*; "DAG-based BFT protocols [42,100,...]" -> *Aleph*, *All you need is DAG*; "several surveys and empirical studies [7,8,...]" -> *Scaling byzantine consensus: A broad analysis*. 35 rows are substitutable=yes and 77 'some'. Exceptions: topic lists include self-citations and weak fits (see R7 and section 4).

**R3. When a quantity or bound appears (3f+1, 5f-1, 7f+1, 2f+1, f+1), the right citation is a paper that states or proves that bound; check by finding the number in the abstract, otherwise body.** Examples: "its proven lower bound, 5 f -1 [12,161]" -> *Good-case latency of byzantine broadcast* and *Revisiting optimal resilience of fast byzantine consensus* (both state it in the abstract); "7 f + 1 [228]" -> *Bosco: One-step Byzantine asynchronous consensus*; "safety can be guaranteed using 2 f + 1 replicas [..242]" -> *Efficient Byzantine fault-tolerance*. Counter-example: "at least 3 f +1 replicas to guarantee safety [59,60,91,111,170]" cites secondary papers (e.g. Correia et al.) rather than the original Lamport/Pease result, so origin-checking fails here.

**R4. When a sentence defines or quotes a term ("is responsive if", "Order-fairness is defined as: ..."), the right citation is the paper that introduced the term; check by finding the definition text or the coined term in title/abstract.** Examples: quote "if a large number of replicas receives a request t 1 before ... [150]" -> *Order-fairness for byzantine consensus*; "A BFT protocol is responsive if ... [208]" -> *Hybrid consensus* (originator), with *On the optimality of optimistic responsiveness* as a later co-cite; "randomization [48]" -> Ben-Or 1983; "failure detectors [80]" -> Chandra-Toueg. Exception: "State Machine Replication (SMR) algorithm [163,221]" cites Schneider's tutorial rather than Lamport's original alone.

**R5. When an "e.g."-attached name also carries a specific design detail ("replicas, e.g., SBFT", "waiting for a predefined upper bound"), the title/abstract identifies the entity but not the detail; verify entity first, then flag the detail as body-only.** Examples: "e.g., SBFT [131]" (detail: wait for upper bound); "e.g., Casper [68]" (new leader aware of highest order); "e.g., HotStuff [252]" (replace quorum signatures by threshold signature). 72 rows are abstract_sufficient=partial, mostly of this kind.

**R6. When a survey is cited for an explanatory or "advantages" claim ("This separation leads to several advantages [103]", "might unnecessarily recover non-faulty replicas [103]"), the cited paper is a survey/tutorial (here Distler's CSUR survey) and the support is body-only; check by matching the survey's topic only.** Four rows cite [103]; abstract_sufficient=no for these.

**R7. When a citation range hides one slot among dozens (55-cite permissioned-blockchain list), the cited paper may only loosely match; treat such slots as soft and verify only that the paper is in the general area.** Examples: "permissionless blockchains [64,...]" includes *Corda white paper*; "firewalls [..219]" includes *Proactive obfuscation*; "SCADA systems [..256]" resolves to a certification-authority paper.

## 3. How these authors chose papers

- Classics dominate for well-known mechanisms (PBFT, Zyzzyva, Paxos variants, Ben-Or, Chandra-Toueg, SMR tutorial), with 1982-2011 papers heavily represented, while the "recent line of work" slots point to 2019-2023 conference papers (HotStuff-2, Kauri, Themis, FnF-BFT 2023). No clear venue snobbery: refs include PODC, DSN, VLDB, SOSP, OSDI, ePrint, Journal of Systems Research, white papers and web pages.
- Completeness over selection: lists of 18-55 refs enumerate nearly every paper in a subarea ("BFT protocols have been analyzed in several surveys [18 refs]"). Evidence: duplicate marker [141,141] and repeated refs across slots ([103], [157], [252], [131] each appear 4+ times).
- Self/group citation is visible but small (4 rows: ResilientDB, PoE, RCC, ParBlockchain; the paper's authors include Amiri and Sadoghi), always inside lists rather than as isolated key evidence.
- Industry/web sources appear mainly in the introduction list (Quorum, MultiChain, Chain, Corda, Diem): 7 not_a_paper rows.

## 4. Hardest cases for an automatic tool

1. Name not in title: "Aardvark [86]", "Scrooge [222]", "Q/U [5]", "BFTSim [226]", "REBFT [104]", "Zyzzyva5 [157]" (variant defined in body). Needs abstract/body or ref_raw search.
2. Numeric bounds citing secondary sources: "5 f -1 [12,161]" vs original; "3 f +1 [59,60,91,111,170]". Needs a number-aware match.
3. Same ref reused for different slots or different versions: PBFT [73] vs TOCS [75] ("signatures[73] or MACs[75]"); Distler [103]; HotStuff [252] cited for "Chained-HotStuff".
4. Weak-fit/mismatched slots inside giant lists: "locking service [86]" -> Aardvark, "SCADA [256]" -> a CA paper, "reputation-based systems [156]" -> OmniLedger.
5. GROBID damage: empty ref for the grouped range [20,67,76-78,...]; table/figure fragments ("PBFT [75] FaB [190] Bosco [228] ..."); heading-only sentences ("FaB [190]."); refs whose title field is mangled ("[solution] mir-bft").
6. Non-paper sources (white papers, web pages, ePrint drafts) have no abstract to verify against; a tool must fall back to name/URL lookup.
