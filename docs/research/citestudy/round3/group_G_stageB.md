# Group G, stage B: the earlier study's claims tested on my 189 rows

Data: my frozen labels (189 rows, 143 distinct bracket groups, three papers) plus temporary columns I added for this stage in `/tmp/claude-1005/s/322010718025/scratchpad/r3_G/stageB_tmpcols.jsonl` (`unit`, `slot`, `orig`, `ta_strict`, `cue`), computed by `stageb.py` in the same folder. The temporary columns were coded in one pass by me, after reading the hypotheses, so they are less independent than the frozen labels.

Two definitions used throughout:
- **exact** = my `choice` is `forced_by_name` or `forced_by_content`.
- **exact incl. version** = the above plus `version_choice` (the thing is fixed, but another document for it would serve).

## H1. Unit of attachment: whole sentence ≈1%, name ≈23%, phrase ≈53%, clause ≈23%

**Verdict: partly supported.**

| unit (my re-coding) | citations | distinct groups |
|---|---|---|
| proper name or author name | 66/189 (35%) | 62/143 (43%) |
| named multi-word term ("tuple space search", "symbolic profiling") | 18/189 (10%) | 17/143 (12%) |
| descriptive phrase | 41/189 (22%) | 19/143 (13%) |
| clause (part of the sentence) | 39/189 (21%) | 29/143 (20%) |
| whole sentence | 25/189 (13%) | 16/143 (11%) |

- The qualitative point holds: 164/189 (87%) attach to less than the sentence.
- The proportions do not. Whole-sentence attachment is 13%, not 1%: "Classification is a well-studied problem 【[37]】."; "The protocols, by design or accident, frequently require all writes to commit in their issued order 【[36]】."
- Names are more common than phrases in my papers (35–45% against 22–32%), the reverse of the claim.

Comment: most of my whole-sentence rows are single-clause sentences, where "clause" and "sentence" are the same thing, so the 1% figure probably reflects a coding convention. The name/phrase boundary is also unstable (is "optimistic concurrent cuckoo hashing" a name or a phrase?). A tool should not depend on these four bins being reproducible.

## H2. ≈30% attach to a named thing; ≈88% of those admit no substitute; ≈78% cite the introducing work

**Verdict: partly supported.**

- Named thing: 77/189 (41%) counting named algorithms and techniques; 62/189 (33%) counting only systems, tools, protocols and products.
- No substitute: 57/77 (74%) exact; 75/77 (97%) exact incl. version. The claim's 88% sits between the two, so the answer depends on whether "another document for the same thing" counts as a substitute (18/77 rows).
- Introducing work: 49/77 (64%) cite the originating paper. A further 14/77 (18%) cite the thing's own specification, homepage or vendor page. 12/77 (16%) cite a later paper on the same thing, and 2/77 neither.

Counter-examples to "the work that introduced it":
- "CertiKOS as described by Costanzo et al. 【[30]】" cites the version used as case study, not the paper that introduced CertiKOS.
- "CompCert 【[58]】" cites the 2009 CACM article, not the 2006 paper; seL4 is cited by its 2014 journal version; RCU by a 2001 paper.

Comment: "prefer the originating work" is wrong for roughly one named citation in six. Authors pick the version they used, the most complete account, or the journal version.

## H3. Non-paper targets: ≈26% of named-thing citations, ≈16% of all

**Verdict: supported.**

- Named things: 15/77 (19%) cite a web page, specification or news/list post; 18/77 (23%) if tech reports and preprints count.
- All citations: 25/189 (13%) web, specification or list post; 26/189 (14%) with the analyst report; 41/189 (22%) if books, theses and tech reports count as non-papers.

Comment: the share varies by paper type (Open vSwitch 12/49 web or specification rows, Serval 4/70). The claim's list (software, documentation, standard, web page) omits mailing-list patches and news articles, which carry 5 of my rows and are the hardest to find.

## H4. Topic / body-of-work citations (≈23%) almost never need one specific paper (≈3%)

**Verdict: supported on the numbers, too coarse as a rule.**

- Topic slots: 37/189 (20%). Needing one specific paper: 1/37 (3%).
- But 6/37 have members I judged hardly replaceable because a reader expects them: Spectre and Meltdown in "recent microarchitectural attacks 【[15,】51,61]", ARIES, LFS and Cedar in "seminal work".
- 9/37 need the body to confirm membership ("Like many previously verified systems [30,36,49,65,75], we assume that the system runs on a single core").

Comment: "several representative papers would do" hides two constraints: canonical members that must appear, and a membership property that is not in abstracts.

## H5. Unnamed technique/mechanism (≈19%): a few specific alternatives ≈80%, any paper ≈5%, only one ≈15%

