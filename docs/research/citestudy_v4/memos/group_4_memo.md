# Group 4 memo: Task INTRO (introductions and background)

Papers (4), read whole:

| file | paper | I sentences (cited) | B sentences (cited) | works in cited brackets |
|---|---|---|---|---|
| 2508.02309 | PUSHtap, ASPLOS 2025 (PIM-based HTAP) | 71 (12) | 81 (17) | 54 |
| 2310.09699 | Soroush, NSDI 2024 (max-min fair allocation) | 48 (10) | 74 (15) | 62 |
| 2212.12842 | SoC Cluster, ATC 2024 (measurement study) | 72 (17) | 0 (section 2 is "design") | 36 |
| 2407.14538 | Alea-BFT, NSDI 2024 (async BFT) | 37 (13) | 0 (section 2 is related work) | 27 |
| total | | 228 (52) | 155 (32) | 179 |

So 84 of 383 labelled sentences carry a citation (22%). Of the 299 uncited ones I coded
210 OWN, 44 COVERED, 24 COMMON, 9 FORWARD, 4 REPEAT, 4 GENERIC, 2 HOUSEHOLD, 1 HEDGED,
1 MISSING. 55 of the labelled sentences are figure or table captions (PUSHtap 33,
Soroush 20, SoC 2); 3 of them are cited. Why-codes of the 84 cited sentences: EVIDENCE
27, EXAMPLES 23, ORIGIN 14, USE 9, NUMBER 6, BASELINE 2, CONTRAST 1, POINTER 1,
PRECEDENT 1. Works per sentence: 1 in 40 sentences, 2 in 20, 3 in 14, 4 in 2, 5 in 3,
6 in 2, 7 in 2, 8 in 1. 51 of 84 cited sentences put at least one bracket somewhere
other than the sentence end (after a name, after a group noun, inside a parenthesis).

The authors judged a sentence by what in it comes from outside, not by its role. 14 of
the 103 OWN_CLAIM / OWN_IDEA sentences are cited, each because it contains an outside
piece: a building block, an embedded claim, a compared group, or a third-party fact.

## 1. Trend and adoption sentences

I found 18 sentences that state importance, a trend, adoption or history: 13 cited, 5
bare. What they cite depends on what kind of trend it is.

**R1.1. A trend in research activity ("there has been extensive research on X", "recent
works present X", "several other protocols appeared") cites instances, and the instances
are the paper's own pool.** 4 of 4 such sentences, in 4 of 4 papers, cite 5-8 works,
the largest brackets in these introductions:
- PUSHtap I1.2 "There has been extensive research and design for HTAP [6 works]": the 6
  systems the next paragraph spreads over its three design categories (2+2+2).
- Soroush I2.1 "Recent works present fair allocators in settings such as WAN traffic
  engineering [17, 30, 34, 38] and GPU scheduling [14, 42, 56]": 7 works, 4 of them the
  evaluation baselines.
- Alea I3.5 "Since its publication, several other protocols appeared [26, 54, 29, 36, 25,
  27, 20, 35]": 8 works, exactly the ones related work then lists.
- SoC I2.9 "Past efforts mainly focused on software optimizations [60, 65, 74, 67, 88]":
  all 5 re-listed under the related-work categories.

**R1.2. A trend or importance claim about the world (energy matters, edge is emerging,
services are shifting, industry adopts X) cites 1-2 documents that state it: a landmark
position paper, a vision report, a survey, an industry announcement or press release.
These are not instances.** 6 sentences in 3 papers:
- SoC I1.1 "Energy efficiency has become a crucial factor in the design and operation of
  data centers [43]" (Barroso and Hoelzle 2007, the energy-proportionality paper).
- SoC I4.4 "... the ongoing trend of software services shifting towards disaggregation
  [58]" (the Berkeley View on serverless).
- SoC I2.11 "... we are on the eve of its inauguration [78, 29]" (a position paper plus a
  Verizon/AWS press release).
