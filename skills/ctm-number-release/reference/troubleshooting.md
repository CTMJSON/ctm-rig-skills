# Troubleshooting

Failure modes observed in production releases. Each one has cost real time.

## "Everything is NOT FOUND" — almost always a `+1` problem

Symptom: reconciliation matches 0 of N rows, even though the numbers are visibly
in the accounts.

Cause: comparing `15550100123` (sheet) against `+15550100123` (API).

Fix: the script normalises automatically. If you forked it, check that both sides
go through the same `n11()` normaliser. In one real sheet this produced 119/119
false mismatches.

## Sheet matched almost nothing — check whether the accounts are just empty

Symptom: only 45 of 339 rows match; 127 of 138 accounts hold **zero** numbers.

This is usually correct behaviour, not a bug: the sheet is historical and the
numbers were released in earlier passes. Confirm with `--sweep` before reporting
them as released.

Diagnostic:

```python
zero = sum(1 for a, v in inventory.items() if not v)
print(f"{zero}/{len(inventory)} accounts hold no numbers")
```

If many accounts hold a handful of *unrelated* numbers, that is the signature of
a prior partial release, not of a broken matcher.

## Duplicate account names

Symptom: `Shepard Toyota` matches two accounts, `576384` and `576387`.

**Never pick by lowest ID or by first match.** Delete the wrong one and you have
destroyed another customer's tracking.

The script resolves by evidence: the correct account is the one holding a number
from the sheet. If neither candidate holds any of the sheet's numbers, the row
becomes `UNRESOLVED_ACCOUNT` and is excluded from deletion. Surface these to a
human.

## Remaining numbers after a partial release

Symptom: an account holds 24 numbers, only 1 is on the sheet.

That is normal — the sheet targets specific numbers, not the whole account.
Resist the urge to "clean up" the rest unless explicitly instructed. There is a
real case where the sheet listed 36 numbers and the account held exactly those
36, which was a legitimate full-account release; but that equality was
*verified*, not assumed.

## Background job dies mid-batch

Symptom: a run reaches 273 of 902 and stops. Re-running appears to restart.

Cause: on macOS, a shell session that times out kills its background children.
`nohup ... &` does **not** survive it; `setsid` does not exist on macOS.

Fixes:

```bash
# Survive the shell
nohup caffeinate -i python3 release.py release --key-account 123456 \
  > release.out 2>&1 < /dev/null &

# Or re-run the identical command until it prints DONE
```

Resume is safe: `release_log.jsonl` records each success and a resumed run skips
it. This was verified across four separate relaunches covering 902 deletes with
no duplicates and no gaps.

**Never edit `release_log.jsonl` by hand** — it is the resume state, and a
malformed line silently re-sends deletes.

## `verify` reports STILL PRESENT

Possible causes, in order:

1. The account list was cached before deletion — re-run `verify`.
2. The TPN ID was reused or re-imported.
3. A 200 was returned by a proxy but the delete did not commit.

Do not re-run `release` blindly. Re-read the account's numbers first and check
whether the TPN ID is present with a *different* number attached.

## Numbers exist under a different sub-account

Symptom: `MISALIGNED` in the plan.

This means the sheet said account A, but the number is live in account B. Do
**not** delete. Either the sheet is wrong, or the account was rebuilt and the
number moved. Ask before acting — deletion is irreversible and B's number may be
in active use.

## Key/permission errors

| Response | Meaning |
|---|---|
| `401` | Key invalid or expired |
| `403` | Key lacks delete on this account (sub-account, not agency admin) |
| `404` on `/accounts` | Key cannot see that account at all |

If `/accounts` returns far fewer accounts than expected, the key is account-scoped
rather than agency-scoped. A sweep run with such a key is not a real sweep — it
will wrongly report numbers as "confirmed released". Confirm the key sees the
expected account count before trusting a sweep.

## Malformed rows

A 10-digit number is usually a missing leading `1`. The script repairs and flags
it. Anything not 10 or 11 digits is `MALFORMED` and never deleted.

One real sheet had a number shared across several unrelated accounts
(`888-655-4612` appeared under three companies). That is number recycling, and
it also explains why a TPN ID from that sheet no longer resolved — the number had
moved on. Treat recycled numbers as already released.
