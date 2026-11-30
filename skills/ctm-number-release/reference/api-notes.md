# CTM API notes for number releases

Behaviour confirmed against the live v1 API during real release runs. Endpoints
are `https://api.calltrackingmetrics.com/api/v1`.

## Authentication

Basic auth with the per-account key stored as `service=ctm-env,
account=ctm_<ACCOUNT_ID>` in the macOS Keychain:

```bash
security add-generic-password -s ctm-env -a ctm_123456 -w
```

The key must be `agency_admin` (or hold read+delete) on every account in the
sheet. One agency-admin key covers all sub-accounts, so you usually need only
one credential per agency.

## Endpoints used

| Purpose | Endpoint |
|---|---|
| List accounts | `GET /accounts?per_page=100&page=N` |
| Account detail | `GET /accounts/{id}` |
| List numbers | `GET /accounts/{id}/numbers?per_page=100&page=N` |
| Delete a number | `DELETE /accounts/{id}/numbers/{tpn_id}` |

There is **no** agency-name endpoint — `/agencies.json` and
`/agencies/{id}.json` return `404 invalid request`. Agency identity comes from
each account's `agency_id` field. Available agency IDs to filter on:
`agency_id`.

## Pagination

Always paginate. `per_page=100` is the practical maximum.

| Collection | Typical size |
|---|---|
| `/accounts` under a large agency | hundreds to a few thousand |
| `/numbers` per account | single digits to a few hundred |

Response shape:

```json
{"page":1,"per_page":100,"total_entries":689,"total_pages":7,
 "next_page":"...","previous_page":null,"accounts":[...]}
```

The collection key varies (`accounts`, `numbers`), so the script reads
`total_pages` / `next_page` and takes the first list value in the payload.

**Important:** `/accounts` returns every account the key can see. For an
agency-admin key that is the whole agency, which is what makes the misalignment
sweep possible — but do not assume the count equals the sheet's account count.

## Numbers response fields

Useful keys on each number object:

| Field | Notes |
|---|---|
| `id` | The TPN ID (`TPN...`). This is what DELETE needs. |
| `number` | **E.164 with a leading `+`**, e.g. `+15550100123` |
| `name` | The label / description, usually `Account : Campaign : pNN : aN : ...` |
| `active` | Boolean. `false` means already released or deactivated. |
| `status` | Observed values: `active`, `stopped` |
| `source` / `filter_id` | Tracking source linkage |
| `call_setting` | Routing configuration |

### The `+1` trap

Sheets list `15550100123`; the API returns `+15550100123`. A naive string
compare fails on **every** row. Some sheets also drop the leading `1` entirely
(10 digits). Always normalise both sides:

```python
def n11(value):
    d = re.sub(r"\D", "", value or "")
    return "1" + d if len(d) == 10 else d
```

The script flags 10-digit repairs in the report rather than silently fixing them.

## What DELETE actually returns

- `200` with a JSON body (sometimes `{"status":"success"}`) on success
- `204` with an empty body is also acceptable
- `404` if the TPN ID does not exist in that account — this is what an
  already-released number looks like, and it is **not** an error worth failing on
- Other `4xx` means the key lacks delete permission on that account

A `200` is **not proof** the number is gone. Always re-read
`/accounts/{id}/numbers` and confirm the TPN ID is absent. The `verify`
subcommand does this.

## What cannot be recovered

- Deleted numbers are **not restorable** by CTM
- The number's call history is not reattachable to a new number
- Toll-free numbers may return to vendor inventory and be reassigned to another
  CTM customer later

Therefore: **snapshot before delete**. The snapshot preserves label, source,
routing and call settings so the configuration can be rebuilt on a new number —
it does not preserve the number itself. Never describe a snapshot as making a
number "recoverable".

## Rate limits and timing

No hard rate limit was hit during runs of ~1,000 deletes at 0.2s spacing.
Deleting is fast; **listing is the slow part** — an agency sweep of 689 accounts
took roughly 90 seconds. Budget a few minutes for anything involving a sweep.

Spotting a hydrate/partial response: if `/numbers` returns fewer entries than
`total_entries`, paginate properly rather than assuming a short list is complete.

## Detecting "already released" vs "never existed"

A row that does not match its stated account has three possible meanings:

1. Already released (most common on historical sheets)
2. Reassigned to a different sub-account (misalignment)
3. Never existed / typo

Only an agency-wide sweep distinguishes (1) from (2). Without a sweep the honest
label is "not found", not "already released".
