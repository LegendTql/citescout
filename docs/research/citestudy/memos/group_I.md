# Group I rules memo (200 rows: 100 from an HPCA 2024 PIM-simulator paper, 100 from USENIX Security 2023 "Glaze")

Caveat: only two papers, one architecture and one security/ML; they are not typical systems papers. Rules below are hypotheses from this sample. Most labels are medium confidence (144 of 200); 23 are low.

## 1. Counts (n = 200)

| field | counts |
|---|---|
| anchor_type | topic 73, claim 40, named_entity 35, technique 18, other 15, term 14, fact_number 5 |
| role | example_in_list 82, support_claim 48, use_or_build_on 20, background 19, other 13, compare_contrast 11, baseline_or_eval 6, credit_origin 1 |
| granularity | phrase 121, clause 42, word 35, sentence 2 |
| substitutable | some 142, no 45, yes 13 |
| abstract_sufficient | na 71, partial 69, yes 54, no 6 |
| not_a_paper | true 59, false 141 |
| extraction_error | true 13 |

The "other" anchor type is mostly extraction errors. The HPCA paper is list-heavy (59 of 100 rows are example_in_list). The Glaze paper is claim-heavy (40 support_claim) and cites news and web pages (42 of 100 rows are not papers).

## 2. Candidate rules

**R1. A bare name or product right before the marker: the cited work is the origin of that name (or its vendor documentation), and nothing else will do.** Check by matching the name against the title, or the abstract if the title lacks it. Examples: "Ramulator" cited to Ramulator: A Fast and Extensible DRAM Simulator; "MultiPIM" cited to MultiPIM: A Detailed and Configurable Multi-Stack PIM Simulator; "Fawkes ... and LowKey" cited to their own papers; "LPIPS (Learned Perceptual Image Patch Similarity)" cited to The unreasonable effectiveness of deep features as a perceptual metric (name only in the body/abstract, not the title). Exception: "Ramulator-PIM [66],[133],[134]" cites the Ramulator paper, a component, not the origin of the named framework.

**R2. "we use / we employ / we base on / validate using" plus a named artifact: the work that introduced the artifact; check that the title or abstract names the artifact, and that a cited repository is used when no paper exists.** Examples: "we employ a first-row, first-come-first-serve (FR-FCFS [69])" cited to Memory Access Scheduling; "we validate our uPIMulator using PrIM" cited to the PrIM benchmark repository; "We use SD version 2.1 in the paper" cited to the Stable Diffusion v2.1 release post (version-specific, so the origin paper would be wrong).

**R3. "e.g.," / "such as" / "like" / "a variety of ..." plus a topic phrase: any of several on-topic papers will do; check that the title or abstract matches the topic phrase, not the specific claim.** Examples: "a variety of PIM or near-memory processing studies" (36 refs: GraphP, Newton, NDA, Chameleon); "technical research breakthroughs" (eDiffi, Re-Imagen, Imagic); "programming model" (A Modern Primer on Processing in Memory). Exceptions: weak fits are tolerated (a DRAM TRNG paper under "among many others"; Scheduling Techniques for GPU-with-PIM under "programming model"; DCGAN under text-to-image architectures). A tool should accept topical adjacency here, not demand exact matches.

**R4. A sentence stating a quantity or a dated event: the work must be the specific source of that quantity; check the body or the web page, since the abstract rarely contains it.** Examples: "SD training takes over 277 GPU months ... costs around $600K" cited to Stable Diffusion v2.1 and DreamStudio Updates; "More than 67% of art pieces showcased on a popular AI-art-sharing website" cited to Community Showcase; "In November 2022, artists organized a large protest against ArtStation" cited to The Verge article. Only 5 rows are fact_number, all substitutable no or some, mostly non-papers.

**R5. "X states / reports / prior work in [n] reports" attributing a finding: the cited work must contain that finding; check against the abstract first, then the body.** Examples: "UPMEM states that such scheduling constraint is enforced to obviate the need ... [55]" cited to The True Processing In Memory Accelerator (a Hot Chips talk, body only); "prior work in [48] reports similar observations" cited to Benchmarking a New Paradigm (abstract suffices). Vendor talks and slides are the main case where abstract_sufficient is "no".

**R6. A generic claim about the world in an introduction (adoption, harms, events): news or web articles from the right year are acceptable; check topic and date, not authority.** Examples: "AI-art ... have won awards at established art conventions" cited to a New York Times article; "Artists are fighting back via lawsuits" cited to BuzzFeed News and a law-firm notice. Glaze's introduction and background cite news for most claims (59 of 200 rows are not_a_paper overall).

