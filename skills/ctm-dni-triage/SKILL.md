---
name: ctm-dni-triage
description: "Use when a customer or colleague reports that tracking numbers are not swapping on their website, calls are unattributed, the CTM script is not loading, or dynamic number insertion (DNI) is not working on a page. Triggers: numbers not swapping, tracking script not working, calls not attributed, DNI broken, t.js not loading, why is this number not changing, audit this page call tracking. Requires a page URL or domain plus the CTM account id; uses the account REST credential from the macOS Keychain for call-level evidence."
---

# CTM DNI triage

Diagnose why CTM is or is not replacing phone numbers on a live site, then state
the fix with evidence. You are looking at the **customer's deployed page and the
real tracking script**, not at CTM's configuration screens alone.

## The four layers

Check in order. Each layer makes the next one cheaper to reason about.

| # | Layer | Question | Where |
|---|---|---|---|
| 1 | Script | Did `t.js` load and boot? | browser network + `window.__ctm` |
| 2 | Rule | Did CTM resolve a tracking source for *this exact URL*? | `__ctm.config.filtered_rules` |
| 3 | DOM | Do the numbers exist, in what markup, and are they marked? | `data-ctm-tracked`, `tel:` hrefs |
| 4 | Attribution | What did CTM actually record for a real call? | REST `calls/{id}.json` + `/web.json` |

## Run the tool

Do not reimplement the browser logic. Run it:

```bash
python3 scripts/ctm_dni_triage.py <url> --account <id> [--click "<selector>"]
```

| Flag | Use |
|---|---|
| `--click <sel>` | Numbers only appear after a click (menu, accordion). Re-snapshots after clicking. |
| `--wait <ms>` | Slow sites; default 8000 |
| `--no-rest` | Skip the call-level check (no Keychain key, or fast triage) |
| `--headed` | Show the browser when you need to watch |
| `--json` | Full raw layers for deeper analysis |

The URL matters. **Always test the URL the customer actually lands on**, with its
real `utm_*` / `gclid` parameters. A bare domain resolves zero rules and looks
like a total failure when the tagging is fine.

## Interpreting the verdicts

The tool prints a verdict code. Act on it:

| Verdict | Meaning | Next step |
|---|---|---|
| `NO_SCRIPT` | `t.js` never rendered on the page | Find the tag in the template or a CMS toggle that suppresses it. Confirm with `curl -s <url> \| grep tctm`. |
| `BLOCKED` | Tag in HTML but never requested | Script blocker, CSP, or a consent gate. Check Network with blocking off. |
| `NO_ENGINE` | Requested but `__ctm` never initialised | JS error, or a blocker rewrote the response. |
| `NO_RULE` | Rules exist but **zero** matched this URL | Compare live `utm_*`/`gclid` against the source's match condition. Most common cause: **campaign-year or medium mismatch** (`py2027` vs `py2026`, `sem` vs `pmax`). |
| `NO_POOL` | Rule matched, no pool fetched | Target numbers not attached to the source, or empty pool. |
| `NOT_SWAPPED` | Numbers present, none tracked | Now check markup and timing (below). |
| `STALE_HREF` | Label swapped, `tel:` href stale | **Serious.** Selector target on a `tel:` link. Clicks report the tracking number while the browser dials the original. Use a numeric target. |
| `LINK_REPLACED` | A tracked `<a>` has no `tel:` href | A selector target replaced `innerHTML` and stripped the destination. Check whether it should still be click-to-call. |
| `SWAPPED` | Numbers are marked tracked | Confirm `href`s too, then move to attribution. |
| `DEFERRED` | 0 numbers before interaction, N after | Content is mounted on demand. Needs a re-scan hook. |

## The five failure modes worth memorising

### 1. The script is not on the page at all

Some platforms gate the tag behind a page-level CMS flag. On Next.js/Sitecore the
renderer commonly does:

```js
if (route?.fields?.EnableCallTrackingMetrics?.value !== true) return null;
```

Symptom: `t.js` absent, `__ctm` undefined, numbers present and dialable.
Check the page's serialized route data (e.g. `window.__NEXT_DATA__`) for a boolean
flag, then compare a working page against a broken one — that diff finds it fast.

