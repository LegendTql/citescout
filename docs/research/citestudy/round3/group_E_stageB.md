# Group E — Stage B: testing the earlier study's claims against my 210 rows

**How I tested.** My frozen labels were not changed. Where my scheme did not answer a claim directly I added four temporary columns per row, by hand, in a separate file (`/tmp/claude-1005/s/322010718025/scratchpad/r3_E/stageB_cols.txt`; analysis in `stageB.py` and `stageB_cue.py` in the same folder):

- `unit` — word/name, phrase, clause, or whole sentence that the marker covers.
- `etype` — my row mapped onto the earlier study's six slot types (named thing 83, topic/body of work 44, qualitative claim 45, unnamed technique 19, number/fact 12, term 7).
- `intro` — for named things: introducing paper, the thing's own official page, a later/other version, or a secondary source.
- `alt` — for unnamed techniques: one / few / any.

Caveats that apply to every verdict: three papers (FoundationDB "FDB", LegoOS "Lego", password paper "PW"), 70 rows each, one analyst; the mapping onto the earlier study's types is my post-hoc reading of its categories; I did not open cited full texts.

## Hypotheses

**H1 — unit is almost never the whole sentence (≈1%). Verdict: not supported.**
Evidence: word/name 80/210 (38%), phrase 45/210 (21%), clause 37/210 (18%), whole sentence 48/210 (23%). Whole-sentence examples: "Many distributed databases partition data to scale out [24,26,31,...]"; "Cloud vendors usually provision storage at different physical machines [13,103,108]".
Comment: the claim is about where the marker sits, not about what text determines the reference. Of the 125 word/phrase units, 42 (34%) are class, claim or attributed-work citations whose correct reference depends on the rest of the sentence ("Many systems [..] use the time of acquiring all locks ..." — the marker follows "Many systems"). So for 90/210 rows (43%) the slot text alone is an insufficient query.

**H2 — ≈30% attach to a named thing; ≈88% admit no substitute; ≈78% cite the introducing work. Verdict: partly supported.**
Evidence: share 61/210 (29%) for proper names, 83/210 (40%) if named techniques/protocols and described artifacts are included. "No substitute": 42/61 (69%) have a single possible document; the other 19 are a choice among documents for the same thing (61/61 if "substitute" means a different thing). Introducing paper: 35/61 (57%); adding the thing's own official page, 50/61 (82%).
Counter-examples: "VoltDB [52] uses command logging" → *Rethinking main memory OLTP recovery*; "RDMA [69]" → a vendor programming manual; "Rockyou [90]" → a New York Times article.
Comment: the claim merges "the thing is fixed" with "the document is fixed". A third of named things have several candidate documents, and the sentence's predicate, not origin, picks among them.

**H3 — ≈26% of named-thing citations and ≈16% of all citations are non-papers. Verdict: partly supported (my shares are higher).**
Evidence: named things 19/61 (31%), or 30/83 (36%) on the wider definition. All citations: web artifacts alone 33/210 (16%); with news and talks 49/210 (23%); with books, theses and preprints 60/210 (29%).
Comment: the claim's list (software, documentation, standard, web page) omits press reports — 13 rows, 12 in PW — and understates how much non-paper evidence sits under claims (16/45 qualitative claims, 7/12 numbers/facts).

**H4 — topic/body-of-work citations (≈23%) almost never need one specific paper (≈3%). Verdict: supported.**
Evidence: 44/210 (21%); one specific paper required in 1/44 (2%) ("Multi-kernel solutions [21,...]" → *The Multikernel*).
Comment: "several representative papers would do" is too loose. These bodies are defined by a property, not a topic (lock-ordered systems; "remote memory without changing monolithic servers"); 8/44 need full text to verify membership, 5/44 are imperfect fits in the published paper, and median list length is 6 with recognisable must-have members (Lim et al., Amoeba, Barrelfish).

**H5 — unnamed technique citations (≈19%): few alternatives ≈80%, any ≈5%, one ≈15%. Verdict: not supported (small n).**
Evidence: 19/210 (9%); one 10/19 (53%), few 9/19 (47%), any 0/19. Examples of "one": "researchers have proposed using server-side Markov models to gauge password strength [26]"; "a refinement on LSTM models [58]".
Comment: in my rows an unnamed technique is usually a paraphrase of one specific prior work. 14 of the 19 are in PW, and the boundary with H4's category was my call (I typed FDB's mechanism-defined lists as bodies of work); moving them would raise "few" but not reach 80%.

**H6 — title+abstract confirms only ≈19% of qualitative claims and ≈15% of numbers/facts; a third of number/fact citations are non-papers. Verdict: partly supported — numbers yes, qualitative claims no.**
Evidence: qualitative claims 45/210 (21%); title+abstract enough in 31/45 (69%), 21/29 (72%) for paper sources, 26/45 (58%) if I also require a direct fit. Numbers/facts 12/210 (6%); title+abstract enough in 1/12 (8%); non-paper 7/12 (58%).
Examples: "most cloud facilities operate at very low utilization" is in Quasar's abstract; the "50% to 82%" failure shares are in a table of a paper whose title is about disks.
Comment: 35 of my 45 qualitative claims are broad statements backed by instances or by an abstract's motivating sentence. My confirmation standard ("is an instance of / states the fact") may be more lenient than the earlier study's, which could explain part of the gap.

