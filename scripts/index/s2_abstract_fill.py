"""Fill missing abstracts for the priority set from Semantic Scholar /paper/batch by DOI (ops script).
Usage: s2_abstract_fill.py DB [--limit-batches N] [--interval S]"""
import json, os, sqlite3, sys, time, urllib.request, urllib.error
db = sqlite3.connect(sys.argv[1], timeout=120)
limit = int(sys.argv[sys.argv.index("--limit-batches") + 1]) if "--limit-batches" in sys.argv else 0
interval = float(sys.argv[sys.argv.index("--interval") + 1]) if "--interval" in sys.argv else 5.0
key = os.environ["S2_API_KEY"]
cols = {r[1] for r in db.execute("PRAGMA table_info(papers)")}
if "s2_abs_status" not in cols:
    db.execute("ALTER TABLE papers ADD COLUMN s2_abs_status TEXT"); db.commit()
rows = db.execute("""select id, doi from papers where main_track=1 and non_paper=0 and abstract is null and doi is not null
  and s2_abs_status is null and ccf_tier in ('A','B') and area in ('arch','network','se','db','security')
  order by ccf_tier, year desc""").fetchall()
print(f"{len(rows):,} papers to try", flush=True)
url = "https://api.semanticscholar.org/graph/v1/paper/batch?fields=abstract,externalIds"
got = done = 0; last = 0.0
for b in range(0, len(rows), 500):
    if limit and b // 500 >= limit: break
    chunk = rows[b:b+500]
    body = json.dumps({"ids": [f"DOI:{d}" for _, d in chunk]}).encode()
    delay = 5.0
    for attempt in range(12):
        wait = interval - (time.time() - last)
        if wait > 0: time.sleep(wait)
        last = time.time()
        try:
            req = urllib.request.Request(url, data=body, method="POST", headers={"x-api-key": key, "Content-Type": "application/json"})
            data = json.load(urllib.request.urlopen(req, timeout=120)); break
        except urllib.error.HTTPError as e:
            if e.code in (401, 403): sys.exit(f"Semantic Scholar HTTP {e.code}")
            time.sleep(delay); delay = min(delay * 2, 120)
        except Exception:
            time.sleep(delay); delay = min(delay * 2, 120)
    else:
        print("batch failed after retries; stopping", flush=True); break
    for (pid, doi), item in zip(chunk, data):
        ab = (item or {}).get("abstract")
        if ab and ab.strip():
            db.execute("update papers set abstract=?, abstract_src='s2', s2_abs_status='ok' where id=? and abstract is null", (ab.strip(), pid)); got += 1
        else:
            db.execute("update papers set s2_abs_status=? where id=?", ("none" if item else "notfound", pid))
    db.commit(); done += len(chunk)
    print(f"{done:,}/{len(rows):,} tried  abstracts {got:,} ({100*got/done:.0f}%)", flush=True)
