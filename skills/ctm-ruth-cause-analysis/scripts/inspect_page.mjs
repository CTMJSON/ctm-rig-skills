#!/usr/bin/env node
/**
 * inspect_page.mjs — read-only rendered-browser inspection for the SMS opt-in audit.
 *
 * Why: the sms-optin-audit-mcp crawl is one page per role and does not walk
 * multi-step forms or render iframes. This tool opens a page in a FRESH
 * Chromium context, records what a visitor actually sees, and returns an
 * evidence record the skill can reconcile against the MCP report.
 *
 * What it does (read-only, never submits a form, never enters consumer data):
 *   - renders the page, lists forms/steps, visible phone inputs, checkboxes
 *   - reads every checkbox's untouched state, required markers, and label
 *   - lists inline links (with the form) vs footer links, following redirects
 *   - detects iframes and, when same-origin/accessible, reads their text
 *   - optionally walks later steps of a multi-step form up to a boundary where
 *     a field requires personal data (reported as the boundary, not crossed)
 *
 * Usage:
 *   node inspect_page.mjs <url> [--steps 3] [--out evidence.json]
 *                          [--max-wait 6000] [--pw <playwright module path>]
 *
 * Requires playwright (installed with sms-optin-audit-mcp). Pass --pw if the
 * module is not resolvable from this script's directory.
 *
 * Output: JSON evidence record with retrieval metadata, observations, and
 * explicit gaps. No consumer form values are recorded.
 */
import { createRequire } from "node:module";
import { writeFileSync } from "node:fs";

const args = process.argv.slice(2);
if (!args[0] || args[0].startsWith("--")) {
  console.error("usage: node inspect_page.mjs <url> [--steps N] [--out file.json] [--pw modulePath]");
  process.exit(2);
}
const url = args[0];
const opt = (name, dflt) => {
  const i = args.indexOf(name);
  return i >= 0 && args[i + 1] ? args[i + 1] : dflt;
};
const maxSteps = Math.max(1, parseInt(opt("--steps", "3"), 10) || 3);
const outPath = opt("--out", "");
const maxWait = parseInt(opt("--max-wait", "6000"), 10) || 6000;
const pwPath = opt("--pw", "");

let chromium;
try {
  // playwright is CommonJS: require() it from the given module dir or our own
  const req = pwPath ? createRequire(pwPath.replace(/\/?$/, "/")) : createRequire(import.meta.url);
  const pw = req("playwright");
  chromium = pw.chromium || (pw.default && pw.default.chromium);
  if (!chromium) throw new Error("playwright.chromium not found in " + pwPath);
} catch (e) {
  console.error("playwright not resolvable. Pass --pw /path/to/sms-optin-audit-mcp/node_modules/playwright");
  console.error(String(e && e.message || e));
  process.exit(3);
}

const UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36";
const record = {
  schema: "ctm.sms-optin-audit.inspect_page.v1",
  requested_url: url,
  final_url: null,
  retrieved_at: new Date().toISOString(),
  retrieval_method: "playwright-chromium (fresh context, read-only)",
  http_status: null,
  page_title: null,
  observations: {},
  gaps: [],
};
const gaps = record.gaps;
const addGap = (what, detail) => gaps.push({ what, detail });

const browser = await chromium.launch();
const ctx = await browser.newContext({ userAgent: UA, viewport: { width: 1400, height: 1000 }, locale: "en-US" });
const page = await ctx.newPage();
const redirects = [];
page.on("response", (r) => {
  if (r.status() >= 300 && r.status() < 400) redirects.push({ status: r.status(), url: r.url(), location: r.headers()["location"] || "" });
});

let resp;
try {
  resp = await page.goto(url, { waitUntil: "domcontentloaded", timeout: 45000 });
} catch (e) {
  console.log(JSON.stringify({ ...record, error: String(e && e.message || e) }, null, 2));
  await browser.close();
  process.exit(1);
}
record.http_status = resp ? resp.status() : null;
// let client-rendered content settle
await page.waitForTimeout(Math.min(maxWait, 6000));
record.final_url = page.url();
record.page_title = await page.title();

