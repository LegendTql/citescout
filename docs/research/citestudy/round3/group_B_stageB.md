# Group B — Stage B: the earlier study's claims tested on my 200 rows

Base: my 200 usable rows (Wasabi 70, SIGCOMM interdomain congestion 69, ATC miniature simulations 61; 123 distinct references). Frozen labels are unchanged. Where my scheme did not answer a claim I re-read the rows and added temporary columns in `group_B_stageB_columns.jsonl` (surface unit, scope unit, kind of reference for named things, number rows, whether title+abstract confirms a claim, cited-work age). All counts are from a script over the labels plus those columns.

Three cautions apply throughout. Three papers is a small base, and their profiles differ sharply. My `choice` label holds the sentence text fixed, which is not necessarily how the earlier study judged substitutability. The database abstracts are cut at 1,200 characters and missing for 83 rows.

## Hypotheses

**H1 — unit of attachment: whole sentence ≈1%, word/name 23%, phrase 53%, clause 23%.**
- Verdict: **not supported.**
- Evidence: by what the marker is grammatically attached to: word/name 92/200 (46%), phrase 60 (30%), clause 24 (12%), whole sentence 24 (12%). By the smallest span needed to know what the reference is cited for: name 57 (28%), phrase 44 (22%), clause 39 (20%), sentence 60 (30%).
- Examples: whole-sentence support is common in two of my papers (ATC 12, SIGCOMM 10, Wasabi 2), e.g. "Thus, MRCs are powerful tools for optimizing cache allocations ... [3,11,18,22,27,28]". Surface and scope disagree in 56 rows: "In 2008, Deng et al. 【[28]】 introduced a method ..." attaches to a name, but the sentence is what it is cited for.
- Comment: "unit" conflates two things. 31 of the 92 name-attached markers need a clause or sentence to be interpreted ("C/C++ 【[52]】" means "C/C++ compiles to WebAssembly"). A slot extractor that takes the adjacent span as the query will be wrong for those.

**H2 — ≈30% attach to a named thing; ≈88% of those admit no substitute; ≈78% cite the introducing work.**
- Verdict: **partly supported.**
- Evidence: named thing 78/200 (39%); 95 (48%) if author-named citations are added. No substitute 73/78 (94%). The cited document is the paper that introduced the thing in 45/78 (58%), the thing's own non-paper source (site, spec, dataset page, the report itself) in 25 (32%), the paper that released a dataset but is about something else in 4, and another document in 4.
- Counter-examples: "RIPE RIS 【[5]】" → project website; "enterprise server traces collected by Microsoft Research Cambridge 【[15]】" → *Write Off-loading: Practical Power Management for Enterprise Storage*; "SamKnows VPs [14,【15]】" → a survey of measurement platforms.
- Comment: "introducing work" holds only if the thing's own website or spec counts. As a paper-lookup rule it covers 58%.

**H3 — non-papers: ≈26% of named-thing citations, ≈16% of all.**
- Verdict: **supported for named things; higher overall in my data.**
- Evidence: named things 23/78 (29%) strict (software, docs, specs, web pages, regulatory documents), 25/78 (32%) with technical reports. All rows 42/200 (21%) strict, 52/200 (26%) with reports. By paper (strict): SIGCOMM 23/69, Wasabi 11/70, ATC 8/61.
- Comment: the rate is a property of the paper's subject. The measurement paper with policy content has more than twice the rate of the other two. The list also needs regulatory documents (5 rows) and private communications (3 rows).

**H4 — topic/body-of-work citations (≈23%) almost never require one specific paper (≈3%).**
- Verdict: **partly supported.**
- Evidence: category anchors 34/200 (17%); with trend claims 45 (22%). Exactly one work fits in 3/34 (9%); a handful fit in 11 (32%); genuinely open 20 (59%).
- Counter-examples: "an analysis to track the origin of null and undefined values 【[8]】" → *Tracking Bad Apples: Reporting the Origin of Null and Undefined Value Errors* (the "topic" is a paraphrase of one title); "Recent advances [7,20,23,26]" lists the four known methods; "as in related work [26,23,7]" lists the three directly comparable systems.
- Comment: about 40% of topic-shaped phrases in my rows are descriptions of one to four specific works. "Several representative papers would do" is safe for 59%.

