# Group C rules memo (Ananke, FAST'25, 135 rows; NDD, NSDI'25, 107 rows)

Scope: two papers only, one filesystem/OS-recovery paper and one network-verification data-structure paper. Everything below is grounded in these 242 labelled rows and may not generalise to other subfields. Labels are my judgement from the row data plus memory (no lookups), with 34 rows at low confidence.

## 1. Counts

| field | counts (n=242) |
|---|---|
| anchor_type | named_entity 100, topic 52, claim 45, technique 25, fact_number 9, term 6, other 5 |
| role | support_claim 69, example_in_list 58, compare_contrast 41, baseline_or_eval 25, use_or_build_on 21, background 15, credit_origin 11, other 2 |
| granularity | phrase 114, word 82, clause 46 |
| substitutable | some 113, no 108, yes 21 |
| abstract_sufficient | yes 114, partial 79, na 41, no 8 |

Also: 27 rows are not papers; support is in the abstract for 105 rows, the title for 59, the body only for 38.

## 2. Candidate rules

**R1. When the anchor is a named system or tool and the cue is "such as", "e.g.,", "like", "re-implement", "based on", or the name sits directly before the marker, the right citation is the paper (or page) that introduced that system; check it by matching the name in the cited title or abstract.** Examples: "Membrane [63], Rio [10], and Otherworld [13]" -> Membrane: Operating System Support for Restartable File Systems / The Rio File Cache / Otherworld; "Nova-Fortis [71]" -> NOVA-Fortis: A Fault-Tolerant NVM File System; "Veriflow [34] and HSA [33]" -> Ver-iFlow / Header space analysis. Exceptions: the name is absent from the title for ZEN ("A general framework for compositional network modeling"), ShapeShifter, YU, TxIPC, so abstract/body matching is needed; Batfish is cited to a later "Lessons from the evolution of Batfish" paper beside the original.

**R2. When a named item is software, a library, a dataset, a man page or an RFC (SPDK, JDD, JavaBDD, PTHREAD_MUTEX_ROBUST, IP-in-IP, VXLAN, ISA-L, "the Stanford network"), the right citation is a non-paper resource; check it by URL/title matching, not by abstract.** 27 rows. Examples: "SPDK drivers [60]" -> SPDK web page; "based on JDD [8]" -> JDD library page; "IP-in-IP [40]" -> RFC "IP encapsulation within IP". A tool that only searches paper abstracts misses all of these.

**R3. When a sentence introduces a data structure, algorithm or term as "X is proposed to ..." / "X is a variant of ...", the right citation is the originating paper; check it by finding the term's coinage in title/abstract.** Examples: "Forwarding Decision Diagram (FDD) [42,43] is proposed to compile NetKat programs" -> A fast compiler for NetKat; "Constrained Decision Diagram (CDD) [21]" -> Constrained decision diagrams; "Interval Decision Diagram (IDD) [45]" -> Interval diagrams for efficient symbolic verification. Exceptions: when two refs are given, the second is often a later user, not the originator (FDD [43] Scalable verification of probabilistic networks; "symbolic automata [23]" -> Learning symbolic automata, not the origin).

**R4. When the anchor is a broad topic or a list-framing phrase ("Microkernels have existed for decades", "network verifiers", "microkernel recovery", "software bugs") and the cites are 3+ in one bracket, the right citations are any representative papers on that topic; check them by topical fit in title/abstract only.** 21 rows are `substitutable=yes`, 113 `some`. Examples: "Microkernels have existed for decades [11,19,20,30,53,54,72]" -> V kernel, Nucleus, MINIX 3, seL4, Mach, Accent; "software bugs [8,23,29,38]" -> Testing file system implementations on layered models, A Study of Linux File System Evolution. Such slots are tolerant: quality of fit is looser (an L4 IPC paper stands in for "mobile devices"; a Linux memory-management study stands in for filesystem bugs).

