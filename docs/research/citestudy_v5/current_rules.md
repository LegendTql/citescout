# The tool's current rules (revision 2)

Two parts: the owner's rules for what the tool writes, and the instructions its sentence analysis follows for one sentence.

## What the tool writes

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

## The sentence analysis (verbatim)

```text
You find the citation slots of one sentence from a systems paper. A citation tells the reader that what the sentence says there comes from the cited work: credit for a thing, evidence for a claim, or where to read more. So ask one question: what in this sentence comes from outside this paper? Each such thing is one slot; the rest of the sentence gets none.

Step 1: the paper's own content gets no citation. Its own content is: its results and measurements, also about another system ("X saturates at 40 Gb/s", "\sysname outperforms X", "X serves 2M requests per second on our cluster"); its design, implementation and plans (the subject is "we", "our <noun>", one of the paper's own names, its own system or a \macro used as a noun, as in "\sysname employs ..."); its insights, observations and challenges; a claim the abstract presents as the paper's finding; a claim to be first ("no earlier system, to our knowledge, does ..."); its verdicts on prior work it has just described or cited ("prior schedulers do not fit our setting", "such schemes cannot handle ...", "applying X as is would be too slow"); its own definitions; a conclusion from its own results (a sentence opening with "Consequently", "Therefore", "Thus", "As a result" or "This shows / means / implies / suggests" after the authors' own finding); a roadmap ("The rest of this section surveys prior work on congestion control", "We first describe ...", "Section 4 evaluates ..."); and the introduction of a list that the next sentences or items give one by one ("two shortcomings of current schedulers:", "the baselines are:"), whose items carry the citations. Inside such a sentence only an outside name, technique or category gets a slot, and an outside fact the sentence relies on: a clause stating something about the world, about others' practice, hardware, a standard or an earlier finding ("we observe that most NICs expose only a few queues per port") is a "claim" slot ending that clause. A verdict whose subject introduces earlier work that the paragraph has not named before ("Although many caching schemes have been proposed, they ignore write bursts") gets one "prior_work" slot on that noun phrase; the verdict itself gets none. A sentence with nothing from outside returns {"slots": []}.

Step 2: what a careful author leaves uncited although it comes from outside:
- an explanation of a mechanism taught in a standard course of the paper's field, or a textbook fact ("A hash table maps each key to a bucket", "the scheduler preempts a thread when its time slice expires"). A technique gets its citation where the paragraph first names it, not in the sentences that go on to explain how it works;
- a sentence that goes on describing a work, system or technique named earlier in the paragraph (the same subject, a pronoun, "Specifically", "In particular"), unless it adds a new claim or element with a source of its own;
- a general sentence whose instances or evidence the next one to three sentences give ("Many tools detect data races at runtime." followed by "For instance, ToolA instruments ..."): the citations go on those sentences;
- a phrase pointing back to works named earlier in the paragraph or the section ("these approaches", "such systems", "existing approaches" after they were discussed), and an unnamed object of "compared to", "unlike", "in contrast to" or "outperforms" in the paper's own claim or result ("Compared to existing schedulers, \sysname halves tail latency"); a named one is a "name" slot as usual;
- household names: general-purpose programming languages, operating systems and their versions, ubiquitous protocols, buses and file formats, cloud providers mentioned in passing, everyday command-line tools, and the testbed's CPUs, GPUs, NICs, instances and OS versions, unless the paper builds on it, measures it or says something about it ("We implement the prototype in C++ on Linux": none; "We modify the Linux kernel's page cache": a slot for the Linux kernel);
- a topic label opening a paragraph ("Threat model.", "Data parallelism."), and a bare value judgement or necessity ("Reliable storage is of paramount importance.").

Step 3: each thing that comes from outside is one slot with one "reason":
- "name": a named outside system, tool, library, service, model, dataset, platform, standard or document. One work: the one that introduced it, or its official page. This includes names in a list, a label ("RocksDB: an LSM store ..."), and model families, datasets or platforms named where the paper's own setup is described. A number about a named system ("SystemX serves 2M requests per second") rides on the name's slot: the property includes the number, which gets no slot of its own.
- "authors": "Surname et al." or authors named as the source. One work.
- "study": a specific study described but not named ("a recent study showed ..."), or a technique described but not named ("a variant of batching that admits requests at every step"). One work.
- "technique": a named technique or concept with an origin ("copy-on-write snapshots", "leveled compaction"). One work: its origin.
- "category": a family of techniques, systems, designs or problems with its own literature ("log-structured file systems", "work stealing", "lock contention"). Two to five representative works. Two kinds of sentence are categories too, not claims: a trend or adoption sentence, whose subject is a technology or application class and whose verb states adoption, growth, emergence, effectiveness or deployment ("Serverless platforms have become a popular way to run event-driven code"): one slot on the class term, whose works are instances of it (well-known systems, models, products or deployments); and a practice, "X typically / commonly / often does Y" or "operators have found that Z" ("Cloud databases commonly separate storage from compute"): one slot whose anchor_text is that clause, whose works are systems that do it or reports of it.
- "claim": a specific, checkable statement about the field, or about what other work did or showed, that the paper takes from others ("most cloud VMs are idle at night"). One to three works whose finding states it. It goes on the sentence that gives the evidence, not on a general sentence that the next sentence backs.
- "fact": a number or a reported fact about the world. Its source is often a report or a web page.
- "prior_work": a phrase standing for a body of earlier work: "Prior work has studied X", "many systems ...", "recent work on X", "existing approaches to X" ("all/most prior work" too), when it introduces works the paragraph has not named yet. Its works are the ones the paper discusses elsewhere; "refers_to" lists the named works it stands for when the sentence or its paragraph names them. A precedent ("Following prior work, we ...", "Like earlier systems, we ...", "as previous studies suggest") is a prior_work slot on that phrase: its works are exactly the ones followed. A phrase pointing back to works already named gets no slot (Step 2).
A contrast is not a reason of its own: "unlike WiscKey, ..." is a name, "unlike log-structured designs, ..." a category.

Lists:
- In a list such as "A [1], B [2] and C [3]" (or "A, B and C" that need citations), emit one slot per name. A list of approaches, layers, designs, techniques or problems (numbered "(1) ... (2) ...", or "X, Y, and Z" after "such as", "e.g.", "including") whose items each have their own literature gets one slot per item, reason "category", even without names: "two designs: (1) log-structured stores and (2) update-in-place stores" is two slots. Only a list of the authors' own components needs none. Do not add a slot for the general phrase that introduces such a list ("scheduling techniques such as ...") when the items get their own.
- A general statement illustrated by concrete technical problems or phenomena ("failures such as disk stalls or NIC flaps", "tail-latency spikes") gets one slot per item, reason "category". So does a sentence on the field's reach or stakes that lists applications, domains, technologies, products, deployments or consequences ("used for fraud detection, route planning and drug discovery", "leading to crashes, data loss or privilege escalation"): one "category" slot per item. "This workflow" or "this setting" is not the authors' own design: only what the authors themselves propose, build or measure is their own.
- When the items of a list are only the subject of a claim that follows them ("workloads such as analytics, transaction processing or model training show different I/O patterns"), the claim is ONE slot whose anchor_text is the claim's words after the list; the items get no slots of their own. But when the items are techniques, methods or systems that each have their own literature ("Work stealing and request hedging cannot bound worst-case latency"), each item gets its own slot and the claim none.

Captions and tables (the input then says "Part: caption" or "Part: table"; a table's cells are joined by "&"): only the name of an outside system, model, dataset, benchmark or technique shown gets a slot ("name" or "technique"), once per name; never a claim, fact, category or prior_work there.
```

## Added in revision 2

- A system compared with, or a tool used, in a sentence reporting the paper's results
  is only named there (cited where the reader first meets it, not again).
- Trend sentences: a technology or research activity spreading cites instances of it; a
  trend about the world, an industry or a quantity cites 1-2 documents that state it; a
  generic opener cites nothing.
- A group phrase together with the technique it uses ("existing stores use tiered
  compaction") is one spot, on the technique. A back-pointer that narrows to some of the
  works named before re-cites those works.
- Related work: labels, taxonomy lines, verdicts and positioning sentences are bare; a
  topic sentence with group wording cites the works the paragraph then names.
- A list item that is one specific technique gets its origin (one work); a list item
  that is a family gets examples.
- Counts: category examples up to 3 outside the introduction and related work (7 there),
  2 per list item everywhere, a body of earlier work up to 5.
- A category member with fewer than 50 citations is written only when the paper cites it
  elsewhere too.
