# Routing and escalation for citation spots: design (2026-12-14)

Approved by the user on 2026-12-14: "route by slot type, escalate by outcome".
Builds on `docs/superpowers/specs/2026-12-14-slot-matching-design.md`.
Evidence: `docs/superpowers/decisions/2026-12-14-slot-matching-results.md`.

## Why

On held-out spots the slot engine is right twice as often as the old engine where the
citation belongs to a named thing (0.43 against 0.21, a quarter of the tokens), but worse
on open spots (top 5: 0.24 against 0.41). Named spots still end in "nothing found" or
"check needed" about half the time, and the failures are multi-step lookups ("Owusu et
al.", a system whose paper title does not contain its name). Cheap paths should answer
the easy spots; a tool-using agent should work only on what they leave.

## Goals

- Easy spots stay cheap: no agent call when the first route gives a verified answer.
- Open spots do at least as well as the old engine (top 5 ≥ 0.41 on the same spots).
- Hard spots get a second, multi-step attempt with a hard budget.
- Every answer is still verified in code before it is called "found".
- Measured: per route, how many spots it answered, how many correctly, at what cost.

## Non-goals

- Full-text reading. `needs_full_text` spots are not escalated in this round.
- A planner with several searcher agents. A two-agent variant is measured, not shipped
  as the default.
- Any change to the HTTP / MCP schema or to the extensions.

## Anti-goals

- The agent inventing a reference: it may only answer with records it saw in a tool result.
- An unverified agent answer shown as "found".
- Cost without a cap: the agent has a step, token and time limit per spot.

## Approaches considered

1. **Route by slot type, escalate by outcome (chosen).** Slot analysis already gives the
   type; difficulty is known only after trying, so the outcome decides escalation.
2. **A model predicts difficulty up front and picks the route.** One more call per spot,
   and the pilot shows no cheap signal of difficulty before the lookup.
3. **Multi-agent (planner, searchers, verifier) for every spot.** Several times the
   tokens; our spots are narrow questions. Kept as a measured variant on hard spots only
   (searcher plus a sceptical verifier).

## The routes

| Step | Runs when | What it does |
|---|---|---|
| 0. context | always first | reuse an entry of the draft; "only the author can supply this" (unchanged) |
| 1. lookup | attaches to a name, authors or a term; or role use / baseline / compare with a name | resolve the name to its work (unchanged), plus a new author-surname index for "X et al." |
| 2. search | attaches to a class, claim, fact or described work; and a term whose lookup found nothing | the old engine's search, queried with the sentence, top 5 kept, confirmed first |
| 3. agent | steps 1–2 ended in `none_found` or `check_needed` | a ReAct loop on this one spot |
| 4. verify | every agent answer | the same code checks as steps 1–2 |

### Step 2: open search (fix)

`find_open` today searches with `slot.property` and keeps `need_max` (about 3) results.
New: the query text is chosen by `settings.slots.open_query` — `"sentence"` (default),
`"property"`, or `"both"` (`"<sentence>\nNeeds support: <property>"`); it keeps
`max(settings.slots.open_k, slot.need_max)` candidates with `open_k = 5`. The default of
`open_query` is confirmed on the development spots.

### Step 3: the agent

A ReAct loop: each step the model returns one JSON object
`{"thought": str, "tool": str, "args": {...}}`, the tool runs, its observation is
appended, and the loop ends on `answer`, `give_up` or the budget.

Tools (all bounded by the cutoff date and the exclusions of the call):

| Tool | Arguments | Returns |
|---|---|---|
| `search` | `query`, `k` ≤ 10 | hybrid index search |
| `lookup_name` | `name` | records whose title names it |
| `how_cited` | `name` | what earlier papers cited right after this name (works and pages) |
| `by_authors` | `surnames` (1–4), `year_from`, `year_to` optional | works by all these authors |
| `expand` | `node`, `direction` refs or cited_by | citation-graph neighbours |
| `co_cited` | `nodes` (1–5) | works cited together with them |
| `read` | `node` | title, authors, venue, year, abstract |
| `web_search` | `query` | scholarly web search; at most one call per spot |
| `answer` | `nodes` (1–5), `why` | ends the loop |
| `give_up` | `why` | ends the loop |

Budget per spot (`settings.slots`): `agent_max_steps = 6`, `agent_max_tokens = 15_000`,
`agent_max_seconds = 45`. The agent starts with the sentence, the slot, and what the
first route found and why it was not enough.

### Step 4: verification of an agent answer

- A node not shown in an observation of this run is dropped.
- Each record passes the existence check and the guard (cutoff, exclusions).
- Lookup-type slots: the identity check of the lookup path; an author slot is verified
  when the record has every named surname.
- Search-type slots: the relevance judge of the search path (`supports` → confirmed).
- `found` only with at least one verified / confirmed record; otherwise the result keeps
  the earlier status, with the agent's unverified records appended as candidates
  (`check_needed`). An agent failure never loses the first route's result.

### Two-agent variant (measured)

`settings.slots.agent_mode = "pair"`: after `answer`, a second model call with a sceptical
prompt ("argue that this is not the reference the sentence needs") sees the sentence, the
slot and the answered records, and returns accept or reject with a reason. A rejection is
appended as an observation and the searcher continues within the remaining budget; at
most two rejections. Default `"single"`.

## Where escalation is on

- `find` (CLI, HTTP, MCP, extensions): on. `--no-escalate` turns it off.
- `scan` (whole paper): off; `--escalate` turns it on. A paper has ~150 spots.
- Audits without a model (`use_llm=False`): never.

## What is recorded

`SlotResult.route`: the steps that ran, e.g. `["lookup", "agent"]`. `SlotResult.agent`:
steps used, tool names called, tokens. Engine and evaluation only; not in the API schema.
The evaluation reports, per route: spots, correct, tokens.

## Left to the builder

Prompt wording, observation formatting, the ranking of `by_authors` results, module
layout inside `citescout/agent/`.

## Measurement

Development spots for tuning (about $0.50), then one re-run of the 235 held-out spots of
the pilot (about $2), then single against pair on about 60 hard spots (about $0.50).
Limit: $3 in total.
