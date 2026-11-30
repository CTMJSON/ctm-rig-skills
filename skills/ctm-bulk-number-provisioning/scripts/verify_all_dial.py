#!/usr/bin/env python3
"""Audit every number in the sheet for duplicate/missing dial entries."""
import csv, json, collections
import config, provision as prov

body = list(csv.reader(open(config.SHEET, newline='', encoding='utf-8-sig')))[1:]
live = [r for r in body if r[7].strip()]
dist = collections.Counter(); bad = []
for i, r in enumerate(live, 1):
    d = prov.current_state(r[7])
    dl = prov.dial_ids(d)
    dist[len(dl)] += 1
    if len(dl) != 1:
        bad.append({"description": r[3], "tpn": r[7], "dial_count": len(dl),
                    "receiving_id_col_J": r[9].strip()})
    if i % 200 == 0:
        print(f"  scanned {i}/{len(live)}", flush=True)
print("dial distribution:", dict(sorted(dist.items())))
print("numbers not at exactly 1 dial:", len(bad))
if bad:
    json.dump(bad, open("duplicates.json", "w"), indent=1)
    print("details -> duplicates.json (clear these in the CTM UI)")
