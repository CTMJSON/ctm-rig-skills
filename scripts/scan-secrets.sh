#!/usr/bin/env bash
# Fail if anything credential-shaped is present in the repo.
# Usage: ./scripts/scan-secrets.sh [--fix-hint]
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

findings=0
report() { printf '  %-48s %s\n' "$1" "$2"; findings=$((findings + 1)); }

echo "Scanning $REPO_ROOT"

# 1. Secret-bearing files that must never be committed.
echo
echo "== forbidden files =="
while IFS= read -r f; do
  report "$f" "secret-bearing file"
done < <(find . -type f \
  \( -name '.env' -o -name '*.env' -o -name 'config.env' \
     -o -name 'tokens.json' -o -name 'device.json' \
     -o -name 'env.txt' -o -name '*credentials*' -o -name 'config.local.*' \) \
  -not -path './.git/*' -not -name 'config.env.example' 2>/dev/null)

# 2. Live files in node_modules / run output that slipped in.
echo
echo "== build artefacts =="
for d in node_modules runs out; do
  if find . -type d -name "$d" -not -path './.git/*' | grep -q .; then
    report "$d" "should not be committed (gitignored)"
  fi
done

# 3. Credential-shaped strings in tracked text files.
echo
echo "== credential patterns =="
PATTERNS='sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{30,}|xox[baprs]-[A-Za-z0-9-]{10,}|-w[[:space:]]+["'"'"']?[A-Za-z0-9+/=]{30,}'
while IFS=: read -r file line _; do
  [ -z "$file" ] && continue
  report "$file:$line" "credential-shaped string"
done < <(grep -rInE "$PATTERNS" . \
  --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=runs \
  --exclude=scan-secrets.sh --exclude=SECRETS-POLICY.md --exclude=KEYCHAIN-GUIDE.md \
  2>/dev/null)

# 4. Committed Basic-auth blobs: long base64 assigned to an auth-looking name.
echo
echo "== basic-auth blobs =="
while IFS=: read -r file line _; do
  [ -z "$file" ] && continue
  report "$file:$line" "possible base64 basic-auth blob"
done < <(grep -rInE '(basic_auth|basic-auth|CTM_BASIC_AUTH|authorization)[^A-Za-z0-9]{1,4}[A-Za-z0-9+/]{40,}={0,2}' . \
  --exclude-dir=.git --exclude-dir=node_modules \
  --exclude=scan-secrets.sh --exclude=SECRETS-POLICY.md --exclude=KEYCHAIN-GUIDE.md \
  -i 2>/dev/null)

echo
if [ "$findings" -gt 0 ]; then
  echo "FAIL: $findings finding(s)."
  if [ "${1:-}" = "--fix-hint" ]; then
    cat <<'EOF'

Remediation:
  - Move the credential into the macOS Keychain (see docs/SECRETS-POLICY.md §2).
  - Rotate it in the CTM app — assume it is compromised once it is in a repo.
  - Remove it from git history, not just the working tree (git filter-repo).
  - Confirm .gitignore covers the file's name pattern.
EOF
  fi
  exit 1
fi

echo "OK: no credential-shaped content found."