- Alea I4.5 "This protocol is widely adopted by the blockchain community [6]" (the
  industry consortium's announcement).
- Alea I3.1 "Recently, researchers picked up ... asynchronous BFT protocols [9]" (a 2003
  survey of the line; the recent instances follow two sentences later in I3.4/I3.5).
- Soroush B1.1 "Faster workload dynamics [4] and higher availability requirements [45]
  have made fast resource allocation a necessity" (one paper per driver).

**R1.3. "X is commonly used / widely adopted" for a specific technique can go either
way: deployed systems that use it, or a document that states it.** Soroush I4.2
"commonly used in practice [30, 34, 39, 56]" cites four deployed systems. Alea I4.5
cites one announcement. 1 case each.

**R1.4. A history sentence gets one landmark per era, each bracket at its era phrase.**
Alea I1.1 "... in the 1980s [34] ... in the late 1990s [16], and more recently ...
blockchains [55]". 1 case.

**R1.5. A coined paradigm gets the document that coined the term.** PUSHtap I1.1 (HTAP,
the Gartner 2014 report), with the bracket at sentence end. 1 case.

**R1.6. When a trend sentence lists no instances, the authors leave it bare in 5 of 18
cases (3 of 4 papers).** The common features: it is the opening generic of the paper or
paragraph, the technique is household in the field, or the next sentence or paragraph
supplies the instances.
- Soroush I1.1 "Multi-resource fair allocators have become essential for cloud
  operators ..." is bare; the instances come in I2.1.
- SoC I2.1 "Edge clouds ... are becoming integral to daily life." and I2.2 are bare.
- PUSHtap I4.1 "Memory interleaving is ubiquitously employed to improve CPU's memory
  bandwidth." and B4.1 "MVCC is a widely used concurrency control method ..." are bare.

So for a trend sentence that names no instances there are three outcomes. A research
trend still gets instances, from the paper's own pool (4 of 4). A world or industry trend
gets a document that states it (6 of 6, never instances). A generic opener about the
broad area, or about a household technique, stays bare (5).

## 2. Unnamed groups of earlier work

11 group phrases are cited and 7 are bare.

**R2.1. The count depends on the kind of group.**
- A broad line of research gets 5-8 works: PUSHtap I1.2 (6), Soroush I2.1 (7), SoC I2.9
  (5), Alea I3.5 (8), and Soroush I10.2 (7, the same set as I2.1).
- The set of methods the paper competes with gets exactly the baselines, 3 works,
  repeated identically each time: Soroush I7.2 "today's exact [17, 56] or approximate
  solutions (... [30])", B2.1 "Efficient and fair solvers [17, 30, 56]", B5.3 "faster than
  previous solutions [17, 30, 56]".
- A narrower category gets 1-5: PUSHtap B1.1 (3, a subset of the 5 in I3.1); Soroush
  B1.3 (5); Soroush B24.2 "single-path solutions [36]" (1, the baseline).

**R2.2. The works are the ones the paper discusses elsewhere.** In the four broad-line
brackets, 24 of 26 works recur in related work or evaluation. The exceptions are
BLASTSHIELD in Soroush (I2.1 and I10.2 only) and HyPer in PUSHtap (I1.2 and I2.2 only).
In the three competitor brackets, every work is a baseline (Danna, SWAN, Gavel each time). Soroush B1.3 "Prior work ([4, 45, 55,
66] in TE or [56] in CS) fails ...": 4 of 5 recur elsewhere.

**R2.3. When the phrase names sub-settings, there is one bracket per sub-setting,
placed after each.** 5 cases in 2 papers: Soroush I2.1 (TE | GPU), I7.2 (exact |
approximate), B1.3 (TE | CS), B20.1 "in traffic engineering (TE) [30, 34] and cluster
scheduling (CS) [56, 22, 25]"; Alea I6.2 "as previously done in the crash [39] and
Byzantine [53] models". Multi-claim sentences do the same per component (Soroush B1.1).

**R2.4. The bracket goes right after the group noun, usually mid-sentence.** 9 of 11
cited group phrases: Soroush B1.3 "Prior work ([..]) fails", B2.1 "Efficient and fair
solvers [17, 30, 56] cannot adapt", B5.3; Alea I3.5; SoC I2.9.

**R2.5. Later references to an already cited group are bare.** 7 cases in 3 papers:
- Anaphora: Alea I4.1 "these proposals", Alea I6.3 "existing asynchronous protocols"
  (group cited in I3.5), PUSHtap B3.11 "these approaches", Soroush B4.4.
