# Routing and Escalation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Route each citation slot to the cheapest path that can answer it, and send what that path leaves unanswered to a budgeted ReAct agent whose answers are verified in code.

**Architecture:** `_fill` in `pipeline/slot_run.py` already picks context → lookup (`_designated`) or search (`_open`). This plan fixes the search path, adds an author-surname index to the lookup path, records the route on every result, and adds one escalation step after the first route: `agent/slot_agent.py`, a ReAct loop over slot-level tools. A two-agent variant (searcher + sceptical verifier) is a setting.

**Tech Stack:** Python 3.12, pydantic, sqlite3 (FTS5), pytest (`uv run pytest`), ruff. DeepSeek through the existing `LLM` class. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-14-routing-escalation-design.md` (read it; it is binding).

## Global Constraints

- No change to the HTTP / MCP schema (`src/citescout/api/schema.py`) and none to `extensions/`. New fields live on the engine models only; if a test or the OpenAPI snapshot shows the API schema changed, that is a defect.
- The agent may answer only with index nodes that appeared in a tool observation of the same run. No invented records, ever.
- A result is `found` only with ≥ 1 candidate whose identity is `verified` (lookup-type slot) or whose `property_confirmed` is true (search-type slot). Unverified agent output is `check_needed` at best.
- An escalation failure (exception, bad JSON, budget) never loses the first route's result and never raises, except `is_fatal_llm_error` errors, which propagate as elsewhere.
- Every index read respects the call's cutoff (`published_before`), `exclude`, `exclude_keys`, exactly as `_Guard` and `Toolbox` do today.
- Tests never call the network or a real model: use the fakes already in `tests/` (see `tests/test_slot_run.py`, `tests/agent/`).
- Budgets, verbatim: `agent_max_steps = 6`, `agent_max_tokens = 15_000`, `agent_max_seconds = 45.0`, `open_k = 5`, at most 1 `web_search` call per spot, at most 2 verifier rejections.
- `uv run pytest -q` and `uv run ruff check src tests` pass at the end of every task. Commit messages end with the two attribution lines given in the dispatch.

## Review Focus

1. The model returns an unknown tool, malformed JSON, or args of the wrong type → the step is an observation "invalid action: …", counts as a step, the loop goes on.
2. The agent answers with a node id it never saw, or the paper under evaluation → dropped by verification; result falls back to the first route's.
3. The first route returned candidates with `check_needed`, the agent returns nothing → the earlier candidates and status are kept unchanged (plus a note).
4. "X et al." with a very common surname ("Wang et al.") → `by_authors` is bounded (`k`), ordered deterministically, and does not scan the whole table per call.
5. A sentence with several open slots when `open_query="sentence"` → each slot still gets its own result object and its own `need_max`; no shared mutable state.

---

### Task 1: Author-surname index and lookup

**Files:**
- Create: `src/citescout/index/authors.py`
- Modify: `src/citescout/index/cli.py` (new command `authors`), `src/citescout/index/search.py` (`LocalIndex.by_authors`), `src/citescout/pipeline/things.py` (authors branch of `resolve_thing`)
- Test: `tests/test_index_authors.py`, `tests/test_things.py`

**Interfaces:**
- Produces: `authors.surname_key(name: str) -> str` (last whitespace token of the name, lowercase, accents stripped, non-letters removed; `"Ousterhout, J."`-style "Last, First" → the part before the comma).
- Produces: `authors.build_author_index(db_path: Path, *, rebuild: bool = False) -> int` — creates table `paper_authors(surname TEXT NOT NULL, paper INTEGER NOT NULL, PRIMARY KEY (surname, paper)) WITHOUT ROWID`; one row per distinct surname of `papers.authors` (JSON list) per paper; incremental: only papers with `id >` the highest indexed id unless `rebuild`; returns rows inserted.
- Produces: `LocalIndex.by_authors(surnames: Sequence[str], k: int = 20, extra_tiers: Sequence[str] | None = None, filters: SearchFilters | None = None, *, year_from: int | None = None, year_to: int | None = None, exclude: Iterable[str] = ()) -> list[Hit]` — papers that have ALL the surnames (after `surname_key`), searchable-tier rules and filters as `name_lookup`, ordered by `cited_by` descending then id; `[]` when the table is missing or `surnames` is empty.
- CLI: `citescout index authors [--rebuild]` prints the row count.

- [ ] **Step 1: Failing tests** in `tests/test_index_authors.py` on a temp DB built with the existing index test helpers: `surname_key("Diego Ongaro") == "ongaro"`, `surname_key("José Faleiro") == "faleiro"`, `surname_key("Ousterhout, John") == "ousterhout"`; `build_author_index` twice inserts nothing the second time; `by_authors(["Ongaro", "Ousterhout"])` returns the Raft paper and not a paper by Ousterhout alone; `filters.published_before` hides a later paper; a missing table returns `[]`; `k` bounds the result; order is by `cited_by` desc.
- [ ] **Step 2: Run** `uv run pytest tests/test_index_authors.py -q` → fails (module missing).
- [ ] **Step 3: Implement** `authors.py`, `by_authors` (query the smallest surname's rows first via `INTERSECT` or joined `paper_authors` aliases; never `LIKE` on `papers.authors`), and the CLI command.
- [ ] **Step 4: Resolver.** In `resolve_thing`'s authors branch (`things.py`, where `surnames = _slot_surnames(thing)`), add the `by_authors(surnames, k=20, …)` hits (through `tools.index`, same filters/exclusions the other lookups there use) as candidate entries before `_finish_authors`. Test in `tests/test_things.py`: an authors slot "Owusu et al." whose paper is reachable only through the author table now resolves to it; with the table missing the old behaviour is unchanged.
- [ ] **Step 5: Run** the full suite and ruff. **Commit** `feat(index): author-surname index and lookup for "X et al." slots`.

### Task 2: Route record, open-search fix, term fallback, settings

**Files:**
- Modify: `src/citescout/config.py` (new `SlotsConfig`, `Settings.slots`), `src/citescout/slot_models.py`, `src/citescout/pipeline/open_slots.py`, `src/citescout/pipeline/slot_run.py`
- Test: `tests/test_open_slots.py`, `tests/test_slot_run.py`

**Interfaces:**
- Produces in `config.py`:
  ```python
  class SlotsConfig(BaseModel):
      model_config = _STRICT
      open_query: Literal["sentence", "property", "both"] = "sentence"
      open_k: PositiveInt = 5
      escalate: bool = True
      agent_mode: Literal["single", "pair"] = "single"
      agent_max_steps: PositiveInt = 6
      agent_max_tokens: PositiveInt = 15_000
      agent_max_seconds: PositiveFloat = 45.0
  ```
  and `Settings.slots: SlotsConfig = Field(default_factory=SlotsConfig)`.
- Produces in `slot_models.py`: `RouteStep = Literal["context", "lookup", "search", "agent"]`; `SlotResult.route: list[RouteStep] = []`; `class AgentUse(BaseModel): steps: int = 0; tools: list[str] = []; tokens: int = 0; stopped: str = ""`; `SlotResult.agent: AgentUse | None = None`.
- Produces in `open_slots.py`: `open_query_text(slot: CiteSlot, sentence: str, how: str) -> str` — `"sentence"` → `sentence`; `"property"` → `slot.property or sentence`; `"both"` → `f"{sentence}\nNeeds support: {slot.property}"` when the property is non-empty, else `sentence`.

- [ ] **Step 1: Failing tests.** `open_query_text` for the three values and an empty property. `find_open` passes that text as `Claim.text`, asks the search for `max(settings.slots.open_k, slot.need_max)` results and keeps that many (a fake `find_for_claim_local` returning 8 recommendations → 5 kept for a `single` slot; confirmed ones first, otherwise the pipeline's order). `fill_slot` results carry `route`: `["context"]` for reuse / author_must_supply; `["lookup"]` for a resolved name; `["search"]` for a class slot; `["lookup", "search"]` for a described-work slot and for a term slot whose lookup found nothing (new fallback: a `term` slot with no groups from `resolve_thing` goes to `_open` exactly as `described_work` does today, keeping its own `form`); `[]` for `none_needed`, capped and not-focused slots.
- [ ] **Step 2: Run** the two test files → fail.
- [ ] **Step 3: Implement.** Set `route` where each path returns in `_fill` / `_designated` / `_open`; keep every existing note and status rule.
- [ ] **Step 4: Check the API is unchanged:** run the API/OpenAPI tests (`uv run pytest tests/api -q`); `route` and `agent` must not appear in `api/schema.py` output.
- [ ] **Step 5: Run** the full suite and ruff. **Commit** `feat(slots): record the route, search open slots with the sentence, term fallback`.

### Task 3: The slot agent (ReAct loop) and answer verification

**Files:**
- Create: `src/citescout/agent/slot_agent.py`
- Test: `tests/agent/test_slot_agent.py`

**Interfaces:**
- Consumes: `Toolbox` (`agent/tools.py`: `search_index`, `expand`, `co_cited`, `web_search`, `lookup_name`), `LocalIndex.by_authors` (Task 1), `ContextIndex.works_cited_for`, `SlotsConfig`, `AgentUse`, `count_tokens`, `is_fatal_llm_error`, `LLM`.
- Produces:
  ```python
  class AgentAnswer(BaseModel):
      nodes: list[str] = []          # index nodes, all seen in an observation
      why: str = ""
      use: AgentUse
      steps: list[AgentStep] = []    # thought, tool, args, observation (≤ 600 chars)

  async def run_slot_agent(
      slot: CiteSlot, sentence: str, tools: Toolbox, llm: LLM,
      ctxindex: ContextIndex, cfg: SlotsConfig, *,
      prior: SlotResult, before: date | None = None,
      verifier: Verifier | None = None,   # Task 5; None here
  ) -> AgentAnswer
  ```
  Never raises except fatal LLM errors. `use.stopped` ∈ `"answer" | "give_up" | "steps" | "tokens" | "seconds" | "error"`.
- Tool names and argument schemas: exactly the table in the spec (`search`, `lookup_name`, `how_cited`, `by_authors`, `expand`, `co_cited`, `read`, `web_search`, `answer`, `give_up`). One action per step: `{"thought": str, "tool": str, "args": {...}}`.

- [ ] **Step 1: Failing tests** with a scripted fake LLM and a small real temp index (helpers as in `tests/agent/`): (a) `by_authors` then `answer` → the node is returned, `use.steps == 2`, `use.tools == ["by_authors", "answer"]`; (b) an `answer` with an unseen node id → that node is dropped, and when none is left the loop continues with an observation saying so; (c) malformed JSON and an unknown tool each consume a step and produce an "invalid action" observation; (d) the loop stops at `agent_max_steps` with `stopped == "steps"` and empty `nodes`; (e) the token budget stops it (`"tokens"`); (f) a second `web_search` returns "web search already used"; (g) a tool that raises yields an observation, not an exception; (h) a fatal LLM error propagates; (i) the first user message contains the sentence, the slot's anchor / thing / property / attaches_to, and `prior.status` with `prior.notes` and the titles of `prior.candidates`; (j) `how_cited` lists works and pages with their counts; observations show at most 8 items, each with node id, title, year, venue and first author.
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement.** Keep the message list as system + first user + alternating assistant action / user observation. Parse actions with a pydantic model per tool. Track `seen: set[str]` of node ids from observations. `read` returns title, authors, venue, year and the abstract cut to 1,200 characters. The system prompt states the tools, the budget, that answers must be nodes from observations, and to `give_up` rather than guess.
- [ ] **Step 4: Run** the full suite and ruff. **Commit** `feat(agent): ReAct slot agent with slot-level tools`.

### Task 4: Escalation wiring, verification, CLI and evaluation

**Files:**
- Modify: `src/citescout/pipeline/slot_run.py`, `src/citescout/cli.py`, `src/citescout/scan_slots.py`, `src/citescout/evaluation/slots_eval.py`, `src/citescout/evaluation/cli.py`
- Create: `src/citescout/pipeline/escalate.py`
- Test: `tests/test_escalate.py`, `tests/test_slot_run.py`, `tests/test_slots_eval.py`, `tests/test_scan_slots.py`

**Interfaces:**
- Consumes: `run_slot_agent` (Task 3), `SlotResult.route / .agent`, `SlotsConfig`.
- Produces in `escalate.py`:
  ```python
  ESCALATE_STATUSES = {"none_found", "check_needed"}
  def should_escalate(res: SlotResult, settings: Settings, use_llm: bool) -> bool
  async def escalate(res: SlotResult, sentence: str, deps: Deps, settings: Settings,
                     ctx: ProjectContext | None, guard, cite_keys) -> SlotResult
  ```
  `should_escalate` is false when `settings.slots.escalate` is off, `use_llm` is false, `res.route` is empty (not searched: none_needed, capped, not focused, slot failed) or the status is outside `ESCALATE_STATUSES`.
- `escalate` verifies the answer as the spec's step 4 says: existence check + guard for every node; lookup-type slots (attaches_to name / authors / term, or role-designated) reuse `_identity` / `_evidence` — an authors slot is `verified` when the record has every surname; search-type slots are judged with the same judge the search path uses and `property_confirmed = verdict == "supports"`. Verified / confirmed agent candidates go first, then the earlier candidates (deduplicated by `paper.key`). Status: `found` with ≥ 1 verified / confirmed agent candidate (and, for lookup-type, no `ambiguous` note left from the agent's answer); otherwise the earlier status, or `check_needed` when it was `none_found` and unverified agent candidates were added. Notes gain `"found by the search agent"` or `"the search agent found nothing better"`. `route` gains `"agent"`; `agent` is the `AgentUse`. Tokens are counted by the existing `count_tokens` in `_fill_slot`.
- Wiring: `_fill_slot` calls `escalate` after `_fill` and before `guard.apply`, inside the same `try`; a failure inside `escalate` keeps `res` and adds the note `"search agent failed: <ExceptionClass>"`.
- CLI `find`: `--escalate/--no-escalate` (default from settings, i.e. on). `scan` in slots mode: escalation off unless `--escalate` (set `settings.slots.escalate` accordingly before the engine is called).
- Evaluation: `slots-run` gains `--escalate/--no-escalate` (default on) and `--agent-mode single|pair`, both stored in `run.json`; `SpotOutcome` gains `route: list[str] = []`, `agent_steps: int = 0`, `agent_tools: list[str] = []` taken from the scored slot; old result files without these fields still load. `slots-report` adds, per run and split, a table "By route": for each distinct route (joined with ` → `) the number of spots, how many have the gold in the index, how many hit (thing@1 for designated spots, hit@5 for open), and tokens per spot.

- [ ] **Step 1: Failing tests** (`tests/test_escalate.py`, fakes for `run_slot_agent` via monkeypatch): the five Review Focus cases that apply here (2, 3), plus: `should_escalate` truth table; a `none_found` name slot + agent answer with a verified record → `found`, `route == ["lookup", "agent"]`; an unverified record → `check_needed` with the note; an agent exception → the earlier result plus the failure note; a `found` result is never escalated (the fake agent asserts it is not called); a search-type slot whose agent record the judge marks `supports` → `found`; the paper under evaluation in the answer is dropped. In `tests/test_slot_run.py`: `find_slots` with `settings.slots.escalate = False` never calls the agent. In `tests/test_scan_slots.py`: scan does not escalate by default. In `tests/test_slots_eval.py`: outcome rows carry `route`; the report prints the "By route" table; a row without `route` loads.
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite, ruff, and `uv run pytest tests/api -q` (schema unchanged). **Commit** `feat(slots): escalate unanswered slots to the search agent, with per-route evaluation`.

### Task 5: Two-agent variant (sceptical verifier)

**Files:**
- Modify: `src/citescout/agent/slot_agent.py`, `src/citescout/pipeline/escalate.py`
- Test: `tests/agent/test_slot_agent.py`, `tests/test_escalate.py`

**Interfaces:**
- Produces in `slot_agent.py`:
  ```python
  class Verdict(BaseModel):
      accept: bool
      reason: str = ""
  Verifier = Callable[[CiteSlot, str, list[Paper]], Awaitable[Verdict]]
  MAX_REJECTIONS = 2
  def make_verifier(llm: LLM) -> Verifier
  ```
  `make_verifier`'s prompt is sceptical: it sees the sentence, the slot (anchor, thing, property, attaches_to) and each answered record (title, authors, venue, year, abstract ≤ 1,200 chars) and must argue why this is NOT the reference the sentence needs, then return `{"accept": bool, "reason": str}`. A malformed reply counts as accept.
- In `run_slot_agent`: when `verifier` is given and the model answers, call it; on reject append the observation `"verifier rejected: <reason>"`, count the rejection in `AgentUse` (`rejections: int = 0`, new field), and continue while steps / tokens / seconds remain; after `MAX_REJECTIONS` rejections the next answer is taken as is.
- `escalate` passes `make_verifier(deps.judge_llm)` when `settings.slots.agent_mode == "pair"`, else `None`.

- [ ] **Step 1: Failing tests:** reject then a different answer → the second answer returned, `use.rejections == 1`; three answers with a verifier that always rejects → the third is returned; verifier tokens count toward `agent_max_tokens`; `agent_mode="single"` never builds a verifier; malformed verifier reply → accepted.
- [ ] **Step 2: Run** → fail. **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite and ruff. **Commit** `feat(agent): optional sceptical verifier for the slot agent (pair mode)`.

### Task 6: Real index, tuning and measurement (controller, not a subagent)

- [ ] Build the author table on the real index: `uv run citescout index authors`; spot-check `by_authors` for "Ongaro, Ousterhout", "Owusu", "Castro, Liskov".
- [ ] Development spots (`--split dev`): `open_query` sentence / both on the open spots; escalation on / off on all; read the misses; tune prompts and rules on development spots only.
- [ ] Held-out: re-run the 235 pilot spots (`data/eval/slots/run-pilot-slots` spots), cold, with the tuned defaults; compare with the pilot and the old engine on the common spots.
- [ ] Single against pair on the spots that were escalated (about 60).
- [ ] Stop and report if the projected total exceeds $3.
- [ ] Write `docs/superpowers/decisions/2026-12-14-routing-results.md` (numbers per route, rulings, limits) and commit.
