# Group C memo: what makes a reference right for a spot

Sample: 210 rows from three papers (HPCA'18 Amdahl market, SIGCOMM'21 Hypergiant off-nets, CCS'17 DolphinAttack). 9 are extraction artefacts (equation, table, figure numbers); 201 are usable. All counts are computed from `group_C_labels.jsonl` by script.

## a. Scheme

Nine fields per row. Counts are over the 201 usable rows.

**anchor** — what in the sentence the citation hangs on.
- `claim` (59): a proposition about the world (fact, number, event, property).
- `category` (59): a class of works or systems; the references are members.
- `named_work` (34): a specific prior work named by author, title or "prior work [n]".
- `named_resource` (30): a named product, tool, dataset or piece of equipment.
- `named_concept` (19): a named law, metric, algorithm, standard or technique.

**function** — the rhetorical job.
- `support_claim` (60), `exemplify_class` (58), `describe_prior_work` (32: one work narrated individually), `resource_used` (24: something the authors ran, measured with or downloaded), `credit_concept_or_result` (21: origin or definition of an idea or theorem relied on), `point_to_entity` (6: identifies a product merely mentioned).

**source_type** — `paper` 139; `official_page_or_datasheet` 28; `blog_news_talk` 15; `dataset_tool_page` 10; `book_thesis_report` 5; `standard_registry` 3; `own_artifact` 1.

**substitutability** — given the sentence as written: `unique` 53 (only this work); `canonical` 44 (a conventional source exists and was used); `few_alternatives` 58 (two to ten equally defensible candidates); `open_choice` 46 (many would do).

**evidence_needed** — the least one must read to confirm fit: `title_or_name` 98; `abstract` 35; `body_detail` 48 (a number, design detail or side remark inside the text); `non_paper_content` 20 (must open a web page, datasheet or slides).

**discovery** (my inference) — `topic_lineage` 60 (predecessors and neighbours the authors' community follows); `field_canon` 46; `own_work_or_org` 31; `targeted_search` 26 (looked up to back one statement); `used_in_this_work` 24; `other_field` 14 (economics theory, EMC, MEMS engineering, speech).

**fit** — `direct` 182; `interpretive` 17 (source is topically right but the assertion is the authors' reading or a stretch); `entity_only` 2 (source identifies a thing; the assertion about it is unsupported).

**self_cite** — 29 true. **group_size** — references in the same bracket cluster: 1 (91 rows), 2 (37), 3 (35), 4 or more (38).

## b. Rules

**R1. A name in the sentence fixes the reference.** 83 rows (41%) have a named anchor; 74 of them are unique or canonical and 67 are confirmable by title or name alone.
- "Waldspurger and Weihl propose lottery scheduling" → *Lottery Scheduling: Flexible proportional-share resource management*
- "wide-band dynamic ultrasonic speaker named Vifa" → *Ultrasonic Dynamic Speaker Vifa*
- "which is known as the Karp-Flatt metric" → *Measuring parallel processor performance*

Exceptions: the title may not contain the name ("our PARSEC" → *Benchmarking modern multiprocessors*; "Censys" → *A Search Engine Backed by Internet-Wide Scanning*; "weighted speedup metric" → *Symbiotic job scheduling for a simultaneous multithreaded processor*). A product may have no official page ("Huawei HiVoice" → a forum thread, *HiVoice app, what is it for?*). A named concept can receive a non-canonical pick ("Mel-frequency cepstral coefficients" → *Speech recognition using MFCC*, an obscure 2012 conference paper).

**R2. Without a name the reference is under-determined, and proximity to the authors decides.** Of the 118 claim and category rows, 95 are few-alternatives or open-choice. Inferred discovery: lineage 43, canon 25, own work 22, targeted search 18, other field 9. 21 of the 118 are self-citations; in the SIGCOMM paper 11 of 39 claim-support citations are.
- "They peer at colocation facilities and Internet Exchange Points (IXPs) worldwide" → *Mapping Peering Interconnections at the Facility Level* (co-author's)
- "competition for shared cache and memory typically degrades performance by 5 to 15%" → *Cooper: Task colocation with cooperative games* (own lab)
- "Numerous studies cast hardware management as a market problem" → *Ginseng: Market-driven memory allocation*

Exception: 19 claim or category rows are canonical (e.g. "a popular approach in systems research" → *Dominant resource fairness*; the flattening claim → *Internet Inter-Domain Traffic*).

**R3. The number of references follows the function** (139 distinct clusters).
- Named work, resource or entity: one. 55 of 60 clusters are solo.
- Credit for a concept: one or two (9 solo, 6 pairs, 1 triple). The pair is typically origin plus a restatement: "derive from Amdahl's Law" → Amdahl 1967 and *Amdahl's Law in the multicore era*; "X.509" → RFC 5280 and a vendor explainer.
- Class exemplars: almost never one. 19 of 21 clusters have at least two members, mode 3, maximum 5.
- Claim support: 25 of 42 clusters are solo, but broad claims attract 3–7 ("They also peer directly with eyeball networks, bypassing transit providers…" carries seven), whereas a number-specific claim gets exactly its source ("Google peers with more than 7.5k networks [11]").

Groups are built for coverage: one university plus two companies (rows 0–2); one source per hypergiant (Google page, Netflix page, two Akamai papers, rows 79–82); origin plus recent follow-up. Of 37 clusters with at least two sampled members, 20 mix source types or discovery paths. Exception: some groups are redundant (Tycoon page plus Tycoon paper; two versions of Dean et al.).

**R4. Authors reuse a small working bibliography, re-purposing references.** 35 references cited more than once account for 90 of the 201 rows; 22 of those 35 serve more than one function. Henry's 1984 fair-share paper appears six times in four functions; *Hidden voice commands* serves as predecessor, class exemplar and source for "typically Mel-frequency cepstral coefficients". A reference already in the bibliography is a strong candidate for the next spot, even when a more specific source exists.

**R5. Source type follows function.** `resource_used` is 20 of 24 non-paper; `point_to_entity` 6 of 6; `support_claim` 18 of 60 (company statements, news for dated events, datasheets for hardware properties); credit goes to papers, books and standards (21 of 21). Overall 62 rows (31%) cite non-papers: 9 in HPCA, 26 in SIGCOMM, 27 in CCS.
- "Facebook … launched its own CDN in the summer of 2016" → *Akamai Revenue Growth Tanks As Apple, Facebook Shift Traffic* (news)
- "most MEMS microphones … allow signals above 20 kHz" → five datasheets

**R6. Fit is not entailment.** 19 rows (9%) cite a source that does not state what the sentence says: 18 exemplars or claim supports and one mis-keyed entry.
- "Many researchers … focus on studying possible attacks against sensors" → *A characterization of the performance of a MEMS gyroscope in acoustically harsh environments* (a reliability study)
- "a microphone can be roughly considered as a component with square-law non-linearity" → *Analysis of the effect of radio frequency interference on the DC performance of bipolar operational amplifiers*
- "inefficient when requests are over-sized" → *Amazon EC2* (a URL)

**R7. Age follows function.** Median age of the cited item is 11 years for credit, 4–4.5 for support and exemplars, 3 for narrated prior work, 0 for resources (URLs dated at access). Where citation counts exist (91 rows), canonical picks have a median of 552 against 105–205 for the other classes.

## c. Evidence needed to confirm a candidate

| evidence | rows | typical case |
|---|---|---|
| title or name | 98 (49%) | named anchors (67 of 83); class exemplars whose title names the class (24) |
| abstract | 35 (17%) | exemplars and topical claims where the cited work's main contribution is the point |
| body detail | 48 (24%) | claim support (27), exemplars justified by a design detail (13) |
| non-paper content | 20 (10%) | datasheet curves, product pages, slides, news text |

For claim and category anchors only (118): body 42, title 31, abstract 29, non-paper 16. A title-plus-abstract matcher can therefore confirm at most about half of these. All 15 rows carrying a specific number or date need the body (7) or a non-paper source (7), with one abstract-level exception. Verifying "less than 2% of BGP hijacks last longer than a week" or "MCD values … smaller than 8" means finding one sentence in a full text or in lecture slides.

Metadata is thinner than the need. The database has an abstract for 82 rows (81 of the 139 paper rows), and for only 16 of the 35 rows where an abstract is what one needs. For the 24 `resource_used` rows the name identifies the source, but only the authors know which item they used (nothing in the text implies a Keysight N5172B).

## d. Discovery

- **Canon (46) and other-field classics (14)**: recalled, not searched. An expert writing "Fisher market equilibrium always exists" knows to cite Arrow–Debreu. A newcomer can recover eponymous items by name but not the convention of pairing origin with a modern restatement.
- **Lineage (60)**: found by following a community (the DRF family; Hidden Voice Commands → Cocaine Noodles; scanning-methodology papers). Today I would take one or two seed papers and walk their references and citers. Keyword search finds the titled ones ("market-based") but not members justified by a body detail (Apollo's tokens as an entitlement mechanism).
- **Own work or organisation (31)**: known first-hand, including two non-self cases (the authors' university cluster page; a co-author's employer's DRS article). A newcomer would cite an equivalent by someone else, equally validly.
- **Used in this work (24)**: no search; copy the URL of what is on the bench.
- **Targeted search (26)**: 23 of 26 are non-papers (news, blogs, datasheets, slides, a report), found by web search for a specific fact. I would do the same, preferring the primary party's own statement ("as was reported recently by Google" → Google's blog).

Experts differ from newcomers in knowing which of several fitting works is conventional and in recalling peripheral facts inside papers they have read (Sparrow for "Spark partitions jobs into many small tasks"). Newcomers fall back on title matches; the MFCC pick looks like one.

## e. What a tool could do

**Reliably**: resolve named anchors (41% of rows) to a bibliographic entry or official URL, including datasets, tools, standards and products; propose the origin paper for an eponymous concept; rank works already in the draft's bibliography first (R4); detect duplicate entries.

**With caveats**: propose candidate sets for class exemplars (58 rows) sized 2–4 and diversified across sub-instances, presented as options because the authors' lineage and own work decide (R2); suggest topical support for qualitative claims from title and abstract, flagged "abstract-level match, not verified in text"; suggest non-paper sources via web search for events and company statements.

**Should not attempt**: choosing the reference for equipment or data the sentence does not name ("a vector signal generator [57]"); backing a number without locating it in full text; deciding which prior works deserve a narrated sentence (the 32 `describe_prior_work` rows are reference-first: the sentence exists because of the paper, e.g. the authors' own loosely related *Toauth* and *Are You Lying*); judging existing citations as wrong because the source does not entail the sentence (R6).

## f. Surprises and limits

- Two of three award papers contain duplicate bibliography entries (HPCA [35]=[37]; SIGCOMM [17]=[18]). SIGCOMM cites its duplicate as a "previously published survey", which it is not.
- A third of citations are not papers, and the same datasheets serve two jobs (exemplars of "on the market"; evidence for ">20 kHz").
- SIGCOMM cites a same-conference, same-year paper (*The Ties that un-Bind*), which no index held at writing time.
- Engineering and EMC papers are recast as "attacks" or as microphone models.

Limits: three papers, one per subfield; one coder; no reliability check. Sampling is per citation, so grouped citations are over-represented. `discovery` is inference about the authors. `fit`, `evidence_needed` and `substitutability` rest on my memory of the cited works plus titles and the abstracts supplied; I did not open the cited papers, so "interpretive" (17) and "body_detail" (48) may be mis-assigned in individual rows, and the Cooper 5–15% figure is unverified. `self_cite` was assigned by hand from author lists. Some supplied metadata is wrong (the 2019 Labovitz talk is dated 2009; ACCessory 2006; *Amdahl's Law in the multicore era* is listed under HPCA), which slightly affects the age statistics.