### 2. The script loads but resolves no rule

`rules_count > 0` but `filtered_rules == 0` means the tag is healthy and the
**URL does not match any tracking source**. Print the source's match condition
and diff it character by character against the live URL. Do not assume the
customer is sending the parameters they think they are.

### 3. Numbers mounted on demand are invisible to the passive scan

Initialisation scans once: immediately if `document.readyState` is already
`interactive`/`complete`, otherwise on `DOMContentLoaded` (and an early pass may
run if `document.body` exists, with the DOM-ready pass scheduled 100 ms later).
There is also an **800 ms fallback** to `runNow()`. Whether a replacement actually
happens at that point depends on cached pool data or the async `/p.js` response.

**The timed sweeps are not a recurring scan for new numbers.** They exist to
attach tracking to tracking numbers already assigned. So a number rendered by a
click handler, an accordion, or a React portal after initialisation is generally
**not** picked up — and is **re-mounted on every open**, discarding the swap.

Use `--click` to confirm, then the fix is an explicit re-scan on render:

```js
function notifyCtm() {
  if (typeof window.__ctm === 'undefined') return;   // script absent or blocked
  window.__ctm.main?.runNow?.(document.querySelector('#header'));
}
```

Call it after the DOM commits (a `useEffect` on the open state, or
`requestAnimationFrame`), on **every** open, not once. Auto-start can also be
suppressed by delayed mode or the marketing-consent check — if `__ctm` exists but
never scans, check consent state before assuming a timing bug.

### 4. Script injected after the load event never runs its first scan

If a framework mounts the tag on client-side navigation (e.g. a Next.js route
component using `strategy: "afterInteractive"`), `t.js` can boot **after** the
page's load event. `__ctm` exists, but **zero initial scans run** and nothing
swaps.

This is not visible from config alone — you must observe it. `runNow(scope)` is
the reliable fix. Remember the marketing-consent consequence below: do not use
this to bypass consent.

### 5. Selector vs numeric targets on `tel:` links

This is the highest-risk failure because **the visible number looks correct**.

A selector match takes a different code path from a numeric match. It replaces
the selected element's `innerHTML`, attaches tracking events, and sets
`data-ctm-tracked="1"` — but it bypasses the ordinary number-matching branch,
which is the branch that updates `href` (and `alt`).

| Target type | Visible label | `tel:` href | Nested markup |
|---|---|---|---|
| Numeric (`1.800.559.3500`) | swaps | **swaps** | preserved |
| Selector (`s:<css>`) | swaps | **stays original** | **destroyed** |

So a selector target on `<a href="tel:+18005593550">(800) 559-3550</a>` shows
the tracking number while taps still dial the original line.

**The built-in click handler does not rescue it.** `__ctm.tracker.attachEvents()`
records the click; it neither rewrites `href` nor intercepts navigation. The
result is the worst combination: analytics reports the assigned tracking number
while the browser dials the stale destination. Desktop Click-to-Call silently
loses attribution; mobile taps fail outright.

Two further consequences of `innerHTML` replacement:

- **Nested markup is destroyed, not just a text node.** A selector landing on a
  wrapper wipes child elements (e.g. a `TTY: 711` line, a `tel:` anchor, an icon).
  Always aim at the leaf element that contains only the number.
- Because the anchor tag itself is replaced by text, an `a[href^="tel:"]` inside
  a selector target may no longer be an anchor afterwards. Check the element type,
  not only the digits.

**Rule: numeric targets for `tel:` links. Selector targets only for plain-text
numbers, and only when pointed at a leaf element.**

Verify both the text and the destination, never just the label:

```js
[...document.querySelectorAll('a[href^="tel:"],[data-ctm-tracked]')]
  .map(a => ({ tag: a.tagName, shown: a.textContent.trim(), dials: a.getAttribute('href') }));
```

Where a selector is genuinely required on a CTA, correct the destination during
replacement and do not rely on click tracking to repair it.

## How the swap is keyed

Pool data arrives keyed by what the target matched, and the key differs by type:

```js
// numeric target
__ctm_invoke({ "2542857.1.800.559.3500": ["1","888","691","7798"] });
// selector target — key is <source_id>.s:<literal selector>, punctuation intact
__ctm_invoke({ "2542857.s:#header [data-ctm-phone]": ["1","888","691","7798"] });
```

