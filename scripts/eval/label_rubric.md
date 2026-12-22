# Labelling citations in a research paper

Each item is one citation that was inserted into a sentence of a computer-systems
paper. You see the sentence, its paragraph (all citations removed), the words the
citation bracket stands after (`bracket_after`), and the cited work (title, authors,
year, venue, and its abstract or web address when known).

Decide for each item whether a careful author and reviewer would accept this citation
at this place. Use only what is shown plus facts you are sure of (for example, which
paper introduced a well-known system or method). Do not search the web and do not open
any other file.

Labels:

- **right**: the sentence takes something from outside the paper at this bracket, and
  this work is a fitting source for it:
  - a named system, tool, model, dataset, format or technique: this is its own paper
    or official page/specification (the work that introduced or defines it);
  - authors named ("Chen et al."): this is the study described, by those authors;
  - a claim or a fact: the work states it (judging by title and abstract);
  - a category or family of methods ("hashing-based methods", "lossy codecs"): the
    work is a member of that category;
  - a "prior works" / "existing systems" phrase: the work is one of those prior works
    on that topic.
- **too_much**: the work fits the topic, but the citation gives the reader nothing they
  need here: the sentence (this clause) states the paper's own content (its design,
  measurements, results, contributions, plan) and takes nothing from the cited work;
  or it is a passing mention of something already introduced in this paragraph with
  the same work; or the bracket stands on words that need no citation.
- **wrong**: the work does not support what the bracket is attached to: a different
  thing that shares the name, a paper on another subject, a paper that does not state
  the claim, a later or derivative paper given for a named system whose own paper or
  page exists, a paper that only uses the named tool, or a work that is not a member
  of the category.
- **unsure**: you cannot tell from what is shown.

Write a short note (one sentence) for every label other than "right".

Answer file: a JSON object mapping each item's `id` to
`{"label": "right|too_much|wrong|unsure", "note": "..."}`, one entry for every item of
your batch.
