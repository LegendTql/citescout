# Group E memo: what makes a reference the right one for a spot

Sample: 210 in-text citations, 70 each from FoundationDB (SIGMOD'21, "FDB"), LegoOS (OSDI'18, "Lego") and the neural password-guessing paper (USENIX Security'16, "PW"). All 210 were usable (PW#118 is a merged bullet list but readable). They cover 147 distinct references and 159 distinct bracket spots. Counts are computed by script from `group_E_labels.jsonl`.

## a. Scheme

Seven hand-labelled dimensions plus `self_cite`, and computed fields (`bracket_group_size`, `refs_in_sentence`, `ref_recurs_in_sample`, `cited_age_years`, `judged_from_memory`, rule-derived `likely_discovery`).

**anchor** — what the citation hangs on in the sentence.
- `name` (61): a proper name of a system, tool, product or dataset ("Spanner [31]").
- `claim` (52): a factual proposition about the world that needs evidence (statistic, trend, event).
- `class` (51): a description of a group of works with no member named at that spot ("Many systems [...] use ... locks").
- `term` (23): a named technique, concept or standard ("OCC", "skip list", "RDMA").
- `attributed_work` (23): one specific prior study, referred to by description or author ("prior work found...", "Lim et al.").

**role** — what the citation does for the citing paper: `prior_art` 85 (positioning against related work), `support` 62 (evidence for a background claim), `basis` 23 (technique, concept or method the paper adopts), `eval_material` 19 (benchmark, dataset, baseline, configuration), `pointer` 18 (merely identifies a mentioned thing), `corroborate` 3 (prior result agreeing with the authors' own finding).

**source_type** — `paper` 150, `web_artifact` 33 (homepage, repo, product page, dataset, manual), `news_blog` 13, `book_thesis_survey` 7, `talk_preprint` 7.

**selection** — how constrained the choice is.
- `forced` (81): only one work answers the spot.
- `canonical_choice` (40): the thing is fixed, but several documents describe it and the authors picked.
- `open_set` (89): the authors chose which works to list from a larger population.

**evidence_needed** — minimum reading to confirm fit: `entry` 109 (the reference entry/title shows it), `abstract` 48, `fulltext` 35 (a detail inside the body), `nonpaper_content` 18 (a web page, news text or dataset must be inspected).

**fit** — `direct` 189, `partial` 16 (covers part of the sentence, or the fact is incidental to the cited work), `loose` 5 (tenuous or arguably wrong).

**multiplicity** — `single` 109, `members_of_class` 88, `versions_of_same_thing` 13.

The papers differ: FDB is name-heavy (33 names, 24 class, 3 claims); PW is claim- and attribution-heavy (28 claims, 20 attributed, 21 of the 35 fulltext rows); Lego has the most web sources (16).

## b. Rules inferred

**R1. The anchor type decides almost everything else.** Selection by anchor: name → 42 forced / 19 canonical / 0 open; term → 10 / 13 / 0; attributed → 19 / 3 / 1; class → 1 / 0 / 50; claim → 9 / 5 / 38. The first question at a spot is whether the sentence names one thing or asserts something about many. Exception: claims reporting a specific study's finding or the authors' own data behave like names (9 forced claims, e.g. "utilization in monolithic server clusters is around 50% [10,45]" → *Alibaba Production Cluster Trace Data*, a trace the authors analysed themselves).

**R2. A name or term normally gets one reference: its canonical document.** At spot level, 88% of name spots and 91% of term spots carry one reference (max 2); class spots average 3.5 (max 9) and claim spots 2.4 (max 9). A second reference at such a spot is another document about the same thing (13 rows): "Omid [20,58]", "Amazon Aurora [66,67]", "Amoeba [96,97]".
- The canonical document is often not a paper: 19 of 61 name anchors point to a homepage, repo, news article or talk because nothing else exists ("MongoDB [10]" → *MongoDB. https://www.mongodb.com/*; "Rockyou [90]" → *If your password is 123456, just make it hackme*, a New York Times article).
- When several documents exist, the surrounding claim picks the version: "VoltDB [52] uses command logging" → *Rethinking main memory OLTP recovery*; "Amazon Aurora [66] decouples redo log processing" cites only the 2017 paper although [66,67] appeared earlier. Counter-example: "Deuteronomy [48,51] that stores the MVCC data in TS" cites the lock-based 2011 paper and a key-range-locking paper, not the later MVCC design (partial/loose).
- Terms go to origin papers or textbooks, hence old: median age 19 years against 2–3 for claims and attributed work. "optimistic concurrency control (OCC) [44]" → *On optimistic methods for concurrency control* (1981); "MVCC [18]" → the Bernstein textbook.

**R3. Class and claim spots take an open list whose length appears to track how sweeping the wording is.** "Many systems [26,31,35,36,48,50,51,55,62]", "which sadly occurs frequently [20,23,27,45,46,67,73,75,87]" (nine breach reports; the four I sampled are news articles) and "several distributed OSes built in late 80s and early 90s [14,16,19,27,82,86,96,97]" carry 8–9. 76 of the 89 open-set rows are members of a multi-reference list. Membership is partly obligatory: the eponymous or seminal work appears ("Multi-kernel solutions [21,...]" → *The Multikernel*); the rest is the authors' shortlist.

**R4. Fit is strict for forced spots and noticeably looser for open ones.** Non-direct fit: 4 of 121 forced/canonical rows against 17 of 89 open-set rows. Examples: "Many distributed databases partition data to scale out [24,...]" → *Shared cache - the future of parallel databases*, which argues against shared-nothing partitioning; "Cloud vendors usually provision storage at different physical machines [13,103,108]" → the VMware Virtual SAN page (vSAN pools host-local disks). Motivation claims are sometimes supported by a paper that mentions the fact in passing (*The PowerNap server architecture* for low utilization) or by a loosely related blog post (*Wedge 100: More open and versatile than ever* for the difficulty of changing server hardware).

**R5. One reference serves several unrelated spots.** 42 of 147 references recur (105 of 210 rows); of those 42, 24 recur under a different anchor type and 21 under a different role. *Monte Carlo strength evaluation* is cited six times in PW: as adopted method, approach exemplar, source of a modelling detail and "recent advance"; Spanner, FaRM and Calvin each appear three times in FDB's lists. Fit is a property of (reference, sentence), not of the reference's topic.

**R6. Self-citation follows identifiable functions.** 25 rows (12%; PW 15, FDB 9, Lego 1): 16 are forced (own datasets, configurations, findings, artifacts), 12 serve `support`. PW's baselines and test sets are defined by the group's earlier papers ("PGS training set, used by prior work [89]").

**R7. Prestige is a by-product, not a filter.** Among paper sources 112 are rank A and median citation count is 211, but 16% of those with counts have fewer than 50 citations, and median citations do not differ by selection type (forced 219, open 211). Workshop papers, a co-author's thesis and vendor slides are cited when they are the thing meant.

## c. Evidence needed to confirm a candidate

- **Entry/title suffices (109, 52%).** Names and terms whose title contains the anchor (44 of 61 names), and class members with descriptive titles ("disaggregated flash [59,...]" → *Flash Storage Disaggregation*).
- **Abstract (48, 23%).** (i) Named systems whose title omits the name — 12 of 42 paper-sourced names: "Google's Percolator [55]" → *Large-scale incremental processing using distributed transactions and notifications*; "H-Store [61]" → *The end of an architectural era*. (ii) Class or claim properties stated in the abstract (Quasar's "very low utilization").
- **Full text (35, 17%; 21 in PW).** Attributed findings and configuration details (12 attributed, 10 claims, 8 class): "Researchers have found that a 6-gram Markov model with additive smoothing is often optimal [65]" → *A study of probabilistic password models*; "Previous analysis [90] found that motherboard, memory, CPU, power supply failures account for 50% to 82%" → *Disk Failures in the Real World*, whose title and abstract mention only disks; membership in FDB's lock-based list (protocol detail absent from abstracts).
- **Non-paper content (18, 9%)**, plus 22 web-artifact rows where the entry name is all there is. In total 53 rows (25%) cite web pages, news, talks or preprints; an abstract database covers almost none of them.
- Matching a name confirms identity only: "CouchDB [2] ... is being re-built as a layer on top of FoundationDB" cites the CouchDB homepage, which does not evidence the claim.

## d. Discovery

`likely_discovery` is a rule-derived guess: known by name 78 (37%), field literature knowledge 51 (24%), read in depth 30 (14%), web/grey search 26 (12%), own work 25 (12%).

- **Names and terms** were known beforehand; the task was only to look up the canonical entry. Today: search the name, prefer the document whose abstract introduces it, and check which version supports the sentence.
- **Class lists** come from the authors' map of the field, organised by a design axis they chose (lock-based vs lock-free; bundled vs unbundled). I would start from two or three seeds, follow their related work and citers, and test each candidate against the stated property.
- **Attributed findings and configurations** require having read the work; PW's authors cite their own lab's line of work and its direct competitors. Topical search over abstracts cannot find these.
- **Motivating claims** look like recall or search for anything stating the fact: news for breaches, product pages for hardware trends, an abstract's first sentence for utilization.

Newcomer versus expert: a newcomer can resolve names and find some class members by search; an expert knows the obligatory members (the eponymous paper, the seminal proposal), which version of a system paper carries which claim, and findings buried in bodies. A newcomer will more often miss title-opaque canonical papers.

## e. What a tool could do

**Reliably.** Classify the anchor from the sentence. For names and terms, resolve to the canonical entry by matching title or abstract, return one reference (two if versions exist), and fall back to the official URL when no paper exists. Check the draft's existing bibliography first (half my rows involve a reference cited more than once in the sample). Suggest list length from the anchor type.

**With caveats.** Class lists: propose candidates and check the stated property against abstracts (39 of 51 class rows are confirmable from entry or abstract), but the selection is the authors' (50 of 51 open), so output a ranked pool with seminal works flagged as must-haves. Version choice at a name (19 canonical-choice rows) needs the claim checked against each version. Motivating claims: retrieving abstracts that state the fact works for the Quasar kind; flag support that is only incidental.

**Should not attempt unaided.** Attributed findings and configuration details needing full text (35 rows) when only abstracts are available — a title-based ranker would never propose a disk-failure paper for CPU and motherboard failure shares. Self-citations and "we built on" statements ("draws heavily on previous work [49,84]") record what the authors actually used. News and product evidence needs live web search and judgment about source quality. A tool should not treat loose rows as clean positives, nor reject candidates on venue rank or citation count.

## f. Surprises and limits

- 29% of citations are not peer-reviewed papers (25% are web pages, news, talks or preprints).
- I judged 21 rows (10%) less than direct, mostly in open lists; even award papers contain imprecise citations, so "ground truth" is noisy for claim/class spots.
- Limits: three papers with distinct citation styles, so proportions will not generalise. Long lists are over-represented at row level (spot-level figures correct for this). Input section labels were often wrong (FDB related work appeared as "5s MVCC Window" and "Concurrency Control."); I used the PDFs. Database metadata had errors (Spanner listed as SYSTOR rank C), which weakens R7. Abstracts were truncated near 1,200 characters and missing for 22 paper rows. I opened no cited full text: all 35 `fulltext` labels, and every fit judgment that depends on a paper body or web page (Deuteronomy versions, FaRM's lock point, the Schroeder failure table, vSAN, Everspin), rest on my memory; 13 rows with no abstract are flagged `judged_from_memory`. `selection` and `fit` are single-analyst judgments; `likely_discovery` is inferred from the other labels.
