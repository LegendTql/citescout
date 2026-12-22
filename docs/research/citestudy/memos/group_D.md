# Rules memo, group D (CiteScout citation study)

Data: 256 citation instances from three papers: Autothrottle (NSDI'24, 0-118 of 256 rows, microservice resource management), ServiceLab (OSDI'24, rows 119-193, performance testing at Meta) and VeriSMo (OSDI'24, rows 194-255, verified confidential-VM module). Medium confidence on most rows; abstracts were missing for about one in five refs.

## 1. Counts

| Field | Counts (n=256) |
|---|---|
| anchor_type | technique 102, named_entity 70, claim 42, topic 29, fact_number 7, term 3, other 3 |
| role | example_in_list 93, support_claim 59, compare_contrast 35, use_or_build_on 31, baseline_or_eval 16, background 15, other 5, credit_origin 2 |
| granularity | phrase 154, clause 59, word 43 |
| substitutable | some 161, no 76, yes 19 |
| abstract_sufficient | partial 126, yes 59, na 53, no 18 |
| not_a_paper | true 47, false 209 |

Other label counts: findability: chained 118, name_lookup 47, keyword_search 35, known_classic 35, own_or_group_work 15, unknown 6. 6 rows are extraction errors (two numeric intervals "[2,3]" read as citations, three missing references, one parenthetical "(RMP)").

## 2. Candidate rules

**R1. Named system/tool with a marker right after the name.** When a capitalised name sits immediately before the marker (cue: "we use", "Baselines include", "leverages", or no cue), the right citation is the paper or page that introduced that name; check it by finding the name in the title or abstract. Examples: "Hecate [12]" cites "Hecate: Lifting and shifting on-premises workloads to an untrusted cloud"; "Sinan [63]" cites "Sinan: ML-based and QoS-Aware Resource Management for Cloud Microservices"; "Treadmill [61]" cites "Treadmill: Attributing the Source of Tail Latency through Precise Load Testing". Substitutable is almost always `no`. Exceptions: the name is a product, so the reference is a docs page ("Kubernetes Vertical Pod Autoscaler", "Locust", "Vowpal Wabbit"), or the name is a benchmark app cited through a later user paper ("Social-Network" cites Sinan, not DeathStarBench).

**R2. Citation group after a category phrase.** When a phrase is followed by 3 or more markers with "e.g.", "such as", "Some works", "Recent work" or "Examples include", the cited papers must be members of the category, not the originators; check it by testing each paper's abstract for the category term. Examples: "Many OS projects (such as [7,10,14,21,24,26,32])" cites seL4, CertiKOS, a verified KVM hypervisor; "Some works try to detect machines that are significantly slower than others" cites "Fail-Slow at Scale" and "Gray Failure"; "Cluster management frameworks" cites Mesos, Omega, Borg, YARN. Substitutable is `some`, since many equivalent members exist. Exception: in these groups one or two references fit loosely (Dynamo under "re-designing systems", "A secure and formally verified Linux KVM hypervisor" is fine but "Vale" is a crypto-assembly verifier), so a tool should rank by abstract match, not by presence.

**R3. Quantitative or factual claim, no name.** When the clause states a fact about prevalence or magnitude ("10-1000s of services", "usage fluctuation"), the cited work is a measurement or trace study of production systems; check it by looking for the numbers or a characterisation verb ("characterizing", "analysis") in the title or abstract. Examples: "A microservice-based application can contain 10-1000s of services" cites "Overload Control for Scaling WeChat Microservices" and "Characterizing Microservice Dependency and Performance: Alibaba Trace Analysis"; "machines of the same instance type exhibit varying performance" cites "Runtime Measurements in the Cloud". The numbers are usually in the body only, so abstract check is `partial`. Exception: the same slot was also filled with engineering blog posts (Uber, Netflix, Twitter), so a tool must also accept non-paper sources here.

**R4. Standard method or algorithm "we use".** When the sentence says "we use / is employed / adopt" plus a method name, cite the method's original or canonical paper; check by title match. Examples: "The doubly robust estimator [20]" cites "Doubly robust policy evaluation and learning"; "the standard k-means algorithm [37]" cites "Least squares quantization in PCM"; "Dafny [25]" cites "Dafny: An automatic program verifier". Exception: statistical basics cite loosely, e.g. "ANOVA method [52]" cites a chemometrics paper, "Student's t-test" cites a 1957 textbook, "F* [34]" cites the Low* paper, "contextual bandits [14]" cites a bake-off survey. A title check fails here; a tool should accept textbooks and tutorials for old methods.

**R5. Origin-crediting for logic or theory terms.** When a theoretical term is capitalised and marked ("Linear Logic [13] and Separation Logic [36]"), the citation must be the founding paper (Girard 1987, Reynolds 2002); check by year and first author. These are the only `credit_origin` rows besides one other, so the rule is rare but strict.

**R6. "Unlike/rather than/similar to" plus a named system in related work.** When a related-work sentence starts with a system name ("GRAF [43] leverages...", "FIRM [44] reacts to...", "Lancet [33] incorporates..."), cite that system's own paper; check the described mechanism against the abstract (usually `yes`). Substitutable `no`.

**R7. Evaluation datasets and workloads.** When "observed in real-world scenarios" or "Baselines include" lists traces or systems, the reference is the dataset's page or the paper that released it ("Puffer streaming requests [60]" cites "Learning in situ"; "Google cluster usage [58]" cites a trace page). Many of these are not papers.

**R8. Vendor and platform names.** "AMD SEV-SNP [1]", "Intel TDX [19]", "Arm CCA [6]", "AMD SVSM [2]" all cite vendor white papers, specs or project pages. A tool that only searches paper indexes will miss all of them; route product names to documentation.

**R9. Concept sentence plus self-description.** When the paper describes its own company's system (Meta's "TAO [11]", "Conveyor [22]", "Thrift [49]", "Shard Manager"), cite the company's own published paper; findability is `own_or_group_work`.

