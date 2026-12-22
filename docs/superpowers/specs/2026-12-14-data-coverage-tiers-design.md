# Data coverage: PACM-format CCF venues, a workshop tier, an arXiv preprint tier (design)

Date: 2026-12-14. Status: proposed. Approved direction from the user: "add the arXiv CS papers and the DBLP systems workshops to the index as a separate preprint/workshop tier"; "now you can use GPU1".

## Why
The user's review of `correctness_check.xlsx` found 15 unique real papers that the authors cited but we could not find:
- **8 are outside our index:** arXiv preprints (SLOs-Serve, BestServe, One Queue, BPF-oF, BPF-DB, Telepathic Datacenters) and workshop papers (SnapBPF at HotStorage '25).
- **3 are matching misses:** Eden and M5 lost their "System:" prefix in GROBID; Shinjuku has "𝜇" where we store "μ".
- **4 are nowhere in our data.**

While checking, a larger gap showed up. Since 2023, CCF-A conferences publish in ACM's journal-style proceedings, and our CCF table does not map them:

| DBLP prefix | Conference | DBLP records | Index today |
|---|---|---|---|
| `journals/pacmmod` | SIGMOD | 1,160 | missing |
| `journals/pacmse` | FSE | 575 | missing |
| `journals/pomacs` | SIGMETRICS | 511 | missing |
| `journals/pacmnet` | CoNEXT | 144 | missing |
| `journals/pacmpl` | PLDI / POPL / OOPSLA / ICFP | 2,456 | present, but as "PACM PL", CCF-C journal |

This is why SIGMOD shows only 68–168 papers a year from 2023 on (the industry and demo tracks).

## Goals
1. **PACM venues:** recent SIGMOD, FSE, SIGMETRICS, CoNEXT, PLDI, POPL and OOPSLA papers are in the index under their conference's CCF tier, area and kind, with abstracts and references.
2. **Workshop tier:** the non-CCF systems workshops from DBLP are searchable as tier `workshop`.
3. **Preprint tier:** arXiv CS papers (1.08M records with abstracts, already downloaded in `data/arxiv/`) are searchable as tier `preprint`. Duplicates of index papers are dropped.
4. **Matching fixes:**
   - NFKC/Unicode normalisation in `title_key`;
   - a title equal to the after-colon part of an index title (≥ 20 key characters) matches;
   - leading author lists are stripped from GROBID titles before matching.
5. **Vector search back on**, served from GPU 1. New rows are embedded with the same Qwen3-Embedding-8B model.
6. **Re-measure** with the extra tiers on and off.

## Non-goals
- No new crawls of publisher sites. Abstracts for workshop and PACM rows come from OpenAlex (key available, small volume).
- The existing co-located CCF workshop rows (`main_track = 0`, 92k) stay excluded.
- No change to the existence gate, judge or evidence rules.

## Anti-goals
- A preprint or workshop paper must never outrank an equally relevant CCF-A/B paper only because the tier is new. They get `ccf_tier` NULL (0 in ranking) and venue kind `preprint` / `workshop` (0 in ranking).
- No evaluation leak through arXiv twins of the evaluated paper (see Constraints).

## Approach (my calls, the user can override)
- **Tier column:**
  - `papers.tier TEXT`: `'ccf'` for every existing main-track row, `'workshop'`, `'preprint'`.
  - One shared SQL predicate decides what is searchable (FTS, vectors, hybrid search, `index stats`): `(main_track = 1 OR tier IN (<enabled extra tiers>)) AND COALESCE(non_paper, 0) = 0`.
  - `IndexConfig.extra_tiers: list[str] = ["workshop", "preprint"]`.
  - `AblationConfig.use_extra_tiers: bool = True`.
  - New eval presets `A6-ccfonly` and `B-agent-ccfonly`.
  - Graph citing edges stay main-track only. Preprints have no reference lists; workshop papers may get them from OpenAlex.
- **PACM mapping:**
  - CCF table rows for `journals/pacmmod` → SIGMOD, `journals/pacmse` → FSE, `journals/pomacs` → SIGMETRICS and `journals/pacmnet` → CoNEXT, each with that conference's tier, area and kind (`conference`).
  - `journals/pacmpl` is split by the DBLP `number` field: PLDI/POPL/OOPSLA(1|2) → tier A, ICFP → B, all `conference`, area `se`.
  - Rebuilt with `index build` (upsert), then `enrich-openalex`, `resolve`, `graph` and `fts`.
- **Workshops:** DBLP prefixes `conf/hotnets, conf/hotos, conf/hotstorage, conf/hotcloud, conf/apsys, conf/apnet, conf/hotedge, conf/ebpf, conf/plos, conf/hotcarbon, conf/hotpower, conf/hoti`, about 3,000 records. `venue_abbr` comes from the prefix, and `kind` is `workshop`. Abstracts come from OpenAlex by DOI.
- **arXiv:**
  - New rows get `dblp_key = "arxiv:<id>"`, `type = kind = 'preprint'`, `venue_abbr = 'arXiv'`, `pub_date` = the record's `created` date, `abstract_src = 'arxiv'`, `arxiv_id`, `doi` when present, and `main_track = 0`.
  - A record is skipped when its arXiv id, DOI or `norm_title` already belongs to an index row. The index row then gets the `arxiv_id` if it lacks one.
  - After import, `resolve` links references (DOI / arXiv id / title) to the new rows, so preprints gain in-field citations and co-citation.
- **Vectors:**
  - `emb_server` restarts on GPU 1 (`CUDA_VISIBLE_DEVICES=1`), behind the SSH tunnel on port 8090 as before.
  - `embed_papers` uses the shared predicate, so new rows are appended to `vectors-qwen3-8b`.
  - About 1.1M new rows at about 25 papers/s is roughly 12 h in the background, with the CCF rows (PACM, about 4.8k) first.
  - `use_vectors` goes back to true only after the current re-measurement finishes, so its arms stay comparable.

## Constraints
- **Evaluation:** `published_before` applies to the new rows through `pub_date` / `year`.
- **arXiv twins:** an evaluated paper's arXiv twin has the same title key in nearly all cases and is removed by `exclude_keys`. The runner also adds the twin's node to `exclude` when the title key matches a preprint row.
- **Storage:** about 0.5 GB of extra SQLite on `/mnt/disk2` and about 2.2 GB of vectors; there is 328 GB free. On the GPU server, only the existing 16 GB folder is used, below the 30 GB limit.
- **GPU:** GPU 1 only. The embedding server is stopped again when the user asks.
- **Tests:** offline, as before.

## Left to the builder
Batch sizes, index names, and how `resolve` is re-run incrementally.