**R7. "Compared to earlier / Different from / unlike" plus a named class: cite the earlier class members, check they belong to the class named.** Examples: "unlike popular PIM simulators like MultiPIM or ZSim+Ramulator"; "Compared to earlier models based on GANs or VAE" cited to DF-GAN, DM-GAN; "Different from the L p distance used in previous work" cited to Towards evaluating the robustness of neural networks.

**R8. A named well-known method used as a building block: the original paper is cited even when the paper's title does not contain the name, so a tool must read the abstract.** Examples: "CLIP" cited to Learning transferable visual models from natural language supervision; "CelebA" cited to Deep learning face attributes in the wild; "WikiArt dataset" cited to Large-scale classification of fine-art paintings. Name-in-title matching would miss these (only 31 of 200 rows have the support in the title).

**R9. Technique phrases "X is often a pair of VAE", "generative models are trained to interpolate": cited to a paper that uses or exemplifies the idea, not the originator; check the body, not the title.** Examples: "variational autoencoder (VAE) [65,67]" cited to DALL-E and Latent Diffusion rather than the VAE paper; "image cloaking" cited to Face-off and LowKey rather than the earliest cloaking paper. Counter-example: "associating these regions ... with the victim artist's name" cited to Textual Inversion and DreamBooth, which are origins of the technique.

**R10. A reference ending in a mangled sentence (".)", "[77].", "Figure16.", "line [33][34][35]") is a parsing artefact: skip it.** 13 rows. Line numbers in code listings were parsed as citation markers (rows with markers [33], [36], [35]).

## 3. How these authors chose which papers

- Lists dominate: 82 of 200 rows are example_in_list, with 142 "some" substitutable. Related-work lists are long (36 refs in one HPCA sentence, 12 in the intro). A single member is rarely required, so completeness of coverage mattered more than individual choice.
- Recency and venue: the HPCA paper cites top architecture venues (ISCA, MICRO, HPCA, ASPLOS) and its own community's work; the Glaze paper cites CVPR, ICLR, S&P, USENIX Security and arXiv (eDiffi, Re-Imagen) for 2022-23 ML, but classics for datasets (ImageNet 2009, CelebA 2015).
- Self and group citation: 9 rows were tagged own_or_group_work. For example, the UPMEM characterization works (Benchmarking a New Paradigm, PrIM) and Post-breach recovery (a Glaze-author paper) appear in slots where other papers would also serve. This is an inference from author surnames and my own knowledge, so confidence is low to medium.
- Industry and web sources: vendor docs and slides (UPMEM SDK, Hot Chips, Intel manual, Arm DynamIQ) are the only source for hardware facts; Stability, Midjourney, civitai.com and Verge/NYT/Reuters stories are the source for ecosystem facts. Named software is cited by its page, even when a paper exists (CUDA, PrIM, UPMEM SDK).
- Findability: keyword_search 77, name_lookup 50, known_classic 29, chained 23; chained is my guess for long lists where later entries are only loosely on topic (D-RaNGe, QUAC-TRNG under PIM).

## 4. Hardest cases for a tool

1. Hardware/vendor facts with no paper: "revolver pipeline [54]" cited to a vendor ISA document; abstract-based verification is impossible (not_a_paper 59).
2. Marker position vs. anchor in lists: "technical research breakthroughs [4,11,37,46,52]" and "SIMT control divergence [73]..[79]" do not say which item supports which sub-phrase (Fawkes vs. LowKey are clear, but "dense/sparse linear algebra, databases, ... encryption [48],[49],[52],[71],[126],..." is unmappable).
3. Loose fits: DCGAN, DRAM TRNG and "Scheduling Techniques for GPU Architectures with PIM" accepted for narrow slots; a strict fit-checker would reject them.
4. Bundle names: "Ramulator-PIM [66],[133],[134]" and "ZSim+Ramulator [66]" are cited to components.
5. Author-name anchors ("Lee et al. [14]", "Radiya et al. [64]") must be resolved by surname, not topic.
6. GROBID artefacts: markers split by commas ("[34,", "57,"), equation numbers "(1)", line numbers, and figure captions.
7. Specific numbers drawn from the cited page ("277 GPU months", "67%", "$200K") that no abstract contains.
