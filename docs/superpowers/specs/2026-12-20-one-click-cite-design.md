# One-click citing: design

Date: 2026-12-20. Status: approved.

**Decided by the user (2026-12-20):** one behaviour only, no levels: write every
result the workflow is sure of, including **every** paper rated as supporting an open
claim, at most 10 per spot; the report carries the reasons for the author to review. The command
line takes the file paths to cite and writes directly, with backup, report and undo.
Where this document still speaks of `safe` / `standard` and "at most 3", this decision
replaces it (`slots.auto_cite`, `ScanRequest.auto_cite`).

## What the user wants

Start one action on a paper, from the terminal or with one click in VS Code or
Overleaf. The workflow and agent then go through the chosen sections (never the
abstract). At the end each `\cite{…}` sits at the right place in its sentence and the
`.bib` holds the entries. The existing panels (review a spot, Insert, Reject) stay.

## What exists today

- **Finding:** `citescout scan` (slots mode) analyses every sentence, searches each
  citation spot, and uses the paper memory and the session. It never suggests in the
  abstract (`scan.py`, `ABSTRACT_NOTE`). It writes a report only.
- **Inserting:** only the panels insert, one spot at a time on a click. Their placement
  rules are pure TypeScript functions shared by both extensions
  (`extensions/vscode/src/core/locate.ts`: `locate`, `insertionPoint`, `citePosition`;
  `latex.ts`: `citeEdit`; `overleaf/src/core/cite.ts`: `citeAt`). They find the
  sentence in the current source, put the cite after the spot (before a full stop,
  joining an adjacent `\cite{…}`), and write the BibTeX entry to the chosen `.bib`.
- **Nothing on the command line writes to `.tex` or `.bib`.**

## Evidence that shapes the design

The paused TensorDex run (cold start, a simulated author inserting the **top suggestion
of every `found` spot**) made 10 inserts in its first 39 spots. Checked against the
authors' citations:

| Inserted paper is… | Count |
|---|---|
| the authors' own choice | 2 |
| linked to one (cites it or is cited by it) | 6 |
| often cited together with one | 1 |
| no citation evidence | 1 |

