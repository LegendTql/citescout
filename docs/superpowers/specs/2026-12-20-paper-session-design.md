# Paper session: orchestrator, workers and managed context (design, 2026-12-20)

Builds on `2026-12-20-paper-memory-design.md` (the paper memory, first in every prompt).
Chosen approach: C, orchestrator + workers, as in Claude Code's main agent + subagents.

## Why
A scan or a series of Finds on one paper is one piece of work, but today every spot
starts fresh: a worker does not know what the paper's other spots found or what the user
decided, the same claim is searched twice, decisions are lost, and nothing keeps a long
context in bounds. Finding references for a paper should work like a session in Claude
Code: a stable context, a running history, persistent memory, focused sub-tasks that
report back, and compaction when the context would overflow.

## Goals
1. **A paper session** per paper, persistent on the user's machine, holding:
   - the paper memory (profile, `.bib`, own papers; existing `PaperMemory`);
   - **events**: one compact record per finished spot (section, anchor, kind, status,
     chosen or top candidates as key + title, route), in order;
   - **decisions**: papers inserted (key, node, anchor) and rejected (anchor -> nodes);
   - **resolved names** (the existing name memory, moved in) and **answered claims**
     (normalised claim -> result), so a later spot with the same claim gets the same
     answer (route `memory`);
   - **summary**: a model-written summary of older events, made only at compaction.
2. **Orchestrator**: a scan or a Find opens the session, runs the spot workers in parallel
   (as now), each with a **snapshot** of the session, and folds each worker's compact
   result back into the session (events, names, claims). Saved after each sentence.
3. **Workers** (pipeline, lookup, agent) see, in every DeepSeek call:
   `[paper profile]` (stable prefix, cached) -> `[call instructions]` -> `[session view]`
   -> `[task]`. The session view is what concerns the spot: the summary, the recent
   events of the same section, decisions and answered claims about the same anchor.
4. **Context budget and compaction**: every call is assembled by one `ContextBuilder`
   against a token budget (setting, default 24k prompt tokens, well under DeepSeek's
   window). Over budget, it compacts in this order, never touching the instructions, the
   paper title/abstract, the task or the user's decisions:
   1. old tool outputs (agent turns) -> one line each (title + id);
   2. candidate abstracts in the task -> shortened;
   3. the `.bib` list -> the entries related to the spot (breaks the cached prefix for
      that call only);
   4. older events -> the session summary (one model call, cached until new events
      outgrow it).
   Inside a long agent conversation, older tool results are cleared first, the last
   turns kept verbatim.
5. **Decisions from the extensions**: Insert / Reject (already sent as feedback) are
   recorded in the session: inserted papers count as in the bibliography at once;
   rejected ones are not offered again for that anchor.
6. **Stable session key**: clients send a `paper` key (Overleaf: the project id in the
   URL; VS Code: the workspace folder; CLI scan: the main file's absolute path); without
   one, the key is a hash of the title and author surnames. Upload project ids stay
   per-upload.
7. **Visible**: token counts with cache hits, compactions done, events / claims reused,
   in the scan report and the evaluation; `citescout session show|clear <paper>`.

## Non-goals
- A single sequential conversation for the whole paper (approach B): too slow.
- Similarity matching of claims (only normalised-equal claims are reused, first).
- Sharing sessions between users or machines.

## Decided
- Storage: `~/.local/share/citescout/sessions/<key-hash>.json`, written atomically;
  only text the user's own draft holds plus the tool's results.
- The paper profile stays the cached prefix; the session view goes after the call's
  instructions so each call type's prefix stays cacheable.
- Session view budget: 2k tokens by default; event summary refreshed when the events
  outside the summary exceed 1.5k tokens.
- Evaluation items without a project have no session (behaviour unchanged).

## Left to the builder
Exact module split; the token estimate (characters / 3.5 is fine); the summary prompt;
how the API carries the `paper` key (a request field on find / scan / feedback).

## Measure
The whole-paper test (LLM-42 draft, every `\cite` removed, half the cited `.bib`
entries kept), three runs: no paper memory, paper memory only, full session. Report
spots detected, entries reused, missing papers found, own papers, repeated claims and
consistency, invented (0), time, DeepSeek cost, cache-hit share, compactions.
