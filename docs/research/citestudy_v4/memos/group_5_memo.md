# Group 5 memo: which works do authors choose? (Task SELECT)

## Material and conventions

Five papers, 120 cited sentences in introduction and background, 199 brackets, 346
work-slots (a work counted once per bracket), 230 different works.

| paper | venue | cited I/B sentences | brackets | work-slots |
|---|---|---|---|---|
| Grace (2305.12333), loss-resilient video | NSDI 2024 | 33 | 59 | 110 |
| ByteCheckpoint (2407.20143), LLM checkpointing | NSDI 2025 | 28 | 54 | 85 |
| Femur (2503.05376), private KV lookup | SIGMOD 2025 | 23 | 37 | 75 |
| Bingo (2504.10233), random walks on dynamic graphs | EuroSys 2025 | 22 | 32 | 51 |
| RI-DFA (2412.14975), parallel regex recognition | PPoPP 2025 | 14 | 17 | 25 |

How I applied the codes (so counts can be read correctly):
- `name` = a named system, product, model, dataset, metric, or single-paper algorithm
  (PPO, Adam, DeepWalk), or named authors. `technique` = a technique family or concept
  (Reed-Solomon codes, the alias method, asynchronous checkpointing). `list_item` = an
  item of an inline list of application domains, adopters or scenarios, where the works
  show use (not instances of a class). A single described but unnamed study ("The
  earliest approach [x]", "Later research [x]") is `prior_work` with n=1 and principle
  ORIGIN.
- `CLOSEST` = works on the same niche problem as the paper, chosen regardless of impact
  (this includes obscure topical instances). `OWN_POOL` = the paper's own baselines,
  building blocks or followed descriptions. `SELF` from shared authors or company that I
  know of, not from the files: treat as likely, not certain.
- `elsewhere` counts sections other than the sentence's own (abstract ignored). In
  Grace the related work is a subsection of background, so its B brackets look less
  "elsewhere" than they are.
- Citation counts: 161 of 346 work-slots have none ("not in the index": security
  venues such as S&P, USENIX Security, PETS, CCS for Femur; older theory; workshops;
  web pages). Two counts are plainly index errors (Swift NSDI'22 "0", Check-N-Run
  NSDI'22 "0").

Principles over all 199 brackets: ORIGIN 72, SOURCE 32, CLOSEST 31, LANDMARK 17,
MIXED 16, NEWEST 11, OWN_POOL 8, SURVEY 7, SELF 5.

## 1. How works are chosen, by spot

| spot | brackets (papers) | n: median, range | principles |
|---|---|---|---|
| name | 57 (5) | 1, 1-2 (55 of 57 are 1) | ORIGIN 57 |
| technique | 37 (5) | 1, 1-4 | ORIGIN 8, CLOSEST 8, MIXED 6, SURVEY 5, OWN_POOL 4, LANDMARK 3, NEWEST 1, SELF 1, SOURCE 1 |
| category | 35 (4) | 3, 1-7 | LANDMARK 12, CLOSEST 8, MIXED 7, NEWEST 5, OWN_POOL 2, SELF 1 |
| claim | 28 (5) | 1.5, 1-5 | SOURCE 11, CLOSEST 8, SELF 3, MIXED 2, NEWEST 2, SURVEY 1, ORIGIN 1 |
| list_item | 17 (3) | 2, 1-4 | SOURCE 10, NEWEST 3, LANDMARK 2, MIXED 1, ORIGIN 1 |
| prior_work | 13 (5) | 2, 1-4 | CLOSEST 7, ORIGIN 4, OWN_POOL 1, SURVEY 1 |
| fact | 11 (4) | 1, 1-4 (9 of 11 are 1) | SOURCE 10, ORIGIN 1 |
| precedent | 1 (1) | 1 | OWN_POOL 1 |

**Names (5 of 5 papers, 57 brackets).** Always the reference document for that name,
nearly always one work.
- A system with a paper gets its paper; a framework or product without one gets its
  documentation page or repository (PyTorch DCP and Megatron MCP doc pages, veScale repo,
  the Redis home page): 6 of 59 name work-slots are web pages or repos. Standards and
  protocols get the standard document (NADA: an IETF draft, Grace B7.1; scattered
  slices: a JVT contribution, I4.2).
- For classic named algorithms authors use the reference the field uses, which is not
  always the historical origin: GCC is cited to the 2016 analysis paper (Grace B2.7),
  B+tree to Bayer 1972 "Symmetric binary B-trees" (Femur B15.1), personalized PageRank
  to a 2003 Stanford report (Bingo I1.7).
- Only 2 brackets add a second work: "node2vec [Grover and Leskovec (2016), Zhou et al.
  (2018)]" (origin plus an efficiency follow-up, Bingo B7.2) and "veScale [25, 63]" (repo
  plus the company's own MegaScale paper, ByteCheckpoint B11.2).
- Named authors get their paper: "according to Gong et al's paper [Gong et al. (2023)]"
  (Bingo I1.4); "by Cochez et al [Cochez et al. (2017)]" (Bingo B6.6).

**Techniques (5 of 5, 37 brackets): a technique family is rarely cited to where it
began.** Only 8 of 37 are ORIGIN, and those are techniques with one clear introducing
document: scattered slices, hierarchical FEC (Tan and Zakhor, both the 1999 workshop
and the 2001 journal version), ViT, FHE (Gentry 2009), Ladner-Fischer parallel prefix,
metric DP (Chatzikokolakis 2013). For families, authors cite:
- a book, overview or wiki page (5): "Reed-Solomon codes [100]" is a 1999 book, not
  Reed and Solomon 1960 (Grace I3.2); "fountain codes [77, 76]" is MacKay's overview
  (not LT codes); "reversible random mapping [8]" is the Wikipedia page on linear
  congruential generators (I7.5); "tiles [64]" is a survey of H.264 error resiliency;
- the systems in the paper's own area that use the technique (CLOSEST/OWN_POOL, 12):
  "the Alias method [Yang et al. (2019), Wang et al. (2021), Wang et al. (2023)]" are
  KnightKing, Skywalker and Skywalker+, not Walker 1977 (Bingo B16.3); "a neural video
  codec (NVC) [73]" is DVC, the codec Grace is built on (I5.3); "streaming codes [86,
  28]" are the baseline Tambur and the code it uses (I3.2);
- obscure topical instances (Grace: UEP [114, 25], ROI detection [93] with 5 citations,
  LTR [112] not indexed). Here the H.264 standard is the real origin and is not cited.

**Categories:** see question 2. **Claims and facts:** see question 3.

**Prior-work groups (5 of 5, 13 brackets).** The quantifier sets the count. "two
recent projects [Papadias et al. (2022), Hou et al. (2023)]" gives exactly 2 (Bingo
I3.5). "Some perform resharding in an inefficient offline manner [32], while others only
support specific training frameworks and storage backends [58, 52]" gives 1 and 2
(ByteCheckpoint I6.3). "Existing checkpointing systems [35, 14, 66, 19]" gives 4 (I6.1).
"and others [NextDoor, ThunderRW, gSampler]" gives 3 (Bingo I3.2). No group has 5 or
more works. The works are same-problem systems (CLOSEST 7 of 13), and 19 of 27 are
discussed again in related work or named in a background list (ByteCheckpoint B14.1
names 3 of the 4 works of I6.1). A single described study gets its one paper ("The
earliest approach [Chor et al. (1997)]", Femur B5.3; "Later research [Jung et al.
(2017)]", RI-DFA I5.6).

**List items: use cases, adopters, scenarios (3 of 5, 17 brackets).** Each item gets
documents that show the use, not the best-known instances of a class:
- Grace I1.1: "online conferences [20, 3], cloud gaming [11, 17], interactive virtual
  reality [6, 18], and IoT applications [19, 16]": exactly 2 blog posts or vendor pages
  per domain (8 web pages);
- Femur B8.2-B8.3: "Google [Amin et al. (2022)] and Uber [Johnson et al. (2018),
  Johnson et al. (2020)]", "Apple [Tang et al. (2017)], and Meta [Messing et al.
  (2020)]": each adopter's own deployment paper or report (for Apple an outside study);
