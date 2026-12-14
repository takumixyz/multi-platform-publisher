# Uninstall and data removal

Single source of truth for everything Multi-Platform Publisher writes
outside episode folders, and what each uninstall path removes.
Settings → **Uninstall / Remove data** implements this in-app; the
Windows uninstaller and the macOS script / Homebrew zap implement
the same rules at OS level.

## Rules

- **Keep user data is the default everywhere.** Every removal flow
  (in-app dialog, Windows uninstaller, macOS script) shows a
  "Keep user data" option checked by default. Only unchecking it
  deletes user data.
- **Keep-data removal** deletes caches/logs only: filler snapshots,
  diagnostics exports, in-memory log.
- **Full wipe** (user unchecked keep-data) deletes caches/logs plus
  settings, sign-in records, history, engine config, the filler
  browser profile, and pre-rename legacy locations.
- **Episode folders are never touched** by any flow: videos, covers,
  `publish.json`, `links.json`, `metadata.md` / `发布素材.md` stay.
  The only file removed under the episodes root is the tool's own
  history file in its dot-directory (full wipe only).
- After an in-app full wipe, nothing is persisted again for the
  rest of the session (settings changes stay in memory until the
  next launch), so a wipe cannot recreate what it deleted.

## Inventory

Paths use `~` for the user home. On sandboxed macOS the Flutter
app's `~` is its container
(`~/Library/Containers/com.takumixyz.multiPlatformPublisher/Data`);
the Python engine runs outside the sandbox and uses the real `~`.
That is why macOS full cleanup is finished by the uninstall
script / Homebrew zap, which can reach the real paths.

### Flutter app (desktop)

| Path | Contents | Category |
| --- | --- | --- |
| `~/.multi-platform-publisher-flutter/settings.json` | All settings keys: `locale`, `theme`, `root`, `onboardingDone`, `glass`, `parallel`, `debug`, `diagMode`, `devMode`, `slowMotion`, `glassBlur`, `glassSaturation`, `glassDevTransparency`, `pythonPath`, `loginStates` (sign-in records), `defaultPlatforms`, `history`, `macosBookmarks` | settings (+ sign-in, history) |
| `~/.multi-platform-publisher-flutter/diagnostics/diagnostics-*.txt` | Exported diagnostics reports | caches/logs |
| `~/.onefish-flutter/settings.json` | Pre-rename settings, read once for migration, never deleted by migration | legacy |

Code: `app/lib/src/fs_io.dart` (`_settingsDir`, `_legacySettingsDir`,
`exportTextFile`), keys in `app/lib/src/store.dart`
(`knownSettingKeys` in `app/lib/src/fs_bridge.dart`).

### Python engine / web UI server

| Path | Contents | Category |
| --- | --- | --- |
| `~/.multi-platform-publisher/config.json` | Engine config (`root` folder) | engine config |
| `~/.multi-platform-publisher/browser-profile/` | Playwright persistent profile — platform sign-in cookies live here; no passwords stored | sign-in |
| `~/.multi-platform-publisher/snapshots/*.png` + `*.html` | Filler failure snapshots (screenshot + HTML excerpt) | caches/logs |
| `~/.onefish/` | Pre-rename engine home (config + profile), copied once on migration | legacy |
| `<episodes root>/.multi-platform-publisher/history.json` | Fill/login/links history (travels with the root) | history |
| `<episodes root>/.onefish/history.json` | Pre-rename history, read until next append | legacy |
| `~/multi-platform-publisher-sample/` | Only created by explicit `make-sample`; user content, **never auto-deleted** | — |

`MULTI_PLATFORM_PUBLISHER_HOME` (legacy `ONEFISH_HOME`) overrides
the engine home; a wipe removes the default locations above, and
an overridden home must be removed manually.
Code: `publisher/engine.py` (`app_home`, `profile_dir`,
`_history_file`), `publisher/filler.py` (`_snapshot`),
`publisher/server.py` (`save_config`).

### Web builds (browser localStorage)

