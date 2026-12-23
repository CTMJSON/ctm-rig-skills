---
name: ctm-ps-support-context
description: "Use when a support agent has a customer on the phone (or a ticket) who is in a paid professional-services engagement and needs context: resolve the customer name, agency id, or "A-<id>" account id to the Salesforce Project record (Onboarding__c) and find out which CTM configurations the account actually has or doesn't have, read-only. Triggers: 'is this customer a paid project', 'what PS engagement are they in', 'Boost project', 'Fast Track', 'does this account have voice bots / flows / queues / Salesforce integration', 'what does this account have configured', 'look up this account's project', 'what did we promise them', 'account context before I take the call'."
---

# PS support context: paid Project + what the account has configured

Answer "who is this customer, what paid engagement are we delivering, and what
does their CTM account actually have configured?" — **read-only**, in one pass.

## One-time setup — the `ctm` CLI

The CTM config half needs the `ctm` CLI. **The assistant installs it** — the
rep should never have to open Terminal. If `ctm` is missing, run:

```bash
curl -fsSL https://cli.ctm.com/install.sh | sh
```

(public repo https://github.com/calltracking/ctm-cli, no credentials in the
URL; no sudo, no Gatekeeper prompt). If `curl | sh` is unavailable, use
Homebrew: `brew install calltracking/tap/ctm` then
`xattr -dr com.apple.quarantine "$(brew --prefix)/Caskroom/ctm"`.

Then authenticate: run `ctm auth login` — it opens the browser for the rep to
sign in (one click if they're already signed in to CTM; you may need to run
`ctm auth login --no-browser` and hand the rep the URL). Verify with
`ctm auth check`. If the rep can't sign in right now, say so and give the
Salesforce half of the answer.

Do the Salesforce half first — it needs no install, so the agent still gets the
project context if the CLI is missing.

## Two sources, two questions

| Question | Source | How |
| --- | --- | --- |
| Is this a paid PS engagement, and what was sold? | Salesforce Project = **`Onboarding__c`** | `salesforce_read` → `soqlQuery` (read-only) |
| What does the CTM account have configured? | CTM GraphQL via `ctm` CLI | `ctm account ... list/view <id>` |

**Never write to either system.** No `salesforce_prepare_change`, no CLI
mutations. This is context gathering for the agent taking the call.

## Step 1 — resolve the name / id to the Salesforce Project

The user gives one of: account name (`Acme Dental Group`), agency id
(`100000`), or account id (`A-100000`). The **Salesforce Account** carries BOTH:

- `Agency_ID__c` → CTM **agency** id (e.g. `100000`) — **not** the sub-account id
- `Account_ID__c` → display id; the `S-<n>` form equals the CTM sub-account id
  (e.g. `S-123456` → CTM account `123456`)

**Project is the custom object `Onboarding__c`** (label "Project"). The sales
"Project Type" (`Project_Type__c`) tells you what kind of engagement it is:
`Boost`, `FT Express/Remote/Professional/...`, `Onboarding - <plan>`,
`Training`, `Training Pack`, `Launch and Learn Package`, `Custom Boost`.
A `Project Type` = **Boost** ⇒ paid project (not just onboarding).

Run this SOQL (generate it with the script):

```bash
python3 scripts/ps_context.py soql --name "Acme Dental"
python3 scripts/ps_context.py soql --agency 100000
```

then invoke `salesforce_read` with `tool_name: soqlQuery`:

```sql
SELECT Id, Name, Project_Type__c, Stage__c, Payment_Status__c, Contract_Status__c,
       Account__r.Name, Account__c, Account_ID__c, Agency_ID__c, CTM_Plan__c,
       OB_Owner__c, Hours_Sold__c, Time_Reported__c, Time_Remaining__c,
       CreatedDate, Close_Date__c, OB_Completed_Date__c, At_Risk__c, Risk_Level__c,
       Project_Notes__c, Next_Steps__c
FROM Onboarding__c
WHERE Name LIKE '%<fragment>%' OR Account__r.Name LIKE '%<fragment>%'
   OR Account_ID__c = '<fragment>' OR Agency_ID__c = '<fragment>'
ORDER BY CreatedDate DESC LIMIT 25
```

