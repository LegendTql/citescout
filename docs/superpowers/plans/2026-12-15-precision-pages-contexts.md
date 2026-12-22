# Named-spot precision, page answers, citation-context retrieval: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Act on the three findings of the routing measurement: fewer confident wrong answers on named spots, an agent that can answer with a web page, and a new candidate source for open spots (what other papers cite when they say something similar).

**Architecture:** Three independent changes to the slots engine. (A) a full-text index over the citation contexts' anchor phrases and its use as a candidate source of the open search; (B) a content check on `found` named results and a stricter rule for author spots, both ending in `check_needed`, which the existing escalation picks up; (C) page answers in the slot agent.

**Tech Stack:** Python 3.12, sqlite3 FTS5, pydantic, pytest (`uv run pytest -q -p no:cacheprovider`), ruff. DeepSeek through the existing `LLM` class.

**Spec:** this plan is its own spec for these three changes; the evidence and the user's approval are in `docs/superpowers/decisions/2026-12-15-routing-results.md` ("Recommended next steps" 1–3; user, 2026-12-15: "you should go on with these three engine changes"). The standing design is `docs/superpowers/specs/2026-12-14-routing-escalation-design.md`.

## Global Constraints

- No change to the HTTP / MCP schema (`src/citescout/api/schema.py`) and none to `extensions/`.
- A result is `found` only with ≥ 1 candidate whose identity is `verified` (lookup-type) or `property_confirmed` is true (search-type). Nothing in this plan loosens that.
- Every index read respects the call's cutoff (`published_before`), `exclude` and `exclude_keys`: a citation context whose citing paper is the paper under evaluation, or is dated at or after the cutoff, must never contribute; a cited work that is excluded or published at or after the cutoff must never be returned. Reuse the context index's existing filter (`_Filter`, `citing_dropped`, `cited_dropped`, `raw_dropped` in `src/citescout/index/contexts.py`).
- A failure in a new step (exception, bad model output) never raises and never loses the result that existed before the step, except `is_fatal_llm_error` errors, which propagate.
- Tests never call the network or a real model, and never open `data/index/*.sqlite`.
- Values, verbatim: `CITED_LIKE_K = 20` (works taken from the context search), `CITED_LIKE_CONTEXTS = 200` (contexts read per query), at most 5 pages in an agent answer.
- `uv run pytest -q -p no:cacheprovider` and `uv run ruff check src tests && uv run ruff format --check src tests` pass at the end of every task. Commit messages end with the two attribution lines given in the dispatch.

## Review Focus

1. A sentence made only of stop words or LaTeX commands → the context search gets an empty query and returns `[]` without an SQL error.
2. The paper under evaluation cites the gold reference with the very sentence being searched → that context must not be read (leak); test with `exclude` / `exclude_keys` set.
3. The content check says "no" for the only candidate → the result becomes `check_needed` with its candidates kept, never `none_found`, and the note says why.
4. The model answers the content check with something unparseable → treated as "unsure": the result is unchanged.
5. The agent answers with a page URL it never saw in a `how_cited` observation → dropped; with pages and papers together → both are kept, papers verified as before.

---

### Task 1: Citation-context retrieval for open spots

**Files:**
- Modify: `src/citescout/index/contexts.py`, `src/citescout/index/cli.py`, `src/citescout/agent/tools.py`, `src/citescout/pipeline/local.py`, `src/citescout/config.py`
- Test: `tests/index/test_contexts_like.py` (new), `tests/agent/test_tools.py`, `tests/test_local_pipeline.py` (or the existing test file of `find_for_claim_local`)

