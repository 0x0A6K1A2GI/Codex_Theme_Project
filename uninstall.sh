#!/usr/bin/env bash
# Remove the warm-paper theme-patched ChatGPT Desktop copy, config, launcher,
# and restore the user desktop entry backup if one was created.
#
# Usage: ./uninstall.sh [--yes] [--force]
# Optional env overrides (mirror install.sh):
#   CHATGPT_TARGET_ROOT=$HOME/.local/opt/chatgpt-warm-paper
#   CHATGPT_LAUNCHER=$HOME/.local/bin/chatgpt
#   CHATGPT_DESKTOP_FILE=$HOME/.local/share/applications/chatgpt.desktop
set -euo pipefail

TARGET_ROOT="${CHATGPT_TARGET_ROOT:-$HOME/.local/opt/chatgpt-warm-paper}"
TARGET_APP="$TARGET_ROOT/chatgpt"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/chatgpt-warm-paper"
LAUNCHER="${CHATGPT_LAUNCHER:-$HOME/.local/bin/chatgpt}"
LAUNCHER_BACKUP="$LAUNCHER.pre-warm-paper.bak"
DESKTOP_FILE="${CHATGPT_DESKTOP_FILE:-$HOME/.local/share/applications/chatgpt.desktop}"
DESKTOP_BACKUP="$DESKTOP_FILE.pre-warm-paper.bak"

usage() {
  cat <<'EOF'
Usage: ./uninstall.sh [--yes] [--force]

Removes the warm-paper theme-patched ChatGPT Desktop copy, config and launcher.
  -y, --yes     do not ask for confirmation
  -f, --force   proceed even if the patched ChatGPT Desktop is still running
  -h, --help    show this help
EOF
}

YES=0
FORCE=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    -y|--yes) YES=1 ;;
    -f|--force) FORCE=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "error: unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

case "$TARGET_ROOT" in
  ""|"/"|"$HOME"|"$HOME/"|/home|/usr|/opt|/var|/etc|/tmp)
    echo "error: refusing unsafe target root: '$TARGET_ROOT'" >&2
    exit 1
    ;;
esac
case "$CONFIG_DIR" in
  ""|"/"|"$HOME"|"$HOME/")
    echo "error: refusing unsafe config dir: '$CONFIG_DIR'" >&2
    exit 1
    ;;
esac

running_pids() {
  local exe pid link
  for exe in /proc/[0-9]*/exe; do
    pid="${exe#/proc/}"
    pid="${pid%/exe}"
    link="$(readlink -- "$exe" 2>/dev/null || true)"
    case "$link" in
      "$TARGET_APP"/*) printf '%s\n' "$pid" ;;
    esac
  done
}

RUNNING="$(running_pids || true)"
if [[ -n "$RUNNING" ]]; then
  pids="$(echo "$RUNNING" | tr '\n' ' ')"
  if [[ "$FORCE" -ne 1 ]]; then
    echo "error: patched ChatGPT Desktop is still running from $TARGET_APP (PIDs: $pids)." >&2
    echo "Quit the app completely, then rerun this script (or pass --force)." >&2
    exit 1
  fi
  echo "warning: proceeding while patched ChatGPT Desktop is still running (PIDs: $pids)." >&2
fi

if [[ "$YES" -ne 1 ]]; then
  if [[ ! -t 0 ]]; then
    echo "error: non-interactive shell; pass --yes to confirm." >&2
    exit 2
  fi
  printf 'Remove the warm-paper theme-patched ChatGPT Desktop?\n  app:     %s\n  config:  %s\n  launch:  %s\n  desktop: %s\nProceed? [y/N] ' "$TARGET_ROOT" "$CONFIG_DIR" "$LAUNCHER" "$DESKTOP_FILE"
  read -r reply
  case "$reply" in
    y|Y|yes|YES) ;;
    *) echo "Aborted."; exit 1 ;;
  esac
fi

if [[ -e "$TARGET_ROOT" || -L "$TARGET_ROOT" ]]; then
  rm -rf -- "$TARGET_ROOT"
  echo "Removed $TARGET_ROOT"
else
  echo "Not present: $TARGET_ROOT"
fi

if [[ -e "$CONFIG_DIR" || -L "$CONFIG_DIR" ]]; then
  rm -rf -- "$CONFIG_DIR"
  echo "Removed $CONFIG_DIR"
else
  echo "Not present: $CONFIG_DIR"
fi

if [[ -f "$LAUNCHER" ]] && grep -Fq -- "$TARGET_APP/" "$LAUNCHER" 2>/dev/null; then
  rm -f -- "$LAUNCHER"
  echo "Removed launcher $LAUNCHER"
elif [[ -e "$LAUNCHER" || -L "$LAUNCHER" ]]; then
  echo "warning: $LAUNCHER is not the warm-paper launcher; left untouched" >&2
else
  echo "Not present: $LAUNCHER"
fi

if [[ -e "$LAUNCHER_BACKUP" || -L "$LAUNCHER_BACKUP" ]]; then
  if [[ ! -e "$LAUNCHER" && ! -L "$LAUNCHER" ]]; then
    mv -f -- "$LAUNCHER_BACKUP" "$LAUNCHER"
    echo "Restored original launcher: $LAUNCHER"
  else
    echo "warning: launcher backup left at $LAUNCHER_BACKUP because $LAUNCHER is occupied" >&2
  fi
fi

if [[ -e "$DESKTOP_BACKUP" || -L "$DESKTOP_BACKUP" ]]; then
  mv -f -- "$DESKTOP_BACKUP" "$DESKTOP_FILE"
  echo "Restored desktop entry: $DESKTOP_FILE"
fi

echo "Done. Quit and reopen ChatGPT to use the original system installation."
