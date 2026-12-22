#!/bin/bash
# Full regression on the real overleaf.com: a fresh copy of the test project, then every walkthrough.
cd "$(dirname "$0")" && mkdir -p out && chmod 700 out && : > out/regress.log
# every line is passed through a filter that removes the session cookie, whatever prints it
redact() { sed -u -E 's/overleaf_session2=[^; ]+/overleaf_session2=<redacted>/g; s/s%3A[A-Za-z0-9_.%-]{20,}/<redacted>/g'; }
run() { echo "=== $1" >> out/regress.log; timeout "$2" node "$1" 2>&1 | redact >> out/regress.log; echo "exit ${PIPESTATUS[0]} ($1)" >> out/regress.log; }
run upload_project.mjs 300
for w in walk2.mjs walk3.mjs walk3b.mjs walk4.mjs walk5.mjs walk6.mjs; do run $w 2400; done
grep -E "^(===|PASS|FAIL|exit)" out/regress.log | sed 's/[0-9a-f]\{24\}/<id>/g' | cut -c1-330
echo; echo "PASS: $(grep -c '^PASS' out/regress.log)  FAIL: $(grep -c '^FAIL' out/regress.log)"
