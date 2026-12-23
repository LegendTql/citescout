# CiteScout documentation: what is current and what is history

Three kinds of documents live here, and they are not equally binding.

1. **Current guides** describe how CiteScout behaves now. When code and a guide
   disagree, one of them has a bug: fix it.
2. **Design records** say why something was built the way it was. Each carries a
   status. A design marked *built* was implemented, but the code has moved on since:
   for today's behaviour read the guides and the code, not the design.
3. **History** (plans, measurements, rulings of one day, research notes) is kept as
   written. It is never updated, and nothing in it is a rule for today.

The rules that matter most are checked by tests, so they cannot drift quietly; the
last section lists them. A test (`tests/test_docs.py`) also checks that every dated
document under `docs/` appears in this index.

## 1. Current guides

| Document | What it covers |
|---|---|
| [`../README.md`](../README.md) | Install, configuration, first steps |
| [`cli.md`](cli.md) | Every command, with `citescout cite` (one-click citing) in detail: what is written, kept work, limits, outages, web pages, safety |
| [`interfaces.md`](interfaces.md) | The local server, the MCP server, the VS Code and Overleaf extensions: install and use |
| [`eval/README.md`](eval/README.md) | How to measure: datasets, runs, metrics |
| [`eval/whole-paper.md`](eval/whole-paper.md) | Results of the whole-paper test, one row per run (procedure: `.claude/skills/whole-paper-test/SKILL.md`) |
| [`bench/README.md`](bench/README.md) | The topic-claim benchmark cases |
| [`../env/config.example.toml`](../env/config.example.toml) | Every setting, with its default and what it does |
| [`eval/2026-12-20-whole-paper-run-issues.md`](eval/2026-12-20-whole-paper-run-issues.md) | The running list of known problems: fixed, open, and what is not measured yet |
| [`eval/2026-12-21-tensordex-written-files-review.md`](eval/2026-12-21-tensordex-written-files-review.md) | The first whole-paper result read line by line against the authors' files and PDF: what is sound, and nine problems (K1 to K9) the score does not show |
| [`eval/2026-12-21-tensordex-independent-review.md`](eval/2026-12-21-tensordex-independent-review.md) | Six independent reviewers on the same result: citation choice (two reviewers, 170 of 188 verdicts the same), placement, bibliography, and two blind readers against award papers; ranked shortcomings and proposals P1 to P10 |
| [`eval/2026-12-22-improvement-loop.md`](eval/2026-12-22-improvement-loop.md) | The improvement loop: goal, measures, targets, budget, the fixed round, and the ledger of every change tried |
| [`design/citescout-architecture.png`](design/citescout-architecture.png) | Overall picture (source: `design/citescout-architecture.dot`). Its interface, data and evaluation boxes are current; its engine box shows the first engine. The engine used by default today is the slot engine (design record below) |

## 2. Design records