**Verdict: partly supported.**

- Technique slots: 25/189 (13%). A few specific alternatives: 23/25 (92%). Only one: 2/25 (8%). Any paper: 0/25.
- 13/25 need the body to confirm the candidate has the stated property, e.g. "Some classifiers require memory that is quadratic or exponential in the number of flows 【[8,】20,35]".

Comment: the direction holds, but I could not separate "unnamed technique" from "topic" cleanly; my frozen scheme merged them as `work_class` (51 rows), and moving the nine classifier rows alone shifts this category from 13% to 8%. A tool that routes on this distinction inherits that instability.

## H6. Qualitative claims (≈18%): title+abstract enough in ≈19%; numbers/facts (≈3%): ≈15%, a third to non-papers

**Verdict: partly supported (numbers/facts yes, qualitative claims no).**

- Numbers and pinpoint facts: 14/189 (7%). Title+abstract states the fact in 2/14 (14%). Non-paper source in 5/14 (36%). Both match the claim. Example: "requires changing 38 lines in SQLite and 240 lines in MariaDB" is in the body of the CFS paper; "newer versions of ext4 re-order even more 【[53]】" is a mailing-list patch.
- Qualitative claims: 26/189 (14%). Title+abstract is enough in 10/26 (38%) on a strict re-read (the abstract must state the point) and 14/26 (54%) on my frozen, more lenient label (topical fit). Both are well above 19%.

Comment: the qualitative figure depends on how strict "confirm" is, and the claim does not say. Missing from the claim: 7/14 number rows cite the authors' own earlier study, so the "exact source" is something the authors already hold. Caveat on my side: 79 rows had no abstract supplied and I judged those from memory.

## H7. Role predicts substitutability better than topic: use / tool / origin / contrast 52–76% exact; list example / claim support 16–29%

**Verdict: partly supported.**

| my function | exact | exact incl. version |
|---|---|---|
| identify | 26/41 (63%) | 34/41 (83%) |
| use | 15/33 (45%) | 22/33 (67%) |
| position (compare/contrast) | 10/23 (43%) | 10/23 (43%) |
| support | 18/49 (37%) | 21/49 (43%) |
| exemplify | 12/35 (34%) | 13/35 (37%) |
| further_reading | 2/8 (25%) | 2/8 (25%) |

- The ordering matches the claim, but the gap is much smaller: my "low" roles are 34–37% exact, not 16–29%, and "use" and "position" fall below the claimed 52%.
- Role does beat topic if topic means subject area: the three papers range only 35–51% exact.
- What the citation attaches to beats role by a wide margin: named artifact 60/60 exact incl. version, claim 18/46 (39%), class of work 1/51 (2%).
- Within every role the split is by anchor: "exemplify" is 11/11 exact when a name is given ("Examples of such systems include the Yggdrasil file systems 【[74]】") and 0/22 when a class is described; "use" is 13/13 for named artifacts and 0/9 for "Ccfs builds upon seminal work in database systems 【[17,】30]".

Comment: the claim compares role only with topic and so overstates role. Role is mostly a proxy for whether a name is present.

## H8. Only ≈37% of spots need one exact work; ≈63% accept alternatives, so recall against the authors' list understates quality

**Verdict: partly supported per citation, not supported per spot.**

- Per citation: 83/189 (44%) exact; 102/189 (54%) exact incl. version.
- Per spot (distinct bracket group): 80/143 (56%) exact; 97/143 (68%) exact incl. version.
- 36/83 (43%) of the exact citations are self-citations.

Comment: the claim says "spots" but its figure looks per citation. Lists inflate the substitutable share because one loose spot carries three to eight citations. Counted per spot, most spots in my papers need an exact work. The recall conclusion is fair for list spots only, and even there alternatives must satisfy a stated property.

## H9. Lexical cues predict the kind of citation

**Verdict: partly supported.** The cues cover 78/189 rows (41%); the other 59% carry none of them.

| cue | rows | prediction holds | counter-example |
|---|---|---|---|
| "such as / e.g. / like + Name" → introducing work | 16 | 9 originating paper, 2 defining standard (11/16) | "newer systems like btrfs [35]" cites a study about btrfs; "Verisoft 【[1]】" and "Bedrock 【[24]】" cite later papers |
| "Surname et al. [n]" → work by those authors | 6 | 6/6 | text says "Vermat et al.", the reference is Verma; "Gu et al." has two candidate papers in the same list |
| "we use / adopt X" → exact tool | 16 | 14/16 exact thing, 6 of them a version choice | "ccfs uses journaling 【[7,】18]" cites two representative early systems |
| "builds upon … + list" | 9 | 0/9 exact | "Ccfs builds upon seminal work …" is an homage list |
| "prior work / many + list" → any on-topic papers | 25 | 7/25 truly any on-topic; 12/25 constrained by a stated property | 6/25 are a closed, exact set: "prior work on push-button verification [65,74,75]" |
| number or unit → exact source | 4 | 3/4 | "Other classifiers work only with 2 to 5 fields 【[35]】" is one representative |
| "term / called" → coining work | 2 | 1/2 | "we use the term 'lift' … 【[76]】" cites a user of the term, not its coiner |

