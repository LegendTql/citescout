# Group B rules memo (CiteScout citation study)

Data: 207 citation instances from two papers: SIEVE (NSDI'24, 142 rows, caching) and Mooncake (FAST'25, 65 rows, LLM serving). All claims below are about these two papers only; both are single-topic, list-heavy introductions/related-work sections, so generalisation is untested. 23 rows cite non-papers; 13 are flagged extraction_error (mangled titles, split sentences, missing refs).

## 1. Counts

| Field | Counts |
|---|---|
| anchor_type | named_entity: 85 | claim: 54 | technique: 37 | fact_number: 16 | topic: 9 | term: 6 |
| role | example_in_list: 76 | support_claim: 75 | background: 24 | baseline_or_eval: 11 | use_or_build_on: 8 | compare_contrast: 8 | credit_origin: 5 |
| granularity | word: 90 | phrase: 67 | clause: 50 |
| substitutable | no: 96 | some: 59 | yes: 52 |
| abstract_sufficient | yes: 84 | partial: 74 | no: 25 | na: 24 |
| support_location | abstract: 75 | title: 60 | body_only: 48 | not_a_paper: 23 | unknown: 1 |
| originator | na: 83 | yes: 83 | no: 41 |
| findability | chained: 55 | known_classic: 52 | name_lookup: 45 | own_or_group_work: 30 | keyword_search: 25 |

Named entities (85 rows): 77 cite the originating work, 80 are non-substitutable, 61 are confirmable from title+abstract. Claims (54 rows): 38 substitutable by any reasonable paper, only 4 fully confirmable from the abstract (43 partial). Fact_numbers (16 rows): 13 body_only, 11 abstract_sufficient=no, 8 non-substitutable.

## 2. Candidate rules

**R1. When a capitalised name directly precedes the marker ("ARC [67]", "MemC3 [47]", "vLLM [14]", "We use the SIEVE [19]"), the right citation is the paper that introduced that system; check by matching the name against the cited title, then its abstract.** Examples: "LHD [16]" -> LHD: Improving cache hit rate by maximizing hit density; "SGLang [17]" -> Efficiently programming LLMs using SGLang; "Orca [13]" -> Orca: A distributed serving system. Exceptions: the name is not in the title (vLLM -> "Efficient memory management for LLM serving"; LRB -> "Learning relaxed Belady"; HALP), so alias lookup is needed; the cited work is a variant or predecessor ("GDSF [29]" -> Cost-Aware WWW Proxy Caching = GreedyDual-Size; "MQ [105]" -> TPDS extension; "TinyLFU [42]" -> size-aware extension).

**R2. When the named thing is software or a product without a paper ("such as ATS [2], Nginx [7], Redis [9]", "Cachelib [37]", "FasterTransformer [33]", "Kimi [5]"), the right citation is the official web page/repo; a paper index cannot verify it, so check URL/domain and name only.** 23 rows. Exception: the same name ("Cachelib") is cited to a paper elsewhere ("Meta [20]" -> The CacheLib caching engine), so the target can vary by sentence.

**R3. When the sentence is a "such as / e.g. / for example" list of names, the right citations are the canonical papers of each name, and completeness matters more than ranking; check each member independently.** "LRUk [70], TwoQ [60], SLRU [61] ... GLCache [93], and HALP [80]" (19 papers); "Production-grade systems like FasterTransformer [33], TensorRT-LLM [34], and DeepSpeed Inference [35]". Counter-example: "SLRU [55]" was resolved to the Facebook photo caching paper (likely a marker mismatch), so list members can be wrong.

**R4. When a quantity or measurement is attached ("0.6 to 0.8 [26]", "0.56 [49]", "Netflix used 18,000 servers ... [68]", "up to 1 million tokens [20]"), the right citation is the specific source of that number; check by finding the number in the body/table, not the abstract.** Almost never abstract-confirmable (11 of 16 no). Several sources are blog posts or slides (Netflix tech blog, Twitter slides distinct from the OSDI paper), so a paper-only retriever will miss them.

