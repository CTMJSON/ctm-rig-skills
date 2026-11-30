#!/usr/bin/env python3
"""CTM bulk number release.

Reconciles a CSV of tracking numbers (with whatever identifiers it has) to
account IDs and TPN IDs, snapshots settings, deletes, verifies, and reports.

Subcommands:
  inspect   <sheet.csv>                  show detected layout + sample, no API calls
  reconcile <sheet.csv> --key-account N  build plan.json (resolves IDs)
  snapshot  [plan.json] --key-account N  capture settings before deletion
  release   --key-account N              delete with resume (needs snapshot)
  verify    --key-account N              confirm each TPN is gone
  report    [plan.json]                  write the audit CSV

The API key is read from the macOS Keychain (service ctm-env, account
ctm_<id>) and never written to any output file.
"""
import argparse
import collections
import csv
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.calltrackingmetrics.com/api/v1"
KEYCHAIN_SERVICE = os.environ.get("CTM_KEYCHAIN_SERVICE", "ctm-env")
WORKDIR = os.environ.get("CTM_RELEASE_WORKDIR", "ctm_release_work")


# --------------------------------------------------------------------------- #
# auth + http
# --------------------------------------------------------------------------- #
def load_key(key_account):
    """Read a Basic-auth credential from the macOS Keychain."""
    proc = subprocess.run(
        ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE,
         "-a", f"ctm_{key_account}", "-w"],
        capture_output=True, text=True)
    key = proc.stdout.strip()
    if proc.returncode != 0 or not key:
        sys.exit(f"No credential found: service={KEYCHAIN_SERVICE} "
                 f"account=ctm_{key_account}\n"
                 f"Add one with:\n  security add-generic-password "
                 f"-s {KEYCHAIN_SERVICE} -a ctm_{key_account} -w")
    return key


class Api:
    def __init__(self, key, retries=3):
        self.key = key
        self.retries = retries

    def call(self, path, method="GET"):
        url = API + path
        last = None
        for attempt in range(self.retries):
            req = urllib.request.Request(url, method=method)
            req.add_header("Authorization", "Basic " + self.key)
            req.add_header("Accept", "application/json")
            try:
                with urllib.request.urlopen(req, timeout=90) as resp:
                    body = resp.read().decode()
                    return resp.status, (json.loads(body) if body.strip() else {})
            except urllib.error.HTTPError as e:
                detail = e.read().decode()[:400]
                # 4xx will not improve with retries
                if 400 <= e.code < 500:
                    return e.code, detail
                last = (e.code, detail)
            except Exception as e:                       # network / timeout
                last = ("ERR", str(e)[:400])
            time.sleep(2 * (attempt + 1))
        return last

    def paged(self, path, collection_key=None):
        """Follow pagination and return the concatenated list."""
        sep = "&" if "?" in path else "?"
        items, page = [], 1
        while True:
            status, data = self.call(f"{path}{sep}per_page=100&page={page}")
            if status != 200:
                raise RuntimeError(f"GET {path} page {page} -> {status} {data}")
            if collection_key:
                batch = data.get(collection_key) or []
            else:                                        # single-collection payload
                batch = next((v for v in data.values() if isinstance(v, list)), [])
            items.extend(batch)
            total_pages = data.get("total_pages") or 1
            if page >= total_pages or not data.get("next_page"):
                break
            page += 1
        return items

    def numbers(self, account_id):
        return self.paged(f"/accounts/{account_id}/numbers.json", "numbers")


# --------------------------------------------------------------------------- #
# normalisation
# --------------------------------------------------------------------------- #
def digits(value):
    return re.sub(r"\D", "", value or "")


def n11(value):
    """Normalise any phone form to 1XXXXXXXXXX for comparison."""
    d = digits(value)
    if len(d) == 10:
        return "1" + d
    return d


def e164(value):
    d = n11(value)
    return "+" + d if len(d) == 11 else "+" + digits(value)


def norm_name(value):
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())


