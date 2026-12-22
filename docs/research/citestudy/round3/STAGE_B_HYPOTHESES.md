# Stage B — test these claims against YOUR data

Your memo and labels are now frozen: do not edit `group_<X>_memo.md` or `group_<X>_labels.jsonl`.
An earlier study of 30 other award-winning systems papers (2,646 labelled citations, labelled by
other analysts) made the claims below. Treat them as hypotheses, not facts. For each one, test it
against your own labelled rows (re-read rows where your scheme does not directly answer; add
temporary columns in a new file if you need to) and report:
`verdict`: supported | partly supported | not supported | cannot test; `evidence`: counts from
your rows (n / N) and one or two examples or counter-examples; `comment`: what is wrong, missing
or too coarse in the claim.

H1. The unit a citation attaches to is almost never the whole sentence (≈1%); it is a single
    word/name (≈23%), a phrase (≈53%) or a clause (≈23%).
H2. About 30% of citations attach to a NAMED thing (system, algorithm, tool, dataset, protocol,
    product). For these, ≈88% admit no substitute, and ≈78% cite the work that introduced the thing.
H3. About a quarter of named-thing citations (≈26%), and ≈16% of all citations, point to something
    that is not a paper (software, documentation, a standard, a web page).
H4. Citations attached to a research topic or body of work (≈23%) almost never require one specific
    paper (≈3%); several representative papers would do.
H5. Citations attached to an unnamed technique/mechanism (≈19%) usually admit a few specific
    alternatives (≈80%), rarely any paper (≈5%) and sometimes only one (≈15%).
H6. For qualitative claims (≈18% of citations), the cited work's title+abstract is enough to confirm
    the fit in only ≈19% of cases; for specific numbers/facts (≈3%) in only ≈15%, and about a third
    of number/fact citations point to non-papers.
H7. The role of the citation predicts substitutability better than the topic does: "we use / build
    on", "baseline or evaluation tool", "credits the origin" and "compare/contrast" citations need the
    exact work in 52–76% of cases; "example in a list" and "supports a claim" in only 16–29%.
H8. Overall, only ≈37% of citation spots require one exact work; ≈63% accept alternatives. So
    measuring a recommender by recall against the authors' own reference list understates quality.
H9. Lexical cues predict the kind of citation: "such as / e.g. / including + Name" → the work that
    introduced the name; "Surname et al. [n]" → a work by those authors; "we use / we implement on"
    → the exact tool; "prior work / many works + a long list" → any on-topic papers; a number or unit
    → the exact source; "known as / we term" → the work that coined the term.
H10. What gets cited: ≈45% from top-ranked (A) venues; median age of the cited work at citing time
    ≈6 years, with ≈23% ≤ 2 years old and ≈11% > 20 years old; ≈72% of citations appear in a group
    of adjacent markers.
H11. Proposed design consequence: a tool should split a sentence into citation "slots", type each
    slot (named thing / technique / claim / topic / term / number), and apply a different matching
    and verification rule per type — exact name lookup preferring the originating work for named
    things; topical coverage for topics; full-text evidence for numbers and claims; and an explicit
    "cite a non-paper source" or "no paper answer" outcome.

Then answer: (a) which of your own findings does the earlier study miss entirely; (b) which of its
claims would mislead a tool designer most if taken literally; (c) if you had to change one thing in
H11's design, what would it be and why.

Write your answer to `group_<X>_stageB.md` in the same folder and reply with only: one line per
hypothesis (verdict + the key number), and your answers to (a)–(c) in one sentence each.
