# Interfaces (shared format, local API, MCP, VS Code, Overleaf): rulings and open items

Date: 2026-12-14 · Branch `data-index` · commits `9b9d4d1..ae6c18a` · plan `docs/superpowers/plans/2026-12-14-interfaces.md`

**Final state:**
- **Tests:** 1,164 Python and 142 TypeScript tests pass.
- **Builds:** `citescout.vsix` packages from a clean checkout on Node 18, and the Overleaf extension builds to `extensions/overleaf/dist/`.
- **Not yet run:** neither extension has run in a real VS Code or Chrome. Manual checklists are in `extensions/vscode/TESTING.md` and `extensions/overleaf/TESTING.md`.

## Rulings I made (in order), with the cost if wrong

| # | Ruling | Cost if wrong |
|---|---|---|
| R1 | `/v1/find` with a project uses the .bib of the main file, the guessed main file, or the first `.tex` | `existing_bib_key` is missing in odd projects |
| R2 | `FindResult.degraded` comes from the engine's existing trace field only | none (engine untouched) |
| R3 | Stay on Node 18; pin tool versions that work there | none |
| R4 | CLI `find --json` builds the result through the same adapter instead of the service function, because it keeps options the API lacks | two call paths to keep aligned (a contract test pins them) |
| R5 | An index paper without a CCF match gets tier `ccf` with a null `ccf_tier` | the UI shows a "ccf" badge without a letter |
| R6 | The scan summary also carries the skipped/unmapped counters | summary keys beyond the issue kinds |
| R7 | Each agent signs commits with its own session's attribution | none |
| R8 | VS Code multi-root: the project is the workspace folder containing the active `.tex` | `\input` across roots is unsupported |
| R9 | Insert re-locates the sentence. It was superseded by exact tracked ranges in round 4, and remains only as the fallback with an "approximate position" notice | duplicate identical sentences pick the nearest |
| R10 | Task 8 round 5 resumed the round-4 implementer instead of a fresh one | no fresh eyes on that round |
| R11 | A second small fix pass after the final re-review, for two token/paper-leak paths (identity check cached too long; `localhost` relay). It was verified by tests and my diff read, with no further review round | a small security change without independent review |
| — | Hard switch of all JSON output to format v1 (no compatibility flag) | old consumers of `find --json` / MCP results break (we are the only users today) |
| — | Server proof = HMAC(token, "citescout-health-v1:&lt;port&gt;:&lt;nonce&gt;"); the health call carries no token (fixer's deviation, accepted) | — |
| — | Scan confirm dialogs say "about $X", not an upper bound | the estimate omits claim-detection calls |
| — | API keys are read from environment variables only; the auto-started server inherits VS Code's environment | autostart fails if VS Code wasn't launched with the keys set (docs say so; log at `~/.local/share/citescout/serve.log`) |

## Open items (deferred, not blocking)

- **Parked (Task 8):** a sentence ending inside a single formatting group (`…\emph{fast.} Then more.`) is merged with the next sentence in VS Code Find. The fix needs an abbreviation guard, since `\emph{et al.} Smith` must not split.
- **Server:**
  - a job can be left running if its start request times out after the server queued it;
  - an engine `ValueError` is reported as `bad_request`;
  - bind errors other than "port in use" show a traceback;
  - a token-takeover edge case when the token file is deleted mid-start;
  - `.TEX` is still case-sensitive in a few engine paths.
- **Client and types:**
  - generated TS types are loose (`[k: string]: unknown`, `Slot.span`);
  - `handle()` swallows body-read errors.
- **VS Code:**
  - `appendBib` misses comma-less entries (`@misc{k}`);
  - a cursor in `\caption{}` or a footnote uses the outer sentence in some cases;
  - an ellipsis after the cite is handled, but other exotic punctuation is not.
- **Overleaf:**
  - the file-tree selector for "is a .bib open" is a guess (checklist step 7);
  - a 500 ms DOM poll runs while the panel is open;
  - insert placement uses `Selection.modify`, which is untested in jsdom.
- **Tests:**
  - the contract test imports helpers from sibling test modules;
  - a few weak assertions are listed in the task reviews.
