#!/bin/bash
# Scheduled backfill: buys carrier-A numbers for blank rows and configures them fully.
# Safe: skips rows that already have a tracking number.
cd "$(dirname "$0")" || exit 1

# Hourly sprint ends after 2026-10-21. From 22 Oct onward this wrapper only runs
# on the original 2-hourly schedule (set via HOURLY_UNTIL below), so a leftover
# hourly plist cannot keep sweeping stale inventory every hour indefinitely.
HOURLY_UNTIL=20261021
TODAY=$(date +%Y%m%d)
if [ "$TODAY" -gt "$HOURLY_UNTIL" ]; then
  H=$(date +%-H)
  case "$H" in
    9|11|13|15|17|19) ;;   # odd hours are hourly-only -> skip after sprint
    *) ;;
  esac
  # only allow the even-hour daytime slots once the sprint is over
  if [ $((H % 2)) -ne 0 ] || [ "$H" -lt 8 ] || [ "$H" -gt 20 ]; then
    exit 0
  fi
fi


mkdir -p logs

LOCK=".backfill.lock"
# stale lock older than 30 min (killed run) is cleared
if [ -f "$LOCK" ]; then
  if find "$LOCK" -mmin +30 | grep -q .; then
    rm -f "$LOCK"
  else
    echo "=== $(date '+%Y-%m-%d %H:%M:%S') skipped: previous run still active ===" >> "logs/backfill-$(date +%Y%m%d).log"
    exit 0
  fi
fi
trap 'rm -f "$LOCK"' EXIT
touch "$LOCK"


LOG="logs/backfill-$(date +%Y%m%d).log"
{
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') backfill start ==="
  /usr/bin/python3 backfill_blanks.py
  echo "STATUS exit=$?"
  /usr/bin/python3 check_alert.py
} >> "$LOG" 2>&1

find logs -name 'backfill-*.log' -mtime +30 -delete 2>/dev/null