| Key | Contents | Category |
| --- | --- | --- |
| `multi-platform-publisher.<key>` | Flutter web settings, one key per `knownSettingKeys` entry (incl. `loginStates`, `history`) | settings (+ sign-in, history) |
| `onefish.<key>` | Pre-rename Flutter web keys, migrated on read | legacy |
| `multi-platform-publisher-lang`, `multi-platform-publisher-theme`, `multi-platform-publisher-parallel`, `multi-platform-publisher-debug` | Python web UI preferences | settings |
| `onefish-lang`, `onefish-theme`, `onefish-parallel`, `onefish-debug` | Pre-rename web UI preferences | legacy |

Code: `app/lib/src/fs_web.dart`, `web/app.js`, `web/index.html`.
In-app full wipe on web removes the Flutter keys; the Python web
UI keys are removed by clearing site data for the local server
origin.

### Episode folders (never removed)

Written by design into the user's own folders: `publish.json`
(platform overrides), `links.json` (published URLs). Removing the
app never deletes these; delete them manually if wanted.

### OS-level (installer / system)

| OS | Path | Removed by |
| --- | --- | --- |
| Windows | Install dir (`%ProgramFiles%\Multi-Platform Publisher` or per-user), Start menu entry, optional desktop shortcut, uninstall registry entry | Windows uninstaller |
| Windows | `%USERPROFILE%\.multi-platform-publisher-flutter`, `%USERPROFILE%\.multi-platform-publisher`, `%USERPROFILE%\.onefish-flutter`, `%USERPROFILE%\.onefish` | Uninstaller keep-data choice / in-app wipe |
| macOS | `/Applications/Multi-Platform Publisher.app` | Trash / `brew uninstall --cask` |
| macOS | `~/Library/Containers/com.takumixyz.multiPlatformPublisher/` (sandboxed app data incl. the Flutter paths above), `~/Library/Preferences/com.takumixyz.multiPlatformPublisher.plist`, `~/Library/Caches/com.takumixyz.multiPlatformPublisher/`, `~/Library/Saved Application State/com.takumixyz.multiPlatformPublisher.savedState/` | Uninstall script / `brew uninstall --zap` |
| macOS | Real-home `~/.multi-platform-publisher`, `~/.onefish`, `~/.multi-platform-publisher-flutter`, `~/.onefish-flutter` (engine + legacy; outside the sandbox) | Uninstall script / `brew uninstall --zap` |
| Linux | `~/.local/share/multi-platform-publisher`, `~/.local/bin/multi-platform-publisher`, `~/.local/share/applications/com.takumixyz.multiPlatformPublisher.desktop`, `~/.multi-platform-publisher*`, legacy dirs | `packaging/linux/uninstall.sh` / in-app wipe |

Bundle id: `com.takumixyz.multiPlatformPublisher`
(`app/macos/Runner/Configs/AppInfo.xcconfig`); the app is sandboxed
(`app/macos/Runner/Release.entitlements`).

## Keep-data vs full-delete, per flow

| Flow | Default (keep data) | Unchecked (full wipe) |
| --- | --- | --- |
| In-app Settings → Delete app data | Snapshots, diagnostics exports, log | Above + settings dir, legacy settings, engine home (config, browser profile, snapshots), legacy engine home, root history files; state reset, persistence suspended |
| In-app Clear caches & logs | Snapshots, diagnostics exports, log | — |
| Windows uninstaller | Program files, shortcuts, registry | Above + the four `%USERPROFILE%` data dirs |
| macOS script / Homebrew `--zap` | App bundle only (`brew uninstall` without `--zap`) | Above + container, preferences, caches, saved state, real-home data dirs |
| Linux `uninstall.sh` | App bundle, symlink, `.desktop`, icon, `~/.cache/*` | Above + `~/.multi-platform-publisher*`, `~/.onefish*`, app config/data dirs |

Homebrew note: plain `brew uninstall --cask` keeps user data by
design (the keep-data default); `--zap` is the explicit full wipe.
