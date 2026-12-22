# Phase 2 (workflow B) — rulings, open items and deferred findings

Plan: `docs/superpowers/plans/2026-12-11-phase2-workflow-b.md` · commits 572d163..410cc80 on `data-index` (plus Task 1b, a Phase 1 follow-up).
Each ruling: what was decided — why — what it costs if wrong.

## Rulings
- **R1** The Toolbox passes its date/tier filters and an exclude set into every graph lookup and search; `allow_missing_vectors` only when the index has no vectors, with a "vectors missing" note — evaluation must not leak, degradation must be visible — none.
- **R2** Live regression tests run after the real embeddings exist; failing targets are recorded, not hidden — none.
- **R3** External works are fetched in OpenAlex batches of 100 (Task 1b) instead of one by one (~1.5 s each through the proxy, ~17 h for 40k) — outside works were missing from the graph until it landed.
- **R4** The Toolbox also drops candidates whose DOI or title key matches the evaluated paper (`exclude_keys`), on every source — the paper under evaluation can arrive through web search — none.
- **R5** Low claim-type confidence adds the claim text as an extra (method-style) query and judges the claim as "topic" — weaker method recall at low confidence.
- **R6** If the model keeps stopping while the corrective rule applies, the Crawler runs one `web_search` itself; a refused stop counts as a step — at most one extra paid search per weak claim (also capped at 3 web searches per claim).
- **R7** Token budgets are counted per claim with a context-local counter (the shared counter mixed concurrent claims) — none.
- **R8** The reranker's ≤ 50-candidate cap applies to the final ranking stage; the Crawler reranks new candidates after each tool call — more CPU reranking per claim.
- **R9** The 60 s / 30k-token budget covers the Crawler rounds and the self-check only; judging, ranking and the gate run outside it (spec §6.3 "loop") — a claim can take longer than 60 s end to end.
- **Residual (surfaced to the user)** Title-only evidence after verification: the post-gate re-check keeps the candidate's title when it contains the record's *main* title; it should require the record's *full* title. Rare (fuzzy title match ≥ 90 on a subtitled record), but it can attach a title/evidence the record contradicts. One-line fix + test proposed.
- **Parked for Phase 3** Under an evaluation cutoff, `citation_count` (index rows and web sources) is current, not cutoff-aware; the evaluation harness must zero the citations weight or use cutoff-aware counts. Also deferred to the harness: the B−gate ablation row (never reachable from the normal CLI) and a per-run paid-claims counter (the harness must reuse one Deps per run).

## Deferred minor findings
- T1–T5: README stale kind line (fixed in T11); untested legacy mapping in analysis replies; reranker lazy-load race (fixed in fix wave M1); private helpers imported across modules; partial ranking override (fixed in T10).
- T6: external verification test no longer proves title/authors come from the record; U+2212 minus in page ranges.
- T7–T9: index not closed if a later deps step fails; reversed-judge-order and in_field assertions missing; no_abstract/judge counts computed before key collapse; duplicated query de-dup helpers; low-confidence method strategy is only suggested to the Crawler in agent mode.
- T10–T11: pipeline-mode reranker/graph switch tests; v1 judge prompt still shows claim.kind when claim types are off (see README "Ablation notes"); fragile and/or precedence in one config test.
- Final review: web-mode `exclude_keys` applied after expansion; board keep-score mixes reranker (0–1) and RRF (~0.01–0.03) scales; README install-hint wording.
