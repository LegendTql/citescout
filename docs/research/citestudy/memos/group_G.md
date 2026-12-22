# Group G rules memo (200 citation instances)

Data: two papers only. About 100 rows come from EuroSys 2025 *CacheBlend* (LLM KV-cache reuse for RAG, rows 0-99) and about 100 from SOSP 2023 *Validating JIT Compilers via Compilation Space Exploration* (Artemis; JVM/JIT fuzzing, rows 100-199). Everything below is limited to these two papers; both are mostly marker lists in related-work and background text, so the findings lean towards list-style citations.

## 1. Counts (n = 200, computed from the label file)

| Field | Distribution |
|---|---|
| anchor_type | named_entity 71, technique 49, topic 36, claim 29, term 9, fact_number 5, other 1 |
| role | example_in_list 45, support_claim 38, compare_contrast 32, background 31, use_or_build_on 23, baseline_or_eval 21, credit_origin 7, other 3 |
| granularity | phrase 82, word 63, clause 55, sentence 0 |
| substitutable | some 101, no 69, yes 30 |
| abstract_sufficient | yes 102, partial 63, na 23, no 12 |
| support_location | abstract 117, title 36, not_a_paper 23, body_only 16, unknown 8 |
| findability | keyword_search 92, name_lookup 55, known_classic 23, chained 18, own_or_group_work 11, unknown 1 |

Other facts: 23 rows are not papers (blogs, docs pages, GitHub tools, vendor pages); 3 rows are extraction errors; 24 originator=no vs 57 yes. Cross-tabs: named_entity rows are abstract_sufficient=yes in 49 of 71; claim rows are only partial/no/na in 26 of 29 (yes in 3).

## 2. Candidate rules

**R1. When the anchor is a named system/tool/algorithm right before the marker (esp. after "e.g.", "such as", "like", "we use"), the right citation is the paper that introduced that name; check by matching the name against the cited title, then its abstract.**
- "several systems ... e.g., vLLM [36], SGLang [59], and RAGCache [33]" -> *Efficient memory management for LLM serving with PagedAttention* (name is only in abstract), *RAGCache* (name in title).
- "such as Mamba [26] and Griffin [17]" -> *Mamba: Linear-time sequence modeling...*, *Griffin: Mixing gated linear recurrences...*
- "like Csmith [59] and YARP-Gen [32,33]" -> *Finding and Understanding Bugs in C Compilers* (title does not contain "Csmith", so title matching fails; need abstract/knowledge).
- Exceptions: the name is a library or tool, not a paper ("SentenceTransformers" -> *Sentence-BERT*; "JavaFuzzer", "JFuzz", "Runpod" -> web pages/repos); the cited paper's title differs from the entity name (dexfuzz -> *Application of Domain-Aware Binary Fuzzing...*; JOpFuzzer -> *Detecting JVM JIT Compiler Bugs via Exploring Two-Dimensional Input Spaces*; "JIT-Picker" -> *Jit-Picking*).

**R2. When a sentence is "X (system name) <verb>s ..." describing what a named related work does, the right citation is that work, and the sentence must be consistent with its abstract; check abstract for the verb phrase.**
- "classfuzz leverages code coverage to guide bytecode mutation and generation [11]" -> *Coverage-Directed Differential Testing of JVM Implementations*.
- "Hermes inserts semantics-preserving code into the live area [51]" -> *Finding Compiler Bugs via Live Code Mutation*.
- "Orion randomly prunes the dead code from a seed program [27]" -> *Compiler Validation via Equivalence modulo Inputs*.

**R3. When the anchor is a category phrase followed by a marker group ("recent work that reduces KV cache storage sizes [28,35,42,43,45,58]", "Another line of work [19,43,58] focus on dropping the unimportant KV vectors", "side channels of JIT compilation [4,5]"), any paper whose title/abstract is about that category fits; check by topic similarity of abstract to the phrase.**
- These rows are mostly `substitutable=some/yes`, `abstract_sufficient=yes`. Fits: *Scissorhands*, *H2O*, *KIVI*, *GEAR* for KV compression; *JIT Leaks*, *JVM Fuzzing for JIT-Induced Side-Channel Detection* for JIT side channels.

**R4. When a sentence states a qualitative claim of prevalence/difficulty ("is challenging", "insufficient to explore ... thoroughly", "well-studied property", "are deemed more difficult, important, and harmful"), the right citation is one or several works that exhibit or argue the claim; check by looking for the claim's key words in the abstract, and expect only partial support.**
- "generating syntactically and semantically valid test cases is challenging [10,11,21,37,64]" -> *History-Driven Test Program Synthesis for JVM Testing*, *Coverage-Directed Differential Testing*.
- "attention sparsity, a well-studied property ... [14,15,43,58]" -> *H2O*, *Scissorhands*, *Performers*.
- Claim rows are partial/no/na for abstract sufficiency in 26 of 29 cases, so abstract-only verification is weakest here.

