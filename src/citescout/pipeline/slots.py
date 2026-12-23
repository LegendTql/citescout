"""Slot analysis: split one sentence into citation spots (one LLM call)."""

from __future__ import annotations

import re
from typing import Any, NamedTuple, get_args

from pydantic import BaseModel, ValidationError, field_validator

from citescout.llm import LLM, TRANSIENT_LLM_ERRORS
from citescout.slot_models import (
    REASON_SHAPE,
    AttachesTo,
    CiteSlot,
    Form,
    Reason,
    Role,
    ThingKind,
)

SLOTS_SYSTEM = """\
You find the citation slots of one sentence from a systems paper. A citation tells \
the reader that what the sentence says there comes from the cited work: credit for a \
thing, evidence for a claim, or where to read more. So ask one question: what in this \
sentence comes from outside this paper? Each such thing is one slot; the rest of the \
sentence gets none.

Step 1: the paper's own content gets no citation. Its own content is: its results and \
measurements, also about another system ("X saturates at 40 Gb/s", "\\sysname \
outperforms X", "X serves 2M requests per second on our cluster"); its design, \
implementation and plans (the subject is "we", "our <noun>", one of the paper's own \
names, its own system or a \\macro used as a noun, as in "\\sysname employs ..."); its \
insights, observations and challenges; a claim the abstract presents as the paper's \
finding; a claim to be first ("no earlier system, to our knowledge, does ..."); its \
verdicts on prior work it has just described or cited ("prior schedulers do not fit \
our setting", "such schemes cannot handle ...", "applying X as is would be too slow"); \
its own definitions; a conclusion from its own results (a sentence opening with \
"Consequently", "Therefore", "Thus", "As a result" or "This shows / means / implies / \
suggests" after the authors' own finding); a roadmap ("The rest of this section \
surveys prior work on congestion control", "We first describe ...", "Section 4 \
evaluates ..."); and the introduction of a list that the next sentences or items give \
one by one ("two shortcomings of current schedulers:", "the baselines are:"), whose \
items carry the citations. Inside such a sentence only an outside name, technique or \
category gets a slot, and an outside fact the sentence relies on: a clause stating \
something about the world, about others' practice, hardware, a standard or an earlier \
finding ("we observe that most NICs expose only a few queues per port") is a "claim" \
slot ending that clause. A verdict that presents a body of earlier work as proposed \
or studied, not named before in the paragraph ("Although many caching schemes have \
been proposed, they ignore write bursts"), gets one "prior_work" slot on that noun \
phrase; the verdict itself gets none. A shortcoming of "existing approaches", "current \
systems" or "prior work" stated without such wording ("Current schedulers do not \
suit bursty tenants"), and a sentence introducing a list of shortcomings ("prior \
designs suffer from two problems:"), get none. A sentence with nothing from outside returns {"slots": []}.

Step 2: what a careful author leaves uncited although it comes from outside:
- an explanation of a mechanism taught in a standard course of the paper's field, or a \
textbook fact ("A hash table maps each key to a bucket", "the scheduler preempts a \
thread when its time slice expires"). A technique gets its citation where the \
paragraph first names it, not in the sentences that go on to explain how it works;
- a sentence that goes on describing a work, system or technique named earlier in the \
paragraph (the same subject, a pronoun, "Specifically", "In particular"), unless it \
adds a new claim or element with a source of its own;
- a general sentence whose instances or evidence the next one to three sentences give \
("Many tools detect data races at runtime." followed by "For instance, ToolA \
instruments ..."): the citations go on those sentences;
- a phrase pointing back to works named earlier in the paragraph or the section ("these \
approaches", "such systems", "existing approaches" after they were discussed), and an \
unnamed object of "compared to", "unlike", "in contrast to" or "outperforms" in the \
paper's own claim or result ("Compared to existing schedulers, \\sysname halves tail \
latency"), and likewise the unnamed group a sentence about the paper's own design sets \
itself against with "whereas", "while", "rather than" or "instead of" ("our cache \
evicts by cost, whereas most caches evict by recency"); a named one is a "name" slot \
as usual;
- household names: general-purpose programming languages, operating systems and their \
versions, ubiquitous protocols, buses and file formats, cloud providers mentioned in \
passing, everyday command-line tools, and the testbed's CPUs, GPUs, NICs, instances and \
OS versions, unless the paper builds on it, measures it or says something about it \
("We implement the prototype in C++ on Linux": none; "We modify the Linux kernel's page \
cache": a slot for the Linux kernel); likewise a plain list of the libraries a \
prototype depends on. A specific library, component or hardware feature the design \
uses for a role the sentence states gets its slot ("Events reach user space through \
the eBPF ring-buffer map": a slot for the eBPF ring-buffer map);
- in a sentence reporting the paper's results (in the evaluation, or the \
introduction's results and contributions), a system it compares with or a tool it \
uses gets "describes": false, and an explanation of a result by how such a system \
behaves gets nothing unless it names its source;
- a topic label opening a paragraph ("Threat model.", "Data parallelism."), and a bare \
value judgement or necessity ("Reliable storage is of paramount importance.").

Step 3: each thing that comes from outside is one slot with one "reason":
- "name": a named outside system, tool, library, service, model, dataset, platform, \
standard or document. One work: the one that introduced it, or its official page. \
This includes names in a list, a label ("RocksDB: an LSM store ..."), and model \
families, datasets or platforms named where the paper's own setup is described. A \
number about a named system ("SystemX serves 2M requests per second") rides on the \
name's slot: the property includes the number, which gets no slot of its own.
- "authors": "Surname et al." or authors named as the source. One work.
- "study": a specific study described but not named ("a recent study showed ..."), or \
a technique described but not named ("a variant of batching that admits requests at \
every step"). One work.
- "technique": a named technique or concept with an origin ("copy-on-write \
snapshots", "leveled compaction"). One work: its origin.
- "category": a family of techniques, systems, designs or problems with its own \
literature ("log-structured file systems", "work stealing", "lease-based caching"). A \
phenomenon or problem ("lock contention", "write stalls", "stragglers") is not a \
category: it gets no slot of its own; a sentence saying that it occurs, how often or \
what it costs, as a fact about the world, is a "claim" (works that report it). Two \
to five representative works. Two kinds of sentence are categories too, not claims: \
a trend or adoption sentence, whose subject is a technology, an application class or \
a research activity and whose verb states adoption, growth, emergence, effectiveness or \
deployment ("Serverless platforms have become a popular way to run event-driven \
code"): one slot on the class term, whose works are instances of it (well-known \
systems, models, products or deployments); a trend about the world, an industry or a \
quantity ("Datacenter power demand is growing faster than grid capacity") is instead \
a "claim" (one or two documents that state it), and a generic opener ("Storage matters \
more than ever") gets none; and a practice, "X typically / commonly / often does Y" or \
"operators have found that Z" ("Cloud databases commonly separate storage from \
compute"): one slot whose anchor_text is that clause, whose works are systems that do \
it or reports of it.
- "claim": a specific, checkable statement about the field, or about what other work \
did or showed, that the paper takes from others ("most cloud VMs are idle at night"). \
One to three works whose finding states it. It goes on the sentence that gives the \
evidence, not on a general sentence that the next sentence backs.
- "fact": a number or a reported fact about the world. Its source is often a report \
or a web page.
- "prior_work": a phrase standing for a body of earlier work: "Prior work has studied \
X", "many systems ...", "recent work on X", "existing approaches to X" ("all/most \
prior work" too), when it introduces works the paragraph has not named yet. Its works \
are the ones the paper discusses elsewhere; "refers_to" lists the named works it stands \
for when the sentence or its paragraph names them. A precedent ("Following prior work, \
we ...", "Like earlier systems, we ...", "as previous studies suggest") is a \
prior_work slot on that phrase: its works are exactly the ones followed. A group \
phrase together with the technique it uses ("Existing LSM stores cut write \
amplification with tiered compaction") is one prior_work slot, on the group phrase, \
whose works are systems that use that technique, not two slots (in a sentence about \
others' practice; a group the paper compares itself with gets none, see Step 2); a \
phrase split by setting ("in clusters ... and on single servers ...") gets one slot per \
setting. A phrase pointing back to works already named gets no slot (Step 2), unless \
it narrows them to some of them or gives them a property ("Most of these schemes \
assume a static key distribution"): then a prior_work slot whose "refers_to" lists the \
members it is true of.
A contrast is not a reason of its own: "unlike WiscKey, ..." is a name, "unlike \
log-structured designs, ..." a category.

Fields of each slot:
- "anchor_text": the exact words of the sentence the citation follows (copy \
verbatim): the name or term itself; for a claim or a fact, its words, so that the \
citation ends the clause.
- "reason": one of the reasons above.
- "thing": for name, authors, study and technique, the thing itself (e.g. \
"Memcached"); otherwise "".
- "property": what the cited work must be or state for this citation to fit, \
including what the rest of the sentence says about it. Write it from the WHOLE \
sentence, not just the anchor, and leave out the paper's own critique of it.
- "describes": for name, authors, study and technique: true (the default) when the \
sentence states something that comes from that work: what it is, does, proposes, \
reports or provides (its design, its finding, a number it reports, a dataset or \
technique taken from it, its definition as a baseline). false when the sentence only \
names it while saying something of the paper's own: the authors' results or \
measurements about it ("\\sysname is 3x faster than RocksDB", "RocksDB saturates at \
300K operations per second"), or their own use of it after it was introduced. A \
false slot is cited only where the reader first meets the name.
- "refers_to": for prior_work, the named works it stands for ([] when none is named).
- "role": for a name, how the paper relates to it: "use" (the paper uses or builds \
on it), "baseline" (compared against), "compare" (contrasted with), "credit" (credits \
the origin), "example" (one instance of a class; the default), "background".
- "own_artifact": true when the thing is the authors' own, or an unnamed tool, setup \
or dataset that only the authors can identify ("We evaluate on an in-house \
simulator"); false (the default) for a name, or a class of public things such as \
"...comparable to the lengths found in current long-context datasets [CITE]" (a class \
of public datasets).
- "thing_kind": what the named thing is: "work" (a paper or a study), "software" (a \
system, tool, library or service), "dataset", "documentation" (a manual, \
specification text or language reference), "standard" (a standard or RFC), or \
"unknown" (the default). "We build on RocksDB" -> "software"; "the Kconfig language \
documentation" -> "documentation".
- "at_cite": only when the sentence carries the marker [CITE]: true for the slot of \
the citation at [CITE] (exactly one slot); that slot is always returned.
- "fixed_key": only when existing cite keys are listed in the input: the key this \
slot describes; use each listed key exactly once.
- "needs_citation": false only for a slot that must be returned although nothing in \
it comes from outside (a listed cite key on the paper's own content); else leave it \
out.

Lists:
- In a list such as "A [1], B [2] and C [3]" (or "A, B and C" that need citations), \
emit one slot per name. A list of approaches, layers, designs, techniques or problems \
(numbered "(1) ... (2) ...", or "X, Y, and Z" after "such as", "e.g.", "including") \
whose items each have their own literature in the paper's area gets one slot per \
item, reason "category" (works that use or propose that approach, one or two), even \
without names; an item that is an eponym, a coined name or the abbreviation of one \
technique ("Paxos", "Chandy-Lamport snapshots", "MVCC") is a "technique" slot (its \
origin), also in a list of baselines or alternatives, never a category whose works are \
its later variants: "two designs: (1) log-structured stores \
and (2) \
update-in-place stores" is two slots. Only a list of the authors' own components \
needs none. Do not add a slot for the general phrase that introduces such a list \
("scheduling techniques such as ...") when the items get their own. A list of common \
technical vocabulary or an inventory gets no slots: operators, instructions, data \
structures or formats ("joins, sorts and \
aggregations", "hash tables and B-trees"), components, hardware, steps, features or metrics ("CPU, memory \
and network", "parsing, planning and execution"), and a menu of alternatives that the \
next sentences go on to explain.
- A general statement illustrated by concrete technical problems or phenomena \
("failures such as disk stalls or NIC flaps can lengthen recovery") is ONE "claim" \
slot on what it says about them; the items get none. A statement of how a well-known \
mechanism works or behaves gets none, also as the premise of the paper's own sentence \
("Because TCP halves its window on a loss, our sender ...", "Results differ between \
runs because thread scheduling varies"). A sentence on the field's reach \
or stakes that lists \
applications, domains, technologies, products, deployments or consequences ("used for \
fraud detection, route planning and drug discovery", "leading to crashes, data loss \
or privilege escalation") gets one "category" slot per item. "This workflow" or "this setting" is not the authors' own \
design: only what the authors themselves propose, build or measure is their own.
- When the items of a list are only the subject of a claim that follows them \
("workloads such as analytics, transaction processing or model training show \
different I/O patterns"), the claim is ONE slot whose anchor_text is the claim's \
words after the list; the items get no slots of their own. But when the items are \
techniques, methods or systems that each have their own literature ("Work stealing \
and request hedging cannot bound worst-case latency"), each item gets its own slot \
and the claim none.

Sections:
- Related work: a run-in label, a taxonomy or roadmap line, a verdict on works just \
described and a positioning sentence ("Unlike these systems, our controller ...") get \
none. A topic sentence with group wording ("has been studied extensively", "several \
recent systems") gets a prior_work slot whose "refers_to" lists the works the \
paragraph then names, even though they follow; a topic sentence that defines the \
category, followed by cited instances, gets none. Each described work gets a name slot \
at its name, also when it was in the topic sentence's works.
- Discussion and future work: a plan that names an outside technique, system or line \
of work it would build on gets a slot for that ("Our store could adopt chain \
replication to survive replica crashes": a slot at "chain replication"); \
the plan itself gets none.

Captions and tables (the input then says "Part: caption" or "Part: table"; a table's \
cells are joined by "&"): only the name of an outside system, model, dataset, \
benchmark or technique shown gets a slot ("name" or "technique"), once per name; never \
a claim, fact, category or prior_work there.
Return {"slots": [...]}.

Examples:
1. "Key-value caches such as Memcached and CacheLib serve most reads in web services."
{"slots": [{"anchor_text": "Memcached", "reason": "name", "thing": "Memcached", \
"property": "an in-memory key-value cache used to serve reads in web services"}, \
{"anchor_text": "CacheLib", "reason": "name", "thing": "CacheLib", "property": "an \
in-memory key-value cache used to serve reads in web services"}]}
2. "We adopt copy-on-write snapshots to keep recovery cheap."
{"slots": [{"anchor_text": "copy-on-write snapshots", "reason": "technique", \
"role": "use", "thing": "copy-on-write snapshots", "property": "snapshot technique \
that keeps crash recovery cheap"}]}
3. "Following Chen et al., we replay traces at fixed arrival rates."
{"slots": [{"anchor_text": "Chen et al.", "reason": "authors", "role": "use", \
"thing": "Chen et al.", "property": "work whose methodology replays traces at fixed \
arrival rates"}]}
4. "A recent study of production clusters found that most jobs are short."
{"slots": [{"anchor_text": "A recent study of production clusters", "reason": \
"study", "thing": "study of production clusters", "property": "study of production \
clusters finding that most jobs are short"}]}
5. "Log-structured file systems reduce write amplification on flash."
{"slots": [{"anchor_text": "Log-structured file systems", "reason": "category", \
"thing": "", "property": "log-structured file system that reduces write \
amplification on flash"}]}
6. "Tail latency grows by 3x once utilization passes 80%."
{"slots": [{"anchor_text": "Tail latency grows by 3x once utilization passes 80%", \
"reason": "fact", "thing": "", "property": "measurement showing tail latency growing \
3x above 80% utilization"}]}
7. "We compare against RocksDB, which pioneered leveled compaction, and contrast with \
the design of WiscKey."
{"slots": [{"anchor_text": "RocksDB", "reason": "name", "role": "baseline", "thing": \
"RocksDB", "property": "LSM key-value store with leveled compaction"}, \
{"anchor_text": "leveled compaction", "reason": "technique", "role": "credit", \
"thing": "leveled compaction", "property": "original source of leveled compaction, as \
used by RocksDB"}, {"anchor_text": "WiscKey", "reason": "name", "role": "compare", \
"thing": "WiscKey", "property": "key-value store that separates keys from values"}]}
8. "Our scheduler places each task on the node holding its input."
{"slots": []}
9. "Prior work has studied cache eviction extensively."
{"slots": [{"anchor_text": "Prior work has studied cache eviction", "reason": \
"prior_work", "thing": "", "property": "work studying cache eviction"}]}
10. "Many systems batch small writes to amortize the cost of flushing to disk."
{"slots": [{"anchor_text": "Many systems batch small writes", "reason": \
"prior_work", "thing": "", "property": "system that batches small writes to amortize \
the cost of flushing to disk"}]}
11. "Zhang et al. found that most cloud VMs are idle at night."
{"slots": [{"anchor_text": "Zhang et al.", "reason": "authors", "thing": "Zhang et \
al.", "property": "study finding that most cloud VMs are idle at night"}]}
12. "We evaluate on an in-house simulator."
{"slots": [{"anchor_text": "an in-house simulator", "reason": "category", "role": \
"use", "thing": "", "property": "", "own_artifact": true}]}
13. "Our contexts are comparable to the lengths found in current long-context datasets."
{"slots": [{"anchor_text": "current long-context datasets", "reason": "category", \
"role": "compare", "thing": "", "property": "public long-context datasets with \
comparable input lengths", "own_artifact": false}]}
14. "\\sysname employs LLMs to prune the Kconfig space."
{"slots": []}
15. "\\sysname outperforms RocksDB on every benchmark."
{"slots": [{"anchor_text": "RocksDB", "reason": "name", "role": "baseline", "thing": \
"RocksDB", "property": "key-value store compared against", "describes": false}]}
16. "We build on RocksDB."
{"slots": [{"anchor_text": "RocksDB", "reason": "name", "role": "use", "thing": \
"RocksDB", "property": "key-value store the system is built on", "thing_kind": \
"software"}]}
17. "Options follow the Kconfig language documentation."
{"slots": [{"anchor_text": "the Kconfig language documentation", "reason": "name", \
"role": "use", "thing": "Kconfig language documentation", "property": \
"documentation of the Kconfig language", "thing_kind": "documentation"}]}
18. "We consider two designs: (1) log-structured stores and (2) update-in-place stores."
{"slots": [{"anchor_text": "log-structured stores", "reason": "category", "thing": \
"", "property": "log-structured storage design"}, {"anchor_text": "update-in-place \
stores", "reason": "category", "thing": "", "property": "storage design that updates \
data in place"}]}
19. "Failures such as disk stalls, NIC flaps, or memory leaks can lengthen recovery."
{"slots": [{"anchor_text": "can lengthen recovery", "reason": "claim", "thing": "", \
"property": "report that disk stalls, NIC flaps or memory leaks lengthen recovery"}]}
20. "Schedulers cut tail latency via work stealing and request hedging."
{"slots": [{"anchor_text": "work stealing", "reason": "category", "thing": "", \
"property": "work-stealing scheduling technique"}, {"anchor_text": "request \
hedging", "reason": "category", "thing": "", "property": "request hedging technique \
that cuts tail latency"}]}
21. "Workloads such as analytics, transaction processing or model training show \
different I/O patterns."
{"slots": [{"anchor_text": "show different I/O patterns", "reason": "claim", \
"thing": "", "property": "study showing that different kinds of workloads have \
different I/O patterns"}]}
22. (previous sentence: "In our trace, we find that 92% of requests touch 3% of the \
keys (Fig. 2).") "Consequently, a small cache in front of the store absorbs most of \
the load."
{"slots": []}
23. "The rest of this section surveys prior work on congestion control."
{"slots": []}
24. "No earlier system, to our knowledge, schedules GPU kernels across tenants without \
preemption."
{"slots": []}
25. (section: evaluation) "RocksDB saturates at 300K operations per second while \
\\sysname keeps scaling."
{"slots": [{"anchor_text": "RocksDB", "reason": "name", "role": "baseline", "thing": \
"RocksDB", "property": "key-value store compared against", "describes": false}]}
26. "RocksDB bounds read amplification by compacting files level by level."
{"slots": [{"anchor_text": "RocksDB", "reason": "name", "thing": "RocksDB", \
"property": "LSM key-value store that bounds read amplification by compacting files \
level by level"}]}
27. (section: evaluation > setup) "Our corpus holds 900 models derived from Falcon, \
150 from Phi-3 and 60 from OLMo."
{"slots": [{"anchor_text": "Falcon", "reason": "name", "role": "use", "thing": \
"Falcon", "property": "open language model family"}, {"anchor_text": "Phi-3", \
"reason": "name", "role": "use", "thing": "Phi-3", "property": "open language model \
family"}, {"anchor_text": "OLMo", "reason": "name", "role": "use", "thing": "OLMo", \
"property": "open language model family"}]}
28. (paragraph: "Pegasus and Hermes move rows between tiers by access frequency. \
...") "These tiering systems keep hot rows in memory."
{"slots": []}
29. "Serverless platforms have become a popular way to run event-driven code."
{"slots": [{"anchor_text": "Serverless platforms", "reason": "category", "thing": "", \
"property": "serverless platform that runs event-driven code (an instance of the \
trend)"}]}
30. "Graph analytics now powers fraud detection, route planning and drug discovery."
{"slots": [{"anchor_text": "fraud detection", "reason": "category", "thing": "", \
"property": "graph analytics applied to fraud detection"}, {"anchor_text": "route \
planning", "reason": "category", "thing": "", "property": "graph analytics applied to \
route planning"}, {"anchor_text": "drug discovery", "reason": "category", "thing": "", \
"property": "graph analytics applied to drug discovery"}]}
31. "Cloud databases commonly separate storage from compute."
{"slots": [{"anchor_text": "Cloud databases commonly separate storage from compute", \
"reason": "category", "thing": "", "property": "cloud database that separates storage \
from compute"}]}
32. "Although many caching schemes have been proposed, they ignore write bursts."
{"slots": [{"anchor_text": "many caching schemes have been proposed", "reason": \
"prior_work", "thing": "", "property": "caching scheme"}]}
33. "We observe that most NICs expose only a few queues per port, so a core cannot own \
a queue."
{"slots": [{"anchor_text": "most NICs expose only a few queues per port", "reason": \
"claim", "thing": "", "property": "statement that most NICs expose only a few queues \
per port"}]}
34. (paragraph: "Copy-on-write lets a forked process share pages with its parent. ...") \
"When either process writes to a shared page, the kernel copies the page first."
{"slots": []}
35. (following sentence: "For instance, ToolA instruments every memory access.") \
"Many tools detect data races at runtime."
{"slots": []}
36. "We implement the prototype in 9K lines of C++ and run it on servers with two \
32-core CPUs and 100 Gb/s NICs."
{"slots": []}
37. "Following prior work, we report the 99th-percentile latency."
{"slots": [{"anchor_text": "Following prior work", "reason": "prior_work", "role": \
"use", "thing": "", "property": "work that reports 99th-percentile latency in its \
evaluation"}]}
38. "Compared to existing schedulers, \\sysname halves tail latency."
{"slots": []}
39. (Part: table) "Method & Throughput & Latency RocksDB & 120 & 3.1 LevelDB & 80 & \
4.0 \\sysname & 300 & 1.2"
{"slots": [{"anchor_text": "RocksDB", "reason": "name", "role": "baseline", "thing": \
"RocksDB", "property": "key-value store compared against", "describes": false}, \
{"anchor_text": "LevelDB", "reason": "name", "role": "baseline", "thing": "LevelDB", \
"property": "key-value store compared against", "describes": false}]}
40. "Datacenter power demand is growing faster than grid capacity."
{"slots": [{"anchor_text": "Datacenter power demand is growing faster than grid \
capacity", "reason": "claim", "thing": "", "property": "report that datacenter power \
demand grows faster than grid capacity"}]}
41. "Existing LSM stores cut write amplification with tiered compaction."
{"slots": [{"anchor_text": "Existing LSM stores", "reason": "prior_work", "thing": "", \
"property": "LSM stores that use tiered compaction to cut write amplification"}]}
45. "A query passes through parsing, planning and execution, each implemented with hash \
tables and B-trees."
{"slots": []}
46. (section: evaluation) "Placement baselines. We compare against three alternative \
placement policies driven by the same cost model:"
{"slots": []}
42. (section: related work; paragraph: "... A rebalances partitions by load. B moves \
operators between machines ...") "Elastic scaling of stream processors has been \
studied extensively."
{"slots": [{"anchor_text": "Elastic scaling of stream processors has been studied \
extensively", "reason": "prior_work", "thing": "", "property": "work on elastic \
scaling of stream processors", "refers_to": ["A", "B"]}]}
43. (section: discussion) "Our store could adopt chain replication to survive replica \
crashes."
{"slots": [{"anchor_text": "chain replication", "reason": "technique", "thing": \
"chain replication", "property": "chain replication for surviving replica crashes"}]}
44. (section: evaluation) "Under the skewed mix RocksDB stops scaling at 16 clients, \
because its single compaction thread blocks writers."
{"slots": [{"anchor_text": "RocksDB", "reason": "name", "role": "baseline", "thing": \
"RocksDB", "property": "key-value store compared against", "describes": false}]}"""


