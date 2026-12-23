# Group 3 memo: Task INTRO (introductions and background)

Papers (read whole):
- VaLoRA, *Empower Vision Applications with LoRA LMM* (2411.00915, EuroSys 2025): 51 I + 108 B labels. Its "background" spans §2 and §3 (motivation with the authors' own measurements, captions included).
- AI Metropolis (2411.03519, MLSys 2025): 34 I labels. The pack has no background ids.
- MiLo (2504.02658, MLSys 2025): 62 I labels. The pack repeats its bullet lists: I6-I8 copy I5, and I12-I14 copy I11. That makes 19 duplicate lines, 3 of them cited; I labelled the duplicates the same way. No background ids.
- TurboFFT (2412.05824, PPoPP 2025): 48 I + 36 B labels. There is no related-work section in the pack, and cuFFT and VkFFT have no reference at all.

Totals: 339 labels (159 / 34 / 62 / 84), 85 cited (37 / 11 / 13 / 24). Without MiLo's duplicates, about 320 labels and 82 cited.

Reasons when not cited: OWN 192, FORWARD 18, COVERED 17, COMMON 15, REPEAT 7, MISSING 5.
Reasons when cited: EXAMPLES 25, ORIGIN 25, EVIDENCE 18, USE 9, NUMBER 3, POINTER 3, PRECEDENT 1, CONTRAST 1.

Cited sentences by role (cited / all):

| role | cited / all |
|---|---|
| PRIOR | 21/22 |
| WORLD | 16/25 |
| FIELD | 10/13 |
| TECH | 19/40 |
| EXAMPLE | 7/10 |
| SETUP | 4/6 |
| PROBLEM | 5/24 |
| VERDICT | 0/18 |
| OWN_IDEA | 1/54 |
| OWN_OBS | 1/51 |
| OWN_CLAIM | 0/18 |
| RESULT | 0/22 |
| ROADMAP | 0/7 |
| DEF | 0/8 |

The single cited OWN_IDEA and OWN_OBS sentences (AI Metropolis I7.1 and I4.3) cite an outside thing that the sentence uses ("similar to OpenAI Gym", "our trace analysis of GenAgent").

## 1. Trend and adoption sentences

13 FIELD sentences in 4 of 4 papers: 10 cited, 3 bare.

**Rule 1a. When the trend sentence names the class, authors cite instances of the class (flagship models, systems, methods), 2-6 of them, not a survey.** This holds in 8 of the 10 cited trend sentences, in 4 of 4 papers.
- MiLo I1.1: "Large Language Models (LLMs) have demonstrated remarkable success across various natural language processing tasks, including language understanding, reasoning, and generation [Brown et al. (2020), OpenAI (2023), OpenAI (2024a), OpenAI (2024b)]". The four works are GPT-3, the GPT-4 report, the GPT-4o API page and the o1 product page.
- VaLoRA I1.1: "Large Multimodal Models (LMMs) [100, 12, 11] have attracted great attention from both academia and industry". The three are MiniGPT-4, the GPT-4o page and the Claude 3.5 page.
- MiLo I4.1: "model quantization techniques have been demonstrated as a promising technique to compress LLMs [Frantar et al. (2022), AutoGPTQ (2024), Xiao et al. (2023), Lin et al. (2024)]". GPTQ and AWQ are then named and discussed.

How the instances are chosen:
- They are the flagships. In the two LLM/LMM sentences, 4 of the 7 instances are vendor product pages, not papers.
- In 3 of 4 papers the instances come back later in the paper: GPTQ is MiLo's baseline, Generative Agents is AI Metropolis's workload, and LAMMPS-like applications motivate TurboFFT.
- When a trend sentence lists applications, each application gets its own citation (3 of 4 papers):
  - AI Metropolis I1.2: "text completion [Merity et al. (2016)], summarization [Narayan et al. (2018)], and reasoning [Cobbe et al. (2021)]". Each task is cited with the paper that defines its benchmark.
  - TurboFFT I1.2: "LAMMPS [Thompson et al. (2022)], quantum simulations like QMCPACK [Kim et al. (2018)], molecular dynamics like HACC [Habib et al. (2016)]".
  - VaLoRA B1.4: "image classification [92], vehicle counting [57], and target detection [31]".

**Rule 1b. A trend sentence that lists no instances is either bare, with the next sentence carrying the cited instances, or it cites works that state the trend.**
- Bare, with the next sentence carrying the instances: 3 sentences in 3 papers.
  - AI Metropolis I2.1: "This interest is particularly pronounced in developing LLM-powered agents within simulated environments, where two unique opportunities arise." I2.2 and I2.3 carry 5 works.
  - MiLo I1.3: "Mixture-of-Experts (MoE) has emerged as a promising solution." I1.4 carries 6 MoE models.
  - TurboFFT I1.1: "The Fast Fourier Transform (FFT) is a core computation in a wide range of applications." I1.2 names three applications.
- Cited with works that state the trend: 3 sentences in 2 papers.
  - AI Metropolis I1.3: "there is growing interest in using LLMs to create self-planning, decision-making, problem-solving, and reasoning engines [Wang et al. (2024)]". This is a survey of LLM agents.
  - AI Metropolis I1.4: "human-like agents [Xi et al. (2023)]". Also a survey.
  - VaLoRA I1.1: "Encouraged by the success of LLMs in NLP applications [7, 8, 10, 13, 56]". Four web listicles of LLM use cases plus one survey.

The difference: a topic sentence ("X has emerged", "X is core to ...") followed by an example sentence stays bare. A "growing interest in using X for Y" sentence with no follow-up instances gets a survey.

**Rule 1c. A trend stated with a number cites the document that measured it.** TurboFFT I1.3: "A significant portion, e.g. 70%, of processing time in scientific applications is consumed by FFT, showcased by a space telescope project [Stockman and Mather (1999), Murphy and Lyon (1998)]". VaLoRA B2.2 cites a web article for "more than 80% of human beings' perception".

**Rule 1d. "Sparked a trend of ..." cites 2 recent instance studies.** AI Metropolis I2.3 cites Generative Agents (2023) and Project Sid (2024).

## 2. Unnamed groups of earlier work

I found 7 distinct cited group brackets in I/B, in 4 of 4 papers. Their sizes are 2, 2, 2, 3, 3, 3 and 4: never 1 and never more than 4.

**Rule 2a. The works are the ones the paper discusses or compares with elsewhere.** In 4 of the 7 brackets (3 papers) they are exactly the paper's baselines, its tools, or the works related work uses for the same point. In 6 of the 7, at least two thirds of the works are cited in another section too.
- VaLoRA I3.2: "Recent work [25, 69, 82], focusing on system optimization for linguistic applications with LoRA LLM, has made noticeable progress." These are its three baselines (Punica, S-LoRA, dLoRA). They are named in I3.3-I3.4 and compared in §6. B4.1 "LoRA models serving system [25, 69, 82]" repeats the same three.
- AI Metropolis I4.5: "recent studies on LLM serving engines [Kwon et al. (2023), Zheng et al. (2024)] indicate that large batch sizes are essential". These are vLLM and SGLang; SGLang is the evaluation engine and both appear in related work.
- MiLo I5.11: "While recent work reported the accuracy of 3-bit quantized MoE [Eliseev & Mazur (2023), Li et al. (2024a)]". Related work later uses the same pair for the same claim.
- AI Metropolis I3.2: "Recent research work commonly implements their LLM agents simulation [Park et al. (2023), Gong et al. (2023)]". Both are in related work; Park is the workload.

**Rule 2b. The exception is a bracket that does not match its phrase (1 of 7).** TurboFFT I4.1: "To protect FFT against soft errors, a variety of fault tolerance methods have been proposed [May and Woods (1979), Baumann (2002), Geist (2016)]". These are general soft-error papers (two already cited in its intro), not the four FFT methods that the next four sentences describe, each with its own citation. This looks like a careless choice; a tool should not imitate it.

**Rule 2c. "Recent" in a group phrase means works from the last 2 years.** All works in the 4 "recent" brackets are from 2023-2024.

**Rule 2d. A group phrase is left bare when the following sentence names its members with citations.** 5 cases in 3 papers.
- VaLoRA B15.4 "current LoRA model inference systems struggle to process them efficiently" and B15.5 "we measure three state-of-the-art systems" are followed by B15.6 "Punica [25] and S-LoRA [69] ... while dLoRA [82]".
- MiLo I7.1 "State-of-the-art methods suffer from calibration data bias" is followed by the sentence naming GPTQ and AWQ.
- TurboFFT B5.3 "Existing ABFT schemes detect errors ..." and B6.4 "The selection of e is widely discussed" are followed by B6.5 "Jou [Jou and Abraham (1988)]" and B6.6 "Wang [Wang and Jha (1994)]".

**Rule 2e. A work that sat in a group or category bracket is cited again at its first naming, even in the very next sentence.** 4 cases in 2 papers.
- VaLoRA: I3.2 is followed by I3.3 "Punica [25] and S-LoRA [69]", and B4.1 by B4.3 and B4.4.
- MiLo: I4.1 is followed by I5.3 "GPTQ [Frantar et al. (2022), AutoGPTQ (2024)] and AWQ [Lin et al. (2024)]". I1.4's 6-work bracket is followed by I2.2 "the Mixtral-8×7B MoE model [Jiang et al. (2024)]".

**Rule 2f. Verdicts on the group are bare** (VaLoRA I3.5 "However, these efforts fail to meet ...", MiLo I5.12). "Widely used in many works" gets 4 instances (TurboFFT B8.4, mostly the authors' own lab).

## 3. The introduction's design and results paragraphs

**Rule 3a. The design summary, contribution list and results paragraph of the introduction cite almost nothing.** Across the 4 papers these paragraphs hold 74 labels (22 / 13 / 19 / 20), and 2 are cited, both in AI Metropolis. In 4 of 4 papers, building blocks, baselines, models, datasets and hardware named there stay bare:
- MiLo I11.2: "for the first time, we demonstrate that it is possible to allow SoTA MoEs to achieve measured latency 1.2x speedups than SoTA backend MARLIN". This is MARLIN's first mention in the paper. MARLIN is cited later in related work, in design §3.3 and twice in the evaluation. The same sentence names "Mixtral-8×7B and DeepSeek-MoE ... Wikitext2" bare; Wikitext2 is cited only in §4.
- VaLoRA I16.1: "five popular analytical tasks with real-world trace on three LMMs ... compared to the state-of-the-art methods". Nothing is named; the trace, models and baselines are cited in §6.
- TurboFFT I5.4 and I7.2-I7.3 name cuFFT, VkFFT, A100 and T4 bare. They are never cited anywhere.

**Rule 3b. Baselines are cited in the introduction only where it describes prior work, never in the results sentence.** VaLoRA cites them in I3.3-I3.4 and MiLo cites GPTQ in I5.3. After that, a cited baseline is cited again in every later section where it appears with a role. VaLoRA's three baselines are cited in I, B, D, E and R; MiLo's HQQ in R, D (twice) and E; Mixtral in I (twice), D (twice) and E.

**Rule 3c. A technique borrowed in the design summary is bare there and cited only in the design or implementation section.** 5 cases in 2 papers:
- VaLoRA I11.4 "unified memory management": S-LoRA's technique, cited [69] only in §5.
- VaLoRA I9.3 "constrained bin packing problem": cited [36] in §4.2.1.
- MiLo I10.2 "we employ a calibration-free quantization algorithm": HQQ, not named here, cited in §2 and §3.2.2.
- MiLo I10.3, the low-rank compensators: LoRC, cited in §3.1.2.
- MiLo I10.6 "binary manipulation based de-quantization": [Kim et al. (2022)], cited in §3.3.

Classic architecture ideas are never cited at all: AI Metropolis I6.1 "out-of-order execution" and I6.5 "Similar to the scoreboard in out-of-order execution algorithms".

**Rule 3d. The design summary does cite in two cases:** "similar to [x]", and the artifact whose data the evaluation replays. Both are in AI Metropolis.
- I7.1: "AI Metropolis provides LLM agent developers with interfaces similar to OpenAI Gym [Brockman et al. (2016)]". This cites OpenAI Gym again in the same section, after I3.2.
- I7.2: "replaying traces collected from instrumenting the original GenAgent implementation [Park (2024)]". This cites the GitHub repository, a reference entry separate from the paper cited in I2.3.

## 4. What a tool might miss, and what it might cite that authors leave bare

### Sentences authors cite that a tool might miss (concrete tests)

- **T1. A named system cited again at its name** right after it sat in a group or category bracket (4 cases, 2 papers). Test: VaLoRA I3.3 "Punica [25] and S-LoRA [69] propose unmerged inference" must be cited although I3.2 already holds [25, 69]. The same goes for MiLo I2.2 (Mixtral) and I5.3 (GPTQ, AWQ).
- **T2. The same work cited again for a new fact within one paragraph.** VaLoRA cites LoRA [40] three times in B3: B3.1, then B3.2 "typically placed in attention layers [40]", then B3.5 "the low intrinsic rank phenomenon of weight updates in large models [40]". The plain mechanics sentences between them (B3.3-B3.4, B3.6-B3.8) stay bare. Test: a sentence that takes a new, checkable claim from a work cited 1-2 sentences earlier is cited again; a restatement is not.
- **T3. "Similar to X" in the paper's own design paragraph is cited**, even when X was cited earlier in the same section (AI Metropolis I7.1).
- **T4. A used artifact is cited where it is used**, as a repository entry separate from the paper. AI Metropolis I4.3 and I7.2 cite the GenAgent repo while I2.3 cites the paper. MiLo always pairs GPTQ with the AutoGPTQ repo (I4.1, I5.3).
- **T5. A motivation experiment cites every artifact in its setup sentence**, including a GPU product page. VaLoRA B10.2 cites 5 (datasets and models) and B11.2 cites 3. B15.8: "all experiments run on a server device equipped with NVIDIA A100 GPU [2] via PEFT [61] framework, and use Qwen-VL-7B [20] as the base model".
- **T6. Numbers and historical anecdotes come with a source document** (6 cases, 2 papers). VaLoRA I2.5 ">10× response delay [44]" (a systems paper that measured it). VaLoRA B2.2 "more than 80% ... [63]" (a web page). TurboFFT I1.3 (70%), I2.1 "in 1978 [May and Woods (1979)]", I2.2 Big Mac cluster [Geist (2016)] (IEEE Spectrum), and I1.6 the DOE report.
- **T7. A study told again in the next paragraph is cited again** (TurboFFT I1.5 and I2.4, Oliveira et al.).
- **T8. A bare class noun inside a technical explanation gets instances.** VaLoRA B2.5: "feeds into LLM [17, 28, 77, 42]" (GPT-4, PaLM, Llama 2, Mistral).
- **T9. A footnote cites the origin of a convention.** VaLoRA B16.1: "Einstein summation convention [32]" (Einstein 1922).
- **T10. Captions sometimes cite** (1 of 4 papers, 4 of its caption lines): the dataset or model whose sample the figure shows. VaLoRA B5.3: "Qwen-VL-7B [20] generates the right action recognition answer to a piece of data from UCF-101 dataset [72]"; also B19.1, B20.1 and B21.1. The other 30 caption labels across the 4 papers are bare.

### Sentences a tool might cite that authors leave bare (concrete tests)

- **T11. A topic sentence before cited examples** (18 FORWARD labels, 4 of 4 papers): AI Metropolis I2.1, MiLo I1.3 and I2.1, TurboFFT I1.1 and I2.3, VaLoRA I3.1 and I7.1. Test: if the next sentence gives cited instances of the same subject, leave the topic sentence bare.
- **T12. Definitions and textbook explanations** (15 COMMON, 8 DEF, none cited):
  - AI Metropolis I1.1: "Large Language Models (LLMs) are advanced machine learning models trained on vast amounts of data, excelling in understanding and generating natural language."
  - TurboFFT B4.1-B4.4: DFT and FFT formulas, with one textbook citation at the paragraph's end (B4.5, Van Loan 1992).
  - TurboFFT I3.1: fail-stop and fail-continue errors.
- **T13. Verdicts that name works already cited** (VERDICT 0/18 cited, REPEAT 7): VaLoRA I7.4 "Typical LoRA adapter manager (e.g., dLoRA) is not designed for vision applications", B4.6 and B18.3; MiLo I5.7 "Prevailing quantization methods, such as GPTQ and AWQ, rely on calibration data".
- **T14. Names in the design summary, contributions or results**, even at their first mention in the paper: 72 of 74 such labels are bare (rule 3a). Examples are MiLo's MARLIN and Wikitext2, TurboFFT's cuFFT and VkFFT, and VaLoRA's unified memory management.
- **T15. Classic borrowed techniques:** out-of-order execution and scoreboard (AI Metropolis I6.1, I6.5), swizzling and memory coalescing (TurboFFT I7.2), round-to-nearest (MiLo I5.5), bin packing in the intro (VaLoRA I9.3).
- **T16. Hardware is bare in the introductions of all 4 papers.** MiLo I2.2: "while an NVIDIA A100 only has 40/80GB memory". TurboFFT I7.3 names A100 and T4. VaLoRA cites the A100 only once, in its motivation setup (B15.8), and not in its design or testbed.
- **T17. An intro challenge whose support comes later in the motivation.** VaLoRA I6.1 "a vision application often involves diverse external knowledge" is bare, while the same claim in B15.2 is cited [43, 31]. Citing it in the intro would not be wrong (I labelled it MISSING), but the authors deferred it.
- **T18. A number derived from the source cited in the previous sentence.** MiLo I2.4: "With a staggering 480B parameters, these MoEs require an immense amount of memory, e.g., close to 1TB" (the Arctic blog is cited in I2.3).

### Two more observations on which works are chosen

- **For a technique or concept explained in background, authors often cite a modern representative or a textbook, not the origin** (5 cases, 3 papers):
  - VaLoRA B2.3 "ViT [65]" cites CLIP, not the ViT paper.
  - VaLoRA B2.6 "autoregressive pattern [50, 89]" cites vLLM and Orca.
  - MiLo I1.4 explains MoE with 6 MoE LLMs and leaves out Shazeer 2017.
  - TurboFFT B4.5 cites a textbook for FFT.
  - TurboFFT B8.2 "ECC [Bird et al. (2017)]" cites an ECC-memory testing paper.

  Named systems, models and products, by contrast, always get their own paper or page (25 ORIGIN sentences).
- **Product pages, repositories and self-citation:**
  - 3 of 4 papers cite vendor or product pages: GPT-4o in two papers, plus o1, Claude 3.5, ChatGPT, the Snowflake Arctic blog and the A100 page. TurboFFT cites none.
  - TurboFFT cites its own lab's works in 4 intro/background sentences (I2.6, I3.2, I4.5, B8.4). Two of them (DGRO, SWARM, at "large-scale infrastructure services") are only loosely related to the claim.

### Numbers and placement

- A category bracket holds 2-6 works (mostly 3-4).
- A list item gets 1 citation each: 5 lists in 4 papers (VaLoRA B1.4, AI Metropolis I1.2 and I3.2's frameworks, MiLo I3.1, TurboFFT I1.2). The one exception is VaLoRA I7.2, where "Real-time video analytics application [92, 93]" has 2.
- A claim gets 1-3 works: all 17 distinct EVIDENCE sentences are in that range. The one larger claim bracket has 5 works (TurboFFT I3.2, the fail-continue clause).
- A number gets 1-2 sources.
- One sentence can hold several brackets, one per category or list item. TurboFFT I3.2 holds 4 + 6 + 5 = 15 citations.
- Position: a named thing gets its bracket right after the name (all 4 papers). A claim gets it at the end of the sentence. The exception is TurboFFT's author-name sentences I4.2-I4.5 ("Jou and Abraham suggested ... [Jou and Abraham (1988)]"), which put the bracket at the end.


## Part C: comparison with the tool's current rules (revision 1)

I read `current_rules.md` only after the labels and the memo above were written.

### Where my papers contradict the rules, or show a case they miss

- **Rule: "Within a paragraph a work is cited once unless a later sentence takes a new claim from it", with mentions cited where the reader meets the name.**
  - What the papers do: a work cited only inside a category or prior-work bracket is cited again in the sentence that first *names* it, even when that is the very next sentence of the same paragraph.
  - Evidence: 4 of 4 such cases, in 2 papers, with no counter-case. VaLoRA I3.2 "Recent work [25, 69, 82]" is followed by I3.3 "Punica [25] and S-LoRA [69] propose ..." and I3.4 "dLoRA [82] further ...". The same happens in B4.1 → B4.3/B4.4. MiLo I4.1 [GPTQ, AutoGPTQ, SmoothQuant, AWQ] is followed by I5.3 "GPTQ [..] and AWQ [..]". MiLo I1.4's 6-work bracket is followed by I2.2 "Mixtral-8×7B MoE model [Jiang et al. (2024)]".
  - Risk: the once-per-paragraph check, run on the work's identity, would drop these citations.
  - Suggestion: count "the reader meets the name" by the name's text, not by the work's earlier appearance in an unnamed bracket.
  - Confidence: high.

- **Rule: names first met in the paper are cited, and the object of "compared to" is cited when it is named.**
  - What the papers do: in the introduction's contribution list, design summary and results paragraph, names stay bare even at their first mention in the paper. They are cited in the later section that uses them.
  - Evidence: 72 of 74 such labels are bare, in 4 of 4 papers.
    - MiLo I11.2 "1.2x speedups than SoTA backend MARLIN" is MARLIN's first mention; it is cited in §2, §3.3 and §4. The same sentence names Mixtral, DeepSeek-MoE and Wikitext2 bare.
    - TurboFFT I5.4 names cuFFT and VkFFT bare at their first mention (never cited). I7.3 names A100 and T4 bare.
    - VaLoRA I16.1 says "state-of-the-art methods" and "three LMMs" without naming or citing them.
  - The 2 cited exceptions are both in AI Metropolis: "similar to OpenAI Gym [..]" (I7.1) and the GenAgent repository whose traces the evaluation replays (I7.2).
  - Suggestion: this is the owner's rule, so I only report it. Authors do not apply "first mention" inside the introduction's own-content paragraphs. A tool that cites MARLIN at I11.2 is not wrong, but it cites more than these authors did.
  - Confidence: medium-high. It is consistent across 3 papers, and the fourth cites only for the two reasons above.

- **Rule (Step 1): inside the paper's own design sentence, an outside technique gets a "technique" slot (its origin).**
  - What the papers do: a technique borrowed in the introduction's design summary is bare there and cited only in the design or implementation section, or never.
  - Evidence: 0 of 7 cited, in 3 papers.
    - Cited later: VaLoRA I11.4 "unified memory management" (S-LoRA's, cited [69] only in §5); VaLoRA I9.3 "constrained bin packing problem" ([36] in §4.2.1); MiLo I10.2, the calibration-free algorithm (HQQ, unnamed here, cited in §3.2.2); MiLo I10.3, the low-rank compensators (LoRC, cited in §3.1.2); MiLo I10.6 "binary manipulation based de-quantization" ([Kim 2022] in §3.3).
    - Never cited: AI Metropolis I6.1 "out-of-order execution" and I6.5 "Similar to the scoreboard in out-of-order execution algorithms".
  - Suggestion: in the introduction's design summary, give an outside technique a slot only when the sentence says "similar to / inspired by / following X" with X named. Otherwise defer to the design section.
  - Confidence: medium-high for the deferral; medium for classic architecture techniques, which a reviewer could accept either way.

- **Rule: a prior-work phrase whose works the paragraph has not named yet gets a prior_work slot. This includes a verdict's subject ("Although many caching schemes have been proposed, they ignore ...").**
  - What the papers do: the phrase stays bare when the next 1-4 sentences name its members with citations.
  - Evidence: 5 cases in 3 papers.
    - VaLoRA B15.4 "current LoRA model inference systems struggle to process them efficiently" and B15.5 "we measure three state-of-the-art systems", followed by B15.6 "Punica [25] and S-LoRA [69] ... dLoRA [82]".
    - MiLo I7.1 "State-of-the-art methods suffer from calibration data bias", followed by GPTQ and AWQ.
    - TurboFFT B5.3 "Existing ABFT schemes detect errors ..." and B6.4 "widely discussed", followed by B6.5 and B6.6.
  - Suggestion: apply the Step 2 forward check ("whose instances the next one to three sentences give") to prior_work phrases and verdict subjects too. In TurboFFT the named members come 4-6 lines later, across equations.
  - Confidence: medium-high.

- **Rule (Step 2): a textbook mechanism explanation is bare, and the technique is cited where the paragraph first names it.**
  - What the papers do (two small deviations, 2 papers):
    - TurboFFT cites its FFT textbook not where FFT is first named (B4.1) but at the paragraph's last sentence, the one stating the O(N log N) complexity (B4.5).
    - VaLoRA cites inside a mechanism walk-through: B2.5 "feeds into LLM [17, 28, 77, 42]" (4 model instances for a bare class noun) and B2.6 "autoregressive pattern [50, 89]" (vLLM and Orca as pointers).
  - Suggestion: none needed. The current rule gives a defensible result, and a missed citation here costs little.
  - Confidence: low.

- **Rule: a name gets one work, its origin or official page.**
  - What the papers do: for a library-backed method, authors cite paper + repository, and for an implementation they ran, they cite the repository as its own entry.
  - Evidence: 2 papers. MiLo pairs GPTQ with the AutoGPTQ repo in all 3 GPTQ brackets of the introduction (I4.1, I5.3, I6.3). AI Metropolis cites the GenAgent repo (I4.3, I7.2) where it uses the code, and the paper (I2.3) where it discusses the study.
  - Suggestion: when the sentence says the authors ran or traced an implementation, its repository may be the work for that spot.
  - Confidence: medium that this is what authors do; low that it matters for the tool's score.

- **Rule: a trend or adoption sentence cites instances of the class.**
  - What the papers do: mostly confirmed (see below). When a "growing interest in using X for Y" sentence lists no instances and none follow, authors cite a survey instead.
  - Evidence: AI Metropolis I1.3 [Wang et al. (2024)] and I1.4 [Xi et al. (2023)], both surveys. VaLoRA I1.1 "success of LLMs in NLP applications [7, 8, 10, 13, 56]" cites 4 web listicles plus 1 survey; do not imitate the listicles. In total, 3 sentences in 2 papers.
  - Suggestion: allow a survey as the work for a trend sentence that has no instance class to sample, such as an interest in an application rather than a technology.
  - Confidence: medium.

- **Case the rules miss: an introduction challenge whose evidence the motivation section gives later.**
  - Evidence: VaLoRA I6.1 "a vision application often involves diverse external knowledge" is bare, while the same claim in B15.2 is cited [43, 31]. 1 case.
  - Suggestion: none. The tool would cite I6.1 as a claim; that is harmless and arguably better.
  - Confidence: low.

- **Observed outside my label scope: a citation in the conclusion.**
  - Evidence: TurboFFT's conclusion cites 7 works, all the authors' own, in a future-work sentence. 1 paper.
  - Suggestion: the owner's "never in the conclusion" rule should stay. This is self-promotion, not evidence.

### Rules my papers confirm

- **The paper's own content is never cited.** VERDICT 0/18, OWN_CLAIM 0/18, RESULT 0/22, ROADMAP 0/7, DEF 0/8. OWN_IDEA is 1/54 and OWN_OBS 1/51, and both exceptions cite an outside thing the sentence uses. This holds in 4 of 4 papers.
- **The introduction of a list is bare** (MiLo I4.2 "applying existing quantization methods to MoE models is hard:", VaLoRA I8.2 and I12.1).
- **A general sentence whose instances follow is bare:** 18 FORWARD labels in 4 of 4 papers (AI Metropolis I2.1, MiLo I1.3, TurboFFT I1.1).
- **A sentence that goes on describing a work cited earlier in the paragraph is bare** (17 COVERED, e.g. VaLoRA B3.3-B3.4 and B3.6-B3.8 after LoRA). **Phrases pointing back are bare** (VaLoRA I3.5 "these efforts", MiLo I5.12 "existing work").
- **A work is cited again within a paragraph only for a new claim.** VaLoRA B3.2 and B3.5 re-cite LoRA [40] for two distinct facts, and the plain mechanics sentences between them stay bare.
- **Trend and adoption sentences cite instances of the class as a category:** 8 of 10 cited trend sentences, 4 of 4 papers (MiLo I1.1, I4.1; VaLoRA I1.1, B1.1; AI Metropolis I2.2, I2.3). Categories hold 2-6 works in the introduction, within the cap of 7. In background the maximum was 4.
- **A list of applications, tasks or named instances gets one citation per item:** 5 lists in 4 papers (AI Metropolis I1.2, TurboFFT I1.2, VaLoRA B1.4, MiLo I3.1, AI Metropolis I3.2's frameworks).
- **A claim gets 1-3 works that state it:** all 17 distinct EVIDENCE sentences fall in that range.
- **A fact or number gets a source document:** papers, a DOE report, IEEE Spectrum, a web page (VaLoRA I2.5 and B2.2; TurboFFT I1.3, I1.6, I2.1, I2.2).
- **A prior-work phrase uses the works the paper discusses elsewhere:** 6 of 7 brackets draw at least two thirds of their works from the paper's own pool, and 4 of 7 exactly. They hold 2-4 works, within the cap of 5. "Recent" groups hold only works from 2023-2024.
- **A named system or model gets its origin, or its official page for commercial models.** 25 ORIGIN sentences. GPT-4o, Claude 3.5, o1, ChatGPT and Snowflake Arctic are cited with product pages, in 3 of 4 papers.
- **For a broad concept, a well-known system, textbook or survey may stand in for the origin:** VaLoRA B2.3 (ViT, cited with CLIP), B2.6; TurboFFT B4.5 (textbook), B8.2; MiLo I1.4 (MoE, cited with instances).
- **Household names and testbed hardware are bare:** A100 in MiLo I2.2 and TurboFFT I7.3; MPI in TurboFFT I4.4; FFTW in I4.5; PyTorch in VaLoRA B15.6, whose einsum doc page is cited. The one exception is VaLoRA B15.8, which cites an A100 product page in a motivation measurement setup.
- **Captions cite only the names of outside models and datasets shown, never claims:** VaLoRA B5.3, B19.1, B20.1, B21.1. The other 30 caption labels are bare.
- **Footnotes are cited:** VaLoRA B16.1 "Einstein summation convention [32]".
- **The cap of 15 citations per sentence is just enough:** TurboFFT I3.2 has exactly 15, in 3 brackets of 4 + 6 + 5.
