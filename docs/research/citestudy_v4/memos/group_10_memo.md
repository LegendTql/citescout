# Group 10 memo: Task RELATED (related-work sections)

Papers (6, every `R..` sentence labelled):

| file | paper | R sentences | cited | brackets | citations | distinct works |
|---|---|---|---|---|---|---|
| 2507.02129 | latent-diffusion compression (SC 2025, author-year style) | 29 | 14 | 16 | 21 | 20 |
| 2407.20045 | NegotiaToR (SIGCOMM 2024, author-year style) | 26 | 7 | 12 | 19 | 16 |
| 2506.02634 | KV$ cache in the wild (ATC 2025) | 19 | 10 | 12 | 55 | 42 |
| 2308.00852 | Cassini (NSDI 2024) | 46 | 10 | 19 | 38 | 35 |
| 2501.14417 | DeepServe (ATC 2025) | 31 | 18 | 22 | 42 | 31 |
| 2407.16990 | RegenHance (NSDI 2025) | 19 | 12 | 19 | 45 | 32 |
| total | | 170 | 71 | 100 | 220 | 176 |

How often each role is cited:

| role | cited | uncited |
|---|---|---|
| PRIOR | 55 | 9 |
| FIELD | 6 | 4 |
| TECH | 5 | 6 |
| WORLD | 2 | 3 |
| PROBLEM | 1 | 5 |
| OWN_CLAIM | 2 | 27 |
| VERDICT | 0 | 14 |
| OWN_IDEA, OWN_OBS, ROADMAP, EXAMPLE | 0 | 11 |
| OTHER (paragraph labels, taxonomy line, captions) | 0 | 20 |

Why a cited sentence is cited: ORIGIN 41, EXAMPLES 22, EVIDENCE 6, PRECEDENT 1,
CONTRAST 1. Why an uncited one is not: OWN 58, FORWARD 24, COVERED 10, COMMON 3,
REPEAT 2, MISSING 2.

## 1. How a paragraph is built, and which sentences carry citations

The usual order is: a run-in label, then a topic sentence for the category, then 1-5
sentences that each describe one work ("Name [x] does ..."), then a verdict on the
work or the group, then a positioning sentence ("In contrast, we ..."). Citations go
almost only on the single-work sentences and, in half of the papers, on the topic
sentence.

- **The run-in label ("Matching algorithms.", "Scheduling.") is never cited: 0 of 14,
  in the 4 papers that use labels.** SC'25 uses subsection headings instead, and
  RegenHance uses neither.