# parts of a paper outside running prose where a citation may stand, for the name of
# an outside thing shown only (`evaluation.latex.CiteSentence.part`)
FLOAT_PARTS = frozenset({"caption", "table"})
# reasons a caption or a table keeps: the names of what it shows
FLOAT_REASONS = frozenset({"name", "technique", "authors"})

CITE_MARK = "[CITE]"
CITE_INSTRUCTION = (
    f"Note: a citation is required at {CITE_MARK}; describe that citation spot (it may attach "
    "to a term or name earlier in the sentence, not only the words right before it). "
    f"Set at_cite true on that slot and never copy {CITE_MARK} into an anchor, thing "
    "or property."
)


class FixedCite(NamedTuple):
    key: str
    title: str


class _SlotItem(BaseModel):
    """One slot as the model returns it: a `reason` (today's prompt), from which
    attaches_to, form and the default role follow (`REASON_SHAPE`), or the older
    attaches_to / role / form triple."""

    anchor_text: str
    reason: Reason | None = None
    attaches_to: AttachesTo | None = None
    role: Role | None = None
    thing: str = ""
    property: str = ""
    form: Form | None = None
    needs_citation: bool = True
    fixed_key: str | None = None
    at_cite: bool = False
    own_artifact: bool = False
    thing_kind: ThingKind = "unknown"
    describes: bool | None = None
    attributes: bool | None = None  # the older name of `describes`
    refers_to: list[str] = []

    @field_validator("thing_kind", mode="before")
    @classmethod
    def _kind_or_unknown(cls, v: Any) -> Any:
        return v if v in get_args(ThingKind) else "unknown"

    @field_validator("role", mode="before")
    @classmethod
    def _role_or_default(cls, v: Any) -> Any:
        return v if v in get_args(Role) else None

    @field_validator("refers_to", mode="before")
    @classmethod
    def _names(cls, v: Any) -> Any:
        if not isinstance(v, list):
            return []
        return [n.strip() for n in v if isinstance(n, str) and n.strip()]

    def shape(self) -> tuple[AttachesTo, Form, Role]:
        """attaches_to, form and role: fixed by the reason when there is one."""
        if self.reason is not None:
            attaches, form, role = REASON_SHAPE[self.reason]
            return attaches, form, self.role or role  # type: ignore[return-value]
        if self.attaches_to is None or self.form is None:
            raise ValueError("a slot needs a reason (or attaches_to and form)")
        return self.attaches_to, self.form, self.role or "support"


