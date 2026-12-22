# Using CiteScout from VS Code, Overleaf and Claude Code

CiteScout has one engine and three front-ends. VS Code and Overleaf talk to a local HTTP server
(`citescout serve`); Claude Code, Cursor and Copilot talk to the MCP server (`citescout mcp`).

| | VS Code | Overleaf (Chrome) | MCP (Claude Code etc.) |
|---|---|---|---|
| Find citations for a sentence | yes, review panel | yes, floating button / context menu, panel | `find_citations` |
| Insert `\cite{key}` | yes, one undoable edit | yes, at the cursor (clipboard if the editor refuses) | the agent edits your files |
| Add BibTeX | appended to your `.bib` | appended to your `.bib` (clipboard if it cannot be) | returned in the tool result |
| Scan a whole project | Problems panel, quick fix | list of `file.tex:line` issues | `scan_latex` |
| Verify one reference / search papers | no | no | `verify_reference`, `search_papers` |
| Feedback (insert/reject) | yes | yes | no |

## 1. Install and start the server

CiteScout is not on PyPI: install it from this checkout, with the `serve` extra (starlette, uvicorn).

```bash
cd /path/to/citescout                 # the repository checkout
uv tool install '.[serve]'            # or '.[serve,mcp]' for Claude Code too
# or, in a virtualenv: pip install -e '.[serve]'
citescout serve                       # http://127.0.0.1:47321, loopback only
citescout serve --port 47400          # another port
citescout serve --show-token          # print the API token and exit
```

The engine needs the same config and API keys as the CLI (see the README). The keys are read from
**environment variables only** (`DEEPSEEK_API_KEY`, `DASHSCOPE_API_KEY`, optionally `S2_API_KEY`) of the
process that runs `citescout serve`; there is no secrets file. The config file is looked up as for the
CLI (`--config PATH`, `env/config.toml` in the directory the server starts in, then
`~/.config/citescout/config.toml`). The token is created on first use in
`~/.config/citescout/serve_token` (mode 0600); only `--show-token` prints it.

**Shared machines (a lab server, VS Code Remote-SSH):** the port is per machine, not per user. Pick a
port of your own (`citescout serve --port 47xyz`) and set the same port in the extension
(`citescout.serverUrl` in VS Code, the server URL on the Overleaf options page). The extensions check
that the server on that port is yours before sending anything: they send a random nonce to
`GET /v1/health?nonce=...` and the server must answer with `HMAC-SHA256(token, "citescout-health-v1:<port>:<nonce>")`.
A process that does not know your token cannot answer; you then get "the process on ... is not your
CiteScout server" and neither the token nor your paper is sent to it. (The same message appears when
the token saved in the extension is out of date.) The check is repeated before every operation (find,
scan, upload, feedback, cancel) unless the last one is at most 5 seconds old, also while a job is polled,
so a panel or dialog left open for a long time does not send the token to whatever took the port since.

The server URL must be `http://127.0.0.1:<port>` in both extensions; other URLs are refused. In
particular `localhost` is not accepted: it can resolve to `::1`, where another user could listen
(the server itself listens on 127.0.0.1 only) and pass the check by relaying it to your server.

**Cost limits:** the server runs at most 2 find jobs and 1 scan at a time and lets at most 8 finds and
2 scans wait; more are refused with "server is busy" (HTTP 429). A client that stops waiting (Cancel,
timeout, lost connection) cancels its job on the server. The cost shown before a scan ("about $X") is
an estimate from per-claim and per-check prices; it leaves out claim detection and real token use
varies, so it is not an upper bound.

## 2. VS Code

1. Build the package: `cd extensions && npm install && cd vscode && npm run package` (builds
   `dist/` first, then gives `citescout.vsix`).
2. VS Code: Extensions, "..." menu, "Install from VSIX...", pick the file, reload. With Remote-SSH,
   install it on the remote side: the extension and the server run where the files are.
3. The extension reads the token file by itself; or run "CiteScout: Set token" and paste the token.
4. Open a LaTeX project. "CiteScout: Find citations" on a sentence; "CiteScout: Scan document" for the
   whole project. With `citescout.autoStart` (default on) the extension starts the server for you.

Autostart runs `citescout.serveCommand` (default `citescout serve`, plus `--port` from
`citescout.serverUrl`) directly, without a shell, with the environment VS Code itself has. So:

- `citescout` must be on VS Code's `PATH`. If it is not (for example a uv tool dir or a virtualenv that only
  your terminal knows), set `citescout.serveCommand` to the full path, e.g.
  `/home/me/.local/bin/citescout serve` (no `~`: there is no shell to expand it).
