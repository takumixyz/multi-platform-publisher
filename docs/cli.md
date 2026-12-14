# Fama CLI — agent contract

`fama` is the command-line interface to Fama / 朱雀. It is designed
for agents first and humans second: stable JSON, meaningful exit
codes, no prompts in machine mode. It fills upload forms; it never
clicks Publish.

Install (from a checkout): `pip install .` gives `fama` (alias
`multi-platform-publisher`). Without installing:
`python -m publisher <command>` is identical.

Other agent surfaces over the same implementation: the MCP server
(`fama mcp`, [agent-api.md](agent-api.md)), the Python API
(`publisher.agent_api`), and the installable agent skill
([skills/fama/SKILL.md](../skills/fama/SKILL.md)). The CLI envelope
(`fama.<command>/v1`) and the agent_api/MCP envelope
(`schema_version: "1"`, `docs/schemas/envelope.schema.json`) are two
versioned shapes over the same operations; field meanings match where
they overlap.

## JSON envelope

Every command accepts `--json` (before or after the subcommand) and
then prints exactly one JSON object to stdout, nothing else:

```json
{"ok": true, "command": "plan", "schema": "fama.plan/v1", "data": {…}}
{"ok": false, "command": "plan", "schema": "fama.error/v1",
 "error": {"code": "unknown_platform", "message": "…", "hint": "…"}}
```

Keys are sorted; platforms always appear in registry order
(douyin, xiaohongshu, shipinhao, bilibili, kuaishou, weibo, zhihu,
xigua, youtube, tiktok, x, instagram, facebook). Run
`fama schema --json` or `fama schema <command> --json` for the
shape of each `data` payload. Schemas are versioned (`/v1`);
additive fields may appear, existing fields keep their meaning.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success (validate: no errors; plan: all ready; check-login: all signed in) |
| 1 | generic/internal error |
| 2 | usage error (bad platform id, bad pair, invalid stdin JSON) |
| 3 | not found (episode, workspace root, config key) |
| 4 | validation: validate errors, plan not fully ready, signed-out/unknown login, migration rejected |
| 5 | environment: Playwright missing, doctor unhealthy |
| 6 | fill finished with failed platforms |

## Commands

| Command | Purpose |
|---|---|
| `fama platforms [id] [--fields]` | 13 platforms: limits, covers, upload URL; `--fields` adds field schemas |
| `fama scan [root]` | episodes in a workspace root |
| `fama show <episode>` | episode assets + metadata + links |
| `fama validate <episode> [--platforms a,b\|--all]` | file/metadata checks |
| `fama plan <episode> [--platforms …\|--all]` | readiness + per-step fill plan |
| `fama copy <episode> [--platforms …\|--all]` | resolved copy bundle per platform (title/body/tags/fields/plain text) |
| `fama batch-plan [root] [--platforms …\|--all]` | readiness summary across all episodes in root |
| `fama override <episode> <platform> [k=v …] [--stdin] [--clear k] [--reset]` | write or clear per-platform overrides in `publish.json` |
| `fama fill <episode> [--platforms …\|--all] [--dry-run] [--serial] [--hold] [--idempotency-key K] [--force]` | fill forms in a real browser; never publishes |
| `fama links <episode> get` | published links |
| `fama links <episode> set [platform=url …] [--stdin] [--clear id]` | record/clear published links |
| `fama check-login [--platforms …\|--all]` | heuristic sign-in state (`logged_in: true/false/null`) |
| `fama workspace show\|switch <dir> [--no-migrate]\|migrate <from> <to>` | workspace root management |
| `fama config show\|get <k>\|set <k> <v> [--stdin]\|unset <k>` | tool config |
| `fama history [--limit N]` | recent fill/links runs under workspace root |
| `fama selectors get [platform] \| set <platform> … \| snapshots [platform] \| inspect <html_path> \| test <platform> \| apply <platform> <html_path> [--write]` | inspect, live-test, or calibrate custom user selectors (`selectors.json`) |
| `fama watch [root] [--interval S] [--once] [--max-events N]` | read-only NDJSON episode/readiness change stream (never auto-fills) |
| `fama doctor` | environment diagnostics |
| `fama schema [command]` | output schemas |
| `fama init <dir> [--title T] [--force]` | scaffold episode folder + publish.json (never overwrites without `--force`) |
| `fama mcp` | MCP server on stdio for MCP-capable agents (no envelope; JSON-RPC 2.0, see [agent-api.md](agent-api.md)) |
| `fama serve [--port] [--root] [--no-open] [--parent-stdin]` | local Web UI (supports `--port 0` and sidecar stdin EOF shutdown) |
| `fama make-sample [dir]` | generate sample episode data |
| `fama check <episode>` | legacy alias of `validate` |

Common flags: `--json`, `--lang en|zh` (label language, default
`en`), `--root <dir>` (default: saved config root),
`--platforms a,b` or `--all` (default: douyin, xiaohongshu,
shipinhao, bilibili, youtube).

An `<episode>` argument is a folder path, an episode id under
`--root` (as listed by `scan`), or `-` to read it from stdin.

## Agent workflow

```bash
fama doctor --json
fama workspace switch ~/videos --json          # migrate defaults on, like the UI
fama scan --json                                # pick an episode id
fama plan ep01 --all --json                     # exit 4 = fix issues first
fama fill ep01 --platforms bilibili,youtube --dry-run --json
fama fill ep01 --platforms bilibili,youtube --hold --json   # real fill
# …the human reviews each page and clicks Publish themselves…
echo '{"bilibili":"https://www.bilibili.com/video/BV…"}' \
  | fama links ep01 set --stdin --json
```

Notes for agents:

- No prompts in `--json` mode or when stdin/stdout is not a TTY.
- Real `fill` opens a headed browser with the saved profile.
  Without `--hold`, pages close when the process exits
  (`data.pages_close_on_exit` says so); with `--hold` the process
  waits for Enter/EOF on stdin, so run it in a background session
  and end stdin after the human has published.
- `check-login` is heuristic; `logged_in: null` means unknown
  (including Playwright missing, exit 5). Never treat null as
  signed in.
- AI/content-declaration fields are optional and unset by default;
  the CLI never sets them unless the episode metadata does.
- `workspace switch` copies (never moves) previous workspace data
  by default, matching the UI's default-checked migration option;
  pass `--no-migrate` to switch only. Conflicts are skipped and
  reported, never overwritten.
- Errors carry a stable `code` and a `hint` with the next action.
  Even argument/parser errors in `--json` mode emit a single `fama.error/v1`
  envelope with exit code `2`. `FAMA_DEBUG=1` re-raises tracebacks for debugging.
- Real `fill` supports `--idempotency-key <key>` (deduplicates retries unless
  `--force` is passed) and honors user selector overrides stored in
  `~/.multi-platform-publisher/selectors.json` (`fama selectors`) ahead of
  built-in `selectors`.
- Selector calibration never suggests Publish/Submit controls:
  `fama selectors inspect <snapshot>` parses HTML offline, `fama selectors apply --write`
  writes top ranked safe candidates, and `fama selectors test <platform>` probes
  the signed-in upload page (requires Playwright, exit 5 if missing).
- `fama watch [root] --json` streams one `fama.watch/v1` NDJSON envelope per
  event (`snapshot`, `episode_added`, `episode_updated`, `episode_removed`) and
  never triggers browser fills.