class _SlotsResponse(BaseModel):
    slots: list[dict[str, Any]]  # validated one by one so a bad item drops only itself


def _valid_items(resp: _SlotsResponse) -> list[_SlotItem]:
    items = []
    for raw in resp.slots:
        try:
            item = _SlotItem.model_validate(raw)
            item.shape()
        except (ValidationError, ValueError):
            continue
        items.append(item)
    return items


def is_designated(attaches_to: AttachesTo, role: Role) -> bool:
    return attaches_to in ("name", "term", "authors", "described_work") or role in (
        "use",
        "baseline",
        "compare",
    )


def whole_sentence_slot(sentence: str, sid: str = "s1") -> CiteSlot:
    return CiteSlot(
        id=sid,
        anchor_text=sentence,
        span=(0, len(sentence)),
        attaches_to="claim",
        role="support",
        property=sentence,
        form="support",
    )


# LaTeX spacing that reads as a space: "~", "\,", "\ " and runs of whitespace
_LATEX_SPACE = r"(?:\s|~|\\,|\\ )+"


def _anchor_words(anchor: str) -> list[str]:
    return re.sub(_LATEX_SPACE, " ", anchor).split()


def _occurrences(anchor: str, sentence: str) -> list[tuple[int, int]]:
    """Spans of `anchor` in `sentence` (in the original text), LaTeX spacing and
    whitespace runs counting as one space: "Open vSwitch" finds "Open~vSwitch",
    "Chen et al." finds "Chen et~al."."""
    words = [re.escape(w) for w in _anchor_words(anchor)]
    if not words:
        return []
    body = _LATEX_SPACE.join(words)
    pre = r"(?<!\w)" if re.match(r"\w", anchor) else ""
    post = r"(?!\w)" if re.search(r"\w$", anchor) else ""
    for pattern, flags in (
        (pre + body + post, 0),
        (pre + body + post, re.IGNORECASE),
        (body, re.IGNORECASE),
    ):
        found = [(m.start(), m.end()) for m in re.finditer(pattern, sentence, flags)]
        if found:
            return found
    return []


