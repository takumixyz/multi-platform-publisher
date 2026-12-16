"""MCP server (stdio, JSON-RPC 2.0, stdlib only).

Exposes the agent_api operations as MCP tools so any MCP-capable
agent can drive Fama/朱雀 directly:

    python -m publisher.mcp_server

Wire it into an MCP client config, e.g.:

    {"mcpServers": {"fama": {"command": "python",
                             "args": ["-m", "publisher.mcp_server"],
                             "cwd": "/path/to/multi-platform-publisher"}}}

Safety: the fill tool is dry-run by default and never clicks
Publish; a real fill only prepares forms in the resident browser
for a human to review. No credentials are handled here — sign-in
state lives in the Playwright profile, managed by the human.

Protocol: initialize / notifications/initialized / ping /
tools/list / tools/call + notifications/progress (when the request
carries params._meta.progressToken). Tool definitions carry MCP
ToolAnnotations and results carry agent_api envelopes plus
structuredContent.
"""
from __future__ import annotations

import json
import sys
import threading

from . import __version__ as SERVER_VERSION, agent_api

SERVER_NAME = "fama"
# Versions we can speak; we echo the client's when it is one of these.
SUPPORTED_PROTOCOLS = (
    "2026-07-28",
    "2025-11-25",
    "2025-06-18",
    "2025-03-26",
    "2024-11-05",
)
DEFAULT_PROTOCOL = "2024-11-05"

_ROOT = {"type": "string",
         "description": "Workspace root folder (episodes root). "
                        "Defaults to the configured root."}
_EPISODE = {"type": "string", "default": ".",
            "description": "Episode id (folder name relative to root; "
                           "'.' = root itself)."}
_PLATFORMS = {"type": "array", "items": {"type": "string"},
              "description": "Platform ids (douyin, xiaohongshu, "
                             "shipinhao, bilibili, kuaishou, weibo, "
                             "zhihu, xigua, youtube, tiktok, x, "
                             "instagram, facebook). Omit for defaults."}
_LANG = {"type": "string", "enum": ["en", "zh"], "default": "en"}

