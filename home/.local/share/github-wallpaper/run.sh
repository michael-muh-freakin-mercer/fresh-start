#!/bin/bash
# GitHub wallpaper updater wrapper: serializes runs and executes the renderer.
set -euo pipefail

PROJECT_DIR="${GITHUB_WALLPAPER_DIR:-$HOME/.local/share/github-wallpaper}"
if [[ -n ${XDG_RUNTIME_DIR:-} && -d $XDG_RUNTIME_DIR && -O $XDG_RUNTIME_DIR && ! -L $XDG_RUNTIME_DIR ]]; then
  LOCK_DIR="$XDG_RUNTIME_DIR/github-wallpaper"
else
  LOCK_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/github-wallpaper"
fi
LOCK_FILE="$LOCK_DIR/github-wallpaper.lock"

install -d -m 700 "$LOCK_DIR"
if [[ -L $LOCK_DIR || ! -d $LOCK_DIR || ! -O $LOCK_DIR ]]; then
  echo "Unsafe lock directory: $LOCK_DIR" >&2
  exit 1
fi
chmod 700 "$LOCK_DIR"

# On Omarchy, the interactive layer belongs to the Github Green theme.
# On non-Omarchy Hyprland setups (where Omarchy's theme state file does not exist),
# automatic runs proceed normally. Explicit flags (--static, --preview, --demo)
# always run regardless of theme.
THEME_STATE="$HOME/.local/state/omarchy/current/theme.name"
if [[ -f $THEME_STATE ]] && [[ $# -eq 0 || ${1:-} == "--apply-only" ]]; then
  current_theme=$(cat "$THEME_STATE" 2>/dev/null || true)
  if [[ $current_theme != "github-green" ]]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] GitHub wallpaper idle (theme: ${current_theme:-unknown})"
    exit 0
  fi
fi

# Ensure Hyprland/Wayland variables are present in systemd user sessions.
if [[ -z ${HYPRLAND_INSTANCE_SIGNATURE:-} ]]; then
  runtime_dir="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
  if [[ -d $runtime_dir/hypr ]]; then
    sig=$(find "$runtime_dir/hypr" -mindepth 1 -maxdepth 1 -type d -printf '%f\n' 2>/dev/null | head -1 || true)
    [[ -n $sig ]] && export HYPRLAND_INSTANCE_SIGNATURE="$sig"
  fi
fi
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-1}"

# Skip this tick instead of piling up runs if a previous update is still going.
# Open the lock in a private user-owned directory without following symlinks or truncating,
# then exec the renderer while keeping the locked descriptor open.
exec python3 -c '
import fcntl, os, sys
lock_file, busy_msg, *cmd = sys.argv[1:]
fd = os.open(lock_file, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
try:
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    print(busy_msg)
    sys.exit(0)
os.set_inheritable(fd, True)
os.execvp(cmd[0], cmd)
' "$LOCK_FILE" "[$(date '+%Y-%m-%d %H:%M:%S')] Another update is running; skipping" \
  python3 "$PROJECT_DIR/github_wallpaper.py" "$@"
