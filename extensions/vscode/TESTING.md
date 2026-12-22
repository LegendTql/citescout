# Manual smoke checklist (VS Code)

No automated extension-host tests exist; run this before a release.

1. Build and install: `npm run package` (runs `npm run build` first via `vscode:prepublish`; the script
   preloads `scripts/node18-file-shim.cjs`, needed by vsce on Node 18), then
   "Extensions: Install from VSIX..." and reload.
2. Start with the server stopped. Open a LaTeX project (with a `.bib` listed in `\bibliography`).
   For a true first run also move `~/.config/citescout/serve_token` away and clear any token saved with
   "CiteScout: Set token".
   `citescout.mode` is `auto` by default (the request omits the mode; the server uses slots when it has
   a local index, else pipeline); `slots`, `pipeline` and `agent` are honoured by Find and Scan, and an
   invalid value in settings.json behaves like `auto`.
3. **Find**: put the cursor in a sentence, run "CiteScout: Find citations". Expect: the server
   starts by itself (progress notification), then a panel with the sentence highlighted and candidates
   (no token error on the first run). `~/.local/share/citescout/serve.log` exists, mode 0600.
   With `citescout.serverUrl` set to another port (e.g. `http://127.0.0.1:47400`), autostart starts the
   server on that port.
   With the cursor on blank space at the end of the file: expect the "select the text to cite" message.
4. **Insert**: click Insert. Expect `~\cite{key}` after the sentence and the entry appended to the
   `.bib`. Press Ctrl+Z once: both the `.tex` and the `.bib` revert. With several `.bib` files a
   QuickPick asks which. A candidate with an existing key inserts that key and leaves the `.bib` alone.
5. **Reject**: click Reject; check `~/.local/share/citescout/feedback.jsonl` has `client":"vscode"` records
   for insert and reject.
6. **Unsaved buffer**: edit a `.bib` without saving, run Find; the unsaved content is used.
7. **Scan**: run "CiteScout: Scan document". Expect the confirm dialog "Scan up to 20 claims and 50
   citation checks (about $X)". After the scan the Problems panel lists issues; on a missing-citation
   Information item use the lightbulb / Quick Fix to open the panel.
8. **Server stopped** with `citescout.autoStart` off: Find shows "server not reachable ... run `citescout serve`".
9. **Wrong token**: run "CiteScout: Set token" with a wrong value, Find shows the token message;
   clearing the token (empty input) falls back to the token file.
10. **Double-click Insert**: the cite is inserted once; the button is disabled after the click. A second
    candidate/slot of the same result can still be inserted, also after typing elsewhere in the file. A second insert after the first (`...fast~\cite{a}.`) merges into `\cite{a,b}`.
    Quick Fix on a missing citation whose sentence has math/`\emph`/`~` still inserts at the right place.
11. **Multi-root workspace**: with two LaTeX folders open, Find/Scan uses only the folder of the active file.
12. **Two missing citations on one line**: each Quick Fix opens its own sentence.
13. **Bad serveCommand** (e.g. `nonexistent serve`): an error message names the command at once.
14. **Edits while a request runs** (the sentence range is tracked through edits): run Find on a sentence,
    and while it runs type a line above it, a word inside it, and a new sentence right after its period.
    Insert puts the cite before that sentence's period (not in the new sentence). Same for Scan: edit the
    file during the scan, then use the Quick Fix on a missing citation. Cases to try: an `\item` without a
    period, a sentence before `\[ ... \]`, a line before `\section`, `fast.% comment`,
    `fast~\citep[p.~3]{a}.` (merges into `{a,NEW}`).
15. **Approximate position**: delete the whole sentence and retype it slightly differently while Find runs.
    Insert still places the cite in that sentence and shows "approximate position — check the result" with
    a Show button.
16. **Not your server** (port squatting): stop your server and run `python3 -m http.server 47321
    --bind 127.0.0.1`. Find shows "the process on http://127.0.0.1:47321 is not your CiteScout server ...";
    the `http.server` log shows only `GET /v1/health?nonce=...`, no `POST`.
17. **Autostart failure**: unset `DEEPSEEK_API_KEY` for VS Code (or set `citescout.serveCommand` to
    `citescout serve --config /nonexistent`), stop the server, run Find. The "not reachable" message
    names the log file, which shows the server's error; the message comes as soon as the process exits,
    not after 60 s.
18. **Cancel**: run Scan, press Cancel on the progress notification, then run Scan again at once: it
    starts right away instead of waiting behind the first one (only one scan runs at a time), because
    the first job was cancelled on the server.