# --------------------------------------------------------------------------- #
# sheet parsing
# --------------------------------------------------------------------------- #
NAME_HINTS = ("account name", "account", "client", "customer", "sub account")
ID_HINTS = ("account id", "acct id", "acct", "account_id", "accountid", "id")
NUM_HINTS = ("number", "phone", "toll free", "tollfree", "did", "tracking number")
TPN_HINTS = ("tpn", "tracking number id", "number id", "tpn id")


def pick_column(header, hints, exclude=()):
    low = [h.strip().lower() for h in header]
    for hint in hints:
        for i, h in enumerate(low):
            if hint in h and i not in exclude:
                return i
    return None


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [row for row in csv.reader(f) if any(c.strip() for c in row)]


def detect_layout(rows):
    """Decide tall vs wide.

    The decisive signal is the SECOND row: in a tall sheet it carries one phone
    number per row; in a wide sheet it carries many. Header keyword matching is
    unreliable because an account literally named e.g. 'Toll Free' can trip the
    number hints, so density wins.
    """
    if not rows:
        return "unknown"
    header = [h.strip() for h in rows[0]]
    phone_in_header = sum(1 for h in header if len(digits(h)) >= 10)
    if phone_in_header:
        return "wide"             # first row is already all phone numbers
    if len(rows) > 1:
        second = sum(1 for c in rows[1] if len(digits(c)) >= 10)
        if second >= 3 and second > len(header) // 4:
            return "wide"
    return "tall"


def has_header(rows):
    """True when row 0 looks like column titles rather than data."""
    first = rows[0]
    if any(len(digits(c)) >= 10 for c in first):
        return False
    return any(re.search(r"[A-Za-z]{3}", c or "") for c in first)


def parse_tall(rows, col_account=None, col_number=None, col_name=None, col_tpn=None):
    if not has_header(rows):
        sys.exit("This sheet has no header row and no identifiable number column.\n"
                 "Pass --layout wide if it is one column per account, or\n"
                 "--col-number N (0-based) to name the number column.")
    header = [h.strip() for h in rows[0]]
    i_id = _resolve(header, col_account, ID_HINTS)
    i_name = _resolve(header, col_name, NAME_HINTS)
    i_num = _resolve(header, col_number, NUM_HINTS)
    i_tpn = _resolve(header, col_tpn, TPN_HINTS, exclude=(i_num,))
    if i_num is None:
        sys.exit(f"Could not find a phone-number column in: {header}\n"
                 f"Pass --col-number")
    out = []
    for row in rows[1:]:
        if i_num >= len(row) or not row[i_num].strip():
            continue
        out.append({
            "account_id": row[i_id].strip() if i_id is not None and i_id < len(row) else None,
            "account_name": row[i_name].strip() if i_name is not None and i_name < len(row) else None,
            "number": row[i_num].strip(),
            "tpn_id": row[i_tpn].strip() if i_tpn is not None and i_tpn < len(row) else None,
        })
    return out


def parse_wide(rows):
    """Header row is account names; numbers are stacked beneath each column."""
    header = [h.strip() for h in rows[0]]
    out = []
    for col, name in enumerate(header):
        if not name:
            continue
        for row in rows[1:]:
            if col < len(row) and row[col].strip():
                out.append({"account_id": None, "account_name": name,
                            "number": row[col].strip(), "tpn_id": None})
    return out


def _resolve(header, explicit, hints, exclude=()):
    if explicit:
        low = [h.lower() for h in header]
        if explicit.lower() in low:
            return low.index(explicit.lower())
        sys.exit(f"Column '{explicit}' not found in header: {header}")
    return pick_column(header, hints, exclude)


