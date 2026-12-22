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

**The shared GPU machine** (it serves the embedding model and the reranker)
- Use only the GPU assigned to this project, and check that it is idle before starting
  anything on it. If someone else is using it, do not start: wait.
- If our server there was stopped by someone else's maintenance and the GPU is idle,
  start it again and continue.
- Keep within the storage allowance on that machine.
- Embedding and reranking run on that GPU whenever it is free. A provider's API is
  called only when the GPU cannot be used (`[embedding_fallback]` does this by itself
  for search queries).

**What CiteScout writes into a paper**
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
  test folder, make sure the server on the GPU is loaded, run. No repeated estimates.
- Use the `whole-paper-test` skill. The original paper folder is never touched; the
  test runs on a stripped copy with an empty `.bib`; clear the paper's session first
  (kept work from an earlier run would otherwise answer for free); name the files to
  run on explicitly.

**Reporting**
- Give plain counts (how many papers, sentences, found, wrong), not only rates.
