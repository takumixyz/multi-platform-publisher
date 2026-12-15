# AGENTS.md — Fama / 朱雀 for AI agents

You are an AI agent and someone wants a video prepared for multiple
platforms （抖音/小红书/视频号/B站/快手/微博/知乎/西瓜/YouTube/TikTok/X/
Instagram/Facebook). This repo gives you three ways to drive it.

## Start here

**Read [`skills/fama/SKILL.md`](skills/fama/SKILL.md) and follow it.**
It is the full cookbook: setup, commands, episode folder convention,
per-platform fields/limits (`skills/fama/references/`), end-to-end
example, error recovery. If your harness has a skills directory, copy
`skills/fama/` into it (e.g. `~/.claude/skills/` for Claude Code,
`~/.codex/skills/` for Codex) so it loads automatically next time.

## Surfaces

- **CLI** (what the skill drives): `pip install .` → `fama … --json`
  (alias `multi-platform-publisher`; `python -m publisher` is identical
  without installing). One JSON envelope on stdout, exit codes 0–6, no
  prompts in machine mode. Contract: [docs/cli.md](docs/cli.md).
  Real form filling needs Playwright:
  `pip install playwright && playwright install chromium`.
  No CLI available? The skill bundles a fallback wrapper:
  `FAMA_HOME=<repo root> python3 skills/fama/scripts/fama.py doctor`.
- **MCP**: `fama mcp` (stdio, 25 tools with `ToolAnnotations` and
  `notifications/progress`, fill dry-run by default).
  Config: `{"mcpServers": {"fama": {"command": "fama", "args": ["mcp"]}}}`.
  Details: [docs/agent-api.md](docs/agent-api.md).
- **Python API**: `publisher.agent_api` — same operations, structured
  envelopes. Schemas in `docs/schemas/`, examples in `examples/agent/`.
- Useful CLI commands include `scan`, `plan`, `batch-plan`, `override`,
  `copy`, `fill`, `browser`, `links`, `selectors`, `watch`, and `history`
  (see [docs/cli.md](docs/cli.md)).
- **Browser engine**: defaults to `camoucat` (`telemetry=False`,
  `identity=passthrough`, requires Python ≥ 3.11) with automatic fallback
  `chrome` → `chromium` (never Microsoft Edge). Check/configure with
  `fama browser status|set|install`; pacing defaults to `safe` (max 1 tab).

## Hard rules (non-negotiable)

- **Fill only, never publish.** Never click Publish or schedule-confirm
  on any platform, never claim something was published. Filled pages
  stay open; the user reviews and publishes themselves.
- **Zero CAPTCHA/challenge bypass.** Never solve, click through, or retry
  CAPTCHAs, sliders, SMS, 2FA, QR, Turnstile, or Arkose. When a platform hits
  a challenge (`status_key: "needs_human"`), hand off to the user to resolve
  manually in the opened browser tab. Optional `auto_resume_after_verify`
  defaults off and requires explicit user risk acceptance (`--accept-risk` /
  `accept_risk=true`).
- **AI disclosure is opt-in.** `declarations.ai_generated` /
  `declaration` / `ai_label` default off/unset. Set them only when the
  user explicitly asks; never pre-check, never nag, never block on it.
- **Login belongs to the user.** They sign in themselves (QR/OAuth) in
  the browser profile Fama opens. Never ask for, store, or type
  passwords or verification codes.
- Dry-run before real fill (`fama fill … --dry-run --json`), show the
  user the plan, real-fill only after they confirm platforms.
- Automating uploads may violate some platforms' terms of service; the
  user is responsible for their accounts and content.

## Quick check

```bash
fama doctor --json
fama scan ~/videos --json
fama plan ep01 --root ~/videos --all --json
```
