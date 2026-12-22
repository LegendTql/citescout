# CiteScout v2 — Local Paper Index and Agentic Retrieval — Design

**Status:** approved by the user on 2026-12-11 ("implement B first, then try to extend C").
**Extends:** `2026-12-11-citation-agent-design.md` (v1). This document replaces v1's §6.2 data
sources, retrieval and ranking parts and v1's §8 phase plan; everything else in v1 still holds
(goals, the no-fabricated-citations guarantee, the evaluation idea, the editor order).
Items marked **[call]** were decided by Claude on the user's behalf and can be changed.

---

## 1. Why this change

Two live runs of the week-1 pipeline showed the problem:

- *"Extensive literature have explored this field of cache eviction"* — the user's expected
  references are Belady (1966), LRU-K (SIGMOD'93), 2Q (VLDB'94), LIRS (SIGMETRICS'02),
  ARC (FAST'03), CLOCK-Pro (ATC'05), TinyLFU (TOS'17), LHD (NSDI'18), LRB (NSDI'20),
  CACHEUS (FAST'21), S3-FIFO (SOSP'23), SIEVE (NSDI'24). The pipeline returned **none** of them;
  it returned recent papers from small venues (ICWT'25, HiPCW'24, 3ICT'24).
- *"Garbage collection in flash-based SSDs causes write amplification…"* — the canonical
  paper (Hu et al., SYSTOR'09) ranked 5th because its search record had no venue.

Measured causes:

1. **Keyword search over hundreds of millions of papers buries classics.** OpenAlex search for
   "cache eviction" / "cache replacement policy" returns at most 1 of the 12 in its top 200,
   even sorted by citations. The papers exist (OpenAlex has 10/12), retrieval can't reach them.
2. **Strong papers' reference lists do reach them.** S3-FIFO's reference list alone contains
   6 of the 12. Expanding from weak keyword seeds dilutes them (ranks 32–306).
3. **External APIs are unreliable or rationed.** Semantic Scholar: 1 request/s with a key and
   withholds USENIX abstracts and references; DBLP's API is bot-blocked; OpenAlex keyword search
   costs 10 credits of a 10,000/day budget.
4. **The claim had no type.** "Extensive literature explored X" asks for representative works on a
   topic, but the judge asked "does the abstract prove the sentence?".

Conclusion: make a **local index of CCF-venue papers with abstracts and a citation graph** the
main source, and let an **agent** decide how to search it (search, follow citations, rewrite,
stop), with judging and verification kept as hard code.

## 2. Goals, non-goals, anti-goals

**Goals**
- G1. A local paper index (DBLP + CCF list + OpenAlex + usenix.org + GROBID) that is the primary
  retrieval source, rebuildable by anyone with one command.
- G2. Three retrieval indexes over it: keyword (BM25), vector (embeddings), citation graph.
- G3. Workflow **B**: a Crawler agent that chooses tools in a loop, plus a fixed Selector, self-check,
  ranking and existence gate.
- G4. Claim types with their own search strategy and ranking: **topic**, **method**, **fact**.
- G5. Every technique is measurable: the fixed pipeline (**A**) is kept as the baseline and every
  addition has an ablation row.
- G6. The same tools are exposed through an **MCP server**.
- G7. Regression cases: the cache-eviction sentence (≥ 8 of the 12 in the top 10) and the SSD sentence.

**Non-goals for this phase**
- Workflow **C** (multi-agent) — designed in §10, built only after B is measured.
- Training models (RL / distillation of the Selector) — stretch goal after evaluation.
- Filling abstracts/references for all 2.54M papers — the priority set comes first (§4.3).
- Editor integrations beyond the MCP server (VS Code, Overleaf come later, as in v1).

**Anti-goals (failure even if it "works")**
- A recommended reference that does not exist, or a quote not in the source text.
- The agent deciding verification: the evidence check and the existence gate stay code.
- Data collection against a site's terms: no Google Scholar, no bulk ACM/IEEE page crawling,
  no Sci-Hub; usenix.org only at its robots.txt Crawl-delay (10 s).
- Redistributing publishers' abstracts or PDFs in the open-source release.
- Violating the environment limits: one GPU (GPU 0) on the A100 server, ≤ 30 GB on the server
  under `/mnt/data/ann/lyc`, nothing large on this machine's root disk (98% full).

## 3. Constraints

- **Models.** Local `qwen2.5:14b-instruct` (Ollama, A100 GPU 0) for all agent and judge calls by
  default; DeepSeek only for small comparison runs (limited budget). Embeddings and the reranker
  also run on GPU 0 next to Qwen [call]. A CPU fallback (`bge-small`) keeps the tool usable
  without a GPU.
- **Data budgets.** OpenAlex: 10,000 credits/day (DOI batch of 100 = 1 credit, keyword search =
  10, single-work lookup = free), resets 00:00 UTC. Semantic Scholar: 1 request/s, batch ≤ 500 ids.
  usenix.org: 10 s between requests.
- **Storage.** Index and PDFs on `/mnt/disk2` (360 GB free). Server ≤ 30 GB (currently 8.4 GB).
- **Keys.** Read from the environment (`~/.config/citescout/secrets.env` locally); never logged,
  cached, or put in process arguments.
- **Time.** About three weeks remain of the one-month plan.

## 4. Data layer (built 2026-12-11)

### 4.1 Sources and what each provides

| Source | Provides | Access |
|---|---|---|
| DBLP XML dump (CC0) | Paper list for every CCF venue: title, authors, venue, year, pages, DOI, links, table-of-contents stream | Monthly 1.1 GB download, checksum-verified |
| CCF list (official pages) | 631 venues in all 10 categories with tier and DBLP prefix (`ccf.csv` + `scripts/index/ccf_extra_categories.csv`) | Checked row by row against the DBLP dump |
| OpenAlex | Abstracts, citation counts, reference lists (as OpenAlex ids), publication dates | DOI batches; key `OPENALEX_API_KEY` |
| usenix.org | Abstracts and PDF links for USENIX venues (no DOIs) | Polite crawl, 10 s |
| GROBID 0.9.1 (Docker, localhost) | Reference lists (title, authors, year, venue) and missing abstracts from PDFs | Local |
| Semantic Scholar | Citation counts and ids for USENIX papers; reference lists for DOI papers OpenAlex lacks | 1 req/s; withholds USENIX abstracts and references |

Measured coverage (CCF-A, architecture/networking/software/databases/security): ~90% abstracts,
~90% reference lists. CCF-B: ~95% reference lists, abstracts lower (~60–70%). USENIX via pages +
GROBID: ~90–95%. Known gaps: Springer cryptography abstracts (fix: IACR ePrint), some IEEE records
(fix: title lookups).

### 4.2 Schema (SQLite, `data/index/papers.sqlite`)

- `papers`: one row per DBLP record in a CCF venue, with `main_track` (vs co-located workshop) and
  `non_paper` (editorials) flags, CCF tier/kind/area, DOI, OpenAlex/S2 ids, abstract + source,
  citation count, publication date, PDF path, per-source status columns.
- `refs`: one row per (citing paper, cited work) with the cited side as OpenAlex id, DOI, or GROBID
  JSON text; `cited_paper` filled by resolution.
- `external_works`: cited works outside the index (e.g. Belady 1966), kept when cited by ≥ 3 index
  papers [call], with title, year, venue, DOI, citation count, abstract.

### 4.3 Remaining data work

1. **Reference resolution.** OpenAlex ids → `papers.openalex_id`; DOIs → `papers.doi`; GROBID titles
   → `papers.norm_title` (exact normalized match, then year ± 1 tie-break) [call]. Unresolved works
   cited ≥ 3 times → `external_works` via free single-work OpenAlex lookups.
2. **USENIX citation counts** through Semantic Scholar title match (≤ 1 req/s).
3. **Priority order** for the rest: CCF-A/B in the remaining areas, then CCF-C; within the daily
   OpenAlex budget.
4. **Updates:** monthly DBLP snapshot; OpenAlex `from_updated_date` for changed works.

### 4.4 Packaging for open source

The scripts in `scripts/index/` move into the package as `citescout index build|enrich|resolve|embed|update`
with tests. The release ships code, not data. Optionally publish the CC0 parts (DBLP metadata,
ids, resolved citation graph) as a download [call].

## 5. Retrieval indexes

| Index | Content | Technique | Notes |
|---|---|---|---|
| Keyword | title + abstract + venue of index papers | SQLite FTS5, BM25 | In the same database |
| Vector | one embedding per paper (title + abstract) | `bge-m3` (1024-d) via Ollama on GPU 0 [call]; FAISS inner-product index, loaded in the CLI/MCP process [call] | ~2 GB fp16 for the priority set; title-only for papers without abstract |
| Citation graph | resolved `refs` + `external_works` | Precomputed in-field citation count and PageRank over the CCF graph [call]; co-citation computed at query time | |

Retrieval unit is the paper. Full-text passages (GROBID paragraphs of open-access PDFs, one embedding
each) are added for **fact** claims in the full-text task (§9 phase 3).

Hybrid search merges keyword and vector results by reciprocal rank fusion [call], with filters
(tier, area, year range, published-before date for evaluation).

## 6. Workflow B

```
Claim sentence
 ├─ 1. Analyze (LLM): claim type (topic | method | fact) + sub-aspects
 ├─ 2. Plan (LLM): queries + hypothetical abstract (HyDE)
 ├─ 3. Crawler loop (LLM chooses one action per step; budgeted)
 │      search_index · expand · co_cited · web_search · read_fulltext · stop
 ├─ 4. Rerank (cross-encoder, GPU)
 ├─ 5. Selector (LLM judge): supports | partial | no + verbatim evidence quote (checked in code)
 ├─ 6. Self-check (LLM): uncovered sub-aspects / duplicates / one-group dominance → one more crawl round
 ├─ 7. Rank by claim-type rules
 └─ 8. Existence gate (code) → BibTeX from DBLP metadata, reason + quote per reference
```

### 6.1 Claim types

| Type | Example | Search emphasis | Judge question | Ranking emphasis |
|---|---|---|---|---|
| **topic** | "Extensive literature explored cache eviction" | Broad hybrid search, co-citation, high in-field citations | "Is this a significant work on this topic?" | In-field citations, co-citation, CCF tier; recency weak |
| **method** | "LSM-trees reduce write amplification via compaction [x]" | Specific technique/system names, original-work lookup | "Does this paper propose/describe this method?" | Original paper first, then strong follow-ups |
| **fact** | "SSD read latency is tens of µs" | Search + `read_fulltext` | "Does a passage state this fact/number?" (passage quote) | Evidence strength, recency |

### 6.2 Crawler tools (also the MCP tool set)

| Tool | Input | Output |
|---|---|---|
| `search_index` | query, filters, k | papers with scores (hybrid) |
| `expand` | paper id, `refs`\|`cited_by`, k | neighbor papers, prioritized by in-field citations |
| `co_cited` | set of paper ids, k | works cited by many of them (index or external) |
| `web_search` | query, k | OpenAlex / S2 / arXiv results (fallback; costs credits) |
| `read_fulltext` | paper id, question | top passages from the PDF |
| `stop` | — | ends the loop |

### 6.3 The loop

- The model returns one JSON action per step, validated against a schema (local models have weak
  native tool-calling) [call]. Invalid actions get one repair attempt, then `stop`.
- Each step the model sees a compact **state summary**: candidate count, per-sub-aspect best
  scores, which tools were used, remaining budget — not the full candidate list.
- Budgets [call]: ≤ 8 steps, ≤ 200 candidates, ≤ 60 s wall time, token cap per claim; on exhaustion
  the loop stops and the rest of the workflow runs on what was found.
- Corrective rule: if the best scores stay low after two searches, the model must rewrite queries or
  call `web_search` before stopping.

### 6.4 Guarantees kept from v1

Papers come only from tool results; evidence quotes are verified verbatim in code; the existence gate
and BibTeX use only authoritative records (an index paper's DBLP record counts as authoritative).
Degraded sources are reported, never silently ignored.

## 7. Baseline A and ablations

**A** is the same tools in a fixed order (plan → search_index → expand top seeds → co_cited → rerank
→ judge → rank → gate), no agent decisions. Ablation rows (each on the same evaluation set):

| Row | Change |
|---|---|
| A0 | v1 pipeline (web APIs) |
| A1 | A0 + local index (keyword only) |
| A2 | A1 + vector search (hybrid) |
| A3 | A2 + citation graph (expand + co-citation) |
| A4 | A3 + reranker |
| A5 | A4 + claim types |
| **B** | A5 with the Crawler loop |
| B+ | B + self-check |
| B−gate | B without evidence/existence checks (fabrication rate measured) |

## 8. Evaluation

- **Regression cases** (live, fixed): cache-eviction (≥ 8/12 in top 10), SSD/GC (Hu et al. SYSTOR'09
  in top 3).
- **Sentence level:** citation sentences from arXiv LaTeX of CCF-A systems papers (v1 §7.1), with
  `published_before` = the paper's date and the paper and its citers excluded.
- **Paper level:** for CCF-A papers in the index, the cited set is known (`refs`); task: given the
  paper's related-work paragraph (arXiv LaTeX) or abstract, recover its references.
- **External:** CiteME, LitSearch, PaSa's benchmark where licences allow.
- **Metrics:** Recall@5/10/20 against the original references; precision via the LLM judge
  (calibrated on ~100 human labels, v1 §7.4); fabricated-reference rate; steps, tokens, wall time.

## 9. Phases (about three weeks) [call]

1. **Data + indexes:** index module in the package with tests; reference resolution and external works;
   FTS5; embeddings + vector index; USENIX citation counts. Data jobs keep running.
2. **Workflow B:** tools; claim analysis and types; Crawler loop with budgets; reranker; Selector per
   type; self-check; ranking per type; `--mode agent|pipeline` and `--trace`; regression cases.
3. **Evaluation + full text:** evaluation harness and ablation table; full-text passages for fact claims.
4. **MCP server + v0.1 release**, then workflow C (§10), then VS Code, then Overleaf.

## 10. Path to workflow C (after B is measured)

Split B's roles into separate agents with their own prompts and budgets: **Planner** (claim
analysis, sub-aspects), **Searcher** (index + web), **Graph agent** (expand, co-citation),
**Selector** (judge), **Critic** (self-check, asks for more work), coordinated through a shared
candidate board. C is accepted only if it beats B on the same evaluation at a stated cost; the
comparison B vs C is itself a reported result.

## 11. Decisions settled after the builder check [call]

1. **Regression hits.** The cache-eviction target is ≥ 8 of all 12 in the top 10. 11 of the 12 are
   index papers (LRU-K and 2Q via SIGMOD/VLDB, TinyLFU via TOS); Belady (IBM Systems Journal 1966)
   is an `external_works` item. External works are valid results: they are verified against their
   OpenAlex/Crossref record (authoritative, with DOI), and their BibTeX is built from that record.
   The candidate model stays `Paper` (it already carries DOI/OpenAlex ids); a `source` field marks
   `index` vs `external` vs `web`.
2. **Deployment shape.** The CLI, MCP server, SQLite index and FAISS index run on the development
   machine (CPU, 112 cores, 125 GB RAM). The LLM (Qwen via Ollama) and the embedding model (`bge-m3`
   via Ollama) run on the A100 GPU 0 and are reached through the SSH tunnel (127.0.0.1:11434);
   configuration supports any OpenAI-compatible endpoint. The bulk embedding build calls the same
   endpoint in batches. The reranker is a cross-encoder on the development machine's CPU
   (`fastembed` ONNX, e.g. `BAAI/bge-reranker-base`), ≤ 50 candidates per claim. Unit tests use
   fakes; live tests are marked `live`. The 60 s budget is measured end to end with the remote model.
3. **Claim types.** Decided by the LLM with a confidence; below a threshold, the topic and method
   strategies run together and their candidates are merged. A labeled set of ~100 citation sentences
   (drafted by the model, checked by hand during evaluation) measures claim-type accuracy.
4. **Evaluation set.** Not assembled yet; it is built in phase 3 from arXiv LaTeX of CCF-A systems
   papers published after the models' training cutoff (2025–2026). Recall is reported two ways:
   against all original references (headline) and against references resolvable to the index or
   external works (retrieval ceiling). The ~100 human labels for judge calibration (v1 §7.4) are
   the one user dependency; they are requested in phase 3.
5. **Data snapshot.** Phase 2 starts when reference resolution, FTS5 and embeddings exist for the
   priority set. Evaluation and ablations run on a frozen copy (`data/index/snapshots/papers-YYYYMMDD.sqlite`
   + its FAISS file); background jobs keep updating the live database. Papers without an abstract
   are indexed by title + venue (BM25) and title (vector); the Selector may judge them title-only for
   **topic** claims only, and marks that.
6. **v1 code and the CLI.** The v1 web-API pipeline stays runnable as baseline A0
   (`--mode web`); `--mode pipeline` is baseline A over the local tools; `--mode agent` (default) is B.
   The web sources become the `web_search` tool. `citescout index …` ports `scripts/index/*` with the
   same behavior and the same schema, plus tests; the scripts keep working until the running jobs finish.
7. **Graph.** Nodes are index papers plus `external_works`; edges are resolved `refs`. In-field
   citation count = number of citing index papers (main track). PageRank runs over the union graph.
   Node ids: `p:<papers.id>` and `x:<openalex id>`, exposed through a view.
8. **Budgets are per claim.** Claims of one input run concurrently, at most 4 (matching Ollama
   `NUM_PARALLEL=4`).
9. **Token cap** 30k tokens per claim. DeepSeek comparison runs are capped in configuration
   (default: 200 claims per run).

## 12. Left to the builder

Exact prompts; FAISS index type (flat vs HNSW) by measured size and latency; RRF constant; reranker
model choice within GPU memory next to Qwen; graph score formulas; how the trace is rendered.
