---
name: ctm-number-release
description: "Use when releasing (deleting) batches of CallTrackingMetrics tracking numbers from a CSV, especially when the sheet is missing account IDs or TPN (tracking number) IDs. Reconciles account names to IDs via /accounts and phone numbers to TPN IDs via /numbers, snapshots settings, deletes with resume, and verifies. Triggers: bulk release numbers, release tracking numbers, delete tracking numbers in bulk, number release list, bulk number cleanup, release these numbers, CSV of numbers to release, retired numbers."
---

# CTM Bulk Number Release

Release (DELETE) large batches of CTM tracking numbers from a spreadsheet, reconciling whatever identifiers the sheet does or doesn't provide.

Built from three real releases: **1,076 numbers** across agency 90003, 90002 and 90001 — including sheets that had account IDs but no TPN IDs, and sheets that had only account *names* in column headers.

## Why this is harder than it looks

Deleting a tracking number is irreversible. CTM does not restore deleted numbers, and a deleted number's history is not reattachable. Every one of these traps has bitten a real release:

- Sheets arrive with **any combination** of account ID, account name, phone number, TPN ID — often missing the one the DELETE endpoint needs
- **Account names are not unique.** The same name can exist 2+ times in one agency (`Shepard Toyota` had two). Picking wrong deletes the wrong customer's numbers
- **Phone numbers are stored with a `+1`** but sheets list 10 or 11 naked digits. Naive string comparison fails on 119/119 rows
- **Sheets are historical.** Often most rows are numbers released in an earlier pass — deleting blindly means 294 "not found" errors that hide whether the remaining ones are real
- **`/accounts` returns thousands of accounts** with 100/page — and returns *all* accounts the key can see, not just the agency's
- **Numbers can be misaligned** with a different sub-account than the sheet claims. You must sweep the whole agency before calling a row "already released"

This skill handles all six.

## When to Use

- A sheet lists N numbers to release (or "retire", "remove", "clean up")
- The sheet is missing account IDs **or** TPN IDs
- More than ~10 numbers, where the CTM UI is impractical
- You need an audit trail (snapshot + per-row API response) for compliance

**Not for:** one or two numbers (use the CTM UI), or buying/provisioning numbers (use `ctm-bulk-number-provisioning`).

## Prerequisites

1. **A stored CTM REST credential** in the macOS Keychain. The skill does not accept keys on the command line.
   ```bash
   security add-generic-password -s ctm-env -a ctm_<ACCOUNT_ID> -w
   ```
   The key needs `agency_admin` on the agency, or at minimum read+delete on every account in the sheet.

2. **Python 3.8+** (stdlib only — no pip installs).

3. The sheet as CSV, UTF-8 (BOM tolerated).

## Quick start

```bash
# 1. Inspect what the sheet actually provides (no API calls, no writes)
python3 release.py inspect sheet.csv

# 2. Reconcile to account IDs + TPN IDs, writing a plan file
python3 release.py reconcile sheet.csv --key-account 123456 --out plan.json

# 3. Snapshot settings (REQUIRED before any delete)
python3 release.py snapshot --key-account 123456

# 4. Delete, with resume + verification
python3 release.py release --key-account 123456

# 5. Emit the audit CSV
python3 release.py report
```

## Sheet layouts this handles

`inspect` auto-detects the layout, so you rarely need to specify it.

| Layout | Shape | Example |
|---|---|---|
| `tall` | One row per number; separate columns for account and number | `Account ID, Account Name, Number` |
| `tall_tpn` | Same, but already has a TPN ID column | `Account ID, Number, TPN ID` |
| `wide` | One column per account, numbers stacked below the header | header row of account *names*, then number rows |

For `wide` sheets there are no account IDs at all — the skill resolves account **names** from the header row.

```bash
# Force a layout if detection guesses wrong
python3 release.py inspect sheet.csv --layout wide
```

Column overrides for odd sheets:

```bash
python3 release.py reconcile sheet.csv --key-account 123456 \
  --col-account "Acct" --col-number "Phone" --col-name "Client"
```

## The reconciliation chain

`reconcile` fills in whatever the sheet is missing, in order:

1. **Account name → account ID** (only if the sheet lacks IDs)
   - Pages `/accounts?per_page=100` through every visible account
   - Exact case-insensitive match first, then punctuation-normalised match
   - **Duplicate names are resolved by evidence:** the correct account is the one that actually holds the sheet's phone number. If neither does, the row is marked `UNRESOLVED` — never guessed.
2. **Phone number → TPN ID**
   - Pages `/accounts/{id}/numbers?per_page=100` per account
   - Normalises `+1XXXXXXXXXX`, `1XXXXXXXXXX`, `XXXXXXXXXX` to one comparable key
   - 10-digit numbers missing their leading `1` are auto-repaired **and flagged** in the report
3. **Agency sweep (the misalignment check)**
   - Indexes every live number across **all** accounts the key sees
   - For every sheet number that didn't match, checks whether it exists under a *different* sub-account
   - `--sweep` records this in the plan; without it, unmatched rows are reported as merely "not found"

Every unmatched row is classified, never silently skipped:

| Class | Meaning |
|---|---|
| `MATCHED` | Number found in the stated account → will be released |
| `MISALIGNED` | Number found, but under a different sub-account → **not released**, reported for review |
| `CONFIRMED_RELEASED` | Swept the whole agency; number exists nowhere → already gone |
| `NOT_FOUND` | Unmatched, but no sweep was run → status unproven |
| `UNRESOLVED_ACCOUNT` | Duplicate account names, none holding the number |
| `MALFORMED` | Number doesn't parse as a phone number |

## Safety rules the skill enforces

These are not optional and exist because each one caused a real incident.

- **Snapshot before delete.** `release` refuses to run without a snapshot file. CTM cannot restore a deleted number; the snapshot (label, source, routing, call settings) is the only record for rebuilding.
- **Never guess a duplicate account.** Ambiguity becomes `UNRESOLVED`, not a coin flip.
- **Never delete a `MISALIGNED` number** without explicit review. The sheet said account A; the number lives in account B. That is a data problem, not a delete instruction.
- **Resume by log, never re-delete.** Each success is appended to `release_log.jsonl`; a resumed run skips anything already logged OK. Interrupted runs are safe.
- **Verify after.** `verify` re-reads each account and confirms the TPN ID is gone. A 200 response is not proof.
- **No secrets in files.** The key is read from Keychain at runtime and never written to the plan, log, or report.

## Long runs and the shell-timeout trap

Deleting ~1,000 numbers takes several minutes. On macOS, a shell session that times out **kills its background children** — a `nohup ... &` job stops mid-batch. Because the skill resumes from its log this is safe, but you'll see it appear to "stop" and need relaunching.

For anything over ~400 numbers, run it under `launchd` or `caffeinate` so it survives:

```bash
nohup caffeinate -i python3 release.py release --key-account 123456 \
  > release.out 2>&1 < /dev/null &
```

Then relaunch the same command until the log shows `DONE`. Never edit the log by hand — it is the resume state.

## The audit CSV

`report` writes the deliverable, one row per line in the original sheet:

```
Account Name, Sub-Account ID, Phone Number (E.164), Phone Number ID (TPN), API Response
```

- Released rows: `HTTP 200 - released`
- Unmatched with sweep: `NOT FOUND - confirmed released (not present in agency <id>)`
- Unmatched without sweep: `NOT FOUND - number no longer exists in account (already released)`
- Ambiguous accounts: `UNRESOLVED` in the ID column

Every sheet line appears, so the file is a complete reconciliation, not just the successes.

## Reference

See `reference/api-notes.md` for CTM API behaviour that matters during a release
(pagination, `+1` normalisation, what a DELETE actually returns, what can't be
recovered), and `reference/troubleshooting.md` for the failure modes seen in
production.

## Reporting honestly

When summarising a release upward:

- Say **"confirmed released (not present in agency X)"** only if you ran `--sweep`. Otherwise say "not found".
- Never say a number is *recoverable*. The snapshot preserves **configuration** so a number can be rebuilt; the number itself is gone.
- Report `MISALIGNED` and `UNRESOLVED` counts separately — they are open questions, not completed work.
