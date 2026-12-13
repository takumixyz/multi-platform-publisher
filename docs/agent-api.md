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
| `plan` | `fama_plan` | no | dry-run: resolved copy, steps, checks, links, next actions (`docs/schemas/plan.schema.json`) |
| `validate` | `fama_validate` | no | checklist only |
| `batch_plan` | `fama_batch_plan` | no | readiness for every episode |
| `fill` | `fama_fill` | browser | **dry-run by default**; real fill never clicks Publish |
| `check_login` | `fama_check_login` | browser | heuristic; `logged_in` may be `null` (unknown) |
| `links_get` / `links_set` | `fama_links_*` | links.json | merge is idempotent |
| `set_override` | `fama_set_override` | publish.json | per-platform field overrides |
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
- **Stable error codes**: `root_missing`, `episode_not_found`,
  `unknown_platform`, `invalid_argument`, `fill_failed`,
  `already_filled`. Unknown platform ids are errors, never silently
  dropped.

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
  12 tools, no new dependencies, wired as `fama mcp`.

Still missing / deliberately not done:

- **Watch mode** (react to new episode folders): not implemented.
  Agents can poll `scan`/`batch_plan` cheaply; a filesystem watcher
  would need a daemon lifecycle decision first.
- **Async fill with progress streaming**: fill blocks until done
  (resident browser, pages stay open). The HTTP layer already has
  poll-based runs; an MCP progress-notification variant is possible
  but unbuilt.
- **Headless fill**: the browser is headed by design (human reviews
  and publishes). No headless mode is offered.
- **Multi-root / remote**: one local root per call; no network API
  beyond the localhost UI server.
- **Selector calibration** remains first-use, per platform, on the
  user's signed-in pages; fill reports skipped/failed steps honestly
  with snapshot paths in the log.

## Examples

- `examples/agent/plan_episode.py` — doctor → scan → plan → dry-run
- `examples/agent/batch_check.py` — readiness gate with exit codes
- `examples/agent/mcp-config.json` — MCP client wiring
