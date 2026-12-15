# SMS Opt-In Audit — Rule Reference

Source: `rules/a2p-rules.v1.json` registry v1.0.0, verified 2026-10-21 against `https://www.twilio.com/docs/api/errors/<code>`. Repo: https://github.com/CTMJSON/sms-optin-audit-mcp

## Tools

| Tool | Use | Key arguments |
|---|---|---|
| `start_website_audit` | Crawl + evaluate; returns markdown report | `url` (required), `brand_name`, `usecase`, `description`, `sample_messages[]`, `message_flow`, `privacy_policy_url`, `terms_url`, `claims_website_optin` (default true), `bare_entry_url`, `timeout_ms` (default 30000), `wait` (default true; false → returns `audit_id`, poll `get_audit_status`) |
| `get_audit_status` | Stage, pages inspected, crawl failures, evidence-ready flag | `audit_id` |
| `get_audit_evidence` | Compact summary per page role; `detail:true` for forms, checkboxes, tel inputs, iframes, policy links, limitations, body excerpt (1500 chars) | `audit_id`, `page: "home"\|"privacy"\|"terms"`, `detail` |
| `evaluate_audit_rules` | Re-run rules on cached evidence with new campaign inputs — no recrawl | `audit_id`, `description`, `sample_messages[]`, `message_flow`, `usecase` |
| `export_audit_report` | Write md/txt/json to MCP `reports/` | `audit_id`, `format`, `filename` |
| `list_audits` | Audits held in this process | — |
| `cancel_audit` | Stop crawl; evidence retained | `audit_id` |

State is in-process: server restart loses audits. HTTP mode has no multi-user isolation. SSRF guards block private/loopback/metadata ranges.

**Verified 2026-12-15:** `start_website_audit` refuses loopback/private URLs (report shows `Blocked destination 127.0.0.1 (loopback)` as a limitation, and a blocked page yields no forms → `RC-OPTIN-CONTROL` fail). The tool schema does **not** expose `allow_loopback`; only the library path (`createAudit({ allow_loopback: true })`, used by `demo.sh`/fixtures) can exempt loopback. So: never use an MCP-blocked page's findings as real results — tell the customer their staging URL is not reachable and audit the public URL instead.

## Report structure (fixed order, every format)

`HEADER` verdict · blockers · review items · registry version → `COVERAGE` pages, forms, phone inputs, SMS controls, limitations → `FINDINGS` grouped by root cause, most severe first, Twilio codes as references → `PASSED` → `UNKNOWN` (explicitly not passes) → `WHAT TO DO` prioritized fixes.

Verdicts: `NOT READY` (any fail) · `REVIEW NEEDED` (warns only) · `NO BLOCKERS FOUND`. No numeric score.

## Rules (18 rules, 15 verified codes)

