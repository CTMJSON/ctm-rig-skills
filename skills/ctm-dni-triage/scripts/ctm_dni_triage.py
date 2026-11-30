#!/usr/bin/env python3
"""
ctm_dni_triage.py - troubleshoot CTM Dynamic Number Insertion on a live website.

Give it a URL (or a bare domain) and the account id. It:

  1. loads the page in a real browser and traces the tracking script
  2. reports whether CTM resolved a tracking source for that exact URL
  3. lists every phone number with the markup that decides swapability
  4. cross-checks against a real recent call's attribution and its /web.json session
  5. prints plain-language verdicts with the next action for each

REST credential: macOS Keychain, service "ctm-env", account "ctm_<account_id>".

Examples:
  python3 ctm_dni_triage.py https://example.com/page --account 510742
  python3 ctm_dni_triage.py https://example.com/page --account 510742 --click "button[aria-label='Call now']"
  python3 ctm_dni_triage.py https://example.com/page --account 510742 --json
"""
import argparse
import json
import os
import re
import subprocess
import sys
from urllib.parse import urlencode, urlparse
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PROBE = os.path.join(HERE, "dni_probe.mjs")
API = "https://api.calltrackingmetrics.com/api/v1"
KEYCHAIN_SERVICE = "ctm-env"


# --------------------------------------------------------------------------- #
# REST helpers
# --------------------------------------------------------------------------- #
def get_rest_key(account_id):
    """Read the Basic auth blob from Keychain. Never print the value."""
    try:
        out = subprocess.run(
            ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE,
             "-a", "ctm_%s" % account_id, "-w"],
            capture_output=True, text=True, timeout=15,
        )
    except Exception as e:
        return None, "keychain lookup failed: %s" % e
    if out.returncode != 0:
        return None, "no Keychain entry: service '%s' account 'ctm_%s'" % (KEYCHAIN_SERVICE, account_id)
    key = (out.stdout or "").strip()
    return (key or None), (None if key else "empty Keychain value")


def rest_get(account_id, key, path, params=None, timeout=40):
    url = "%s/accounts/%s/%s" % (API, account_id, path)
    if params:
        url += "?" + urlencode(params)
    req = urllib.request.Request(url)
    auth = key if key.lower().startswith("basic ") else "Basic " + key
    req.add_header("Authorization", auth)
    req.add_header("Accept", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]
    except Exception as e:
        return "ERR", str(e)[:300]


def find_attribution(account_id, key, host, limit=25):
    """Newest inbound call whose web session landed on this host.

    /calls/<id>/web.json is the rich session view: touchpoints, url_history,
    cookies, custom_variables, landing/referral URL. /calls/<id>.json is what
    CTM *attributed* the call to. Diffing them is how you prove a break.
    """
    status, data = rest_get(account_id, key, "calls",
                            {"per_page": limit, "filter_visitor_data": 1})
    if status != 200 or not isinstance(data, dict):
        return None, "calls lookup failed: %s %s" % (status, str(data)[:120])

    candidates = data.get("calls") or []
    if not candidates:
        return None, "no calls returned for this account"

    for call in candidates:
        cid = call.get("id")
        if not cid:
            continue
        st, web = rest_get(account_id, key, "calls/%s/web.json" % cid)
        if st != 200 or not isinstance(web, dict):
            continue
        sess = web.get("session") or {}
        landing = (sess.get("landing_url") or "") + " " + (sess.get("last_url") or "")
        if host and host not in landing:
            continue

        st2, detail = rest_get(account_id, key, "calls/%s.json" % cid)
        detail = detail if isinstance(detail, dict) else {}
        tp = sess.get("touchpoints") or {}

        return {
            "call_id": cid,
            "attributed": {k: detail.get(k) for k in
                           ("source", "medium", "campaign", "referrer", "tracking_number",
                            "caller_number", "called_at", "call_status", "duration")
                           if k in detail},
            "session": {k: sess.get(k) for k in
                        ("landing_url", "referral_url", "last_url", "browser",
                         "webproperty", "score", "sid") if k in sess},
            "first_touch": tp.get("first"),
            "last_touch": tp.get("last"),
            "call_count": tp.get("call_count"),
            "url_history": (sess.get("url_history") or [])[:8],
            "numbers_seen": sess.get("numbers"),
            "cookies": [c.get("name") for c in (sess.get("cookies") or [])],
            "custom_variables": sess.get("custom_variables"),
            "google_ads_activity": web.get("google_ads_activity"),
        }, None

    return None, "no recent call has a session on %s (checked %d calls)" % (host, len(candidates))