- A pointer to a section: PUSHtap B11.2 "Current PIM designs presented in section 2.1".
- PUSHtap B3.2 "OLAP operations are proposed to be accelerated by PIM": the works sit in
  B3.1's bracket and are named in B3.4/B3.6.
- Soroush I15.1 "the state-of-the-art": already cited as a group in I7.2.

**R2.6. In a verdict sentence about prior work, the bracket identifies whose work is
judged; the verdict itself has no source.** 4 sentences in 1 paper (Soroush I7.2, B1.3,
B2.1, B5.3). The other three papers use bare verdicts after the works were cited
(PUSHtap I2.15, B3.11; Alea I4.1).

**R2.7. "Recent" in the sentence does not restrict the years.** Soroush I2.1 "Recent
works" includes 2012-2013 works (Danna, SWAN, B4) alongside 2020-2022 ones. Alea I3.5
(no "recent") is 2018-2022 because the line itself is recent.

## 3. Results and design paragraphs of the introduction

**R3.1. A baseline in the introduction's results sentence is cited there if the
introduction has not yet cited it.** Alea I8.1 "better latency than the fastest available
asynchronous BFT from the recent literature [24]" cites Dumbo-NG unnamed. It is cited
again in related work (2x), implementation and evaluation (2x). When the baselines were
already cited earlier in the introduction (Soroush I2.1, I7.2, I9.2), the results summary
"Pareto-dominate the state-of-the-art" (I15.1) and the Fig. 1 caption are bare. Testbed
hardware used as a baseline (SoC I9.2 "NVIDIA A40", I9.3 "A100") is bare. 1 case each.

**R3.2. A paragraph of tools, benchmarks and models cites each at its name, and the
evaluation cites them all again.** SoC I7.4-I7.6: FFmpeg [10], vbench [66], TFLite [27],
TVM [45], TensorRT [21], ResNet-50/152 [52] (one bracket for both), YOLOv5x [57], BERT
[8]. That is 8 brackets, and all 8 works are re-cited in section 3. TFLite is also cited
in I3.6 and again in I7.5 (a new role: the tool used). The work cited is the artifact
actually used: "BERT [8]" is the TF-Hub model page, not the BERT paper. PUSHtap's
benchmark appears first in background B7.3 "CH-Benchmark [Cole 2011, TPC-C, TPC-H]" (the
benchmark plus its two constituent specs) and is cited again in design (2x), evaluation
and discussion.

**R3.3. A borrowed technique or building block named in the introduction's design
summary is usually cited there, and cited again in the design section.** In 6 of the 8
design-summary sentences that name a borrowed piece, it is cited in the intro:
- Soroush, 4 of 4: I8.4 "use sorting networks [7]", I9.2 "an approximate max-min fair
  allocator from SWAN [30]", I10.1 "Waterfilling-based algorithms [8]", I11.3 "equi-depth
  binning reduces histogram approximation error [32]".
- PUSHtap I9.1 "We extend the memory controller of DRAM-based general-purpose PIM
  (UPMEM-like) [Devaux (2019)]".
- Alea I6.2 "as previously done in the crash [39] and Byzantine [53] models".

The 2 left bare:
- Alea I6.8 "using VCBC as a broadcast primitive and ABA as the driver for agreement":
  acronyms only, cited first in section 3.3 (VCBC [14], ABA [37]/[43]).
- PUSHtap I8.1 "We design the multi-version concurrency control (MVCC)": MVCC is never
  credited anywhere in the paper.

5 of the 6 intro-cited ones are cited again in the design section (sorting networks,
SWAN, equi-depth binning, leader rotation, UPMEM). Waterfilling is the sixth: the design
section credits it to different works ([36], [67]) than the intro ([8], a textbook).

**R3.4. An own-design or contribution sentence carries a citation only for the outside
piece in it, placed right after that piece.** Examples: Soroush I8.4, I9.2; PUSHtap I9.1;
Alea I6.2. The rest of the sentence is bare.

## 4. What a tool might miss, and what it might cite that authors leave bare

### Cited by the authors, likely missed by a tool (with tests)