- Bingo I2.5: one recent application paper per domain (weather forecasting, recommendation,
  HR), and for "RAG" the RAG paper itself, which says nothing about dynamic graphs.
Only 3 of these 29 works are cited anywhere else.

**Precedent (1).** "following in particular [Holub and Stekr (2009)]" (RI-DFA B1.1): the
description being followed, already cited in the introduction as "for code description".

## 2. Category examples: most cited, newest or closest?

None of these is the default. Authors take the works of their own community and
niche, and use landmarks only for broad fields outside it.
- Of 104 category work-slots, 61 have counts: 25 (41%) are below 50 citations and 17
  (28%) have 500 or more. The other 43 are mostly obscure (theses, workshops, H.264
  conference papers, 1970s theory) or security-venue PIR schemes.
- **Landmarks (12 brackets, 3 papers), when the category is a broad field outside the
  paper's niche:** LLMs and generative products (ByteCheckpoint I1.1: "language [GPT-4,
  Llama 3, Gemini 1.5, DeepSeek-V3]" with 5.9k-58k citations; "vision [LDM, DiT]";
  ChatGPT, Copilot, Midjourney, Sora pages). This one sentence holds 7 of the 12. Also
  deep joint source-channel coding, an "emerging line of work" next to Grace (B26.2:
  the 3 best-known 2019 papers, 149-611, origin included), and PIR schemes for Femur
  (I2.1: 7 well-known schemes, 1997-2023).
