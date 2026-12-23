#!/usr/bin/env bash
# fetch arXiv HTML renderings, one request every 16 s (robots.txt: Crawl-delay 15; /html allowed)
cd "$(git rev-parse --show-toplevel)/data/citestudy_v3"
python3 -c "import json; [print(p['arxiv']) for p in json.load(open('papers.json')) if not p['title'].startswith('Poster')]" > ids.txt
while read -r id; do
  [ -s "html/$id.html" ] && continue
  code=$(curl -s -L -m 60 -A "citescout-research/0.1 (academic citation study)" -o "html/$id.html" -w "%{http_code}" "https://arxiv.org/html/$id")
  echo "$id $code $(stat -c %s html/$id.html 2>/dev/null)"
  [ "$code" = "200" ] || rm -f "html/$id.html"
  sleep 16
done < ids.txt
echo done
