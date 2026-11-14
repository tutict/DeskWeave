# deskweave-mcp-gateway

The MCP (Model Context Protocol) boundary for DeskWeave. Agents such as Codex
connect here; the default gateway attaches to the already-running desktop
Runtime through its authenticated loopback Control API.

The gateway exposes five tools:

- `list_adapters` — registered adapter descriptors.
- `list_capabilities` — flattened capability list.
- `list_tasks` — tasks visible to the Agent credential.
- `collect_reference_images` — start an asynchronous collection.
- `get_reference_task` — poll a task and its candidate artifacts.

Rules enforced by design:

- internal Python objects are never returned to the agent, only JSON;
- logs go to **stderr**, never stdout, so the stdio protocol stream stays clean;
- in the default attached mode, every tool calls the existing Control API, so
  Runtime scopes and task reach are authoritative;
- the Agent cannot confirm, cancel, open, preview, or shut down Runtime state;
- `--standalone` is explicit and uses `DESKWEAVE_MCP_DATA_DIR` (default
  `.deskweave-mcp`) for isolated development.
