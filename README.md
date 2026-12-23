# ctm-rig-skills

A monorepo of CallTrackingMetrics (CTM) **Rig skills** — the reusable, agent-loadable
knowledge packs we use on the Rig console for support engineering, number ops, and
VoiceAI QA.

Every skill in here follows three rules: **no secrets in the repo**, **read credentials
from the macOS Keychain at runtime**, and **never echo a credential into logs, plans, or
reports**.

---

## Contents

| Skill | Use it for |
|---|---|
| [`skills/ctm-bulk-number-provisioning`](skills/ctm-bulk-number-provisioning) | Buy and configure CTM tracking numbers at scale from a spreadsheet (dozens → thousands), including multi-day backfill and reconciliation. |
| [`skills/ctm-dni-triage`](skills/ctm-dni-triage) | Diagnose dynamic number insertion: numbers not swapping, calls unattributed, `t.js` not loading, script blocked by consent, stale `tel:` links. |
| [`skills/ctm-lambda`](skills/ctm-lambda) | Write, review, or debug CTM Lambda functions (Flows > Lambdas): `context.done`, `context.ctm.*`, `http_get/post`, routing, CRM integrations. |
| [`skills/ctm-linear-projects`](skills/ctm-linear-projects) | Read Linear projects and their context — overview Markdown, documents, external links, milestones, updates, and project issues — directly from the Linear GraphQL API. |
| [`skills/ctm-multi-mcp`](skills/ctm-multi-mcp) | Multi-account, read-only CTM data extraction from the terminal: call exports, disposition/crosstab/series reports, and number/agent/queue/voice-bot inventories across sub-accounts. |
| [`skills/ctm-number-release`](skills/ctm-number-release) | Bulk release/decommission tracking numbers from a CSV, with settings snapshots, resume support, and verification. **Destructive — read before use.** |
| [`skills/ctm-ps-support-context`](skills/ctm-ps-support-context) | Paid professional-services context for a support agent with a customer on the phone: the Salesforce Project (`Onboarding__c`, `Boost` = paid) plus whether the CTM account has voice bots, flows, queues, integrations, etc. — read-only, via the `ctm` CLI. |
| [`skills/ctm-voiceai-prompt-review`](skills/ctm-voiceai-prompt-review) | Analyze a VoiceAI agent's real call transcripts against its live instructions and produce prioritized, paste-ready prompt updates plus an HTML report. |
| [`skills/ctm-ruth-cause-analysis`](skills/ctm-ruth-cause-analysis) | Ruth Cause Analysis (RCA) Buddy: evidence-backed A2P 10DLC / Toll-Free SMS opt-in website audits (sms-optin-audit-mcp), rendered verification, reconciled HTML report, the regulatory verification check for FCC/state/court CTM-impact answers, and the full RCA Buddy source registry (~350 sources). **No CTM credential needed.** |

Supporting docs:

- [`docs/SECRETS-POLICY.md`](docs/SECRETS-POLICY.md) — **how to store and use a customer's API key safely.** Start here before running anything.
- [`docs/KEYCHAIN-GUIDE.md`](docs/KEYCHAIN-GUIDE.md) — the full engineering guide the policy is based on: inventory, import, rotate, delete.
- [`docs/ADDING-A-SKILL.md`](docs/ADDING-A-SKILL.md) — conventions for contributing a new skill.

---

## Install a single skill from this repo (agent-friendly)

If someone hands you this repo URL and says **"install the Ruth Cause Analysis skill"**
(or "install RCA Buddy"):

```bash
git clone https://github.com/CTMJSON/ctm-rig-skills ~/src/ctm-rig-skills
~/src/ctm-rig-skills/scripts/install.sh ctm-ruth-cause-analysis
~/Library/Application\ Support/CTMChat/skills/ctm-ruth-cause-analysis/scripts/install-requirements.sh
```

