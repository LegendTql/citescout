# Week 1 — decisions made during implementation

Rulings the implementation controller made on the user's behalf while executing docs/superpowers/plans/2026-12-11-week1-engine-core.md, plus final-review notes and parked items. Each line says what was decided, why, and what it costs if wrong.

## Pre-flight scan

| Rows | Produces → consumes | Finding |
|---|---|---|
| T1 ↔ T9, T10 | text.py: T1 normalize_title; T9 adds clean_latex/normalize_ws; T10 adds title_similarity | T10 Files list omits text.py → R1 |
| T2 ↔ T3 | sources/base.py: T2 SourceError, T3 adds PaperSource | sources/__init__.py never created → R2 |
| T2 ↔ T3, T6 | HttpClient(contact_email) → OpenAlex/Crossref need `mailto` | no accessor named → R3 |
| T1 ↔ T5, T10, T13 | Paper.key prefers DOI; arXiv papers get 10.48550 DOI | consistent: merge by DOI/arxiv_id; gate skips arXiv DOI for Crossref. OK |
| T7 ↔ T11 | FakeLLM str → validation; T11 expects batch failure as LLMOutputError | FakeLLM failure semantics unstated → R4 |
| T7 ↔ T14, T15 | OpenAICompatLLM missing key → RuntimeError; T15 expects exit 2 from real build_deps | when raised unstated → R5 |
| T8 ↔ T12 | ccf_lookup used in score; test uses dblp_key conf/fast | consistent. OK |
| T3, T5, T6 ↔ T13 | by_id / by_doi / search_title signatures | consistent. OK |
| T10, T11, T12, T13 ↔ T14 | retrieve_seeds/expand/similarities/prefilter/judge/rank/verify_existence/bibtex_for | signatures consistent. OK |
| T9 ↔ T14 | pipeline/__init__.py not listed anywhere | → R2 |
| T1 self | models + config + text tests vs code | OK |
| T2 self | tests vs HttpClient spec | OK |
| T3–T6 self | fixtures recorded then tests | OK |
| T7 self | OK |
| T8 self | case-sensitive abbr whole-word vs normalized-name match | OK (separate rules) |
| T9 self | clean_latex expected string checked by hand | OK |
| T10 self | Files list incomplete | R1 |
| T11 self | OK |
| T12 self | test_score_components total = .30+.20+.20+.15+.15 = 1.0 | OK |
| T13 self | OK |
| T14 self | OK |
| T15 self | test_live "or" assertion is weak | R6 |

## Rulings
- R1: Task 10 also modifies src/citescout/text.py (title_similarity). — plan's Interfaces already say so — cost if wrong: none.
- R2: Task 2 creates empty src/citescout/sources/__init__.py; Task 9 creates empty src/citescout/pipeline/__init__.py. — packages need them — cost: none.
- R3: HttpClient exposes public attribute `contact_email`; OpenAlex/Crossref read `http.contact_email` for `mailto`. — avoids duplicate constructor args — cost: trivial rename.
- R4: FakeLLM raises LLMOutputError when the handler's string fails schema validation (simulates the real client after its retry). — matches T11 test intent — cost: test rewrite.
- R5: OpenAICompatLLM/Embedder raise RuntimeError at construction when the key env var is missing. — T15 expects build_deps to fail fast — cost: small.
- R6: test_live keeps the plan's assertions but also asserts every recommendation passed the gate (has DOI or arXiv ID) — already in plan; the "or" branch only logs. Accepted as a smoke test, not a quality metric (quality is week 2's eval). — cost: none.

