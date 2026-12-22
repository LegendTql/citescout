# How top systems papers cite: rules for CiteScout's core matching logic

Date: 2026-12-14 · Branch `data-index`
Data and per-group memos: `docs/research/citestudy/` (labels, memos, annotation guide, statistics).

## Question

The user's question: *what decides whether a reference paper fits a sentence or a single word?*
We answered it from two sources:
1. **What authors actually do.** We studied 30 best-paper winners (2022–2025) from CCF-A venues.
2. **How an expert finds references.** We reviewed the literature and simulated a PhD student and a professor writing.

## Method

- **Papers.**
  - Round 1, 10 papers:
    - OSDI'24: Anvil, VeriSMo, ServiceLab;
    - OSDI'25: Basilisk;
    - FAST'25: Mooncake, Ananke;
    - NSDI'25: NDD;
    - NSDI'24: SIEVE, Autothrottle, Bedrock BFT.
  - Round 2, 20 papers, across OS (OSDI, SOSP, ATC, EuroSys), storage (FAST), networking (NSDI, SIGCOMM), architecture (ISCA, ASPLOS, HPCA, MICRO), databases (VLDB, ICDE) and security (USENIX Security).
  - None overlaps with our SOSP'26 / OSDI'26 evaluation sets.
- **Extraction.** GROBID full text with sentence segmentation produced **3,824 in-text citations** to **2,088 distinct references**. For each citation we kept the sentence, the neighbouring sentences, the ~10 words before the marker, and the cited reference. Each reference was joined to our index for venue, tier, citation count and abstract.
- **Labelling.** 13 LLM analysts (Claude Sonnet) followed one guide (`citestudy/annotation_guide.md`) and labelled **2,835 citations**: all of round 1 except a 160-row sample of Bedrock, and up to 100 per paper in round 2. Each citation was labelled with:
  - the exact anchor word or phrase;
  - the anchor type;
  - the citation's role;
  - whether another paper could fill the slot;
  - whether title + abstract suffice to confirm it;
  - whether the cited work is the originator;
  - whether the reference is a non-paper;
  - how the writer probably found it.

  189 rows (7%) were GROBID errors (code line numbers, intervals, figure numbers read as citations) and are excluded, leaving **2,646 usable labels**. Every analyst also wrote a rules memo with verbatim examples.
- **Writer model.** One analyst (Claude Opus) covered:
  - citation-function literature: Teufel 2006, ACL-ARC, SciCite, CiteME;
  - information-seeking models: Ellis, berrypicking, Wohlin's snowballing;
  - systems writing advice;
  - think-aloud simulations of a 2nd-year PhD student and a senior professor on 7 real sentences, compared with what the authors actually cited.

**Stability.** Round 2 (20 new papers, more areas) reproduced round 1's shares within a few points. Examples: named entities 34% vs 28%; "no substitute" 39% vs 35%; abstract sufficient 39% vs 41%. The patterns are not an artefact of the first 10 papers.

## Findings

### 1. The unit of citation is a word or phrase, not the sentence

- **Granularity:** 23% of citations attach to a single word (usually a name), 53% to a phrase, 23% to a clause, and **1%** to a whole sentence.
- **Grouping:** 72% of citations sit next to other citations, and only 22% are alone in their sentence. Lists such as "LRU-K [70], 2Q [60], ARC [67] …" are the commonest shape.
- **Implication:** in a list, each marker belongs to the **noun right before it**, not to the sentence.

### 2. Seven anchor types, with very different contracts

All shares are of the 2,646 usable labels.

| Anchor type | Share | Can another paper fill it? (no / some / yes) | Title+abstract enough? (yes / partial / no / no-abstract) | Cited work is the originator | Not a paper |
|---|---|---|---|---|---|
| **Named entity** (system, algorithm, tool, dataset, protocol, product) | **30%** | **88% / 12% / 1%** | 54 / 18 / 2 / 26 | **78%** | **26%** |
| **Topic** ("prior work on BFT", "many works") | 23% | 3 / **71** / 26 | 46 / 45 / 2 / 7 | — | 6% |
| **Technique** ("quick demotion", "elastic sequence parallelism") | 19% | 15 / **80** / 5 | 33 / 49 / 7 / 12 | 16% | 10% |
| **Claim** ("workloads follow a power law", "widely deployed") | 18% | 11 / 67 / 22 | 19 / **52** / 10 / 18 | — | 17% |
| **Term** ("scaling law", "the fundamental problem of causal inference") | 5% | 24 / 63 / 12 | 44 / 31 / 9 / 16 | 30% | 14% |
| **Fact / number** ("18,000 servers", "4-bit", "2f+1") | 3% | **53** / 47 / 0 | 15 / 25 / **27** / 33 | — | **33%** |

