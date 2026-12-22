# Group C — Stage B: testing the earlier study's claims

Base: my 201 usable rows (HPCA'18, SIGCOMM'21, CCS'17). My frozen scheme does not carry every variable the hypotheses need, so I added five temporary columns per row in a separate file (`/tmp/claude-1005/s/322010718025/scratchpad/r3_C/stageB_tempcols.json`, script `stageb.py` beside it); the frozen labels are untouched.

Temporary columns:
- `unit`: smallest span the citation needs to make sense — name (N), phrase (P), one clause of a multi-clause sentence (C), whole single-proposition sentence (S).
- `htype`, in the earlier study's vocabulary plus two types it lacks: named thing (NT), unnamed technique (TECH), topic / body of work (TOPIC), qualitative claim (QC), number or dated fact (NUM), term (TERM), **specific prior work narrated by author or "prior work [n]" (SPW)**, **resource the sentence does not name (URES)**.
- `introduced` (NT only): cited item is the publication that introduced the thing (Y), the maker's own page, datasheet, repo or later version (V), or neither (N).
- `cue`: the lexical cue nearest the marker.
- `role`: mapped from my `function`, split to match H7's roles.

"Exact" is reported two ways throughout, because the answer depends on it: **strict** = my `unique`; **lenient** = `unique` + `canonical` (a conventional source exists but a textbook or sibling paper could stand in). These are one coder's judgements, made from memory of the cited works.

## Hypotheses

**H1 — unit is almost never the whole sentence.** Verdict: **not supported.**
Evidence: name 72/201 (36%), phrase 64/201 (32%), clause 14/201 (7%), whole sentence 51/201 (25%). The whole-sentence cases are claims: 40 qualitative, 9 numeric. Examples: "They peer at colocation facilities and Internet Exchange Points (IXPs) worldwide [48,90,113]"; "In chip multiprocessors, competition for shared cache and memory typically degrades performance by 5 to 15% [41]".
Comment: the 1% figure can only come from counting a single-clause sentence as a "clause". Even then my clause+sentence share is 32%, not 23%, and it is 54% in the measurement paper (37/69) against 15% in the security paper (10/68). Some citations attach to nothing in the sentence: "Allocations depend on users' requests but are inefficient…" → Amazon EC2 exemplifies "reservations" from the previous sentence; "iOS [30]" attaches to a platform name that is not the cited software. A slot is not always a span of the sentence.

**H2 — ≈30% named things; ≈88% no substitute; ≈78% cite the introducing work.** Verdict: **partly supported (share and substitutability roughly; origin claim not supported).**
Evidence: NT 39/201 (19%); 47/201 (23%) if resources the sentence leaves unnamed are added. No substitute: strict 12/39 (31%), lenient 29/39 (74%). Introducing publication: 9/39 (23%); maker's own page, datasheet, repo or later version: 19/39 (49%); neither: 11/39 (28%).
Counter-examples: "use anycast [23]" → a 2015 measurement study of one anycast CDN; "split TCP [27,83]" → a measurement paper; "Mel-frequency cepstral coefficients [10,27,62]" → three papers, none the origin; "weighted speedup metric" → a later metrics paper alongside the origin; "PARSEC [27]" → the creator's thesis, not the paper that introduced the suite.
Comment: "introduced the thing" conflates three different targets. For products, datasets and tools there is often no introducing paper at all; for well-known techniques authors cite a recent user of the technique, not its inventor. 88% holds only if "canonical" counts as "no substitute".

**H3 — ≈26% of named-thing citations and ≈16% of all citations are non-papers.** Verdict: **not supported (both roughly double).**
Evidence: NT 20/39 (51%); all rows 62/201 (31%); per paper 9/64 (14%), 26/69 (38%), 27/68 (40%).
Comment: the share is a property of the paper's kind (hardware attack, Internet measurement), not a constant. More important, non-papers are not confined to named things: 14 back qualitative claims (company blogs, news, vendor notes), 7 back numbers (datasheets, slides, a talk), 8 are unnamed resources. A rule "non-paper ⇒ named thing" would miss 42 of my 62.

**H4 — topic citations (≈23%) almost never need one specific paper (≈3%).** Verdict: **supported on the number, too coarse in the conclusion.**
Evidence: TOPIC 30/201 (15%); strict exact 0/30; canonical 1/30 (3%, *Rocking drones* in "side channel attacks [11,14,15,47,49]"); few alternatives 19, open 10.
Comment: "several representative papers would do" hides three constraints I see. (i) Small literatures are listed exhaustively: "security of voice controllable systems [10,18,28,38,61]" was essentially the whole field in 2017, so every member is expected. (ii) Lists are built for coverage of sub-instances, not as a random draw. (iii) 6 of 30 are self-citations and 7 of 30 fit only loosely (MEMS reliability studies listed as "attacks"). Topical similarity would not reproduce these lists and should not try to reproduce the loose ones.

**H5 — unnamed technique (≈19%): few alternatives ≈80%, any ≈5%, only one ≈15%.** Verdict: **not supported.**
Evidence: TECH 24/201 (12%): only one 1 (4%), canonical 9 (38%), few alternatives 8 (33%), any 6 (25%). Excluding four datasheet rows whose typing is debatable: 1 / 9 / 8 / 2 of 20.
Examples: "proportional share schedulers [6],[7]" → the two canonical classics; "with entitlements… [6],[1],[7],[3]" → three classics plus one recent system; "MEMS [2,3,29,52,53] versions are available on the market" → any datasheet.
Comment: the missing category is "canonical". Unnamed techniques in my rows are mostly cited through the field's standard exemplars; that is neither "only one" nor "a few interchangeable". Half (12/24) need a body detail to verify membership (Apollo's tokens as an entitlement mechanism).

