# Group A, stage B: the earlier study's claims tested on my 181 rows

Basis: my frozen labels (181 rows, 116 citation spots, three papers). Where my scheme did not answer a claim directly I added three temporary columns per row in a scratch file, without touching the frozen outputs: `h_slot` (the earlier study's slot vocabulary: named / technique / claim / topic / term / number), `h_unit` (word, phrase, clause, sentence) and `h_introducer` (for named things). Script and columns: `/tmp/claude-1005/s/322010718025/scratchpad/r3_A/stageB.py` and `/tmp/claude-1005/s/322010718025/scratchpad/r3_A/stageB_columns.jsonl`.

Two cautions apply throughout. The mapping from my anchors to the earlier study's slot types is my own reading of its one-line definitions, and several boundaries (technique vs claim vs number) are soft; I give the sensitivity where it changes a verdict. And three papers is a small base: per-paper spreads are often wider than the gap between my figure and the hypothesis.

| slot (my mapping) | rows | share |
|---|---|---|
| named thing | 51 | 28% |
| claim (qualitative) | 40 | 22% |
| topic / body of work | 34 | 19% |
| unnamed technique or artifact | 32 | 18% |
| number / specific fact | 15 | 8% |
| term | 6 | 3% |
| author name only | 3 | 2% |

## H1. Attachment unit

- **verdict**: partly supported.
- **evidence**: word/name 54/181 (30%), phrase 69/181 (38%), clause 32/181 (18%), whole sentence 17/181 (9%), and 9/181 (5%) where the marker is itself the noun. Whole-sentence cases: "Even with representative throughput traces, accurately simulating or emulating the diversity of Internet paths ... is beyond current capabilities [15,16,31,45]"; "Developers avoid RECVs at performance critical machines as a rule of thumb ... [24,20]".
- **comment**: whole-sentence attachment is about nine times the claimed 1%, and it is concentrated in evidence citations (12 of the 17 are qualitative claims). The claim also has no place for the bare marker used as a noun ("Following [46]", "scaled energy results ... from [3]"), where there is no text unit to attach to at all.

## H2. Named things

- **verdict**: supported.
- **evidence**: named thing 51/181 (28%; 54/181, 30%, if three author-only spots are included). No substitute: 48/51 (94%). Cites the introducing or defining work: 47/51 (92%). The four that do not: race logic → its follow-up chip paper; "the bootstrap method [14]" → a 1986 review, not Efron 1979; "Harmonic Mean (HM) [46]" and "Hidden Markov Model (HMM) [40]" → the ABR papers that used those predictors.
- **comment**: both rates are higher than claimed. Two things are missing. First, a name next to the marker does not always make a named-thing slot: "services such as memcached [25]" cites *Scaling Memcache at Facebook* as evidence for item sizes, and "the Remy congestion-control schemes ... [45]" cites the authors' own measurement paper. Second, "admits no substitute" hides a version choice (AdaBoost's 1995 date with the 1997 paper; arXiv copies of XGBoost and Binnig et al.).

## H3. Non-paper sources

- **verdict**: not supported.
- **evidence**: non-paper among named things 5/51 (10%, against a claimed 26%); among all rows 14/181 (8%, against 16%). Per paper: 1/50, 5/70, 8/61.
- **comment**: these authors usually cite a tool or standard through its paper (scikit-learn, Yosys, PyRTL, BBR, SSIM, CONSORT). In my rows the non-paper sources cluster on protocol and product facts (InfiniBand specification, datasheets, product briefs), not on named software. Counting everything that is not a peer-reviewed paper (preprints, technical reports, lecture notes, a thesis) gives 28/181 (15%), which matches the claim only by changing its definition.

## H4. Topics and bodies of work

- **verdict**: partly supported.
- **evidence**: topic slots 34/181 (19%); 3/34 (9%) require specific works (for example "unlike prior work [25,40] that learned from throughput traces"). With my broader `class` anchor the figure is 10/48 (21%). Separately, 13/34 topic rows (38%) sit in exhaustive roll calls: "several key-value storage systems [24,13,20,30,28] and distributed transaction processing systems [30,12,14,11]".
- **comment**: "several representative papers would do" is true for 16/34 rows (the sample regime) and wrong for the roll calls, where leaving out a known system is an error. The claim needs a split between a mature literature and a small, young one. All but one of my exhaustive rows are in one paper, so I cannot say how common that regime is.

## H5. Unnamed techniques

- **verdict**: partly supported; the proportions do not hold.
- **evidence**: technique slots 32/181 (18%). Only one work: 13 forced plus 4 canonical, 17/32 (53%, against a claimed 15%). A few alternatives: 12/32 (38%, against 80%). Any paper: 3/32 (9%). Restricting to techniques that are discussed and not adopted (16 rows) gives 3 forced, 10 canonical or set-member, 3 discretionary, which is close to the claim.
- **comment**: the claim holds for techniques the authors talk about and fails for techniques or artifacts they borrow ("an open source tool [40]", "the 14nm standard cell library found in [7]", "B_i+1 can be derived by system dynamics [46]"). The slot type alone does not separate these; the role does.

## H6. Verifying claims and numbers

- **verdict**: partly supported.
- **evidence**: qualitative claims 40/181 (22%); title plus abstract is enough for 15/40 (38%, against 19%). Numbers or specific facts 15/181 (8%, against 3%); title plus abstract is enough for 3/15 (20%, against 15%); non-paper 0/15 (against a third). If technical facts taken from specifications and vendor documents are counted as "specific facts" instead of qualitative claims, the non-paper share becomes 8/22 (36%).
- **comment**: the direction holds: most claim and number citations cannot be confirmed from the abstract. The non-paper finding depends entirely on where the line between claim and fact is drawn. My `verify_with` values are judgements from database abstracts and memory, not from reading the cited works, so my 38% may be optimistic.