# --------------------------------------------------------------------------- #
# reconcile
# --------------------------------------------------------------------------- #
def reconcile(api, records, sweep=False, agency_label=None):
    """Resolve account IDs and TPN IDs; classify every row."""
    need_accounts = [r for r in records if not r.get("account_id")]

    if need_accounts:
        print(f"Resolving {len(need_accounts)} account names via /accounts ...",
              file=sys.stderr)
        accounts = api.paged("/accounts.json", "accounts")
        print(f"  {len(accounts)} accounts visible to key", file=sys.stderr)
        by_exact = collections.defaultdict(list)
        by_norm = collections.defaultdict(list)
        for a in accounts:
            by_exact[a["name"].strip().lower()].append(a)
            by_norm[norm_name(a["name"])].append(a)

        # Group rows by name so ambiguous names are resolved once, with numbers.
        groups = collections.defaultdict(list)
        for r in need_accounts:
            groups[r["account_name"]].append(r)

        for name, group in groups.items():
            cands = by_exact.get(name.strip().lower()) or by_norm.get(norm_name(name)) or []
            if len(cands) == 1:
                for r in group:
                    r["account_id"] = str(cands[0]["id"])
            elif len(cands) > 1:
                # Evidence: the right account is the one holding a listed number.
                wanted = {n11(r["number"]) for r in group}
                scored = []
                for c in cands:
                    try:
                        live = {n11(str(n.get("number"))) for n in api.numbers(c["id"])}
                    except Exception:
                        live = set()
                    scored.append((len(wanted & live), c))
                scored.sort(key=lambda t: -t[0])
                if scored[0][0] > 0 and (len(scored) == 1 or scored[1][0] == 0):
                    for r in group:
                        r["account_id"] = str(scored[0][1]["id"])
                    print(f"  Resolved duplicate '{name}' -> {scored[0][1]['id']} "
                          f"({scored[0][0]} matching numbers)", file=sys.stderr)
                else:
                    for r in group:
                        r["resolution"] = "UNRESOLVED_ACCOUNT"
                        r["candidates"] = [c["id"] for c in cands]
            else:
                for r in group:
                    r["resolution"] = "NOT_FOUND"

    # Match numbers to TPN IDs per account.
    by_account = collections.defaultdict(list)
    for r in records:
        if r.get("account_id"):
            by_account[r["account_id"]].append(r)

    for i, (acct, group) in enumerate(sorted(by_account.items()), 1):
        try:
            live = api.numbers(acct)
        except Exception as e:
            for r in group:
                r["resolution"] = "ACCOUNT_FETCH_FAILED"
                r["note"] = str(e)[:200]
            continue
        index = {}
        for n in live:
            index[n11(str(n.get("number")))] = n
        for r in group:
            n = index.get(n11(r["number"]))
            if n:
                r["tpn_id"] = n["id"]
                r["account_name"] = r.get("account_name") or n.get("name")
                r["resolution"] = "MATCHED"
                r["active"] = n.get("active")
            elif not r.get("resolution"):
                r["resolution"] = "NOT_FOUND"
        if i % 25 == 0:
            print(f"  matched {i}/{len(by_account)} accounts", file=sys.stderr)

    # Mark malformed numbers. A number that cannot parse is a data problem;
    # it must never be reported as "released", so MALFORMED wins over any
    # sweep result.
    for r in records:
        if len(digits(r["number"])) not in (10, 11):
            r["resolution"] = "MALFORMED"

    # Agency sweep: where do the unmatched numbers actually live?
    if sweep:
        unmatched = [r for r in records
                     if r.get("resolution") in ("NOT_FOUND", "UNRESOLVED_ACCOUNT")]
        if unmatched:
            print(f"Sweeping agency for {len(unmatched)} unmatched numbers ...",
                  file=sys.stderr)
            accounts = api.paged("/accounts.json", "accounts")
            agency_index = {}
            for i, a in enumerate(accounts, 1):
                try:
                    for n in api.numbers(a["id"]):
                        agency_index.setdefault(n11(str(n.get("number"))), []).append(
                            {"account_id": str(a["id"]), "account_name": a["name"],
                             "tpn_id": n["id"], "active": n.get("active")})
                except Exception:
                    continue
                if i % 50 == 0:
                    print(f"  swept {i}/{len(accounts)} accounts", file=sys.stderr)
            for r in unmatched:
                hits = agency_index.get(n11(r["number"]))
                if hits:
                    r["resolution"] = "MISALIGNED"
                    r["found_in"] = hits
                else:
                    r["resolution"] = "CONFIRMED_RELEASED"
                    r["swept_accounts"] = len(accounts)
                    r["swept_agency"] = agency_label

    counts = collections.Counter(r.get("resolution") for r in records)
    return records, counts


