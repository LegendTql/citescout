# Revised roadmap (2026-12-14 → 2027-01-11)

Inputs:
- the three research notes of 2026-12-14 (`docs/research/2026-12-14-agent-practices-review.md`: Anthropic, plus the OpenAI / Codex / OpenScholar / Ai2 / DSPy sections; `docs/research/2026-12-14-competitive-landscape.md`);
- the human labels (`2026-12-14-human-labels-sosp26.md`);
- the implementation as of commit e46a2ac.

## Where we start
- **Index:** 3.2M searchable papers (CCF 2.44M + workshop 1k + arXiv 765k). Systems CCF-A/B: 76% with abstracts, 92% with reference lists. 15.5M references. AI-A and interdisciplinary-A enriched.
  - **Embedding:** the new rows are being embedded on GPU 1.
  - **USENIX workshop crawl:** running.
- **Engine:**
  - pipeline + ReAct agent;
  - hybrid search, graph, verified suggestions;
  - rerank (bge-reranker-base) → LLM judge → closure → ranking → existence + quote gate;
  - `scan` (audit + suggest), MCP server, evaluation harness.
- **Measured:** the agent with suggestions has R@10 0.239 on SOSP '26; fabrication is 0% (against 23% for DeepSeek alone, human-checked).
- **Weakest points:**
  - the LLM judge agrees with the user at κ ≈ 0.2;
  - the authors' citations are a noisy answer key (the user accepts 74% of them);
  - no routing or orchestration;
  - no editor integration yet.

## Principles carried into every phase
1. **Verification stays deterministic code.** Agents propose; code proves (existence + quote).
2. **Simplest pattern that works.** An agent goes only where the number of steps is open-ended. Multi-agent only where the work is broad and parallel (a paper-level `scan`), never one sub-agent per tool.
3. **Every change is measured.**
   - Same evaluation, run twice; track which sentences flip.
   - Recall/MRR against author citations, precision against the user's labels, tokens and $.
   - A change is kept only if it wins.
4. **Small golden sets early:**
   - the user's labels, split train / hold-out;
   - the user's own draft;
   - repeated failures become regression cases.

## Phase A: Better judge, better ranking, final engine numbers (12-14 → 12-17)
| # | Item | Source | Done when |
|---|---|---|---|
| A1 | Finish data: embed new rows (GPU 1), USENIX workshop crawl + GROBID, re-embed changed abstracts; vector search on | gap-fill plan | all searchable rows embedded; `use_vectors = true` |
| A2 | **Calibrated rubric judge:** binary "would you accept it as the citation for this sentence", verbatim quote, 2–3 votes only on borderline cases; DSPy-style prompt optimisation on 50 labels, check on the other 50 | Ai2 (80% agreement with a binary prompt), harness post, DSPy GEPA | hold-out κ ≥ 0.5 (else human labels stay the only precision source) |
| A3 | **Stronger reranker** (bge-reranker-v2-m3 or mxbai-rerank-large, local), ≤ 3 passages per paper | OpenScholar (reranking is the largest lever), Ai2 comparison | R@10 / MRR not worse, P@10 better |
| A4 | **"Original paper" boost:** prefer the earlier paper cited by many accepted candidates over papers that only mention the method | OpenScholar's top failure | measured on the topic cases |
| A5 | **Measurement:** SOSP '26 (tiers on/off, vectors on), then the larger set (325 sentences + 55 papers + 8 topics, pilot then full, ~$12) | — | results doc with the main table |

