"""Low-level CTM REST helpers with retry on network errors.

IMPORTANT: network errors (ConnectionResetError etc.) used to escape and kill
whole runs mid-provision, orphaning paid-for numbers. req() retries with
exponential backoff and returns (0, {...}) instead of raising.

The credential is read once here and kept private: never log, print, or format a
request object, and never include headers in an error.
"""
import json, time
import urllib.request, urllib.error
import config

_AUTH = config.basic_auth()
BASE = config.BASE
PER_PAGE = config.PER_PAGE

RETRYABLE = (urllib.error.URLError, ConnectionResetError, TimeoutError, OSError)


def req(method, url, body=None, timeout=60, retries=4):
    data = json.dumps(body).encode() if body is not None else None
    last = None
    for attempt in range(retries):
        r = urllib.request.Request(
            url, data=data, method=method,
            headers={"Authorization": "Basic " + _AUTH,
                     "Content-Type": "application/json",
                     "Accept": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=timeout) as resp:
                return resp.status, json.loads(resp.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            try: payload = json.loads(e.read().decode() or "{}")
            except Exception: payload = {}
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(2 ** attempt); last = e; continue
            return e.code, payload
        except RETRYABLE as e:
            last = e
            if attempt < retries - 1:
                time.sleep(2 ** attempt); continue
            return 0, {"error": f"network: {type(e).__name__}"}
    return 0, {"error": f"network exhausted: {type(last).__name__ if last else 'unknown'}"}


def page_all(path, key, max_pages=200):
    """Follow next_page to the end. per_page is capped at 100 server-side.

    next_page is an absolute URL: use it as-is. Never rebuild the URL from a
    page counter (that doubles the query string) and never stop at page 1.
    """
    url = path if path.startswith("http") else f"{BASE}/{path.lstrip('/')}"
    if "per_page=" not in url:
        url += ("&" if "?" in url else "?") + f"per_page={PER_PAGE}"
    out, pages = [], 0
    while url and pages < max_pages:
        status, d = req("GET", url)
        if status != 200:
            raise RuntimeError(f"GET failed ({status}) for {url.split('?')[0]}")
        out.extend(d.get(key) or [])
        url = d.get("next_page")
        pages += 1
    return out


def ten(s):
    """Normalise to 10 digits. CTM stores +1NXXNXXXXXX; sheets hold NXXNXXXXXX."""
    d = "".join(c for c in str(s or "") if c.isdigit())
    return d[1:] if len(d) == 11 and d.startswith("1") else d


def search_ac(ac, overlays=False):
    """Carrier-A numbers only. hidden_carrier 'A' is the carrier we buy."""
    s, d = req("GET", f"{BASE}/numbers/search?country=US&searchby=area"
                       f"&areacode={ac}&overlays={'true' if overlays else 'false'}")
    if s != 200:
        return []
    return [n.get("number") for n in (d.get("numbers") or [])
            if n.get("hidden_carrier") == "A"]


def buy(phone_number, source_id=None):
    """Buy one number. Returns (tpn_id, number) or (None, error_dict).

    phone_number MUST be E.164 with the plus: the controller matches /^\\+\\d/.
    `test` is omitted on purpose: any present value, including "false", buys a
    trial number instead of a real one.
    """
    body = {"phone_number": phone_number}
    if source_id:
        body["source_id"] = source_id
    s, d = req("POST", f"{BASE}/numbers", body)
    num = d.get("number") if isinstance(d.get("number"), dict) else None
    if s == 200 and num and num.get("id"):
        return num["id"], num.get("number")
    return None, {"status": s, "reason": (d.get("reason") or d.get("status") or "")[:200]}