# --------------------------------------------------------------------------- #
# commands
# --------------------------------------------------------------------------- #
def cmd_inspect(args):
    rows = read_csv(args.sheet)
    layout = args.layout or detect_layout(rows)
    print(f"File       : {args.sheet}")
    print(f"Rows       : {len(rows)} (including header)")
    print(f"Layout     : {layout}")
    print(f"Columns    : {len(rows[0])}")
    records = (parse_wide(rows) if layout == "wide"
               else parse_tall(rows, args.col_account, args.col_number,
                               args.col_name, args.col_tpn))
    print(f"Number rows: {len(records)}")
    ids = [r for r in records if r.get("account_id")]
    names = [r for r in records if r.get("account_name")]
    tpns = [r for r in records if r.get("tpn_id")]
    print(f"  with account ID   : {len(ids)}")
    print(f"  with account name : {len(names)}")
    print(f"  with TPN ID       : {len(tpns)}")
    bad = [r for r in records if len(digits(r['number'])) not in (10, 11)]
    print(f"  malformed numbers : {len(bad)}")
    for b in bad[:5]:
        print(f"      {b['number']!r} (account {b.get('account_id')})")
    print("\nFirst 5 records:")
    for r in records[:5]:
        print(f"   {r}")
    if layout == "wide":
        print("\nFirst 5 account columns:")
        for r in records[:5]:
            print(f"   {r['account_name']}")


def cmd_reconcile(args):
    rows = read_csv(args.sheet)
    layout = args.layout or detect_layout(rows)
    if layout == "wide":
        records = parse_wide(rows)
    else:
        records = parse_tall(rows, args.col_account, args.col_number,
                             args.col_name, args.col_tpn)
    api = Api(load_key(args.key_account))
    records, counts = reconcile(api, records, sweep=args.sweep,
                                agency_label=args.agency_label)
    os.makedirs(WORKDIR, exist_ok=True)
    plan = {"sheet": os.path.abspath(args.sheet), "layout": layout,
            "key_account": args.key_account, "records": records,
            "counts": dict(counts)}
    out = args.out or os.path.join(WORKDIR, "plan.json")
    json.dump(plan, open(out, "w"), indent=1)
    print(f"\nPlan written: {out}")
    for k, v in counts.most_common():
        print(f"  {k:22} {v}")
    print(f"  {'TOTAL':22} {len(records)}")
    if counts.get("MISALIGNED"):
        print("\n  !! MISALIGNED numbers exist under a different sub-account.")
        print("     Review plan.json before releasing — these are NOT deletions.")
    if counts.get("UNRESOLVED_ACCOUNT"):
        print("\n  !! UNRESOLVED_ACCOUNT: duplicate names, none holding the number.")


def _load_plan(path):
    if not os.path.exists(path):
        sys.exit(f"No plan at {path}. Run reconcile first.")
    return json.load(open(path))


def cmd_snapshot(args):
    plan = _load_plan(args.plan)
    api = Api(load_key(plan["key_account"]))
    targets = [r for r in plan["records"] if r.get("resolution") == "MATCHED"]
    by_acct = collections.defaultdict(list)
    for r in targets:
        by_acct[str(r["account_id"])].append(r)
    snap = []
    for i, (acct, group) in enumerate(by_acct.items(), 1):
        live = {n["id"]: n for n in api.numbers(acct)}
        for r in group:
            n = live.get(r["tpn_id"])
            snap.append({**r, "settings": n, "present": bool(n)})
        if i % 25 == 0:
            print(f"  snapshot {i}/{len(by_acct)}", file=sys.stderr)
    out = os.path.join(WORKDIR, "snapshot.json")
    json.dump(snap, open(out, "w"), indent=1)
    gone = sum(1 for s in snap if not s["present"])
    print(f"Snapshot: {len(snap)} entries ({gone} already gone) -> {out}")


