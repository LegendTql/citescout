# Group 5, Task SELECT: which works do authors choose?

Papers, each read whole: Kivi (ATC 2024, `2311.02800`, numeric brackets), Mirage (OSDI 2025,
`2405.05751`, numeric), Self-Data Distillation for pruned LLMs (MLSys 2025, `2410.09982`,
author-year), HACK (SIGCOMM 2025, `2502.03589`, author-year). Only HACK has a section the pack
labels background (B); Kivi's §2-3 (cluster management basics and motivating cases) are labelled
design and so carry no ids.

Labels: 77 lines, one per citation bracket in a cited I/B sentence (57 sentences). One line is a
rendering duplicate (Self-data `I5.2` repeats `I6.2`); all counts below drop it: **76 brackets,
126 cited works**. Per paper: Kivi 9 brackets (34 works), Mirage 16 (20), Self-data 22 (27),
HACK 29 (45). Years are the earliest known version (the smaller of the index year and the year in
the reference); ages are counted from the venue year. Citation counts exist for 62 of the 126
works (HACK's references are mostly "not in the index").

Principle over all 76 brackets: ORIGIN 41, SOURCE 9, OWN_POOL 9, CLOSEST 6, LANDMARK 6, SELF 3,
SURVEY 1, MIXED 1, **NEWEST 0**.

| spot | brackets | works | n per bracket | principle | cited elsewhere | median age (range) | non-paper documents |
|---|---|---|---|---|---|---|---|
| name | 29 | 32 | 1 (28x), 4 (1x) | ORIGIN 29 | 25/32 | 4 (0-27) | 6/32 |
| category | 4 | 32 | 2, 7, 9, 14 | OWN_POOL 3, CLOSEST 1 | 23/32 | 4 (0-24) | 1/32 |
| claim | 10 | 24 | 1 (4x), 2 (4x), 5, 7 | OWN_POOL 4, LANDMARK 3, SOURCE 1, SELF 1, CLOSEST 1 | 16/24 | 1 (0-5) | 6/24 |
| technique | 9 | 12 | 1 (6x), 2 (3x) | ORIGIN 5, SURVEY 1, LANDMARK 1, OWN_POOL 1, MIXED 1 | 8/12 | 8 (1-46) | 1/12 |
| list_item | 9 | 9 | 1 | CLOSEST 4, ORIGIN 3, LANDMARK 2 | 5/9 | 3 (1-36) | 1/9 |
| fact | 8 | 9 | 1 (7x), 2 (1x) | SOURCE 8 | 4/9 | 1 (1-2) | 7/9 |
| prior_work | 6 | 7 | 1 (5x), 2 (1x) | ORIGIN 4, OWN_POOL 1, SELF 1 | 6/7 | 1 (1-10) | 0/7 |
| other | 1 | 1 | 1 | SELF 1 (own code) | 0/1 | - | 1/1 |

## 1. How works are chosen, by spot

**name: always the thing itself, one work, ORIGIN (29 of 29 brackets).** It is the system's own
paper when one exists, else its page: 6 of 32 works are web pages, blogs or repositories (PyTorch's
web page although a paper exists, Grappler docs, the FlashDecoding blog post, the NVIDIA Blackwell
product page, the Open LLM Leaderboard page, the Kubernetes failure-stories repository). An arXiv
version is fine (TVM, Ansor, all three LLM technical reports). Placement: right after each name when
names are listed ("GPT-4 [OpenAI et al. (2024)], Gemini [Gemini et al. (2024)], and Llama 3 [Dubey
et al. (2024)]"; "Halide [35], TVM [13], and Ansor [51]"), with one exception where four names get a
single bracket at sentence end in naming order: "The second category of work, including TASO,
Grappler, Tensat, and PET, considers algebraic transformations, which exploit mathematical
equivalence among different algorithms for a tensor program [25, 3, 48, 46]." Re-citation of a name
(from reading the whole papers; only I/B are labelled):
- at its first mention in a later section: usually (about 20 cases: SPIN in Kivi §4.1 and §5.1;
  Halide/TVM/TASO/PET in Mirage §2 and FlashAttention/TASO/PET/PyTorch/Triton/Llama 3 in §8;
  Transformer, Llama 3, LoRA in Self-data §2-3; CacheGen/KVQuant in HACK `B9.3` and §6, vLLM,
  FlashAttention-2, DistServe/Splitwise, Blackwell), but not always (about 6 bare: Self-data GSM8k
  and ARC-C in §3.2, Mistral in §4, speculative decoding in §4.2; Mirage PyTorch in §7; HACK
  FlashAttention-2 in §6.1 "Comparison methods");
- in the same section only when the sentence takes a new claim from it: 4 cases (Mirage `I9.4`
  FlashAttention, `I11.3` TASO and PET "search only for tensor programs at the kernel level", HACK
  `I7.5` the 86% of CacheGen/KVQuant);
- bare when merely mentioned again: HACK `I6.4`, `I8.6` (CacheGen, KVQuant), Mirage `I3.1` "the idea
  of algorithm and schedule separation introduced in Halide" (same sentence), Self-data `I4.5`.
First mention not always cited: Kivi names Kubernetes and Docker Swarm bare in `I1.2` and cites them
in §2 ("Cluster management systems [29, 59, 1, 3]"); HACK uses Llama-3.1 70B, Falcon 180B and the
datasets Cocktail, IMDb, HumanEval, GSM8K bare in its motivation measurements (`B3.2`, `B4.2`,
`B5.4`) and cites the models only in §6.1, the datasets (except arXiv) never.

**technique: ORIGIN when there is a clear first work (5 of 9), one or two works.** Two works only
when there are two co-origins ("polynomial identity testing (PIT) algorithm [37, 54]": Schwartz 1980
and Zippel 1979; "speculative decoding [Leviathan et al. (2023), Chen et al. (2023)]") or origin plus
a recent study in the paper's own setting ("catastrophic forgetting [McCloskey & Cohen (1989), Kotha
et al. (2024)]"). Other choices: a tutorial titled after the term for a concept ("the state explosion
problem [40]", Clarke et al., *Model checking and the state explosion problem*); a well-known user
instead of the origin when the sentence says where it is used ("the group-query attention used in
LLMs [41]" = Llama 3, which is also the evaluation model; the GQA paper is never cited); a
system-specific technique credited to the system that does it ("Pipelining communication to overlap
with prefill computation [Patel et al. (2024)]" = Splitwise). Techniques are the oldest spot (median
8 years; Zippel 46, McCloskey 36, Vaswani 8). Course-level terms are mostly bare (matrix
multiplication, convolution, softmax, normalization, kernel fusion, SPMD, DFS, Paxos, BGP in 4
papers); "attention" is cited twice: Mirage `I7.1` (with the HuggingFace Transformers repository, a
likely bib slip) and HACK `B30.7` "the attention mechanism [Vaswani et al. (2017)]", in the background
paragraph that explains it.

**category: 2-14 works, from the paper's own pool (3 of 4) or its closest area (1).**
- Kivi `I4.4` "many success stories using verification for distributed systems and networking (e.g.,
  [14 works])": every one of the 14 is re-cited in related work's two lists.
