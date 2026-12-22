# Paper session Implementation Plan

> Executed inline (native), one task at a time with tests and a commit each; one final review.

**Goal:** a paper session (memory + orchestrator + workers + managed context) as in
`docs/superpowers/specs/2026-12-20-paper-session-design.md`.

**Spec:** `docs/superpowers/specs/2026-12-20-paper-session-design.md` (+ the paper memory
design). User decisions (2026-12-20): approach C; the context budget follows the model's
maximum context (DeepSeek `deepseek-flash`: 1M tokens, output up to 384K, official pricing
page); own papers carry a one-sentence summary.

## Global Constraints
- Model name `deepseek-flash` (the legacy `deepseek-chat` is served by it); context 1M.
- Prompt budget = `max_context_tokens - reserve_output_tokens` (defaults 1_000_000 and
  32_000); compaction only when an assembled prompt would exceed it.
- Cost: cache hit $0.006, miss $0.30, output $1.20 per 1M tokens (peak, conservative).
- Evaluation items without a project behave exactly as before (no session).
- No key or user text leaves the machine except what the prompts already carry.
- Session files under the user data dir, written atomically, mode 600.

## Tasks

### Task 1: Model limits and cache-aware cost
- `LLMConfig.max_context_tokens: int = 1_000_000`, `reserve_output_tokens: int = 32_000`;
  `prompt_budget(cfg) -> int`.
- Model name `deepseek-flash` in code defaults, `env/config.example.toml`, `env/config.toml`.
- `EvalConfig`: `price_per_mtok_in_hit = 0.006`, `price_per_mtok_in = 0.30`,
  `price_per_mtok_out = 1.20`; `estimate_usd(tokens, settings, hit=0, miss=0)` uses the
  split when known.
- Tests: budget; estimate with and without a split.

### Task 2: Session store
- `citescout.session`: `Event`, `Decision`, `ClaimAnswer`, `PaperSession` (key, events,
  decisions, claims, summary, summary_upto, stats), `SessionStore` (dir; `open(key)`,
  `save(session)` atomic, `clear(key)`, `path(key)`), `session_key(paper=None, ctx=None)`
  (explicit key, else hash of title + author surnames).
- CLI `citescout session show|clear KEY_OR_MAIN_TEX`.
- Tests: round trip, atomic save, key from title/authors, clear.

### Task 3: Orchestrator
- `find_slots(..., session=None)` and the scan's `run_slots(..., session=None)`: with a
  session, (a) a `fill` checks answered claims (normalised anchor + property + kind +
  cutoff + exclusions) before a worker runs; identical claims in flight wait for the
  first (single-flight, like the name memory); (b) each finished slot becomes an `Event`
  and, if `found`, a `ClaimAnswer`; (c) the session is saved after each sentence.
- The worker's snapshot (`SessionView`: summary, events of the same section, decisions
  and answered claims about the same anchor) is a context variable for that slot's task.
- Tests: claim reused (route `memory`), single-flight (one search for two identical
  claims), events recorded, saved, a failed worker records `failed` only.

### Task 4: Context builder and compaction
- The LLM client puts the session view after the call's instructions (start of the user
  message); the paper prefix stays first in the system message.
- Before each call: estimate tokens (chars / 3.5); over the budget, compact in order:
  shorten candidate abstracts in the user message, narrow the prefix's `.bib` list to the
  entries whose titles share words with the task, drop older events from the view.
- Orchestrator: when events outside the summary exceed `view_budget` (default 1_500
  tokens), refresh the summary with one model call (`summarise_events`).
- Agent: before each turn over the budget, older tool results become one line
  (`[cleared] N results: title; title ...`), the last 2 turns kept.
- Tests: each compaction step triggers only over budget; order; nothing cut from
  instructions / title / task; agent clearing keeps the last turns.

### Task 5: Decisions and the stable key
- Request field `paper: str | None` on find / scan / feedback; the server opens the
  session by it (else by title + authors).
- Feedback `insert` / `reject` -> session decisions; retrieval drops rejected nodes for
  that anchor; inserted nodes join the bibliography channel.
- Overleaf sends the project id from the URL; VS Code the workspace folder path.
- Tests: API wiring; rejected not suggested again; inserted counted as in the .bib.

### Task 6: Own papers summarised
- `OwnPaper.summary`: the abstract's first sentence for the 10 newest; rendered in the
  prefix.

### Task 7: Measure (needs the user's OK: DeepSeek spend)
- Whole-paper test, three runs (no memory / paper memory / full session).
