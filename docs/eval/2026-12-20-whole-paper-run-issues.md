# Whole-paper test on TensorDex: issues found on 2026-12-20

The first whole-paper test (the TensorDex paper with every citation removed) was started
nine times on 2026-12-20 (three times as an engine-only run, six times with
`citescout cite`) and has not finished once:

| Why a start ended | Times |
|---|---|
| Stopped by a bug: the safety cap (A4), a crash (A1), a stall on OpenAlex (A6) | 3 |
| The embedding server was killed by another user mid-run (C1) | 1 |
| Stopped on purpose to apply a fix or a new rule before going on (A1 batching, explicit files, conclusion rule, caption rule, the one-click redesign) | 5 |

Each start exposed a problem. This is the list: what happened, the cause, and what was
done. About $3 of DeepSeek was spent on the stopped runs.

No scored result exists yet. A rough preview from the last stopped run is at the end.

## A. Bugs in CiteScout (fixed)

| # | What happened | Cause | Fix |
|---|---|---|---|
| A1 | The process crashed (segmentation fault) as the search phase began | 8 spots ran vector searches at once; each search started its own set of CPU threads and the math library under faiss overran its limit | One faiss call at a time (`bac6475`), then concurrent searches sent as one batch (`5d794ef`): 8 searches in 0.55 s instead of 1.33 s, same results |
| A2 | CiteScout suggested and "inserted" TensorDex itself | The scan excludes the draft's own paper by title, but read the raw title `\system: A Compact…` with the macro unexpanded, so the lookup failed | Title macros are expanded first (`8d2f154`). In a test this also stops the paper's own reference list from leaking |
| A3 | Answers remembered for a paper were never reused once papers were being inserted | The reuse key included the inserted papers, so every insert changed it | Inserts are no longer part of the key (`8d2f154`) |
| A4 | The run stopped at its own safety cap before starting | The estimate shown used the expected agent share; the cap charges every spot the agent's full limit | The estimate uses the cap's own bound (`8b14415`); `cite` lifts the cap to what the user confirmed |
| A5 | 25 "sentences" came from old drafts the authors had disabled; live text after some of them was missing | `\if 0 … \fi` and `\iffalse … \fi` blocks were read as live text, and half-open environments inside them swallowed what followed | Disabled blocks are blanked before scanning (`5d794ef`). TensorDex has 25 of them |
| A6 | The run stalled at 84 of 150 spots; every active spot waited in the agent's web search | The OpenAlex search client sent no API key (only the collection tools did). Anonymous requests were answered after ~30 s with a refusal, retried up to 4 times, one at a time | Searches carry the key (1.6 s each); each outside source gets at most 25 s per web search; request addresses are kept out of logs (`f1ffe54`) |
| A7 | With the embedding server down, a run went on without vector search and without the GPU reranker, silently | A failed embedding call just switched vector search off for that spot | `cite` waits up to 5 minutes for the server to come back (`c3180f7`) |
| A8 | Tests wrote session files into the real `~/.local/share/citescout` | Only the config folder was isolated in tests | Tests use a temporary data folder (`1695e9b`) |

## B. Problems in the test setup (fixed)

| # | What happened | Cause | Fix |
|---|---|---|---|
| B1 | The answer key had 84 cited works instead of 108 | Sentences that name a system and cite it under the same key ("Brotli~\cite{Brotli}") were dropped by a leak check meant for something else | The answer key keeps them (`17ba977`) |
| B2 | The answer key had 108 works; the published PDF has 106 references | Two works were cited only inside disabled blocks (see A5) | 106 after A5: equal to the PDF |
| B3 | The test copy changed `acmart.cls` | The class file contains `\cite` in its own code and was stripped too | Only `.tex` files are stripped; everything else is copied byte for byte (`784475c`) |
| B4 | Two folders (`draft`, `cite-run`) and an unreadable answer key | First layout | One test copy plus `ground_truth.json` with each sentence, its place and the works cited there (`784475c`) |
| B5 | The run did not say which files it would process | A folder argument meant "the whole paper" | `cite` takes the `.tex` files to process; the plan lists each file with its sentence count (`3eabfda`, `5d794ef`) |