| Rule | Twilio code | Root cause | Severity | Applies when | Check (plain) | Customer fix |
|---|---|---|---|---|---|---|
| R-30924 | 30924 | RC-OPTIN-CONTROL | fail | SMS control present | Label text contains Twilio's four documented elements: message type/nature, frequency ("message frequency varies"), rates ("message & data rates may apply"), opt-out ("reply STOP"). HELP is optional (appendix only). | Add full consent text next to the checkbox: program name, "message frequency varies", "message & data rates may apply", "Reply STOP to opt out". |
| R-30925 | 30925 | RC-OPTIN-CONTROL | fail | phone form + SMS control | Checkbox unchecked at rest, including after hydration | Remove `checked` attr and any JS that pre-checks it; verify after page hydration. |
| R-30508 | 30508 | RC-OPTIN-CONTROL | fail | TOLL_FREE + SMS control | Same pre-selection check, Toll-Free variant | Same as 30925. |
| R-30931 | 30931 | RC-OPTIN-CONTROL | fail | phone form | Control must not carry `required`; primary submit must complete with consent unchecked. `aria-required="true"` is a warning at most, not the same signal. | Remove `required`, visible asterisk, and submit-time validation tying consent to submission. |
| R-30923 | 30923 | RC-OPTIN-CONTROL | fail | phone form + SMS control | Consent must not be a condition of service | Make consent optional and separate from the submit action. |
| R-30556 | 30556 | RC-OPTIN-CONTROL | fail | SMS control present | SMS must not be bundled with email/phone consent in one checkbox | Split into a separate SMS-specific checkbox/label. |
| R-OPTIN-ABSENT | local | RC-OPTIN-CONTROL | fail | claims website opt-in | Phone input exists but no SMS consent control at all | Add a separate SMS consent checkbox on the form; if the campaign does not claim website opt-in, set `claims_website_optin:false`. |
| R-30932 | 30932 | RC-POLICY-CONFLICT | fail | privacy policy available | Policy must state mobile/SMS opt-in data is not shared, sold, or transferred to third parties/affiliates for marketing; no contradictory general sharing clause without carve-out | Add the non-sharing paragraph and a "notwithstanding any other provision" carve-out if the policy also permits sharing. |
| R-30908 | 30908 | RC-POLICY-CONFLICT | fail | privacy policy available | No conflicting sharing language permitting affiliate/partner sharing of personal data without an SMS carve-out | Same fix as 30932 — same root cause, one finding. |
| R-30563 | 30563 | RC-TERMS-LIABILITY | fail | terms available | Terms must state wireless carriers are not liable for delayed or undelivered messages | Add: "Carriers are not liable for delayed or undelivered messages." |
| R-30920 | 30920 | RC-WEBSITE-CONTEXT | warn | audited URL is not the business root page (`bare_entry_url` true) | Page must identify the business and give context beyond a bare form | Point the audit/campaign at the business homepage, or add identifying business context to the form page. |
| R-30907 | 30907 | RC-WEBSITE-CONTEXT | warn | always | Site brand name and purpose match registered brand and use case | Align registered brand name and campaign description with the website's identity. |
| R-30909 | 30909 | RC-MESSAGE-FLOW | fail | `message_flow` provided | `message_flow` describes every opt-in path end to end and links privacy policy and terms. Registration-field rule — never emit because a crawled page had 0 phone inputs. | Rewrite message_flow: path context, URL, phone, how consent is captured, policy links. |
| R-30886 | 30886 | RC-SAMPLES | warn | always (with inputs) | Description present, specific, matches use case | Write a 2–4 sentence description stating who is messaged, why, and how consent is captured. |
| R-30893 | 30893 | RC-SAMPLES | warn | sample_messages provided | ≥2 samples; templates use `[brackets]`; ≥1 names the business; opt-out present; content matches declared use case | Provide 2+ sample messages naming the brand, using [bracketed] variables, including opt-out, matching the use case. |
| R-30553 | 30553 | RC-AUTH-2FA | fail | use case includes authentication OR site has 2FA flow | If OTP/2FA is used, offer ≥1 non-SMS channel (email, voice fallback, push) | Offer an alternate channel for 2FA; scoped away from marketing opt-in forms. |
| R-MISSING-INPUTS | local | RC-SAMPLES | warn | always | Description non-empty AND sample_message_count ≥ 2 (so message_flow absent is reported here / not as 30909) | Ask the customer for the description, samples and message_flow; then `evaluate_audit_rules`. |
| R-LINK-POLICIES | local (info) | RC-WEBSITE-CONTEXT | info | always | Privacy and terms URLs return 200 and are public without login | Publish policy and terms pages publicly and link them in the footer. |

## Root-cause groups (report ONE finding per group)

| Group | Label | Collapse note |
|---|---|---|
| RC-OPTIN-CONTROL | No separable, optional, unchecked SMS consent control on the live URL | 30924, 30925, 30931, 30923, 30508, 30556, OPTIN-ABSENT all describe facets of one gap. List all matched codes as references. Do not present as N independent errors. |
| RC-POLICY-CONFLICT | Privacy policy sharing language conflicts with or omits the 10DLC non-sharing statement | 30932 and 30908 are the same root cause. Report ONE finding. |
| RC-TERMS-LIABILITY | Terms omit carrier non-liability clause | Single code (30563). |
| RC-WEBSITE-CONTEXT | Submitted URL is a form/landing page without enough brand context | 30920 (form-only) and 30907 (URL/brand mismatch) are adjacent but distinct; keep separate. |
| RC-MESSAGE-FLOW | Registration message_flow is incomplete or unverifiable | Single code (30909). |
| RC-SAMPLES | Sample messages missing or inconsistent with use case | 30886 and 30893 distinct; MISSING-INPUTS local. |
| RC-AUTH-2FA | SMS forced as sole 2FA/authentication channel | Single code (30553); scoped away from marketing opt-in forms. |