**Interfaces:**
- Produces: table `cite_contexts_fts` — `CREATE VIRTUAL TABLE cite_contexts_fts USING fts5(anchor, content='cite_contexts', content_rowid='id', tokenize='porter unicode61')` over `cite_contexts.anchor_raw`; `build_context_fts(db_path: Path) -> int` (drop and rebuild, returns rows) in `contexts.py`; CLI `citescout index contexts-fts`.
- Produces: `like_query(text: str, max_terms: int = 12) -> str` — an FTS5 `OR` query of the distinct content words of `text` (LaTeX commands, citations, digits-only tokens and stop words removed, each term double-quoted, longest-first cap at `max_terms`); `""` when nothing is left.
- Produces: `ContextIndex.works_cited_like(text: str, *, before: date | None = None, exclude: frozenset[str] = frozenset(), exclude_keys: frozenset[str] = frozenset(), k: int = CITED_LIKE_K) -> list[CitedLike]` with `CitedLike(node: str, contexts: int, score: float, example: str)`: the works in the index (`cited_paper` not null, pages left out) cited in the up-to-`CITED_LIKE_CONTEXTS` best-matching contexts (bm25), filtered exactly as `works_cited_for` filters, aggregated per work (`contexts` = number of distinct citing papers, `score` = sum of the contexts' positive bm25 ranks, `example` = the best-matching anchor), ordered by `score` descending, first `k`. `[]` when the FTS table is missing or the query is empty. `EmptyContextIndex` gets the same method returning `[]`.
- Produces: `Toolbox.cited_like(text: str, k: int = CITED_LIKE_K) -> ToolResult` — takes the context index from a new optional constructor argument `context_index: ContextIndex | None = None`; fetches the works as board candidates like the other tools (`found_by` "cited_like"); `ToolResult([], "no context index")` without one. Never raises.
- Produces: `AblationConfig.use_cited_like: bool = True`.
- In `_find_local` (`pipeline/local.py`): after the index searches and before the expand step, when `settings.ablation.use_cited_like` and `deps.context_index` is set, call `tools.cited_like(claim.text)`; a `timer.stage("cited_like", 1, <new candidates>)` records it. The `Toolbox` there is built with `context_index=deps.context_index`.

- [ ] **Step 1: Failing tests.** `like_query`: content words kept, `\cite{x}` / `\sysname` / "the" / "42" dropped, quotes escaped, `""` for "the of and"; `build_context_fts` + `works_cited_like` on a temp DB built with the helpers of the existing context-index tests: a work cited by three papers for "kernel bypass networking" outranks one cited once; a context of an excluded citing paper is not read; a context dated at or after `before` is not read; an excluded cited work is not returned; pages are left out; missing FTS table → `[]`; Review Focus 1 and 2. `Toolbox.cited_like` adds candidates to the board and returns the note without an index. `_find_local` calls it once (fake context index) and not at all with `use_cited_like=False`.
- [ ] **Step 2: Run** the new tests → fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite and ruff. **Commit** `feat(search): candidates from what other papers cite for similar statements`.

### Task 2: Named spots: content check, stricter author rule

**Files:**
- Create: `src/citescout/pipeline/content_check.py`
- Modify: `src/citescout/pipeline/slot_run.py`, `src/citescout/pipeline/escalate.py`, `src/citescout/pipeline/things.py`, `src/citescout/config.py`
- Test: `tests/test_content_check.py` (new), `tests/test_slot_run.py`, `tests/test_escalate.py`, `tests/test_things.py`

**Interfaces:**
- Produces in `content_check.py`:
  ```python
  Fit = Literal["yes", "no", "unsure"]
  MISMATCH_NOTE = "check: the paper found does not match what the sentence says about it"
  async def content_fit(slot: CiteSlot, sentence: str, paper: Paper, llm: LLM) -> Fit
  ```
  One JSON call (`{"fit": "yes" | "no" | "unsure", "why": str}`) that shows the sentence, the slot's anchor / thing / property and the paper's title, venue, year and abstract (≤ 1,200 characters) and asks whether this paper can be the work the sentence refers to at that spot; the prompt says to answer "no" only on a clear mismatch of subject (a different system with the same name, a different field) and "unsure" when the abstract is missing or does not settle it. Any non-fatal error or unparseable reply → `"unsure"`.
- Produces: `SlotsConfig.content_check: bool = True`.
- `_designated` (`slot_run.py`): when the status would be `found`, `use_llm` is true, `settings.slots.content_check` is on, `slot.property.strip()` is non-empty and the top candidate did not come from the draft's own context, call `content_fit` on the top candidate. `"no"` → that candidate's identity becomes `unverified`, the status is recomputed with the existing rules (so it is `check_needed` unless another candidate is verified, in which case the verified one moves first and is checked the same way, at most 2 checks per slot), and `MISMATCH_NOTE` is added. `"yes"` / `"unsure"` → unchanged, and for `"yes"` the existing `PROPERTY_NOTE` is not added.
- `escalate` (`escalate.py`): the same check, through the same function, on the agent's top verified candidate of a lookup-type slot before the result may be `found`.
- Author spots (`things.py`, `_finish_authors`): the existing "check:" note (several works, best one shares no content word with the property) is extended: it is also added when the two best works have the same `_prop_score` (a tie) and more than one work is listed. An author spot with exactly one work, or with a unique best content match, is unchanged.

- [ ] **Step 1: Failing tests.** `content_fit` with a scripted fake LLM: yes / no / unsure / malformed → unsure / non-fatal error → unsure / fatal error propagates; the prompt contains the sentence, the property, the title and the abstract cut to 1,200 characters. `_designated`: a homonym (title head equals the name, abstract about another field) with fit "no" → `check_needed`, candidate kept, `MISMATCH_NOTE` present; fit "yes" → `found` without `PROPERTY_NOTE`; no property → no call; `use_llm=False` → no call; `content_check=False` → no call; a context-reused candidate → no call; two verified candidates, first "no", second "yes" → `found` with the second first; Review Focus 3 and 4. `escalate`: an agent candidate with fit "no" → not `found`. Authors: a tie of two works → "check:" note; unique best → none; one work → none.
- [ ] **Step 2: Run** → fail. **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite and ruff. **Commit** `feat(slots): content check on found named results; stricter author rule`.

### Task 3: The agent can answer with a web page

**Files:**
- Modify: `src/citescout/agent/slot_agent.py`, `src/citescout/pipeline/escalate.py`
- Test: `tests/agent/test_slot_agent.py`, `tests/test_escalate.py`

**Interfaces:**
- `answer` accepts `{"nodes": [...], "pages": [url, ...], "why": str}`; at least one of the two lists must be non-empty. `AgentAnswer` gains `pages: list[PageSuggestion] = []` — the page suggestions the run was shown by `how_cited` whose URL is in the answer (at most 5, unseen URLs dropped; an answer left with neither nodes nor pages continues the loop as today).
- `how_cited` observations list pages with their URL and count so the model can copy the URL; the system prompt gains two sentences: when earlier papers cite the thing as a web page (software, a tool, a manual, a dataset site), answer with that page; when the lookups show only pages and no paper introduces the name, answer with the best page instead of searching further.
- `escalate`: agent pages are appended to `res.pages` (deduplicated by URL). When the agent returned pages and no verified / confirmed paper candidate, the status is `needs_non_paper_source` and the note is "found by the search agent"; with a verified paper the status rules are unchanged and the pages are still attached.
- In pair mode the verifier is shown the pages (title, URL, how often cited) together with the papers.

- [ ] **Step 1: Failing tests.** An answer with a seen page URL → `AgentAnswer.pages` has it, `stopped == "answer"`; an unseen URL → dropped and, with nothing left, the loop continues with an observation; pages + nodes → both kept; more than 5 pages → 5; `escalate` with pages only → `needs_non_paper_source`, pages attached, route ends in "agent"; pages plus a verified paper → `found` with pages attached; a page already in `res.pages` is not duplicated; Review Focus 5.
- [ ] **Step 2: Run** → fail. **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite and ruff. **Commit** `feat(agent): the slot agent can answer with a web page`.

### Task 4: Real index and measurement (controller, not a subagent)

- [ ] Build `cite_contexts_fts` on the real index; extend the context index to the new USENIX workshop PDFs first if that is quick (`citescout index contexts`).
- [ ] Free check, no model: on all development open spots, how often the authors' reference is among `works_cited_like(sentence)` top 20.
- [ ] Development spots, paired with the existing `run-dev4`: re-run the 60 spots; read the changes.
- [ ] Fresh held-out spots, paired with `run-final-fresh`: one re-run (their contents stay unread).
- [ ] Stop and report if the projected total exceeds $2.
- [ ] Write `docs/superpowers/decisions/2026-12-15-precision-pages-contexts-results.md` and commit.
