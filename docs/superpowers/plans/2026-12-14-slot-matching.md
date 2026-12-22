# Slot Matching Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A new engine mode, `slots`, that splits a sentence into citation spots and fills each one by the v2 rules: context first, then a designated path (resolve the thing, choose the document) or an open path (property-checked retrieval), with explicit honest outcomes and per-spot evaluation.

**Architecture:** New modules beside the existing pipeline, which stays untouched and selectable: `slot_models.py` (types), `pipeline/slots.py` (slot analysis), `pipeline/context.py` (context-first), `pipeline/things.py` (thing resolver + document choice), `pipeline/open_slots.py` (open path over today's local pipeline), `pipeline/slot_run.py` (orchestrator, verification, outcomes), `index/contexts.py` (citation-context index), `evaluation/slots_dataset.py` + `evaluation/slots_eval.py`. The API layer (`api/`) gains `mode="slots"`; the CLI, MCP and both extensions show the new outcomes.

**Tech Stack:** Python / Pydantic / SQLite (FTS5) / the existing `LLM.complete_json` protocol; GROBID (local container) for the context index; TypeScript (extensions) for display only.

**Spec:** `docs/superpowers/specs/2026-12-14-slot-matching-design.md` — read it including the "Builder-check resolutions", which amend the sections above them. Evidence and rules V1–V8: `docs/research/2026-12-14-citation-logic-study.md`, section "Blind replication".

## Global Constraints

- `mode="pipeline"` and `mode="agent"` behave exactly as before (`find_citations`, `find_for_claim_local`, `find_for_claim_agent` are not changed in behaviour; new optional parameters are allowed only where a task says so).
- Every returned paper candidate passes the existing existence gate (`pipeline/gate.py`) and gets BibTeX from `pipeline/bibtex.bibtex_for`; no metadata from an LLM. LLM output is used only as search keys, labels and questions.
- Evaluation safety applies to every new retrieval path: `exclude` (index nodes), `exclude_keys` (DOIs / title keys / `arxiv:<id>`) and `published_before` must filter every candidate; the citation-context index must also drop contexts whose citing paper is excluded or dated after the cutoff.
- `designated` is computed in code: true iff `attaches_to ∈ {name, term, authors, described_work}` or `role ∈ {use, baseline, compare}`.
- Reference counts by `form`: `single` → (1, 1); `examples` → (2, 5); `exhaustive` → (3, 10); `support` → (1, 3).
- Slot statuses: `found`, `reuse_existing`, `author_must_supply`, `none_needed`, `needs_full_text`, `needs_non_paper_source`, `none_found`.
- LLM budget per sentence: one slot-analysis call; a designated slot adds at most one proposal call; an open slot adds no more calls than `find_for_claim_local` makes today. In `scan` audits the thing resolver uses no LLM call.
- A paid-endpoint run counts every slot that triggers retrieval as one claim against `Settings.max_paid_claims` (same `deps.paid_claims` accounting as `find_citations`).
- Keys and tokens are never logged. No GPU needed; vector search stays optional.
- Tests use fakes and fixtures only (`tests/fakes.py`, `tiny_index`); never the real `data/index/*.sqlite`, network or API keys.
- Python: `uv run pytest -q -p no:cacheprovider`, `uv run ruff check src tests`, `uv run ruff format --check src tests`. TypeScript: `cd extensions && npx vitest run`, `npx tsc --noEmit -p <pkg>`.
- Commit messages end with the attribution lines of the committing agent's session reminder.

## Review Focus

1. **The LLM returns a slot whose `anchor_text` is not in the sentence, or malformed JSON** → the sentence still gets one whole-sentence open slot and a result; nothing raises. (Task 1 tests.)
2. **A name with two unrelated meanings ("CFS") or a name that matches nothing** → both candidates with a note, or `none_found`; never a silent wrong pick. (Task 3 tests.)
3. **The draft's `.bib` already has the work under another spelling or version (arXiv vs conference)** → `reuse_existing` with the user's key, not a duplicate suggestion. (Task 2 tests.)
4. **A fact slot whose number is not in any abstract** → `needs_full_text` with weak candidates labelled as unconfirmed; never a `strong` candidate. (Task 4 tests.)
5. **Evaluation leak:** the paper under test (or its arXiv twin, or a context mined from it) comes back as the answer → must be impossible on every path. (Tasks 3, 5, 9, 10 tests.)

---

### Task 1: Slot types and slot analysis

**Files:**
- Create: `src/citescout/slot_models.py`, `src/citescout/pipeline/slots.py`
- Test: `tests/test_slots.py`

**Interfaces:**
- Produces (`slot_models.py`):
  - `AttachesTo = Literal["name","term","authors","described_work","class","claim","fact"]`; `Role = Literal["use","baseline","compare","credit","example","support","background"]`; `Form = Literal["single","examples","exhaustive","support"]`; `SlotStatus` (the seven values in Global Constraints).
  - `FORM_COUNTS: dict[Form, tuple[int, int]]` with the Global Constraints values.
  - `class CiteSlot(BaseModel)`: `id: str` ("s1", "s2", …), `anchor_text: str`, `span: tuple[int, int]`, `attaches_to`, `role`, `thing: str = ""`, `property: str = ""`, `form: Form`, `needs_citation: bool = True`, `fixed_key: str | None = None` (scan: the existing cite key this slot describes); computed properties `designated: bool`, `need_min: int`, `need_max: int`.
  - `class PageSuggestion(BaseModel)`: `title: str`, `url: str`, `raw_reference: str`, `times_cited: int`, `bibtex: str`.
  - `class SlotCandidate(BaseModel)`: `rec: Recommendation`, `identity: Literal["verified","unverified"] | None = None`, `property_confirmed: bool | None = None`, `existing_bib_key: str | None = None`.
  - `class SlotResult(BaseModel)`: `slot: CiteSlot`, `status: SlotStatus`, `candidates: list[SlotCandidate] = []`, `pages: list[PageSuggestion] = []`, `notes: list[str] = []`, `tokens: int = 0`.
- Produces (`pipeline/slots.py`):
  - `class FixedCite(NamedTuple)`: `key: str`, `title: str`.
  - `def is_designated(attaches_to: AttachesTo, role: Role) -> bool`.
  - `def whole_sentence_slot(sentence: str, sid: str = "s1") -> CiteSlot` (attaches_to "claim", role "support", form "support", property = the sentence).
  - `async def analyze_slots(sentence: str, llm: LLM, *, previous: str = "", following: str = "", fixed: list[FixedCite] | None = None) -> list[CiteSlot]`.

- [ ] **Step 1: Write the failing tests** (`tests/test_slots.py`, `FakeLLM` from `tests/fakes.py`)

```python
def test_designated_rule():
    assert is_designated("name", "example") and is_designated("class", "baseline")
    assert not is_designated("class", "example") and not is_designated("fact", "support")

def test_form_counts():
    s = CiteSlot(id="s1", anchor_text="x", span=(0, 1), attaches_to="class", role="example", form="examples")
    assert (s.need_min, s.need_max) == (2, 5)
    assert FORM_COUNTS == {"single": (1, 1), "examples": (2, 5), "exhaustive": (3, 10), "support": (1, 3)}

async def test_analyze_two_named_slots():  # fake LLM returns two name slots for "…such as Memcached and CacheLib…"
    slots = await analyze_slots(SENT, llm)
    assert [s.thing for s in slots] == ["Memcached", "CacheLib"] and all(s.designated for s in slots)
    assert all(SENT[s.span[0]:s.span[1]] == s.anchor_text for s in slots)
    assert [s.id for s in slots] == ["s1", "s2"]

async def test_anchor_not_in_sentence_falls_back_to_whole_sentence():
    (s,) = await analyze_slots("Caches matter.", llm_returning(anchor_text="buffer pools"))
    assert s.anchor_text == "Caches matter." and s.span == (0, 14) and not s.designated

async def test_malformed_output_gives_one_open_slot():  # complete_json raises LLMOutputError
    (s,) = await analyze_slots("Caches matter.", raising_llm)
    assert s.attaches_to == "claim" and s.form == "support" and s.property == "Caches matter."

async def test_empty_slot_list_means_none_needed():  # LLM says no citation needed
    (s,) = await analyze_slots("We now describe our design.", llm_returning_none_needed)
    assert s.needs_citation is False

async def test_fixed_cites_are_all_described():  # fixed=[FixedCite("lru93","The LRU-K…"), FixedCite("arc03","ARC…")]
    slots = await analyze_slots(SENT2, llm, fixed=FIXED)
    assert sorted(s.fixed_key for s in slots) == ["arc03", "lru93"]  # a key the LLM omits gets a whole-sentence slot

async def test_thing_required_for_designated():  # LLM gives attaches_to="name" with thing="" → thing = anchor_text
```

- [ ] **Step 2: Run** `uv run pytest tests/test_slots.py -q` — Expected: FAIL (`ModuleNotFoundError: citescout.slot_models`).
- [ ] **Step 3: Implement.** One `llm.complete_json` call with a response schema `{"slots": [{anchor_text, attaches_to, role, thing, property, form, needs_citation, fixed_key?}]}`. The system prompt defines each field in one line and carries 6 worked examples covering: a list of named systems; a named term; "Surname et al."; a described-but-unnamed study; a class with a stated property; a number. Write the examples yourself in the style of systems papers (do not copy sentences from `data/`). Validation in code: anchor must occur in the sentence (exact, then whitespace/case-insensitive) else fall back to the whole sentence; `thing` defaults to the anchor for designated slots; ids assigned in order; on `TRANSIENT_LLM_ERRORS` return `[whole_sentence_slot(sentence)]`; with `fixed`, every key gets exactly one slot.
- [ ] **Step 4: Run** `uv run pytest tests/test_slots.py -q` then the full suite and ruff — Expected: PASS.
- [ ] **Step 5: Commit** `feat(slots): slot types and slot analysis`

---

### Task 2: Context-first resolver

**Files:**
- Create: `src/citescout/pipeline/context.py`
- Test: `tests/test_slot_context.py`

**Interfaces:**
- Consumes: `CiteSlot`; `scan.bib_entries(files, main) -> dict[str, dict]` (entry fields: title, doi, year, author, venue, type, url…); `evaluation.latex.all_sentences`, `flatten`, `find_main_tex`; `index.db.title_key`.
- Produces:
  - `class ProjectContext(BaseModel)`: `entries: dict[str, dict] = {}`, `cited_after: dict[str, list[str]] = {}` (normalised name → cite keys that follow it somewhere in the draft), `own_authors: list[str] = []`.
  - `def build_project_context(files: dict[str, str], main: str | None = None, own_authors: list[str] | None = None) -> ProjectContext` (own_authors default: surnames parsed from `\author{…}` of the main file; `[]` if none).
  - `class ContextHit(BaseModel)`: `status: Literal["reuse_existing", "author_must_supply"]`, `key: str | None = None`, `entry: dict | None = None`, `note: str = ""`.
  - `def resolve_in_context(slot: CiteSlot, sentence: str, ctx: ProjectContext | None) -> ContextHit | None`.
  - `def bib_key_for(paper: Paper, ctx: ProjectContext | None) -> str | None` (same matching as `scan.existing_key`: DOI, then title key, arXiv id).

- [ ] **Step 1: Write the failing tests**

```python
def test_name_in_bib_title_reuses_key():       # slot thing "ARC", entry arc03 title "ARC: A Self-Tuning, Low Overhead Replacement Cache"
    assert resolve_in_context(slot, SENT, ctx).key == "arc03"
def test_name_cited_elsewhere_in_draft():       # draft has "…Memcached~\cite{memcached}…"; bib title "A distributed memory object caching system"
    assert resolve_in_context(slot_memcached, SENT, ctx).key == "memcached"
def test_authors_slot_matches_surnames_and_year():  # "Gray et al." + entry author "Gray, Jim and …"
def test_ambiguous_bib_match_returns_none():    # two entries contain the name → None (search decides), no guess
def test_short_common_name_needs_word_boundary():  # thing "Go" must not match "Google File System"
def test_first_person_is_author_must_supply():  # "In our previous work …" attaches_to described_work
    assert resolve_in_context(slot, "In our previous work we showed X.", ctx).status == "author_must_supply"
def test_use_role_without_name_is_author_must_supply():  # "We use an in-house simulator." role use, thing ""
def test_use_role_with_name_continues():        # "We use DPDK." → None (resolver path)
def test_own_authors_match_is_not_must_supply(): # thing names an own_authors surname → None
def test_no_context_only_wording_rules_apply(): # ctx=None: first-person rule still fires, bib rules do not
def test_bib_key_for_matches_arxiv_and_conference_versions():
def test_build_project_context_reads_cited_after_and_authors():
```

- [ ] **Step 2: Run** `uv run pytest tests/test_slot_context.py -q` — Expected: FAIL (module missing).
- [ ] **Step 3: Implement.** Matching is code only (no LLM). Name matching: case-insensitive, word-boundary, on the entry title, the key, and `cited_after`; names shorter than 3 characters match only through `cited_after`. First-person patterns: `our (previous|prior|earlier) (work|paper|system|study)`, `we (previously|earlier)`, `in (prior|previous) work,? we`.
- [ ] **Step 4: Run** the test file, the full suite and ruff — Expected: PASS.
- [ ] **Step 5: Commit** `feat(slots): context-first resolver (draft bibliography, own work)`

---

### Task 3: Thing resolver and document choice

**Files:**
- Create: `src/citescout/pipeline/things.py`
- Modify: `src/citescout/index/search.py` (add `LocalIndex.name_lookup`), `src/citescout/agent/tools.py` (add `Toolbox.lookup_name`)
- Test: `tests/test_things.py`, `tests/index/test_name_lookup.py`

**Interfaces:**
- Consumes: `CiteSlot`, `PageSuggestion`; `Toolbox` (its exclusion and filter checks), `LocalIndex.match_searchable`, `pipeline.local.same_work`, `scan.is_non_paper`.
- Produces (`index/search.py`): `LocalIndex.name_lookup(name: str, k: int = 10, extra_tiers=None) -> list[Hit]` — FTS phrase match of the name in titles first, then in abstracts, ranked title-first then by in-field citations; `[]` for names shorter than 2 characters.
- Produces (`agent/tools.py`): `async Toolbox.lookup_name(name: str, k: int = 10) -> ToolResult` — `name_lookup` through the toolbox's exclusion/filter checks; candidates join the board with `via="name"`.
- Produces (`pipeline/things.py`):
  - `class CitedFor(NamedTuple)`: `node: str | None` (index node, e.g. "p:123" or "x:W…"), `raw_reference: str`, `url: str | None`, `is_page: bool`, `count: int`.
  - `class ContextIndex(Protocol)`: `def works_cited_for(self, name: str, *, before: date | None = None, exclude: frozenset[str] = frozenset()) -> list[CitedFor]`; `def names_for(self, node: str) -> list[str]`.
  - `class EmptyContextIndex` (both methods return `[]`).
  - `class ThingGroup(BaseModel)`: `papers: list[Paper]` (versions of one work, earliest first), `pages: list[PageSuggestion] = []`, `agreement: int` (number of sources that proposed it), `sources: list[str]`.
  - `class ThingResolution(BaseModel)`: `groups: list[ThingGroup]` (best first; two when ambiguous), `notes: list[str] = []`.
  - `async def resolve_thing(slot: CiteSlot, sentence: str, tools: Toolbox, llm: LLM | None, ctxindex: ContextIndex, *, before: date | None = None) -> ThingResolution` (`llm=None`: no proposal call — used by scan audits).
  - `class DocChoice(BaseModel)`: `papers: list[Paper]` (first = recommended), `pages: list[PageSuggestion]`, `prefer_page: bool`, `note: str = ""`.
  - `def choose_document(group: ThingGroup, slot: CiteSlot) -> DocChoice`.
  - `def page_bibtex(title: str, url: str, key: str) -> str` (`@misc` with `title`, `howpublished = {\url{…}}`, `note = {Accessed: check date}`).

- [ ] **Step 1: Write the failing tests** (fixture index with: a system paper whose title has the name; one whose name is only in the abstract; an arXiv + conference pair of the same work; two unrelated works sharing a short name; a fake `ContextIndex`)

```python
async def test_name_in_title_resolves():
async def test_name_only_in_abstract_resolves():
async def test_versions_grouped_earliest_peer_reviewed_first():      # arXiv 2019 + OSDI 2020 → one group, OSDI first
async def test_context_index_finds_name_absent_from_title_and_abstract():
async def test_ambiguous_name_returns_two_groups_with_note():        # Review Focus 2
    r = await resolve_thing(slot("CFS"), SENT, tools, None, EmptyContextIndex())
    assert len(r.groups) == 2 and any("ambiguous" in n for n in r.notes)
async def test_unknown_name_returns_no_groups():
async def test_llm_proposal_counts_only_if_it_matches_a_record():    # fake LLM proposes one real, one invented title
async def test_llm_none_makes_no_llm_call():
async def test_excluded_paper_never_returned():                      # Review Focus 5: exclude node and exclude_keys, incl. arXiv twin
async def test_published_before_filters_later_versions():
async def test_authors_slot_uses_surnames_and_property():            # "Gray et al." + property about transactions
async def test_bare_authors_slot_returns_up_to_three_with_note():
def test_choose_document_use_role_prefers_page_when_context_says_so():   # group.pages non-empty and cited more than the paper
    assert choose_document(g, slot_use).prefer_page is True
def test_choose_document_credit_role_prefers_earliest_peer_reviewed():
def test_choose_document_property_matches_later_version():           # property words appear only in the journal version's abstract
def test_page_bibtex_is_misc_with_url():
def test_name_lookup_title_before_abstract_and_phrase_only():        # tests/index
```

- [ ] **Step 2: Run** `uv run pytest tests/test_things.py tests/index/test_name_lookup.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement.** Sources in order: context index (`works_cited_for(thing)`), `tools.lookup_name(thing)`, then — only when `llm` is given and fewer than two sources agree — one `complete_json` call "Which published work or project page introduced or defines <thing> as used in: <sentence>? Give up to 3 titles with year." whose titles are kept only if `index.match_searchable` finds them. `described_work` slots skip name lookup and return no groups (the orchestrator sends them to the open path with `form="single"`). Group by `same_work`; `agreement` = number of distinct sources; ambiguous = the top two groups have equal agreement and neither title contains the other's name-defining token sequence. Pages: `CitedFor` rows with `is_page` become `PageSuggestion`s (with `page_bibtex`).
- [ ] **Step 4: Run** the two test files, the full suite and ruff — Expected: PASS.
- [ ] **Step 5: Commit** `feat(slots): thing resolver, document choice, name lookup`

---

### Task 4: Open path

**Files:**
- Create: `src/citescout/pipeline/open_slots.py`
- Test: `tests/test_open_slots.py`

**Interfaces:**
- Consumes: `find_for_claim_local(claim, deps, settings, published_before, *, cite_keys, exclude, exclude_keys) -> ClaimResult`; `CiteSlot`, `SlotResult`, `SlotCandidate`; `bib_key_for`.
- Produces: `async def find_open(slot: CiteSlot, sentence: str, deps: Deps, settings: Settings, ctx: ProjectContext | None = None, *, published_before: date | None = None, cite_keys=None, exclude=frozenset(), exclude_keys=frozenset()) -> SlotResult`.

Decisions:
- The claim given to the local pipeline is `Claim(id=slot.id, text=slot.property or sentence, kind=K)` with `K`: `class → "topic"`, `claim → "method"`, `fact → "fact"`, `described_work → "method"`. So the judge's question is the slot's property and no LLM call is added.
- `settings.k` is set to `slot.need_max` for the call.
- Mapping: `Recommendation.verdict == "supports"` → `property_confirmed=True`; `"partial"` → `False`.
- Status: `found` if any candidate is confirmed, or if the slot is `class` and any candidate exists; `needs_full_text` if the slot is `fact` (or `claim`/`described_work`) with candidates but none confirmed; `none_found` with no candidates.
- A `fact` slot never returns a candidate with `property_confirmed=True` unless the judge said `supports` (which for facts already requires the number in the quote).
- Order: confirmed first; inside each tier, candidates whose paper is in the draft's bibliography (`bib_key_for`) first, then the pipeline's order. Truncate to `need_max`. `existing_bib_key` filled.
- Notes: `"property not confirmed from the abstract"` on every unconfirmed candidate's slot; `"fewer than <need_min> found"` when short.

- [ ] **Step 1: Write the failing tests** (monkeypatch `open_slots.find_for_claim_local` with a fake returning chosen `ClaimResult`s; assert the `Claim` it receives)

```python
async def test_claim_text_is_property_and_kind_mapped():
async def test_k_is_need_max():
async def test_confirmed_before_unconfirmed_and_bib_first():
async def test_fact_with_only_partial_is_needs_full_text():           # Review Focus 4
    r = await find_open(fact_slot, SENT, deps, settings)
    assert r.status == "needs_full_text" and all(c.property_confirmed is False for c in r.candidates)
async def test_class_slot_with_partials_is_found_with_note():
async def test_no_candidates_is_none_found():
async def test_truncates_to_need_max_and_notes_when_short():
async def test_exclusions_and_cutoff_are_passed_through():
```

- [ ] **Step 2: Run** `uv run pytest tests/test_open_slots.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement** `find_open` per the decisions.
- [ ] **Step 4: Run** the test file, the full suite and ruff — Expected: PASS.
- [ ] **Step 5: Commit** `feat(slots): open path with property check and list sizing`

---

### Task 5: Orchestrator, verification and outcomes

**Files:**
- Create: `src/citescout/pipeline/slot_run.py`
- Modify: `src/citescout/pipeline/run.py` (`Deps.context_index: ContextIndex | None = None`)
- Test: `tests/test_slot_run.py`

**Interfaces:**
- Consumes: Tasks 1–4; `pipeline.gate.verify_existence`, `pipeline.bibtex.bibtex_for` / `make_cite_key`, `_CiteKeys`, `Toolbox`, `SearchFilters`, `effective_tiers`, `count_tokens`, `PaidClaimsCapError`.
- Produces:
  - `class SentenceSlots(BaseModel)`: `sentence: str`, `offset: int` (start of the sentence in the input text), `slots: list[SlotResult]`.
  - `def split_sentences(text: str) -> list[tuple[int, str]]` (offset, sentence; never splits after `e.g.`, `i.e.`, `et al.`, `etc.`, `Fig.`, `Sec.`, `Eq.`, `vs.`, `cf.`, inside `\cite{…}` or braces).
  - `async def fill_slot(slot: CiteSlot, sentence: str, deps: Deps, settings: Settings, ctx: ProjectContext | None, *, published_before=None, cite_keys=None, exclude=frozenset(), exclude_keys=frozenset(), use_llm: bool = True) -> SlotResult`.
  - `async def find_slots(text: str, deps: Deps, settings: Settings, *, project: ProjectContext | None = None, published_before: date | None = None, exclude=frozenset(), exclude_keys=frozenset(), on_result: Callable[[SentenceSlots], None] | None = None) -> list[SentenceSlots]`.
  - `MAX_SENTENCES = 12` (more → `TooManyClaimsError` with the same wording as today).

Flow of `fill_slot`: `needs_citation False` → `none_needed`. Else `resolve_in_context` → `reuse_existing` (candidate built from the bib entry through `resolve.resolve_reference`; if it cannot be resolved the status is still `reuse_existing` with no candidate and a note) or `author_must_supply`. Else designated → `resolve_thing` → no groups: if `attaches_to == "described_work"` go to `find_open` with `form="single"`, else `none_found`; groups → `choose_document` → candidates = recommended paper first (then other versions, and the second group when ambiguous) → each verified by the existence gate and given BibTeX → `identity="verified"` when the name/term/surnames occur in the record's title or abstract or the record came from the context index for that name, else `"unverified"`; status `needs_non_paper_source` when `prefer_page` (pages listed, the paper candidates still included), else `found`, or `none_found` when the gate rejects everything. Open → `find_open`.

- [ ] **Step 1: Write the failing tests** (FakeLLM for slot analysis; `tiny_index`; monkeypatched `find_open` where the open path is not under test)

```python
async def test_named_slot_found_with_verified_identity_and_bibtex():
async def test_two_slots_in_one_sentence_are_independent():           # one name, one class
async def test_reuse_existing_returns_users_key_without_search():     # Review Focus 3; assert Toolbox was never built
async def test_author_must_supply_makes_no_retrieval_and_no_llm_beyond_analysis():
async def test_none_needed_slot_has_no_candidates():
async def test_ambiguous_name_lists_both_groups_with_note():
async def test_prefer_page_gives_needs_non_paper_source_with_pages():
async def test_described_work_goes_to_open_path_single():
async def test_gate_rejection_gives_none_found_and_note():
async def test_excluded_paper_never_in_any_slot():                    # Review Focus 5: named slot whose only match is the excluded paper → none_found
async def test_paid_cap_counts_retrieval_slots():                     # PaidClaimsCapError when over max_paid_claims; none_needed/reuse slots not counted
async def test_too_many_sentences_raises():
def test_split_sentences_abbreviations_and_cites():
async def test_slot_analysis_failure_still_returns_a_result():        # Review Focus 1
async def test_tokens_are_per_slot_result():
```

- [ ] **Step 2: Run** `uv run pytest tests/test_slot_run.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement.** Sentences run concurrently with the existing `CLAIM_CONCURRENCY` semaphore; slots of one sentence run concurrently; errors of one slot do not cancel others (a failed slot becomes `none_found` with a note naming the exception class). `deps.context_index or EmptyContextIndex()`.
- [ ] **Step 4: Run** the test file, the full suite and ruff — Expected: PASS.
- [ ] **Step 5: Commit** `feat(slots): orchestrator, identity verification and outcomes`

---

### Task 6: API, CLI and MCP in `slots` mode

**Files:**
- Modify: `src/citescout/api/schema.py`, `src/citescout/api/adapters.py`, `src/citescout/api/service.py`, `src/citescout/api/server.py`, `src/citescout/cli.py`, `src/citescout/mcp_server.py`, `src/citescout/render.py`, `extensions/shared/schema.json`
- Test: `tests/api/test_slots_api.py`; update `tests/api/test_contract.py` (add a slots-mode case)

**Interfaces:**
- Schema: `Slot.status` gains `reuse_existing`, `author_must_supply`, `none_needed`; `Slot` gains optional `designated: bool | None`, `attaches_to: str | None`, `role: str | None`, `thing: str | None`, `property: str | None`, `form: str | None`, `notes: list[str] = []`, `page_suggestions: list[PageSuggestion] = []` (schema model `PageSuggestion{title, url, raw_reference, times_cited, bibtex}`); `Candidate` gains optional `identity: Literal["verified","unverified"] | None` and `property_confirmed: bool | None`; `FindRequest.mode: Literal["pipeline","agent","slots"] = "pipeline"`. `SlotKind` mapping from `attaches_to`: name→entity, term→term, authors→entity, described_work→claim, class→topic, claim→claim, fact→fact.
- Adapters: `def find_result_from_slots(text: str, sentences: list[SentenceSlots], *, tokens: int, seconds: float) -> FindResult` — one `Slot` per `SlotResult`; `span` offset by the sentence offset; a `reuse_existing` slot's candidate carries `existing_bib_key`; `cite_command` built from the first candidate (or existing key) of each `found`/`reuse_existing` slot.
- Service: `run_find` with `req.mode == "slots"` calls `find_slots(...)` with `project=build_project_context(files, main)` when the request has a project (new keyword `project_files: tuple[dict[str,str], str | None] | None`); the server passes the stored project. Other modes unchanged.
- CLI: `citescout find --mode slots` (Markdown and `--json`); `--bib FILE` supplies the project context in slots mode. Markdown: one block per slot with its status line; statuses rendered as one sentence each (`reuse_existing`: "Already in your bibliography: \cite{key}"; `author_must_supply`: "Only you can supply this: <property>"; `needs_non_paper_source`: "Usually cited as a page: <title> <url>"; `needs_full_text`: "Could not confirm from abstracts: <property>"; `none_needed`: "No citation needed").
- MCP: `find_citations(text, k, mode)` accepts `"slots"`.
- After the schema change: regenerate `extensions/shared/schema.json` (`uv run citescout schema > extensions/shared/schema.json`).

- [ ] **Step 1: Write the failing tests** — adapter mapping of every status; spans offset correctly for the second sentence; `FindRequest(mode="slots")` valid; HTTP find job in slots mode with an uploaded project returns `reuse_existing` with the user's key; CLI `find --mode slots --json` validates as `FindResult`; contract test: CLI = HTTP = MCP for slots mode (same neutralisation as today); schema file test still passes after regeneration; JSON schema requires `status` and keeps the new fields optional.
- [ ] **Step 2: Run** `uv run pytest tests/api -q` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite and ruff — Expected: PASS.
- [ ] **Step 5: Commit** `feat(api): slots mode in the API, CLI and MCP`

---

### Task 7: Extensions show the new outcomes

**Files:**
- Modify: `extensions/shared/src/api.d.ts` (regenerated: `cd extensions && npm run gen`), `extensions/shared/src/messages.ts` (new `slotStatusText`), `extensions/vscode/src/core/render.ts`, `extensions/vscode/src/extension.ts` (settings + request mode), `extensions/vscode/package.json` (setting `citescout.mode`: `pipeline | agent | slots`, default `pipeline`), `extensions/overleaf/src/core/render.ts`, `extensions/overleaf/src/options.ts` + `options.html` (mode select), `extensions/overleaf/src/core/protocol.ts`
- Test: `extensions/shared/test/messages.test.ts`, additions to `extensions/vscode/test/core.test.ts` and `extensions/overleaf/test/core.test.ts`

**Interfaces:**
- Produces: `slotStatusText(slot: Slot): string | null` in shared (the same sentences as the CLI in Task 6; `null` for `found`).
- Both panels: per slot, show the status text when not `found`; `reuse_existing` shows an **Insert \cite{existing key}** button (inserts the existing key, never adds BibTeX); `author_must_supply` and `none_needed` show text only; `page_suggestions` render as a list with title, link (http/https only) and a **Copy BibTeX** button; candidates show a small "identity verified" / "not confirmed from the abstract" tag from `identity` / `property_confirmed`. All text escaped / `textContent` as today.
- The find request sends the configured mode.

- [ ] **Step 1: Write the failing tests** — `slotStatusText` for all seven statuses; VS Code `renderFindHtml` and Overleaf `renderFind` for: a `reuse_existing` slot (button carries the existing key), an `author_must_supply` slot (no buttons), a slot with a page suggestion whose URL is `javascript:…` (no link rendered) and one with https (link rendered), a candidate with `property_confirmed=false` (tag shown); generated-types guard test still passes.
- [ ] **Step 2: Run** `cd extensions && npx vitest run` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npx vitest run`, `npx tsc --noEmit -p shared`, `-p vscode`, `-p overleaf`, `cd vscode && npm run package`, `cd ../overleaf && node build.mjs` — Expected: all pass (build outputs are not committed).
- [ ] **Step 5: Commit** `feat(ext): show slot outcomes, page suggestions and reuse of existing keys`

---

### Task 8: `scan` in slots mode

**Files:**
- Modify: `src/citescout/scan.py`, `src/citescout/api/service.py` (`ScanRequest.mode` gains `"slots"`), `src/citescout/api/schema.py`, `src/citescout/cli.py` (`scan --mode slots`), `extensions/shared/schema.json` (regenerate)
- Test: `tests/test_scan_slots.py`

**Interfaces:**
- Consumes: `analyze_slots(..., fixed=[FixedCite(key, title)])`, `resolve_thing(..., llm=None)`, `find_slots` / `fill_slot`, `build_project_context`.
- Produces: `run_scan(plan, deps, settings, *, max_claims, max_audit, mode: Literal["pipeline","agent","slots"] = "pipeline")`.

Behaviour in slots mode (spec resolution 1):
- Existence and metadata audit: unchanged.
- Support check of an existing cite (replaces `_support` for that mode): one `analyze_slots` call per cited sentence with `fixed` = its cited keys and titles (counts as one audit judgement per sentence against `max_audit`).
  - Designated slot: `support = "no"` with detail `the sentence names <thing>; this entry is "<entry title>"` **only** when both hold: the thing does not occur in the cited record's title/abstract/key, and `resolve_thing(llm=None)` resolves the thing to a group that does not contain the cited record. Otherwise `supports` when the thing occurs in the record's title/abstract, else `skipped`.
  - Open slot: the existing judge with `Claim(text=slot.property)` on the cited record (`supports`/`partial`/`no` as today).
- Sentences without citations: instead of `detect_claims`, `analyze_slots` per sentence chunk; each slot that needs a citation is filled with `fill_slot` (project context = the scanned project) and becomes a `missing_citation` item whose suggestions are the slot's candidates; `reuse_existing` slots become `missing_citation` with the existing key as the suggestion (`bib_keys` filled); `author_must_supply`/`none_needed` slots produce no issue but are counted in `ScanReport` (`author_supply_slots: int = 0`) and in the v1 summary.
- Caps: `max_claims` counts filled slots; `max_audit` counts sentences audited.

- [ ] **Step 1: Write the failing tests** — a cited name whose entry is a different system → `cite_unsupported` with the detail; a cited name absent from the entry's title but with no competing resolution → not flagged; an open slot uses the property judge; an uncited sentence with a named system in the project's `.bib` → `missing_citation` suggesting the existing key; `author_must_supply` produces no issue and increments the counter; pipeline mode output unchanged for the existing fixtures (run one existing scan test in both modes' default); caps respected.
- [ ] **Step 2: Run** `uv run pytest tests/test_scan_slots.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite and ruff — Expected: PASS.
- [ ] **Step 5: Commit** `feat(scan): slots mode (identity check for named cites, slot suggestions)`

---

### Task 9: Citation-context index

**Files:**
- Create: `src/citescout/index/contexts.py`
- Modify: `src/citescout/index/db.py` (table `cite_contexts`), `src/citescout/index/cli.py` (`citescout index contexts`), `src/citescout/index/grobid.py` (full-text call + in-text citation parsing), `src/citescout/pipeline/run.py` (`build_deps` opens the context index when the table has rows)
- Test: `tests/index/test_contexts.py` (+ a small TEI fixture in `tests/fixtures/`)

**Interfaces:**
- Table: `cite_contexts(id INTEGER PRIMARY KEY, citing INTEGER NOT NULL REFERENCES papers(id), anchor_norm TEXT NOT NULL, anchor_raw TEXT NOT NULL, name_like INTEGER NOT NULL, cited_paper INTEGER, cited_openalex TEXT, cited_raw TEXT NOT NULL, cited_url TEXT, is_page INTEGER NOT NULL, citing_year INTEGER)`, index on `anchor_norm`; `papers.ctx_status TEXT` (NULL = not tried, `ok`, `failed`).
- `def parse_citation_contexts(tei_xml: str) -> list[RawContext]` — `RawContext{sentence, anchor_raw (the 1–6 words before the marker, trimmed of list punctuation), name_like (last anchor token is capitalised/CamelCase/has a digit, and is not sentence-initial), ref_title, ref_raw, ref_url, ref_year}`; markers that are not references (intervals, equation numbers, code line numbers: target missing or the "reference" has no title and no URL) are skipped.
- `def anchor_keys(anchor_raw: str) -> list[str]` — normalised keys to index: the last token, and the last 2 and 3 tokens (lowercase, ASCII-folded, punctuation stripped), so `works_cited_for("Open vSwitch")` and `("vSwitch")` both hit.
- `async def build_contexts(db_path: Path, grobid_url: str, *, limit: int | None, concurrency: int = 4, progress=…) -> BuildStats` — for papers with a local PDF and `ctx_status IS NULL`: GROBID `processFulltextDocument` (`segmentSentences=1`, `includeRawCitations=1`), parse, link each cited reference to `papers`/`external_works` by DOI/title key (reuse `index/resolve.py` matching), `is_page` = URL present and no link and no venue, or `scan.is_non_paper`-like; resumable; one transaction per paper.
- `class SqliteContextIndex` implementing `ContextIndex`: `works_cited_for(name, before, exclude)` groups rows by cited work (or by `cited_url`/`cited_raw` for pages), drops rows whose citing paper is excluded or (`before` given) has `citing_year >= before.year`, returns counts sorted descending; `names_for(node)` returns the name-like anchors most used for that work (count ≥ 2).
- CLI: `citescout index contexts [--limit N] [--concurrency 4]`; `citescout index stats` prints the row count.

- [ ] **Step 1: Write the failing tests** — TEI fixture with: a list of named systems each followed by its marker; an interval `[2,3)` and an equation number that must be skipped; a reference that is a web page; a marker at sentence start. Assert the parsed anchors, `name_like`, pages; `anchor_keys`; `works_cited_for` counts and order, the `before` and `exclude` filters (Review Focus 5: contexts from an excluded citing paper are not counted), `names_for`; `build_contexts` against a fake GROBID (respx) is resumable and marks failures.
- [ ] **Step 2: Run** `uv run pytest tests/index/test_contexts.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite and ruff — Expected: PASS.
- [ ] **Step 5: Commit** `feat(index): citation-context index (how other papers cite a name)`

---

### Task 10: Per-spot evaluation

**Files:**
- Create: `src/citescout/evaluation/slots_dataset.py`, `src/citescout/evaluation/slots_eval.py`
- Modify: `src/citescout/evaluation/cli.py` (commands `eval slots-build`, `eval slots-run`, `eval slots-report`)
- Test: `tests/test_slots_eval.py`

**Interfaces:**
- `class Spot(BaseModel)`: `id`, `paper` (stem), `paper_date: date`, `split: Literal["dev","test"]`, `sentence` (all markers of the spot's bracket group removed; other citations left as `[n]`), `previous`, `following`, `gold: list[GoldRef]` (the group's references), `label: SpotLabel | None`.
  - `GoldRef{title, raw_reference, nodes: list[str]}` (`nodes` = index nodes of the work and its same-work versions; empty when outside the index), `is_page: bool`.
  - `SpotLabel{designated: bool, attaches_to, form}`.
- `def build_spots(extraction_dirs: list[Path], db: sqlite3.Connection, papers_meta: dict[str, date], dev_papers: set[str]) -> list[Spot]` — reads the extraction JSONL rows (`sentence`, `marker`, `adjacent_markers`, `prev`, `next`, `ref`, `ref_raw`), groups markers of one bracket group into one spot, resolves gold to index nodes (DOI/title key + same-work), drops rows without a reference.
- `def load_labels(path: Path) -> dict[str, SpotLabel]`; `def sample_spots(spots, per_paper: int, seed: int) -> list[Spot]`.
- `async def run_spot(spot: Spot, deps, settings, *, setting: Literal["cold","warm"], mode: Literal["slots","pipeline","agent"], bib: dict[str, dict] | None) -> SpotOutcome` — cutoff = `spot.paper_date`; excludes the citing paper (node, DOI, title key, arXiv twin) exactly as `evaluation/runner.py` does for `EvalItem`s; in `warm`, `bib` = the citing paper's other references (the gold included only when it is also cited elsewhere in the paper). For `pipeline`/`agent`, the baseline is `find_citations(sentence)` and its top recommendations.
- `def score(outcomes: list[SpotOutcome]) -> SlotsReport` with, separately for designated and open spots and for each mode/setting: designated `thing_at_1`, `document_at_1`, `wrong_thing_rate`, `page_outcome_precision` (status `needs_non_paper_source` when the gold is a page); open `hit_at_k` (any gold of the group in the returned list), `confirmed_share`, `list_size_error`; `reuse_precision` (warm); tokens and seconds per spot; counts of "gold outside index".
- Report: Markdown table per mode × setting; never a pooled number across designated and open.

- [ ] **Step 1: Write the failing tests** — `build_spots` groups `[3, 4, 5]` markers into one spot and removes them from the sentence; gold resolution with an arXiv/conference pair; a page gold; dev/test split by paper; `run_spot` passes the cutoff and exclusions (Review Focus 5: a fake engine that returns the citing paper is reported as a leak and the test asserts the runner raises); warm bibliography excludes the gold unless cited elsewhere; `score` on hand-made outcomes gives the expected numbers and keeps designated and open apart; resumable run file (JSONL) skips finished spots.
- [ ] **Step 2: Run** `uv run pytest tests/test_slots_eval.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite and ruff — Expected: PASS.
- [ ] **Step 5: Commit** `feat(eval): per-spot evaluation for slot matching`

---

### Task 11 (controller, not a build task): real data and the pilot

- [ ] Build the citation-context index on the real database: `citescout index contexts --concurrency 4` (CPU, about 5 hours; back up `papers.sqlite` first).
- [ ] `eval slots-build` over `data/citestudy/out`, `data/citestudy/out2`, `data/citestudy_r3_raw/out`; label a sample (60 spots per paper) with Claude subagents using the Task 1 schema, the cited reference visible; 20 dev / 33 held-out papers (seeded).
- [ ] Tune prompt examples and thresholds on dev only.
- [ ] Pilot: 150 designated + 150 open held-out spots × {slots, pipeline} × {cold, warm} (agent mode on a 60-spot subset); stop if the projected cost exceeds $3 and report.
- [ ] Ablation on the same spots: slots mode with and without the context index.
- [ ] Results document `docs/superpowers/decisions/2026-12-…-slot-matching-results.md` with the per-type tables, failure examples, cost, the rulings made, and a recommendation on the default mode (the user decides).