## C. The shared GPU machine

| # | What happened | Cause | What was done |
|---|---|---|---|
| C1 | The embedding server shut down three times, once 8 minutes into a run | Another user of the machine runs driver experiments that reload the machine-wide NVIDIA memory driver, and stops our server by name with `sudo pkill` because it holds the driver open, even on GPU 1 (found in `/var/log/auth.log`) | Decision: restart and carry on, unless someone else uses GPU 1. A supervisor on the GPU machine restarts the server after 90 s and gives up when GPU 1 is busy (`c3180f7`); verified by killing the server |

## D. Rules decided by the user during the day

1. One behaviour, no levels: write every result the workflow is sure of; for an open
   claim, the papers the judge rated as supporting it, at most 10 per spot. Uncertain
   results are never written; the report lists them (`2aa963d`, `dcf0464`).
2. Never cite in the abstract, the conclusion or the acknowledgments (`ae285f3`).
3. Never cite in figure or table captions, table cells, drawing code or pseudo-code;
   footnotes stay citable (`a60c630`).
4. `cite` takes explicit file paths; a test starts from a freshly rebuilt copy.
5. The test procedure is a skill (`.claude/skills/whole-paper-test`); every command is
   documented in `docs/cli.md`.

## E. Open (not solved yet)

| # | Issue | Why it matters | Possible fix |
|---|---|---|---|
| E1 | ~~An interrupted `cite` run writes nothing~~ **fixed** | Every stop lost all of that run's work; about $3 of DeepSeek spent without a result | Done: every analysis and spot result is journalled at once; the same command continues; `--apply` writes what is finished |
| E2 | ~~A spot could wait for minutes on an outside source~~ **fixed** | Spots the index answers finish at 4–5 a minute; a spot stuck in the agent's web search held one of the 8 places for minutes | Done: a pre-run check of every source, 40 s per outside request, switch-off after two failures, the agent's per-spot budget as a hard deadline. Still open: running agent spots as a second phase |
| E3 | Semantic Scholar takes about 11 s per search | It is rate-limited to one request per second and shared by all agents | The 25 s cap bounds it; a local title lookup first would avoid many calls |
| E4 | The data collection used the whole OpenAlex day allowance | Searching and collecting share one allowance; on a collection day the agent's OpenAlex searches run out | Reserve part of the allowance for searching; or collect on other days |
| E5 | The sentence-analysis phase takes 5–8 minutes for about 300 sentences | It runs 8 at a time while DeepSeek allows 16 | Analyse 16 at a time |
| E6 | faiss runs without its AVX2 build ("Could not load library with AVX2 support") | Vector search is slower than it could be (0.16–0.6 s per search now) | Install a faiss build with AVX2 |
| E7 | The embedding server depends on a machine where another user reloads the driver | Every reload stops it for at least 90 s | Agree on time windows, or serve query embeddings from a provider API with the same model |
| E8 | ~~No scored result yet~~ **done 2026-12-21** | The default behaviour (what gets written) was to be judged by this measurement | First complete TensorDex run: 188 citations written, 23 the authors' own choice, 41 linked to one, 14 often cited with one, 42 without citation evidence, 61 at sentences the authors left uncited; 19 of the authors' 106 works written at their sentence; $2.14, 41 min (row in `docs/eval/whole-paper.md`) |

## Preview from the last stopped run (not a result)

First 84 of 150 spots (a little over half the paper), judged against all of the paper's
citations, which is looser than the per-sentence score:

- 64 spots with a confident result, 6 tool pages, 13 left for the author, 1 nothing found.
- 165 papers chosen to be written: 23 are works the authors cite, 111 are linked to one
  (cite it or are cited by it), 16 are often cited together with one, 15 have no
  citation evidence (9%).
- 23 of the 82 cited works that are in the index were found.

## F. Review before the next run (independent reviewer + advisor, 2026-12-20)

