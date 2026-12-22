# Group B memo: what makes a reference right for a spot

Sample: 201 rows from Wasabi (ASPLOS 2019, 70 rows), Inferring Persistent Interdomain Congestion (SIGCOMM 2018, 70) and Miniature Simulations (USENIX ATC 2017, 61). One row is unusable (a list count "(1)" mistaken for a citation), leaving 200. Rows are not independent: they cover 123 distinct references and 118 distinct sentences. All counts come from `group_B_labels.jsonl` by script.

## a. Scheme

Six hand-labelled dimensions, plus fields computed from the text (`group_size`, `cites_in_sentence`, `self_citation`, `repeat_of_earlier_row`, `title_words_in_sentence`).

**anchor** — what the citation hangs on in the sentence.

- `named_entity` (78): the sentence names the cited tool, algorithm, dataset, spec or programme
- `claim` (38): a proposition about the world; the reference is evidence
- `category` (34): a class of works or tools; the reference is a member
- `unnamed_work` (21): one specific work or document is described but not named
- `author_named` (17): the cited authors are the grammatical subject
- `concept_or_technique` (12): a named technique that is not the cited work's own name

**function** — what must be true of the reference for the citation to be correct.

- `exemplify` (46): it is an instance of a category or trend the sentence asserts
- `use` (40): it is the tool, data, code or method the authors used
- `describe_prior` (32): it did or found what the sentence reports
- `support_fact` (30): it contains evidence for a factual claim
- `identify` (20): it is the named thing; nothing else is asserted
- `credit` (18): it originated the idea, term or algorithm
- `position_against` (8): the authors' design or result is set beside it (unlike, similar to)
- `precedent` (4): it did the same, which justifies a methodological choice
- `defer_detail` (2): details are left to it

**choice** — how far the sentence as written determines the reference. `forced` (117): one work fits, by name, author or unique description. `canonical_pick` (48): the thing or fact is fixed, but a handful of documents could stand for it. `open_set` (35): I could name three or more equally good alternatives.

**source_type** — paper 148, artifact_site (software, dataset, repository) 19, preprint_or_report 10, web_post (blog, mailing list, press release, Wikipedia) 8, spec_or_doc 5, regulatory 5, private_communication 3, book 2.

**evidence_needed** — the least one must read to confirm fit: `ref_entry` 102, `abstract` 51, `body` 41, `outside_knowledge` 6.

**set_role** — `single` 135, `sample` (a selection from a larger pool) 39, `same_thing_multi` (several documents for one thing) 19, `enumerated_all` (every member of a closed set) 7.

**context** — prose 191, table_or_caption 8, footnote 1. For named_entity and author_named rows, `name_in_ref_entry` records whether the name appears in the reference entry (true 83, false 12).

## b. Rules

**R1. A name in the sentence fixes the reference, and one name gets one reference.** 95 rows have a named_entity or author_named anchor; 90 are forced and 77 sit alone in their bracket.
- "Pin 【[31]】 and Valgrind [34] for native programs" → *Pin: Building Customized Program Analysis Tools with Dynamic Instrumentation*
- "In 2008, Deng et al. 【[28]】 introduced a method" → *Monitoring Persistently Congested Internet Links*

Exceptions:
- In 12 of the 95 rows the name is absent from the reference entry: "DynamoRIO 【[9]】" → *An Infrastructure for Adaptive Optimization*; "enterprise server traces collected by Microsoft Research Cambridge 【[15]】" → *Write Off-loading: Practical Power Management for Enterprise Storage*.
- In five rows the name does not settle the document, usually because the thing has no paper: "ActiveX 【[14]】" → *Microsoft Announces ActiveX Technologies*.
- A name sometimes takes a pair (same_thing_multi, 19 rows): website plus paper ("WebAssembly [2,25]"), dataset page plus algorithm paper ("CAIDA's AS-relationship algorithm [20,50]").