## H7. Role predicts substitutability

- **verdict**: supported, and stronger than stated.
- **evidence**: exact work needed for uses 24/29 (83%), baseline 8/10 (80%), identify 14/15 (93%), describe a specific prior work 28/30 (93%), contrast 4/10 (40%); exemplar 1/46 (2%), evidence 2/38 (5%). Predicting "exact or not" from the majority outcome within each category is right for 90% of rows using role, 84% using slot type, 92% using both, against 55% with no information.
- **comment**: the split is sharper than 52–76% against 16–29%. Slot type is nearly as good a predictor as role, and the two combine, so "better than" overstates the gap. The claim's role list has no category for "states what a specific prior work did or found" (30 rows, one in six), which is the most reliably exact role in my data. Contrast is the weak one (n = 10), because contrast against "prior work [25,37,44]" is a set.

## H8. Share of spots needing one exact work

- **verdict**: partly supported.
- **evidence**: exact 82/181 rows (45%, against 37%); 98/181 (54%) if conventional sources are counted as exact; 63/116 spots (54%) consist only of exact references. Per paper: 58%, 46%, 34%.
- **comment**: the conclusion about recall is right for discretionary rows (26, 14%) and sample lists. It is wrong for exhaustive lists (19 rows), where recall against the authors' list is the correct measure, and it ignores that set-member spots are judged on the set, not on each item.

## H9. Lexical cues

- **verdict**: partly supported; two cues fail.
- **evidence**:
  - "such as / e.g. / including" before the marker: 27 rows, only 6 exact. With a name directly before the marker (7 rows), 6 cite the introducing work; the exception is "such as memcached [25]". The other 20 are terms, topics and claims.
  - "Surname et al. [n]": 5 rows, all by those authors. But "Lee et al. [22]" refers to *S. Larsen and B. Lee*, so a first-author lookup fails.
  - "we use / is used": 13 rows, 11 exact. Only 6 of those name the tool; 4 are unnamed ("an open source tool [40]"). The cue finds 10 of my 29 `uses` rows; the rest are phrased "Following [46]", "based on", "similar to that used in [25]".
  - "prior work": 14 rows (three recovered from the PDF), of which 9 require specific works: "following prior work [25,46]", "the NIC used in prior work [27,30]".
  - quantifier plus list ("many", "several", "a large body"): 23 rows after dropping three false hits: 13 in sample lists, 9 in exhaustive ones, 1 alone. Among rows in groups of four or more, 13/23 are exhaustive.
  - number or unit: the 15 number slots are 11 exact (73%). A number in the sentence is a poor cue: 28 sentences contain a number with a unit, and in 17 the citation attaches to something else ("HERD key-value cache [20] by 83% and 35%").
  - "known as / we term": 0 rows; cannot test.
- **comment**: the name and author cues work. "Prior work" does not signal "any on-topic papers", and a long list does not either.

## H10. What gets cited

- **verdict**: partly supported (venue), not supported (age), depends on definition (grouping).
- **evidence**: A-ranked 98/181 rows (54%), or 40/104 distinct references (38%). Median age 3 years by row and 4 by distinct reference (against 6); 73/171 (43%) are two years old or less (against 23%); 5/171 (3%) are over 20 years (against 11%). In a bracket group with other references: 76/181 rows (42%), 31/116 spots (27%); in a sentence with more than one cited reference: 116/181 (64%).
- **comment**: per-paper spread swamps the averages: A-ranked share 22%, 61%, 72%; median age 5, 3, 2 years. A tool should not carry a fixed venue or recency prior across subfields. The 72% grouping figure cannot be compared without knowing whether "adjacent" means the same bracket or the same sentence.

## H11. Design consequence

- **verdict**: partly supported.
- **evidence**: name lookup preferring the originator is right for 47/51 named rows; full text is needed for 12/15 number and 25/40 claim rows; an explicit non-paper outcome is needed for 14 rows.
- **comment**: three gaps. Typing by noun type alone mishandles the 32 technique rows (H5) and the "prior work" rows (H9). "Exact name lookup" understates the difficulty: of 48 exact named rows only 23 carry the name in the title. And there is no outcome for sources only the author can supply (21 described-item rows, 13 exact).

## Closing questions

**(a) What the earlier study misses.**
- Reuse: 83/181 rows (46%) go to references cited three or more times in the sample, and the same reference changes role by spot (Pensieve: 10 rows, five roles). The right answer is often already in the bibliography.
- Two list regimes: a sample of a mature literature and an exhaustive roll call of a young one.
- Borrowed items cited by a bare pointer, whose source is not recoverable from the text.
- The authors' own circle: 30 self-citations (17%), and 6 of 26 open choices filled with own or colleagues' work.
- Names that are not in titles, and the choice of version.

**(b) Most misleading claim if taken literally.** H4 together with H9's "prior work / many works + a long list → any on-topic papers". In my rows "prior work" designates specific works in 9 of 14 cases, and 13 of 23 rows in groups of four or more are exhaustive roll calls. A tool that fills these with any on-topic papers would be wrong in the places a reviewer checks most closely.

**(c) One change to H11.** Make the first decision "does the sentence designate a specific source?" (borrowing, attributing, comparing, naming), using role as well as noun type, and only then apply per-type matching. For designated but unnamed sources the outcome should be "look in the draft's bibliography, else ask the author", not a search. Reason: role plus slot type predicts exactness for 92% of rows against 84% for slot type alone, and the errors of noun-typing fall on borrowed techniques and "prior work" spots, where a confident wrong suggestion costs most.
