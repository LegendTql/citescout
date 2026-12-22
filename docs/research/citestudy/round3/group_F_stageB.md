# Group F, stage B: the earlier study's claims tested on my rows

Data: my 192 usable rows (196 minus 4 equation-label rows) from PANE (VLDB 2021, 66 usable), Delos (OSDI 2020, 70) and log-structured memory (FAST 2014, 56). The frozen labels and memo were not edited. Where my scheme did not answer a hypothesis directly I added temporary columns by re-reading rows; they are in `/tmp/claude-1005/s/322010718025/scratchpad/r3_F/stageB_tempcols.json`, computed by `/tmp/claude-1005/s/322010718025/scratchpad/r3_F/stageb.py`.

Temporary columns:
- `unit`: the smallest span of the sentence that by itself tells you what to cite (name / phrase / clause / sentence).
- `slot`: my `named_concept` rows split into named standard algorithm (16), coined term (5) and unnamed technique (18).
- `originating`: for each `named_system` row, whether the cited item is the work that introduced the thing, its home page, or neither.

All figures are from three papers and one annotator; several subgroups have n < 20.

## H1. Unit is almost never the whole sentence (1%); word 23%, phrase 53%, clause 23%

**Verdict: partly supported.**

**Evidence.** Name 87/192 (45%), phrase 52/192 (27%), clause 39/192 (20%), whole sentence 14/192 (7%).
- Whole-sentence example: "Efficiency has been a controversial topic in logstructured file systems 【[34,】35]."
- Another: "Cora, Citeseer, Pubmed and Flickr are benchmark datasets used in prior work [15,…]" (6 rows).

**Comment.** The whole sentence is rare but seven times more common than claimed, and a single name is the largest unit in my papers, not the phrase. The claim also leaves "attaches to" undefined. In "…in research [7-9, 16, 37] and industry 【[1,】3,23,47]" the mark sits after one word, but that word says nothing about what to cite; the clause does. Measured by position, almost every row is "a word"; measured by meaning, 28% need a clause or more.

## H2. 30% attach to a named thing; 88% of those admit no substitute; 78% cite the introducing work

**Verdict: partly supported.**

**Evidence.**
- Share: 81/192 (42%) are proper-named systems, methods, datasets or benchmarks; 97/192 (51%) if named standard algorithms (SGD, EM, RWR, GCN) are counted.
- No substitute: 71/81 (88%), matching the claim. For the 16 named standard algorithms it is only 6/16.
- Introducing work: 59/81 (73%) cite the paper that introduced the thing; 14/81 cite its home page; 8/81 cite something else.
- Counter-examples: "MultiPaxos 【[45]】" → *Paxos Made Moderately Complex* (a tutorial); "Kafka 【[23]】" → a bulletin article; "ZippyDB 【[5]】" → the Akkio paper.

