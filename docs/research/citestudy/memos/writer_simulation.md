# How expert writers find suitable and sufficient references: a grounded model for CiteScout

Status: research memo (Dec 2026). Part 1 is a literature review limited to what changes the tool's design. Part 2 simulates a 2nd-year PhD student and a senior professor working through seven systems sentences, and checks five of them against what the published papers actually cited (taken from our own GROBID extraction in `out/conf_nsdi_ZhangYYVR24.jsonl`, SIEVE NSDI'24). Part 3 turns this into an ordered checklist and a list of the professor's advantages that the tool has to replace.

Bracketed numbers like [L3] point to the Sources list at the end.

---

## Part 1. Literature

### 1.1 Citation function and intent taxonomies

**Teufel, Siddharthan & Tidhar 2006 [L1].** This scheme has 12 categories in four groups: Weakness; Contrast/Comparison (CoCoGM for goals or methods, CoCo- where ours is better, CoCoR0 for results, CoCoXY for contrast between two cited works); Positive/usage (PBas = our work is based on it, PUse = we use it, PModi = we use it with modification, PMot = it motivates us, PSim = similar, PSup = it supports our claim); and Neutral. The corpus is 360 computational-linguistics conference papers, with kappa 0.72. The distribution is very skewed:

- Neut: 62.7%
- PUse: 15.8%
- usage categories overall (PUse+PModi+PBas): 18.9%
- clearly negative (Weak+CoCo-): 4.1%
- neutral contrast: 7.6%

The paper quotes Spiegel-Rüsing: 80% of 2,309 citations "substantiated statements". The most useful features were meta-discourse cue phrases (1,762 patterns), agent patterns ("we" against "others" in subject position), and 20 verb clusters. Examples are "build on / based on / adopt / inspired by" for PBas, and "be limited to / fail / be incapable of" for Weak.
*Design consequence:* function is mostly readable from the **citing** sentence's surface cues. The cited paper is not needed to classify the slot. Classify the slot first and search second.

**Jurgens et al. 2018, ACL-ARC [L2].** This scheme has six classes: Background, Uses, Compare/Contrast, Motivation, Extends (Continuation), and Future. The distribution in the Cohan version is Background .51, Uses .19, Compare/Contrast .18, Motivation .05, Extends .04, Future .04 [L3]. The strongest features were **structural** (section number, relative position), topic, and selectional-preference features. These made up 76% of the top-100 random-forest features. Function follows a narrative arc across sections:

- Background in the Introduction and Related Work
- Uses in Methods and Evaluation
- Compare/Contrast in Results and Discussion

Citation framing depends on venue. The main error source was information **outside the citing sentence**: the preceding sentence often decides the function.
*Design consequence:* the section and the neighbouring sentences are first-class inputs. "Recent work **also** shows…" cannot be interpreted without the sentence before it.

**Cohan et al. 2019, SciCite [L3].** This scheme collapses the classes to three: Background .58, Method .29, Result comparison .13. It covers 11k instances across CS and medicine. The authors explain that the fine-grained classes were too rare to be useful. They get large gains from two "structural scaffolds": predicting the **section title** and predicting **citation worthiness** (whether a sentence needs a citation at all).
*Design consequence:* worthiness detection and section prediction are cheap auxiliary signals. Coarse intent is enough to route the search.

**Citation worthiness (2021–2024).** CiteWorth [L4] is a set of 1.2M sentences labelled for cite-worthiness. Using paragraph context gives +5 F1 over single sentences. The authors warn that removing citations leaves artefacts (ungrammatical sentences, hanging punctuation) that models exploit. Zeng & Acuna 2024 [L5] get F1 0.51 on ACL-ARC and 0.86 on PubMed with a BiLSTM plus context. Their interpretability analysis surfaces **human** citation omissions.
*Design consequence:* "missing citation" warnings are feasible, but sentence-only models are weak. Use the paragraph.

**LLMs for intent (2025).** Koloveas et al. [L6] test 12 open LLMs (1B–27B) on SciCite and ACL-ARC. Fine-tuning gives only +8% (SciCite) and +4.3% (ACL-ARC) relative F1 over instruction-tuned baselines.
*Design consequence:* an open LLM such as Qwen or DeepSeek is adequate for coarse slot typing. Do not expect fine-grained intent to be reliable without tuning.

