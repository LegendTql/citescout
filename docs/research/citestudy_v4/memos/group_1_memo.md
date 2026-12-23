# Group 1 memo: Task INTRO (wave 2, analyst 1)

Papers (each read whole):
- Tiga, SOSP 2025 (2509.05759): intro + background
- MAS-Attention, MLSys 2025 (2411.17720): intro only (its pack has no background)
- DistServe, OSDI 2024 (2401.09670): intro + background
- LServe, MLSys 2025 (2502.14866): intro + background

## Counts

- 372 sentences labelled: 176 intro, 196 background. Per paper: Tiga 130, MAS 32, DistServe 134,
  LServe 76.
- 64 carry a citation: 41 of 176 in the intro, 23 of 196 in the background. Per paper: Tiga 22
  (I 9, B 13), MAS 12 (I 12), DistServe 12 (I 6, B 6), LServe 18 (I 14, B 4).
- 100 brackets in those 64 sentences, 175 work slots. Bracket sizes: 68 with 1 work, 17 with 2,
  7 with 3, 4 with 4, 1 with 5, 1 with 6, 2 larger (9 and 16). 80 of 100 brackets stand
  mid-sentence, right after the noun they support; 20 stand at the end of the sentence.
- Cited, by role: PRIOR 23 of 27, FIELD 5 of 7, WORLD 7 of 13, SETUP 3 of 6, TECH 12 of 67,
  VERDICT 4 of 17, RESULT 2 of 13, EXAMPLE 1 of 15, own content (OWN_IDEA + OWN_OBS + OWN_CLAIM)
  6 of 136, PROBLEM 0 of 14, DEF 0 of 13, ROADMAP 0 of 6, labels, captions and other filler (role OTHER) 0 of 37. Each of the
  6 cited own-content sentences is cited for an outside thing inside it (a tool or model used, a
  system measured, a technique adopted, a vendor document) or for the authors' own artifact
  (Tiga I7.7 cites its TLA+ repository).
- Why cited: ORIGIN 25, EXAMPLES 16, EVIDENCE 10, USE 6, NUMBER 2, PRECEDENT 2, BASELINE 2,
  POINTER 1.
- Why left bare: OWN 196, COMMON 59, COVERED 19, GENERIC 17, REPEAT 8, FORWARD 7, HOUSEHOLD 2.
  Only 1 uncited sentence where I would expect a careful author to cite (LServe B6.2: the
  attention-kernel parallelisation scheme of FlashAttention, uncited in the text shown).
- Non-paper sources: 30 of 175 work slots (vendor pages, blogs, a news article, repositories). By
  paper: Tiga 14 of 59, DistServe 7 of 25, MAS 5 of 48, LServe 4 of 43.

## 1. Trend and adoption sentences

**R1.1 A trend or importance sentence cites instances of the thing, not sources of the trend.**
5 of 7 FIELD sentences are cited, in 4 of 4 papers. All 5 cite systems, models or products of
the category (50 work slots). There is no market report and no adoption statistic. One survey
appears (MAS I1.1, 1 of its 14) and one technical report is used as evidence of capability
(LServe I1.2, Gemini 1.5).
- Tiga I1.1: "Distributed online transaction processing (OLTP) systems [16 works: Spanner,
  CockroachDB, TiDB, ZippyDB, Cosmos DB, Calvin, H-Store, Detock, ...] are fundamental to cloud
  infrastructures and online services."
- DistServe I1.1: "Large language models (LLMs), such as GPT-4 [37], Bard [2], and LLaMA [51],
  represent a groundbreaking shift in generative AI."
- MAS I1.1: "Foundation models [5] have driven recent advancements in generative AI on edge
  devices ..., especially in AI agents [3], large language models (LLMs) [4] and text-to-image
  diffusion models [2]."

**R1.2 One bracket per category noun or list item, placed right after it.** Seen in 4 of 4
papers. MAS I1.1 has 4 brackets, LServe I1.2 has 6, DistServe I1.2 has 3. In a "such as A, B, C"
list, each name gets its own 1-work bracket (DistServe I1.1; also LServe I3.3 and I3.6 for
methods). A single bracket at the end of the sentence occurs only when the whole clause is the
claim (Tiga B10.1).