**Comment.** The share is well above 30% in these system-building papers, so name resolution matters more than the claim implies. "Named thing" hides two populations: proper-named artifacts (88% exact) and named generic algorithms, which are cited to any textbook or overview ("SGD 【[2]】" → Bottou's overview, not Robbins–Monro).

## H3. 26% of named-thing citations and 16% of all citations point to a non-paper

**Verdict: partly supported (direction right, size about half).**

**Evidence.** 16/192 (8%) overall; 14/81 (17%) of named things. By paper: 1/66, 7/70, 8/56. These 16 rows are only 7 distinct references of 123 (memcached, Redis and LogDevice are each cited 3–4 times).

**Comment.** The rate is a property of the subfield, not a constant: about 1.5% in the algorithmic paper and 14% in the storage paper. Counting theses, reports and books as well gives 36/192 (19%); the claim's definition needs stating.

## H4. Topic / body-of-work citations (23%) almost never need one specific paper (3%)

**Verdict: supported.**

**Evidence.** 36/192 (19%) attach to a described class; 0/36 require one specific paper (34 open, 2 a closed set of two). Adding the 12 "used in prior work" rows: 0/48.

**Comment.** "Several representative papers would do" is too loose in two ways.
- The class is often defined by a property that title and abstract do not show: 13/36 class rows and 12/12 precedent rows need the body ("Prior work composes a logical shared log directly from storage servers 【[7,】9,16,47]").
- Some classes are closed: "multiplexing homogenous streams over a single shared log 【[8,】48]" has essentially two members.

## H5. Unnamed technique (19%): few specific alternatives 80%, any paper 5%, only one 15%

**Verdict: supported for the split, not for the share.**

**Evidence.** 18/192 (9%) attach to an unnamed technique; few alternatives 15/18 (83%), only one 3/18 (17%), any paper 0/18. Example: "sharded acceptors [7,【16]】" → CORFU or Scalog.

**Comment.** Three of the 15 "few alternatives" rows are textbooks or surveys ("block matrix multiplication 【[11]】" → *Matrix computations*), where any standard text would do; that is nearer "any" than "a few specific". The technique/named-thing boundary is unstable: moving the 16 named standard algorithms here would nearly double the share.

## H6. Qualitative claims (18%): title+abstract enough in 19%; numbers (3%): 15%; a third of number citations are non-papers

**Verdict: partly supported.**

**Evidence.**
- Qualitative claims: 10/192 (5%); title+abstract enough in 3/10.
- Numbers or specific facts: 9/192 (5%); title+abstract enough in 1/9 ("1.5-5x as much space … [39,【23]】", where the Hertz–Berger abstract gives the figure).
- Non-papers among number rows: 0/9 web or software; 1/9 is a thesis.

**Comment.** The core point holds: claims and numbers need the body. The 18% share appears in my data only if statements about what a class of prior work does are counted as claims (34/192 = 18%), and then title+abstract is enough in 14/34 (41%). So the share and the 19% both depend on where the claim/topic line is drawn. The non-paper third is not reproduced.

## H7. Role predicts substitutability better than topic; exact work needed in 52–76% for use/baseline/origin/contrast, 16–29% for example/support

**Verdict: partly supported.**

**Evidence (rows needing the exact work).**

| Role | Exact / N |
|---|---|
| baseline | 16/16 (100%) |
| contrast | 13/26 (50%) |
| credit origin | 12/26 (46%) |
| build on | 6/16 (38%) |
| example | 14/43 (33%) |
| support a claim | 0/14 (0%) |

Predicting exact-versus-not by majority rule: role 72% correct, paper (my only proxy for topic) 57%, anchor type 88%, no predictor 53%.

**Comment.** Role does beat topic, but most of its power is anchor type in disguise. "Example" splits into 14/18 exact when the example is a named system and 0/25 when it is a member of a described class. "Build on" is below the claimed range because half of it is generic techniques cited to textbooks.

## H8. Only 37% of spots need one exact work; recall against the authors' list understates quality

**Verdict: partly supported.**

**Evidence.** 91/192 rows (47%) need one exact work; counted per distinct bracket group it is 91/152 (60%). The pooled figure is bimodal: 84/120 (70%) for named anchors, 7/72 (10%) for the rest (all seven are pointers to the authors' own documents).

**Comment.** The conclusion about recall holds for the 44 open-set rows. The headline number is lower than mine and should not be read as "matching can be loose": for the majority type it cannot. Row-level counting also understates exactness, because lists contribute many rows per spot.

## H9. Lexical cues predict the kind of citation

**Verdict: partly supported; two cues fail, two cannot be tested.**

**Evidence.**
- "such as / e.g. / including + Name": 28/38 (74%) cite the introducing work or home page. For proper-named systems it is 27/30 (90%), the same as the base rate for all named systems (73/81, 90%), so the cue adds nothing beyond the name. Failures: "techniques such as SGD 【[2]】"; "languages such as Java and LISP 【[24,】37]", where the citation belongs to "copying garbage collectors", not to Java.
- Bare "e.g., [list]": 8/8 are open samples.
- "Surname et al.": 0 rows; cannot test. These papers cite by system name.
- "we use / employ / adopt": exact work in 3/9, all three named artifacts ("YCSB 【[15]】 was used"). The other six are techniques with several acceptable sources ("we adopt block matrix multiplication 【[11]】").
- "prior work + list": 13/13 open, but 13/13 need a specific property checked in the body, so "any on-topic papers" is wrong.
- Number or unit: exact source in 2/9 (an own measurement and "[31]'s Figure 5-6"). The rest are ranges pooled from two or three sources ("hundreds of microseconds, or even milliseconds 【[8,】13,36]").
- "known as / called": 1 row, a counter-example ("a key-value service called ZippyDB 【[5]】" → a proxy paper). Coined terms without the cue: 4/5 cite the coiner.

**Comment.** The cues that work are the ones that restate anchor type. The verb cue and the number cue would produce wrong rules.

## H10. 45% A-venue; median age 6 years, 23% ≤ 2 years, 11% > 20 years; 72% in a group of adjacent markers

**Verdict: partly supported.**

**Evidence.**
- A-ranked: 108/192 rows (56%); 67/123 distinct references (54%).
- Age (185 rows with a year): median 5; ≤ 2 years 55/185 (30%); > 20 years 23/185 (12%). Per-paper medians 3, 6 and 8 years; > 20 years 5%, 11%, 23%.
- Grouping: 73/192 (38%) share a bracket with another reference; 136/192 (71%) sit in a sentence with at least one other cited reference.

**Comment.** Age agrees; rank is higher here; the grouping figure is reproduced only under the looser "same sentence" reading. Grouping is driven by anchor type: 33/36 class rows and 12/12 precedent rows are in multi-reference brackets, against 4/81 named systems.

## H11. Design: split into slots, type each slot, apply a per-type rule, allow a non-paper or no-paper outcome

**Verdict: supported in outline; three parts need changing.**

**Evidence.** Slotting is needed: 32 of my 109 sentences hold two or more bracket groups, one holds ten, and anchor type predicts exactness at 88%. A non-paper outcome is needed (16 rows).

**Comment.**
- "Preferring the originating work" is wrong for 22/81 named systems (14 home pages, 8 later versions, tutorials or proxies). The target should be the source the community conventionally cites for that name.
- The type list is unbalanced for my data: "term" is 5 rows and "number" 9, while two types are missing — experimental precedent (12 rows, best searched in the baselines' experiment sections) and pointers to the authors' own documents (8 rows).
- It has no author-side channel (see (c)).

## Closing questions

**(a) What the earlier study misses.** It says nothing about where the answer comes from on the author's side. In my rows 69/192 (36%) re-cite a reference already used elsewhere in the same paper, 34/192 (18%) are the authors' own or same-organisation work, 5 can be settled only by the authors (own report or thesis, which SVD routine the code calls), and dataset and metric precedents are drawn from the paper's own baselines (5 of 6 and 2 of 3). It also misses version picks and proxy citations, the make-up of lists (canonical members, then recent, then own), and how many references each type needs (1 for 77/79 named-system groups, 2–7 for classes).

**(b) Most misleading claim if taken literally.** H9's verb and number cues: "we use" led to an exact work in 3/9 rows and a number to an exact source in 2/9. A close second is H8's pooled 37%, which hides that named anchors need the exact work in 70% of rows and everything else in 10%.

**(c) One change to H11.** Add a step before any typed retrieval that resolves each slot against the draft's existing bibliography and the authors' own publications, with "only the author can answer" as an explicit outcome. That channel covers over a third of my rows, and external search cannot settle the 5 author-only rows at all.