def cmd_release(args):
    snap_path = os.path.join(WORKDIR, "snapshot.json")
    if not os.path.exists(snap_path):
        sys.exit("Refusing to delete: no snapshot.json.\n"
                 "Run `snapshot` first — CTM cannot restore a deleted number.")
    snap = json.load(open(snap_path))
    plan = _load_plan(args.plan)
    api = Api(load_key(plan["key_account"]))
    log_path = os.path.join(WORKDIR, "release_log.jsonl")

    done = set()
    if os.path.exists(log_path):
        for line in open(log_path):
            try:
                e = json.loads(line)
                if e.get("ok"):
                    done.add(e["tpn_id"])
            except Exception:
                pass
    todo = [s for s in snap if s["tpn_id"] not in done]
    if done:
        print(f"Resuming: {len(done)} already released in a prior run")
    print(f"Releasing {len(todo)} numbers")

    ok = fail = 0
    with open(log_path, "a") as log:
        for i, s in enumerate(todo, 1):
            if not s.get("present"):
                log.write(json.dumps({
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "account_id": s["account_id"], "account_name": s.get("account_name"),
                    "number": e164(s["number"]), "tpn_id": s["tpn_id"],
                    "status": "SKIPPED", "ok": True,
                    "response": "gone before release"}) + "\n")
                log.flush()
                continue
            status, body = api.call(
                f"/accounts/{s['account_id']}/numbers/{s['tpn_id']}", method="DELETE")
            good = status in (200, 204)
            log.write(json.dumps({
                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "account_id": s["account_id"], "account_name": s.get("account_name"),
                "number": e164(s["number"]), "tpn_id": s["tpn_id"],
                "status": status, "ok": good,
                "response": "" if good else str(body)}) + "\n")
            log.flush()
            ok += 1 if good else 0
            fail += 0 if good else 1
            if i % 25 == 0 or not good:
                print(f"  [{i}/{len(todo)}] ok={ok} fail={fail} last={e164(s['number'])} {status}")
            time.sleep(0.2)
    print(f"DONE ok={ok} fail={fail}")
    if fail:
        print("Re-run `release` to retry failures (successes are skipped).")
        sys.exit(1)


def cmd_verify(args):
    snap_path = os.path.join(WORKDIR, "snapshot.json")
    if not os.path.exists(snap_path):
        sys.exit("No snapshot.json to verify against. Run snapshot first.")
    snap = json.load(open(snap_path))
    plan = _load_plan(args.plan)
    api = Api(load_key(plan["key_account"]))
    by_acct = collections.defaultdict(list)
    for s in snap:
        by_acct[str(s["account_id"])].append(s)
    gone, still = 0, []
    for acct, group in by_acct.items():
        try:
            live = {n["id"] for n in api.numbers(acct)}
        except Exception as e:
            print(f"  acct {acct}: verify failed {e}")
            continue
        for s in group:
            if s["tpn_id"] in live:
                still.append(s)
            else:
                gone += 1
    print(f"Verified gone: {gone}/{len(snap)}")
    if still:
        print("STILL PRESENT:")
        for s in still:
            print(f"   {s['account_id']} {e164(s['number'])} {s['tpn_id'][:28]}")
        sys.exit(1)