**R5. When the sentence states a number, rate or empirical finding ("around 20% of bugs lead to machine crashes", "only 25 of 392 ACLs ... match more than one field", "over 10x faster"), the right citation is the empirical study or evaluation that measured it; check it by the body (tables/evaluation), because the abstract usually does not contain the number.** Examples: Lu et al. A Study of Linux File System Evolution; Towards systematic design of enterprise networks (Purdue ACLs); "have been shown to be orders of magnitude faster than HSA" -> APKeep / AP Verifier papers. 9 fact_number rows, none better than `partial` or `no` on abstract sufficiency.

**R6. When the cue is "Despite", "limitations of", "but cannot", "however", "similar to", "complementary to", or the sentence continues with a drawback, the right citation is the specific prior system whose design carries that limitation; check it by reading its design/limitations, not its abstract.** 41 compare_contrast rows. Examples: "OSIRIS [3] and TxIPC [33] ... but cannot handle bad states" ; "Rio file cache [10] ... cannot recover when semantic states ... are corrupted" ; "Membrane must flush all state to disk on any fsync or create [63]". Abstract-only checks confirm the system but not the claimed limitation.

**R7. When the sentence says "we use / re-implement / based on / adapted from / as in" followed by a named artifact, the right citation is that exact artifact (no substitute); check it by name and by the artifact's own repo/paper.** Examples: "Ananke is based on uFS [36]"; "We use APKeep [57]"; "computed as in AP Verifier [51]". `substitutable=no` for 108 rows, almost all named_entity.

**R8. When a company name precedes the marker with "reported" ("Alibaba [70], Google [22] and Meta [14] reported that CPU core faults can lead to silent data corruption"), the right citation is that company's own study; check it by the authors' affiliation and title.** Examples: Understanding Silent Data Corruptions in a Large Production CPU Population; Cores That Don't Count; one garbled Meta reference.


## 3. How these authors chose which papers

- Own and group work is heavy: 58 rows are `own_or_group_work` (my judgement from authorship, medium confidence). Ananke cites uFS, Shadow filesystems and Wisconsin group work (Membrane, ALICE, Linux FS evolution); NDD cites APKeep, Katra and SRE repeatedly, and the same few references recur across many sentences (the atomic-predicates paper 14 rows, APKeep 13, Membrane 11).
- Classics versus recent: list-style background slots mix 1970s-1990s classics (Nucleus, V kernel, Accent, Bryant 1986, fsck, LFS) with recent systems papers (HongMeng 2024, OSDI/SOSP 2021-2023); the recent one is used for deployment/empirical claims, the classic for origins.
- Venues: papers are mostly top systems/networking venues (SOSP, OSDI, FAST, NSDI, SIGCOMM); the remaining items are web pages, RFCs, repos, and library docs.
- Completeness of lists: related-work enumeration is near-exhaustive for named systems in the exact niche (Membrane, Rio, Otherworld, TxIPC, Osiris, CuriOS) while background lists (hardware errors, 9 refs) are selective samples; one NDD bracket bundles ~30 refs.
- Industry and web sources: used for tools and testbed facts (SPDK, CloudLab, Intel ISA-L, a MongoDB bug-report page).

## 4. Hardest cases for an automatic tool

1. **Bundled brackets / mangled records.** A single marker covering ~30 references with an empty ref record; Figure numbers parsed as citations; garbled refs (CloudLab, Meta SDC). Need extraction repair before matching.
2. **Marker not adjacent to its anchor.** "Given the end-to-end argument, ... filesystem protects its own data [57]"; "borrows the idea of using an operation's timestamp as the linearizability point ... [4]" (the technique phrase is far from the marker).
3. **Loose or indirect fits.** "SibylFS" for "each request must update system state exactly once"; "Metastable Failures in the Wild" for rare power failures; "WAFL metadata integrity" for hardware errors; "RAS: region-wide resource allocation" for failover protocols. A title/abstract check would reject these though authors chose them.
4. **Wrong or shifted reference numbers.** "SRE [57]" resolves to APKeep, likely a numbering slip in the paper.
5. **Non-paper sources** (R2), lecture notes and books with no abstract.
6. **Name not in title** (ZEN, ShapeShifter, YU, TxIPC): needs abstract-level name matching.
7. **Same paper, different slots** (seL4 twice in one sentence): judge fit per anchor, not per paper.
