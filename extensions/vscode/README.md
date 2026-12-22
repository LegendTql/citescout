# CiteScout for VS Code

Find, verify and insert citations in LaTeX documents, backed by a local CiteScout server.

## Requirements

- The `citescout` CLI installed from the checkout with the `serve` extra
  (`uv tool install '.[serve]'`) and configured (see the main repository README).
- The server listens on `127.0.0.1:47321` only. The extension starts it with
  `citescout serve --port <port of citescout.serverUrl>` when it is not running (setting
  `citescout.autoStart`). For autostart, `citescout` must be on VS Code's `PATH` (or give the full
  path in `citescout.serveCommand`) and the API keys must be in VS Code's environment; the server's
  output goes to `~/.local/share/citescout/serve.log`. See `docs/interfaces.md`.
- On a shared machine use a port of your own (`citescout serve --port ...` and the same port in
  `citescout.serverUrl`). The extension checks that the server knows your token before it sends
  the token or any file.

## Token

The server protects its API with a bearer token. The extension uses the token saved by
**CiteScout: Set token** (kept in VS Code SecretStorage); if none is set it reads
`~/.config/citescout/serve_token`. Print the token with `citescout serve --show-token`.

## Commands

- **CiteScout: Find citations** - select a sentence (or put the cursor in it) and get a review
  panel with candidate papers, evidence, and Insert / Reject buttons. Insert adds `\cite{key}`
  and the BibTeX entry to your `.bib` file in one undoable edit.
- **CiteScout: Scan document** - checks the project for missing and doubtful citations
  and reports them in the Problems panel; a quick fix on a missing citation opens the panel.
  A confirmation shows the maximum number of paid checks and an estimated cost ("about $X") first.
- **CiteScout: Set token**.

## Settings

| Setting | Default |
|---|---|
| `citescout.serverUrl` | `http://127.0.0.1:47321` (only `http://127.0.0.1:<port>` is accepted; not `localhost`) |
| `citescout.serveCommand` | `citescout serve` |
| `citescout.autoStart` | `true` |
| `citescout.maxClaims` | `20` |
| `citescout.maxAudit` | `50` |
| `citescout.mode` | `auto` (the server chooses: slots when a local index exists, else pipeline; also `slots`, `pipeline`, `agent`; an invalid value means `auto`) |

The extension uploads the project's `.tex`, `.bib` and `.bbl` text (including unsaved editor
buffers) to the local server only. No telemetry.