**R1.3 Count.** A per-item bracket holds 1-5 works: MAS 5/3/4/2, LServe 2/1/3/3/2/1, DistServe
1/2/2. A single-bracket opener can be much longer: Tiga I1.1 has 16. Not every list item is
cited. Items with no obvious representative stay bare: "multi-turn conversations" (LServe I1.2),
"search engines" (DistServe I1.2), "on edge devices such as smartphones" (MAS I1.1).

**R1.4 Products are cited to vendor pages.** In 3 of 4 papers the opener cites product or
announcement pages next to papers: Tiga I1.1 (ZippyDB, Cosmos DB pages), DistServe I1.1 to I1.2
(Bard page, ChatGPT blog, Inflection memo), LServe I1.2 and I2.2 (OpenAI o1 page).

**R1.5 A trend sentence that lists no instances.** It stays bare when it is a generic opener or
when the next sentence gives the instances: LServe I1.1 "Large Language Models (LLMs) have
dramatically transformed the field of artificial intelligence."; DistServe I1.5; Tiga I5.8 "Tiga
leverages the significant improvements in clock synchronization accuracy over recent decades."
(I5.9 then gives "e.g., Huygens [..]"); LServe I2.1. That is 4 bare cases in 3 papers. Otherwise
the authors cite instances that embody the trend, at the end of the sentence (1 case): Tiga B10.1
"In recent years, however, clock synchronization accuracy has been improved substantially in
practice [Huygens, Sundial, AWS Time Sync announcement, Graham]."

## 2. Unnamed groups of earlier work

**R2.1 The first mention of a group in a section is cited with 1-4 works (median 2).** There are
10 such brackets in 4 of 4 papers, with sizes 1, 2, 2, 2, 2, 2, 2, 3, 4, 7.
- Tiga I4.4: "To achieve 1-WRTT latency, as pointed out by previous works [Mu et al. (2016), Zhang
  et al. (2015)], it is necessary to consolidate these two layers of protocols."
- DistServe B6.2: "Current serving systems [54, 32, 9] utilize a batching technique known as
  continuous batching."
- Tiga B3.3: "While some systems [Data (2025), YugabyteDB (2025)] choose to sacrifice real-time
  ordering ..."

**R2.2 The works come from the paper's own pool (its baselines and related work) in 3 of 4
papers.** In Tiga, all 6 work slots in prior-work brackets are baselines (Janus, Tapir, Detock:
I2.5, I4.4, B5.4). In DistServe, all 6 slots (Orca, vLLM, Sarathi: I5.1, I5.3, B6.2) are systems
discussed in related work, and vLLM is the baseline. LServe names its examples instead of using a
group bracket, and 7 of the 9 named are discussed in its related work (KIVI and KVQuant are not).
The exception is MAS: none of the 4 works in "current methods mainly leverage graph fusion [4]"
(I3.1) or the 7 in "multi-core parallelism [6] and ... SRAM [1]" (I2.2) recurs, and its
related-work bracket for graph fusion lists 6 different works.

