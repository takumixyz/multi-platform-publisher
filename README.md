# Fama — Multi-Platform Publisher

Fills the upload forms of 13 platforms from a local folder of video, covers, and copy. It never clicks Publish; you confirm on each platform page.

![Fama](docs/images/main.png)

The interface language defaults to English and can be changed in Settings: English / 简体中文 / 繁體中文 / 日本語 / 한국어 / Español. [中文说明](README.zh-CN.md)

Two versions share one folder convention:

- `app/`: Flutter desktop app (Windows / macOS / Linux). Scan, edit, check; when the Python engine folder + Playwright are configured, filling drives the Python/Playwright engine directly with live step progress, Retry, and View — otherwise it falls back to opening upload pages and copying text.
- Python version: local web UI (`web/` bundled in the Python package so `pip install . && fama serve` works anywhere). With Playwright installed it fills upload pages automatically.

## Download

Packaged builds are on the GitHub Releases page:

- Windows: `Multi-Platform-Publisher-<version>-windows-setup.exe` (installer) or `-windows-portable.zip` (unzip and run). The installer is unsigned; SmartScreen may warn on first run — choose "More info" → "Run anyway".
- macOS: `Multi-Platform-Publisher-<version>-macos.dmg` — open it and drag the app to Applications (a `.zip` is also provided). The app is ad-hoc signed, not notarized; on first open, right-click the app → Open.
- macOS (Homebrew): `brew install --cask takumixyz/tap/multi-platform-publisher` — the cask removes the quarantine attribute after install, so the first-open warning does not appear.
- Linux: `Multi-Platform-Publisher-<version>-linux-x64.tar.gz` — extract and run `./install.sh` (installs to `~/.local/share/multi-platform-publisher` with a `~/.local/bin/multi-platform-publisher` launcher and desktop entry; `uninstall.sh` offers keep-user-data uninstall).

On first launch a short setup wizard asks for language, root folder, default platforms, and sign-in checks. Selecting a platform whose sign-in is not confirmed shows a warning with a check action; sign-in state is kept locally and re-checked after 7 days.

Releases are built by `.github/workflows/release.yml` on `v*` tags (Windows installer via Inno Setup, macOS DMG via `packaging/macos/make-dmg.sh`).

## Uninstall

