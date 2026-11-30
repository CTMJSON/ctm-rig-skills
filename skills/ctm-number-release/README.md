# ctm-number-release

Release (delete) batches of CallTrackingMetrics tracking numbers from a spreadsheet — reconciling whatever identifiers the sheet does or doesn't give you.

Built from three real releases: **1,076 numbers** across three agencies, including sheets that had account IDs but no TPN IDs, and sheets that had only account *names* as column headers.

---

## The problem

Deleting a tracking number is irreversible. CTM does not restore deleted numbers, and the history doesn't reattach to a new one. The expensive mistakes are all reconciliation mistakes:

- Sheets arrive with **any combination** of account ID, account name, phone number, TPN ID — often missing the one `DELETE` needs
- **Account names aren't unique.** Two accounts can share one name. Picking wrong deletes another customer's numbers.
- Numbers are stored as `+1XXXXXXXXXX` but sheets list 10 or 11 naked digits — naive comparison fails on *every* row
- Sheets are **historical**: most rows were already released in an earlier pass
- A number can live under a **different sub-account** than the sheet claims

This tool reconciles all of it, and refuses to delete anything it isn't sure about.

## What it does

```
sheet.csv ──> inspect ──> reconcile ──> snapshot ──> release ──> verify ──> report
              (layout)     (IDs)        (settings)   (DELETE)    (proof)    (CSV)
```

| Step | Purpose |
|---|---|
| `inspect` | Detect sheet layout and what identifiers are present. No API calls. |
| `reconcile` | Resolve account names→IDs and numbers→TPN IDs. Optional agency sweep. |
| `snapshot` | Capture full settings. **Required before any delete.** |
| `release` | DELETE with per-number logging and safe resume. |
| `verify` | Re-read each account and confirm the TPN is gone. |
| `report` | Write the audit CSV — one row per sheet line. |

## Quick start

```bash
# 1. Store a credential (never passed on the command line)
security add-generic-password -s ctm-env -a ctm_123456 -w

# 2. Look at the sheet (no API calls, no writes)
python3 release.py inspect sheet.csv

# 3. Reconcile to account IDs + TPN IDs
python3 release.py reconcile sheet.csv --key-account 123456 \
  --sweep --agency-label 90001

# 4. Snapshot (required — refuses to delete without it)
python3 release.py snapshot --key-account 123456

# 5. Release, then prove it
python3 release.py release --key-account 123456
python3 release.py verify  --key-account 123456

# 6. Audit CSV
python3 release.py report
```

Requires **Python 3.8+** and macOS Keychain. No pip installs — stdlib only.

## Sheet layouts supported

Auto-detected; override with `--layout`.

**Tall** — one row per number:

```csv
Account ID,Account Name,Number
123456,Alpha Corp,15550100123
```

**Wide** — one column per account, numbers stacked below the header:

```csv
Alpha Corp,Beta LLC,Gamma Inc
15550100123,15550100145,15550100167
```

Odd column names can be mapped explicitly:

```bash
python3 release.py reconcile sheet.csv --key-account 123456 \
  --col-account "Acct" --col-number "Phone" --col-name "Client"
```

## How each row is classified

Nothing is silently skipped.

| Class | Meaning | Deleted? |
|---|---|---|
| `MATCHED` | Number found in the stated account | **Yes** |
| `MISALIGNED` | Number found, but under a *different* sub-account | No — needs review |
| `CONFIRMED_RELEASED` | Swept the whole agency; exists nowhere | No — already gone |
| `NOT_FOUND` | Unmatched, no sweep run | No — status unproven |
| `UNRESOLVED_ACCOUNT` | Duplicate account names, neither holding the number | No |
| `MALFORMED` | Number doesn't parse as a phone number | No |

## Safety guarantees

- **Snapshot required before delete** — CTM can't restore a number; the snapshot is your only record
- **Duplicate account names are never guessed** — resolved by evidence (which account holds the number) or marked `UNRESOLVED`
- **Resume by log, never re-delete** — interrupted runs pick up cleanly, verified across four relaunches over 902 deletes
- **A `200` is not proof** — `verify` re-reads every account and confirms absence
- **No secrets on disk** — the key lives in Keychain and is never written to the plan, log, or report

## A warning about the `+1`

The single most common failure: a sheet lists `15550100123`, the API returns `+15550100123`, and every row looks unmatched. The tool normalises both sides — but if you fork it, keep that normaliser shared.

## Long runs

MacOS kills a shell's background children when the session ends, so a big batch appears to stall. Resume is safe; relaunch the same command until it prints `DONE`:

```bash
nohup caffeinate -i python3 release.py release --key-account 123456 \
  > release.out 2>&1 < /dev/null &
```

Never hand-edit `release_log.jsonl` — it is the resume state.

## Docs

- [`reference/api-notes.md`](reference/api-notes.md) — API behaviour that matters during a release
- [`reference/troubleshooting.md`](reference/troubleshooting.md) — real failure modes

## License

MIT