**H5 — unnamed technique/mechanism (≈19%): a few alternatives ≈80%, any paper ≈5%, only one ≈15%.**
- Verdict: **supported on the narrow reading, not on a broad one.**
- Evidence: concept_or_technique anchors 12/200 (6%): a few alternatives 10 (83%), only one 2 (17%), any paper 0. But 21 more rows (10%) describe, without naming it, what one particular work did, and all 21 are forced ("by implementing a new WebAssembly virtual machine in JavaScript 【[42]】" → *Taint Tracking for WebAssembly*). Pooled: only one 23/33 (70%).
- Comment: the claim lumps "a known technique" with "the mechanism of one specific work". They look alike in the text and behave oppositely. n=12 for the narrow reading.

**H6 — qualitative claims (≈18%): title+abstract confirms only ≈19%; numbers (≈3%): ≈15%; a third of number citations are non-papers.**
- Verdict: **shares supported; the 19% and 15% are not.**
- Evidence: qualitative claims 37/200 (18%). I read the available abstracts: title+abstract confirms 18/37 (49%), does not 13 (35%), undecidable (abstract missing or truncated) 6. For factual support alone 11/26 (42%); for trend claims with examples 7/11. Numbers 7/200 (4%): confirmed 3/7; non-papers 2/7.
- Examples: confirmed — "most connections to Google are via a front end across a direct peering link [22,【25]】" (abstract: "Google connects directly to networks hosting more than 60% of end-user prefixes"); the Jalangi abstract states the 26X slowdown. Not confirmed — "their efforts to actively maintain high peering link utilization 【[71]】" (nothing in the Espresso abstract).
- Comment: 6 of the 13 failures are non-papers with no abstract at all, so "needs full text" and "is not a paper" are being mixed. My own frozen label for row 44 (`body`) was too pessimistic: the abstract carries the number.

**H7 — role predicts substitutability: use/baseline/origin/compare need the exact work 52–76%; list example and claim support 16–29%.**
- Verdict: **supported in direction; "better than topic" only weakly testable.**
- Evidence: exact work required: use 32/40 (80%), credit 15/18 (83%), position_against 5/8 (62%), describe_prior 32/32, identify 16/20; exemplify 11/46 (24%), support_fact 3/30 (10%), precedent 1/4. Across my three papers (the only topic proxy) the rate ranges 51–70%.
- Comment: the surface form of the anchor predicts more sharply than role. Guessing the majority class per anchor type is right for 189/200 rows; per role, 167/200. Roles are mixtures: exemplify is 8/10 exact when the example is named and 3/25 when it is a category; use is 26/27 exact when named and 0/3 when not. My anchor and choice labels are not independent by construction, so this gap is an upper bound.

**H8 — only ≈37% of spots require one exact work; recall against the authors' list understates quality.**
- Verdict: **not supported at that level.**
- Evidence: one exact work 117/200 (58%); a handful 48 (24%); open 35 (18%). Counting each reference once (first mention): 59/123 (48%). By paper: 51%, 70%, 54%.
- Comment: the recall argument holds for the 18% open rows and partly for the 24% canonical picks. For the majority the authors' reference is the answer, and those are the misses topical retrieval cannot repair (names absent from titles, non-papers, datasets). The gap may be definitional: I held the sentence fixed; 8 of my forced rows are named examples the authors could have swapped by rewriting.

