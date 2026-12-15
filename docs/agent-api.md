# Agent integration surface

Fama / 朱雀 is usable headlessly by agents through three layers that
share one implementation:

| Layer | Entry | For |
|---|---|---|
| Python API | `publisher.agent_api` | scripts, skill code |
| MCP server | `fama mcp` (stdio; `python -m publisher.mcp_server` identical) | MCP-capable agents |
| CLI | `fama … --json` ([cli.md](cli.md)) | shell-driven agents |
| Agent skill | [skills/fama/SKILL.md](../skills/fama/SKILL.md) | skill-capable agents (cookbook over the CLI) |

Python API and MCP operations return the same envelope
(`docs/schemas/envelope.schema.json`):

```json
{"ok": true, "schema_version": "1", "operation": "plan",
 "data": {…}, "warnings": []}
{"ok": false, "schema_version": "1", "operation": "plan",
 "error": {"code": "episode_not_found", "message": "…", "details": {…}}}
```

## Operations

| Operation | MCP tool | Writes? | Notes |
|---|---|---|---|
| `platforms` | `fama_platforms` | no | 13 platforms, field schemas, limits |
| `doctor` | `fama_doctor` | no | preflight: Python/Playwright/ffprobe/root/profile |
| `scan` | `fama_scan` | no | episodes + readiness summary |
| `show` | `fama_show` | no | full episode detail: assets, metadata, links |
| `plan` | `fama_plan` | no | dry-run: resolved copy, steps, checks, links, next actions (`docs/schemas/plan.schema.json`) |
| `validate` | `fama_validate` | no | checklist only |
| `copy` | `fama_copy` | no | resolved copy bundles per platform |
| `batch_plan` | `fama_batch_plan` | no | readiness for every episode |
| `init` | `fama_init` | publish.json | scaffold episode folder + skeleton `publish.json` |
| `fill` | `fama_fill` | browser | **dry-run by default**; supports `browser`/`identity`/`pacing`/`cdp_url` overrides; never clicks Publish or solves CAPTCHAs (`needs_human` + `challenge`) |
| `check_login` | `fama_check_login` | browser | heuristic; `logged_in` may be `null` (unknown); optional browser overrides |
| `browser_status` | `fama_browser_status` | no | persisted browser settings, `effective_engine`, `fallback_reason`, Camoucat & Chrome status |
| `browser_set` | `fama_browser_set` | config.json | save `engine`, `identity`, `pacing`, loopback `cdp_url`, and opt-in `auto_resume` (requires `accept_risk=true` to enable) |
| `browser_install` | `fama_browser_install` | env | install Camoucat + fetch browser binary (Python ≥ 3.11; streams `notifications/progress`) |
| `links_get` / `links_set` | `fama_links_*` | links.json | merge or clear (`clear=[...]`) is idempotent |
| `set_override` | `fama_set_override` | publish.json | write, clear, or reset per-platform field overrides |
| `workspace_show` / `workspace_switch` | `fama_workspace_*` | config.json | show or switch workspace root (optional migration) |
| `selectors_get` / `selectors_set` | `fama_selectors_get` / `fama_selectors_set` | selectors.json | inspect or configure custom user CSS selectors |
| `selectors_snapshots` / `selectors_inspect` | `fama_selectors_snapshots` / `fama_selectors_inspect` | no | list failure snapshots & extract ranked safe selector candidates (publish actions excluded) |
| `selectors_test` | `fama_selectors_test` | browser | live-test selectors on upload page without clicking Publish |
| `history` | `fama_history` | no | past fill/login runs |

`publish.json` itself is described by `docs/schemas/publish.schema.json`,
so an agent can author episode metadata and validate it before writing.

## Safety contract

- **Fill only, never publish.** There is no publish operation in any
  layer; a human reviews the filled pages and clicks Publish.
- **Dry-run first.** `fill` defaults to `dry_run=True` in the API and
  the MCP tool schema. The CLI is explicit-command style: `fama fill`
  is real unless `--dry-run` is passed, so agents must dry-run first
  (the skill cookbook enforces this order).
- **Idempotency.** `links_set` merges, `set_override` overwrites the
  same keys, and `fill(idempotency_key=…)` records the run under
  `<root>/.multi-platform-publisher/agent-runs.json`; a retry with the
  same key returns the recorded result instead of re-filling
  (`force=True` overrides). Episodes that already have a published
  link produce a duplicate-publish warning in `plan`/`fill`.
- **No credentials.** Sign-in state lives only in the Playwright
  profile; agents never see passwords or cookies. `check_login`
  returns `null` when it cannot tell — never a fabricated verdict.