**R5. When a sentence has a specific number or measured fact, the citation is a specific source and the support lives in the body or on a web page; check by retrieving full text or the page, not the abstract.**
- "four thousand tokens (a typical context length in RAG [33])" -> *RAGCache* (body_only).
- "getting rid of the prefill phase can double the throughput [60]" -> *DistServe*.
- "128 tokens (a popular number [29])" / "512-token chunks [29]" -> LlamaIndex blog "perfect chunk size" (not a paper); "tremendous user base [13]" -> *Android Statistics* page.

**R6. When a sentence uses "we use / we adopt / we implement ... following X" about tools or datasets in the evaluation, the right citation is the originating paper or tool page of that resource; check by exact name match.**
- "We evaluate CacheBlend on Mistral-7B [30], Yi-34B [56] and Llama-70B [2]" -> *Mistral 7B*, Yi tech report, LLaMA.
- "2WikiMQA [27]", "Musique [51]", "SAMSum [25]", "MultiNews [20]" -> each dataset's own paper.
- "reduced it automatically using Perses [57] and C-Reduce [52]" -> *Perses: Syntax-Guided Program Reduction*, *Test-Case Reduction for C Compiler Bugs*.

**R8. When the anchor is a coined term or an established concept with a "well-known / also termed / novel" cue, the right citation is the originator if one is well-known; check by earliest publication on that term.**
- "metamorphic testing [9]" -> *Metamorphic testing: a new approach for generating next test cases* (1998); "programming-by-sketch" -> *Program Synthesis by Sketching*; "Rotary Positional Embedding or ROPE [50]" -> *RoFormer*; "the well-known lost-in-the-middle issue [40,54]" -> *Lost in the middle* plus a follow-up.
- Exceptions: "On-Stack Replacement (OSR) ... [15]" cites an adaptive recompilation paper, not the original OSR work; "programming-by-sketch" second ref is *Skeletal Program Enumeration* (not the origin).

## 3. How these authors chose which papers

- Mixed recency vs classics: CacheBlend cites mostly 2023-2024 arXiv/OSDI/SOSP papers (field is new), plus classics for fundamentals (*Attention is all you need*, *MapReduce*, ROUGE, Sentence-BERT). The JIT paper cites 1960-2023 (McCarthy 1960, SELF 1989, Csmith 2011, EMI 2014) and recent 2022-2023 fuzzers.
- Venue: of rows with index data, most are CCF A venues (OSDI, SOSP, PLDI, ICSE, S&P, USENIX Security); the JIT paper's list is almost entirely CCF-A, suggesting authors favor top venues, while CacheBlend freely cites arXiv preprints (Prompt Cache, GEAR, Sarathi).
- Completeness over selectivity: reference groups of 5-14 markers ("generative [2,17,19,21,37,44,54,60]") show list-completeness is valued; the same paper is reused in several slots (CodeAlchemist, FuzzJIT, Perses, RAGCache appear 3-5 times).
- Self/group citations: 11 rows flagged own_or_group_work (e.g., *Fast context loading* = CacheGen for CacheBlend; Skeletal Program Enumeration, EMI, Athena, Hermes for the JIT paper). These are based on my knowledge of author overlap, confidence medium.

## 4. Hardest cases for an automatic tool

1. Non-paper references: three CacheBlend blogs for "widely used in personal assistance, AI healthcare, and question answering"; no abstract; substitutable by any blog. A tool should classify the slot as "any evidence of popularity", not look for one paper.
2. Name/title mismatch: "Csmith" -> *Finding and Understanding Bugs in C Compilers*; "StableGen" -> *Sarathi* (reference title differs from the name); "dexfuzz" and "JOpFuzzer" are in neither title.
3. Sentences with no noun anchor: "[19,31,32,43,55,58] can be complementary to CacheBlend" - the slot is defined by the previous sentence.
4. Same ref, different slots (*RAGCache* as prefix-caching example, RAG context-length number, and KV access-pattern optimizer): fit depends on the anchor, not on the paper alone.
5. GROBID mismatches: "Perses [57] and C-Reduce [52]" mapped to *Jitk* and Perses; "Figure 16" parsed as a citation of PaLM; same survey mapped to two different markers. 3 rows extraction_error.
