"""Fill papers.pdf_url for USENIX papers from their OpenAlex record (ops script)."""
import json, os, sqlite3, sys, time, urllib.parse, urllib.request
db = sqlite3.connect(sys.argv[1], timeout=120)
key = os.environ["OPENALEX_API_KEY"]
rows = db.execute("""select id, openalex_id from papers where ee like '%usenix.org%' and doi is null
    and main_track=1 and openalex_id is not null and pdf_url is null""").fetchall()
print(len(rows), "papers to look up", flush=True)
found = 0
for i in range(0, len(rows), 50):
    chunk = rows[i:i+50]
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode({"filter": "openalex_id:" + "|".join(w for _, w in chunk), "per-page": 50, "select": "id,best_oa_location,primary_location,locations", "api_key": key})
    for attempt in range(5):
        try:
            data = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "citescout-index"}), timeout=60)); break
        except Exception as e:
            time.sleep(2 ** attempt); data = None
    if not data: print("batch failed", i, flush=True); continue
    pdfs = {}
    for w in data["results"]:
        locs = [w.get("best_oa_location"), w.get("primary_location")] + (w.get("locations") or [])
        cands = [l.get("pdf_url") for l in locs if l and l.get("pdf_url")]
        pick = next((u for u in cands if "usenix.org" in u), None) or (cands[0] if cands else None)
        if pick: pdfs[w["id"].rsplit("/", 1)[-1]] = pick
    for pid, wid in chunk:
        if wid in pdfs:
            db.execute("update papers set pdf_url=? where id=? and pdf_url is null", (pdfs[wid], pid)); found += 1
    db.commit()
print("pdf_url filled:", found)
