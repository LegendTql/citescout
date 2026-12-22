# Group D — Stage B: testing the earlier study's claims

**Basis.** N = 134 distinct labelled citations from two papers (SIGMA, HPCA 2020: 65; Arrakis, OSDI 2014: 69). The third paper in my group is not labelled and plays no part here. Two papers is a small base: where my numbers differ from the earlier study's, that shows the claim does not generalise to these papers, not that it is wrong for its own 30.

**Temporary columns.** Three hypotheses needed fields my scheme lacks, so I re-read the rows and added, in `/tmp/claude-1005/s/322010718025/scratchpad/r3_D/stageB_cols.json` (script `stageB.py` beside it):
- `unit`: word/name, phrase, clause or whole sentence;
- `named_thing`: H2's sense — my `name` anchors minus author-only and "an OpenAI study" (4), plus named techniques I had filed under `concept` (Im2Col, Benes, No Local Reuse, RLC ×2), giving 75;
- `cites_introducer`: the cited document introduced the thing or is its own primary document.

"Exact work" below means my `substitutability = none`; "exact entity" adds `same_entity_other_doc`.

## Hypotheses

**H1 — unit of attachment. Verdict: not supported.**
- Evidence: word/name 81/134 (60%), phrase 19 (14%), clause 23 (17%), whole sentence 11 (8%). The claim was 23 / 53 / 23 / 1.
- Whole-sentence examples: "The number of nonzeros varies throughout training iterations (from 10% to 90%) 【[48]】."; "Numerous Benes routing algorithms have been proposed【[7]】,[8],[29]."
- Comment: the distribution depends on how much of the paper is system description. Short factual sentences and bullet items are cited whole, so "almost never" is too strong. The phrase/clause boundary is also a soft call: 5 of my 23 clauses are one "a suite of … have been proposed" cluster and could be read as phrases.

**H2 — named things. Verdict: partly supported.**
- Evidence: named things are 75/134 (56%), not ≈30%.
- No substitute: exact work 46/75 (61%); exact entity 67/75 (89%). The ≈88% holds only if "another document about the same thing" counts as no substitute.
- Introducer: 63/75 (84%), slightly above ≈78%.
- Counter-examples (12): "Exokernel 【[25]】" → *Fast and flexible application-level networking on Exokernel systems*, not the SOSP'95 paper; "the Im2Col operation 【[18]】" → *Caffe con troll*.
- Comment: "no substitute" hides a three-way split. 21 named citations fix the entity but not the document, and there the authors pick by facet, not by origin.

**H3 — non-papers. Verdict: supported in direction, understated.**
- Evidence: 28/75 named-thing citations (37% vs ≈26%) and 39/134 overall (29% vs ≈16%) are not papers.
- By paper: Arrakis 29/69 (42%), SIGMA 10/65 (15%).
- Comment: the share is a property of the paper type. An OS paper built on real devices cites datasheets and specifications; one average hides a threefold spread.

**H4 — topic or body of work. Verdict: supported.**
- Evidence: collective anchors are 15/134 (11%), or 28/134 (21%) if per-item lists ("interrupt steering 【[46]】, system call batching [49]") are counted as topics. None requires one specific paper (0/15, 0/28).
- Comment: too coarse in two ways. 3 of the 15 are fixed entities inside a collective ("hardware vendors to revive the idea 【[6,】38,48]" → VT-d, SR-IOV, RDMA documents). And some members are free in principle but expected in practice: U-Net among "[19,22,54]".

**H5 — unnamed technique. Verdict: partly supported.**
- Evidence: 24/134 (18%, matching ≈19%). Few alternatives 14/24 (58% vs ≈80%); a large class 10/24 (42% vs ≈5%); only one 0/24 (vs ≈15%).
- Example of the large class: "We use a Bitmap format … 【[17]】, [24], [35], [36]" — any design using bitmaps would do.
- Comment: part of the gap is definitional (my `many` is "any member of a large on-topic class", not "any paper"). But I found no unnamed technique that admits only one work; once a technique is unnamed, the authors cite users of it, not its origin.

**H6 — claims and facts. Verdict: partly supported (shares not supported; verification difficulty supported for facts).**
- Qualitative claims: 5/134 (4%, not ≈18%); title plus abstract suffices for 4/5 (vs ≈19%). n is too small to say more.
- Specific numbers or facts: 22/134 (16%, not ≈3%). The abstract contains the fact in 1/22 (5%), partly in 2 more; 10/22 (45%) point to non-papers and 5 more to preprints.
- Example where the abstract does suffice: "precise rate limiting in hardware can scale to tens of thousands of traffic classes 【[47]】" → *SENIC*.
- Comment: fact-bearing citations are five times as common here, because system papers state device and workload parameters ("The 82599 【[31]】 and SAS3008 [41] support 64"). Half of my fact citations are name-anchored, so a scheme that types a slot as either "named thing" or "number" will mis-file them; they are both.

