---
name: fama
description: >
  朱雀 / Fama — fill video upload forms on 13 platforms （抖音/小红书/视频号/
  B站/快手/微博/知乎/西瓜/YouTube/TikTok/X/Instagram/Facebook) from a local
  episode folder, via a JSON CLI. Use when the user wants to publish/post a
  video to multiple platforms, prepare per-platform titles/descriptions/tags/
  covers, check an episode folder's readiness, or record published links.
  Fama only fills forms; it never clicks Publish.
license: MIT
metadata:
  author: takumixyz
  version: "0.1.3-rc"
  source: https://github.com/takumixyz/multi-platform-publisher
---

# Fama / 朱雀 — multi-platform upload form filling

One episode folder (video + covers + `publish.json`) → upload forms filled
on up to 13 platforms. **Fill only, never publish**: pages stay open, the
user reviews and clicks Publish themselves. Never work around this.

## Hard rules

- **Never click Publish** (or schedule-confirm) on any platform, and never
  claim something was published. Report "filled, waiting for your review".
- **Zero CAPTCHA/challenge bypass.** Never solve, click through, or blindly
  retry CAPTCHAs, sliders, SMS, 2FA, QR, Turnstile, or Arkose. When a platform
  stops with `status_key: "needs_human"` and `challenge`, let the user complete
  it in the opened browser tab (optional `auto_resume_after_verify` defaults
  off and requires explicit `--accept-risk`).
- **AI disclosure is the user's choice.** `declarations.ai_generated`,
  `declaration`, `ai_label` default off/unset. Set them only when the user
  explicitly asks; never pre-check, never nag.
- **Login belongs to the user.** They sign in themselves (QR/OAuth) in the
  browser profile Fama opens. Never ask for, store, or type passwords or
  verification codes.
- Automating uploads may violate some platforms' terms of service; the
  user is responsible for their accounts. Say so once if relevant.

## Setup — prefer the real `fama` CLI

```bash
git clone https://github.com/takumixyz/multi-platform-publisher
cd multi-platform-publisher
pip install .            # provides `fama` (alias multi-platform-publisher)
fama doctor --json       # environment check, one JSON envelope
# real filling additionally needs:
pip install playwright && playwright install chromium
# optional anti-fingerprint engine (Python >= 3.11, telemetry always off):
fama browser install --target camoucat --json
```

No install? `python3 -m publisher <command>` inside the repo is identical.
MCP-capable agents can instead run `fama mcp` (stdio MCP server, 25 tools with
`ToolAnnotations` and `notifications/progress`; see `docs/agent-api.md` in the repo).

**Fallback:** if the CLI cannot be installed, this skill bundles
`scripts/fama.py`, a standalone wrapper with the same core commands but a
simpler legacy syntax/output (plain JSON object, no envelope; exit codes
0/1/2/3). Differences: `links EP [platform=url…]` (no `get`/`set`),
`check-login PLATFORM…` (positional), no `--json` flag (always JSON), no
`copy`/`workspace`/`config`/`schema`/`mcp`. Prefer `fama` whenever it is
available; use the wrapper only as a last resort and say so.

`scan / validate / plan / copy / links / init / platforms` need only
Python ≥3.10 (stdlib).

## CLI cookbook (`--json` = one envelope on stdout)

```bash
fama platforms --json                       # ids, limits; --fields for schemas
fama scan ~/Videos/episodes --json          # list episodes (or saved root)
fama init ~/Videos/episodes/ep12 --title "..." --json   # scaffold publish.json
fama validate ep12 --root ~/Videos/episodes --platforms douyin,bilibili,youtube --json
fama plan     ep12 --root ~/Videos/episodes --platforms douyin,bilibili --json
fama batch-plan ~/Videos/episodes --platforms douyin,bilibili --json
fama override ep12 xiaohongshu title="Short title" --json
fama copy     ep12 --root ~/Videos/episodes --all --json  # resolved copy bundles
fama check-login --platforms douyin,bilibili --json       # heuristic sign-in state
fama fill     ep12 --root ~/Videos/episodes --platforms douyin,bilibili --dry-run --json
fama fill     ep12 --root ~/Videos/episodes --platforms douyin,bilibili --hold --json
fama browser  status --json                 # configured/effective engine, Camoucat/Chrome status
fama browser  set --engine chrome --pacing safe --json
fama browser  install --target camoucat --json  # requires Python >= 3.11
fama links    ep12 get --root ~/Videos/episodes --json
fama links    ep12 set --root ~/Videos/episodes bilibili=https://www.bilibili.com/video/BV… --json
fama history  --root ~/Videos/episodes --json
fama selectors get douyin --json
fama selectors inspect <snapshot.html> --platform douyin --json
fama watch ~/Videos/episodes --once --json
fama schema   --json                        # output shape per command
```