**R5. When a general empirical claim is followed by a long marker list ("Web cache workloads typically follow Power-law distributions [20,26,27,...]", "reduce user request latency [14,21,22,...]"), any of several topically close papers fit; check topical match in title/abstract and accept breadth.** 38 of 54 claims are substitutable "yes". Exception: a hedged qualifier ("One consistent finding from past workload characterization work") points to measurement studies, not systems papers. Odd members exist (YCSB for Zipf workloads; Bonfire for CDN WAN cost), showing list members are loosely checked.

**R6. When a term is coined or defined ("quick demotion", "goodput", "elastic sequence parallelism", "chunked prefill"), the right citation is the paper that introduced it; check by searching the term in title/abstract, else body.** "goodput ... in other research [8,15]" -> DistServe (originator) plus LoongServe (user). Exception: "SIEVE performs quick demotion [87]" cites a 2002 paper on demotion, not the coiner; self-coined terms point to the authors' own HotOS paper.

**R7. When the cue is "previous work shows/reports X" with a mechanism-specific X ("both LIRS and ARC exhibit Belady's anomaly [50,85]", "ghost queue size can impact efficiency [85]"), the right citation is a paper whose body contains X; check by full text, since title/abstract rarely mention it.** Candidates are 1-2 specific works (substitutable "some").

**R8. When the cue is "existing approaches ... typically restrict / However", the cited works are typically a few named systems whose design is limited in that way; check by the design section.** "existing approaches [16][17][18] typically restrict caching to local HBM and DRAM" -> Prompt Cache, SGLang, Preble. The limitation is not in their abstracts.

**R9. When several references follow one technique phrase ("separating prefill servers from decoding servers [7][8][9]", "sequence parallelism [21]...[27]"), pick the 2-3 canonical papers; recency (2023-24) and venue (OSDI/ISCA/SOSP) dominate.** The same triple (Splitwise, DistServe, TetriInfer) recurs in 4 sentences.

**R10. Dataset/trace/platform names in evaluation ("traces from Twitter [97], Meta [10], Wikimedia [1]", "Leval [29]", "Cloudlab [40]") cite the paper or page that released/described it; check by name in title or page.** Same dataset can have two refs (TencentPhoto: SNIA page and ICS paper).

## 3. How authors chose references

- Classics for old algorithms (LRU-K 1993, 2Q 1994, ARC 2003, LIRS 2002; 52 rows known_classic) and recent papers for current systems/LLM serving (mostly 2023-24). Completeness over selectivity in lists.
- Self-citation is heavy in SIEVE: 30 rows own_or_group_work (Segcache, Twitter analysis, libCacheSim, quick-demotion HotOS, S3-FIFO, GL-Cache, C2DN, EC-Cache), mostly for background claims and the authors' own tools.
- Industry/web sources carry specific numbers and software (Netflix blog, Meta docs, wiki pages): 23 non-paper rows.
- Chained discovery is visible in long lists that mix on-topic and tangential items (55 rows chained, e.g. Zipf evidence list), plausibly copied from other related-work sections. This is my inference, not observed.

## 4. Hardest cases for a tool

1. Number-bearing claims whose source is a blog/slide ("Netflix ... 18,000 servers [68]"; "Twitter ... in 2020 [96]" vs the paper [97]).
2. Names absent from the cited title (vLLM, LRB, HALP, TencentPhoto) and acronym/spelling variants (Fast-Serve vs FastServe).
3. Variant vs original (GDSF -> GreedyDual-Size; MQ [105] vs [106]; TinyLFU extension; GPT -> GPT-2 report).
4. Marker mismatch or mangled extraction ("SLRU [55]"; "Emmett Witchel, and others. Learning relaxed Belady..."; sentence split across rows for "0.71-0.76 [51]").
5. Huge lists ("rich literature [12, 17-19, ... 102]"), where individual fit cannot be judged and the reference list was missing.
6. Mechanism claims whose evidence is body-only (Belady's anomaly for ARC/LIRS).