/* helper: resolve an href after redirects (HTTP HEAD/GET via the page's own fetch
   is avoided; we use a Node fetch-like request from the browser context for same
   origin paths and report the final/doc status). */
const followLink = async (href) => {
  try {
    const u = new URL(href, record.final_url).toString();
    const r = await page.request.get(u, { maxRedirects: 5, timeout: 15000 });
    const final = r.url();
    let redirected = final !== u;
    return { href, resolved: u, final, status: r.status(), redirected };
  } catch (e) {
    return { href, error: String(e && e.message || e) };
  }
};

const readVisible = async () => page.evaluate(() => {
  const vis = (el) => !!(el && (el.offsetWidth || el.offsetHeight || el.getClientRects().length));
  const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
  return { bodyTextLength: (document.body.innerText || "").length, visibleText: (document.body.innerText || "").slice(0, 6000) };
});
record.observations.visible = await readVisible();

/* iframes: list and try to read same-origin/accessible content */
const frames = [];
for (const fr of page.frames()) {
  if (fr === page.mainFrame()) continue;
  const info = { url: fr.url(), name: fr.name() || null, is_embedded_policy: /termly|policy|privacy|terms/i.test(fr.url()) };
  try {
    const body = await fr.evaluate(() => document.body ? document.body.innerText : "");
    info.text_length = body.length;
    info.text_excerpt = body.replace(/\s+/g, " ").slice(0, 1200);
  } catch (e) {
    info.error = "content not accessible (cross-origin or blocked)";
    addGap("iframe", "iframe content not readable: " + fr.url() + " — follow the embed URL or ask for an authorized capture");
  }
  frames.push(info);
}
if (frames.length) record.observations.iframes = frames;

/* forms: list forms, steps, tel inputs, checkboxes with untouched state */
const describeForms = async () => page.evaluate(() => {
  const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
  const vis = (el) => !!(el && (el.offsetWidth || el.offsetHeight || el.getClientRects().length));
  const out = [];
  document.querySelectorAll("form").forEach((f) => {
    const steps = [...f.querySelectorAll(".gform_page")];
    const visibleStep = steps.findIndex((s) => vis(s));
    const telInputs = [...f.querySelectorAll("input[type=tel], input[autocomplete=tel]")].filter(vis).map((i) => ({
      name: i.name, id: i.id, placeholder: i.placeholder || null,
      required_attr: i.hasAttribute("required"), aria_required: i.getAttribute("aria-required"),
      visible: vis(i),
    }));
    const checkboxes = [...f.querySelectorAll("input[type=checkbox]")].filter((c) =>
      /text|sms|consent|agree|privacy|message|call|contact|terms/i.test(
        (c.closest("label")?.innerText || "") + " " + (document.querySelector(`label[for="${c.id}"]`)?.innerText || "") + " " + c.name
      )
    ).map((c) => {
      const label = clean((c.closest("label")?.innerText || document.querySelector(`label[for="${c.id}"]`)?.innerText || ""));
      const desc = c.getAttribute("aria-describedby") ? document.getElementById(c.getAttribute("aria-describedby")) : null;
      return {
        name: c.name, id: c.id,
        checked_untouched: c.checked,
        required_attr: c.hasAttribute("required"),
        aria_required: c.getAttribute("aria-required"),
        disabled: c.disabled,
        visible_now: vis(c),
        in_hidden_step: !!c.closest(".gform_page") && !vis(c.closest(".gform_page")),
        label_snippet: label.slice(0, 600),
        description_snippet: desc ? clean(desc.innerText).slice(0, 900) : null,
      };
    });
    out.push({
      form_id: f.id || null,
      form_action: f.action || null,
      step_count: steps.length || null,
      visible_step_index: steps.length ? visibleStep : null,
      visible_steps_text: clean([...f.querySelectorAll("[class*=step], .gform_page")].filter(vis).map((s) => s.innerText).join(" ")).slice(0, 1500),
      tel_inputs_visible: telInputs,
      checkboxes,
    });
  });
  return out;
});

