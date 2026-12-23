#!/usr/bin/env bash
# Refuse to publish secrets or user data. Run before every push (see
# scripts/install-hooks.sh) and in CI. Exits non-zero when something is wrong.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

fail=0
report() {
  echo "SECRET CHECK: $*" >&2
  fail=1
}

# 1. Runtime data and databases must never be tracked. These hold the user's
#    library, download-client passwords and Prowlarr API keys.
for dir in config music downloads; do
  if git ls-files | grep -qE "^$dir/"; then
    report "tracked files under $dir/ (user data):"
    git ls-files | grep -E "^$dir/" | sed 's/^/    /' >&2
  fi
done

for pattern in '\.db$' '\.db-' '\.sqlite' '\.env$' '\.key$' '\.pem$' '\.torrent$'; do
  if git ls-files | grep -qE "$pattern"; then
    report "tracked file matches $pattern:"
    git ls-files | grep -E "$pattern" | sed 's/^/    /' >&2
  fi
done

# 2. No private keys or well-known token formats in tracked files.
if git grep -nI -E '-----BEGIN (RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----' -- . >/dev/null 2>&1; then
  report "private key found in tracked files"
fi
if git grep -nI -E '(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,})' -- . >/dev/null 2>&1; then
  report "known token format found in tracked files"
fi

# 3. .env.example is a template: every line must stay commented out.
if git ls-files | grep -q '^\.env\.example$' && git show :.env.example | grep -vE '^\s*#|^\s*$' | grep -qE '=.+'; then
  report ".env.example has a real value; keep it commented out"
fi

if [ "$fail" -ne 0 ]; then
  echo "SECRET CHECK: failed. Remove the files above and commit again." >&2
  exit 1
fi
echo "SECRET CHECK: clean"