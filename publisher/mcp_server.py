"""MCP server (stdio, JSON-RPC 2.0, stdlib only).

Exposes the agent_api operations as MCP tools so any MCP-capable
agent can drive Fama/朱雀 directly:

    python -m publisher.mcp_server

Wire it into an MCP client config, e.g.:

    {"mcpServers": {"fama": {"command": "python",
                             "args": ["-m", "publisher.mcp_server"],
                             "cwd": "/path/to/onefish-publisher"}}}

Safety: the fill tool is dry-run by default and never clicks
Publish; a real fill only prepares forms in the resident browser
for a human to review. No credentials are handled here — sign-in
state lives in the Playwright profile, managed by the human.

Protocol: initialize / notifications/initialized / ping /
tools/list / tools/call. Tool results carry the agent_api envelope
as JSON text plus structuredContent.
"""
from __future__ import annotations

import json
import sys

from . import agent_api

SERVER_NAME = "fama"
SERVER_VERSION = "1.2.0"
# Versions we can speak; we echo the client's when it is one of these.
SUPPORTED_PROTOCOLS = ("2025-03-26", "2024-11-05")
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


def _tool(name, description, properties, required=()):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties,
                            "required": list(required),
                            "additionalProperties": False}}


TOOLS = [
    _tool("fama_platforms",
          "List the 13 supported platforms with field schemas, "
          "limits, cover ratios and upload URLs.",
          {"lang": _LANG}),
    _tool("fama_doctor",
          "Environment preflight: Python, Playwright, ffprobe, "
          "config root, browser profile. Read-only.",
          {"root": _ROOT, "lang": _LANG}),
    _tool("fama_scan",
          "List episodes in the workspace root with per-platform "
          "readiness summary.",
          {"root": _ROOT, "lang": _LANG,
           "with_readiness": {"type": "boolean", "default": True}}),
    _tool("fama_plan",
          "Dry-run plan for one episode: resolved copy per platform, "
          "step readiness, validation checks, existing links, next "
          "actions. Reads only.",
          {"root": _ROOT, "episode_id": _EPISODE,
           "platform_ids": _PLATFORMS, "lang": _LANG}),
    _tool("fama_validate",
          "Validation checklist for one episode (video, covers, "
          "lengths, schedule, duplicate-publish guard).",
          {"root": _ROOT, "episode_id": _EPISODE,
           "platform_ids": _PLATFORMS, "lang": _LANG}),
    _tool("fama_batch_plan",
          "Readiness summary for every episode in the root.",
          {"root": _ROOT, "platform_ids": _PLATFORMS, "lang": _LANG}),
    _tool("fama_fill",
          "Fill upload forms. DRY-RUN BY DEFAULT: returns the plan "
          "and touches nothing. Set dry_run=false to really fill; "
          "pages stay open and a human reviews and clicks Publish "
          "(this tool never publishes). Pass idempotency_key to "
          "make retries safe.",
          {"root": _ROOT, "episode_id": _EPISODE,
           "platform_ids": _PLATFORMS, "lang": _LANG,
           "dry_run": {"type": "boolean", "default": True},
           "parallel": {"type": "boolean", "default": True},
           "idempotency_key": {"type": "string"},
           "force": {"type": "boolean", "default": False}}),
    _tool("fama_check_login",
          "Heuristic sign-in check per platform (opens upload pages "
          "in the resident browser). logged_in may be null = unknown.",
          {"platform_ids": _PLATFORMS, "lang": _LANG}),
    _tool("fama_links_get",
          "Published links recorded for an episode.",
          {"root": _ROOT, "episode_id": _EPISODE}),
    _tool("fama_links_set",
          "Merge published links into the episode's links.json "
          "(idempotent).",
          {"root": _ROOT, "episode_id": _EPISODE,
           "links": {"type": "object",
                     "additionalProperties": {"type": "string"},
                     "description": "{platform_id: url}"}},
          required=("links",)),
    _tool("fama_set_override",
          "Write per-platform field overrides to publish.json "
          "(platforms.<id>), e.g. a shorter title for one platform.",
          {"root": _ROOT, "episode_id": _EPISODE,
           "platform_id": {"type": "string"},
           "values": {"type": "object"}, "lang": _LANG},
          required=("platform_id", "values")),
    _tool("fama_history",
          "Recent fill/login runs recorded under the root.",
          {"root": _ROOT, "limit": {"type": "integer", "default": 20}}),
]

_TOOL_TO_OPERATION = {t["name"]: t["name"].removeprefix("fama_")
                      for t in TOOLS}


def handle_message(msg: dict):
    """One JSON-RPC message -> response dict, or None for
    notifications. Pure function; unit-testable without stdio."""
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
                "local episode folder. Start with fama_doctor, then "
                "fama_scan / fama_plan. fama_fill is dry-run by "
                "default and never clicks Publish; a human reviews "
                "the filled pages and publishes."),
        })
    if method.startswith("notifications/"):
        return None
    if method == "ping":
        return _rpc_result(msg_id, {})
    if method == "tools/list":
        return _rpc_result(msg_id, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name", "")
        arguments = params.get("arguments") or {}
        operation = _TOOL_TO_OPERATION.get(name)
        if operation is None:
            return _rpc_error(msg_id, -32602, f"Unknown tool: {name}")
        if not isinstance(arguments, dict):
            return _rpc_error(msg_id, -32602, "arguments must be an object")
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
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            response = _rpc_error(None, -32700, "Parse error")
            stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            stdout.flush()
            continue
        response = handle_message(msg)
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0


def main(argv=None) -> int:
    return serve()


if __name__ == "__main__":
    raise SystemExit(main())