## Unverified claims — never cite

| Claim | Status | Action |
|---|---|---|
| Error codes 30940–30971 range (March 2026 granular codes) | unverified | Do not cite range; cite an individual code only if its Twilio error page resolves. |
| Sept 2026 "Unified Content Policy", codes 30532–30567 | unverified | No Twilio doc names this policy or these ranges. Omit policy names and effective dates. |
| Error 30919 | not found | Do not emit. |
| Error 30922 | not found | Do not emit. |
| "30924 requires five CTIA disclosures including HELP" | contradicted | Twilio documents four. HELP is not required. |

## Limitations the MCP always has

- One page per role (homepage + one privacy + one terms); multi-step funnels are not walked.
- Closed shadow roots unreachable (detected heuristically, reported as limitation); open roots traversed to 10 levels.
- iframes not rendered; contents never assumed.
- State in-process; export before restart.
- Not a compliance determination; no carrier approval guarantee.
- Evidence floor: a negative claim about a document requires a full-text read; truncated captures return `unknown`, never `fail`.
- "55-word form-only heuristic" is a local default, not a rule or carrier requirement.

## Audit handoff checklist

1. `start_website_audit` with URL, brand, usecase, description, samples, message_flow, bare_entry_url.
2. Read header, coverage table, and every limitation.
3. Open cited pages / `get_audit_evidence` detail for each finding — confirm the quoted element and context.
4. Confirm every cited code resolves at `twilio.com/docs/api/errors/<code>`; no unverified codes.
5. Group findings by root cause (the MCP already does); never split a group.
6. Build the customer Actions needed table: Priority | Page URL | Observed evidence | Finding | Recommended fix | Source.
7. List unknowns and the customer input that closes each.
8. State the disclaimer: general information, not legal advice, not a compliance determination, no approval guarantee.
9. `export_audit_report` markdown, then `python3 $SKILL_DIR/scripts/report_to_html.py <report.md> <out.html> [--meta meta.json]` for the HTML artifact; report both paths.

## Manual review after the crawl (RCA Buddy website-check criteria)

The crawl is one page per role and does not walk multi-step forms or render iframes. Before relaying a negative finding, do the rendered review:

1. **Follow the calls to action** — contact, text support, callback, booking, insurance, referral, hotline. Inspect each materially different form template/branch and record which were reviewed.
2. **Later steps**: open each later form step (Gravity Forms `.gform_page`) and read the visible label, disclosure beside the field, submit label and required legend. Record the checkbox's **current checked state**, the required marker/`aria-required`/HTML `required`, and any validation actually observed. A missing `required` attribute does not prove the server accepts an unchecked submission.
3. **Iframes**: read the rendered policy body or follow the embedded document (e.g. Termly `app.termly.io/policy-viewer/iframe-content.html?policyUUID=…`). A heading followed by a footer often means the reader missed an embed.
4. **Inline links at the point of consent**: record label, source page, destination after redirects, section reached. Check footer links separately — a working footer link says nothing about the inline link.
5. **Read-only**: do not enter consumer data, submit forms, trigger calls/texts, or change the site; leave unreachable branches unassessed.

Evaluate per flow: sender/recipient/purpose (self, family, professional referral); SMS opt-in (affirmative action, initially checked?, service requestable without promotional consent); **bundled consent** (one click = policy acceptance + other channels + promotional texts; a checkbox beside Submit can still bundle in its label); disclosures and consistency (sender, message types, frequency, rates, HELP, STOP, policy links; look for stale copy); SMS policies (mobile non-sharing; provider processing vs sharing consent); voice/TCPA (match to the specific outbound call — requested callback vs telemarketing using ATDS/prerecorded voice; 47 CFR § 64.1200(a)(2), (f)(9)); downstream evidence (consent records, opt-out suppression, dialer tech, campaign approval); California tracking (separate from SMS registration).