- Kivi `I4.2` "Testing and emulation [9 works] are common ways to find issues in any system": the one
  category list not drawn from the pool (8 of 9 cited nowhere else): one landmark (QuickCheck, 1422)
  then distributed/cloud testing papers from SOSP/OSDI/EuroSys/ASPLOS 2014-2023.
- HACK `I1.3` "recent systems increasingly adopt disaggregated LLM inference [7 works]": an adoption
  sentence answered with instances, the two origins (DistServe, Splitwise) first, then five more incl.
  a product blog (NVIDIA Dynamo); the first five are exactly related work's list.
- HACK `I2.7` "the growing popularity of KV data sharing across requests [Liu et al. (2024a), Qin et
  al. (2025)]": two systems of the pool.
n goes beyond 7 in the introduction in 2 of 4 cases (9 and 14), both in Kivi.

**claim: one or two papers (8 of 10), from the paper's pool or the field's landmarks.** OWN_POOL 4
(HACK `I4.2` "GPU memory is constrained by the large volume of cached KV [Zhong et al. (2024), Patel
et al. (2024)]"; Self-data `I3.6` the distribution-shift claim with the self-distillation paper the
method adopts), LANDMARK 3 (Self-data `I1.2` "impressive instruction-following abilities [Ouyang et
al. (2022), Touvron et al. (2023a)], but come with high compute costs for both training and
inference [Kaplan et al. (2020), Hoffmann et al. (2022)]": two brackets in one sentence, one per
claim; `I2.3` LLM-Pruner for "structured pruning has emerged as a promising method"), CLOSEST 1, SELF
1 (Kivi `I2.4`, the first author's HotNets paper). Two outliers carry many works: "many outages have
occurred as a result [20, 35, 15, 22, 10]" (five postmortem blogs as evidence that the events
happened), and HACK `B2.1` "The popularity of disaggregation has led to the adoption of cheaper GPU
instances for prefill [7 works]", a trend claim answered with the instance pool again.