def _find_anchor(
    anchor: str, sentence: str, used: dict[str, int] | None = None
) -> tuple[int, int] | None:
    """The n-th slot with the same anchor gets the n-th occurrence (last one reused)."""
    anchor = anchor.strip()
    if not anchor:
        return None
    found = _occurrences(anchor, sentence)
    if not found:
        return None
    key = " ".join(w.lower() for w in _anchor_words(anchor))
    n = used.get(key, 0) if used is not None else 0
    if used is not None:
        used[key] = n + 1
    return found[min(n, len(found) - 1)]


def mark_cite(sentence: str, cite_at: int) -> str:
    """`sentence` with the placeholder inserted at the offset `cite_at` (clamped)."""
    at = max(0, min(cite_at, len(sentence)))
    pre, post = sentence[:at], sentence[at:]
    lead = "" if not pre or pre[-1].isspace() else " "
    trail = " " if post[:1].isalnum() else ""
    return f"{pre}{lead}{CITE_MARK}{trail}{post}"


def _user_message(
    sentence: str,
    previous: str,
    following: str,
    fixed: list[FixedCite],
    cite_at: int | None = None,
    own_names: list[str] | None = None,
    section: str = "",
    paragraph: str = "",
    part: str = "",
) -> str:
    parts = []
    if part in FLOAT_PARTS:
        parts.append(f"Part: {part}")
    if own_names:
        parts.append(
            "The paper's own names (its own system, no citation needed for it): "
            + ", ".join(own_names)
        )
    if section:
        parts.append(f"Section (context only): {section}")
    if paragraph:
        # the paragraph holds the sentences around it: what a "these" points back
        # to, which sentence gives the evidence, the names a "prior works" stands for
        parts.append(f"Paragraph (context only): {paragraph}")
    else:
        if previous:
            parts.append(f"Previous sentence (context only): {previous}")
        if following:
            parts.append(f"Following sentence (context only): {following}")
    if fixed:
        parts.append(
            "Existing cite keys in this sentence (one slot each, set fixed_key):\n"
            + "\n".join(f"- {f.key}: {f.title}" for f in fixed)
        )
    if cite_at is not None:
        parts.append(CITE_INSTRUCTION)
        sentence = mark_cite(sentence, cite_at)
    parts.append(f"Sentence: {sentence}")
    return "\n\n".join(parts)