**R2. A description of one unnamed work is as determinate as a name, but harder to resolve.** All 21 unnamed_work rows are forced; 19 need the abstract or body.
- "seven access providers volunteered anonymized and aggregated statistics of interdomain link utilization ... 【[35]】" → *Revealing Utilization at Internet Interconnection Points*
- "a similar idea has also been applied to key-value web caches 【[5]】" → *Cliffhanger: Scaling Performance Cliffs in Web Memory Caches*

**R3. Categories and trend claims take a sample, and the list structure sets the count.** 46 rows exemplify; 25 are open_set. Cue words (e.g., such as, including, various, several) occur in 34 of 46 exemplify rows against 34 of the other 154. Every sampled bracket of four or more exemplifies, except the five registry data files.
- Itemised lists give each sub-item one reference: "taint analyses for x86 binaries 【[35]】 and Android [16]" → *Dynamic Taint Analysis for Automatic Detection, Analysis, and Signature Generation of Exploits on Commodity Software*.
- Un-itemised claims get one bracket of two to six, apparently spread across sub-cases: "correctness, security, and performance properties [1,10,16,41,43,44]" mixes C, Java and Android tools.

Exceptions: the category phrase is sometimes a paraphrase of one title, which makes it forced ("an analysis to track the origin of null and undefined values 【[8]】" → *Tracking Bad Apples: Reporting the Origin of Null and Undefined Value Errors*). Small closed sets are listed in full ("two taint analyses [20,42]").

**R4. A factual claim is cited to whoever owns the fact.** Of 30 support_fact rows, 23 are canonical_picks, 12 are not papers and 7 are self-citations. The source is the primary record or the party that measured it.
- "by 2013 Netflix accounted for a third of peak downstream traffic 【[63]】" → *Global Internet Phenomenon Report*
- "WebAssembly support is enabled in all major browsers 【[46]】" → *WebAssembly consensus and end of Browser Preview*
- "their efforts to actively maintain high peering link utilization 【[71]】" → *Taking the Edge off with Espresso: Scale, Reliability and Programmability for Global Internet Peering*

Exceptions are convenience sources: Wikipedia for "LIRS has been adopted by several production systems, including MySQL 【[25]】", a textbook for "OPT is actually a stack algorithm 【[21]】".

**R5. "Use" citations are fixed by what the authors did, not by the wording.** 40 rows; 27 name the artifact, 19 cite a non-paper and 18 are self-citations. With no name in the text the reference cannot be inferred: "validated their correctness against existing implementations 【[6,】8,19]" → *go-arc git repository*. Datasets are cited through the paper that released them, whatever its topic (rows 175–177, 182, 200).

**R6. Fit belongs to the pair (spot, reference), not to the reference.** 37 references appear in more than one row, 25 of them with more than one function. SHARDS has 11 rows across five functions. 77 rows (38%) re-cite a reference from an earlier sampled row, a lower bound.

**R7. How many.** In the 114 distinct prose sentences, 132 of 158 bracket groups hold one reference, 16 hold two, 10 hold three or more. Two is a pair for one thing (R1) or two supporting studies; three or more is a sample (R3) or a closed enumeration.

## c. Evidence needed

| function | ref_entry | abstract | body | outside |
|---|---|---|---|---|
| exemplify (46) | 29 | 17 | 0 | 0 |
| use (40) | 18 | 8 | 10 | 4 |
| describe_prior (32) | 23 | 5 | 4 | 0 |
| support_fact (30) | 4 | 11 | 13 | 2 |
| identify (20) | 17 | 2 | 1 | 0 |
| credit (18) | 10 | 5 | 3 | 0 |

The remaining 14 rows (position_against 8, precedent 4, defer_detail 2) need the body in 10 cases.

- **Reference entry (51%)**: a name or author match; enough for most identify, describe_prior and named exemplify rows.
- **Abstract (26%)**: whether a work belongs to a category, or is the work described.
- **Body (20%)**: reported numbers ("26x during record plus 30x during replay, on average 【[40]】"), benchmarks and metrics used (all four precedent rows), datasets released, side remarks.
- **Outside knowledge (3%)**: three private communications, two repositories only the authors know they used, and "C/C++ 【[52]】" → *Emscripten: An LLVM-to-JavaScript Compiler*, a 2011 paper that predates WebAssembly and cannot itself confirm the claim.

