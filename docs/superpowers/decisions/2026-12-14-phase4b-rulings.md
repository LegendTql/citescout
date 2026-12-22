# Phase 4b rulings and deferred items (2026-12-14)

Plan: docs/superpowers/plans/2026-12-14-phase4b-suggest-fix-scan-quality.md. Results: docs/superpowers/decisions/2026-12-14-phase4b-results.md.

## Rulings
- Ruling P1: tasks run strictly in order 1→8; T9 by controller — tasks 4–8 all edit scan.py — cost if wrong: none (only slower).
- Ruling P2: implementers sonnet; T4 (resolver, multi-file) sonnet with explicit care; reviews sonnet, final review opus — cost if wrong: an extra fix round.
- ## Rulings
- Ruling R1 (T4): a fuzzy (non-exact) title-only match counts as 'found' (exact_title=False, so never metadata_mismatch) only when corroborated: year within ±1 (or either year unknown) AND first-author surnames overlap (or either side has no authors); otherwise 'unverified' with closest — why: subtitle/shortened titles are common legitimate bib forms; the Triton false alarm had different authors — cost if wrong: some loose matches still pass as 'exists' (no false alarm, but a weaker check).
- Ruling R2 (T5): is_non_paper(entry) = type ∈ {misc,online,software,manual,electronic,www,webpage} AND no doi AND no eprint AND no venue (journal/booktitle) AND no arXiv mention in url/howpublished/note-like fields; the brief's second clause is dropped (it could misfire on real papers). Entries without a type (.bbl) are never non-paper — why: simple, conservative; a missed non-paper only costs a false 'not_found' (today's behaviour) — cost if wrong: some software entries still show as not found.
- Ruling R2a (amends R2, carried into Task 6 dispatch): a @misc-type entry is also a paper (checked) when `note` mentions arxiv, or url/howpublished/note points to arxiv.org, openreview.net, aclanthology.org, doi.org, dl.acm.org, ieeexplore.ieee.org or usenix.org — why: reviewer showed preprints with arXiv only in `note` or openreview/doi URLs would go unchecked, the opposite of R2's intended cost — cost if wrong: a few software pages hosted on those sites get looked up (today's behaviour).
- Ruling R3 (T8 fix): a flattened line that contains any text from the parent file maps to the parent's line (parent wins on mixed lines); lines made only of inlined text map to the inlined file — why: a per-line map cannot hold two sources and the brief says text after \input maps to the parent; the user can always find the \input line — cost if wrong: a sentence in an inlined file's unterminated last line is reported at the \input line.
- Ruling R4: one fix wave = I1 + T4 stale/duplicate resolver notes + T2 test that shared_tail forwards toolbox.exclude; I2 documented in the 4b results doc and carried to a later plan (time-filtered neighbor ordering) — why: I2 predates the branch and is arm-neutral — cost if wrong: absolute recall slightly inflated in all reported numbers until fixed.
- Task 9: done. Ruling R5: use_suggest default True (rule met: A7 0.208≥A6 0.188, MRR −0.007; B-suggest 0.239≥0.200, MRR +0.084) — cost if wrong: ~2k tokens/claim for no gain.

## Deferred minor findings
- Task 1: complete (commits 7630f66..28c8630, review clean). Minor (deferred): dedupe test same-node only (different-node/same-key untested); funnel line renders under "Self-check" heading in trace; recommended_nodes counted by key (defensible).
- Task 2: complete (commits 28c8630..cbc238a, review clean; EXPLAIN on real DB: index seeks, no full scan). Minor (deferred): cutoff with no toolbox → twin exclusion empty (all current callers pass a toolbox); no test that shared_tail forwards toolbox.exclude.
- Task 3: complete (commits cbc238a..d046055, review clean). ⚠️ agent path → controller verified: agent/run.py:261 sets trace.suggest, :275 calls shared_tail (funnel). Minor (deferred): duplicate recs across claims counted twice in recommended_hits; inline import json in test.
- Task 4: complete (commits d046055..1ba8b59, review clean). Minor (deferred): stale 'closest record'/'lookup failed' notes carried onto found results; duplicate 'lookup failed: crossref' when DOI and title lookups both fail.
- Task 5: complete (commits 1ba8b59..cdecc64, review clean). Minor (deferred): _attention change untested.
- Task 6: complete (commits cdecc64..cc27327, review clean). Minor (deferred): no tests for ambiguous basename / .bbl restriction; hidden dir at depth 8 gives a false 'deeper than 8 levels' warning.
- Task 7: complete (commits cc27327..5eae9f1, review clean). Minor (deferred): no test for index-backed exclusion (node/DOI) or agent mode; \thanks inside \title leaks into the title key; flatten computed twice in plan_scan (pointer carried to Task 8).
- Task 8: review (ab7d49199f4f2057f): spec ❌ — Important: mid-line \input mapping wrong (text after \input maps to inlined file's last line when that file lacks a trailing newline; mirror for a prefix before \input). Minor (deferred): `flagged` key count includes exists-with-doubtful-support, so counts can exceed K and JSON `flagged` meaning changed.

## Carried to later plans
- I2: time-filtered graph-neighbour ordering (expand / co-citation tie-breaks use whole-graph counts).
- Matching misses from the user's review: NFKC normalisation (𝜇), titles missing their 'Name:' prefix, author lists stuck to GROBID titles (in the data-coverage design).
- scan: expand formatting macros in \title; @misc model releases with arXiv papers; strict support judging on background sentences.