- The API keys must be in VS Code's environment: export them in a file your login shell reads (on
  Remote-SSH, the remote `~/.profile` or similar) and restart VS Code (on Remote-SSH: "Kill VS Code
  Server on Host"); or point `citescout.serveCommand` at a small script of your own (mode 0700) that
  exports the keys and runs `exec citescout serve "$@"`; or start `citescout serve` yourself in a
  terminal that has them.
- The auto-started server writes its output to `~/.local/share/citescout/serve.log` (or
  `$XDG_DATA_HOME/citescout/serve.log`, mode 0600). If you get "server not reachable", look there first
  (a missing key or a port in use shows up there).

Settings: `citescout.serverUrl` (`http://127.0.0.1:<port>` only), `citescout.serveCommand`, `citescout.autoStart`,
`citescout.maxClaims` (20), `citescout.maxAudit` (50). More in `extensions/vscode/README.md`.

## 3. Overleaf (Chrome / Chromium)

1. Build: `cd extensions && npm install && cd overleaf && node build.mjs` (writes `extensions/overleaf/dist/`).
2. `chrome://extensions`, Developer mode, "Load unpacked", choose `extensions/overleaf/dist`.
3. Open the extension's Options page (the gear in the panel header, or the toolbar icon on a tab that is not an Overleaf project), paste the token from
   `citescout serve --show-token` (server URL stays `http://127.0.0.1:47321`), Save; the page checks the
   connection ("Test connection" does it again).
   On every project page a round CiteScout launcher sits at the bottom-right corner (drag it vertically to move
   it). Clicking it, or the toolbar icon, opens the panel; with no result yet the panel says what to do and offers
   "Scan <file>" straight away. The header has Options (gear), Minimise and Close: minimise hides the panel and
   keeps everything (results, inserted markers, the `.bib` choice, a running job; a dot on the launcher says a job
   finished meanwhile); Close discards the content (and the saved copy) and cancels a running job. Escape in the panel minimises.
   The extension only runs on editor pages (`/project/<id>`), not on the project list. A result survives a page
   reload: it is kept per project in the browser's session storage (gone when the browser closes, ignored after
   12 hours, never the token or server URL); after a reload the panel stays closed, the launcher shows its dot,
   and opening the panel shows the result with its inserted / rejected markers.
4. In an Overleaf project, select text in the editor: a CiteScout button (an open-book icon, with a "Find citations" tooltip) appears
   in Overleaf's own selection menu next to "Add comment" (or right-click, "CiteScout: find citations").
   Only when Overleaf shows no such menu does a small "CiteScout" pill appear under the selection.
   The panel lists the slots as one collapsible card each (number, the slot's text, status, count; the first card with candidates starts open; slots that need no citation are one line at the end; a multi-sentence selection is shown once, collapsed, above the cards), with the candidates inside. **Insert** does two things in one action: it puts `~\cite{key}` inside the
   sentence where the citation belongs (the end of the slot's span, or before the final punctuation; an
   existing `\cite{...}` there gets the key merged in), using the same placement rules as the VS Code
   extension, and it appends the BibTeX entry to your project's `.bib` file (unless the candidate is
   already in this paper's bibliography or was added earlier). Find sends the open file's path with the
   request, so "already in your bibliography" means the `.bib` files named by the main file of the paper
   that file belongs to, not the other papers' `.bib` files of a multi-paper project. To do that it opens the `.bib` file in the editor,
   adds the entry at the end, and opens your `.tex` file again; the panel shows "Adding to refs.bib…" meanwhile.
   Which `.bib`: the only one under the open file's top-level folder (a root file: the root's); when that folder
   has none, the project's only visible `.bib`; else the panel shows an "Add BibTeX entries to:" selector (paths
   when names repeat or a `.bib` is in a folder; only the open file's folder's files when it has any) as soon as results appear, nothing is preselected, and Insert stays
   disabled until you pick one (the pick is remembered per project and top-level folder). Only rows the file
   tree shows are found: expand a collapsed folder to make its `.bib` visible.
   If the `.bib` cannot be opened or edited, the BibTeX is copied to the clipboard and the cite stays.
   Web-page suggestions have the same Insert. The BibTeX button copies the entry to the clipboard;
   Insert goes to the file and sentence the result belongs to by itself: if another file is open it opens
   the result's file by its file-tree row, and if the sentence is scrolled out of view it scrolls the editor
   (to the remembered position, then a sweep of the file) until the sentence is rendered; afterwards the editor
   is back on that file at the cite. If the file's row is missing or the sentence is never found nothing is
   inserted and the cite is copied.
   Insert never types while Overleaf's Visual editor is on (it asks you to switch to Code). A result made
   while Visual was on remembers that (also after a reload) and is placed by its words, like a scan card:
   exactly one whole-sentence match, the cite at its end before the final punctuation, merged into a
   cite there. Every Insert that has a BibTeX ends with one message: added, already in the file, "Choose
   a .bib file to add the entry; the BibTeX is in your clipboard." (the selector flashes), or a could-not
   message.
   "Scan <file>.tex" scans the `.tex` file that is open (the request's `only` field, the file's path in the
   project, e.g. `ATC26/sections/01_introduction.tex`; the rest of the project and its `.bib` files are still
   read as context) and lists issues after you confirm the estimated cost in a card in the panel. If the
   server answers that the name matches several files, the panel asks which one is open and scans again.
   Find and Scan run as server jobs that the page polls once a second, with a progress line and a
   Cancel button; Cancel, closing the panel or leaving the page cancels the job on the server.