**R2.3 Where the bracket goes.** It goes after the group noun (DistServe B6.2, Tiga B3.3), after
the technique the group uses (Tiga I2.5 "Prior work has attempted to reduce the latency overhead,
but they often require techniques ... (e.g., dependency tracking and cycle detection [Mu et al.
(2016), Nguyen et al. (2023)])"; MAS I3.1), or straight after an attribution phrase (Tiga I4.4).
When an "e.g." follows, the words "Prior work" themselves stay bare.

**R2.4 Later mentions of the same group are bare.** There are 10 such sentences in 4 of 4 papers.
- DistServe B10.1: "Colocating and batching ..., as in existing systems, is cost-effective ..."
  (also B4.3, B14.6, I11.3)
- MAS I6.2: "Prior works only parallelize the computing and I/O processes while still executing
  operators sequentially." (inside the contribution list; also I4.1)
- Tiga B6.1: "Existing work has proposed having a 1-WRTT fast path for commutative transactions."
  (Tapir and Janus were cited one sentence earlier, in B5.4.)
- LServe I3.4 and I3.9 ("these approaches").

**R2.5 A group topic sentence followed by named examples is bare.** The named examples in the
following sentences carry 1 bracket each. Seen in 2 papers: MAS I2.1 "Significant efforts have
been made to accelerate attention computation ..."; LServe I3.5 "The second approach utilizes
approximate sparse attention ...", followed by I3.6 "For example, StreamingLLM [..], H2O [..],
and TOVA [..] ...".

**R2.6 A plural group can get one work: the system the authors actually measured.** DistServe
I5.3: "... when serving a 13B LLM using existing systems [32]" (vLLM only).

## 3. Results and design paragraphs of the introduction

**R3.1 A baseline already cited earlier in the intro.** In the results paragraph it is left bare
in 2 of 3 papers:
- Tiga I3.4 "(e.g., Janus/Detock)", and I8.3, which names 8 baselines bare.
- MAS I9.4 "compared to the state-of-the-art FLAT algorithm".
LServe re-cites instead (I9.2 "Compared to state-of-the-art frameworks like vLLM [..], QServe
[..], MInference [..], and DuoAttention [..]"): 3 re-cited, vLLM cited for the first time.
DistServe names no baseline in its intro.

**R3.2 A name that first appears in the intro's evaluation paragraph.** It is usually cited
there: 11 of 14 such names in 3 papers.
- MAS cites all 9: I9.1 BERT, Llama3-8B, T5, ViT, XLM; I9.2 TileFlow, Timeloop, Accelergy; I9.3
  the DaVinci NPU.
- LServe cites vLLM and DeepSeek-R1-Distill (I9.2, I9.4), but leaves Minitron-4B and Llama-2-7B
  bare (I9.1).
- Tiga leaves TPC-C bare (I8.3).
Every one of them is cited again in the evaluation setup: MAS 5.1 repeats all 8 tool and model
citations, and Tiga 5.1 cites TPC-C.

**R3.3 A technique taken from a specific earlier work is cited in the intro's design summary,
and again in the design section.** 3 of 3 cases, in 2 papers:
- Tiga I5.2 "Tiga uses timestamps to order transactions, which is a classic lightweight approach
  in concurrency control [Thomas (1979)]."
- LServe I6.1 "For static sparsity, inspired by DuoAttention [Xiao et al. (2024)], we modify ..."
  (DuoAttention is already cited in I3.7, and again in design 3.3 "We adopt the approach from
  DuoAttention [..]").
- LServe I7.1 "query-centric sparsity [Tang et al. (2024)]".
Generic techniques stay bare: tiling, auto-tuning, search strategies, pipelining, replication
(MAS I7.1 to I7.3, DistServe I9.x).

**R3.4 The paper's own idea is never cited, even when concurrent work shares it.** DistServe I8.1
proposes disaggregation bare. Splitwise, TetriInfer and DéjàVu appear only in related work.

**R3.5 The background re-cites intro works where it first mentions them.** Seen in 3 of 3 papers
that have a background: Tiga B10.2 (the same two brackets as I5.9), B12.12 (NCC again), B6.3
(Tapir, now by name); DistServe B2.1 (GPT-4, LLaMA again); LServe B2.4 (GQA), B4.4 (vLLM), B4.7
(TensorRT-LLM, QServe).

## 4. What a tool might miss, and what it might over-cite

Authors cite; a tool might miss:
- **T1 "(e.g., Name)" inside a sentence about a category.** Cite the name with 1 origin work,
  right after the name. 5 brackets in 4 sentences of Tiga: I1.5 "two-phase locking/commit
  [Eswaran et al. (1976)]", "Multi-Paxos [Lamport (2001)]"; I5.9 Huygens; I2.5; B9.2 NTP.
  Test: a named protocol or system after "e.g." gets 1 bracket; the category noun stays bare.
- **T2 Attribution phrases always carry a citation.** 8 cases in 3 papers: "as pointed out by
  previous works" (Tiga I4.4), "it is recognized that" (B5.3), "following Liskov's design
  principle '...'" (B10.8), "summarized as 'timestamp inversion' in recent work" (I7.5, B12.12),
  "known as KV caches [32]" (DistServe B4.1), "According to [Qin et al. (2024)]" (LServe I2.4),
  "According to QServe [..]" (B5.4).
  Test: the phrase alone triggers a citation, and the bracket stands right after the phrase or
  the quote.
- **T3 Claims about products, services and practice are cited to non-paper documents.** 6
  sentences in 3 papers: Tiga I6.5 (DynamoDB, TiDB, Cosmos DB docs), B3.3 (VoltDB, YugabyteDB
  docs), I5.9 and B10.2 (Clockwork blogs), B10.3 (Google Cloud doc); MAS I3.4 (TensorRT, Core ML
  docs); DistServe I1.3 (Reuters).
  Test: the tool must be able to write a vendor page as the support for a product claim.
- **T4 A work described without its name.** DistServe B6.6: "An advanced variant of continuous
  batching [9] attempts to balance TTFT and TPOT by segmenting long prefill into chunks ...". The
  bracket goes after the descriptive noun phrase.
- **T5 Tools, simulators, models and hardware architectures in the intro.** MAS I9.1 to I9.3 (9
  works); LServe I2.5 "when Llama-3-8B [..] is run using TensorRT-LLM [..]" inside an own
  measurement.
- **T6 A number taken from outside the paper.** Tiga B9.2 "often suffer high synchronization
  errors (10s of milliseconds) [Adya et al. (1995)]"; LServe I2.4 "o1's internal reasoning
  process can extend to 20k tokens" from a third-party replication report, not from the vendor.
- **T7 A name is cited where it is first named, even if its work was cited unnamed earlier.** 4
  cases in 3 papers: Tiga B6.3 "the timestamp-based protocol Tapir [Zhang et al. (2015)]"
  (earlier cited only inside group brackets); LServe I2.2 o1 and I9.4 DeepSeek-R1-Distill; MAS
  I2.5 FlashAttention-3 (it sat in the family bracket one sentence before). Results sentences
  are the exception: Tiga I3.4.
- **T8 Taxonomy and definitional statements.** DistServe B7.2 "model parallelism is generally
  divided as intra- and inter-operator parallelisms [33, 59, 46]"; Tiga B12.11 "linearizability
  is a local property ... but strict serializability is not [Herlihy and Wing (1990), Adya
  (1999)]", with the bracket placed before the authors' own consequence clause.

Authors leave bare; a tool might cite:
- **U1 Textbook mechanics of the field.** 59 COMMON sentences in 4 of 4 papers: prefill and
  decoding (DistServe I2.1 to I2.3, B2.2 to B3.6; LServe B1.2); TTFT/TPOT definitions (DistServe
  I2.4); attention cost (MAS I1.2, LServe B3.1); transformer layers (LServe B1.1, no Vaswani);
  strict serializability (Tiga B3.2); warp lockstep (LServe B6.5).
  Test: a TECH sentence explaining a general mechanism, with no name, no number and no
  attribution phrase, stays bare.
- **U2 Repeated group mentions** (10 sentences, R2.4) **and topic sentences that announce named
  examples** (7 FORWARD sentences: MAS I2.1, LServe I2.1, I3.5, B4.3, Tiga I5.8, I7.4,
  DistServe I2.5).
- **U3 Generic openers.** LServe I1.1, DistServe I1.5.
- **U4 Names in results or evaluation-summary sentences that were cited earlier in the intro,
  and testbed names.** Tiga I3.4, I8.3, I11.3 (chrony, Google Cloud); MAS I9.4 (FLAT), I9.3
  (Huawei MatePad Pro); DistServe I5.4 (A100); B7.5 (NVLINK).
- **U5 Paragraph labels and captions: 0 of 37 cited, even when they name a cited work.** Tiga
  B13.2 "Tapir fails to commit transactions in the fast path ..."; LServe B4.1 "Paged Attention."
- **U6 Problem statements and motivation the paper then demonstrates itself.** PROBLEM 0 of 14;
  DistServe I1.4 "service providers need to over-provision compute resources" is shown by its
  own Figure 1.
- **U7 Own-observation sentences are bare unless they name a tool, model or system used.** 34 of
  38 OWN_OBS bare; the 4 cited ones each cite the thing used (DistServe I5.3 vLLM, LServe I2.5,
  I7.1, Tiga B10.3).

Selection notes (these matter for which work is written):
- Authors credit a term or technique to a work from their own pool rather than to its true
  origin: DistServe B4.1 cites "KV caches [32]" to vLLM. They credit a classic through its
  accessible version: Tiga I1.5 "Multi-Paxos [Paxos Made Simple 2001]". They credit a model
  version to the family paper: MAS I9.1 "Llama3-8B [Touvron et al. (2023)]", the LLaMA-1 paper.
  An origin-only search would disagree with all 3 choices.
- Self-citation appears in 3 of 4 papers, for claims and for adopted techniques: Tiga B7.1 (own
  Nezha paper as evidence), DistServe B7.2 (Alpa, AlpaServe), LServe (QServe, StreamingLLM,
  DuoAttention, Quest, VILA, LongVILA: 8 brackets in I/B).

## Part C: comparison with the tool's current rules

Read after the labels and the sections above were written.

### Where my papers contradict the rules, or show a case they miss

- **Rule: "a mere mention is cited ... where the reader meets the name (its first mention in the
  paper ...)"; a named object of "compared to" is "a name slot as usual".**
  - What my papers do: in the intro's results and evaluation-summary sentences, baseline names
    stay bare when their works were already cited earlier in the paper, even if only unnamed.
    That is 2 of 3 papers whose intro names baselines.
  - Evidence: Tiga I3.4 "(e.g., Janus/Detock)" and I8.3 (2PL/OCC+Paxos, NCC, Calvin+, Detock,
    Tapir, Janus) are the reader's first sight of these names, yet all are bare. Their papers
    were cited in I2.5, I4.4, I7.5 and I1.1 without names. MAS I9.4 leaves FLAT bare. LServe I9.2
    does the opposite and re-cites all 4.
  - Proposal: in the paper's own result or comparison sentence, a name whose work is already
    cited in the paper gets no slot.
  - How sure: medium (3 sentences, 2 papers; 1 paper against).

- **Rule: household names are bare "unless the paper builds on, measures or makes a claim about
  them".**
  - What my papers do: the testbed GPU stays bare even in the authors' own measurement
    sentences. "Measures" applies only when the thing measured is the outside tool itself.
  - Evidence: LServe B5.2 "Figure 2 profiles the latency breakdown of Llama-3-8B ... on the A100
    GPU"; DistServe I5.4 "on a single A100 GPU"; DistServe B3.5. By contrast, Tiga B10.3 cites
    a doc for chrony, whose sync error is what the paper measures. MAS I9.3 leaves the device
    (MatePad) bare but cites the NPU architecture the design targets.
  - Proposal: "measures it" should mean the sentence reports a property of that thing, not
    that the experiment ran on it.
  - How sure: medium (3 bare, 2 cited, consistent).

- **Rule: a group phrase plus a technique or practice gets a prior_work slot on the phrase, and
  the technique its own slot.**
  - What my papers do: when a group phrase comes with the technique or practice the group uses,
    the authors write one bracket, never two. It sits on the technique, at the end of the
    practice clause, or on the group noun.
  - Evidence: Tiga I2.5 "Prior work has attempted ... (e.g., dependency tracking and cycle
    detection [Mu, Nguyen])", where "Prior work" is bare; MAS I3.1 "current methods mainly
    leverage graph fusion [4]"; DistServe I5.1 "existing LLM serving systems typically colocate
    ... by batching ... [54, 31]"; DistServe B6.2 "Current serving systems [54, 32, 9] utilize
    ... continuous batching", where the technique is bare; LServe I3.2 "existing acceleration
    solutions" is bare and the bracket sits on "model architectural modifications". That is 5
    cases in 4 papers.
  - Proposal: one slot per such sentence, anchored on the named technique when there is one.
  - How sure: medium-high.

- **Rule: a prior_work phrase takes "the works the paper names or cites elsewhere on that
  topic", up to 5.**
  - What my papers do: the authors take only the 1-3 works that did exactly the thing the
    sentence says (median 2), and these are usually the baselines. They do not take everything
    on the topic.
  - Evidence: Tiga I4.4 and B5.4 cite only Tapir and Janus for consolidation, although the paper
    cites Detock, Calvin, NCC and others nearby. Tiga I2.5 cites only Janus and Detock, the two
    that use dependency tracking. DistServe I5.1 cites Orca and vLLM; B6.2 cites Orca, vLLM and
    Sarathi. Exception: MAS draws its group brackets (I2.2, I3.1: 11 work slots) from works cited
    nowhere else.
  - Proposal: narrow the pool to the works the paper cites for that specific technique or claim,
    and default to 2-3.
  - How sure: medium (3 of 4 papers).

- **Rule: claims take "1-3 works whose finding states it"; web pages are named only for facts and
  names.**
  - What my papers do: claims about products, services and practice are often backed by vendor
    documentation, vendor blogs or news, and a group of products ("some systems") by their docs.
  - Evidence: Tiga B3.3 "some systems [VoltDB doc, YugabyteDB doc]"; I5.9 and B10.2 "scale
    robustly [Clockwork blogs]"; I6.5 (DynamoDB, TiDB, Cosmos DB docs among 9); B10.3 (Google
    Cloud doc); DistServe I1.3 (Reuters); MAS I3.4 (TensorRT and Core ML docs). That is 7
    sentences in 3 papers. Overall, 30 of 175 work slots are not papers.
  - Proposal: allow official pages and reputable reports as claim and prior_work support when
    the subject is a product or service.
  - How sure: medium.