_RO_LOCAL = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
_RO_WEB = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": True,
}
_IDEMPOTENT_LOCAL = {
    "readOnlyHint": False,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
_NON_IDEMPOTENT_WEB = {
    "readOnlyHint": False,
    "destructiveHint": False,
    "idempotentHint": False,
    "openWorldHint": True,
}
_IDEMPOTENT_WEB = {
    "readOnlyHint": False,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": True,
}
_PROGRESS_OPERATIONS = {"fill", "check_login", "selectors_test", "browser_install"}

_ENGINE_ENUM = ["camoucat", "chrome", "chromium", "cdp"]
_IDENTITY_ENUM = ["passthrough", "pinned", "rotate"]
_PACING_ENUM = ["safe", "normal", "fast"]
_BROWSER_OVERRIDE = {
    "oneOf": [
        {"type": "string", "enum": _ENGINE_ENUM},
        {
            "type": "object",
            "properties": {
                "engine": {"type": "string", "enum": _ENGINE_ENUM},
                "identity": {"type": "string", "enum": _IDENTITY_ENUM},
                "pacing": {"type": "string", "enum": _PACING_ENUM},
                "cdp_url": {"type": "string"},
                "auto_resume": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
    ],
    "description": "Optional browser override: engine name or "
                   "{engine, identity, pacing, cdp_url}. "
                   "Per-run auto_resume may only be false (cannot enable).",
}
_IDENTITY_PROP = {
    "type": "string",
    "enum": _IDENTITY_ENUM,
    "description": "Camoucat identity mode (default: passthrough; "
                   "'rotate' may trigger device-churn risk control).",
}
_PACING_PROP = {
    "type": "string",
    "enum": _PACING_ENUM,
    "description": "Fill pacing profile (safe=1, normal=2, fast=3 max concurrency).",
}
_CDP_URL_PROP = {
    "type": "string",
    "description": "Loopback CDP endpoint (127.0.0.1, localhost, or [::1]) when engine is cdp.",
}


def _tool(name, description, properties, required=(), *, annotations=None):
    obj = {"name": name, "description": description,
           "inputSchema": {"type": "object", "properties": properties,
                           "required": list(required),
                           "additionalProperties": False}}
    if annotations is not None:
        obj["annotations"] = dict(annotations)
    return obj


TOOLS = [
    _tool("fama_platforms",
          "List the 13 supported platforms with field schemas, "
          "limits, cover ratios and upload URLs.",
          {"lang": _LANG},
          annotations=_RO_LOCAL),
    _tool("fama_doctor",
          "Environment preflight: Python, Playwright, ffprobe, "
          "config root, browser profile. Read-only.",
          {"root": _ROOT, "lang": _LANG},
          annotations=_RO_LOCAL),
    _tool("fama_scan",
          "List episodes in the workspace root with per-platform "
          "readiness summary.",
          {"root": _ROOT, "lang": _LANG,
           "with_readiness": {"type": "boolean", "default": True}},
          annotations=_RO_LOCAL),
    _tool("fama_show",
          "Show full detail for one episode: assets, parsed metadata, and links.",
          {"root": _ROOT, "episode_id": _EPISODE, "lang": _LANG},
          annotations=_RO_LOCAL),
    _tool("fama_plan",
          "Dry-run plan for one episode: resolved copy per platform, "
          "step readiness, validation checks, existing links, next "
          "actions. Reads only.",
          {"root": _ROOT, "episode_id": _EPISODE,
           "platform_ids": _PLATFORMS, "lang": _LANG},
          annotations=_RO_LOCAL),
    _tool("fama_validate",
          "Validation checklist for one episode (video, covers, "
          "lengths, schedule, duplicate-publish guard).",
          {"root": _ROOT, "episode_id": _EPISODE,
           "platform_ids": _PLATFORMS, "lang": _LANG},
          annotations=_RO_LOCAL),
    _tool("fama_copy",
          "Resolved copy bundles (title, description, tags, fields, plain text) per platform.",
          {"root": _ROOT, "episode_id": _EPISODE,
           "platform_ids": _PLATFORMS, "lang": _LANG},
          annotations=_RO_LOCAL),
    _tool("fama_batch_plan",
          "Readiness summary for every episode in the root.",
          {"root": _ROOT, "platform_ids": _PLATFORMS, "lang": _LANG},
          annotations=_RO_LOCAL),
    _tool("fama_init",
          "Scaffold an episode folder with an empty publish.json skeleton "
          "(refuses overwrite unless force=true).",
          {"path": {"type": "string", "description": "Episode folder path"},
           "title": {"type": "string", "default": ""},
           "force": {"type": "boolean", "default": False}},
          required=("path",),
          annotations=_IDEMPOTENT_LOCAL),
    _tool("fama_fill",
          "Fill upload forms. DRY-RUN BY DEFAULT: returns the plan "
          "and touches nothing. Set dry_run=false to really fill; "
          "pages stay open and a human reviews and clicks Publish "
          "(this tool never publishes and never solves CAPTCHAs; "
          "challenges pause with status_key='needs_human'). Pass "
          "idempotency_key to make retries safe.",
          {"root": _ROOT, "episode_id": _EPISODE,
           "platform_ids": _PLATFORMS, "lang": _LANG,
           "dry_run": {"type": "boolean", "default": True},
           "parallel": {"type": "boolean", "default": True},
           "idempotency_key": {"type": "string"},
           "force": {"type": "boolean", "default": False},
           "browser": _BROWSER_OVERRIDE,
           "identity": _IDENTITY_PROP,
           "pacing": _PACING_PROP,
           "cdp_url": _CDP_URL_PROP,
           "auto_resume": {
               "type": "boolean",
               "description": "Optional per-run override (false only; enabling requires fama_browser_set with accept_risk=true).",
           }},
          annotations=_NON_IDEMPOTENT_WEB),
    _tool("fama_check_login",
          "Heuristic sign-in check per platform (opens upload pages "
          "in the resident browser). logged_in may be null = unknown.",
          {"platform_ids": _PLATFORMS, "lang": _LANG,
           "browser": _BROWSER_OVERRIDE,
           "identity": _IDENTITY_PROP,
           "pacing": _PACING_PROP,
           "cdp_url": _CDP_URL_PROP},
          annotations=_RO_WEB),
    _tool("fama_browser_status",
          "Show persisted browser engine settings (engine, identity, pacing, "
          "cdp_url, auto_resume), effective engine after fallback, Camoucat "
          "installation status, and Chrome availability. Read-only.",
          {"lang": _LANG},
          annotations=_RO_LOCAL),
    _tool("fama_browser_set",
          "Update browser engine settings (engine, identity, pacing, "
          "loopback cdp_url, auto_resume). Enabling auto_resume=true "
          "requires accept_risk=true (recommended to keep off).",
          {"engine": {"type": "string", "enum": _ENGINE_ENUM,
                      "description": "Browser engine (camoucat default, chrome, chromium, cdp)."},
           "identity": _IDENTITY_PROP,
           "pacing": _PACING_PROP,
           "cdp_url": _CDP_URL_PROP,
           "auto_resume": {"type": "boolean",
                           "description": "Auto-resume after manual verification (default false; enabling requires accept_risk=true)."},
           "accept_risk": {"type": "boolean", "default": False,
                           "description": "Explicitly acknowledge platform risk warning when setting auto_resume=true."},
           "lang": _LANG},
          annotations=_IDEMPOTENT_LOCAL),
    _tool("fama_browser_install",
          "Install Camoucat Python package and fetch its browser binary "
          "(requires Python >= 3.11). Streams progress notifications when "
          "progressToken is supplied.",
          {"target": {"type": "string", "enum": ["camoucat"],
                      "default": "camoucat",
                      "description": "Browser engine target to install (camoucat)."},
           "python_exe": {"type": "string",
                          "description": "Optional Python >= 3.11 executable path."}},
          annotations=_IDEMPOTENT_WEB),
    _tool("fama_links_get",
          "Published links recorded for an episode.",
          {"root": _ROOT, "episode_id": _EPISODE},
          annotations=_RO_LOCAL),
    _tool("fama_links_set",
          "Merge or clear published links in the episode's links.json "
          "(idempotent).",
          {"root": _ROOT, "episode_id": _EPISODE,
           "links": {"type": "object",
                     "additionalProperties": {"type": "string"},
                     "description": "{platform_id: url}"},
           "clear": {"type": "array", "items": {"type": "string"},
                     "description": "Platform ids to remove from links.json"}},
          annotations=_IDEMPOTENT_LOCAL),
    _tool("fama_set_override",
          "Write, clear, or reset per-platform field overrides in publish.json "
          "(platforms.<id>), e.g. a shorter title for one platform.",
          {"root": _ROOT, "episode_id": _EPISODE,
           "platform_id": {"type": "string"},
           "values": {"type": "object"},
           "clear": {"type": "array", "items": {"type": "string"}},
           "reset": {"type": "boolean", "default": False},
           "lang": _LANG},
          required=("platform_id",),
          annotations=_IDEMPOTENT_LOCAL),
    _tool("fama_workspace_show",
          "Show current workspace root folder and episode count.",
          {"root": _ROOT},
          annotations=_RO_LOCAL),
    _tool("fama_workspace_switch",
          "Switch workspace root folder, optionally migrating episodes and history.",
          {"path": {"type": "string", "description": "New workspace root folder"},
           "migrate": {"type": "boolean", "default": True}},
          required=("path",),
          annotations=_IDEMPOTENT_LOCAL),
    _tool("fama_selectors_get",
          "Inspect custom user selector overrides and built-in selectors.",
          {"platform_id": {"type": "string",
                           "description": "Optional platform id"}},
          annotations=_RO_LOCAL),
    _tool("fama_selectors_set",
          "Save, clear, or reset custom user selector overrides in selectors.json.",
          {"platform_id": {"type": "string"},
           "selectors": {"type": "object",
                         "description": "{step_key: [css_selector, ...]}"},
           "clear": {"type": "array", "items": {"type": "string"}},
           "reset": {"type": "boolean", "default": False}},
          required=("platform_id",),
          annotations=_IDEMPOTENT_LOCAL),
    _tool("fama_selectors_snapshots",
          "List saved Playwright failure snapshots available for selector calibration.",
          {"platform_id": {"type": "string",
                           "description": "Optional platform id"}},
          annotations=_RO_LOCAL),
    _tool("fama_selectors_inspect",
          "Inspect a failure snapshot or HTML markup and suggest ranked safe CSS selectors "
          "(never suggests Publish or Submit buttons).",
          {"snapshot": {"type": "string",
                        "description": "Snapshot filename or HTML file path"},
           "html": {"type": "string",
                    "description": "Raw HTML markup to inspect instead of a file"},
           "platform_id": {"type": "string",
                           "description": "Optional platform id"},
           "step_key": {"type": "string",
                        "description": "Optional step key filter"}},
          annotations=_RO_LOCAL),
    _tool("fama_selectors_test",
          "Live-test configured & built-in selectors on a platform upload page "
          "(never clicks Publish).",
          {"platform_id": {"type": "string"},
           "step_keys": {"type": "array", "items": {"type": "string"}},
           "lang": _LANG},
          required=("platform_id",),
          annotations=_RO_WEB),
    _tool("fama_history",
          "Recent fill/login runs recorded under the root.",
          {"root": _ROOT, "limit": {"type": "integer", "default": 20}},
          annotations=_RO_LOCAL),
]

_TOOL_TO_OPERATION = {t["name"]: t["name"].removeprefix("fama_")
                      for t in TOOLS}


def _make_progress_reporter(token, notify):
    prog_lock = threading.Lock()
    last_val = [-1.0]

    def report(done, total=None, message=""):
        try:
            val = float(done)
        except (TypeError, ValueError):
            return
        with prog_lock:
            if val <= last_val[0]:
                val = last_val[0] + 1.0
            last_val[0] = val
        out_val = int(val) if val.is_integer() else val
        params = {"progressToken": token, "progress": out_val}
        if total is not None:
            try:
                t_val = float(total)
                params["total"] = int(t_val) if t_val.is_integer() else t_val
            except (TypeError, ValueError):
                pass
        if message:
            params["message"] = str(message)
        notify({
            "jsonrpc": "2.0",
            "method": "notifications/progress",
            "params": params,
        })

    return report


def handle_message(msg: dict, notify=None):
    """One JSON-RPC message -> response dict, or None for
    notifications. Pure function when notify is omitted; unit-testable
    without stdio."""
    if not isinstance(msg, dict):
        return _rpc_error(None, -32600, "Invalid Request")
    method = msg.get("method", "")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "initialize":
        requested = params.get("protocolVersion")
        version = requested if requested in SUPPORTED_PROTOCOLS \
            else DEFAULT_PROTOCOL
        return _rpc_result(msg_id, {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": (
                "Fama fills video upload forms on 13 platforms from a "
                "local episode folder. Start with fama_doctor and "
                "fama_browser_status, then fama_scan / fama_plan. "
                "fama_fill is dry-run by default, never clicks Publish, "
                "and never solves CAPTCHAs (challenges pause with "
                "status_key='needs_human' for human intervention)."),
        })
    if method.startswith("notifications/"):
        return None
    if method == "ping":
        return _rpc_result(msg_id, {})
    if method == "tools/list":
        return _rpc_result(msg_id, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name", "")
        raw_args = params.get("arguments") or {}
        operation = _TOOL_TO_OPERATION.get(name)
        if operation is None:
            return _rpc_error(msg_id, -32602, f"Unknown tool: {name}")
        if not isinstance(raw_args, dict):
            return _rpc_error(msg_id, -32602, "arguments must be an object")
        arguments = {k: v for k, v in raw_args.items() if k != "_on_progress"}
        meta = params.get("_meta")
        token = meta.get("progressToken") if isinstance(meta, dict) else None
        valid_token = isinstance(token, (str, int)) and not isinstance(token, bool)
        if valid_token and callable(notify) and operation in _PROGRESS_OPERATIONS:
            arguments["_on_progress"] = _make_progress_reporter(token, notify)
        envelope = agent_api.call(operation, **arguments)
        return _rpc_result(msg_id, {
            "content": [{"type": "text",
                         "text": json.dumps(envelope, ensure_ascii=False)}],
            "structuredContent": envelope,
            "isError": not envelope.get("ok", False),
        })
    if msg_id is None:
        return None
    return _rpc_error(msg_id, -32601, f"Method not found: {method}")


def _rpc_result(msg_id, result):
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _rpc_error(msg_id, code, message):
    return {"jsonrpc": "2.0", "id": msg_id,
            "error": {"code": code, "message": message}}


def serve(stdin=None, stdout=None) -> int:
    """Newline-delimited JSON-RPC over stdio (MCP stdio transport)."""
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    write_lock = threading.Lock()

    def write_msg(payload: dict) -> None:
        line_out = json.dumps(payload, ensure_ascii=False) + "\n"
        with write_lock:
            stdout.write(line_out)
            stdout.flush()

    try:
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                write_msg(_rpc_error(None, -32700, "Parse error"))
                continue
            response = handle_message(msg, notify=write_msg)
            if response is not None:
                write_msg(response)
    finally:
        filler_mod = sys.modules.get("publisher.filler")
        if filler_mod is not None:
            sess = getattr(filler_mod, "SESSION", None)
            if sess is not None and callable(getattr(sess, "close", None)):
                try:
                    sess.close()
                except Exception:
                    pass
    return 0


def main(argv=None) -> int:
    from .cli import _configure_utf8_stdio
    _configure_utf8_stdio()
    return serve()


if __name__ == "__main__":
    raise SystemExit(main())
