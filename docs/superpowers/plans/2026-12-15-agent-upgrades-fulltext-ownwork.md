# Agent upgrades, full-text reading, own-work recognition: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the slot agent native tool calling with parallel calls, an effort level per spot and a memory across spots; let the engine and the agent read a paper's full text to confirm what the abstract cannot; and stop asking for citations on sentences about the authors' own system.

**Architecture:** Six changes to the slots engine, each behind a setting so it can be measured on and off. The LLM wrapper gains a tool-calling method; `agent/slot_agent.py` gets a second protocol next to the JSON one; a `fulltext` module turns a local or arXiv PDF into cached text and picks passages; the open path and the agent use it; project context learns the paper's own names from its macros and title.

**Tech Stack:** Python 3.12, the `openai` SDK already in use (DeepSeek's OpenAI-compatible `tools`), `pdftotext` (poppler, installed), sqlite3, pydantic, pytest, ruff.

**Spec:** this plan is its own spec. Approvals (user, 2026-12-15): "Full-text reading and Recognising your own work, I agree with you"; "Native function calling with parallel tool calls, Memory across spots, Effort scaling, Full-text reading as a tool, worth to try it". Standing design: `docs/superpowers/specs/2026-12-14-routing-escalation-design.md`. Evidence: `docs/superpowers/decisions/2026-12-15-precision-pages-contexts-results.md`.

## Global Constraints

- No change to `src/citescout/api/schema.py` or `extensions/` (the API already has `depth: "fulltext"`).
- The agent may answer only with records or pages it was shown in a tool result of the same run. A result is `found` only with a verified identity (lookup-type) or a confirmed property (search-type). Nothing here loosens either rule.
- Every read respects the call's cutoff, `exclude` and `exclude_keys`, as today.
- Full-text evidence must be a verbatim span of the extracted text (compared after collapsing whitespace); a quote the model returns that is not in the text does not confirm anything.
- A failure in a new step never raises (except `is_fatal_llm_error`) and never loses the result that existed before the step.
- Network politeness: a full-text PDF for an arXiv paper comes from the public bulk mirror of arXiv (`https://storage.googleapis.com/arxiv-dataset/…`, object names listed through `https://storage.googleapis.com/storage/v1/b/arxiv-dataset/o?prefix=…`; new-style id `2001.00001` → `arxiv/arxiv/pdf/2001/2001.00001v<N>.pdf`, old-style `cs/0301001` → `arxiv/cs/pdf/0301/0301001v<N>.pdf`; the highest version is taken); only when the mirror does not have it, from `arxiv.org/pdf/<id>` with at least 15 seconds between requests (arXiv's robots.txt: `Crawl-delay: 15`, "indiscriminate automated downloads are not permitted"). Other PDFs come only from the open-access location OpenAlex lists for the paper, at most one request every 3 seconds per host, honouring that host's `robots.txt` (cached per host). Everywhere: 30 s timeout, 30 MB cap, the response must be a PDF (`%PDF` magic), a generic User-Agent with no personal data; nothing is downloaded in tests. Downloaded PDFs are kept on disk (user, 2026-12-15: "We can download the PDF to our disk to support reading the full text when necessary"; "you can download the PDFs … in advance, so when the agent wants to read the full text, it can directly use a tool call"), under a size cap.
- Tests never call the network or a real model and never open `data/index/*.sqlite` or `data/pdfs`.
- Values, verbatim: `agent_max_parallel = 3`; effort levels `low = 2`, `medium = 4`, `high = 6` model turns; `fulltext_max_papers = 3` per slot; `fulltext_passages = 3`; passage window 900 characters with 150 overlap; memory at most 500 entries per call.
- `uv run pytest -q -p no:cacheprovider` and `uv run ruff check src tests && uv run ruff format --check src tests` pass at the end of every task. Commit messages end with the two attribution lines given in the dispatch.

## Review Focus

1. The endpoint does not support `tools` (a local model, an old server) → the agent falls back to the JSON protocol for that run and the rest of the process, with one log line; it never fails the slot.
2. The model returns five tool calls in one turn, or calls `answer` together with other tools → at most 3 are run, `answer` / `give_up` end the loop only when they are alone in the turn, the rest get a tool result saying they were not run.
3. A PDF that is scanned images, encrypted, or 300 pages long → empty or cut text; no exception, no hang (subprocess timeout), nothing confirmed.
4. The model quotes a sentence that is not in the full text → not confirmed; the candidate keeps its abstract-level verdict.
5. A macro like `\sysname` defined as `\textsc{SpecOS}\xspace`, used in "\sysname employs LLMs to prune …" → the sentence is read as being about the authors' own system and gets no missing-citation issue; "\sysname outperforms RocksDB" still gets a slot for RocksDB.

---

### Task 1: Tool calling in the LLM wrapper

**Files:** Modify `src/citescout/llm.py`, `tests/fakes.py`; Test `tests/test_llm_tools.py` (new).

**Interfaces:**
- Produces:
  ```python
  class ToolCall(BaseModel):
      id: str
      name: str
      args: dict[str, Any] = {}      # {} when the arguments are not valid JSON
      bad_args: str | None = None    # the raw text when they were not valid JSON

  class ToolTurn(BaseModel):
      text: str = ""
      calls: list[ToolCall] = []

  class ToolsUnsupported(Exception): ...

  # on OpenAICompatLLM (and the LLM protocol as an optional method):
  async def complete_tools(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ToolTurn
  ```
  `messages` and `tools` are in the OpenAI chat format; `temperature=0`; no `response_format`; tokens recorded with `record_tokens` as `complete_json` does; not cached. An API error that says tools / functions are not supported (HTTP 400 or 404 whose message mentions "tool" or "function") raises `ToolsUnsupported`; other errors behave as in `complete_json` (fatal ones propagate unchanged).
- `tests/fakes.py`: `FakeLLM` gains scripted tool turns (`tool_turns: list[ToolTurn | Exception]`) and records the messages it was sent.

- [ ] Failing tests: a response with two tool calls → `ToolTurn` with both, arguments parsed; invalid JSON arguments → `args == {}`, `bad_args` set; a plain text reply → `calls == []`; tokens recorded; "tools not supported" error → `ToolsUnsupported`; a fatal error propagates. Use a stub `openai.AsyncOpenAI` like the existing LLM tests do.
- [ ] Implement, run the full suite and ruff. Commit `feat(llm): tool-calling turns for OpenAI-compatible endpoints`.

### Task 2: The slot agent on native tool calls, in parallel

**Files:** Modify `src/citescout/agent/slot_agent.py`, `src/citescout/config.py`; Test `tests/agent/test_slot_agent_tools.py` (new), `tests/agent/test_slot_agent.py`.

**Interfaces:**
- `SlotsConfig.agent_protocol: Literal["tools", "json"] = "tools"`, `SlotsConfig.agent_max_parallel: PositiveInt = 3`.
- `run_slot_agent` keeps its signature. With `agent_protocol="tools"` and an LLM that has `complete_tools`: each tool of the JSON protocol becomes one function definition with a JSON-schema for its arguments (same names, same argument rules, same limits); one model turn = one step; the calls of a turn (at most `agent_max_parallel`, the others answered "not run: at most 3 tools per turn") run concurrently with `asyncio.gather` and each gets its own `tool` message with the same observation text as today; `answer` / `give_up` end the run only when they are the only call of the turn, otherwise they are answered "not run: call answer alone" and the loop continues; a turn with no call is answered with a user message asking for a tool call and counts as a step.
- All existing rules hold in both protocols: seen records and pages only, one web search per spot, budgets (steps = model turns, tokens, seconds), pair-mode verifier, `AgentUse` (`steps` = turns, `tools` = every tool run, in order).
- `ToolsUnsupported` → the run restarts once in the JSON protocol, and a module-level flag keeps the JSON protocol for the rest of the process (one `log.info`).

- [ ] Failing tests (scripted `FakeLLM.tool_turns`): two lookups in one turn then `answer` → 2 steps, 3 tools; five calls in a turn → 3 run; `answer` with another call → not ended; unseen node answered → dropped as today; budget by turns; `ToolsUnsupported` → JSON protocol used and the answer still returned; an LLM without `complete_tools` → JSON protocol; `agent_protocol="json"` → never calls `complete_tools`. The existing JSON-protocol tests stay green unchanged.
- [ ] Implement, full suite, ruff. Commit `feat(agent): native tool calls with parallel execution, JSON protocol as fallback`.

### Task 3: Effort scaling

**Files:** Create `src/citescout/agent/effort.py`; Modify `src/citescout/agent/slot_agent.py`, `src/citescout/pipeline/escalate.py`, `src/citescout/config.py`; Test `tests/agent/test_effort.py` (new), `tests/test_escalate.py`.

**Interfaces:**
- `SlotsConfig.agent_effort: Literal["auto", "low", "medium", "high"] = "auto"`; turns per level `low=2`, `medium=4`, `high=6` (`agent_max_steps` stays the ceiling).
- `effort.py`: `Effort = Literal["low", "medium", "high"]`; `pick_effort(slot: CiteSlot, prior: SlotResult) -> Effort`:
  - `low`: the first route already returned page suggestions for the thing; or the slot is `authors` and the prior result lists candidates (one more look is enough);
  - `high`: an open-type slot (class / claim / fact / described work) with no candidate at all; or a name with no candidate and no page;
  - `medium`: everything else.
- `run_slot_agent(..., effort: Effort | None = None)`: the turn limit is the level's (None → `agent_max_steps`); the first user message states the limit ("You have N turns.").
- Early stop: when two consecutive turns show no record or page that was not seen before, the next turn's prompt says "nothing new in the last two turns: answer with what you have or give up", and after one more such turn the run ends with `stopped = "no_progress"`.
- `escalate` passes `pick_effort(...)` when `agent_effort == "auto"`, the fixed level otherwise. `AgentUse` gains `effort: str = ""`; the evaluation row gains `agent_effort: str = ""` (old rows still load).

- [ ] Failing tests: `pick_effort` table; turn limits per level; the no-progress stop; `auto` vs fixed in `escalate`; the eval row field.
- [ ] Implement, full suite, ruff. Commit `feat(agent): effort level per spot and a no-progress stop`.

### Task 4: Full text: store and passages

**Files:** Create `src/citescout/fulltext.py`; Modify `src/citescout/config.py`, `src/citescout/pipeline/run.py` (Deps), `src/citescout/index/search.py` (a way to get a paper's local PDF path); Test `tests/test_fulltext.py` (new).

**Interfaces:**
- `FullTextConfig(enabled: bool = True, dir: Path = <data dir>/fulltext, pdf_dir: Path = <data dir>/pdfs/fetched, fetch_arxiv: bool = True, fetch_open_access: bool = True, max_disk_gb: PositiveFloat = 20.0, max_papers: PositiveInt = 3, passages: PositiveInt = 3)` as `Settings.fulltext`.
- `class FullTextStore`: `async def text(self, paper: Paper) -> str | None` — the cached text (`<dir>/<sha1 of paper.key>.txt.gz`) if present; else the local PDF (`LocalIndex.pdf_path(node) -> Path | None`, from `papers.pdf_path`) through `pdftotext -layout -enc UTF-8 <pdf> -` (subprocess, 30 s timeout, output cut at 400,000 characters); else, when `fetch_arxiv` and the paper has an `arxiv_id`, the arXiv bulk mirror and then `arxiv.org` as the politeness rule says (`arxiv_mirror_url(arxiv_id, lister) -> str | None` is a public helper, reused by the bulk job); else, when `fetch_open_access` and the paper has an OpenAlex id, the PDF URL of its best open-access location (one `works/<id>` call through the existing OpenAlex source; `best_oa_location.pdf_url`, then `open_access.oa_url` when it ends in `.pdf`). A downloaded PDF is saved as `<pdf_dir>/<sha1 of paper.key>.pdf` (kept for later reads; when the directory would exceed `max_disk_gb`, nothing more is downloaded and a warning is logged once) and converted the same way; when the paper is an index paper its `papers.pdf_path` is NOT updated by this module (the index stays read-only at query time). `None` when there is no source or the text has fewer than 500 characters. The result (text or a "none" marker with the reason) is cached. `source(paper) -> Literal["cache", "local", "arxiv", "open_access", "none"]` for traces.
- `passages(text: str, query: str, k: int = 3, numbers: Sequence[str] = ()) -> list[str]`: windows of 900 characters with 150 overlap, cut at paragraph or sentence ends where possible; scored by distinct content-word overlap with `query` (reuse the code base's stop words), plus a bonus when the window contains one of `numbers`; the references section (everything after a line that is just "References" / "Bibliography") is left out; top `k`, in document order.
- `quote_in(text: str, quote: str) -> bool`: whitespace-collapsed, case-sensitive containment, quote at least 20 characters.
- `Deps.fulltext: FullTextStore | None` built by `build_deps` when enabled.

- [ ] Failing tests with tiny generated PDFs (write a PDF with a small pure-Python helper in the test, or stub the `pdftotext` call): local PDF → text → cached (second call runs no subprocess); missing source → None; the mirror, arXiv and open-access paths use an injected fetcher and lister (no network); mirror object names for new- and old-style ids, highest version chosen; arxiv.org used only when the mirror has nothing, with the 15 s spacing; open-access hosts with the 3 s spacing (inject the clock); a non-PDF response is refused; a `robots.txt` that disallows the path → not fetched; the PDF is kept in `pdf_dir` and a second read downloads nothing; the disk cap stops further downloads; a timeout or non-zero exit → None, no exception; `passages` picks the window with the number; references left out; `quote_in` cases.
- [ ] Implement, full suite, ruff. Commit `feat(fulltext): cached paper text from local or arXiv PDFs, passage selection`.

### Task 4b: Keep the link and the text, not the PDF; warm the cache in advance; scans use the agent

User, 2026-12-15: "the ultimate purpose of downloading papers is for the agent to read them. You
actually only need to get a download link, download once to confirm it's the corresponding
literature, and then you can delete it, keeping the corresponding download link. Of course, what has
already been downloaded can be kept." And, on scans: "The agent step is off by default for a
whole-file scan … I do not agree with this point."

**Files:** Modify `src/citescout/fulltext.py`, `src/citescout/config.py`, `src/citescout/index/cli.py`, `src/citescout/scan_slots.py`, `src/citescout/scan.py`, `src/citescout/cli.py`, `src/citescout/api/service.py`; Create `src/citescout/index/fulltext_warm.py`; Test `tests/test_fulltext.py`, `tests/index/test_fulltext_warm.py` (new), `tests/test_scan_slots.py`, `tests/api/`.

**Interfaces:**
- `FullTextConfig.keep_pdfs: bool = False`. A PDF fetched from the network is deleted as soon as its text is extracted and verified; what stays is the compressed text and a small record `<sha1>.src.json` (`{"url", "source", "verified_at", "title_overlap"}`). PDFs that are already on disk (`papers.pdf_path`, including the ones downloaded earlier) are never deleted and are read as before. `pdf_dir` and `max_disk_gb` then only bound temporary files.
- Verification ("confirm it's the corresponding literature"): `title_overlap(title: str, text: str) -> float` — the share of the title's distinct content words (stop words and words shorter than 3 characters left out) found in the first 4,000 characters of the extracted text, case-insensitive, accents folded. A fetched PDF counts as the paper's only when the overlap is ≥ 0.6 (titles with fewer than 3 content words: all of them); otherwise the text is not cached and a "none" marker with the reason "pdf does not match the paper's title" is written. Local PDFs are checked the same way (a mismatch is logged and the text is not used).
- `FullTextStore.link(paper) -> str | None`: the verified URL of a paper whose text is cached.
- `citescout index fulltext-warm [--tier A|AB] [--limit N] [--workers 3]` (`index/fulltext_warm.py`): for priority-field main-track CCF papers of the tier(s) that have an arXiv copy and no cached text, newest first, run `FullTextStore.text(paper)` (mirror first; no PDF kept) and, for verified ones, store the URL in `papers.pdf_url` (a bulk job may write the index). Resumable (cached and "none"-marked papers are skipped), prints progress every 300 papers, stops at `--limit`. The mirror host needs no spacing; the job uses `--workers` concurrent papers.
- Scans use the agent by default: `scan` (CLI, HTTP, MCP, extensions) escalates like `find`; `--no-escalate` turns it off. The cost estimate shown before a scan (`per_claim_usd` in the health reply and the CLI's estimate) includes the expected agent cost: per claim, the first-route estimate plus 0.4 × (4 turns × the per-turn token estimate used elsewhere, or 8,000 tokens if there is none). Effort levels and the no-progress stop keep the bound.

- [ ] Failing tests: a fetched PDF is gone after `text()` while the text and the `.src.json` exist; `keep_pdfs=True` keeps it; a local `pdf_path` file is never deleted; a title mismatch → no text, marker with the reason; `title_overlap` cases (accents, short titles, LaTeX in titles); `link()`; `fulltext-warm` on a temp index with an injected fetcher: caches texts, writes `pdf_url`, skips cached ones on a second run, honours `--limit`; scan escalates by default and not with `--no-escalate`; the estimate grows by the agent share.
- [ ] Implement, full suite, ruff. Commit `feat(fulltext): keep link and text instead of PDFs, warm-up job; scans escalate by default`.

### Task 5: Full text confirms what the abstract cannot

**Files:** Create `src/citescout/pipeline/fulltext_check.py`; Modify `src/citescout/pipeline/open_slots.py`, `src/citescout/agent/slot_agent.py`, `src/citescout/pipeline/escalate.py`; Test `tests/test_fulltext_check.py` (new), `tests/test_open_slots.py`, `tests/agent/test_slot_agent.py`.

**Interfaces:**
- `async def confirm_in_fulltext(slot, sentence, cands: list[SlotCandidate], deps, settings) -> list[SlotCandidate]`: for the first `settings.fulltext.max_papers` candidates that are not confirmed, get the text, take `passages(text, <sentence + property>, k, numbers=<numbers of the sentence for a fact slot>)`, and ask the judge model once per paper (JSON: `{"supports": bool, "quote": str}`) whether a passage supports what the sentence says; confirmed only when `supports` and `quote_in(text, quote)` and, for a `fact` slot, the existing number rule holds on the quote. A confirmed candidate gets `property_confirmed = True`, `rec.verdict = "supports"`, `rec.evidence = quote`, `rec.depth = "fulltext"`; others are returned unchanged.
- `find_open`: when the result would be `needs_full_text` (or a `fact` slot has no confirmed candidate) and `deps.fulltext` is set, run `confirm_in_fulltext`, then recompute order (confirmed first), notes and status with the existing rules. The note "confirmed in the full text" is added when it changed something.
- Agent: the `read` tool gains `{"node": id, "question": str}` form — with a `question` and full text available it returns the top passages (each cut to 500 characters) instead of the abstract; without full text it says so and returns the abstract. In `escalate`, search-type agent candidates that the judge did not confirm go through `confirm_in_fulltext` too.

- [ ] Failing tests (fake store, fake judge): `needs_full_text` → `found` with a full-text quote; a quote not in the text → unchanged; a fact whose number is only in the full text → confirmed; store returns None → unchanged; at most 3 papers read; the agent's `read` with a question returns passages; fatal LLM error propagates; `fulltext.enabled = False` → no call.
- [ ] Implement, full suite, ruff. Commit `feat(slots): confirm claims and facts in the paper's full text`.

### Task 6: Memory across spots

**Files:** Create `src/citescout/pipeline/memory.py`; Modify `src/citescout/pipeline/slot_run.py`, `src/citescout/scan_slots.py`, `src/citescout/api/service.py`, `src/citescout/slot_models.py`, `src/citescout/config.py`; Test `tests/test_slot_memory.py` (new), `tests/test_slot_run.py`, `tests/test_scan_slots.py`.

**Interfaces:**
- `class SlotMemory` (at most 500 entries, oldest dropped): `key(slot) -> str | None` — for lookup-type slots only (name, term, authors): attaches_to + the compact form of the thing (`names.compact`), plus the cutoff date and a hash of the exclusions; `get(slot) -> SlotResult | None`; `put(slot, result)` — stored only when the status is `found`, `reuse_existing` or `needs_non_paper_source`.
- `SlotsConfig.memory: bool = True`. `RouteStep` gains `"memory"`.
- `find_slots(..., memory: SlotMemory | None = None)` and the scan's slot filling: before the lookup route, a memory hit returns a copy of the stored result for the new slot (its own `slot`, `tokens = 0`, `route = ["memory"]`, note "same as an earlier citation of <thing>"); results are stored after filling. Within one call the first occurrence is resolved once even when several sentences are filled concurrently (a per-key lock).
- Service: one `SlotMemory` per uploaded project (kept with the project for its lifetime, 1 hour as today) is passed to finds and scans of that project; a find without a project gets a fresh one per request.
- The per-spot evaluation passes no shared memory (each spot is independent).

- [ ] Failing tests: the second sentence naming the same system is answered from memory with zero lookups (count resolver calls); different cutoffs or exclusions do not share; `check_needed` and `none_found` are not stored; concurrency: two slots with the same name → one lookup; `memory=False` → no reuse; the scan reuses across sentences; the service shares per project.
- [ ] Implement, full suite, ruff. Commit `feat(slots): reuse a resolved name across the spots of a paper`.

### Task 7: The paper's own system needs no citation

**Files:** Modify `src/citescout/evaluation/latex.py`, `src/citescout/pipeline/context.py`, `src/citescout/pipeline/slots.py`, `src/citescout/pipeline/slot_run.py`, `src/citescout/scan.py`, `src/citescout/api/service.py`; Test `tests/test_own_work.py` (new), `tests/test_scan.py`, `tests/test_slot_context.py`.

**Interfaces:**
- `latex.text_macros(tex: str) -> dict[str, str]`: zero-argument macros whose body is plain text after removing formatting commands and `\xspace` (`\newcommand`, `\renewcommand`, `\providecommand`, `\DeclareRobustCommand`, `\def`), e.g. `\newcommand{\sysname}{\textsc{SpecOS}\xspace}` → `{"sysname": "SpecOS"}`; bodies longer than 40 characters or containing other macros with arguments are skipped.
- `all_sentences` / the scan's sentence cleaning expand these macros instead of dropping them (`\sysname employs …` → `SpecOS employs …`); line numbers and sentence splitting do not change.
- `ProjectContext.own_names: list[str]`: expansions of text macros that occur in the document title, the title's head before ":" or "—" when it is a single name-like token, and the macro names themselves (`\sysname`); built in `build_project_context`.
- Slot analysis (`slots.py`): the prompt gains the paper's own names (when known) and the rule: a sentence that says what the authors' own system or this paper does, proposes or achieves needs no citation for that; only an external work named in it gets a slot. When no project is known, a `\macro` used as a noun is treated as the authors' own system. Two examples are added to the prompt.
- `resolve_in_context`: a slot whose thing (or anchor) is one of `own_names` → no citation needed (`none_needed`-type hit with the note "your own system"); a claim / described-work / fact slot whose sentence's grammatical subject is an own name or "we" / "our <noun>" and that names no other name-like thing → the same. The existing "our previous work" rule (`author_must_supply`) keeps precedence.
- The service passes the uploaded project's macros and own names to `find` requests that carry a project id, and to scans.

- [ ] Failing tests: `text_macros` forms; the expanded sentence text; Review Focus 5 (both halves) through `plan_scan` + a scripted slot analysis; `own_names` from title and macros; a find without a project keeps `\sysname` and the prompt rule applies; "Unlike SpecOS, RocksDB uses …" keeps the RocksDB slot; "our previous work [x]" still `author_must_supply`.
- [ ] Implement, full suite, ruff. Commit `feat(slots): sentences about the paper's own system need no citation`.

### Task 8: Tools and documentation as references

User, 2026-12-15: "there are also some references that are not papers but tools or documentation."
Evidence: on the fresh held-out spots 37 of the 112 named spots cite a web page (a tool's site, a
repository, a manual); the engine answers 14 of them with a page, all taken from what earlier
parsed papers cited ("how others cite it"). A tool nobody in the parsed set cited gets nothing.

**Files:** Create `src/citescout/sources/tools.py`; Modify `src/citescout/pipeline/things.py`, `src/citescout/agent/slot_agent.py`, `src/citescout/pipeline/slots.py`, `src/citescout/pipeline/run.py` (Deps), `src/citescout/config.py`; Test `tests/sources/test_tools_source.py` (new), `tests/test_things.py`, `tests/agent/test_slot_agent.py`.

**Interfaces:**
- Slot analysis: `CiteSlot.thing_kind: Literal["work", "software", "dataset", "documentation", "standard", "unknown"] = "unknown"` — the model's reading of what the named thing is (a prompt line and two examples: "We build on RocksDB" → software; "the Kconfig language documentation" → documentation). Engine model only.
- `sources/tools.py`: `class ToolLookup`: `async def find(self, name: str, kind: str) -> list[PageSuggestion]` — at most 3 suggestions from, in this order:
  1. Wikidata (`https://www.wikidata.org/w/api.php`, `wbsearchentities` then `wbgetentities`): the entity whose label or alias equals the name (case-insensitive, compact form) and that has an official website (P856) or a source code repository (P1324); title = the label + its description;
  2. GitHub repository search (`https://api.github.com/search/repositories?q=<name>+in:name&sort=stars`), unauthenticated: a repository whose name equals the name (compact form) and that has at least 100 stars; title = `owner/name: description`.
  Each suggestion's BibTeX is built with the same function the context-index pages use (`things._page`'s builder; move it to a shared place), `times_cited = 0`, and a `raw_reference` that says where it came from ("Wikidata official website" / "GitHub repository, N stars"). Results are cached in memory per name for the process. Politeness: at most one request per second per host, 10 s timeout, a generic User-Agent, no personal data; any error → `[]`.
- `Settings.tools: ToolsConfig(enabled: bool = True)`; `Deps.tools: ToolLookup | None`.
- Lookup route (`resolve_thing` / `_designated`): when the thing resolves to no paper group and the context index gives no page, and (`thing_kind` is software / dataset / documentation / standard, or the slot is a `name` with no candidate), call `ToolLookup.find`; with a result the slot ends `needs_non_paper_source` with those pages and the note "no paper introduces <thing>; a web page is usually cited".
- Agent: new tool `find_page {"name": str}` returning the same suggestions (they count as seen pages and can be answered).
- A page from this lookup is never shown as verified more strongly than it is: the card text is the suggestion's own `raw_reference`; nothing claims that other papers cite it.

- [ ] Failing tests (injected HTTP fetcher, no network): a Wikidata hit with P856; label mismatch → skipped; a GitHub hit with stars; fewer than 100 stars → skipped; both sources failing → `[]`; the one-per-second spacing (injected clock); `_designated` ends `needs_non_paper_source` with the page for a software name with no paper; a name that resolves to a paper is unaffected; the agent's `find_page`; `tools.enabled = False` → no call.
- [ ] Implement, full suite, ruff. Commit `feat(slots): official pages and repositories for tools and documentation`.

### Task 9: Real data and measurement (controller)

- [ ] Smoke on the real index: DeepSeek tool calls work; a full-text read from a local PDF and from arXiv; a scan of a file with `\sysname` sentences; page lookups for Nginx, Redis, RocksDB, Kconfig.
- [ ] Free checks: how many candidates of the development spots have full text (local or arXiv); agent turns and tokens per protocol on a handful of spots.
- [ ] Development spots (paired with `run-dev5`): protocol tools vs json; effort auto vs high; full text on vs off.
- [ ] Fresh held-out spots (paired with `run-fresh-r3`), one run with the chosen defaults.
- [ ] Memory: one scan of a development paper's section with and without memory (tokens, same answers).
- [ ] Stop and report if the projected cost exceeds the limit agreed with the user.
- [ ] Write `docs/superpowers/decisions/2026-12-15-agent-upgrades-results.md` and commit.
