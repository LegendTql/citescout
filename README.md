# CiteScout

CiteScout is an open-source agent that finds and verifies references for LaTeX papers. Give it a passage of text and it detects the claims that need citations, searches scholarly sources (OpenAlex, Semantic Scholar, arXiv) and the citation graph, judges which papers support each claim, ranks them (recency, venue kind, CCF tier, citation counts), and returns BibTeX plus a ready-to-paste `\cite{...}`. Every reference is verified to exist (via Crossref, arXiv or OpenAlex) before it is shown, and the language model never writes bibliographic fields. Note that v0 checks whether a paper supports a claim at abstract level only; every result is labelled `verified: abstract`.

## Install

```bash
uv tool install .
# or, for development
pip install -e .
```

Python 3.11 or newer is required.

## Configuration

Environment variables:

| Variable | Required | Purpose |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | yes | LLM calls (DeepSeek by default) |
| `DASHSCOPE_API_KEY` | yes | Embeddings (Qwen via DashScope by default) |
| `OPENALEX_API_KEY` | for `index` commands | OpenAlex enrichment when building the index |
| `S2_API_KEY` | no | Semantic Scholar API key. Without it, Semantic Scholar is used for search only; citation-graph expansion then uses OpenAlex alone (the unauthenticated pool rate-limits graph calls too hard). |
| `CITESCOUT_EMAIL` | no | Contact email for the polite pools of OpenAlex and Crossref |

Configuration is one file, `env/config.toml` (git-ignored: it holds the API keys in its `[keys]` table); [`env/config.example.toml`](env/config.example.toml) is its documented example with every option (models, embedding and reranker on a GPU server or a provider API, budgets, ranking weights, preferences). `citescout config init` copies the example to `env/config.toml`; `citescout config check` shows which APIs are set and reachable without printing keys. Lookup order: `--config PATH`, then `env/config.toml`, then `~/.config/citescout/config.toml`; if none exists, built-in defaults are used. A key already set in the environment wins over the file. Unknown keys and out-of-range values (for example a zero budget or a negative weight) are rejected with exit code 2.

## Run with a local model (free)

CiteScout can run without paid keys. Serve a model with an OpenAI-compatible server (Ollama or vLLM) and, if it runs on another machine, tunnel the port:

```bash
ssh -N -L 11434:127.0.0.1:11434 user@gpu-host
```

Then point the config at it (see the commented block at the end of [`env/config.example.toml`](env/config.example.toml)); `judge_llm` takes the same values as `fast_llm`:

```toml
[fast_llm]
base_url = "http://127.0.0.1:11434/v1"
model = "citescout-qwen2.5-7b"
api_key_env = ""          # local server, no key

[embedding]
provider = "local"
model = "BAAI/bge-small-en-v1.5"
# for a remote Qwen3-Embedding server, also set a query model:
# model = "qwen3-embedding-8b"
# query_model = "qwen3-embedding-8b-query"
```

`query_model` is optional: search queries are embedded with it (Qwen3-Embedding wants an instruction prefix on queries only), while papers and the vector manifest check use `model`.

Local embeddings run on the CPU through fastembed: `pip install 'citescout[local]'`. The model (about 100 MB) downloads once into `~/.cache/citescout/models`. If the embedding API key variable is not set, CiteScout falls back to these local embeddings automatically; a missing LLM key is still an error.

LLM answers are cached in the SQLite cache keyed by endpoint, model and prompt, so repeating a run does not spend LLM calls again. Disable this with `--no-llm-cache` or `llm_cache = false`.

## Usage

