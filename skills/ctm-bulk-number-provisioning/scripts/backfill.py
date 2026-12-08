#!/usr/bin/env python3
"""Buy carrier-A numbers for blank rows and fully configure each one.

Column layout (0-based):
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
ap.add_argument("--create-source", action="store_true",
                help="Create a tracking source when the sheet name has no exact match.")
ap.add_argument("--retry", action="store_true",
                help="Keep polling dry codes instead of exiting after one pass.")
ap.add_argument("--interval", type=int, default=7200,
                help="Seconds between passes with --retry (default 2 hours).")
ap.add_argument("--deadline", default="",
                help="Stop with --retry at this local time, format 'YYYY-MM-DD HH:MM'.")
args = ap.parse_args()

if not SHEET:
    raise SystemExit("Set CTM_SHEET to an absolute path outside ~/Downloads.")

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


def save():
    csv.writer(open(SHEET, "w", newline='', encoding='utf-8')).writerows([hdr] + body)


print(f"blank rows: {len(blanks)} across {len(byac)} codes", flush=True)

# Sources are resolved once, by exact name. Creating one is an explicit opt-in:
# it is a real change to a customer account.
missing = sorted({r[1].strip() for r in body
                  if not r[7].strip() and r[1].strip()
                  and r[1].strip().lower() not in prov.load_sources()})
if missing:
    print(f"sources with no exact match: {missing}", flush=True)
    if not args.create_source:
        print("  rows needing them will be reported, not guessed. "
              "Pass --create-source to create them.", flush=True)

if args.dry_run:
    for ac in sorted(byac, key=lambda k: -len(byac[k])):
        print(f"  {ac}: need {len(byac[ac])}, carrier-A {len(prov.ctm_buy.search_ac(ac))}")
    raise SystemExit(0)


def one_pass():
    total = configured = 0
    partial, dry = [], []
    t0 = time.time()
    for ac in sorted(byac, key=lambda k: -len(byac[k])):
        stock = prov.ctm_buy.search_ac(ac)
        if not stock:
            time.sleep(2)
            stock = prov.ctm_buy.search_ac(ac)   # inventory appears mid-run; retry once
        if not stock:
            dry.append(ac)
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
            row = {"b": r[1].strip(), "d": r[3].strip(), "e": r[4].strip(),
                   "g": r[6].strip()}

            def persist(tpn, num, _r=r):
                _r[7] = tpn; _r[8] = num
                save()

            ok, tpn, num, res = prov.buy_and_configure(
                pn, row, on_purchase=persist, source_id="twilio")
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
            save()
            print(f"  {ac} {r[3]} -> {num} "
                  f"[{'OK' if not res.get('errors') else res['errors']}]", flush=True)
    save()
    still = [r for r in body if not r[7].strip() and r[2].strip() not in TF]
    print(f"\n=== purchased={total} fully_configured={configured} "
          f"partial={len(partial)} ({time.time()-t0:.0f}s) ===")
    print("remaining blanks:", len(still),
          collections.Counter(r[2].strip() for r in still).most_common())
    if partial:
        print("PARTIAL (need manual finish):", partial[:10])
    return total, dry


while True:
    _, dry = one_pass()
    if not args.retry or not dry:
        break
    if args.deadline:
        from datetime import datetime
        if datetime.now() > datetime.strptime(args.deadline, "%Y-%m-%d %H:%M"):
            print("deadline reached; stopping with blank rows:", dry, flush=True)
            break
    print(f"no carrier-A stock for {dry}; sleeping {args.interval}s", flush=True)
    time.sleep(args.interval)
