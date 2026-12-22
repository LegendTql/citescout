"""Fill missing abstracts for the priority set from Crossref /works/{doi} (ops script, 8 workers)."""
import html, json, re, sqlite3, sys, time, urllib.parse, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
db = sqlite3.connect(sys.argv[1], timeout=120)
if "cr_abs_status" not in {r[1] for r in db.execute("PRAGMA table_info(papers)")}:
    db.execute("ALTER TABLE papers ADD COLUMN cr_abs_status TEXT"); db.commit()
rows = db.execute("""select id, doi from papers where main_track=1 and non_paper=0 and abstract is null and doi is not null
  and cr_abs_status is null and ccf_tier in ('A','B') and area in ('arch','network','se','db','security')
  order by ccf_tier, year desc""").fetchall()
print(f"{len(rows):,} papers to try", flush=True)
UA = {"User-Agent": "citescout-index/0.1 (open-source citation tool)"}
def clean(a):
    a = re.sub(r"<[^>]+>", " ", a); a = html.unescape(a); a = re.sub(r"\s+", " ", a).strip()
    return re.sub(r"^(abstract|summary)[:.\s]+", "", a, flags=re.I) or None
def fetch(row):
    pid, doi = row
    url = "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="")
    for attempt in range(5):
        try:
            m = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))["message"]
            a = m.get("abstract"); return pid, ("ok", clean(a)) if a else ("none", None)
        except urllib.error.HTTPError as e:
            if e.code == 404: return pid, ("notfound", None)
            time.sleep(2 ** attempt)
        except Exception:
            time.sleep(2 ** attempt)
    return pid, ("error", None)
got = done = 0; t0 = time.time()
with ThreadPoolExecutor(8) as pool:
    for i in range(0, len(rows), 400):
        results = list(pool.map(fetch, rows[i:i+400]))  # fetch first, then one short write transaction
        for pid, (st, ab) in results:
            if st == "error":
                continue  # left NULL for a later retry
            if ab and len(ab) > 40:
                db.execute("update papers set abstract=?, abstract_src='crossref', cr_abs_status='ok' where id=? and abstract is null", (ab, pid)); got += 1
            else:
                db.execute("update papers set cr_abs_status=? where id=?", (st if st != "ok" else "short", pid))
        db.commit(); done = min(i + 400, len(rows))
        print(f"{done:,}/{len(rows):,} tried  abstracts {got:,} ({100*got/max(done,1):.0f}%)  {done/(time.time()-t0):.1f}/s", flush=True)
