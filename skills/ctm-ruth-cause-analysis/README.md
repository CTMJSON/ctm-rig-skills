# Ruth Cause Analysis (RCA) Buddy — SMS Opt-In Audit

**For the CTM Carrier Relations & Regulatory team.**

A Rig skill that runs evidence-backed **A2P 10DLC / Toll-Free SMS opt-in audits** on a
customer website ahead of brand or campaign registration — or after a campaign rejection —
and produces a reconciled, CTM-styled HTML report the team can act on.

It pairs the [`sms-optin-audit-mcp`](https://github.com/CTMJSON/sms-optin-audit-mcp) MCP
server with the RCA Buddy website-check criteria, so the audit's crawler findings are
verified against what a visitor actually sees (multi-step forms, embedded policy iframes,
inline links at the point of consent) before anything is sent to a customer.

## What you get

- **Run the audit** — `start_website_audit` via the `sms-optin-audit` MCP (crawl + rule
  registry, 15 verified Twilio codes, root-cause grouping, evidence floor).
- **Rendered verification** — `scripts/inspect_page.mjs` opens the page in a fresh
  headless Chromium (read-only, never submits) and records: forms/steps, untouched checkbox
  state, `required` vs `aria-required`/asterisk, inline-vs-footer links with redirects
  followed, iframe text, and the multi-step boundary where a step needs personal data.
- **Reconciled output** — `scripts/report_to_html.py` rebuilds the verdict, findings, counts
  and fix list from the reconciled evidence and renders a self-contained HTML artifact.
  Findings the crawl got wrong are shown as "corrected after manual verification"; checks
  whose evidence is unavailable are shown as "not assessed" — never as confirmed failures.
- **Reference library** — `references/rule-reference.md`: full 18-rule table + fixes,
  root-cause groups, unverified claims never to cite, the manual review criteria.
- **Source registry** — `references/source-registry.md`: the full RCA Buddy registry
  (~350 sources, compiled 2026-12-16): Question-to-source guide, CTM product/carrier,
  internal, U.S. federal rules/proceedings/calendars, state & DC, courts, international
  authorities, industry. Use it to pick sources for any regulatory question.
- **Regulatory verification** — `references/regulatory-verification.md`: the four checks
  (document + status; proposal vs current rule; duty → provider role; challenge CTM
  implications), the required six-part answer shape, scoring rubric and red flags.

## Install

Everything is installable from this repo. Clone it, then run the installer:

```bash
git clone https://github.com/CTMJSON/ctm-rig-skills ~/src/ctm-rig-skills
cd ~/src/ctm-rig-skills
./scripts/install.sh ctm-ruth-cause-analysis
```

That copies the skill into `~/Library/Application Support/CTMChat/skills/ctm-ruth-cause-analysis`.

Then install the MCP server the skill depends on (Node 20+, Python 3.9+):

```bash
~/Library/Application\ Support/CTMChat/skills/ctm-ruth-cause-analysis/scripts/install-requirements.sh
```

The script clones `CTMJSON/sms-optin-audit-mcp` to `~/src/sms-optin-audit-mcp`, installs its
node deps and Chromium, registers it with Claude Code and Codex, and prints the manual
MCP config if your client needs it:

```json
{"mcpServers":{"sms-optin-audit":{"command":"node","args":["~/src/sms-optin-audit-mcp/src/index.js"]}}}
```

Reload / restart your local LLM client (Chatbox, Claude Code, Codex, pi) so it picks up
the `sms-optin-audit` MCP and the skill.

### Ask it

> "Audit https://example.com for SMS opt-in readiness, brand Example Co, marketing."

or just `Check https://example.com` / "SMS opt-in audit this site."

## Inputs the skill asks for

Public URL (required) · brand name as registered · use case (e.g. MARKETING,
ACCOUNT_NOTIFICATION) · campaign description, ≥2 sample messages, message_flow · privacy
policy + terms URL (if known) · whether the URL is a standalone form (`bare_entry_url`) ·
whether the campaign claims website opt-in. Missing inputs stay **not assessed** — the
skill will not call a registration field "blank" unless you supplied it.

## Credentials

**None required.** The audit crawls public web pages only. The skill never reads a CTM
account, a customer credential, or the Keychain, and the report must contain no account
data. Do not put customer form values or contact details into `meta.json` or the report.

## Outputs

- MCP report markdown in the MCP `reports/` directory (`export_audit_report`).
- A self-contained CTM-styled HTML artifact (no network, no JS) produced by
  `scripts/report_to_html.py <report.md> <out.html> --meta meta.json`.
- Optional `meta.json` carries the reconciliation block, campaign context, and notes.

The skill is **read-only on the customer site** — it never submits a form, enters consumer
data, triggers a call/text, or changes the site.

## Regression fixture

`fixtures/example-mcp-report.md` + `fixtures/example-no-iframe-evidence.meta.json` (a
sanitized example) reproduce the key regression:

```bash
python3 scripts/report_to_html.py fixtures/example-mcp-report.md /tmp/out.html \
  --meta fixtures/example-no-iframe-evidence.meta.json
```

Pass: the policy checks become **NOT ASSESSED**, the stale "add the privacy carve-out /
carrier-liability clause" fixes are gone, and the remaining bundling FAIL keeps NOT READY.

## Provenance

- Skill originally built in Chatbox as `sms-optin-audit`, then reconciled with the
  RCA Buddy website-check criteria (`RCA_Buddy_Local_Skill_Builder_Handoff.md`, v0.04.10)
  and the RCA Buddy portable instructions (v0.04.9).
- Depends on https://github.com/CTMJSON/sms-optin-audit-mcp (internal tool; check with the
  owning team before distributing externally). The MCP's rule registry is v1.0.0, verified
  2026-10-21; codes resolve at `twilio.com/docs/api/errors/<code>`.
- Not an official CallTrackingMetrics product. Questions: the Carrier Relations &
  Regulatory team.

## Limitations

- One page per role in the crawl; multi-step funnels and iframes are handled by the
  rendered helper, not by the crawl.
- Not a legal or compliance determination; does not guarantee carrier approval and does
  not predict rejection codes.
- The helper's rendered inspection reports a boundary when a step needs personal data; it
  never crosses it.