Windows: uninstall from Settings → Apps (or the Start menu entry). Program files, shortcuts, caches and filler snapshots are always removed. The uninstaller shows a "Keep user data" option, checked by default: settings, configuration and platform sign-in state in `%USERPROFILE%\.multi-platform-publisher\` and `%USERPROFILE%\.multi-platform-publisher-flutter\` (plus the pre-rename `.onefish` locations) stay unless you uncheck it. Silent uninstall keeps user data unless run with `/DELETEUSERDATA=1`. Episode folders are never touched either way.

macOS: run `uninstall.command` from the DMG (or `packaging/macos/uninstall.command` in this repo). It removes the app, caches, preferences, logs and saved state, then asks "Keep user data? [Y/n]" — keeping is the default; only answering `n` also deletes settings, the platform sign-in profile and snapshots (`~/.multi-platform-publisher`, `~/.multi-platform-publisher-flutter`, plus pre-rename `.onefish` locations). `--dry-run` previews, `--keep-data` / `--delete-data` skip the prompt. Homebrew: `brew uninstall --cask multi-platform-publisher` keeps user data; add `--zap` to delete it too. Episode folders are never touched either way.

## Run from source

### Flutter app

Requires the Flutter SDK (stable).

```bash
cd app
flutter pub get
flutter run -d windows    # or macos
flutter build windows --release
flutter build macos --release
```

GitHub Actions (`.github/workflows/build.yml`) builds Windows, macOS, and Linux artifacts.

### Python version

Requires Python 3.10+. On Windows double-click `start-windows.bat`, on macOS `start-macos.command`; the browser opens <http://127.0.0.1:8765>.

```bash
python -m publisher serve            # --no-open, --port to change port
python -m unittest discover -s tests
```

## For agents

This project ships an agent skill so your AI agent can drive Fama
directly. Three ways in, pick what your agent supports:

**1. Skill (recommended).** Copy [`skills/fama/`](skills/fama/SKILL.md)
into your agent's skills directory:

```bash
git clone https://github.com/takumixyz/multi-platform-publisher
cp -r multi-platform-publisher/skills/fama ~/.claude/skills/   # Claude Code
cp -r multi-platform-publisher/skills/fama ~/.codex/skills/    # Codex
# other agents: copy into their skills directory (check their docs)
```

No skills directory? Point the agent at the file instead: "Read
`skills/fama/SKILL.md` and follow it." The skill is a cookbook over the
CLI with the safety rules built in (never publish, AI disclosure opt-in,
login belongs to the user), plus platform field/limit tables and the
`publish.json` schema under `skills/fama/references/`. If the CLI cannot
be installed, the skill bundles a standalone fallback wrapper
(`skills/fama/scripts/fama.py`, set `FAMA_HOME` to the repo root).

**2. CLI.** `pip install .` provides `fama` (alias
`multi-platform-publisher`); `python -m publisher` is identical. Every
command supports `--json` (one stable envelope on stdout), meaningful
exit codes, and no prompts in machine mode:

```bash
cd multi-platform-publisher && pip install .
pip install playwright && playwright install chromium   # real fill only
```

Recommended agent workflow (always `--json`; parse the single envelope
on stdout, check the exit code):

```bash
fama doctor --json                                   # environment check
fama workspace switch ~/videos --json                # set episode root
fama scan --json                                     # pick an episode id
fama plan ep01 --all --json                          # readiness per platform
fama fill ep01 --platforms bilibili,youtube --dry-run --json
# show the plan to the user; only after they confirm:
fama fill ep01 --platforms bilibili,youtube --hold --json
# pages stay open; the user reviews and clicks Publish themselves.
# then record the published links:
echo '{"bilibili":"https://www.bilibili.com/video/BV..."}' \
  | fama links ep01 set --stdin --json
