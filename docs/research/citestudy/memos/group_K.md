# Group K rules memo (247 citation instances, 3 papers)

Papers: Contiguitas (ISCA 2023, OS/architecture, 100 rows), Terrapin (USENIX Security 2024, SSH protocol security, 92 rows), zpoline (USENIX ATC 2023, syscall hooking, 55 rows). Three very different citing styles, so rules below say which paper they come from. Everything is from my labels, using row text plus my own knowledge; no abstracts were looked up beyond what `ref.index` held (most refs had none).

## 1. Counts (n=247)

| field | counts |
|---|---|
| anchor_type | topic 76, named_entity 57, claim 39, technique 37, other 24 (author-name anchors), term 10, fact_number 4 |
| role | support_claim 62, background 62, example_in_list 49, credit_origin 46, compare_contrast 12, baseline_or_eval 10, use_or_build_on 5, other 1 |
| granularity | phrase 134, clause 72, word 39, sentence 2 |
| substitutable | no 106, some 91, yes 50 |
| abstract_sufficient | yes 97, na 73, partial 71, no 6 |
| support_location | abstract 97, not_a_paper 72, title 44, body_only 34 |
| findability | known_classic 98, chained 79, name_lookup 47, keyword_search 11, unknown 8, own_or_group_work 4 |
| not_a_paper | true 72 (29%) |
| extraction_error | 3 (garbled ref titles or an index mismatch) |

Caveat: long marker lists inflate `topic`/`background` and `substitutable=yes`.

## 2. Candidate rules

**R1. When a name (system, protocol, tool, RFC, mode) sits immediately before the marker, the right citation is the document that introduced or specifies that exact thing; check it by name match in the title or by the vendor/standard identity.** Examples: "we integrate QEMU [19]" -> *QEMU, a fast and portable dynamic translator*; "Detours [14]" -> *Detours: Binary interception of Win32 functions*; "ChaCha20-Poly1305 [34]" -> OpenSSH chacha20poly1305 spec; "Redis [35]" -> Redis web page. Substitutable=no in nearly all of these. Exceptions: name absent from title (Illuminator -> *Making Huge Pages Actually Useful*; ZGrab2 -> Censys paper; Cacti -> a CACTI 7 paper), so a title-only match fails; the abstract or a known alias is needed.

**R2. When the sentence reads "<Surname> et al. [n]" or "by X and Y [n]", the cited work is a paper by those authors, and the claim after the verb is its contribution; check by author surnames plus topic keywords.** Terrapin: "analyzed by Bellare et al. [4]", "refined and extended by Paterson and Watson [40]", "Albrecht et al. [1]", "Smyth and Pironti [44]". 24 rows use author names as the anchor. No substitute is acceptable (substitutable=no).

**R3. When a coined notion or label is introduced with "as defined in" / "formalized as", the right citation is the paper that coined it; check by finding the label (INT-PST, sLHAE, ACCE, INT-PTXT vs INT-CTXT) in the abstract or intro.** Examples: "stateful length-hiding encryption [39]" -> *Tag size does matter*; "INT-aPTXT [17]" -> *Data is a stream*; "INT-PTXT vs. INT-CTXT [6]" -> *Authenticated encryption: relations among notions*. Labels are rarely in the title, so abstract_sufficient is often only `partial`.

**R4. When the sentence names a broad area with "prior work / a body of work / has received attention / such as" before a long marker list, the right citations are any papers whose title/abstract is squarely on that area; check by topic match on title+abstract.** Examples: "TLB efficiency has been a major target of prior work [15,23,29,...]" -> *Shared Last-level TLBs for Chip Multiprocessors*; "Huge page support has received significant attention [39,48,64,...]" -> *Ingens*; "improving TLB shootdown operations [7,8,12,...]" -> *LATR*. Substitutable=yes/some. Exceptions: lists contain items that are weak fits (see R4 counter-examples in section 4), so precision of each item cannot be demanded.

**R4b. "Such as" lists of categories** ("tracing tools [6,19], sandboxes [18,25], OS emulation layers [1,8]") accept a canonical representative of the category: strace, ltrace, gVisor, Wine, User-Mode Linux. The check is "is this a well-known instance of the category", not topical search.