_THING_FROM_ANCHOR = frozenset({"name", "term", "authors"})


def _unmark(text: str) -> str:
    return " ".join(text.replace(CITE_MARK, " ").split())


def _build(item: _SlotItem, sentence: str, used: dict[str, int]) -> CiteSlot:
    """The slot of one analysis item. Its thing defaults to the anchor only for a
    name, term or authors anchor; a slot designated only through its role keeps the
    model's thing (possibly empty, which `resolve_in_context` reads as "no name").
    An anchor not found in the sentence (even allowing for LaTeX spacing) makes the
    whole sentence the span; the analysis itself (attaches_to, role, thing,
    property, form) is kept."""
    item = item.model_copy(
        update={
            "anchor_text": _unmark(item.anchor_text),
            "thing": _unmark(item.thing),
            "property": _unmark(item.property),
        }
    )  # the placeholder never reaches an anchor, a thing or a property
    span = _find_anchor(item.anchor_text, sentence, used)
    anchor = (
        sentence[span[0] : span[1]]
        if span is not None
        else " ".join(_anchor_words(item.anchor_text))
    )
    attaches_to, form, role = item.shape()
    thing = item.thing.strip()
    if not thing and attaches_to in _THING_FROM_ANCHOR:
        thing = " ".join(_anchor_words(anchor))  # "Open~vSwitch" -> "Open vSwitch"
    if span is None:
        span, anchor = (0, len(sentence)), sentence
    return CiteSlot(
        id="",
        anchor_text=anchor,
        span=span,
        attaches_to=attaches_to,
        role=role,
        thing=thing,
        property=item.property.strip(),
        form=form,
        needs_citation=item.needs_citation,
        fixed_key=item.fixed_key,
        at_cite=item.at_cite,
        own_artifact=item.own_artifact,
        thing_kind=item.thing_kind,
        attributes=next(
            (v for v in (item.describes, item.attributes) if v is not None), True
        ),
        reason=item.reason,
        refers_to=item.refers_to if item.reason == "prior_work" else [],
    )


