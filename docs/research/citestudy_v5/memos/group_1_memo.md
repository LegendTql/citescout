# Wave 3, Task TERMS, analyst 1: memo

Papers, each read whole:
- 2305.13479, TE-CCL (SIGCOMM'24, networking / ML collectives): 64 labels
- 2503.11665, FDP flash caches (EuroSys'25, storage): 69 labels
- 2507.19254, DBMS-LLM integration (VLDB'25; **a survey**: its "D" is the survey body, its "B" is the future-challenges section): 89 labels
- 2306.10739, COLE (FAST'24, storage / blockchain; no B section, Section 2 basics is tagged D): 45 labels

That makes 267 labels: 262 first mentions (one per term per section) and 5 marked `first_in_section: false`. Those 5 are a later mention in the same section that carries a citation the first mention lacked (A* D41.3, UDFs D10.6, MHT I5.3/D2.1, MB-tree D16.7), and they are left out of every first-mention count below.

Two fields beyond the schema:
- `bracket_for`: `term` when the bracket is placed for the term (right after it, after the list it heads, or at the end of a TECH sentence explaining it); `claim` when the sentence's bracket supports a claim and the term only stands inside it; `none` when there is no bracket.
- `first_in_section`.

A bracket that attaches to an author or system name in the same sentence ("Simone et al. [x] investigate ... zero-shot prompting, ...") is not counted as citing the term. "Cited" in the counts below means `bracket_for = term` unless I say otherwise.

The survey behaves very differently from the three system papers, so I give its counts separately where it matters.

## 1. Which terms are cited at first mention, and how level and use decide it

Counts over first mentions (term-bracket / total):

| level | all | technique-like (technique, algorithm, data structure, protocol, operator) | concept / phenomenon | category |
|---|---|---|---|---|
| course | 8/101 | 2/58 | 3/31 | 3/12 |
| field | 34/95 | 16/35 | 7/33 | 11/27 |
| niche | 19/41 | 9/14 | 0/15 | 10/12 |
| other_field | 7/25 | 3/8 | 0/7 | 4/10 |

| use | cited / total |
|---|---|
| core | 15/37 |
| used | 15/36 |
| mentioned | 17/86 |
| listed | 17/66 |
| explained | 4/37 |

Per paper and section (cited, including claim brackets / total):

| paper | I | B | D |
|---|---|---|---|
| TE-CCL | 13/24 | 11/24 | 5/15 |
| FDP | 9/21 | 7/28 | 6/20 |
| COLE | 7/17 | – | 7/25 |
| survey | 7/32 | 5/11 | 3/45 |

Rules the papers follow:

- **Level is the strongest single factor, but only to rule citations out.** 93 of 101 course-level terms stay bare at first mention. Phenomena are never cited (0/11 with a term bracket). Concepts the paper names or defines itself are never cited either: niche concepts 0/15 ("DLWA", "provenance queries", "write stall", "smart contract", "sustained demand").
  - "This issue is known as write stall, which leads to periodic drops ..." (COLE D47.3)
  - "The transaction's execution program is known as smart contract." (COLE D1.4)
- **What makes a term cited is that it is specific and sourceable**: a named technique, algorithm, data structure, model, interface or theorem with an identifiable originating work. On top of that, the sentence has to use it, build on it or place it in a lineage. Cue phrases in the cited cases: "based on the X [..]", "inspired by X [..]", "Following the X design [..]", "we compute ... using the X algorithm [..]", "combines A with X [..]".
  - "Most optimizers use the α-β cost model [Hockney (1994)]." (TE-CCL B5.1)
  - "Recently, a novel indexing technique, learned index [26, 20, 15, 54], has emerged ..." (COLE I4.1)
- **"Explained" does not attract a citation**: 4/37. Textbook mechanisms explained over several sentences stay bare: the FTL and garbage collection (FDP B2.5-B3.6), the LSM-tree (COLE D16.1-D16.6, already cited in I), B+-tree complexity (COLE I4.4), convex hull (COLE D31.3). The four explained terms that are cited all have a known source: flow conservation (textbook), path formulation (SWAN, B4), multi-stream SSDs (origin), consensus protocol (one work per family).
- **Course-level terms are cited in only 8 first mentions**, and every one is either the paper's building block or a concept from optimization theory:
  - MHT (COLE): "MPT combines Patricia Trie with Merkle Hash Tree (MHT) [37] to ensure data integrity." The course-level Patricia trie in the same sentence stays bare.
  - Column-based databases, twice (COLE): "inspired by column-based databases [4, 36]" and "Following the column-based design [4, 36]".
  - Primal-dual theorem (TE-CCL): "optimality gap guarantees (based on the primal-dual theorem [Bertsimas and Tsitsiklis (1997)])".
  - Primal-dual gap (TE-CCL D59.4) and flow conservation constraints (TE-CCL I8.1), both with textbooks.
  - Floyd-Warshall (TE-CCL D45.1), the one routine CS algorithm cited.
  - DBMSs (survey I1.1), Codd 1970 in the survey's historical opening sentence.

  Routine course-level tools the design uses stay bare: Bloom filter, binary search, reverse DFS, LRU/FIFO, uniform hashing, set-associative cache, write-ahead log, LP/MILP, SHA-256.
- **Categories are cited when they are families of systems in the paper's own area**: 18/26 in the three system papers, 10/12 niche categories overall.
- **The survey leaves most terms bare** (11/88 with a term bracket, 15/88 counting claim brackets; 3/45 in its body) and cites the named works instead, one per sentence ("Jinyang et al. [x] introduce BIRD ..."). Its own taxonomy terms (DB-first, LLM-first) are bare, although Papotti's keynote that coined the pair is cited at B15.2. Famous techniques are bare there too, at their one mention: transformer (I2.2), RAG (D11.4).

## 2. Kind and number of works when a term is cited

Kinds across all 76 cited labels: origin 26, own_area_users 14, landmark 10, recent_instances 8, survey 7, mixed 7, canonical 5, textbook 4, docs 4.

Counting only term brackets: origin 26, own_area_users 11, landmark 8, recent_instances 6, mixed 6, canonical 5, textbook 4, survey 4, docs 3.

- **Origin, n = 1**, for a specific technique, algorithm, data structure or interface the design uses or descends from:
  - A* [Hart 1968], α-β model [Hockney 1994], MHT [Merkle 1989], MB-tree [Li 2006], LSM-tree [O'Neil 1996], online line fitting [O'Rourke 1981]
  - ZNS, Open-Channel and multi-stream SSDs, each with its own origin paper
  - The ratified FDP spec (docs)
  - A prior work's own technique: shortest-path schedules [Zhao], hyper-edges [TACCL]
  - A modelling method followed: "Modelling DLWA by estimating live data movement ... has been proposed before [Dayan et al. (2015)]", 0 citations today

  Of the 32 technique-like term brackets, n was 1 in 26. When there is more than one work, the origin comes first and is followed by landmarks or an instance: "learned index [26 Kraska, 20 PGM, 15 ALEX, 54 LIPP]" and "LSM-tree [41 O'Neil, 33 Li 2009]".
- **Textbook** (4, all in TE-CCL), for concepts from optimization theory: multi-commodity flow in TE, flow conservation, the primal-dual theorem (Bertsimas and Tsitsiklis), and the primal-dual gap (Boyd and Vandenberghe, a different textbook).
- **Canonical** (5): "A SSD NAND package is organised into dies, planes, blocks, and pages [Agrawal et al. (2008)]" (one bracket covering 4 list labels), and "Similar to the traditional LSM-tree's write cost [13]" (Dostoevsky 2018, a later cost-analysis paper, not the 1996 origin).
- **The systems of the paper's area that use the technique** (own_area_users), for a general-purpose formulation from another discipline:
  - "Unlike typical use-cases of the network flow formulation (e.g., in the TE context [Hong et al. (2013), Jain et al. (2013)]) ..." (TE-CCL I12.2)
  - "the path-formulation which takes a set of paths as input ... [Hong et al. (2013), Jain et al. (2013)]" (B8.1)
  - "TE solutions also use similar algorithms that we can adopt [Kandula et al. (2014), Laoutaris et al. (2011)]" (D40.3)
  - Adoption sentences about a category: "The use of Flash-based SSDs has become popular in the design of these caches ... [RIPQ, Flashield, Baleen, CacheLib, Kangaroo]" (FDP I1.4)
- **Survey or overview**, for a broad or other-field category:
  - "LLMs ... [Zhao et al. 2023, A Survey of LLMs]"
  - "column-based databases [Abadi 2009 tutorial, Mehra 2015]"
  - "cloud-native data mesh architectures [Plazotta and Klettke 2024]"
- **Recent papers that merely work on a well-known technique: yes, in 5 cases.** This is the pattern the tool should *not* copy blindly.
  - "UDFs have long served as a powerful mechanism for injecting user-defined logic into SQL-based systems [Sichert and Neumann (2022), Franz et al. (2024), Foufoulas and Simitsis (2023)]" (survey D10.6)
  - "using the Floyd Warshall algorithm [Hougardy (2010)]" (a 2010 paper on Floyd-Warshall with negative cycles)
  - "SCCL cannot scale because it uses SMT solvers [Tang et al. (2021)]" (Campion, a router-config debugging paper)
  - The second LSM-tree reference (Li 2009)
  - "Most of today's switches support copy [Doar (1993)]" and the SHArP protocol credited to the same 1993 ATM multicast report, which look like plain errors.

  All five come from different authors, against 26 origin choices.

## 3. Lists of terms in one sentence

There were 26 lists of generic terms:
- 18 had no bracket at all.
- 8 had one bracket for the whole list, always placed after the last item, never per item.
- None had a bracket per item.

Lists of *named* things (storage interfaces, LLMs, VLMs, stream tools) were 4 of 4 cited per item.

- Bare: "storage structures (e.g., row store, column store, LSM-tree, and B+-tree)" (survey I1.2, one sentence with four bare sub-lists, 11 labels); "(e.g., AllToAll, AllGather, AllReduce)" (TE-CCL I4.1); "The LOC can be configured to use FIFO or LRU eviction policies." (FDP B12.3).
- A list of research directions stays bare even when it claims a literature exists: "extensive research has gone into admission policies, application write amplification, and caching algorithms." (FDP I1.6, repeated bare in B10.1).
- What the 8 single brackets hold:
  - a pointer (TE-CCL B2.1: "(Figure 2 in TACCL [..] illustrates these communication patterns ...)")
  - the instances of two categories (TE-CCL B7.1, 9 works)
  - the canonical description of a hardware organization (FDP B2.2)
  - the origin of a taxonomy, through the author name (survey D2.2)
  - the system that defined the operators (survey B3.8)
  - one work per item (COLE I1.1: "the backbone of cryptocurrencies and decentralized applications [38, 52]", Bitcoin and Ethereum)
  - a sentence-final claim bracket, twice (survey I1.5, B3.7)
- Per item, named things: "(e.g., Multi-Stream SSDs [Kang 2014], Open-Channel [Bjørling 2017], ZNS [Bjørling 2021])" (FDP I4.1); "Open-source LLMs such as LLaMA [..], Mistral [..], DeepSeek [.., ..], and Qwen [..]" (survey I2.5).

## 4. Category terms

There were 61 category first mentions, 28 cited:
- System papers: 18/26 cited.
- Survey: 10/35 cited.
- By section: I 16/27, B 6/10, D 6/24.

- **Number of works** in the 28 cited category brackets:

  | n | brackets |
  |---|---|
  | 1 | 8 |
  | 2 | 8 |
  | 3 | 6 |
  | 4 | 1 |
  | 5 | 2 |
  | 7 | 1 |
  | 9 | 2 |

  The median is 2. The 9-work bracket is one sentence of TE-CCL's background covering two categories (WAN-TE and multicast networks). n = 1 happens when the category is exemplified by one system ("Systems like [Urban and Binnig 2024c] ...", "state-of-the-art heuristics (e.g., TACCL [..])") or stands for a broad concept (LLMs: one survey; data mesh: one overview).
- **Which works: the paper's own pool, first.** In the system papers, 52 of the 58 works in category brackets are cited in another section of the same paper as well:
  - TE-CCL's optimizers are the three systems it compares with (TACCL, SCCL, Blink).
  - FDP's flash caches are the systems it builds on (CacheLib, Kangaroo).
  - The WAN-TE bracket lists the works its background and related work discuss (SWAN, B4, Calendaring, NetStitcher, POP, NCFlow).

  In the survey, 1 of 23 is cited elsewhere: its category brackets point outward, to model tech reports and project pages. Instances are well-cited landmarks where the area has them: B4 1637 citations, PBFT 2977, Hyperledger Fabric 5826, Algorand 1962, LLaMA 30426.
- **One representative per family** when a category has sub-families: "a consensus protocol is utilized to globally order the transactions [38, 45, 7]" (COLE D1.3: Bitcoin for proof-of-work, Saleh 2018 for proof-of-stake (SSRN), PBFT for BFT).
- **Little-cited works** (under about 50 citations today, where the index knows the count):
  - SYNDICATE (46) in TE-CCL's co-optimization tools, I1.3 and B4.2
  - the arXiv tech report with 0 citations for the survey's cross-model query execution (B3.2)

  Probably little-cited but not in the index:
  - Mehra 2015 (IJRAR) for column-based databases
  - Saleh 2018 (SSRN) for proof-of-stake
  - Zhou 2024a/b (CCECE, MATEC) for Industrial Large Models
  - Plazotta 2024 for data mesh

  They appear for new or narrow categories where no landmark exists (co-optimizers, ILMs, cross-model execution), and as one family's representative or an overview. They are never the only work for an established category of the paper's own area.
- **Bare categories**:
  - Items of generic lists: 16 of 21 in_list categories bare.
  - Course-level families: "key-value database", "distributed databases", OLTP/OLAP.
  - Categories whose members the next sentences name with their own brackets: "This line of research and development is commonly referred to as Text-to-SQL" (survey D8.4) is bare, and D8.5 "Several recent works have contributed significant advances in this area." is bare too; then BIRD, NL2Weld, DBCopilot and Think2SQL each get their bracket.
  - The survey's trend sentences stay bare: "These services are typically built on microservices and serverless architectures, which now form the backbone of IT infrastructure in modern enterprises." (D21.2); "Recent developments have also popularized workflow-based architectures that use LLMs as autonomous agents ..." (D22.3).

## 5. The same term in a later section

There are 25 cases where a term cited in an earlier section appears again in a later one. It is re-cited in that section in 13 of them, with the same works or a subset in 11 of those 13. The two that differ: TE expanded into WAN-TE with 9 works, and primal-dual with a different textbook.

- **Re-cited** when the later section uses, follows or explains it, or when it stands for a prior work or a category:
  - "Following the column-based design [4, 36], we adopt an analogy between blockchain states and database columns." (COLE D15.2, the same two works as I6.3)
  - FDP's lineage repeated with the same origins at the head of the section on FDP (D1.1-D1.3)
  - "The shortest path first algorithm in [Zhao et al. (2022)] fails to leverage copy." (TE-CCL B6.4)
  - The co-optimization tools (TE-CCL B4.2, the same 3 works reordered) and flash caching (FDP B9.3, the same works minus Kangaroo)
- **Bare** in a definitional restatement, a roadmap, a list of design goals, a repeated criticism, or when an adopted structure is re-explained:
  - "Blockchain is a chain of blocks ..." (COLE D1.2)
  - "SCCL uses SMT solvers and does not scale." (TE-CCL B6.2)
  - "we propose using the LSM-tree maintenance strategy in COLE" (D16.1), followed by five bare sentences explaining it
- **The first mention in a section is not always where the citation goes.** In 3 cases it goes to the head of the paragraph that introduces or explains the term instead:
  - A* is bare at D2.2 ("a more general solution we call A*") and re-cited at D41.3 ("inspired by the A* technique in robotics [Hart et al. (1968)]").
  - MHT is bare at D1.9 and re-cited at D2.1 ("MHT is a prevalent hierarchical structure to ensure data integrity [37].").
  - UDFs are bare at D10.3 and cited at D10.6.

  Within one section, a work is re-cited for the same term in a new paragraph twice (MHT I2.2 then I5.3; MB-tree D2.10 then D16.7).

## 6. A test a program could apply

**(a) Whether to cite.** Apply the steps in order; the first that fires decides.

1. **Repeat.** If the term, or the works that would be cited for it, was already cited earlier in the paper:
   - cite again only at the first mention in a new section where the sentence follows, adopts or builds on it ("following", "inspired by", "based on", "we adopt/employ"), or where the term names a prior work's technique;
   - for a category, cite again at its first appearance in each section where its members are discussed;
   - otherwise leave it bare.
2. **Generic: leave bare** if the term is one of:
   - (i) course-level and only mentioned, listed or explained, or a routine tool the design uses (search, sort, hash, tree, filter, eviction policy, log, LP/MILP, transformer);
   - (ii) a concept, metric or phenomenon the paper names or defines ("known as X", "we call X");
   - (iii) an item of a list of generic terms;
   - (iv) a generic concept of the field with no identifiable originating work (data placement, overprovisioning, collective communication, hot/cold separation);
   - (v) the paper's own taxonomy;
   - (vi) a category whose members the next sentences name with their own brackets.
3. **Specific: cite 1 work** if the term is a specific technique, algorithm, data structure, model, interface or theorem with an identifiable source, and the sentence uses it, builds on it, explains it or places it in a lineage. This applies to course-level terms only when the paper rests on them ("combines ... with X", "based on X") or when they come from optimization theory or another discipline.
4. **Category: cite instances** if the term is a category of systems or works of the paper's area, or a family the paper positions itself against.
5. Otherwise leave it bare.

**(b) Which kind of work.**

- Specific term → its origin. For an interface or standard, the spec. For a math or optimization concept, a textbook. For a hardware organization, the canonical description. For a prior work's technique, that work.
- Category of the paper's area → 2-5 instances: the paper's own pool first (systems it compares with or builds on), then landmarks; one per sub-family if it has families.
- Broad, course-level or other-field category → 1-2 overviews (a survey or tutorial) or landmark instances.
- New or narrow category → the closest recent works, little-cited allowed.
- A general formulation in the paper's area ("the network flow formulation in TE") → the area's landmark systems that use it.

**Result on my labels (first mentions, positive = term bracket):**

| | TP | FP | FN | TN | accuracy |
|---|---|---|---|---|---|
| system papers (174) | 43 | 11 | 14 | 106 | 0.86 |
| survey (88) | 9 | 10 | 2 | 67 | 0.86 |
| all | 52 | 21 | 16 | 173 | |

For comparison, a rule using only the label fields (not course-level and core/used, or a category) reaches 0.71 on the system papers, the same as "never cite". Kind of work: 48 of the 52 true positives match (b). The 4 misses: TE cited with a textbook rather than instances; path formulation cited with its users; SHArP cited with an unrelated report; LSM write cost cited with Dostoevsky rather than an origin.

**Cases it gets wrong in my papers:**

- **FN, generic lists that do get one bracket**: TE-CCL B2.1 (pointer to TACCL's figure, 4 labels), FDP B2.2 (canonical SSD organization, 4 labels), COLE I1.1 (cryptocurrencies and dapps, 2 labels), survey B3.8. That is 11 labels from 4 brackets. A "TECH sentence explaining an organization → one canonical bracket at its end" rule would catch FDP B2.2, but it would wrongly cite the FTL and GC explanations in the same section.
- **FN, citations a careful author would not copy**: SMT solvers → Campion (I6.1), Floyd-Warshall → Hougardy (D45.1), "network flow formulation" re-cited with its users in the same section (I12.2), the rate-to-path algorithm cited with TE users (D40.3), DBMSs → Codd in the survey's opening (I1.1).
- **FP, specific terms left bare**:
  - Ethereum's MPT (COLE I2.1, D8.1), named twice without a bracket.
  - TACCL's algorithm-bandwidth metric (TE-CCL B18.1), bare until the evaluation.
  - SCCL's chunks (D5.1), credited by name only.
  - Lambert W (FDP D38.1).
  - Multi-commodity flow at I7.2, cited one sentence later.
- **FP, repeats left bare**: A* B22.4 ("inspired by A* from robotics", bare); LSM-tree D16.1; the collective optimizers category in B4.1.
- **FP, categories whose members come in the next sentence or section**: consensus protocols COLE I1.2 (cited in D1.3), authenticated indexes COLE D2.9 (MB-tree named next).
- **FP, survey only**: 10 categories in the survey's body left bare (vector databases, learned optimizers, SLMs, data lakes, cloud-native platforms, microservices or agents, ...). A survey's own body names works rather than citing its categories; the tool should probably treat category terms inside a survey's taxonomy sections like step 2 (vi).

---

## Part C: comparison with the tool's current rules

Rules my four papers contradict, or cases the rules miss. Counts are first mentions in my 262 labels unless I say otherwise.

**Contradicted or missed**

- **Lists: "a list of approaches, designs, techniques or problems ... gets one slot per item, reason category" (sentence analysis); revision 2: "a list item that is one specific technique gets its origin; a list item that is a family gets examples ... 2 per list item".**
  - What my papers do: 26 lists of generic terms. 18 have no bracket at all, 8 have one bracket for the whole list placed after the last item, and none has a bracket per item. Only lists of *named* things (interfaces, models, tools) are cited per item, 4 of 4.
  - Evidence: "storage structures (e.g., row store, column store, LSM-tree, and B+-tree)"; "workloads such as OLTP, OLAP, HTAP, BI, and even ML"; "(e.g., AllToAll, AllGather, AllReduce)"; "FIFO or LRU eviction policies"; "SaaS ..., MaaS ..., and even PaaS"; "built on microservices and serverless architectures". All bare. Applied to these sentences, the current rule would write 2 works for each of the roughly 40 items.
  - The domain list in FDP I1.2 ("social networks, microblogging platforms, and emerging IoT applications, to name a few [4 works]") also gets one bracket at the end, not one per item, against the "field's reach ... one slot per item" rule.
  - Confidence: high for these papers; three of the four papers do it.
- **"technique: a named technique or concept with an origin → its origin" and "a technique gets its citation where the paragraph first names it" carry no level test.**
  - What my papers do: course-level techniques stay bare at the first naming, even when the design uses them. Technique-like course-level terms: 2/58 cited. Course-level concepts: 3/31, all from optimization theory, cited with textbooks.
  - Evidence: "A common optimization technique to speed up read operations is to integrate a Bloom filter ..." (COLE D27.1); "A set-associative cache design is used ... while a log-structured design is used ..." (FDP I3.2); "Built on transformer architectures ..." (survey I2.2); binary search, reverse DFS, write-ahead log, uniform hashing, Patricia trie, all bare.
  - Course-level terms are cited only when the paper rests on them: "MPT combines Patricia Trie with Merkle Hash Tree (MHT) [37]" (the trie stays bare in the same sentence); "inspired by column-based databases [4, 36]"; "(based on the primal-dual theorem [Bertsimas and Tsitsiklis])".
  - What the rules miss: a test like "course-level → bare unless the sentence says the paper builds on, is based on, follows, or is inspired by it".
  - Confidence: high.
- **Phenomena treated as categories ("lock contention", "tail-latency spikes" are the rule's own examples of category slots).**
  - What my papers do: phenomena are never cited, 0/11, and terms the sentence names with "known as" stay bare.
  - Evidence: "This issue is known as write stall ..." (COLE D47.3); "long-tail latency" (COLE I7.6); DLWA defined and used throughout FDP without a bracket in I, B or D; "erase before write property"; "hallucinations".
  - Confidence: medium-high (3 papers, 11 cases; a paper whose topic is a phenomenon might differ).
- **Practice sentences: "'X typically / commonly / often does Y' ... works are systems that do it".**
  - What my papers do: practice sentences about well-known mechanisms stay bare. Of 8 practice sentences, 5 are bare, 1 cites instances, 1 cites the origin of the technique used, and 1 cites a claim source.
  - Bare: "A common solution is to make the merge operations asynchronous by moving them to separate threads." (COLE D47.4); "The use of host overprovisioning and threshold admission policy is common for reducing DLWA." (FDP B13.5); "most deployed TE solvers periodically re-solve the optimization" (TE-CCL B14.4); "almost all larger topologies use switches" (D23.3); the Bloom-filter sentence above.
  - Cited with instances: "TE solutions also use similar algorithms that we can adopt [Calendaring, NetStitcher]" (D40.3).
  - Cited with the technique's origin: "Most optimizers use the α-β cost model [Hockney (1994)]" (B5.1). This confirms the revision-2 rule that a group phrase plus its technique is one spot, on the technique.
  - Confidence: medium.
- **"A category's members: well-cited works first".**
  - What my papers do: the system papers take members from their own pool first. 52 of 58 works in category brackets are cited in another section, and they are the systems compared with or built on: TACCL, SCCL and Blink for "near-optimal collective communication optimizers"; CacheLib and Kangaroo for "state-of-the-art Flash caches".
  - Well-cited landmarks fill in where the area has them: B4, PBFT, Hyperledger Fabric, Algorand.
  - Where a category has sub-families, the brackets give one representative per family: "consensus protocol [Bitcoin, Saleh 2018 (PoS, SSRN), PBFT]".
  - Suggested change: "the paper's own pool first, then well-cited; one per sub-family".
  - Confidence: medium-high for system papers. The survey does the opposite (1 of 23 works cited elsewhere).
- **Category counts: "2-5 representative works", revision 2 "up to 3 outside the introduction and related work".**
  - What my papers do: n per cited category is 1 in 8, 2 in 8, 3 in 6, 4 in 1, 5 in 2, 7 in 1 and 9 in 2, so 8 of 28 are a single work. Those 8 are an "e.g., X" or "Systems like [x]" with one example, or one survey for a broad category.
  - The 9-work bracket is in background (TE-CCL B7.1: two categories, 9 works). It breaks the revision-2 cap of 3, and so does its whole own pool.
  - Confidence: medium. The 2-5 band holds for 17/28.
- **A general formulation in the paper's area is cited with the area's landmark systems that use it. The rules do not have this kind.**
  - Evidence: "Unlike typical use-cases of the network flow formulation (e.g., in the TE context [SWAN, B4])"; "the path-formulation ... [SWAN, B4]"; "TE solutions also use similar algorithms that we can adopt [Calendaring, NetStitcher]" (TE-CCL I12.2, B8.1, D40.3).
  - The rule would ask for an origin (one work) or a textbook.
  - Confidence: medium-low (one paper, three cases).
- **"A mere mention is cited ... in each further section" applied to techniques; and where the citation goes inside a section.**
  - What my papers do: a technique cited in an earlier section is re-cited in a later one in 13 of 25 cases, always with the same works or a subset except for 2 of the 13.
    - Re-cited: when the later sentence follows or adopts it ("Following the column-based design [4, 36]"), when the section is about its lineage (FDP D1.1-D1.3), or when it names a prior work's technique ("The shortest path first algorithm in [Zhao et al.]").
    - Bare: restatements ("Blockchain is a chain of blocks ..."), design-goal lists, repeated criticism ("SCCL uses SMT solvers and does not scale."), and an adopted structure re-explained (COLE D16.1: "we propose using the LSM-tree maintenance strategy", then 5 bare sentences).
  - In 3 sections the citation sits not at the first mention but at the head of the paragraph that introduces or explains the term: A* bare at D2.2 and cited at D41.3; MHT bare at D1.9 and cited at D2.1; UDFs bare at D10.3 and cited at D10.6. This confirms the "paragraph first names it" wording over "first mention in the section".
  - Confidence: medium.
- **The paper type is not a factor in the rules.**
  - What the survey does (VLDB, 88 first mentions): it cites 11 terms with a term bracket (15 counting claim brackets). Its body names works one per sentence ("Jinyang et al. [x] introduce BIRD ...") and leaves its categories bare: "This line of research and development is commonly referred to as Text-to-SQL" (bare, then four named works); vector databases, learned optimizers, SLMs, data lakes, agents, microservices and serverless.
  - Applied to that survey, the category rule writes about 10 brackets the authors did not.
  - Confidence: low-medium (one paper).
- **"A category member with fewer than 50 citations is written only when the paper cites it elsewhere too."**
  - Confirmed in the system papers: SYNDICATE (46) is in the own pool, and Mehra 2015 (column-based) is re-cited in D.
  - Contradicted in the survey: the 0-citation arXiv report as the only example of cross-model query execution (B3.2) is not cited elsewhere.
  - Also outside this rule's scope: little-cited works do appear as the *origin* of a method followed. "Modelling DLWA ... has been proposed before [Dayan et al. (2015)]" (0 citations) and the SSD energy model [Cho et al. 2015] (25). The rule should not block an origin for a precedent.
  - Confidence: medium.
- **Do not learn from these.** Some term citations in my papers look like errors and should not shape rules: SMT solvers → Campion (TE-CCL I6.1); SHArP → a 1993 ATM multicast report (D55.2); Floyd-Warshall → a 2010 negative-cycles note (D45.1); UDFs ("have long served") → three 2022-2024 papers (survey D10.6).

**Confirmed by my papers**

- A named interface, standard or prior technique gets one work: its origin or official document. FDP → the ratified spec; ZNS, Open-Channel and multi-stream SSDs → their origin papers, per item in a list and again with the same works in the FDP section; shortest-path schedules → Zhao; hyper-edges → TACCL. Specific technique-like terms take n = 1 in 26 of 32 brackets.
- "For a broad concept a textbook, survey or well-known system may stand": textbooks for multi-commodity flow, flow conservation and primal-dual (TE-CCL); a survey for LLMs; overviews for column-based databases and for data mesh.
- An explanation of a taught mechanism is bare, and the technique is cited where its paragraph first names it: 4/37 "explained" terms cited; the FTL, garbage collection, the LSM-tree, B+-tree and convex hull explanations are bare.
- A general sentence whose instances the next sentences give is bare: Text-to-SQL D8.4-D8.5; "MHT has also been extended to database indexes ..." (COLE D2.9), followed by MB-tree [29].
- Trend and adoption sentences cite instances: "The use of Flash-based SSDs has become popular in the design of these caches ... [5 caches]" (FDP I1.4, repeated in B9.3); "Recently, a novel indexing technique, learned index [26, 20, 15, 54], has emerged" (COLE I4.1).
  - Exceptions: the survey's trend sentences on microservices and serverless and on LLM agents are bare. Its "LLMs have emerged ..." takes a survey, not instances.
- A category is cited again at its first appearance in each section: 4 of 6 cases (TE-CCL B4.2, B7.1; FDP B9.3; COLE D15.2). The 2 exceptions: TE-CCL B4.1, whose members are named with brackets two paragraphs later, and the definitional "Blockchain is a chain of blocks".
- Within a paragraph a term's work is cited once: no within-paragraph repeats in my labels. Repeats across paragraphs of one section happen only where the later sentence uses the work (MHT I5.3, MB-tree D16.7).
- Household names stay bare: SHA-256, SQL, Linux-level tools.
- Brackets are placed right after the term they credit, mid-sentence when needed: "Merkle Hash Tree (MHT) [37] to ensure ...", "learned index [26, 20, 15, 54], has emerged", "cloud-native data mesh architectures [Plazotta and Klettke (2024)] and agent-based LLM orchestration frameworks" (where the second term stays bare).