| Date | Document | Status |
|---|---|---|
| 2026-12-11 | [`superpowers/specs/2026-12-11-citation-agent-design.md`](superpowers/specs/2026-12-11-citation-agent-design.md) | Built. The first engine (web search, judge, rank); still selectable as mode `web`; no longer the default |
| 2026-12-11 | [`superpowers/specs/2026-12-11-local-index-agentic-retrieval-design.md`](superpowers/specs/2026-12-11-local-index-agentic-retrieval-design.md) | Built. The local paper index and the modes `pipeline` and `agent`; the index is current, the two modes are comparison baselines |
| 2026-12-12 | [`superpowers/specs/2026-12-12-topic-claim-tuning-design.md`](superpowers/specs/2026-12-12-topic-claim-tuning-design.md) | Built |
| 2026-12-13 | [`superpowers/specs/2026-12-13-phase4-suggest-scan-mcp-design.md`](superpowers/specs/2026-12-13-phase4-suggest-scan-mcp-design.md) | Built (`scan`, the MCP server, verified suggestions) |
| 2026-12-14 | [`superpowers/specs/2026-12-14-data-coverage-tiers-design.md`](superpowers/specs/2026-12-14-data-coverage-tiers-design.md) | Built (workshop and preprint tiers) |
| 2026-12-14 | [`superpowers/specs/2026-12-14-interfaces-design.md`](superpowers/specs/2026-12-14-interfaces-design.md) | Built (shared format, local API, VS Code, Overleaf) |
| 2026-12-14 | [`superpowers/specs/2026-12-14-slot-matching-design.md`](superpowers/specs/2026-12-14-slot-matching-design.md) | Built. **The default engine** (mode `slots`): one citation spot at a time |
| 2026-12-14 | [`superpowers/specs/2026-12-14-routing-escalation-design.md`](superpowers/specs/2026-12-14-routing-escalation-design.md) | Built (which spots go to the search agent) |
| 2026-12-20 | [`superpowers/specs/2026-12-20-one-click-cite-design.md`](superpowers/specs/2026-12-20-one-click-cite-design.md) | Built (`citescout cite`). Changed since: kept work survives a complete run, the spend stop and the journal moved to `citescout/runs.py` |
| 2026-12-20 | [`superpowers/specs/2026-12-20-paper-memory-design.md`](superpowers/specs/2026-12-20-paper-memory-design.md) | Built. Changed since: the prefix is frozen per session and bibliography changes follow as a delta |
| 2026-12-20 | [`superpowers/specs/2026-12-20-paper-session-design.md`](superpowers/specs/2026-12-20-paper-session-design.md) | Built. Changed since: saves merge under a lock, old files are upgraded, unreadable ones set aside |
| 2026-12-22 | [`superpowers/specs/2026-12-22-citation-purpose-design.md`](superpowers/specs/2026-12-22-citation-purpose-design.md) | Approved. What a citation is for: no citation for the paper's own content; a work cited again only where the sentence takes something from it. Sentence analysis and writing built; the judge's part not yet |

## 3. History

Kept as written; not rules for today.

**Rulings and measurements of a day** (`superpowers/decisions/`)

| Date | Document |
|---|---|
| 2026-12-11 | [`2026-12-11-week1-rulings.md`](superpowers/decisions/2026-12-11-week1-rulings.md) |
| 2026-12-11 | [`2026-12-11-phase1-rulings.md`](superpowers/decisions/2026-12-11-phase1-rulings.md) |
| 2026-12-11 | [`2026-12-11-phase2-rulings.md`](superpowers/decisions/2026-12-11-phase2-rulings.md) |
| 2026-12-12 | [`2026-12-12-phase3-evaluation-rulings.md`](superpowers/decisions/2026-12-12-phase3-evaluation-rulings.md) |
| 2026-12-12 | [`2026-12-12-replan.md`](superpowers/decisions/2026-12-12-replan.md) |
| 2026-12-12 | [`2026-12-12-tuning-results.md`](superpowers/decisions/2026-12-12-tuning-results.md) |
| 2026-12-13 | [`2026-12-13-phase4-rulings.md`](superpowers/decisions/2026-12-13-phase4-rulings.md) |
| 2026-12-13 | [`2026-12-13-suggest-results.md`](superpowers/decisions/2026-12-13-suggest-results.md) |
| 2026-12-14 | [`2026-12-14-human-labels-sosp26.md`](superpowers/decisions/2026-12-14-human-labels-sosp26.md) |
| 2026-12-14 | [`2026-12-14-interfaces-rulings.md`](superpowers/decisions/2026-12-14-interfaces-rulings.md) |
| 2026-12-14 | [`2026-12-14-phase4b-results.md`](superpowers/decisions/2026-12-14-phase4b-results.md) |
| 2026-12-14 | [`2026-12-14-phase4b-rulings.md`](superpowers/decisions/2026-12-14-phase4b-rulings.md) |
| 2026-12-14 | [`2026-12-14-revised-roadmap.md`](superpowers/decisions/2026-12-14-revised-roadmap.md) |
| 2026-12-14 | [`2026-12-14-slot-matching-results.md`](superpowers/decisions/2026-12-14-slot-matching-results.md) |
| 2026-12-15 | [`2026-12-15-agent-upgrades-results.md`](superpowers/decisions/2026-12-15-agent-upgrades-results.md) |
| 2026-12-15 | [`2026-12-15-precision-pages-contexts-results.md`](superpowers/decisions/2026-12-15-precision-pages-contexts-results.md) |
| 2026-12-15 | [`2026-12-15-routing-results.md`](superpowers/decisions/2026-12-15-routing-results.md) |
| 2026-12-16 | [`2026-12-16-sosp26-slots-results.md`](superpowers/decisions/2026-12-16-sosp26-slots-results.md) |
| 2026-12-19 | [`2026-12-19-recall-diagnosis.md`](superpowers/decisions/2026-12-19-recall-diagnosis.md) |