- **Rule: a trend sentence ("verb states ... effectiveness ...") gets a category slot with
  instances.**
  - What my papers do: a sweeping opener about a whole field, with nothing checkable in it,
    stays bare even though its verb is a trend verb. A specific technical trend is cited with
    instances.
  - Evidence: LServe I1.1 "Large Language Models (LLMs) have dramatically transformed the field
    of artificial intelligence." is bare; so are LServe I2.1, DistServe I1.5 and Tiga I5.8 (the
    instances follow in the next sentence). Tiga B10.1 "clock synchronization accuracy has been
    improved substantially in practice [4 instances]" is cited.
  - Proposal: add to Step 2 "a sweeping statement about a whole field when the next sentence
    gives specifics".
  - How sure: medium-low (4 bare, 1 cited, in 3 papers).

- **Rule: list items get "2-5 representative works" each.**
  - What my papers do: items in an application or category list get 1-3 works (median 2). Some
    items get none when no clear representative exists.
  - Evidence: the 13 per-item brackets in MAS I1.1, DistServe I1.2 and LServe I1.2 have sizes
    1, 1, 1, 2, 2, 2, 2, 2, 3, 3, 3, 4, 5. Bare items: "multi-turn conversations",
    "search engines", "on edge devices such as smartphones".
  - Proposal: allow 1 work per item.
  - How sure: medium. The effect is small: the rule's minimum of 2 adds about 1 work to 3
    brackets.