## 3. How authors chose among candidates

- Most refs were reached by `chained` findability (118 of 256): groups like [13,29,30,39,57,62] on resource harvesting mix Microsoft and Google systems and look like a related-work list taken from a neighbouring paper (SmartHarvest, Heracles, PerfIso).
- Venue skew: OSDI, SOSP, NSDI, ATC, ASPLOS, ISCA and SoCC dominate the paper refs; classic baselines come from one's own area (Meta authors cite Meta systems 15 times).
- Recency is mixed: Autothrottle mostly cites 2018-2023 microservice work but pairs it with 1950s-1980s statistics and logic classics; VeriSMo cites old verification (seL4 2009, Dafny 2010) next to 2023-24 attack papers (We-See).
- Lists are long and completeness is not the goal: 7 markers for "re-designing systems", 7 for "Many OS projects".
- Industry sources, blogs and docs are common (47 of 256 rows are not papers).

## 4. Hardest cases for a tool

- Possibly misaligned references: "HACL [35]" points to EverCrypt, and "changing hardware [40,58,63]" points to Taming Performance Variability, Four Years of Hardware Failures, and wPerf. A check of fit finds a mismatch; the tool should flag it, not fix it.
- Extraction errors that look like citations: "linearly normalized to [2,3]" became references AWS Predictive Scaling and Azure Autoscale.
- Same-name collisions: "A recent work [36] (also named "Autothrottle")".
- Generic claims backed by non-papers: "Anecdotal evidence in blog posts [15,34]" and "progressive shift from monolithic to distributed architecture".
- Large groups where only the title and abstract of a few members confirm the category (Related Work lists of 5-7 refs).
- Textbooks and statistical classics with no abstract (Student's t-test, permutation test, winsorization).

