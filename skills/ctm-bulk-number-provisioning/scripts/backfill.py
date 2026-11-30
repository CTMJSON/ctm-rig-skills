#!/usr/bin/env python3
"""Buy carrier-A numbers for blank rows and fully configure each one.

Column layout (0-based) - matches the ServiceMaster sheet:
  0 CTM Account Number    1 Tracking Source Name   2 Area Code
  3 Description           4 Receiving Number       5 Target Number
  6 location_name         7 Tracking ID  8 Number  9 Receiving ID
 10 Link Code            11 Source ID    12 Source Code
 13 Name Updated         14 Update Code

Safe to re-run: rows with a tracking id (col 7) are skipped.
"""
import csv, collections, argparse, sys, time, os
import config
import provision as prov

SHEET = config.SHEET
TF = config.TOLLFREE

ap = argparse.ArgumentParser()
ap.add_argument("--max-per-code", type=int, default=0)
ap.add_argument("--codes", default="")
ap.add_argument("--dry-run", action="store_true")
args = ap.parse_args()

rows = list(csv.reader(open(SHEET, newline='', encoding='utf-8-sig')))
hdr, body = rows[0], rows[1:]
for col, title in ((9, "Receiving Number ID"), (10, "Link Response Code"),
                   (11, "Tracking Source ID"), (12, "Source API Response"),
                   (13, "Name Updated"), (14, "Update API Response")):
    if len(hdr) <= col:
        hdr.append(title)
for r in body:
    while len(r) < 15:
        r.append("")

only = {c.strip() for c in args.codes.split(",") if c.strip()}
blanks = [r for r in body if not r[7].strip() and r[2].strip() and r[2].strip() not in TF]
if only:
    blanks = [r for r in blanks if r[2].strip() in only]
byac = collections.defaultdict(list)
for r in blanks:
    byac[r[2].strip()].append(r)

print(f"blank rows: {len(blanks)} across {len(byac)} codes", flush=True)
if args.dry_run:
    for ac in sorted(byac, key=lambda k: -len(byac[k])):
        print(f"  {ac}: need {len(byac[ac])}, carrier-A {len(prov.ctm_buy.search_ac(ac))}")
    raise SystemExit(0)

sources = prov.load_sources()
total = configured = 0
partial = []
t0 = time.time()
for ac in sorted(byac, key=lambda k: -len(byac[k])):
    stock = prov.ctm_buy.search_ac(ac)
    if not stock:
        time.sleep(2)
        stock = prov.ctm_buy.search_ac(ac)   # inventory appears mid-run; retry once
    if not stock:
        continue
    bought_here = 0
    for r in byac[ac]:
        if args.max_per_code and bought_here >= args.max_per_code:
            break
        if not stock:
            stock = prov.ctm_buy.search_ac(ac)
            if not stock:
                break
        pn = stock.pop(0)
        row = {"b": r[1].strip(), "d": r[3].strip(), "e": r[4].strip(), "g": r[6].strip()}

        def persist(tpn, num, _r=r):
            _r[7] = tpn; _r[8] = num
            csv.writer(open(SHEET, "w", newline='', encoding='utf-8')).writerows([hdr] + body)

        ok, tpn, num, res = prov.buy_and_configure(pn, row, on_purchase=persist)
        if not ok:
            print(f"  {ac} {r[3]}: BUY FAILED {res.get('error')}", flush=True)
            continue
        bought_here += 1; total += 1
        r[7], r[8] = tpn, num
        r[9] = res.get("rn") or ""
        r[10] = "200" if res.get("rn") else ""
        r[11] = res.get("source") or ""
        r[12] = "200" if res.get("source_link") in ("set", "already_set") else ""
        r[13] = "YES" if res.get("details") == "ok" else ""
        r[14] = "200" if res.get("details") == "ok" else ""
        if res.get("errors"):
            partial.append({"row": r[3], "num": num, "errors": res["errors"]})
        else:
            configured += 1
        csv.writer(open(SHEET, "w", newline='', encoding='utf-8')).writerows([hdr] + body)
        print(f"  {ac} {r[3]} -> {num} [{'OK' if not res.get('errors') else res['errors']}]", flush=True)

csv.writer(open(SHEET, "w", newline='', encoding='utf-8')).writerows([hdr] + body)
still = [r for r in body if not r[7].strip() and r[2].strip() not in TF]
print(f"\n=== purchased={total} fully_configured={configured} partial={len(partial)} "
      f"({time.time()-t0:.0f}s) ===")
print("remaining blanks:", len(still),
      collections.Counter(r[2].strip() for r in still).most_common())
if partial:
    print("PARTIAL (need manual finish):", partial[:10])
