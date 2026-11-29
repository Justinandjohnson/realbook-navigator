#!/bin/bash
# Install the post-commit hook that publishes jazz-coach on every commit that
# touches it. Idempotent: safe to run again.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
HOOK="$ROOT/.git/hooks/post-commit"

cat > "$HOOK" <<'SH'
#!/bin/sh
# Publish jazz-coach to the release marketplace when a commit touches it.
root="$(git rev-parse --show-toplevel 2>/dev/null)" || exit 0
[ -x "$root/jazz-coach/sync-to-marketplace.sh" ] || exit 0
if git -C "$root" diff-tree --no-commit-id --name-only -r HEAD | grep -q '^jazz-coach/plugin/'; then
  nohup "$root/jazz-coach/sync-to-marketplace.sh" >>"${TMPDIR:-/tmp}/jjplugins-sync.log" 2>&1 &
fi
SH

chmod +x "$HOOK"
chmod +x "$ROOT/jazz-coach/sync-to-marketplace.sh"
echo "installed $HOOK"
