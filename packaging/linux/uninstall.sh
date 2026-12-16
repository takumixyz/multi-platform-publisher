#!/bin/bash
# Uninstall Multi-Platform Publisher (Linux).
#
# Removes the installed app bundle, desktop entry, caches, and launcher symlink.
# User data (settings, sign-in browser profile, snapshots) is KEPT by default;
# it is deleted only if you answer "n" at the prompt below (or pass --delete-data).
# Episode/content folders are never touched, including history.json inside them.
#
# Usage:
#   ./uninstall.sh                interactive (keep data by default)
#   ./uninstall.sh --dry-run      print what would be removed
#   ./uninstall.sh --keep-data    remove app only, no prompt
#   ./uninstall.sh --delete-data  remove app and user data, no prompt
set -uo pipefail

DRY_RUN=0
KEEP_DATA=""   # empty = ask; 1 = keep; 0 = delete
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    --keep-data) KEEP_DATA=1 ;;
    --delete-data) KEEP_DATA=0 ;;
    -h|--help) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $arg (try --help)" >&2; exit 2 ;;
  esac
done

APP_ID="com.takumixyz.multiPlatformPublisher"
APP_PATHS=(
  "$HOME/.local/share/multi-platform-publisher"
  "$HOME/.local/bin/multi-platform-publisher"
  "$HOME/.local/share/applications/$APP_ID.desktop"
  "$HOME/.local/share/icons/hicolor/256x256/apps/$APP_ID.png"
)

SYSTEM_PATHS=(
  "$HOME/.cache/multi_platform_publisher"
  "$HOME/.cache/$APP_ID"
  "$HOME/.cache/multi-platform-publisher"
)

USER_DATA_PATHS=(
  "$HOME/.multi-platform-publisher"
  "$HOME/.onefish"
  "$HOME/.multi-platform-publisher-flutter"
  "$HOME/.onefish-flutter"
  "$HOME/.local/share/multi_platform_publisher"
  "$HOME/.local/share/$APP_ID"
  "$HOME/.config/multi-platform-publisher"
)

existing() { [ -e "$1" ] || [ -L "$1" ]; }

list_existing() {
  local p
  for p in "$@"; do existing "$p" && echo "  $p"; done
}

remove_path() {
  local p="$1"
  existing "$p" || return 0
  if [ "$DRY_RUN" = 1 ]; then
    echo "  would remove: $p"
  else
    rm -rf -- "$p" && echo "  removed: $p" || echo "  FAILED: $p" >&2
  fi
}

echo "Multi-Platform Publisher uninstaller (Linux)"
echo
echo "The following will be removed:"
list_existing "${APP_PATHS[@]}" "${SYSTEM_PATHS[@]}"
echo
echo "User data (settings, platform sign-in profile, snapshots):"
list_existing "${USER_DATA_PATHS[@]}"
echo "Episode/content folders are never touched."
echo

if [ -z "$KEEP_DATA" ]; then
  printf "Keep user data? [Y/n] "
  read -r answer || answer=""
  case "$answer" in
    n|N|no|NO|No) KEEP_DATA=0 ;;
    *) KEEP_DATA=1 ;;
  esac
fi

if [ "$KEEP_DATA" = 1 ]; then
  echo "Keeping user data."
else
  echo "User data will be deleted too."
fi
if [ "$DRY_RUN" = 1 ]; then echo "(dry run: nothing will actually be removed)"; fi
echo

if [ "$DRY_RUN" = 0 ] && command -v pkill >/dev/null 2>&1; then
  pkill -f '(^|/)multi_platform_publisher([[:space:]]|$)' 2>/dev/null || true
  sleep 1
fi

for p in "${APP_PATHS[@]}" "${SYSTEM_PATHS[@]}"; do remove_path "$p"; done

if [ "$KEEP_DATA" = 0 ]; then
  for p in "${USER_DATA_PATHS[@]}"; do remove_path "$p"; done
fi

if [ "$DRY_RUN" = 0 ] && command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
fi

echo
if [ "$DRY_RUN" = 1 ]; then
  echo "Dry run complete. Re-run without --dry-run to uninstall."
else
  echo "Done. Multi-Platform Publisher has been removed."
  if [ "$KEEP_DATA" = 1 ]; then
    echo "Your settings and sign-in profile were kept; reinstalling will pick them up."
  fi
fi