**fact: the source document, one per fact (8 of 8 SOURCE).** 7 of 9 works are not papers: AWS
documentation, a Tencent Cloud instance page, a Baseten blog, the OCP Microscaling spec, a Google
product blog, the Kubernetes scheduler docs, the Triton tutorial whose lines the authors counted
("contains more than 700 lines of code [8]"). The 2 papers are cited for a number they report ("the
86% achieved by CacheGen and KVQuant through mixed-precision and 2-bit quantization [Liu et al.
(2024a), Hooper et al. (2024)]"). Every cited fact is a number or spec someone else measured or
publishes; the papers' own measurements (`I2.6` 42.2% of JCT, `I4.1`, `I4.3`, `B3.x`) are bare.

**list_item: one work per item, never one bracket for the list (9 of 9, in 3 lists).** Self-data
`I2.1` "knowledge distillation (KD) [Hinton et al. (2015)], factorization [Hu et al. (2022)], pruning
[LeCun et al. (1989)], and quantization [Han et al. (2015)]": origin for two items, a landmark the
paper uses (LoRA) or a landmark (Deep Compression) for the other two. `I3.5` "data replay [Ostapenko
et al. (2022)] or parameter importance-based methods [Kirkpatrick et al. (2017)]": a recent
foundation-model study, and EWC. HACK `I7.1` "FP4 [Wang et al. (2024)], FP6 [Xia et al. (2024)], and
FP8 [vLLM Team (2024)]": not the format definitions but works applying each format to LLM serving
(one is vLLM's FP8-KV-cache doc), so CLOSEST.

**prior_work: the specific work whose finding or behaviour is reported (4 of 6 ORIGIN).** "Prior
work [67] has made a similar observation in other types of distributed systems"; HACK cites DéjàVu
three times for the same behaviour ("the prefill instance must temporarily transfer KV data to CPU
memory", `I3.3`, `B8.3`, `B34.4`). "Recent works have shown that LLMs exhibit significant redundancy
... [Men et al. (2024), Gromov et al. (2024)]" names the two works whose metrics §2 compares. One is
SELF (HACK `B35.2` THC, which shares four authors).

**SELF: 3 brackets.** Kivi `I2.4` (claim), HACK `B35.2` (prior work), HACK `I13.4` (own code). Self
citations are put where the earlier work genuinely is the source; none is padding.

## 2. Category examples: most cited, newest or closest?

Closest and from the paper's pool, not the most cited and not the newest. In Kivi `I4.4` the 14
works range from IronFleet (477) and Beckett et al. (381) to Aragog (20), Yousefi et al. (20) and
AtomFS (38); they are ordered by subtopic (distributed systems, then networking), not by citations
or year. Little-cited works (under 50 today): **5 of 24 indexed category works**, all in Kivi
(Ma et al. 16 and Yuan & Yang 46 in the testing list; Aragog 20, Yousefi 20, AtomFS 38 in the
verification list), all recent top-venue papers (OSDI/NSDI/SOSP/EuroSys/ASPLOS 2019-2021) on the
paper's own subject (verification or testing of distributed systems). Outside categories only one
cited work in an I/B bracket is under 50: the first author's own HotNets paper (18). For a new
category (disaggregated inference, 2024) every member is new by necessity (HACK `I1.3`, ages 0-1),
and the origins lead the list. The landmark is included when one exists (QuickCheck in testing,
IronFleet in verification).

## 3. Claims and facts: papers or documents?

- Facts: documents, 7 of 9 works (docs, spec, product pages, blogs); papers only for a number that
  paper reports (2 of 9). The cited document states the very number (AWS page for instance
  bandwidth, Tencent page for 5-50 Gbps, OCP spec for the 4x bound, Google blog for the 1M window).
- Claims: papers, 18 of 24 works; the 6 non-papers are five postmortem blogs (the claim is that
  outages happened, so incident reports are the evidence) and one vendor blog.
- Abstract or body: from the titles and what the works are, 4 claim brackets are works whose main
  message is the claim (InstructGPT for instruction following, the two scaling-law papers for
  compute cost, Yang et al. 2024 for fine-tuning distribution shift, LLM-Pruner for structured
  pruning of LLMs), and 5 are works that show it in their body as part of a system or study
  (DistServe/Splitwise for KV memory pressure, Mooncake/DistServe for homogeneous clusters,
  Transformer Layers as Painters for pruning harming reasoning, Liu et al. 2020 for controller
  interactions, the 7-system pool for cheap prefill GPUs). Authors do not limit themselves to works
  stating the claim in the abstract; the pool's system papers are used for claims about their own
  setting.

## 4. Are the works cited elsewhere in the paper?

**87 of 126 works (69%) are cited in another section; 51 of 76 brackets (67%) entirely.** By spot:
prior_work 6/7, name 25/32, category 23/32, technique 8/12, claim 16/24, list_item 5/9, fact 4/9.
By paper: Mirage 17/20, HACK 34/45, Kivi 21/34, Self-data 15/27. Same-section reuse adds more (Kivi
`I8.2` reuses [67] from `I4.2`; HACK reuses the `I1.3` pool in `I2.7`, `I4.2`, `I9.6`).

A tool could pick most names, prior works, pool-drawn categories and pool claims from the paper's
other citations. It could not pick: the sources of facts (single-use documents: 5 of 9 cited only
there), landmark support for broad claims in an introduction (Self-data `I1.2`: 4 works cited
nowhere else), argued-against categories (Kivi testing list: 8 of 9 intro-only), list items' works
(HACK FP4/6/8: 3 of 3 intro-only), and some origins cited only once (speculative decoding's two
origins; the attention origin in HACK; GPT-4, Gemini, ARC-C).

## 5. Recency by spot

Median age: claim 1, fact 1, prior_work 1, list_item 3, name 4, category 4, technique 8 years.
Ranges: technique 1-46, list_item 1-36, name 0-27, category 0-24, claim 0-5, fact 1-2. Facts and
claims are near-current (prices, bandwidths, context windows, the current LLM setting); techniques
and classic list items are as old as their origin. "Recent" in the sentence: in 2 of 3 cases the
works are 0-1 years old (HACK `I1.3` "recent systems increasingly adopt", Self-data `I2.5` "Recent
works have shown"), because the area itself is new; in Mirage `I2.3` "recent work has introduced
automated approaches" the citation moves forward to Halide (2013), TVM (2018) and Ansor (2020):
"recent" did not make the authors pick newer members of an older category. NEWEST was never the
principle of a bracket.

## Other observations

- **Forward citation instead of the general sentence**: Mirage `I2.3` "recent work has introduced
  automated approaches" and `I11.2` "prior superoptimization techniques" are bare; the next
  sentences cite the systems. HACK `I2.2` "inexpensive low-end GPU instances ... often lack
  high-speed networking" is bare; `I2.3`/`I2.4` cite the AWS and Tencent pages. HACK `B9.1`
  "Quantization methods can be used to reduce the KV transmission overhead" is bare; `B9.3` cites
  CacheGen and KVQuant.
- **Uncited claims a reviewer might query**: Kivi `I5.2` "Kubernetes, the most popular open-source
  cluster management platform"; HACK `I1.2` "rapid growth of LLM inference workloads", `I5.1`
  "long-prompt ... applications ... have surged in popularity", `B33.4` "Self-attention accounts for
  a large proportion of computational overhead". Authors leave such field-importance claims bare.
- **Testbed and household hardware bare**: A100, H100, A10G, V100, T4, L4 are never cited by name;
  the only citation near them is for a fact about them (Baseten blog, AWS page).
- **Textbook explanation bare after one citation**: HACK §3 explains prefill/decode, Q/K/V,
  self-attention and softmax across ~15 sentences with one citation (Vaswani, at the first sentence
  naming attention) plus one for a DéjàVu-specific detail.

# Part C: comparison with the tool's current rules

Written after the labels and memo above, against `current_rules.md` (revision 2).

## Rules my papers contradict, or cases they miss

- **Technique = "One work: its origin".** Two works when a technique has two independent or
  concurrent origins: "a polynomial identity testing (PIT) algorithm [37, 54]" (Schwartz 1980 and
  Zippel 1979), "speculative decoding [Leviathan et al. (2023), Chen et al. (2023)]". That is 2 of 9
  technique brackets; a third pairs the origin with a recent study in the paper's own setting
  ("catastrophic forgetting [McCloskey & Cohen (1989), Kotha et al. (2024)]"). Suggest: allow 2 when
  the judge finds two co-origins. Fairly sure (2 clear cases, both well known).
- **"X used in Y" cites a user, not X's origin.** "the group-query attention used in LLMs [41]"
  cites Llama 3 (the evaluated model); the GQA paper is never cited. The rules would give GQA's
  origin. Suggest: when the sentence says where a technique is used, the slot is on the user
  (instances of Y doing X, like a practice). Moderately sure (1 case).
- **List items that are families get one work, not examples.** Revision 2: "a list item that is a
  family gets examples", up to 2. In my papers 9 of 9 list items get exactly one work, including
  big families: "knowledge distillation (KD) [Hinton et al. (2015)], factorization [Hu et al.
  (2022)], pruning [LeCun et al. (1989)], and quantization [Han et al. (2015)]"; "data replay
  [Ostapenko et al. (2022)] or parameter importance-based methods [Kirkpatrick et al. (2017)]". The
  work is the origin (3), a landmark (2) or a work applying the item in the paper's own setting (4:
  FP4/FP6/FP8 with LLM-serving works, not the format spec). Suggest: one work per list item; the
  origin for a classic technique, else the best-known or closest work. Sure (9/9, 3 lists, 2
  papers).
- **A specific technique in a list gets its origin (revision 2).** Partly contradicted: "FP4 [Wang
  et al. (2024)], FP6 [Xia et al. (2024)], and FP8 [vLLM Team (2024)]" cite works that use each
  format for LLM KV/serving, not the format's definition (the OCP MX spec, which the paper cites for
  a different fact one sentence later). When the sentence is about the item's use in the paper's
  setting ("can reduce KV size"), the closest application is cited. Moderately sure (3 items, 1
  sentence).