1. **A list introduction whose items come from the works.** PUSHtap I1.6 "An ideal
   HTAP system should meet the following three design goals [Makreshanski 2017,
   Boroumand 2022, Li and Zhang 2022]."
   Test: a sentence announcing "the following N goals/requirements/properties", where
   the items that follow are not the paper's own contribution, gets the works that
   formulated the list (1-3). Items that are the paper's own design get none.
2. **A verdict on named or grouped prior work: cite the judged works.** Soroush I7.2,
   B1.3, B2.1 (and B5.3 for an own comparison).
   Test: a sentence whose subject is a group of prior systems ("today's X", "prior work",
   "efficient and fair solvers") followed by a negative predicate. The group gets its
   works (the baselines if the group is the competitors); the predicate needs no source.
3. **An outside claim embedded in an own-claim sentence.**
   - Soroush I2.2 "(crucial for maintaining high utilization as loads change [4])".
   - Soroush I4.2 "because it is simple, commonly used in practice [..], and can promote
     efficiency".
   - SoC I6.4 "Video transcoding stands as the predominant workload at the edge [85],
     with our experiments pinpointing ...".

   Test: split own-claim sentences at parentheses, "because", "as" and "with" clauses.
   A clause stating a fact about the world or practice gets its own bracket at the clause
   end, mid-sentence. 3 cases in 2 papers (plus the example lists of item 9).
4. **A third-party fact about the paper's own system.** Alea I7.1 "is currently being
   considered to replace QBFT ... [51]" (SSV blog) and I7.2 "a second Ethereum
   distributed validator incorporated Alea-BFT in its protocol roadmap [32]" (Obol blog).
   Test: an adoption or deployment statement by someone other than the authors is
   sourced to that party's document. 2 cases.
5. **The first time a name appears is cited, even if the work was cited before without
   its name.** PUSHtap B3.6 "Polynesia [Boroumand 2022]" (4 earlier unnamed cites);
   Soroush I9.2 "SWAN [30]" (3 earlier unnamed cites); Alea I4.5 "PBFT [16]" (cited in I1.1
   unnamed).
   Test: track names, not only works; the first appearance of a name gets the bracket
   even when the work is already in the bibliography. 3 cases in 3 papers.
6. **The same source cited again for each number it supplies, even inside one
   paragraph.** PUSHtap I3.3 and I3.6 (UPMEM numbers, same paragraph); B2.6 (bracket
   inside the parenthesis "(4 channels, 8 DDR4 DIMMs [Devaux (2019)])"); B3.10 pinpoint
   "(Figure 9 (b) of [Boroumand et al. (2022)])".
   Test: a number taken from a source is cited at the number, every time, regardless of
   earlier cites of that source.
7. **A technical-description paragraph that opens a new paragraph re-cites its source.**
   PUSHtap B2.1 "A general-purpose PIM is designed with two modes ... [Devaux (2019)]",
   one paragraph after B1.2 cited it; B4.2 and B4.7 cite representative systems for each
   mechanism described.
   Test: COVERED holds within a paragraph; the first sentence of the next paragraph that
   describes the same system re-cites it.
8. **Captions and footnotes are cited when they name a dataset or a baseline.**
   - SoC I18.1 "CDF of resource subscription of VMs in Microsoft Azure [46] and Alibaba
     ENS [85]".
   - Soroush B29.4 "However, SWAN [30] and Danna et al. [17] often need more than one
     window ...".
   - Soroush B29.7 "a highly loaded scenario [4]".
   - Soroush footnote B6.1 "LP solver latency is polynomial in the problem size [13,
     15]".

   3 of 55 caption sentences are cited, all for datasets or baselines. No caption cites
   a claim or a category. 1 of 6 footnotes is cited (the one stating an outside fact).
9. **The examples in "e.g." lists inside own claims are cited with the software or
   product that realizes them.** SoC I3.4 "cloud gaming scenarios [12, 14, 31]" (product
   pages); SoC I3.6 "deep learning [56, 27] and multimedia processing [20]" (MNN, TFLite,
   MediaCodec).
   Test: an example noun in an own-claim sentence gets 1-3 instances. Products and tools
   count as works (web pages are fine).
