# TensorDex: the files CiteScout wrote, read against the authors' files

Date: 2026-12-21. Run reviewed: the first complete whole-paper run (commit `25da9a4`,
row 1 of [`whole-paper.md`](whole-paper.md)). Status: findings; nothing was changed in
the engine for this document.

Found later (K8): this run read only 212 of the paper's 299 sentences, so its score
understates what the engine does on the whole paper.

The score of that run counts citations. This review reads what was actually written:
every changed line of the six section files, the `.bib`, and the compiled PDF, each
against the authors' own version built with the same recipe.

Files (git-ignored, under `data/eval/whole_paper/TensorDex-review/`):

- `original.pdf`: the authors' source, compiled with our recipe (16 pages).
- `with-citescout.pdf`: the test copy after the run (19 pages).
- `by-file/<section>.md`: every line where citations differ or match, both versions
  side by side, with the titles behind every key and a verdict per line.

## What is sound

- **The text is untouched.** 100 source lines differ between the two versions, and in
  all 100 the only difference is citation commands. Line counts are equal in every
  file. `main.tex`, the abstract, the conclusion and the acknowledgments are identical.
- **Nothing was written where it must not be.** No citation in a caption, a table, a
  drawing or pseudo-code; none in a commented-out line (the authors have 57 citations
  in commented-out text; we wrote 0 there).
- **The PDF builds.** No error, no undefined citation. The body is 13 pages in both;
  the reference list starts on page 14 in both. Ours is 3 pages longer only because
  the reference list has 152 entries instead of 106.
- **Paper entries in the `.bib` have their fields.** All 116 conference and journal
  entries carry authors, year and venue (how well they print is K7).

## Line by line (live text only, 85 lines)