Envelope: `{"ok", "command", "schema": "fama.<command>/v1", "data"}` or
`{"ok": false, …, "error": {"code", "message", "hint"}}`.
Exit codes: `0` ok · `1` generic · `2` usage · `3` not found ·
`4` validation / not ready / signed-out · `5` environment (Playwright
missing, doctor unhealthy) · `6` fill finished with failures.
Default platforms when `--platforms` is omitted:
`douyin,xiaohongshu,shipinhao,bilibili,youtube`; `--all` = all 13.
`--lang zh` for Chinese labels; `--serial` fills one platform at a time.
An episode argument is a folder path, an id under `--root`, or `-` (stdin).
**CLI `fill` is real unless `--dry-run`** — always dry-run first, show the
user the plan, and only real-fill after they confirm platforms. With
`--hold` the browser stays open until stdin closes; run it in a background
session and end stdin after the user has published.

## Episode folder convention

```
episodes/
  ep12/
    video.mp4            # largest video file is the main video
    cover-4x3.jpg        # also cover-3x4.jpg, cover-16x9.jpg (legacy 封面-*.jpg read)
    publish.json         # metadata (or metadata.md; see references/schema.md)
    links.json           # written by Fama after the user publishes
```

Write `publish.json` yourself from the user's copy, then `validate` →
fix errors → `plan` (readiness + exact fill steps) → show the user the
plan → `fill --dry-run` → real `fill` only after they confirm platforms.
Per-platform overrides go under `platforms.<id>`; field/limit table:
[references/platforms.md](references/platforms.md); full schema:
[references/schema.md](references/schema.md).

## End-to-end example

```bash
fama scan ~/Videos/episodes --json
# → pick episode id "ep12"
fama validate ep12 --root ~/Videos/episodes --platforms douyin,xiaohongshu,bilibili --json
# → exit 0, counts.error 0 → proceed; warnings (missing cover ratio) → tell the user
fama plan ep12 --root ~/Videos/episodes --platforms douyin,xiaohongshu,bilibili --json
# → ready_count == count; summarize titles/tags per platform for the user
fama check-login --platforms douyin,xiaohongshu,bilibili --json
# → any logged_in:false → ask the user to sign in in the opened browser, then re-check
fama fill ep12 --root ~/Videos/episodes --platforms douyin,xiaohongshu,bilibili --dry-run --json
fama fill ep12 --root ~/Videos/episodes --platforms douyin,xiaohongshu,bilibili --hold --json
# → report per-platform step results; pages stay open for the user's review + Publish click
# after the user publishes and shares URLs:
echo '{"douyin":"https://…","bilibili":"https://…"}' \
  | fama links ep12 set --root ~/Videos/episodes --stdin --json
```

## Error recovery

- `validate` error "No video file" / missing covers → ask for the files;
  do not invent placeholders. Cover ratios: 4:3 （抖音/B站）, 3:4 （小红书/抖音）,
  16:9 (YouTube) — see plan issues per platform.
- Title/body over limit → shorten in `platforms.<id>` overrides, keep the
  shared copy intact; re-run `plan` to confirm.
- `fill` exit 5 → Playwright missing; give the install commands, don't
  retry blindly. `check-login` `logged_in: null` = unknown, trust the page.
- `fill` exit 6 with `status_key: "needs_human"` → platform presented a
  verification/risk challenge (`challenge.kind` / `challenge.detail`, redacted
  snapshot); do NOT retry automatically or attempt to bypass. Ask the user to
  complete it in the opened tab (or switch to `--browser chrome` if
  `kind == "browser_unsupported"`).
- Browser engine defaults to `camoucat` (`telemetry=False`, `identity=passthrough`,
  Python ≥ 3.11) and falls back automatically to `chrome` → `chromium` (never
  Microsoft Edge). Pacing defaults to `safe` (max 1 tab). Use `fama browser set
  --auto-resume on --accept-risk` ONLY when the user explicitly confirms the
  risk warning (default off).
- Fill step `fail` on a field → selector drift is possible on real
  logged-in pages; report which platform/field, leave the page open for
  manual completion, snapshots land in `~/.multi-platform-publisher/snapshots/`,
  and calibrated CSS selectors can be saved with `fama selectors set` into
  `~/.multi-platform-publisher/selectors.json`.
- Duplicate warning (links already recorded) → the episode may already be
  published there; confirm with the user before filling again.
- Error envelopes carry a stable `code` and a `hint` with the next action;
  follow the hint before improvising.