- **AI disclosure is opt-in.** Nothing in this layer sets declaration
  fields; they change only when a caller explicitly writes them via
  `set_override` / publish.json.
- **Zero challenge bypass.** Fama never solves or clicks through CAPTCHAs,
  sliders, Turnstile, Arkose, SMS/2FA, or QR prompts. On challenge detection
  that platform stops immediately with `status_key: "needs_human"` and
  `challenge: {kind, detail, snapshot}` (redacted). Optional
  `auto_resume_after_verify` defaults to `False`, cannot be enabled without
  explicit `accept_risk=True` (`risk_not_accepted`), cannot be turned on by
  per-run overrides, performs only passive read-only probes while waiting, and
  never auto-resumes on `rate_limit`, `account_restricted`, or
  `browser_unsupported`.
- **Browser privacy & fallback.** Default engine is `camoucat` with
  `telemetry=False` always, `identity="passthrough"` default (no proxy,
  geoip, or multi-account rotation; `rotate` warns about one-device-per-account
  risk control), and automatic fallback `camoucat` → `chrome` → `chromium`
  (never Microsoft Edge). Loopback-only `cdp_url` (`127.0.0.1`, `localhost`,
  `[::1]`) disconnects cleanly without closing user tabs.
- **Preflight media & quota checks.** `plan` and `fill` surface `media_probe`
  (size, duration, codec, filename limits) and `quota_guard` (active cooldown,
  failure bursts, 24h duplicate-fill alerts) warnings cleanly.
- **Stable error codes**: `root_missing`, `episode_not_found`,
  `unknown_platform`, `invalid_argument`, `fill_failed`,
  `already_filled`, `already_exists`, `risk_not_accepted`, `install_failed`.
  Unknown platform ids, unknown override fields, and non-loopback CDP URLs are
  errors, never silently dropped.

## Audit: what existed, what was missing, what was added

Existed before this layer (all reusable, none agent-shaped):

- `scan.scan_root` / `resolve_episode`, `validate.validate_episode`,
  `platforms.platform_readiness` / `derive_platform_result` /
  `public_platforms` — pure, JSON-friendly dicts.
- `engine` config/history/links/workspace migration,
  `metadata.load_meta` / `resolve_for_platform` /
  `save_platform_override`.
- `filler.run_real_fill` / `check_login` — blocking, run-dict based,
  resident browser session.
- HTTP API in `server.py` (localhost, UI-shaped, poll-based runs) and
  a minimal `__main__` (`serve` / `make-sample` / `check` /
  `check-login`, human text errors, no exit-code contract).

Gaps for agent use, and how they were closed here:

- No structured result/error contract → envelope + stable codes.
- No dry-run/plan operation distinct from fill → `plan` /
  `batch_plan` / `fill(dry_run=True)`.
- No idempotency → links merge semantics documented, fill
  idempotency keys with an on-disk record.
- No batch surface → `batch_plan` (+ `examples/agent/batch_check.py`
  exit-code gate for cron/CI).
- No preflight → `doctor`.
- No schemas → `docs/schemas/{envelope,plan,publish}.schema.json`.
- No MCP → stdlib JSON-RPC stdio server (`publisher/mcp_server.py`),
  25 tools with `ToolAnnotations`, protocol negotiation (`2024-11-05`
  through `2026-07-28`), and `notifications/progress` streaming for
  `fama_fill`, `fama_check_login`, `fama_selectors_test`, and
  `fama_browser_install` when `params._meta.progressToken` is supplied
  (`fama mcp`).

Remaining design bounds:

- **Watch mode** (`fama watch --json`): read-only NDJSON event stream
  (`snapshot`, `episode_added`, `episode_updated`, `episode_removed`);
  never auto-fills or auto-publishes.
- **Headless fill**: the browser is headed by design (human reviews
  and publishes). No headless mode is offered.
- **Multi-root / remote**: one local root per call; `web/` static assets
  are bundled inside the Python package (`publisher._web`) so
  `pip install . && fama serve` works from any directory outside a repo
  checkout.
- **Selector calibration**: offline snapshot inspection (`fama selectors inspect`),
  dry-run/write apply (`fama selectors apply [--write]`), live page probe
  (`fama selectors test` / `fama_selectors_test`), and local Web UI
  Settings calibration panel help tune `~/.multi-platform-publisher/selectors.json`
  on your signed-in pages without ever clicking or suggesting Publish.

## Examples

- `examples/agent/plan_episode.py` — doctor → scan → plan → dry-run
- `examples/agent/batch_check.py` — readiness gate with exit codes
- `examples/agent/mcp-config.json` — MCP client wiring
