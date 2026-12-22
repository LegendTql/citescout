# Recall improvements Implementation Plan

> Executed inline (user is cost-conscious; one final review).

**Goal:** lift recall on broad citation spots and measure results fairly, per the 2026-12-19 diagnosis (`docs/superpowers/decisions/2026-12-19-recall-diagnosis.md`) and the user's approval of suggestions a–e plus a switchable preference profile.

**Spec:** the diagnosis note + the user's decisions (memory, 2026-12-19). Approved: (a) reasonable-alternative measure next to strict recall; (b) title+section in the vector query, more candidates scored, bibliography channel; (c) category suggestions from the model; preference profile (CCF-A, last 3 years, co-cited, highly cited), switchable, reported as its own number; (d) dev run ~$0.30; (e) SOSP '26 random run ~$0.55; ML expansion in background.

## Global Constraints
- Strict recall against the authors' list stays the headline number; the other numbers are reported next to it, never instead of it.
- No tuning on SOSP '26; dev spots only.
- New behaviour that can lower strict recall is off by default until the dev run shows it does not.
- DeepSeek runs pass `max_usd` equal to the estimate and stop at it.
- No secrets in logs or argv.

## Tasks

### Task 1: Measure — reasonable alternatives and preference shares
- Create `src/citescout/evaluation/alternatives.py`:
  - `classify(rec: str, gold: list[set[str]], db, min_co: int = 3) -> Literal["author", "linked", "co_cited", "other"]`: author = node in any gold set; linked = rec cites or is cited by a gold node; co_cited = at least `min_co` indexed papers cite both rec and a gold node.
  - `preference_flags(node, db, cutoff_year) -> dict[str, bool]` with keys `ccf_a`, `recent` (cutoff_year − year ≤ 3), `high_cited` (cited_by / max(1, age) ≥ 20).
  - `alt_report(rows) -> str` over (item id, shown nodes, gold sets, cutoff year).
- CLI `citescout eval alt-report` for an EvalItem run (`--run`, `--dataset`) and a slots run (`--slots-run`).
- Tests: tiny sqlite graph in `tests/test_eval_alternatives.py`.

### Task 2: Score more candidates locally, judge the same number
- `RerankerConfig.rerank_pool: PositiveInt = 50` (cross-encoder scores up to this many; `max_candidates` still go to the judge). Topic claims use `rerank_pool_topic: PositiveInt = 80`.
- No extra DeepSeek calls: the judge still sees `max_candidates`.

### Task 3: Title and section in the vector query
- `find_slots(..., doc_title: str = "", section: str = "")`; open slots' vector query becomes `"{doc_title}. {section}: {query}"` when given (keyword query unchanged). Eval passes them (EvalItem source paper/section; spots: paper title from papers_meta). API/scan pass the LaTeX title and the current section when known.
- `SlotsConfig.query_context: bool = True`.

### Task 4: Bibliography channel (depends on the offline test result)
- Resolve `ProjectContext.entries` to index nodes once per request (DOI, then title key).
- `_find_local`: for open claims with a bibliography, add (i) bibliography papers matching the query by keyword (top 10) and (ii) papers with ≥2 citation links to the bibliography matching the query (top 20) as channel `bib`; candidates get `bib_links`; `_select` keeps `bib_reserve` places (default from the test).
- `SlotsConfig.use_bib: bool`, `RerankerConfig.bib_reserve: int`.

### Task 5: Category suggestions
- `propose()` for list-item / class slots: ask for representative papers of the category, classic and recent; unchanged otherwise.

### Task 6: Preference profile
- `PreferenceConfig(enabled=False, ccf_tiers=["A"], recent_years=3, min_cites_per_year=20, reserve=10, bonus=0.15)`; when enabled: `_select` keeps `reserve` places for candidates that are in the preferred tiers and recent (hybrid order); the final rank adds `bonus` × (share of criteria met). Recency is relative to the cutoff, citations per year since publication. Older classics are never penalised.
- API request field `preferences` overrides the config; extensions get a setting (Overleaf options page, VS Code `citescout.preferences`).

### Task 7: Dev measurement, then SOSP '26
- Dev spots (warm and cold), cap $0.30; SOSP '26 random sample, cap $0.55; report strict / reasonable-alternative / preference numbers.

### Background: ML expansion
- ICLR + MLSys from DBLP, abstracts from S2/OpenAlex, NeurIPS/ICML/ICLR reference lists by arXiv id (S2, 1 req/s), embed on GPU 1, rebuild graph + fts.
