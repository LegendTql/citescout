# The tool's current citation rules (to compare with, Part C)

The tool reads a draft one sentence at a time (with its paragraph, section and the
paper's title and abstract) and asks: what in this sentence comes from outside the
paper? Each such thing is one "slot" with one reason; the rest of the sentence gets no
citation.

## No citation for the paper's own content

Its results and measurements (also about another system: "X saturates at 40 Gb/s",
"ours outperforms X"); its design, implementation and plans (subject "we", "our ...",
the system's name); its insights, observations and challenges; claims to be first; its
verdicts on prior work it has just described ("prior schedulers do not fit our
setting"); its own definitions; conclusions from its own results ("Therefore ...",
"This shows ..."); roadmaps; the introduction of a list whose items come next (the
items carry the citations). Inside such a sentence only an outside name, technique or
category gets a slot.

## Reasons, and what each cites

| Reason | What it is | Works cited |
|---|---|---|
| name | a named outside system, tool, library, model, dataset, platform, standard, document | 1: the work that introduced it, or its official page |
| authors | "Surname et al." | 1 |
| study | a specific study described but not named ("a recent study showed ...") | 1 |
| technique | a named technique or concept with an origin ("copy-on-write snapshots") | 1: its origin |
| category | a family of techniques, systems, designs or problems with its own literature ("log-structured file systems", "work stealing") | 2-5 representative works (most-cited first, at least 50 citations each, one recent) |
| claim | a statement about the field or about what other work showed, taken from others | 1-3 works that state it (written only when a quote from the work's abstract says it) |
| fact | a number or reported fact about the world | 1, only when a paper's quote states that very number; otherwise listed for the author |
| prior_work | "prior work has studied X", "many systems ...", "existing approaches" | the named works it stands for, then related works found by search, recent and high-impact alternating, up to 5 |

- A phrase that only points back to works the previous sentence cited ("these
  methods") gets no slot.
- A list "A, B and C" (names, or techniques/designs that each have their own
  literature) gets one slot per item.
- A general claim illustrated by a list whose items are only its subject gets one slot
  (the claim).

## Where and how often

- Never in the abstract, the conclusion, the acknowledgments, figure and table captions,
  table cells, drawings, pseudo-code or boxed takeaways. Footnotes are cited.
- A work is cited again only where the sentence takes something from it; a mere
  mention of a name is cited only where the reader meets it: its first mention in the
  paper and in each further section, and every "Name:" label.
- A general term or a category is cited once in the paper, where it first stands.
- At most 3 works for a claim, 5 for examples, 7 per slot, 15 per sentence.
- The citation follows the anchor words: the name, the term, or the end of the claim's
  clause.
