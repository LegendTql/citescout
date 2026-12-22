# One-click citing: implementation plan

**Goal:** one command (`citescout cite`) or one click (VS Code, Overleaf) runs the whole
workflow on a paper and writes the citations and `.bib` entries, with a report, backup
and rollback.

**Spec:** `docs/superpowers/specs/2026-12-20-one-click-cite-design.md` (approved
2026-12-20: direct write with backup, report file and undo; uncertain results never
written).

**Execution:** native (implemented in this session), tests with every task, commits per
task. Branch `data-index`.

## Global constraints

- Plain scans and Finds are unchanged while `slots.auto_level = "off"` (the default).
- A result is never written when it is `refining`, uncertain (check needed, needs full
  text, nothing found) or rated less than "supports".
- The command never writes a file that changed on disk since it was read, always backs
  up before writing, and never cites the same key twice at one spot.
- With several `.bib` files the user chooses (`--bib`); none is chosen for them.
- No DeepSeek spend without the user's OK (Task 5).

## Review focus

1. A sentence the placer cannot find (macros, line breaks, edited text): skipped and
   reported, never a guessed position.
2. A spot inside math, a comment, a caption or a command argument: the cite must not
   break the LaTeX.
3. A second run on an already cited paper: no duplicate keys, no duplicate `.bib` entries.
4. A `.bib` with no trailing newline, CRLF files, non-UTF-8 bytes: written back intact.
5. `--undo` after two runs: restores the state before the latest run only.

## Tasks

### Task 1: the engine's choice
- `src/citescout/pipeline/auto.py`: `AutoLevel = Literal["off", "safe", "standard"]`,
  `auto_pick(res: SlotResult, level) -> tuple[list[str], str]` (keys, reason in
  `"certain" | "tool page" | "likely" | ""`), `mark_auto(res, level) -> SlotResult`.
  Rules as in the spec; at most `min(3, slot.need_max)` papers for a "likely" spot.
- `SlotResult.auto_keys`, `auto_reason`; `SlotsConfig.auto_level` (default "off").
- `slot_run.with_memory`: results are marked before they reach the session;
  `SessionRun._record` records the chosen index papers as inserted.
- API: `Slot.auto_keys`, `Slot.auto_reason`, `ScanRequest.auto_level`,
  `PageSuggestion.cite_key`. Regenerate schema and TS types.
- The whole-paper test's condition D becomes "session + auto_level standard".
- Tests: each group and level; refining and weak results never chosen; inserts recorded.

### Task 2: top-level sections
- `CiteSentence.top` (the enclosing `\section` title); `plan_scan(sections=[...])`
  keeps sentences whose top-level section matches (case/space-insensitive, unique
  prefix); unknown name: `ValueError` listing the sections. Abstract test.

### Task 3: the Python placer
- `src/citescout/place.py`: `locate(text, sentence, line) -> (start, end) | None`,
  `spot_span(...)`, `insertion_point(text, span) -> int`,
  `cite_edit(text, at, key, command) -> Edit | None` (joins an adjacent cite command,
  moves before `.,;`, returns None when the key is already there).
- `extensions/shared/placement-cases.json` run by pytest and vitest.
- `citescout eval place-check OUT`: the free round trip on a whole-paper test folder
  (place every gold key; inside the authors' sentence; stripping gives the draft back).

### Task 4: `citescout cite`
- `src/citescout/apply.py`: `plan_edits(report, files, bib) -> Edits`,
  `write(edits, root)` (backup to `.citescout/backup/<time>/`, changed-on-disk check,
  atomic writes), `undo(root)`, `report_md(...)`.
- CLI `cite` with `--sections --only --bib --level --dry-run --yes --undo`; cost
  estimate and confirmation; section-by-section within the paid cap.
- Tests: end to end on a small project with a fake engine; review-focus cases.

### Task 5: measurement (needs the user's OK)
- `citescout cite` on the cold-start TensorDex draft; `eval whole-score` gains "what
  was written" per group; `--before` cutoff.

### Task 6: VS Code "Cite this paper / file"
### Task 7: Overleaf "Cite this file" + the automated walkthrough
