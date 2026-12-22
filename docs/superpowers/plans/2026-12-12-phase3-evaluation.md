# Phase 3 — Large-Scale Evaluation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Measure CiteScout on real CCF-A systems papers (paper-level and sentence-level), with leakage control, a calibrated LLM judge, a fabricated-reference rate and one ablation table.

**Architecture:** A new package `citescout.evaluation` with one data type (`EvalItem`), three dataset builders (topic cases, paper-level from the index's `refs`, sentence-level from arXiv LaTeX), a resumable runner that calls `find_citations` once per (config, item), an existence audit plus an LLM-only baseline, an independent judge with a human-labelling sheet and Cohen's kappa, and a report. Everything is driven by `citescout eval …` commands; results go to `data/eval/<run>/` (gitignored).

**Tech Stack:** Python ≥ 3.11, typer, pydantic, httpx (already dependencies); SQLite index; DeepSeek through the existing `LLM` client. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-11-local-index-agentic-retrieval-design.md` §8 (Evaluation), details in `docs/superpowers/specs/2026-12-11-citation-agent-design.md` §7, re-plan `docs/superpowers/decisions/2026-12-12-replan.md`.

## Global Constraints

- Every evaluated item runs with `published_before` = the source paper's publication date (`pub_date`, else 1 January of `year`), `exclude` = the paper's node, `exclude_keys` = its lowercase DOI and `title_key(title)` (spec v1 §7.2).
- Held-out split: an item is `heldout` when its source paper's date is on or after `Settings.eval.heldout_after` (default `2025-07-01`), else `seen`; every metric is reported per split and overall.
- Ground truth references are index nodes (`p:<id>` for papers, `x:<openalex id>` for external works) plus their match keys (lowercase DOI, `title_key`); a recommendation counts as a hit when its node, DOI or title key equals a truth entry.
- Only recommendations returned by `find_citations` (i.e. after the existence gate) are scored; nothing is re-ranked or filtered by the evaluation.
- Metrics: Recall@5/10/20, MRR, precision@10 (truth hits + judge-approved), fabricated-reference rate, tokens, wall seconds and estimated cost per claim (spec v2 §8, v1 §7.3).
- Network politeness: arXiv e-print downloads at most 1 request per 3 seconds with a descriptive User-Agent; no API key is ever logged, printed or put in a URL that is logged.
- Tests run offline (fixtures and fakes, no network, no paid model); `uv run pytest -q` and `uv run ruff check src tests && uv run ruff format --check src tests` stay clean.
- Runs are resumable: results are appended one JSON line per (config, item); a rerun skips pairs already present.
- Sampling is deterministic (`seed`, default 13).
- Deferred (not in this plan): external benchmarks CiteME / LitSearch (spec v1 §7.5, stretch); "verification honesty" for full-text claims (needs the full-text reader, Phase 3b); the open-access-PDF fallback for sentence ground truth (v1 §7.1) — added only if arXiv yields fewer than 150 usable sentences.

## Review Focus

1. LaTeX that hides its cites (custom macros like `\newcommand{\citeme}{\cite}`, `\cite[p.~3]{a,b}`, `\citep*`, cites split across lines) — every key must still be found, and the sentence text must contain no LaTeX commands. → Task 4 test `test_cite_variants`.
2. A truth reference that is the evaluated paper itself or published after it (self-citation of a preprint, "to appear") — it must be dropped from the truth set, otherwise recall is capped wrongly. → Task 3 test `test_truth_excludes_self_and_later` and Task 5 test `test_sentence_truth_respects_cutoff`.
3. A rerun after a crash mid-file — no duplicated or half-written result lines, and finished pairs are not re-run. → Task 6 test `test_resume_skips_done_and_ignores_partial_line`.
4. An item whose `find_citations` raises (LLM error, paid-claims cap) — the run continues, the pair is recorded with `error`, and the report counts it as zero recall, not as missing. → Task 6 test `test_error_rows_count_as_zero`.
5. Labelling sheet bias — the sheet the user fills must not reveal the judge's label or whether the paper was in the truth set. → Task 8 test `test_label_sheet_hides_labels`.

---

### Task 1: Evaluation core — `EvalItem`, matching and metrics

**Files:**
- Create: `src/citescout/evaluation/__init__.py`, `src/citescout/evaluation/items.py`, `src/citescout/evaluation/score.py`
- Modify: `src/citescout/config.py` (add `EvalConfig`, `Settings.eval`)
- Test: `tests/test_eval_score.py`

**Interfaces:**
- Produces:
  - `class TruthRef(BaseModel)`: `node: str | None`, `doi: str | None`, `key: str` (title_key), `title: str`.
  - `class EvalItem(BaseModel)`: `id: str`, `kind: Literal["topic", "paper", "sentence"]`, `text: str`, `truth: list[TruthRef]`, `published_before: date | None`, `exclude: list[str]`, `exclude_keys: list[str]`, `split: Literal["seen", "heldout", "none"]`, `source: dict` (free metadata: paper id, venue, year, arxiv, unresolved count).
  - `load_items(path: Path) -> list[EvalItem]` / `save_items(items, path)` (JSONL).
  - `class RecRow(BaseModel)`: `node: str | None`, `doi: str | None`, `key: str`, `title: str`, `verdict: str`, `index_id: int | None`.
  - `rec_row(rec: Recommendation) -> RecRow` (node via `citescout.index.graph.node_of`, key via `title_key`).
  - `hit_ranks(item: EvalItem, recs: list[RecRow]) -> list[int]` — 1-based ranks of recommendations that hit a truth entry (each truth entry counted once).
  - `recall_at(item, recs, k) -> float` (hits within top k / len(truth); 0.0 when truth is empty), `mrr(item, recs) -> float`.
  - `class EvalConfig(BaseModel)`: `heldout_after: date = date(2025, 7, 1)`, `price_per_mtok_in: float = 0.27`, `price_per_mtok_out: float = 1.10`, `judge_concurrency: int = 4`.
  - `topic_items_from_bench(cases: list[dict]) -> list[EvalItem]` — converts `tests/regression/bench/*.json` cases (truth by title key only, `split="none"`, no cutoff).

- [ ] **Step 1: Write the failing tests** (`tests/test_eval_score.py`)

```python
def test_hit_by_node_doi_or_title_key_counts_each_truth_once():
    item = EvalItem(id="i", kind="paper", text="t", split="seen", published_before=None,
                    exclude=[], exclude_keys=[], source={},
                    truth=[TruthRef(node="p:1", doi=None, key="a", title="A"),
                           TruthRef(node=None, doi="10.1/x", key="b", title="B"),
                           TruthRef(node=None, doi=None, key="c", title="C")])
    recs = [RecRow(node="p:9", doi=None, key="zz", title="Z", verdict="supports", index_id=9),
            RecRow(node="p:1", doi=None, key="a", title="A", verdict="supports", index_id=1),
            RecRow(node=None, doi="10.1/x", key="other", title="B'", verdict="partial", index_id=None),
            RecRow(node="p:7", doi=None, key="c", title="C", verdict="supports", index_id=7),
            RecRow(node="p:1", doi=None, key="a", title="A dup", verdict="supports", index_id=1)]
    assert hit_ranks(item, recs) == [2, 3, 4]
    assert recall_at(item, recs, 3) == 2 / 3
    assert recall_at(item, recs, 10) == 1.0
    assert mrr(item, recs) == 0.5

def test_empty_truth_gives_zero_not_error():
    item = EvalItem(id="i", kind="paper", text="t", truth=[], split="none",
                    published_before=None, exclude=[], exclude_keys=[], source={})
    assert recall_at(item, [], 10) == 0.0 and mrr(item, []) == 0.0

def test_topic_items_from_bench_uses_title_keys():
    items = topic_items_from_bench([{"name": "c", "input": "x",
                                     "papers": [{"title": "LIRS: An Efficient ..."}]}])
    assert items[0].kind == "topic" and items[0].truth[0].key == title_key("LIRS: An Efficient ...")

def test_eval_config_defaults():
    assert Settings().eval.heldout_after == date(2025, 7, 1)
```

- [ ] **Step 2: Run** `uv run pytest tests/test_eval_score.py -q` — expected: FAIL (module missing).
- [ ] **Step 3: Implement** the types and functions above. DOIs compare lowercase; a truth entry matches a recommendation on node, else DOI, else title key.
- [ ] **Step 4: Run** `uv run pytest -q` — expected: all pass.
- [ ] **Step 5: Commit** `feat(eval): EvalItem, truth matching and recall/MRR`

---

### Task 2: `arxiv_id` in the index

**Files:**
- Modify: `src/citescout/index/db.py` (schema column list + `row_to_paper`), `scripts/index/apply_bulk_sources.py`
- Test: `tests/test_index_db.py` (add tests)

**Interfaces:**
- Produces: column `papers.arxiv_id TEXT` (added by `ensure_schema` on existing databases); `row_to_paper` fills `Paper.arxiv_id`; `apply_bulk_sources.py s2 … --apply` writes `arxiv_id` from S2 `externalids.ArXiv` where empty, and `arxiv … --apply` writes the matched arXiv id where empty (both after the same title checks the abstract import uses).

- [ ] **Step 1: Write the failing tests**

```python
def test_ensure_schema_adds_arxiv_id_to_old_db(tmp_path):
    db = sqlite3.connect(tmp_path / "old.sqlite")
    db.execute("CREATE TABLE papers (id INTEGER PRIMARY KEY, title TEXT)")
    ensure_schema(db)
    assert "arxiv_id" in {r[1] for r in db.execute("PRAGMA table_info(papers)")}

def test_row_to_paper_reads_arxiv_id(tiny_index_db):
    tiny_index_db.execute("UPDATE papers SET arxiv_id='2301.00001' WHERE id=1")
    row = tiny_index_db.execute("SELECT * FROM papers WHERE id=1").fetchone()
    assert row_to_paper(row).arxiv_id == "2301.00001"
```

(Use the existing index-db fixture in `tests/conftest.py`; if its name differs, use that one.)

- [ ] **Step 2: Run** — expected FAIL.
- [ ] **Step 3: Implement**; in `apply_bulk_sources.py` keep the existing never-overwrite rule (`WHERE arxiv_id IS NULL`).
- [ ] **Step 4: Run** `uv run pytest -q` — expected PASS.
- [ ] **Step 5: Commit** `feat(index): arxiv_id column, filled by the bulk-source import`

---

### Task 3: Paper-level dataset builder

**Files:**
- Create: `src/citescout/evaluation/papers.py`
- Test: `tests/test_eval_papers.py`

**Interfaces:**
- Consumes: Task 1 types; `citescout.index.db.title_key`; the index tables `papers`, `refs` (`citing`, `cited_paper`, `cited_openalex`, `cited_doi`), `external_works` (`openalex_id`, `title`, `year`, `doi`).
- Produces: `build_paper_items(db: sqlite3.Connection, *, venues: list[str], years: tuple[int, int], n: int, seed: int, heldout_after: date, min_truth: int = 10) -> list[EvalItem]`.
  - Source papers: `main_track=1`, `non_paper=0`, `venue_abbr IN venues`, `year` in range, with an abstract; sampled with `random.Random(seed)`, half `heldout` and half `seen` when both exist.
  - `text` = `title + ". " + abstract`; `kind="paper"`.
  - Truth = resolved references: `cited_paper` → `p:<id>` (title/DOI from `papers`), else `cited_openalex` present in `external_works` → `x:<id>`. Unresolved references are counted in `source["unresolved"]`, not used.
  - Drop truth entries that are the paper itself or whose date is on/after the paper's `published_before`; skip papers with fewer than `min_truth` truth entries.
  - `source` = `{paper_id, venue, year, refs_total, unresolved}`.
- CLI: `citescout eval build-papers --venues SOSP --venues OSDI … --years 2022 2026 --n 60 --out data/eval/papers.jsonl` (registered on a new `eval_app` typer in `src/citescout/evaluation/cli.py`, added to `citescout.cli.app` as `eval`).
- Test fixture `small_db` (in `tests/conftest.py`, reused by Tasks 5, 7, 8): an `ensure_schema` database with papers 1 "Paper One" (SOSP, 2023, `pub_date` 2023-10-23, DOI `10.1/one`, abstract, `arxiv_id` `2310.00001`), 2 "The LRU-K Page Replacement Algorithm for Database Disk Buffering" (SIGMOD, 1993), 3 "SIEVE is Simpler than LRU: an Efficient Turn-Key Eviction Algorithm for Web Caches" (NSDI, `pub_date` 2024-04-16), 4 "ARC: A Self-Tuning, Low Overhead Replacement Cache" (FAST, 2003, DOI `10.5555/1090694.1090708`); external work `W100` "A study of replacement algorithms for a virtual-storage computer" (1966); refs from paper 1 → 1 (self), 2, 3, `W100`, and one unresolved DOI. The Task 4 fixtures (`refs.bib`: keys `lruk`, `arc`, `sieve`, `belady`, `twoq` with those titles, `twoq` matching nothing; `main.bbl`: key `lirs`, title starting "LIRS", matching nothing) are written to resolve against this database.

- [ ] **Step 1: Write the failing tests** (build a small SQLite with `ensure_schema` and insert rows)

```python
def test_truth_resolves_papers_and_external_works(small_db):
    items = build_paper_items(small_db, venues=["SOSP"], years=(2020, 2026), n=5, seed=13,
                              heldout_after=date(2025, 7, 1), min_truth=1)
    it = next(i for i in items if i.source["paper_id"] == 1)
    assert {t.node for t in it.truth} == {"p:2", "x:W100"}
    assert it.source["unresolved"] == 1
    assert it.exclude == ["p:1"] and title_key("Paper One") in it.exclude_keys

def test_truth_excludes_self_and_later(small_db):
    # paper 1 (2023) cites itself and paper 3 (2024)
    it = build_paper_items(small_db, venues=["SOSP"], years=(2020, 2026), n=5, seed=13,
                           heldout_after=date(2025, 7, 1), min_truth=1)[0]
    assert "p:1" not in {t.node for t in it.truth} and "p:3" not in {t.node for t in it.truth}

def test_split_and_min_truth(small_db):
    items = build_paper_items(small_db, venues=["SOSP"], years=(2020, 2026), n=5, seed=13,
                              heldout_after=date(2025, 7, 1), min_truth=2)
    assert all(len(i.truth) >= 2 for i in items)
    assert {i.split for i in items} <= {"seen", "heldout"}
```

- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** `uv run pytest -q` — PASS.
- [ ] **Step 5: Commit** `feat(eval): paper-level dataset from the index's reference lists`

---

### Task 4: LaTeX citation-sentence extraction (pure functions)

**Files:**
- Create: `src/citescout/evaluation/latex.py`
- Test: `tests/test_eval_latex.py`, fixtures under `tests/fixtures/latex/` (a tiny multi-file project with `main.tex`, `sections/related.tex`, `refs.bib`, `main.bbl`)

**Interfaces:**
- Produces:
  - `find_main_tex(files: dict[str, str]) -> str | None` — the file with `\documentclass` and `\begin{document}` (largest if several).
  - `flatten(files: dict[str, str], main: str) -> str` — inlines `\input{}`/`\include{}` (with or without `.tex`, max depth 10), strips `%` comments (not `\%`).
  - `class CiteSentence(NamedTuple)`: `text: str` (plain text, cite commands removed), `keys: list[str]`, `section: str` (nearest `\section`/`\subsection` title, lowercase).
  - `citation_sentences(tex: str) -> list[CiteSentence]` — body after `\begin{document}`; recognises `\cite`, `\citep`, `\citet`, `\citealp`, `\autocite`, `\parencite`, `\textcite` (with `*` and optional `[...]` arguments) and one level of user macros defined as `\newcommand{\x}{\cite}`; splits sentences on `. `, `? `, `! ` outside braces; plain text drops remaining commands but keeps their text arguments for `\emph`, `\textit`, `\textbf`; strips math.
  - `parse_bib(bib: str) -> dict[str, dict]` — key → `{"title", "doi", "year", "eprint"}` (braces removed); `parse_bbl(bbl: str) -> dict[str, dict]` — `\bibitem` key → `{"title"}` (the longest `\newblock` segment, or the text between the first two periods).

- [ ] **Step 1: Write the failing tests**

```python
def test_flatten_inlines_inputs_and_strips_comments(latex_files):
    tex = flatten(latex_files, find_main_tex(latex_files))
    assert "Related Work" in tex and "% secret" not in tex and r"50\%" in tex

def test_cite_variants():
    tex = (r"\newcommand{\citeme}{\cite}\begin{document}\section{Related Work}"
           r"LRU-K improves LRU~\cite[p.~3]{lruk,twoq}. ARC adapts \citep*{arc}."
           "\nCLOCK-Pro \\citet{clockpro}\n and LIRS \\citeme{lirs} are related.\\end{document}")
    s = citation_sentences(tex)
    assert [x.keys for x in s] == [["lruk", "twoq"], ["arc"], ["clockpro", "lirs"]]
    assert all("\\" not in x.text for x in s) and s[0].section == "related work"

def test_parse_bib_and_bbl(latex_files):
    bib = parse_bib(latex_files["refs.bib"]); bbl = parse_bbl(latex_files["main.bbl"])
    assert bib["arc"]["title"] == "ARC: A Self-Tuning, Low Overhead Replacement Cache"
    assert bib["arc"]["doi"] == "10.5555/1090694.1090708"
    assert bbl["lirs"]["title"].startswith("LIRS")
```

- [ ] **Step 2: Run** — FAIL. **Step 3: Implement** (regex-based; no LaTeX engine). **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `feat(eval): extract citation sentences and bibliographies from LaTeX`

---

### Task 5: Sentence-level dataset builder (arXiv sources → `EvalItem`s)

**Files:**
- Create: `src/citescout/evaluation/sentences.py`
- Modify: `src/citescout/evaluation/cli.py` (command `build-sentences`)
- Test: `tests/test_eval_sentences.py`

**Interfaces:**
- Consumes: Task 1 types, Task 2 `papers.arxiv_id`, Task 4 functions, `title_key`.
- Produces:
  - `async def fetch_source(arxiv_id: str, client: httpx.AsyncClient, cache_dir: Path) -> dict[str, str] | None` — GET `https://arxiv.org/e-print/<id>`; handles a gzipped tarball or a single gzipped `.tex`; keeps `.tex/.bib/.bbl` members only (path traversal-safe names); caches the raw download in `cache_dir`; returns None on 404 or a PDF-only source. Callers space requests ≥ 3 s.
  - `resolve_key(entry: dict, db) -> TruthRef | None` — DOI → paper or external work; else `title_key(title)` → `papers.title` key, else `external_works.title` key; None when unresolved.
  - `build_sentence_items(db, sources: dict[int, dict[str, str]], *, heldout_after: date, per_paper: int = 10, min_resolved: float = 0.5, seed: int = 13) -> list[EvalItem]` — for each source paper: main file, flatten, sentences; a sentence is kept when ≥ 1 key resolves and resolved/total ≥ `min_resolved`; sentences in sections whose title contains `related`, `background` or `motivation` are preferred, then the rest, sampled to `per_paper`; `text` = the sentence; truth excludes the paper itself and references dated on/after its cutoff; `source` = `{paper_id, arxiv, section, keys_total, keys_resolved}`.
- CLI: `citescout eval build-sentences --venues … --years 2022 2026 --papers 40 --out data/eval/sentences.jsonl --cache data/eval/arxiv-src` (selects papers with `arxiv_id`, half held-out when possible, downloads politely, builds items).

- [ ] **Step 1: Write the failing tests** (fake db with the four fixture references; `sources` built from the Task 4 fixtures — no network)

```python
def test_sentence_items_resolve_keys_and_set_cutoff(small_db, latex_files):
    items = build_sentence_items(small_db, {1: latex_files}, heldout_after=date(2025, 7, 1))
    assert items and all(i.kind == "sentence" and i.truth for i in items)
    assert items[0].published_before == date(2023, 10, 23)
    assert items[0].source["section"] == "related work"

def test_sentence_truth_respects_cutoff(small_db, latex_files):
    items = build_sentence_items(small_db, {1: latex_files}, heldout_after=date(2025, 7, 1))
    assert all(t.node != "p:3" for i in items for t in i.truth)   # p:3 is dated after paper 1

def test_low_resolution_sentences_dropped(small_db, latex_files):
    items = build_sentence_items(small_db, {1: latex_files}, heldout_after=date(2025, 7, 1),
                                 min_resolved=1.0)
    assert all(i.source["keys_resolved"] == i.source["keys_total"] for i in items)

def test_fetch_source_rejects_path_traversal(tmp_path):
    # tarball member "../evil.tex" must be skipped (use httpx.MockTransport)
    ...
```

(The last test builds a tar.gz in memory with members `../evil.tex` and `main.tex`, serves it via `httpx.MockTransport`, and asserts the result has only `main.tex`.)

- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `feat(eval): sentence-level dataset from arXiv LaTeX sources`

---

### Task 6: Resumable evaluation runner and ablation presets

**Files:**
- Create: `src/citescout/evaluation/runner.py`
- Modify: `src/citescout/evaluation/cli.py` (command `run`)
- Test: `tests/test_eval_runner.py`

**Interfaces:**
- Consumes: Task 1 types; `find_citations(text, deps, settings, published_before=…, mode=…, exclude=…, exclude_keys=…)`; `AblationConfig`.
- Produces:
  - `PRESETS: dict[str, tuple[Mode, dict]]` — exactly:
    - `"A0-web"`: `("web", {})`
    - `"A1-keyword"`: `("pipeline", {use_vectors: False, use_graph: False, use_reranker: False, use_claim_types: False, use_closure: False})`
    - `"A2-+vectors"`: A1 with `use_vectors: True`
    - `"A3-+graph"`: A2 with `use_graph: True`
    - `"A4-+reranker"`: A3 with `use_reranker: True`
    - `"A5-+claimtypes"`: A4 with `use_claim_types: True`
    - `"A6-pipeline"`: `("pipeline", {})` (all on)
    - `"B-agent"`: `("agent", {})`
    - `"B-agent-noselfcheck"`: `("agent", {use_selfcheck: False})`
  - `class ResultRow(BaseModel)`: `config`, `item_id`, `kind`, `split`, `recs: list[RecRow]`, `hits: list[int]`, `tokens: int`, `seconds: float`, `steps: int` (Crawler steps, 0 outside agent mode), `stop: str`, `dropped_by_gate: int`, `error: str | None`.
  - `async def run_eval(items: list[EvalItem], configs: list[str], find: Callable[[EvalItem, str], Awaitable[list[ClaimResult]]], out: Path, concurrency: int = 4) -> list[ResultRow]` — appends each finished row to `out / "results.jsonl"` (one line, flushed, under a lock); on start reads that file, ignores a trailing partial line, and skips (config, item) pairs already present; exceptions become rows with `error` and empty `recs`.
  - `make_find(settings, deps) -> Callable` — applies the preset's `AblationConfig` via `settings.model_copy(update={"ablation": …})` and the item's cutoff/exclusions, concatenates recommendations of all claims in order.
- CLI: `citescout eval run --dataset data/eval/sentences.jsonl --configs A1-keyword --configs A6-pipeline … --limit 100 --out data/eval/run-<name>`.

- [ ] **Step 1: Write the failing tests** (fake `find`, no network)

```python
async def test_runner_passes_cutoff_and_exclusions(tmp_path):
    seen = []
    async def find(item, config): seen.append((item.published_before, item.exclude)); return []
    await run_eval([item_with_cutoff], ["A6-pipeline"], find, tmp_path)
    assert seen == [(date(2023, 10, 23), ["p:1"])]

async def test_resume_skips_done_and_ignores_partial_line(tmp_path):
    (tmp_path / "results.jsonl").write_text(done_row_json + "\n" + '{"config": "A6-pip')
    calls = []
    async def find(item, config): calls.append((item.id, config)); return []
    rows = await run_eval([item_a, item_b], ["A6-pipeline"], find, tmp_path)
    assert calls == [("b", "A6-pipeline")]
    assert sum(1 for _ in open(tmp_path / "results.jsonl")) == 2   # partial line replaced

async def test_error_rows_count_as_zero(tmp_path):
    async def find(item, config): raise RuntimeError("LLM down")
    rows = await run_eval([item_a], ["A6-pipeline"], find, tmp_path)
    assert rows[0].error == "RuntimeError: LLM down" and rows[0].hits == []

def test_presets_are_cumulative():
    assert PRESETS["A3-+graph"][1] == {"use_vectors": True, "use_graph": True, "use_reranker": False,
                                       "use_claim_types": False, "use_closure": False}
```

- [ ] **Step 2: Run** — FAIL. **Step 3: Implement** (rewrite the file without the partial line before appending). **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `feat(eval): resumable runner with ablation presets`

---

### Task 7: Existence audit and the LLM-only baseline (fabricated-reference rate)

**Files:**
- Create: `src/citescout/evaluation/fabrication.py`
- Modify: `src/citescout/evaluation/runner.py` (preset `"L0-llm-only"`), `cli.py`
- Test: `tests/test_eval_fabrication.py`

**Interfaces:**
- Produces:
  - `class Proposed(BaseModel)`: `title: str`, `authors: list[str] = []`, `year: int | None = None`, `venue: str | None = None`.
  - `async def llm_only(text: str, llm: LLM, k: int = 10) -> list[Proposed]` — one JSON-mode call: "List up to k published papers that should be cited for this sentence" (title, authors, year, venue); no tools, no search.
  - `async def exists(p: Proposed, db, openalex) -> bool` — True when `title_key(title)` is in `papers` or `external_works`, else when an OpenAlex title search returns a work with the same title key (or ≥ 0.9 similarity) and year within ±1.
  - `async def audit_rows(rows: list[ResultRow], db, openalex) -> dict[str, float]` — for every row, the share of recommendations whose index node / DOI / title key exists (CiteScout configs must give 1.0); returns `{config: fabricated_rate}`.
  - `make_llm_only_find(llm, db, openalex) -> Callable[[EvalItem, str], Awaitable[list[RecRow]]]` — the `find` used for preset `"L0-llm-only"` (the runner accepts a `find` that returns either `ClaimResult`s or `RecRow`s).
  - Preset `"L0-llm-only"`: runner calls `llm_only`, then `exists` on each proposal; `RecRow.verdict` is `"exists"` or `"fabricated"`; hits scored like any config.

- [ ] **Step 1: Write the failing tests** (fake LLM and fake OpenAlex)

```python
async def test_exists_by_index_title_or_openalex(small_db):
    oa = FakeOpenAlex({"Real Paper Elsewhere": 2019})
    assert await exists(Proposed(title="Paper One"), small_db, oa)
    assert await exists(Proposed(title="Real Paper Elsewhere", year=2019), small_db, oa)
    assert not await exists(Proposed(title="A Paper That Was Never Written", year=2020), small_db, oa)

async def test_llm_only_rows_mark_fabricated(tmp_path, small_db):
    llm = FakeLLM([{"title": "Paper One"}, {"title": "Invented Systems Paper"}])
    rows = await run_eval([item_a], ["L0-llm-only"], make_llm_only_find(llm, small_db, FakeOpenAlex({})), tmp_path)
    assert [r.verdict for r in rows[0].recs] == ["exists", "fabricated"]
```

- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `feat(eval): existence audit and LLM-only baseline for the fabricated-reference rate`

---

### Task 8: Independent judge, labelling sheet and Cohen's kappa

**Files:**
- Create: `src/citescout/evaluation/judge.py`
- Modify: `cli.py` (commands `judge`, `label-sheet`, `kappa`)
- Test: `tests/test_eval_judge.py`

**Interfaces:**
- Produces:
  - `JUDGE_PROMPT` — different wording from the pipeline judge: "A writer wants to cite a paper for this sentence. Given the paper's title and abstract, is it an appropriate citation? Answer yes, partial or no, with a one-sentence reason." (JSON: `label`, `reason`).
  - `async def judge_rows(rows, items, db, llm, concurrency=4) -> dict[tuple[str, str], str]` — labels every recommendation in the top 10 that is **not** a truth hit, keyed by `(item_id, node or doi or key)`; cached in `out/judge.jsonl` (resumable; each pair judged once across configs).
  - `precision_at(row, labels, k=10) -> float` — (truth hits + `yes` + 0.5·`partial`) / min(k, len(recs)); 0.0 for an empty list.
  - `export_label_sheet(labels, items, rows, n=100, seed=13, path=…)` — CSV with columns `id, sentence, paper_title, paper_abstract, human_label` (empty); samples evenly from truth hits and judged non-hits; writes a private answer file `labels_key.json` alongside; the CSV contains no judge label and no hit flag.
  - `cohen_kappa(a: list[str], b: list[str]) -> float`; `kappa_report(sheet_csv, key_json) -> dict` — 3-class kappa (yes/partial/no) and binary kappa (yes+partial vs no), plus raw agreement; truth hits count as judge label `yes`.

- [ ] **Step 1: Write the failing tests**

```python
def test_cohen_kappa_known_values():
    assert cohen_kappa(["y", "y", "n", "n"], ["y", "y", "n", "n"]) == 1.0
    assert round(cohen_kappa(["y", "y", "n", "n"], ["y", "n", "y", "n"]), 3) == 0.0

def test_precision_counts_partial_as_half():
    assert precision_at(row_with(hits=[1], recs=4), {("i", "p:8"): "yes", ("i", "p:9"): "partial"}, 10) \
        == (1 + 1 + 0.5) / 4

def test_label_sheet_hides_labels(tmp_path):
    export_label_sheet(labels, items, rows, n=4, seed=13, path=tmp_path / "sheet.csv")
    header = (tmp_path / "sheet.csv").read_text().splitlines()[0]
    assert header == "id,sentence,paper_title,paper_abstract,human_label"
    assert (tmp_path / "labels_key.json").exists()

async def test_judge_rows_skips_hits_and_caches(tmp_path):
    llm = CountingFakeLLM(label="no")
    await judge_rows(rows, items, small_db, llm); await judge_rows(rows, items, small_db, llm)
    assert llm.calls == number_of_non_hit_recs_in_top10
```

- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `feat(eval): independent judge, labelling sheet and Cohen's kappa`

---

### Task 9: Report and documentation

**Files:**
- Create: `src/citescout/evaluation/report.py`, `docs/eval/README.md`
- Modify: `cli.py` (command `report`)
- Test: `tests/test_eval_report.py`

**Interfaces:**
- Produces: `render_report(rows: list[ResultRow], items: list[EvalItem], labels: dict, fabricated: dict[str, float], cfg: EvalConfig) -> str` — one Markdown table per item kind; rows = configs in `PRESETS` order (plus `L0-llm-only` first when present); columns `n, R@5, R@10, R@20, MRR, P@10, fabricated %, steps/claim, tokens/claim, $/claim, s/claim, errors`; each table repeated for `seen` and `heldout` when both exist. `$/claim` uses `EvalConfig` prices with tokens split 85 % input / 15 % output (stated in a footnote).
- `docs/eval/README.md`: how to build the datasets, run, judge, label, compute kappa and report; the leakage rules; the cost of a full run.

- [ ] **Step 1: Write the failing test**

```python
def test_report_has_one_row_per_config_and_split_sections():
    md = render_report(rows_two_configs_two_splits, items, {}, {"A6-pipeline": 0.0}, EvalConfig())
    assert "| A1-keyword |" in md and "| A6-pipeline |" in md
    assert "seen" in md and "heldout" in md
    assert md.index("A1-keyword") < md.index("A6-pipeline")
```

- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `feat(eval): report table and evaluation guide`

---

### Task 10: First real evaluation run (live, by the controller)

Not a code task; run after Tasks 1–9 pass review, once the data is frozen and the Qwen3-8B vectors are built (or with `use_vectors=false` noted in the report).

- [ ] Import the bulk sources (`apply_bulk_sources.py s2 … --apply`, `arxiv … --apply`) and rebuild FTS.
- [ ] `citescout eval build-papers` — venues: SOSP, OSDI, FAST, NSDI, USENIX ATC, EuroSys, ASPLOS, ISCA, MICRO, HPCA, SIGCOMM, SIGMOD, VLDB; years 2022–2026; `--n 60`.
- [ ] `citescout eval build-sentences` — same venues; `--papers 40`, `per_paper 10` (≈ 300 sentences).
- [ ] Topic cases: `topic_items_from_bench` on `tests/regression/bench`.
- [ ] Run all presets on 100 sentences + 30 papers + the 8 topic cases; `A0-web` and `L0-llm-only` on 50 sentences (paid web searches).
- [ ] `judge`, `label-sheet` (100 items for the user), `report`.
- [ ] Record the report and the dataset sizes in `docs/superpowers/decisions/<date>-eval-results.md`; hand the labelling sheet to the user; compute kappa when it comes back.
