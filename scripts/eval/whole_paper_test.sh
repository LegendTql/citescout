#!/bin/bash
# The whole-paper test in one command (see .claude/skills/whole-paper-test/SKILL.md).
#
#   scripts/eval/whole_paper_test.sh <Name> <cutoff YYYY-MM-DD> [options] [file.tex ...]
#
# <Name>: the paper's untouched LaTeX source is in data/eval/whole_paper/<Name>/.
# Files: paths inside the paper (e.g. sections/design.tex). None given: every
# sections/*.tex except the abstract, the conclusion and the acknowledgments.
#
# What it does, in order:
#   1. deletes data/eval/whole_paper/<Name>-test and makes it again from the original,
#      with every citation and the .bib removed and ground_truth.json written;
#      forgets what earlier runs kept for this paper                      (about 5 s)
#   2. only with --gpu: makes sure the GPU server is loaded and nobody else is on our
#      GPU. By default (the owner's choice since 2026-12-22) no GPU is used: queries
#      are embedded by the provider API set in env/config.toml (the model that built
#      the index) and the reranker runs on the CPU
#   3. runs `citescout cite` on the files (this spends money; the run prints its
#      estimate and stops by itself above its limit)
#   4. scores what was written against the authors' citations
#   5. compiles the test copy to <Name>-test/paper.pdf, so the result can be read as
#      a paper: every citation in that PDF was put there by CiteScout (seconds;
#      a paper that does not compile here only loses this step)
#
# Options:
#   --estimate    stop before the run and show its estimate (nothing is spent)
#   --check       also check that every citation site can be placed (2 s; use it
#                 after changes to the placement code or for a new paper)
#   --gpu         do step 2 (only when env/config.toml points at the GPU server)
#   --no-gpu      the default; kept so older command lines still work
#   --continue    do not rebuild: continue a run that was stopped (what it finished
#                 is kept and not paid for again)
#   --replay      reuse the model replies kept by earlier runs of this paper
#                 (<Name>-replies.sqlite): only prompts that changed are asked and
#                 paid for. Without it the run reuses nothing and keeps its replies
#                 in that file (the cost and time stay those of a first run)
#   --no-pdf      skip step 5
#   --pdf-only    only compile the test copy as it is now (no rebuild, no run)
#
# The GPU machine is described in ~/.config/citescout/gpu.env (not in the repository):
#   GPU_SSH="ssh -p <port> <user>@<host>"   GPU_DIR=<our folder there>   GPU_INDEX=<n>
# Without that file step 2 only checks that the local endpoint answers.
# Step 2 is off by default: the owner switched embedding and reranking away from the
# GPU on 2026-12-22.
set -u
cd "$(dirname "$0")/../.." || exit 2
ROOT=${WP_ROOT:-data/eval/whole_paper}
NAME=${1:-}; CUTOFF=${2:-}
[ -z "$NAME" ] || [ -z "$CUTOFF" ] && { sed -n 2,5p "$0"; exit 2; }
shift 2
ESTIMATE=0; CHECK=0; GPU=0; CONTINUE=0; PDF=1; PDF_ONLY=0; REPLAY=0; FILES=()
for a in "$@"; do
  case "$a" in
    --estimate) ESTIMATE=1 ;; --check) CHECK=1 ;; --no-gpu) GPU=0 ;; --gpu) GPU=1 ;;
    --continue) CONTINUE=1 ;; --no-pdf) PDF=0 ;; --pdf-only) PDF_ONLY=1 ;; --replay) REPLAY=1 ;;
    *) FILES+=("$a") ;;
  esac
done
SRC=$ROOT/$NAME; T=$ROOT/$NAME-test; LOG=$T.log
[ -d "$SRC" ] || { echo "no source folder $SRC"; exit 2; }
t0=$(date +%s)
cs() { uv run citescout "$@" 2> >(grep -v "Warning\|faiss.loader" >&2); }

