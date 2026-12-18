# Voice via Mazed MCP (no LiveKit)

Mazed's hosted agent holds the voice; Lehrling's server makes every decision.
`/mcp` on the same FastAPI app is a streamable HTTP MCP server (stateless, JSON responses)
exposing the 14 actions of `app/tools.py` with the descriptions from `TOOL_SPECS`.
Each tool result is the JSON of `call_tool`; the agent speaks only its `say` field.

- `/ws/voice`, Grok and `VOICE_PROVIDER` are untouched; this is an extra path.
- Optional gate: `MCP_TOKEN` in `.env` → `Authorization: Bearer <token>` or `https://<host>/mcp?token=<token>`.
- Public URL: `cloudflared tunnel --url http://localhost:8000` → `https://<random>.trycloudflare.com/mcp`.
  The tunnel exposes the whole app (including `/api/tools/*` and the UI), not only `/mcp`.

Check:

    curl -s -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
      localhost:8000/mcp -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
