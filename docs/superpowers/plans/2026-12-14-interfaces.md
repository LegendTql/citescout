# Interfaces (shared format, local API, MCP, VS Code, Overleaf) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One versioned result format and one set of service functions that the CLI, the MCP server, a new local HTTP API, a VS Code extension and an Overleaf Chrome extension all use, so every front-end shows the same results.

**Architecture:** `src/citescout/api/` holds the v1 Pydantic schema, pure adapters from today's engine objects, and service functions (`run_find`, `run_scan`, `run_verify`, `run_search`) that CLI/MCP/HTTP call. `citescout serve` is a Starlette app on 127.0.0.1 with a bearer token, a job store (find/scan) and a project store (uploaded .tex/.bib). `extensions/` is an npm workspace: `shared` (generated TS types + client), `vscode`, `overleaf`.

**Tech Stack:** Python 3 / Pydantic / Starlette + uvicorn (already installed via the `mcp` extra) / Typer; TypeScript 5.6, esbuild 0.24, vitest 2.1, jsdom 25, json-schema-to-typescript 15, @types/vscode 1.85, @vscode/vsce 2.x, @types/chrome; Node 18.19 / npm 9.2 as installed.

**Spec:** `docs/superpowers/specs/2026-12-14-interfaces-design.md` — read it, including the "Builder-check resolutions" section, which amends the sections above it.

## Global Constraints