- **Little-cited works are chosen in three situations:**
  (a) the category is the paper's own niche. Grace's "handcrafted heuristics [63, 116,
  97]" are a 2009 thesis, a 2010 journal paper and a 2013 paper with 6 citations
  (I4.1), not the landmark review [96] that Grace cites later in design. RI-DFA's "a
  series of theoretical studies on MDFAs" lists all 6 works, 1974-2013, with 11-62
  citations (I7.6): the complete set, not a sample.
  (b) the category is very new. Grace B18.1 cites 2022-2023 SIGCOMM, INFOCOM and arXiv
  papers (0-115); Femur cites two 2023 batch-PIR papers (B4.1); Bingo I1.2 cites 5
  GNN-training systems from 2021-2024 (0-78) instead of the landmarks of mini-batch
  training.
  (c) self or company work: QSync (2 citations, ByteCheckpoint I4.4, B5.2), CARMI and
  Zhang 2024 (Femur B15.2), TANGO (Bingo I1.2).
- **The authors' venue community wins over the other field's landmarks.** Grace's
  "super resolution [92, 61, 106]" cites three SIGCOMM/NSDI systems (40-181 citations),
  not the computer-vision landmarks (B17.1).
- **Classic reference plus a recent neural variant in one bracket.** Grace B15.1: "SVC
  [89, 88, 40]" is the 2007 SVC overview (3848 citations), a 2007 paper and Swift 2022;
  "FGS [68, 75]" is the 2001 MPEG-4 overview (961) and DeepFGS 2022.
- **A category gets the same set every time.** Grace's 5 neural error-concealment works
  appear unchanged at I4.1, B12.1 and B17.1 (minus one). Femur's PIR schemes reappear
  across I2.1, I2.4 and B1.3.