fama links ep01 get --json
```

Other useful commands: `fama platforms [--fields] --json`,
`fama validate|show|copy ep01 --json`, `fama batch-plan --all --json`,
`fama override ep01 bilibili title="..." --json`,
`fama browser status|set|install --json`,
`fama selectors get|set|snapshots|inspect|test|apply ... --json`, `fama watch --json`, `fama history --json`,
`fama check-login --all --json`,
`fama init <dir> --json`, `fama schema [command] --json`.
Full contract: [docs/cli.md](docs/cli.md).

**3. MCP.** MCP-capable agents can drive the same operations as tools
(25 tools with `ToolAnnotations` and `notifications/progress`, fill is dry-run by default, never publishes):

```json
{"mcpServers": {"fama": {"command": "fama", "args": ["mcp"]}}}
```

Agents landing in this repo: start with [AGENTS.md](AGENTS.md).
Python API and schemas: [docs/agent-api.md](docs/agent-api.md).

**4. Episode convention (what agents read/write).** One subfolder per
episode under the workspace root: the video file
(`.mp4/.mov/.mkv/.webm`, largest wins), covers `cover-4x3.jpg` /
`cover-3x4.jpg` / `cover-16x9.jpg`, and `publish.json` (or
`metadata.md`) with `title`, `description`, `tags`, optional
`schedule`, `declarations`, and per-platform overrides under
`platforms.<id>`; `links.json` holds published links, written by the
tool. Full example below under Folder convention; schema:
`skills/fama/references/schema.md`, `docs/schemas/publish.schema.json`.
Create one with `fama init <dir> --title "..." --json`.

**5. Hard rules for agents.**

- Fill only, never publish: never click Publish or schedule-confirm,
  never claim something was published.
- Zero challenge bypass: never solve or retry CAPTCHAs, sliders, SMS, 2FA,
  QR, Turnstile, or Arkose. Challenges stop that platform immediately with
  `status_key: "needs_human"` and hand off to the human in the opened tab.
  Opt-in `auto_resume_after_verify` defaults off and requires explicit user
  risk confirmation (`--accept-risk` / `accept_risk=true`).
- AI/content disclosure is opt-in: `declarations.ai_generated` and
  per-platform declaration fields default off/unset; set them only
  when the user explicitly asks, never block readiness on them.
- Login belongs to the user: they sign in themselves (QR/OAuth) in
  the browser profile Fama opens; never ask for or type passwords or
  verification codes. `check-login` is heuristic — `logged_in: null`
  means unknown, not signed in.
- Dry-run before real fill, show the user the plan, real-fill only
  after they confirm platforms. Automating uploads may violate some
  platforms' terms of service; the user is responsible for their
  accounts and content.

**6. Exit codes and errors.** `0` success (plan: all ready) · `1`
generic error · `2` usage error (bad platform id, invalid stdin JSON)
· `3` not found (episode/root/config key) · `4` validation (plan not
ready, signed-out/unknown login) — fix the reported issues and retry ·
`5` environment (Playwright missing, doctor unhealthy) · `6` fill
finished with failed platforms. Errors in `--json` mode are one
envelope: `{"ok":false,"schema":"fama.error/v1","error":{"code":...,
"message":...,"hint":...}}` — act on `code`/`hint`, do not scrape
human text. No prompts in machine mode; real `fill --hold` waits for
stdin EOF, so run it in a background session and end stdin after the
user has published.

Automatic filling needs Playwright (and optionally Camoucat for anti-fingerprint Firefox on Python ≥ 3.11):

```bash
pip install -r requirements-optional.txt
playwright install chromium
# Optional anti-fingerprint engine (Python >= 3.11; telemetry always off, passthrough identity default):
pip install ".[camoucat]" && python -m camoucat fetch
# Or via CLI / Web UI / Desktop Settings:
fama browser install --target camoucat
```

By default, `browser_engine` is `camoucat` (`telemetry=False`, `identity=passthrough`, no proxy/geoip/multi-account) and automatically falls back to `chrome` (system Google Chrome, never Microsoft Edge) → `chromium` when Camoucat is unavailable or Python < 3.11. `pacing` defaults to `safe` (max 1 concurrent tab, human-like pauses, and platform-family cooldowns), and local CDP (`--browser cdp --cdp-url ...`) accepts loopback endpoints only (`127.0.0.1`, `localhost`, `[::1]`) without closing user tabs. On first launch, choose the root folder of finished episodes (remembered for next time). After clicking Fill, sign in to each platform in the browser pages that open.

## Folder convention

Each subfolder of the root is one episode:

```
videos/
  ep01-ride/
    video.mp4           # .mp4/.mov/.mkv/.webm; largest wins
    cover-4x3.jpg       # 封面-4x3.jpg also works
    cover-3x4.jpg
    cover-16x9.jpg
    publish.json        # or metadata.md (legacy name 发布素材.md also works)
    links.json          # published links, written by the tool
