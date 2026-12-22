# Agent upgrades, full text, own work, tool pages: measured (2026-12-15)

Budget approved: $2 (DeepSeek). Spent: about $1.95. Model: deepseek-chat for every role;
embeddings Qwen3-Embedding-8B (GPU 1); `use_vectors = true`.

## Development spots (60, paired with `run-dev5`, same options)

| Variant | Named top-1 (29) | Found but wrong | Open top-5 (14) | Tokens | Cost |
|---|---|---|---|---|---|
| run-dev5 (before this round) | 21 | 8 | 9 | 628k | $0.25 |
| native tool calls, auto effort, full text on | 19 | 10 | 8 | 731k | $0.29 |
| step-by-step (JSON) agent | 19 | 10 | 8 | 623k | $0.25 |
| full effort (6 turns) | 20 | 9 | 8 | 771k | $0.30 |
| full text off | 20 | 9 | 8 | 728k | $0.29 |

All variants within 1–2 spots of each other: run-to-run noise at this size (7 spots
changed outcome; most changes not shared between variants).

**Choice for the held-out run:** step-by-step protocol (same accuracy, 15% fewer tokens),
automatic effort, full text on. Native tool calls remain available (`[slots] agent_protocol`).

## Held-out spots (168 fresh, paired with `run-fresh-r3`)

| | run-fresh-r3 | This round |
|---|---|---|
| Named: top suggestion correct (69) | 30 (43%) | 32 (46%) |
| Named: marked found but wrong | 28 | 26 |
| Open: authors' reference in top 5 (42) | 8 | 10 |
| Open: in top 10 | 12 | 13 |
| Tokens | 2.00M | 2.05M |
| Agent runs / runs using every step | 68 / 35 | 66 / 12 |
| Spots answered with a page / gold is a page and got a page | 28 / 16 of 55 | 26 / 14 of 55 |
| Cost | — | $0.81 |

Changes: named +4 −2 (gains mostly via the agent), open +3 −1. Direction is positive but
the size is within noise for n = 69 / 42.

## Findings

- **Effort scaling works as intended:** agent runs that exhaust their steps fell from 35
  to 12 at the same token total.
- **Full text never confirmed a candidate** (0 of 523 candidates on held-out spots). Traced
  on two spots: the check runs; the candidates mostly have no text (DOI papers with no
  arXiv copy); where text existed the judge correctly found no support. Coverage, not the
  mechanism, is the limit. Warm-up: 25,535 CCF-A papers with text (913 MB, no PDFs kept).
- **Tool/documentation pages** are not measured here: the tool lookup is off in evaluation
  (not cutoff-aware). Checked by hand on 11 names (see Task 8).
- **Memory across spots** not measured: the run would have exceeded the $2 limit.
- Runs took longer (10,461 s vs 7,018 s summed per spot) at equal tokens; slower API
  responses, not more work.

## Next

1. Full-text coverage for non-arXiv papers (open-access copies, PDFs already held).
2. A larger held-out set before any default is tuned further; the current one cannot
   separate changes of this size.
