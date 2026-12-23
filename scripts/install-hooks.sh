#!/usr/bin/env bash
# Install the pre-push hook that refuses to publish secrets or user data.
set -euo pipefail

root="$(git rev-parse --show-toplevel)"
hook="$root/.git/hooks/pre-push"

cat > "$hook" <<'HOOK'
#!/usr/bin/env bash
# Refuse to push if a secret or user data is about to be published.
set -euo pipefail
root="$(git rev-parse --show-toplevel)"
"$root/scripts/check-secrets.sh"
HOOK

chmod +x "$hook"
echo "Installed $hook"