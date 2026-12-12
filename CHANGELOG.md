# Changelog

## Unreleased

- Settings gains Diagnostics mode and Developer mode (both off by
  default, persisted, all six languages). Diagnostics: verbose log
  panel, environment/version info, copy/export diagnostics report
  (no passwords, cookies or sign-in data), entry-URL reachability
  check for all 13 platforms, raw sign-in records, and filler
  snapshot folder info. Developer: raw publish.json viewer/editor
  with JSON validation, platform registry inspector, slow-motion
  animations with motion tokens, glass blur/saturation/transparency
  tuning beyond the user slider, reset onboarding, clear local
  state/history, load example data, and internal episode/platform
  IDs in the lists.

- Breaking rename: all remaining "onefish" identifiers are gone. The
  Flutter package is now `multi_platform_publisher` and the Python
  package is `publisher` — run `python -m publisher serve` (or the
  `multi-platform-publisher` console script after `pip install .`);
  `python -m onefish` no longer works. Desktop binaries are
  `multi_platform_publisher` (`.exe` / `.app`); the installed app is
  still "Multi-Platform Publisher".
- macOS bundle identifier changed from `fun.onefish.onefishPublisher`
  to `com.takumixyz.multiPlatformPublisher` (Linux application ID
  likewise). macOS treats the renamed app as a new app: preferences,
  window state, and permission grants tied to the old bundle ID do not
  carry over and reset on first launch. App settings themselves are
  migrated (see below), so language/root/platform choices survive.
- Config locations moved, with one-time migration on first use:
  `~/.onefish/` → `~/.multi-platform-publisher/` (copied when the new
  directory is absent, including the browser profile, so platform
  sign-ins survive; `ONEFISH_HOME` is still honored as an override,
  superseded by `MULTI_PLATFORM_PUBLISHER_HOME`),
  `~/.onefish-flutter/settings.json` →
  `~/.multi-platform-publisher-flutter/settings.json`,
  `<episodes root>/.onefish/history.json` →
  `<episodes root>/.multi-platform-publisher/history.json` (legacy file
  read until the next run appends), web `localStorage` keys
  `onefish-*` / `onefish.*` → `multi-platform-publisher-*` /
  `multi-platform-publisher.*` (values migrated, old keys removed), and
  the default sample folder `~/onefish-sample` →
  `~/multi-platform-publisher-sample`. The old directories are left in
  place after copying; delete them manually once the new build works.

## 1.1.0 — 2026-12-12

- Per-platform fields and validation for all 13 platforms, based on a
  December 2026 review of current upload-page features
  (`docs/platform-research-2026-12.md`): collections, locations, hashtags,
  declarations, subtitles, playlists, polls, and similar platform-specific
  options.
- AI/content disclosure fields are optional everywhere: unset by default,
  never pre-selected, and never block readiness or filling. They are applied
  only when explicitly set.
- Updated limits, including Instagram hashtags (max 5).

## 1.0.0 — 2026-12-12

- First release. Windows installer and portable zip, macOS DMG and zip,
  Homebrew cask.
