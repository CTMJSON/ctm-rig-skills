# ctm-ps-support-context

Read-only context for a CTM support agent with a customer on the phone who is in
a paid **professional-services (PS) project**: what was sold, and what their CTM
account actually has configured.

Two sources, two questions:

| Question | Source |
| --- | --- |
| Is this a paid PS engagement, and what was sold? | Salesforce Project **`Onboarding__c`** (`Legacy_Project__c` pre-2022) |
| What does the CTM account have configured? | CTM GraphQL via the **`ctm` CLI** |

## What you get

- **The project** — run a SOQL query against Salesforce (name / agency id /
  `A-<id>`), read `Project_Type__c` (**Boost = paid project**), stage, contract
  status, hours sold/reported/remaining, owner, risk, notes. Falls back to
  `Legacy_Project__c` for old engagements.
- **The account** — a has/has-not checklist via the `ctm` CLI: tracking
  sources, phone numbers, voice menus, queues, automators, voice bots, users,
  custom fields, lead reactors, Salesforce/HubSpot integrations. Optional
  `viewer-capabilities` plan feature flags.
- **The right CM id** — SF `Agency_ID__c` is the CTM **agency** id, and CTM
  numbers agencies and accounts in the same numeric space; the script resolves
  the agency to its sub-account(s) (and handles an agency with more than one).

## Inputs and outputs

- Inputs: a customer name, a CTM agency id, or an `A-<id>` account id. The
  Salesforce SOQL to run (the script prints it), and the JSON the Salesforce
  read tool returns.
- Outputs: printed text or `--json` to stdout. **No files are written.**
- **Read-only.** It never modifies Salesforce or CTM, and never sends a
  credential anywhere.

## How a rep uses it

No Terminal needed — the rep hands `SKILL.md` to CTMChat and the assistant
does the setup: if the `ctm` CLI is missing it installs it
(`curl -fsSL https://cli.ctm.com/install.sh | sh`), runs `ctm auth login` (the
rep clicks in the browser), then follows the skill.

## Requirements

- **Read-only Salesforce tools** (e.g. `salesforce_read` → `soqlQuery`). The
  script does not call Salesforce itself — the agent runs the SOQL.
- **The `ctm` CLI**, authenticated (`ctm auth login` or `CTM_API_TOKEN`). No
  Keychain entry is stored by this skill; it uses the CLI's own auth. Install
  the CLI from https://github.com/calltracking/ctm-cli
  (`curl -fsSL https://cli.ctm.com/install.sh | sh` or
  `brew install calltracking/tap/ctm`).

No other CTM skills, no v1 REST wrappers, no `ctm exec`.

## Script — `scripts/ps_context.py`

Python 3.8+, stdlib only. Run from the skill directory.

| Command | Effect |
| --- | --- |
| `soql --name "<fragment>"` / `soql --agency <id>` | Print the SOQL to run in `salesforce_read` |
| `soql --legacy ...` | Same against `Legacy_Project__c` |
| `resolve-ctm --id <id>` | Is this a CTM agency id or account id? Lists sub-accounts |
| `checklist --account <id> [--rows projects.json] [--capabilities] [--json]` | Run the CTM config checks; auto-resolves agency → sub-account; loops when >1 sub-account; renders SF rows + has/has-not |
| `capabilities --account <id>` | Plan feature flags (`viewer-capabilities`) |
| `resolve --name X` | Print the SOQL and next command |

`--rows` accepts the JSON returned by `soqlQuery` (the `records` array or the
whole response object). `--json` prints machine-readable output.

## Safety notes

- Read-only on both systems: no mutations, no `ctm` commands that write.
- Treat account names, notes, and phone numbers as customer data — don't paste
  PII beyond what the ticket needs.
- `access denied` from a CLI read means the viewer lacks permission — **not**
  "not configured". Say which it is.

## Credentials

This skill uses the `ctm` CLI's own auth (a short-lived `ctm auth login` token
or `CTM_API_TOKEN`); it stores nothing in the repo. See
[`docs/SECRETS-POLICY.md`](../../docs/SECRETS-POLICY.md) for the general rules.
