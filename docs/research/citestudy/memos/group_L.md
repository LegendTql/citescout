# Group L rules memo (248 citation instances)

Source papers: LLM.265 (MICRO 2025, tensor compression with video codecs; ~100 rows), CausalSim (NSDI 2023, trace-driven simulation and causal inference; ~85 rows), IMSR (ICDE 2023, incremental multi-interest sequential recommendation; ~63 rows). Many rows are one marker inside a multi-cite group, so counts reflect marker instances, not distinct references. Three papers only: rules below are hypotheses from this sample.

## 1. Counts

| field | counts (n=248) |
|---|---|
| anchor_type | named_entity: 92, claim: 54, topic: 42, technique: 40, fact_number: 11, term: 5, other: 4 |
| role | support_claim: 73, example_in_list: 43, baseline_or_eval: 41, use_or_build_on: 29, compare_contrast: 26, background: 26, credit_origin: 7, other: 3 |
| granularity | phrase: 131, word: 60, clause: 57 |
| substitutable | some: 136, no: 95, yes: 17 |
| abstract_sufficient | yes: 129, partial: 61, no: 34, na: 24 |

Other: not_a_paper 21 rows (software, model cards, standards, web pages); 15 extraction errors (mangled references, equation markers, garbled tables); originator = yes 80, no 53, na 115; findability is mostly name_lookup (93) and keyword_search (93), known_classic 49, own_or_group_work only 9 (a lower bound, my knowledge of authors is limited).

## 2. Candidate rules

**R1. When a named system/benchmark/model sits directly before the marker ("SmoothQuant [85]", "BBA [35]", "MIND [5]"), the right citation is the paper that introduced it; check by matching the name against the cited title or the abstract's coined name.** Examples: "such as SmoothQuant" -> SmoothQuant: Accurate and Efficient Post-Training Quantization...; "FESTIVE [38]" -> Improving fairness, efficiency, and stability in HTTP-based adaptive video streaming (FESTIVE); "MimicNet [77]" -> MimicNet: Fast performance estimates. Exceptions: the name is not in the title (LimaRec -> "Rethinking Lifelong Sequential Recommendation with Incremental Multi-Interest Attention"; ASAP7 -> design-flow paper; "Astra-SIM" cited to the ASTRA-sim2.0 follow-up; "Panthon's calibrated emulators" -> Pantheon); abstract-only match then fails.

**R2. When the sentence reads "X, such as A [1], B [2], C [3]" (e.g., "such as", "e.g.", "include"), each cited paper must be an instance of category X; check title/abstract for the category word.** Examples: "pipeline parallelism (PP) [30,31]" -> PipeDream, GPipe; "post-training quantization (PTQ) techniques [10,25,42,80]" -> QuIP, GPTQ, AWQ, QuIP#; "adaptive bitrate (ABR) algorithms [35,50,63,75]" -> BBA, Pensieve, BOLA, MPC. Substitutability is "some": the lists are interchangeable with other canonical works, but those named are the field's classics.

**R3. When a number or specific measurement is stated ("30% to 95% of the total training costs", "over eighty percent of interests will reappear", "over 600 billion parameters"), the right citation is the exact source of the figure; check by locating the number, usually in the body, not the abstract.** Examples: "communication ... 30% to 95%" -> 1-bit Adam; "over eighty percent of interests will reappear" -> Practice on Long Sequential User Behavior Modeling (MIMN); "over 600 billion parameters" -> DeepSeek-V3 (abstract states 671B). Substitutable: no. Only 11 fact_number rows, of which 7 are body-only.

**R4. When a clause makes a qualitative limitation of prior work ("not general-purpose", "existing works require knowing the expanded model capacity", "assumes throughput does not depend on bitrate"), cite the works that exhibit the limitation; check by reading the cited method's assumptions, which typically live in the body, not the abstract.** Examples: "they are not general-purpose [25,41,42,77]" -> GPTQ, 1-bit LAMB, AWQ, 1-bit Adam; "existing works [16],[17] require knowing the expanded model capacity" -> Net2Net, Expert Gate; "both FastMPC and FESTIVE assume..." -> MPC, FESTIVE. abstract_sufficient is mostly partial for these (the abstract describes the method, not the flaw).

**R5. When a term is introduced with a definitional cue ("is known as", "is called", "is referred to as", "was firstly used for"), cite the paper that coined it or the canonical reference; check by title containing the term and the year being earliest.** Examples: "known as Matrix Completion [19]" -> Exact matrix completion via convex optimization; "fundamental problem of Causal Inference [32]" -> Statistics and causal inference (Holland 1986); "The capsule network [19] was firstly used" -> Dynamic Routing Between Capsules. Exception: "potential outcome matrix in the causal inference literature [61]" -> Rubin potential-outcomes paper (a topic-level origin).