**Implementation plans** (`superpowers/plans/`): the task lists each design was built
from. All were carried out.

| Date | Document |
|---|---|
| 2026-12-11 | [`2026-12-11-week1-engine-core.md`](superpowers/plans/2026-12-11-week1-engine-core.md) |
| 2026-12-11 | [`2026-12-11-phase1-local-index.md`](superpowers/plans/2026-12-11-phase1-local-index.md) |
| 2026-12-11 | [`2026-12-11-phase2-workflow-b.md`](superpowers/plans/2026-12-11-phase2-workflow-b.md) |
| 2026-12-12 | [`2026-12-12-phase3-evaluation.md`](superpowers/plans/2026-12-12-phase3-evaluation.md) |
| 2026-12-12 | [`2026-12-12-topic-claim-tuning.md`](superpowers/plans/2026-12-12-topic-claim-tuning.md) |
| 2026-12-13 | [`2026-12-13-phase4-suggest-scan-mcp.md`](superpowers/plans/2026-12-13-phase4-suggest-scan-mcp.md) |
| 2026-12-14 | [`2026-12-14-data-coverage-tiers.md`](superpowers/plans/2026-12-14-data-coverage-tiers.md) |
| 2026-12-14 | [`2026-12-14-interfaces.md`](superpowers/plans/2026-12-14-interfaces.md) |
| 2026-12-14 | [`2026-12-14-phase4b-suggest-fix-scan-quality.md`](superpowers/plans/2026-12-14-phase4b-suggest-fix-scan-quality.md) |
| 2026-12-14 | [`2026-12-14-routing-escalation.md`](superpowers/plans/2026-12-14-routing-escalation.md) |
| 2026-12-14 | [`2026-12-14-slot-matching.md`](superpowers/plans/2026-12-14-slot-matching.md) |
| 2026-12-15 | [`2026-12-15-agent-upgrades-fulltext-ownwork.md`](superpowers/plans/2026-12-15-agent-upgrades-fulltext-ownwork.md) |
| 2026-12-15 | [`2026-12-15-precision-pages-contexts.md`](superpowers/plans/2026-12-15-precision-pages-contexts.md) |
| 2026-12-19 | [`2026-12-19-recall-improvements.md`](superpowers/plans/2026-12-19-recall-improvements.md) |
| 2026-12-20 | [`2026-12-20-one-click-cite.md`](superpowers/plans/2026-12-20-one-click-cite.md) |
| 2026-12-20 | [`2026-12-20-paper-session.md`](superpowers/plans/2026-12-20-paper-session.md) |

**Research notes** (`research/`): what was read before designing.