**Local citation recommendation and LLM citation finding.**
- Färber & Jatowt [L7] (survey) define *local* citation recommendation as "substantiating claims and concepts in the citation context". They distinguish it from paper recommendation, which is about what is worth reading.
- CiteME [L8] (NeurIPS'24) is a set of human-curated excerpts that each unambiguously cite one paper. Plain LMs score 4.2–18.5%, humans 69.7%, SPECTER2 0%. An agent that can **search and read** (CiteAgent, GPT-4o) reaches 35.3%. Retrieval plus reading is the right shape, but there is still a large gap to humans.
- ScholarCopilot [L9] (2025, Qwen-2.5-7B) emits a retrieval token mid-generation and gets 40.1% top-1 against 15.0% for E5-Mistral and 9.8% for BM25.
- PaSa [L10] (ACL'25) uses a Crawler agent that searches **and expands citations** plus a Selector agent that reads candidates. Its training queries come from related-work sections.
- CiteBART [L11] and the benchmark proposal by Maharjan et al. [L12] point out that evaluation setups are inconsistent.
- LLMs used without retrieval fabricate references: 55% of GPT-3.5 and 18% of GPT-4 citations in Walters & Wilder [L13].

*Design consequences:* (i) the LLM must never be the source of a reference. It may only propose names and queries. (ii) The winning recipe in recent systems is search, then **chain**, then read, which is the same thing human experts do (1.2).

**Cited text spans (CL-SciSumm) [L14].** For each citing sentence, the supporting evidence in the cited paper is a span of up to five sentences, labelled by facet: Aim, Method, Result, and so on. It is often **not in the abstract**.
*Design consequence:* "quote a verbatim span from title+abstract" is the wrong verifier for fact and number slots (Part 2, S3 and S7).

**Sociology-of-citation facts a tool must respect.**
- Simkin & Roychowdhury [L15] estimate from repeated misprints that only about 20% of citers read the original. Others estimate up to 50% [L16]. Copying from other papers' reference lists is the dominant real-world mechanism.
- "Obliteration by incorporation" [L17]: foundational ideas (LRU, Zipf, Paxos-level classics) stop being cited once they become common knowledge.

*Design consequences:* (i) imitating chaining is realistic, not lazy. (ii) Do not force a citation on every named concept. Experts leave "LRU" or "FIFO" uncited.

### 1.2 How researchers actually seek literature

**Ellis 1989 [L18]** has six features, each with a tool analogue:
- *Starting*: identify an initial source, such as a known paper, a survey, or a colleague's suggestion.
- *Chaining*: follow references backward and citations forward.
- *Browsing*: semi-directed scanning, for example of a proceedings table of contents.
- *Differentiating*: filter by source quality, orientation, and venue.
- *Monitoring*: keep up with new work.
- *Extracting*: mine a source selectively, for example a related-work section.

Meho & Tibbo later added *accessing*, *verifying* and *networking* [L18]. *Verifying* is the step our tool already does. *Starting*, *chaining*, and *differentiating* are where experts get most of their value.

**Bates 1989, berrypicking [L19].** Real queries **evolve**. Each found item changes the query, and the result is a set of "berries" gathered along the way, not one retrieved set. Searchers mix footnote chasing, citation searching, journal run browsing, area scanning, and author searching.
*Design consequence:* treat a slot as an iterative session. Each accepted reference seeds the next query, through its title terms, its authors, and its references.

**Wohlin 2014, snowballing guidelines [L20].**
- Start set: build a *tentative start set* from Google Scholar keywords plus **synonyms**, diverse in publisher, year and author. If too many hits, prefer "relevant and highly cited" papers.
- Backward snowballing screens each reference in this order: title, venue, authors ("have they published relevant work before?"), then **"the place and context of the reference"** in the citing paper. Only after that does the reviewer open the candidate. Read the abstract first, then browse the relevant parts, not the whole paper.
- Forward snowballing uses Google Scholar "cited by", with the same screening order.
- Stop when an iteration adds nothing new, then contact the most active authors.
- Wohlin argues that snowballing can replace database search as the first strategy.

*Design consequence:* the cheapest high-precision signal for a candidate is **how other papers describe it when they cite it**. This is a citation-context index, and it can be checked before reading the candidate's own abstract.

**Keshav 2007, "How to read a paper" (systems; SIGCOMM CCR) [L21].**
- First pass (5–10 min): title, abstract, intro, headings, conclusions, glance at the references. Judge whether to keep reading.
- Literature-survey recipe: find a few recent papers in top venues, read their related-work sections, look for **shared citations and recurring author names**, then find the key researchers' recent work and the top venues.

This is exactly the professor's procedure in Part 2.

**Tool usage.** In the large 101 Innovations survey of 20,663 researchers [L22], researchers tool up around Google Scholar, publisher databases and reference managers. (We could not confirm specific per-tool percentages from the abstract.) Systems researchers additionally use DBLP for clean BibTeX. That is folk knowledge, not a survey finding.

### 1.3 Advice to systems and CS writers on citing

- **Levin & Redell, SOSP-9 [L23].** Reviewers ask whether the ideas are new and how the authors know that, which requires familiarity with current research. Papers should cite relevant literature, **compare explicitly** with prior work, and avoid unpublished or hard-to-obtain sources.
  *Consequence:* the "sufficient" set is judged by a knowledgeable reviewer, who checks that the closest competitors are present and compared, not merely listed.
- **Roscoe, review-writing notes [L24].** Reviewers ask whether the authors missed related work. Usually missed work "shifts the context or emphasis" rather than invalidating the paper. Review checklists tell reviewers to search Google Scholar for missed related work.
  *Consequence:* sufficiency means no reviewer can name an obviously missing close work.
- **Peyton Jones [L25].** Put related work late and cite briefly earlier on. Giving credit does not reduce yours. Send the draft to the competition and ask whether you described their work fairly.
  *Consequence:* a citation must **describe the work accurately**. Verification is about fair characterisation, not just topical match.
- **Widom [L26].** Related work goes early if it can be short or a "defensive stance" is critical, and otherwise near the end. Mark non-original material the expert reader needs.
- **Related-work-as-story guides [L27].** The section should say what is known and what gaps remain, not be a "laundry list". Authors you cite are likely your reviewers.
- **Self-citation and anonymity.** The USENIX OSDI CFP says authors must not identify themselves "explicitly or by implication (e.g., through the references…)", and that project names must be anonymised [L28].
  *Consequence:* self-citation is normal and expected; in SIEVE, 3 of the 5 test sentences we checked cite the authors' own work. But in submissions it must be written in the third person, and the tool must not hide the user's own papers.
- **Originals against surveys; classics against recent** (synthesised from the above and from Part 2's ground truth):
  - Named systems and algorithms get the **originating** paper, or the project homepage when there is no paper.
  - A survey is added only for "extensively studied" or topic slots, alongside representatives, never as a substitute for the originator.
  - "Recent work" slots require recent (≤3–4 years) peer-reviewed work at a top venue, with arXiv allowed in fast-moving areas such as LLM serving.
  - When both a conference paper and a journal extension exist, systems authors cite the conference version, or both: PBFT OSDI'99 plus TOCS'02; TinyLFU, where SIEVE cites two TOS papers [42,43].

---

## Part 2. Think-aloud simulations

Personas:
- **Student (S)**: 2nd-year PhD student who has read about 40 papers in the area. Uses Google Scholar first, sometimes ChatGPT or DeepSeek, and copies BibTeX from Scholar or a lab-mate's `.bib`.
- **Professor (P)**: 15+ years in the subfield, has served on OSDI/SOSP/NSDI/FAST program committees, keeps a personal `.bib`, knows who originated each idea, and uses DBLP for BibTeX.

### S1. "Most works on cache eviction algorithms focused on improving efficiency, such as LRU-K, 2Q, ARC, LIRS, TinyLFU, LHD and LRB."

**Slot analysis.** There are 7 named-entity slots, plus an implicit topic claim ("most works … focused on efficiency"). The cue "such as" means each name gets its **own marker right after the name**. The list itself is the evidence for "most works". Nobody cites a separate paper for "most works".

**Student.**
1. "I need the paper for each algorithm." Types "LRU-K" into Google Scholar. The top hit is O'Neil, O'Neil & Weikum, SIGMOD'93. The title contains "LRU-K", which confirms the match. Clicks "Cite → BibTeX".
2. "2Q": the Scholar query is ambiguous because "2Q" matches noise, so tries "2Q buffer replacement". Finds Johnson & Shasha, VLDB'94. Scholar's BibTeX lists it as `@article` with a wrong booktitle, and the student doesn't notice.
3. "ARC": Scholar returns Megiddo & Modha FAST'03 and also their IEEE Computer 2004 magazine article "Outperforming LRU with an adaptive replacement cache algorithm". The student picks the more-cited one, which is FAST'03, so this works out by luck.
4. "TinyLFU": finds the arXiv/TOS 2017 "TinyLFU: a highly efficient cache admission policy". Does not realise there is an earlier Euromicro PDP'14 version. Possibly cites the arXiv version.
5. "LHD": the Scholar query "LHD cache" returns LHD NSDI'18 (Beckmann, Chen, Cidon). OK.
6. "LRB": "LRB cache" is ambiguous. Ends up on "Learning relaxed Belady for content distribution network caching" (NSDI'20) only after reading a blog post that expands the acronym.
7. Judging: reads only titles. The acronym in the title is enough.
8. "Enough": the professor's draft listed exactly these seven names, so the student stops at seven.

Mistakes: arXiv and magazine versions instead of the venue version, inconsistent BibTeX, and no check of whether the list is **representative**.

**Professor.**
1. "This is my framing sentence for the 'efficiency arms race'. The list must look **representative across eras and families**. If a reviewer's favourite is missing, it looks like we don't know the area."
2. From memory, sorted by family:
   - classic multi-queue/frequency: LRU-K '93, 2Q '94, LRFU '01, MQ '01
   - adaptive: LIRS '02, ARC '03, CAR '04, CLOCK-Pro '05
   - size/cost-aware web: GDSF '97
   - admission: TinyLFU '14/'17
   - modern analytical and ML-based: LHD '18, LeCaR '18, LRB '20, CACHEUS '21, GL-Cache '23, HALP '23
3. Adds every algorithm that appears as a **baseline in our evaluation**, because each must be cited somewhere anyway.
4. BibTeX from DBLP, or from the lab's master `.bib`, which already has these. No searching at all for 80% of them.
5. For the two or three newest ones (HALP, GL-Cache), checks DBLP for the final venue.
6. Does not cite LRU, FIFO or CLOCK here, because they are obliterated by incorporation.

**Ground truth (SIEVE NSDI'24).** The published sentence lists **18** algorithms, each with its own marker: LRU-K, 2Q, SLRU, GDSF, EELRU, LRFU, LIRS, ARC, MQ, CAR, CLOCK-Pro, TinyLFU [42,43], LHD, LeCaR, LRB, CACHEUS, GL-Cache, HALP. That is the professor's chronological, family-spanning version. TinyLFU gets **two** references (TinyLFU TOS'17 plus the size-aware W-TinyLFU follow-up). Our GROBID output mangles the LRB reference ("Emmett Witchel, and others. Learning relaxed Belady…").

**Tool lesson.**
- A "such as" list consists of independent **name-lookup** slots.
- Retrieval should be exact name or acronym lookup with alias expansion (LRB → "Learning Relaxed Belady") and originator selection (earliest peer-reviewed venue version).
- Sufficiency is a **coverage** question over families and eras, plus the user's own baselines.
- The tool can *suggest additions* ("frequently co-listed with these: LRFU, MQ, CAR, CLOCK-Pro, CACHEUS…") from co-citation statistics in citation contexts.

### S2. "Time-to-live (TTL) is a common feature in web caching."

**Slot analysis.** This is a **claim** of prevalence ("common feature"), plus a term (TTL). The marker goes at the end of the sentence. A fitting reference must show *that TTL is commonly used*. The natural candidates are a workload or production study, a system that treats TTL as first-class, or the protocol standard that defines it.

**Student.**
1. Queries "TTL web caching" on Scholar. Gets modelling papers: Jung, Berger & Balakrishnan, "Modeling TTL-based Internet caches", INFOCOM'03, plus TTL-cache network analyses.
2. Reads the abstracts. They *mention* TTL caches but are about analytic models, not prevalence.
3. Cites Jung et al. anyway, because it has TTL and web caching in the title and is "old and well cited". The citation is topically right but functionally weak: it does not evidence "common".
4. Alternatively asks an LLM, which suggests RFC 2616 plus a made-up "Wang et al. 2015, TTL in CDNs". The student googles it, can't find it, and drops it. Keeps the RFC.

**Professor.**
1. "Who showed TTLs are *everywhere* in production? The Twitter cache-trace study: TTLs are used by most clusters and are short. That's the evidence for 'common'."
2. "And a system paper that makes TTL a design centre: Segcache." Both happen to be the group's own papers. The professor knows them, or the citing team wrote them.
3. Considers RFC 9111 / RFC 2616 (HTTP caching, `max-age`) as the *definitional* source. Adds it only if the sentence were defining TTL. It isn't, so it is skipped.
4. "Two references is enough for a one-line background claim."

**Ground truth.** [97, 98] is the Twitter cache analysis (OSDI'20) plus Segcache (NSDI'21). Both are **self-citations**.

**Tool lesson.**
- For a "common / widely used / prevalent" claim, prefer **characterisation or measurement studies and production-system papers** whose text documents usage. Topical similarity is not enough.
- The abstract often says this only partly. The Twitter paper's abstract mentions TTL findings, so abstract verification can work here.
- The tool should surface the user's own and their group's papers when relevant, not suppress them.

### S3. "For example, Netflix used 18,000 servers for caching over 14 PB of application data in 2021."

**Slot analysis.** This is a **fact or number** slot. Exactly **one primary source** is required, the one that states these numbers for 2021. The marker goes at the end of the clause. The source is almost certainly **not a paper**: it will be an engineering blog, a talk, or slides.

**Student.**
1. Googles "Netflix 18,000 servers 14 PB cache". Finds secondary pages: system-design handbooks and blog summaries saying "EVCache ~18,000 servers, ~14 PB (as of 2021)". They don't link a primary source.
2. Mistake risk: cites the handbook page, or cites an earlier Netflix EVCache talk, which says about 16,000 servers in 2018 [L29]. That would make the number wrong for the citation.
3. An LLM may "confirm" the numbers and invent a Netflix tech-blog title.

**Professor.**
1. "I remember this from a Netflix tech-blog post about cache warming or EVCache. Search the Netflix tech blog directly."
2. Finds the post, uses Ctrl-F to find "18,000" and "14", and checks the date. Cites the post with an "Accessed:" date.
3. Also knows the companion "Twitter: 100s of clusters …" number comes from **slides** of the OSDI'20 talk, not the paper. Cites the slides.

**Ground truth.** [68] is "Sailesh Mukil. Cache warming: Leveraging EBS for moving petabytes of data", Netflix TechBlog (Medium), accessed 2023. The companion Twitter number cites [96], the **slides** of the OSDI'20 talk. Later InfoQ coverage (2024) reports about 22,000 instances and 14.3 PB [L29]. Numbers change over time, so the **year in the sentence must match the source**.

**Tool lesson.**
- A paper index of DBLP plus arXiv **cannot** answer this. The tool needs a web or grey-literature channel: company tech blogs, talk slides, docs, RFCs.
- Verification must match the **exact number and year in the full text**, not the abstract.
- If unverifiable, the tool should say "no primary source found" rather than return a nearby paper.

### S4. "Recent work also shows that web cache workloads also benefit from quick demotion because object popularity follows a power-law distribution."

**Slot analysis.** There are two slots:
- (a) An **attributive claim** with the cue "Recent work … shows". It needs the specific recent paper that showed *quick demotion helps web cache workloads*. The marker goes right after "quick demotion" or after "shows", and **exactly one or two** papers are expected.
- (b) A supporting **fact claim**: "popularity follows a power-law". A classic measurement paper could support it.

The word "also" (twice) means the previous sentence established quick demotion for *storage* workloads. The tool must read that sentence.

**Student.**
1. Doesn't know the term "quick demotion". Scholar query "quick demotion cache". Top hit is the HotOS'23 paper "FIFO can be better than LRU: the power of lazy promotion and quick demotion". Matches "recent". Done.
2. For "power-law", queries "web cache popularity power law" and finds Breslau et al., INFOCOM'99 "Web caching and Zipf-like distributions". "Zipf ≈ power law, cited 4000+ times." Adds it, which is reasonable.
3. Might also add a generic Zipf reference (Zipf 1949), which is overkill.

**Professor.**
1. "Quick demotion was named in our own HotOS'23 paper. Cite it right at the term." The professor knows **who coined the term**.
2. "Power-law popularity in web caches is textbook (Breslau'99). It is almost common knowledge in this community." Either leaves it uncited or adds Breslau'99. The judgement depends on the reviewer audience: NSDI reviewers know it.
3. Knows the earlier evidence for the effect: LHD NSDI'18, the Facebook photo-caching analysis SOSP'13 (Huang et al.), and the 2002 "My cache or yours?" ATC paper, which demotes in a multi-level cache. These go **elsewhere** in the paper ("As previous work has shown [16,55,94] …").

**Ground truth.** The published sentence is "…benefit from quick demotion [94] because object popularity follows a power-law distribution, and many objects are unpopular." Only [94] (HotOS'23, self-citation) is cited, **attached mid-sentence to the technique term**. The power-law clause is left uncited. Elsewhere in the same paper, quick demotion is credited to [16, 55, 94] (LHD, Facebook photo caching, HotOS'23), and also to [87] "My cache or yours?" (2002).

**Tool lesson.**
- The marker position follows the *attributed* phrase, not the end of the sentence.
- For "term coined by" slots the tool needs **term originator detection**: find the earliest paper using the exact phrase in the title or abstract, and check that later citing sentences attribute it there.
- Common-knowledge facts are optional. Offer them as "optional / commonly cited" rather than required.
- A good assistant offers the classic (Breslau'99) as optional, not mandatory.

### S5. "Key-value caches, e.g., Memcached, Pelikan and CacheLib, are widely used in modern web services."

**Slot analysis.** There are three named-entity slots ("e.g." means one marker per name), plus a prevalence claim ("widely used in modern web services"). The entity slots want the **artifact itself**. Memcached and Pelikan have **no originating research paper**. CacheLib has the OSDI'20 paper.

**Student.**
1. "Memcached": Scholar gives "Scaling Memcache at Facebook" (NSDI'13, Nishtala et al.). Cites it for "Memcached". This is a common error: the paper is about Facebook's *deployment* of memcache, not the origin of Memcached. Fitzpatrick's 2004 Linux Journal article and memcached.org are the originals.
2. "Pelikan": Scholar finds nothing. The student either omits the citation or cites a random paper mentioning Pelikan.
3. "CacheLib": finds "The CacheLib caching engine: design and experiences at scale" (OSDI'20). Good.
4. For "widely used", adds nothing.

**Professor.**
1. "Software artifacts get their homepage or repository: memcached.org, Pelikan's GitHub, cachelib.org. Papers are reserved for the *usage evidence*." So "Twitter" gets the OSDI'20 Twitter trace study and "Meta" gets the CacheLib OSDI'20 paper. The professor would *rewrite* the sentence to name the companies, so that those papers have a precise anchor.
2. Each entity is cited exactly once. Two examples of usage are enough.

**Ground truth.** The published sentence is "Key-value caches, e.g., Memcached [5], Pelikan [8] and Cachelib [37], are widely used in modern web services such as Twitter [97] and Meta [20] to reduce service latency." The references are:
- [5] memcached.org (web page)
- [37] cachelib.org (web page, "Meta developers")
- [97] the Twitter OSDI'20 paper
- [20] the CacheLib OSDI'20 paper, attached to **"Meta"**, not to "CacheLib"

**Tool lesson.**
- The same paper (CacheLib OSDI'20) can serve as the *usage evidence for a company*, while the entity "CacheLib" itself gets its **homepage**. The slot contract decides which.
- The tool needs a curated or web **artifact registry** for software, datasets, benchmarks and standards: name → homepage, repo, or canonical paper if any.
- Flag the common mistake "deployment paper cited as origin".

### S6. "Byzantine fault-tolerant protocols have been studied extensively since PBFT."

(This is a synthetic sentence in the style of the Bedrock NSDI'24 introduction. Bedrock's real equivalent is "a wide range of BFT protocols, e.g., PBFT [73], SBFT, HotStuff, Kauri, Themis, Tendermint, Prime, PoE, CheapBFT, Q/U, FaB, Zyzzyva".)

**Slot analysis.** There are two slots:
- (a) "PBFT" is a named entity with the **originator** required. The marker goes right after "PBFT".
- (b) "studied extensively" is a **topic** slot. It needs a *representative set* plus optionally a survey, with the marker after "extensively" or at the end of the sentence.

Optionally the term "Byzantine" could credit Lamport–Shostak–Pease 1982, but systems authors usually don't cite it in this sentence.

**Student.**
1. "PBFT": Scholar's top hit is Castro & Liskov "Practical Byzantine fault tolerance" OSDI'99. Possibly cites the TOCS'02 journal version instead because Scholar lists it with a DOI. That is acceptable but not what experts cite first.
2. "Studied extensively": asks an LLM for "important BFT protocols since PBFT". Gets Zyzzyva, HotStuff, Tendermint, SBFT, Aardvark, plus a hallucinated "FastBFT (NSDI'19)". There is a real FastBFT, in IEEE TC 2018, so the venue is wrong and the student copies the wrong venue.
3. Alternatively takes the related-work list from the HotStuff paper (chaining). It is good but ends in 2019, so recent work such as Kauri '21, HotStuff-2 '23, and the DAG-based protocols is missed.
4. Cites a survey (Bano et al. "SoK: Consensus in the age of blockchains") **instead of** individual protocols. That is a substitution reviewers dislike for a systems paper.
5. "Enough": stops at about 5, chosen by citation count, so the set is biased towards blockchain-era hits.

**Professor.**
1. PBFT means OSDI'99. Cites the TOCS'02 version too only when discussing proactive recovery or MAC-based authentication (as Bedrock does later).
2. The representative set spans **design dimensions**, because the paper is *about* the design space. Each dimension gets an exemplar:
   - speculative: Zyzzyva SOSP'07
   - robust: Aardvark NSDI'09, Prime TDSC'11
   - quorum-based: Q/U SOSP'05
   - fast-path: FaB DSN'06
   - resource-efficient: CheapBFT EuroSys'12
   - linear: SBFT DSN'19, HotStuff PODC'19
   - tree: Kauri SOSP'21
   - fairness: Themis CCS'23
   - abstractions: "The Next 700 BFT Protocols" (EuroSys'10/TOCS'15)
3. Adds one systems-perspective survey (Distler, ACM CSUR'21) *in addition to* the exemplars.
4. "Enough" = a reviewer from any BFT sub-camp (classic systems, blockchain, crypto) sees their landmark paper. The professor checks the last 2 years of OSDI/SOSP/NSDI/EuroSys/CCS and the recent DBLP pages of the known leaders for anything new.

**Tool lesson.**
- "Since X" slots need **originator plus lineage**. Citation-graph *forward* expansion from the originator (PBFT's citers) is the right candidate generator.
- Picking among thousands of citers needs (i) top-venue and peer-review filtering, (ii) **diversity across sub-families**, using clusters in the co-citation graph, (iii) influence measured as how often recent top-venue papers cite the work *in list-like contexts*, and (iv) recency coverage.
- The survey goes in as an addition, never as a replacement.

### S7. "Serving long-context LLM requests is dominated by the cost of the prefill stage."

(This sentence is synthetic, in the style of the Mooncake FAST'25 motivation.)

**Slot analysis.** This is a **strong quantitative claim**. It needs **evidence** (measurements) from 1 to 3 papers, with the marker at the end of the sentence. The claim is contestable: decode dominates for short prompts or long outputs, and prefill dominates TTFT and compute for very long prompts. An expert may **qualify the sentence** rather than cite.

**Student.**
1. Asks ChatGPT "papers showing prefill dominates long-context LLM serving". Gets a mix of real (DistServe, Splitwise, Sarathi-Serve) and fabricated titles.
2. Verifies the real ones on Scholar by title. Reads abstracts. DistServe and Splitwise discuss *prefill/decode interference and phase splitting*, not "prefill dominates long-context cost". The student cites them anyway because they are "about prefill". This is a citation that does not support the claim.
3. Doesn't check whether the numbers are in the figures.

**Professor.**
1. "Is this true as stated? For 100k+ token prompts, prefill is quadratic in attention and TTFT reaches tens of seconds. For chat-length prompts it isn't true. I'll scope it: 'For long-context requests, the prefill stage dominates latency and compute.'"
2. Looks for papers that **measure** it. Ideas:
   - long-context serving: LoongServe SOSP'24, MInference NeurIPS'24 (pre-filling 1M tokens takes about 30 min on one A100 for an 8B model)
   - KV-cache-reuse papers motivated by prefill cost: CacheGen SIGCOMM'24, CacheBlend EuroSys'25, Mooncake FAST'25
   - P/D disaggregation as related context: DistServe OSDI'24, Splitwise ISCA'24
3. Opens the **figures and evaluation or motivation sections** (Keshav second pass), not just abstracts, to find a plot or number showing the prefill share.
4. Accepts arXiv in this fast-moving area but prefers the peer-reviewed version if one exists (checks DBLP).
5. "Enough" = one or two papers with a concrete number, plus optionally their own measurement in a motivation figure. In 2025–26 systems papers, a claim like this is often backed by the authors' **own** measurement.

**Ground truth (closest real analogue, Mooncake FAST'25).** Prefill and decode separation is credited to [7][8][9] = Splitwise ISCA'24, DistServe OSDI'24, TetriInfer (arXiv'24), and debates about it to Sarathi-Serve OSDI'24. These are **attributive** citations ("many other researchers [7][8][9] have suggested separating prefill …"), not evidence for "prefill dominates". The student's mistake above therefore conflates two different slots.

**Tool lesson.**
- For strong claims the tool must (i) detect overclaiming and propose hedges, (ii) look for **quantitative evidence in figures, tables and body text**, which abstracts rarely contain, and (iii) separate "papers *about* X" from "papers that *show* claim C".
- A "supports" label requires the specific measured statement, with a quote from the body.
- Fast-moving areas need arXiv, plus a venue-version check.

---

## Part 3. Synthesis

### 3.1 The expert decision procedure (ordered checklist a tool can imitate)

1. **Decide whether a citation is needed at all** (citation worthiness) and use paragraph context.
   - Skip common knowledge that has been obliterated by incorporation (LRU, Zipf in a caching venue) unless the sentence defines or credits it.
   - Flag sentences that *should* be cited but aren't.
2. **Split the sentence into slots and place each marker.**
   - One marker per named entity in "e.g. / such as" lists, placed right after the name.
   - Attributive claims ("X [n] shows", "recent work shows … [n]") get the marker after the attributed phrase.
   - Whole-sentence claims get the marker at the end.
   - Read the previous sentence for "also / similarly / in contrast".
3. **Type each slot and write its contract.** This is the key step.

| Slot type | What must be cited | Cardinality | Where evidence lives |
|---|---|---|---|
| Named system, algorithm or protocol | The originator: earliest peer-reviewed version, or homepage/repo if there is no paper | exactly 1 (sometimes conference + journal, or + follow-up) | title |
| Coined term or technique | The paper that named or introduced it, plus optional key evidence | 1–3 | title/abstract |
| Number or fact | The primary source that states this number for this year | exactly 1 | body, figures, or a non-paper source |
| Prevalence or empirical claim ("widely used", "common", "dominated by") | Measurement, characterisation, or production-system papers that *show* it | 1–3 | abstract partly, body usually |
| Topic or lineage ("studied extensively since X", "most works") | Originator, representatives spanning sub-families and eras, and the user's baselines; optionally one survey | 3–20 | title |
| Use or compare (we use, unlike, baseline) | The exact work used or compared | exactly 1 | title |

4. **Start from memory-equivalents before keyword search.**
   - Exact name or acronym lookup with aliases.
   - The user's own `.bib` and already-cited works.
   - The user's and their group's papers.
   - A citation-context index: "what do recent top-venue papers cite when they write this name or phrase?"
5. **Chain.**
   - Backward through the related-work sections of 2–3 recent top-venue papers on the topic.
   - Forward through the originator's "cited by" list for lineage slots.
   - Screen candidates in Wohlin order: title, venue, authors, **how others describe it when citing it**, then abstract, then the relevant body part.
6. **Differentiate (pick among many).**
   - Prefer the originator over popularisers, the deployment paper, or a survey.
   - Prefer peer-reviewed top-venue versions over arXiv or magazine versions.
   - Prefer the venue the reviewers read.
   - Prefer diversity across sub-families, recency where the sentence says "recent", and influence measured as **in-context citation frequency**, not raw citation count.
   - Keep self-citations if relevant.
7. **Verify at the right depth.**
   - Entity: the name is in the title or abstract and the year is the earliest.
   - Term: the phrase appears and later work attributes it.
   - Fact: the exact number and year appear in the text.
   - Claim: a measured statement in the body or figures supports the specific claim; "about the topic" is not enough.
   - Also check fair characterisation, in the Peyton Jones sense.
8. **Decide sufficiency.** Check the cardinality in the contract. For topic slots, apply the reviewer test: would any likely reviewer name a missing landmark paper? Stop when one more round of chaining adds nothing new (Wohlin's stop rule).
9. **Repair the sentence if needed.** Hedge overclaims (S7), split slots (S5's companies), or say "no primary source found" (S3).
10. **Emit clean metadata.** Use DBLP-style BibTeX for the venue version. Non-papers get a URL and an "Accessed" date. Self-citations go in the third person for anonymous submissions.

### 3.2 Where the student and the professor differ

| Dimension | Student | Professor | What the tool must supply |
|---|---|---|---|
| Memory of classics | Rediscovers each by keyword; misses families | Recalls the whole family tree by era | A citation-context index: an anchor (name or phrase) maps to the works most often cited for it in recent top-venue papers |
| Originators | Cites deployment papers, magazine versions, journal extensions, or surveys | Knows who named an idea and where it first appeared | Originator detection: earliest venue version, alias and acronym table, version merging (conference/journal/arXiv), term-coinage detection |
| Venues and quality | Uses Scholar citation count | Knows that OSDI/SOSP/NSDI/FAST/EuroSys/ATC matter and which arXiv papers are respected | Venue tier (CCF list), peer-review status, author track record |
| Slot understanding | One "topic" search per sentence | Distinguishes entity, fact, claim, and lineage slots, and places markers precisely | Slot segmentation and contracts (3.1 steps 2–3) |
| Grey literature | Cites secondary summaries or nothing | Knows the tech blog or slides that hold the number | A web/artifact channel: homepages, repos, RFCs, tech blogs, talk slides |
| Evidence depth | Reads titles and abstracts only, or trusts LLM output | Opens figures and evaluation sections for claims; uses Ctrl-F for numbers | Full-text retrieval and span verification for fact and claim slots |
| Sufficiency | Copies the count from somebody's draft, or stops when tired | Coverage across sub-camps, a reviewer-anticipation test, recency sweep | Coverage report: sub-family clusters covered or missing, recent top-venue additions, user's baselines |
| Claim hygiene | Cites a topically related paper for a strong claim | Hedges or measures | Overclaim detection and "supports / about / contradicts" labels |
| Monitoring | Unaware of the last 12 months | Follows recent PC proceedings | Recency sweep of the last 2 years of top venues for the slot |

### 3.3 What this means for the current CiteScout pipeline

- The current three-way classifier (topic/method/fact) is applied **per sentence**. It should be **per slot**, with a contract (type, cardinality, evidence location).
- Keyword plus vector search over titles and abstracts is the student's strategy. The professor's strategy is **name lookup + citation-context index + chaining**, which our graph already partly supports.
- "Quote a verbatim span from title+abstract" verifies entity slots well. It **cannot** verify fact or number slots (S3), prevalence claims (S2, S7), or non-paper artifacts (S5). Those need full text, a web source, or an explicit "unverifiable from abstract" state.
- Part 1's literature and the real SIEVE and Bedrock citations agree that most citations are background or entity references whose evidence is the **title**. The hard cases are a minority, but they are where wrong citations come from.

---

## Sources

Literature
- [L1] Teufel, Siddharthan, Tidhar. Automatic classification of citation function. EMNLP 2006. https://aclanthology.org/W06-1613/ (PDF: https://www.cl.cam.ac.uk/~sht25/papers/emnlp06.pdf)
- [L2] Jurgens, Kumar, Hoover, McFarland, Jurafsky. Measuring the Evolution of a Scientific Field through Citation Frames. TACL 2018. https://aclanthology.org/Q18-1028/
- [L3] Cohan, Ammar, van Zuylen, Cady. Structural Scaffolds for Citation Intent Classification in Scientific Publications (SciCite). NAACL 2019. https://aclanthology.org/N19-1361/ , https://arxiv.org/abs/1904.01608
- [L4] Wright, Augenstein. CiteWorth: Cite-Worthiness Detection for Improved Scientific Document Understanding. Findings of ACL 2021. https://arxiv.org/abs/2105.10912
- [L5] Zeng, Acuna. BiLSTM-with-attention citation-worthiness detection (ACL-ARC, PMOA-CITE). arXiv 2024. https://arxiv.org/abs/2405.12206
- [L6] Koloveas et al. Can LLMs Predict Citation Intent? An Experimental Analysis of In-context Learning and Fine-tuning on Open LLMs. arXiv 2025. https://arxiv.org/abs/2502.14561
- [L7] Färber, Jatowt. Citation Recommendation: Approaches and Datasets. IJDL 2020. https://arxiv.org/abs/2002.06961
- [L8] Press et al. CiteME: Can Language Models Accurately Cite Scientific Claims? NeurIPS 2024 D&B. https://arxiv.org/abs/2407.12861
- [L9] Wang et al. ScholarCopilot: Training Large Language Models for Academic Writing with Accurate Citations. arXiv 2025. https://arxiv.org/abs/2504.00824
- [L10] He et al. PaSa: An LLM Agent for Comprehensive Academic Paper Search. ACL 2025. https://arxiv.org/abs/2501.10120
- [L11] CiteBART: Learning to Generate Citations for Local Citation Recommendation. arXiv 2024. https://arxiv.org/abs/2412.17534
- [L12] Maharjan et al. Benchmark for Evaluation and Analysis of Citation Recommendation Models. arXiv 2024. https://arxiv.org/abs/2412.07713
- [L13] Walters, Wilder. Fabrication and errors in the bibliographic citations generated by ChatGPT. Scientific Reports 13:14045, 2023. https://www.nature.com/articles/s41598-023-41032-5
- [L14] CL-SciSumm 2018 shared task overview (cited text spans, facets). https://arxiv.org/abs/1909.00764
- [L15] Simkin, Roychowdhury. Read before you cite! arXiv 2002 (Complex Systems 2003). https://arxiv.org/abs/cond-mat/0212043
- [L16] ORI Newsletter, March 2003, discussion of the 20% vs 50% estimate. https://ori.hhs.gov/education/papers_not_read.shtml
- [L17] Obliteration by incorporation (Merton; Garfield 1975). https://en.wikipedia.org/wiki/Obliteration_by_incorporation
- [L18] Ellis. A behavioural approach to information retrieval system design. Journal of Documentation 45(3), 1989. https://www.emerald.com/insight/content/doi/10.1108/eb026843/full/html ; model summary incl. Meho & Tibbo extension: https://informationr.net/ir/18-1/paper562.html
- [L19] Bates. The design of browsing and berrypicking techniques for the online search interface. Online Review 13(5), 1989. https://pages.gseis.ucla.edu/faculty/bates/berrypicking.html
- [L20] Wohlin. Guidelines for snowballing in systematic literature studies and a replication in software engineering. EASE 2014. https://www.wohlin.eu/ease14.pdf (DOI 10.1145/2601248.2601268)
- [L21] Keshav. How to Read a Paper. ACM SIGCOMM CCR 37(3), 2007. https://www.cs.princeton.edu/courses/archive/fall10/cos597B/papers/howtoread-keshav.pdf
- [L22] Kramer, Bosman. Innovations in scholarly communication – global survey on research tool usage. F1000Research 2016. https://pmc.ncbi.nlm.nih.gov/articles/PMC4934514
- [L23] Levin, Redell. An Evaluation of the Ninth SOSP Submissions; or, How (and How Not) to Write a Good Systems Paper. https://www.usenix.org/conferences/author-resources/how-and-how-not-write-good-systems-paper
- [L24] Roscoe. Writing reviews for systems conferences. https://people.inf.ethz.ch/troscoe/pubs/review-writing.pdf
- [L25] Peyton Jones. How to write a great research paper. https://www.microsoft.com/en-us/research/?p=186470 (slides: https://microsoft.com/en-us/research/wp-content/uploads/2015/02/simon-peyton-jones_paper.pdf)
- [L26] Widom. Tips for Writing Technical Papers. https://cs.stanford.edu/people/widom/paper-writing.html
- [L27] Related-work writing advice: https://d.ucsd.edu/srk/lab/write.php ; https://www.cs.umd.edu/~nspring/papers/related_work_writing_exercise.pdf ; Dahlin's advice index: https://cs.utexas.edu/~dahlin/advice.html
- [L28] USENIX OSDI '25 Call for Papers (anonymization rules). https://www.usenix.org/node/300944
- [L29] Netflix EVCache scale figures: Netflix TechBlog "Cache warming: Leveraging EBS for moving petabytes of data" (https://netflixtechblog.medium.com/cache-warming-leveraging-ebs-for-moving-petabytes-of-data-adcf7a4a78c3); 2018 slides (~16k servers): https://www.slideshare.net/slideshow/evcache-builderscon/113326392 ; 2024 InfoQ (~22k instances, 14.3 PB): https://infoq.com/articles/netflix-global-cache

Papers used as ground truth for the simulations
- SIEVE is Simpler than LRU (NSDI'24), the source of S1–S5. Local extraction: `/mnt/disk2/lyc/SpecOS/RAG/data/citestudy/out/conf_nsdi_ZhangYYVR24.jsonl`
- Bedrock: The Bedrock of Byzantine Fault Tolerance (NSDI'24), the analogue for S6. `/mnt/disk2/lyc/SpecOS/RAG/data/citestudy/out/conf_nsdi_AmiriWAALS24.jsonl`
- Mooncake (FAST'25), the analogue for S7. `/mnt/disk2/lyc/SpecOS/RAG/data/citestudy/out/conf_fast_QinLHCRZ0ZX25.jsonl`
- S3-FIFO, FIFO queues are all you need for cache eviction (SOSP'23). https://junchengyang.com/publication/sosp23-s3fifo.pdf ; HotOS'23 "FIFO can be better than LRU": https://www.pdl.cmu.edu/ftp/Storage/Yang-FIFO-HotOS23.pdf

Note: the candidate papers named in the simulations (e.g., Breslau et al. INFOCOM'99, Jung et al. INFOCOM'03, Zyzzyva, Aardvark, LoongServe, MInference, CacheGen) are cited from domain knowledge to make the simulation concrete. Check their bibliographic details against DBLP before reusing them as evaluation gold.
