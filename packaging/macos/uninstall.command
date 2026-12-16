#!/bin/bash
# Uninstall Multi-Platform Publisher (macOS).
#
# Removes the app, its caches, preferences, logs, and saved state.
# User data (settings, sign-in browser profile, snapshots) is KEPT by
# default; it is deleted only if you answer "n" at the prompt below
# (or pass --delete-data). Episode/content folders are never touched,
# including the history file inside your episodes root folder.
#
# Usage:
#   ./uninstall.command              interactive (keep data by default)
#   ./uninstall.command --dry-run    print what would be removed
#   ./uninstall.command --keep-data  remove app only, no prompt
#   ./uninstall.command --delete-data  remove app and user data, no prompt
set -uo pipefail

DRY_RUN=0
KEEP_DATA=""   # empty = ask; 1 = keep; 0 = delete
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    --keep-data) KEEP_DATA=1 ;;
    --delete-data) KEEP_DATA=0 ;;
    -h|--help) sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $arg (try --help)" >&2; exit 2 ;;
  esac
done

APP_NAME="Multi-Platform Publisher.app"
BUNDLE_IDS=("com.takumixyz.multiPlatformPublisher" "fun.onefish.onefishPublisher")

# Always removed: the app itself and disposable system state.
APP_PATHS=(
  "/Applications/$APP_NAME"
  "$HOME/Applications/$APP_NAME"
)
SYSTEM_PATHS=()
for id in "${BUNDLE_IDS[@]}"; do
  SYSTEM_PATHS+=(
    "$HOME/Library/Caches/$id"
    "$HOME/Library/Preferences/$id.plist"
    "$HOME/Library/Saved Application State/$id.savedState"
    "$HOME/Library/Logs/$id"
    "$HOME/Library/HTTPStorages/$id"
    "$HOME/Library/WebKit/$id"
  )
done
SYSTEM_PATHS+=(
  "$HOME/Library/Logs/Multi-Platform Publisher"
)

# User data: removed only on explicit opt-in. The browser profile holds
# platform sign-in state; settings hold language/theme/root folder.
USER_DATA_PATHS=(
  "$HOME/.multi-platform-publisher"
  "$HOME/.onefish"
  "$HOME/.multi-platform-publisher-flutter"
  "$HOME/.onefish-flutter"
)
for id in "${BUNDLE_IDS[@]}"; do
  USER_DATA_PATHS+=(
    "$HOME/Library/Application Support/$id"
    "$HOME/Library/Containers/$id"
  )
done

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

echo "Multi-Platform Publisher uninstaller"
echo
echo "The following will be removed:"
list_existing "${APP_PATHS[@]}" "${SYSTEM_PATHS[@]}"
# Launch agents (none are installed today; clean up if a future
# version or a manual setup added one).
LAUNCH_AGENTS=()
for f in "$HOME"/Library/LaunchAgents/*multiPlatformPublisher* \
         "$HOME"/Library/LaunchAgents/*onefish* \
         "$HOME"/Library/LaunchAgents/*multi-platform-publisher*; do
  existing "$f" && LAUNCH_AGENTS+=("$f")
done
if [ "${#LAUNCH_AGENTS[@]}" -gt 0 ]; then list_existing "${LAUNCH_AGENTS[@]}"; fi
echo
echo "User data (settings, platform sign-in profile, snapshots):"
list_existing "${USER_DATA_PATHS[@]}"
echo "Episode/content folders are never touched."
echo

if [ -z "$KEEP_DATA" ]; then
  # Default: keep user data. Only an explicit "n" deletes it.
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

# Quit the app if it is running so files are not recreated on exit.
if [ "$DRY_RUN" = 0 ] && pgrep -f '(Multi-Platform Publisher\.app/Contents/MacOS/multi_platform_publisher|(^|/)multi_platform_publisher([[:space:]]|$))' >/dev/null 2>&1; then
  echo "Quitting the running app..."
  osascript -e 'tell application "Multi-Platform Publisher" to quit' 2>/dev/null || true
  sleep 1
fi

for p in "${APP_PATHS[@]}" "${SYSTEM_PATHS[@]}"; do remove_path "$p"; done
if [ "${#LAUNCH_AGENTS[@]}" -gt 0 ]; then
  for p in "${LAUNCH_AGENTS[@]}"; do remove_path "$p"; done
fi

# Clear preference domains (covers values cached by cfprefsd).
if [ "$DRY_RUN" = 0 ]; then
  for id in "${BUNDLE_IDS[@]}"; do defaults delete "$id" 2>/dev/null || true; done
fi

if [ "$KEEP_DATA" = 0 ]; then
  for p in "${USER_DATA_PATHS[@]}"; do remove_path "$p"; done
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