Not a paper at all: 52 rows (26%), 42 of 123 distinct references (34%). The input database had abstracts for 114 of 148 paper rows and 3 of 52 non-paper rows. For 35 of the 52 the title or URL suffices; the other 17 require opening the document or asking the authors.

## d. Discovery

- **Named tools and algorithms**: the authors already knew them. Today I would search the name and take the entry the project asks to be cited. A newcomer fails where the name is not in the title (12 rows) and where the convention is social (trace sets cited via unrelated papers).
- **Own prior work**: 46 rows (23%) are self-citations — 29 of 69 in the SIGCOMM paper, 4 of 70 in Wasabi — concentrated in use (18 of 40). Rows 64–66 cite the co-author's own analyses as the examples of JavaScript analyses.
- **Inputs and tools used** (RIR files, Grafana, MurmurHash): taken from the system's code and configuration, not from a literature search.
- **Facts**: the authors lived the events (peering disputes, FCC orders, browser launch) and cite the primary document. An expert knows which one counts; a newcomer finds secondary coverage.
- **Category samples**: from memory of the field's standard examples. I would start from a survey (row 15: "such as JavaScript 【[4]】" → *A Survey of Dynamic Analysis and Test Generation for JavaScript*) and pick members covering the sub-cases. Only an expert can assert "two taint analyses".
- **Closest prior work** (describe_prior, 32 rows): known from doing the project; a newcomer needs citation chaining from the direct ancestors (TSLP, SHARDS, Talus).

## e. What a tool could do

**Reliably**
- Resolve a named entity or named authors when the name appears in the reference entry: 83 rows (42%).
- Check the draft's own bibliography first: 38% of rows repeat an earlier reference.

**With caveats**
- Names absent from the title (12 rows): needs an alias index built from how others cite the work; title and abstract search will miss *Write Off-loading* for "MSR workloads".
- Unnamed-work descriptions (21 rows): abstract-level retrieval should work for "implementing a new WebAssembly virtual machine in JavaScript 【[42]】" → *Taint Tracking for WebAssembly*; return one answer or none, not a list.
- Category samples (46 rows): it can rank candidates and flag uncovered sub-cases, but 25 rows are open_set, so missing the authors' actual pick is not an error.
- Factual claims (30 rows): show the supporting passage, since 13 need the body, and search primary non-paper sources, since 12 are not papers.

**Should not attempt**
- Guessing unnamed artifacts the authors used (rows 172–174, 185) or private communications (3 rows): ask the author.
- Confirming reported numbers without full text (rows 44, 45, 86).
- Rejecting a candidate because its abstract does not support the sentence. In "ARC [14] and LIRS 【[9]】 can exhibit non-monotonic behavior" the references are name pointers, and row 187 says the LIRS authors reported the opposite.

## f. Surprises and limits

- A quarter of citation rows are not papers, clustered in use and support_fact.
- Authors sometimes write the sentence around the reference: phrases in rows 62 and 64–66 mirror the cited titles.
- Weak sources pass in award papers (Wikipedia, a Google Doc, a GitHub pull request) when no paper exists.
- Citation counts did not separate choice classes (median times_cited, where known: forced 164, canonical_pick 116, open_set 189).

Limits:
- Three papers, one each in program analysis, network measurement and storage. Profiles differ sharply (use: 26 of 69 SIGCOMM rows against 2 of 70 Wasabi rows; exemplify: 30 of 70 against 1 of 69), so pooled percentages describe this sample only.
- Extraction: rows 21–26 are a table header and caption merged into a sentence. Some titles are truncated ("Q:" for 2Q; two have no title) and some venue metadata is wrong (a Web3D paper and a TPRC paper labelled arXiv).
- One annotator, no reliability check. The least stable boundaries are credit versus describe_prior, canonical_pick versus open_set, and exemplify versus identify for named lists.
- `choice`, `evidence_needed` (especially `body`) and the "could another work replace it" answers rest on my memory of these fields. I read the three papers' introductions and related-work sections, did not use the web, and did not open any cited work.