- **"Category members: well-cited works first, little-cited ones only when too few well-cited
  ones fit".** Contradicted by Kivi `I4.4`: the 14 works are not ordered or chosen by citations; the
  list includes Aragog (20), Yousefi et al. (20), AtomFS (38) while a well-cited work of the same
  related-work list (Verdi, 379) and the model-checking works the paper names as its own technique
  (MODIST 281, SAMC 162) are left to related work only. Selection is by closeness
  (recent top-venue verification of systems) and by the paper's own pool. Moderately sure (1 paper,
  but a clear case).
- **"A category member with fewer than 50 citations is written only when the paper cites it
  elsewhere too".** Holds for 3 of 5 little-cited category works (Kivi verification list); fails
  for 2 (Ma et al. 16 and Yuan & Yang 46 in the testing list, cited only there). Both are top-venue
  papers on the paper's own subject. As a safety rule it costs little; as a description it misses
  closest-area works. Unsure whether to change it.
- **Category counts (2-5, up to 7 in the introduction; never more than 7 per spot).** 2 of 4
  introduction category brackets exceed 7: "Testing and emulation [9 works]" and "many success
  stories using verification for distributed systems and networking (e.g., [14 works])"; HACK's
  `I1.3` is exactly 7. The cap is the owner's choice; my evidence only says authors in a
  verification paper go to 9-14 when the same works form the related-work section. Sure of the
  counts; no change suggested without the owner.