`find` works on a passage: a sentence or a paragraph (up to 20 claims per run). Pass a paragraph from your paper, not the whole paper; for a whole paper use `citescout scan` (see [Scanning a whole paper](#scanning-a-whole-paper)). If a full `.tex` document is given anyway, only the text between `\begin{document}` and `\end{document}` is read, and more than 20 claims is an error (exit code 2).

```bash
citescout find "Log-structured file systems improve small-write performance."
citescout find --file related-work-paragraph.tex
cat paragraph.tex | citescout find -      # stdin also works when TEXT is omitted

citescout find --file paragraph.tex --json            # JSON instead of Markdown
citescout find --file paragraph.tex --bib refs.bib    # also write BibTeX
citescout find --file paragraph.tex --k 3 --hops 0    # references per claim (every mode), graph hops
citescout find --file paragraph.tex --before 2023-01-01
```

Markdown output is printed claim by claim as each finishes. For each claim it shows the claim text, its kind, the `\cite{...}` command, and a numbered list of references. Each reference has the title, venue, year and CCF tier (when known), the reason it fits, a quoted evidence sentence from the abstract, and `verified: abstract`. A footer line reports stage counts, LLM tokens, papers skipped for lacking an abstract, candidates dropped by the existence gate, unverified candidates, judge batches skipped after transient LLM errors, and degraded sources (a source that failed or was rate-limited; after two consecutive failed requests a host is skipped for the rest of the run).

Schematic of one claim (placeholders, not real output):

```
## <Claim text>
Kind: <topic|method|fact>

`\cite{<key1>,<key2>}`

1. **<Title>** (<Venue> <Year>, CCF-<tier>) — <reason>
   > "<evidence quote from the abstract>"
   verified: abstract

_stages: ...; tokens: <n>; no abstract: <n>; dropped by gate: <n>; unverified: <n>; skipped batches: <n>; degraded sources: <none|names>_
```

**Status:** results of the live regression runs are recorded in the commit history and the project's decision log.

Exit codes: 0 success (including input with no claims, which prints "No claims found in input."), 1 runtime error such as an invalid LLM API key or exhausted balance (use `--debug` for a traceback and debug logs), 2 usage or configuration error such as a missing API key, an invalid config file or too many claims. Transient LLM errors (timeouts, rate limits, server errors) do not abort the run: the affected judge batch is skipped and counted.

## Scanning a whole paper

`citescout scan` checks a whole paper: it audits every existing `\cite{}` against its bibliography entry and suggests references for sentences that make a claim without one.

```bash
citescout scan paper/                     # project directory: finds the main .tex
citescout scan paper/main.tex             # or name the main file
citescout scan paper/ --out report.md     # Markdown report (.json for JSON)
citescout scan paper/ --no-audit --max-claims 10
```

Flags: `--bib FILE` (a .bib to use or add), `--mode slots|pipeline|agent` (engine mode, default `slots`; without a local index the default falls back to `pipeline`, which only audits; an explicit `--mode slots` without an index is an error), `--max-claims N` (claims to search, default 20; `0` skips claim detection and suggestions), `--max-audit N` (citations whose support is checked by the model, default 50), `--no-audit` (do not check existing citations), `--suggest-cited` (also suggest for sentences that already cite something), `--out FILE` (`.md` or `.json`; default Markdown on stdout), `--config`, `--debug`. `\input`/`\include` files are inlined, so report line numbers refer to the flattened document. Suggestions need the local index; without it only the citation audit runs (by Crossref).

Each citation gets a status:

| Status | Meaning |
| --- | --- |
| `exists` | the entry was found (in the index by DOI or title, or in Crossref by title) and its year and first author agree |
| `metadata_mismatch` | found, but the year is more than one apart (neither side a preprint), the first author differs, or the entry's DOI points to a paper with a different title |
| `unverified` | only a short title matched without year/author corroboration, or the lookup failed |
| `not_found` | no record matches the entry |
| `unresolved_key` | the cite key is not in any `.bib` / `.bbl` file |

For found citations the model also judges whether the cited abstract supports the sentence: `supports`, `partial`, `no`, `no_abstract` (nothing to judge) or `skipped` (over `--max-audit`). The report lists every sentence with a citation that is not `exists`, a support verdict of `no` or `partial`, or a suggestion; sentences whose citations all exist and support it are only counted. Venue and small title differences are notes, not failures.

Cost: before any model call `scan` prints the plan with an estimate (claims × 25k tokens, 35k in agent mode, + checked citations × 1.5k + claim-detection chunks × 2k, priced with `[eval] price_per_mtok_in/out`), for example `estimated ~0.5M tokens (≈ $0.20); actual use may differ`, and a lower bound on model calls. Claim detection stops once `--max-claims` claims are found. On a paid endpoint that lower bound must fit `max_paid_claims` (default 200), otherwise `scan` exits with code 2 before spending anything; lower `--max-claims` / `--max-audit`, use `--no-audit`, or raise `max_paid_claims`.

## Local index, modes and the Crawler agent

Workflow B searches a local index of top systems-venue papers (DBLP + CCF tiers, OpenAlex abstracts and reference lists, a citation graph, keyword and vector indexes) instead of the open web. It needs the optional extras: `pip install 'citescout[index]'` (lxml, numpy, faiss) for the index commands and `pip install 'citescout[local]'` (fastembed) for local embeddings and the CPU reranker (`BAAI/bge-reranker-base`).

### Building the index

Run the steps in this order (each is resumable; `citescout index stats` shows coverage). Paths come from `[index]` in the config (default `data/index/`).

| # | Command | What it does | Needs / limits |
| --- | --- | --- | --- |
| 1 | `citescout index build DBLP_DIR` | papers table from `dblp.xml.gz` + `dblp.dtd` and the CCF lists | local files only |
| 2 | `citescout index enrich-openalex` | abstracts and reference lists | `OPENALEX_API_KEY`; OpenAlex allows 10,000 credits per day, so a full run spans several days (`--limit`, `--tiers`, `--areas` bound a run) |
| 3 | `citescout index link-openalex` | OpenAlex ids for papers without a DOI (USENIX) | `OPENALEX_API_KEY`, same daily credits |
| 4 | `citescout index enrich-usenix` | abstracts and PDFs from usenix.org | honours the site's 10 s Crawl-delay: one request per 10 s, so it is slow by design |
| 5 | `citescout index grobid` | references and abstracts from the downloaded PDFs | a GROBID server, e.g. `docker run --rm -p 8070:8070 lfoppiano/grobid:0.8.1`; `--url` if elsewhere |
| 6 | `citescout index resolve` | stored references to index papers | local |
| 7 | `citescout index external` | store works outside the index cited by at least `--min-citations` (default 3) index papers | `OPENALEX_API_KEY` |
| 8 | `citescout index graph` | citation counts and PageRank | local |
| 9 | `citescout index fts` | keyword (BM25) index | local |
| 10 | `citescout index embed` | vector index (resumable) | the `[embedding]` endpoint, e.g. Ollama `bge-m3` |
| 11 | `citescout index s2` | Semantic Scholar citation counts by title | 1 request per second; `S2_API_KEY` optional |
| 12 | `citescout index snapshot` | dated copy of the database and vectors | local |

`citescout index update DBLP_DIR` refreshes an existing index with a newer DBLP dump (build, enrich-openalex, link-openalex, resolve, external, graph, fts, embed); run `enrich-usenix`, `grobid`, `s2` and `snapshot` separately when needed. `citescout index recompute-title-keys` rewrites the title match keys after a normalisation change.

### Modes

`citescout find --mode ...` and `citescout scan --mode ...` (`scan` has no `web`). The default is `slots`. If you do not pass `--mode` and there is no local index, `find` prints `no local index: using web search; build one with `citescout index …` for slots mode` on stderr and runs `web`; `scan` falls back to `pipeline`. Asking for `--mode slots` explicitly without an index is an error. Over HTTP and MCP an omitted `mode` means `slots` when the server has an index, else `pipeline`.

- `slots` (default): one answer per citation spot (a name, term, author or described work, or an open claim), each with a status (`found`, `check_needed`, `reuse_existing`, `author_must_supply`, `none_needed`, `needs_full_text`, `needs_non_paper_source`, `none_found`). Needs the local index; `--project` reads your draft so references already in your bibliography are reused.
- `agent`: a Crawler agent chooses tools (`search_index`, graph neighbours, co-citation, `web_search`, `read_fulltext` which is a stub until Phase 3) in a loop, then the shared tail reranks, judges, verifies and ranks. A self-check round may add at most one extra Crawler round and 3 extra queries. At most 3 `web_search` calls run per claim; later ones are refused with a note and still count as steps.
- `pipeline`: the same local index in a fixed order (hybrid search, graph expansion, co-citation, rerank); no agent loop. Falls back to `web_search` when fewer than 3 candidates are found or the best rerank score is below `[agent] low_score`.
- `web`: the v1 pipeline over OpenAlex, Semantic Scholar and arXiv; no index needed. If no index is found, `find` says so and runs `web` mode (or, when the index file exists but the `index` extra is missing, says what to install).

The query embedder must be the model the index vectors were built with (recorded in the vectors' `manifest.json`). On a different model or dimension, a failed query embedding or a failed vector search, `search_index` keeps the keyword (BM25) hits and notes it; "vectors" is then listed among the degraded sources.

The corrective rule: when the best rerank score is below `low_score` (0.3) after two `search_index` calls, the Crawler must try a rewritten query or `web_search` before `stop` is accepted. Without rerank scores (reranker disabled, not installed or failing) the score counts as low, so the Crawler is asked for one rewrite; hybrid scores are rank-fusion values with no absolute scale and are not used for the threshold.

Claims are typed `topic`, `method` or `fact`; below 0.6 type confidence the `topic` and `method` strategies run together and their candidates are merged.

### Trace and budgets

`--trace report.md` writes a Markdown trace of every Crawler step and tool call, plus `report.json` next to it (`--trace report.json` writes the JSON there and the Markdown to `report.md`). Each claim gets its own budget (`[agent]` in the config): 8 steps, 200 candidates, 60 s wall time and 30,000 LLM tokens, counting the crawl rounds and the self-check together. When a budget runs out the step in progress is kept and the trace's `stop_reason` names the budget. At most 4 claims of one input run concurrently. `web_search` costs OpenAlex credits (10 per keyword search) and is a fallback only. Degraded sources in the footer and trace name what ran degraded: `index` (none available), `vectors` (missing, disabled, mismatched or failing), `web:<source>`, `reranker`, `dblp`, or a tool whose call failed. On a paid LLM endpoint, `max_paid_claims` (default 200) caps the claims of the whole run: every `find_citations` call on the same deps counts.

### Ablation switches

For evaluation, `[ablation]` turns single parts off: `use_vectors`, `use_graph`, `use_reranker`, `use_claim_types`, `use_selfcheck`, `use_closure` (citation closure for topic claims), `use_suggest` (verified LLM paper suggestions); all `true` by default (`use_suggest` since the Phase 4b re-measurement: +0.02 R@10 in the pipeline, +0.04 R@10 and +0.08 MRR in the agent, for about 2k extra tokens per claim). The presets `A6-nosuggest` and `B-agent-nosuggest` turn suggestions off; A1–A5 leave them off (see `docs/eval/README.md`).

Evaluation rules: `find_citations(..., exclude=..., exclude_keys=...)` keeps the paper under evaluation out of every result (`exclude`: index nodes such as `p:123`; `exclude_keys`: lowercase DOIs and title keys from `citescout.index.db.title_key`). With a publication cutoff (`published_before`, CLI `--before`) ranking gets no citation counts in any mode (`citations` weight 0) and, in the local modes, no in-field citation counts: both come from today's data, including citations made after the cutoff (a time-filtered count is future work). Graph expansion keeps the order the index returns and adds none of its own. The trace notes `citations disabled: evaluation cutoff` and `in_field disabled: evaluation cutoff`. The evaluation harness also measures recency from the cutoff year (see [docs/eval/README.md](docs/eval/README.md)).

Topic ranking signals: for topic claims the co-citation signal is the number of accepted papers citing the work when citation closure ran, otherwise the board's co-citation. It is max-merged with any earlier board co-citation from other `co_cited` calls, so the two counts can mix (the larger wins), and it is normalised by the maximum over the kept (verdict not "no") judged candidates. Topic defaults: in_field 0.30, co_citation 0.30, ccf_tier 0.15, citations 0.15, venue_kind 0.05, recency 0.05. `in_field` is empty and the `citations` weight is 0 under an evaluation cutoff.

#### Ablation notes

- The claim-types row (A4, `use_claim_types = false`) is not a clean ablation: the v1 judge prompt still prints the claim's own kind, and `[ranking]` (used instead of `[ranking_by_kind]`) has no in-field or co-citation weights, so it also drops the graph signals from ranking. It also turns off citation closure, the topic judging question and the topic rerank query (there is no judging kind).
- A "B without the existence gate" row is deferred to the Phase 3 evaluation harness; the gate cannot be turned off from the normal CLI.

### Example: Ollama on a GPU host

Serve `qwen2.5:14b-instruct` and `bge-m3` with Ollama on the GPU machine and tunnel the port (placeholders, use your own host):

```bash
ssh -N -L 11434:127.0.0.1:11434 <user>@<gpu-host>
```

```toml
[fast_llm]
base_url = "http://127.0.0.1:11434/v1"
model = "qwen2.5:14b-instruct"
api_key_env = ""

[judge_llm]
base_url = "http://127.0.0.1:11434/v1"
model = "qwen2.5:14b-instruct"
api_key_env = ""

[embedding]
base_url = "http://127.0.0.1:11434/v1"
model = "bge-m3"
api_key_env = ""
```

Use the same embedding model for `index embed` and for queries. Live regression cases (cache eviction, SSD garbage collection) run with `uv run pytest -m live tests/test_live.py -k "cache_eviction or ssd_gc"`; they skip when the index or the endpoint is unreachable.

## Use it in VS Code / Overleaf / Claude Code

- **VS Code**: install the `.vsix`, run `citescout serve`, then "CiteScout: Find citations" / "Scan document".
- **Overleaf**: load the unpacked Chrome extension, paste the token from `citescout serve --show-token`, select text in the editor.
- **Claude Code**: `claude mcp add citescout -- citescout mcp`.

Setup steps, what each front-end can do and the privacy notes are in [docs/interfaces.md](docs/interfaces.md).

Every command of the command line, with what it does and whether it changes your paper, is in [docs/cli.md](docs/cli.md). `citescout cite paper/sections/intro.tex` finds references and writes them in (with a backup, a report and `--undo`).

## Use from Claude Code / Cursor / VS Code

`citescout mcp` runs an MCP server on stdio with four tools: `find_citations`, `verify_reference`, `search_papers` and `scan_latex`. `find_citations` and `scan_latex` take an optional `mode` (`slots`, `pipeline` or `agent`); omitted, it is `slots` when the server has a local index, else `pipeline`. Install the extra (it pins `mcp>=1.2,<2`) and set `DEEPSEEK_API_KEY` and `DASHSCOPE_API_KEY`; the server reads the same config file as the CLI (`--config PATH`, `env/config.toml`, or `~/.config/citescout/config.toml`), including the index path and the `[keys]` table. Without `DASHSCOPE_API_KEY` the server falls back to local CPU embeddings; when the index vectors were built with another model, vector search is then off and `search_papers` / `find_citations` use keyword (BM25) hits only (reported as degraded). With a local model configured instead (see above), no key is needed.

```bash
uv tool install '.[mcp]'      # from the checkout; or: pip install -e '.[mcp]'
claude mcp add citescout --env DEEPSEEK_API_KEY=sk-... --env DASHSCOPE_API_KEY=sk-... -- citescout mcp   # Claude Code
```

Cursor (`.cursor/mcp.json`) and Claude Code project config (`.mcp.json`):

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

VS Code Copilot (`.vscode/mcp.json`):

```json
{
  "servers": {
    "citescout": {
      "type": "stdio",
      "command": "citescout",
      "args": ["mcp"],
      "env": { "DEEPSEEK_API_KEY": "sk-...", "DASHSCOPE_API_KEY": "sk-..." }
    }
  }
}
```

`verify_reference` answers `exists` (with clean BibTeX), `mismatch` (the DOI's record has a different title; the record is returned, no BibTeX), `not_found`, or `unverified` (a failed lookup, or only a loose or uncorroborated match, named in a "closest record" note). `find_citations` takes `k` up to 20 and `search_papers` up to 50 (larger values are capped); `scan_latex` defaults to 20 claims and 50 checked citations. On a paid endpoint each tool call has its own `max_paid_claims` budget.

Errors (a missing index, a paid-endpoint cap) are returned as `{"error": "..."}` instead of stopping the server.

## How verification works

Candidates are retrieved from several sources, merged (an arXiv preprint and its published version become one record that keeps the published title, year, venue and DOI), pre-filtered by embedding similarity and judged by an LLM. Each judgment must include an evidence quote that occurs verbatim in the paper's abstract, otherwise it counts as "no". Papers without an abstract are never recommended. Before output, each paper passes an existence gate: a DOI is looked up in Crossref, an arXiv ID (or arXiv DOI) in arXiv, an OpenAlex ID in OpenAlex, and a paper with no identifiers is searched by title in Crossref. DBLP is optional: it only enriches the record (venue, BibTeX) and never decides existence. DBLP calls are not retried, and DBLP often blocks automated clients; when it is unavailable, BibTeX is built from the verified API metadata instead and "dblp" is listed among the degraded sources. A DBLP entry is only attached if it is the same version of the paper (same DOI; arXiv/CoRR entries only for preprints). A paper that fails the check is rejected; one whose lookup failed (timeout or error) is reported as "unverified" and excluded, counted separately from rejected. BibTeX comes from API records (DBLP when available), never from the model. In the local modes a topic claim may also be supported by a title alone (`verified: title`). After the gate, the evidence must still be a verbatim span of the returned paper's abstract or title; when the authoritative record has a shorter title (for example only the part before the colon), the candidate's longer title is kept if it contains the record's main title, otherwise the recommendation is dropped and listed under "dropped by gate". Two verified papers with the same normalized title and years at most one apart count as one work.

## Status and roadmap

Early development; week 1 delivers the engine core and CLI. See the design and roadmap in [`docs/superpowers/specs/2026-12-11-citation-agent-design.md`](docs/superpowers/specs/2026-12-11-citation-agent-design.md).

## License

MIT