An independent reviewer read the 37 commits of the day (6,200 changed lines) and an
advisor went over the design. No critical defect; these were fixed before any further
run (commits `1a5a3b3` and the one after it):

| # | Found | Fix |
|---|---|---|
| F1 | Writes were not all or nothing: a `.tex` could be written while the `.bib` was skipped, leaving `\cite{k}` without an entry; a failure part-way left files `--undo` could not restore | Nothing is written unless every file is as it was read; backups and the manifest are on disk before the first change; a failure part-way is rolled back at once |
| F2 | A new key differing only in case from one of the user's (`zhang2023efficient` vs `Zhang2023Efficient`) was dropped as a duplicate and the citation pointed at the user's other paper | Keys are compared without case; such a citation is not written and is reported; one key never stands for two papers in a run |
| F3 | `\iff` (math) or an etoolbox test inside a disabled block swallowed its `\fi`: the rest of the paper was blanked silently | Those commands are not conditionals any more |
| F4 | A source refusing with "retry in 60 s" was switched off for the whole run after two tries | A switched-off source is tried again after 2 minutes |
| F5 | A dry run, an interrupted run or an undone one left "inserted" decisions in the paper's session, which then ranked those papers up | The run's choices count for that run only and are saved once the paper was really written |
| F6 | No spending ceiling during a run: the safety cap was raised to the estimate just shown | The run stops by itself, keeping its work, above 1.5 times the estimate (`--max-usd`) |
| F7 | Only the agent's tool calls were bounded: a model call could still take minutes | One deadline per spot for everything it does (150 s) and one per sentence analysis (90 s); a spot cut short is "check needed: timed out" and is done again on a re-run |
| F8 | The placer could match a sentence inside a comment or a disabled block; with a heading macro in front of a sentence the citation went into the heading | Placement works on the text with dead parts blanked; the heading case is fixed in Python and TypeScript. Free check on every sentence with made-up spots: TensorDex 1192/1192 positions, LLM-42 1272/1272 |
| F9 | The cutoff (first arXiv date) did not match the tested source (camera-ready): two of the authors' works were unreachable | The cutoff is the publication date of the tested version; the score reports the works reachable under it |
| F10 | A result made while vector search was down could be remembered as an answer; a torn journal line swallowed the next row; rows of another version aborted a resume | Such results are not remembered; the journal starts a new line after a torn one and drops rows it cannot read; its scope includes the models |
| F11 | "Several .bib files" was reported after the whole run was paid for | Checked before anything is spent |
| F12 | The test tool could delete a folder around the paper; a symlinked `.tex` was replaced by a plain file | Refused; the link is kept |

Still open from the review (minor, not blocking a run):

- ~~After a complete, written run the journal is cleared, so a later run pays again for the
  spots that stayed uncertain.~~ **Fixed 2026-12-21:** the journal is kept (only what the
  run used), entries CiteScout wrote no longer change the scope, the scope carries a mark
  of the index's size, and `--fresh` searches everything again.
