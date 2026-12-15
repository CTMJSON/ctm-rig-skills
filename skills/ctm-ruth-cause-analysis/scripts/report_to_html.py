#!/usr/bin/env python3
"""Render an sms-optin-audit-mcp markdown report as a self-contained HTML artifact.

Usage:
    python3 report_to_html.py <report.md> <out.html> [--meta meta.json]

The markdown report is the ONLY source of findings/verdicts. Optional meta.json
may add carrier-team context that is not in the MCP output:
    {"customer": "...", "ticket": "...", "prepared_by": "...",
     "optin_context": "...", "notes": ["..."]}
Never put credentials, account ids, or internal pricing in meta.json.
"""
import json
import re
import sys
import html as H
from datetime import datetime


def esc(s):
    return H.escape(s, quote=True)


def split_report(md):
    """Split the fixed-order MCP markdown into sections."""
    lines = md.splitlines()
    title = ""
    header_lines = []
    sections = {}
    cur = None
    for ln in lines:
        if ln.startswith("# ") and not title:
            title = ln[2:].strip()
            continue
        m = re.match(r"^## (.+)$", ln)
        if m:
            cur = m.group(1).strip()
            sections[cur] = []
            continue
        if cur is None:
            header_lines.append(ln)
        else:
            sections[cur].append(ln)
    return title, header_lines, sections


def parse_table(block):
    rows = []
    for ln in block:
        ln = ln.strip()
        if not ln.startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        rows.append(cells)
    if not rows:
        return [], []
    head, body = rows[0], rows[1:]
    # a kv table has an empty first header cell
    if head and head[0] == "":
        return None, body
    return head, body


def find_section(sections, name):
    for k in sections:
        if k.lower().startswith(name.lower()):
            return sections[k]
    return []


def verdict_of(title):
    for v in ("NOT READY", "REVIEW NEEDED", "NO BLOCKERS FOUND"):
        if v in title:
            return v
    return "UNKNOWN"


def strip_md(s):
    s = s.strip()
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
    s = s.replace("`", "")
    return s


def inline_md(s):
    s = esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
    return s


def parse_findings(block):
    """Findings are ### N. SEV — Title blocks with body lines."""
    out = []
    cur = None
    for ln in block:
        m = re.match(r"^###\s+(\d+)\.\s+([A-Z]+)\s+[—-]\s+(.+)$", ln.strip())
        if m:
            cur = {"n": m.group(1), "sev": m.group(2), "title": m.group(3).strip(),
                   "sub": "", "codes": [], "bullets": [], "evidence": []}
            out.append(cur)
            continue
        if cur is None:
            continue
        s = ln.strip()
        if not s:
            continue
        if s.startswith("**Twilio code:**"):
            codes = re.findall(r"`?(\d{5}|no external code)`?", s)
            cur["codes"] = codes
        elif s.startswith("- "):
            cur["bullets"].append(s[2:])
        elif s.startswith("  - ") or s.startswith("  -"):
            pass
        elif cur["sub"] == "":
            cur["sub"] = strip_md(s)
    return out


def apply_reconciliation(findings, todo, meta):
    """Apply manual verification over the MCP output.

    meta["reconciled"] = {"overturn": [{"match": "<substring of finding title>",
                                        "why": "<verified evidence>",
                                        "codes": ["..."]}],
                          "manual_findings": [{"sev": "FAIL|WARN|INFO",
                                               "title": "...", "sub": "...",
                                               "codes": [...], "bullets": [...],
                                               "url": "..."}],
                          "fixes": ["..."],
                          "verdict": "NOT READY|REVIEW NEEDED|NO BLOCKERS FOUND" (optional)}
    Returns (findings, todo, overturned) with overturned findings removed and
    their fixes dropped (todo is replaced by meta fixes when provided).
    """
    rec = meta.get("reconciled") or {}
    overturn = rec.get("overturn") or []
    overturned = []
    not_assessed = []
    kept = []
    for f in findings:
        hit = next((o for o in overturn if o["match"].lower() in (f["title"] + " " + f["sub"]).lower()), None)
        if hit:
            if hit.get("not_assessed"):
                # evidence unavailable: the check becomes NOT ASSESSED, never a confirmed fail
                not_assessed.append({"finding": f, "why": hit.get("why", "")})
            else:
                overturned.append({"finding": f, "why": hit.get("why", ""), "codes": hit.get("codes", [])})
        else:
            kept.append(f)
    if rec.get("manual_findings"):
        for mf in rec["manual_findings"]:
            kept.append({"n": "", "sev": mf.get("sev", "WARN"), "title": mf.get("title", ""),
                         "sub": mf.get("sub", ""), "codes": mf.get("codes", []),
                         "bullets": mf.get("bullets", []), "evidence": [], "url": mf.get("url", "")})
    # rebuild fixes: manual fixes replace the MCP's, unless "keep_fixes" is set
    if rec.get("fixes") is not None:
        todo = list(rec["fixes"])
    elif overturned or not_assessed:
        gone = [o["finding"]["title"] for o in overturned] + [o["finding"]["title"] for o in not_assessed]
        todo = [t for t in todo if not any(g.split("—")[0].strip().lower()[:25] in t.lower() for g in gone)]
    return kept, todo, overturned, not_assessed