# 5. the test copy as a PDF (pdflatex, bibtex, pdflatex twice, as a paper's Makefile
# does). The source is somebody else's: it is compiled with shell escape off.
build_pdf() {
  command -v pdflatex > /dev/null || { echo "PDF: pdflatex is not installed"; return; }
  local main blog
  main=$(grep -l '\\documentclass' "$T"/*.tex 2> /dev/null | head -1)
  [ -n "$main" ] || { echo "PDF: no main .tex file found in $T"; return; }
  main=$(basename "$main" .tex); blog=$T.pdf.log
  local tex="pdflatex -interaction=nonstopmode -halt-on-error -no-shell-escape -jobname=paper $main"
  ( cd "$T" && $tex && { bibtex paper; $tex && $tex; } ) > "$blog" 2>&1
  local ok=$?
  ( cd "$T" && rm -f paper.aux paper.bbl paper.blg paper.log paper.out )
  if [ $ok -eq 0 ] && [ -f "$T/paper.pdf" ]; then
    echo "PDF: $T/paper.pdf ($(pdfinfo "$T/paper.pdf" 2> /dev/null | awk '/^Pages/{print $2}') pages)"
  else
    echo "PDF: did not compile ($(grep -m1 -E '^! ' "$blog" | cut -c1-90)); see $blog"
  fi
}
if [ "$PDF_ONLY" = 1 ]; then
  [ -d "$T" ] || { echo "no test copy $T"; exit 2; }
  build_pdf; exit 0
fi

# 1. a clean test copy, nothing kept from earlier runs
if [ "$CONTINUE" = 1 ]; then
  [ -d "$T" ] || { echo "nothing to continue: $T does not exist"; exit 2; }
  echo "continuing the stopped run in $T"
else
  rm -rf "$T" "$LOG"
  cs eval whole-prep "$SRC" "$T" | tail -2 || exit 1
  cs session clear "$T" > /dev/null
fi
[ "$CHECK" = 1 ] && { cs eval place-check "$T" | head -1; }
if [ ${#FILES[@]} -eq 0 ]; then
  for f in "$T"/sections/*.tex; do
    case "$(basename "$f")" in abstract*|conclusion*|acknowledg*|appendix*) ;; *) FILES+=("${f#"$T"/}") ;; esac
  done
fi
[ ${#FILES[@]} -eq 0 ] && { echo "no files to run on: name them"; exit 2; }
PATHS=(); for f in "${FILES[@]}"; do PATHS+=("$T/$f"); done

# 2. the GPU server (only with --gpu): loaded, and nobody else on our GPU
[ "$GPU" = 1 ] || echo "no GPU: queries embedded by the provider API in env/config.toml, reranker on the CPU"
if [ "$GPU" = 1 ]; then
  CFG=${XDG_CONFIG_HOME:-$HOME/.config}/citescout/gpu.env
  up() { curl -s -m 3 -o /dev/null http://127.0.0.1:8090/v1/models; }
  if [ -f "$CFG" ]; then
    . "$CFG"
    # who else is on our GPU, and is our server running ("[u]vicorn": the pattern
    # must not match this very command line)
    state=$($GPU_SSH -o BatchMode=yes -o ConnectTimeout=10 "
      u=\$(nvidia-smi --query-gpu=index,uuid --format=csv,noheader | awk -F', ' '\$1==$GPU_INDEX{print \$2}')
      for p in \$(nvidia-smi --query-compute-apps=gpu_uuid,pid --format=csv,noheader | awk -F', ' -v u=\"\$u\" '\$1==u{print \$2}'); do
        o=\$(ps -o user= -p \$p | tr -d ' '); [ \"\$o\" != \"\$(id -un)\" ] && echo \$o
      done | sort -u | tr '\n' ' '
      pgrep -u \"\$(id -un)\" -f '[u]vicorn emb_server' > /dev/null && echo SERVER_UP" < /dev/null)
    others=${state/SERVER_UP/}; others=${others// /}
    if [ -n "$others" ]; then
      echo "GPU $GPU_INDEX is in use by $others: left alone. This run embeds queries through the fallback API and reranks on the CPU."
      GPU=0
    elif [[ "$state" != *SERVER_UP* ]]; then
      echo "GPU $GPU_INDEX is free; loading our server (about 2 min)"
      # one simple command with its own redirections, so the connection closes
      $GPU_SSH -o BatchMode=yes "cd $GPU_DIR; setsid nohup bash $GPU_DIR/serve_emb.sh > $GPU_DIR/logs/serve_emb.out 2>&1 < /dev/null &" < /dev/null
    fi
    if [ "$GPU" = 1 ] && ! up; then  # the tunnel to the server, when it is not there yet
      pgrep -f "ssh .*-L 127.0.0.1:8090:127.0.0.1:8090" > /dev/null ||
        $GPU_SSH -f -N -o BatchMode=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 \
          -L 127.0.0.1:8090:127.0.0.1:8090 < /dev/null
      for _ in $(seq 1 60); do up && break; sleep 3; done
    fi
  fi
  if [ "$GPU" = 1 ]; then
    up && echo "GPU server: loaded" ||
      echo "GPU server: does not answer. This run embeds queries through the fallback API and reranks on the CPU."
  fi
fi
echo "ready in $(( $(date +%s) - t0 )) s: ${#FILES[@]} files (${FILES[*]})"

if [ "$ESTIMATE" = 1 ]; then
  cs cite "${PATHS[@]}" --no-cache --before "$CUTOFF" < /dev/null 2>&1 | grep -E "sentences|Cost"
  exit 0
fi

# 3. the run
# (a continued run adds to the log of the part before it)
[ "$CONTINUE" = 1 ] && [ -f "$LOG" ] && echo "--- continued ---" >> "$LOG" || : > "$LOG"
{ date '+started %m-%d %H:%M:%S'; git rev-parse --short HEAD; } >> "$LOG"
# the model replies: kept by a first run, reused by a replay (see --replay)
REPLIES=$(realpath -m "$ROOT/$NAME-replies.sqlite")
if [ "$REPLAY" = 1 ]; then
  [ -f "$REPLIES" ] || { echo "no kept replies for $NAME ($REPLIES): run it once without --replay"; exit 2; }
  RMODE=(--replay "$REPLIES"); echo "replay: reusing the model replies in $REPLIES" >> "$LOG"
else
  RMODE=(--record "$REPLIES"); echo "first run: nothing reused; replies kept in $REPLIES" >> "$LOG"
fi
[ -n "$(git status --porcelain -- src)" ] && echo "note: src/ has changes not committed" >> "$LOG"
# a fixed hash seed: the order of Python sets (ties between equal scores) is then the
# same in every run, so a replay of a recorded run finds the same candidates
PYTHONHASHSEED=0 uv run citescout cite "${PATHS[@]}" --yes --no-cache --before "$CUTOFF" "${RMODE[@]}" >> "$LOG" 2>&1
code=$?
{ echo "citescout exit $code"; date '+ended %H:%M:%S'; } >> "$LOG"
grep -v "Warning\|faiss.loader" "$LOG" | tail -12 | cut -c1-200
[ $code -eq 0 ] || { echo "the run did not finish (exit $code): see $LOG; the same command again continues it only if you run 'citescout cite' yourself, this script starts clean"; exit $code; }

# 4. the score
if grep -q "sentences were not read" "$T/.citescout/report.md" 2>/dev/null; then
  echo "WARNING: the run did not read the whole paper (spot limit reached):"
  grep "sentences were not read" "$T/.citescout/report.md" | cut -c1-200
  echo "The score below covers only the part that was read."
fi
# every citation's verdict is kept next to the run (.citescout/ is not part of the paper)
cs eval cite-score "$T" --json "$T/.citescout/cite-score.json"
[ "$PDF" = 1 ] && build_pdf