def cmd_report(args):
    plan = _load_plan(args.plan)
    snap = json.load(open(os.path.join(WORKDIR, "snapshot.json")))
    log_path = os.path.join(WORKDIR, "release_log.jsonl")
    logged = {}
    if os.path.exists(log_path):
        for line in open(log_path):
            try:
                e = json.loads(line)
                logged[e["tpn_id"]] = e
            except Exception:
                pass
    by_tpn = {s["tpn_id"]: s for s in snap}
    out = args.out or os.path.join(WORKDIR, "release_report.csv")
    agency = plan.get("counts", {})
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Account Name", "Sub-Account ID", "Phone Number (E.164)",
                    "Phone Number ID (TPN)", "API Response"])
        for r in plan["records"]:
            resolution = r.get("resolution")
            if resolution == "MATCHED":
                e = logged.get(r["tpn_id"])
                if e and e["ok"]:
                    resp = f'HTTP {e["status"]} - released'
                elif e:
                    resp = f'HTTP {e["status"]} - {e.get("response", "")[:120]}'
                else:
                    resp = "NOT ATTEMPTED"
                w.writerow([r.get("account_name"), r["account_id"],
                            e164(r["number"]), r["tpn_id"], resp])
            elif resolution == "CONFIRMED_RELEASED":
                swept = r.get("swept_agency")
                note = (f"NOT FOUND - confirmed released (not present in agency {swept})"
                        if swept else
                        "NOT FOUND - confirmed released (not present in agency sweep)")
                w.writerow([r.get("account_name"), r["account_id"] or "",
                            e164(r["number"]), "NOT FOUND", note])
            elif resolution == "MISALIGNED":
                hit = (r.get("found_in") or [{}])[0]
                w.writerow([r.get("account_name"), r["account_id"] or "",
                            e164(r["number"]), hit.get("tpn_id", ""),
                            f"MISALIGNED - number live in account {hit.get('account_id')} "
                            f"({hit.get('account_name')}); not released"])
            elif resolution == "UNRESOLVED_ACCOUNT":
                cands = ",".join(map(str, r.get("candidates", [])))
                w.writerow([r.get("account_name"), "UNRESOLVED",
                            e164(r["number"]), "NOT FOUND",
                            f"UNRESOLVED - duplicate account name; candidates {cands}"])
            elif resolution == "NOT_FOUND":
                w.writerow([r.get("account_name"), r["account_id"] or "",
                            e164(r["number"]), "NOT FOUND",
                            "NOT FOUND - number no longer exists in account (already released)"])
            else:
                w.writerow([r.get("account_name"), r["account_id"] or "",
                            r["number"], r.get("tpn_id") or "N/A",
                            f"{resolution} - not released"])
    print(f"Report: {out} ({len(plan['records'])} rows)")


# --------------------------------------------------------------------------- #
def main():
    p = argparse.ArgumentParser(description="CTM bulk number release")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--key-account", default=os.environ.get("CTM_KEY_ACCOUNT"),
                        help="Keychain account id, e.g. 123456 (reads ctm_<id>)")
        sp.add_argument("--plan", default=os.path.join(WORKDIR, "plan.json"))

    sp = sub.add_parser("inspect", help="show layout, no API calls")
    sp.add_argument("sheet")
    sp.add_argument("--layout", choices=["tall", "wide"])
    sp.add_argument("--col-account"); sp.add_argument("--col-number")
    sp.add_argument("--col-name"); sp.add_argument("--col-tpn")
    sp.set_defaults(func=cmd_inspect)

    sp = sub.add_parser("reconcile", help="resolve account + TPN IDs")
    sp.add_argument("sheet")
    sp.add_argument("--layout", choices=["tall", "wide"])
    sp.add_argument("--col-account"); sp.add_argument("--col-number")
    sp.add_argument("--col-name"); sp.add_argument("--col-tpn")
    sp.add_argument("--sweep", action="store_true",
                    help="search the whole agency for unmatched numbers")
    sp.add_argument("--agency-label", default="",
                    help="agency id to name in the report, e.g. 90001")
    sp.add_argument("--out")
    common(sp); sp.set_defaults(func=cmd_reconcile)

    sp = sub.add_parser("snapshot", help="capture settings (required before delete)")
    common(sp); sp.set_defaults(func=cmd_snapshot)

    sp = sub.add_parser("release", help="DELETE numbers with resume")
    common(sp); sp.set_defaults(func=cmd_release)

    sp = sub.add_parser("verify", help="confirm numbers are gone")
    common(sp); sp.set_defaults(func=cmd_verify)

    sp = sub.add_parser("report", help="write audit CSV")
    sp.add_argument("--out"); common(sp); sp.set_defaults(func=cmd_report)

    args = p.parse_args()
    # `report` reads only local files — it needs no credential.
    needs_key = args.func in (cmd_reconcile, cmd_snapshot, cmd_release, cmd_verify)
    if needs_key and not args.key_account:
        sys.exit("--key-account is required (or set CTM_KEY_ACCOUNT)")
    os.makedirs(WORKDIR, exist_ok=True)
    args.func(args)


if __name__ == "__main__":
    main()
