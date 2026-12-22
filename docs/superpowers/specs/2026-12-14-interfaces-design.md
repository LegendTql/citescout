# CiteScout interfaces: one core, three front-ends (MCP, VS Code, Overleaf)

Date: 2026-12-14 · Status: approved in conversation (approach + scope), written up for planning
Branch: `data-index` (kept as-is; no merge/push without the user's OK)

## Intent

CiteScout must be usable where people actually write: alone in VS Code (+ LaTeX Workshop),
with collaborators in Overleaf, and through coding agents (Claude Code / Cursor / Copilot via MCP).
The user asked that the three stay **synchronized**: a feature added to the engine appears in all
three without re-implementing it. So the front-ends are thin; all logic lives in the Python core.

This work runs **in parallel with the matching redesign** (citation-slot / "anchor" matching from
the citation study, `docs/research/2026-12-14-citation-logic-study.md`, in progress). To avoid
rework, the result format is designed per **citation slot** now; until the redesign lands, the
engine fills exactly one slot per sentence (the whole sentence).

## Goals

1. One versioned result format (`schema_version: "1"`) for find / scan / verify / search / feedback,
   defined once (Pydantic) and exported as JSON Schema; TypeScript types generated from it.
2. `citescout serve`: a local HTTP API over the same functions the CLI and MCP use.
3. MCP tools and `citescout find --json` / `scan --json` return the same format.
4. VS Code extension: find for selection → review panel → insert `\cite` + BibTeX (one undo);
   scan → Problems panel at `file:line`; accept/reject recorded.
5. Overleaf Chrome extension (MV3): find for selection → panel → insert `\cite` at the cursor;
   BibTeX copied (or inserted into an open `.bib`); scan the whole project; accept/reject recorded.
6. One feedback store for all front-ends.
7. Contract tests: the same fixture through CLI-json, HTTP and MCP gives identical JSON
   (except `request_id`/timings).

## Non-goals

- The slot-splitting / judging logic itself (matching redesign, separate plan).
- Remote or multi-user server; any server we host. Everything runs on the user's machine.
- Publishing to the VS Code Marketplace / Chrome Web Store (packaged `.vsix` and unpacked
  extension only, until the user decides).
- Word / Google Docs add-ins; Firefox (MV3 code kept portable, not tested).

## Anti-goals (failure even if it "works")

- Any search/judging/ranking logic duplicated in TypeScript.
- A web page (or a DNS-rebinding attacker) able to call the local API.
- Editing the user's files without one undoable step, or writing BibTeX the LLM produced
  (BibTeX always comes from the verified record, as today).
- Keys or the serve token in logs, URLs, argv or extension storage synced to the cloud.

## Approaches considered

| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | **One local HTTP service + thin clients**; MCP and CLI call the same core functions | One process keeps index/models warm (fast repeat calls), job progress for long scans, works for both VS Code and the browser | **Chosen** |
| B | Each extension spawns the CLI per request | No server, but reloads index + models every call (~10 s+), no progress, impossible from a browser extension | Rejected |
| C | Language Server (LSP) for VS Code | Native diagnostics/code actions in VS Code, but useless for Overleaf; a second protocol to keep in sync | Rejected (VS Code diagnostics are done by the extension from the same API) |

## Design

### 1. Result format v1 (`src/citescout/api/schema.py`)

- `SlotKind`: `entity | technique | claim | topic | term | fact` (from the citation study).
  Until the redesign: engine ClaimKind maps `topic→topic`, `method→technique`, `fact→fact`.
- `Evidence {quote, where: title|abstract|fulltext, url}`.
- `Candidate {key, cite_key, title, authors, year, venue, ccf_tier, tier (ccf|workshop|preprint|external),
  doi, arxiv_id, url, verdict: strong|weak, evidence, score, bibtex, existing_bib_key}`.
  `strong` = engine `supports`, `weak` = `partial`. `existing_bib_key` = the user's key for the
  same paper when their .bib already has it (reuse it instead of adding a duplicate).
- `Slot {id, anchor_text, span: [start, end] (char offsets in sentence), kind, need_min, need_max,
  status: found | none_found | needs_full_text | needs_non_paper_source, candidates}`.
  Until the redesign: one slot, anchor = whole sentence, span = [0, len], status found/none_found.
- `FindResult {schema_version, request_id, sentence, slots, cite_command, cost {tokens, seconds},
  degraded: [str]}`.
- `ScanIssue {file, line, section, sentence, kind: missing_citation | cite_not_found |
  cite_metadata_mismatch | cite_unsupported | cite_unverified | cite_not_a_paper | cite_ok,
  cite_key, details: [str], slots}`; `ScanResult {schema_version, request_id, issues, summary
  (counts per kind), notes, cost}`. Built from today's `ScanReport` (no engine change).
- `VerifyResult` (one reference: status, mismatches, matched Candidate), `SearchResult`.
- `Feedback {request_id, slot_id, candidate_key, action: accept|reject|insert, reason, client:
  vscode|overleaf|mcp|cli, ts}`.
- `citescout schema` prints the JSON Schema of all of the above (one document, `$defs`).

### 2. Local HTTP API: `citescout serve`

- Starlette + uvicorn (already pulled in by the `mcp` extra; declared in a new `serve` extra).
  Binds **127.0.0.1** only, default port **47321** (`--port`). Deps built once at startup (as MCP).
- **Auth:** token file `~/.config/citescout/serve_token` (created on first run, mode 0600,
  `secrets.token_urlsafe(32)`); `citescout serve --show-token` prints it. Every endpoint except
  `GET /v1/health` requires `Authorization: Bearer <token>`.
- **Browser hardening:** no CORS headers at all; requests with an `Origin` header that is not
  `chrome-extension://…`/`moz-extension://…`/`vscode-…` → 403; `Host` must be
  `127.0.0.1:<port>` or `localhost:<port>` (DNS rebinding) → else 403.
- Endpoints:
  - `GET /v1/health` → `{ok, version, schema_version, index_ready}`
  - `POST /v1/find` `{sentence, context_before?, context_after?, tex_path?, k?=5, mode?=pipeline|agent}`
    → 202 `{job_id}`. `tex_path` (VS Code) lets the server read the project's .bib files to fill
    `existing_bib_key`.
  - `POST /v1/scan` JSON `{path, main?}` (local file/dir, VS Code) **or** `application/zip`
    body + `?main=` (Overleaf project zip) → 202 `{job_id}`. Zip read in memory only, never
    extracted to disk; only `.tex/.bib/.bbl/.cls/.sty` kept; ≤ 50 MB; path traversal names dropped.
  - `GET /v1/jobs/{id}` → `{status: queued|running|done|failed|cancelled, progress {stage, done,
    total}, result?, error?}`; `DELETE /v1/jobs/{id}` cancels.
  - `POST /v1/verify` (sync) `{bibtex}` or `{title, authors?, year?, venue?, doi?}`.
  - `POST /v1/search` (sync) `{query, k?=10}`.
  - `POST /v1/feedback` → appends to the feedback store.
- Jobs: in-memory, at most 2 find jobs + 1 scan job running, others queued; finished jobs kept
  1 hour. Errors are returned as `{error: {code, message}}` with no secrets.

### 3. Feedback store

`$XDG_DATA_HOME/citescout/feedback.jsonl` (default `~/.local/share/citescout/feedback.jsonl`),
one `Feedback` per line, written by the server (both extensions) and by `citescout feedback`.
Used later for preferences and regression tests (roadmap phase C); this plan only records.

### 4. MCP and CLI

- MCP tools keep their names (`find_citations`, `verify_reference`, `search_papers`, `scan_latex`)
  and return the v1 models. Errors stay `{error: ...}`.
- `citescout find --json` / `citescout scan --json` print the v1 JSON.
- **Contract test:** one fixture with a stub engine → CLI-json, HTTP and MCP outputs equal after
  dropping `request_id`, `cost.seconds`.

### 5. Shared TypeScript (`extensions/shared/`)

- `citescout-api.d.ts` generated from `citescout schema` by `json-schema-to-typescript`
  (`npm run gen`); a test fails if the committed file is stale.
- `client.ts`: fetch wrapper (base URL, token header, timeouts), `startJob` + `pollJob` (1 s,
  progress callback, cancel), typed errors (`ServerDown`, `Unauthorized`, `JobFailed`).
- Both extensions bundle it with esbuild (Node 18 available; no new global tools).

### 6. VS Code extension (`extensions/vscode/`)

- Activation on `latex` files. Settings: `citescout.serverUrl` (default
  `http://127.0.0.1:47321`), `citescout.serveCommand` (default `citescout serve`),
  `citescout.autoStart` (default true: start the server if health fails). Token read from the
  token file; override via SecretStorage (`CiteScout: Set token`).
- `CiteScout: Find citations` (selection, or the sentence around the cursor) → webview panel:
  per slot (anchor highlighted), candidates with title, venue/year/tier, strong/weak badge,
  evidence quote + link; buttons **Insert** / **Reject**. Insert = one `WorkspaceEdit`: add
  `\cite{key}` at the end of the selection (merged into an adjacent `\cite{…}` if present) and
  append the BibTeX to the project's .bib (from `\bibliography`/`\addbibresource`; ask if
  several; skip when `existing_bib_key`). Records `insert`/`reject` feedback.
