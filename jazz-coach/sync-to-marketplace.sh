#!/bin/bash
# Publish the working copy of jazz-coach to the release marketplace.
#
#   jazz-coach/            the working copy (personal skills, dev notes)
#   ~/Documents/plugin-releases/jjohnson-plugins
#                          the public release clone (plugins/jazz-coach)
#
# Only the releasable subset is copied: skills/jazz-teacher and teacher-docs stay
# private. Each run bumps the patch version, rebuilds the desktop bundle, commits,
# tags jazz-coach--vX.Y.Z, pushes, and refreshes the local Claude/Codex installs.
#
# Runs from the post-commit hook (see install-hooks.sh) or by hand:
#   jazz-coach/sync-to-marketplace.sh
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
REL="${JJPLUGINS_DIR:-$HOME/Documents/plugin-releases/jjohnson-plugins}"
REMOTE="https://github.com/Justinandjohnson/jjohnson-plugins.git"
PLUGIN="jazz-coach"
PY=/opt/homebrew/bin/python3
[ -x "$PY" ] || PY=python3

log() { printf '%s\n' "$*"; }

if [ ! -d "$REL/.git" ]; then
  log "cloning the release repo into $REL"
  mkdir -p "$(dirname "$REL")"
  git clone -q "$REMOTE" "$REL"
fi
git -C "$REL" pull -q --ff-only || log "warning: could not fast-forward the release repo; continuing"

# ---- remember the version already published, so the patch moves forward every
# ---- release instead of being tied to whatever the working copy says
PREV_VERSION=""
if [ -f "$REL/plugins/$PLUGIN/.claude-plugin/plugin.json" ]; then
  PREV_VERSION="$("$PY" -c 'import json,sys;print(json.load(open(sys.argv[1]))["version"])' "$REL/plugins/$PLUGIN/.claude-plugin/plugin.json")"
fi

# ---- the releasable subset (never the personal lesson skill or its docs)
rm -rf "$REL/plugins/$PLUGIN"
mkdir -p "$REL/plugins/$PLUGIN"
rsync -a \
  --exclude '__pycache__' --exclude '*.pyc' --exclude '.DS_Store' \
  --exclude 'skills/jazz-teacher' \
  "$SRC/plugin/" "$REL/plugins/$PLUGIN/"

# ---- manifests: point both marketplaces at the release layout
"$PY" - "$REL" "$PLUGIN" <<'PY'
import json, pathlib, sys
rel, name = pathlib.Path(sys.argv[1]), sys.argv[2]

claude = rel / ".claude-plugin" / "marketplace.json"
d = json.loads(claude.read_text())
d["name"] = "jjohnson-plugins"
d["description"] = "Justin Johnson's plugin releases - one folder per plugin, installable from Claude Code, the Claude desktop app and Codex."
for p in d.get("plugins", []):
    if p.get("name") == name:
        p["source"] = f"./plugins/{name}"
claude.write_text(json.dumps(d, indent=2) + "\n")

codex = rel / ".agents" / "plugins" / "marketplace.json"
c = json.loads(codex.read_text())
c["name"] = "jjohnson-plugins"
for p in c.get("plugins", []):
    if p.get("name") == name:
        p["source"]["path"] = f"./plugins/{name}"
codex.write_text(json.dumps(c, indent=2) + "\n")
PY

# ---- bump the patch version in the release copy only
"$PY" - "$REL" "$PLUGIN" "$PREV_VERSION" <<'PY'
import json, pathlib, re, sys
rel, name, base = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]
pdir = rel / "plugins" / name

def next_version(path, base):
    d = json.loads(path.read_text())
    if base:
        major, minor, patch = (int(x) for x in base.split("."))
        d["version"] = f"{major}.{minor}.{patch + 1}"
    else:
        major, minor, patch = (int(x) for x in d["version"].split("."))
        d["version"] = f"{major}.{minor}.{patch + 1}"
    path.write_text(json.dumps(d, indent=2) + "\n")
    return d["version"]

v1 = next_version(pdir / ".claude-plugin" / "plugin.json", base)
v2 = next_version(pdir / ".codex-plugin" / "plugin.json", base)
assert v1 == v2, (v1, v2)
mcp = pdir / "mcp" / "realbook_mcp.py"
mcp.write_text(re.sub(r'^VERSION = "[^"]+"', f'VERSION = "{v1}"', mcp.read_text(), count=1, flags=re.M))
print(v1)
PY
VERSION="$("$PY" -c 'import json,sys;print(json.load(open(sys.argv[1]))["version"])' "$REL/plugins/$PLUGIN/.claude-plugin/plugin.json")"

# ---- rebuild the desktop bundle from the releasable subset
rm -f "$REL/dist/$PLUGIN.plugin"
( cd "$REL/plugins/$PLUGIN" && zip -qr "../../dist/$PLUGIN.plugin" . -x "*.DS_Store" -x "*__pycache__*" )

# ---- never publish the private lesson material
if grep -rqI "1SmN3N73\|teacher-docs\|Student profile" "$REL/plugins" "$REL/README.md" 2>/dev/null; then
  log "REFUSED: private lesson material found in the release tree"
  exit 1
fi

# ---- commit, tag, push
cd "$REL"
git add -A
if git diff --cached --quiet; then
  log "nothing changed in the release copy"
else
  git -c user.name="Justin Johnson" -c user.email="jjohnson@pinger.com" \
      commit -q -m "$PLUGIN $VERSION: sync from the working copy"
  git tag -f -a "$PLUGIN--v$VERSION" -m "$PLUGIN $VERSION"
  git push -q origin HEAD:master
  git push -q origin "$PLUGIN--v$VERSION" || git push -q --force-with-lease origin "$PLUGIN--v$VERSION"
  log "published $PLUGIN $VERSION (github.com/Justinandjohnson/jjohnson-plugins)"
fi

# ---- refresh the local installs so the machine runs what was just published
if command -v claude >/dev/null 2>&1; then
  claude plugin update "$PLUGIN" >/dev/null 2>&1 || log "note: claude plugin update did not run (restart may be needed)"
fi
CODEX_BIN="$(command -v codex || true)"
if [ -n "$CODEX_BIN" ]; then
  "$CODEX_BIN" plugin marketplace upgrade jjohnson-plugins >/dev/null 2>&1 || true
  "$CODEX_BIN" plugin remove "$PLUGIN@jjohnson-plugins" >/dev/null 2>&1 || true
  "$CODEX_BIN" plugin add "$PLUGIN@jjohnson-plugins" >/dev/null 2>&1 || log "note: codex plugin refresh did not run"
fi

log "done: $PLUGIN $VERSION"
