# Phase 1 (local paper index) — rulings and deferred findings

Plan: `docs/superpowers/plans/2026-12-11-phase1-local-index.md` · commits ad945da..fb91ff0 on `data-index`.
Each ruling: what was decided — why — what it costs if wrong.

## Rulings
- **R1 / R1'** Implementers never run steps against the live database; the controller runs the real-data steps in the background after review — hours-long runs beside running crawlers — real-data numbers arrive after the code.
- **R2** Unit tests use tmp_path databases only; anything touching `data/index/papers.sqlite` is a live test — background jobs write it — none.
- **R3** `title_key("Müller: A &amp; B") == "mullerab"` (plan typo "mulleranb") — none.
- **R4** Lint/format rules apply to `src/` and `tests/`; prototype `scripts/index/*.py` (running jobs) are not reformatted — lint debt in `scripts/` until they are retired.
- **R5** LaTeX ligatures (`{\aa}`, `{\o}`, `{\ss}`, `{\ae}`, `{\oe}`) map to unidecode of their literal characters, so `{\aa}` = "a" like `å` — none.
- **R6 → R7** OpenAlex HTTP 400s were "Request URL too long" (> 8,190 bytes), not transient: batches are bounded by ≤ 100 DOIs and ≤ 7,500 URL bytes; a "too long" 400 splits the batch; any other 400 raises. The prototype job was patched the same way — none.
- **R8** Semantic Scholar title lookups default to the ~8.7k no-DOI USENIX papers (~3 h at 1.1 s/request); `--all` widens to ~180k no-DOI papers — those lack citation counts until a widened run.
- **Parked (final review)** References inserted by `link-openalex`/`external` stay unresolved until the next `resolve`; the controller runs `resolve` after them; `update` should call `resolve` after `external` (Phase 2 housekeeping) — edges missing until the next resolve.

## Live checks by the controller
- Only 21 of ~7,400 FAST/OSDI/NSDI/ATC/Security papers had an OpenAlex id before C1's fix.
- OpenAlex sources exist for all five USENIX venues (FAST S4306418422, OSDI S4306420647, NSDI S4306420602, ATC S4306421113, Security S4306421123) but list only part of each venue (e.g. FAST 318 vs 608 in DBLP).
- Real run 1: title keys 2,543,074 rows / 63 s; resolve: 4,107,265 by OpenAlex id, 112 by DOI, 7,228 by title, 8,756,426 unresolved / 45 s; graph 20 s; FTS 2,435,408 docs / 24 s.

## Deferred minor findings (not fixed; triaged "can wait" by the final review)
- T1/T2: ligatures `{\l}`, `{\SS}`; `test_cwd_restored` weak; `recompute_title_keys` fetchall; stale-row delete in one transaction (ids can be reused after deletes — matters once `update` runs monthly).
- T3: loose budget test; key-leak test covers 403 only.
- T4: page without a PDF link resets the pdf variable; status-0 failures stored permanently (`http0`, `error:0`) — reset them before a retry pass; GROBID header non-200 ignored; OSError aborts the GROBID pool (resumable).
- T5: GROBID title pass rescans unresolved rows; only `https://doi.org/` stripped.
- T6: `node_scores` delete-then-refill window; self-loops via `x:`; `graph_edges` view unused.
- T7: NULL-year papers excluded by year filters; weak special-character assertions; venue weight 0.5.
- T8: scalar query error; cancelled tasks not awaited; "interrupt_safe" test doesn't interrupt.
- T9: S2 stats lack an error count; Retry-After honoured only on 429.
- T10: weak stats assertion; `except ImportError` can hide a real import bug behind the install hint.
- Final review out of scope: the `refs` UNIQUE constraint with nullable columns never de-duplicates (counts inflated; queries use DISTINCT); `openalex_id` is 1:1, so a second OpenAlex work for the same paper stays external.