Then reload the local LLM client (Chatbox / Claude Code / Codex / pi). The skill named
`ctm-ruth-cause-analysis` and the `sms-optin-audit` MCP are ready; try
"Audit https://example.com for SMS opt-in readiness, brand Example Co."

Alias note: the capability is **Ruth Cause Analysis (RCA) Buddy** — `ctm-ruth-cause-analysis`.
No CTM credential is used for the website audit.

## Install

Rig loads skills from a directory. Install the whole set, or just the ones you need:

```bash
git clone <this-repo> ~/src/ctm-rig-skills

# Install all skills into the Rig (Chatbox) skill directory
./scripts/install.sh

# Or install a subset
./scripts/install.sh ctm-lambda ctm-dni-triage
```

The installer copies each skill to
`~/Library/Application Support/CTMChat/skills/<skill>/` and refuses to copy ignored
or secret-looking files. Re-run it after pulling to update.

### Skills with an MCP dependency

`ctm-ruth-cause-analysis` also needs the `sms-optin-audit` MCP server. Install it once:

```bash
~/Library/Application\ Support/CTMChat/skills/ctm-ruth-cause-analysis/scripts/install-requirements.sh
```

That clones `CTMJSON/sms-optin-audit-mcp` to `~/src/sms-optin-audit-mcp`, installs its
deps + Chromium, and registers it with Claude Code and Codex. No CTM key is needed.

### Keep them in sync

Each skill is a directory with a `SKILL.md` at its root. If you also load the same
skills from `~/.claude/skills/`, point that at the repo rather than copying, so there is
one source of truth:

```bash
ln -sfn ~/src/ctm-rig-skills/skills/ctm-lambda ~/.claude/skills/ctm-lambda
```

---

## Credentials at a glance

All CTM skills read a **per-account REST credential** from the macOS Keychain:

```bash
# service: ctm-env   account: ctm_<ACCOUNT_ID>   value: the base64 Basic-auth blob
security add-generic-password -s ctm-env -a ctm_123456 -U
# paste the key at the hidden prompt — it never enters shell history
```

Skills resolve it, in order: `CTM_KEYCHAIN_SERVICE` → default service `ctm-env`.
`ctm-voiceai-prompt-review` additionally supports CTM OAuth2 login for VoiceAI data and
requires **no model API key** (there is no external LLM call).

Read [`docs/SECRETS-POLICY.md`](docs/SECRETS-POLICY.md) for the full rule set, including
what never to paste into a chat, ticket, or report.

---

## Repository layout

```
ctm-rig-skills/
├── README.md
├── .gitignore              # blocks *.env, tokens.json, runs/, node_modules/
├── docs/
│   ├── SECRETS-POLICY.md   # required reading: safe key handling
│   ├── KEYCHAIN-GUIDE.md   # full macOS Keychain migration guide
│   └── ADDING-A-SKILL.md   # contribution conventions
├── scripts/
│   ├── install.sh          # install skills into the Rig skill dir
│   └── scan-secrets.sh     # pre-commit secret scan
└── skills/
    └── <skill-name>/
        ├── SKILL.md        # required — front-matter name + description
        ├── reference.*     # optional deep-dive docs
        ├── scripts/        # optional helper scripts
        └── LICENSE         # if vendored from another repo
```

---

## Before you commit

Run the secret scan — it fails the build on anything credential-shaped:

```bash
./scripts/scan-secrets.sh
```

It looks for provider key prefixes, base64 Basic-auth blobs, committed `.env` files, and
`tokens.json` / `config.env`. It is a safety net, not a substitute for review.

---

## Licensing

Each vendored skill keeps its own license:

- `ctm-number-release` — MIT
- `ctm-voiceai-prompt-review` — MIT
- `ctm-multi-mcp` — MIT (vendored CLI from [CTMJSON/ctm-multi-mcp](https://github.com/CTMJSON/ctm-multi-mcp))
- others — authored in-house for CTM

See `skills/<name>/LICENSE` where present.
