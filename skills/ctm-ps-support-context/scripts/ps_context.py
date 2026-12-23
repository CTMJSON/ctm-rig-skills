#!/usr/bin/env python3
"""Resolve a customer name or agency id to the Salesforce paid Project (PS
engagement) and report which CTM account configurations that account has.

Two read-only data sources, both already available to support agents:

  Salesforce (read-only, via the ctm_salesforce integration / agent tool):
      Project object  = Onboarding__c   (paid professional-services engagement)
      Account fields  = Account__r.Name, Agency_ID__c (CTM account id),
                        Account_ID__c ("A-100000"), Payment_Status__c, Stage__c
      Legacy projects = Legacy_Project__c (pre-2022 Accelerator/Fast Track)

  CTM account config (read-only, via the `ctm` CLI GraphQL):
      `ctm account <category> list|view <account_id>` for tracking sources,
      flows (voice menus / queues / automators), voice bots, phone numbers,
      users, custom fields, lead reactors, integrations (Salesforce, HubSpot,
      Google Ads ...).

The script does NOT talk to Salesforce itself: the agent runs the SOQL shown
by `--soql` (or already has the rows) and pipes JSON in, or uses the
workflow in SKILL.md. It shells out to the `ctm` CLI for the CTM side and
prints a "has / has not" checklist per account.

Usage:
    # 1) What to ask Salesforce (copy the query into the salesforce tool):
    python3 ps_context.py soql --name "Acme Dental"
    python3 ps_context.py soql --agency 100000

    # 2) Pass the returned Onboarding__c rows (JSON list) to build the checklist:
    python3 ps_context.py checklist --account 100000 --rows projects.json
    python3 ps_context.py checklist --account 100000            # config only

Exit codes: 0 ok, 2 usage, 3 no rows / account unresolved, 4 CLI unavailable.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

# ---------------------------------------------------------------------------
# Salesforce side: SOQL the agent runs with the salesforce read tool.
# Field names verified against getObjectSchema(Onboarding__c) 2026-12-23.
# ---------------------------------------------------------------------------
PROJECT_FIELDS = (
    "Id, Name, Project_Type__c, Stage__c, Payment_Status__c, Contract_Status__c, "
    "Account__r.Name, Account__c, Account_ID__c, Agency_ID__c, CTM_Plan__c, "
    "OB_Owner__c, Hours_Sold__c, Time_Reported__c, Time_Remaining__c, "
    "CreatedDate, Close_Date__c, OB_Completed_Date__c, At_Risk__c, Risk_Level__c, "
    "Project_Notes__c, Next_Steps__c"
)


def build_soql(query: str) -> str:
    q = query.strip()
    lit = q.replace("'", "\\'")
    return (
        f"SELECT {PROJECT_FIELDS} FROM Onboarding__c "
        f"WHERE Name LIKE '%{lit}%' OR Account__r.Name LIKE '%{lit}%' "
        f"OR Account_ID__c = '{lit}' OR Agency_ID__c = '{lit}' "
        f"ORDER BY CreatedDate DESC LIMIT 25"
    )


def build_soql_agency(agency: str) -> str:
    a = agency.strip()
    return (
        f"SELECT {PROJECT_FIELDS} FROM Onboarding__c "
        f"WHERE Agency_ID__c = '{a}' OR Account_ID__c = 'A-{a}' "
        f"ORDER BY CreatedDate DESC LIMIT 25"
    )


# ---------------------------------------------------------------------------
# CTM side: what "config exists" means, via `ctm account ...` commands.
# Each entry: (category, cli subcommand list, what its presence means).
# ---------------------------------------------------------------------------
CONFIG_CHECKS = [
    ("tracking_sources", ["tracking-sources", "list"],
     "Tracking sources (source attribution / DNI script)"),
    ("phone_numbers", ["virtual-phone-numbers", "list"],
     "Virtual phone numbers (tracking numbers)"),
    ("voice_menus", ["flows", "voice-menus", "list"],
     "Voice menus (IVR)"),
    ("queues", ["flows", "queues", "list"],
     "Call queues / routing"),
    ("automators", ["flows", "automators", "list"],
     "Flow automators (triggers / actions)"),
    ("voice_bots", ["voice-bots", "list"],
     "VoiceAI voice bots"),
    ("users", ["users", "list"], "Users (agents)"),
    ("custom_fields", ["custom-fields", "list"], "Custom fields"),
    ("lead_reactors", ["lead-reactors", "list"], "Lead reactors"),
    ("integrations_salesforce", ["integrations", "salesforce", "view"],
     "Salesforce integration"),
    ("integrations_hubspot", ["integrations", "hubspot", "view"],
     "HubSpot integration"),
]

# Plan-feature capability flags: `ctm account viewer-capabilities <feature> view <id>`
# (`ctm account viewer-capabilities --help` lists all 46 feature names).
CAPABILITY_FEATURES = [
    "automators", "call-queues", "call-scripts", "chat-widgets",
    "conditional-routers", "contact-lists", "lead-reactors", "number-pools",
    "routing-tables", "schedules", "tracking-sources", "voice-bots",
    "voice-menus", "voice-mails", "webhooks", "text-numbers", "fax-numbers",
    "geo-configs", "form-reactors", "dialers", "outbound-campaigns",
]


def capabilities(account: str, features=None) -> dict:
    """Read viewer-capabilities flags for an account (what the plan enables)."""
    out = {}
    for feat in (features or CAPABILITY_FEATURES):
        ok, raw = run_ctm(["viewer-capabilities", feat, "view", str(account)])
        if ok:
            try:
                data = json.loads(raw)
            except (ValueError, TypeError):
                data = raw
            val = data
            if isinstance(data, dict):
                # Response is the capability value, possibly nested one key deep.
                vals = [v for k, v in data.items()
                        if k not in ("__typename", "pageInfo")]
                if len(vals) == 1:
                    val = vals[0]
            out[feat] = val
        else:
            out[feat] = {"error": _err_kind(raw)}
    return out

_CTM = None


def ctm_bin() -> str | None:
    """Find the `ctm` CLI: on PATH, then the common local install locations."""
    global _CTM
    if _CTM is None:
        found = shutil.which("ctm")
        if not found:
            home = os.path.expanduser("~")
            for candidate in (
                os.path.join(home, "scripts", "ctm-cli", "ctm"),
                os.path.join(home, ".local", "bin", "ctm"),
                "/usr/local/bin/ctm",
                "/opt/homebrew/bin/ctm",
            ):
                if os.path.exists(candidate):
                    found = candidate
                    break
        _CTM = found or ""
    return _CTM or None


def run_ctm(args: list[str], timeout: int = 60) -> tuple[bool, str]:
    """Run one `ctm account ...` command. Returns (ok, output)."""
    exe = ctm_bin()
    if not exe:
        return False, "ctm CLI not found (expected on PATH or ~/scripts/ctm-cli/ctm)"
    try:
        p = subprocess.run([exe, "account", *args, "--output", "raw"],
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "TIMEOUT"
    out = (p.stdout or "").strip()
    err = (p.stderr or "").strip()
    if p.returncode != 0:
        return False, err or out or f"exit {p.returncode}"
    return True, out or err


def run_ctm_top(args: list[str], timeout: int = 60) -> tuple[bool, str]:
    """Run a top-level `ctm ...` command (not under `account`)."""
    exe = ctm_bin()
    if not exe:
        return False, "ctm CLI not found (expected on PATH or ~/scripts/ctm-cli/ctm)"
    try:
        p = subprocess.run([exe, *args, "--output", "raw"],
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "TIMEOUT"
    out = (p.stdout or "").strip()
    err = (p.stderr or "").strip()
    if p.returncode != 0:
        return False, err or out or f"exit {p.returncode}"
    return True, out or err


# CTM's numeric ids are shared by agencies and accounts: an agency with id N
# and a sub-account with id N are different objects. SF `Agency_ID__c` is the
# AGENCY id; the CTM config lives on the sub-account(s) under that agency.
# All CTM reads go through the plain `ctm` CLI subcommands (no `ctm exec`).


def ctm_account_agency(account_id: str) -> dict:
    """`ctm account agency view <id>` -> the agency this account belongs to.

    For a sub-account id this gives the agency id+name it sits under.
    """
    ok, out = run_ctm(["agency", "view", str(account_id)])
    if not ok:
        return {"error": _err_kind(out), "raw": out[:500]}
    try:
        data = json.loads(out)
    except (ValueError, TypeError):
        return {"error": "CTM_ERROR", "raw": out[:500]}
    return {
        "agency_id": data.get("legacyId"),
        "agency_name": data.get("name"),
    }


def ctm_list_accounts(agency_id: str | None = None,
                      filter_text: str | None = None) -> dict:
    """`ctm accounts list [--agency-id X] [--filter Y]` -> sub-accounts."""
    args = ["accounts", "list"]
    if agency_id:
        args += ["--agency-id", str(agency_id)]
    if filter_text:
        args += ["--filter", filter_text]
    args += ["--first", "50"]
    ok, out = run_ctm_top(args)
    if not ok:
        return {"error": _err_kind(out), "raw": out[:500]}
    try:
        data = json.loads(out)
    except (ValueError, TypeError):
        return {"error": "CTM_ERROR", "raw": out[:500]}
    nodes = (data or {}).get("nodes") or []
    return {
        "total": (data or {}).get("totalCount", len(nodes)),
        "accounts": [
            {"account_id": n.get("legacyId"), "name": n.get("name"),
             "agency_id": (n.get("agency") or {}).get("legacyId")}
            for n in nodes
        ],
    }


def resolve_target_accounts(account_id: str) -> tuple[list[dict], str]:
    """Decide which CTM sub-account id(s) a given id means.

    SF `Agency_ID__c` is an agency id but config lives on the sub-account.
    If <id> has sub-accounts under it as an agency (and is not itself one of
    those sub-accounts), return them. One sub-account -> use it. Several ->
    return all of them so the caller can check each. Otherwise keep the id.
    Returns (accounts:[{account_id,name}], why).
    """
    subs = ctm_list_accounts(agency_id=account_id)
    accounts = (subs.get("accounts") or []) if not subs.get("error") else []
    # Is <id> itself a sub-account under some agency? (agency of its own id)
    info = ctm_account_agency(account_id)
    is_own_agency = (info.get("agency_id") == str(account_id))
    if accounts and not is_own_agency:
        names = ", ".join(f"{a['account_id']} {a['name'].strip()}" for a in accounts)
        return accounts, (
            f"id {account_id} is agency {account_id} with {len(accounts)} "
            f"sub-account(s): {names}")
    return [{"account_id": str(account_id), "name": None}], "id used as given"


def _count_of(payload: str) -> int | None:
    """Try to read a list length or totalCount out of a CLI JSON response."""
    try:
        data = json.loads(payload)
    except (ValueError, TypeError):
        return None
    if isinstance(data, list):
        return len(data)
    if isinstance(data, dict):
        # CLI wraps responses by query name; find list / totalCount anywhere.
        stack = [data]
        total = None
        while stack:
            cur = stack.pop()
            if isinstance(cur, dict):
                if isinstance(cur.get("totalCount"), (int, float)):
                    return int(cur["totalCount"])
                for k, v in cur.items():
                    if k in ("pageInfo", "attributes"):
                        continue
                    if isinstance(v, list):
                        if total is None:
                            total = len(v)
                        stack.append(v)
                    elif isinstance(v, dict):
                        stack.append(v)
            elif isinstance(cur, list):
                if total is None:
                    total = len(cur)
        return total
    return None


def _err_kind(err: str) -> str:
    low = err.lower()
    if "expired" in low and "auth login" in low:
        return "CTM_TOKEN_EXPIRED"
    if "access denied" in low or "permission" in low or "not authorized" in low or "403" in low:
        return "CTM_ACCESS_DENIED"
    if "unauthorized" in low or "401" in low or "authentication" in low:
        return "CTM_AUTH"
    if "not found" in low or "404" in low:
        return "CTM_NOT_FOUND"
    if "timeout" in low:
        return "CTM_TIMEOUT"
    return "CTM_ERROR"


def _is_integration_check(name: str) -> bool:
    return name.startswith("integrations_")


def checklist(account: str) -> dict:
    """Run every config check against one CTM account id."""
    results = {}
    for name, sub, label in CONFIG_CHECKS:
        ok, out = run_ctm([*sub, str(account)])
        if ok and _is_integration_check(name):
            # integration view returns {linked, status}; NOT_CONNECTED = has not
            try:
                data = json.loads(out)
            except (ValueError, TypeError):
                data = {}
            linked = bool(data.get("linked")) if isinstance(data, dict) else False
            status = data.get("status") if isinstance(data, dict) else None
            results[name] = {
                "label": label,
                "present": linked,
                "status": status,
                "raw": out[:2000],
            }
        elif ok:
            n = _count_of(out)
            results[name] = {
                "label": label,
                "present": (n is None) or (n > 0),
                "count": n,
                "raw": out[:4000],
            }
        else:
            results[name] = {
                "label": label,
                "present": None,
                "error": _err_kind(out),
                "raw": out[:1000],
            }
    return results


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------
def _project_rows(rows):
    if isinstance(rows, dict):
        for key in ("records", "projects", "rows", "result"):
            if isinstance(rows.get(key), list):
                rows = rows[key]
                break
        else:
            rows = [rows]
    return rows or []


def project_summary(rows) -> list[dict]:
    out = []
    for r in _project_rows(rows):
        if not isinstance(r, dict):
            continue
        acct = r.get("Account__r") or {}
        out.append({
            "project": r.get("Name"),
            "type": r.get("Project_Type__c"),
            "stage": r.get("Stage__c"),
            "payment_status": r.get("Payment_Status__c"),
            "contract_status": r.get("Contract_Status__c"),
            "account_name": acct.get("Name") or r.get("Account_Name__c"),
            "account_id": r.get("Account_ID__c"),
            "agency_id": r.get("Agency_ID__c"),
            "ctm_plan": r.get("CTM_Plan__c"),
            "ob_owner": r.get("OB_Owner__c"),
            "hours_sold": r.get("Hours_Sold__c"),
            "time_reported": r.get("Time_Reported__c"),
            "time_remaining": r.get("Time_Remaining__c"),
            "created": r.get("CreatedDate"),
            "close_date": r.get("Close_Date__c"),
            "completed_date": r.get("OB_Completed_Date__c"),
            "at_risk": r.get("At_Risk__c"),
            "risk_level": r.get("Risk_Level__c"),
            "project_id": r.get("Id"),
            "notes": (r.get("Project_Notes__c") or "")[:1500],
            "next_steps": (r.get("Next_Steps__c") or "")[:1000],
        })
    return out


def render(account: str, projects: list[dict], checks: dict) -> str:
    lines = []
    lines.append("# Paid Project context — CTM account %s" % account)
    lines.append("")
    if projects:
        lines.append("## Salesforce Project record(s) (Onboarding__c)")
        for p in projects:
            lines.append(
                f"- **{p['project']}** — type: {p['type'] or '?'} | stage: {p['stage'] or '?'} "
                f"| contract: {p['contract_status'] or '?'} | payment: {p['payment_status'] or '?'}")
            lines.append(
                f"  account: {p['account_name']} | Account_ID: {p['account_id']} "
                f"| Agency_ID (CTM account id): {p['agency_id']} | plan: {p['ctm_plan']} "
                f"| OB owner: {p['ob_owner']}")
            lines.append(
                f"  hours sold: {p['hours_sold']} | reported: {p['time_reported']} "
                f"| remaining: {p['time_remaining']} | created: {p['created']} "
                f"| completed: {p['completed_date']} | at risk: {p['at_risk']} {p['risk_level'] or ''}")
            if p.get("notes"):
                lines.append(f"  notes: {p['notes'][:400]}")
            lines.append("")
    else:
        lines.append("## Salesforce Project record(s)")
        lines.append("_No Onboarding__c rows supplied — pass --rows projects.json._")
        lines.append("")
    lines.append("## CTM account configuration (what the account has / has not)")
    for name, entry in checks.items():
        if entry.get("error"):
            kind = entry["error"]
            if kind == "CTM_ACCESS_DENIED":
                lines.append(f"- [??] {entry['label']}: access denied for this viewer "
                             f"(not the same as not configured)")
            else:
                lines.append(f"- [??] {entry['label']}: could not read ({kind})")
        elif "status" in entry and entry.get("count") is None and not entry["present"]:
            lines.append(f"- [ ] {entry['label']}: {entry.get('status') or 'not connected'}")
        elif entry.get("present") is None:
            lines.append(f"- [?] {entry['label']}: no count in response")
        else:
            mark = "x" if entry["present"] else " "
            cnt = "" if entry.get("count") is None else f" — {entry['count']}"
            lines.append(f"- [{mark}] {entry['label']}{cnt}")
    lines.append("")
    lines.append("`[x]` present  `[ ]` not configured  `[??]` read failed (see notes)")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("soql", help="print the SOQL to run against Salesforce")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--name", help="account name fragment")
    g.add_argument("--agency", help="CTM agency/account id (digits, e.g. 100000)")
    s.add_argument("--legacy", action="store_true",
                   help="query Legacy_Project__c for pre-2022 engagement types")

    c = sub.add_parser("checklist", help="build the CTM config checklist")
    c.add_argument("--account", required=True, help="CTM account id (SF Agency_ID__c)")
    c.add_argument("--rows", help="JSON file of Onboarding__c rows from Salesforce")
    c.add_argument("--capabilities", action="store_true",
                   help="also read viewer-capabilities (plan feature flags)")
    c.add_argument("--json", action="store_true")

    cap = sub.add_parser("capabilities",
                         help="read plan-feature capability flags for an account")
    cap.add_argument("--account", required=True)
    cap.add_argument("--json", action="store_true")

    rc = sub.add_parser("resolve-ctm",
                        help="is this CTM id an agency or an account, and what "
                             "accounts are under it?")
    rc.add_argument("--id", required=True, help="CTM id (agency id or account id)")
    rc.add_argument("--json", action="store_true")

    s2 = sub.add_parser("resolve", help="name/agency -> print SF SOQL + CM config")
    s2.add_argument("--name")
    s2.add_argument("--agency")
    s2.add_argument("--rows")
    s2.add_argument("--json", action="store_true")

    a = ap.parse_args(argv)

    if a.cmd == "soql":
        if a.legacy:
            lit = (a.name or a.agency).replace("'", "\\'")
            print(f"SELECT Id, Name, Project_Type__c, Status__c, Hours_Sold__c, "
                  f"Time_Reported__c, Time_Remaining__c, Account__r.Name, "
                  f"Account_ID__c, Agency_ID__c, Project_Notes__c, CreatedDate "
                  f"FROM Legacy_Project__c WHERE Name LIKE '%{lit}%' "
                  f"OR Account__r.Name LIKE '%{lit}%' OR Agency_ID__c = '{lit}' "
                  f"ORDER BY CreatedDate DESC LIMIT 25")
        elif a.agency:
            print(build_soql_agency(a.agency))
        else:
            print(build_soql(a.name))
        return 0

    if a.cmd == "checklist":
        rows = []
        if a.rows:
            with open(a.rows) as fh:
                rows = json.load(fh)
        projects = project_summary(rows)
        targets, why = resolve_target_accounts(a.account)
        multi = len(targets) > 1
        if multi or str(targets[0]["account_id"]) != str(a.account):
            print(f"note: {why}", file=sys.stderr)
        if a.json:
            payload = {"agency_id": None if not multi else a.account,
                       "accounts": [], "projects": projects}
            for t in targets:
                checks = checklist(t["account_id"])
                entry = {"account": t["account_id"], "name": t.get("name"),
                         "checks": checks}
                if a.capabilities:
                    entry["capabilities"] = capabilities(t["account_id"])
                payload["accounts"].append(entry)
            print(json.dumps(payload, indent=2))
            return 0
        for t in targets:
            checks = checklist(t["account_id"])
            label = f"CTM account {t['account_id']}"
            if t.get("name"):
                label += f" ({t['name'].strip()})"
            print(f"\n=== {label} ===")
            text = render(t["account_id"], projects if not multi else [], checks)
            if a.capabilities:
                caps = capabilities(t["account_id"])
                text += "\n\n## Plan feature flags (viewer-capabilities)\n"
                for feat, val in caps.items():
                    if isinstance(val, dict) and val.get("error"):
                        text += f"- [??] {feat}: {val['error']}\n"
                    else:
                        text += f"- {feat}: {json.dumps(val) if not isinstance(val, str) else val}\n"
            print(text)
        if multi:
            print("\nNote: this agency has more than one sub-account — the SF "
                  "project does not say which one; check the project name "
                  "against the account name above.")
        return 0

    if a.cmd == "capabilities":
        caps = capabilities(a.account)
        if a.json:
            print(json.dumps({"account": a.account, "capabilities": caps}, indent=2))
        else:
            for feat, val in caps.items():
                print(f"{feat:24} {json.dumps(val)}")
        return 0

    if a.cmd == "resolve-ctm":
        targets, why = resolve_target_accounts(a.id)
        agency = ctm_account_agency(a.id)
        if a.json:
            print(json.dumps({"id": a.id, "accounts": targets, "why": why,
                              "as_agency": agency}, indent=2))
            return 0
        print(why)
        print(f"ctm account agency view {a.id} -> {agency}")
        names = ", ".join(f"{x['account_id']} {x['name']}" for x in targets)
        print(f"Use for config: {names}")
        return 0

    if a.cmd == "resolve":
        print("Run this SOQL with the salesforce_read / soqlQuery tool:")
        print("  " + (build_soql_agency(a.agency) if a.agency else build_soql(a.name)))
        print("Then save the records array to a JSON file and run:")
        print("  python3 ps_context.py checklist --account <Agency_ID__c> --rows projects.json")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