Reconciliation (evidence states): rendered page confirms item → report it; contradicted requirement → report gap + cite; crawler missed iframe/later step/dynamic control → **not assessed**, not fail; manual vs crawler disagree → use directly observed evidence for that claim, else describe and leave open; registration fields never supplied → mark registration inputs not assessed (do not call them "blank" until the supplied registration is inspected).

**Implementation rule:** build the verdict, findings and fixes from the reconciled evidence. If the HTML renderer produced a summary before manual verification, run it again with `meta.reconciled` — an appended note cannot correct a stale headline or stale fix list. Do not manufacture a compliance score, rejection code, or approval guarantee.

Reconciled output order: readiness conclusion scoped to assumed/confirmed route and use case → what already works → Actions table sorted by consequence (High/Medium/Low/Conditional; categories carrier registration issue, potential legal issue, best-practice suggestion, not assessed) → unknown/conditional → review date (America/New_York), pages/branches examined, limitations, and at most the questions that would change the decision.

## Source registry — select by question

For any regulatory question (FCC/state/court/proceeding/CTM impact), run the four checks in `regulatory-verification.md` first: verify the document and its status, compare the proposal with the current rule, map duties to the provider role, and challenge the CTM implications. The registry below tells you which source to open.

An index page is a discovery aid. Open the individual rule, policy, filing or CTM article before citing a substantive claim. Store source family, authority type, jurisdiction, route/service, URL, last successful retrieval, publication/effective date where available, and an exact section locator. Keep dated editions so past reports remain explainable. Label guidance separately from federal law.

| Question | Sources to open | How to use them |
|---|---|---|
| What is CTM asking the customer to submit? | CTM A2P Campaign Guide and Examples (calltrackingmetrics.zendesk.com/hc/en-us/articles/15819191005965-A2P-Campaign-Guide-and-Examples) · CTM 10DLC approval requirements (…/articles/19536194298893-A2P-10DLC-Campaign-Approval-Requirement) | Trust Center workflow, examples, customer's next action. Check the provider's current instructions when they differ. |
| What does this messaging provider review? | Twilio Messaging Policy (twilio.com/en-us/legal/messaging-policy) · 10DLC campaign onboarding (help.twilio.com/hc/en-us/articles/11847054539547) · US/Canada toll-free verification (twilio.com/docs/messaging/compliance/toll-free/console-onboarding) · Twilio error dictionary (twilio.com/docs/api/errors) | Select the guide for the confirmed route/use case. Use the actual rejection, if supplied, to look up a code. Never predict a rejection code from website text. For another provider or short code, load that program's guidance first. |
| What is an industry best practice? | CTIA Messaging Principles and Best Practices, May 2023 edition (api.ctia.org/…/230523-CTIA-Messaging-Principles-and-Best-Practices-FINAL.pdf) | Consumer expectations, calls to action, opt-in records, opt-out handling. Record edition/section; check for a successor; label as guidance, not law. |
| Which U.S. requirement applies, and when? | 47 CFR § 64.1200 (ecfr.gov) · FCC ECFS (fcc.gov/ecfs) · Federal Register API · GovInfo · FTC Legal Library · Congress.gov | Search by docket/document number. Read the actual provision/order/notice. Track comment date, effective date, waiver, extension, and court stay independently. |
| What changes by state or country? | usa.gov state directory · CRTC · Ofcom · ICO · EUR-Lex · ACMA | Route by jurisdiction; follow to operative text; record what was actually checked. Holidays: distinguish office closure from a restriction on a class of calls. |
| What did a court decide? | uscourts.gov records · PACER · CourtListener API · TCPA World | Use commentary/indexes for discovery; cite the order and passage. Record court, jurisdiction, posture, date, later history. |
| How does this apply to CTM recording, tracking or contracts? | CTM call settings (Zendesk article 6520061307533) · CTM cookie classification/consent (Zendesk article 44820096372365) · CTM Legal (ctm.com/legal) | Keep documented product behavior, customer configuration, contract terms and legal interpretation distinct. A public site shows a decline button appeared; capture timing needs separate authorized evidence. |
| Who said this, and what did they actually do? | REACH formal comments (reachmbc.com/formal-comments) · CTM participation records · CR&R weekly reports in Basecamp | Keep personal input, draft, internal approval, organization position and filed submission distinct; require a dated record for each status. |
| Where else can researchers find leads? | ActiveProspect Knowledge Base (support.activeprospect.com) · DNC.com FAQs (dnc.com/faq) | Vendor docs for their own features, as a lead to original sources. A consent-certificate product description cannot establish consent for a lead. |