## Phase A2: Agent architecture (12-18 → 12-22)
| # | Item | Source | Done when |
|---|---|---|---|
| B1 | **Router + effort scaling:** easy sentences (system named, narrow fact) → pipeline; topic or multi-part → agent; per-kind budgets | Anthropic routing / effort rules | same or better recall at fewer tokens |
| B2 | **Done-contract:** stop when every part of the claim has a verified quote; at most one retry, only when nothing was accepted | Codex "done when", sprint contracts, OpenScholar (feedback can hurt weaker models) | fewer wasted steps, recall not worse |
| B3 | **`scan` orchestrator (manager pattern):** plan the paper (which sentences need citations, shared topics, budget split) → per-claim workers fanned out by code → shared candidate/judgment store → synthesis (dedupe, consistent keys) → one trace per paper | Anthropic orchestrator-workers, OpenAI manager pattern | Llumnix scan: fewer tokens, same or better suggestions |
| B4 | **Tool interface tuning:** concise/detailed results, errors that name the next tool, broad → narrow query guidance, tool descriptions refined from run transcripts with a hold-out | *Writing tools for agents* | fewer invalid calls and steps |
| B5 | **Layered guardrails:** "does this sentence need a citation?" check; retrieved abstracts treated as data; a planted-injection test | OpenAI guardrails, deep-research security surveys | injection test passes |
| B6 | **Write-up comparison:** workflow vs ReAct vs routed vs orchestrated, each measured | all | table in the results doc |

## Phase B: v0.1 open-source release (12-23 → 12-27)
- **Packaging and setup:** `pip install`, a quickstart, and a no-GPU mode (keyword + graph, or a small embedding model if it loses little). A downloadable index of the freely licensed parts (DBLP, OpenAlex, arXiv metadata) after a licence check.
- **Project config** (AGENTS.md style, global → paper): preferred venues, sources to exclude, `.bib` file, style (Codex).
- **`.bib` hygiene:** undefined, duplicate and unused keys; "you cite the arXiv version, published at X" hints; BibTeX regenerated from DOI (competitive gap).
- **Retraction check** in `scan`; **evidence link** (quote + DOI / arXiv / PDF link); **`scan --flag-only`** cheap "needs a citation" mode; a **"contradicts" verdict** in audits (competitors: Paperpal, Citely, Jenni, Writefull Cite, scite).
- **Claude Code skill** on top of MCP; a **GitHub Action / pre-commit** for paper repos.
- The repo goes public when the user decides.

## Phase C: VS Code extension (12-28 → 01-04)
- **Find:** select a sentence → verified suggestions with quote and link → insert `\cite{key}` and add the BibTeX.
- **Scan:** "scan this paper" shows results in the Problems panel at `file:line`.
- **Review:** proposed insertions are shown as a diff to accept or reject; decisions become per-project preferences and regression cases (Codex review loop).
- **Export:** to Zotero (BibTeX / RIS).

## Phase D: Minimal Overleaf extension + write-up (01-05 → 01-11)
- **Overleaf:** a browser extension talking to a local CiteScout server; find + insert for the selected sentence only.
- **Write-up and demo:**
  - project write-up: architecture diagram, positioning against competitors, measured tables, design rulings;
  - demo video and internship slides.

## Deferred (only if evaluations or time call for them)
- Full text (GROBID on open-access PDFs); remaining CCF areas (AI-B, graphics, theory, HCI); Springer / IEEE abstracts (IEEE key pending).
- New-paper alerts for a draft's topics (Litmaps-style).
- Multi-agent "C" for single hard claims, if B3 shows breadth helps.
- Time-filtered graph-neighbour ordering (arm-neutral evaluation bias).

## Not doing
- Fine-tuning our own model (OpenScholar 8B).
- STORM-style multi-perspective writing.
- Per-retriever sub-agents.
- A framework rewrite (LangGraph, ADK, …).
- Word / Google Docs add-ins: competitors cover them; our audience writes LaTeX.

## User checkpoints
1. **Approve this roadmap.**
2. **~20 min:** try `citescout find` / `scan` on your own draft after phase A, as the golden set for phase C.
3. **Optional:** 50 more labels for a final judge check.
4. **Decide** when the repository goes public.

## Costs
- **DeepSeek:** ≈ $15–25 in total (big evaluation ~$12, pilots, A2 comparisons).
- **GPU:** GPU 1 only, for embeddings and the reranker; released on request.
- **OpenAlex:** within the free credit budget.
