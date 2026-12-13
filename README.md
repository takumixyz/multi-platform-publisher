# Fama — Multi-Platform Publisher

Fills the upload forms of 13 platforms from a local folder of video, covers, and copy. It never clicks Publish; you confirm on each platform page.

![Fama](docs/images/main.png)

The interface language defaults to English and can be changed in Settings: English / 简体中文 / 繁體中文 / 日本語 / 한국어 / Español. [中文说明](README.zh-CN.md)

Two versions share one folder convention:

- `app/`: Flutter desktop app (Windows / macOS). Scan, edit, check; filling opens the upload page and copies the text.
- Python version: local web UI. With Playwright installed it can fill upload pages automatically.

## Download

Packaged builds are on the GitHub Releases page:

- Windows: `Multi-Platform-Publisher-<version>-windows-setup.exe` (installer) or `-windows-portable.zip` (unzip and run). The installer is unsigned; SmartScreen may warn on first run — choose "More info" → "Run anyway".
- macOS: `Multi-Platform-Publisher-<version>-macos.dmg` — open it and drag the app to Applications (a `.zip` is also provided). The app is ad-hoc signed, not notarized; on first open, right-click the app → Open.
- macOS (Homebrew): `brew install --cask takumixyz/tap/multi-platform-publisher` — the cask removes the quarantine attribute after install, so the first-open warning does not appear.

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

GitHub Actions (`.github/workflows/build.yml`) builds Windows and macOS artifacts.

### Python version

Requires Python 3.10+. On Windows double-click `start-windows.bat`, on macOS `start-macos.command`; the browser opens <http://127.0.0.1:8765>.

```bash
python -m publisher serve            # --no-open, --port to change port
python -m unittest discover -s tests
```

### For agents: skill, CLI, MCP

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
fama platforms --json
fama scan ~/videos --json
fama plan ep01 --root ~/videos --all --json
fama fill ep01 --platforms bilibili,youtube --dry-run --json
fama copy ep01 --all --json
fama doctor --json
```

Full contract (commands, schemas, exit codes, agent workflow):
[docs/cli.md](docs/cli.md).

**3. MCP.** MCP-capable agents can drive the same operations as tools
(12 tools, fill is dry-run by default, never publishes):

```json
{"mcpServers": {"fama": {"command": "fama", "args": ["mcp"]}}}
```

Agents landing in this repo: start with [AGENTS.md](AGENTS.md).
Python API and schemas: [docs/agent-api.md](docs/agent-api.md).

Automatic filling needs Playwright:

```bash
pip install -r requirements-optional.txt
playwright install chromium
```

On first launch, choose the root folder of finished episodes (remembered for next time). After clicking Fill, sign in to each platform in the browser pages that open.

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
| Douyin | douyin | creator.douyin.com/creator-micro/content/upload | 4:3 + 3:4 | Title ≤55 |
| Xiaohongshu | xiaohongshu | creator.xiaohongshu.com/publish/publish | 3:4 | Title ≤20 |
| WeChat Channels | shipinhao | channels.weixin.qq.com/platform/post/create | 3:4 | Short title ≤16 |
| Bilibili | bilibili | member.bilibili.com/platform/upload/video/frame | 4:3 | Title ≤80 |
| Kuaishou | kuaishou | cp.kuaishou.com/article/publish/video | 3:4 | Title ≤50 |
| Weibo | weibo | studio.weibo.com | 16:9 | Text ≤2000 |
| Zhihu | zhihu | zhihu.com/creator | 16:9 | Title ≤50 |
| Xigua Video | xigua | studio.ixigua.com | 16:9 | Title ≤30 |
| YouTube | youtube | studio.youtube.com | 16:9 | Title ≤100 |
| TikTok | tiktok | tiktok.com/tiktokstudio/upload | 3:4 | Caption ≤2200 |
| X | x | x.com/compose/post | — | Text ≤280 |
| Instagram | instagram | instagram.com | 3:4 | Caption ≤2200 |
| Facebook | facebook | business.facebook.com | 3:4 | — |

Per-platform fields beyond title/description/cover: collection/playlist and location (Douyin, Xiaohongshu, Channels, Bilibili, Kuaishou, Weibo, Xigua, YouTube, TikTok, Facebook), the six CN content-declaration labels, Bilibili topic/repost source/subtitle file, Channels linked Official Account article, Weibo super-topic and poll, Zhihu field and originality, Xigua sync-to-Douyin, YouTube category/made-for-kids/license/subtitles/chapter validation, TikTok comment/duet/stitch toggles and branded-content disclosure, X thread split/alt text/poll, Instagram collab invite/mentions, Facebook captions and crossposting. All are optional, stored per platform in `publish.json`, and validated against current limits. AI/content-declaration fields are optional and unset by default; nothing is declared unless you choose it. Research notes: `docs/platform-research-2026-12.md`.

## Limitations

Automating uploads may violate some platforms' terms of service. Use at your own risk; you are responsible for your accounts and content.

- Automatic-fill selectors are not verified against real accounts. When a platform changes its page, steps that cannot be filled report failure and the log includes a page snapshot (`~/.multi-platform-publisher/snapshots/`); adjust `selectors` in `publisher/platforms.py` from the snapshot.
- The upload entries for Weibo, Zhihu, Xigua, Instagram, and Facebook need checking on first use.
- The Flutter app does no browser automation: open the upload page and paste the copied text. Use the Python version for automatic filling.
- Sign-in happens in the browser. No passwords or cookies are stored by the tool; the session lives in a local browser profile (`~/.multi-platform-publisher/browser-profile/`).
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
