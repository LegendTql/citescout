# Group D memo: what makes a reference the right one for a spot

## Coverage (read this first)

My input had 209 rows from three papers. I labelled the 139 rows from SIGMA (HPCA 2020, 70 rows) and Arrakis (OSDI 2014, 69 rows). **The 70 rows from the third paper (CCS 2020) are not labelled**: my labelling of that batch was interrupted and I did not redo it. Those rows carry `not_labelled: true` in the label file and nothing below draws on them. None of the 139 labelled rows was unusable. Five SIGMA rows are a second extraction of citations already in the sample (merged sentences); they are labelled, carry `duplicate_of`, and are excluded from counts. All counts below are over **N = 134** distinct citations (65 SIGMA, 69 Arrakis), computed by script from the label file.

## a. Scheme

| Dimension | Categories (definition) | Counts |
|---|---|---|
| `anchor`: what the marker is attached to | `name`: proper name of the cited system, product, standard, or its authors. `concept`: a technique or category term the work instantiates, not its own name. `claim`: a proposition the citation vouches for. `group`: a collective ("a suite of accelerators", "researchers have…") | name 74, concept 29, claim 16, group 15 |
| `function`: why it is cited | `landscape`: enumerates existing work or technology to set the scene. `evidence`: source of a fact, number or finding. `contrast`: describes one prior work to delimit it from this paper. `use`: the authors used it (tool, codebase, hardware, workload, adopted method). `identify`: pointer for a mentioned thing, neither used nor critiqued. `credit`: own design borrows from, resembles, or was inspired by it. `baseline`: compared against quantitatively | landscape 34, evidence 23, contrast 23, use 19, identify 17, credit 13, baseline 5 |
| `cited_kind` | peer-reviewed `paper`; `preprint`; `standard` (spec); `vendor_doc` (datasheet, product brief, whitepaper, product page); `software` (project site, man page, kernel doc); `web_other` (blog) | paper 85, vendor_doc 23, software 10, preprint 10, standard 5, web_other 1 |
| `substitutability` | `none`: sentence is about this work. `same_entity_other_doc`: entity fixed, another document for it would do. `few`: a small set of alternatives. `many`: any of a large class | none 51, few 39, same-entity 24, many 20 |
| `confirm_by`: least reading needed to accept the candidate | `title` (bibliographic entry), `abstract`, `body` (full text), `nonpaper_content` (web page, datasheet) | title 76, body 26, abstract 24, non-paper content 8 |
| `fit` | `direct`: the work's central subject is what the sentence talks about. `oblique`: used for something peripheral to it, or a sibling of the canonical source | direct 125, oblique 9 |
| flags | `specific_fact` (sentence attributes a number or behaviour to the source); `self_cite`; `group_size` (references in the same bracket cluster, computed) | fact 22; self 8; size 1: 98, 2: 16, 3: 7, 4: 8, 5: 5 |

## b. Rules I infer

**R1. If the sentence names the thing, the name decides the reference.** 74 of 134 anchors are names; for 71 of those the reference is either irreplaceable (50) or replaceable only by another document about the same entity (21). Examples: "Hypar 【[41]】 addresses the scaling problem in training" → *Hypar: Towards hybrid parallelism for deep learning accelerator array*; "Similarly, IX 【[12]】 implements a custom, per-application network stack" → *IX: A protected dataplane operating system…*. In the two related-work sections all 24 sampled anchors are names, and 21 are `contrast`. Exceptions: three name anchors are exemplars ("Designs like EIE 【[19]】", "such as Tangram 【[16]】 and Simba") where the name was itself a choice.

**R2. A named entity may have several documents, and the choice follows the facet being discussed.** 24 rows are `same_entity_other_doc`. Arrakis cites Exokernel through "Exokernel 【[25]】" → *Fast and flexible application-level networking on Exokernel systems*, not the SOSP'95 paper, and Nemesis through a protocol-implementation paper, because the discussion is about I/O. SIGMA cites the TPU both as a product page ("the cloud TPU 【[4]】" → *Cloud tpu*) and as the ISCA paper, sometimes together ("similar to the TPU [4], 【[23]】").

**R3. The function at a spot determines the kind of source.** `use` citations (19) point to what was actually used: 8 software artefacts, 3 vendor documents, 1 standard, 5 preprints, and only 2 peer-reviewed papers ("the lwIP network stack 【[42]】" → *lwIP*; "a physical function driver for the Intel 82599 10G Ethernet Adapter 【[31]】" → *Intel 82599 10 GbE Controller Datasheet*). `contrast` is always a paper (23/23). `evidence` (23) is mixed: 8 papers, 5 preprints, 10 non-papers; product facts need the product's own document ("report hardware access latencies as low as 15 µs 【[24]】" → *ioDrive2 … Product Datasheet*). Overall 39 of 134 citations (29%) are to things that are not papers; 29 of those are in Arrakis.

**R4. How many references: one, unless the sentence makes a collective claim.** 98 of 134 sampled citations stand alone, and `use`, `contrast` and `baseline` are never clustered (47/47). All 15 `group` anchors are `landscape`, and 14 of them sit in clusters of 3–5. In intros, 22 of 30 citations are `landscape`. The pattern for lists is one exemplar per enumerated item ("eliminating redundant copies in the kernel 【[45]】, reducing the overhead for large numbers of connections [27], protocol specialization [44] …"), and several for a bare plural ("a suite of custom accelerators have been proposed [3], 【[10]】, [21], [27], [33]"). I saw no cluster above five. Exception: one collective claim has a single reference ("researchers have investigated ways to eliminate this copy … 【[45]】").

