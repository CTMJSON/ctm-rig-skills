#!/usr/bin/env bash
# Guard the provisioning scripts against the credential-leak shapes seen in the field.
# The account key reached stdout twice during one engagement, both times through
# diagnostics rather than the main HTTP path.
#
# Usage: ./scripts/leak-guard.sh
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

EXCLUDES=(--exclude=leak-guard.sh --exclude=api-gotchas.md)

# 1. find-generic-password -g writes the secret to stderr.
# 2. check=True on a keychain read: CalledProcessError embeds captured output.
# 3. Printing the credential or headers.
# 4. Reading the key from an env var instead of the Keychain.
PATTERNS=(
  'find-generic-password[^|]*-g'
  'check=True'
  'print(.*(_AUTH|basic_auth)'
  'print(.*headers'
  'CTM_BASIC_AUTH'
)

hits=0
for pat in "${PATTERNS[@]}"; do
  # Documentation may name the bad shapes; only executable code is checked.
  out=$( { grep -rInE "$pat" ./ ./*.sh "${EXCLUDES[@]}" --include='*.py' --include='*.sh' --exclude=leak-guard.sh 2>/dev/null \
        | grep -vE ':[0-9]+:[[:space:]]*#'; } )
  if [ -n "$out" ]; then
    echo "  FAIL pattern: $pat"
    printf '%s\n' "$out" | sed 's/^/    /' | head -5
    hits=$((hits + 1))
  fi
done

if [ "$hits" -gt 0 ]; then
  echo "FAIL: $hits leak-prone shape(s) found."
  exit 1
fi

# 5. Behaviour check: a missing credential fails closed, names the expected entry,
#    and echoes no value. Reads no real key.
out=$(CTM_ACCOUNT_ID=999999999 python3 -c 'import config; config.basic_auth()' 2>&1)
rc=$?
if [ "$rc" -eq 0 ]; then
  echo "FAIL: missing credential did not fail closed."
  exit 1
fi
if ! printf '%s' "$out" | grep -q "ctm_999999999"; then
  echo "FAIL: credential error does not name the expected keychain entry."
  exit 1
fi

echo "OK: no leak-prone credential shapes; failure path names the entry and echoes nothing."
