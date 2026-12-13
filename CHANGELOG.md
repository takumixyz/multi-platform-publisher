# Changelog

## Unreleased

- Agent-friendly surfaces over the same engine, fill-only as always:
  - CLI: `pip install .` provides `fama` (alias
    `multi-platform-publisher`; `python -m publisher` identical).
    Every command supports `--json` (one stable envelope on stdout),
    meaningful exit codes, no prompts in machine mode. Commands:
    platforms/scan/show/validate/plan/copy/fill/links/check-login/
    workspace/config/doctor/schema/init, plus legacy serve/make-sample.
    See `docs/cli.md`.
  - MCP server: `fama mcp` (stdio, JSON-RPC 2.0, stdlib only) exposes
    12 tools; fill is dry-run by default and never clicks Publish.
  - Python API `publisher.agent_api` with versioned envelope, stable
    error codes, fill idempotency keys, and JSON Schemas under
    `docs/schemas/`. See `docs/agent-api.md`.
  - Agent skill shipped in-repo at `skills/fama/` for external agents:
    copy it into your agent's skills directory or point the agent at
    `skills/fama/SKILL.md` (cookbook over the CLI, safety rules
    included; bundled wrapper script as fallback when the CLI cannot
    be installed). Repo-root `AGENTS.md` is the agent entry point.

## 1.2.0 — 2026-12-12

- Per-language app names from mythology: Fama (English), 朱雀
  (简体中文/繁體中文）, 八咫烏 (日本語), 삼족오 (한국어), Iris
  (Español). Repository, package and bundle identifiers unchanged.
- Uninstall flows on every path: Settings → Uninstall / Remove data
  in-app, Windows uninstaller, macOS uninstall script and Homebrew
  zap. "Keep user data" is checked by default everywhere; episode
  folders are never touched. See `docs/uninstall.md`.
- Workspace folder can be switched in Settings, with optional
  migration of existing episodes and settings to the new location.
- Animation round 2 and Windows/macOS parity pass: identical UI,
  features, animation and defaults on both platforms; only
  OS-mandated differences remain (`docs/platform-parity.md`).

- Platform icons fixed: all 13 marks stay visible in light and dark
  mode (adaptive tiles, contrast-checked), and the Xigua Video icon is
  now the official IconPark brand glyph instead of a hand-drawn
  placeholder.
- Interface reworked against Apple HIG / Liquid Glass guidance:
  neutral semantic palette, no glass-on-glass, single-accent
  selection, native type scale and control sizes. Corner radii are
  unified under one token system with the floating-card layout
  (left/right floating cards, flat middle column, floating glass
  action bar), guarded by a test against stray radius literals.
- Animation overhaul: shared motion tokens, directional transitions
  on episode/platform switch, dialog/toast/theme/language fades,
  hover/press/selection micro-animations, keyboard focus polish;
  reduced-motion is respected.
- Residual mixed-language labels cleaned up; English UI contains no
  Chinese text, and the Python web UI is now English/Chinese bilingual
  with English default.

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
