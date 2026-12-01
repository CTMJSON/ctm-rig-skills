# ctm-multi-mcp — multi-account CTM data extraction (CLI)

Terminal access to the read-only tool surface of
[`ctm-multi-mcp`](https://github.com/CTMJSON/ctm-multi-mcp) across all CTM
sub-accounts of a reseller key. Credentials are read from the macOS Keychain at
runtime.

> Vendored CLI from https://github.com/CTMJSON/ctm-multi-mcp (MIT) in Nov 2026.
> Local changes: `scripts/ctm_multi_cli.py` added — a Keychain-backed CLI over
> the existing tool functions, plus a `sys.path` bootstrap so it runs
> standalone from this directory.

## What it does

Runs any of the upstream **30 read-only tools** as a one-liner:

- **Calls** — `search_calls`, `get_call`, `call_export`, `call_disposition_report`,
  `call_crosstab`, `call_summary_report`
- **Reports** — `reports_series`, `reports_series_dimensions`, `account_ledger`,
  `account_summary`
- **Config** — `list_numbers`/`get_number`, `list_contacts`, `list_sources`,
  `list_queues`, `list_voice_bots`, `list_voice_menus`, `list_schedules`,
  `list_geo_routes`, `list_users`, `list_tags`, `list_texts`,
  `list_sub_accounts`

## Inputs

- A CTM Basic-auth blob for a **reseller/parent** key (or a single-account key).
- An account scope: `CTM_ACCOUNT_ID`, or `--account_ids 111,222`.
- A date window: `--start_date`/`--end_date` (ISO) or `--time_duration`
  (`today`, `yesterday`, `last7days`, `last30days`).

## Outputs

Text for report tools, pretty JSON for `raw`. **No files are written** and no
account configuration is modified — the upstream tool surface is read-only.

## Install

Prerequisite: a Python ≥3.10 interpreter and an editable install of the upstream
repo (stock macOS `python3` is 3.9 and cannot install it):

```bash
git clone https://github.com/CTMJSON/ctm-multi-mcp ~/scripts/ctm-multi-mcp
cd ~/scripts/ctm-multi-mcp
/opt/homebrew/bin/python3 -m venv .venv
./.venv/bin/pip install -e .
```

Then store the credential and check:

```bash
security add-generic-password -s ctm-env -a ctm_123456 -U   # hidden prompt
CTM_ACCOUNT_ID=123456 ~/scripts/ctm-multi-mcp/.venv/bin/python \
  skills/ctm-multi-mcp/scripts/ctm_multi_cli.py creds
```

## Usage

```bash
export CTM_MULTI_MCP_HOME="$HOME/scripts/ctm-multi-mcp"
export CTM_ACCOUNT_ID=123456
P="$CTM_MULTI_MCP_HOME/.venv/bin/python"
CLI="skills/ctm-multi-mcp/scripts/ctm_multi_cli.py"

$P $CLI list_sub_accounts
$P $CLI call_disposition_report --start_date 2026-11-01 --end_date 2026-11-07
$P $CLI call_export --status answered --min_duration 60 --time_duration last30days
$P $CLI call_crosstab --rows source --cols status --time_duration last30days
$P $CLI raw /accounts/123456/calls --per_page 5
```

`$P $CLI <tool> --help` prints that tool's flags and docstring.

## Credentials

Keychain service `ctm-env`, account `ctm_<ACCOUNT_ID>` or `CTM_BASIC_AUTH`.
See [`docs/SECRETS-POLICY.md`](../../docs/SECRETS-POLICY.md). Override the
service with `CTM_KEYCHAIN_SERVICE`; pin a specific entry with
`CTM_KEYCHAIN_ACCOUNT`.

## Known issues

`call_summary_report` fails on every account because the upstream
`/accounts/<id>/calls/summary` endpoint returns `404 {"reason": "call not
found"}`. Use `call_disposition_report` or `call_export` instead.

## Destructive? No

Read-only throughout.

## License

MIT, from the upstream project. See [`LICENSE`](LICENSE).