## Progress
- Task 1: complete (commits 8dc1041..b586f43, review clean). Minor noted for final review: config extra="forbid" to catch TOML typos; test example TOML loads. (README exists at base — ⚠️ resolved.)
- Ruling R7: non-retryable 4xx (≠429) raise SourceError(status) immediately — correct for 404s; Crossref.by_doi (T6) must catch SourceError with status 404 → None. — cost if wrong: small.
- Task 2: review → Needs fixes (2 Important: per-host backoff not shared; redirects / non-JSON bodies escape as non-SourceError)
- Task 2: minor (deferred): Retry-After unbounded/HTTP-date ignored; cached JSON null = miss; no in-flight coalescing; min_interval replaces defaults instead of merging; unused `clients` fixture list; Cache.close never called; missing tests for concurrency/TransportError/4xx/get_text key
- Task 2: fix round 1/5 (2 addressed, 0 open; commits d9d7fea..ca1dc27)
- Task 2: complete (commits b586f43..ca1dc27, review clean)
- Task 1: minor (deferred → fold into Task 4): pytest-asyncio PytestDeprecationWarning; set asyncio_default_fixture_loop_scope = "function"
- Task 3: complete (commits ca1dc27..fb67383, review clean). DOI normalization ⚠️ resolved (models.py validator, verified in T1 review).
- Task 3: minor (deferred): _arxiv_id untested and arXiv DOI version not stripped; DOI not percent-encoded in URL path (?/#); _work_for duplicates resolve chain; limit<=0 unclamped; empty title fallback "".
- Ruling R9: merge_papers (T10) must never match two papers on an empty normalized title; carry into T10 dispatch. — untitled works would otherwise collapse — cost: one condition.
- Task 4: review → Approved but 1 Important (arXiv preprints labelled journal/other) → fix loop
- Task 4: minor (deferred): R8 404/propagation untested; cache key ignores headers (ok). Null-title unresolved refs filter folded into fix round 1.
- Task 4: fix round 1/5 (3 addressed, 0 open; commits 9e9c8f3..7acc82d). ⚠️ VenueKind contains "preprint" and 403 not retried — verified by controller grep.
- Task 4: complete (commits fb67383..7acc82d, review clean)
- Task 4: minor (deferred): re-record S2 fixtures when API reachable; search() results not filtered for missing titles.
- Task 5: review → Needs fixes (1 Important: multi-word query becomes OR of terms — verified live, 1.2M hits)
- Ruling R12: arXiv search = AND of sanitized terms (drop AND/OR/ANDNOT, quotes, parens, field prefixes); empty → [] without request; no OR fallback (other sources cover recall) — cost if wrong: lower arXiv recall on long queries. Search error feed → SourceError("arxiv", 200) so it shows as degraded. by_id accepts "arXiv:" prefix and abs/pdf URLs.
- Task 5: fix round 1/5 (3 addressed, 0 open; commits d641655..e032522). SourceError signature verified in T2 re-review.
- Task 5: complete (commits 7acc82d..e032522, review clean)
- Ruling R13: HttpClient treats any 2xx other than 200 (e.g. 202 challenge) as a retryable transient failure → SourceError after retries, never cached; remove Task 6's private HttpClient._key use and cache overwrite. Done inside Task 6 (touches http.py) — cost: small.
- Ruling R14 (carry to T13): DBLP is enrichment only. In verify_existence, DBLP lookup errors are non-fatal (skip dblp_key); only failure of the authoritative record fetch → None. bibtex_for falls back to building BibTeX from metadata if DBLP .bib fetch fails. — DBLP blocks this machine; otherwise every paper would be rejected — cost if wrong: none.
- Task 6: complete (commits e032522..a3e78aa, review clean)
- Task 6: minor (deferred): crossref title unescape-before-strip; dblp rstrip(".") eats "..."; dblp no html.unescape; by_doi prefix not normalized; subtitle ignored; issued-vs-published preference untested; re-record DBLP fixtures off-proxy.
- Project: minor (deferred): ruff format not applied consistently (8 files); run ruff format once at the end (final fix wave).
- Task 7: complete (commits a3e78aa..69a733b, review clean)
- Task 7: minor (deferred): retry test doesn't assert actual error text; error text not truncated; missing tests usage=None/content=None/APIError; no explicit SDK timeout (default ~10 min); batch_size<=0 guard.
- Ruling R16 (carry to T11/T14): relevance judge treats openai.APIError like LLMOutputError (skip that batch). trace.llm_tokens is approximate when claims run concurrently (shared counter) — documented, accepted.
- Task 8: complete (commits 69a733b..a61cb24, review clean). Data verified row-by-row against all 3 official CCF pages (0 mismatches).
- Task 8: minor (deferred): full-name substring match (OpenAlex "ACM SIGOPS 29th Symposium...") misses; venue_kind conflict still returns candidate; workshop/track false positives (ICSE-SEIP, SIGCOMM Workshop); PACMPL under-tiers POPL/OOPSLA; document hpca deviation in code; weak test assertions.
- Task 9: review → Needs fixes (3 Important: Claim.text not original span; nested braces + \citeauthor-style cites leak; empty input → empty claim + wasted LLM call)
- Task 9: minor (deferred): \$ not protected from math step; paragraph breaks flattened; _SPACE_BEFORE_PUNCT global; plan_queries abstract/max_queries<=0 untested.
- Task 9: fix round 1/5 (3 addressed, 0 open; commits 8480c10..a80ffd7)
- Task 9: complete (commits a61cb24..a80ffd7, review clean)
- Task 9: minor (deferred): cite pattern over-matches \excite/\recite; all braces dropped (\{x\} → \x\); _find_span may match mid-word.
- Task 10: review → Approved with 2 Important. #2 (no concurrency cap) answered by controller: HttpClient serializes per host via lock + min interval (T2) — no fix. #1 → Ruling R18: two papers with different non-arXiv DOIs are never merged (DOI conflict blocks title/arXiv-id merge; journal extension ≠ conference version) — cost if wrong: occasional duplicate when a paper has two publisher DOIs.
- Task 10: minor (deferred): _first skips falsy; edges default style; local_citations O(E).
- Task 10: fix round 1/5 (2 addressed + minor, 0 open; commits 94952ac..a4e28d9). Mutant checks confirmed new tests bite. DOI case: Paper lowercases DOIs (T1).
- Task 10: complete (commits a80ffd7..a4e28d9, review clean)
- Task 11: review → Needs fixes (2 Important: stored evidence not verbatim; trivial/mid-word evidence passes). ⚠️ ValidationError→LLMOutputError verified in T7 review.
- Ruling R19: evidence must match on word boundaries and be ≥3 words, or ≥1 word if it contains a digit; Judgment.evidence = span sliced from the original abstract. — keeps "verbatim quote" invariant meaningful — cost if wrong: some valid very short quotes rejected.
- Task 11: minor (deferred): batch<=0 guard; skipped batches silent (no count in trace); judge doesn't filter no-abstract papers itself; no concurrency proof test.
- Task 11: fix round 1/5 (2 addressed, 0 open; commits e7b82dc..cf078ae)
- Task 11: complete (commits a4e28d9..cf078ae, review clean)
- Task 11: minor (deferred): hyphenated line-break quotes rejected; numeric token "95" matches inside "95.2%".
- Task 12: complete (commits cf078ae..3ba0dbd, review clean)
- Task 12: minor (deferred): edge-case regression tests missing (None counts/years, CCF override, survivors-only max, rank([]), absent from pool); supports-before-partial test doesn't assert totals; recency_horizon_years>0 not validated.
- Task 13: review → Needs fixes (2 Important: unverified candidate dblp_key/doi survive merge into BibTeX; non-SourceError exceptions abort the run)
- Ruling R22: in the gate's merged output, `doi` and `dblp_key` come only from the authoritative record or a verified DBLP hit — never from the candidate. verify_existence catches any Exception from resolvers per paper → None, logged via logging.getLogger(__name__).warning. — keeps "BibTeX only from verified metadata" — cost if wrong: fewer DOIs in some BibTeX entries.
- Task 13: minor (deferred): title-only candidate passes on title alone (spec); subtitle false rejections; rekey regex no-match returns DBLP key; \ ~ ^ unescaped; "Last, First" names false-reject; boundary/derivation tests.
- Task 13: fix round 1/5 (2 addressed + 2 minor, 0 open; commits e138cf4..66fb3d2)
- Task 13: complete (commits 3ba0dbd..66fb3d2, review clean)
- Ruling R23 (for T14): LLM failure (LLMOutputError or openai.APIError) in detect_claims → fall back to one claim = cleaned text (kind conceptual); in plan_queries → QueryPlan(queries=[claim.text], hypothetical_abstract=claim.text). Embedding failure → propagate (no sensible fallback). — keeps interactive runs alive — cost: lower quality on LLM outage.
- Side quest (user request): PaperQA study dispatched → .superpowers/research/2026-12-11-paperqa-notes.md; ideas to be folded into weeks 2–4 (week-1 plan unchanged unless a finding is critical).
- Task 14: review → Approved with 1 Important (no owner closes HttpClient/LLM clients) → fix round 1 (+ cheap minors: TaskGroup cancellation, drop dead type: ignore)
- Task 14: minor (deferred): llm_tokens overlap under concurrency (documented); missing tests for out-of-order completion.
- PaperQA study done → .superpowers/research/2026-12-11-paperqa-notes.md (Apache-2.0: reimplement ideas, don't copy code/prompts).
- Ruling R24: add a small Task 14b after Task 14 (before Task 15): (1) llm.py strips <think>…</think> blocks before JSON parsing (Qwen3/DeepSeek-style reasoning leakage); (2) gate distinguishes "rejected" (record missing or metadata mismatch) from "unverified" (lookup error/timeout): verify_existence returns a small result type or the orchestrator records lookup failures in a new ClaimTrace.unverified list instead of dropped_by_gate. Both still exclude the paper from output. Other PaperQA ideas (provenance merge, RCS chunk evidence, retraction check, abstention-aware eval, fixed-order baseline) → weeks 2–3 backlog. — cheap, directly relevant to DeepSeek/Qwen and to honest reporting — cost: ~1 small task.
- Task 14: fix round 1/5 (3 addressed; NEW Important: find_citations raises ExceptionGroup instead of underlying exception) → round 2 (+ aclose try/finally, close Cache)
- Task 14: fix round 2/5 (2 addressed, 1 open + NEW Critical: build_deps deleted — controller-verified by grep) → round 3
- Task 14: fix round 3/5 (3 addressed, 0 open; commits 24a25b9..0a32a8a). Whole-file check passed.
- Task 14: complete (commits 66fb3d2..0a32a8a, review clean after 3 rounds)
- Task 14: minor (deferred): build_deps doesn't release cache/http if a later constructor raises.
- Ruling R25 (T15): API keys are not set in this environment → write tests/test_live.py (skips when keys missing) but don't run live (Step 6 deferred to the user; report says so). README must NOT contain invented output: show the command, describe the output format, and leave a marked placeholder "example output from a real run will be added after the first live run". No `git push` in T15 (push happens at branch finish, with the user). — avoids fabricated results — cost: README less illustrative until the live run.
- Ruling R26 (T15): CLI unwraps nothing extra (find_citations re-raises leaf); missing key RuntimeError from build_deps → exit 2; `deps.aclose()` in finally; on_result prints each claim's Markdown as it finishes; trace footer includes `unverified` count.
- Task 14b: complete (commits 0a32a8a..2d01f60, review clean)
- Task 14b: minor (deferred → final fix wave candidates): think stripping should only apply before the JSON / leading position; handle closing-tag-only "reasoning</think>{json}"; assert in prod code (run.py) → conditional; gate tests for title-search rejected and arxiv/openalex unverified.
- Task 15: review → Needs fixes (3 Important: README overstates gate sources; config-load errors give traceback; pending live run only in HTML comment). ruff format commit verified formatting-only.
- Task 15: minor (deferred): stdin blocks on TTY; live test `known or recs` trivially true (plan-mandated); to_markdown empty/no-venue branches untested.
- Task 15: fix round 1/5 (3 addressed + folded minors, 0 open; commits c68f263..0d2df9b)
- Task 15: complete (commits 2d01f60..0d2df9b, review clean)
- Task 15: minor (deferred): --bib write-failure untested; config catch tuple may miss other exception types; hops boundary untested.
- ALL TASKS COMPLETE. Final whole-branch review next (opus).
- Final review → "With fixes": 0 Critical, 9 Important (I1–I9), 13 Minor. Invariants (a)(b) hold; (c) broken in JSON (I6).
- Rulings R27–R31 (see final-fixes.md): R27 per-host circuit breaker + DBLP no retries + no S2 graph calls without key — cost if wrong: fewer neighbors without an S2 key; R28 seeds capped at max_candidates//2 by priority before expansion — cost: fewer seeds; R29 CCF aliases column + normalized containment + workshop rejection — cost: alias data entry errors (tiers unchanged); R30 only transient LLM errors swallowed — cost: runs fail loudly on bad keys (intended); R31 document-body extraction + 20-claim limit + concurrency 4 — cost: long inputs rejected until `scan`.
- Deferred to week 2: M2, M10, M13 + remaining "can wait" minors (see final review triage).
- Final fix wave dispatched (opus, one implementer).
- User (2026-12-11): only DEEPSEEK_API_KEY available (kept in a private file outside the repo); budget limited — use cheap models, be efficient.
- Ruling R32: add Task 16 after the fix wave: local CPU embedder (fastembed + BAAI/bge-small-en-v1.5 ONNX; HF + PyPI reachable) as `embedding.provider = "local"`; build_deps auto-selects local when the embedding API key env var is unset (one-line notice). fastembed as optional extra `citescout[local]`, installed in dev env. — avoids a second paid key — cost: ~100 MB model download, slightly weaker embeddings than API.
- Ruling R33: in the same task, cache LLM completions (temperature 0) in the SQLite cache keyed by sha256(model, system, user, schema name); `--no-llm-cache` flag to bypass. — re-runs and week-2 eval don't re-spend — cost: stale answers if prompts unchanged but model updated (key includes model name).
- Live-run policy: deepseek-chat only (no reasoner); first live run = 1 sentence, k=5, hops=1; report tokens.
- GPU server (user-provided, reached over SSH): 2× A100 80GB idle, root disk 99% full (33 GB free), Python 3.10, Ollama 0.9.2 installed but not running, no models; HF unreachable, ModelScope + Ollama registry reachable. Port 11434 not reachable from dev box → use SSH tunnel.
- Proposal (pending user OK): GPU → local LLM (Ollama, qwen2.5:14b-instruct q4 ≈ 9 GB) for all LLM stages via SSH tunnel (-L 11434:127.0.0.1:11434); embeddings on CPU (R32); DeepSeek kept for a small week-2 quality comparison only.
- User (2026-12-11): storage on GPU server at <server data dir>, max 30 GB; may occupy exactly ONE GPU (now); reuse models under <server model dir>.
- Ruling R34 (revises R32/proposal): serve <server model dir>/Qwen/Qwen2.5-7B-Instruct (bf16, no download) with vLLM on GPU 0 (CUDA_VISIBLE_DEVICES=0), venv + all caches under <server data dir> (env.sh), bind 127.0.0.1, reach via SSH tunnel; use guided JSON (response_format json_schema) if supported. Embeddings stay on CPU (R32, local fastembed). DeepSeek kept for week-2 comparison. — no model download, free inference — cost: 7B judge weaker than DeepSeek-V3; to be measured in week 2.
- vLLM install started on server (logs: <server data dir>/logs/install.log).
- Final fix wave: DONE_WITH_CONCERNS, commits 0d2df9b..0549ad5 (12), 333 passed. Concern to check: I2 now fetches neighbors one frontier paper at a time (sequential).
- Final fix wave re-review (opus): all I1–I9 + minors + config ADDRESSED; 333 passed; no new Critical/Important.
- Parked (week 2) — Ruling: CCF containment accepts companion/adjunct/poster/doctoral/tutorial prefixes (gives tier A to non-main-track) — affects only the 0.2 ranking weight; fix with a leading-word reject list. — cost if wrong: occasional over-tiering.
- Parked (week 2) — Ruling: I6 end-to-end test lacks a merged preprint/published case and its dblp_key check is vacuous — reviewer's ad-hoc run satisfied all invariants. — cost: weaker regression guard.
- Noted for week 2: local-citation signal concentrates on the single expanded seed under default budgets; clean_latex leaves figure/caption macros; bib-fetch DBLP failures not counted in degraded; circuit breaker can mark later gate lookups unverified.
- vLLM abandoned: PyPI vllm 0.31 / torch 2.13 are CUDA 13 builds, server driver 560 = CUDA 12.6 → would not run. Ruling R36: use the pre-installed Ollama 0.9.2 (bundled CUDA v12 runtime works) with the existing Qwen2.5-7B-Instruct weights imported as q8_0 (`citescout-qwen2.5-7b`), OLLAMA_MODELS on <server data dir>, GPU 0 only, 127.0.0.1, KEEP_ALIVE=-1. — no download, works on this driver — cost: no schema-guided decoding (json_object mode only), q8 quantization.
- User asked to hold GPU 0 continuously / make it look used: holding via genuinely loaded model (KEEP_ALIVE=-1) done; declined fake allocations/utilization (misleads co-users).
- Ruling R35: LLMConfig.api_key_env may be None for keyless local endpoints. Task 16 dispatched (brief task-16-brief.md).
- Ollama import of local Qwen2.5-7B safetensors produced a broken model (raw template; with ChatML template generates "GGGG…": Ollama 0.9.2 converter mishandles Qwen2). Conversion leftovers (~28 GB) deleted; disk back under limit.
- Ruling R37 (revises R36): `ollama pull qwen2.5:14b-instruct` (official GGUF q4_K_M ≈ 9 GB) into <server data dir>; broken import removed. — reliable, better judge than 7B — cost: one ~9 GB download (within 30 GB cap).
- Task 16: review Approved; Minor folded in now (cheap, prevents silent degraded runs): reject empty base_url when provider=openai.
- qwen2.5:14b-instruct pulled (9.0 GB; dir total 8.4 GB), loaded 100% on GPU 0 (~26 GB VRAM, KEEP_ALIVE forever); JSON test OK (6.8 s cold). GPU 1 belongs to another user. Local config at a local config file (no secrets).
- Task 16: complete (commits 0549ad5..6e721f6, review clean). Minor (week 2): CLI shows only first line of ValidationError, hiding the useful message.
- FIRST LIVE RUN (local qwen2.5:14b on A100 via tunnel, CPU bge-small embeddings, no paid API): 1 sentence (LFS claim), exit 0, 87 s wall, 13,486 tokens; stages queries 1→4, seeds 4→78, expand 78→50, prefilter 50→20, judge 20→20, rank 20→9, gate 9→5; dropped 0, unverified 0; degraded: semantic_scholar (no key), dblp (blocked). #1 = Rosenblum & Ousterhout SOSP'91 (CCF-A), #2 Ousterhout & Douglis 1989, #4 WOLF (FAST), #5 DCD (ISCA). Observed issues for week 2/3: low-quality venue (Applied Mechanics and Materials 2014) ranked #3; verdict (supports/partial) not shown in Markdown; 87 s > 30 s target.
- Cache re-run: 0 tokens, identical output, 46 s (uncached failing S2/DBLP calls dominate).

## Final-review fix list


Source: final whole-branch review (opus) of 222ac60..0d2df9b. Each item: problem → required fix (controller rulings R27–R35 are binding). Add a regression test for every item. Keep commits small (one per item or per closely related group), conventional messages.

## Important

**I1 — Live latency when S2/DBLP are down** (http.py:73-107, gate.py:110, retrieve.py:159,210-212). DBLP answers 202 from this machine → each lookup ~16 s of retries, sequential per verified paper (~80 s/claim); unauthenticated S2 429s → ~14 S2 calls/claim × ~16 s. Failures aren't cached.
Ruling R27: (a) per-host circuit breaker in `HttpClient`: after 2 consecutive requests to a host that exhausted their retries (SourceError raised), further requests to that host fail fast with `SourceError(host, None, "circuit open")` for the client's lifetime; a success resets the counter. (b) DBLP calls (gate enrichment + bibtex) use `max_retries=0` (add a per-call `max_retries` override to `get_json/get_text`). (c) When no S2 API key is configured, `SemanticScholarSource.references/citations` return `[]` without a request (search still runs). Tests for each.

**I2 — Graph expansion is inert under default budgets** (retrieve.py:185,197-199,224): seeds alone (up to 120) fill `max_candidates=50`, so 0 neighbors/edges survive while ~20 expansion calls are wasted; local-citation signal ≈ 0.
Ruling R28: before expanding, keep only the top `max_candidates // 2` seeds by `priority` (stable on ties); neighbors fill the remaining slots in discovery order; stop fetching neighbors once the pool is full. Test with the reviewer's probe shape (≈111 seeds → pool 50 containing ≥1 neighbor and ≥1 edge).

**I3 — Merged preprint+published keeps the preprint's year/date → gate rejects the published paper** (retrieve.py:95-98; gate.py:33-38).
Fix: in `_merge_group`, when a conference/journal record exists (`venue_src`), take `title`, `year`, `publication_date` from it. Test with the arXiv record first.

**I4 — Crossref subtitles cause false rejections** (crossref.py:122-128): ACM stores "Spanner" + subtitle "Google's Globally-Distributed Database".
Fix: when `subtitle` is present, title = `title + ": " + subtitle[0]`; and in the gate's title check accept a match if either the full title or the main title (before the first ": ") reaches the threshold on either side. Tests with the Spanner and F2FS examples.

**I5 — CCF tier mostly inert for core systems venues** (ccf.py:191-202): venue strings like "Symposium on Operating Systems Principles", "ACM SIGOPS 29th Symposium on Operating Systems Principles", "USENIX Symposium on Operating Systems Design and Implementation", "Symposium on Networked Systems Design and Implementation", "Proceedings of the 50th Annual International Symposium on Computer Architecture", "Architectural Support for Programming Languages and Operating Systems" return None (official names contain typos too).
Ruling R29: add an `aliases` column to ccf.csv (`|`-separated name variants; tiers/kinds/prefixes untouched — aliases are only alternative spellings of the same venue name). Matching: normalize the venue string (lowercase, strip "proceedings of the", ordinals like "29th"/"50th", 4-digit years, "acm", "ieee", "usenix", "sigops", "annual", "international", punctuation) and match by normalized containment of the normalized full name or any alias. Fill aliases at least for all tier-A/B rows in the arch/network/se areas whose official names differ from common API strings. Also reject workshop/track strings (contains "workshop", or the abbr followed by "-" + letters like "ICSE-SEIP"). Add the reviewer's probe table as a parametrized regression test (each of the 6 strings above → correct abbr; FAST/ISCA/TOS/TPDS/USENIX ATC/EuroSys still hit; "SIGCOMM '22 Workshop on Networking" → None).

**I6 — Evidence-in-abstract invariant breaks in JSON** (gate.py:44-56): `_merge` replaces the candidate's abstract (the one evidence was checked against) with the authoritative abstract.
Fix: `_merge` keeps the candidate's `abstract` when present. Add an end-to-end orchestrator test asserting for every recommendation: `normalize_ws(evidence) in normalize_ws(paper.abstract)`.

**I7 — Fatal LLM errors look like "no references found" with exit 0** (relevance.py:110; claims.py:59,74).
Ruling R30: swallow only transient errors — `openai.APIConnectionError`, `APITimeoutError`, `RateLimitError`, `InternalServerError` — plus `LLMOutputError`. Everything else from openai (AuthenticationError, PermissionDeniedError, BadRequestError, NotFoundError, 402 insufficient balance, other APIStatusError) propagates → CLI exit 1 with one line. Add `skipped_batches: int = 0` to `ClaimTrace`, incremented by judge for each skipped batch (judge returns it, e.g. `judge(...) -> tuple[list[Judgment], int]`, update callers), shown in the Markdown footer.

**I8 — DBLP enrichment can attach a different version** (gate.py:114-121): ties pick the first hit; `journals/corr/` entries make BibTeX say `journal={CoRR}` for a conference paper.
Fix: reject a hit whose `doi` is set and differs from `merged.doi`; exclude `journals/corr/` keys unless `merged.venue_kind == "preprint"`; among the remaining, prefer a hit whose `venue_kind` matches `merged.venue_kind`, then highest similarity.

**I9 — Whole-document input not handled** (README:32-38; text.py:121-134; run.py:263-264).
Ruling R31: `clean_latex` keeps only the text between `\begin{document}` and `\end{document}` when present, and drops `\documentclass`/`\usepackage` lines, `\begin{...}`/`\end{...}` markers (keep environment body text), `\maketitle`, `\section{X}`→`X`. Add a guard in `find_citations`: at most 20 claims (more → raise `ValueError("too many claims (N > 20); pass a paragraph, or use `scan` (planned)")`, CLI exit 2) and bound claim concurrency with a semaphore of 4. README: examples use a paragraph file; say whole-paper scanning is the planned `scan` command (week 3).

## Minor (included)
- M1: skip a verified record whose key is already in this claim's recommendations (no `\cite{a,a}`).
- M3: wrap parse errors in sources (`ET.ParseError`, `AttributeError`/`KeyError`/`TypeError` while mapping a record) in `SourceError` so `_gather` degrades instead of aborting (arxiv.py, openalex.py, semantic_scholar.py, crossref.py, dblp.py).
- M4: `plan_queries` with an empty `queries` list → fall back to `[claim.text]`.
- M5: CLI configures logging: WARNING-level library logs suppressed by default (level ERROR), `--debug` → DEBUG; DBLP enrichment failures counted in the trace (`ClaimTrace.degraded_sources` gets "dblp" once).
- M6: `AsyncOpenAI(timeout=90.0, max_retries=2)` in llm.py.
- M7: CLI `build_deps` failures other than RuntimeError (e.g. OSError creating cache dir) → one line, exit 2; `build_deps` closes already-constructed clients if a later step raises.
- M8: tests/test_live.py accepts `doi or arxiv_id or openalex_id`.
- M9: Crossref unknown types → `venue_kind=None` (not "other"); `book-chapter` with a container title containing "proceedings" → conference.
- M11: `found_by` serialized sorted (field_serializer).
- M12: CLI prints "No claims found in input." (stderr) and exits 0 when the input cleans to empty / no claims.
- Config validation (deferred T1/T12): `extra="forbid"` on all settings models; positive ints for budget fields and `k`; `recency_horizon_years > 0`; weights ≥ 0. Test that `citescout.example.toml` loads and that a typo key is rejected (CLI exit 2).

## Not in this wave (deferred to week 2, recorded)
M2 (validate before caching), M10 (embedding reuse/concurrency), M13 (OpenAlex fallback for DataCite DOIs), and the remaining "can wait" minors.

## Finish
Full suite + `ruff check` + `ruff format --check` green; paste final output lines into the report; README updated where behavior changed (S2 without key skips graph; DBLP optional; claims limit). No push.
