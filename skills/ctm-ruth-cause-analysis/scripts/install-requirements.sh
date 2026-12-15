#!/usr/bin/env bash
# Install the sms-optin-audit MCP server that ctm-ruth-cause-analysis depends on.
#
#   ./install-requirements.sh              clone/update the MCP + deps + register with Claude Code / Codex
#   ./install-requirements.sh --no-register  skip agent registration
#
# The MCP lives at ~/src/sms-optin-audit-mcp (override with SMS_AUDIT_MCP_DIR).
# Safe to re-run. Requires Node 20+ and Python 3.9+.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DIR="${SMS_AUDIT_MCP_DIR:-$HOME/src/sms-optin-audit-mcp}"
REPO="https://github.com/CTMJSON/sms-optin-audit-mcp.git"
REG="${1:-}"

say()  { printf '%s\n' "$*"; }
die()  { printf '✘ %s\n' "$*" >&2; exit 1; }

command -v node >/dev/null || die "node not found — install Node 20+ (brew install node)."
command -v python3 >/dev/null || die "python3 not found — install Xcode command line tools."
NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
[ "$NODE_MAJOR" -ge 20 ] || die "Node 20+ required (found $(node -v))."

if [ -d "$DIR/.git" ]; then
  say "Updating $DIR"
  git -C "$DIR" pull --ff-only
else
  mkdir -p "$(dirname "$DIR")"
  say "Cloning $REPO -> $DIR"
  git clone "$REPO" "$DIR"
fi

say "Installing dependencies (node_modules + Chromium, one-time ~150MB)…"
if [ "$REG" = "--no-register" ]; then
  "$DIR/install.sh"
else
  "$DIR/install.sh" --register
fi

say ""
say "Done."
say "  MCP dir              : $DIR"
say "  MCP entrypoint       : $DIR/src/index.js"
say "  Playwright for the   : $DIR/node_modules/playwright  (pass with --pw to inspect_page.mjs)"
say "  Inspection helper    : $HERE/inspect_page.mjs"
say "  HTML renderer        : $HERE/report_to_html.py"
say ""
say "Reload / restart your MCP client so it picks up the 'sms-optin-audit' server."
say "If your client did not auto-register, add this to its MCP config:"
say ""
say "  {\"mcpServers\":{\"sms-optin-audit\":{\"command\":\"node\",\"args\":[\"$DIR/src/index.js\"]}}}"