- `CiteScout: Scan document` → `vscode.Diagnostic`s at `file:line` (missing citation =
  Information, not found / mismatch / unsupported = Warning, unverified / not-a-paper = Hint);
  a code action on a missing-citation diagnostic opens the panel for that sentence.
- Packaged with `@vscode/vsce` into a `.vsix`. Unit tests (vitest) for the pure modules:
  sentence-at-cursor, cite insertion/merge, bib file resolution and append, scan→diagnostics
  mapping, client polling against a fake server. Electron integration tests are out (no display);
  a manual smoke checklist ships in `extensions/vscode/TESTING.md`.

### 7. Overleaf extension (`extensions/overleaf/`, Chrome MV3)

- `host_permissions`: `http://127.0.0.1/*`, `https://www.overleaf.com/*`; content script on
  `https://www.overleaf.com/project/*`; **all API calls from the background service worker**
  (content script ↔ worker via `runtime.sendMessage`). Options page: server URL + token.
- Find: context-menu item and a small floating button on text selection in the editor → panel
  (shadow DOM, does not touch Overleaf's styles) with the same slot/candidate view. Insert puts
  `\cite{key}` at the saved cursor with `document.execCommand('insertText')` on the CodeMirror 6
  editor (falls back to clipboard + toast if the editor rejects it). BibTeX: copied to clipboard;
  if the active file is a `.bib`, an "Insert at end" button appends it the same way.
- Scan: the worker downloads `https://www.overleaf.com/project/<id>/download/zip` with the user's
  session cookie and posts it to `/v1/scan`; the panel lists issues as `file.tex:line` with the
  sentence. (Jumping to a line in Overleaf is not reliably scriptable; out of scope.)
- Unit tests (vitest + jsdom): selection extraction from a CodeMirror-6 DOM fixture, message
  protocol, panel rendering, zip→request. Manual smoke checklist in `extensions/overleaf/TESTING.md`
  (real Overleaf needs the user's login).

## Constraints

- Python ≥ the repo's current floor; no new Python runtime deps beyond starlette/uvicorn (already
  installed via `mcp`). Node 18 / npm 9 as installed; TS deps are dev-only and pinned.
- Never print or log keys or the serve token (only `--show-token` prints the token).
- Loopback only. No telemetry. Nothing leaves the machine except what the engine already sends
  (DeepSeek, OpenAlex, …) and the Overleaf zip download from overleaf.com.
- Existing CLI/MCP behaviour for current users stays (only the JSON shape changes, versioned).

## Left to the builder

File layout inside `src/citescout/api/`, the exact webview/panel markup and styling, the job
store implementation, error-message wording, and test fixture contents.

## Calls I made (for the user to check)

- Port 47321, token file + bearer auth, no CORS, Origin/Host checks.
- Jobs (start + poll) for find/scan instead of one long request.
- Overleaf scan via the project's "download zip" with the user's session.
- BibTeX in Overleaf goes to the clipboard unless a `.bib` tab is open.
- No store publishing; `.vsix` and unpacked extension only.

## Builder-check resolutions (my calls; they amend the sections above)

1. **Claims → slots.** `/v1/find` (and MCP `find_citations`) run today's `find_citations(text)`;
   each returned `ClaimResult` becomes **one slot** (anchor = the claim text located in the input,
   span by exact/whitespace-insensitive search, whole input if not found). Always one `FindResult`
   per request; `sentence` = the input text (a passage is allowed). Zero claims → zero slots.
   The redesign later replaces claims with real citation slots behind the same format.
2. **Field sources (no engine change):** `evidence.quote` = `Recommendation.evidence`,
   `evidence.where` = `depth`; `url` = `https://doi.org/<doi>`, else `https://arxiv.org/abs/<id>`,
   else the DBLP record URL, else null. `score` = `ScoreBreakdown.total`. `key` = `Paper.key`.
   `tier`: `venue_kind` preprint→`preprint`, workshop→`workshop`, `source` web/external with no
   CCF tier→`external`, otherwise `ccf`; `ccf_tier` from the existing CCF lookup (may be null).
   `need_min = 1`, `need_max = k` until the redesign. Only `supports`/`partial`
   recommendations exist today, so verdict is always strong/weak.
3. **Spend limits.** `/v1/scan` accepts `max_claims` (default 20) and `max_audit` (default 50),
   the CLI defaults; `PaidClaimsCapError` → job `failed` with code `over_cap`. Both extensions show
   a confirm dialog before a scan with the caps and an upper-bound cost estimate
   (`max_claims × per-claim estimate`, the estimate returned by `GET /v1/health`).
4. **Projects.** New `POST /v1/projects` takes a zip (`application/zip`) or JSON
   `{files: {path: text}, main?}` and returns `{project_id, main, bib_files}`; projects kept in
   memory for 1 hour. `/v1/find` and `/v1/scan` take an optional `project_id` (find uses its .bib
   for `existing_bib_key`; scan scans it). Overleaf uploads the project zip once per panel open;
   VS Code uploads the workspace's `.tex/.bib/.bbl` **text, taking unsaved editor buffers**, so
   dirty files and Remote/WSL workspaces work. `tex_path`/`path` request fields are dropped.
5. **Scan → issues.** One issue per problem cite (`not_found`, `unresolved_key`→`cite_not_found`
   with detail "key not in .bib", `metadata_mismatch`, `unverified`, `not_a_paper`,
   `support == "no"`→`cite_unsupported`) and one `missing_citation` issue per sentence with
   `needs_citation`, its slots built from `suggestions` as in (1). Cites that are fine are only
   counted in `summary.cite_ok`, not listed. Several issues may share a sentence.
6. **Compatibility.** Hard switch to v1 for MCP tool results, `find --json`, `scan --json` and
   `scan --out x.json` (Markdown output unchanged). No compatibility flag: the only users today
   are us; `schema_version` makes later changes explicit.
7. **CLI.** `citescout serve [--port] [--show-token]` uses the same settings/secrets loading as
   `mcp`; `--show-token` creates/prints the token without starting the server; a busy port is a
   clear error (one instance per port). `citescout feedback --request-id --slot --candidate
   --action [--reason]` appends one record. `citescout schema` prints the JSON Schema.
8. **Coordination with the matching redesign.** All adapters live in `src/citescout/api/`
   over today's public functions; the engine is not edited by this plan. The redesign updates
   `api/adapters.py` when it changes the engine. Same branch `data-index`; tasks run in order.
