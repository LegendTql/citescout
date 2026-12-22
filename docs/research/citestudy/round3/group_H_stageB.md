# Group H — Stage B: testing the earlier study's claims

Data: my 208 usable rows (eRPC, Kangaroo, Barrier-Enabled IO Stack), which form 144 bracket groups ("spots") and cite 135 distinct references. My sample is per citation, so long lists are over-represented; where it matters I give both row-level and spot-level figures.

Temporary columns are in `group_H_stageB_cols.jsonl` (the frozen labels are untouched): `target_type` (the earlier study's slot types), `span_unit`, `role_h7`, `cues`, `class_predicate`, `cites_introducing_work`. They were assigned by rule from my frozen fields plus per-row overrides after re-reading the sentences; one annotator, no second pass.

## Hypotheses

**H1. Unit is almost never the whole sentence (≈1%); name 23%, phrase 53%, clause 23%.**
- verdict: **not supported**
- evidence: rows — name 61/208 (29%), phrase 67 (32%), clause 27 (13%), whole sentence 53 (25%). Spots — name 53/144 (37%), sentence 40 (28%), phrase 36 (25%), clause 15 (10%). Whole-sentence examples: "Note that current RDMA NICs also drop reordered packets [53]."; "In TPC-C workload, 90% of IOs are created by fsync() [51]."
- comment: the 1% figure looks like a coding convention, not a property of the text. Short declarative sentences ending in a bracket are common in background and design sections. Clause plus sentence together is 38% of my rows against 24% in the claim. Phrase is far below 53% once lists are counted once per spot.

**H2. ≈30% attach to a named thing; ≈88% of those admit no substitute; ≈78% cite the introducing work.**
- verdict: **supported**, with a boundary problem
- evidence: strict named things 47/208 rows (23%), 44/144 spots (31%); no substitute 40/47 (85%); introducing work 42/47 (89%).
- comment: "attached to a name" and "cites the named thing" are different. If every bracket that follows a name token is counted, I get 59 rows, of which only 43 (73%) are unique and 45 (76%) cite an introducing work. Counter-examples: "including RDMA [18,25,26,38,50,51,58,64,66,69]" cites ten systems that use RDMA; "microblogging services like Twitter [74,75]" cites workload studies. The claim also hides that the name is in the title for only 9/47; 18 need the abstract and 12 the body.

**H3. ≈26% of named-thing citations and ≈16% of all citations are non-papers.**
- verdict: **partly supported**
- evidence: named things 8/47 (17%); all rows 28/208 (13%); spots 22/144 (15%); distinct references 25/135 (19%).
- comment: the overall rate holds, the named-thing rate is lower here. More important, 20 of my 28 non-paper rows are not named-thing citations: topic lists 7 ("most flash caches use FIFO eviction [2,5,7,…]" → Apache Traffic Server, Fatcache), claims 5, numbers 5, techniques 3. A non-paper outcome is needed for every slot type.

**H4. Topic citations (≈23%) almost never need one specific paper (≈3%); several representative papers would do.**
- verdict: **partly supported** (the number holds, the conclusion is too coarse)
- evidence: topic 85/208 rows (41%), 33/144 spots (23%); unique 0/85. But 17/85 have only a few alternatives, 21/85 are self-citations and 16/85 fit loosely or questionably.
- comment: 44 of my 91 list members sit in sentences that assert a predicate about the class ("uses userspace networking with polling", "use FIFO eviction", "leverage losslessness"). For those, only 18/44 can be confirmed from title or abstract, against 35/47 for bare class mentions. "Representative on-topic papers" is the wrong test; "members that satisfy the predicate" is the right one.

**H5. Unnamed technique (≈19%): few alternatives ≈80%, any paper ≈5%, only one ≈15%.**
- verdict: **partly supported** (small n)
- evidence: 19/208 rows (9%), 15/144 spots (10%): few 9 (47%), open 5 (26%), unique 5 (26%).
- comment: "few" is the mode, not 80%. A paraphrase can identify exactly one paper ("separating the ordering guarantee from durability guarantee [9]" → Optimistic Crash Consistency), while generic technology features accept anything ("the finer manufacturing process (sub-10 nm) [25,36]").

**H6. Qualitative claims (≈18%): title+abstract suffices in ≈19%; numbers (≈3%) in ≈15%, a third non-paper.**
- verdict: **supported**, except the share of numbers
- evidence: claims 32/208 (15%), confirmable from title+abstract 7/32 (22%), body 20, non-paper 5. Numbers 16/208 (8%), 11% of spots; title+abstract 0/16; non-paper 5/16 (31%).
- comment: numbers are nearly three times as frequent here as claimed (two of my three papers argue from measurements). Only 7/16 number citations need that exact source; the rest could use another datasheet or report.

**H7. Role predicts substitutability: use/build-on, baseline/tool, origin, compare need the exact work in 52–76%; list example and claim support in 16–29%.**
- verdict: **supported**, and sharper here
- evidence: baseline or evaluation tool 12/13 (92%), compare/contrast 18/21 (86%), use/build on 13/18 (72%), credits origin 4/7 (57%); supports a claim 8/47 (17%), example in list 0/91 (0%).
- comment: I cannot confirm "better than the topic does": slot type predicts equally well in my rows (named thing 85% unique, topic 0%, claim 9%), and role and type are close to collinear. Eleven rows fit none of the six roles (a technology or system merely identified, 4/11 unique).

**H8. Only ≈37% of spots need one exact work; recall against the authors' list understates quality.**
- verdict: **supported** at spot level
- evidence: spots 56/144 (39%); rows 59/208 (28%).
- comment: "accept alternatives" is two different things: few alternatives 59 spots (41%), genuinely open 28 spots (19%). The recall argument is stronger than stated, since 23/208 of the authors' own choices fit loosely or wrongly; but it is not a licence for "anything topical".

**H9. Lexical cues predict the kind of citation.**
- verdict: **partly supported**
- evidence: "we use / implement on / reuse" → exact work 14/16 (88%); quantifier + list of three or more → open set 60/66 (91%); "Surname et al." 3/3. But "such as / like / including + Name" → the introducing work only 5/16 (31%); number → exact source 7/16 (44%); term cues only 3 rows.
- comment: the "including + Name" rule fails whenever the name is a technology, company or product the cited works merely use. "We call / we term" in these papers mostly introduces the authors' own coinage with no citation ("Transfer-and-Flush", "LibRaft"). "We chose X instead of Y [refs]" cites users of Y.

**H10. ≈45% top-ranked venues; median age ≈6 years, ≈23% ≤2 years, ≈11% >20 years; ≈72% in a group.**
- verdict: **not supported** on the numbers (same direction)
- evidence: rank A 131/208 (63%) as recorded, 147/208 (71%) after adding 16 rows where the database missed the rank of SOSP, NSDI, ATC, FAST, EuroSys or VLDB papers. Median age 4 years; ≤2 years 59/199 (30%); >20 years 4/199 (2%). In a multi-marker group: 128/208 rows (62%), but only 64/144 spots (44%).
- comment: these three papers cite younger and more top-venue work than the earlier corpus; per-paper spread is large (rank A 54–70%). "72% in a group" is a per-citation figure; per spot, most brackets hold one reference.

**H11. Design: slots, typed, with a rule per type.**
- verdict: **partly supported**
- evidence: slot typing agrees with my rule that the anchor's grammar predicts replaceability and count (class phrases: 0 unique; proper names: 40/47 unique and 40/47 alone in the bracket).
- comment: three gaps. Typing by noun is brittle at the name boundary (H2). "Topical coverage for topics" ignores the predicate (H4). Non-paper outcomes are needed for all types (H3). The design also says nothing about how many references a slot takes, or about references the draft already cites.

## Closing questions

**(a) What the earlier study misses.** Reuse: 73/208 rows cite a reference already sampled earlier in the same paper, 21 references serve more than one function, and the row ids imply roughly 163, 170 and 103 extracted citations against bibliographies of 74, 77 and 74 entries, so about half of all in-text citations are repeat uses of a small working set. Also absent: self-citation (36 rows, 10 of them loose fits), noise in the authors' own lists (23/208, including a probable wrong-paper "CFS"), how many references a spot takes, and names missing from titles.

**(b) Most misleading claim.** H4. Read literally, a tool would fill list slots with any representative on-topic papers; in my rows half of list members must satisfy a predicate that the title and abstract confirm for only 18/44. The runner-up is H9's "including + Name → introducing work" rule (5/16).

**(c) One change to H11.** Add a step before type-specific retrieval that resolves each slot against the draft's existing bibliography and the authors' own papers. About half of citations are reuses; 39 of my 59 exact-work rows cite a reference that the sample shows used more than once (baseline, platform, closest competitor); and the step settles which of an entity's several papers the authors mean.