- **Openers and field-reach lists.** The list rule ("a sentence on the field's reach or stakes that
  lists applications, domains, technologies ... one category slot per item") would cite "Modern
  cloud infrastructure relies on technologies like containers, microservices, and serverless
  computing" (3 slots) and "long-prompt and long-sequence applications, such as book summarization,
  article writing, and coding, which have surged in popularity" (3 slots); the authors cite neither
  (2 of 2 such lists bare). Likewise the adoption sentence "practitioners are widely adopting
  cluster management systems like Kubernetes and Docker Swarm" is bare in the introduction (cited
  in §2), and "The rapid growth of LLM inference workloads creates an urgent need for cost-efficient
  serving" is bare (revision 2 would give 1-2 documents). What was cited instead: trend sentences
  about the paper's own niche (HACK `I1.3`, `I2.7`, `B2.1`; Self-data `I2.3`, 4 of 4 cited).
  Suggest: in the first paragraph of the introduction, broad-field trend sentences and lists of
  technologies or applications are openers (no slot) unless they name the paper's own niche.
  Moderately sure (5 bare vs 4 cited, split cleanly by broad field vs own niche).
- **First mention of a name.** "A mere mention is cited where the reader meets the name (its first
  mention in the paper ...)". Kivi names Kubernetes and Docker Swarm bare in `I1.2` and cites them
  at the start of §2; HACK uses Llama-3.1 70B and Falcon 180B bare in its motivation measurements
  (`B3.2`, `B4.2`) and cites them in §6.1. Pattern: names first used in the paper's own motivating
  measurement, or named in passing in the opening paragraph, are cited where they are introduced
  properly (background, setup). The rule's placement is defensible and a reviewer would not object;
  record it as a known difference, not a fix. Sure of the cases (4 names, 2 papers).