- ~~Two processes on the same paper (the extension's server and `cite`) each save the whole
  session; a decision made in one can be overwritten by the other.~~ **Fixed 2026-12-21**
  (`0f4f1a5`): a save merges with what is stored, under a lock.
- ~~In the API server, cancelling the request that is working on a claim cancels the
  requests waiting for the same claim.~~ **Wrong as written, and fixed 2026-12-21**
  (`bf160d8`): requests never wait on each other (each has its own run). The real case
  was inside one run: a spot cut off by its time limit cancelled the identical spots
  waiting for it, which ended the whole scan. A waiting spot now does the work itself.
- Approximate placements (fuzzy match) are written and only marked in the report.
- `--undo` after a partial undo needs `--force`; a second `--undo` restores the run before.
- ~~Persisted sessions carry no format version.~~ **Wrong:** they carry `version`
  (`session.SESSION_VERSION`). What was missing is handled since 2026-12-21: an older
  file is upgraded on reading, and a file that cannot be read is set aside, not replaced.
- A few sentences are not found by the placer at all (1 of 299 in TensorDex, 4 of 322 in
  LLM-42); spots in them are reported as "not placed".

## G. General web search for references that are not papers (added 2026-12-20)

24 of TensorDex's 106 references are not in any paper index; 21 of them are web pages
(tools, model pages, documentation, blog posts). Until now only Wikidata and GitHub
were asked for such pages. A general web search was added behind one interface
(`sources/websearch.py`; provider: DeepSeek's Search API, same key).

Measured before building, on the 16 of those pages that a sentence names:

| Route | Authors' exact address | Same site | Notes |
|---|---|---|---|
| Search alone, first result | 2 of 16 | 7 of 16 | "Git LFS" returns Debian manual pages first |
| Search alone, anywhere in the top 10 | 5 | 12 | so the right page is usually there, not first |
| Search hosted inside a model call | 7 | 7 | half of the answers came from the model's memory, not from a page it found; 9,000 tokens each |
| Search, clean-up, a model selects one or none | 5 | 10 | every choice an official page of the right thing; 1,200 tokens each |

The last route was built, with one more step after a first real check: a chosen page
is confirmed only when the model calls it exact (the same version and variant, on the
makers' main site) and its title or address carries the name, versions and sizes as
whole tokens. Without that step all 14 chosen pages counted as confirmed, three of
which no author would cite (a regional copy, a 70B model page for "Llama 3.1", a
family repository for "Llama 4").

Through the finished code, the 16 names typed by hand (the finder alone, not the
whole pipeline):

| | Count | |
|---|---|---|
| Written by one-click citing | 11 | all 11 checked by hand: each is a page to cite for that name |
| ... at the authors' address | 3 | PostgreSQL, Amazon S3, Gurobi |
| ... same site, other address | 3 | NetApp ONTAP, Hugging Face model cards, Cloudflare R2 |
| ... another official site | 5 | git-lfs.com (the authors cite the GitHub repository), llama.com, xxhash.com, the safetensors repository |
| Listed for the author, not written | 4 | two regional copies, the 70B page, the family repository |
| Nothing | 1 | Llama 3.1 8B |

Wikidata and GitHub alone answer 6 of the 16; the web search adds 5 written and 4
listed. Cost of the 16: 10 searches ($0.007) and 17,162 tokens.

In the whole pipeline the web search is the last of three steps: a page that earlier
papers already cited for the name comes first (for "Git LFS" that is the authors' own
address), then Wikidata and GitHub. On three real sentences of TensorDex (Git LFS;
NetApp ONTAP, Data Domain, FastCDC, TiDedup; safetensors, PostgreSQL) it searched
the web once. A page is reached only when the sentence analysis names the tool and no
paper is found for it, so the numbers above are an upper bound for a run.

Decisions that came out of the measurements:

- No date filter: `before:` drops every page without a date, which is most official
  sites. Pages of papers (arXiv, publishers) are dropped instead, so the tested paper
  itself cannot come back as a "page".
- The provider's page-fetch call is not used: it took 21-28 s and failed once in three
  tries. The check uses the title, address and extract the search already returns.
  Since the page itself is not opened, the BibTeX entry does not claim an access date
  (`note = {Accessed: check date}`).
- The agent's own page search (`search_pages`, a query the agent writes) is off in a
  run with `--before`: it knows no cutoff, and its pages are never written anyway.
- Web search is on by default when the DeepSeek key is set (the example config must
  equal the code's defaults). `provider = "off"` turns it off.
- `cite-score` keeps its strict "same page" count and reports web pages apart (the
  authors' address / same site, other address / other site), so earlier rows stay
  comparable.

Known weak spots: a page that only exists as a regional copy in the results is held
back, not found (Amazon EC2, Dell Data Domain); the extensions show an unconfirmed
page like any other page suggestion (the author decides there anyway); a page taken
from earlier papers' citations keeps their raw reference text as its title.

## H. Five ideas taken from opencode (added 2026-12-21)

opencode 2.6.6 (MIT) was read for its agent design (a local clone:
`specs/v2/session.md`, `specs/v2/tools.md`, `packages/core/src/model-retry.ts`,
`websearch.ts`, `session/runner/llm.ts`). Five of its ideas were built here; the code and
the wording are ours. None of them has been measured on a real run yet.

| # | What | State | What is not known yet |
|---|---|---|---|
| H1 | **Forced last step.** When the search agent uses up its turns, tokens or time with results on its table, it gets one more turn in which only `answer` and `give_up` run (at most 20 s, and never past the spot's own time limit). `[slots] agent_last_step` | Built, **on by default** (the user's decision, 2026-12-21; first built off). The cost estimate counts the extra turn. `AgentUse.last_step`, and `agent_stopped` / `agent_last_step` in the evaluation rows, record it | Whether forced answers are right. In 23 saved development runs, 297 of 492 agent runs ended without `answer` or `give_up`, 238 of them at the turn limit; those rows have no stop reason, it was inferred from the last tool called. A paired run (on / off) on the development spots would show it |
| H2 | **A second run does not pay again.** The journal is kept after a complete run (all of this paper's rows, whichever file they came from); entries CiteScout wrote do not change the scope; a spot searched while an outside source failed, or before the index got new papers, is searched again; `--fresh` searches everything again | Built, on | A real second run on a paper has not been made. The journal keeps rows of sentences that were later deleted (it only grows by the paper's own edits) |
| H3 | **Waiting for an unreachable model server**, on one clock per service for the whole run (300 s in `cite`), then a clean stop. Work made while a model call failed (unreachable, timed out, rate-limited) is marked `llm`, never kept, and counted in the report | Built, on | Not tried against a real outage. A spot that times out during a short outage is listed "search it again" and is redone by the next run, not by this one |
| H4 | **Several web search providers** (`[web_search] fallback`): Tavily as a second provider; a provider that cannot answer rests (1 min; 15 min for a quota) and the next one answers; a refused key is named once | Built, off unless configured | Tested with stand-in providers only: no Tavily key was available. Tavily's price in the config is a placeholder |
| H5 | **Frozen prompt prefix.** The paper context first sent for a paper is kept in its session and sent again unchanged while only the bibliography changes; added and removed entries follow as a few lines at the end of the system prompt. `[slots] freeze_prefix` | Built, on (whenever there is a paper session); a first run sends exactly what it sent before | The saving in DeepSeek's cached tokens has not been measured |

Two earlier gaps were smaller than first reported: for H2 the journal already resumed
interrupted runs (the missing part was keeping it after a complete one), and for H3 the
embedding server was already waited for (the missing parts were the models, a wait that
outlasts one spot's time limit, and not keeping weak results).

Known limit shared by H2 and H5: the keys CiteScout wrote and the frozen prefix live in
the paper's session file. The open issue "two processes on the same paper each save the
whole session" can therefore now also cost a re-paid spot or a rewritten prefix.

Not taken over, with reasons: conversation compaction (the agent loop is at most 6 turns
and 15,000 tokens per spot), tool output cutting (our tool results are bounded by
design), permissions and terminal handling (for an agent that edits code), Code Mode
(experimental in opencode; we already run 3 tool calls in parallel per turn).

## I. Six structural changes after a second reading of opencode (added 2026-12-21)

| # | What | State | Limits |
|---|---|---|---|
| I1 | **Sessions never lose a decision.** A save merges with what another process stored (under a lock); an older file is upgraded on reading; a file that cannot be read is set aside, not replaced; the map that feedback needs survives a server restart | Built | It is a merge of the same JSON file, not a store with one record per fact: no migration, and the server still running older code keeps reading it. That older server drops the two fields added on 2026-12-21 when it saves, until it is restarted |
| I2 | **One layer for kept work and the spend stop** (`citescout/runs.py`): `cite` and the API both use it. A scan from an editor reuses kept work, has `fresh` and `max_usd`, and fails with `over_budget` when stopped | Built; shared schema and TypeScript types regenerated | The extensions were not rebuilt: no button for `fresh`, and `over_budget` shows as a plain message. `cite` and VS Code share a paper's session; Overleaf cannot |
| I3 | **One value per agent tool** (`slot_agent.TOOLS`); failures in words; a bug in a tool is `defect:<tool>`, logged, never final, counted in the report | Built; what the model is told is byte-identical (golden test) | The older agent (`agent/crawler.py`) keeps its own tables, but its failure texts and marks changed too, because the toolbox is shared. What ran degraded inside the agent now reaches the spot's result, so a spot whose agent searched while vector search was failing is no longer kept |
| I4 | **Tests cannot reach the network** | Built; all tests pass under it | none known |
| I5 | **Docs index and `CLAUDE.md`**; wrong lines in this list corrected | Built | `CLAUDE.md` binds future sessions: the owner should read it. Three research files still hold local paths |
| I6 | **A spot cut off by its time limit no longer cancels the spots waiting for it** (it ended the whole scan) | Fixed; the test fails on the old code | The waiting spot's own clock ran while it waited, so it will often time out too. That is an ordinary result ("search it again"), not a crash |

Found on the way: vector search switched off in the settings was marked like a failure,
so nothing searched that way was ever kept or remembered (the editor's server runs like
that when no embedding server is up). It is no longer marked.


## J. Search without our GPU: a provider's Qwen3-Embedding-8B (checked 2026-12-21)

The index's vectors were made with Qwen3-Embedding-8B on our GPU server (16-bit, first
1,024 numbers, normalised). Search only needs each query embedded by the same model, so
a provider serving it would remove the GPU from searching. SiliconFlow's copy was
compared with the index on 50 papers (12,082 tokens, about $0.0005):

- With `dimensions = 1024` the provider returns exactly our cut of its full vector
  (cosine 1.0000 on 8 papers).
- Provider vector against the vector stored for the same paper: mean cosine 0.973, lowest
  0.830. For scale, against another paper's stored vector: mean 0.345, highest 0.496.
- Rerun after the account was topped up, with every value kept: for the 41 papers whose
  stored vector was made from today's text, cosine mean 0.9999, lowest 0.9998. The
  provider's model is the one that built the index. For the 9 whose stored vector was
  made from an older text (an abstract added or changed later): mean 0.849, 0.831 to
  0.876.
- Queries: each paper's title, embedded by the provider with Qwen3's query instruction
  and searched in the whole index (3.67 million vectors): the paper is the first result
  for 49 of 50 and among the first 10 for all 50.
- Time per search query: about 0.6 s for the provider's embedding (0.5 to 1.7 s), 0.2 s
  for the exact vector search. Keyword search alone took 0.3 to 4.2 s on the same
  queries, so it, not the provider, decides how long a search takes.
- Found while switching: the index names its model "qwen3-embedding-8b" and the
  provider "Qwen/Qwen3-Embedding-8B". The names were compared as written, so vector
  search would have been switched off silently ("vectors model mismatch"). Model names
  are now compared without case and organisation (`text.model_key`).

Found on the way: in a sample of 2,995 stored vectors, 497 (16.6%) were made from an
older text than the paper has today, about 610,000 of the 3.67 million if the sample
holds. Those papers are searched by a vector of their old text (often the title alone).
Re-embedding them is about 180 million tokens: about $7 at $0.04 per million through
the provider, or a few hours on the GPU.

Built: `[embedding] dimensions` (the size to ask an API for). Switched on 2026-12-21 in
the owner's configuration: search queries are embedded by the provider. The reranker
still uses our GPU server when it is up and the CPU model otherwise (the provider's
international site does not offer that reranker).

## K. Found by reading the written files (2026-12-21)

The first complete result was read line by line against the authors' `.tex` files and
PDF: [`2026-12-21-tensordex-written-files-review.md`](2026-12-21-tensordex-written-files-review.md)
(its last section says what was built for each). Built the same day, not yet measured
on a run:

- K2. Built, not measured: a named thing is written only when the judge chose its paper as the
  reference (`origin_check`).
- K3. Partly: boxed takeaways are never cited; one prompt rule for conclusions from
  the paper's own findings. A bare claim that is the paper's own thesis is still open.
- K4. Fixed: comment-only lines no longer end a sentence; placement never splits a
  name, leaves a foreign parenthesis or enters a run-in heading.
- K5. Fixed: 7 per spot, 15 per sentence (owner's limits).
- K6. Fixed, except that entries carry no access date (CiteScout opens no page).
- K7. Fixed: one work, one key. Every author is listed (owner's ruling).
- K8. Fixed: its cause was the spot limit, which ended the run after 212 of 299
  sentences; the default now covers the paper and unread sentences are reported.
- K9. Built, not measured, for named things (the origin check confirms the agent's finds).

- K1. Fixed: conference dates are read from the DBLP proceedings titles into a column
  of their own (`citescout index conf-dates`) and the cutoff uses them where no
  publication date is known (255,284 of 361,065 undated main-venue papers; ZipLLM
  passes the cutoff now).

Open:

- The origin check (K2, K9) and the new prompt rule (K3) are built, not measured.
- Journal papers without a date still count by their year alone under `--before`.
- The editors' TypeScript placement code does not have the K4 rules yet.
- Web-page entries carry no access date (CiteScout opens no page).
- `conf_date` is not in the dataset export yet.

## L. The independent review's proposals (2026-12-21)

Six independent reviewers read run 1:
[`2026-12-21-tensordex-independent-review.md`](2026-12-21-tensordex-independent-review.md).
The owner approved all ten proposals; all are built (that document's last section).
Replayed for free on run 1's kept results: weak citations 80 -> 26 and wrong 19 -> 8
(by the two reviewers' verdicts), 19 justified ones lost. Open: the origin check, the
prompt changes and recall need a paid run.

## M. Are the engine's parts at work? (2026-12-21, from run 1's records)

- Routing: yes (94 spots began with a name lookup, 54 with an open search; 7 lookups
  fell back to search). The draft-bibliography step never fired: the `.bib` was empty.
- ReAct agent: yes, on 48 of 148 spots (2 to 5 steps; the forced last step 25 times;
  836k of 3.7M tokens). After it: 19 found, 12 web pages, 16 still uncertain.
- Paper context: yes (158 events, 6 compactions, a running summary, the frozen prefix).
- Name memory: **no, 0 reuses**. 13 names were looked up 2 to 7 times each (ZipLLM 7):
  its key held the spot's role and what the sentence said about the thing, so no two
  mentions matched. Fixed: the key is the name, its kind, the paper, the cutoff and
  the exclusions; a judged "none of these" from the origin check is remembered too.
  This also makes a paper chosen earlier in the run settle later mentions of its name.
- Prompt-cache savings: counted but not shown. Fixed: the report's cost line gives the
  share of prompt tokens served from the provider's cache, and a note gives the routes
  the spots took (first step, agent, name memory).

## N. Full-text reading (2026-12-21)

From run 1's records: the top three candidates of all 15 spots that ended "needs full
text" were tried; 24 papers were read and 14 had no PDF to be had (9 not open access,
4 refused by ACM's site). In none of the 15 was the authors' source among the
candidates: mostly numbers and reported facts from blog posts and reports, which no
paper states, so the refusals were right (such sentences are now listed "for you to
supply", P8). Two defects were found and fixed:

- Text was extracted with `pdftotext -layout`, which puts a two-column paper's left
  and right sentences side by side on each line (408 of 741 lines on a sample USENIX
  paper). Now read in reading order. The 919 MB of texts cached in the old mode are
  mended when read (each mixed line split at the column, the left column put before
  the right): on 250 sampled texts, 223 were mended and the lines still holding two
  columns fell from 59% to 25% (what remains is mostly figure and table labels).
- Free PDFs the index knows were not used. Now also tried: the arXiv version the
  index holds of a conference paper under the same title (5,936 papers), and the
  index's PDF link when its host serves papers free (USENIX, ACL Anthology,
  OpenReview, ...). ACM's site still forbids automated downloads and is not used.