**R6. When the cue is "we use / adopt / follow / implement ... " plus a tool, library, optimizer or metric, cite the original tool paper if one exists, otherwise the software page/repo; check by name lookup.** Examples: "We choose the Adam optimizer [23]" -> Adam; "All implementations use the Pytorch [56]" -> PyTorch; "We use the Earth Mover Distance (EMD) [62]" -> A metric for distributions. Software without a paper (NCCL, LM Evaluation Harness, NVIDIA Video Codec SDK, H.264 IP-core repos) gives not_a_paper; the tool must find a URL/repo, not a paper.

**R7. When the sentence is a benchmark or baseline list in the evaluation ("These tasks include PIQA [9], COPA [66]...", "baselines ... GPTQ [25] and AWQ [42]", "MIND [5] is a typical ..."), cite the benchmark/method's introducing paper; check by name in title.** Examples: HellaSwag, WinoGrande, ARC (title match); COPA (body only: 2011 symposium paper). Datasets are often not papers (Kaggle Twitter Sentiment, Quora Question Pairs).

**R8. When a general area claim is supported by a "many works"/"prior works"/"widely applied" phrase with a bracket range, any few representative recent papers in that area work; check topical match with title+abstract.** Examples: "Recently, many works [5]-[8] argued users have multiple latent interests" -> MIND, ..., MIMN; "Quantization techniques have been widely applied in model compression" -> Quantization and Training of Neural Networks for Efficient Integer-Arithmetic-Only Inference; "growing number of works researching personalized recommendations" -> Caser, GRU4Rec, Group-Buying Recommendation. Substitutable some/yes; tools should accept any on-topic paper but flag off-topic ones.

**R9. When a claim says "as shown in prior works" or "as stated in the previous works", the cited paper must contain the finding itself, not merely the topic; check body, not just abstract.** Examples: "weights ... conform to a normal or bell-shaped distribution [20,42,45]" -> QLoRA, AWQ, LLM-FP4 (abstract does not say it); "channelwise distribution property, as shown in prior works [4,42,85]" -> QuaRot, AWQ, SmoothQuant.

Counter-examples: the citation can be loose. "Amazon recommendations: item-to-item collaborative filtering" for matrix completion progress; "Adaptive Subspaces for Few-Shot Learning" for model expansion; "Generative adversarial networks" is fine but "Adversarial discriminative domain adaptation" is a looser fit; QuIP cited for a quantize-before-codec pipeline.

## 3. How these authors chose papers

Mostly classics and named originators: BBA, BOLA, Pensieve, MPC, GAN, Hinton KD, Adam, Capsules, Candes-Recht/Tao. Lists mix classic and recent (LLM.265: AWQ, GPTQ plus 2024 QuaRot, SpinQuant, QServe; IMSR: 2015-2021 works). Citations to the same group of works repeat across sections (the same 4 quantization papers appear in five sentences; the Puffer paper in six), so the writer keeps a core list and re-attaches it. Group and cross-field choices appear: CausalSim cites the Synthetic Interventions and Causal Matrix Completion papers (likely authors' own group, 9 rows flagged own, low-confidence), and ML/stat textbooks (Pearl; Peters et al.) for causal inference. Industry/web sources appear for products and data: Llama-3 model card, NVIDIA SDK, NCCL, Puffer statistics pages (21 non-papers). Venues: top ML (NeurIPS/ICML), SIGCOMM/NSDI, KDD/CIKM/RecSys; arXiv-only works are common for LLM models.

## 4. Hardest cases for a tool

- Mangled references (GPT-4 report merged with the next entry; Lakhina-Crovella "Anukool Lakhina, and Mark Crovella" with no title; iBox) cannot be matched by title.
- Marker mis-detection: "(14)" equation numbers, "Hidden layers (32,32)", and PDF figure text treated as sentences.
- Ref/name mismatches: "T5 [58]" mapped to Sentence-T5; "Doubly Robust [15]" mapped to "Biases in data-driven networking"; "Inverse Propensity Scoring [33]" cites a 1952 survey-sampling paper, which has no abstract signal.
- Multi-cite groups where each marker has a different role (e.g., "Puffer [2,3]" two dated web snapshots).
- Claims needing body evidence (numbers, "assumes ...", "prior works showed ...") where the abstract does not confirm.
- Sentences where one reference is cited for a whole clause with a loosely related paper (Amazon CF cited for matrix completion progress).