```

`publish.json`:

```json
{
  "title": "Weekend in Dali: 40 km around Erhai",
  "short_title": "Erhai ride 40km",
  "description": "From Caicun pier along the lakeside path to Xizhou.",
  "tags": ["travel", "Dali", "Erhai"],
  "schedule": "2026-12-13T20:00:00+08:00",
  "declarations": {"ai_generated": false, "original": true},
  "category": "生活",
  "type": "自制",
  "save_permission": "允许保存",
  "chapters": "智能生成",
  "privacy": "公开",
  "platforms": {
    "xiaohongshu": {"title": "Erhai ride 40km"}
  }
}
```

- Omit `schedule` for no schedule. Omit `category` to keep the platform recommendation. `short_title` is the WeChat Channels short title (6–16 characters). `x_char_limit` sets the X text limit, default 280.
- Option values (`category`, `type`, `privacy`, …) are stored as the platforms' own values, as shown above.
- `platforms.<id>` overrides any field for that platform. Edits saved in the UI are written there.
- `metadata.md` is also accepted (the legacy name `发布素材.md` still works); see `examples/sample-episode/` for the format.

## Platforms

| Platform | id | Upload entry | Cover | Limit |
|---|---|---|---|---|
| Douyin | douyin | creator.douyin.com/creator-micro/content/upload | 4:3 + 3:4 | Title ≤55 (30 recommended) |
| Xiaohongshu | xiaohongshu | creator.xiaohongshu.com/publish/publish?from=menu&target=video | 3:4 | Title ≤20 |
| WeChat Channels | shipinhao | channels.weixin.qq.com/platform/post/create | 6:7 + 16:9 | Short title 6–16, Desc ≤1000 |
| Bilibili | bilibili | member.bilibili.com/platform/upload/video/frame | 16:9 + 4:3 | Title ≤80 |
| Kuaishou | kuaishou | cp.kuaishou.com/article/publish/video | 3:4 | Description ≤2000 |
| Weibo | weibo | creator.weibo.com | 16:9 | Text ≤2000 |
| Zhihu | zhihu | www.zhihu.com/zvideo/upload | 16:9 | Title 5–50 |
| Xigua Video | xigua | studio.ixigua.com | 16:9 | Title ≤30 |
| YouTube | youtube | studio.youtube.com | 16:9 | Title ≤100 |
| TikTok | tiktok | tiktok.com/tiktokstudio/upload | 3:4 | Caption ≤2200 |
| X | x | x.com/compose/post | — | Weighted text ≤280 |
| Instagram | instagram | instagram.com | 3:4 | Caption ≤2200, ≤5 tags |
| Facebook | facebook | business.facebook.com | 3:4 | Title ≤255, Reels ≤2200 |

Per-platform fields beyond title/description/cover: collection/playlist and location, privacy/visibility across CN & global platforms, the six CN content-declaration labels (including multi-select on Bilibili/Xigua), Bilibili sub-category/dynamic/no-reprint/commercial/topic/repost source/subtitle file, Channels linked Official Account article & comment/danmaku toggles, Weibo channel/super-topic/poll, Zhihu question binding/field/originality/source, Xigua sync-to-Douyin title, YouTube category/made-for-kids/altered-content/paid-promotion/age-restricted/premiere/license/subtitles/chapter validation, TikTok comment/duet/stitch/copyright/auto-captions & dual brand_organic/branded_content toggles, X weighted count/reply-setting/community/sensitive-media/thread/alt-text/poll, Instagram collab (≤5)/schedule/trial-reel/hide-likes/mentions, Facebook collaborators/audience/branded-content/AI-label/crossposting. All are optional, stored per platform in `publish.json`, and validated against current limits (plus `media_probe` & `quota_guard` preflight checks). AI/content-declaration fields are optional and unset by default; nothing is declared unless you choose it. Research notes: `docs/platform-research-2026-12.md`.

## Limitations

Automating uploads may violate some platforms' terms of service. Use at your own risk; you are responsible for your accounts and content.

- Automatic-fill selectors are not verified against real accounts. When a platform changes its page, steps that cannot be filled report failure and the log includes a redacted page snapshot (`~/.multi-platform-publisher/snapshots/`); calibrate custom selectors in `~/.multi-platform-publisher/selectors.json` via `fama selectors set` (or adjust `selectors` in `publisher/platforms.py`) from the snapshot.
- Sign-in happens in the browser. No passwords or cookies are stored by the tool; the session lives in local browser profiles (`~/.multi-platform-publisher/browser-profile/` for Chrome/Chromium and `~/.multi-platform-publisher/browser-profile-camoucat/` for Camoucat).
- Runs locally; the UI binds to `127.0.0.1` only.

## Layout

```
app/        Flutter desktop app
publisher/  Python core (scan, parse, validate, fill)
web/        Python version UI
examples/   Format reference
tests/      Tests
```

Platform icons from [Simple Icons](https://simpleicons.org) (CC0), except the Xigua Video icon, which is from ByteDance [IconPark](https://iconpark.oceanengine.com/) under the Apache License 2.0, recoloured to #FE0944; see `NOTICE`. Trademarks belong to their owners.

MIT License
