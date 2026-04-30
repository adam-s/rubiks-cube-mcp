# MCP Server Best Practices

Research notes for building a high-quality, shareable MCP server for the Rubik's Cube project. Sourced from Anthropic's official MCP docs, the `modelcontextprotocol` GitHub org, and community guidance (as of 2026-04).

## SDK & Scaffolding

**Recommendation:** Python (FastMCP) — better fit for algorithm-heavy solver logic and integrates cleanly with the existing Python cube code at `/Users/adamsohn/Projects/rubiks-cube`.

- Python SDK: https://github.com/modelcontextprotocol/python-sdk
- Scaffold: https://github.com/modelcontextprotocol/create-python-server
- TypeScript SDK (alternative, better for UI/event-driven): https://github.com/modelcontextprotocol/typescript-sdk

Suggested layout:

```
src/mcp_rubiks_cube/
├── __init__.py
├── __main__.py
└── server.py
```

## Tool Design Principles

Reference: https://modelcontextprotocol.io/docs/learn/server-concepts.md

- **Naming:** snake_case, action-verb (`solve_cube`, `rotate_face`, `get_state`, `scramble`).
- **Descriptions:** Write *for LLM consumption*. Specify *when to use*, *when NOT to use*, and what the output contains. Vague descriptions are the #1 cause of tool misuse.
- **Input schema:** Strict JSON Schema with per-field descriptions; include realistic examples.
- **Idempotency:** Deterministic output for identical inputs; accept client-generated request IDs for deduplication (models may retry).
- **Error handling:** Use JSON-RPC 2.0's two-level model.
  - Protocol errors only for server crashes — never leak stack traces.
  - Tool errors return `"isError": true` in the result so the LLM can recover.
  - Example:
    ```json
    { "type": "text", "text": "Cube configuration invalid: position out of bounds", "isError": true }
    ```

## Tools vs Resources vs Prompts

- **Tools** (model-controlled actions): `solve_cube`, `rotate_face`, `scramble`, `get_state`.
- **Resources** (passive read-only context): `rubiks://algorithms`, `rubiks://notation-guide`, `rubiks://solver-guide`.
- **Prompts** (user-invoked templates): skip unless we want curated solve-and-explain workflows.

## Transport

- **stdio** by default — most secure, restricts access to the MCP client. Preferred for local/shared servers.
- **Streamable HTTP** only for remote/hosted servers (April 2026 added OAuth 2.1 with incremental scope consent).
- **Avoid SSE** — deprecated across the ecosystem.
- **stdio gotcha:** never write logs to stdout (corrupts JSON-RPC). Log to stderr or files.

## Testing (three-layer pyramid)

1. **Unit:** FastMCP in-memory `Client` — exercise tool logic directly.
2. **Integration:** pytest + MCP protocol fixtures in `conftest.py`.
3. **E2E:** MCP Inspector — `npx @modelcontextprotocol/inspector` (UI at http://localhost:6274). Also has a scriptable CLI.

Inspector repo: https://github.com/modelcontextprotocol/inspector

## Packaging & Distribution

- Standard `pyproject.toml`; publish to PyPI as `mcp-rubiks-cube`.
- Users invoke via `uvx mcp-rubiks-cube` (no install required).
- Claude Desktop config example for the README:

  ```json
  {
    "mcpServers": {
      "rubiks-cube": {
        "command": "uvx",
        "args": ["mcp-rubiks-cube"]
      }
    }
  }
  ```

- Register in the MCP Registry: https://modelcontextprotocol.io/registry/quickstart.md
  - Use `mcp-name: io.github.adamsohn/rubiks-cube` in README metadata.

## Security & Safety

Reference: https://modelcontextprotocol.io/docs/tutorials/security/security_best_practices.md

- Non-deterministic session IDs (UUIDs), never sequential.
- Scope minimization — expose only necessary tools; progressive elevation for privileged ops.
- Block SSRF if the server makes HTTP calls (private IPs, metadata endpoints).
- Strict JSON-Schema validation on every tool input.
- No `shell=True` in subprocess calls. Validate any external input.
- Log anomalies securely; never expose stack traces to the model.

## README Checklist ("feels polished")

1. One-liner + use cases
2. Installation (`uvx mcp-rubiks-cube`) + local dev setup
3. Copy-paste `claude_desktop_config.json` snippet
4. Table of tools with description + example input/output
5. Worked examples per tool (scrambled state → solve sequence; include edge cases)
6. Development & testing (MCP Inspector instructions)
7. Security notes — what the server accesses and its limits

Reference servers worth studying: **filesystem**, **git**, **everything** in https://github.com/modelcontextprotocol/servers

## Cube-Specific Gotchas

- Validate cube state (dimensions, sticker counts, legal coloring) before solving — invalid input otherwise silently fails.
- Implement timeouts and progress reporting for expensive solves.
- Return new state objects rather than mutating inputs — required for idempotency.
- If the tool surface grows large, consider the code-execution pattern (agent loads tool defs on demand) to preserve token budget: https://www.anthropic.com/engineering/code-execution-with-mcp

## Key Links

- Docs index: https://modelcontextprotocol.io/llms.txt
- Build-a-server tutorial: https://modelcontextprotocol.io/docs/develop/build-server
- Server concepts: https://modelcontextprotocol.io/docs/learn/server-concepts.md
- Security best practices: https://modelcontextprotocol.io/docs/tutorials/security/security_best_practices.md
- Claude Desktop integration: https://modelcontextprotocol.io/docs/develop/connect-local-servers.md
- Python SDK: https://github.com/modelcontextprotocol/python-sdk
- Create scaffold: https://github.com/modelcontextprotocol/create-python-server
- MCP Inspector: https://github.com/modelcontextprotocol/inspector
- Registry publishing: https://modelcontextprotocol.io/registry/quickstart.md
- Reference servers: https://github.com/modelcontextprotocol/servers
- Code execution with MCP: https://www.anthropic.com/engineering/code-execution-with-mcp
