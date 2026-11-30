#!/usr/bin/env bash
# Install CTM Rig skills into the local skill directory.
#
#   ./scripts/install.sh                  # install every skill
#   ./scripts/install.sh ctm-lambda       # install a subset
#   DEST=/path/to/skills ./scripts/install.sh
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$REPO_ROOT/skills"
DEST="${DEST:-$HOME/Library/Application Support/CTMChat/skills}"

if [ ! -d "$SRC" ]; then
  echo "error: no skills/ directory at $SRC" >&2
  exit 1
fi

mkdir -p "$DEST"

if [ "$#" -gt 0 ]; then
  targets=("$@")
else
  targets=()
  for d in "$SRC"/*/; do targets+=("$(basename "$d")"); done
fi

echo "Installing into: $DEST"
rc=0
for name in "${targets[@]}"; do
  if [ ! -f "$SRC/$name/SKILL.md" ]; then
    echo "  SKIP  $name (no SKILL.md — not a skill)" >&2
    rc=1
    continue
  fi
  if [ -d "$DEST/$name" ]; then
    echo "  UPDATE $name"
  else
    echo "  ADD    $name"
  fi
  rsync -a --delete \
    --exclude '.git/' --exclude 'node_modules/' --exclude '__pycache__/' \
    --exclude 'runs/' --exclude 'out/' --exclude '*.log' \
    --exclude 'config.env' --exclude '.env' --exclude 'config.local.*' \
    --exclude 'tokens.json' --exclude 'device.json' \
    "$SRC/$name/" "$DEST/$name/"
done

echo
echo "Done. Reload skills in the app, or restart it."
exit "$rc"