**R5. Where alternatives exist, selection favours recent, top-venue, and own work, not the conceptual origin.** Of 95 papers and preprints, 74 are rank A. Median age is 2 years in both papers; 66 of 127 dated citations are to works at most 2 years old. 13 of the 20 `many` rows are landscape exemplars. 8 citations are self-citations, 5 of them where alternatives existed ("trees [11], 【[27]】" → the authors' *MAERI*). Arrakis is the exception on age: 15 references are 10+ years old, because its argument is historical ("an idea which was implemented twenty years ago with U-Net 【[54]】").

**R6. A minority of citations are loose.** 9 of 134 are `oblique`, all on `concept` or `claim` anchors and none on names: "via the Im2Col operation 【[18]】" → *Caffe con troll: Shallow ideas to speed up deep learning* (not im2col's origin); "we adopt a Benes network 【[7]】" → *On-line algorithms for path selection in a nonblocking network*; "metadata updates, in many cases via a journal 【[53]】" → *Aerie*. These would not be recovered by matching sentence to title or abstract, and a tool should not treat them as gold-standard targets.

**R7. References are reused in different roles.** 29 of 92 distinct references appear at more than one sampled spot, 22 of them with different functions. Eyeriss appears at six spots (exemplar accelerator, origin of a term, exemplar of buses, user of run-length compression, related work). The reference list is a small working set that the authors draw on repeatedly, not a fresh search per sentence.

## c. What must be read to confirm a candidate

- **Title or bibliographic entry is enough: 76 (57%).** Almost entirely name anchors (65 of 74).
- **Abstract needed: 24 (18%).** Typical for `concept` anchors in landscape lists ("system call batching 【[49]】" → *Netmap*, whose abstract says system-call overheads are "amortized over large batches") and for aliases.
- **Full text needed: 26 (19%).** 16 of 29 concept anchors and 8 of 16 claims: a specific number, a design detail, or a term defined inside the paper ("No Local Reuse 【[10]】").
- **Non-paper content: 8 (6%).** Datasheets and kernel documentation for claims about products.
- **Alias resolution.** In 7 name-anchored rows the name is not in the title: Brainwave → *A configurable cloud-scale dnn processor for real-time ai*; Barrelfish → *The multikernel…* (twice); PMFS → *System software for persistent memory*; ELI; Nemesis; Moneta-D. For the last two, neither title nor database abstract has the name.
- **The 22 `specific_fact` rows** need the source's content to verify the fact even when the name identifies the reference; 10 of them are non-paper sources.
- The database had abstracts for 87 of 134 cited items; all 39 non-papers and 8 papers lacked one.

## d. Discovery

- *Name-anchored (74):* the authors already knew the system; the task is name → canonical entry. Today: look the name up, then choose the document by facet (R2). A newcomer picks the most-cited paper; an expert picks the facet-appropriate one and knows the nicknames ("Packed Systolic 【[26]】" is the SIGMA authors' own label).
- *Use (19):* no search at all; the list comes from the authors' lab notebook. Only the citable form has to be found (project URL, datasheet, defining paper).
- *Landscape lists (34):* recalled from the community's recent proceedings and the authors' own reading; the same papers recur. Today: a topical search per enumerated item, ranked by venue and recency, plus the classics. The newcomer's risk is missing the obligatory citation (U-Net, Eyeriss); the expert's is over-reliance on a familiar working set (R6).
- *Evidence (23):* found by knowing who measured it (Facebook's workload studies, the OpenAI blog) or by reading vendor documents. Search engines for scholarly work do not index 10 of these 23.
- *Credit (13):* known through the design process; only the authors can say what inspired them.

## e. What a tool could do

**Reliably:** resolve a named system, standard or product to its reference, including checking that the entry really is about that name (R1; 65 of 74 confirmable from the title). Decide how many references a spot wants from the sentence form: singular named subject → one; plural collective → three to five; comma-separated list → one per item (R4).

**With caveats:** propose exemplars for landscape lists. Many answers are acceptable (59 rows are `few` or `many`), so the tool can be useful without reproducing the authors' picks, but it should prefer recent top-venue papers and say that the choice is one of several. Resolve aliases only with abstracts or full text. Support factual claims only when it can read the source and locate the number; otherwise it should flag "needs a source" rather than attach a topically similar paper.

**Should not attempt:** inventing `use`, `baseline` or `credit` citations (37 rows): what was used, compared or borrowed is a fact about the authors' work that no corpus contains. Guessing a document for product facts ("The 82599 【[31]】 and SAS3008 [41] support 64") without the datasheet. Reproducing oblique citations.

## f. Surprises and limits

- I expected paper-to-paper citations to dominate; in Arrakis 29 of 69 sampled citations are datasheets, specifications, software and documentation.
- Hardly any spot in this sample requires search in the usual sense: names, used artefacts and stated inspirations account for most rows, and open-ended choice is concentrated in intro lists.
- Limits: two papers only, both systems-building papers; the third paper was not labelled, so nothing here covers it. Sampling is per citation, so cluster sizes are over-weighted toward large clusters (112 distinct spots: 97 single, 15 clustered). `function`, `fit` and `substitutability` are my single-pass judgements with no second rater. Several `fit` and `confirm_by` calls rest on my memory of the cited papers rather than a re-read (Eyeriss's term taxonomy, DianNao's interconnect, EIE's encoding, the TPU page's content); these are marked in `note`. Two rows mark the first of two identical citation numbers in a sentence; I labelled them as the second occurrence and noted it.
