#!/usr/bin/env python3
"""Adopt numbers that exist in CTM but are missing from the sheet.

Usage: reconcile_orphans.py [--dry-run]
Matches each orphan to a blank row by area code, then runs the configure chain.
"""
import csv, sys
import config, provision as prov

TF = config.TOLLFREE
DRY = "--dry-run" in sys.argv
rows = list(csv.reader(open(config.SHEET, newline='', encoding='utf-8-sig')))
hdr, body = rows[0], rows[1:]
for r in body:
    while len(r) < 15: r.append("")

sheet_tpns = {r[7].strip() for r in body if r[7].strip()}
sheet_nums = {prov.ten(r[8]) for r in body if r[8].strip()}

# collect all account numbers (100 rows per page; follow next_page)
acct = prov.page_all("numbers", "numbers")

orphans = [n for n in acct if n["id"] not in sheet_tpns]
print(f"account={len(acct)} sheet={len(sheet_tpns)} orphans={len(orphans)}")
for n in orphans:
    print("   ", n.get("formatted"), n.get("number"))

plan = []
for n in orphans:
    num = n.get("number", "")
    if prov.ten(num) in sheet_nums: continue
    ac = prov.ten(num)[:3]
    cand = [r for r in body if not r[7].strip() and r[2].strip() == ac and r[2].strip() not in TF]
    if not cand:
        print(f"  {num}: no blank row for {ac} - release it or assign manually")
        continue
    plan.append((n, cand[0]))

if DRY:
    for n, row in plan:
        print(f"  WOULD adopt {n.get('number')} -> {row[3]}")
    raise SystemExit(0)

for n, row in plan:
    row[7], row[8] = n["id"], n["number"]
    csv.writer(open(config.SHEET, "w", newline='', encoding='utf-8')).writerows([hdr] + body)
    res = prov.configure(n["id"], row[4].strip(), row[1].strip(), row[3].strip(), row[6].strip())
    row[9] = res.get("rn") or ""
    row[10] = "200" if res.get("rn") else ""
    row[11] = res.get("source") or ""
    row[12] = "200" if res.get("source_link") in ("set", "already_set") else ""
    row[13] = "YES" if res.get("details") == "ok" else ""
    row[14] = "200" if res.get("details") == "ok" else ""
    csv.writer(open(config.SHEET, "w", newline='', encoding='utf-8')).writerows([hdr] + body)
    print(f"  adopted {n.get('number')} -> {row[3]}: {res.get('errors') or 'OK'}")
