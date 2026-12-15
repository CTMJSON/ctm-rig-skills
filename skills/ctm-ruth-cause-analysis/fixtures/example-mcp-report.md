# SMS Opt-In Audit — NOT READY

**🔴 NOT READY** · 3 blockers · 1 review item

| | |
|---|---|
| **URL** | https://example-health.example/ |
| **Brand** | Example Healthcare |
| **Use case** | MARKETING |
| **Audited** | 2026-12-15T16:57:45.650Z |
| **Registry** | v1.0.0 (verified 2026-10-21) |

## Coverage

| Page | HTTP | Forms | Phone inputs | SMS controls |
|---|---|---|---|---|
| https://example-health.example/ | 200 | 2 | 1 | 0 |
| https://example-health.example/privacy-policy/ | 200 | 0 | 0 | 0 |
| https://example-health.example/terms-and-conditions/ | 200 | 0 | 0 | 0 |

**Checks:** 1 passed · 5 findings · 2 unknown · 10 not applicable

**Limitations**
- https://example-health.example/: Possible closed shadow roots on: img (176x61), span (12x40), img (77x150), img (103x150), li#mega-menu-50581-1-0 (176x1), img (171x150), img (112x150), li#mega-menu-50619-1-0 (176x1), img (163x150), img (271x404), source[type=image/webp] (0x16), img (560x374), span (64x2), div#gf_17 (683x0), span (34x0), input#input_17_284[type=text] (35x38), input#input_17_285[type=text] (34x38), input#input_17_289[type=text] (34x38), input#choice_17_1_0[type=radio] (1x1), input#choice_17_1_1[type=radio] (1x1). Content inside closed shadow roots cannot be inspected; a consent control there would not be seen. Verify manually before trusting an OPTIN-ABSENT result.
- https://example-health.example/privacy-policy/: Page contains iframes; content inside them was not rendered. Treat related checks as unknown.
- https://example-health.example/privacy-policy/: Possible closed shadow roots on: img (176x61), span (12x40), img (77x150), img (103x150), li#mega-menu-50581-1-0 (176x1), img (171x150), img (112x150), li#mega-menu-50619-1-0 (176x1), img (163x150), div (1140x20), div (1120x20), div (166x40), div (166x0), source[type=image/webp] (0x16), img (208x73), img (208x43), img (208x53), img (96x47), img (96x96), span#elementor-device-mode (1x1). Content inside closed shadow roots cannot be inspected; a consent control there would not be seen. Verify manually before trusting an OPTIN-ABSENT result.
- https://example-health.example/terms-and-conditions/: Page contains iframes; content inside them was not rendered. Treat related checks as unknown.
- https://example-health.example/terms-and-conditions/: Possible closed shadow roots on: img (176x61), span (12x40), img (77x150), img (103x150), li#mega-menu-50581-1-0 (176x1), img (171x150), img (112x150), li#mega-menu-50619-1-0 (176x1), img (163x150), div (1140x20), div (1120x20), div (166x40), div (166x0), source[type=image/webp] (0x16), img (208x73), img (208x43), img (208x53), img (96x47), img (96x96), span#elementor-device-mode (1x1). Content inside closed shadow roots cannot be inspected; a consent control there would not be seen. Verify manually before trusting an OPTIN-ABSENT result.

## Findings

### 1. FAIL — SMS consent control on the live site

No SMS consent control on the audited page

**Twilio code:** no external code

- https://example-health.example/: no visible SMS consent checkbox. May trigger 30925 / 30924 / 30909 on submission.
  - Evidence: https://example-health.example/ (`home-forms`)

### 2. FAIL — Privacy policy sharing language

Privacy policy conflicts with 10DLC non-sharing requirements

**Twilio code:** `30932` · `30908`

- Policy never mentions SMS or mobile opt-in data and has no explicit carve-out.
- No conflicting sharing language detected.
  - Evidence: https://example-health.example/privacy-policy/ (`privacy-text`)
  - Evidence: https://example-health.example/privacy-policy/

### 3. FAIL — Terms: carrier non-liability clause

Terms omit the carrier non-liability clause

**Twilio code:** `30563`

- No carrier non-liability clause (carriers not liable for delayed/undelivered messages).
  - Evidence: https://example-health.example/terms-and-conditions/ (`terms-text`)

### 4. WARN — Registration: description and sample messages

Campaign description or sample messages are incomplete

**Twilio code:** no external code

- Campaign description and sample messages are both blank.

## Passed

| Check | Result |
|---|---|
| LINK-POLICIES Privacy Policy and Terms links resolve and are reachable | ✅ Privacy HTTP 200, Terms HTTP 200 |

## Unknown — needs your input

These are **not** passes. Nothing was concluded.

- **30907** Campaign vetting rejection - Website URL Validation Issue — Brand name not found on the audited page; human review needed.
- **30909** Campaign rejected: Message Flow or Call to Action incomplete/unverified — No message_flow supplied. This rule reads the registration field, not the crawled site.

## What to do

1. Add one dedicated SMS consent checkbox, unchecked by default.
2. Do not add the `required` attribute; users must submit without opting in.
3. Keep SMS consent separate from Terms/Privacy acceptance and from email/voice.
4. Put all four disclosures directly in the label: message type, frequency, "message and data rates may apply", and "Reply STOP".
5. Add, near the top of the policy: "Notwithstanding any other provision of this Privacy Policy, no mobile information or SMS opt-in data will be shared with third parties or affiliates for marketing or promotional purposes."
6. Revise or scope any general clause that permits sharing with advertisers, marketing partners, or affiliated companies.
7. State message frequency and include the "message and data rates may apply" line.
8. Add: "Carriers are not liable for delayed or undelivered messages."
9. Provide at least two sample messages that name the brand and include STOP.
10. Wrap template variables in [brackets].
11. Make samples match the declared use case.

---

_Findings are grouped by root cause: several Twilio codes can describe one gap, and fixing that gap clears all of them. Unknown items are never counted as passes. No carrier approval is guaranteed._