| | Lines |
|---|---|
| Authors cite, and we cite | 31 |
| · at least one of the authors' works written | 13 |
| · the same thing under another entry (a tool's page, the Gurobi manual) | 8 |
| · a reasonable alternative | 4 |
| · weak or wrong | 6 |
| Authors cite, we wrote nothing | 31 |
| · never became a citation spot | 16 |
| · a spot was found and left for the author (uncertain) | 7 |
| · none of the authors' works there is in the index | 8 |
| We cite, the authors do not | 23 |
| · acceptable | 9 |
| · the paper's own claim or conclusion got citations | 6 |
| · a generic word cited as if it were a named work | 3 |
| · weak or wrong | 3 |
| · inside a heading | 1 |
| · right thing, wrong place | 1 |

The verdicts in the second level are a reading by the reviewer (Claude), not a score.

## Problems, most serious first

**K1. The test's date rule hid the most important related work.** The authors cite the
ZipLLM paper (NSDI '26) on 16 lines. It is in the index, but with year 2026 and no
exact date, and with `--before 2026-09-28` a work of the cutoff year without a date is
left out. CiteScout then wrote the ZipLLM project web page on 7 lines. This is a fault
of the test data (a missing date), not of search or judging, and it does not happen
without `--before`. It is the only one of the authors' works in the index that the
rule hid. Fix: give conference papers their conference's date.

**K2. "Certain" citations are written without the judge, and 11 of the 33 are not
certain.**
- 4 are the wrong work: R2 → a 2008 record-and-replay paper (the authors mean
  Cloudflare R2); CountSketch → "Beating CountSketch…" (the original is in the
  index); Mistral → the Llama 2 paper; FM++ → "FM Backscatter". The rule behind
  "certain" (`pipeline/auto.py`) asks only that the paper exists and was matched to
  the name; it does not ask whether the paper is the thing the sentence means.
- 7 are generic words treated as names: "delta compression" (4 times), "delta
  encoding", "element-wise difference", and the sentence "To this end, we present…".
- The other 22: 17 are the authors' own choice, 5 are reasonable alternatives (among
  them the Brotli RFC for the Brotli paper).

**K3. Citations on the paper's own claims.** 6 lines that state the paper's own
insight, finding or conclusion got 19 citations, among them two "implication" boxes
and "To this end, we present TensorDex…". An author does not cite there.

**K4. Placement.** All 188 were placed, but 9 places read badly:
- 10 citations inside the bold paragraph heading "Data Deduplication".
- 2 dropped at the end of a source line in mid-sentence. The PDF reads "stored in a
  [9] metadata database (PostgreSQL)" and "first-class citizen for [129] delta
  compression".
- 2 after a closing parenthesis instead of at the word inside it (a third one
  first counted here was right: its parenthesis belongs to the spot).
- 2 split a name. The PDF reads "Reduction-oriented FM [117]++" and "CountSketch
  [26]-based fingerprint".
- 2 on a general phrase while the named system in the same sentence stays uncited:
  the Git LFS page on "File-level hashing", the FastCDC paper on "rolling hashes".

**K5. Too many per spot, and uneven.** 11 lines carry 5 or more of our citations. One
sentence (approximate nearest neighbour search) carries 41 where the authors have 12.
The first sentence of the Background has 30 author citations (2 named tools and 28
in five clauses); we wrote the 2 named tools and nothing for the clauses.

**K6. Web-page entries in the `.bib` are not fit to print.** Of the 14:
- all 14 have no author and no year, and print "Accessed: check date." in the PDF;
- 8 have a raw reference string as their title (copied from another paper's
  reference list, with broken hyphenation such as "Ac- cessed", "Refer- ence");
- 2 addresses are wrong: Zstandard points to an unrelated PDF, and PostgreSQL has
  ".Ac-cessed" stuck to its address;
- 2 are the wrong page: S3 → "Error Responses", Qwen2.5 → the Tongyi Qianwen site;
- titles are printed in lower case ("Zipllm") because they are not protected, and the
  address is printed twice where it is also inside the title.

**K7. Paper entries that print badly, and the same work twice.**
- 3 entries list every author of a very large team: 561 (the Llama 3 paper, about
  4,500 characters, 20 times a normal entry), 216 and 198 (the two Gemma reports).
  The authors' `.bib` gives 6, 11 and 2 names for the same works. **Not a fault:
  the owner ruled on 2026-12-21 that every author must be included.**
- 15 preprint entries print surnames only ("Chen, Tworek, Jun, …"), because the
  index holds no given names for them.
- For the 23 entries that are the same work as an authors' entry: the year agrees in
  21 and the author list in 16 (the others are the large teams above, and published
  versus preprint versions).
- One paper under two keys (`shilane2012wan`, `shilane2012wanb`); Gurobi under two
  keys (`gurobipage`, `ilppage`); a conference paper and its journal version cited
  together (`gong2011iterative`, `gong2013iterative`).

**K8. Named baselines in the evaluation got nothing.** 16 lines with author citations
never became a citation spot; 11 of them are the baseline definitions written as
`\item \textbf{ZipNN~\cite{…}:}` (ZipNN, zstd, OpenZL, BitX, FM-Delta, Bit Distance,
HNSW, LSH, RandProj, Gurobi, Primal-Dual). **Cause, found by replaying the run's
sentence list against its kept work: the run never read them.** Its limit of 150
citation spots (the default then: half a spot per sentence) was reached after 212 of
the 299 sentences, and the last 87, nearly all of the evaluation section, were never
analysed. The report only said "5 citation spots were not searched".

**K9. Found, but not written.** At sentences with an uncertain spot, the authors' work
was among the unwritten suggestions for at least 10 of 41 author citations: ByteCheckpoint,
SmoothQuant, HNSW, LoRA, CountSketch, SPFresh, Jain–Vazirani, Arya et al., Beyer et
al., xxHash.

## How this compares with the score

The score of this run (author 23, linked 41, co cited 14, no evidence 42, at uncited
sentences 61, unjudged 7) stands. This review adds what a count cannot show: K1 is a
test fault that lowers the score; K2 to K4 and K6 are faults a reader of the PDF sees
at once and the score does not count at all.

## What was done about each (2026-12-21)

The owner confirmed the nine problems and set two limits: at most 7 papers per spot
and at most 15 citations in one sentence. Built and tested without any model call
(2,349 tests); the effect on a real paper is not measured until the next run.

| | Done | Not done |
|---|---|---|
| K1 | **Conference dates from DBLP.** The proceedings titles in the DBLP dump name each conference's days. `citescout index conf-dates` stores the first day in a column of its own (`conf_date`, never `pub_date`), and one shared rule uses it where no publication date is known. 255,284 of the 361,065 undated main-venue papers now have a date (16,238 of the 18,372 from 2026); ZipLLM has 2026-05-04 and passes the cutoff. | Journal papers without a date (about 106,000) still count by their year alone. The column is not in the dataset export yet. |
| K2 | **Origin check** (`pipeline/origin_check.py`): for a named system, tool or term the judge is shown the top three candidates and chooses the one that IS the reference, or none. Only a chosen paper is written. A paper the content check refused is not shown again. Built, not measured. | Its accuracy is not measured yet (one model call of about 1,500 tokens per named spot, not in the cost estimate). No separate name condition in code was added: the judge's choice replaces it. |
| K3 | Boxed takeaways are never candidates (4 sentences in this paper). The analysis prompt got one rule for a conclusion drawn from the paper's own finding. | A bare claim that is the paper's own thesis ("redundancy exists at the tensor level") cannot be told from a general claim by one sentence; the limits below cut what it gets. |
| K4 | A comment-only line no longer ends a sentence (cause of both line-end drops; 29 fragments of this paper became 14 whole sentences). A citation never splits a name, stays inside a parenthesis opened before its spot, and is not put inside a run-in heading. Replayed on the run's 188 citations: exactly the 6 bad lines change. | The two citations on a general phrase next to the named system are the analysis's choice of spot; the origin check should refuse them. |
| K5 | 7 per spot; 15 per sentence, counting what the sentence has; what is cut is listed in the report. | |
| K6 | A title is never a raw reference string; the address is cleaned; nothing false is printed about access dates; titles keep their capitals; a page from other papers' reference lists is written only when its address names the thing. | Different from what was first proposed (today's date and a check of the address): CiteScout does not open a page, so a date would claim an access that did not happen. Entries carry no access date; the report counts them. Opening each page at write time would allow both. |
| K7 | One work gets one key and one entry, also when found as two records or one site under two names. Every author stays (owner's ruling). | A conference paper and its journal version under different titles are still two entries. 15 preprint entries with surnames only: the index holds no given names for them. |
| K8 | The default limit is one spot per sentence (at most 600), and the report says how many sentences were not read. | |
| K9 | The origin check also confirms a paper the code could not verify by name (the agent's finds: HNSW, LoRA, the original CountSketch paper). Built, not measured. | Open claims left uncertain stay unwritten, by rule. |

The editors (VS Code, Overleaf) insert with their own TypeScript placement code; the
placement rules of K4 are not ported to it yet.

