# Changelog

## 0.1.3 — 2026-12-16

- **Camoucat anti-fingerprint browser engine & session hardening**:
  - New `publisher/browser_session.py` & `publisher/browser_install.py` supporting `camoucat` (default; `telemetry=False` always enforced, `identity=passthrough` default with `pinned` and `rotate` warning, no proxy/geoip/multi-account, requires Python ≥ 3.11), automatic fallback `camoucat` → `chrome` → `chromium` (never Microsoft Edge), real OS locale/timezone preservation (`no_viewport=True`, `--enable-automation` stripped), profile lock detection, and loopback-only local CDP (`127.0.0.1` / `localhost` / `[::1]`, disconnects without closing user tabs).
  - One-click Camoucat installer (`POST /api/browser/install`, `fama browser install`, `fama_browser_install`, Web UI & Flutter Settings) streaming live progress logs.
- **P0 pacing, form hardening & challenge circuit-breaker**:
  - New `publisher/pacing.py` (`safe`=1, `normal`=2, `fast`=3 max concurrency, platform-family cooldowns, foreground `bring_to_front()`, upload-ready polling without `networkidle`, state-aware toggles, non-input selects, `_selectors_for()` across all 8 core steps, publish-safety gate on `_fill_first`/`schedule`).
  - New `publisher/challenge.py` detecting 11 challenge kinds (`login_wall`, `google_insecure_browser`, `captcha_slider`, `captcha_click`, `captcha_turnstile`, `captcha_arkose`, `sms_or_2fa`, `qr_verify`, `rate_limit`, `account_restricted`, `browser_unsupported`) with immediate stop, `needs_human` status, redacted snapshot, per-platform cooldown, and zero automatic bypass/retry.
  - Opt-in C8 `auto_resume_after_verify` (default `False` everywhere; requires explicit `accept_risk` / `--accept-risk` / risk confirmation dialog to enable; per-run overrides can only turn it off; passive read-only polling only while waiting; never auto-resumes on `rate_limit`, `account_restricted`, or `browser_unsupported`).
- **P1 platform parity, media/quota preflight & cross-surface updates**:
  - Updated 13-platform URLs, limits, weighted X character counts, Poll-vs-media & TikTok branded-content conflict validation, explicit `FieldDef.section` grouping, and Dart/Python parity fixes.
  - New `publisher/media_probe.py` (unified `ffprobe` probe + `media_spec` validation) and `publisher/quota_guard.py` (cooldowns, failure bursts, 24h duplicate-fill warnings) wired into `plan`, `fill`, `/api/episode`, `/api/validate`, and `/api/fill`.
  - Expanded surfaces: HTTP `/api/browser` + `/api/browser/install`, CLI `fama browser status|set|install` + fill flags (`--browser`, `--identity`, `--pacing`, `--cdp-url`, `--no-auto-resume`), `agent_api` browser ops, MCP server 22 → 25 tools (`fama_browser_status`, `fama_browser_set`, `fama_browser_install`), updated `envelope.schema.json`, and Web UI / Flutter Settings + `needs_human` cards.
- **Performance, rendering & cross-platform compatibility audit fixes**:
  - Windows UTF-8 `ffmpeg`/`ffprobe` decoding, Inno Setup UTF-8 BOM & `/DELETEUSERDATA` handling, long-path/UTF-8 runner manifest, `WM_SETTINGCHANGE` dark titlebar support, and drive-relative migration path fix.
  - Serialized Playwright/Camoucat job & context locking, graceful process-tree shutdown, POSIX PID/`flock` stale-lock recovery, Python 3.10 `"Z"` UTC schedule compatibility, atomic JSON persistence, stat-cached media probing & `O(H+P)` quota checks, WeChat Channels `6x7` cover parity, and lazy CLI imports.
  - Flutter async isolate workspace scan, lazy aspect-fit cover decoding, `liquid_glass.frag` SDF/DPR/GLES shader & lifecycle fixes, layout overflow & CJK font/locale fixes, plus standalone Web UI status-badge, dark `<select>`, IME, polling, and async-race fixes.

## 0.1.2 — 2026-12-14

- Agent-friendly surfaces over the same engine, fill-only as always:
  - CLI: `pip install .` provides `fama` (alias
    `multi-platform-publisher`; `python -m publisher` identical).
    Every command supports `--json` (one stable envelope on stdout),
    meaningful exit codes, no prompts in machine mode. Commands:
    platforms/scan/show/validate/plan/copy/fill/links/check-login/
    workspace/config/doctor/schema/init, plus legacy serve/make-sample.
    See `docs/cli.md`.
  - MCP server: `fama mcp` (stdio, JSON-RPC 2.0, stdlib only) exposes
    22 tools (`fama_show`, `fama_copy`, `fama_init`, `fama_workspace_*`,
    `fama_selectors_*` added alongside the initial 12); fill is dry-run
    by default and never clicks Publish.
  - CLI & Python API parity additions: `fama override`, `fama batch-plan`,
    `fama history`, `fama selectors get|set`, `--idempotency-key` / `--force`
    on `fama fill`, and JSON `fama.error/v1` envelopes even on argparse errors.
  - Filler safety & calibration: stricter publish-button click guard
    (`is_publish_action_text` inspecting button text/attributes), fixed
    non-public privacy selection, browser context close recovery, retry
    status propagation, and user selector overrides in
    `~/.multi-platform-publisher/selectors.json`.
  - Web UI, validation, metadata & Flutter bridge fixes: `GET /api/copy`,
    link removal via `replace=true` / `clear`, right-drawer Copy button,
    updated stacked-card SVG logo, `x_char_limit` allowed in `/api/platform-config`,
    widen `metadata.md` key regex + case-insensitive English section headings,
    X thread & per-platform validation checks, and Flutter `check-login --json`
    envelope parsing + `poll_options` splitting parity.
  - Desktop & engine integration:
    - Flutter desktop app directly drives Python/Playwright auto-fill via managed sidecar (`fama serve --port 0 --no-open --parent-stdin`), streaming live step progress with per-platform Retry and View actions and automatic fallback to browser-open + copy-text when Python/Playwright is absent.
    - Selector calibration tooling (`publisher/calibrate.py`, `fama selectors snapshots|inspect|test|apply`, `fama_selectors_snapshots|inspect|test`, `/api/selectors` + `/api/snapshots*` + Web UI calibration panel, and enriched fallback selectors across platforms) that strictly excludes Publish/Submit controls.
    - Packaging & runtime polish: `web/` static assets bundled inside Python wheels (`publisher._web`), Linux desktop `.tar.gz` packager & uninstaller + CI jobs, MCP `2025-11-25`/`2026-07-28` negotiation + `ToolAnnotations` + `notifications/progress`, read-only `fama watch` directory watcher (`publisher/watch.py`), and macOS App Sandbox security-scoped bookmarks + entitlements.
  - CI & tests: added cross-OS Python CI workflow (`.github/workflows/python-test.yml`),
    PR builds, release test gate, and server/safety/parity test suites.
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