# --------------------------------------------------------------------------- #
# browser probe
# --------------------------------------------------------------------------- #
def run_probe(url, account, click=None, wait=8000, headed=False):
    cmd = ["node", PROBE, "--url", url, "--account", str(account), "--wait", str(wait)]
    if click:
        cmd += ["--click", click]
    if headed:
        cmd += ["--headed"]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    except subprocess.TimeoutExpired:
        return None, "browser probe timed out after 180s"
    if out.returncode != 0:
        return None, "probe failed: %s" % (out.stderr or out.stdout)[-400:]
    try:
        return json.loads(out.stdout), None
    except json.JSONDecodeError:
        return None, "probe returned non-JSON: %s" % out.stdout[:300]


# --------------------------------------------------------------------------- #
# verdicts - the whole point of the tool
# --------------------------------------------------------------------------- #
def verdicts(probe):
    v = []
    s = probe.get("after_interaction") or probe.get("before_interaction") or {}
    pre = probe.get("before_interaction") or {}

    if not probe.get("script_loaded"):
        if probe.get("script_tags"):
            v.append(("BLOCKED",
                      "t.js is present in the HTML but was never requested. A script blocker, CSP rule "
                      "or consent gate is stopping it. Confirm in the browser Network tab with "
                      "blocking disabled, and check for a consent-mode gate."))
        else:
            v.append(("NO_SCRIPT",
                      "t.js is not on the page at all. Either the account's tracking tag is absent from "
                      "the template, or a CMS/template toggle suppresses it. Check the page's rendered "
                      "HTML for <script src=\"https://%s.tctm.co/t.js\">." % probe.get("account_id")))
        return v

    if pre.get("ctm") != "object":
        v.append(("NO_ENGINE",
                  "t.js was requested but window.__ctm never initialised. Look for a JS error above, "
                  "or a content blocker re-writing the response."))
        return v

    if s.get("filtered_rules") == 0:
        v.append(("NO_RULE",
                  "Script loaded, but ZERO tracking rules resolved for this exact URL. Nothing can swap. "
                  "Diff the live URL's utm_*/gclid parameters against the tracking source's match "
                  "condition - the usual cause is a campaign-year or medium mismatch "
                  "(rules present: %s, matched: 0)." % s.get("rules_count")))
    elif s.get("pools") == 0:
        v.append(("NO_POOL",
                  "A rule matched but no pool data was fetched. The target numbers are probably not "
                  "attached to this tracking source, or the pool is empty."))

    nums = s.get("numbers") or []
    tracked = [n for n in nums if n.get("tracked")]
    if nums and not tracked:
        v.append(("NOT_SWAPPED",
                  "%d phone number(s) on the page, none marked data-ctm-tracked." % len(nums)))
    elif tracked:
        v.append(("SWAPPED", "%d of %d number(s) swapped." % (len(tracked), len(nums))))

    for n in nums:
        href = n.get("tel_href")
        if not href or not n.get("tracked"):
            continue
        shown = re.sub(r"\D", "", n.get("text") or "")
        dial = re.sub(r"\D", "", href)
        if shown and dial and not (dial.endswith(shown[-10:]) or shown.endswith(dial[-10:])):
            v.append(("STALE_HREF",
                      'Visible label shows %r but the tel: href is %s. This is the signature of a '
                      'SELECTOR target applied to a tel: link: the label swaps, the href does not, '
                      'so taps dial the untracked number. The built-in click handler records the '
                      'click but does NOT rewrite the href, so analytics will report the tracking '
                      'number while the browser dials the original. Use a numeric target on tel: '
                      'links.'
                      % (n.get("text"), href)))

    # A selector target replaces innerHTML, which can destroy the anchor entirely:
    # a tel: link that becomes plain text still shows a number but is no longer dialable.
    stray = [n for n in nums if n.get("tracked") and not n.get("tel_href") and n.get("tag") == "A"]
    for n in stray:
        v.append(("LINK_REPLACED",
                  '<a> element %r is marked data-ctm-tracked but has no tel: href. A selector '
                  'target replaced its innerHTML and stripped the destination. Check whether this '
                  'was meant to remain a click-to-call link.' % n.get("text")))

    if nums and pre.get("numbers") is not None:
        before = len(pre.get("numbers") or [])
        if before == 0 and len(nums) > 0:
            v.append(("DEFERRED",
                      "No numbers existed before interaction; %d appeared after. These are rendered on "
                      "demand, so CTM's passive scan cannot reliably catch them. Re-apply on every "
                      "render: __ctm.main.runNow(scope)." % len(nums)))
    return v


