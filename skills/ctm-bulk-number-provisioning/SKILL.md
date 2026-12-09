---
name: ctm-bulk-number-provisioning
description: Use when purchasing and configuring many CTM tracking numbers from a spreadsheet at scale (dozens to thousands), especially when inventory is unavailable and must be backfilled over hours or days, or when numbers need receiving numbers, tracking sources, names, and custom fields applied in bulk. Triggers: bulk buy numbers, provision tracking numbers from a sheet, backfill numbers, buy numbers for these area codes, no inventory for this area code, overnight number run.
---

# CTM Bulk Number Provisioning

Buy and fully configure large batches of CTM tracking numbers from a spreadsheet,
including waiting out vendor inventory shortages.

Read [`reference/api-gotchas.md`](reference/api-gotchas.md) before the first write.
Every item in it was reproduced against a live account, and each one has already
cost a run.

## When to Use

- A sheet lists N rows needing tracking numbers (area code, receiving number, source, description, location)
- More than ~20 numbers, where manual entry is infeasible
- Inventory is scarce and needs repeated sweeps over hours/days
- Numbers need post-purchase configuration (routing, source, name, custom fields)

**Not for:** one or two numbers (use the CTM UI), or accounts lacking a per-account REST credential.

## Prerequisites

1. **Per-account Basic Auth in Keychain**, named `ctm_<account_id>`. Store with a hidden
   prompt so the value never enters shell history:
   `security add-generic-password -s ctm-env -a ctm_123456 -U`
2. **Verify the credential resolves to the expected account** before buying anything:
   `GET /accounts/{id}.json` and check the returned name. A token can silently map to a different sub-account.
3. **Sheet copied out of `~/Downloads`** — macOS TCC blocks LaunchAgents from writing there. Scheduled runs fail with `PermissionError` while `launchctl list` still reports `exit 0`.
4. **Decide the two ambiguity rules before the first purchase** — see below.

## Decide Before You Buy

Two questions have no safe default. Answer both, in writing, before the first purchase.

**Which receiving number?** One phone number routinely maps to many
`receiving_numbers` records (13 in a real account). Pick by name, by id from the
sheet, or first match in server order — but choose, and record the choice.

**Which source?** Match the sheet's name **exactly**. If the account has nothing by
that name, stop and ask: create it (`--create-source`) or reuse an existing source.
Never bind by substring — the only source containing "email" in one account was
"Western Leasing Sample Email Source", which is the wrong tag for an email row.

## The Five Steps (order matters)

| # | Action | Endpoint |
|---|---|---|
| 1 | Buy | `POST /numbers` `{"phone_number": "+1XXXXXXXXXX", "source_id": "twilio"}` |
| 2 | Create/reuse receiving number | `POST /receiving_numbers` `{"number": "..."}` |
| 3 | Attach receiving number | `POST /numbers/{TPN}/receiving_numbers/{RPN}/add` |
| 4 | Attach source | `POST /sources/{TSO}/numbers/{TPN}/add` |
| 5 | Name + custom field | `POST /numbers/{TPN}/update_number` |

**Step 1 details that bite:**

- The body is **flat**. Rails parameter wrapping is disabled, so a nested
  `phone_number` object returns a `406` whose message names `phone_number` and
  `.match`; that error blames your serializer, not the number.
- The number must start with `+` (the controller matches `/^\+\d/`). Digits only fails.
- **Omit `test` entirely.** Any present value, including the string `"false"`, buys a
  trial number instead of a real one. There is no "safe" value for it.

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

The purchase is also the one irreversible step, so log it to an append-only file
before configuring. When a buy silently succeeds but the script dies before the
sheet write, that log is the only way to find the number.

### Retry network errors, don't let them escape

Bare `urllib` raises `ConnectionResetError` / `OSError` — these killed whole
runs. Wrap with exponential backoff and return `status=0` rather than raising.

### Page to the end, and normalise numbers

`per_page` caps at **100**, so reading page 1 of a 610-record list hides almost
everything and looks exactly like "not found". Follow `next_page` as an absolute
URL. CTM returns `+1NXXNXXXXXX` while sheets hold `NXXNXXXXXX`, so compare on
digits with the leading 1 stripped.

### Re-search within a run

A single empty search is **not** proof a code is out. Inventory appears in
narrow windows. Poll again before abandoning an area code.

### Carrier filter

Carrier A = `hidden_carrier == "A"` (usually Twilio). Overlays are usually
carrier B (Plivo). Confirm which carrier the project requires and filter hard —
B is often abundant and will otherwise get purchased.

## Inventory Reality

- Search returns **one page**; for the number list, `per_page` caps at 100 (see above)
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

