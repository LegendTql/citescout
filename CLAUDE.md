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
  of a list whose items come next. Nor for what a reader of the field already knows or
  has just been given: a textbook explanation of a well-known mechanism (the technique
  is cited where its paragraph first names it), a sentence that goes on describing a
  work named earlier in the paragraph, a general sentence whose examples or evidence
  the next sentences give, a phrase pointing back to works cited before, the object of
  "compared to" or "unlike" in the paper's own claim, a topic label ("Threat model."),
  and household names (general-purpose languages, operating systems, everyday
  protocols and tools, the testbed's hardware) unless the paper builds on, measures or
  makes a claim about them. A work is cited again only where the sentence takes
  something from it; a mere mention is cited only where the reader meets the name (its
  first mention in the paper, in each further section and in each figure or table); a
  "Name:" label counts as a mention. Within a paragraph a work is cited once unless a
  later sentence takes a new claim from it. A category is cited again at its first
  appearance in each section (design:
  `docs/superpowers/specs/2026-12-22-citation-purpose-design.md`; the evidence for
  these rules: `docs/research/2026-12-23-citation-placement-study.md`).
- The sentence analysis asks what in a sentence comes from outside the paper, and gives
  each such thing one reason, which fixes the place, the kind of work and the count:
  a name, authors, a described study or a named technique: 1 (the work that introduced
  it; for a broad concept a textbook, survey or well-known system may stand); a
  category: 2-5 representative works, up to 7 in the introduction and in related work.
  A trend or adoption sentence ("X has become the standard way to ...") and a practice
  ("systems typically do Y") cite instances of X or of systems doing Y as a category; a
  list of applications, domains or consequences gets one spot per item. A claim: 1-3
  works that state it; an outside fact inside the paper's own sentence is a claim too.
  A fact: 1 only when a source's quote (a paper's abstract or full text, or an
  official page) states that very number, else listed for the author. A "prior works"
  phrase or a precedent ("following prior work"): the works it stands for, which are
  the works the paper names or cites elsewhere on that topic; search results only when
  there are none, best fit first, up to 5 written (7 in related work) and the rest in
  the report. A category's members: well-cited works first, little-cited ones only
  when too few well-cited ones fit.
- Never a citation in the abstract, the conclusion or the acknowledgments, nor in
  drawings, pseudo-code or boxed takeaways. In figure and table captions and in table
  cells only the name of an outside system, model, dataset or technique shown gets
  one, at its first appearance in that figure or table; never a claim there.
  Footnotes are cited.
- One-click citing writes only papers the judge rated "supports": at most what the
  spot itself asks for (3 for a claim, 5 for examples, 7 for examples in the
  introduction or related work), never more than 7 per spot or 15 citations in one
  sentence. A claim is written only when the judge's quote says what it claims.
  Uncertain results are never written; they are listed in the report, and so are
  numbers and reported facts whose source only the author can give.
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