- **Count:** 1 work in 9 of 35 brackets (one product per application; "encoding
  strategies [SealPIR]"; "In state-of-the-art parallel training [28]"; "and others
  [veScale]"); 2-5 works in 22; 6-7 works in 4 (all in Femur and RI-DFA).

## 3. Claims and facts: papers or other documents?

- **Mostly papers.** Of 49 claim work-slots, 48 are papers or formal documents; the
  only web page is the OpenAI o1 page (ByteCheckpoint B1.5). All 15 fact work-slots are
  papers or technical reports. Blogs and product pages appear only in list items (8),
  product instances (7) and names of tools without papers.
- **Who states the claim (claims 28 and facts 11 brackets):**
  - Company technical reports and industry papers for claims about practice. The
    Llama 3 report is in 6 ByteCheckpoint brackets (failures, model sizes, "Tectonic for
    Llama 3.1 training"); the authors' MegaScale is in 10. Others: an Alibaba
    fraud-detection paper (Bingo I2.3), Ant Group's FAF (Bingo I2.4), Google's
    password-alerting paper (Femur B17.2), and an AirDrop paper for the claim "industry
    practices often relax security by using hash functions" (Femur I3.5).
  - Same-niche systems papers that made the same point in their own motivation: "as
    corroborated by recent research in this space [35, 86, 36]" gives three 2020-2023 FEC
    papers including the baseline (Grace B8.4); "its rejection rate could be high, see
    [KnightKing, NextDoor]" (Bingo B16.4).
  - Standards: the ITU-T G.114 latency recommendation (Grace I1.3).
  - For a theorem, the paper that proved it: RI-DFA I3.4 and I9.1.
  - Surveys: 1 of 28 claim brackets (Bingo B9.1, a review of random walks).
- **One work is the norm:** 1 in 14 of 28 claims, 3 or fewer in 27 of 28 (the
  exception is Bingo I1.2 with 5); 1 in 9 of 11 facts.
- **A range or composite number gets several sources:** "inflate by 10%-50% [64, 99,
  74, 42]" (Grace B11.6).
- **Impact does not matter for facts.** "PSNR drops from 38 dB to 25 dB at a 20%
  packet loss [81]" cites a paper with 10 citations (Grace B12.5); model sizes cite
  reports with 32k (ByteCheckpoint I2.4).
- **Abstract or body?** The files do not contain the cited works' text. For the cases
  I know, the number sits in the body (a motivation or measurement section, a failure
  table), not in the abstract: gSampler's 96.2% (Bingo I1.4), Tambur's per-frame loss
  (Grace I2.2), Llama 3's failure counts (ByteCheckpoint B3.3). I am unsure about this.
- **Trend sentences.** Grace I1.1 cites one practitioner article whose title states
  the trend (ACM Queue on WebRTC), then 2 blog posts per domain. Bingo I1.1 cites a
  landmark (GraphSAGE), a topical paper and a GNN survey. Neither uses market reports.

## 4. Cited elsewhere in the same paper: can a tool take them from the paper's own citations?

- 193 of 346 work-slots (56%) are cited in another section. 126 (36%) appear in a later
  section (design, implementation, evaluation, discussion, related work, conclusion),
  which a tool could draw on if it treated those sections first.
- **Share in later sections, by spot:** name 37/59 (63%), prior_work 15/27 (56%), fact
  6/15 (40%), category 41/104 (39%), technique 16/62 (26%), claim 9/49 (18%),
  list_item 2/29 (7%).
- **By paper:** Femur 42/75 (its introduction: 22 of 24 cited elsewhere), Bingo 26/51,
  Grace 36/110, ByteCheckpoint 21/85, RI-DFA 1/25. RI-DFA has no related-work section:
  "Comparisons and references to related work are placed by a best fit criterion in all
  the sections" (I14.13).
- **Introduction brackets reappear in background or related work** (Grace I4.1 is copied
  into B12.1; Femur's PIR pools recur), so either section can feed the other.
- **Verdict.** The paper's own pool can supply names (baselines, building blocks),
  prior-work groups and niche category examples. It cannot supply evidence for trends
  and use cases, claims, foundational techniques or broad-field landmarks; those need
  search. In a paper without related work (RI-DFA) the pool gives almost nothing.
- **The same work cited again in the same section.** 3 of 5 papers do it:
  ByteCheckpoint B11.2 to B11.4 cite Megatron-LM, FSDP and DDP in three consecutive
  sentences; Femur cites Pantheon at its name in I2.6, I3.2 and I8.1 (and inside groups
  in I2.4); Grace cites GCC at B2.7 and B7.1, and Salsify at B7.1 and B16.2, in new
  paragraphs. Bingo and RI-DFA never do.

## 5. Recency

- **The field sets the age more than the spot does.** ByteCheckpoint (LLM systems):
  median 2 years, 62 of 84 dated work-slots 2 years old or less. RI-DFA (automata):
  median 16 years, 20 of 25 older than 10 years. Grace 5, Femur 4, Bingo 5.
- **By spot (median age at publication):** facts 2, categories 3, claims 3-4,
  prior_work 4, names 5, list items 5.5, techniques 11 (techniques reach back to
  1970s-1990s classics).
- **"Recent" means newer than the rest of the list, not "the last two years".** 14
  brackets are anchored on "recent(ly)" (Grace and Bingo): work ages 0-9, median 3, 13
  of 31 at 2 years or less. Grace I3.2: "and more recently, streaming codes [86, 28]"
  (2023, 2017) after Reed-Solomon (1999) and fountain codes (1997, 2005). Grace B10.3:
  "recent ones based on DNNs [50, 32]" are 5-7 years old. Grace I11.3: "other recent
  ML-based real-time video systems" are 3-5 years old. Bingo I3.4: "most recent LSGraph"
  is 1 year old, against "the prior ones" at 5-8.
- **Camera-ready refresh.** ByteCheckpoint (arXiv July 2024) cites DeepSeek-V3 (December
  2024) and DeepSeek-R1 (January 2025) among its flagship examples: fast-moving example
  lists are updated to the newest.

## Other observations

- **Self and company citations** occur in 3 of 5 papers' I/B (ByteCheckpoint, Femur,
  Bingo). ByteCheckpoint uses MegaScale as evidence for practice claims ("frequent
  failures", "optimization techniques", "12,288 GPUs"). A tool cannot know these; the
  author can.
- **Inline lists get one bracket per item:** ByteCheckpoint I1.1 has 7 brackets in one
  sentence, Grace I1.1 has 5, Femur B17.2 has 4.
- **Human authors miscite too.** "MCP [58]" should be [52] (ByteCheckpoint B14.2);
  Check-N-Run is cited for "Automatic evaluation" (B1.8); the SEAL library appears among
  "pre-processing optimizations" (Femur I2.4). Count them as noise, not as patterns to
  learn.

## Part C: comparison with the tool's current rules (revision 1)

### Rules my papers contradict

- **"A category's members: well-cited works first, little-cited ones only when too few
  well-cited ones fit."** My papers do otherwise.
  - Of the 61 category work-slots with known counts, 25 (41%) are below 50 citations.
    The authors pick their own niche's works first, whatever their impact. Grace's
    "handcrafted heuristics [63, 116, 97]" are a thesis, an unindexed journal paper and
    a paper with 6 citations, although Grace itself cites the 1438-citation review [96]
    in its design section. RI-DFA's MDFA series is 6 works with 11-62 citations each.
  - Very recent categories also get low-cited works: Grace B18.1 (0-115), Bingo I1.2
    (0-78).
  - Landmarks appear when the category is a broad field outside the paper's niche
    (LLMs and generative products in ByteCheckpoint I1.1; deep JSCC in Grace B26.2).
  - The authors' venue community beats the other field's landmarks (Grace B17.1 cites
    SIGCOMM/NSDI papers for super resolution).
  - Suggested rule: rank candidates by closeness to the paper's problem and community
    first. Take well-cited works first only for broad fields outside the paper's area.
  - Sure: fairly. 3 of the 4 papers with category brackets show niche picks; 43 of 104
    works have no count.

- **"technique: ... One work: its origin."** This holds for techniques with one
  introducing document (8 of 37 technique brackets). It fails for technique families.
  - Families are cited to the systems in the paper's own area that use them: "the
    Alias method" goes to KnightKing, Skywalker and Skywalker+ (Bingo B16.3); "a neural
    video codec (NVC)" goes to DVC, which Grace builds on (I5.3). 12 brackets are
    CLOSEST or OWN_POOL.
  - Others go to a book, overview or wiki page (5): Reed-Solomon to a 1999 book,
    fountain codes to MacKay's overview. Others go to topical instances (UEP, LTR).
  - 18 of 37 technique brackets have 2-4 works. Even ORIGIN brackets add the journal
    version or the key variant: "hierarchical and multilevel FEC [94, 95]", "vision
    transformers [ViT, ViViT]", "FHE [Gentry, BGV]".
  - The rule's escape ("a textbook, survey or well-known system may stand") covers the
    overviews but not the commonest choice: the works in the paper's own area (often in
    its pool) that use the technique.
  - Sure: fairly (3 papers; 21 family cases in Grace alone).

- **Step 3 "fact": "Its source is often a report or a web page."** In my papers, none
  of the 15 fact work-slots is a web page. All are papers or technical reports: the
  Llama 3 and DeepSeek-V3 reports, MegaScale, gSampler, FlowWalker, Ant Group's FAF,
  Fu et al. 2017, and the papers that proved a theorem. 11 of 15 are cited elsewhere in
  the same paper (baselines, flagship reports).
  - Web pages appear only for names without a paper, product instances and use-case
    list items.
  - Suggested rule: for a fact, search the paper's own pool and papers first; drop the
    "web page" hint, or keep it only for market or adoption numbers.
  - Sure: fairly for these 5 systems papers (4 papers, 11 facts).

- **A list of applications or domains gets "one 'category' slot per item"** (which
  means 2-5 representative works). The one slot per item is right; the kind and count
  of works are not.
  - In 15 of 17 such brackets, an item gets 1 or 2 works.
  - The works show use in that domain: blog posts (Grace I1.1, exactly 2 per domain),
    the adopter's own deployment paper (Femur B8.2-B8.3: Google, Uber, Apple, Meta), or
    one recent application paper (Bingo I2.5).
  - They are almost never in the paper's pool: 3 of 29 are cited elsewhere.
  - Suggested rule: for an application or adopter item, 1-2 works that document the
    use there.
  - Sure: medium (3 papers).

- **"Within a paragraph a work is cited once ..." and "a mere mention is cited only
  where the reader meets the name (first mention in the paper, in each further
  section)".** 3 of 5 papers re-cite a name at later mentions in the same section:
  - ByteCheckpoint B11.2 to B11.4 cite Megatron-LM, FSDP and DDP in three consecutive
    sentences of one paragraph;
  - Femur cites Pantheon at its name in I2.6, I3.2 and I8.1;
  - Grace cites GCC at B2.7 and B7.1, both in §2.1.
  Bingo and RI-DFA follow the rule. The rule is a defensible house style, and it is the
  owner's: I do not ask to change it. But a scorer should not count such author
  re-citations as the tool's misses.
  - Sure: certain about the data; the practice is a matter of style.

- **Step 2: "an unnamed object of 'compared to', 'unlike', 'in contrast to' ... in the
  paper's own claim" gets no slot.** Grace I11.3 cites one: "Different from other recent
  ML-based real-time video systems [115, 108, 107] that use ML-based rate adaptation
  ..., Grace uses ML to make the video codec itself resilient". The 3 works are cited
  nowhere else, and the phrase carries its own describing clause.
  - Suggested refinement: when the contrast object introduces works not yet cited and
    describes them ("that use ..."), it is a prior_work slot.
  - Sure: low to medium (1 case; I did not check uncited contrast sentences
    systematically in this task).

- **Trend or adoption sentence: "works are instances of it".** Only 1 of 3 trend
  sentences cites instances only (ByteCheckpoint I1.1: flagship models and products).
  Grace I1.1 cites one practitioner article that states the trend ("has become an
  integral part of our daily lives [29]") and then evidence per domain. Bingo I1.1
  cites a landmark (GraphSAGE), a topical paper and a GNN survey. Allow a work that
  states the trend as an alternative.
  - Sure: low to medium (3 sentences).

- **"Never a citation in the abstract, the conclusion"** (owner's rule, data only).
  ByteCheckpoint cites its baselines [58, 52] in both its abstract and its conclusion.
  RI-DFA's "Conclusion and future work" cites 9 works (NFA minimization, future
  combinations). Grace, Femur and Bingo have none there. No change asked.

### Cases the rules miss

- **A category keeps the same set of works throughout the paper.** Grace's 5 neural
  error-concealment works appear unchanged at I4.1, B12.1 and B17.1 (minus one); its
  3-work heuristics bracket at I4.1 and B12.1; Femur's PIR schemes at I2.1, I2.4 and
  B1.3; the streaming-codes pair at Grace I3.2 and B10.3. The tool should remember the
  works it chose for a category and reuse them at the category's next appearance,
  instead of searching again and returning a different set.
  - Sure: fairly (2 papers, at least 6 repeats).

- **The quantifier fixes the count of a prior-work phrase.** "two recent projects"
  gets exactly 2 (Bingo I3.5); "Some ... [32], while others ... [58, 52]" gets 1 and 2;
  "Others, e.g., [x]" and "prior experimental studies ..., e.g., [x]" get 1 (RI-DFA I3.9,
  I3.6). No prior-work group has more than 4 works (13 brackets, 5 papers).
  - Suggested rule: a stated number gives exactly that many; "e.g." with no number gives
    1-2; otherwise up to 4 in the introduction.
  - Sure: fairly.

- **"Recent" is relative.** 14 brackets anchored on "recent(ly)" have works aged 0-9
  years (median 3; 13 of 31 at 2 years or less). It marks the newest item of a list
  ("and more recently, streaming codes [2023, 2017]" after 1997-2005 codes, Grace I3.2;
  "recent ones based on DNNs" aged 5-7, B10.3). A tool that requires works of the last
  2 years for "recent" would reject what authors chose.
  - Sure: medium (2 papers).

- **The field sets the age.** The LLM-systems paper has a median age of 2 years (62 of
  84 at 2 years or less); the automata paper 16 years (20 of 25 older than 10). A fixed
  recency preference is wrong for one or the other. This supports "best fit first"
  over any recency quota.
  - Sure: fairly.

- **Classic named algorithms: the canonical reference, not the historical first.**
  GCC is cited to the 2016 analysis paper, B+tree to Bayer 1972 "Symmetric binary
  B-trees", personalized PageRank to a 2003 Stanford report, Reed-Solomon to a 1999
  book. `origin_check` should accept the reference the field uses (canonical paper,
  standard document, official page), or it will refuse the authors' own choices.
  - Sure: medium.

- **Textbook techniques are explained bare and cited only where a claim about them is
  made, then to the systems that use them.** Bingo §2.3 explains the alias method, ITS
  and rejection sampling with no citation (B11-B13). It cites only in §3, at the claims
  about their update cost (B16.3-B16.5), to KnightKing, Skywalker, NextDoor, C-SAW and
  gSampler. This partly conflicts with "the technique is cited where its paragraph
  first names it".
  - Sure: low to medium (1 paper).

- **Practice claims are evidenced by the authors' own company papers.**
  ByteCheckpoint cites its own MegaScale in 10 I/B brackets ("frequent failures",
  "optimization techniques", "12,288 GPUs"); QSync and Lyra back "GPU quota
  fluctuates". This supports listing the authors' own papers in prompts. It suggests
  also offering them as candidates for claims about practice, not only for names.
  - Sure: medium (1 paper heavy, 2 light).

- **A numeric range may combine several sources:** "inflate by 10%-50% [64, 99, 74,
  42]" (Grace B11.6). The rule "a fact: 1" undercounts this, which is safe; it could
  list the extra sources in the report.
  - Sure: low (1 case).

### Rules my papers confirm

- Name: one work, the introducing paper or the official page. 55 of 57 name brackets
  have one work; all 57 give the reference for that name; 6 of 59 works are
  documentation pages or repos (DCP, MCP, veScale, Redis).
- Authors named: one work (Bingo I1.4 "Gong et al's paper", B6.6 "Cochez et al").
- Described study: one work (4 of 4: "The earliest approach", "Later research",
  "Others, e.g.,", "Recent work").
- Claim: 1-3 works that state it (27 of 28; 14 have one). Surveys are rarely the source
  (1 of 28).
- Fact: one source that states the number (9 of 11 have one work; 10 of 11 are the
  document that states it). A number about a named system rides on the name (Femur
  I2.6 "Pantheon [x] takes 1.15 seconds"; Bingo I1.4).
- Prior-work phrase: the works the paper discusses elsewhere (19 of 27), best fit
  (same-problem systems) first, at most 5 (the maximum seen is 4).
- Precedent: exactly the work followed (RI-DFA B1.1).
- Inline lists get one bracket per item: ByteCheckpoint I1.1 has 7, Grace I1.1 5,
  Femur B17.2 4, Bingo I2.5 5.
- Household names except when built on: Redis is cited because Femur is integrated into
  it (I8.3).
- Category count: 2-5 in 22 of 35 brackets, up to 7 in the introduction (maximum seen
  7, Femur I2.1). Femur's background also has 6 twice, and 1 occurs 9 times as one
  product per item, which the per-item rule covers.
- Category cited again at its first appearance in each section: Femur's PIR set
  (I2.1, then B1.3); Grace's error-concealment set (I4.1, then B12.1).
- One-click caps (3 for a claim, 5 or 7 for examples, 7 per spot) sit at or above every
  human count seen: 5 for a claim once, 7 for a category, 4 for a list item.