The selector keeps its literal punctuation, and `/p.js` URL-encodes the full
browser pool ID when requesting it. That encoding is a common reason a
hand-built request returns empty while the browser happily swaps.

**Debugging trap:** when stubbing `pool.load` to test a swap, supply the key the
engine actually requests. A numeric-keyed stub with a selector rule produces a
silent no-op that looks exactly like a product defect. When a swap appears to
fail silently, log what `pool.load` is *requested with* before concluding anything.

## Layer 4: the call-level evidence

`/web.json` is the richest single view of a visitor session. Fetch it per call:

```bash
# newest calls, with session data requested
GET /api/v1/accounts/<acct>/calls?per_page=25&filter_visitor_data=1

# one call: what CTM attributed
GET /api/v1/accounts/<acct>/calls/<call_id>.json

# one call: the session behind it
GET /api/v1/accounts/<acct>/calls/<call_id>/web.json
```

`/web.json` returns `status`, `session`, `paid_ads_data`, `google_ads_activity`,
`timezone`. The session contains:

| Field | Why it matters |
|---|---|
| `touchpoints.first` / `.last` | First and most recent touch, incl. `clickid`, `source`, `medium`, `tracking_source_name` |
| `landing_url` / `referral_url` | The URL that *should* have matched a rule — diff against rule conditions |
| `url_history` | Ordered `host` + `pathname` walk; shows the true journey |
| `cookies` | `gclid`/`fbp`/`hubspot`/`webproperty` presence tells you which tags ran |
| `numbers[]` | Numbers **seen** vs `clicks`/`views` — proves whether a tracked number was served |
| `custom_variables` | Consent state and site-injected values |
| `score`, `loc`, `ua` | Confidence and device/geo context |

**The key move:** compare `session.landing_url` and `touchpoints.last.clickid`
against the numeric/selector target that actually served the call. If the landing
URL matches a campaign but `attributed.source` is generic, the rule did not fire —
and you can quote both values as proof.

If `numbers[]` shows views but `clicks: 0`, a tracked number was displayed and
never tapped — that is a different problem from a swap failure, and the two are
easy to conflate.

## Credentials

REST keys live in the macOS Keychain:

```bash
security find-generic-password -s ctm-env -a ctm_<account_id> -w
```

- Never print, log, or paste the value into a report or a message.
- If the key is missing, keep going with `--no-rest`: layers 1–3 usually
  diagnose the page-level problem without it. Say explicitly that the
  call-level evidence was unavailable.
- Some accounts 404 on some endpoints (`tracking_sources`, `tracking_numbers`).
  `numbers`, `calls`, `target_numbers`, `sources` and `receiving_numbers`
  generally work. A 404 is an account-scope quirk, not a broken credential —
  verify the key with a cheap `GET calls?per_page=1`.

## Rules for the report you write

- **State what you measured, not what is usually true.** Quote `rules_count`,
  `filtered_rules`, the exact landing URL, and the exact `href`.
- **Never claim a fix works without running it.** If you simulate, say so.
- **Do not promise CTM-side work.** In customer-facing material, describe
  *where* a change is made (site front-end vs CTM platform self-service), not
  who will do it.
- **Separate the two audiences.** Internal notes may include the raw layers,
  the account name, and reasoning; customer documents should not.
- If you cannot reproduce it, say the diagnosis is inconclusive and list what
  you ruled out.

## Common mistakes

| Mistake | Reality |
|---|---|
| Testing the bare domain | No `utm_*` → zero rules → false "broken" verdict. Test the real landing URL. |
| Trusting the visible number | A selector target on a `tel:` link shows the new number and dials the old one. Read `href`. |
| Assuming "script loaded" means "scanning" | Scripts mounted after the load event boot with zero scans. |
| Filing a rule and calling it fixed | If the numbers are click-gated, the rule alone changes nothing. |
| Blaming the customer's params first | Check for a CMS/template flag suppressing the tag before arguing about campaign strings. |
| Reusing a stubbed pool | The key format differs between numeric and selector targets; a wrong stub fakes a defect. |
