---
name: ctm-multi-mcp
description: "Use when you need to pull read-only data across one or many CTM sub-accounts from the terminal, or when a customer asks for call volumes, dispositions, ad-platform attribution, number inventories, or agent/queue/voice-bot config at scale. Triggers: export all calls for last week, disposition report, source by status crosstab, which accounts have voice bots, list tracking numbers across accounts, pull calls from multiple CTM accounts, multi-account report."
---

# Multi-account CTM data extraction (ctm-multi-mcp CLI)

A shell-facing wrapper around the read-only [`ctm-multi-mcp`](https://github.com/CTMJSON/ctm-multi-mcp)
server's **30 tools**, so an agent can extract data across CTM sub-accounts
without running an MCP client. Credentials come from the macOS Keychain per
[`docs/SECRETS-POLICY.md`](../../docs/SECRETS-POLICY.md) — never passed as a
CLI argument, never written to a report.

**Read-only.** There are no create/update/delete tools. This skill cannot change
a customer's configuration.

## When to use / when not to

Use it when the ask is **data extraction or analysis**: call exports,
disposition/crosstab/series reports, number and agent inventories, contact and
source listings, across one account or many.

Do **not** use it to diagnose a single specific call's routing or telephony
failure (that is `ctm-twilio-support`), to change configuration, to buy or
release numbers (`ctm-bulk-number-provisioning`, `ctm-number-release`), or to
QA a VoiceAI prompt (`ctm-voiceai-prompt-review`).

## Required credentials

A parent/reseller Basic-auth blob (base64 of `access_key:secret_key`). A reseller
key discovers every sub-account; a plain account key sees only itself, which is
fine for single-account work.

| Field | Value |
|---|---|
| Keychain service | `ctm-env` (override: `CTM_KEYCHAIN_SERVICE`) |
| Keychain account | `ctm_<ACCOUNT_ID>`, or `CTM_BASIC_AUTH` for a reseller-wide key |
| Value | the base64 Basic-auth blob |

Store it with the hidden prompt:

```bash
security add-generic-password -s ctm-env -a ctm_123456 -U   # paste blob at prompt
setkey CTM_BASIC_AUTH                                       # hidden prompt, reseller key
```

Resolution order: `$CTM_BASIC_AUTH` → `ctm-env`/`CTM_BASIC_AUTH` →
`ctm-env`/`ctm_<CTM_ACCOUNT_ID>` → `CTM_BASIC_AUTH_<id>` → the sole `CTM_*`
entry. Pin one explicitly with `CTM_KEYCHAIN_ACCOUNT=<name>`.

## Inputs you need

- Which accounts: a single `CTM_ACCOUNT_ID`, or `--account_ids 111,222`.
- The date window: `--start_date`/`--end_date` (ISO) or `--time_duration`.
- Whether the question is aggregate (report tools) or row-level (`call_export`).

## Procedure

```bash
export CTM_MULTI_MCP_HOME="${CTM_MULTI_MCP_HOME:-$HOME/scripts/ctm-multi-mcp}"
P="$CTM_MULTI_MCP_HOME/.venv/bin/python"
CLI="$(dirname "${BASH_SOURCE[0]:-$0}")/ctm_multi_cli.py"   # or scripts/ctm_multi_cli.py
run() { PYTHONWARNINGS=ignore "$P" "$CLI" "$@"; }

run creds                  # 1. confirm which credential resolved (masked)
run list_sub_accounts      # 2. confirm scope
run call_disposition_report --start_date 2026-11-01 --end_date 2026-11-07
```

**Pick the right tool — this matters more than anything else here:**

| Question | Tool |
|---|---|
| Aggregate stats over a range | `call_disposition_report` |
| Two-dimension breakdown | `call_crosstab` (`--rows source --cols status`) |
| Row-level records / CSV | `call_export` — never loop `get_call` |
| Time series | `reports_series` (+ `reports_series_dimensions`) |
| Inventory | `list_*`; detail `get_*` with `--fields` to trim |

Avoid `search_calls` for analysis: its filters and totals reflect only a
**single page**.

`call_export`/`call_crosstab` group and filter on real ad-platform attribution —
`campaign`, `campaign_id`, `keyword`, `ad_group`, `medium`, `paid_source` — read
from CTM's per-call `paid` object, distinct from CTM's own tracking-source label.

`run <tool> --help` prints every flag and that tool's full docstring.

## Evidence to check

- `run creds` names the exact Keychain entry and a masked access key. If it
  reports no credential, stop and follow **Required credentials**.
- `list_sub_accounts` count should match the scope the request implies. A
  reseller key returning one account means the account key was picked up
  instead of the reseller key — set `CTM_KEYCHAIN_ACCOUNT`.
- Report tools print an explicit `N ACCOUNT(S) FAILED` line instead of a silent
  zero; treat that as an API/auth failure, not "no calls".

## Failure modes

| Symptom | Cause | Fix |
|---|---|---|
| `ctm-multi-mcp is not importable` | No checkout, or wrong interpreter | Clone to `~/scripts/ctm-multi-mcp`, create a ≥3.10 venv, `pip install -e .`, or set `CTM_MULTI_MCP_HOME` |
| Every account fails with 404 on `call_summary_report` | Upstream `/accounts/<id>/calls/summary` is broken | Use `call_disposition_report` or `call_export` |
| `No CTM parent/reseller credential found` | Key not stored under an expected name | Store it, or set `CTM_KEYCHAIN_ACCOUNT` |
| Blank campaign names | Google omits names for some Search traffic | Group by `campaign_id` in `call_crosstab` |
| Result looks truncated | `max_items` / `max_calls` cap | Raise the cap; the tool prints a `WARNING` |
| `python3 -m venv` then `pip install -e .` fails | Stock macOS Python is 3.9; repo needs ≥3.10 | Use a Homebrew Python: `/opt/homebrew/bin/python3 -m venv .venv` |

## Safety notes

Everything here is read-only. Never echo a blob: prefer the hidden-prompt
`setkey`/`security add-generic-password`, and use `run creds` (masked) rather
than printing a credential. Exports contain customer PII (names, numbers,
cities) — keep them in a gitignored directory and do not paste them into a
ticket or chat beyond what the request needs.

## Files

- `scripts/ctm_multi_cli.py` — the CLI. Vendored from `ctm-multi-mcp`; import
  paths resolved via `CTM_MULTI_MCP_HOME`, a `../src` walk, or the default
  checkout location.
