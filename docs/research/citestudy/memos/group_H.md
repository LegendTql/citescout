# Group H rules memo (CiteScout citation study)

Data: 200 rows from two papers: FAST 2023 Perseus (fail-slow detection, rows 0-99) and USENIX Security 2022 'Dos and Don'ts of ML in security' (rows 100-199). Only two papers, one storage and one ML-security, so rules below are tentative.

## 1. Counts (185 valid rows; 15 extraction-error rows excluded: 14 numeric-array rows in Perseus plus one '(2)' list label)

| field | counts |
|---|---|
| anchor_type | claim 56, topic 56, named_entity 23, technique 17, other 15, term 14, fact_number 4 |
| role | support_claim 61, background 43, example_in_list 42, use_or_build_on 19, baseline_or_eval 8, compare_contrast 7, credit_origin 5 |
| granularity | phrase 79, clause 77, word 29 |
| substitutable | some 106, no 44, yes 35 |
| abstract_sufficient | yes 91, partial 78, no 9, na 7 |

Other counts: support_location abstract 115, title 45, body_only 13, not_a_paper 7; findability known_classic 68, keyword_search 63, unknown 29, own_or_group_work 19. Of 23 named_entity rows, 15 are substitutable=no and 14 have originator=yes. Of 61 support_claim rows only 18 are abstract_sufficient=yes (37 partial).

## 2. Candidate rules

**R1. When the anchor is a named system, dataset or tool that the sentence uses or compares against, the right citation is the paper that introduced it; check it by matching the name to the title or abstract.** "We re-implement IASO [36]" -> Iaso: A fail-slow detection and mitigation framework; "We train VulDeePecker [83]" -> Vuldeepecker; "we consider KITSUNE [93]" -> Kitsune. Exception: the name may be absent from the title: "static analysis in OmegaGen [29]" -> Understanding, detecting and localizing partial failures (name only in abstract/body); "Panorama [23]" -> Capturing and enhancing in situ system observability. So a tool must search abstract text for coined names, not just titles.

**R2. When a well-known generic method or metric is named ("PCA", "DBSCAN", "Matthews Correlation Coefficient"), the citation need not be the originator; check only that the cited work is a recognised reference for that method.** "(PCA [1])" -> Principal component analysis (a 2010 tutorial); "DBSCAN [43]" -> Dbscan revisited, revisited (not Ester 1996); but "MCC [33]" -> Matthews 1975 (originator). Textbooks appear for polynomial regression, Spearman's coefficient and statistics ("Applied Regression Analysis", "Nonparametric Statistics"), so not_a_paper-like books must be allowed.

**R3. When a term is introduced with "also known as" / "is known as", the citation is the paper that coined or defined that term; check it by finding the term in the title/abstract.** "fail-slow failures [19], also known as gray failures [24] or limpware [16]" -> Fail-slow at scale; Gray failure; Limplock. "authorship attribution [23]" -> De-anonymizing programmers via code stylometry (not originator, but defining usage). Each term gets exactly one ref, substitutable=no.

**R4. When a sentence names authors ("Do et al. [16] ...", "Axelsson [11]", "Rossow et al. [112] derive guidelines..."), the right citation is that author's paper on the described topic; check it by first-author surname plus the described finding in the abstract.** Rows like "Gunawi et al. perform qualitative analysis on 101 hardware-incident reports" are fully checkable from the abstract; these are all substitutable=no.

**R5. When the sentence is "such as / e.g. / including X [a,b,c]" with a topic noun, the citations are 2-4 representative papers whose title/abstract is about that topic; check by topical match to the one noun right before the marker, not to the whole sentence.** "machine learning ... translation of natural languages [13,31,125]" -> Neural machine translation by jointly learning to align and translate; Sequence to sequence learning; "recognition of image content [62,78,117]" -> ImageNet classification. In the Perseus intro, one 11-ref bundle "susceptible to various failures" and one split list ("identifying [..], detecting [..], fixing [..]") show that each marker maps to only the verb/noun immediately left of it; the same ref (Correlated crash vulnerabilities) is reused for "various failures", "fail-stop" and "software crash". Exception: loosely matched refs ("Zero-shot learning with semantic output codes" for "transfer learning") so topical matching is fuzzy.

