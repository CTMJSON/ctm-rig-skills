# ctm-bulk-number-provisioning

Buy and fully configure CTM tracking numbers from a spreadsheet at scale, including
backfilling area codes that have no carrier inventory yet.

## Inputs

A CSV with one row per number. Default column layout:

| Col | Field |
|---|---|
| 0 | CTM account number |
| 1 | Tracking source name (matched **exactly** against the account's sources) |
| 2 | Area code |
| 3 | Number description (becomes the number name) |
| 4 | Receiving number to dial |
| 5 | Target number |
| 6 | location_name custom field |

Columns 7–14 are written by the scripts (tracking id, number, receiving id, response
codes) and are how a re-run knows which rows are already done.

## Credentials

The account's base64 Basic-auth blob in the macOS Keychain:

```bash
security add-generic-password -s ctm-env -a ctm_123456 -U   # hidden prompt
```

Read at runtime from `service=ctm-env`, `account=ctm_<ACCOUNT_ID>`; override the
service with `CTM_KEYCHAIN_SERVICE`. See `docs/SECRETS-POLICY.md` in the monorepo.
The key is never accepted as an argument, logged, or printed.

## Destructive

Purchases are real and bill immediately. Configure before the first purchase:

- which receiving-number record to use (one phone number can have many),
- what to do when a sheet source name has no exact match — create it (`--create-source`)
  or stop.

## Usage

```bash
export CTM_ACCOUNT_ID=123456
export CTM_SHEET=/absolute/path/numbers.csv

python3 scripts/backfill.py --dry-run            # stock check, buys nothing
python3 scripts/backfill.py --codes 443,585      # buy + configure those codes
python3 scripts/backfill.py --retry --interval 7200 --deadline '2026-12-11 18:00'
python3 scripts/verify_all_dial.py               # find duplicate dial entries
python3 scripts/reconcile_orphans.py --dry-run   # adopt numbers missing from the sheet
./scripts/leak-guard.sh                          # credential-leak regression check
```

## Scheduled runs

For inventory that appears hours or days later, install the LaunchAgent template so
the job outlives the terminal:

```bash
cp scripts/com.example.backfill907.plist ~/Library/LaunchAgents/com.you.backfill.plist
# replace __ACCOUNT_ID__, __SCRIPT_DIR__, __HOME__, __YOUR_LABEL__, then:
plutil -lint ~/Library/LaunchAgents/com.you.backfill.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.you.backfill.plist
```

Use `StartCalendarInterval`, not `StartInterval` — an interval job in the field stopped
firing after two runs with an empty error log. Verify the `runs` counter increments at
the expected time, not just at load. `scripts/scheduled-backfill.sh` handles the lock,
the deadline and the stop-once-filled check.

## Read this first

`reference/api-gotchas.md` records the request shapes and pagination rules that are not
in the published API spec: the flat E.164 purchase body, why `test` must be omitted, the
100-row page cap, `next_page` handling, and the keychain diagnostics that leak the key.
