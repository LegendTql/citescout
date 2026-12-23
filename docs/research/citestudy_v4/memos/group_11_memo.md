# Group 11 memo: Task RELATED (related work)

Analyst 11, second wave. Papers (6), all read whole:

| paper | venue | R sentences | cited | works cited (with repeats) | sentences with n=1 |
|---|---|---|---|---|---|
| 2406.07215 DSig | OSDI'24 | 23 | 15 | 44 | 7 |
| 2406.16005 Atlas | OSDI'24 | 21 | 7 | 29 | 0 |
| 2405.16444 CacheBlend | EuroSys'25 | 17 | 10 | 33 | 2 |
| 2412.03131 DiffKV | SOSP'25 | 32 | 11 | 25 | 3 |
| 2309.03551 IREC | SIGCOMM'25 | 15 | 6 | 10 | 4 |
| 2402.00629 Cocco | ASPLOS'24 | 20 | 12 | 30 | 4 |
| **total** | | **128** | **61** | **171** | **20** |

DiffKV's section is "Background and Related Work" (2.1 is textbook background on
Transformers, 2.2 is related work), so it holds 13 TECH/DEF sentences the others do not.
Cocco uses author-year brackets; the others use numbers. The packs leave out some
passages ("(...)"), so "cited only in related work" counts below are upper bounds.

What the 128 sentences do and whether they carry a citation:

| role | cited | bare |
|---|---|---|
| PRIOR | 49 | 8 |
| TECH | 7 | 13 |
| VERDICT | 3 | 16 |
| OWN_CLAIM (positioning) | 0 | 14 |
| labels, roadmap, DEF, FIELD, PROBLEM, WORLD | 2 | 18 |

Reasons for the 61 citations: ORIGIN 34 (a named system or a described study at its
name), EXAMPLES 20, EVIDENCE 5, CONTRAST 1, POINTER 1. Reasons for the 67 bare sentences:
OWN 32, FORWARD 13, COVERED 11, COMMON 6, GENERIC 4, REPEAT 1, MISSING 0.

Works per cited sentence: n=1 in 20, 2 in 13, 3 in 10, 4 in 6, 5 in 5, 6 in 4, 7 in 2,
8 in 1. No bracket holds more than 6 works (4 brackets have exactly 6).

---

## 1. How a paragraph is built, and which sentences carry citations

**The basic shape** (in all 6 papers): label, then an opening sentence, then 1-4
sentences each about one work or a small group, then a verdict and/or a positioning
sentence. Citations sit only in the opening sentence and in the sentences about works.
Verdicts and positioning are bare.

