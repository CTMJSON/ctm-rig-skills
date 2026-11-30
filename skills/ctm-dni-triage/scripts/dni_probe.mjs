#!/usr/bin/env node
/**
 * dni_probe.mjs - browser half of CTM DNI triage.
 *
 * Loads a customer page in Chromium and reports the layers that decide whether
 * CTM tracking numbers swap: script presence, engine config resolution, and the
 * markup of every phone number on the page.
 *
 * Usage:
 *   node dni_probe.mjs --url <url> --account <id> [--click <selector>] [--wait 8000] [--json]
 *
 * Requires Playwright. Resolution order: NODE_PATH, then CTM_PLAYWRIGHT_ROOT
 * (default ~/scripts/ctm-account-audit/node_modules), then a bundled install.
 */
import { createRequire } from 'node:module';
import path from 'node:path';
import os from 'node:os';

const require = createRequire(import.meta.url);

function loadPlaywright() {
  const roots = [
    process.env.CTM_PLAYWRIGHT_ROOT,
    path.join(os.homedir(), 'scripts', 'ctm-account-audit', 'node_modules'),
  ].filter(Boolean);
  try { return require('playwright'); } catch {}
  for (const r of roots) {
    try { return require(path.join(r, 'playwright')); } catch {}
  }
  console.error('ERROR: playwright not found. Set CTM_PLAYWRIGHT_ROOT to a node_modules dir containing playwright.');
  process.exit(2);
}

const { chromium } = loadPlaywright();

// ---- arg parsing -----------------------------------------------------------
const argv = process.argv.slice(2);
function arg(name, fallback = null) {
  const i = argv.indexOf('--' + name);
  if (i === -1) return fallback;
  const v = argv[i + 1];
  return v && !v.startsWith('--') ? v : true;
}
const URL_ = arg('url');
const ACCOUNT = arg('account');
const CLICK = arg('click');
const WAIT = parseInt(arg('wait', '8000'), 10);
const HEADED = !!arg('headed', false);
const JSON_OUT = !!arg('json', false);

if (!URL_ || !ACCOUNT) {
  console.error('Usage: node dni_probe.mjs --url <url> --account <id> [--click <sel>] [--json]');
  process.exit(2);
}

// ---- in-page snapshot ------------------------------------------------------
// Runs inside the page. Must stay dependency-free and serialisable.
function snapshot() {
  const ctm = window.__ctm;
  const out = { ctm: typeof ctm };

  // ---- CTM engine state (only when the script actually booted) --------------
  if (ctm) {
    const cfg = ctm.config || {};
    out.aid = cfg.aid ?? null;
    out.tracking_source = cfg.tracking_source ?? null;
    out.rules_count = Array.isArray(cfg.rules) ? cfg.rules.length : null;
    out.filtered_rules = (cfg.filtered_rules || []).length;
    out.pools = Object.keys(cfg.pools || {}).length;
    out.mapping = Object.keys(cfg.mapping || {}).length;
    try {
      out.filtered_detail = JSON.stringify((cfg.filtered_rules || []).slice(0, 2)).slice(0, 600);
    } catch (e) { out.filtered_detail = null; }
  }

  // ---- phone numbers on the page -------------------------------------------
  // Reported even when CTM is absent: that is exactly the case a "no script"
  // diagnosis needs, since the numbers can be present and untracked.
  const NUM = /(?<!\d)(?:\+?1[\s.\-]?)?\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]?\d{4}(?!\d)/;
  const VANITY = /\b\(?\d{3}\)?[\s.\-]?[A-Z]{3,4}[\s.\-][A-Z]{2,4}\b/;
  const seen = new Set();
  const nodes = [];

  const consider = (el, own) => {
    if (!el || nodes.length >= 40) return;
    const isTel = el.tagName === 'A' && (el.getAttribute('href') || '').startsWith('tel:');
    if (!own) return;
    const txt = own.trim();
    if (txt.length > 40) return;                  // prose, not a number label
    const digits = txt.replace(/\D/g, '');
    const isNum = NUM.test(txt) && (digits.length === 10 || digits.length === 11);
    const isVanity = VANITY.test(txt) && digits.length === 3;
    if (!isTel && !isNum && !isVanity) return;

    const key = txt + '|' + (isTel ? el.getAttribute('href') : '');
    if (seen.has(key)) return;
    seen.add(key);
    nodes.push({
      tag: el.tagName,
      text: txt.slice(0, 40),
      tel_href: isTel ? el.getAttribute('href') : null,
      tracked: el.getAttribute('data-ctm-tracked'),
      cls: (typeof el.className === 'string' ? el.className : '').slice(0, 90),
      visible: !!(el.offsetParent || el.getClientRects().length),
    });
  };

  document
    .querySelectorAll('a[href^="tel:"], [data-ctm-tracked], p, span, div, li, td, strong, b')
    .forEach((el) => {
      if (nodes.length >= 40) return;
      if (el.children.length > 2) return;         // leaf-ish only
      const own = [...el.childNodes]
        .filter((n) => n.nodeType === 3)
        .map((n) => n.textContent)
        .join('')
        .trim();
      consider(el, own);
    });

  out.numbers = nodes;
  out.tel_links = document.querySelectorAll('a[href^="tel:"]').length;
  out.tracked_count = document.querySelectorAll('[data-ctm-tracked]').length;
  return out;
}

// ---- main ------------------------------------------------------------------
const tctmHost = `${ACCOUNT}.tctm.co`;
const result = {
  url: URL_, account_id: ACCOUNT, requests: [], console: [], errors: [],
  click: CLICK || null,
};

const browser = await chromium.launch({ headless: !HEADED });
const ctx = await browser.newContext({
  viewport: { width: 1440, height: 1000 },
  userAgent:
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
});
const page = await ctx.newPage();
page.on('request', (r) => { if (r.url().includes(tctmHost)) result.requests.push(r.url()); });
page.on('console', (m) => { if (/ctm|swap|pool/i.test(m.text())) result.console.push(m.text().slice(0, 300)); });
page.on('pageerror', (e) => result.errors.push(String(e).slice(0, 300)));

try {
  await page.goto(URL_, { waitUntil: 'domcontentloaded', timeout: 60000 });
} catch (e) {
  result.errors.push('navigation: ' + String(e).split('\n')[0].slice(0, 200));
}
await page.waitForTimeout(WAIT);

result.before_interaction = await page.evaluate(snapshot);

if (CLICK) {
  try {
    await page.click(CLICK, { timeout: 12000 });
    await page.waitForTimeout(2500);
    result.after_interaction = await page.evaluate(snapshot);
  } catch (e) {
    result.errors.push(`click ${CLICK}: ` + String(e).split('\n')[0].slice(0, 200));
  }
}

// Distinguishes "never rendered" from "rendered then blocked/removed".
result.script_tags = await page.evaluate(
  () => [...document.querySelectorAll('script[src]')].map((s) => s.src).filter((s) => s.includes('tctm')),
);
result.script_loaded = result.requests.some((u) => u.includes('/t.js'));

await browser.close();
console.log(JSON.stringify(result));