Comment: the name-bearing cues are reliable for finding the right entity, less so for "the introducing work". The list cue is the weakest: a quarter of "prior work + list" rows are closed sets. Two further rows have a number beside a named system ("about 15 table lookups per packet", "about 3,000 lines of Python code") where I doubt the cited paper contains the figure; a rule that verifies numbers in the source would reject a correct reference there.

## H10. ≈45% from A venues; median age ≈6 years, ≈23% ≤2 years, ≈11% >20 years; ≈72% in a group of adjacent markers

**Verdict: partly supported.**

- Rank A: 105/189 (56%) of citations, 105/148 (71%) of paper citations. 73 rows have no rank in the database, including papers at TACAS and FAST, so this measures database coverage as much as venue quality.
- Age: median 4 years, not 6. At most 2 years old: 66/189 (35%), or 42/148 (28%) for papers only; web pages carry retrieval dates and look new. Over 20 years: 20/189 (11%), matching the claim.
- Grouping: 80/189 (42%) share a bracket with another reference; 107/189 (57%) have another marker within 45 characters; 123/189 (65%) sit in a sentence with at least two references. None reaches 72%.

Comment: "adjacent markers" is undefined, and the three readings give 42–65%. Per spot, 108/143 (76%) of bracket groups are single references.

## H11. Slot-typed design

**Verdict: partly supported** (a design proposal; I can only test whether slot type separates cases).

Exact incl. version, by my slot re-coding: named thing 73/75 (97%), number/fact 13/14 (93%), term 7/11 (64%), qualitative claim 5/26 (19%), technique 2/25 (8%), topic 1/37 (3%). Slot type therefore does predict how constrained the choice is, and the explicit non-paper outcome is justified (H3).

What the design gets wrong or omits, from my rows:
- "Preferring the originating work" fails for 12/77 named citations (later or used version) and ignores 18/77 version choices.
- "Topical coverage for topics" would admit on-topic papers that fail the stated property (9/37 topic and 13/25 technique rows need the body).
- Claims are not one type: 17/46 of my `claim` rows report a specific study's finding and need that study; the rest are loosely determined.
- Nothing in the design uses the manuscript or its authors: 55/189 rows are repeat mentions of a reference used elsewhere in the same paper, and 57/189 are self or same-group citations.
- Name lookup must reach abstracts and bodies: for 25/63 name-forced rows the name is not in the title or author list.

## Closing questions

**(a) Which of my findings does the earlier study miss entirely?**
- Self-citation and reuse: 30% of citations are to the authors' own or same-group work, 43% of exact-work citations are self, and 55/189 rows repeat a reference already used in the paper.
- Version choice as its own case (19 rows): the thing is fixed, the document is not.
- The name in the sentence is often absent from the cited title (25/63 name-forced rows).
- Per-spot versus per-citation counting changes the headline (56–68% of spots need an exact work).
- Facts that are the authors' own knowledge, attached to a reference that only names the entity.
- How references are found: 38% from the authors' own work or tools they used, 7% from practitioner sources.

**(b) Which claim would mislead a tool designer most if taken literally?**
H8. "63% accept alternatives" reads as licence to score loosely and to treat most spots as open. Per spot, 56–68% of my spots need an exact work, and the substitutable remainder is constrained by a stated property and by members a reader expects.

**(c) The one change to H11's design.**
Add a step before slot typing that resolves each slot against the manuscript's own context: references already cited elsewhere in the draft, and the authors' own bibliography. In my rows that covers 55 repeat mentions and 57 self or same-group citations, including 36 of the 83 exact-work citations, which no per-slot retrieval rule would recover.

## Limits of this test

- Three papers; two come from groups extending their own line of work, which raises the self-citation and named-thing shares.
- The stage-B columns (`unit`, `slot`, `orig`, `ta_strict`, `cue`) were coded quickly, by one person, knowing the hypotheses.
- My slot categories are my reading of the earlier study's terms; I did not see its codebook, so some disagreement (H1, H5, H6) may be definitional.
- "Originating work" and "is the number in the source" were judged from memory, not by opening the cited papers.