Run every 1–2 hours for a bounded window. `backfill.py --retry --interval 7200
--deadline 'YYYY-MM-DD HH:MM'` does this in-process for a foreground run. For a
job that must outlive the terminal, use the LaunchAgent template
`scripts/com.example.backfill907.plist` plus `scripts/scheduled-backfill.sh`.

Use **`StartCalendarInterval`, not `StartInterval`**. An interval job stopped
firing after two runs while `launchctl list` still showed it loaded with exit 0
and an empty error log — a silent stop that looks exactly like "no inventory yet".
After installing, prove the schedule fires: the `runs` counter from `launchctl
print gui/$(id -u)/<label>` must increment at the expected time, not just at load.


One pass per fire. The wrapper owns the lock, the deadline and the stop-once-filled
check, so a schedule change never requires editing the plist.

launchd does not inherit the login environment. The plist must set `PATH` and
`HOME`, and pass `CTM_ACCOUNT_ID` / `CTM_SHEET`. The credential itself is read
from the login keychain at runtime; if macOS prompts for keychain access on the
first background read, the pass blocks and the job silently does nothing.

```bash
LOCK=".backfill.lock"
if [ -f "$LOCK" ] && [ -z "$(find "$LOCK" -mmin +90)" ]; then
  echo "skipped: previous run active"; exit 0
fi
trap 'rm -f "$LOCK"' EXIT; touch "$LOCK"
```

A detached loop must survive the shell that started it. If the process is a
child of an interactive session it dies with that session, silently: the lock
disappears and no further log lines appear. Run it under `launchd`/`nohup` assigned
to a project directory, and confirm after the first sleep that the process still
exists.

## Reconciling Orphans

Periodically compare account numbers against sheet tracking IDs. Any number in
the account but not in the sheet is an orphan:

```
GET /numbers?per_page=100&page=N   (follow next_page)
```

Reconcile by matching area code + source to a blank row, then run `configure()`.

## Scripts

| Script | Purpose |
|---|---|
| `scripts/config.py` | Account, keychain, sheet path — edit first |
| `scripts/ctm_buy.py` | HTTP + retry + paging + carrier-A search + buy |
| `scripts/provision.py` | The five steps, idempotent |
| `scripts/backfill.py` | Buy for all blank rows (`--dry-run`, `--codes`, `--retry`, `--create-source`) |
| `scripts/scheduled-backfill.sh` | One scheduled pass: lock, deadline, one log line per pass |
| `scripts/com.example.backfill907.plist` | LaunchAgent template (`StartCalendarInterval`) |
| `scripts/verify_all_dial.py` | Audit for duplicate dial entries |
| `scripts/reconcile_orphans.py` | Adopt orphaned numbers |

Set env vars: `CTM_ACCOUNT_ID`, `CTM_SHEET` (absolute path), `CTM_KEYCHAIN_SERVICE`.

## Common Mistakes

| Mistake | Consequence |
|---|---|
| Configure before persisting row | Crash orphans a paid number permanently |
| Call `add` without checking existing dial | Duplicate leg, unfixable via API |
| Trust `200 success` | Silently ignored requests look successful |
| Send digits without `+` | Real 406, nothing purchased |
| Nest `phone_number` in a wrapper | 406 that blames the number; actually your serializer |
| Send `test: "false"` | Trial number, not a real one |
| Read page 1 only (per_page > 100) | 10 of 610 records; looks like "not found" |
| Compare `+1443…` to `443…` | Zero matches; looks like "not found" |
| Bind a source by substring | Wrong tag on every row in the batch |
| Sheet in `~/Downloads` | Scheduled runs silently fail on TCC |
| Assume overlays = carrier A | Usually Plivo/B; wrong carrier purchased |

## Credential Safety

The account key leaked **twice** in a single session, both times through
diagnostics rather than the main code path. Rotate immediately if any command
prints the blob.

| Do not run | Why |
|---|---|
| `security find-generic-password -g` | Writes the secret to **stderr**, where an exception prints it |
| `subprocess.run(..., check=True)` on the key read | `CalledProcessError` embeds captured output |
| Any ad-hoc script that echoes the loaded value | Prints the key to the cron shell; happened |
| `print(headers)` / request reprs | `Authorization` is in both |

Allowed, value never shown: `security find-generic-password -s ctm-env -a ctm_<id> >/dev/null && echo present`, or `… -w | wc -c` for a length.

If a key does reach stdout, say so explicitly and rotate — do not assume the
truncated output is harmless.

## Cleanup

Remove the LaunchAgent and its plist when done; leave `*.log` files as the audit
trail (`purchases.log`, `links.log`, `sources.log`, `updates.log`, `provision.log`).