**R5. When a quantitative or factual claim ("thousands of cycles", "added to OpenSSH in 2013", "specified by the NSA for Suite B") precedes the marker, the right citation is the source document of that fact, usually its body, spec, or a vendor page; check by section pointer or by the exact fact in the cited text.** Examples: "TLB shootdowns ... several thousands of cycles [7,8,12,...]"; "CBC-EtM [36] was added to OpenSSH in 2012"; "[33,Sec. 6]". Support is body_only (34 rows) or a non-paper (72 rows), so an abstract check will fail. Only 4 rows are true `fact_number`; most factual claims are qualitative.

**R7. When the clause is a limitation ("fail to ensure exhaustive hooking", "cannot be used ... without modifying the kernel", "not applicable to unmovable pages"), the cited work is the system being criticised; verify by finding the targeted weakness in the body.** Examples: "existing binary rewriting techniques give up the replacement ... [7,9,36]"; "LATR [63] proposes asynchronous TLB invalidation's ... but not applicable"; "Although BSD Packet Filter (BPF) [28]". Only 12 compare_contrast rows; the title/abstract rarely states the weakness, so the check is body-level or relies on author knowledge.

**R8. When the sentence says "we use / we run / we integrate / on top of" before a name, the citation is the tool's canonical reference (often a web page or manual); no abstract check is possible.** "we run wrk [12]", "Redis [35]", "DPDK [15]", "NGINX [88]". baseline_or_eval is only 10 rows, 8 of them non-papers. Counter-example: lwIP cited as a 2001 technical report; ZMap/ZGrab2 cited via papers.

## 3. How these authors chose references

- Classics and canonical names dominate: `known_classic` (98) and `name_lookup` (47) cover 59% of rows. Terrapin cites foundational crypto models (Bellare 2002, Paterson-Watson 2010, Albrecht 2016) and the SSH RFCs by exact number; zpoline cites Detours (1999), BPF (1993), Dune (2012).
- Completeness over selectivity in Contiguitas: the same ~20 refs reappear in several sentences (e.g., Ingens, HawkEye, Translation Ranger, *Making Huge Pages Actually Useful*, in 3+ rows each), consistent with a citation-pool reused by topic. The Discussion cites 19 refs in one marker block.
- Self/group and industry sources: Contiguitas shows Meta/Google/ARM sources (TMO, Google allocator papers, Arm/Intel manuals, blogs by Okta/Hadoop operators) and Skarlatos co-authored 2 of 4 "recent work" refs (own_or_group_work, 4 rows total; low-confidence guess based on author surnames).
- 29% of references are not papers (RFCs, kernel docs, man pages, blogs, mailing-list emails). RFCs and OpenSSH specs are cited specifically, e.g., an email by Fournet to the TLS list is the only source for one attack.

## 4. Hardest cases for an automatic tool

1. **Marker/reference mismatch.** "technologies like CXL [56]" -> *Intel Optane Persistent Memory*; "[38,Sec. 11.4] SSH standard" -> an OSPF RFC (flagged extraction_error); "traditional shortcomings [15]" -> *SpecTLB*. A topical checker would wrongly reject a correct author intention or accept a wrong index.
2. **Big lists with weak members.** "a plethora of prior [38,40,43,...115]" (19 refs) and "architectural extensions that implicitly rely on contiguity" include papers whose abstract does not mention contiguity. Per-item fit scores will be low even though the authors consider them fine.
3. **Names not in the title.** Illuminator, ZGrab2, CryptoVerif, Cacti, E9Patch (title field garbled with author names), GCM and CTR as SSH modes (RFC titles are generic).
4. **Non-paper sources with no abstract**: ltrace/strace/Wine/gVisor (title empty in GROBID), email to IETF list, man pages. Needs URL/author/year matching only.
5. **One marker, several works or purposes.** "INT-PST ... as defined in [1,17]"; the SoK cited both for "overview of the field" and for "TLS 1.3 process" (same paper, two different slots); RFC 4253 cited 12 times for different section-level facts, so the slot is determined by section number, not topic.

Limits: 3 papers only; findability labels are guesses; originator labels for RFCs/specs mean "the document defining the thing", which is looser than "first paper".