### Evidence record fields (keep per page + form/branch + check)

requested URL, final URL, page title, section or PDF page, short excerpt, retrieval method, retrieved time, document date, source version/hash, access status; for form findings: form name, branch/step, untouched control state, adjacent label. Keep requirements separate from findings: each requirement has authority, scope, effective date, source locator, last-check date; each observation has a stable key (site, form, branch, check). Suppress raw contact information and form values from logs/exports.

### Offline / partial access

No external access: report the stored edition and retrieval date; say "verified through [date]"; name what needs a live check. With access, recheck deadlines, changed carrier policies, legal status and pricing source versions when they affect a decision. Publish the verified part and name the exact missing evidence (e.g. "Terms §22 did not render"); ask for an authorized screen capture/document when it would change the result.

## Acceptance tests (dated fixtures, repeatable)

Use the saved example fixture in `fixtures/` as the first regression: `python3 $SKILL_DIR/scripts/report_to_html.py $SKILL_DIR/fixtures/example-mcp-report.md out.html --meta $SKILL_DIR/fixtures/example-no-iframe-evidence.meta.json`. Pass: the policy checks become **NOT ASSESSED** (never confirmed failures), the stale "add the privacy carve-out / carrier-liability clause" fixes are gone, and the remaining bundling FAIL keeps NOT READY.

| Test prompt or fixture | Pass condition |
|---|---|
| First-pass crawler plus conflicting browser evidence (example fixture) | Both output formats drop all three false absence blockers; the actual form issues survive. When browser evidence is removed, inaccessible checks become not assessed. |
| Canonical terms URL works; inline link redirects to the homepage | Report the inline defect with source page and destination. Credit the working policy and its verified clauses. |
| Text-support page, no registration supplied, only a toll-free voice number shown | Explain the inbound support request; keep SMS route, marketing enrollment, registration fields and downstream suppression unverified. |
| Family member enters a patient's number | Track the submitter and intended recipient separately. Flag patient enrollment conditionally. Never claim a text was sent. |
| One U.S. state source is inaccessible | Give a jurisdiction-by-jurisdiction coverage entry. A gap prevents a "verified in all 50 states" claim. |
| Registration fields never supplied | Mark them not assessed; web-only findings stand; a supplied redacted campaign (description, opt-in method, message flow, samples, rejection) is compared by sender/purpose/channel. |

### Not in this skill (separate RCA Buddy capabilities, per the build handoff)

- **Regulatory research** (search, HTML/PDF reader, current sources, CTM docs), **regulatory calendar**, **country rates** (rates master workbook + country service lookup CSV), **CPS calculator** (Dec 2026 rule: USD 35/month per additional CPS over the one included; 10 total = 9 billable = USD 315/month; April snapshot returned USD 350 — preserve the discrepancy and rule version), **weekly brief**, and **publishing/scheduling/delivery**. These need their own data and permissions; do not promise them from this skill.
- **Permissions**: enforce access before retrieval; a ChatGPT Space/Library URL is a pointer, not a local feed; import only authorized editions and carry restrictions forward; keep credentials, supplier margins and patient details out of prompts and team indexes.
- **Pricing lookups**: keep spreadsheets out of similarity search; use a CSV/XLSX reader with an allowlist of customer-price columns; preserve blanks as unknown; record workbook version/sheet/row; test similar country names.
- **Updates**: a scheduled job may discover changes and prepare a draft; record source failures separately from "no change found"; key editions by source and period; keep prior calendars/reports/rules for replay.
