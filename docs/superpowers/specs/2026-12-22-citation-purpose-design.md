# What a citation is for, and what follows for one-click citing (design, 2026-12-22)

Status: approved by the owner on 2026-12-22. The first part (the sentence analysis and
the writing rule for named things) is built; its measurement needs a paid replay of the
sentence analysis. The judge's part is not built yet.

## Why

Run 2 of the whole-paper test on TensorDex (`docs/eval/whole-paper.md`) wrote 171
citations, and 87 of them sit at sentences the authors left uncited. ZipLLM alone was
written 22 times. The authors also cite ZipLLM often, at 14 sentences, but every one of
those sentences takes something from ZipLLM:

- a fact it reports (Hugging Face's growth);
- what it does (it relies on model-card metadata, hashes each tensor, stores XOR deltas);
- something borrowed from it (its trace dataset, BitX);
- its definition as a baseline in the evaluation.

They never cite it where the sentence is their own: "both substantially outperforming
ZipLLM", "ZipLLM plateaus at 53.4%". Those numbers are TensorDex's measurements. A
citation there tells the reader that the number comes from the ZipLLM paper, which is
false.

Run 2's 13 ZipLLM citations at sentences the authors left uncited were, by hand: 3 at
TensorDex's own results, 2 at later mentions of the dataset, 4 at TensorDex's own claims
(its insight, "we present TensorDex", and one sentence whose claim ZipLLM contradicts),
1 at the section roadmap, 1 at a sentence about ZipNN, and about 2 legitimate.

## What a citation is for

A citation tells the reader: what this sentence says comes from there. It serves one of
three purposes:

1. **Credit**: whose named system, method, dataset or idea this is.
2. **Evidence**: where a fact, number or claim is shown, when this paper does not show
   it.
3. **A path**: where to read about something the paper uses and does not explain.

For CiteScout the point of writing a citation is to save the author work. The author
checks every inserted citation, and a wrong one that slips through costs credibility
with reviewers. A missing one is listed in the report and costs a search. So a citation
is worth writing only if the author would keep it.

## The rules that follow

1. **No citation where the content is the paper's own**: its results and measurements
   (also its measurements of another system), its design and plans, its insights,
   observations and claims to be first, its verdicts on prior work, and sentences that
   only announce what follows (a roadmap, the introduction of a list whose items come
   next). Mentioning a name is not taking something from it.
2. **A work is cited again only when the sentence takes something from it**: what it
   is, does, proposes, reports or provides (another property, another finding, a
   dataset or technique taken from it, its definition as a baseline). A mention that
   takes nothing (the paper's own result about it, its own use of it) is cited only
   where the reader first meets the name.
3. **Evidence must state the claim**: a claim is written only when the judge's quote
   says what the sentence attributes to the work, not when it shares the topic (owner's
   rule since 2026-12-21; enforced by the judge's question and the quote tests below).

## The core logic (confirmed by the owner, 2026-12-22)

The sentence analysis answers one question: *what in this sentence comes from outside
this paper?* The model decides that and gives each such thing one reason; the code
derives from the reason where the citation goes, what kind of work it takes and how
many (`REASON_SHAPE` in `slot_models.py`).

| Reason | Where the citation goes | What kind of work (what the judge confirms) | How many |
|---|---|---|---|
| name: a named system, tool, model, dataset, platform, standard | right after the name | the work that introduced it, or its official page (the origin check chooses it) | 1 |
| authors ("Smith et al.") / study (a study described, not named) | after the anchor | that work, identified and verified | 1 |
| technique (a named technique with an origin) | right after the term | its origin (the origin check) | 1 |
| category (a family with its own literature) | right after the term | members: the quote or the title names the category | 2-5 |
| claim (taken from others) | end of its clause, on the evidence sentence | papers whose finding states it: the quote shares its key words beyond the paper's own subject | 1-3 |
| fact (a number, a reported event) | end of its clause | a paper whose quote holds that very number; else listed for the author with what was found | 1 or 0 |
| prior work ("prior works", "existing approaches to X") | after the phrase | the named works it stands for (`refers_to`, cited before), then works on it found by the search: the quote shares its key words | up to 5 |

- **The gate**: the paper's own content gets no slot at all (its results, design,
  claims, insights, contributions, roadmap, list introductions, definitions, verdicts
  on prior work, conclusions from its own results). Inside such a sentence only an
  outside name, technique or category gets one.
- **Where a name is met** (`describes`): a name is written at its first mention in
  the paper, at its first mention in each further top section (P5, kept), at every
  label "Name:", and wherever the sentence describes the work. A mere mention
  elsewhere is not written. The rule of 2 cited sentences between two citations of one
  work is gone: the authors repeat a work back to back, and the rule moved citations
  off the sentence that defines the work. A technique or a category is cited once in
  the paper.
- **Order of a body of work** (owner, 2026-12-22): as many related works as possible,
  recent and high-impact ones. Named works first; then older work and recent work (at
  most 3 years before the newest candidate) alternate, each in the ranking's order
  (top venues and much-cited work first). A category writes its most cited members
  first (the classics a reader expects) with at least one recent work, and only
  representative members: at least 50 citations (`MIN_MEMBER_CITES`; the others are
  listed). Measured on the labelled whole-paper runs (improvement loop, round 2): the
  members readers called wrong had a median of 11 citations, every member the authors
  chose 189 or more; the floor removed 15 wrong citations and lost no pair of the
  authors'. Up to 5 are written (the owner's cap for examples); such a
  spot keeps 15 judged candidates, and the other confirmed works (up to 10) are listed
  in the report.
- **The paper's own pool** (improvement loop, round 3): the works the run writes for
  the things the paper names are the works its open phrases most often mean ("recent
  works", "prior systems typically ..."). At a claim, fact, category or prior-work
  spot they come first among the supporting papers (`auto.paper_pool`), and each such
  spot is offered at most 4 of them that share a key word of what it asks, rated by the
  judge with the spot's own question (`pipeline/pool.py`), so one is written only when
  the judge finds it supports that very spot.
- **The judge's question follows the reason**: a category's member must describe the
  technique ("method"), a body of work takes any work on it ("topic"), a claim needs a
  paper that states it ("method"). The claim analysis can no longer turn an unsure
  question into "topic" (`Claim.fixed_kind`). An open spot is searched and judged on
  its own words (`slots.open_query = "property"`), not the whole sentence.
- **What the analysis sees**: the sentence, its paragraph (up to 4 sentences before
  and 3 after), its section and subsection ("evaluation > experimental setup"), the
  paper's title, abstract and its own names. A component listed with one of the
  paper's own names in parentheses ("a planner (`\tensorpred` and `\flexsplit`)") is its
  own too.

**Kept work**: the journal format is raised (`journal-9`), so analyses made with an
older prompt are not reused.

## Also fixed with it

**The wrong page was written for a named tool** (found by the independent review of
run 2). All pages suggested for one spot carry the same key (the tool's name), and the
writing step kept the last of them, while the selection rule had chosen the first, best
ranked one. So "Git LFS" got an unconfirmed blog post instead of its GitHub page, "S3"
an API error page, "Amazon S3" a page on public data sets (twice), PostgreSQL its
GitHub mirror. The same cause dropped Gurobi at `evaluation.tex:524`: the last Gurobi
page of that spot had another address than the Gurobi page written earlier, so the key
stood for "another work". The writing step now takes the first page per key, the one
the rule chose. Replayed on run 2's saved results (free, same choices),
this alone changes the score from 41 to 45 citations matching the authors' and from 25
to 28 of the authors' works written at their sentence; Gurobi is written again at
`evaluation.tex:524`, and Git LFS, S3, Amazon S3 and PostgreSQL get their own sites.

**The analysis prompt quoted the test paper.** Two of its examples and one rule were
TensorDex sentences (from its background and introduction), and the first draft of
this change added more (its roadmap sentence word for word). A prompt that carries the
test paper's own sentences makes a run on that paper prove nothing. They are rewritten
with sentences from other systems topics, and a test now fails when any prompt shares
five words in a row (three of them not common words) with a paper under
`data/eval/whole_paper/` (`tests/test_prompts_quote_no_test_paper.py`). Since the
earlier wording was in the prompt for run 2, a few of run 2's correct spots may owe
something to it.

## Fixed with it, from the independent review of run 2

- **Search agent and memory**: the origin check sees up to 3,000 characters of an
  abstract (900 cut "we design Elf" off ELF's abstract); one memory entry per thing
  (name and term); a plain term that no earlier paper cites is not sent to the agent,
  and a named one gets one short look.
- **The bibliography**: an RFC's editor is one of its authors; arXiv name lookups run
  one after another (two timed out when sent together); team labels and marks are
  dropped from author lists; a preprint whose record names a publisher's DOI is
  written as the published version; RFC and JMLR workshop entries get their type and
  numbers; two versions of one work are cited by one key; page titles and addresses
  are cleaned; Wikipedia is never offered as a page.
- **The score** (`eval cite-score`): "author" counts only at the authors' bracket
  (else "author, other place"); a work is matched by index id, DOI, arXiv id, title,
  another version or page address (host and path); extras are not link-tested; extras
  at the paper's own content (roadmap, list introduction, contribution, results) and
  the authors' works cited elsewhere are counted apart. On run 2 the new "author"
  agrees with both hand reviewers on all 48 (plus 1 at another place).

## Measuring

The analysis and the judge are model calls, so the new logic is measured by a paid run.
A replay of run 2's sentences cannot measure it alone: the judge's question and its
text changed too, so the spot results must be made again. Run on TensorDex and on a
second paper (the analysis prompt quoted TensorDex until 2026-12-22), scored with the
new `eval cite-score`.