The role of a citation matters as much as its type. Roles where only one paper will do:
- "baseline / workload / tool used in evaluation": no substitute in **76%**;
- "credits the origin": **71%**;
- "we use / build on": **59%**;
- "compare / contrast": **52%**.

Roles where alternatives are fine:
- "example in a list": no substitute in only 29%;
- "supports a claim": only 16%.

### 3. Most slots accept alternatives — which changes how we must evaluate

- **Slots needing one exact work:** only **37%**. They are mostly named entities, baselines and origins.
- **Slots where a few specific works would do:** **52%**.
- **Slots where any reasonable paper would do:** **12%**.
- **Implication:** recall against the authors' own reference list is only the right metric for the 37%. For the other 63%, a different good paper is a correct answer. Your label sheet showed the same: you accepted 48% of our recommendations that the authors had *not* cited.

### 4. What gets cited

- **Venue of cited references:** 45% CCF-A, 11% CCF-B, 3% CCF-C, 6% arXiv, and **35% not in our index**. The last group is mostly docs/software/web pages and non-CCF venues.
- **Not papers:** 16% of labelled citations. This varies a lot by paper (median 11%, up to 71%). Security, architecture and storage papers cite vendor manuals, RFCs, product pages and GitHub far more.
- **Age at citing time:** the median is 6 years. 23% are 0–2 years old and 11% are more than 20 years old (classics).
- **Abstracts:** only 61% of cited references have an abstract in our index.
- **How writers found them (analysts' estimate):**
  - known classic 25%;
  - keyword search 23%;
  - name lookup 22%;
  - chaining from another paper 19%;
  - own or group's work 10%.

### 5. Lexical cues predict the slot type

- **"such as", "e.g.,", "for example", "including", "like" + a capitalised name**: a named entity, so cite the originator. These are the most frequent cues.
- **"Surname et al. [n]", "by X and Y [n]"**: the cited work must be by those authors. Author names are a direct check.
- **"we use / we implement on / we compare against / baseline"**: the exact tool or system, so no substitute.
- **"prior work", "many works", "research on", "have received attention" + a long marker list**: a topic slot, so any on-topic canonical papers fit.
- **A number, unit, percentage, year or "reported"**: a fact slot. Find the exact source, which is usually in the paper body or a non-paper.
- **"known as", "referred to as", "what we term", "introduced in"**: a term slot, so cite the paper that coined it.
- **"unlike", "in contrast", "limitation of"**: compare/contrast, so cite the specific system that has the property.

## The rules (citation-slot contracts)

These rules are the core logic CiteScout should follow. Each comes from the data above, and a check is listed for each.

**R1 — Split each sentence into citation slots.** One slot per marker position:
- right after a name in a list;
- after an attributed phrase;
- at the end of a clause for a whole claim.

Read the previous sentence for "also / similarly / in contrast". In `scan`, existing `\cite` positions *are* the slots. In `find`, the LLM proposes slots and code checks that each anchor occurs verbatim in the sentence.

**R2 — Named entity: resolve the name, prefer the originator.**
- The right paper is the one that introduced the name (78% originator; no substitute in 88%).
- Search by name and alias, not semantically. Look in the title, then the abstract: the name is often missing from the title (vLLM, LRB, Dafny, Csmith, CLIP, OmegaGen). Use an alias/acronym table and merge arXiv, conference and journal versions.
- **Prefer** the earliest peer-reviewed version.
- **Flag** a deployment, survey or journal-extension paper offered as the origin (e.g. Facebook's memcache paper for Memcached).
- **26% of entity slots cite software, docs, an RFC or a vendor page.** If no paper introduces the name, the honest answer is "cite the project page", not a nearby paper.

**R3 — Topic / list slot: representative, on-topic papers; any of several will do.**
- **Check:** topical fit from title+abstract (abstract sufficient or partial in 91%).
- **"Enough":** cover the originator, the sub-families and eras, the user's baselines and recent top-venue work. This is a coverage check, not "top-k by similarity".
- **Count:** match what the sentence implies ("such as A, B, C" → about 3–8; "extensive work" → 5–20).

**R4 — Technique slot: a paper that describes that mechanism.**
- Not a paper that only shares the area.
- A few specific papers qualify (no substitute in 15%, some in 80%).
- Abstracts are often only partial evidence (49%): prefer abstracts that name the mechanism.

**R5 — Claim slot: a paper that *shows* the claim, not one that is *about* the topic.**
- Abstracts confirm only 19%; 52% are partial.
- Prefer measurement, characterisation and production studies.
- If the abstract does not state it, mark the slot **"needs full text"** instead of passing it.

**R6 — Fact / number slot: the exact source of that number; at most a few qualify.**
- Abstracts confirm only 15%, and 33% of sources are non-papers (blogs, docs, statistics pages).
- **Verify** by finding the number in full text.
- **Otherwise** report "not provable from the abstract" or "primary source is a web page".
- **Never** attach a topical paper to a number.

**R7 — Term slot: the paper that coined or defined the term.** Cue words: "known as", "we term", "introduced in". Check: the term appears in the title or abstract and the work is early, ideally confirmed by later papers attributing it.

**R8 — Role overrides type for "use / compare / baseline / origin".** These roles need the exact work (no substitute in 52–76%), even when the anchor looks like a topic.

**R9 — Ranking among valid candidates (from what authors chose).**
- Originator over popularisers.
- Peer-reviewed top venue over arXiv or a magazine version.
- Recent work when the sentence says "recent" (23% of cited works are ≤ 2 years old).
- Classics for lineage (11% are > 20 years old).
- **In-context citation frequency** ("what do other papers cite for this phrase") over raw citation count.
- Keep relevant self/group citations (10%).

**R10 — Know when to say no.** About 16% of slots have no paper answer, and some sentences are common knowledge in the venue. The tool must be able to return:
- "needs a non-paper source";
- "needs full text";
- "no citation needed".

These are better than a plausible wrong paper.

## How this changes CiteScout

| Today | Change (from the rules) | Effort |
|---|---|---|
| One claim kind (topic/method/fact) per sentence | **Slot segmentation (R1)** with the 7 anchor types + role; per-slot contract (count, evidence depth) | medium — in progress (interfaces already carry slots) |
| Semantic search + LLM judge for everything | **Name resolver for entity slots (R2)**: exact/alias lookup in titles+abstracts of the index and the 8.35M title table, version merging, originator preference | medium |
| — | **Citation-context index (R9, writer model)**: for each anchor phrase, which works do other papers cite next to it? Sources: GROBID contexts from our ~4,100 USENIX PDFs (already extracted refs), and Semantic Scholar citation contexts for the rest | medium–large; biggest stand-in for a professor's memory |
| Judge on title+abstract, verdict supports/partial/no | **Per-slot binary judge** with the slot's question (R2–R7), calibrated on your labels; explicit **needs_full_text / needs_non_paper_source** statuses (already in the v1 format) | medium |
| Abstract-only evidence | **Full text for fact/claim slots (R5, R6)** from open PDFs (USENIX, arXiv) via GROBID | medium |
| Non-papers invisible | **Non-paper channel (R2, R6)**: project homepages/repos/RFCs from the reference strings we already have (16% of real citations), shown as "cite this page" | small–medium |
| Top-k by score | **Coverage check for topic slots (R3)**: sub-families via co-citation clusters, recent sweep, the user's .bib/baselines | medium |
| Recall vs the authors' list for everything | **Evaluation per slot type**: exact recall for entity/use/origin slots; judged acceptability + coverage for topic/claim slots (63% of slots accept alternatives) | small |

## Limitations

- **Labels:** LLM analysts produced them, not humans. When an abstract was missing (39% of references), labels relied on the model's own knowledge and are marked lower confidence. A human spot-check of ~100 labels would bound the error. The format matches your earlier label sheet.
- **Selection:** best papers only, and 30 papers. Per-paper variation is large (named entities 8–81% of citations; non-papers 0–71%), so the rules are tendencies, not laws.
- **Extraction errors:** GROBID errors (7%) were excluded. They also show that `scan` must filter non-citation brackets such as intervals, code line numbers and equation numbers.

## Sources

The literature and its URLs are in `citestudy/memos/writer_simulation.md` (Sources section): Teufel et al. 2006; Jurgens et al. 2018 (ACL-ARC); Cohan et al. 2019 (SciCite); CiteME; Ellis; Bates (berrypicking); Wohlin 2014 (snowballing); Keshav's "How to Read a Paper"; and systems writing guides.

## Reliability check (independent second annotator, 100 random citations)

A second, independent AI reviewer labelled 100 randomly sampled citations: 3 per paper plus 10 more. It read the citing PDFs where needed, looked up 12 missing abstracts and never saw the first labels. Agreement with the study's labels:

| Field | Agreement | Cohen's κ | Main disagreement |
|---|---|---|---|
| Anchor is a named entity vs not / anchor type (7 classes) | 73% | 0.66 | topic ↔ claim (9 rows): the boundary between "a body of work" and "a statement" is fuzzy |
| Can another paper fill the slot: **no vs alternatives** | **95%** | **0.89** | — |
| Same, 3 levels (no / some / yes) | 70% | 0.55 | some ↔ yes (25 rows): the second reviewer is more liberal |
| Title+abstract enough (yes/partial/no/na) | 61% | 0.40 | partial ↔ yes; yes-vs-rest κ 0.45 |
| Cited work is the originator | 81% | 0.68 | na ↔ no for non-entity anchors |
| Not a paper | 98% | 0.88 | — |

**Verdict:** the load-bearing labels are reliable:
- **the anchor type**, in particular named entities: the reviewer found 30 vs the study's 31, and judged 28 of its 30 non-substitutable;
- **whether a slot needs one exact work**;
- **non-papers**.

So rules R2, R3, R8 and R10 rest on solid ground. Two parts are softer:
- **"Some vs any" alternatives**, and the **topic/claim boundary**: treat them together as "alternatives accepted" and "general statement".
- **Abstract sufficiency** (κ 0.40): the reviewer judged more abstracts sufficient. The direction of R5/R6 still holds, since both annotators mark facts and claims as the least abstract-checkable. The exact percentages in Finding 2's abstract column, however, are only approximate.

Files: `data/citestudy/spotcheck/agent_review/` (items, instructions, answers). The first labels were kept out of the reviewer's reach.

## Blind replication with independent analysts (round 3)

The user asked for a larger sample and a stronger, independent check of the rules above. This section reports that check. Where it corrects the earlier sections, **this section wins**; the revised rules are at the end.

### Design

- **Papers.** 23 best papers from 2014–2021, none of the 30 above: OSDI, SOSP, ATC, FAST, NSDI, SIGCOMM, ASPLOS, HPCA, SIGMOD, VLDB, CCS and USENIX Security. A 24th, a CCS'20 attack paper, was dropped: a safety filter stopped the analyst's response, and it was not retried.
- **Sample.** Up to 70 randomly sampled citations per paper: 1,606 rows, about 1,515 usable.
- **Stage A, blind.** Eight analysts (Claude Fable 5.2), three papers each, in separate contexts. They received only the sentences, the cited references and the PDFs (`citestudy/round3/INSTRUCTIONS.md`). They got no categories, rules or numbers from this study, and were barred from its folders and from each other's files. Each designed its own scheme, labelled every row and wrote a memo.
- **Stage B, hypothesis test.** Only after an analyst's memo and labels were frozen (checksums verified unchanged) did it receive eleven claims from the sections above (`citestudy/round3/STAGE_B_HYPOTHESES.md`). It tested them against its own rows and answered three questions: what the earlier study misses; which claim would mislead a tool designer most; and what it would change in the design.
- **Files.** `citestudy/round3/group_{A..H}_{memo,stageB}.md` and the label files.

### What eight independent analyses converged on (stage A, before seeing any claim)

1. **The split that matters is binary:** does the sentence *designate a specific work or thing*, or describe a class or make a general claim? A specific work or thing is designated by a proper name, a named term, named authors, or a description of one particular study.
   - Designated spots are forced, or a choice among documents about the same thing, and carry one reference.
   - Class and claim spots are author-chosen samples from an open set, with 2–7 references.
   - Every analyst arrived at this split in its own words. E measured 103 of 107 designated rows forced, against 88 of 103 class/claim rows open.
2. **A name fixes the thing, not the document, and often not the title.** The name is absent from the cited title in a large minority of cases: 9/47, 24/81, 23/50, 25/63 and 12/95 rows across analysts.
3. **Evidence depth.** Roughly half of citations can be confirmed from the title or reference entry and another quarter from the abstract. 17–44% need a detail in the cited work's body, and 8–31% are not papers.
4. **A paper works from a small bibliography that it reuses in different roles.** About 35–50% of in-text citations re-cite a reference used elsewhere in the same paper, often with a different function.
5. **Self-citation is 10–29% of citations**, and some citations can be supplied only by the authors: the tool they used, their own report, an internal system.
6. **Published reference lists are noisy ground truth.** 5–11% of citations fit only loosely, and a few are wrong.
7. **How many references a spot takes follows the sentence form.** Most spots hold one reference: 56–73% of bracket groups.

### Verdicts on the earlier claims (stage B; 8 analysts, ≈1,515 citations)

| Earlier claim | Verdict | Replication numbers |
|---|---|---|
| H1. Citations almost never attach to the whole sentence (≈1%) | **Not supported** | Whole-sentence attachment is 7–25% per analyst (16% pooled). For 43% of one analyst's rows the anchor words alone did not determine the reference. |
| H2. ≈30% attach to a named thing; 88% admit no substitute; 78% cite the introducing work | **Partly** | Named things are 19–56% (34% pooled). No substitute for the *work*: 61–94% (80% pooled); for the *thing*: 89–97%. The cited document is the introducing **paper** in only 23–92% (69% pooled). |
| H3. Non-papers: ≈26% of named things, ≈16% overall | **Supported on average, unstable per paper** | Overall 8–31% (17% pooled). Named things 10–51%. |
| H4. Topic citations almost never need one specific paper | **Number supported, rule too coarse** | 0–9% need one exact paper. But list members must often satisfy a stated property (44 of 91 for one analyst, confirmable from the abstract for 18 of those 44); some lists are exhaustive roll calls of a young subfield; and readers expect certain members. |
| H5. Unnamed techniques: 80% a few alternatives, 15% one, 5% any | **Unstable** | Small samples (12–32 rows each); "only one" ranges 0–53%. A distinct case was missing from our scheme: one specific work described but not named (21–23 rows for two analysts, nearly all exact). |
| H6. Title+abstract confirms ≈19% of claims and ≈15% of numbers | **Numbers supported; claims understated** | Numbers/facts: 12 of 110 (11%). Qualitative claims: 22–69% (median ≈40%). |
| H7. Role predicts substitutability | **Direction supported** | Use / baseline / compare roles need the exact work in 61–93% of cases; example / support roles in 0–30%. But whether the sentence designates a specific thing predicts as well or better for 6 of 8 analysts (e.g. accuracy 0.92 vs 0.69). Role plus anchor is best (92% vs 84%). |
| H8. ≈37% of spots need one exact work | **Pooled number roughly right, misleading** | 26–58% per analyst (≈41% pooled), strongly bimodal: 70% for named anchors vs 10% otherwise. Another ≈18% fix the thing but not the document. Per citation *spot* the exact share is higher (56–58% for two analysts). Truly open: ≈20–45%. |
| H9. Lexical cues predict the kind | **Partly** | "Surname et al." → a work by those authors: 50 of 50. "We use" → the exact thing: 49 of 67. "Such as + Name" → the introducing paper: only 64 of 105, with a per-analyst range of 18–92%. "Prior work + list" → any on-topic paper: often false. Cues cover only ≈40% of citations. |
| H10. Venue, age, grouping | **Not supported as stated** | A-ranked venues 28–63%. Median age of the cited work is 2–6 years (median 4). Markers sharing a bracket: 27–48% of citations (sharing a sentence: 64–75%). Most spots hold a single reference. |
| H11. Slot-typed design | **Supported in outline, incomplete** | See the changes below. |

### What the earlier study missed (answers to stage-B question a)

All eight analysts named the first two:
1. **The manuscript's own context is the first source.** That means the draft's existing bibliography, the authors' own papers, and the tools and data named in the paper. It covers about a third to a half of citations, and 36 of 83 exact-work citations for one analyst.
2. **"Only the author can answer" is a real outcome**: 3–28% of rows.
3. **Version/document choice within a fixed thing**: paper vs later version vs project page vs specification. The choice is driven by what the sentence says about the thing: 18–19% of rows for three analysts.
4. **Described-but-unnamed specific works** ("a recent study showed…").
5. **List regimes.** A sample of a mature literature; an exhaustive roll call of a young one; independent support for a contestable claim; versions of one work.
6. **The spot vs citation distinction** when counting.

### Most misleading claims (stage-B question b)

- **Lists accept any on-topic paper** (H4/H9): 2 votes.
- **The pooled "63% accept alternatives"** (H8): 3 votes.
- **"Prefer the introducing work"** (H2/H11): 1 vote, and the most frequently cited design error in question (c).
- **"72% of citations sit in a group"** (H10): 1 vote.
- **"The anchor is a word or phrase"** (H1): 1 vote.

### Revised rules (v2) — these replace R1–R10 where they differ

**V1. Context first.** Before any search, resolve each citation spot against:
   - the draft's existing bibliography (same paper, same thing, a different role);
   - the authors' own publications;
   - the tools, datasets and baselines the draft says it uses.

   Outcomes include **"already in your .bib: reuse key X"** and **"only you can supply this"** (which tool you used, your own report), which is better than a guess.

**V2. First decision: does the sentence designate a specific work or thing?** Signals:
   - a proper name;
   - a named term;
   - "Surname et al.";
   - a description of one particular study or result ("a recent study showed…", "X was shown to…");
   - a "we use / compare against / build on" role.

   Use the role together with the anchor. If yes, go to V3. If no, go to V5.

**V3. Designated spot: resolve the thing, then choose the document.**
   - Resolve by name or alias. The name is often not in the title: use abstracts, an alias table and how other papers cite it.
   - Then pick the document that matches what the sentence says about the thing:
     - the introducing paper for the idea;
     - a later or journal version for a later feature;
     - the project page / repository / specification / datasheet for the artefact as used.
   - Do **not** default to "the introducing paper": it is right for only about two thirds of named things overall, and under a quarter in some papers.
   - Return **one** reference.

**V4. Verify what the sentence says, at the depth it needs.** The whole sentence, not only the anchor words, carries the property or fact to check.
   - Title or reference entry: names.
   - Abstract: many qualitative claims (about 40%).
   - Body: numbers (89% are not in the abstract), list-membership properties and specific findings.
   - A page: non-papers.

   If the needed depth is not available, say so ("not verifiable from the abstract").

**V5. Open spot (class or general claim): a constrained sample, not "anything on topic".**
   - Extract the membership property the sentence states and check each candidate against it.
   - Include the members a reader in the field expects: canonical and recent works, and the draft's own baselines.
   - Size the list by the sentence form: 2–5 for "such as"; exhaustive for a small, young literature; 1–3 independent supports for a contestable claim.

**V6. Default to one reference per spot**, unless the sentence form asks for a list.

**V7. Non-paper sources are first-class.** They are 8–31% of citations, and most are *not* attached to named things: they also support facts and "we use" statements.

**V8. Evaluate per spot, and separately by V2's split.**
   - Designated spots: exact match on the thing, with credit for another document of the same thing.
   - Open spots: property satisfaction plus coverage of expected members.
   - Never report the pooled "alternatives accepted" share.
   - Treat the authors' own lists as noisy: 5–11% are loose fits.

### Limits of the replication

- **Independence.** The analysts are AI models, working without each other's output. They agree on structure. Their absolute percentages vary widely by paper (three papers each), and several note that their stage-B columns are single-pass judgements.
- **No cited works were opened.** "Needs the body" judgements rest on abstracts and the model's memory of the papers.
- **Definitions differ between analysts** (e.g. "exact work" strict vs lenient). The table reports ranges for that reason.