- **Facts whose number the authors counted from a cited artifact.** "An implementation of
  FlashAttention in Triton ... contains more than 700 lines of code [8]" (the tutorial page, which
  does not state 700) and "the scheduler in Kubernetes has 12 different pipeline stages and 21 ...
  plugins [25]" (the docs page that lists them). The rule cites a fact only when a quote states the
  very number, else lists it for the author, so both would go to the report. Suggest: when the
  sentence counts parts of a named artifact, cite the artifact's page as a "name" slot (the number
  rides on it, as the name rule already says for "SystemX serves 2M requests"). Moderately sure (2
  of 8 facts).
- **Claims: which works.** The rule asks for "1-3 works whose finding states it" and says nothing
  of which ones. Authors take them from the paper's pool for claims about the paper's own setting
  (4 of 10: "GPU memory is constrained by the large volume of cached KV [Zhong et al. (2024), Patel
  et al. (2024)]") and from the field's landmarks for broad claims in the introduction (3 of 10,
  6 works, all above 7000 citations: InstructGPT and LLaMA for instruction following, Kaplan et al.
  and Chinchilla for compute cost). Suggest: prefer works the paper cites elsewhere, then the
  most-cited works that state it. Moderately sure.
- **Course-level terms.** The rules leave "a mechanism taught in a standard course" bare but cite
  a technique where its paragraph first names it. "Attention" (course-level in ML) is cited in 2
  of 4 papers (Mirage `I7.1`, HACK `B30.7`), each time where the paper first names it as the
  mechanism its own work operates on; other course-level terms (matrix multiplication,
  convolution, softmax, DFS, Paxos, BGP, kernel fusion) are bare in all 4 papers. Consistent with
  the rules if "the paper builds on it" decides it, as for household names. Fairly sure.

## Rules my papers confirm

- "name": one work, the one that introduced it or its official page: 29 of 29 name brackets; 6 of
  32 works are pages, blogs or repositories.
- "fact": one source that states the number, often a report or web page: 8 of 8 facts; 7 of 9
  works are documents (AWS docs, Tencent spec, OCP spec, Google and Baseten blogs, Kubernetes
  docs, Triton tutorial), the other 2 are the papers reporting the number.
- Lists of names and of techniques: one slot per item (9 of 10 sentences naming several
  systems, models or datasets, and 3 of 3 technique lists; the exception groups four names in one
  bracket at sentence end, Mirage `I5.1`).
- Trend or adoption sentences about the paper's own niche cite instances of it: HACK `I1.3` (7),
  `I2.7` (2), `B2.1` (7), Self-data `I2.3` (1).
- prior_work: the works the paper discusses elsewhere: 6 of 7 such works are cited in another
  section; Kivi `I8.2` reuses a work from `I4.2`.
- Claims: 1-3 works (8 of 10 claim brackets have 1-2).
- The paper's own measurements, verdicts and contributions are bare: every own number in HACK
  `I2.6`, `I4.1`, `I4.3`, `I6.4`, `B3`-`B15` and Kivi `I10`-`I13` is uncited.
- Testbed hardware bare unless the paper makes a claim about it: A100, H100, A10G, V100, T4, L4
  never cited by name; NVIDIA Blackwell cited where the sentence states its FP4/6 Tensor Cores.
- A general sentence whose instances the next sentences give is bare: Mirage `I2.3`, `I11.2`,
  HACK `I2.2`, `B9.1`.
- A textbook explanation is bare after the technique is cited where the paragraph first names it:
  HACK §3 explains prefill/decode, Q/K/V, self-attention and softmax in about 15 sentences with
  one citation for attention.
- Re-citation only where the sentence takes something new: 4 same-section re-citations, each with
  a new claim or number (Mirage `I9.4`, `I11.3`; HACK `I7.5`; Kivi `I8.2`); bare re-mentions (HACK
  `I6.4`, `I8.6`, Mirage `I3.1`, Self-data `I4.5`).
- A category or pool is cited again at its first appearance in each section: HACK `B2.1` repeats
  the `I1.3` pool; Kivi's verification list recurs in related work; Mirage re-cites TASO/PET and
  Halide/TVM in §2.
- A broad concept may take a survey or tutorial: "the state explosion problem [40]" is a tutorial
  chapter named after the term.
