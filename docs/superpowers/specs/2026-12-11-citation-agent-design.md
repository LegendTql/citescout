# Citation Agent — Design

*Working name: **CiteScout** (placeholder, rename freely). Date: 2026-12-11.*

Items marked **[call]** are decisions made by the designer (Claude) on the user's behalf, open to correction. Everything else was stated or chosen by the user.

---

## 1. Intent and why

Finding suitable references while writing a paper is slow and draining. Today the user does it by hand: pick out the keywords of a sentence that needs a citation, search Google Scholar or ask an LLM, then recursively follow the references and "cited by" lists of the papers found until there are enough. LLM suggestions are fast but often fabricated.

The project automates that exact workflow as an agent, and adds the step the manual process lacks: **verifying that every suggested paper exists and actually supports the sentence.**

It serves two purposes, in this order:
1. **A real open-source tool** other researchers install and use. It is not a throwaway interview demo.
2. **A showcase of agent-development skill** (tool use, agentic RAG, citation-graph traversal, grounding, MCP, evaluation, observability), backed by measured results.

## 2. Users and how they write

- Collaborative writing happens mostly in **Overleaf**; solo writing in **TeXstudio** or **VS Code + LaTeX Workshop**. Papers are LaTeX.
- The trigger is a specific sentence or term that needs a citation.
- The user's selection logic, which the agent must reproduce:
  - **Relevance:** judged from title and abstract (keywords / related concepts). Full text is read only when the claim is a specific fact or number (example: an SSD's read/write latency), because such details live in the body.
  - **Quantity:** if only a few relevant papers exist, cite them all. If many, rank and take the best.
  - **Ranking among relevant papers:** more recent first; conference before journal; higher CCF tier first (CCF-A > CCF-B > CCF-C); higher citation count, both overall and within the specific topic.

## 3. Goals, non-goals, anti-goals

**Goals**
- Given a sentence, paragraph or `.tex` file, return per claim a ranked list of real, verified papers, each with BibTeX, a one-line reason, the supporting evidence (quote) and the verification depth used.
- Reproduce the user's search → snowball → judge → rank workflow automatically.
- **Audit existing citations:** for sentences in a `.tex` file that already carry a `\cite`, check that each cited reference exists, has correct metadata, and supports the sentence (user decision).
- Work in all three writing environments eventually (Overleaf, VS Code, TeXstudio).
- Prove quality with an automated, reproducible evaluation, not anecdotes.
- Run on any LLM provider, including local models.

**Non-goals (v1)**
- Writing or rewriting the paper's prose.
- Editor extensions (VS Code, Overleaf): planned phases after the engine, not v1.
- Word / non-LaTeX documents.
- Access to paywalled full text. The tool uses open-access copies only.
- Managing the user's reference library (Zotero etc.). A possible later addition.

**Anti-goals (failure even if it "works")**
- **Showing any reference that does not exist**, or with wrong metadata (title, authors, year, venue). This must be impossible by construction, not merely discouraged by a prompt.
- Presenting a paper as supporting a claim it doesn't support.
- Claiming full-text verification when only the abstract was read.
- Depending on a single paid LLM provider.
- Scraping Google Scholar (no official API, and it blocks automated access).

## 4. Constraints

- **Data sources must be free and have APIs**: OpenAlex (search, metadata, references, cited-by, open-access links; CC0 data), Semantic Scholar Graph API (search, references, citations, abstracts; an optional free API key raises rate limits), arXiv API (search, PDFs, LaTeX source), Crossref (DOI resolution and metadata), DBLP (clean CS venue metadata and BibTeX), Unpaywall (open-access PDF locations).
- **Rate limits** on all of these (arXiv asks for ~1 request / 3 s; Semantic Scholar's unauthenticated pool is shared and throttled; OpenAlex and Crossref prefer a contact email in requests). The contact email is **user-supplied config**, never hard-coded.
- **CCF ranking** comes from the published CCF recommended-venue list. It is shipped as a versioned data file and mapped to DBLP / OpenAlex venue identifiers.
- **Open source:** permissive license, simple install, no required paid services. **[call]** MIT license.
- The design must stay **provider-agnostic** for LLMs and embeddings.
- **Cost (user decision):** use affordable models, namely **DeepSeek and Qwen**, for development, evaluation and defaults. Claude / GPT are supported through the same layer but not used by default.
- **Timeline (user decision):** about **one month**, sooner if possible. **[call]** Assumed to be one person working alone.
- **Field (user decision):** v1 is tuned and evaluated on **computer systems** (the user's own area).

## 5. Approaches

### Where users first meet the tool (chosen by the user)

| Option | Summary | Trade-off |
|---|---|---|
| **A. Core engine first** — Python library + CLI + MCP server | Takes text or a `.tex` file, returns verified BibTeX + reasons. The MCP server gives VS Code agent users (Copilot, Claude Code, Cline) access immediately. The evaluation harness needs exactly this headless engine. | Overleaf users must paste text or use Overleaf's Git sync until the browser extension exists. |
| B. Overleaf browser extension first | Most visible, reaches collaborators. | Effort shifts to UI; Overleaf has no official plugin API, so it depends on page structure that can change; still needs A's engine. |
| C. VS Code extension first | Stable API, good solo experience. | Leaves out Overleaf and TeXstudio; overlaps with what MCP gives for free. |

**Decision (user):** support all three. Build **A first**, then the editor front-ends as thin layers over the tested engine.
**[call]** Order after A: **C (VS Code extension)** next, because it has a stable API and is quick to make solid, then **B (Overleaf browser extension)**. TeXstudio is served by the CLI plus a user macro.

### How the engine itself is structured ([call])

| Option | Summary | Role |
|---|---|---|
| **Fixed pipeline with agentic steps** | Deterministic stages; the LLM decides only where judgment is needed (query rewriting, which graph nodes to expand, support checks, when to stop). | **Chosen.** Easier to debug, test and evaluate; cost is bounded. |
| Fully autonomous agent | One LLM loop with all tools, deciding everything. | Built as an **ablation baseline**, to measure whether autonomy helps. |
| One-shot RAG | Single search + single LLM pass. | Built as the **weakest baseline**. |

## 6. The engine

### 6.1 Inputs
- A text span (sentence or paragraph), or a `.tex` file / project.
- Optional context: paper title and abstract (to understand the field), the existing `.bib` (to avoid duplicates and prefer already-cited work), user ranking preferences.

### 6.2 Pipeline

1. **Claim detection.** Split the input into claims that need citations. For `.tex` input, find sentences that state something citable but have no `\cite` (→ *find* mode), and collect sentences that already have `\cite`s (→ *audit* mode: their existing references go straight to steps 5, 6 and 8 to be checked for support, existence and metadata, using the project's `.bib`; problems are reported with a suggested fix). Classify each claim:
   - *conceptual* (a method, a concept, a general statement) → abstract-level verification;
   - *specific factual / numeric* (a measurement, a figure, a dataset statistic) → full-text verification.
2. **Query planning (agentic).** Generate several queries per claim: extracted keywords, paraphrases, and a hypothetical abstract of the ideal paper (HyDE-style). Rewrite queries if results are poor.
3. **Seed retrieval.** Search OpenAlex, Semantic Scholar and arXiv in parallel; merge and deduplicate by DOI, arXiv ID, then normalized title.
   **[call]** A second seed source mirrors the user's "ask a model" habit: the LLM proposes papers it remembers (title, authors, year). Each proposal is only a *lookup hint*: it is searched for by title in the APIs, and it enters the candidate pool only if a real matching record is found. Proposals that don't resolve are dropped and counted (this is what the pre-gate hallucination metric measures, §7.3).
4. **Citation-graph expansion (agentic snowballing).** For the most promising seeds, follow references (backward) and citing papers (forward). The LLM chooses which nodes to expand. Bounded by depth (default 2 hops) and a per-claim candidate budget.
5. **Relevance gate.** Cheap pre-filter (embedding similarity or cross-encoder) followed by an LLM judgment on title + abstract: *supports / partially supports / does not support*, with the evidence sentence quoted. Only *supports* and *partially supports* survive.
6. **Deep verification (factual / numeric claims only).** Fetch an open-access full text (arXiv source or PDF, OpenAlex OA link, Unpaywall), extract text, retrieve the relevant passages, and let the LLM confirm support with a quoted passage. If no open-access full text exists, the result is labelled **"abstract-only — not verified against full text."**
7. **Ranking.** Relevance first: ranking signals never rescue an irrelevant paper. Among survivors, a weighted score over:
   - recency;
   - venue type (conference > journal by default);
   - CCF tier (A > B > C > unranked);
   - global citation count;
   - **topic citation count** **[call: interpretation]**: how often the paper is cited by the *other candidates found for this claim* (its in-degree in the expanded local citation graph). This is how the user's "citations within the keywords / key sentence" is made computable.

   All weights live in a user config file with CS-oriented defaults, so other fields can change them (e.g. journal-first for biology).
   **Quantity rule:** if the number of relevant papers ≤ *k* (default 5), return all; otherwise return the top *k*.
8. **Existence and metadata gate (hard rule in code, not in a prompt).** Every output paper must resolve to a real record (DOI via Crossref, arXiv ID, or OpenAlex ID), with title fuzzy-match, year and first author checked. BibTeX is built **only from verified metadata** (DBLP BibTeX preferred for CS venues); the LLM never writes BibTeX fields. Anything that fails the gate is dropped and logged.

### 6.3 Output (per claim)
- Ranked papers, each with: BibTeX, a one-line reason, the quoted evidence, the verification depth (*full text* / *abstract*), and the score breakdown.
- A suggested `\cite{...}` insertion.
- Formats: JSON (for tools and front-ends), Markdown report (for people), `.bib` file to merge.

### 6.4 Interfaces
- **v1:** Python library; CLI (e.g. `citescout find "<sentence>"`, `citescout scan paper.tex`); MCP server with tools such as `find_citations`, `verify_reference`, `expand_citations`, `get_bibtex`.
- **Phase 2:** VS Code extension (select text → command → choose results → BibTeX appended and `\cite` inserted).
- **Phase 3:** Overleaf browser extension, talking to a local or self-hosted engine service.
- **TeXstudio:** CLI plus a documented user macro.

### 6.5 Cross-cutting
- **LLM providers** **[call]:** accessed through a provider-agnostic layer (e.g. LiteLLM, or plain OpenAI-compatible clients, since DeepSeek and Qwen both offer OpenAI-compatible APIs) supporting hosted APIs and local models (Ollama / vLLM). **Defaults: DeepSeek and Qwen** (user decision). Different stages can use different models (a cheaper, faster model for filtering and query generation, a reasoning model for support verification).
- **Embeddings / reranking** **[call]:** a hosted embedding API from the same low-cost providers, or a small open model that runs on CPU. No GPU is assumed.
- **Structured outputs** for every LLM step (Pydantic schemas), so stages exchange typed data, not free text.
- **Caching:** local SQLite cache of API responses, embeddings and parsed full texts, so re-runs are cheap and evaluation is reproducible.
- **Rate limiting and retries** per data source; async concurrency.
- **Budgets:** per-claim limits on LLM tokens, API calls and graph size; cost and latency reported per run.
- **Two run modes** **[call]:**
  - *Interactive* (one selected sentence or paragraph, from the CLI, MCP or an editor): the primary use. Target is a first useful result within about 30 s and a complete result within about 2 min on a warm cache, using a tight candidate budget (e.g. 1 hop by default, at most ~50 candidates per claim) and streaming results as they are verified.
  - *Batch* (`scan paper.tex`): runs in the background with deeper budgets (2 hops); minutes per paper is acceptable. Claims are processed concurrently within each source's rate limit.
  - Exact numbers are tuned against the evaluation in phase 3.
- **Tracing:** every stage emits OpenTelemetry-style spans (optional Langfuse export), so a user can see why a paper was chosen or dropped.
- **Project memory (light):** per-paper profile (title, abstract, existing `.bib`) and user ranking preferences, stored in a project config file.
- **[call]** Orchestration is written by hand (a small pipeline module) rather than on a heavy agent framework, so the agent loop is transparent and the project demonstrates understanding of it. The fully autonomous baseline may use the same tools in a simple tool-calling loop.

## 7. Evaluation

Evaluation is automatic first; human review is used only to calibrate the LLM judge.

### 7.1 Ground truth from strong papers (user's idea)
- Source: **best papers from CCF-A computer-systems venues** (e.g. OSDI, SOSP, FAST, ASPLOS, ISCA, USENIX ATC), extended to **other papers from the same venues**, for scale.
- Remove the references, run the agent on the sentences that carried citations, and compare its output against the original references.
- **Preferred source: arXiv LaTeX**, which gives **sentence-level** ground truth: each `\cite{key}` ties a sentence to specific references, resolved to real IDs via the `.bib` / `.bbl`.
- **[call] Fallback: open-access PDFs.** Systems papers are on arXiv less often than ML papers, but USENIX venues (OSDI, FAST, ATC, NSDI) publish open-access PDFs. Those are parsed (e.g. with GROBID) to link citation markers to sentences and reference entries. This is a little noisier, so results are reported by source.
- Starting size **[call]:** a few hundred claims from a few dozen papers, growing as budget allows.

### 7.2 Leakage control
- **Memorization:** well-known papers may be in the LLM's training data. Keep a **held-out split of papers published after the training cutoffs of the DeepSeek / Qwen models used** (check the cutoffs when the models are fixed) and report it separately.
- **Answer leakage:** when evaluating paper *P*, exclude *P* itself (any version) and every paper published after *P* from the candidate pool, so the agent can't find *P* or copy references from papers that cite it. The engine supports a `published_before` filter for this.

### 7.3 Metrics
- **Recall@k / MRR** against the original references (how many of the author's real choices are recovered).
- **Precision via LLM judge** for recommendations that aren't in the original list (valid alternatives aren't counted as errors).
- **Hallucination rate:** must be 0 after the existence gate. Measured *before* the gate on the LLM-proposed seeds (§6.2 step 3) and on the one-shot and fully autonomous baselines, to show what the gate prevents.
- **Verification honesty:** share of claims correctly labelled full-text vs abstract-only.
- **Cost and latency** per claim; API calls per claim.

### 7.4 Judge calibration
- About **100 items labelled by hand**; report the judge's agreement with people (e.g. Cohen's kappa). This is the only routine human work.

### 7.5 External benchmarks
- **CiteME** (find the paper a text excerpt cites) and **LitSearch** (literature search queries), to compare against published numbers. **[call]** A stretch goal within the month: both lean toward ML/NLP rather than systems, so the systems dataset comes first.

### 7.6 Ablations
One-shot RAG → + query planning → + citation-graph expansion → + relevance gate → + full-text verification → + ranking preferences; and the fixed pipeline versus the fully autonomous agent.

## 8. Phases (one month, one person) [call]

Release early, then improve with measurements. Something usable is public by the end of week 2.

| Week | Work | Ships |
|---|---|---|
| 1 | Engine core: data-source clients with rate limiting + cache; pipeline steps 1–5, 7, 8 (abstract-level); interactive mode; CLI `find`; JSON / Markdown / BibTeX output. | Working CLI (private). |
| 2 | Evaluation harness: systems dataset builder (arXiv LaTeX + USENIX PDF fallback), leakage controls, metrics, one-shot baseline; first numbers. MCP server. | **v0.1 open-source release** (engine + CLI + MCP). |
| 3 | Agentic improvements: query rewriting, guided snowballing, LLM-proposed seeds, deep full-text verification (step 6); `scan` with find + audit modes; ablations; judge calibration (~100 items). | v0.2 with results table in README. |
| 4 | VS Code extension (thin client over the engine); fully autonomous baseline; docs, examples; stretch: CiteME / LitSearch. | v0.3 + VS Code extension. |
| After | Overleaf browser extension; more fields; Zotero integration. | — |

## 9. Prior art to differentiate from
PaperQA2 (FutureHouse), OpenScholar (Ai2), Elicit, and the CiteAgent baseline from the CiteME paper. The differentiators here: claim-level citation inside the user's LaTeX workflow, an existence gate enforced in code, explicit verification depth, user-tunable ranking (venue tier, recency, citation counts), and a reproducible evaluation with leakage controls.

## 10. Left to the builder
- Choice of embedding model, reranker and PDF / LaTeX text extraction library.
- Which DeepSeek / Qwen model to use for each stage, and the prompts.
- Cache schema, config file format, CLI flag names, package layout.
- Exact default ranking weights (starting from the user's stated order).
- Exact dataset size per split.