Fields that make the context useful on a call:

- `Project_Type__c` — what was sold (Boost = paid; Onboarding - X = plan onboarding)
- `Stage__c` — **New, Initial Outreach, In Progress, Pending Signoff, Completed,
  Completed w/ OB Manager, Completed w/o OB Manager, On Hold, Canceled, Closed,
  Opt-out - ...**
- `Contract_Status__c` (Activated / ...), `Payment_Status__c` — is it actually live/paid
- `Hours_Sold__c`, `Time_Reported__c`, `Time_Remaining__c` — budget left to deliver
- `OB_Owner__c` — who owns the engagement (also `Owner`, `Opportunity_Owner__c`)
- `CTM_Plan__c` — the customer's CTM plan (e.g. Sales Engage, Connect)
- `At_Risk__c` / `Risk_Level__c` / `At_Risk_Reason__c`
- `Project_Notes__c`, `Next_Steps__c`, `CSM_Notes__c`, `Notes_from_Sales__c`
- `OB_Completed_Date__c`, `Close_Date__c`, `CreatedDate`

Multiple rows are normal: an account can have a historical FT project **and**
a current Boost project. Report every row, newest first, and say which is
current (stage not Completed / Completed-* / Canceled / Closed).

**Pre-2022 engagements are on `Legacy_Project__c`** (label "Legacy Project";
types `Accelerator/Imp Support`, `Fast Track`). If no `Onboarding__c` rows
come back, re-run against `Legacy_Project__c` (`--legacy`):

```sql
SELECT Id, Name, Project_Type__c, Status__c, Hours_Sold__c, Time_Reported__c,
       Time_Remaining__c, Account__r.Name, Account_ID__c, Agency_ID__c,
       Project_Notes__c, CreatedDate
FROM Legacy_Project__c
WHERE Name LIKE '%<fragment>%' OR Account__r.Name LIKE '%<fragment>%'
   OR Agency_ID__c = '<fragment>' ORDER BY CreatedDate DESC LIMIT 25
```

If a Salesforce Account exists but has **no** `Onboarding__c`/`Legacy_Project__c`
row, say so plainly: **no paid project on this account** (not an error).

**Project name ≠ Account name.** The `Onboarding__c` record is often named
after the customer's brand while the Account is named after the legal/business
entity (or vice versa): e.g. Project `Bluebird Plumbing / A-100100 | Boost` sits
on Account `Bluebird Plumbing LLC / A-100100`. Same account id (`A-100100`),
one customer — lead with the project name and add a one-line note about the
different Account name so the agent does not think there are two customers.

## Step 2 — what does the CTM account have configured?

**First, get the right CTM id.** SF `Agency_ID__c` is the **agency** id, not
the sub-account id. CTM numbers agencies and accounts in the same numeric
space, so `100000` as an "account" is some other customer — the config lives
on the agency's sub-account(s). Resolve it:

```bash
python3 scripts/ps_context.py resolve-ctm --id 100000
# -> agency 100000 has 1 sub-account: 123456 "Acme Dental Group"
python3 scripts/ps_context.py resolve-ctm --id 100100
# -> agency 100100 has 2 sub-accounts: 223456 Bluebird, 223457 Bluebird Plumbing LLC
```

The script auto-resolves in `checklist` (prints a `note:` on stderr). The
matching SF display id is `S-<n>` (SF `Account_ID__c`), confirming the
sub-account (e.g. `S-123456` → CTM account `123456`).

