"""Streamable HTTP MCP on /mcp: the same 14 actions as POST /api/tools/{name}, for a hosted voice agent (Mazed).

The hosted agent owns the voice; this server owns every decision. Each tool result is the JSON
of call_tool, `say` included, so the agent speaks only what the server decided.

Optional auth: set MCP_TOKEN in the environment; then a request needs
`Authorization: Bearer <MCP_TOKEN>` or `?token=<MCP_TOKEN>` in the URL.
"""

from __future__ import annotations

import hmac
import json
import os
from typing import Any
from urllib.parse import parse_qs

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings

from app.executor import ExecutorBusy
from app.logs import log
from app.tools import TOOL_SPECS, call_tool

TOOLS = [
    types.Tool(name=spec["name"], description=spec["description"], input_schema=spec["parameters"])
    for spec in TOOL_SPECS
]


async def _list_tools(_ctx, _params) -> types.ListToolsResult:
    return types.ListToolsResult(tools=TOOLS)


async def _call_tool(_ctx, params: types.CallToolRequestParams) -> types.CallToolResult:
    args: dict[str, Any] = dict(params.arguments or {})
    try:
        result = await call_tool(params.name, args)
        is_error = "error" in result
    except ExecutorBusy as exc:
        result = {"say": "I'm still busy with the previous action. One moment.", "error": str(exc)}
        is_error = True
    log.info("mcp", "mcp.call", params.name, name=params.name, args=args, say=result.get("say"))
    text = json.dumps(result, ensure_ascii=False, default=str)
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=text)],
        structured_content=result,
        is_error=is_error,
    )


server = Server(
    "lehrling",
    version="1.0",
    instructions="Call the matching tool before any action and say only its `say` field.",
    on_list_tools=_list_tools,
    on_call_tool=_call_tool,
)

# Stateless + JSON responses: every POST is self-contained, which suits a tunnel and a hosted client.
# Host checks are off because the public tunnel host changes; MCP_TOKEN is the gate instead.
session_manager = StreamableHTTPSessionManager(
    app=server,
    stateless=True,
    json_response=True,
    security_settings=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


def _authorized(scope) -> bool:
    token = os.getenv("MCP_TOKEN", "").strip()
    if not token:
        return True
    headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
    auth = headers.get("authorization", "")
    given = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    if not given:
        given = (parse_qs(scope.get("query_string", b"").decode("latin-1")).get("token") or [""])[0]
    return hmac.compare_digest(given.encode(), token.encode())


async def _handle(scope, receive, send) -> None:
    if not _authorized(scope):
        body = b'{"error":"unauthorized"}'
        await send({"type": "http.response.start", "status": 401,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})
        return
    await session_manager.handle_request(scope, receive, send)


class _MCPApp:
    """An ASGI object, not a function, so Starlette's Route passes scope/receive/send through as-is."""

    async def __call__(self, scope, receive, send) -> None:
        await _handle(scope, receive, send)


mcp_asgi = _MCPApp()
