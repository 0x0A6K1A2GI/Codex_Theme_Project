#!/usr/bin/env bash
# Build a user-local, warm-paper theme-patched copy of ChatGPT Desktop and
# point the `chatgpt` launcher (and user desktop entry, if present) at it.
#
# Never modifies /usr/lib/chatgpt (uses Btrfs reflink CoW when available).
#
# Usage: ./install.sh
# Optional env overrides:
#   CHATGPT_SRC_APP=/usr/lib/chatgpt
#   CHATGPT_TARGET_ROOT=$HOME/.local/opt/chatgpt-warm-paper
#   CHATGPT_LAUNCHER=$HOME/.local/bin/chatgpt
#   CHATGPT_DESKTOP_FILE=$HOME/.local/share/applications/chatgpt.desktop
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SRC_APP="${CHATGPT_SRC_APP:-/usr/lib/chatgpt}"
TARGET_ROOT="${CHATGPT_TARGET_ROOT:-$HOME/.local/opt/chatgpt-warm-paper}"
TARGET_APP="$TARGET_ROOT/chatgpt"
STAMP_FILE="$TARGET_ROOT/.source-asar.sha256"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/chatgpt-warm-paper"
CSS_SRC="$SCRIPT_DIR/themes/warm-paper.css"
JS_SRC="$SCRIPT_DIR/themes/warm-paper.js"
PATCH_SCRIPT="$SCRIPT_DIR/scripts/patch_app.py"
CSS_DEST="$CONFIG_DIR/warm-paper.css"
JS_DEST="$CONFIG_DIR/warm-paper.js"
LAUNCHER="${CHATGPT_LAUNCHER:-$HOME/.local/bin/chatgpt}"
DESKTOP_FILE="${CHATGPT_DESKTOP_FILE:-$HOME/.local/share/applications/chatgpt.desktop}"
DESKTOP_BACKUP="$DESKTOP_FILE.pre-warm-paper.bak"

if [[ ! -x "$SRC_APP/ChatGPT" || ! -f "$SRC_APP/resources/app.asar" ]]; then
  echo "error: ChatGPT Desktop not found at $SRC_APP" >&2
  exit 1
fi
for required in "$CSS_SRC" "$JS_SRC" "$PATCH_SCRIPT"; do
  if [[ ! -f "$required" ]]; then
    echo "error: missing required file: $required" >&2
    exit 1
  fi
done

mkdir -p "$TARGET_ROOT" "$CONFIG_DIR" "$(dirname -- "$LAUNCHER")"
SRC_STAMP="$(sha256sum "$SRC_APP/resources/app.asar" | awk '{print $1}')"
PATCH_STAMP="$(sha256sum "$PATCH_SCRIPT" | awk '{print $1}')"
STAMP_VALUE="$SRC_STAMP:$PATCH_STAMP"
CURRENT_STAMP="$(cat "$STAMP_FILE" 2>/dev/null || true)"

if [[ -x "$TARGET_APP/ChatGPT" && -f "$TARGET_APP/resources/app.asar" && -f "$STAMP_FILE" ]] && [[ "$CURRENT_STAMP" == "$SRC_STAMP:"* ]]; then
  if [[ "$CURRENT_STAMP" == "$STAMP_VALUE" ]]; then
    echo "Patched ChatGPT Desktop copy is up to date: $TARGET_APP"
  else
    echo "Updating app.asar hook in $TARGET_APP ..."
    PATCHED_TMP="$TARGET_APP/resources/app.asar.theme-tmp"
    python3 "$PATCH_SCRIPT" "$SRC_APP/resources/app.asar" "$PATCHED_TMP"
    mv -f "$PATCHED_TMP" "$TARGET_APP/resources/app.asar"
    printf '%s\n' "$STAMP_VALUE" > "$STAMP_FILE"
  fi
else
  echo "Syncing ChatGPT Desktop into $TARGET_APP (reflink CoW when supported) ..."
  rm -rf -- "$TARGET_APP"
  cp -a --reflink=auto --no-preserve=ownership "$SRC_APP" "$TARGET_APP"
  python3 "$PATCH_SCRIPT" "$SRC_APP/resources/app.asar" "$TARGET_APP/resources/app.asar"
  printf '%s\n' "$STAMP_VALUE" > "$STAMP_FILE"
fi

# Keep the live CSS / companion JS synced with the repository source.
install -m 644 "$CSS_SRC" "$CSS_DEST"
install -m 644 "$JS_SRC" "$JS_DEST"
echo "Installed CSS: $CSS_DEST"
echo "Installed JS:  $JS_DEST"

TARGET_BIN="$TARGET_APP/codex-launcher"
if [[ ! -x "$TARGET_BIN" ]]; then
  TARGET_BIN="$TARGET_APP/ChatGPT"
fi

if [[ -e "$LAUNCHER" && "$(cat "$LAUNCHER" 2>/dev/null || true)" != *"$TARGET_APP/"* ]]; then
  if [[ ! -e "$LAUNCHER.pre-warm-paper.bak" ]]; then
    cp -p "$LAUNCHER" "$LAUNCHER.pre-warm-paper.bak"
  fi
fi

cat > "$LAUNCHER.tmp" <<EOF
#!/usr/bin/env bash
# Launcher for the warm-paper theme-patched ChatGPT Desktop copy.
# Honors \$XDG_CONFIG_HOME/chatgpt-flags.conf via codex-launcher.
# Bypass theme temporarily with: CHATGPT_NO_THEME=1 chatgpt
set -euo pipefail
exec "$TARGET_BIN" "\$@"
EOF
chmod 755 "$LAUNCHER.tmp"
mv -f "$LAUNCHER.tmp" "$LAUNCHER"
echo "Launcher:      $LAUNCHER -> $TARGET_BIN"

# Ensure desktop entry points directly at our launcher (desktop envs may not
# put ~/.local/bin before /usr/bin in PATH). Preserve all existing env/flags.
if [[ -f "$DESKTOP_FILE" ]]; then
  if grep -Eq '^Exec=.*([[:space:]]|=)chatgpt([[:space:]]|$)' "$DESKTOP_FILE" && ! grep -Fq "$LAUNCHER" "$DESKTOP_FILE"; then
    if [[ ! -e "$DESKTOP_BACKUP" ]]; then
      cp -p "$DESKTOP_FILE" "$DESKTOP_BACKUP"
    fi
    python3 - "$DESKTOP_FILE" "$LAUNCHER" <<'PY'
import pathlib, re, sys
p = pathlib.Path(sys.argv[1])
launcher = sys.argv[2]
lines = p.read_text(encoding="utf-8").splitlines(True)
out = []
for line in lines:
    if line.startswith("Exec="):
        line = re.sub(r'(?<=[\s=])chatgpt(?=[\s]|$)', lambda _: launcher, line, count=1)
    out.append(line)
p.write_text("".join(out), encoding="utf-8")
PY
    echo "Desktop entry: $DESKTOP_FILE (Exec -> $LAUNCHER; backup: $DESKTOP_BACKUP)"
  else
    echo "Desktop entry: $DESKTOP_FILE (already updated or custom)"
  fi
fi

echo "Done. Quit ChatGPT completely and reopen it from the launcher/desktop icon."
