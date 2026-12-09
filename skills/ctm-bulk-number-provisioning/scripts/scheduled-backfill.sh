#!/bin/bash
# One scheduled pass. launchd (or cron) invokes this; it never loops.
#
# Responsibilities the scheduler should not own:
#   - lock so overlapping fires skip instead of double-buying
#   - stop once every row is filled (no inventory spend on a finished job)
#   - stop at a hard deadline so a forgotten job cannot run forever
#   - one log line per pass so a silent scheduler is visible
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

LOCK=".backfill.lock"
DEADLINE="${CTM_DEADLINE:-}"       # 'YYYY-MM-DD HH:MM' local, empty = no cutoff
CODES="${CTM_CODES:-}"             # comma separated; empty = every blank row
LOG="logs/backfill-$(date +%Y%m%d).log"
mkdir -p logs

# A pass buys numbers; two concurrent passes can buy two of the same row.
if [ -f "$LOCK" ] && [ -z "$(find "$LOCK" -mmin +110)" ]; then
  echo "$(date -u +%FT%TZ) skipped: previous pass still active" >> "$LOG"
  exit 0
fi
trap 'rm -f "$LOCK"' EXIT
touch "$LOCK"

if [ -n "$DEADLINE" ] && [ "$(date +%s)" -gt "$(date -j -f '%Y-%m-%d %H:%M' "$DEADLINE" +%s)" ]; then
  echo "$(date -u +%FT%TZ) deadline $DEADLINE passed; not buying" >> "$LOG"
  exit 0
fi

ARGS=(--codes "$CODES")
[ -z "$CODES" ] && ARGS=()

{
  echo "=== $(date -u +%FT%TZ) pass start ==="
  /usr/bin/python3 backfill.py "${ARGS[@]}"
  echo "=== $(date -u +%FT%TZ) pass end exit=$? ==="
} >> "$LOG" 2>&1

# Keep a month of audit trail.
find logs -name 'backfill-*.log' -mtime +30 -delete 2>/dev/null