**H6 — title+abstract confirms ≈19% of qualitative claims and ≈15% of numbers; a third of number citations are non-papers.** Verdict: **partly supported (numbers yes; qualitative claims no).**
Evidence: QC 52/201 (26%): title or abstract sufficient 22/52 (42%); among paper sources 17/38 (45%). NUM 15/201 (7%): 1/15 (7%) sufficient; non-paper 7/15 (47%).
Comment: for numbers my data is harsher than the claim. For qualitative claims it is twice as favourable, but with two caveats: 10 of the 52 are cited loosely, so "confirm" is itself the wrong test for them; and the database holds an abstract for only 9 of the 22 abstract-confirmable rows. NUM is not homogeneous: measured statistics ("more than 7.5k networks", "less than 2% of BGP hijacks") are source-specific, whereas physical or rule-of-thumb quantities ("above 20 kHz", "5 to 15%", "MCD… smaller than 8") are not.

**H7 — role predicts substitutability better than topic; four roles 52–76% exact, two roles 16–29%.** Verdict: **partly supported.**
Evidence (strict / lenient exact): use or build on 11/16 (69%) / 94%; baseline or evaluation tool 7/10 (70%) / 90%; compare-contrast 10/15 (67%) / 73%; credits origin 1/20 (5%) / 14/20 (70%); example in a list 0/54 (0%) / 20%; supports a claim 3/60 (5%) / 20%. Mutual information with strict exactness: role 0.44 bits, citing paper (my only topic proxy) 0.06 bits.
Comment: the two-tier pattern replicates, and role beats topic by a wide margin. But (i) "credits the origin" lands in the high tier only under the lenient definition; strictly it is the most substitutable role after lists, because a textbook, a standard or a later restatement is routinely cited instead (interior point method → *Convex optimization*). (ii) Role is not the best predictor I have: whether the sentence names the thing carries more information (my `anchor` 0.51 bits, `function` 0.56). (iii) H7 has no role for narrating one prior work ("Aviv et al. [6] demonstrated…", 20 rows, all strictly exact) or for merely mentioning an entity (6 rows, 1 strictly exact). (iv) Role must usually be inferred from the very sentence that lacks the citation, so its predictive value in a tool will be lower than in hindsight labelling.

**H8 — ≈37% of spots require one exact work; recall against the authors' list understates quality.** Verdict: **supported in direction; the number is unstable.**
Evidence: strict 53/201 (26%), lenient 97/201 (48%); 37% lies between. By paper, strict: 11/64 (17%), 12/69 (17%), 30/68 (44%).
Comment: the single figure hides a threefold range between papers and a definitional choice worth 22 points. The conclusion is also one-sided. Recall is depressed further by things no recommender can know: 24 rows cite resources the authors used, 29 are self-citations, and 19 are loose fits a correct system should not return. But the remedy "accept alternatives" cuts both ways: for 44 canonical rows an alternative is admissible yet a reviewer would notice its absence (Amdahl 1967, DRF, RFC 5280).

**H9 — lexical cues predict the kind of citation.** Verdict: **partly supported: two cues hold, three fail as stated, one untestable.**
- "Surname et al. [n]" → work by those authors: 24/24. Supported, trivially; includes organisation names ("as was reported recently by Google [56]").
- "such as / e.g. / including / namely + Name" → introducing work: 2/11 introducing publication, 4/11 maker's own page, 5/11 neither. Counter-examples: "e.g., Apple and Microsoft [95]" → a third-party study *about* them; "For example, Spark partitions jobs… [24]" → *Sparrow*; "including… Huawei HiVoice [65]" → a forum thread. Not supported.
- "we use / using" → exact tool: 12/19 strictly exact, 17/19 leniently, but only 9/19 name the tool. Seven are unnamed resources ("using a free field measurement microphone [50]") where "exact" is true and unknowable from the text; three are methods, not tools ("by following best practices [37]" → *ZMap*). Partly supported.
- "prior work / many works + long list" → any on-topic paper: with ≥3 references (21 rows) only 3 are open choice, 16 few alternatives, 2 canonical. The same wording with 1–3 references (10 rows) means the opposite: 6 unique, 2 canonical ("Previous work [61] considers it impossible…"; "the only previous work…"). The cue is list length, not the phrase. Not supported as stated.
- number or unit → exact source: 2/15 unique, 2/15 canonical, 8/15 open. Not supported; holds only for attributed statistics.
- "known as / we term" → coining work: 1/1 ("known as the Karp-Flatt metric"). Cannot test.
Also: 88/201 rows (44%) carry none of the listed cues, so cue rules cover barely half the spots.