- `SCHEMA_VERSION = "1"`; every top-level result model carries `schema_version` and `request_id` (uuid4 hex).
- Server binds `127.0.0.1` only; default port `47321`.
- Token file `~/.config/citescout/serve_token` (same directory as `config.toml`), mode 0600, `secrets.token_urlsafe(32)`; only `citescout serve --show-token` prints it. Never log or print keys or the token anywhere else.
- Every endpoint except `GET /v1/health` requires `Authorization: Bearer <token>` (compare with `hmac.compare_digest`).
- No CORS headers. `Origin` present and not starting with `chrome-extension://`, `moz-extension://`, `vscode-file://` or `vscode-webview://` → 403 `forbidden_origin`. `Host` not `127.0.0.1:<port>` or `localhost:<port>` → 403 `forbidden_host`.
- Error bodies: `{"error": {"code": str, "message": str}}`.
- Find/scan run as jobs: at most 2 find + 1 scan running, others queued; finished jobs and uploaded projects kept 3600 s.
- Project zip: ≤ 50 MB, read in memory only, keep only `.tex .bib .bbl .cls .sty`, drop absolute paths and any path with a `..` part.
- Scan defaults `max_claims=20`, `max_audit=50` (the existing CLI defaults); find `k` default 5, max 20; find mode default `pipeline`.
- Feedback store `$XDG_DATA_HOME/citescout/feedback.jsonl` (default `~/.local/share/citescout/feedback.jsonl`), JSONL append, file mode 0600.
- The engine (`pipeline/`, `agent/`, `index/`) is not modified; only thin public aliases may be added to `scan.py` (Task 2).
- Spans are Python code-point offsets and informational; TypeScript UIs highlight by searching `anchor_text`, never by `span`.
- No telemetry; extensions talk only to the local server (Overleaf additionally downloads the project zip from overleaf.com with the user's session).
- TS dev dependencies pinned with exact versions in `extensions/package.json`; nothing installed globally.
- Commit messages end with the attribution lines in the session's system reminder (`Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and `Claude-Session: https://claude.ai/code/session_01WEFQq7PZc3S12yKZFcTxUz`).

## Review Focus

1. **Server not running, or wrong/missing token** → both extensions show one clear actionable message ("CiteScout server not reachable at … — run `citescout serve`" / "token rejected — run `citescout serve --show-token`"), never a silent failure or a raw stack. (Tests: Task 6 client error mapping; Task 7 `messageForError`; Task 9 panel error rendering.)
2. **A sentence with no detectable claim** → `FindResult` with zero slots; panels say "No citation needed or found for this text." instead of crashing. (Tests: Task 1 adapter; Task 7 and Task 9 render.)
3. **Hostile or odd project zips** (nested top folder, `../x.tex`, `/etc/passwd`, non-UTF-8 bytes, a 60 MB zip, a zip with no `.tex`) → safe rejection or skipping with a clear error. (Tests: Task 3.)
4. **Inserting a cite next to an existing `\citep{a}` / `\cite{a,b}~`, at end of sentence before the period, or when the key is already there** → merge into the existing command, no duplicate key, no lost text. (Tests: Task 7.)
5. **Non-ASCII text (`𝜇s`, CJK, accented names) in sentences and anchors** → highlighting by `anchor_text` still works and nothing breaks on astral characters. (Tests: Task 1 span; Task 7 and Task 9 highlight.)

---

### Task 1: v1 schema, find adapter, `citescout schema`, `find --json`

**Files:**
- Create: `src/citescout/api/__init__.py`, `src/citescout/api/schema.py`, `src/citescout/api/adapters.py`, `src/citescout/api/service.py`
- Modify: `src/citescout/cli.py` (`find --json` output; new `schema` command)
- Test: `tests/api/test_schema.py`, `tests/api/test_adapters_find.py`

**Interfaces:**
- Produces (`api/schema.py`): `SCHEMA_VERSION`; `SlotKind = Literal["entity","technique","claim","topic","term","fact"]`; `Tier = Literal["ccf","workshop","preprint","external"]`; models `Evidence{quote: str, where: Literal["title","abstract","fulltext"], url: str|None}`, `PaperRef{key, title, authors: list[str], year: int|None, venue: str|None, ccf_tier: str|None, tier: Tier, doi: str|None, arxiv_id: str|None, url: str|None}`, `Candidate(PaperRef){cite_key: str, verdict: Literal["strong","weak"], evidence: Evidence, score: float, bibtex: str, existing_bib_key: str|None = None}`, `Slot{id: str, anchor_text: str, span: tuple[int,int], kind: SlotKind, need_min: int, need_max: int, status: Literal["found","none_found","needs_full_text","needs_non_paper_source"], candidates: list[Candidate]}`, `Cost{tokens: int, seconds: float}`, `FindResult{schema_version, request_id, sentence: str, slots: list[Slot], cite_command: str, cost: Cost, degraded: list[str]}`, `FindRequest{sentence: str (1..5000 chars), project_id: str|None = None, k: int = 5 (1..20), mode: Literal["pipeline","agent"] = "pipeline"}`; `def json_schema() -> dict` (one document whose `$defs` contains every model in this file, including those added by Tasks 2–4).
- Produces (`api/adapters.py`): `paper_ref(p: Paper) -> PaperRef`; `candidate(rec: Recommendation, entries: dict[str, dict] | None = None) -> Candidate`; `find_result(text: str, results: list[ClaimResult], k: int, *, tokens: int, seconds: float, entries: dict[str, dict] | None = None) -> FindResult`.
- Produces (`api/service.py`): `async def run_find(req: FindRequest, deps: Deps, settings: Settings, *, entries: dict[str, dict] | None = None) -> FindResult` — calls `pipeline.run.find_citations(req.sentence, deps, settings.model_copy(update={"k": req.k}), mode=req.mode)` inside `llm.count_tokens()` and times it.

- [ ] **Step 1: Write the failing tests**

`tests/api/test_schema.py`:
```python
def test_json_schema_has_all_models():
    s = json_schema()
    for name in ["FindResult", "Slot", "Candidate", "PaperRef", "Evidence", "FindRequest"]:
        assert name in s["$defs"]

def test_find_result_round_trips():
    r = FindResult(sentence="x", slots=[], cite_command="", cost=Cost(tokens=0, seconds=0.0), degraded=[])
    assert r.schema_version == "1" and len(r.request_id) == 32
    assert FindResult.model_validate_json(r.model_dump_json()) == r
```
`tests/api/test_adapters_find.py` (build `ClaimResult`/`Recommendation` objects directly; a helper `rec(paper, verdict, evidence, depth)`):
```python
def test_one_slot_per_claim_with_span():
    text = "Caches matter. LRU is a classic policy for page replacement."
    res = find_result(text, [claim_result("LRU is a classic policy", "method", [rec(...supports...)])], k=5, tokens=10, seconds=1.0)
    (slot,) = res.slots
    assert slot.kind == "technique" and slot.anchor_text == "LRU is a classic policy"
    assert text[slot.span[0]:slot.span[1]] == "LRU is a classic policy"
    assert slot.need_min == 1 and slot.need_max == 5 and slot.status == "found"

def test_anchor_not_found_falls_back_to_whole_text():  # claim text paraphrased by the LLM
    ...; assert slot.span == (0, len(text)) and slot.anchor_text == text

def test_zero_claims_zero_slots():
    assert find_result("Hello.", [], k=5, tokens=0, seconds=0).slots == []

def test_claim_without_recommendations_is_none_found(): ...; assert slot.status == "none_found" and slot.candidates == []

def test_candidate_fields():
    c = candidate(rec(Paper(title="T", doi="10.1/x", venue="SOSP", year=2023), "partial", "a quote", "abstract"))
    assert c.verdict == "weak" and c.evidence == Evidence(quote="a quote", where="abstract", url="https://doi.org/10.1/x")
    assert c.tier == "ccf" and c.ccf_tier == "A" and c.key == "doi:10.1/x"

def test_candidate_url_fallbacks():  # arxiv → https://arxiv.org/abs/<id>; dblp_key → https://dblp.org/rec/<key>; none → None
def test_candidate_tier_preprint_workshop_external(): ...
def test_existing_bib_key_from_entries():  # entries {"lru93": {"title": <same title>, "doi": ""...}} → existing_bib_key == "lru93"

def test_astral_chars_span():
    text = "Latency is 5 𝜇s per op. LRU-K improves hit ratio."
    ...; assert text[slot.span[0]:slot.span[1]] == "LRU-K improves hit ratio"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/api -q`
Expected: FAIL with `ModuleNotFoundError: citescout.api`

- [ ] **Step 3: Implement `api/schema.py`, `api/adapters.py`, `api/service.py`**

Mapping rules are in the spec's resolution 1–2: `kind` maps `topic→topic`, `method→technique`, `fact→fact`; span by exact search, then whitespace/case-insensitive search, else whole text; `cite_command` from today's `ClaimResult.cite_command`s joined with a space (empty when none); `degraded` = sorted union of the claim traces' degradation notes if the trace exposes them, else `[]`. Candidates: `recommendations[:k]`. `existing_bib_key` uses the same matching as `scan._existing_key` (import it; the public alias arrives in Task 2 — until then import the private name).

- [ ] **Step 4: Wire the CLI**

`citescout find --json` prints `run_find`'s `FindResult.model_dump_json(indent=2)` (other output modes unchanged). New command `citescout schema` prints `json.dumps(json_schema(), indent=2)`. Add a test in `tests/api/test_adapters_find.py` using the existing `fake_deps` pattern from `tests/test_cli.py` (monkeypatch `cli.build_deps`): `find --json --mode pipeline "<text>"` output validates as `FindResult`.

- [ ] **Step 5: Run tests**

Run: `uv run pytest tests/api tests/test_cli.py -q`
Expected: PASS. Then `uv run pytest -q` (whole suite) — PASS except tests that asserted the old `find --json` shape, which you update to the v1 shape.

- [ ] **Step 6: Commit**

```bash
git add src/citescout/api tests/api src/citescout/cli.py tests/test_cli.py
git commit -m "feat(api): v1 result schema, find adapter, citescout schema, find --json in v1"
```

---

### Task 2: scan, verify and search in v1 (service functions + CLI)

**Files:**
- Modify: `src/citescout/api/schema.py`, `src/citescout/api/adapters.py`, `src/citescout/api/service.py`, `src/citescout/scan.py` (public aliases only), `src/citescout/cli.py` (`scan --json`, `scan --out *.json`)
- Test: `tests/api/test_adapters_scan.py`, `tests/api/test_service_verify_search.py`

**Interfaces:**
- Consumes: Task 1 models and `candidate`, `paper_ref`.
- Produces (schema): `ScanIssueKind = Literal["missing_citation","cite_not_found","cite_metadata_mismatch","cite_unsupported","cite_unverified","cite_not_a_paper"]`; `ScanIssue{file: str, line: int, section: str, sentence: str, kind: ScanIssueKind, cite_key: str|None, details: list[str], slots: list[Slot]}`; `ScanResult{schema_version, request_id, issues: list[ScanIssue], summary: dict[str,int], notes: list[str], cost: Cost}` — `summary` keys are every `ScanIssueKind` plus `cite_ok`, always present (0 when none); `ScanRequest{project_id: str, max_claims: int = 20 (0..200), max_audit: int = 50 (0..1000), mode: Literal["pipeline","agent"] = "pipeline"}`; `VerifyRequest{bibtex: str|None, title: str|None, authors: list[str] = [], year: int|None, venue: str|None, doi: str|None}`; `VerifyResult{schema_version, request_id, status: Literal["exists","mismatch","not_found","unverified"], notes: list[str], matched: PaperRef|None, bibtex: str|None}`; `SearchRequest{query: str (1..500), k: int = 10 (1..50)}`; `SearchResult{schema_version, request_id, query: str, hits: list[PaperRef], note: str|None}`.
- Produces (`scan.py` aliases): `existing_key = _existing_key`; `def bib_entries(files: dict[str, str], main: str) -> dict[str, dict]` (wraps `_entries(files, main, notes=[])`).
- Produces (adapters/service): `scan_result(report: ScanReport, plan: ScanPlan, *, seconds: float) -> ScanResult`; `async def run_scan(files: dict[str,str], main: str|None, req: ScanRequest, deps, settings, on_progress: Callable[[str,int,int],None] | None = None) -> ScanResult` (wraps `plan_scan` + `scan.run_scan` exactly as `mcp_server.scan_latex_tool` does today, including `plan.suggestions_skipped → max_claims=0`; `PaidClaimsCapError` propagates); `async def run_verify(req: VerifyRequest, deps, settings) -> VerifyResult` (logic moved from `mcp_server.verify_reference_tool`; `ValueError` for no title/doi/bibtex); `async def run_search(req: SearchRequest, deps, settings) -> SearchResult` (logic moved from `mcp_server.search_papers_tool`). `on_progress(stage, done, total)` is called at least with `("plan",1,1)`, `("scan",0,1)` and `("scan",1,1)`.

- [ ] **Step 1: Write the failing tests**

`tests/api/test_adapters_scan.py` builds a `ScanReport` + `ScanPlan` by hand:
```python
def test_issue_per_problem_cite():  # one item with cites: exists+supports, not_found, unresolved_key, metadata_mismatch, unverified, not_a_paper, exists+support="no"
    r = scan_result(report, plan, seconds=1.0)
    kinds = sorted(i.kind for i in r.issues)
    assert kinds == sorted(["cite_not_found", "cite_not_found", "cite_metadata_mismatch", "cite_unverified", "cite_not_a_paper", "cite_unsupported"])
    assert r.summary["cite_ok"] == 1
    assert any("key not in .bib" in d for i in r.issues if i.cite_key == "<unresolved key>" for d in i.details)

def test_missing_citation_issue_has_slots():  # item.needs_citation=True with 2 suggestions, bib_keys maps one
    (i,) = [x for x in r.issues if x.kind == "missing_citation"]
    assert len(i.slots) == 1 and len(i.slots[0].candidates) == 2
    assert i.slots[0].candidates[0].existing_bib_key == "<mapped key>"
    assert (i.file, i.line) == ("intro.tex", 12)

def test_summary_has_every_kind_even_when_zero(): ...
```
`tests/api/test_service_verify_search.py`: port the assertions of the existing verify/search tests in `tests/test_mcp_server.py` to `run_verify`/`run_search` (same fakes), asserting v1 shapes (`status`, `matched.title`, `bibtex` present when `exists`; `hits[0].title` for search).

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/api -q` — Expected: FAIL (`ImportError: scan_result`).

- [ ] **Step 3: Implement** the models, `scan_result`, the three service functions and the `scan.py` aliases.

- [ ] **Step 4: CLI** — `citescout scan --json` prints the v1 `ScanResult`; `scan --out report.json` writes it; Markdown output unchanged. Update existing `tests/test_scan_cli.py` JSON assertions to v1.

- [ ] **Step 5: Run** `uv run pytest -q` — Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git commit -am "feat(api): scan/verify/search in v1 and service functions; scan --json in v1"
```

---

### Task 3: projects, feedback store, token

**Files:**
- Create: `src/citescout/api/projects.py`, `src/citescout/api/feedback.py`, `src/citescout/api/auth.py`
- Modify: `src/citescout/api/schema.py`, `src/citescout/cli.py` (`citescout feedback`)
- Test: `tests/api/test_projects.py`, `tests/api/test_feedback_auth.py`

**Interfaces:**
- Produces (schema): `ProjectFiles{files: dict[str,str], main: str|None = None}`; `ProjectInfo{project_id: str, main: str|None, tex_files: list[str], bib_files: list[str]}`; `Feedback{request_id: str, slot_id: str, candidate_key: str, action: Literal["accept","reject","insert"], reason: str|None = None, client: Literal["vscode","overleaf","mcp","cli"], ts: str (ISO-8601 UTC, default now)}`.
- Produces (`projects.py`): `class ProjectError(ValueError)` with `.code` in `{"zip_too_large","bad_zip","no_tex"}`; `MAX_ZIP_BYTES = 50 * 1024 * 1024`; `KEEP_EXT = (".tex",".bib",".bbl",".cls",".sty")`; `def files_from_zip(data: bytes) -> dict[str,str]` (decode UTF-8, then latin-1 fallback; strip one common top-level folder if every entry has it; drop absolute and `..` paths); `def guess_main(files: dict[str,str]) -> str|None` (prefer `main.tex` containing `\documentclass`, else the sorted-first `.tex` containing `\documentclass`, else None); `class ProjectStore(ttl_s: float = 3600, clock=time.monotonic)` with `add(files: dict[str,str], main: str|None) -> ProjectInfo` (raises `ProjectError("no_tex")` when no `.tex`), `get(project_id: str) -> tuple[dict[str,str], str|None] | None`.
- Produces (`feedback.py`): `def feedback_path() -> Path`; `def record(fb: Feedback, path: Path | None = None) -> None`.
- Produces (`auth.py`): `def token_path() -> Path`; `def load_or_create_token(path: Path | None = None) -> str`; `def token_ok(header: str | None, token: str) -> bool`.
- CLI: `citescout feedback --request-id X --slot s1 --candidate KEY --action accept|reject|insert [--reason TEXT]` records with `client="cli"`.

- [ ] **Step 1: Write the failing tests**
```python
def test_zip_keeps_only_latex_files_and_strips_top_folder():  # zip with proj/main.tex, proj/refs.bib, proj/fig.png
    assert files_from_zip(z) == {"main.tex": ..., "refs.bib": ...}
def test_zip_drops_traversal_and_absolute():  # "../evil.tex", "/etc/passwd.tex", "a/../../b.tex"
def test_zip_non_utf8_decodes_latin1():
def test_zip_too_large():  # monkeypatch MAX_ZIP_BYTES small → ProjectError.code == "zip_too_large"
def test_bad_zip(): files_from_zip(b"not a zip") → code "bad_zip"
def test_store_no_tex_raises():  # add({"refs.bib": ""}) → code "no_tex"
def test_store_expires():  # fake clock advanced past ttl → get() is None
def test_guess_main_prefers_main_tex():
def test_feedback_appends_jsonl_0600(tmp_path):  # two records → 2 lines; stat mode & 0o777 == 0o600
def test_feedback_path_respects_xdg(monkeypatch, tmp_path):
def test_token_created_once_0600(tmp_path): a = load_or_create_token(p); b = load_or_create_token(p); assert a == b and len(a) >= 40
def test_token_ok(): assert token_ok("Bearer " + t, t) and not token_ok("Bearer x", t) and not token_ok(None, t)
def test_cli_feedback_records(...)
```

- [ ] **Step 2: Run** `uv run pytest tests/api -q` — Expected: FAIL (missing modules).
- [ ] **Step 3: Implement** the three modules and the CLI command.
- [ ] **Step 4: Run** `uv run pytest tests/api -q` — Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "feat(api): project store with safe zip import, feedback store, serve token"`

---

### Task 4: `citescout serve` — HTTP API with jobs

**Files:**
- Create: `src/citescout/api/jobs.py`, `src/citescout/api/server.py`
- Modify: `src/citescout/api/schema.py`, `src/citescout/cli.py` (`serve` command), `pyproject.toml` (extra `serve = ["starlette>=0.40", "uvicorn>=0.30"]`)
- Test: `tests/api/test_jobs.py`, `tests/api/test_server.py`

**Interfaces:**
- Consumes: Tasks 1–3 (`run_find`, `run_scan`, `run_verify`, `run_search`, `ProjectStore`, `record`, `load_or_create_token`, `token_ok`, `bib_entries`).
- Produces (schema): `JobStatus{job_id: str, kind: Literal["find","scan"], status: Literal["queued","running","done","failed","cancelled"], progress: Progress|None, result: FindResult|ScanResult|None, error: ErrorInfo|None}`, `Progress{stage: str, done: int, total: int}`, `ErrorInfo{code: str, message: str}`, `JobRef{job_id: str}`, `Health{ok: bool, version: str, schema_version: str, index_ready: bool, per_claim_usd: float, per_audit_usd: float}` (USD from `scan.TOKENS_PER_CLAIM["pipeline"]`, `scan.TOKENS_PER_AUDIT` priced like `scan.estimate_text`).
- Produces (`jobs.py`): `ProgressFn = Callable[[str, int, int], None]`; `class JobStore(limits: dict[str,int] = {"find": 2, "scan": 1}, ttl_s: float = 3600, clock=time.monotonic)` with `submit(kind: str, work: Callable[[ProgressFn], Awaitable[BaseModel]]) -> str`, `get(job_id) -> JobStatus | None`, `cancel(job_id) -> bool`. Failures: `PaidClaimsCapError` → code `over_cap`; `ValueError` → `bad_request`; anything else → `internal` with message `type(e).__name__` only (never `str(e)` for unknown exceptions, it may carry URLs with keys).
- Produces (`server.py`): `def create_app(deps: Deps, settings: Settings, token: str, *, port: int = 47321, jobs: JobStore | None = None, projects: ProjectStore | None = None) -> Starlette`. Routes: `GET /v1/health`; `POST /v1/projects` (`application/zip` body or JSON `ProjectFiles`) → 200 `ProjectInfo`, `ProjectError` → 400 with its code; `POST /v1/find` (`FindRequest`; unknown `project_id` → 404 `unknown_project`) → 202 `JobRef`; `POST /v1/scan` (`ScanRequest`) → 202 `JobRef`; `GET /v1/jobs/{id}` → `JobStatus` (404 `unknown_job`); `DELETE /v1/jobs/{id}` → 200 `{cancelled: bool}`; `POST /v1/verify` → `VerifyResult`; `POST /v1/search` → `SearchResult`; `POST /v1/feedback` → 204. Invalid JSON/body → 400 `bad_request`.
- CLI: `citescout serve [--port 47321] [--show-token] [--config PATH]` — same settings/secrets loading as the `mcp` command; `--show-token` prints the token and exits; busy port → message `port <p> is in use (is another 'citescout serve' running?)`, exit 1.

- [ ] **Step 1: Write the failing tests** (`starlette.testclient.TestClient`, deps from the MCP test helper `make_deps`, `base_url="http://127.0.0.1:47321"`)
```python
def test_health_no_token_needed(client): r = client.get("/v1/health"); assert r.status_code == 200 and r.json()["schema_version"] == "1"
def test_requires_token(client): assert client.post("/v1/search", json={"query": "x"}).status_code == 401
def test_rejects_web_origin(client): r = client.get("/v1/health", headers={"Origin": "https://evil.example"}); assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden_origin"
def test_allows_extension_origin(client): ... headers={"Origin": "chrome-extension://abc"} → 200
def test_rejects_bad_host(): TestClient(app, base_url="http://evil.example:47321").get("/v1/health").status_code == 403
def test_no_cors_headers(client): assert "access-control-allow-origin" not in client.get("/v1/health").headers
def test_find_job_lifecycle(client): job = post find → 202; poll until done (≤ 5 s); result validates as FindResult
def test_find_with_project_sets_existing_bib_key(client): upload ProjectFiles whose .bib has the fake paper → candidate.existing_bib_key == that key
def test_unknown_project_404(client)
def test_scan_job_over_cap_fails_with_code(client, monkeypatch): ... status "failed", error.code == "over_cap"
def test_zip_upload(client): body=zip bytes, headers content-type application/zip → ProjectInfo.main == "main.tex"
def test_feedback_204_and_written(client, tmp_path, monkeypatch)
def test_cancel_queued_job(): JobStore with limit 1, two jobs, cancel second → status "cancelled"
def test_job_limits_queue(): third find job stays "queued" while two run (use asyncio.Event-gated fake work)
def test_unknown_error_hides_message(): work raises RuntimeError("https://x?api_key=SECRET") → error.message == "RuntimeError"
```

- [ ] **Step 2: Run** `uv run pytest tests/api -q` — Expected: FAIL.
- [ ] **Step 3: Implement** `jobs.py`, `server.py`, the `serve` command and the `serve` extra. The server builds deps once (`build_deps(settings)`) and closes them on shutdown, as `mcp_server.serve` does.
- [ ] **Step 4: Run** `uv run pytest tests/api -q` — Expected: PASS.
- [ ] **Step 5: Smoke** — `uv run citescout serve --show-token >/dev/null && echo ok` prints `ok`; token file mode is 600 (`stat -c %a ~/.config/citescout/serve_token`).
- [ ] **Step 6: Commit** `git commit -m "feat(api): citescout serve — local HTTP API with token, origin/host checks and jobs"`

---

### Task 5: MCP on v1 + contract test across CLI, HTTP and MCP

**Files:**
- Modify: `src/citescout/mcp_server.py`, `tests/test_mcp_server.py`
- Create: `tests/api/test_contract.py`, `extensions/shared/schema.json` (output of `citescout schema`)
- Test: `tests/api/test_schema_file.py`

**Interfaces:**
- Consumes: `run_find`, `run_scan`, `run_verify`, `run_search`, `create_app`, `json_schema`.
- Produces: MCP tools (same names and parameters as today) return `<Result>.model_dump(mode="json")`; `scan_latex(path, max_claims, max_audit)` reads the project with `cli._read_project` and calls `run_scan`. Errors stay `{"error": "<message>"}` (unchanged MCP behaviour).

- [ ] **Step 1: Write the failing tests**
```python
# test_contract.py — same fake deps, same input text, three front-ends
def strip(d): d = dict(d); d.pop("request_id"); d["cost"] = {**d["cost"], "seconds": 0}; return d
async def test_find_same_everywhere(...):
    cli_json = run `find --json --mode pipeline --k 3 TEXT` via CliRunner with monkeypatched build_deps
    http_json = POST /v1/find {sentence: TEXT, k: 3} then poll job result
    mcp_json = await mcp_server.find_citations_tool(TEXT, k=3)
    assert strip(cli_json) == strip(http_json) == strip(mcp_json)
async def test_scan_same_everywhere(...): same for scan on tests' TEX/BIB fixture (CLI scan --json DIR, HTTP projects+scan, MCP scan_latex DIR)
# test_schema_file.py
def test_committed_schema_is_current():
    assert json.loads(Path("extensions/shared/schema.json").read_text()) == json_schema()
```
Update `tests/test_mcp_server.py` assertions to the v1 shapes.

- [ ] **Step 2: Run** `uv run pytest tests/api tests/test_mcp_server.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement** — MCP tools call the service functions; write `extensions/shared/schema.json` with `uv run citescout schema > extensions/shared/schema.json`.
- [ ] **Step 4: Run** `uv run pytest -q` — Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "feat(mcp): MCP tools return v1; contract test CLI = HTTP = MCP; committed JSON schema"`

---

### Task 6: npm workspace, generated TS types, shared client

**Files:**
- Create: `extensions/package.json` (workspaces `shared`, `vscode`, `overleaf`; pinned devDependencies; scripts `gen`, `test`, `build`), `extensions/tsconfig.base.json`, `extensions/shared/package.json`, `extensions/shared/src/api.d.ts` (generated), `extensions/shared/src/client.ts`, `extensions/shared/test/client.test.ts`, `extensions/shared/test/gen.test.ts`, `extensions/.gitignore` (`node_modules/`, `dist/`, `*.vsix`)

**Interfaces:**
- Produces (`api.d.ts`): TS interfaces generated by `json2ts` from `schema.json` (`$defs` → one exported interface per model, same names).
- Produces (`client.ts`): `class ServerDown extends Error`, `class Unauthorized extends Error`, `class ApiError extends Error {code: string; status: number}`, `class JobFailed extends Error {code: string}`; `interface ClientOptions {baseUrl: string; token: string; fetch?: typeof fetch; pollMs?: number; timeoutMs?: number}`; `class CiteScoutClient` with `health(): Promise<Health>`, `uploadProject(p: ProjectFiles | ArrayBuffer): Promise<ProjectInfo>` (ArrayBuffer → `application/zip`), `find(req: FindRequest, onProgress?: (p: Progress) => void, signal?: AbortSignal): Promise<FindResult>`, `scan(req: ScanRequest, onProgress?, signal?): Promise<ScanResult>`, `verify(req: VerifyRequest): Promise<VerifyResult>`, `search(req: SearchRequest): Promise<SearchResult>`, `feedback(fb: Feedback): Promise<void>`. Network error/refused → `ServerDown`; 401 → `Unauthorized`; job `failed` → `JobFailed(code)`; abort → `DELETE /v1/jobs/{id}` then rethrow the `AbortError`.

- [ ] **Step 1: Install** — `cd extensions && npm install` (pinned: typescript 5.6.3, esbuild 0.24.0, vitest 2.1.8, jsdom 25.0.1, json-schema-to-typescript 15.0.3, @types/vscode 1.85.0, @vscode/vsce 2.32.0, @types/chrome 0.0.287, @types/node 18.19.67). If a pinned version fails to install on Node 18, pick the newest release that supports Node 18 and record it in the report.
- [ ] **Step 2: Write the failing tests** (`vitest`, fake `fetch`)
```ts
test("find polls until done and reports progress", ...)        // 202 JobRef → running(progress) → done(result)
test("refused connection → ServerDown", ...)
test("401 → Unauthorized", ...)
test("failed job → JobFailed with code", ...)                  // error.code "over_cap"
test("abort cancels the job", ...)                             // DELETE /v1/jobs/<id> called
test("sends bearer token, never in the URL", ...)
test("zip upload sets application/zip", ...)
test("generated api.d.ts is up to date", ...)                  // regenerate from ../shared/schema.json in memory, compare to committed file
```
- [ ] **Step 3: Run** `cd extensions && npx vitest run shared` — Expected: FAIL.
- [ ] **Step 4: Implement** `npm run gen` (`json2ts -i shared/schema.json -o shared/src/api.d.ts --unreachableDefinitions`) and `client.ts`.
- [ ] **Step 5: Run** `npx vitest run shared` — Expected: PASS.
- [ ] **Step 6: Commit** `git add extensions && git commit -m "feat(ext): npm workspace, generated API types, shared client"` (never `node_modules`).

---

### Task 7: VS Code extension — core logic (pure, tested)

**Files:**
- Create: `extensions/vscode/package.json`, `extensions/vscode/tsconfig.json`, `extensions/vscode/src/core/latex.ts`, `extensions/vscode/src/core/diagnostics.ts`, `extensions/vscode/src/core/messages.ts`, `extensions/vscode/src/core/render.ts`, tests under `extensions/vscode/test/`

**Interfaces:**
- Produces (`latex.ts`): `sentenceAt(text: string, offset: number): {start: number; end: number; text: string}` (sentence ends at `.?!` followed by whitespace or end, or a blank line; never splits after `e.g.`, `i.e.`, `et al.`, `etc.`, `Fig.`, `Sec.`, `Eq.`, `vs.`, `cf.`, or inside `\cite{…}`); `citeEdit(text: string, at: number, key: string): {start: number; end: number; newText: string} | null` (if a `\cite`, `\citep`, `\citet` or `\autocite` command ends at `at` — allowing spaces/`~` between — add `,key` inside its braces; `null` if the key is already there; else insert `~\cite{key}` at `at`, placed before a trailing `.`/`,`/`;` if `at` is right after one); `bibFiles(texSource: string): string[]` (`\bibliography{a,b}` → `a.bib`, `b.bib`; `\addbibresource{x.bib}`; comments ignored); `appendBib(bibText: string, entry: string): string | null` (`null` if the entry's key already exists; else text with exactly one blank line before the entry and a trailing newline).
- Produces (`diagnostics.ts`): `type Sev = "error" | "warning" | "information" | "hint"`; `toDiagnostics(r: ScanResult): {file: string; line: number; severity: Sev; message: string; code: string; issue: ScanIssue}[]` — `missing_citation` → information; `cite_not_found`, `cite_metadata_mismatch`, `cite_unsupported` → warning; `cite_unverified`, `cite_not_a_paper` → hint; `line` converted to 0-based.
- Produces (`messages.ts`): `messageForError(e: unknown, baseUrl: string): string` — `ServerDown` → ``CiteScout server not reachable at ${baseUrl} — run `citescout serve`.``; `Unauthorized` → "CiteScout rejected the token — run `citescout serve --show-token` and set it with 'CiteScout: Set token'."; `JobFailed("over_cap")` → "Scan stopped: it would exceed the paid-call cap. Lower max claims or raise the cap."; others → `CiteScout: <message>`.
- Produces (`render.ts`): `renderFindHtml(r: FindResult, nonce: string): string` — per slot: anchor highlighted by searching `anchor_text` in `sentence` (HTML-escaped; first occurrence), candidates with title, `venue year`, tier/CCF badge, strong/weak badge, evidence quote, link; buttons `data-action="insert|reject" data-slot data-key`; zero slots → "No citation needed or found for this text."; all text HTML-escaped; only `<script nonce>` allowed.

- [ ] **Step 1: Write the failing tests** (vitest)
```ts
test("sentenceAt ignores e.g. and et al.", ...)
test("sentenceAt with 𝜇s and CJK", ...)
test("citeEdit merges into adjacent \\citep{a}", () => expect(apply(t, citeEdit("x \\citep{a}.", 11, "b"))).toBe("x \\citep{a,b}."))
test("citeEdit returns null when key present", ...)
test("citeEdit inserts ~\\cite before the final period", () => expect(apply("We use LRU.", citeEdit("We use LRU.", 11, "k"))).toBe("We use LRU~\\cite{k}."))
test("bibFiles reads \\bibliography and \\addbibresource, skips comments", ...)
test("appendBib skips an existing key", ...)
test("toDiagnostics maps kinds to severities and 0-based lines", ...)
test("messageForError ServerDown/Unauthorized/over_cap", ...)
test("renderFindHtml escapes and highlights astral anchor", ...)
test("renderFindHtml zero slots message", ...)
```
- [ ] **Step 2: Run** `cd extensions && npx vitest run vscode` — Expected: FAIL.
- [ ] **Step 3: Implement** the four modules (no `vscode` import in `core/`).
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "feat(vscode): LaTeX sentence/cite/bib logic, diagnostics mapping, panel rendering"`

---

### Task 8: VS Code extension — wiring, server start, packaging

**Files:**
- Create: `extensions/vscode/src/extension.ts`, `extensions/vscode/src/panel.ts`, `extensions/vscode/src/project.ts`, `extensions/vscode/src/server.ts`, `extensions/vscode/TESTING.md`, `extensions/vscode/README.md`
- Modify: `extensions/vscode/package.json` (contributes)
- Test: `extensions/vscode/test/project.test.ts`, `extensions/vscode/test/server.test.ts`

**Interfaces:**
- Consumes: Task 6 client, Task 7 core.
- Produces: commands `citescout.find` ("CiteScout: Find citations"), `citescout.scan` ("CiteScout: Scan document"), `citescout.setToken` ("CiteScout: Set token"); settings `citescout.serverUrl` (default `http://127.0.0.1:47321`), `citescout.serveCommand` (default `citescout serve`), `citescout.autoStart` (default `true`), `citescout.maxClaims` (20), `citescout.maxAudit` (50); activation `onLanguage:latex` + the commands; `project.ts`: `collectProject(files: {path: string; text: string}[], activePath: string | null): ProjectFiles` (keeps `.tex/.bib/.bbl`, ≤ 500 files, ≤ 5 MB each, workspace-relative paths, `main` = active file if it contains `\documentclass`); `server.ts`: `ensureServer(client, opts: {autoStart: boolean; command: string; spawn: SpawnFn; waitMs: number}): Promise<void>` (health OK → return; else spawn detached once, poll health every 1 s up to `waitMs` = 60000, else throw `ServerDown`). Token: SecretStorage value if set, else read the token file (`~/.config/citescout/serve_token`).
- Behaviour: find → `ensureServer` → `uploadProject` (open buffers win over disk) → `client.find` with progress notification (cancellable) → webview panel (CSP with nonce) → Insert applies one `WorkspaceEdit` (`citeEdit` + `appendBib` on the chosen .bib; ask with QuickPick when `bibFiles` gives several; skip bib when `existing_bib_key`, using that key) and records `insert` feedback; Reject records `reject`. Scan → confirm dialog "Scan up to N claims and M citation checks (≤ $X)" using `Health.per_claim_usd`/`per_audit_usd` → `client.scan` → `DiagnosticCollection` from `toDiagnostics`; code action on `missing_citation` opens the panel with that issue's slots. All errors shown via `messageForError`.

- [ ] **Step 1: Write the failing tests** — `collectProject` limits and main selection; `ensureServer` spawns once and gives up after `waitMs` (fake clock/spawn/client).
- [ ] **Step 2: Run** `npx vitest run vscode` — Expected: FAIL.
- [ ] **Step 3: Implement** the wiring files and `contributes`.
- [ ] **Step 4: Build and package** — `cd extensions/vscode && npm run build && npx vsce package --no-dependencies -o citescout.vsix`. Expected: `citescout.vsix` created (not committed).
- [ ] **Step 5: Write `TESTING.md`** — manual smoke checklist: install the vsix, open a LaTeX project, find on a sentence, insert (check one undo restores the .tex and the .bib), reject, scan and Problems panel, server stopped → message, wrong token → message.
- [ ] **Step 6: Run** `npx vitest run vscode` — Expected: PASS. **Commit** `git commit -m "feat(vscode): commands, review panel, scan diagnostics, server autostart, vsix packaging"`

---

### Task 9: Overleaf extension — core logic (pure, tested)

**Files:**
- Create: `extensions/overleaf/package.json`, `extensions/overleaf/tsconfig.json`, `extensions/overleaf/src/core/editor.ts`, `extensions/overleaf/src/core/protocol.ts`, `extensions/overleaf/src/core/render.ts`, tests under `extensions/overleaf/test/` (vitest, `environment: "jsdom"`), `extensions/overleaf/test/fixtures/cm6.html` (a CodeMirror-6 DOM snippet: `.cm-editor > .cm-scroller > .cm-content > .cm-line*`)

**Interfaces:**
- Produces (`editor.ts`): `projectIdFromUrl(url: string): string | null` (`/project/<24 hex>`); `zipUrl(projectId: string): string` = `https://www.overleaf.com/project/${id}/download/zip`; `selectedEditorText(doc: Document): string | null` (only when the selection is inside `.cm-content`; lines from `.cm-line` joined with `\n`); `insertAtCursor(doc: Document, text: string): boolean` (`doc.execCommand("insertText", false, text)` on the focused `.cm-content`; false when not focused/rejected); `activeFileName(doc: Document): string | null` (from Overleaf's file tree selected entry; null if not found).
- Produces (`protocol.ts`): `type Req = {type: "health"} | {type: "find"; sentence: string; projectId: string | null} | {type: "scan"; projectId: string; maxClaims: number; maxAudit: number} | {type: "feedback"; fb: Feedback}`; `type Res = {ok: true; data: unknown} | {ok: false; message: string}`; `async function handle(req: Req, deps: {client: CiteScoutClient; fetchZip: (projectId: string) => Promise<ArrayBuffer>; baseUrl: string}): Promise<Res>` — find uploads the zip once per projectId per 10 minutes (cached project_id) so `existing_bib_key` works; scan always re-uploads; errors mapped with the same wording as VS Code's `messageForError` (copy the function into `shared/src/messages.ts` and import it from both extensions — move it there in this task and re-export from VS Code core).
- Produces (`render.ts`): `renderFind(doc: Document, r: FindResult): HTMLElement`, `renderScan(doc: Document, r: ScanResult): HTMLElement`, `renderError(doc: Document, message: string): HTMLElement` — DOM nodes (textContent only, no innerHTML with data), same content rules as VS Code's panel; scan list items `file.tex:line — kind — sentence`.

- [ ] **Step 1: Write the failing tests**
```ts
test("projectIdFromUrl", ...)
test("selectedEditorText only inside .cm-content, joins lines", ...)   // fixture
test("insertAtCursor returns false when editor not focused", ...)
test("handle(find) uploads zip once and reuses project id", ...)
test("handle maps ServerDown to the shared message", ...)
test("renderFind zero slots message; astral anchor highlighted; no innerHTML injection", ...) // title "<img onerror>" stays text
test("renderScan lists file:line", ...)
```
- [ ] **Step 2: Run** `npx vitest run overleaf` — Expected: FAIL.
- [ ] **Step 3: Implement** (move `messageForError` to `shared/src/messages.ts`; VS Code imports it from there; its tests still pass).
- [ ] **Step 4: Run** `npx vitest run` (all workspaces) — Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "feat(overleaf): editor selection/insert helpers, worker protocol, panel rendering"`

---

### Task 10: Overleaf extension — MV3 wiring, build, docs for all three front-ends

**Files:**
- Create: `extensions/overleaf/manifest.json`, `extensions/overleaf/src/background.ts`, `extensions/overleaf/src/content.ts`, `extensions/overleaf/src/options.html`, `extensions/overleaf/src/options.ts`, `extensions/overleaf/build.mjs`, `extensions/overleaf/TESTING.md`, `docs/interfaces.md`
- Modify: `README.md` (short "Use it in VS Code / Overleaf / Claude Code" section linking `docs/interfaces.md`)
- Test: `extensions/overleaf/test/manifest.test.ts`

**Interfaces:**
- Consumes: Task 9 core, Task 6 client.
- Produces: manifest MV3 — `"name": "CiteScout for Overleaf"`, `"permissions": ["storage", "contextMenus", "clipboardWrite"]`, `"host_permissions": ["http://127.0.0.1/*", "https://www.overleaf.com/*"]`, `"background": {"service_worker": "background.js", "type": "module"}`, content script `content.js` on `https://www.overleaf.com/project/*`, `"options_page": "options.html"`; no `<all_urls>`, no remote code. Background: context menu "CiteScout: find citations" (selection), message handler = `handle`; token and server URL in `chrome.storage.local` (never `sync`). Content: floating button on selection inside the editor, shadow-DOM panel, Insert → `insertAtCursor("~\\cite{key}")` (fallback: clipboard + toast), BibTeX → clipboard, or "Insert at end of this .bib" when `activeFileName` ends with `.bib`; Scan button in the panel → confirm (caps + ≤ $X from health) → results; Reject/Insert send feedback with `client: "overleaf"`. `build.mjs` bundles to `extensions/overleaf/dist/` with esbuild.
- `docs/interfaces.md`: start the server (`citescout serve`, `--show-token`), install the VS Code `.vsix`, load the unpacked Overleaf extension and paste the token, configure MCP in Claude Code; what each front-end can do (the spec's table); privacy (local only, token, what leaves the machine).

- [ ] **Step 1: Write the failing test** — `manifest.test.ts`: host permissions exactly the two above; no `<all_urls>`; storage used is `local` (grep built `background.js` for `storage.sync` → none).
- [ ] **Step 2: Run** `npx vitest run overleaf` — Expected: FAIL.
- [ ] **Step 3: Implement** wiring, build script, options page.
- [ ] **Step 4: Build** — `cd extensions/overleaf && node build.mjs` → `dist/` with `manifest.json`, `background.js`, `content.js`, `options.html`, `options.js`.
- [ ] **Step 5: Write `TESTING.md`** (load unpacked in Chrome/Chromium, set token, select a sentence in an Overleaf project, find, insert, BibTeX to clipboard and into an open `.bib`, scan, server stopped → message) and `docs/interfaces.md` + README section.
- [ ] **Step 6: Run** `cd extensions && npx vitest run` and `uv run pytest -q` — Expected: PASS. **Commit** `git commit -m "feat(overleaf): MV3 extension wiring and build; docs for VS Code, Overleaf and MCP"`
