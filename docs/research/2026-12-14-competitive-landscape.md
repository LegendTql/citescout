# Similar products and where CiteScout differs (2026-12-14)

Sources: vendor pages read on 2026-12-14 (scite, Elicit, Consensus, Semantic Scholar, ResearchRabbit, Litmaps, Paperpal, Jenni AI, Writefull, Citely), the CheckIfExist paper (arXiv 2602.15871), and the research systems OpenScholar, Ai2 Scholar QA and PaperQA2. Vendor numbers are self-reported. SciSpace, Grammarly and Connected Papers pages could not be read.

## 1. The landscape in five groups
| Group | Products | What they do | Corpus |
|---|---|---|---|
| **A. Writing assistants with citations** | Jenni AI, Paperpal (Search & Cite, Reference Checker), SciSpace, Grammarly Citation Finder | Autocomplete or "find a source for this text" inside their own editor, Word or Google Docs; citation styles; Paperpal has a "relevance check" | ~250–300M papers (Semantic Scholar, Crossref, PubMed, arXiv) |
| **B. Source finders and reference checkers** | Citely (Source Finder + Checker, credit-based from $19/month), CheckIfExist (open source), PAU, Paperpal Reference Checker, scite Reference Check | Paste a claim → sources; paste a bibliography → existence, metadata and retraction checks | Crossref, Semantic Scholar, OpenAlex, PubMed, arXiv |
| **C. Evidence and literature-review assistants** | Elicit ($49/user/month Pro), Consensus (Consensus Meter), scite Assistant (supporting / contrasting stance on 1.6B citation statements, MCP server, Zotero plugin), Semantic Scholar | Answer research questions with cited evidence; systematic reviews; citation stance | 138M–400M papers |
| **D. Citation-graph discovery** | ResearchRabbit, Litmaps (monitoring and alerts), Connected Papers, Inciteful | Seed papers → maps of related work; alerts | Semantic Scholar / OpenAlex graphs |
| **E. Research systems / deep research** | OpenScholar (Ai2, Nature), Ai2 Scholar QA / Asta, PaperQA2, ChatGPT / Gemini / Claude Deep Research | Long-form answers with citations | 45M–100M+ papers, plus full text |
| (adjacent) **LaTeX editor AI** | Writefull for Overleaf (language, TeXGPT; "Writefull Cite" only flags sentences missing a citation, institutions only), Paperpal for Overleaf (language only) | No source finding inside Overleaf | — |

## 2. What none of them does, and CiteScout does
1. **LaTeX-native workflow.**
   - Reads the real project (`\input`, `\bibliography`, the `.bib` files the paper names) and reports `file:line`.
   - Reuses the author's existing cite keys and never suggests the paper itself.
   - Audits every existing `\cite`: does it exist, does the `.bib` metadata match, does the paper support the sentence?
   - Category A/B tools work in Word or Docs or their own editor; the Overleaf plugins do language only; checkers take pasted text.
2. **Computer-science / CCF-aware retrieval.**
   - A curated index of every CCF venue (2.44M papers, plus workshops and 765k arXiv preprints).
   - Ranking by CCF tier, in-field citations and co-citation, so the systems classics come first (LRU-K, ARC, Shinjuku, …).
   - Generic tools rank by global relevance across biomedicine and the social sciences.
3. **Every reference is verified and every quote checked by code.**
   - An existence gate over index → DBLP/arXiv → Crossref, plus a verbatim-quote check against the record.
   - Fabrication is 0%, against 23% for DeepSeek alone (checked by the user).
   - Checkers verify existence but don't *find* sources; finders rarely prove support.
4. **Preprint ↔ published-version handling:** duplicates are merged, and the conference version is preferred. The other tools' pages don't mention this.
5. **Citation-graph reasoning inside the finder:** expansion, co-citation, citation closure and cutoff-dated counts. Graph tools (group D) only visualise; finders don't use the graph.
6. **An agent you can call from other agents:**
   - an MCP server and a CLI, with a Claude Code skill planned;
   - batch and CI use on a git-tracked `.tex` repo.

   scite has MCP but no LaTeX; no finder offers a CLI or CI.
7. **Open source, local-first and cheap:**
   - the index on your own disk, any OpenAI-compatible model (DeepSeek ≈ $0.008 per sentence);
   - no per-character credits, and no upload of the unpublished draft to a vendor.
8. **Measured quality:** a public evaluation with held-out (post-cutoff) papers, human-checked precision and a fabrication rate. Vendors publish marketing claims only.

## 3. Where competitors are stronger (honest gaps)
- **Corpus breadth:** 140–400M papers and full text (scite: 323M full texts) against our 3.2M CS papers, which have no full text yet. This is fine for CS systems, but not general-purpose.
- **Stance on full-text citation statements** (scite's supporting / contrasting across 1.6B statements). We judge support from abstracts and titles.
- **Polish and editor reach:** Word, Docs and browser add-ins, 10,000+ citation styles, Zotero / Mendeley sync.
- **Integrity signals:** retraction checks (Paperpal, Citely, ResearchRabbit risk indicators).
- **Monitoring:** alerts when new relevant papers appear (Litmaps, ResearchRabbit).

## 4. Practices worth adopting (small, concrete)
1. **Retraction and integrity check in `scan`**, using Crossref's retraction metadata.
2. **Evidence deep link:** show the quote together with a link to the record (DOI / arXiv / PDF URL), so checking takes one click (Jenni, scite).
3. **Cheap "needs a citation" mode** (`scan --flag-only`), like Writefull Cite, using our existing claim detection with no search.
4. **A "contradicts" verdict when auditing existing `\cite`s**, scite-style stance from the judge.
5. **`.bib` hygiene:**
   - undefined, duplicate and unused keys;
   - "you cite the arXiv version; it was published at OSDI '24" upgrade hints (our preprint ↔ venue merge makes this cheap and CS-specific);
   - DOI-based BibTeX regeneration (CheckIfExist).
6. **Zotero export / import** of suggestions (BibTeX or RIS).
7. **CI use:** a GitHub Action / pre-commit hook running `citescout scan --no-suggest` on a paper repo.
8. Later: **monitoring** of new papers related to a draft's topics (Litmaps-style).

## 5. Positioning (one line)
*An open-source, LaTeX-native citation agent for computer-systems researchers. It finds the right CCF-venue papers for each sentence, proves each one exists and supports the text, and audits a paper's existing `\cite`s. It runs from the terminal, CI, Claude Code / Cursor (MCP), VS Code or Overleaf.*