**An agency can have more than one sub-account.** The SF Project does not say
which sub-account the engagement is for — check the project/account name
against the sub-account names (`ctm accounts list --agency-id <agency>` or the
script's output) and report per sub-account. In the Bluebird case the agency
had *Bluebird* and *Bluebird Plumbing LLC*, and the project name ("Bluebird Plumbing") pointed at 223456. **Do not run config checks against the agency
id** — that is a different CTM account. Prefer the sub-account id.

Then use the `ctm` CLI (**GraphQL**, read-only) keyed by the **CTM account
id**. If the credential is expired (`ctm: error: the token from ctm auth
login expired...`), run `ctm auth login` (opens browser) or set
`CTM_API_TOKEN` — then re-run. Do not try to work around auth.

**Tooling: only the built-in Salesforce tools (read-only) and the `ctm` CLI.**
Do not assume other CTM skills/tools (e.g. `ctm exec`, the v1 REST wrappers)
are available to support agents. Everything in this skill works from the
`ctm` CLI subcommands below (`ctm accounts list`, `ctm account ... list/view`).

Known CLI gotcha: an old `ctm` binary (e.g. 0.6.1) is older than the live
schema — `ctm account view` fails on `currentBalance` and `lead-reactors`
can return `Access denied`. Run `ctm version`; if it is old, update it
(`curl -fsSL https://cli.ctm.com/install.sh | sh`, then make sure the new
one is what `which ctm` finds). If you cannot update it, use the plain CLI:

```bash
ctm account agency view <account_id>                 # agency it sits under
ctm accounts list --agency-id <agency> --output csv --fields legacyId,name
```

`access denied` means the viewer lacks permission — **not** "not configured";
say which it is.

The script runs the checklist and prints has/has-not:

```bash
# full checklist + your SF rows rendered together (loops over sub-accounts)
python3 scripts/ps_context.py checklist --account 100000 --rows projects.json
# add plan feature flags (viewer-capabilities) too
python3 scripts/ps_context.py checklist --account 100000 --rows projects.json --capabilities
```

Or run the commands yourself. Each is `ctm account <cmd> <account_id>`:

| Area | Command | "has it" when |
| --- | --- | --- |
| Tracking sources / DNI | `ctm account tracking-sources list <id>` | `totalCount > 0` |
| Tracking numbers | `ctm account virtual-phone-numbers list <id>` | `totalCount > 0` |
| Voice menus (IVR) | `ctm account flows voice-menus list <id>` | `totalCount > 0` |
| Call queues | `ctm account flows queues list <id>` | `totalCount > 0` |
| Flow automators | `ctm account flows automators list <id>` | `totalCount > 0` |
| VoiceAI bots | `ctm account voice-bots list <id>` | `totalCount > 0` |
| Agents / users | `ctm account users list <id>` | `totalCount > 0` |
| Custom fields | `ctm account custom-fields list <id>` | `totalCount > 0` |
| Lead reactors | `ctm account lead-reactors list <id>` | `totalCount > 0` |
| Salesforce integration | `ctm account integrations salesforce view <id>` | `linked: true` / status not NOT_CONNECTED |
| HubSpot integration | `ctm account integrations hubspot view <id>` | same |

Account basics: `ctm account agency view <id>` (its agency) and
`ctm accounts list --agency-id <agency>` (name + ids of the sub-accounts).
`ctm account view <id>` works on a current CLI build (0.26.0+); an old 0.6.1
fails on `currentBalance` — update it. Plan feature flags:
`ctm account viewer-capabilities <feature> view <id>` (e.g. `voice-bots`,
`automators`, `call-queues`, `conditional-routers`, `routing-tables`,
`lead-reactors`, `tracking-sources`) → booleans `read/create/update`, or
`--capabilities` on the script.

Useful flags: `--output raw` for JSON, `--filter <text>`, `--first <n>`.
`ctm account <anything> <id> --show` prints the exact GraphQL payload without
needing a token — handy for learning shapes.

## The answer shape

Lead with the projection, then the config. For example (real data):

> **Acme Dental Group / A-100000 — paid project: Boost**
> - Salesforce Project: `Acme Dental Group / A-100000 | Boost`, type **Boost**, stage **Completed**, contract Activated, CTM plan Sales Engage, OB owner James. Sold 5 h; 180 min reported; 2 h remaining; created 2026-10-28, completed 2026-12-08.
> - Prior: `Acme Dental | Fast Track Remote Pack`, type FT Remote, stage Completed (2020–2021), 22 h sold, 21.5 h remaining.
> - SF `Agency_ID__c` 100000 → CTM sub-account **123456** "Acme Dental Group" (SF `Account_ID__c` S-123456).
> - CTM account 123456 has: 42 tracking sources, 42 phone numbers, 3 voice menus, 4 queues, 11 automators, 1 voice bot, 36 users, Salesforce integration; custom fields ✘, lead reactors ✘, HubSpot integration ✘.

A multi-sub-account agency, with the project-name/account-name mismatch:

> **Bluebird Plumbing / A-100100 — paid project: Boost**
> - Project: `Bluebird Plumbing / A-100100 | Boost`, type **Boost**, stage In Progress, contract Activated, 16 h sold / 9.5 h remaining, OB owner James. (Salesforce Account is named *Bluebird Plumbing LLC / A-100100* — same account, `A-100100`.)
> - Agency 100100 has two sub-accounts: **223456 Bluebird** and 223457 Bluebird Plumbing LLC. The project name points at **223456**.
> - Bluebird (223456): 108 tracking sources, 171 numbers, 3 queues, 11 automators, **4 voice bots**, 12 custom fields; lead reactors ✘, Salesforce/HubSpot integrations not connected.

Always distinguish: **what Salesforce says was sold** vs **what the CTM
account actually has configured**. Those are different facts and support is
asking because they diverge.

## Script reference — `scripts/ps_context.py`

| Command | Effect |
| --- | --- |
| `soql --name "<fragment>"` / `soql --agency <id>` | Print the SOQL to paste into `salesforce_read` |
| `soql --legacy ...` | Same against `Legacy_Project__c` |
| `resolve-ctm --id <id>` | Is this a CTM agency id or account id? Lists sub-accounts |
| `checklist --account <id> [--rows projects.json] [--capabilities] [--json]` | Run the CTM config checks; auto-resolves agency → account; render SF rows + has/has-not |
| `capabilities --account <id>` | Plan feature flags (`viewer-capabilities`) |
| `resolve --name X` | Print the SOQL and next command |

`--rows` takes the JSON returned by `soqlQuery` (the `records` array, or the
whole response object). `--json` prints machine-readable output.

## Failure modes

| Symptom | Cause | Fix |
| --- | --- | --- |
| `ctm: error: the token from ctm auth login expired` | GraphQL login token is 1 h | Run `ctm auth login` yourself — it opens the browser for the rep to sign in; or have the rep set `CTM_API_TOKEN`; then re-run |
| `CTM_NOT_FOUND` on the account id | Wrong id — that's the SF Account, not the CTM account | Use the CTM sub-account id (`resolve-ctm`) |
| Config reads return tiny/odd numbers for the named account | You passed the **agency** id, which is a different CTM account | `resolve-ctm --id <agency>` → use the sub-account id |
| Agency has >1 sub-account and project doesn't name one | SF Project doesn't carry the sub-account id | `ctm accounts list --agency-id <agency>`; match the project/account name; check each and report per account |
| `ctm account view` fails on `currentBalance` | CLI 0.6.1 older than live schema | Update the CLI (`curl -fsSL https://cli.ctm.com/install.sh \| sh`, fix PATH shadowing); or use `ctm account agency view` + `ctm accounts list --agency-id` |
| Project name differs from Account name | Brand name vs legal entity | Same account id; note both, don't invent a second customer |
| `ctm` not found | CLI not on PATH | You install it: `curl -fsSL https://cli.ctm.com/install.sh \| sh` (public repo https://github.com/calltracking/ctm-cli) or `brew install calltracking/tap/ctm`, then run `ctm auth login`; still give the Salesforce half |
| No `Onboarding__c` rows | No paid project now (maybe historical) | Check `Legacy_Project__c`; report "no paid project" |
| `integrations ... view` returns `NOT_CONNECTED` | integration not linked | That's the "has not" answer |
| Several Project rows | Multiple engagements | Show all, newest first; flag the current one |
| `lead-reactors` `totalCount 0` | Feature not set up | Report "not configured", don't treat as failure |

## Do not

- Do not modify Salesforce or CTM (no mutations, no `ctm` commands that write).
- Do not invent plan entitlements from a Project type — read the account.
- Do not present the CTM account id as the SF Account id or vice versa.
- Do not paste customer PII beyond what the ticket needs.