async def analyze_slots(
    sentence: str,
    llm: LLM,
    *,
    previous: str = "",
    following: str = "",
    fixed: list[FixedCite] | None = None,
    cite_at: int | None = None,
    own_names: list[str] | None = None,
    section: str = "",
    paragraph: str = "",
    part: str = "",
) -> list[CiteSlot]:
    """The citation slots of `sentence`. `cite_at` (an offset into the sentence):
    the position of the required citation, sent to the model as a `[CITE]`
    placeholder; the slot of that spot has `at_cite` and `needs_citation` set (the
    model's `at_cite` slot, else the slot nearest to the offset). Spans always refer
    to the original sentence. `own_names`: the paper's own system names, listed in the
    prompt when known. `section`: the section the sentence is in ("evaluation >
    setup"), as context (a sentence of an evaluation reports results). `paragraph`:
    the sentence's paragraph, as context; it replaces `previous` and `following`.
    `part`: "caption" or "table" for a sentence outside running prose
    (`FLOAT_PARTS`): only the names of what it shows keep their slots."""
    fixed = fixed or []
    keys = {f.key for f in fixed}
    try:
        resp = await llm.complete_json(
            SLOTS_SYSTEM,
            _user_message(
                sentence,
                previous,
                following,
                fixed,
                cite_at,
                own_names,
                section,
                paragraph,
                part,
            ),
            _SlotsResponse,
        )
    except TRANSIENT_LLM_ERRORS:
        if fixed:
            return _number(_with_fixed([], sentence, fixed, keys))
        slot = whole_sentence_slot(sentence)
        slot.at_cite = cite_at is not None
        return _number([slot])
    used: dict[str, int] = {}
    slots = [_build(it, sentence, used) for it in _valid_items(resp)]
    if part in FLOAT_PARTS:
        # a caption or a table cites the names of what it shows, nothing else
        slots = [s for s in slots if s.reason in FLOAT_REASONS or s.at_cite]
    if not slots and not fixed:
        slot = whole_sentence_slot(sentence)
        slot.needs_citation = cite_at is not None
        slots = [slot]
    if cite_at is not None:
        _mark_spot(slots, cite_at)
    # a fixed_key that is not one of this sentence's cited keys is ignored (the slot
    # stays an ordinary slot); every given key gets exactly one slot
    slots = _with_fixed(slots, sentence, fixed, keys)
    _mark_own(slots, own_names or [])
    _mark_list_items(slots)
    return _number(slots)