# --------------------------------------------------------------------------- #
# report
# --------------------------------------------------------------------------- #
def host_of(url):
    p = urlparse(url if "//" in url else "https://" + url)
    return (p.netloc or "").replace("www.", "")


def report(probe, attr, attr_err, key_err):
    print("=" * 76)
    print("CTM DNI TRACE")
    print("  url        :", probe["url"])
    print("  account    :", probe["account_id"])
    print("  t.js reqs  :", len(probe.get("requests") or []))
    for u in (probe.get("requests") or [])[:3]:
        print("               ", u[:110])
    print("  script tags:", len(probe.get("script_tags") or []))

    for label in ("before_interaction", "after_interaction"):
        s = probe.get(label)
        if not s:
            continue
        title = "BEFORE INTERACTION" if label.startswith("before") else "AFTER INTERACTION (%s)" % probe.get("click")
        print("\n-- %s %s" % (title, "-" * max(0, 56 - len(title))))
        print("  __ctm            :", s.get("ctm"))
        if s.get("ctm") == "object":
            print("  tracking_source  :", s.get("tracking_source"))
            print("  rules/filtered   : %s / %s" % (s.get("rules_count"), s.get("filtered_rules")))
            print("  pools/mapping    : %s / %s" % (s.get("pools"), s.get("mapping")))
        nums = s.get("numbers") or []
        print("  numbers          : %d  (tel: links %s, tracked %s)"
              % (len(nums), s.get("tel_links"), s.get("tracked_count")))
        for n in nums[:10]:
            print("    <%-6s> %-30r tracked=%-6s href=%-18s visible=%s"
                  % (n.get("tag", "").lower(), n.get("text"), str(n.get("tracked")),
                     n.get("tel_href") or "-", n.get("visible")))

    print("\n" + "=" * 76)
    print("VERDICTS")
    v = verdicts(probe)
    for code, msg in (v or [("INCONCLUSIVE", "no definitive signal; inspect the states above")]):
        print("  [%s]" % code)
        for line in re.findall(r".{1,72}(?:\s|$)", msg):
            if line.strip():
                print("      " + line.strip())

    print("\n" + "=" * 76)
    print("ATTRIBUTION CROSS-CHECK (real call)")
    if key_err:
        print("  REST unavailable:", key_err)
        print("  (browser layers above still apply; add the Keychain key for the call-level evidence)")
    elif attr_err:
        print(" ", attr_err)
    elif not attr:
        print("  skipped (--no-rest)")
    else:
        print("  call id    :", attr["call_id"])
        print("  attributed :", json.dumps(attr["attributed"])[:260])
        print("  landing    :", (attr["session"].get("landing_url") or "")[:150])
        print("  referral   :", (attr["session"].get("referral_url") or "")[:110])
        print("  last touch :", json.dumps(attr["last_touch"])[:200])
        if attr.get("url_history"):
            print("  url_history:")
            for u in attr["url_history"]:
                print("     %s%s" % (u.get("host", ""), "/" + (u.get("pathname") or "")))
        if attr.get("numbers_seen"):
            print("  numbers seen:", json.dumps(attr["numbers_seen"])[:200])

    if probe.get("errors"):
        print("\n  page errors:", probe["errors"][:3])


def main():
    ap = argparse.ArgumentParser(description="Troubleshoot CTM DNI on a live site.")
    ap.add_argument("url", help="page URL (bare domain is upgraded to https://)")
    ap.add_argument("--account", required=True, help="CTM account id")
    ap.add_argument("--click", help="selector to click before re-snapshotting (click-gated numbers)")
    ap.add_argument("--wait", type=int, default=8000, help="ms to wait after load (default 8000)")
    ap.add_argument("--no-rest", action="store_true", help="skip the call-level attribution check")
    ap.add_argument("--headed", action="store_true", help="show the browser")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    url = a.url if "//" in a.url else "https://" + a.url

    probe, perr = run_probe(url, a.account, click=a.click, wait=a.wait, headed=a.headed)
    if perr:
        print("ERROR:", perr, file=sys.stderr)
        sys.exit(1)

    attr = attr_err = key_err = None
    if not a.no_rest:
        key, key_err = get_rest_key(a.account)
        if key:
            attr, attr_err = find_attribution(a.account, key, host_of(url))

    if a.json:
        print(json.dumps({"probe": probe, "verdicts": verdicts(probe),
                          "attribution": attr, "attribution_error": attr_err,
                          "credential_error": key_err}, indent=1)[:20000])
    else:
        report(probe, attr, attr_err, key_err)


if __name__ == "__main__":
    main()