def render(md, meta):
    title, header, sections = split_report(md)
    verdict = verdict_of(title)
    vclass = {"NOT READY": "v-fail", "REVIEW NEEDED": "v-warn",
              "NO BLOCKERS FOUND": "v-pass"}.get(verdict, "v-warn")

    # header kv table
    _, kv = parse_table(header)
    meta_rows = [r for r in kv if len(r) >= 2]
    meta_map = {strip_md(r[0]): strip_md(r[1]) for r in meta_rows}

    cov_head, cov_rows = parse_table(find_section(sections, "Coverage"))
    checks_line = ""
    limits = []
    for ln in find_section(sections, "Coverage"):
        s = ln.strip()
        if s.startswith("**Checks:**"):
            checks_line = strip_md(s)
        elif s.startswith("- "):
            limits.append(s[2:])

    findings = parse_findings(find_section(sections, "Findings"))
    pass_rows = parse_table(find_section(sections, "Passed"))[1]
    unknown_lines = [strip_md(l[2:]) for l in find_section(sections, "Unknown") if l.strip().startswith("- ")]
    todo = []
    for ln in find_section(sections, "What to do"):
        m = re.match(r"^(\d+)\.\s+(.*)$", ln.strip())
        if m:
            todo.append(m.group(2))
    footer = ""
    for ln in md.splitlines():
        if ln.startswith("_") and ln.endswith("_"):
            footer = ln.strip("_ ")

    sev_class = {"FAIL": "f-fail", "WARN": "f-warn", "INFO": "f-info"}

    # manual verification overrides (reconciled evidence)
    findings, todo, overturned, not_assessed = apply_reconciliation(findings, todo, meta)
    if overturned or not_assessed:
        nf = sum(1 for f in findings if f["sev"] == "FAIL")
        nw = sum(1 for f in findings if f["sev"] == "WARN")
        if meta.get("reconciled", {}).get("verdict"):
            verdict = meta["reconciled"]["verdict"]
        elif nf:
            verdict = "NOT READY"
        elif nw:
            verdict = "REVIEW NEEDED"
        else:
            verdict = "NO BLOCKERS FOUND"
        vclass = {"NOT READY": "v-fail", "REVIEW NEEDED": "v-warn",
                  "NO BLOCKERS FOUND": "v-pass"}.get(verdict, "v-warn")
    codes_all = []
    for f in findings:
        for c in f["codes"]:
            if c != "no external code":
                codes_all.append(c)

    css = """
:root{--ctm-blue:#0B5FFF;--ink:#0F1B2D;--muted:#5A6B85;--line:#DCE3EE;--bg:#F4F6FA;--card:#FFFFFF;
--fail:#B42318;--fail-bg:#FEF3F2;--warn:#B54708;--warn-bg:#FFFAEB;--pass:#067647;--pass-bg:#ECFDF3;--info:#175CD3;--info-bg:#EFF8FF;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,Helvetica,Arial,sans-serif}
.page{max-width:1080px;margin:0 auto;padding:28px 24px 64px}
header.top{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap;margin-bottom:20px}
.brand{display:flex;align-items:center;gap:10px;font-weight:700;font-size:15px;letter-spacing:.2px}
.brand .dot{width:26px;height:26px;border-radius:7px;background:var(--ctm-blue);display:grid;place-items:center;color:#fff;font-size:13px}
.brand small{display:block;font-weight:400;color:var(--muted);font-size:12px}
.docmeta{color:var(--muted);font-size:12px;text-align:right}
.hero{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px 22px;display:flex;gap:18px;align-items:center;justify-content:space-between;flex-wrap:wrap;box-shadow:0 1px 2px rgba(16,24,40,.04)}
.verdict{display:inline-flex;align-items:center;gap:8px;font-weight:700;font-size:18px;letter-spacing:.3px}
.verdict .pill{width:10px;height:10px;border-radius:50%}
.v-fail{color:var(--fail)}.v-fail .pill{background:var(--fail)}
.v-warn{color:var(--warn)}.v-warn .pill{background:var(--warn)}
.v-pass{color:var(--pass)}.v-pass .pill{background:var(--pass)}
.counts{display:flex;gap:10px;flex-wrap:wrap}
.count{border:1px solid var(--line);border-radius:8px;padding:6px 12px;font-size:12px;color:var(--muted);background:#fff}
.count b{display:block;font-size:16px;color:var(--ink)}
.kv{width:100%;border-collapse:collapse;margin-top:14px;font-size:13px}
.kv td{padding:6px 0;border-top:1px solid var(--line);vertical-align:top}
.kv td:first-child{width:170px;color:var(--muted);font-weight:600}
section{margin-top:22px}
h2{font-size:13px;text-transform:uppercase;letter-spacing:.07em;color:var(--muted);margin:0 0 10px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;box-shadow:0 1px 2px rgba(16,24,40,.04)}
table.grid{width:100%;border-collapse:collapse;font-size:13px}
.grid th{text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);padding:8px 10px;border-bottom:1px solid var(--line);white-space:nowrap}
.grid td{padding:9px 10px;border-bottom:1px solid var(--line);vertical-align:top;word-break:break-word}
.grid tr:last-child td{border-bottom:none}
.chk{color:var(--pass);font-weight:600}
.finding{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--line);border-radius:10px;padding:14px 16px;margin-bottom:10px}
.finding.f-fail{border-left-color:var(--fail)}.finding.f-warn{border-left-color:var(--warn)}.finding.f-info{border-left-color:var(--info)}
.ftitle{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;font-weight:650;font-size:14px}
.sev{font-size:11px;font-weight:700;letter-spacing:.05em;padding:2px 7px;border-radius:999px}
.sev.s-fail{background:var(--fail-bg);color:var(--fail)}.sev.s-warn{background:var(--warn-bg);color:var(--warn)}.sev.s-info{background:#EFF8FF;color:#175CD3}
.sub{color:var(--muted);margin:4px 0 8px}
.code{display:inline-block;font:600 12px ui-monospace,SFMono-Regular,Menlo,monospace;background:#EEF2F8;color:#243B5A;border:1px solid var(--line);border-radius:5px;padding:1px 7px;margin:2px 4px 2px 0}
.limit{color:var(--muted);font-size:12.5px;margin:6px 0}
.limit b{color:var(--ink)}
.task{counter-reset:t;list-style:none;padding:0;margin:0}
.task li{counter-increment:t;padding:8px 0 8px 34px;position:relative;border-bottom:1px solid var(--line)}
.task li:last-child{border-bottom:none}
.task li:before{content:counter(t);position:absolute;left:0;top:8px;width:22px;height:22px;border-radius:50%;background:#EEF4FF;color:var(--ctm-blue);font-weight:700;font-size:12px;display:grid;place-items:center}
.note{font-size:12.5px;color:var(--muted);margin:6px 0}
.foot{margin-top:26px;padding-top:14px;border-top:1px solid var(--line);color:var(--muted);font-size:12px}
.ctx{background:#F8FAFD;border:1px dashed #C9D4E5;border-radius:10px;padding:12px 14px;font-size:13px;margin-top:14px}
.ctx b{display:block;font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin-bottom:4px}
"""

    out = []
    out.append("<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">")
    out.append("<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">")
    out.append(f"<title>SMS Opt-In Audit — {esc(meta_map.get('Brand',''))} — {esc(verdict)}</title>")
    out.append(f"<style>{css}</style></head><body><div class=\"page\">")

    # top bar
    out.append("<header class=\"top\"><div class=\"brand\"><span class=\"dot\">CTM</span>"
               "CTM Carrier Relations &amp; Regulatory<small>SMS Opt-In Audit · A2P 10DLC / Toll-Free readiness</small></div>")
    right = []
    if meta.get("ticket") and str(meta["ticket"]).strip() not in ("", "—", "-"):
        right.append(f"Ticket {esc(meta['ticket'])}")
    right.append("Audit date " + esc(meta_map.get("Audited", "")[:10] or datetime.utcnow().strftime("%Y-%m-%d")))
    out.append(f"<div class=\"docmeta\">{'<br>'.join(right)}</div></header>")

    # hero
    out.append("<div class=\"hero\"><div>")
    out.append(f"<div class=\"verdict {vclass}\"><span class=\"pill\"></span>{esc(verdict)}</div>")
    if overturned or not_assessed:
        out.append("<div class=\"note\" style=\"margin-top:2px\">Verdict after manual verification of the automated audit. Overturned automated findings are listed below.</div>")
    out.append(f"<div class=\"sub\" style=\"margin:6px 0 0\">SMS opt-in readiness for <strong>{esc(meta_map.get('Brand',''))}</strong> · {esc(meta_map.get('URL',''))}</div>")
    out.append("<table class=\"kv\">")
    for k in ("Brand", "Use case", "Audited", "Registry"):
        if k in meta_map:
            out.append(f"<tr><td>{esc(k)}</td><td>{esc(meta_map[k])}</td></tr>")
    if meta.get("email_brand"):
        out.append(f"<tr><td>Region</td><td>{esc(meta['email_brand'])}</td></tr>")
    out.append("</table></div>")
    # counts parsed from checks line
    m = re.search(r"(\d+)\s+passed\s+·\s+(\d+)\s+findings?\s+·\s+(\d+)\s+unknown\s+·\s+(\d+)\s+not applicable", checks_line)
    figs = findings
    n_fail = sum(1 for f in figs if f["sev"] == "FAIL")
    n_warn = sum(1 for f in figs if f["sev"] == "WARN")
    out.append("<div class=\"counts\">")
    out.append(f"<div class=\"count\"><b>{n_fail}</b>blockers</div>")
    out.append(f"<div class=\"count\"><b>{n_warn}</b>review items</div>")
    out.append(f"<div class=\"count\"><b>{len(unknown_lines)}</b>unknown</div>")
    if m:
        out.append(f"<div class=\"count\"><b>{m.group(1)}</b>passed</div>")
        out.append(f"<div class=\"count\"><b>{m.group(4)}</b>n/a</div>")
    out.append("</div></div>")

    # opt-in context note
    if meta.get("optin_context"):
        out.append(f"<div class=\"ctx\"><b>Campaign context</b>{esc(meta['optin_context'])}</div>")

    # coverage
    out.append("<section><h2>What was checked</h2><div class=\"card\"><table class=\"grid\"><thead><tr>")
    for c in (cov_head or []):
        out.append(f"<th>{esc(c)}</th>")
    out.append("</tr></thead><tbody>")
    for r in cov_rows:
        out.append("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in r) + "</tr>")
    out.append("</tbody></table>")
    if limits:
        # compress the noisy closed-shadow-root element lists into a readable line
        grouped = []
        for l in limits:
            s = l.strip()
            if "Possible closed shadow roots" in s:
                s = "Possible closed shadow roots detected — content inside them cannot be inspected; a consent control there would not be seen."
            if s not in grouped:
                grouped.append(s)
        out.append("<div style=\"margin-top:12px\">")
        for l in grouped:
            out.append(f"<div class=\"limit\">• {inline_md(l)}</div>")
        out.append("</div>")
    out.append("</div></section>")

    # findings
    out.append("<section><h2>Findings</h2>")
    if not findings:
        out.append("<div class=\"card note\">No blocking findings. See unknown items below.</div>")
    for f in findings:
        sc = sev_class.get(f["sev"], "f-info")
        out.append(f"<div class=\"finding {sc}\">")
        out.append(f"<div class=\"ftitle\"><span class=\"sev s-{f['sev'].lower()}\">{esc(f['sev'])}</span>{inline_md(f['title'])}</div>")
        if f["sub"]:
            out.append(f"<div class=\"sub\">{inline_md(f['sub'])}</div>")
        real_codes = [c for c in f["codes"] if c != "no external code"]
        if real_codes:
            out.append("".join(f"<span class=\"code\">{esc(c)}</span>" for c in real_codes))
        elif f["codes"]:
            out.append("<span class=\"note\">No external Twilio code — local rule.</span>")
        for b in f["bullets"]:
            out.append(f"<div class=\"note\">• {inline_md(strip_md(b))}</div>")
        out.append("</div>")
    out.append("</section>")

    # passed
    if pass_rows:
        out.append("<section><h2>Passed checks</h2><div class=\"card\"><table class=\"grid\"><thead><tr><th>Check</th><th>Result</th></tr></thead><tbody>")
        for r in pass_rows:
            if len(r) >= 2:
                out.append(f"<tr><td>{inline_md(r[0])}</td><td class=\"chk\">✓ {esc(strip_md(r[1]).replace('✅','').strip())}</td></tr>")
        out.append("</tbody></table></div></section>")

    # unknown
    out.append("<section><h2>Unknown — needs your input</h2><div class=\"card\">")
    out.append("<div class=\"note\" style=\"margin-top:0\">These are <strong>not</strong> passes. Nothing was concluded.</div>")
    for u in unknown_lines:
        out.append(f"<div class=\"note\">• {inline_md(u)}</div>")
    out.append("</div></section>")

    # todo
    if todo:
        out.append("<section><h2>Fix first</h2><div class=\"card\"><ol class=\"task\">")
        for t in todo:
            out.append(f"<li>{inline_md(t)}</li>")
        out.append("</ol></div></section>")

    # not assessed — evidence unavailable (crawler could not see it), never a confirmed fail
    if not_assessed:
        out.append("<section><h2>Not assessed — evidence unavailable</h2><div class=\"card\">")
        out.append("<div class=\"note\" style=\"margin-top:0\">The crawl could not see these items and the evidence to confirm or clear them was not available. They are <strong>not</strong> passes and <strong>not</strong> confirmed failures. Their fixes have been removed.</div>")
        for o in not_assessed:
            f = o["finding"]
            out.append(f"<div class=\"finding f-info\" style=\"margin-top:8px\">")
            out.append(f"<div class=\"ftitle\"><span class=\"sev s-info\">NOT ASSESSED</span>{inline_md(f['title'])}</div>")
            if o["why"]:
                out.append(f"<div class=\"sub\">{inline_md(o['why'])}</div>")
            out.append("</div>")
        out.append("</div></section>")

    # overturned MCP findings — shown so the reader sees what changed after verification
    if overturned:
        out.append("<section><h2>Corrected after manual verification</h2><div class=\"card\">")
        out.append("<div class=\"note\" style=\"margin-top:0\">These automated findings were checked by hand and are <strong>not</strong> confirmed. Their fixes have been removed.</div>")
        for o in overturned:
            f = o["finding"]
            out.append(f"<div class=\"finding {sev_class.get(f['sev'],'f-info')}\" style=\"margin-top:8px\">")
            out.append(f"<div class=\"ftitle\"><span class=\"sev s-{f['sev'].lower()}\">{esc(f['sev'])} · not confirmed</span>{inline_md(f['title'])}</div>")
            if o["why"]:
                out.append(f"<div class=\"sub\">{inline_md(o['why'])}</div>")
            out.append("</div>")
        out.append("</div></section>")

    # notes
    if meta.get("notes"):
        out.append("<section><h2>Verification notes</h2><div class=\"card\">")
        for n in meta["notes"]:
            out.append(f"<div class=\"note\">• {inline_md(n)}</div>")
        out.append("</div></section>")

    out.append("<div class=\"foot\">")
    out.append("<p>Findings are grouped by root cause: several Twilio codes can describe one gap, and fixing that gap clears all of them. Unknown items are never counted as passes. This audit describes observable configuration only — it is not a legal or compliance determination and does not guarantee carrier approval.</p>")
    if meta.get("prepared_by"):
        out.append(f"<p>Prepared by {esc(meta['prepared_by'])} · CTM Carrier Relations &amp; Regulatory.</p>")
    out.append("</div>")

    out.append("</div></body></html>")
    return "\n".join(out)


def main():
    args = sys.argv[1:]
    if len(args) < 2:
        sys.exit(__doc__)
    md_path, out_path = args[0], args[1]
    meta = {}
    if "--meta" in args:
        meta_path = args[args.index("--meta") + 1]
        meta = json.load(open(meta_path))
    md = open(md_path, encoding="utf-8").read()
    html = render(md, meta)
    open(out_path, "w", encoding="utf-8").write(html)
    print(f"wrote {out_path} ({len(html)} bytes)")


if __name__ == "__main__":
    main()
