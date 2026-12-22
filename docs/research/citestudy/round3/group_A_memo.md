# Group A memo: what makes a reference the right one for a spot

Data: 181 rows from three papers (ASPLOS'19 Race Trees, 50; NSDI'20 Puffer/Fugu, 70; ATC'16 RDMA guidelines, 61). All are labelled, none unusable; 7 carry an `extraction_note` (three NSDI rows whose sentence was a table dump were recovered from the PDF). They cover 116 distinct citation spots (bracket groups) and 104 distinct references. Counts are computed by script from the label file.

## a. Scheme

Seven hand-assigned dimensions, plus computed `n_in_group`, `self_cite` and `n_uses_of_ref_in_sample`.

**anchor** — what the citation is attached to in the sentence.

| value | definition | rows |
|---|---|---|
| name | a proper name (system, algorithm, tool, dataset, standard, product, author) designating the cited work | 54 |
| claim | a proposition or number in the authors' voice | 50 |
| class | a phrase for a set of works ("rate-based approaches", "prior work") | 48 |
| described_item | an unnamed thing taken from one source ("the library found in [7]") | 21 |
| term | a generic concept or device type | 8 |

**function** — the job the citation does at this spot.

| value | definition | rows |
|---|---|---|
| exemplar | one instance of a described category | 46 |
| evidence | backs a factual claim | 38 |
| describe_related | states what a specific prior work did, found or claimed | 30 |
| uses | a tool, dataset, formula, number or setup the authors adopted | 29 |
| identify | credits the source of a background concept, standard or product | 15 |
| baseline | a system compared against or improved upon | 10 |
| contrast | cited to say how it differs or falls short | 10 |
| pointer | sends the reader elsewhere for overview or detail | 3 |

**choice** — how constrained the selection was.

| value | definition | rows |
|---|---|---|
| forced | the sentence designates this work; only another version of it could substitute | 82 |
| set_member | one of several interchangeable members; the set is what must be right | 57 |
| discretionary | one of many plausible supports; another author might pick differently | 26 |
| canonical | the conventional source, though alternatives exist | 16 |

**group_logic** — why the bracket holds as many references as it does: single 105 rows (85 spots); sample of a larger literature 27 (10 spots); independent_support for one claim 22 (11); exhaustive list 19 (6); versions of one line of work 8 (4).

**verify_with** — the least one must read to confirm fit: body 79, abstract 52, title 50.

**cited_kind** — paper 153; preprint_or_techreport 9; web_data 5; spec_standard 5; survey_book_notes 4; vendor_doc 4; thesis 1.

**discovery** (my inference of how the authors knew it) — subfield_core 89; own_circle 31; targeted_search 31; classic 14; project_practice 13 (known from hands-on use, not literature); chained 3 (via another cited paper).

## b. Rules

**R1. A name in the sentence fixes the reference.** 50 of 54 name-anchored rows are forced, and 41 of 44 name-anchored spots hold a single reference.
- "Another popular algorithm ... is Gradient Boosting [15]" → *Greedy Function Approximation: A Gradient Boosting Machine*
- "we used BBR [9]" → *BBR: Congestion-based congestion control*
- "Pilaf [24] and FaRM-KV [13]" → *Using one-sided RDMA reads to build a fast, CPU-efficient key-value store*

Exceptions: the four non-forced rows include a version choice, a method with several standard references (bootstrap) and an author named as an overview pointer ("we refer the reader to Yin et al. [46]"). The name is often absent from the title: only 23 of the 50 forced-name rows can be confirmed from the title; 15 need the abstract (HERD, PyRTL, DrTM, MPC, AdaBoost) and 12 the body, because the sentence asserts a detail of the named system ("DrTM-KV [30] ... that instead use 2-3 small READs"). The version is not determined by the sentence: "introduced in 1995 by Freund and Schapire [14]" cites the 1997 journal paper; XGBoost and Binnig et al. are cited as arXiv.

**R2. A class phrase needs a set, and the set's size depends on the field's maturity.** 16 of 19 class-anchored spots are multi-reference (mean 3.25 references per row, against 1.11 for names). There are two regimes:
- exhaustive roll call in a young area, where omission would be an error (all 6 exhaustive spots but one are in the ATC paper): "several key-value storage systems [24,13,20,30,28] and distributed transaction processing systems [30,12,14,11]";
- a representative sample of 2–6 in a mature area: "rate-based approaches ... [20,23,27], buffer-based algorithms ... [18,38,39]" → *BOLA: Near-optimal bitrate adaptation for online videos*, among others.

Exception: a class phrase can be a disguised name. In "sophisticated algorithms based on control theory [46] or reinforcement learning [25] did not outperform simple buffer-based control [18]", each phrase denotes the one algorithm that was run (10 class rows are forced).

**R3. A claim is the least constrained anchor.** Of 50 claim rows, 18 are discretionary, 14 set_member, 9 canonical and 9 forced. It is forced when the claim is a number or finding taken from one work ("3.2-14% [40]" → *CS2P*; "99.42% ... 108µJ/pred [13]" → *Backpropagation for energy-efficient neuromorphic computing*). It is canonical when a normative or classic source exists ("link layer flow control [1]" → *InfiniBand architecture specification*; "is beyond current capabilities [15,16,31,45]" → *Difficulties in simulating the internet*). Otherwise the authors cite whatever they know contains the fact, often a paper about something else:
- "only 24,328 (4%) of those streams had any stalls, mirroring commercial services [22]" → *The QUIC transport protocol: Design and Internet-scale deployment*
- "common size of data items used in services such as memcached [25]" → *Scaling Memcache at Facebook*

Contestable claims attract 2–4 independent supports (11 such spots): "it is well known that observed throughput varies with file size [7,32,47]".

**R4. Borrowed material is cited by a bare pointer, and only the authors know the source.** 13 of 21 described_item rows are forced, and 13 need the body to verify.
- "the 14nm standard cell library found in [7]" → *Performance prediction for multiple-threshold 7nm-FinFET-based circuits ...* (the title says 7nm)
- "we use an open source tool [40]" → *Towards an Integrated Strategy to Preserve Digital Computing Performance Scaling Using Emerging Technologies*
- "Following [46], Fugu defines the QoE" → *A control-theoretic approach for dynamic adaptive video streaming over HTTP*

**R5. A small core of references is reused in different roles.** In the NSDI sample 36 of 70 rows, and in ATC 41 of 61, go to references cited at least three times. Pensieve appears in 10 rows with five functions (baseline, describe_related, contrast, uses, exemplar); MPC in 8 rows with five. ASPLOS is the exception (6 of 50 rows). The right reference is often already in the bibliography; what changes is which part of it the sentence leans on.

**R6. How many.** 85 of 116 spots (73%) hold one reference. Baseline, pointer and described_item spots hold exactly one, with a single exception. Multi-reference spots arise from four causes only: class sample (sizes 2–6), exhaustive list (2–5), independent support (2–4) and versions (2).

**R7. Authors prefer their own circle when the slot is open.** 30 rows (16.6%) are self-citations. Six of the 26 discretionary rows go to own or colleagues' work: "known modeling frameworks [11]" → *Charm*; "import real-world data into repeatable emulators [45]" → *Pantheon*.

## c. Evidence needed to confirm fit

| verify_with | rows | typical cases |
|---|---|---|
| title | 50 (28%) | name in title; class word in title (*A buffer-based approach ...*) |
| abstract | 52 (29%) | system named only in the abstract; class membership; headline numbers ("12-25%") |
| body | 79 (44%) | a specific section, number, formula, testbed description |

Evidence needs the body in 27 of 38 rows, uses in 16 of 29, contrast in 7 of 10 and describe_related in 13 of 30. Exemplar (36 of 46) and identify (13 of 15) are settled by title or abstract. 35 of 50 claim rows need the body, against 13 of 54 name rows.

Fourteen rows (8%) cite something that is not a paper: the InfiniBand specification (3 rows), ISO DASH, TPC-C, Mellanox and Intel product documents (4), the FCC trace website (2), a course blog post, a white paper on broadcast law and a DARPA programme document. Confirming these means reading a specification clause or a datasheet.

The database holds an abstract for 115 of 181 rows. Of the 52 rows I judged verifiable from the abstract, 12 have none there. Taking body-verified and non-paper rows together, 84 rows (46%) cannot be confirmed from title and abstract.

## d. Discovery

- **subfield_core (89 rows, 49%)**: direct competitors and neighbours. Median age 3 years; 67 of 89 are A-ranked. The authors knew these by heart. Today I would start from two or three seeds (Pensieve and MPC; HERD and FaRM) and take their citing and co-cited papers, which should recover the sets without expertise.
- **own_circle (31)**: no search involved; a newcomer cannot reproduce this.
- **targeted_search (31)**: looked up to fill a specific slot — sensor examples, comparison chips, a thesis on time-based ADCs, a 1999 control paper for "a long history [36]". Only 5 of 31 are A-ranked and the median citation count is 58, against 450 for subfield_core. 22 of the 31 are in the ASPLOS paper, where architects reach into circuits, sensors and machine learning. Keyword search on the noun phrase works; newcomer and expert are on equal footing.
- **classic (14)**: Breiman, SSIM, the bootstrap, CONSORT, Floyd and Paxson. Median age 18 years. A textbook or the method's name finds them.
- **project_practice (13)**: tools, datasets, specifications and datasheets the authors worked with; they come from the lab notebook.
- **chained (3)**: the FCC traces via Pensieve's setup; LCA via the compared chip's own references.

The expert's advantage is largest on indirect evidence (knowing that the QUIC paper reports YouTube rebuffering) and on exhaustive lists, and smallest on named things and classics.

## e. What a tool could do

**Reliably**
- Resolve a named system, tool, dataset, standard or method to its reference (R1), if it matches on abstracts and aliases as well as titles and leaves the version choice to the author.
- Look in the draft's existing bibliography first (R5).
- Propose the canonical source for a named classical method.

**With caveats**
- Class lists: generate candidates by co-citation around seed papers and say whether the list looks like a sample or a roll call. It cannot certify completeness.
- Claim evidence: retrieve candidates, but mark them unverified unless the full text was checked. For 27 of 38 evidence rows the abstract is not enough, and the source may be topically unrelated (QUIC for stall rates).
- Suggest a kind of source when no paper fits: for "NICs must DMA a completion queue entry for completed RECVs [1]", say "cite the specification".

**Should not attempt**
- Borrowed-item spots (R4). For "scaled energy results for the 14nm node from [3]" only the author knows the source; the tool should ask.
- Statements about a detail of a specific paper without its full text: "CX3, which is the NIC used in prior work [27,30]".
- Guessing self-citations, or facts known from operating a system ("a law that allows nonprofit organizations to retransmit ... [1]").

## f. Surprises and limits

- Nearly half the citations need the body, and titles can point the wrong way: a 7nm paper for a 14nm library; *Low-Cost Sorting Network Circuits Using Unary Processing* for "minimal changes in their interfaces [25]".
- One citation seems driven by a title word: BOLA, a Lyapunov-optimisation scheme, is listed under "machine-learned systems ... achieving near-'optimal' performance [25,37,39]".
- Venue rank is not a selection criterion outside the home subfield: 64 of 181 rows have no rank, including 20 of 31 targeted_search rows.

Limits. Three papers, one annotator. Rows from the same bracket are not independent, so I give spot-level counts where it matters. `choice` and `discovery` are inferences about the authors, not observations; the split between subfield_core and targeted_search is the least certain. I did not open the cited works: `verify_with` rests on database abstracts where present and otherwise on my memory (notably CS2P's and Esser et al.'s numbers, the QUIC paper's video statistics, FaRM's NIC-cache discussion, and Najafi et al. on sensor interfaces). The NSDI rows have gaps, so reuse counts are lower bounds. One cited title was mis-extracted (netmap) and labelled from its raw reference.
