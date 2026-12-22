# Topic-claim benchmark

Cases live in `tests/regression/bench/*.json` (`input`, `papers` with exact published
`title`, optional short `name`, `venue`, `year`). Matching uses `title_key`.

    uv run python scripts/bench/run_bench.py --cases tests/regression/bench \
        --modes pipeline agent --k 10 [--config PATH] [--out DIR] [--dry-run]

One `Deps` is built for the whole run; a case that hits `max_paid_claims` is recorded as an
error row and the run continues. Output goes to `--out` (default
`data/bench/<UTC timestamp>/`, gitignored): `results.json` (per case x mode: recall@k, rank of
every expected paper, tokens, seconds, stop reason, returned titles) and `summary.md`.
Record before/after tables in `docs/superpowers/decisions/`. `--dry-run` lists cases
without calling any model. Real runs spend tokens; do not run them in CI.