The server must be started by hand (`citescout serve`); a browser extension cannot launch it.
Not published to any store; the unpacked build is the supported install. See
`extensions/overleaf/TESTING.md` for the manual check list.

## 4. Claude Code, Cursor, Copilot (MCP)

`citescout mcp` is a stdio MCP server (options: `--config PATH`). It does not need `citescout serve`.

```bash
uv tool install '.[mcp]'              # from the checkout (or: pip install -e '.[mcp]')
claude mcp add citescout --env DEEPSEEK_API_KEY=sk-... --env DASHSCOPE_API_KEY=sk-... -- citescout mcp
claude mcp list                       # citescout should show as connected
```

Or a project-level `.mcp.json`:

```json
{
  "mcpServers": {
    "citescout": {
      "command": "citescout",
      "args": ["mcp"],
      "env": { "DEEPSEEK_API_KEY": "sk-...", "DASHSCOPE_API_KEY": "sk-..." }
    }
  }
}
```

Then ask Claude Code, for example, "find citations for this paragraph" or "scan paper/main.tex".
The tools are `find_citations`, `verify_reference`, `search_papers` and `scan_latex`.
`find_citations` and `scan_latex` take an optional `mode` (`slots`, `pipeline`, `agent`); omitted, it is
`slots` when the server has a local index, else `pipeline`. See the README for
Cursor and VS Code Copilot snippets and the tool details. If `citescout` is not on the PATH of the
app, use the full path to it (for a uv checkout: `"command": "uv", "args": ["run", "citescout", "mcp"]`
with `--directory` pointing at the repo).

## Engine modes

The default mode everywhere (CLI `find` and `scan`, HTTP, MCP, VS Code `citescout.mode`, the Overleaf
options page) is `slots`: one answer per citation spot. `pipeline` (fixed local pipeline), `agent`
(Crawler) and, for `citescout find` only, `web` stay selectable and behave as before. When no mode is
chosen and there is no local index, `find` warns on stderr and uses web search, `scan` uses `pipeline`,
and HTTP/MCP resolve to `pipeline`. Choosing `slots` explicitly without an index is an error
(`no_index`, HTTP 503). The two extensions have a mode setting with `auto` (default), `slots`, `pipeline` and `agent`:
`auto` omits the mode from the request, so the server resolves it (`slots` when it has an index, else
`pipeline`); an invalid stored value means `auto`. Pick `slots` explicitly to get the `no_index` error
when the index is missing.

## 5. Privacy

- Everything runs on your machine. The server binds to `127.0.0.1` only, with no CORS headers; requests
  from web pages (any `Origin` that is not an extension or VS Code) and with a foreign `Host` are refused.
- Every call except `GET /v1/health` needs the bearer token. It is stored in
  `~/.config/citescout/serve_token` (0600), in VS Code SecretStorage if you set it there, and in the Chrome
  extension's `chrome.storage.local` (never `sync`, so it is not copied to your Google account). It is
  never logged; treat it like a password.
- No telemetry. Feedback (insert/reject) is appended to `~/.local/share/citescout/feedback.jsonl` on your machine.
- What leaves the machine: only what the engine already sends: search queries and candidate abstracts
  to the LLM endpoint you configured (DeepSeek by default), embedding requests (DashScope unless local),
  and lookups at OpenAlex, Crossref, arXiv and DBLP. For Overleaf, additionally the extension downloads
  your project zip from `www.overleaf.com` with your logged-in session (cookies are used for that request
  only). The zip goes to your local server, is held in memory for an hour, and only `.tex .bib .bbl .cls .sty`
  files are kept.