Two were plainly wrong for their sentence (a model-merging paper for "generic
compressors"; a serving-system paper for "LLMs have become…"). One was TensorDex
itself: that bug is fixed (`8d2f154`, the draft's own paper is now excluded when its
title uses a macro).

So **placing a citation is the easy part; choosing which results may be written
without the author looking is the risk.** The same 39 spots had these outcomes:
17 found, 10 "check needed", 6 "needs full text", 5 "needs a non-paper source",
1 nothing found.

## Approaches

**A. The server computes text edits (file, offset, text); every client applies them.**
One placement implementation. But the extensions' editor text can differ from the
uploaded snapshot, which is exactly why their code re-locates sentences; offsets from
the server would be wrong after any edit. Rejected.

**B. Extensions drive the command line.** Impossible for Overleaf (a browser);
VS Code would need the CLI installed next to the server. Rejected.

**C. Split choosing from placing (recommended).**
- **Choosing lives once, in the engine.** Every slot of a scan result carries
  `auto_keys`: the keys the engine would cite there under the chosen level (below),
  possibly none. The command line and both extensions use the same field.
- **Placing stays where the text is.** The extensions apply `auto_keys` with their
  existing insert code (the same path as a click on Insert). The command line gets a
  Python port of the placement rules. A shared file of cases
  (`extensions/shared/placement-cases.json`: text, sentence, spot, key → expected
  text) is run by both pytest and vitest, so the two implementations cannot drift.

## Design

### 1. Which results are written: levels (**Decision 1**)

A spot's result falls into one of these groups, from fields the engine already has
(status, verdict, `identity`, `property_confirmed`, route, never a `refining` result):

| Group | What it is | Example |
|---|---|---|
| **certain** | the key is already in the `.bib` (`reuse_existing`); or a **named thing** whose introducing paper was identified and verified | "BitDelta", "Zstandard" |
| **tool page** | a named tool / dataset / documentation with no paper; the official page from Wikidata or GitHub, written as `@misc` with a URL | "Git LFS", "PostgreSQL" |
| **likely** | an open claim with a `found` result whose top paper the judge rated as supporting it | "prior delta-compression systems…" |
| **uncertain** | check needed, needs full text, weak support, nothing found | — |

Levels:
- `safe`: writes **certain** only.
- `standard`: **certain** + **tool page** + **likely**. For a "likely" spot it writes
  as many papers as the spot asks for but at most 3, each rated as supporting.
- **uncertain** results are never written. They are listed in the report with their
  suggestions, to review in the panel or by hand.

Recommendation: make `standard` the default **only if** the measurement below shows at
least about 70% of what it writes is the authors' choice or a reasonable alternative
(linked / cited together), and `safe` otherwise. The 10 inserts above came from a looser
rule than `standard` (it took the top paper of every `found` spot, whatever the
judge's rating and however the spot was routed), so they are a floor, not the answer.

### 2. The growing bibliography

While the scan runs, each chosen paper is recorded in the paper session as inserted
(the mechanism of test condition D, moved into the engine: `SessionRun(auto_insert=level)`).
Later spots then search around a bibliography that grows, as when an author writes.
Answer reuse is unaffected (inserts are no longer part of the reuse key, `8d2f154`).

### 3. Sections

`--sections "Introduction,Background"` selects top-level sections by title (case and
spacing ignored; a unique prefix is enough; an unknown name is an error that lists the
paper's sections). The scan's `section` field holds the nearest heading (often a
subsection), so each sentence also gets its top-level section (`CiteSentence.top`).
`--only FILE` (exists) selects one file. The abstract is always skipped (already so;
a test pins it).

### 4. Command line: `citescout cite` (**Decision 2**)

```
citescout cite PAPER_DIR_OR_TEX [--sections …] [--only FILE] [--bib FILE]
                                [--level safe|standard] [--dry-run] [--yes]
citescout cite --undo PAPER_DIR
```

1. Plan (free): sentences, estimated cost and time. Asks to confirm unless `--yes`.
   A paper larger than the paid cap is processed section by section, each within the
   cap; the session makes a rerun continue where it stopped (answered spots are free).
2. Scan with the session and automatic inserts at the chosen level.
3. Build the edits with the Python placer: `\cite{key}` after the spot, before a full
   stop, joined to an adjacent cite command. The cite command follows the draft
   (`\citep` if the draft uses natbib's `\citep`, else `\cite`).
4. Write:
   - `.tex` files and the `.bib` are backed up to `PAPER/.citescout/backup/<time>/` first.
   - A file that changed on disk since it was read is not written (reported).
   - Running the command again never cites the same key twice at a spot.
   - **Which `.bib`:** the one the paper's `\bibliography{…}` names. With several, the
     user must pass `--bib` (never chosen for them). With none, `references.bib` is
     created and the report says which line to add to the paper.
5. Report (`PAPER/.citescout/report.md` and on screen): each inserted citation
   (file, line, sentence, paper, why), each spot skipped as uncertain with its
   suggestions, each spot that could not be placed.
6. `--dry-run` does steps 1–3 and prints the changes as a diff; nothing is written.
   `--undo` restores the latest backup.

**Decision 2:** the default is (a) write directly, with backup, report and `--undo`
(recommended: it is the one-command flow asked for, and it is fully reversible), or
(b) show the diff and ask before writing.

### 5. VS Code: "CiteScout: Cite this paper" / "Cite this file"

A command and a panel button. It shows the estimate, runs the scan, then applies
`auto_keys` of every spot with the existing placement code as **one** workspace edit
(one Ctrl+Z undoes everything), and writes the `.bib` entries. The panel then shows
the remaining uncertain spots as cards, as today.

### 6. Overleaf: "Cite this file"

One button in the panel, for the file that is open (Overleaf scans the open file
today; switching files in its editor caused most earlier insert bugs). It runs the
scan, then inserts `auto_keys` spot by spot through the existing Insert path, with a
progress line and a Stop button. The automated Overleaf walkthrough covers it.

### 7. API

- `Slot.auto_keys: list[str]` and `Slot.auto_reason: str` ("certain", "tool page",
  "likely"); `ScanRequest.auto_level: "off" | "safe" | "standard"` (default off: plain
  scans are unchanged).
- A tool page gets a cite key (`PageSuggestion.cite_key`), so it can be in `auto_keys`.

## Measuring it

1. **Placement, free:** for every citation site of TensorDex (65) and LLM-42 (41),
   place the authors' own key into the stripped draft with the Python placer. It must
   land inside the authors' sentence, never inside a comment, math or a command's
   argument, and removing the citations again must give the draft back byte for byte.
2. **Choice, the real question:** run `citescout cite` on the cold-start TensorDex
   draft at `standard`, then score **what was written**: of the inserted citations,
   how many are the authors' choice / linked / cited together / no evidence, per group
   (certain, tool page, likely); and how many of the authors' 108 works were written
   at their sentence. This replaces test conditions A–D as the headline number.
3. **Test hygiene:** the paper under test is excluded (fixed), and papers published
   after it are cut off (`--before`), so nothing leaks from the future.

## Build order

1. Engine: levels, `auto_keys`, automatic inserts in the session, top-level sections.
2. Python placer + shared placement cases; the free placement test.
3. `citescout cite` (plan, write, backup, report, dry-run, undo).
4. Measurement on TensorDex (needs the user's OK for the DeepSeek spend, about $2–3).
5. VS Code command, then the Overleaf button.

## Not included

- Uncertain spots are never written automatically.
- No general web search (blog posts, model pages): listed as not found.
- No rewriting of the author's sentences; only citations are added.