10. **A section's opening category sentence re-cites a subset of the intro's bracket.**
    PUSHtap B1.1 (3 of I3.1's 5).

### Cited by a tool, left bare by the authors (with tests)

1. **Generic opening trend lines with no instance** (R1.6): Soroush I1.1, SoC I2.1,
   I2.2. Test: an opening sentence about the paper's broad area, with no named thing,
   no number and no "studies show" phrase, stays bare if the next sentence or paragraph
   carries instances.
2. **"Ubiquitous / widely used" said of a household technique of the field**: PUSHtap
   I4.1 (memory interleaving), B4.1 (MVCC). Test: if the technique is a textbook concept
   in the paper's own field (also: OLTP/OLAP I1.3-I1.5, max-min fairness B19.1, FLP
   explanations), leave the adoption claim bare. Cite only when the claim is
   quantitative or about a specific product.
3. **Anaphoric re-mentions of a cited group** (R2.5, 7 cases). Test: "these
   approaches/proposals", "existing X protocols" or "current X designs presented in §N"
   after the group was cited in the introduction or the same section: no citation.
4. **Claims restated in a later "challenges" section**: PUSHtap B10.6 restates B4.12,
   and B11.4 "current PIM architectures only benefit from coarse-grained PIM tasks"
   restates B2.7. Neither is re-cited. Test: a claim cited earlier in the paper and
   restated nearly verbatim later is bare, even across sections. This differs from names,
   which are re-cited in new sections.
5. **Continuation sentences describing a just-cited system or technique**: 44 COVERED
   sentences, e.g. PUSHtap B1.3-B1.5, B2.2-B2.5, B4.3-B4.6; Alea I2.2. Test: same
   subject as the cited sentence before it, same paragraph, no new name or number: bare.
6. **Intro versions of claims that the body cites in a more specific form.**
   - SoC I6.5 "DL serving forms the essential component of numerous intelligent
     applications" is bare; section 3 says "DL serving is a key component in intelligent
     applications like AR, VR, and autonomous driving [26, 28, 22]".
   - SoC I10.3 "low enough to meet the requirements of most edge applications" is bare;
     section 5.1 cites [3].
   - Soroush I7.1 "Operators need to invoke resource allocators when workloads change or
     failures occur" is bare; B1.1 cites [4], [45].

   Test: an unspecific claim with no named instance in the introduction's
   results/findings or motivation can stay bare. The cite belongs where the claim is
   made concrete.
7. **Testbed hardware and products named in the intro**: SoC I5.2 "60 Qualcomm
   Snapdragon 865 SoCs" (product page cited only in section 2.2), I6.6 "Intel Xeon CPU and
   NVIDIA GPUs", I9.2 "A40". Test: hardware of the paper's own testbed is bare in the
   introduction.
8. **Claims to be first, novelty, own verdicts**: Alea I5.1 "the first protocol ...",
   Soroush B24.1 "We are unaware of any model as general as ours", PUSHtap I2.15, B3.11.
   All bare.
9. **Building blocks named as acronyms in the design summary** (Alea I6.8). Borderline:
   1 of 2 papers with such a summary left them bare. I coded it MISSING (the only
   MISSING in my set). A tool citing it would not be wrong, but it would differ from these
   authors.

## Part C: comparison with the tool's current rules

Written after the labels and the memo above. Evidence is from my 4 papers only. Counts
are sentences unless I say otherwise.

### Rules my papers contradict, or cases the rules miss

1. **Rule: "never a citation for ... the introduction of a list whose items come
   next".**
   - What the papers do: when the items are not the paper's own and come jointly from
     earlier works, the sentence introducing the list carries the citation and the items
     stay bare.
   - Evidence: PUSHtap I1.6 "An ideal HTAP system should meet the following three design
     goals [Makreshanski 2017, Boroumand 2022, Li and Zhang 2022]", with items I1.7-I1.9
     bare. The rule does hold when each item is attributed to its own works: PUSHtap I2.1
     bare, items I2.2/I2.6/I2.10 cited.
   - Suggested test: are the items the paper's own, or individually attributed? Then no
     cite on the intro. Are they a framework or list taken from others (goals,
     requirements, properties)? Then cite the intro with 1-3 works that formulate it.
   - Confidence: medium (1 clear case, 1 paper).