**H10 — ≈45% A venues; median age ≈6; ≈23% ≤2 years; ≈11% >20 years; ≈72% in groups.** Verdict: **partly supported.**
Evidence: A-ranked 56/201 (28%) of all rows, 56/139 (40%) of paper rows; the database has no rank for 54 of 139 papers, including most of the classics. Median age 4 years over all 195 dated rows, 6 for papers only (7, 6 and 3 by citing paper). ≤2 years: 35% all, 26% papers. >20 years: 9% all, 12% papers. In a group of ≥2: 110/201 (55%) per citation, 48/139 (35%) per cluster.
Comment: the age figures replicate only once non-papers are dropped; URLs are dated at access year and pull the median down. Grouping is clearly lower here. Age is strongly role-dependent (credit median 11 years, narrated prior work 3), so a single median is of little use as a prior.

**H11 — slot typing with per-type matching and verification.** Verdict: **partly supported as a design.**
Evidence for: type does separate behaviour in my rows (SPW 31/32 confirmable by name; NUM 1/15 by title+abstract; TOPIC 0/30 strictly exact). The explicit non-paper outcome is warranted (62/201).
Evidence against: (i) 40 of 201 rows fall outside its six types (32 narrated prior works, 8 unnamed resources). (ii) "Preferring the originating work" would be right for 9 of 39 named things. (iii) "Full-text evidence for claims" assumes entailment, which fails for 19 rows. (iv) Slots are not always inside the sentence (H1). (v) The design uses only the sentence, whereas 90 of 201 rows cite a reference that appears more than once in the same paper's sample and 53 are self-citations or resources the authors used.

## Closing questions

**(a) What the earlier study misses entirely.**
1. Selection among valid alternatives is driven by proximity to the authors, not by topic: of 118 claim or class rows, 95 admit alternatives and 21 are self-citations (11 of 39 claim-support citations in the measurement paper).
2. Reference reuse: 35 references account for 90 rows, and 22 of those 35 serve more than one role. The best predictor of what fills a spot is what is already in the bibliography.
3. Fit is not entailment: 19 rows cite a source that does not say what the sentence says, and 2 cite a bare URL for a claim.
4. Reference-first sentences: 32 rows exist because the authors wanted to mention that paper; the retrieval problem is "which works deserve a sentence", not "what fits this slot".
5. Unnamed resources (8 rows) and an own-institution page: the referent is neither in the sentence nor findable from it.
6. Group composition is engineered for coverage, and group size follows function (exemplar clusters ≥2 in 19 of 21; named items solo in 55 of 60).
7. Bibliography hygiene: duplicate entries in two of three papers, one producing a wrong citation.

**(b) Most misleading if taken literally.** H2's "≈78% cite the work that introduced the thing", carried into H11 as "exact name lookup preferring the originating work". In my rows that rule picks the authors' actual target for 9 of 39 named things. It would replace dataset, tool and product pages with papers that may not exist, and replace the recent study the authors rely on with a decades-old origin (anycast, split TCP, MFCC). H9's "number → exact source" is the runner-up (4 of 15).

**(c) One change to H11.** Add a stage before type-specific matching that consults the manuscript's own context — its existing bibliography, the authors' prior publications, and the tools, datasets and equipment named in its methods — and add "the author must supply this" as an explicit outcome. Reason: typing a slot tells you how to verify a candidate, not where the candidate comes from; in my rows about half of all citations come from material the authors already hold (45% reuse an in-paper reference, 14% self-cite, 12% are resources they used), and for the unnamed-resource and own-organisation cases no search over the literature can produce the answer at all.

## Limits of this test

Three papers, one per subfield; one coder for both the frozen labels and the temporary columns, so agreement with the earlier study's coders is unknown and several disagreements (H1, H2, H5) may be partly definitional — I have said where. `unit` boundaries between phrase and sentence are fuzzy for sentences of the form "Many works study X [refs]"; I coded those as phrase, which favours H1. Small cells: TECH 24, NUM 15, EG-cue 11, "known as" 1. My topic proxy for H7 is the citing paper, which is crude. Sampling is per citation, so grouped citations are over-represented.