**H7 — role predicts substitutability. Verdict: partly supported.**
- Exact work by role: contrast 19/23 (83%), baseline 4/5 (80%), use 14/19 (74%); evidence 7/23 (30%), landscape 1/34 (3%). The two ends agree with the claim and are sharper than 52–76% / 16–29%.
- Exception: credit 3/13 (23%) and pointers to a concept's source 3/17 (18%). "Credits the origin" does not need the exact work in my rows, because authors credit prior users ("similar to that of tiled accelerator architectures, such as Tangram 【[16]】 and Simba").
- I have no topic variable, so "better than the topic" cannot be tested. Anchor type predicts at least as well as role: name → exact entity 71/74 (96%); concept 0/29; claim 1/16; group 3/15.

**H8 — 37% exact. Verdict: supported on the number, partly on the inference.**
- Evidence: exact work 51/134 (38%). A further 24 (18%) fix the entity but not the document, so only 59/134 (44%) accept a different work.
- Comment: recall against the authors' list does understate quality, but "63% accept alternatives" overstates the freedom. For 37 citations (used, compared against, inspired by), the acceptable set is fixed by what the authors did, not by topical fit.

**H9 — lexical cues. Verdict: partly supported.**
- "such as / e.g. / like + Name": 11/12 cite the introducer or primary document. With a common noun after the cue ("such as buses 【[10]】, trees [11]") 0/4 do; those are exemplar users.
- "Surname et al.": 3/3.
- "we use / adopt / implemented / based on": 12/19 exact entity. Failures: "We use a Bitmap format" (four prior users); "we adopt a Benes network 【[7]】" (a routing-algorithm paper).
- "have been proposed / long line of research / researchers…": 20/21 accept alternatives, but 8 of the 21 are single markers, one per enumerated item, not a long list. "Recent research has demonstrated… 【[47]】" is a specific result.
- Number or unit: 8/13 exact source or entity, 5 with a few alternatives. In 4 further sentences the number is the authors' own and the citation is to something else ("comparable overhead to RLC 【[10]】, [19], at sparse ratio of ∼30% to ∼70%").
- "known as / term": 0/3 cite the coining work ("An alternate term for this dataflow is weightstationary, and is used by the Google TPU 【[23]】").
- Comment: the cues work when followed by a proper name. The verb cues and number cues need a check of what the citation is syntactically attached to.

**H10 — what gets cited. Verdict: not supported for these papers.**
- Rank A: 74/134 (55% vs ≈45%).
- Age: median 2 years in each paper (vs ≈6); ≤2 years 66/127 (52% vs ≈23%); >20 years 3/127 (2% vs ≈11%).
- In a cluster of adjacent markers: 36/134 (27% vs ≈72%). 83/134 (62%) share a sentence with another citation, which may be what the earlier study counted.
- Comment: these are per-paper properties. Arrakis has 15 citations ≥10 years old and SIGMA 3, yet both medians are 2.

**H11 — design consequence. Verdict: partly supported.**
- Supported: slot typing; a non-paper outcome (39/134); full-text evidence for facts (abstract enough in 1/22).
- Not supported: "preferring the originating work" (12/75 named citations deliberately do not); slot type as the only axis (see c).

## Closing questions

**(a) What the earlier study misses.**
- Document choice within a fixed entity (24/134), driven by the facet under discussion.
- Reuse of a working set: 29 of 92 references recur at more than one sampled spot, 22 in different roles.
- Loose citations: 9/134 whose cited work is only peripherally about the sentence, all on concept or claim anchors.
- Aliases: 7 named systems absent from their paper's title.
- Count follows sentence form: used, contrasted and baseline items are never clustered (47/47); collective anchors sit in clusters of 3–5 (14/15).

**(b) Most misleading if taken literally.** H10's "≈72% of citations appear in a group". A designer would default to returning several references per spot. In my rows 98/134 citations stand alone, and the spots that want several are identifiable from the sentence. Returning three papers for "Hypar 【[41]】 addresses…" is wrong, not generous.

**(c) One change to H11.** Type each slot by role as well as by content, and add an "author-supplied" outcome. 37/134 citations (use, baseline, credit) have an answer fixed by what the authors did; search cannot find it, and a topically good alternative is an error. The content types alone cannot separate "EIE" as a substitutable exemplar from "EIE" as a baseline; in my sample the TPU is cited as scene-setting, as evidence, as design credit and as baseline. For these slots the tool should look in the draft's existing bibliography first, then ask the author.
