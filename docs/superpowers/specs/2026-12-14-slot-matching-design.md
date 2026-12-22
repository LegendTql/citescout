# Slot matching: the engine redesign from the v2 citation rules

Date: 2026-12-14 · Status: approach approved in conversation ("redesign from v2 rules"); this document awaits approval
Branch: `data-index` (kept as-is; no merge/push without the user's OK)
Evidence: `docs/research/2026-12-14-citation-logic-study.md` (30-paper study, and the blind replication on 23 more papers with rules V1–V8)

## Intent

The engine currently treats one sentence as one claim and asks, for every candidate, "does this abstract support the sentence?". Two studies of 53 award-winning systems papers (about 4,100 labelled citations) show that this is the wrong unit and the wrong question. What decides the right reference is:

1. whether the draft already has it;
2. whether the sentence **designates a specific work or thing** or is **open** (a class or general claim);
3. for designated spots: which *thing*, and then which *document* of that thing;
4. for open spots: a property the sentence states and a small, expected set;
5. verification at the depth the sentence needs, with honest "cannot verify" and "only you can supply this" outcomes.

This redesign builds those five steps into the engine as separate, testable components. It keeps the existing guarantee: every returned reference is a real record, with a verbatim quote where a quote is claimed.

## Goals

- Per-spot ("slot") results for `find` and `scan`, in the v1 result format the three front-ends already use.
- A **context-first** step: the draft's `.bib`, the authors' own papers, and the tools/datasets the draft names.
- A **designated path**: resolve the thing by name/alias/description → choose the document → verify.
- An **open path**: today's retrieval, plus the sentence's membership property checked per candidate, plus list sizing by sentence form.
- Explicit outcomes: `found`, `reuse_existing`, `author_must_supply`, `needs_full_text`, `needs_non_paper_source`, `none_found`.
- A **citation-context index** ("how do other papers cite X?") built from our own PDFs. It is the main alias source and the non-paper channel.
- **Per-spot evaluation** on a held-out set built from the studies' citations. It reports designated and open spots separately, with the current engine as the baseline.

## Non-goals (later plans)

- Full-text evidence retrieval for numbers/claims beyond what the context index and abstracts give. Spots that need it return `needs_full_text`.
- Re-calibrating the open-path judge on the user's labels (roadmap A2: calibrated judge), and a stronger reranker.
- Agent routing for hard spots. The components are written as plain async functions so they can become agent tools later.
- Any change to the extensions beyond showing the new outcomes.

## Anti-goals

- Returning a plausible paper where the honest answer is "only you can supply this", "cite the project page" or "cannot verify from the abstract".
- Any reference whose metadata comes from an LLM. LLM proposals are only search keys and must match a real record, as today.
- A pooled "accuracy" number that mixes designated and open spots.
- Regressing today's results for open/topic sentences. The old path stays selectable, and the comparison is measured.

## Approaches considered

| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | Prompt-only: keep one claim per sentence, put the v2 rules in the judge prompt | Cheapest; keeps the wrong unit; no context-first, no document choice, nothing testable per rule | Rejected |
| B | **Slot pipeline**: slot analysis → context-first → designated path / open path → verification → per-slot outcomes | About a week; every rule is a component with its own tests and metrics; fits the existing per-slot format | **Chosen** |
| C | Agent decides everything with new tools | Flexible but costlier per sentence, harder to verify and measure | Later, on top of B's components, for hard spots only |

## Design

### 0. Data flow

```
sentence (+ previous/next sentence, + project context)
   │
   ▼
[1] slot analysis (1 LLM call)  ──►  slots: anchor, designated?, thing, role, property, form
   │
   ▼  per slot
[2] context-first resolver  ──►  reuse_existing(key) | author_must_supply | continue
   │
   ├─ designated ─► [3] thing resolver ─► [4] document choice ─► [6] verify ─► found / needs_non_paper_source / none_found
   │
   └─ open ───────► [5] open retrieval (today's pipeline) + property check + sizing ─► [6] verify ─► found / needs_full_text / none_found
```

`mode="slots"` becomes the default for `find` and `scan`. `mode="pipeline"` (today's fixed pipeline) and `mode="agent"` stay available unchanged, for comparison.

### 1. Slot analysis (`pipeline/slots.py`)

One call to the fast LLM per sentence returns a list of slots, with the neighbouring sentences as context. In `scan`, the positions of existing `\cite` commands are given as fixed slots to describe. In `find` and for uncited sentences, the LLM proposes slots.

Each slot has:

- `anchor_text`: copied verbatim from the sentence. Code checks that it occurs; if not, the slot falls back to the whole sentence.
- `attaches_to`: `name | term | authors | described_work | class | claim | fact`.
- `designated`: true for `name`, `term`, `authors` and `described_work`, and for any slot whose role is `use`, `baseline` or `compare`. Otherwise false. This is the V2 decision. It is computed in code from `attaches_to` and `role`, not taken from the LLM.
- `thing`: the name, term, author surnames or one-line description to resolve (designated slots only).
- `role`: `use | baseline | compare | credit | example | support | background`.
- `property`: what the cited work must state or be, in one sentence, written from the **whole sentence** (V4). For example: "a key-value cache widely used in web services"; "reports the number of servers Netflix used for caching in 2021".
- `form`: `single | examples | exhaustive | support`. It drives how many references are returned (V6). Defaults:
  - `single` → 1;
  - `examples` → 2–5;
  - `exhaustive` → up to 10;
  - `support` → 1–3.
- `needs_citation`: false for common knowledge or the authors' own contribution. Such slots are returned with status `none_needed` and no search.

The prompt contains worked examples drawn from the studies, with the frozen study rows as the source. A validation layer rejects malformed output and falls back to one whole-sentence open slot, which is today's behaviour.

### 2. Context-first resolver (`pipeline/context.py`)

Input: the slot, and a `ProjectContext` built once per request:

- the draft's bibliography entries (from the project's `.bib`/`.bbl`, already parsed by `scan`; for `find` via the API's project upload or `--bib`);
- the draft's cite-key usage (which keys are cited where);
- `own_authors` (optional setting `[project] authors = [...]`, or the `\author{}` names when a project is given).

Steps:

1. **Name/term/author match against the bibliography.** A slot whose `thing` matches a bib entry returns `reuse_existing` with that key. A match is one of:
   - a title containing the name;
   - a key containing it;
   - author surnames for an `authors` slot;
   - a "how the draft itself cites it" match: the same name followed by `\cite{key}` elsewhere in the project.

   The candidate is the bib entry, verified as today. No search.
2. **Own-work and "what we did" slots.** For role `use` / `baseline` / `compare` where the `thing` is unnamed ("our earlier system", "the simulator we used"), or `described_work` phrased as the authors' own, the outcome is `author_must_supply`. The slot's `property` is echoed so the UI can ask "which tool / which of your papers?". The engine never searches for these.
3. Otherwise continue. For open slots, bibliography entries that satisfy the property are passed forward as *preferred candidates*: the draft's own baselines and already-cited works rank first.

### 3. Thing resolver (`pipeline/things.py`) — designated slots

Goal: identify the thing as a set of records about the same thing: paper, later versions, project page.

Sources, tried in order and merged with agreement counting:

1. **Citation-context index** (§7): works that other papers cite right after this name/term. This is the strongest signal, and it includes non-paper targets.
2. **Index lookup**: the name as a phrase in titles, then in abstracts ("we present X", "X is a"), through the existing FTS index and the 8.35M-title table. For `authors` slots: surname + year/topic match.
3. **Verified LLM proposal**: the existing `suggest` mechanism asked "which work introduced or defines <thing>?". Proposals count only if they match a real record.
4. `described_work` slots (no name): the open retrieval of §5, restricted to the top results, with the description as the property and `form=single`.

Records are grouped into one *thing* by the existing same-work logic (arXiv/conference/journal versions) plus a shared project name. The resolver returns the group with the best agreement. If two different groups tie (an ambiguous name such as "CFS"), it returns both as candidates with a note, and never silently picks one.

### 4. Document choice (`pipeline/things.py`) — which document of the thing

Within the resolved group, pick the document that fits what the sentence says (V3):

- role `use` / `baseline`, or a `property` about the artefact as used → the artefact's own preferred citation. That is the entry most often cited for the name in the context index. If the context index shows it is usually cited as a page (repository, documentation, specification, dataset page), the outcome is `needs_non_paper_source` with that URL/title as the suggestion and the paper, if one exists, as a secondary candidate.
- a `property` about a later feature or result → the version whose abstract matches the property (journal/extended version, follow-up).
- otherwise (credit, example, background) → the earliest peer-reviewed version.

"Prefer the introducing paper" is therefore the fallback, not the rule.

### 5. Open path (`pipeline/open_slots.py`) — class and claim slots

- **Retrieval:** today's local pipeline (hybrid search, graph expansion, verified suggestions, rerank). The query is built from the slot's `property` and anchor, not the bare sentence. The preferred candidates from §2 are added.
- **Property check:** the judge's question becomes the slot's `property` ("does this work <property>?"), per candidate, with a verbatim quote as today.
  - The abstract confirms it → `strong`.
  - Topical but not confirmed → `weak`, with `evidence.where = "none"` and the note "property not confirmed from the abstract".
  - For `fact` slots, an unconfirmed candidate is never `strong`.
  - If no candidate confirms a `fact` or specific `claim` → status `needs_full_text`. The weak candidates are still listed, clearly labelled.
- **Sizing:** return `need_min..need_max` from `form` (§1). For `examples` and `exhaustive`, order by:
  1. confirmed property;
  2. expected members: in-field citations and co-citation with other accepted members (the existing closure);
  3. the draft's own bibliography;
  4. recency when the sentence says "recent".

### 6. Verification and outcomes

Unchanged core: existence gate, evidence check and BibTeX from the record. Additions:

- Designated slots verify **identity**: the name/term or author surnames appear in the record's title, abstract or reference entry, or the record came from the context index for that name. They also verify the property when one is stated. An identity-verified but property-unverified candidate is still returned as `strong` identity, with the note "what the sentence says about it was not checked (abstract only)".
- Slot statuses added to the v1 format: `reuse_existing`, `author_must_supply`, `none_needed`. Existing: `found`, `none_found`, `needs_full_text`, `needs_non_paper_source`.
- Slot fields added (all optional for clients): `designated`, `attaches_to`, `role`, `thing`, `property`, `form`, `notes`.
- Candidate fields added: `identity` (`verified | unverified`) and `source_kind` (`paper | page`).
- `schema_version` stays `"1"`: the additions are backward compatible. The CLI, MCP and both extensions show the new statuses as one-line messages; no new UI flows.

### 7. Citation-context index (`index/contexts.py`, table `cite_contexts`)

An offline build over the PDFs we already have: about 4,800 USENIX papers now, and any PDFs added later.

- GROBID full text gives, for every in-text citation:
  - the citing paper;
  - the sentence;
  - the 1–6 words before the marker;
  - whether it is a name-like token;
  - the cited reference (linked to the index, or the raw reference string and URL when it is not a paper).
- Stored as `cite_contexts(citing, anchor_norm, anchor_raw, cited_paper, cited_openalex, cited_raw, is_page, year)`, with an index on `anchor_norm`.
- Queries:
  - `works_cited_for(name) → [(work or page, count, share)]`;
  - `names_for(work) → aliases`.

  The second lets the thing resolver match a name that is absent from the title.
- Build: CPU only, resumable. About 15 s per PDF: roughly 5 hours at 4 workers on this machine. The existing local GROBID container is used.
- Evaluation safety: in evaluation, contexts from the paper under test are excluded, and so are papers published after the cutoff.

### 8. Evaluation (`evaluation/slots_eval.py`)

- **Dataset:** citation spots from the two studies' extraction (53 papers, 5,430 extracted citations), re-labelled once with a uniform schema by a cheap model + spot checks:
  - designated/open;
  - gold reference(s) = the authors' citation(s) at that spot;
  - same-thing alternatives where known.

  Split by paper:
  - 20 papers for development (prompt examples may come only from these);
  - 33 held out.

  The SOSP'26 / OSDI'26 curated sets remain a second, fully unseen test.
- **Task:** the citation marker(s) of one spot are removed. The engine gets the sentence, its neighbours, the citing paper's date as cutoff, and the paper itself excluded. Two settings:
  - **cold** — no bibliography;
  - **warm** — the paper's other references given as the draft's `.bib`, with the target included when it is cited elsewhere in the paper.
- **Metrics, reported separately:**
  - **Designated spots:** thing@1 (any document of the right thing), document@1 (the authors' exact document), and wrong-thing rate.
  - **Open spots:** hit@k against the authors' group at that spot; the share of returned candidates whose property is confirmed; list-size error.
  - **Outcomes:** precision of `reuse_existing` (warm), `author_must_supply` and `needs_non_paper_source` against the spot labels.
  - **Cost:** tokens and seconds per sentence.
- **Baselines:** today's `pipeline` and `agent` modes on the same spots.
- **Budget:** pilot on 150 held-out spots (under $2), then the full held-out set after the user's OK.

## Constraints

- Cheap models only (DeepSeek chat for the LLM calls). Per sentence:
  - one slot-analysis call;
  - designated slots: at most one proposal call and one verification call;
  - open slots: no more LLM calls than today.
- No GPU required. Vector search stays optional, as today.
- Every candidate passes the existing existence gate; pages are returned only with a URL taken from a real reference entry in the context index.
- No engine behaviour change in `mode="pipeline"` / `mode="agent"`.
- Keys never logged; no new external services.

## Left to the builder

- Prompt wording.
- Thresholds for name matching and agreement.
- Module-internal structure and the exact table layout beyond the listed columns.
- Wording of the outcome messages.

## Calls I made (for the user to check)

- `designated` is computed from `attaches_to` and `role` in code, not trusted from the LLM.
- Ambiguous names return both candidates with a note, instead of the more-cited one.
- `author_must_supply` never searches, even though a search might find the authors' own paper. `own_authors`, when configured, lets own papers be found through the normal paths.
- The context index is built from USENIX PDFs first (systems-heavy, already on disk). Other venues are covered by the title/abstract lookup and verified LLM proposals until more PDFs are added.
- Full-text verification of numbers is left to a later plan. Until then such spots say `needs_full_text`.
- `mode="slots"` becomes the default only if the pilot shows it is at least as good as today's pipeline on open spots and better on designated spots. Otherwise it ships opt-in.

## Builder-check resolutions (my calls; they amend the sections above)

1. **`scan` and existing citations.**
   - The existing audit is unchanged: existence, metadata, and the six issue kinds with their meanings.
   - Slots mode replaces only the *support* check of an existing cite:
     - **Designated slot → identity check:** does the cited entry match the thing the sentence names? A mismatch is reported as `cite_unsupported` with the detail "the sentence names X; this entry is Y".
     - **Open slot → property check** instead of the whole-sentence judge.
   - `author_must_supply` and `reuse_existing` never apply to spots that already have a cite.
   - Sentences and slots without a cite go through the full slot path and produce `missing_citation` issues as today.
   - No new issue kinds.
2. **Evaluation gold.** A build step (`evaluation/slots_dataset.py`) reads the three extraction folders (`data/citestudy/out`, `out2`, `data/citestudy_r3_raw/out`).
   - **Gold records:** the gold reference of each spot is resolved to index records by DOI/title key. The same-thing group comes from the existing same-work logic.
   - **Gold outside the index:** these spots are kept only for the outcome metrics. If the raw reference looks like a page, the expected outcome is `needs_non_paper_source`. Otherwise the spot is counted as "gold outside index" and excluded from thing@1.
   - **Labels:** the designated/open label and `form` are assigned once by a **stronger model than the engine's** (Claude subagents, uniform schema, with the cited reference visible to the labeller). A sample of up to 60 spots per paper is labelled.
   - **Split:** by paper, 20 development and 33 held-out papers.
   - **Known limit:** rules V1–V8 were derived from all 53 papers, so the held-out split guards only the prompt examples and thresholds. The SOSP'26 / OSDI'26 curated sets are the fully unseen test.
   - **Context index in evaluation:** contexts whose citing paper is the paper under test, or is dated after the cutoff, are filtered at query time, so the build order does not matter.
3. **Context index is not a prerequisite.**
   - The thing resolver takes a `ContextIndex` interface that may be empty. The designated path is built and tested first with sources 2 and 3 (title/abstract lookup and verified proposals). The index is added as a later task and measured as an ablation.
   - In-text citation parsing is new code. The study's extraction script is the starting point: full-text TEI → sentence, marker, words before the marker, cited entry.
   - `is_page` is a heuristic on the raw reference: a URL present with no venue/DOI and no index match, plus the existing `scan.is_non_paper` rule.
4. **Pages are not `Candidate`s.**
   - `Slot` gains `page_suggestions: [{title, url, raw_reference, times_cited_for_this_name}]`, taken from real reference entries in the context index. Each has a code-built `@misc` BibTeX (title, `howpublished = \url{…}`, and a note to check the access date).
   - `Evidence` is not widened. Open-path candidates gain `property_confirmed: bool`.
   - The `Slot.status` literal gains three values. The generated TypeScript types are regenerated and both extensions are updated in this plan to show them. `schema_version` stays "1": the extensions are unreleased and updated together.
5. **Default mode.** This plan ends with a results report and a recommendation. Switching the default to `slots` is the user's decision after reading it. The pilot uses 150 designated and 150 open held-out spots.
6. **`authors` slots.** The topic comes from the slot's `property`. A bare "Smith et al." with no usable property returns up to three candidates with an ambiguity note, never `author_must_supply`.
7. **`own_authors`.** It is used only when configured or parsed from `\author{}`. Without it, `author_must_supply` is triggered only by:
   - first-person wording ("our previous work", "we previously", "in prior work, we…");
   - a `use` / `baseline` role with no name in the sentence.