| Date | Document |
|---|---|
| 2026-12-11 | [`2026-12-11-paperqa-notes.md`](research/2026-12-11-paperqa-notes.md) |
| 2026-12-14 | [`2026-12-14-agent-practices-review.md`](research/2026-12-14-agent-practices-review.md) |
| 2026-12-14 | [`2026-12-14-citation-logic-study.md`](research/2026-12-14-citation-logic-study.md) (the citation rules the slot engine follows; raw material in `research/citestudy/`) |
| 2026-12-14 | [`2026-12-14-competitive-landscape.md`](research/2026-12-14-competitive-landscape.md) |
| 2026-12-23 | [`2026-12-23-citation-placement-study.md`](research/2026-12-23-citation-placement-study.md) (which sentences carry citations, per section, and how many works; 82 papers, 3,132 labelled sentences; raw material in `research/citestudy_v3/`) |
| 2026-12-23 | [`2026-12-23-citation-study-wave2.md`](research/2026-12-23-citation-study-wave2.md) (second wave: design, evaluation and related work, and which works authors choose; 50 new papers, 3,208 labels; raw material in `research/citestudy_v4/`) |
| 2026-12-23 | [`2026-12-23-citation-study-wave3.md`](research/2026-12-23-citation-study-wave3.md) (third wave: which named techniques, terms and lists authors cite, and with what kind of work; 25 papers, 1,247 labels; raw material in `research/citestudy_v5/`) |

## 4. Rules that tests hold in place

| Rule | Test |
|---|---|
| No citation is written into the abstract, the conclusion, the acknowledgments, a caption, a table, a drawing or pseudo-code; footnotes are cited | `tests/test_scan.py`, `tests/test_latex_dead.py`, `tests/test_scan_abstract.py` |
| One-click citing writes only papers the judge rated "supports", at most what the spot asks for (ceiling 7 per spot, 15 per sentence); a claim only when the judge's quote states it; an unconfirmed web page is never written | `tests/test_auto.py`, `tests/test_apply.py` |
| The paper's own content gets no citation (the analysis prompt says so); a work already cited is cited again only where the sentence takes something from it | `tests/test_slots.py`, `tests/test_apply.py` |
| Writing is all or nothing, with a backup, and can be undone | `tests/test_apply.py` |
| A reference is shown only after it was found in an outside record; the model never writes bibliographic fields | `tests/test_evidence_invariant.py`, `tests/test_gate.py` |
| Each slot has a reason, which fixes where its citation goes, the kind of work and how many (`REASON_SHAPE`); the judge's question follows the reason | `tests/test_slots.py`, `tests/test_open_slots.py`, `tests/test_local_pipeline.py` |
| A body of earlier work alternates high-impact and recent work; a category keeps its classics and one recent work; a category's member names the category | `tests/test_auto.py` |
| A "prior works" phrase cites the named works it stands for first; a work may follow itself (no spacing window); two versions of one work share one key | `tests/test_apply.py` |
| The score counts "author" only at the authors' bracket | `tests/test_cite_score.py` |
| No prompt quotes a paper the whole-paper test runs on (five words in a row) | `tests/test_prompts_quote_no_test_paper.py` (skipped without the test papers) |
| What the search agent is told about its tools does not change by accident | `tests/agent/test_tool_table.py` (against a saved snapshot) |
| A result made while our own search, a model call or a tool was failing is never kept as an answer | `tests/test_scan_slots.py`, `tests/agent/test_tools.py`, `tests/test_slot_memory.py` |
| Two processes on one paper never overwrite each other's decisions or kept work; a file that cannot be read is never replaced | `tests/test_session.py`, `tests/test_scan_slots.py` |
| Every front-end gets kept work and the spend stop from `citescout/runs.py`; evaluation uses neither | `tests/api/test_slots_api.py::test_run_behaviour_lives_in_the_shared_layer` |
| Tests cannot reach the network | `tests/conftest.py` (`_offline`), `tests/test_offline_guard.py` |
| `citescout config check` shows which keys are set, never their values; the documents that bind contributors (this index, `CLAUDE.md`) hold no address, path, email or key | `tests/test_config_cli.py`, `tests/test_docs.py` |