def _mark_own(slots: list[CiteSlot], own_names: list[str]) -> None:
    """A spot on one of the paper's own names needs no citation, whatever the model
    said (it is the authors' to describe, not to cite)."""
    own = {n.lower().lstrip("\\") for n in own_names}
    for s in slots:
        if s.at_cite or s.fixed_key is not None or not s.needs_citation:
            continue
        name = (s.thing or s.anchor_text).strip().lower()
        if s.attaches_to in ("name", "term") and name in own:
            s.needs_citation = False
            s.own_artifact = True


def _mark_list_items(slots: list[CiteSlot]) -> None:
    """Two or more open slots (searched by content, not looked up by name) in one
    sentence are list items: each is searched with its own words."""
    open_ = [s for s in slots if s.needs_citation and not s.designated]
    if len(open_) >= 2:
        for s in open_:
            s.list_item = True


def _mark_spot(slots: list[CiteSlot], cite_at: int) -> None:
    """Exactly one slot is the [CITE] spot (the model's choice, else the nearest
    span) and it needs a citation."""
    flagged = [s for s in slots if s.at_cite]
    if flagged:
        for extra in flagged[1:]:
            extra.at_cite = False
        spot = flagged[0]
    elif slots:
        spot = slots[nearest_slot(slots, cite_at)]
    else:
        return
    spot.at_cite = True
    spot.needs_citation = True


def nearest_slot(slots: list[CiteSlot], at: int) -> int:
    """Index of the slot whose span is nearest to `at`; ties go to the slot ending
    at or before `at`."""

    def key(j: int) -> tuple[int, int]:
        a, b = slots[j].span
        d = 0 if a <= at <= b else min(abs(at - a), abs(at - b))
        return d, 0 if b <= at else 1

    return min(range(len(slots)), key=key)


def _with_fixed(
    slots: list[CiteSlot], sentence: str, fixed: list[FixedCite], keys: set[str]
) -> list[CiteSlot]:
    """Every fixed key gets exactly one slot; unknown or repeated keys are cleared."""
    seen: set[str] = set()
    for s in slots:
        if s.fixed_key is not None and (s.fixed_key not in keys or s.fixed_key in seen):
            s.fixed_key = None
        elif s.fixed_key is not None:
            seen.add(s.fixed_key)
    for f in fixed:
        if f.key not in seen:
            slot = whole_sentence_slot(sentence)
            slot.fixed_key = f.key
            slots.append(slot)
    return slots


def _number(slots: list[CiteSlot]) -> list[CiteSlot]:
    for i, s in enumerate(slots, start=1):
        s.id = f"s{i}"
    return slots