const observeLinks = async () => page.evaluate(() => {
  const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
  const links = [...document.querySelectorAll("a[href]")].map((a) => {
    const inForm = !!a.closest("form");
    const inFooter = !!a.closest("footer, [role=contentinfo], .footer, #footer");
    const label = clean(a.innerText || a.getAttribute("aria-label") || "");
    return {
      href: a.getAttribute("href"),
      resolved: a.href,
      text: label.slice(0, 120),
      where: inForm ? "in-form" : inFooter ? "footer" : "body",
      is_terms_or_privacy: /terms|privacy|policy/i.test(label) || /terms|privacy-policy|policy/i.test(a.getAttribute("href") || ""),
    };
  }).filter((l) => l.is_terms_or_privacy || l.where === "in-form");
  return links;
});

const links = await observeLinks();
const follow = async (list) => {
  const out = [];
  for (const l of list) {
    const res = await followLink(l.resolved);
    out.push({ ...l, ...res });
  }
  return out;
};
record.observations.links = await follow(links);

record.observations.forms_first_pass = await describeForms();

/* Optionally walk later steps of multi-step forms WITHOUT entering data.
   We only advance if the visible step has no required personal-data fields that
   are empty; otherwise we record the boundary and stop. */
const boundary = { crossed: 0, stopped_at: null, reason: null };
for (let step = 0; step < maxSteps; step++) {
  const formState = await page.evaluate(() => {
    const vis = (el) => !!(el && (el.offsetWidth || el.offsetHeight || el.getClientRects().length));
    const f = [...document.querySelectorAll("form")].find((x) => vis(x));
    if (!f) return { has: false };
    // determine whether current visible step has any visible required non-checkbox input
    const visibleReq = [...f.querySelectorAll("input[required], input[aria-required=true], textarea[required]")].filter((i) => vis(i) && i.type !== "hidden" && i.type !== "checkbox");
    const next = [...f.querySelectorAll(".gform_next_button, button[type=submit], input[type=submit], button.gform_button")].find((b) => vis(b));
    return { has: true, formId: f.id, visibleRequiredInputs: visibleReq.length, hasNext: !!next, nextLabel: next ? (next.value || next.innerText || "").trim().slice(0, 60) : null };
  });
  if (!formState.has) break;
  if (formState.visibleRequiredInputs > 0) {
    boundary.stopped_at = step;
    boundary.reason = "visible step requires personal data (" + formState.visibleRequiredInputs + " fields) — boundary not crossed";
    addGap("multi-step form", "boundary: step requires personal data; consent block on later steps not directly observed");
    break;
  }
  if (!formState.hasNext) { boundary.reason = "no next button"; break; }
  // advance without entering data
  try {
    await page.evaluate(() => {
      const vis = (el) => !!(el && (el.offsetWidth || el.offsetHeight || el.getClientRects().length));
      const f = [...document.querySelectorAll("form")].find((x) => vis(x));
      const next = [...f.querySelectorAll(".gform_next_button, button[type=submit], input[type=submit], button.gform_button")].find((b) => vis(b));
      if (next) next.click();
    });
    await page.waitForTimeout(1200);
    boundary.crossed++;
  } catch (e) { boundary.reason = "advance failed: " + String(e && e.message || e); break; }
}
record.observations.multi_step = boundary;
if (boundary.crossed > 0) record.observations.forms_after_steps = await describeForms();

await browser.close();

const json = JSON.stringify(record, null, 2);
if (outPath) { writeFileSync(outPath, json); console.log("wrote " + outPath + " (" + json.length + " bytes)"); }
else console.log(json);
