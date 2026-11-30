---
name: ctm-bulk-number-provisioning
description: Use when purchasing and configuring many CTM tracking numbers from a spreadsheet at scale (dozens to thousands), especially when inventory is unavailable and must be backfilled over hours or days, or when numbers need receiving numbers, tracking sources, names, and custom fields applied in bulk.
---

# CTM Bulk Number Provisioning

Buy and fully configure large batches of CTM tracking numbers from a spreadsheet, including waiting out vendor inventory shortages.

## When to Use

- A sheet lists N rows needing tracking numbers (area code, receiving number, source, description, location)
- More than ~20 numbers, where manual entry is infeasible
- Inventory is scarce and needs repeated sweeps over hours/days
- Numbers need post-purchase configuration (routing, source, name, custom fields)

**Not for:** one or two numbers (use the CTM UI), or accounts lacking a per-account REST credential.

## Prerequisites

1. **Per-account Basic Auth in Keychain**, named `ctm_<account_id>`:
   `setkey ctm_123456:<access>:<secret>`
2. **Verify the credential resolves to the expected account** before buying anything:
   `GET /accounts/{id}.json` and check the returned name. A token can silently map to a different sub-account.
3. **Sheet copied out of `~/Downloads`** — macOS TCC blocks LaunchAgents from writing there. Scheduled runs fail with `PermissionError` while `launchctl list` still reports `exit 0`.

## The Five Steps (order matters)

| # | Action | Endpoint |
|---|---|---|
| 1 | Buy | `POST /numbers` `{"phone_number": "...", "test": false}` |
| 2 | Create/reuse receiving number | `POST /receiving_numbers` `{"number": "..."}` |
| 3 | Attach receiving number | `POST /numbers/{TPN}/receiving_numbers/{RPN}/add` |
| 4 | Attach source | `POST /sources/{TSO}/numbers/{TPN}/add` |
| 5 | Name + custom field | `POST /numbers/{TPN}/update_number` |

### Step 3 must run EXACTLY ONCE

**CTM has no working dial-entry removal endpoint.** All of these 404:

```
POST   /numbers/{TPN}/receiving_numbers/{RPN}/remove
DELETE /numbers/{TPN}/receiving_numbers/{RPN}/remove
DELETE /numbers/{TPN}/receiving_numbers/{RPN}/add
POST   /numbers/{TPN}/dial_routes/remove
```

`update_number` accepts `virtual_phone_number.dial_route` changes and returns
`200 {"status":"success"}` but **silently ignores them** — the dial array never
shrinks, not even switching to `account_level`.

Only working removal: `DELETE /receiving_numbers/{RPN}` — but that deletes the
whole receiving number and only helps when the duplicate is a *separate* RPN
record, not when the same RPN id appears twice in `dial`.

**Therefore:** always read current state and check `RPN in dial` before calling
`add`. A repeat add creates a duplicate simultaneous leg (double ring, double
per-minute billing) that must be cleared in the UI.

### Verify every step by re-reading

CTM returns `200 {"status":"success"}` for requests it ignores. Confirm state:

- after step 3: `RPN in route_to.dial`
- after step 4: `number.source.id == TSO`
- after step 5: `name` and `custom_fields[location_name]` match

## Critical Patterns

### Persist the sheet row immediately after purchase

Buy → write row → configure. If you configure first, a crash (network reset
mid-provision killed 3 of 5 runs in one evening) leaves a **paid-for number that
exists only in CTM** with no sheet row. Orphaned numbers are invisible forever.

```python
def persist(tpn, num):
    row[7], row[8] = tpn, num
    write_sheet()
ok, tpn, num, res = buy_and_configure(pn, rowinfo, on_purchase=persist)
```

### Retry network errors, don't let them escape

Bare `urllib` raises `ConnectionResetError` / `OSError` — these killed whole
runs. Wrap with exponential backoff and return `status=0` rather than raising.

### Re-search within a run

A single empty search is **not** proof a code is out. Inventory appears in
narrow windows. Poll again before abandoning an area code.

### Carrier filter

Carrier A = `hidden_carrier == "A"` (usually Twilio). Overlays are usually
carrier B (Plivo). Confirm which carrier the project requires and filter hard —
B is often abundant and will otherwise get purchased.

## Inventory Reality

- Search returns a **capped ~20–30 results** per call with no working pagination (`per_page`, `page`, `limit` all ignored)
- Transient one-off results appear and vanish — **never trust a single poll**; verify over 10+ polls before reporting stock
- Toll-free: 833/844/855/866/877/888 have stock; **800 reliably has none**
- Some codes are structurally starved for days, then suddenly yield. Keep sweeping.

## Substitutions/Overlays

When a code is dry, ask the customer for approved alternates rather than
silently choosing. Record the substitution in a log so it's auditable.

```python
SUBSTITUTES = {"404": ["678"], "214": ["972", "945", "469"]}
```

Try each in order; fall through to the next when stock is empty.

## Scheduling

Run every 1–2 hours for a bounded window. Use a **lock file** so overlapping
runs skip cleanly, and add a **date guard** so an hourly sprint can't run forever.

```bash
LOCK=".backfill.lock"
if [ -f "$LOCK" ] && ! find "$LOCK" -mmin +30 | grep -q .; then
  echo "skipped: previous run active"; exit 0
fi
trap 'rm -f "$LOCK"' EXIT; touch "$LOCK"
```

## Reconciling Orphans

Periodically compare account numbers against sheet tracking IDs. Any number in
the account but not in the sheet is an orphan:

```
GET /numbers.json?per_page=250&page=N   (paginate)
```

Reconcile by matching area code + source to a blank row, then run `configure()`.

## Scripts

| Script | Purpose |
|---|---|
| `scripts/config.py` | Account, keychain, sheet path — edit first |
| `scripts/ctm_buy.py` | HTTP + retry + carrier-A search |
| `scripts/provision.py` | The five steps, idempotent |
| `scripts/backfill.py` | Buy for all blank rows (`--dry-run`, `--codes`) |
| `scripts/verify_all_dial.py` | Audit for duplicate dial entries |
| `scripts/reconcile_orphans.py` | Adopt orphaned numbers |

Set env vars: `CTM_ACCOUNT_ID`, `CTM_SHEET` (absolute path).

## Common Mistakes

| Mistake | Consequence |
|---|---|
| Configure before persisting row | Crash orphans a paid number permanently |
| Call `add` without checking existing dial | Duplicate leg, unfixable via API |
| Trust `200 success` | Silently ignored requests look successful |
| Single-poll stock check | False "available" reports |
| Sheet in `~/Downloads` | Scheduled runs silently fail on TCC |
| Assume overlays = carrier A | Usually Plivo/B; wrong carrier purchased |
| Bulk-buy without confirming `test` flag | `test:true` = free test numbers, not real |

## Cleanup

Remove the LaunchAgent and its plist when done; leave `*.log` files as the audit
trail (`purchases.log`, `links.log`, `sources.log`, `updates.log`, `provision.log`).