- **The topic sentence depends on the paper's style: there are two styles, and each
  paper keeps to one of them.** I counted 24 topic sentences; 10 are cited.
  - Style A (KV$, Cassini, DeepServe): the topic sentence carries one large bracket for
    the whole group. 8 of their 10 topic sentences are cited. Examples: "Reusing KV$
    ... has been widely studied [28, 62, 16, 17, 68, 61] and used in commercial LLM
    serving [39, 18, 2, 36]" (KV$ R1.2); "A large number of systems and techniques have
    focused on ... [12 works]" (Cassini R2.2); "Efficient scheduling is critical for
    improving the performance of serving systems [10 works]" (DeepServe R4.2).
  - Style B (SC'25, NegotiaToR, RegenHance): the topic sentence defines the category
    and has no citation. The next sentence brings the instances. Only 2 of their 14
    topic sentences are cited. Examples: "Rule-based compression methods rely on
    mathematical models to reduce data size ..." (SC'25 R2.1); "There are also other
    practices for using request-grant based or receiver-driven algorithms in DCNs."
    (NegotiaToR R2.1); "Selective inference, also called frame/image filtering, filters
    similar frames/images out ..." (RegenHance R3.1). These are the bulk of the 24
    FORWARD labels.
- **A single-work sentence names the work first and puts one citation right after the
  name.** I found 41 ORIGIN sentences; 46 of their 49 brackets hold one work, and 39 of
  the 41 sentences have the bracket in mid-sentence directly after the name, e.g.
  "ZFP [Fox et al. (2020)] compresses data by ...", "Turbo [68] seeks the same goal
  ...".
- **Verdicts are never cited (0 of 14).** When a verdict is fused into the sentence
  that describes the work, that sentence keeps the work's citation (4 cases): "PULSE
  [Benjamin et al. (2020)] ensure performance, but raise scalability concerns ..."
  (NegotiaToR R4.2); "DDS [44] iteratively detects ..., but its twice cross-network
  transmission ... imports too much delay" (RegenHance R3.4).
- **Positioning sentences are cited in only 2 of 29** (see 4).
- **Size of a bracket:**
  - A name gets 1 work.
  - A category gets 2-15 works per bracket. Of the 24 category brackets that hold 2 or
    more works, the median is 4 and 8 hold more than 5 (6, 7, 8, 8, 10, 12, 12, 15).
  - A whole sentence holds up to 19 works (KV$ R3.2: 15 + 4).

## 2. The topic sentence for a category

- **When cited, a topic sentence holds 2-19 works (median 9).** The ten counts are 2,
  3, 4, 7, 8, 10, 10, 10, 12 and 19. A group bracket placed in the second sentence of
  a paragraph instead holds 3, 4 or 12 works.
- **Which works go in the bracket: two patterns.**
  - **(a) The paragraph's own works plus a few more (3 cases).**
    - KV$ R2.2 "Emerging works [58, 67, 30, 11]" holds the 3 works described next
      plus PyramidKV, which is never described. KVQuant is described next but is not
      in the bracket.
    - DeepServe R4.2 holds the 5 schedulers described next plus 5 systems the paper
      discusses elsewhere (vLLM, SGLang, Splitwise, DistServe, Mooncake).
    - DeepServe R5.3 "Recent work on model autoscaling [4, 18, 27, 49]" holds the 2
      works described next plus 2 others. Llumnix is described next but is not in it.
  - **(b) A broad field bracket that shares (almost) no works with the ones named
    afterwards (6 cases).**
    - Cassini R2.2: none of its 12 works is among the 6 schedulers named in the next
      sentence ("Relevant to this paper, several papers ...; e.g., Gandiva [61],
      Themis [35], ..."). The broad set is loose: Genet and Trio are in it, and one
      paper is listed twice (19 and 20).
    - Cassini R5.2: of its 10 works, only CLOPT comes back in R5.5.
    - KV$ R1.2, R3.2 and R4.2, and DeepServe R2.2, have no single-work sentences after
      them at all.

    So pattern (b) works as a funnel: first the field with its well-known works, then
    the works closest to the paper, each at its name.
- **When a sentence names 2-3 sub-categories, each one gets its own bracket, every
  time: 9 sentences in 5 papers, with no counter-example.**
  - "Proposals use a hybrid packet-switched network [5 works] or multi-hop routing [4
    works]" (NegotiaToR R3.4).
  - "continuous learning [74, 60], model switching [59, 95], and model merging [71, 55]"
    (RegenHance R4.3).
  - "server-feedback accurate configuration setup [101, 56, 69, 103] or fast autonomy
    by video source (camera) itself [65, 91, 45, 89]" (RegenHance R2.3).
  - "general-purpose caching policies [15] or specific domains [4]" (KV$ R3.2).
- **An instance list gets one bracket per name, not one bracket after the list: 9
  sentences, with 1 exception.** Examples: "Gandiva [61], Themis [35], Pollux [45],
  Tiresias [21], Shockwave [67], and Optimus [43]" (Cassini R2.3); "KServe [21], AIBrix
  [6], NVIDIA Dynamo [30], and LeaderWorkerSet (LWS) [26]" (DeepServe R2.4). The
  exception is "AWS SageMaker and Azure ML [28]" (DeepServe R2.3), and that reference
  is wrong (it is MinIO).
- **Where the bracket goes in a category sentence.** It sits right after the category
  phrase when the sentence goes on (13 of 22 EXAMPLES sentences), e.g. "Conditional
  diffusion models [Voleti et al. (2022), Zhan et al. (2024)], in particular, have
  been explored ...". It sits at the end in the "X has been widely studied [...]"
  form (9).
- **A trend sentence with no instances is either backed by surveys or left bare (1
  case each).** "Diffusion models have recently achieved remarkable progress in image
  generation tasks [Croitoru et al. (2023), He et al. (2025)]" cites two surveys
  (SC'25 R4.1). "Machine learning techniques have recently demonstrated strong
  potential in lossy compression" has no citation; examples follow (SC'25 R3.1).

## 3. A sentence describing one work, and the sentences after it

- **The describing sentence cites the work once, at its name** (41 sentences; see 1).
- **Follow-up sentences about the same work are not cited again: 22 of 26.** This holds
  whether the work is named again or referred to by a pronoun.
  - Muri is cited in R3.2, then named in R3.3, R3.4, R3.5, R3.7 and R3.8 with no
    citation (Cassini). Synergy follows the same pattern in R3.13-R3.14.
  - "the workshop paper" appears in R6.3-R6.7 with no citation (Cassini).
  - "ByteScheduler overlaps compute and communication operations within a training job,
    while Syndicate ..." (Cassini R5.4).
  - "This approach allows Opera to deliver low mice flow FCT in the order of tens of
    microseconds ..." (NegotiaToR R3.6). This one states a number that comes from
    Opera, still without a citation.
- **The 4 follow-ups that do cite again each take something new from the work:**
  - a quote used as evidence for a verdict: "Muri [66] states this limitation: '...'"
    (Cassini R4.1, a footnote);
  - a comparison: "Our NPU-fork mechanism is similar to BlitzScale [49] but differs
    ..." (DeepServe R5.6);
  - one detail, taken from one of two works cited together just before: "e.g., the
    backbone [71]" (RegenHance R4.6);
  - author-year style, where a work from a group bracket becomes the grammatical
    subject: "For instance, [Minnen et al. (2018)] combines ..." (SC'25 R3.3).
- **A work that sits in a topic or group bracket is cited again at its name when it
  gets its own sentence: 11 of 11 works.** This happens in KV$ R2.3-R2.5, DeepServe
  R4.3-R4.7 and R5.4-R5.5, and NegotiaToR R3.5 (Opera, which is also in R3.4's
  bracket).
- **"Origin" often means a representative paper, not the first one.**
  - SC'25 cites ZFP with a 2020 stability paper in related work, but Lindstrom 2014 in
    the intro and the evaluation.
  - SC'25 cites SZ with the 2018 version paper, and DPCM with a 2012 application paper.
  - DeepServe cites LightLLM with a 2025 light-sensing paper that only shares the name.
    This is a real miscitation caused by the name collision.

## 4. Positioning sentences ("Unlike these, we ...")

- **Positioning sentences are not cited: 27 of 29.** Examples: "In contrast, NegotiaToR
  aims to achieve on-demand scheduling ..." (NegotiaToR R4.4); "Cassini's contribution
  is complementary to these approaches ..." (Cassini R2.6); "Differing from it,
  RegenHance boosts the enhancement method ..." (RegenHance R3.6); "Our work is
  orthogonal to optimizations other than KV$ cache." (KV$ R4.3). Every sentence built
  on "In contrast" / "Unlike" / "Differing" / "key difference" (9) is bare.
- **The 2 cited positioning sentences:**
  - The sentence's object is a line of work that nothing else in the paragraph cites:
    "We continue the line of research in optimizing the performance of LLM serving
    systems [8 works]" (KV$ R4.2, the paragraph's only citation). Compare "We continue
    this line of research ..." (KV$ R3.3), which is bare because the previous sentence
    carries the bracket.
  - The sentence names the closest work for a comparison: "similar to BlitzScale [49]
    but differs ..." (DeepServe R5.6), even though BlitzScale was cited one sentence
    earlier. The same paper does not do this in R3.8: "MTE uses RDMA by default, while
    FlowServe uses ..." names MTE without a citation, two sentences after citing it.
    So re-citing the compared work happens about half the time.

## 5. How much of related work repeats the introduction

- **Only 40 of the 176 distinct related-work works (23%) are also cited in the
  intro.** Per paper: 0/20 (SC'25), 11/16 (NegotiaToR), 6/42 (KV$), 7/35 (Cassini),
  2/31 (DeepServe), 14/32 (RegenHance).
- **By sentence:** of the 71 cited sentences, 48 cite no intro work, 11 cite some, and
  12 cite only intro works.
- **Related work adds many works cited nowhere else: 108 of 176 (61%) as far as the
  packs show.** Per paper: 16, 2, 26, 25, 21, 18. This is an upper bound, because the
  packs show only part of each body. For KV$, the reference list confirms 11 entries
  as "Cited by: §5" only.
- **Two papers mostly reuse the intro's works:**
  - NegotiaToR: R3.4's 8 works are exactly the intro's list of reconfigurable DCNs.
  - RegenHance: R4.3 repeats the intro's three groups (merging, updating, switching)
    with the same 2 + 2 + 2 works.
- **Four papers mostly add new works:**
  - SC'25: none of its related-work works are from the intro.
  - KV$: 36 new, including 15 classic cache-eviction papers from 1993-2024.
  - Cassini: 28 new.
  - DeepServe: 29 new.
- **It also works the other way: most intro works never reach related work.**
  NegotiaToR leaves out 25 of its 36 intro works and RegenHance 36 of 50; those are
  the intro's citations for claims and facts (camera counts, market reports, Moore's
  law).
- **A paper's most relevant intro work can be missing from its related work.**
  DeepServe cites ServerlessLLM [10] in the intro and background, but not in its
  "Serverless Infrastructure" or "Scaling Optimizations" paragraphs. Those paragraphs
  cite older serverless ML-inference systems instead.

## Concrete tests for a tool in related work

1. **Run-in label** (a short noun phrase ending in "." with no verb, or a
   "Difference with prior ..." heading line): never cite (0 of 14).
2. **"Name [x] verb ..."**: one work, right after the name. A later sentence that names
   the same work again, or refers to it with it / its / this approach: no citation,
   unless it quotes the work, compares a part of the paper with it, or takes a specific
   detail from it (22 bare, 4 cited).
3. **A work that sat in a group bracket and now gets its own sentence**: cite it again
   at its name (11 of 11).
4. **A list of instances** ("such as A, B and C"): one bracket per name (9 of 10).
5. **Named sub-categories joined by "or/and"**: one bracket per sub-category (9 of 9).
6. **Topic sentences of the form "X has been widely/extensively/long studied", "A
   large number of systems ...", "X is critical for ..."**: a group bracket. Authors
   put 4-19 works there; a tool limited to 5 should write 5 and report the rest.
7. **Topic sentences that define a category** ("X does Y by Z") and are followed by
   cited instance sentences: leave bare (FORWARD). Half the papers do this every time.
8. **Verdicts ("These methods ... but ...") and positioning ("In contrast, we")**: no
   citation (14 + 27 bare). Exception: "We continue the line of research in X" where
   nothing in the paragraph cites X yet.
9. **Facts in related work that nobody measured**: "today's deployed traffic cameras
   cost only $40 to $200, equipped with a single-core CPU" (RegenHance R1.3) has no
   source, so it should go to the author report. Field claims that repeat an intro
   claim are left bare in related work (NegotiaToR R4.1, RegenHance R1.1).
10. **Paragraph labels, captions and roadmap lines ("In this section, we review ...")
    inside related work**: never cite (Cassini R7-R9 are figure captions that leaked
    into the section).

## Part C: comparison with the tool's current rules (revision 1)

### Rules my papers contradict, or cases the rules miss

- **Rule: "Within a paragraph a work is cited once unless a later sentence takes a new
  claim from it."**
  - What my papers do: a work that sits in a topic or group bracket is cited again at
    its own name as soon as a sentence describes it. This happened for 11 of 11 works
    in 3 papers.
  - Evidence:
    - KV$ R2.2 "Emerging works [58, 67, 30, 11]", then "StreamingLLM [58] ...", "H2O
      [67] ...", "InfiniGen [30] ...".
    - DeepServe R4.2 cites 10 works, then "Orca [46]", "Sarathi [1]", "FastServe
      [43]", "MuxServe [9]", "MemServe [11]". R5.3 then R5.4-R5.5 do the same.
    - NegotiaToR R3.4, then "For instance, Opera [Mellette et al. (2020)]".
  - What to change: if the rule is applied literally, the work counts as "already
    cited in the paragraph" and its name goes bare. It should say that a group bracket
    does not use up a work: the sentence that names and describes it cites it again.
  - Confidence: high.
- **Rule conflict on the paragraph's topic sentence.** Two rules disagree here: "a
  general sentence whose instances the next one to three sentences give → none", and
  "prior_work ... when it introduces works the paragraph has not named yet → a slot".
  - What my papers do: the wording decides.
    - Explicit prior-work phrases are cited in 11 of 13 cases even when the instances
      follow: "Emerging works ...", "A number of studies ...", "Recent work on model
      autoscaling ...", "has been widely studied / has long been studied in the
      literature ...", "A large number of systems and techniques ...", "recent works
      [..] propose". The 2 bare ones are both in NegotiaToR ("There are also other
      practices ...", "... has also seen similar approaches").
    - Definitional category sentences are bare in 12 of 13 cases when instances follow:
      "Rule-based compression methods rely on mathematical models ...", "Selective
      inference, also called frame/image filtering, filters ...", "Video compression
      saves bandwidth resources by adjusting ...".
  - What to change: add that tie-break. Explicit prior-work wording gets the slot;
    a sentence that defines a category, with cited instances after it, gets none.
  - Confidence: medium-high. Three papers follow the first style and three the second.
- **Rule: "category: 2-5 representative works, up to 7 ... in related work"; "never
  more than 7 per spot or 15 citations in one sentence".**
  - What my papers do: related-work category brackets are larger.
    - Of 24 category brackets holding 2 or more works, 8 hold more than 5 and 6 hold
      more than 7 (8, 8, 10, 12, 12, 15).
    - Cited topic sentences hold 2-19 works, median 9.
    - KV$ R3.2 has 19 in one sentence (15 + 4).
  - What to change: nothing. Raising the limit to 7 in related work points the right
    way. Writing 7 at most and listing the rest in the report is conservative but
    defensible.
  - Confidence: medium (it is a policy limit, not an error).
- **Rule: prior_work works are "the works the paper names or cites elsewhere on that
  topic; search results only when there are none".**
  - What my papers do: in related work this pool is thin.
    - 108 of 176 related-work works (61%, an upper bound) are cited nowhere else in
      the paper.
    - Broad field brackets have almost no counterpart in other sections: Cassini R2.2
      (12 works), KV$ R3.2 (15 classic eviction policies), DeepServe R2.2 (7
      serverless-inference systems).
    - When the bracket is drawn from the paper's own works, those works are the ones
      the same paragraph describes next (3 cases).
  - Risk: a tool that fills a broad topic bracket from the paper's other citations
    would put in the closest works. Cassini's broad bracket (R2.2) shares no work with
    the 6 schedulers it names one sentence later.
  - What to change: in related work, take the pool from the same paragraph's named
    works first; for a broad "field" phrase, search for well-known works.
  - Confidence: medium.
- **Missed case: a roadmap or taxonomy sentence that names the categories of the
  sections that follow.**
  - Examples: "Broadly, lossy compression methods fall into two categories:
    traditional method and learning-based method." (SC'25 R1.3); "we review related
    work in four key areas: serverless infrastructure, serving engines, scheduling,
    and scaling" (DeepServe R1.1).
  - What authors do: both are bare (2 of 2). The categories are cited in their own
    paragraphs.
  - Why the rules miss it: Step 1 says "Inside such a sentence only an outside name,
    technique or category gets a slot", and the list rule gives "one slot per item"
    to approaches that have their own literature. Together they would put 2 and 4
    slots in these sentences.
  - What to change: in a roadmap or taxonomy sentence whose items become the following
    paragraphs or subsections, put no slots.
  - Confidence: medium.
- **Missed case: a positioning sentence whose object introduces a line of work.**
  - Example: "We continue the line of research in optimizing the performance of LLM
    serving systems [8 works], with a particular focus on ..." (KV$ R4.2) is cited, and
    it is its paragraph's only citation. "We continue this line of research ..." (KV$
    R3.3) is bare because the sentence before carries the bracket.
  - Why the rules miss it: they give a prior_work slot to a verdict *subject* that
    introduces earlier work, but say nothing about the *object* of an own claim.
  - What to change: an own claim whose object introduces earlier work that the
    paragraph has not cited yet gets one prior_work slot.
  - Confidence: low-medium (1 clean case and 1 contrast case).
- **Rule: "a category is cited again at its first appearance in each section", which
  applied to trend sentences means citing them again in related work.**
  - What my papers do: field and trend claims that the intro already backed are bare
    when related work restates them in its opening.
    - "With recent advancements in fast switching hardware featuring nanoseconds
      reconfiguration delay, opportunities have been seen ..." (NegotiaToR R4.1). The
      intro and background cite 4-8 works for this.
    - "Video analytics is facilitated by the advances of deep learning." (RegenHance
      R1.1). The intro cites 6 works for this.
  - Categories of prior work, by contrast, are cited again in related work (NegotiaToR
    R3.4, RegenHance R4.3, which use the same works as the intro), as the rule says.
  - Confidence: low (2 cases).
- **Rule: a bare value judgement or necessity gets no citation.**
  - Confirmed twice: SC'25 R1.1 "... widely recognized as one of the most effective
    approaches ...", RegenHance R1.1.
  - One exception, where a necessity is the paragraph's topic sentence in a paper that
    cites its topic sentences: "Efficient scheduling is critical for improving the
    performance of serving systems [10 works]" (DeepServe R4.2).
  - Confidence: low.
- **The named object of a comparison, cited one or two sentences earlier, is cited
  again in about half of the cases.**
  - Cited again: "similar to BlitzScale [49] but differs ..." (DeepServe R5.6).
  - Not cited again: "MTE uses RDMA by default, while FlowServe ..." (DeepServe R3.8).
  - The current rule (no second citation in the paragraph) matches 1 of 2. No change
    needed.
  - Confidence: low.
- **Origin of a named system: what authors pick, and what that means for scoring.**
  - Authors often cite a later or representative paper rather than the first one:
    ZFP with a 2020 stability paper (Lindstrom 2014 in the intro and evaluation), SZ
    with the 2018 version, DPCM with a 2012 application, MPEG with a 2021 overview.
    That is 4 of 7 named items in SC'25's rule-based paragraph. When scoring against
    authors, any paper about the same named system should count as a match.
  - There is one miscitation caused by a name collision: "LightLLM [13]" is a 2025
    light-sensing paper whose title contains "LightLLM" (DeepServe R3.4). There is also
    one wrong entry: "Azure ML [28]" points to MinIO.
  - These confirm that `origin_check` is needed ("the name standing in a title is not
    enough").
  - Confidence: high on the value of origin_check, medium on the scoring note.
- **Missed case, placement in author-year style papers.** In SC'25 the bracket itself
  is the subject of 3 sentences that describe a study: "For instance, [Minnen et al.
  (2018)] combines ...", "[Li et al. (2024d)] extend ...". With natbib this is
  `\citet` in subject position, not `\cite` after a name. Low priority.

### Rules my papers confirm

- **A topic label is never cited:** 0 of 14 run-in labels.
- **Verdicts on prior work are never cited:** 0 of 14. When a verdict is fused into
  the sentence that describes the work, only the name's citation stays (4 cases:
  NegotiaToR R4.2 and R4.3, RegenHance R2.3 and R3.4).
- **A sentence that goes on describing a work named earlier in the paragraph gets no
  citation:** 22 of 26 are bare. The 4 that cite again each take something new: a
  quote used as evidence (Cassini R4.1, a footnote), a comparison (DeepServe R5.6), a
  specific detail (RegenHance R4.6), and the subject of an author-year sentence (SC'25
  R3.3).
- **Phrases pointing back to works already cited get no citation** ("these methods",
  "such approaches", "they", "existing systems"): about 13 sentences, all bare.
- **A list of names gets one slot per name:** 9 of 10. The exception, "AWS SageMaker
  and Azure ML [28]", has a wrong reference.
- **Sub-categories joined by "or/and" get one slot each:** 9 of 9 sentences.
- **Own claims, positioning, roadmaps and the introduction of a list get no citation:**
  27 of 29 OWN_CLAIM, 3 of 3 roadmaps. The two exceptions are covered by the missed
  case on positioning above and by the comparison bullet.
- **A named work is cited again at its first mention in a further section:** every
  work named in related work is cited there, even when the intro already cited it
  (ProjecToR, Opera, PULSE, Sirius, DDS, Turbo, SGLang, MemServe, ...).
- **A number about a named system rides on the name's citation:** NegotiaToR R3.6
  ("tens of microseconds" from Opera, with no second citation) and KV$ R2.6 (KVQuant's
  3-bit result inside the name's sentence).
- **A claim gets 1-3 works that state it:** RegenHance R1.2 (an industry measurement
  study) and R4.2 (a system paper that shows data drift), 1 work each.
- **A practice is treated as a category with systems that do it:** KV$ R1.3
  "production systems only treat cache hits by prefix matches [7: the systems and
  product docs]".
- **A trend or adoption sentence cites instances of the class:** KV$ R1.2 cites 6
  systems and 4 product pages. One trend sentence cites 2 surveys instead (SC'25
  R4.1).
- **A precedent cites exactly the works followed:** "following seminal lines of work
  [20, 42, 19]" (DeepServe R3.7) uses 3 of the 4 RPC works its design section follows.
- **Footnotes are cited:** Cassini R4.1.
- **A caption with no outside name gets nothing:** Cassini R7.1-R9.1, captions that
  leaked into related work.
- **The unnamed object of "unlike" gets no citation:** "Unlike the mesh connections of
  the scheduling logic for ports inside a switch, ..." (NegotiaToR R1.4).
- **A fact the authors did not measure goes to the report:** RegenHance R1.3 ("traffic
  cameras cost only $40 to $200, equipped with a single-core CPU") has no source, so
  only the author can supply one.