**H9 — lexical cues.**
- Verdict: **partly supported; two cues fail.**
- "such as / e.g. / including + Name → introducing work": 16 rows. Introducing paper 7; the thing's own non-paper source 2; in 7 the name is not the cited thing at all ("such as JavaScript 【[4]】" → a survey of JavaScript analysis; "including MySQL 【[25]】" → Wikipedia on LIRS; "Android 【[16]】" → TaintDroid). **Fails 44% of the time.**
- "Surname et al. [n]": 17/17 author-named rows cite those authors. One sentence with "et al." has a second, unrelated citation (row 86, the Sandvine statistic), so the cue is per slot, not per sentence.
- "we use / using / based on": 27 of 38 cue rows are use citations, 21 of those 27 exact. 13 of 40 use rows have no such cue ("validated their correctness against existing implementations [6,8,19]").
- "long list → any on-topic papers": rows in brackets of three or more: open 24/37 (65%), a handful 9, exact 4. Counter-examples: the five registry files, "as in related work [26,23,7]".
- "number → exact source": exact 5/7, a handful 2/7. Too few to say.
- "known as / we term → coining work": one sentence, "also known as MIN [4,1,13]"; one of three references coined it. Cannot test.

**H10 — ≈45% A venues; median age ≈6 years, ≈23% ≤2 years, ≈11% >20 years; ≈72% in a group of adjacent markers.**
- Verdict: **not supported on age and grouping; venue depends on the denominator.**
- Evidence: A-ranked 71/200 (36%) of all rows, 71/148 (48%) of paper rows, 71/124 (57%) of rows with a rank. Median age 3 years (n=197); ≤2 years 46%; >20 years 6%. Papers only: median 4, ≤2 years 40%, >20 years 6%. Same bracket as another reference: 65/200 (32%). Sentence with at least two citations: 125/200 (62%).
- Comment: two of my three papers build on very recent work (WebAssembly in 2017–18; MRC approximation in 2014–16), so age is topic-driven. Web sources carry access dates, which lowers age further. "Group of adjacent markers" must be defined: 32% share a bracket, and 84% of bracket groups in my prose sentences hold a single reference. Some rank metadata is wrong (a workshop paper ranked as OOPSLA).

**H11 — slots, slot types, per-type rules, explicit non-paper outcome.**
- Verdict: **partly supported.**
- Supported: per-slot treatment (125/200 rows share a sentence with another citation); full text for numbers and many claims; an explicit non-paper outcome (21–26% of rows).
- Too coarse or wrong:
  - "Named thing → originating work" yields a paper that introduced the thing for 45/78 named rows. It needs a step that asks whether the name is the cited thing or only the subject of a claim.
  - The type list has no slot for "one specific work, described but not named" (21 rows, all exact), which needs abstract-level matching and a one-or-none answer.
  - "Topic → topical coverage" over-generates for the 41% of topic-shaped slots that denote one to four specific works.
  - "Verify claims against full text" must not be applied to name pointers: "ARC [14] and LIRS 【[9]】 can exhibit non-monotonic behavior" cites a paper that reports the opposite.
  - There is no "only the author knows" outcome (unnamed artifacts used, private communications: 6 rows).

## Closing questions

**(a) What the earlier study misses.**
- Reuse inside the paper: 77/200 rows (38%) cite a reference already cited earlier in my sample, and 25 of 37 multiply-cited references serve more than one role. Fit belongs to the spot–reference pair.
- Self-citation as a discovery channel: 46 rows (23%), 18 of 40 use citations; 29 of 69 rows in the SIGCOMM paper.
- Described-but-unnamed single works as their own kind (21 rows, all exact).
- The name is absent from the reference entry in 12 of 95 named rows, so exact name lookup fails even when the answer is unique.
- A correct citation whose source does not support, or contradicts, the sentence (name pointers); and the size of between-paper variation (use citations 2/70 against 26/69).

**(b) Most misleading claim if taken literally.** H8. In my rows 58% of spots (48% of distinct references) have one right answer. A designer who reads "63% accept alternatives" will tune for topical relevance and discount misses against the authors' list, when the misses that matter are exact items. Runner-up: H9's "such as + Name → introducing work", wrong in 7 of 16 rows.

**(c) One change to H11.** Replace "exact name lookup preferring the originating work" with a two-step rule. First decide whether the name is the thing being cited or only the subject of a claim. Then resolve it to the thing's own preferred citation, checking the draft's existing bibliography first and allowing a site, spec, dataset page or releasing paper with an unrelated title. Reason: named slots are the largest and most determinate class in my data (39%, 94% exact), yet the originating-paper rule is right for only 58% of them, while 38% of all rows are answered by a reference the draft already contains.