**Rule 1.1: the label never carries a citation** (0 of 7 labels on their own line: Atlas
"Disaggregation.", "Paging-based far memory.", "Object-based far memory.", "Emerging
hardware."; DiffKV "PagedAttention.", "KV Cache Quantization.", "KV Cache Pruning.").
The other four papers use subsection headings or inline labels such as "Retrieval
augmented generation (RAG): RAG [46, 48, 22, 37, 23] can ..." (CacheBlend R1.1). In those
the bracket goes after the term in the body, never after the label. Even a label that is a
named technique stays bare: DiffKV R6.1 "PagedAttention." gets its citation two sentences
later, at the system's name: "vLLM [39] introduces PagedAttention" (R6.3).

**Rule 1.2: the opening sentence is cited in about half the paragraphs.** Of the 21
paragraphs about prior work, the opening sentence is cited in 12 and bare in 9.
- Cited opening (DSig, CacheBlend, DiffKV, IREC, Cocco P1): either a group bracket ("KV
  cache reuse across requests: Storing and reusing KV cache across different requests have
  been commonly studied in recent work [59, 42, 24, 41, 33]", CacheBlend R2.1), named works
  one bracket each ("XIA [15], Trotsky [16], and xBGP [11] take significant steps towards
  an extensible Internet", IREC R1.1), or a single work ("The concept of online/offline
  digital signatures ... was first introduced by Even et al. [37]", DSig R2.1; IREC R3.1
  has no topic sentence at all).
- Bare opening (Atlas in all 4 paragraphs, DSig in 3 of 5, Cocco in 2 of 4): a generic
  topic sentence ("Many runtime libraries offer new primitives for object-granularity far
  memory management ...", Atlas R3.2; "Prior work proposes schemes that rely exclusively
  on HBSSs ...", DSig R3.1; "The cost of signatures has fueled alternatives for different
  scenarios", DSig R4.1) followed **in the very next sentence** by named works, each with
  its own bracket ("For example, AIFM [57] proposed ..., FaRM [18] offered ..., and Grappa
  [47] builds ...", R3.3). In all 9 such cases the next sentence holds the citations; a
  bare topic sentence is never followed by a bare paragraph.
- Test for a tool: a generic opening sentence ("Many X ...", "Prior work proposes ...")
  that is followed by a sentence naming systems with brackets should stay bare (FORWARD).
  If no named works follow, it gets the group bracket.

**Rule 1.3: works sentences.** Each sentence about one work carries n=1 at the name or at
"X et al." (20 sentences). It carries 2 when the system has two papers ("Simba [Shao et al.
(2019), Zimmer et al. (2019)]", Cocco R1.5) or when the technique is credited with its
precursor ("Grouped-query attention (GQA) [6, 60]" = GQA + MQA, DiffKV R4.2). The
limitation usually comes in the same sentence after "but/however/yet". In 14 of 26
single-work sentences the sentence is PRIOR+VERDICT in one ("Wang et al. [90] proposed a
scheme with small signatures and microsecond performance, but it is limited to providing
low ≈50-bit security", DSig R1.3).

**Rule 1.4: verdict sentences are bare** (16 of 19). The 3 exceptions are all in one DSig
paragraph where the verdict is *argued with evidence clause by clause*: "some require MAC
vectors [24] others require MAC matrices [5]; others explicitly prefer or mandate
signatures over MACs for critical messages [4, 3, 26]" (R4.4); also R4.5 and R4.6. There
each sub-claim gets its own bracket right after the clause. A verdict that says
"these/they/their" ("These works focus on layer-level optimization, missing the graph
information at a higher level", Cocco R1.3) is always bare.

**Rule 1.5: where the bracket goes.** For a named work, right after the name (all 34
ORIGIN cases). For a group, right after the group phrase when it is the subject: "Several
recent works [76, 71, 42, 11, 47, 23] have explored ..." (DiffKV R8.2), "Most of these
works [59, 42, 41, 33] focus on ...", "Another line of work [58, 43, 19] focus on ...",
"some previous works [Tarnawski ...] tackle ..." (9 cases). At the sentence end when the
group comes at the end ("... commonly studied in recent work [...]") or when the bracket
supports the whole claim (DSig R2.2, Atlas R2.3, IREC R2.1, DiffKV R5.3; 7 cases).

## 2. Topic sentence for a category: how many works, which ones, one bracket or several

**Count.** Group brackets for an undivided category hold 2-6 works: DSig R1.1 4, R2.2 6,
R5.4 3; CacheBlend R2.1 5, R2.2 4, R3.1 4, R4.1 6, R4.2 2, R4.4 3; DiffKV R6.2 2, R7.2 4,
R8.2 6, R8.7 2; Cocco R2.6 3. Median 4, max 6, never more than 6 in one bracket.

**Which works (rule 2.1): the topic bracket is a superset of the works the paragraph then
describes, plus 0-3 works cited only there.**
- CacheBlend R2.1 [59, 42, 24, 41, 33] = R2.2 [59, 42, 41, 33] + R2.3 [24]: exactly the
  described works, no extras.
- CacheBlend R4.1 [58, 31, 32, 43, 19, 55] = R4.2 [31, 32] + R4.4 [58, 43, 19] + [55]
  (cited nowhere else).
- CacheBlend R3.1 [57, 36, 11, 60]: [57, 36] described next (R3.2), [11, 60] not.
- DSig R1.1 [63, 90, 72, 60]: 3 described next (R1.2-R1.4), [60] only here.
- DiffKV R8.2 [76, 71, 42, 11, 47, 23]: 3 described next (H2O, SnapKV, PyramidKV), 3 not.
- So in 5 of 5 cases where a cited topic sentence is followed by work sentences, every
  later-described work is in the topic bracket, and 0-3 extras ride along.

**Rule 2.2: the described works are cited again at their names in the next sentences,
even one sentence after the topic bracket** (CacheBlend R2.2, R2.3, R3.2; DiffKV R8.5,
R8.6; DSig R1.2-R1.4: 8 sentences). Being in the topic bracket does not count as "cited
before" for a name.

**Rule 2.3: one bracket per sub-category when the sentence lists sub-categories.** "Existing
systems have demonstrated the viability of disaggregated storage [38, 33], accelerators
[50, 75, 63], network [60], and memory [59, 25]" (Atlas R1.4); "including but not limited
to bypassing the block layer [9, 55], prefetching more accurately [45], and reducing
interference [68]" (Atlas R2.4); "output-stationary in ShiDianNao [...] and Envision [...],
weight-stationary in NeuFlow [...] and Nvdla [...], ..." (Cocco R1.1, one bracket per named
accelerator); DSig R4.4-R4.6 (one per clause). 6 sentences in 3 papers, 1-3 works per
item, up to 8 per sentence. A single bracket covering several listed approaches appears
once: "via brute-force, feedback-based, and constraint optimization approaches [Parashar
et al. (2019), Kao and Krishna (2020), Huang et al. (2021)]" (Cocco R1.2). Even there the
3 works map one-to-one, in order, to the 3 approaches.

**Rule 2.4: a concept term gets representatives or overviews, not necessarily its
origin.** "RAG [46, 48, 22, 37, 23]" is 2 method papers + 3 survey entries (two are the same
survey), and the paper that introduced RAG is not cited (CacheBlend R1.1). "Quantization
[50, 18, 25, 32]" is a white paper (overview) + 3 works (DiffKV R7.2). By contrast,
named architectures and techniques get their origin: "Transformer architecture [69]"
(DiffKV R2.1), "first introduced by Even et al. [37]" (DSig R2.1), "Merkle inclusion
proofs [68]" (DSig R3.3).

## 3. A sentence about one work; follow-ups

**Rule 3.1: one citation at the name; follow-up sentences about the same work in the same
paragraph are not cited again** (11 COVERED sentences in 5 papers). Examples: "XIA proposes
an expressive Internet architecture ..." (IREC R1.2, after R1.1 cited it); "By managing
the KV cache at the granularity of pages, vLLM reduces memory waste ..." (DiffKV R6.4);
"This idea provides only a limited form of transferability ..." (DSig R5.3); "In
particular, in xBGP each AS decides its routing policy ..." (IREC R1.6); "These methods
use attention scores to assess token importance ..." (DiffKV R8.3). Also bare: formula and
mechanism sentences continuing a cited technique (DiffKV R7.3-R7.5 after "Quantization
[...]").

One inconsistency: IREC R1.3 "Trotsky enables ... and xBGP [11] enables BGP to extend ..."
re-cites xBGP but not Trotsky, though both were cited one sentence earlier. Authors are
not perfectly consistent. The majority rule is: no re-citation for the subject of a
continuing description.

**Rule 3.2: re-citation happens when the name returns as a new subject in a new paragraph
or sentence group**, even when the same work was cited moments before: "TESLA [79] assumes
clock synchrony ..." (DSig R5.2) opens a new paragraph right after R4.6 cited [79].

**Rule 3.3: related work is a fresh section; every named work is cited at its name there,
however often it was cited before.** AIFM [57] (cited about 15 times earlier in Atlas), W-OTS+ [46]
(DSig: intro, background, design), vLLM [39] (DiffKV), PromptCache [24] (CacheBlend),
Irregular-NN (Cocco). 0 named prior works in my 6 related-work sections appear without a
bracket at their first mention in the section.

## 4. Positioning sentences ("Unlike these, we ...")

**Rule 4.1: positioning and novelty sentences are bare: 14 of 14 OWN_CLAIM.** Examples:
"No prior work addresses hybrid signatures in data centers with microsecond-scale
performance" (DSig R2.4); "The design of Atlas is orthogonal to the underlying paging
systems ..." (Atlas R2.5); "CacheBlend is complementary to these general-purpose LLM
serving systems ..." (CacheBlend R3.3); "These methods have two fundamental differences
with IREC: ..." (IREC R3.3); "These works principally focus on the layer-level
information, while in comparison, Cocco exploits graph-level features ..." (Cocco R4.6).
The 16 bare verdicts follow the same logic.

**Rule 4.2: the only cited positioning sentence brings in a new work in a subordinate
clause:** "While there are emerging research trying to reuse high-speed NVME SSD for KV
caches [21], CacheBlend is unique in pipelining ..." (CacheBlend R2.6, 1 work, cited
nowhere else). So a positioning sentence is cited only for an outside work it names or
describes for the first time, never for the back-reference "these/they".

Where positioning sits: at the end of the paragraph (Atlas 4 of 4, CacheBlend 4 of 4,
IREC 1 of 3, DSig 1 of 5); as a separate paragraph (Cocco R3.1-R3.2); or missing (DSig
P1, P3, P5 and DiffKV 2.2 end on a verdict or a description).

## 5. How much related work repeats the introduction

Distinct works cited in the related-work sentences, how many of them the introduction
also cites, and how many are cited nowhere else in the pack:

| paper | distinct works in related | also in intro | only in related work |
|---|---|---|---|
| DSig | 31 | 4 | 21 |
| Atlas | 29 | 7 | 21 |
| CacheBlend | 21 | 10 | 10 |
| DiffKV | 20 | 9 | 9 |
| IREC | 9 | 1 | 5 |
| Cocco | 30 | 9 | 12 |
| **total** | **140** | **40 (29%)** | **78 (56%)** |

At sentence level, of the 61 cited sentences, all works are also in the intro in 11, some
in 21, and none in 29.

**Rule 5.1: related work mostly cites works the intro does not.** 29% overlap, and about half
of all related-work works appear only there. Systems papers often keep the intro light and
put the breadth in related work. The two LLM-serving papers (CacheBlend, DiffKV), whose
intros already list the competing works, overlap most (10 of 21, 9 of 20).

**Rule 5.2: the intro defers groups to related work.** DSig's intro says "practical work has
focused only on improving throughput for low-compute devices ... (§9)" with no citation.
The 6 works appear only in R2.2. A tool that fills the intro sentence with those works
would differ from the authors, but not harmfully.

**Rule 5.3: the same category gets a different set in intro and related work.** DiffKV
pruning: intro [76, 71, 11, 23, 42], related [76, 71, 42, 11, 47, 23] (5 of 6 shared).
DiffKV quantization: intro [44, 2, 32], related [50, 18, 25, 32] (1 shared). Cocco's intro
groups DSE works [Kao 2022b, Kwon 2019, Weng 2020, Xiao 2021, Chen 2020]. Related work
splits them by taxonomy and cites each at its author name (R4.2 Chen; R4.5 Xiao, Kwon,
Kao + Feng 2021 new; Weng dropped). DiffKV R5.3 repeats the intro's KV-cache-bottleneck
claim with 2 of the intro's 4 works.

**Rule 5.4: background-like content inside related work is cited sparsely.** In DiffKV 2.1
only 2 of 13 TECH/DEF sentences are cited, and both at the origin of a named architecture
or technique (Transformer, GQA). Multi-head attention, the KV cache and the prefill/decode
phases are explained bare.

**Recency.** Single works flagged "Recently"/"A recent work" are the newest closest works
(DSig R2.3 Esiner 2022; Cocco R2.4 DNNFuser 2022). "Several recent works" (DiffKV R8.2) =
2023-2024 works. Classic problem formulations get the classic papers (IREC R2.1: 1980,
1984, 1989; DSig R2.1: 1989).

**WORLD claim in related work.** "Google and Meta have reported their successful
deployment of such systems in their datacenters [36, 71]" (Atlas R2.3) cites the
deployers' own papers, 2 works.

---

## Rules I am most confident of (for the engine)

1. Positioning / novelty / "complementary/orthogonal" sentences in related work are bare
   (14 of 14 OWN_CLAIM; 6 of 6 papers).
2. Every named prior work is cited at its name at its first mention in related work, even
   when cited many times before (34 ORIGIN sentences, 0 named works left bare at first
   mention in the section; 6 of 6 papers).
3. Follow-up sentences continuing the description of an already-cited work ("X proposes
   ...", "These methods ...", "This idea ...") are bare (11 COVERED in 5 papers; 1
   counterexample, IREC R1.3).
4. Verdict sentences are bare unless they argue with evidence clause by clause (16 of 19
   bare; the 3 cited are one DSig paragraph).
5. A cited topic sentence's bracket = the works the paragraph then describes + 0-3 extras.
   The described works are cited again at their names in the next sentence (5 of 5 cases;
   2-6 works per bracket, never over 6).
6. A sentence listing sub-categories gets one bracket per item, 1-3 works each (6 sentences
   in 3 papers).
7. Labels (even "PagedAttention.") are bare; a bare generic topic sentence is always
   followed by a sentence with named, cited works (7 of 7 labels; 9 of 9 bare openers).

---

## Part C: comparison with the tool's current rules (revision 1)

### Rules my papers contradict, or cases the rules miss

- **"A general sentence whose instances or evidence the next one to three sentences give"
  stays bare (Step 2), and "within a paragraph a work is cited once".** In related work,
  authors often cite the general opening sentence *and* then cite the same works again at
  their names in the next sentences. Evidence: 5 cited openers followed by work sentences
  (CacheBlend R2.1, R3.1, R4.1; DSig R1.1; DiffKV R8.2), with 8 follow-up sentences
  re-citing works from the opener (CacheBlend R2.2, R2.3, R3.2; DiffKV R8.5, R8.6; DSig
  R1.2-R1.4). Against that, 9 bare openers (Atlas 4, DSig 3, Cocco 2) behave as the rule
  says. What separates them in my papers: the opener is **bare** when the next sentence
  names *all* its instances ("For example, AIFM [57] ..., FaRM [18] ..., and Grappa [47]
  ...", Atlas R3.3) or when it is a mechanism/purpose statement ("A practical way to
  deliver far memory is to leverage the paging system", Atlas R2.2). It is **cited** when
  its subject is a group noun ("recent work", "Several recent works", "Numerous ... systems
  have been developed", "Context compression techniques") and the paragraph then describes
  only some of the group (2 of 4, 3 of 4, 3 of 6, 5 of 6). Proposed rule for related work:
  a group-noun opener gets a prior_work/category slot whose works are the works the
  paragraph names next plus 0-3 more; the named follow-ups keep their own "name" slots.
  Confidence: medium-high (5 of 5 cases in 3 papers follow the superset pattern; the
  bare/cited split is clean in my 21 paragraphs, but it rests on the reading of "group
  noun" vs "mechanism statement").

- **"A phrase pointing back to works named earlier ... gets no slot" (Step 2).** Missed
  case: a back-pointing phrase that picks a *subset* is cited with that subset. "Most of
  these works [59, 42, 41, 33] focus on prefix-only caching" (CacheBlend R2.2, 4 of the
  previous bracket's 5) and "Some of these techniques [31, 32] shorten the prompt length"
  (R4.2, 2 of 6); likewise "Another line of work [58, 43, 19]" (R4.4, all from the opener's
  bracket). The reader cannot tell which of the earlier works are meant, so the subset is
  named by citation. Confidence: low-medium (3 sentences, all in 1 paper; the other 5
  papers use names instead of subset phrases).

- **"A trend or adoption sentence ... cites instances of X as a category".** In related
  work a trend/emergence opener is left bare when the next sentences give the concept
  citation and the instances: "Resource disaggregation has become a trending architecture
  for datacenters to improve resource utilization." (Atlas R1.2, bare; R1.3 cites [22, 28]
  for the idea, R1.4 lists instances per sub-category) and "Emerging hardware technologies
  unlock new opportunities for efficient far memory." (Atlas R4.2, bare; R4.3-R4.4 name
  Clio, StRoM, RMC, CXL, PBerry). The rules have no precedence between the trend rule and
  the FORWARD rule; my papers say FORWARD wins when the next 1-2 sentences carry the
  instances. Confidence: medium (2 cases in 1 paper, consistent with 9 of 9 bare openers).

- **"A 'Name:' label counts as a mention" / "This includes names in ... a label".** A
  paragraph heading that is a technique name stays bare, and the citation goes to the
  sentence that names the system introducing it: "PagedAttention." (DiffKV R6.1) then
  "vLLM [39] introduces PagedAttention, ..." (R6.3, cited at "vLLM", not at the technique).
  This is a heading (bold run-in label), not a "Name: description" label, so the rule may
  only need to separate the two: a run-in heading followed within 2 sentences by a cited
  mention is bare. Confidence: low (1 case), but a tool citing the heading would put a
  bracket where no author does (0 of 7 headings cited in my papers).

- **"A name ... a named technique: 1 (the work that introduced it)".** Authors give 2-5 in
  four kinds of case: a technique with its precursor ("Grouped-query attention (GQA) [6,
  60]" = GQA + MQA, DiffKV R4.2); a system with two papers ("Simba [Shao et al. (2019),
  Zimmer et al. (2019)]", Cocco R1.5); a technology standard with the systems built on it
  ("CXL [24, 16, 77, 40, 39]" = spec + 4 CXL systems, Atlas R4.4); a concept credited to its
  two founding position papers (disaggregation [22, 28], Atlas R1.3). Confidence: medium
  that this happens (4 cases, 3 papers). Low impact: writing 1 (the origin) is still right,
  only incomplete.

- **"For a broad concept a textbook, survey or well-known system may stand" (implies 1
  work).** When a broad concept term is the subject of a related-work paragraph opener, it
  gets a category-sized bracket of representatives *and* surveys, and the origin may be
  missing: "RAG [46, 48, 22, 37, 23]" (2 methods + 3 survey entries, no Lewis et al.;
  CacheBlend R1.1), "Quantization [50, 18, 25, 32]" (overview white paper + 3 works; DiffKV
  R7.2). Treat a broad concept opening a related-work paragraph as a category (4-5 works,
  one overview allowed), not as a 1-work technique. Confidence: medium (2 of 2 such
  openers).

- **"A technique gets its citation where the paragraph first names it" / "cited again at its
  first appearance in each section".** In a background part, standard concepts named for
  the first time in the paragraph stay bare when a foundational work was cited earlier in
  the subsection or in the intro: "Transformer models employ multi-head attention (MHA)
  ..." (DiffKV R4.1, bare; Transformer [69] cited two paragraphs earlier); "KV cache is
  introduced to store the keys and values of all previous tokens" (R5.2, bare; intro
  credited it to [39]). Only 2 of 13 TECH/DEF sentences in DiffKV 2.1 are cited (Transformer,
  GQA). Confidence: low-medium (1 paper). It suggests the "first naming in the paragraph"
  rule over-cites textbook concepts in background sections.

- **Intro "prior_work" phrase that points to related work.** DSig's intro: "Hybrid signatures
  have been studied extensively in theory, but practical work has focused only on improving
  throughput for low-compute devices ..., or on tiny messages (§9)." No citation. The 6
  works come only in related work (R2.2). The rule would fill the intro phrase with "the
  works the paper ... cites elsewhere on that topic". A phrase that ends with a pointer to
  the related-work section ("(§9)", "(see Section 9)") is one the author deliberately
  leaves bare. Confidence: low (1 case); harmless either way under the credit semantics.

- **Verdict sentences argued with evidence.** "Its verdicts on prior work it has just
  described or cited" get no citation, but a verdict built from clauses that each state what
  specific protocols do is cited clause by clause: "some require MAC vectors [24] others
  require MAC matrices [5]; others explicitly prefer or mandate signatures over MACs for
  critical messages [4, 3, 26]" (DSig R4.4; also R4.5 [6 + 1 works], R4.6 [3 + 2]). Step 1
  already allows a "claim" slot per outside clause inside such a sentence. Test case: the
  tool must not drop these as verdicts. Confidence: medium (3 sentences, 1 paper).

### Rules my papers confirm

- No citation for positioning, novelty or "complementary/orthogonal to" sentences: 14 of 14
  OWN_CLAIM bare, in 6 of 6 papers (e.g. DSig R2.4 "No prior work addresses ...", Atlas
  R2.5, CacheBlend R3.3, IREC R3.3).
- No citation for verdicts on works just described: 16 of 19 bare. The 3 exceptions are
  clause-level claims (see above).
- A verdict or positioning sentence whose subject brings in work not yet named gets one slot
  on that phrase: "some previous works [Tarnawski ..., Addanki ..., Gao ...] tackle ...
  without discussing ..." (Cocco R2.6); "While there are emerging research ... [21],
  CacheBlend is unique ..." (CacheBlend R2.6); "Context compression techniques [6 works]
  can be complementary to CacheBlend" (R4.1).
- A sentence that goes on describing a work named earlier in the paragraph is bare: 11
  COVERED in 5 papers, 1 counterexample (IREC R1.3 re-cites xBGP but not Trotsky).
- A name is cited where the reader meets it in each section: in related work every named
  prior work is cited at its first mention there (34 ORIGIN sentences, 0 exceptions),
  including works cited many times before (AIFM, W-OTS+, vLLM, PromptCache, Irregular-NN).
  A work is also re-cited when it opens a new paragraph as the subject (TESLA, DSig R5.2,
  one sentence after R4.6 cited it).
- Topic labels are bare (7 of 7 run-in labels).
- One slot per item in a list of sub-categories or approaches: 6 sentences in 3 papers
  (Atlas R1.4 four brackets of 2/3/1/2; Atlas R2.4; Cocco R1.1 six named accelerators; DSig
  R4.4-R4.6). Even the single-bracket case (Cocco R1.2) maps its 3 works one-to-one onto the 3
  listed approaches.
- Category size: group brackets hold 2-6 works (median 4, never 7). "Up to 7 in related
  work" is a safe cap; 4-6 is what authors actually write.
- "prior_work" works = the works the paper names on that topic. In related work, more
  precisely: the works the *same paragraph* names next (5 of 5 cited openers are supersets
  of the paragraph's named works). The paper's wider pool helps less there: of 140
  distinct related-work works, only 40 (29%) are also in the intro and 78 (56%) are cited
  nowhere else in the pack.
- A claim gets 1-3 works stating it: DiffKV R5.3 (2, repeating 2 of the intro's 4 for the
  same claim); Atlas R2.3 deployment fact cited to the deployers' own papers (2).
- "Unlike/in comparison" objects in the paper's own claim are bare: Cocco R4.6 "These
  works ..., while in comparison, Cocco exploits graph-level features ...".