**H7 — role predicts substitutability better than topic; use/baseline/origin/contrast need the exact work in 52–76%, list-example/support in 16–29%. Verdict: partly supported.**
Evidence (exact work required): build-on 14/23 (61%), evaluation material 13/19 (68%), supports-a-claim 13/62 (21%) — all inside the stated ranges. Compare/contrast 27/85 (32%) — outside, because it mixes named competitors (19/33 exact, 33/33 not open) with class lists (1/40).
Comment: I cannot test "topic". But role is a weaker predictor than slot type: predicting open-versus-not, role gives 0.69 accuracy against 0.92 for my anchor type (baseline 0.58; conditional entropy 0.80 versus 0.27 bits). Role largely re-expresses slot type.

**H8 — ≈37% of spots need one exact work, ≈63% accept alternatives. Verdict: supported at row level, with a split the claim hides.**
Evidence: exact 81/210 (39%); same thing but alternative documents 40/210 (19%); genuinely open 89/210 (42%). At bracket-spot level 77/159 (48%) are fully exact and 47/159 (30%) contain an open choice.
Comment: I agree recall against the authors' list understates quality, for an extra reason: 17/89 open-set rows are imperfect fits in the published text. But the 63% is inflated by long lists, and the 19% "other document, same thing" should be scored by entity, not treated as freely substitutable.

**H9 — lexical cues predict the kind of citation. Verdict: partly supported; two cues fail.**
- "such as / e.g. / like + Name" → introducing work: 10/20 (50%); 3 official pages, 5 secondary documents, 2 non-origin papers (regex window, approximate).
- "Surname et al." → 2/2 correct, but only 1% of rows.
- "we use / implement on" → 6 of 7 hand-checked rows exact, 1 a choice of document. Counter-example: "we use recurrent neural networks because they have been shown ... [49,84]" is an open justification.
- "prior work / many + long list" → with ≥4 references 18/18 open; but the phrase "prior/previous work" (or "previous analysis") itself is 7/8 exact ("As in previous work [89], we found ..."). List length carries the signal, not the wording.
- number or unit → exact source: 21 rows contain a number; in 9 the number is the authors' own and the citation hangs on a name ("CloudKit [59] has deployed FDB for more than 0.5M disk years"). Of the 12 true number/fact citations only 6 need the exact source.
- "known as / we term" → 0/2: "commonly known as synonyms and homonyms [95]" cites a survey, and the one clear coined-term citation ("Deep bugs [46]") has no cue.

**H10 — ≈45% rank A; median age ≈6 years, ≈23% ≤2 years, ≈11% >20 years; ≈72% in a group. Verdict: partly supported.**
Evidence: rank A 112/210 (53%; rank missing for 78 rows). Median age 4 years (n=177 with a year), ≤2 years 52/177 (29%), >20 years 18/177 (10%). Grouping: same bracket 101/210 (48%); another citation anywhere in the sentence 157/210 (75%).
Comment: medians differ by paper (FDB 8, Lego 6, PW 2.5), so a single figure hides more than it shows. The grouping figure depends entirely on the definition, and at spot level only 50/159 (31%) of brackets hold more than one reference.

**H11 — type each slot and apply per-type rules. Verdict: supported in principle, wrong in three details.**
Evidence for: slot type predicts open-versus-not at 0.92 in my rows.
Against the details: (i) "prefer the originating work" is right for only 57% of names; 26/83 named things need a choice among documents and 19/83 cannot be matched on the reference title alone. (ii) "Full-text evidence for claims" over-prescribes for qualitative claims (69% confirmable from title+abstract) and is impossible for the 16/45 backed by non-papers, while property-defined lists (8/44) and described prior works (12/23) do need it. (iii) There is no type for a specific prior work that is described rather than named (my `attributed_work`: 23 rows, 19 exact).

## Closing questions

**(a) What the earlier study misses.** Four things from my memo have no counterpart in H1–H11:
- Reference reuse: 42 of 147 references recur (105/210 rows), 24 of them under a different slot type, so the draft's own bibliography is the first place to look.
- Version choice at named things (19% of rows), driven by the sentence's predicate.
- Self-citation as a distinct, mostly forced function (25 rows, 16 exact).
- A looseness gradient: 17/89 open-set rows are imperfect fits against 4/121 elsewhere, so author lists are noisy ground truth exactly where alternatives exist.

**(b) Most misleading claim if taken literally.** H1. A designer who reads "the unit is a word, phrase or clause, almost never the sentence" will build the query from the slot text; in my rows that fails for 43% of citations, where the membership criterion or the supported fact is the rest of the sentence. Second is H6's 19% figure for qualitative claims, which would push a tool to demand full text where an abstract usually suffices and where a third of the evidence (16/45) is not a paper at all.

**(c) One change to H11.** Make the first decision "does this slot determine one specific work or thing?" rather than the six-way type, and add the missing case of a specific prior work described but not named. That two-way split is what my data predicts well (0.92), it routes named things, attributed findings, own data and exact numbers to a resolve-then-verify-the-predicate path (checking the draft's bibliography first and choosing among versions), and it leaves only genuinely open slots to topical retrieval, where the output should be a ranked pool rather than an answer.
