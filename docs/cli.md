# CiteScout command line

Every command, what it does, and whether it changes your paper. Run them from the
repository root (`uv run citescout …`), where `env/config.toml` is found
automatically. `citescout <command> --help` lists every option.

## At a glance

| Command | What it does | Changes your paper? |
|---|---|---|
| [`cite`](#cite-find-references-and-write-them-in) | Finds references for the files you name and **writes** the `\cite{…}` and `.bib` entries | **Yes** (with backup, report and undo) |
| [`scan`](#scan-check-a-paper-and-suggest) | Checks a paper's existing citations and suggests references; writes a report | No |
| [`find`](#find-references-for-one-sentence) | Finds references for one sentence | No |
| [`feedback`](#feedback) | Records your verdict on a suggestion (stored locally) | No |
| [`serve`](#serve-the-extensions-server) | Runs the local server for the VS Code and Overleaf extensions | No |
| [`mcp`](#mcp) | Offers the same tools to Claude Code, Cursor and other MCP clients | No |
| [`config`](#config) | Creates and checks the configuration | No |
| [`session`](#session-what-citescout-remembers-per-paper) | Shows or clears what CiteScout remembers about a paper | No |
| [`index`](#index-the-paper-index) | Builds and maintains the paper index | No |
| [`eval`](#eval-measuring-citescout) | Evaluation tools | No |
| `schema` | Prints the JSON Schema of the result format | No |

---

## `cite`: find references and write them in

```
citescout cite paper/sections/introduction.tex paper/sections/background.tex
citescout cite paper/                       # the whole paper
citescout cite paper/sections/design.tex --dry-run
citescout cite --undo paper/
```

One command runs the whole workflow on the `.tex` files you name (or the whole
paper) and writes the result into them. The abstract, the conclusion and the
acknowledgments are always skipped: authors do not cite there.

**What counts as text to cite.** The paper is read sentence by sentence: running
text, list items and footnotes. Never cited: the abstract, the conclusion, the
acknowledgments, figure and table captions, table cells, drawing code (TikZ),
pseudo-code and listings, and boxed remarks (a takeaway or "implications" box:
`tcolorbox`, `mdframed`, `framed`, and environments or macros the paper builds from
them). Comments (`%`), disabled blocks (`\if 0 … \fi`, `\iffalse … \fi`), math and
the images themselves are not read at all; a commented-out line in the middle of a
sentence does not end the sentence.

**What happens**

1. **Plan (free).** It reads the paper, shows how many sentences it will analyse and
   the estimated cost, and asks before spending. `--yes` skips the question.
2. **The workflow.** For each sentence it asks what in it comes from outside the
   paper. A citation tells the reader that what the sentence says comes from the
   cited work, so the paper's own content gets none: its results and measurements
   (also those of another system), design, insights, claims to be first, verdicts on
   prior work, a roadmap ("This section reviews ..."), or the sentence that
   introduces a list whose items come next. Each thing that comes from outside is a
   spot with one reason, which fixes where the citation goes and how many works it
   takes:

   | Reason | Citation goes | Works |
   |---|---|---|
   | a name (system, tool, model, dataset, platform, standard), "Smith et al.", a study described, a named technique | right after it | 1: the work that introduced it, or its official page |
   | a category ("entropy coding", "work stealing") | right after it | 2-5 members, classics first and at least one recent work |
   | a claim taken from others | end of its clause | 1-3 papers that state it |
   | a fact (a number, a reported event) | end of its clause | 1, only when a paper's quote states that very number; otherwise listed for you with what was found |
   | a "prior works" phrase ("existing approaches to X") | after it | the named works it stands for, then related works found for it, high-impact and recent ones alternating; up to 5, the rest listed |

   The analysis sees the sentence's paragraph, its section and subsection, and the
   paper's title, abstract and own names (a component listed with one of them, as in
   "a planner (`\tensorpred` and `\flexsplit`)", is the paper's own too). Each open spot is
   searched and judged on its own words, with the question its reason asks (is the
   paper a member of the category, does it state the claim, is it work on that
   subject). The workflow then searches, checks the candidates and sends hard spots to
   the search agent. It uses the paper's memory and session, so each paper it chooses
   counts as part of your bibliography for the spots after it. The origin check shows
   the judge each candidate's whole abstract (up to 3,000 characters). The name memory
   keeps one entry per thing: a name and a term of the same thing share it, except a
   term answered by searching its sentence. An answer still in doubt is not kept,
   because a later sentence may settle it. A term that is a plain phrase, for which no
   earlier paper in the index cites a work or page, is not sent to the search agent
   (the report says so); a term carrying a name or acronym with no citing paper gets
   one short agent look.
3. **The choice.** One rule over the checks the workflow already made:
   - a key already in your `.bib`: that key is written;
   - a named system, tool or term: the judge is shown the top three papers found
     for the name and chooses the one that IS its reference (the paper that
     introduced it), or none. Only a chosen paper is written. A paper that merely
     uses or extends the thing, or another thing of the same name, is left for you
     (`[slots] origin_check`);
   - a named tool or documentation with no paper: its official page, as `@misc`
     (see "Web pages" below);
   - an open claim: the papers the judge rated as supporting it, best first, as
     many as the spot asks for (3 for a claim that needs support, 5 for examples
     of a class or a "prior works" phrase), **at most 7**. For a claim, a fact or a
     "prior works" phrase, a paper counts only when the judge's quote shares its key
     words beyond the paper's own subject (the words of its title); for a category,
     when the quote or the title names the category;
   - a list is cited item by item: the general phrase that introduces the list
     ("ANN algorithms, including hashing-based, graph-based ...") gets no citation
     of its own when its items have one;
   - a general term ("delta compression") or a category is cited once in the paper;
   - a work already cited is cited again only where the sentence takes something
     from it (what it is, does or reports, a dataset or technique taken from it),
     also in the next sentence. A mention that takes nothing ("both outperform
     ZipLLM", "ZipLLM plateaus at 53%": the paper's own result) is cited only where
     the reader meets the name (below);
   - a named system that was cited is cited again at its first mention in each
     further section and where it is defined ("ZipNN: groups ..."), with its key;
   - one sentence carries **at most 15** citations, counting those it already has.
     When more were chosen, named systems and tool pages come first and the open
     claims share the rest rank by rank; what is left out is listed in the report;
   - anything else (only partly supported, not verified, nothing found) is never
     written. It is listed in the report with its suggestions.
4. **Writing.** `\cite{key}` goes right after the spot (after the named system, or at
   the end of the claim before the full stop). An existing `\cite{…}` at that place
   gets the key added. When the chosen paper's own name stands elsewhere in the
   sentence ("... using rolling hashes, and is adopted in FastCDC"), the citation
   goes on that name. It never splits a name (`FM++`, `CountSketch-based`), stays
   inside a parenthesis that was opened before the spot (`(e.g., S3, R2~\cite{…})`),
   and is not put inside a run-in heading (`\textbf{Data Deduplication.}`): the same
   words later in the sentence take it. New BibTeX entries are appended to your
   `.bib`; keys already in it are reused, and one work gets one key even when it
   was found as two records (a preprint and its published version, or a conference
   paper and its journal version, are one work).
5. **Report.** `paper/.citescout/report.md` lists every citation inserted (file, line,
   sentence, paper, why), every spot left for you with its suggestions, for a "prior
   works" phrase the other works confirmed for it (up to 10), and "for you to
   supply": numbers and reported facts whose source only you know (a blog post, a
   report) and your own artefacts. A last check of the planned files adds notes
   (a key without an entry, a placeholder, a citation in a heading).
6. **The .bib.** Entries follow what the work is: a journal paper (also PVLDB or
   SIGMOD papers, which appear in a journal) as an article with volume, number and
   article number; a Findings paper as Findings; a conference name with its edition
   ("(OSDI '24)"); a preprint with its arXiv number and, looked up in the arXiv API
   before writing, its authors' full names. Every author is listed, an RFC's editor
   included. A paper outside the index that has a publisher's DOI, and an arXiv
   preprint whose record names one, are completed from that DOI's Crossref record
   (one free request each); such a preprint is written as its published version.
   RFCs are `@misc` entries in the series Request for Comments, with their number.
   Web page addresses lose tracking and view parameters (no query at all on GitHub
   or Hugging Face); titles taken from reference lists lose the author part and any
   address; Wikipedia is never offered as a page.
   `result.json` next to it holds the same as data. `spots.json` lists every searched
   spot (what the analysis asked for, the candidates with their verdicts, the chosen
   keys); `eval cite-score` reads it to tell where each of the authors' citations was
   lost.

**If a run is interrupted**

Every sentence analysis and every finished citation spot is saved the moment it is
done. If the run is stopped (Ctrl-C, a kill, a crash, a closed terminal):

- nothing has been written to your paper;
- run the same command again: it says how much is kept, reuses it, and only does (and
  pays for) the rest;
- or `citescout cite <files> --apply` writes what is finished now, without running
  anything more.

**Running it again later**

The kept work stays after a complete run too. When you run the same command again,
for example after writing a new section, only new or changed sentences are analysed
and searched. A spot the last run left open is answered from what was kept: it is
listed in the report again, but not searched or paid for again. The start of the run
says how much is kept.

Kept work is tied to the paper's `.bib` and the settings: after you add or remove a
`.bib` entry yourself or change a setting, the affected spots are done again. Entries
CiteScout itself wrote do not count as a change. Two more things are searched again by
themselves: a spot whose search ran while an outside source was failing, and every
kept spot once the paper index has new papers (the run says how many). It works across
files: a run on one section keeps what an earlier run did for another. `--fresh`
searches everything again; `citescout session clear PAPER` forgets the paper
altogether (its kept work and your earlier decisions).

A scan started from the VS Code or Overleaf extension works the same way (both go
through `citescout/runs.py`): it reuses the kept work of its own earlier scans,
whichever one-click setting they used, and it is stopped when it has used more than its
limit (half again its estimate, or the request's `max_usd`), with what is finished
kept. A scan request's `fresh` field is the extensions' `--fresh` (the extensions have
no button for it yet).

Which runs share kept work and your decisions: `citescout cite` and the VS Code
extension do when VS Code has the paper's folder open (both name the paper by that
folder). The Overleaf extension names the paper by its Overleaf project, so it shares
with nothing on your disk. Sharing also needs the same settings and the same file: a
sentence's analysis reads its neighbours, so a whole-project scan and a one-file scan
analyse a section's first sentence separately. A search made with vector search
switched off in the settings is kept like any other; one made while vector search was
failing is not. Several processes may work on one paper at once: the kept work and the
paper's session are written under a lock and merged, never overwritten.

**Time limits**

No spot can hold a run for long. Before it starts, the command asks the embedding
server and every outside literature source one question; a source that does not answer
is left out of this run (and named). During the run, one request to an outside
source takes at most 40 seconds with its retries, a source that fails twice in a row
is switched off for the rest of the run, and the search agent's time budget per spot
is a hard limit: a spot that runs out returns what it has and is listed for you.
When the agent uses up its turns, it gets one last turn in which it can only answer
with papers it has already found or give up, instead of dropping what it found; such
an answer is checked like any other (`[slots] agent_last_step = false` switches this
off).

**If a service the run cannot do without goes away**

The models (DeepSeek) and the embedding server are needed for every spot. When one of
them cannot be reached, the run waits and tries again every few seconds. If it comes
back, the run goes on. If it has been unreachable for 5 minutes, the run stops, nothing
is written to your paper, everything finished is kept, and the same command continues
later. A result made while a model call failed (unreachable, timed out, rate-limited)
is used for that run but never kept: the next run does that spot again.

**Safety**

- Every file is backed up to `paper/.citescout/backup/<time>/` before it is changed.
- `citescout cite --undo paper/` restores the latest run. A file you edited after the
  run is left alone unless you add `--force`.
- Writing is all or nothing: if any file changed on disk while CiteScout was working,
  nothing is written (a `\cite` without its `.bib` entry would be worse than no
  change); the finished work is kept, and `--apply` writes it once you are ready.
- Running it again never cites the same key twice at one place, and sentences that
  already have a citation are not touched.
- `.citescout/` holds a `.gitignore`, so backups and reports are never committed.

**Options**

| Option | Meaning |
|---|---|
| `--dry-run` | Runs the workflow and prints the changes as a diff; writes nothing to the paper (the report goes to `report-dry-run.md`). It still costs what the run costs. |
| `--bib FILE` | The `.bib` new entries go to. Needed when the paper has several; CiteScout never picks one for you. With no `.bib`, `references.bib` is created. |
| `--max-spots N` | Citation spots searched at most (default: one per sentence, at most 600: enough for the whole paper). When the limit ends a run early, the report says how many sentences were not read; the same command with a higher limit continues it |
| `--no-escalate` | Do not send hard spots to the search agent (cheaper, finds less) |
| `--yes` | Do not ask before spending |
| `--max-usd X` | Stop, keeping the finished work, once the run has used this much. Default: 1.5 times the estimate shown. |
| `--apply` | After an interrupted run: write what is already finished; nothing more is run or paid |
| `--undo` / `--force` | Restore the latest run / also files changed since |
| `--before DATE` | Experiments: suggest only papers published before this date |
| `--no-cache` | Experiments: do not reuse saved model replies, so cost and time are those of a first run |
| `--record FILE` | Experiments: keep every model reply of the run in FILE, reusing none (cost and time stay those of a first run) |
| `--replay FILE` | Experiments: reuse the replies kept in FILE by `--record`; only prompts that changed are asked, paid for and added. The key leaves out the session view and the bibliography delta, which depend on the order spots finish |
| `--fresh` | Search every citation spot again: do not reuse what earlier runs of this paper kept |

### Web pages: tools, datasets and documentation

Some references are not papers: Git LFS, PostgreSQL, a model card, a manual. For a
named thing that no paper introduces, CiteScout looks for its official page:

1. **Wikidata and GitHub** first: curated, so their answer is taken as it is.
2. **A general web search**, only when those know nothing. A search engine always
   returns something, so its first result is never trusted:
   - the list is cleaned: tracking parts of addresses removed, a file view of a
     repository turned into the repository; copies, translated copies and pages of
     papers dropped;
   - a model chooses the one official page of that thing, or none, and says
     whether it is exactly that thing (same version and variant, not a family page)
     on its makers' main site (not a regional copy);
   - the name is checked against the page's title and address: a version or a size
     ("3.1", "8B", "EC2") must stand there as a whole.

   Only a page that is exact and passes the name check is written, as `@misc`. Any
   other chosen page is listed in the report as "from a web search, not confirmed"
   and never written. CiteScout does not open the page itself (the check works on
   the search result), so the entry carries no access date: the report counts the
   web pages cited, and you add `note = {Accessed: <day>}` if your venue asks for it.
   A page known from other papers' reference lists is written only when its address
   names the thing (`git-lfs.com` for Git LFS); otherwise it is listed for you.

What is sent out: only the name of the thing (`Git LFS official site`), never your
sentence. The search agent also has a page search for things that are not papers (a
blog post, an announcement). There the agent writes a short keyword query itself (at
most 120 characters), and what it finds is always listed as unconfirmed, never
written. It is off in a run with `--before`, because a web search knows no cutoff.

Web search is on whenever the DeepSeek key is set. The provider is set in
`env/config.toml`:

```toml
[web_search]
provider = "deepseek"   # DeepSeek's Search API, same key as the models; "tavily"; "off": none
fallback = []           # e.g. ["tavily"]: takes over when the first cannot answer
```

Cost: $0.75 per 1,000 searches with DeepSeek, about one search per named tool; the
run's cost line shows the number. A run makes at most 300 searches (`max_per_run`).
`[tools] enabled = false` turns pages off altogether.

**Several providers.** With a `fallback`, a provider that hits its rate limit, has used
up its quota or is down is left alone for a while (1 minute; 15 minutes for a quota)
and the next one answers; afterwards the first choice is used again. A provider that
refuses its key is not asked again in that run, and a warning names it. Tavily
(`TAVILY_API_KEY` in `[keys]`) is the second provider built in; its price depends on
your plan (`tavily_usd_per_search`). Failover between providers is tested with
stand-in providers only: no Tavily key was available to try it against the live
service. Another provider (a search hosted by Claude or OpenAI, or another search
service) fits behind the same interface (`sources/websearch.py`: a query in, a list
of pages out).

## `scan`: check a paper and suggest

```
citescout scan paper/ --out report.md
citescout scan paper/sections/intro.tex --json
```

Reads a whole paper (or one file), checks whether each existing citation supports its
sentence, and suggests references for claims without one. It only writes a report.

| Option | Meaning |
|---|---|
| `--out FILE` | Write the report (`.md` or `.json`) |
| `--json` | Print the result as JSON |
| `--max-claims N` | Citation spots searched (default 20) |
| `--max-audit N` | Existing citations checked (default 50) |
| `--no-audit` | Do not check existing citations |
| `--suggest-cited` | Also suggest for sentences that already have a citation |
| `--bib FILE` | An extra `.bib` to read |
| `--mode` | Engine: `slots` (default with an index), `pipeline`, `agent` |

## `find`: references for one sentence

```
citescout find "Raft is used for consensus in many storage systems."
citescout find --file sentence.txt --project paper/ --bib found.bib
```

| Option | Meaning |
|---|---|
| `--project PATH` | Your paper (a folder, `.tex` or `.bib`): references already in your bibliography are reused |
| `--bib FILE` | Save the BibTeX of what was found to this file |
| `--k N` | References per claim |
| `--json` | JSON instead of Markdown |
| `--trace FILE` | Write how the result was reached |

## `feedback`

`citescout feedback --request-id … --slot s1 --candidate key --action accept|reject|insert`
records your verdict on a suggestion. It is stored on your machine only.

## `serve`: the extensions' server

```
citescout serve --port 64703        # start the server (127.0.0.1 only)
citescout serve --show-token        # print the token the extensions need
```

## `mcp`

`citescout mcp` runs the MCP server on stdio, for Claude Code, Cursor and VS Code
Copilot.

## `config`

| Command | Meaning |
|---|---|
| `citescout config init` | Creates `env/config.toml` from `env/config.example.toml` (models, keys, GPU server, index) |
| `citescout config check` | Shows which APIs are set and reachable; never prints a key. `--offline` skips the network checks. |

## `session`: what CiteScout remembers per paper

| Command | Meaning |
|---|---|
| `citescout session list` | The papers with a session |
| `citescout session show PAPER` | Spots done, answers reused, your decisions, the summary |
| `citescout session clear PAPER` | Forget a paper |

`PAPER` is the session key, or the paper's folder or main `.tex`.

## `index`: the paper index

Builds and maintains the local index (papers, abstracts, citation links, vectors).
Most users never need these.

| Command | Meaning |
|---|---|
| `index update` | The usual refresh: build, enrich, link, graph, keyword index, embeddings |
| `index build` | Papers table from a DBLP dump |
| `index conf-dates` | The first day of each paper's conference, from the DBLP proceedings titles, into `conf_date`. A publication cutoff (`--before`) uses it where no publication date is on record. Free and local |
| `index import-arxiv` | arXiv CS papers as the preprint tier |
| `index enrich-openalex`, `enrich-s2-batch`, `enrich-usenix`, `s2` | Abstracts, reference lists, citation counts, PDF links |
| `index grobid`, `contexts` | References and citation contexts from PDFs |
| `index resolve`, `external`, `graph`, `authors` | Link references, external works, citation counts and PageRank, author table |
| `index fts`, `contexts-fts`, `embed` | Keyword index and vectors |
| `index fulltext-warm` | Cache full text of priority papers |
| `index stats`, `snapshot`, `export` | Coverage counts, dated copy, the redistributable dataset |

## `eval`: measuring CiteScout

| Command | Meaning |
|---|---|
| `eval whole-prep SRC TEST` | Whole-paper test: `TEST` becomes a copy of the paper `SRC` with every citation removed and the `.bib` emptied, plus `ground_truth.json` (each sentence that had citations, where it is, what the authors cite there). Free. |
| `eval place-check TEST` | Places the authors' own key at every citation site of the test copy and checks it (free) |
| `eval cite-score TEST [--json FILE]` | After `citescout cite TEST`: judges every written citation against the ground truth: `author` (the authors' work, at their bracket), `author, other place` (their work on another clause or name), `linked`, `co cited`, `other`, `unknown`; citations at sentences the authors left uncited are `extra`, with the authors' works and sentences of the paper's own content (roadmap, list introduction, contribution, results; found by rules, with a check line) counted apart. The same work is recognised by index id, DOI, arXiv id, title, another version, or page address (same host and path). `--json` writes each citation's verdict. Places need a ground truth prepared on or after 2026-12-22 |
| `eval whole-run TEST --cond A\|B\|C\|D`, `eval whole-score TEST` | Engine comparisons without writing: A no memory, B paper memory, C session, D session + the engine's own choice |
| `eval slots-run`, `slots-report`, `slots-compare`, `alt-report` | Sentence-level tests |
| `eval build-*`, `run`, `judge`, `label-sheet`, `kappa`, `report` | The earlier benchmark tools |