- **Rule: Step 3 prior_work fires "when it introduces works the paragraph has not named yet".**
  - What my papers do: Step 2 says "the paragraph or the section", and my papers follow the
    section scope.
  - Evidence: Tiga B6.1 "Existing work has proposed having a 1-WRTT fast path ..." is bare. The
    works (Tapir, Janus) were cited in the previous paragraph of the same section (B5.4).
  - Proposal: make Step 3 say "paragraph or section" too.
  - How sure: low-medium (1 clear case).

- **Rule: a category is cited again at its first appearance in each section.**
  - What my papers do: names are re-cited in the background (7 cases), but a practice claim the
    intro already cited is not always re-cited.
  - Evidence: DistServe B4.3 "most LLM inference engines opt to colocate ..." is bare after I5.1
    cited the same claim. On the other side, Tiga B5.4 and DistServe B6.2 re-cite their group
    works in the background.
  - How sure: low. Keep the rule.

- **Rule: captions cite the name of an outside system at its first appearance in that figure.**
  - What my papers do: background captions cite nothing, even when they name a cited system.
  - Evidence: Tiga B13.2 and B14.2 "Tapir fails to commit transactions in the fast path ..." are
    bare. 0 of 16 background captions are cited. Against this, LServe's design and evaluation
    captions do cite names (NIAH, Quest, QServe, LongBench, RULER), which I saw while reading
    but did not label.
  - How sure: low. Keep the rule.

