# Numbers API — gotchas confirmed against the CTM controller code

Everything below was reproduced against a live account before it was written down.
The OpenAPI export is incomplete: `POST /numbers` (create) is **not** in it, so do
not infer request shapes from the spec.

---

## 1. Purchase: flat `phone_number`, E.164, no `test` key

```http
POST /api/v1/accounts/{account_id}/numbers
{"phone_number": "+14432275944", "source_id": "twilio"}
```

| Rule | Detail |
|---|---|
| Body must be **flat** | The controller reads `params[:phone_number]` directly. Rails parameter wrapping is disabled app-wide (`wrap_parameters_by_default = false`). |
| `+` is mandatory | The controller runs `params[:phone_number].match(/^\+\d/)`. Digits only, or `+1 (443) 227-5944` without the plus, fails. |
| `source_id` optional | Accepts `twilio` / `plivo` / `telnyx`, or the codenames `A` / `B` / `C`. Omit it to get the default (Twilio, Plivo fallback). The number's search row carries `source`, so pass that. |
| **Omit `test`** | The controller does `fields[:test] = true if params[:test].present?`. The **string** `"false"` is present, so `test: "false"` buys a *trial* number. A JSON boolean `false` is also present. Omit the key entirely. |

### The 406 that looks like a bad number but isn't

```
406 {"status": "error",
     "reason": "invalid request: undefined method 'match' for an instance of ActionController::Parameters"}
```

Nothing is wrong with the number. `phone_number` arrived as a **nested object**
(for example `phone_number[number]`), so `.match` was called on a Parameters
hash and the method-level rescue re-labelled the NoMethodError as "invalid
request". Re-send it as a bare string. Check your serializer before you touch
the number.

A `406 "invalid number format"` is the real format rejection: the value did not
start with `+` and a digit.

### `virtual_phone_number` is not universal

Exactly two actions take the nested wrapper:

- `PUT|PATCH /numbers/{id}/dial_routes`
- `PUT|PATCH /numbers/update_numbers`

Every other action, including create, `receiving_numbers`, and `update_number`,
is flat. Do not generalise the wrapper.

---

## 2. Pagination: `per_page` caps at 100, `next_page` is absolute

```json
{"page": 1, "per_page": 100, "total_entries": 610, "total_pages": 7,
 "next_page": "https://api.ctm.com/api/v1/accounts/11774/receiving_numbers?page=2"}
```

- Ask for `per_page=100`; anything larger is quietly reduced. `per_page=250`
  returns 10 rows and a `next_page` — reading page 1 and stopping silently misses
  600 of 610 records and looks exactly like "this receiving number does not exist".
- `next_page` is an **absolute URL**. Follow it as-is. Do not rebuild it from a
  counter and do not append a second `?` to a path that already has one (that is
  the classic `?per_page=100&per_page=250` self-inflicted bug).
- A record loop must terminate on `next_page == null`, not on an empty page.

## 3. Numbers are stored as `+1NXXNXXXXXX`, the sheet is not

CTM returns `"+14433709847"`. A sheet holds `4433709847`. A naive
`==` comparison matches **zero** records, which again reads as "not found".

Normalise both sides before comparing:

```python
def ten(s):
    d = "".join(c for c in str(s or "") if c.isdigit())
    return d[1:] if len(d) == 11 and d.startswith("1") else d
```

## 4. One phone number can map to many receiving-number records

In one real account, a single phone number appeared as **13 separate
`receiving_numbers` records** (each with its own `id` and `filter_id`). "Find the
receiving number and attach it" is ambiguous. Decide the rule before running:

- pick the first match in a stable, documented order, or
- match on the `name` the sheet carries, or
- take a receiving-number id from the sheet.

Record which one was used. Attaching the wrong record still rings the right
phone number, but it lands on the wrong label/route and is painful to unwind,
because there is no dial-entry removal endpoint.

## 5. Sources are matched by name, and the name may not exist

- The sheet says `print`; the account may have nothing close. Substring matching
  is worse than useless: the only source containing "email" was
  *"Western Leasing Sample Email Source"*. Never bind by substring.
- Decide up front: **reuse** the first exact-name match, or **create** the
  missing source. Creating is a real change to a customer account; confirm it.
- Create is flat and reports validation errors normally:
  `POST /sources {"name": "print"}` → `200 {"source": {"id": "TSO…", "name": "print"}}`.
  An empty name returns `406 {"errors": {"name": ["can't be blank"]}}`, which is
  a useful liveness probe that creates nothing.

## 6. Base URL

Use `https://api.ctm.com/api/v1`. `api.calltrackingmetrics.com` still answers and
returns identical payloads; treat the new host as canonical so pagination links
never bounce between hosts.

---

## Credential handling — the part that actually leaks

The account key leaked **twice** in one session, both times not through the code
but through *diagnostics*. Nothing below is hypothetical.

| Trigger | Why it leaks |
|---|---|
| `security find-generic-password -g` | The value goes to **stderr** while the item record goes to stdout. Any traceback or `CalledProcessError` that includes stderr prints the key. |
| `subprocess.run(..., check=True)` on a failing command | Python's `CalledProcessError` repr includes the captured output. A failing HTTP client or shell helper dumps it. |
| `requests.exceptions.HTTPError` without a body read | The `Request` object holds headers, and `Authorization` is in the repr of an unread response. |
| A curl/`-w` diagnostic pasted into a shell | Straight onto stdout and into the command log. |
| An ad-hoc debug script that echoes the loaded value | Obvious, and still happened. |

### Rules that prevent it

1. Read the key once, at startup, into a module-level **private** name
   (`_AUTH`). Never pass it between functions as an argument, and never return it
   from a helper that a caller might print.
2. Read with `-w` and `capture_output=True`, **never** `-g` and never `check=True`:
   with `-w` the value is the whole of stdout and there is no stderr record to
   leak into.
3. `basic_auth()` must return the value to exactly one place: the header builder.
   If it is missing, fail closed with a message naming the expected entry —
   never echo what was found.
4. Never log, `print`, or include headers in an exception message. Log
   `status`, `reason`, and the **URL path**; not the request.
5. Ban the diagnostic shapes outright. To check a credential, this is the whole
   of what you may run:

```bash
security find-generic-password -s ctm-env -a ctm_<id> >/dev/null && echo present
security find-generic-password -s ctm-env -a ctm_<id> -w | wc -c   # length only
```

6. If the key does reach stdout, treat it as compromised: rotate it. Say so out
   loud rather than hoping it was truncated.

### Why `-g` misleads

`-g` prints the key on **stderr** while the item attributes go to stdout. A happy
path shows neither, so it reads as safe; the leak appears only when something else
goes wrong (an exception, a pipe, a redirect). Use `-w`, capture stdout, and never
`check=True`.
