# Group F rules memo (200 citation instances, 2 papers)

Data caveat: only two papers. ASPLOS'24 "Centauri" (100 rows; LLM-training communication scheduling, ML-systems) and OSDI'22 "XRP" (100 rows; eBPF storage kernel functions, OS/storage). Everything below is observed in these two papers and may not generalise. Labels come from row data plus my own knowledge of the works; confidence is medium on 129 rows, low on 12.

## 1. Counts (from labels/group_F.jsonl, n=200)

| field | counts |
|---|---|
| anchor_type | topic 61, named_entity 60, technique 37, claim 18, term 16, fact_number 6, other 2 |
| role | example_in_list 48, background 47, compare_contrast 39, support_claim 36, baseline_or_eval 14, credit_origin 7, use_or_build_on 7, other 2 |
| granularity | phrase 122, word 43, clause 35, sentence 0 |
| substitutable | some 131, no 60, yes 9 |
| abstract_sufficient | partial 96, yes 54, na 46, no 4 |
| support_location | abstract 89, title 55, not_a_paper 45, body_only 10, unknown 1 |
| findability | keyword_search 65, name_lookup 64, known_classic 58, chained 9, own_or_group_work 2, unknown 2 |
| originator (of 60 named entities) | yes 42, no 13, na 5 |

Also: 45 rows are not_a_paper (38 in XRP), 17 rows are extraction errors, 126 rows sit in a group of 3+ citations in one sentence (101 of them "some" substitutable).

## 2. Candidate rules

**R1. When the anchor is a named system/tool/benchmark/library right before the marker, the right citation is the paper (or software page) that introduces that name; check it by matching the name in the cited title, or in the first abstract sentences.**
- "We implement Centauri within Megatron-LM [33]" -> "Megatron-LM: Training multi-billion parameter language models..."
- "under YCSB [41]" -> "Benchmarking cloud serving systems with YCSB"
- "SplinterDB [40]" -> "SplinterDB: Closing the bandwidth gap for NVMe key-value stores"
- Exceptions: same name, different paper. Centauri cites two different Megatron-LM papers for the same name ([33] arXiv'19 early, [21] SC'21); "Pytorch 2.0.0 [42]" cites the PyTorch FSDP paper; "RocksDB [45]" cites a Facebook NVM-DRAM paper; "VINO [76]" cites a follow-up on misbehaved extensions. So a name match in title is a strong, not sufficient, signal; also allow "system paper by the same group".

**R2. When the named entity is software, a product, a vendor feature, or a standard (NCCL, A100, KPTI-like settings, LevelDB, TokuDB, WiredTiger, SPDK-era products), the right citation is a non-paper (docs, GitHub, vendor page); check by URL/domain and absence of an abstract.**
- "NVIDIA Collective Communications Library (NCCL) [24]" -> NCCL Documentation
- "LevelDB [12]" -> github.com/google/leveldb; "TokuDB [20]" -> Percona product page
- "XDP [28]" -> iovisor.org page (the CoNEXT XDP paper is in the same reference list but this slot cites the web page).
- 45/60 named entities in XRP/Centauri refer to papers, 15 to software pages. Systems-venue authors cite pages freely, so a tool must not discard non-paper candidates.

**R3. When a sentence uses "such as", "e.g.,", "including", "For example" before a name, the slot is an example slot: any of several canonical systems fits, but each marker is tied to the name right before it; check by a name match per marker, not per sentence.**
- "storage engines, such as RocksDB [44], LevelDB [12], TokuDB [12] and WiredTiger [27]"
- "key-value stores (e.g., RocksDB [45], DocumentDB [78], SplinterDB [40], TokuDB [20])"
- "operating systems (e.g., SPIN [35] and VINO [76,79])"
- Counter-example: row with "TokuDB [12]" points to LevelDB's reference, evidently an authors' slip. A tool checking name to cited work would flag it, which is correct.

**R4. When a plural generic noun phrase precedes a marker list ("some frameworks", "Several frameworks", "Recent studies", "compiler-style works", "several libraries and operating systems"), the right citations are a set of papers that each match the phrase's topic; verify each with title+abstract against the phrase, and expect partial fit only.**
- "However, some frameworks [9,17,18,27,28] focus on optimizing the scheduling of a single parallel method" -> TicTac, Breadth-first pipeline parallelism, PyTorch DDP, OOO-backprop, ByteScheduler
- "Several frameworks [2,4,31,39] generate specific communication kernels" -> Synthesizing optimal collective algorithms, GC3...
- "several libraries and operating systems ... directly access I/O devices [7,33,...,84]" -> Dune, IX, Caladan, Shinjuku, Arrakis, Demikernel
- Titles seldom contain the phrase; the abstract usually supports it only partially (96 "partial"), and the list claim (e.g. "single parallel method", "coarse-grained") is often a characterisation by the citing authors, not the cited ones. Tool should score "fits as a member of the cluster", not "states the claim".

