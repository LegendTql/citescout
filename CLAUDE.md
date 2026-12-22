# CiteScout: notes for an agent working in this repository

CiteScout finds and verifies references for LaTeX papers and can write them in
(`citescout cite`). Start with [`docs/README.md`](docs/README.md): it says which
documents describe today's behaviour and which are history.

## Commands

```bash
uv run pytest -q            # the whole suite; it cannot reach the network (by design)
uv run ruff format src tests && uv run ruff check src tests
uv run citescout --help     # every command is described in docs/cli.md
```

After changing `src/citescout/api/schema.py`, regenerate `extensions/shared/schema.json`
and run `npm run gen` and `npm test` in `extensions/`.

## Rules set by the project owner

These were decided by the owner. Do not change them without asking.

**Secrets**
- API keys live in `env/config.toml` (git-ignored). Never print a key, pass one as a
  command argument, or commit that file. Never print the local server's token.
- Do not send the owner's name, email or other personal details to outside services.

**Money and outside effects**
- Ask before spending on a paid model API beyond what was approved, and say the
  estimate first.
- Do not merge or push without asking.
- Respect `robots.txt` when fetching pages.

**Embedding and reranking: no GPU** (the owner's choice since 2026-12-22: the API
costs very little)
- Search queries are embedded by the provider API set in `env/config.toml`
  (SiliconFlow's Qwen3-Embedding-8B, the model that built the index); the reranker
  runs on the CPU (the API does not offer its model). Do not start the GPU server.
- Should the GPU ever be used again: only the GPU assigned to this project, checked
  idle first (if someone else is using it, do not start: wait), and within the
  storage allowance on that machine.

**What CiteScout writes into a paper**
- A citation tells the reader that what the sentence says comes from the cited work
  (credit, evidence, or where to read more). So never a citation for the paper's own
  content: its results and measurements (also those of another system), design,
  insights, claims to be first, verdicts on prior work, roadmaps, or the introduction
  of a list whose items come next. A work is cited again only where the sentence takes
  something from it; a mere mention is cited only where the reader meets the name (its
  first mention in the paper and in each further section, and every "Name:" label)
  (design: `docs/superpowers/specs/2026-12-22-citation-purpose-design.md`).
- The sentence analysis asks what in a sentence comes from outside the paper, and gives
  each such thing one reason, which fixes the place, the kind of work and the count:
  a name, authors, a described study or a named technique: 1 (the work that introduced
  it); a category: 2-5 representative works; a claim: 1-3 works that state it; a fact:
  1 only when a paper's quote states that very number, else listed for the author; a
  "prior works" phrase: the named works it stands for, then
  related works found by search, recent and high-impact ones alternating, up to 5
  written and the rest in the report.
- Never a citation in the abstract, the conclusion or the acknowledgments, nor in
  figure and table captions, table cells, drawings, pseudo-code or boxed takeaways.
  Footnotes are cited.
- One-click citing writes only papers the judge rated "supports": at most what the
  spot itself asks for (3 for a claim, 5 for examples), never more than 7 per spot or
  15 citations in one sentence. A claim is written only when the judge's quote says
  what it claims. Uncertain results are never written; they are listed in the report,
  and so are numbers and reported facts whose source only the author can give.
- A named system, tool or term is written only when the judge chose its paper as the
  reference for it (`origin_check`); the name standing in a title is not enough.
- A `.bib` entry lists every author of its paper: no "et al." shortening.
- Every written file is backed up and the run can be undone; the report names every
  inserted reference with its sentence and the reason.
- `citescout cite` takes explicit `.tex` file paths. Every command is documented in
  `docs/cli.md`.

**Defaults the owner chose**
- General web search is on when its key is set.
- The search agent's forced last step is on.
- Only the 5 newest of the authors' own papers are listed in prompts.

**Testing on a real paper**
- Keep the start short. Once the owner has approved a run: delete and rebuild the
  test folder, run. No repeated estimates.
- Use the `whole-paper-test` skill. The original paper folder is never touched; the
  test runs on a stripped copy with an empty `.bib`; clear the paper's session first
  (kept work from an earlier run would otherwise answer for free); name the files to
  run on explicitly.

**Reporting**
- Give plain counts (how many papers, sentences, found, wrong), not only rates.