**R6. When a sentence states a quantitative or empirical finding ("1%~2%", "days to even weeks", "relatively rare", "common sources of fail-slow incidents"), the right citation is an empirical study of the same phenomenon; the support is often body-only, so check abstract partially and treat as low-confidence.** "annual fail-slow occurrences can be as frequent as annual fail-stop events (1%~2%)" -> NVMe SSD failures in the field; Iaso. Only 18 of 61 support_claim rows were abstract_sufficient=yes.

**R7. When the sentence says "Recent studies / Although several work / Existing X ... only record/cannot", the cited set is the closest prior systems and the sentence implies a limitation; check each against the same problem statement.** "Although several work [23,29,36] has attempted to detect fail-slow failures, they are impractical" -> Panorama, OmegaGen, Iaso; "Existing fail-slow datasets [19,36]" -> Fail-slow at scale; Iaso. Cues "unlike", "impractical", "only" mark compare_contrast.

**R8. When the sentence says "we follow / as proposed in / we use ... [X]" with a procedure detail, the right citation is the paper that defines that procedure, and only its body confirms the fit.** "truncate the snippets to 50 tokens, as proposed in the paper [83]"; "randomly flip 9.7% of the labels... setup from Xu et al. [139]". abstract_sufficient=no.

**R9. When a paper lists its own survey corpus ("our selection of top-tier papers covers malware detection [..]; network intrusion detection [..]"), the citations are the corpus papers themselves.** Check by the venue and topic, not by claim support: Drebin, Kitsune, "Website fingerprinting at Internet scale", "You are a game bot!". These are not chosen for fit to the sentence.

## 3. How authors chose which papers

- Perseus (industry): leans on the same handful of fail-slow papers (Gunawi FAST'18 [19], Iaso [36], Lu ATC'20 [30]) in over 20 rows; the specific ones are the exact systems they compare against, and the authors' own earlier paper (Lu et al.) is cited for the peer-evaluation and statistic details (self-citation).
- Intro bundles of 10+ refs (failures, studies) are mostly FAST/OSDI/SIGMETRICS/SOSP papers from 2005-2020, mixing classics (Iron file systems, Schroeder) and recent; the bundle serves as a completeness gesture, substitutable=some.
- Pitfalls paper (academic): cites ~145 refs from top security venues (S&P, CCS, NDSS, USENIX Sec) and its own group (Drebin, TESSERACT, "Evaluating explanation methods", "Intriguing properties of adversarial ml attacks in the problem space"); classic pieces (Sommer and Paxson 2010, Axelsson 2000, McHugh 2000, Wolpert 1996) get named in-line as "seminal". It also cites non-paper sources: a news article (AAAS), books (Chio, Reinhart), and the SARD dataset page.
- Surveys are used for broad topics ("transfer learning" -> two surveys; "label noise" -> Frenay survey).

## 4. Hardest cases for a tool

1. GROBID turns numeric arrays into citations ("[15,20,25,10,5]", "[3,4,5,2,1]"): 14 rows in Perseus, plus a "(2)" list label. A tool must reject markers that sit in math/data context.
2. Bundles where one sentence has 11 markers and each is a different instance of a vague claim ("susceptible to various failures"); no per-ref distinguishing cue.
3. Name-in-abstract-only systems (OmegaGen, Panorama): title matching fails.
4. Generic method names where the cited work is not the originator (PCA tutorial, DBSCAN revisited, polynomial regression textbook).
5. Reused refs in different roles (Correlated crash vulnerabilities cited for "failures", "fail-stop", "software crash"); fit depends on the local anchor only.
6. Corpus-membership citations ("covers malware detection [..]") that look like topical support but are not.
7. Non-papers: news (AAAS), SARD page, SPDK-like talk ("Building blocks for scalable, high performance storage applications"), books; no abstract exists.
8. Garbled refs (e.g. "Boon Thau Loo, and Geoff Outhred. 007: ..." for the 007 paper; empty title for SARD).
