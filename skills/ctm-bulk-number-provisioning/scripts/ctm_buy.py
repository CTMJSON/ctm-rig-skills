"""Low-level CTM REST helpers with retry on network errors.

IMPORTANT: network errors (ConnectionResetError etc.) used to escape and kill
whole runs mid-provision, orphaning paid-for numbers. req() now retries with
exponential backoff and returns (0, {...}) instead of raising.
"""
import json, time
import urllib.request, urllib.error
import config

BASIC = config.basic_auth()
BASE = config.BASE

RETRYABLE = (urllib.error.URLError, ConnectionResetError, TimeoutError, OSError)


def req(method, url, body=None, timeout=60, retries=4):
    data = json.dumps(body).encode() if body is not None else None
    last = None
    for attempt in range(retries):
        r = urllib.request.Request(
            url, data=data, method=method,
            headers={"Authorization": "Basic " + BASIC,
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
            return 0, {"error": f"network: {type(e).__name__}: {e}"}
    return 0, {"error": f"network exhausted: {last}"}


def search_ac(ac, overlays=False):
    """Carrier-A numbers only. hidden_carrier 'A' is the carrier we buy."""
    s, d = req("GET", f"{BASE}/numbers/search.json?country=US&searchby=area"
                       f"&areacode={ac}&overlays={'true' if overlays else 'false'}")
    if s != 200:
        return []
    return [n.get("number") for n in (d.get("numbers") or [])
            if n.get("hidden_carrier") == "A"]