2. **Rule: a "prior works" phrase gets "up to 5 written (7 in related work)".**
   - What the papers do: in the introduction, a broad line of earlier work is cited with
     5-8 works.
   - Evidence: PUSHtap I1.2 (6), Soroush I2.1 (7, split 4+3), Soroush I10.2 (7 in one
     bracket), Alea I3.5 (8), SoC I2.9 (5). That is 4 of the 5 broad-line brackets above
     5, in 3 papers. Alea's 8 also exceeds the 7-per-spot cap.
   - Suggestion: use the category limit (7) for prior_work in the introduction too. The
     works are the paper's own related-work list for that line (24 of 26 works recur in
     related work or evaluation), so the larger count adds no search risk.
   - Confidence: high on the count, medium on raising the per-spot cap to 8.

3. **Rule: a trend or adoption sentence cites instances of X, as a category.**
   - What the papers do: this holds for trends in research activity and for "commonly
     used in practice" (5 sentences). It fails for importance or industry trends, which
     cite 1-2 documents that state the trend: a landmark position paper, a vision report,
     a survey, an industry announcement or press release.
   - Evidence for the failure, 6 sentences in 3 papers, all with documents and none with
     instances:
     - SoC I1.1 "Energy efficiency has become a crucial factor ... [43]" (Barroso and
       Hoelzle 2007).
     - SoC I4.4 "trend of software services shifting towards disaggregation [58]"
       (Berkeley View).
     - SoC I2.11 (position paper + press release).
     - Alea I4.5 "widely adopted by the blockchain community [6]" (consortium
       announcement).
     - Alea I3.1 (a survey).
     - Soroush B1.1 (one paper per driver).
   - Suggested test: is the subject a research activity ("work on X", "protocols
     appeared") or a technique adopted by systems? Then cite instances. Is the subject
     the world, an industry or a quantity ("energy efficiency has become crucial", "edge
     is emerging", "services are shifting")? Then it is a claim with 1-2 stating
     documents, web documents allowed.
   - Confidence: medium-high.

4. **Rule (Step 2): leave "a bare value judgement or necessity" uncited.**
   - What the papers do: mostly confirmed, with one exception. An importance statement
     about a field with a landmark that argued it is cited.
   - Evidence: confirmed by Soroush I1.1 "have become essential" and SoC I2.1, I2.2, all
     bare. The exception is SoC I1.1, cited to the energy-proportionality paper.
   - Confidence: low (1 exception against 3).

5. **Rule: "the technique is cited where its paragraph first names it".**
   - What the papers do: broad engineering techniques of the paper's own field are bare
     even where first named, and never cited anywhere. Classic results or algorithms with
     a single origin are cited.
   - Evidence, bare: memory interleaving (PUSHtap I4.1, ubiquitous), MVCC (PUSHtap B4.1,
     I8.1), max-min fairness itself (Soroush I4.2 definition clause, B19.1), OLTP/OLAP
     (PUSHtap I1.3-I1.5).
   - Evidence, cited to origin: FLP [23], partial synchrony [21], sorting networks [7],
     waterfilling [8], equi-depth binning [32].
   - Suggested test: does the name point to one paper or result (a theorem, an algorithm,
     a named model)? Then cite it at the name. Is it a generic engineering practice
     taught in every course of the field? Then leave it bare even at first naming.
   - Confidence: medium (3 cases in 2 papers).

6. **Rule (Step 1): inside an own-design sentence an outside name or technique gets a
   slot.**
   - Confirmed 4 times: Soroush I8.4 "use sorting networks [7]", I9.2 "from SWAN [30]";
     PUSHtap I9.1 "(UPMEM-like) [Devaux 2019]"; Alea I6.2 precedent.
   - Contradicted twice: Alea I6.8 "using VCBC as a broadcast primitive and ABA as the
     driver for agreement" (acronyms, cited only in section 3.3); PUSHtap I8.1 (MVCC, see
     5).
   - Keep the rule; expect some false positives where building blocks are introduced as
     acronyms and defined later.
   - Confidence: medium.

7. **Rule: in captions, the name of an outside system or dataset gets a citation at its
   first appearance in that figure.**
   - What the papers do: authors cite in captions less often than this. 3 of 55 caption
     sentences are cited (Soroush B29.4 "SWAN [30] and Danna et al. [17]", B29.7 "a
     highly loaded scenario [4]", SoC I18.1 the two VM traces). 2 other captions name an
     outside thing without a cite: Soroush B28.2 "two instances of the SWAN solver",
     PUSHtap B12.7 "a table in CH-Benchmark".
   - Two refinements:
     - A caption cites when it shows a dataset or a compared baseline, and leaves bare a
       tool that is merely run.
     - An unnamed trace or scenario taken from a paper is cited too (B29.7). The current
       rule allows only names.
   - Confirmed: no caption cites a claim or a category. PUSHtap's 33 caption sentences
     describing prior designs are all bare.
   - Confidence: low-medium.

8. **Rule: a "prior_work" phrase gets one slot on its noun phrase.**
   - Missed case: when the phrase is split by setting or kind, authors put one bracket
     per sub-group, each right after its qualifier.
   - Evidence: 5 sentences in 2 papers. Soroush I2.1 "in settings such as WAN traffic
     engineering [..] and GPU scheduling [..]", I7.2 "exact [17, 56] or approximate
     solutions (... [30])", B1.3 "Prior work ([4, 45, 55, 66] in TE or [56] in CS)",
     B20.1 "(TE) [30, 34] and ... (CS) [56, 22, 25]"; Alea I6.2 "the crash [39] and
     Byzantine [53] models".
   - Suggestion: split a prior_work or precedent slot by its sub-settings, each with its
     own works.
   - Confidence: medium-high.

9. **Rule: the works for a prior_work phrase are "the works the paper names or cites
   elsewhere on that topic".**
   - Confirmed, with a sharper version: when the group is the paper's competitors
     ("today's solutions", "previous solutions", "efficient and fair solvers"), the works
     are exactly the evaluation baselines, repeated identically.
   - Evidence: Soroush I7.2, B2.1, B5.3, each Danna, SWAN, Gavel (3 sentences).
   - Confidence: medium-high.

10. **Rule (Step 2): the unnamed object of "compared to / outperforms" in the paper's own
    claim gets no citation.**
    - Mostly confirmed, with one exception. Soroush I15.1 "Pareto-dominate the
      state-of-the-art" is bare. Soroush B5.3 "Our one-shot optimizations are faster than
      previous solutions [17, 30, 56]" is cited, although the same section had cited the
      same three in B2.1.
    - Confidence: low (1 against 1). Keep the rule.

11. **Missed case: a claim restated in a later section is not re-cited.**
    - The rules say names are re-cited in each section and categories at their first
      appearance in each section. They say nothing about claims, and "cited again where
      the sentence takes something from it" could make a tool re-cite a restated claim.
    - Evidence: PUSHtap B11.4 "current PIM architectures only benefit from coarse-grained
      PIM tasks due to the significant offloading overhead" restates B2.7, which was
      cited. B10.6 restates B4.12. Both are bare, in the Challenges section.
    - Suggestion: a near-verbatim restatement of a claim cited earlier in the paper stays
      bare.
    - Confidence: medium (2 cases, 1 paper).

12. **Missed case: third-party facts about the paper's own system.**
    - Alea I7.1 "... currently being considered to replace QBFT ... [51]" (a project
      blog) and I7.2 "a second Ethereum distributed validator incorporated Alea-BFT in its
      protocol roadmap [32]" (another blog).
    - Step 1 treats sentences whose subject is the paper's own name as own content. These
      are statements by others, and authors source them to the others' documents.
    - Confidence: medium (2 cases, 1 paper).

13. **Rule: a claim gets "1-3 works whose finding states it" (and facts are "often a
    report or web page").**
    - Count confirmed: 26 of 27 EVIDENCE sentences use 1-3 works, mostly 1. The one
      exception is PUSHtap B3.1 (4).
    - Kind of work: claims, not only facts, are often sourced to non-paper documents.
      This happened in 7 of 27 claim sentences: Qualcomm white paper and blog (SoC I3.2),
      press release (SoC I2.11), MySQL manual (PUSHtap B4.12), consortium announcement
      (Alea I4.5), two project blogs (Alea I7.1, I7.2), and Gartner for a term (PUSHtap
      I1.1).
    - Suggestion: the claim search should include official and vendor pages, not only
      papers.
    - Confidence: medium-high.

14. **Rule: a name gets 1 work.**
    - Minor misses:
      - A composite benchmark is cited with its constituents: PUSHtap B7.3 "CH-Benchmark
        [Cole 2011, TPC-C spec, TPC-H spec]" (3).
      - A defining sentence for a technology class cites current products rather than an
        origin: PUSHtap I3.1, PIM with 5 industrial chips. This is a category in the
        rules' terms, so it is handled if the tool treats it as one.
      - A named model is credited at the end of its defining clause, not at the name:
        Alea I2.3 partial synchrony; PUSHtap I1.1 HTAP.
      - A model used in the evaluation is cited to the artifact used: SoC I7.6 "BERT [8]"
        is the TF-Hub page. The rule's "or its official page" covers this.
    - Confidence: low (1 case each).

15. **Rule (household names): the testbed's hardware is bare "unless the paper builds on
    it".**
    - What the paper does: SoC builds on the Snapdragon 865 yet leaves it bare in the
      introduction (I5.2) and cites its product page only in section 2.2, where the
      hardware is described.
    - Confidence: low (1 case).

### Rules my papers confirm

- **Own content is never cited:** results, designs, claims to be first, novelty,
  roadmaps, own verdicts. 210 sentences coded OWN, none cited, e.g. Alea I5.1, Soroush
  B24.1, PUSHtap I2.15, B3.11.
- **Verdicts on works just cited are bare** (PUSHtap I2.15, B3.11; Alea I4.1, I4.3). A
  verdict whose subject introduces a group not yet cited in the paragraph gets the
  group's works (Soroush I7.2, B1.3, B2.1).
- **A mention is cited where the reader meets the name, in each section**, tracked by
  name rather than by work: PUSHtap B3.6 "Polynesia" (4 earlier unnamed cites), Soroush
  I9.2 "SWAN" (3 earlier unnamed), Alea I4.5 "PBFT". SWAN is cited again in section 2
  (B4.2) and in a figure caption (B29.4).
- **Within a paragraph a work is cited once unless a new claim or number is taken from
  it:** PUSHtap I3.3 and I3.6 (two numbers from the same source in one paragraph), B3.10
  pinpoint "(Figure 9 (b) of [..])"; continuation sentences bare (44 COVERED).
- **A category is cited again at its first appearance in each section:** PUSHtap B1.1
  re-cites 3 of I3.1's 5; Soroush B2.1 re-cites the solvers.
- **An outside fact inside the paper's own sentence is a claim slot ending its clause,
  often mid-sentence:** Soroush I2.2 (in a parenthesis), I4.2; SoC I6.4; PUSHtap B4.12
  (before "because").
- **A fact gets 1 source that states the number, placed at the number:** 6 of 6 NUMBER
  sentences use one work. PUSHtap B2.6 puts it inside a parenthesis; SoC I1.2 puts it
  at "According to reports [4]". Follow-on numbers from the same source are bare (SoC
  I1.3).
- **A general sentence whose evidence follows is bare; the cite goes on the evidence:**
  PUSHtap I2.4 then I2.5; I1.10 and I2.1 then the category items; SoC I7.3 then I7.4-I7.6.
- **A pointer back to works already cited is bare:** 7 cases ("these proposals",
  "existing asynchronous protocols", "presented in section 2.1").
- **Precedents get exactly the works followed:** Alea I6.2 (one per setting), PUSHtap
  B7.7 "as in [C-Store]".
- **A list of domains or applications gets one slot per item:** Soroush B20.1 (TE | CS),
  SoC I3.6 (deep learning | multimedia processing). A generic item stays bare (SoC I3.6
  "web services").
- **Household names and testbed hardware are bare:** Xeon, A40, A100, Azure in passing
  (SoC I6.6, I9.2, I9.3; Soroush I16.1). Footnotes are cited when they state an outside
  fact (Soroush B6.1).
- **For a broad concept a survey or textbook may stand:** Alea I3.1 (survey), Soroush
  I10.1 and B6.1 (textbooks).
- **Captions never cite a claim or a category** (55 caption sentences, 0 such cites).

Not testable from my packs: how members of a category are chosen by citation count (the
INTRO packs carry no counts).