**R5. When the sentence ends a contrast ("However", "Conversely", "Most closely related to", "may lack", "but they may miss") after a named or grouped prior work, the right citation is the specific work being contrasted; check by naming the work in the cited title/abstract and by finding the limitation described.**
- "Most closely related to XRP, XDP [28] accelerates networking I/O by adding a hook in the NIC driver's RX path"
- "ExtFUSE [36] allows user space file systems ... to load BPF functions into the kernel"
- "ExtOS [32], a more recent extensible OS, minimizes data movements..." -> "Extos: Data-centric extensible os"
- Contrast claims are the part a tool cannot verify from abstracts; checking only that the cited work is on the same topic is realistic.

**R6. When the anchor is a technical term with a parenthesised acronym in a definitional sentence ("tensor parallelism (TP)", "pipeline parallelism (PP)", "sequence parallelism (SP)", "Berkeley Packet Filter"), the right citation is the paper that introduced or canonically described that term (originator "yes" in about 42/60 entities); check by title match first, then by "introduce/propose" in the abstract.**
- "has evolved into sequence parallelism (SP) [15]" -> "Reducing activation recomputation in large transformer models"
- "pipeline parallelism (PP) [10...]" -> GPipe
- "BPF (Berkeley Packet Filter [67,68])" -> "The BSD packet filter"
- Exception: several refs on the same term are non-originators (Chimera, DAPPLE, Megatron SC'21), giving "some" substitutability.

**R7. When a number or measured result is attributed ("up to 7 GB/s ... as low as 3 µs", "Zhong et al. compared...", "depending on the number of threads"), the right citation is the specific source of the number; check body/tables and the vendor page, not the abstract.**
- "devices can now achieve up to 7 GB/s bandwidth and latencies as low as 3 µs [11,19,24,26]" -> Toshiba XL-FLASH, Samsung Z-NAND, Intel Optane pages (all web pages)
- "Zhong et al. [85] compared the performance improvement..." -> "BPF for storage: An exokernel-inspired approach" (own HotOS paper).
- Only 6 fact_number rows, and all point to either vendor pages or own prior work; abstract_sufficient is "na"/"no".

**R8. When the sentence is a bullet or "we use / we implement / we evaluate" naming a tool in the setup or baseline list, the right citation is the tool's own paper or page; check by exact name match (substitutable = "no" in 13/14 baseline_or_eval rows).**
- "• OOO back-propagation [27]", "• Zero1,2,3 [29]", "We evaluate ... LLaMA [35]", "NCCL 2.14 [24]"
- Exception: version/artifact mentions ("Pytorch 2.0.0 [42]") may use a nearby paper.

## 3. How these authors chose which papers

- **Venue/recency:** Centauri's ref list is recent and system-venue heavy (2019-2023: ASPLOS, OSDI, SOSP, NSDI, EuroSys, SC, VLDB); arXiv preprints (TicTac, Breadth-first, Chimera-like) are cited when closely related. XRP cites 1994-2021 widely: SPIN/VINO/XN (1994-1997) as classics alongside 2019-2021 systems (Caladan, Shenango).
- **Lists try to be complete rather than selective:** 12-item near-storage-compute list (NGD, SmartSSD, Willow, INSIDER, RecSSD...), 13-item eBPF-use list, 8-item "real-world databases" list. Items in a list are typically weakly tied to the phrase; completeness matters more than fit.
- **Industry/web sources:** 45/200 rows are non-papers, nearly all in XRP (38/100) as vendor pages, GitHub repos, man pages, blogs (Cloudflare, Katran, Cilium). The XDP concept is cited by a web page even though the paper exists.
## 4. Hardest cases for a tool

1. **Same name, different citation.** "Megatron-LM [21]" vs "[33]", "Pytorch 2.0.0 [42]" -> FSDP paper, "RocksDB [45]" -> Facebook NVM paper, "VINO [76]" -> follow-up. Name matching fails; the tool needs "closely related work by same group" logic.
2. **Software/web references with no abstract** (LevelDB, TokuDB, NVMe media pages): nothing to match against; need URL/name heuristics.
3. **Table/figure/code text merged into the sentence** (Centauri comparison table with ticks; XRP Listing 4; "Figure11."): 17 extraction errors; anchor positions unreliable. Marker "[42]" appears after "better overlapping" where FSDP was meant.
4. **Reference list misalignment or slips:** "user space file systems [73,74]" -> an FPGA compression paper; "TokuDB [12]" -> LevelDB. A tool that flags low fit would be right, but cannot tell parsing errors from real mismatches.
5. **Long grouped lists with a generic anchor** (13 refs for "offload their storage functions..."): each fits only partially and is swappable; per-item precision cannot be judged.
