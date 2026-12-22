# Group G memo: what makes a reference the right one for a spot

Sample: 189 in-text citations (0 unusable) from Open vSwitch (NSDI'15, 49 rows), Serval (SOSP'19, 70) and ccfs (FAST'17, 70). They point at 134 distinct works and form 143 distinct bracket groups. All counts below were computed from `group_G_labels.jsonl` by script.

## a. Scheme

Seven fields per row, plus `group_size` (references in the same bracket).

**anchor** – what the citation hangs on in the sentence.
- `named_artifact` (60): a system, tool, language, protocol, benchmark or author-named work ("Z3", "Lee et al.").
- `work_class` (51): a group of prior work described generically ("Many classification algorithms…").
- `claim` (46): an assertion about the world or about a prior finding; nothing is named.
- `named_concept` (29): a named technique or term ("tuple space search", "two-safety").
- `own_system` (2), `quote` (1).

**function** – what the citation does.
- `support` (49): evidence for a claim. `identify` (41): pointer for something mentioned. `exemplify` (35): member of a class the sentence lists. `use` (33): something the paper adopts, runs, builds on or credits. `position` (23): prior work whose limit, difference or complementarity is stated. `further_reading` (8): survey or "see X for details".

**choice** – how much freedom the authors had.
- `forced_by_name` (63): the name fixes the work and one document is the obvious one.
- `forced_by_content` (20): nothing is named, but the statement is about one specific study, number or document.
- `version_choice` (19): the thing is fixed, the document is not (site vs. paper, conference vs. journal).
- `representative` (76): one of a set that all satisfy the description; the set could grow or shrink.
- `open` (11): loose fit; many unrelated sources would serve.

**source_type**: `paper` 148, `web_doc` 12, `report_thesis` 9 (also arXiv, analyst report), `spec` 8, `survey_book` 7, `news_list` 5 (LWN, mailing lists).

**evidence_needed** – the least one must read to confirm the candidate is the right reference: `title` (bibliographic record) 70, `abstract` 59, `body` 48, `nonpaper` (a web page or post must be opened) 12.

**discovery** – most plausible route to the reference: `subfield_canon` 59, `own_work` 56, `niche_search` 34, `used_artifact` 16, `practitioner` 13, `general_or_adjacent` 11.

**author_relation**: `other` 132, `self` 55, `same_group` 2.

## b. Rules

**R1. A name in the sentence decides the reference, and one is enough.** Of 92 rows with a named anchor (artifact, concept, own system, quote), 63 are forced_by_name and 18 version_choice. Of 59 distinct groups anchored on a named artifact, 56 hold a single reference.
- "a solver such as Z3 【[31]】" → *Z3: An Efficient SMT Solver*
- "we adopted optimistic concurrent cuckoo hashing 【[6]】" → *MemC3: Compact and concurrent memcache with dumber caching and smarter hashing*

Exceptions. (i) Version choice (18): "using Rosette 【[80,】81]" cites both Rosette papers; "re-programmable through Open-Flow 【[27]】" cites the ONF specification page, not the well-known CCR paper. (ii) Named concepts without a single origin (8 representative, 1 open): "a timely topic due to NFV 【[9,】22]" → NetVM and ClickOS; "functional correctness through refinement 【[53]】" → Lamport's unpublished *Computation and State Machines*. (iii) The name is often absent from the title: among the 63 forced_by_name rows, the record suffices for 38, the abstract is needed for 17, the body for 8 ("VMware's NVP network virtualization controller 【[19]】" → *Network Virtualization in Multi-tenant Datacenters*, whose abstract never says "NVP").

**R2. A generically described class gets a list, selected by the property stated in the sentence.** 48 of 51 work_class rows are representative. Of 19 distinct work_class groups, 12 have three or more references and only 3 have one; the largest is 8.
- "making them unsuitable for dynamic OpenFlow flow tables 【[7,】8,33,38,40]" → *Tradeoffs for Packet Classification* (+ HiCuts, HyperCuts, EffiCuts, Woo)
- "recent microarchitectural attacks 【[15,】51,61]" → Foreshadow, Spectre, Meltdown

Lists mix classics with the newest entry (HiCuts 1999, EffiCuts 2010, SAX-PAC 2014 in one bracket) and sometimes include the authors' own work (8 of 51 rows self). HiCuts is cited three times, each for a different property (lookup speed, update cost, memory). Exception: closed classes, e.g. "prior push-button LLVM verifiers 【[65,】75]", where the set is exactly two papers by the authors.

**R3. Claims split into two kinds that behave differently.** Of 46 claim rows, 17 are forced_by_content: the sentence reports what one study found, and that study is cited, usually alone (16 of 19 distinct forced_by_content groups are single).
- "the applicationlevel crash-consistency vulnerabilities discovered recently 【[35]】" → *All File Systems Are Not Created Equal…*
- "newer versions of ext4 re-order even more 【[53]】" → a Ts'o patch on the ext4 list
- "has already been shown to be useful for classifying packets to separate queues 【[36]】" → *Using Hardware Classification to Improve PC-based OpenFlow Switching*

Another 28 (20 representative, 8 open) are general truths where the reference is weakly determined: "Adding synchronization primitives to concurrent programs adds overhead and reduces performance 【[19,】21]" → *A Pragmatic Implementation of Non-blocking Linked-lists* and *Wait-Free Synchronization*; "in rare cases we can achieve both correctness and performance 【[39]】" → *Hogwild!*. Claims get one reference (29 of 38 distinct claim groups) or two (7); long lists are rare (2).

**R4. Own work is used heavily and reused.** Self-citations are 55 rows (29%) but only 24 of 134 distinct works (18%): own papers are reused, e.g. the ccfs authors' OSDI'14 study is cited 12 times in my sample (10 times to support a claim, twice for its tools). 12 of 20 forced_by_content rows and 17 of 46 claim rows are self: "ext4 re-orders more than ext3 【[35]】" → the authors' OSDI'14 study; "early research suggested it was sufficient 【[3]】" → *Ethane* (two OVS authors). Related-work sections are less self-centred (11 self of 71 rows vs. 16 of 39 in introductions).

**R5. When the fact lives outside the literature, the reference is not a paper.** 41 rows (22%), 35 of 134 distinct works (26%). Protocols get standards ("BFD 【[14]】" → RFC 5880), products get vendor pages, tools get homepages, kernel behaviour gets a patch or an LWN article, and "is considered to be of minor consequence 【[27]】" → the Mercurial wiki.

**R6. Section predicts function** (no single example shows this; counts only). Related work: exemplify 21 + position 18 of 71. Introduction: support 18 + identify 12 of 39. Body: support 24, identify 23, use 14 of 79. References are re-cited when their entity recurs: 55 of 189 rows are repeat mentions within the sample.

## c. Evidence needed to confirm fit

| evidence | rows | typical case |
|---|---|---|
| title / record | 70 (37%) | named thing whose name is in the title, author-named work, spec, survey |
| abstract | 59 (31%) | name appears only in abstract; topical claim; class membership by topic |
| body | 48 (25%) | a specific number, property, assumption or term inside the paper |
| nonpaper | 12 (6%) | a web page, post or document has to be opened and read |

By anchor: named_artifact is mostly title (41 of 60); claim is mostly abstract (20) or body (14) and rarely title (6); work_class is the hardest (body 22 of 51), because the class is defined by a property papers do not advertise: no classifier abstract says "our updates are expensive", and "Like many previously verified systems [30,36,49,65,75], we assume that the system runs on a single core" is checkable only in each paper's assumptions section. By function: identify and use are title-level (45 of 74); support needs abstract or body (37 of 49) or a non-paper (7).

Two further cases. For `position` rows the record confirms *which* paper is meant, but the stated limitation ("does not mention problems with flows of different forms or priorities") can only be checked in the body, sometimes only by absence. And in a few rows the reference merely names the entity while the fact is the authors' own knowledge ("use a minimum of about 15 table lookups per packet", "about 3,000 lines of Python code"); I doubt the cited papers contain these figures.

## d. Discovery

- `own_work` (56) and `used_artifact` (16), 38% together: nothing was searched. The authors wrote it, ran it or implemented it (OpenFlow, Netperf, Filebench, the RISC-V manual).
- `subfield_canon` (59): known to any active researcher in the area (KLEE, seL4, Featherstitch, soft updates, DIFANE).
- `niche_search` (34): recent proceedings or a deliberate related-work sweep (SAX-PAC, CacheFlow, Amino, Valor).
- `practitioner` (13): LWN, kernel lists, vendor documentation, project wikis, a Gartner report; found by working in the ecosystem.
- `general_or_adjacent` (11): Bloom filters, ARIES, Spectre, the memory-consistency primer, Hogwild!.

Writing these sentences today I would resolve names first (name → canonical paper, then pick the version); for a class, start from a survey or the newest member, follow its related work and check the stated property in each candidate; for a specific finding, go to the study that produced it; for system behaviour, go to documentation, changelogs or mailing lists. A newcomer can do the name lookups and assemble a plausible class list. An expert additionally knows which non-scholarly or obscure source holds the fact (a patch, a wiki page, "Fine-grained ordering interfaces 【[4,】5,13]" → a PhD thesis from the authors' lab), which members of a class reviewers expect (Featherstitch, Spectre/Meltdown), and properties stated only in paper bodies.

## e. What a tool could do

Reliably:
- Name → canonical reference for named artifacts and concepts (about a third of rows are forced_by_name, most at title or abstract level), provided it indexes names found in abstracts and bodies, not only titles (NVP, Valor, Alice/BoB, "symbolic profiling").
- Re-attach an already-used reference when its entity recurs (55 repeat rows).

With caveats:
- Class lists: it can propose topical candidates (classic plus recent) and a size of 3–5, but membership by property needs full text.
- Version choice: offer the alternatives (specification page vs. paper) and let the author choose.
- Specific prior findings: retrievable if full text is indexed ("38 lines in SQLite and 240 lines in MariaDB" → the CFS paper), not from abstracts.
- Non-paper sources: it can recognise that a spot wants a specification or documentation page and find stable ones (RFCs, standards, homepages); patches and wiki pages are harder to find and verify.

Should not attempt:
- Supplying the authors' unpublished facts, or guessing self-citations without the authors' own bibliography (29% of rows).
- Loose analogy citations in introductions (Hogwild!, non-blocking linked lists, the Torvalds epigraph): the choice is taste.
- Inspiration and credit ("Drawing inspiration from CuckooSwitch 【[42]】"): only the author knows.
- Verifying negative statements about prior work ("does not mention…").

## f. Surprises and limits

Surprises. (1) Venue rank and citation counts say little: of 148 paper rows 105 are rank A, but 32 have no rank in the database (among them TACAS, CACM and Hot Interconnects papers), and 22% of rows are not papers at all. `times_cited` looks unreliable (Yggdrasil is listed with 4). Median age of a cited work is 4 years, but 34 rows are 15 or more years old. (2) How little is searched: 38% of rows come from the authors' own work or tools. (3) The opening of the ccfs introduction spends five sampled references on concurrency, computer architecture and machine learning, none about file systems.

Limits. Three papers, two from groups extending a long line of their own work and one operational-track paper; the self-citation and named-artifact shares may not generalise. One labeller; `choice`, `evidence_needed` and `discovery` are judgements, and `discovery` is inferred, not observed. I did not open the cited papers: the abstract/body boundary rests on the supplied abstracts (missing for 79 rows) and on memory, and several "body" labels (single-core assumptions, classifier update cost, Terauchi–Aiken's terminology) are recollections. Extraction: 8 rows have flawed cited metadata (empty or garbled titles); one row duplicates another's marker (FAST #32/#34; I read #34 as the second "[35]"); the Torvalds epigraph is fused with the first sentence; one sentence is truncated at "procs[pid]."; some section labels are wrong ("3: ret"). Only sampled members of each bracket were labelled.