- **Rule: a name or term gets "one work: the one that introduced it".**
  - What my papers do: authors sometimes credit a term to a famous work from their own pool,
    a classic through its accessible paper, and a model version through its family paper.
  - Evidence: DistServe B4.1 "known as KV caches [vLLM]"; Tiga I1.5 "Multi-Paxos [Paxos Made
    Simple]"; MAS I9.1 "Llama3-8B [LLaMA-1 paper]".
  - Proposal: none. The rule's clause "for a broad concept ... a well-known system may stand"
    covers the first case, and the other two are arguably author slips.
  - How sure: low.

- **Missing: the own artifact as a reference.**
  - What my papers do: Tiga I7.7 "included the TLA+ specification in [Geng (2025)]" cites the
    authors' own repository.
  - Proposal: none. The tool cannot find this; the author adds it.
  - How sure: high that it happens; low importance.

### Rules my papers confirm

- **Own content is bare.** OWN_IDEA, OWN_OBS and OWN_CLAIM: 130 of 136 bare, and the 6 cited ones
  cite an outside thing inside the sentence. PROBLEM 0 of 14, ROADMAP 0 of 6, DEF 0 of 13. The
  introduction of a list is bare (Tiga I3.5, MAS I5.3, DistServe I11.4, LServe I3.2's "two
  angles"). Strong.
- **Textbook mechanisms are bare.** 59 COMMON sentences in 4 of 4 papers, none cited. Strong.
- **A sentence that continues describing a named work is bare** (19 COVERED). **A general
  sentence whose instances follow is bare** (7 FORWARD). **Pointing-back phrases are bare** (10
  sentences in 4 papers). Strong.
- **Topic labels and captions in the intro and background are bare.** 0 of 37 OTHER sentences cited (14 paragraph labels, 21 captions, 1 URL footnote, 1 connective). Strong.
- **Trend, adoption and practice sentences cite instances** (5 of 5 cited FIELD sentences, 4
  papers; practice: Tiga I6.5, DistServe I5.1). **Application lists get one bracket per item**
  (13 brackets in 3 papers). Strong.
- **In "such as A, B, C" lists, one slot per name and none on the introducing phrase.** DistServe
  I1.1, LServe I3.3 and I3.6, Tiga I1.5. Strong.
- **A name, technique or described study gets 1 work.** 68 of 100 brackets hold 1 work; named
  items are always 1, except FlashAttention's family bracket (5). Strong.
- **A claim gets 1-3 works.** 8 claim brackets, sizes 1-3. Strong.
- **A fact or number gets 1 source.** 2 of 2 (Tiga B9.2, LServe I2.4). A number with no
  author-given source exists (DistServe I2.6, "250 words/min"), which matches "listed for the
  author". Medium.
- **A precedent cites exactly the work followed, 1 work.** Tiga B10.8, LServe I6.1. Medium.
- **A work is re-cited where the sentence takes something from it, and where the reader meets
  its name in a new section or for the first time.** Background re-cites: 7 cases in 3 papers.
  First naming after an unnamed citation: Tiga B6.3, LServe I2.2 and I9.4, MAS I2.5. Within a
  paragraph, cited once: MAS I3.3, where the second TVM is bare. Strong.
- **No citations in abstracts:** 4 of 4. **Setup names (tools, models, datasets) get a name
  slot:** 11 of 14 new names in intro evaluation paragraphs, and all of them in the evaluation
  setup. Strong.
- **Brackets stand right after the noun they support:** 80 of 100 mid-sentence. This matches
  anchoring slots on the noun phrase. Strong.
