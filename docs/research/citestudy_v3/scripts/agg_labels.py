import json, glob, collections, sys
rows=[]
for f in sorted(glob.glob("out/group_*_labels.jsonl")):
    for ln in open(f):
        ln=ln.strip()
        if ln:
            try: r=json.loads(ln); r["_g"]=f.split("_")[1]; rows.append(r)
            except Exception: pass
print(f"labels: {len(rows)} from {len(set(r['_g'] for r in rows))} analysts, {len(set(r['paper'] for r in rows))} papers")
sec=lambda r: "intro" if str(r["id"]).startswith("I") else "background"
for part in ("intro","background"):
    rs=[r for r in rows if sec(r)==part]
    print(f"\n== {part}: {len(rs)} sentences, {sum(bool(r['cited']) for r in rs)} cited")
    by=collections.defaultdict(list)
    for r in rs: by[r.get("role","?")].append(r)
    print(f"   {'role':10} {'n':>5} {'cited':>6} {'share':>6} {'works/cited':>11} {'uncited but expected':>21}")
    for role,lst in sorted(by.items(), key=lambda x:-len(x[1])):
        c=[r for r in lst if r["cited"]]; nw=[r.get("n") or 0 for r in c]
        exp=sum(1 for r in lst if not r["cited"] and str(r.get("expected","")).lower()=="yes")
        print(f"   {role:10} {len(lst):5} {len(c):6} {len(c)/len(lst):6.0%} {sum(nw)/max(1,len(c)):11.1f} {exp:21}")
    print("   why cited:", dict(collections.Counter(r.get("why") for r in rs if r["cited"]).most_common()))
    print("   why not:  ", dict(collections.Counter(r.get("why") for r in rs if not r["cited"]).most_common()))
