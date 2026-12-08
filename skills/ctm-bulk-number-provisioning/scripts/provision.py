"""Provision ONE tracking number end-to-end. Single source of truth.

Order:
  1. buy                    POST /numbers                              -> TPN
  2. receiving number       POST /receiving_numbers                    -> RPN (reuse if exists)
  3. attach receiving #     POST /numbers/{TPN}/receiving_numbers/{RPN}/add
  4. attach tracking source POST /sources/{TSO}/numbers/{TPN}/add
  5. name + location_name   POST /numbers/{TPN}/update_number

CRITICAL: step 3 must run EXACTLY ONCE. CTM only APPENDS dial entries and has
no working remove endpoint (POST .../remove, DELETE all 404). A second add
leaves a duplicate simultaneous leg that can only be cleared in the UI.
"""
import json, os, unicodedata
from datetime import datetime, timezone
import ctm_buy
from ctm_buy import req, BASE, page_all, ten

LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "provision.log")


def norm(s):
    return unicodedata.normalize("NFKC", s or "").strip().lower()


def _log(**kw):
    kw["ts"] = datetime.now(timezone.utc).isoformat()
    with open(LOG, "a") as f:
        f.write(json.dumps(kw) + "\n")


def load_sources():
    """Exact name -> id. First exact match wins; no substring fallback."""
    out = {}
    for x in page_all("sources", "sources"):
        out.setdefault(norm(x.get("name")), x["id"])
    return out


def ensure_source(name, create=False):
    """Return (id, how). With create=False a missing source is an error, never a guess."""
    srcs = load_sources()
    sid = srcs.get(norm(name))
    if sid:
        return sid, "exists"
    if not create:
        return None, "missing"
    s, d = req("POST", f"{BASE}/sources", {"name": name})
    sid = (d.get("source") or {}).get("id")
    return (sid, "created") if s == 200 and sid else (None, f"create_failed_{s}")


def current_state(tpn):
    try:
        s, d = req("GET", f"{BASE}/numbers/{tpn}.json")
    except Exception:
        return None
    return d if s == 200 else None


def dial_ids(d):
    return [x.get("id") for x in ((d or {}).get("route_to", {}).get("dial") or [])]


def find_receiving_numbers(number):
    """All receiving_numbers records for a phone number, in server order.

    One phone number routinely has many records (13 in one real account), so a
    caller must state which match it wants rather than assuming uniqueness.
    ten() strips the +1 that CTM always stores but sheets never carry.
    """
    want = ten(number)
    return [x for x in page_all("receiving_numbers", "receiving_numbers")
            if ten(x.get("number")) == want]


def find_receiving_number(number):
    """First match in server order. Document this choice in the run log."""
    hits = find_receiving_numbers(number)
    return hits[0]["id"] if hits else None


def ensure_receiving_number(number, create=False):
    rid = find_receiving_number(number)
    if rid:
        return rid, "exists"
    if not create:
        return None, "missing"
    s, d = req("POST", f"{BASE}/receiving_numbers", {"number": number})
    if s == 200 and (d.get("receiving_number") or {}).get("id"):
        return d["receiving_number"]["id"], "created"
    return None, f"create_failed_{s}"


def configure(tpn, receiving_number, source_name, description, location_name,
              sources=None, create_source=False):
    out = {"tpn": tpn, "rn": None, "source": None, "details": None, "errors": []}
    sources = sources if sources is not None else load_sources()
    if current_state(tpn) is None:
        out["errors"].append("cannot read number"); return out

    # step 3 - never add twice
    rid, rstatus = ensure_receiving_number(receiving_number)
    if not rid:
        out["errors"].append(f"rn:{rstatus}"); return out
    out["rn"] = rid
    existing = dial_ids(current_state(tpn))
    if rid in existing:
        out["rn_link"] = f"already_linked({len(existing)})"
    else:
        s, resp = req("POST", f"{BASE}/numbers/{tpn}/receiving_numbers/{rid}/add", {})
        if s != 200:
            out["errors"].append(f"rn_add_{s}"); return out
        after = dial_ids(current_state(tpn))
        if rid not in after:
            out["errors"].append("rn_add_not_verified"); return out
        out["rn_link"] = f"linked({len(after)})"

    # step 4
    sid = sources.get(norm(source_name))
    if not sid and create_source:
        sid, how = ensure_source(source_name, create=True)
        out["source_how"] = how
    if not sid:
        out["errors"].append(f"no_source_match:{source_name}")
    else:
        out["source"] = sid
        cur = ((current_state(tpn) or {}).get("source") or {}).get("id")
        if cur == sid:
            out["source_link"] = "already_set"
        else:
            s, resp = req("POST", f"{BASE}/sources/{sid}/numbers/{tpn}/add", {})
            if s != 200:
                out["errors"].append(f"source_add_{s}")
            else:
                got = ((current_state(tpn) or {}).get("source") or {}).get("id")
                out["source_link"] = "set" if got == sid else "source_not_verified"
                if got != sid:
                    out["errors"].append("source_not_verified")

    # step 5
    if description or location_name:
        payload = {"name": description}
        if location_name:
            payload["custom_fields"] = {"location_name": location_name}
        s, resp = req("POST", f"{BASE}/numbers/{tpn}/update_number", payload)
        if s != 200 or (resp or {}).get("status") != "success":
            out["errors"].append(f"details_{s}")
        else:
            nd = current_state(tpn) or {}
            cf = {c.get("api_name"): c.get("value") for c in (nd.get("custom_fields") or [])}
            okd = nd.get("name") == description and (
                not location_name or cf.get("location_name") == location_name)
            out["details"] = "ok" if okd else "details_not_verified"
            if not okd:
                out["errors"].append("details_not_verified")

    _log(kind="configure", **{k: v for k, v in out.items() if k != "errors"},
         errors=out["errors"])
    return out


def buy_and_configure(phone_number, row, on_purchase=None, source_id=None):
    """row keys: b (source), d (description), e (receiving), g (location).

    on_purchase(tpn, number) fires IMMEDIATELY after a successful buy and
    before any configuration, so the caller can persist the sheet row. A crash
    after purchase then leaves a recoverable row instead of an invisible number.
    """
    tpn, number = ctm_buy.buy(phone_number, source_id=source_id)
    if not tpn:
        return False, None, None, {"error": "buy_failed", "detail": number}
    _log(kind="purchase", tpn_id=tpn, number=number,
         requested=phone_number, description=row.get("d"))
    if on_purchase:
        try:
            on_purchase(tpn, number)
        except Exception as e:
            _log(kind="persist_failed", tpn_id=tpn, number=number, error=str(e))
    res = configure(tpn, row["e"], row["b"], row["d"], row.get("g", ""))
    return True, tpn, number, res
