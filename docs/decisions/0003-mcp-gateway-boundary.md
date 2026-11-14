# ADR 0003 — MCP as the agent integration boundary

- **Status:** accepted
- **Date:** 2026-10-19
- **Phase:** 2.7 (revised 2026-11-14 for desktop Runtime attach)
- **Extends:** ADR 0004 (local process communication)
- **Detailed attach decision:** [ADR 0018](0018-agent-mcp-runtime-attach.md)

## Context

An agent must be able to inspect DeskWeave and start reference collection while
the desktop Runtime remains the single owner of adapters, tasks, artifacts and
SQLite state. A second Runtime inside the MCP process would split state and
would bypass the desktop task-ownership model.

## Options considered

| Option | Pros | Cons |
| --- | --- | --- |
| **stdio MCP attached to the desktop Runtime** | Standard agent transport; one authoritative Runtime; Control API remains the permission boundary | Requires local state-file discovery and a configured Agent credential |
| Standalone stdio Runtime by default | No discovery step | Duplicates state and cannot share desktop tasks or artifacts |
| MCP over Streamable HTTP | Multiple clients | Adds another authenticated network surface and protocol lifecycle |
| Custom JSON-RPC over the control API | Reuses the existing port | Not MCP-compatible; every agent needs a bespoke adapter |
| Import the Runtime as a library in the agent process | Simple call path | Removes the process and authorization boundary |

## Decision

Ship `deskweave-mcp` over stdio. By default it reads the shared
`DESKWEAVE_DATA_DIR/runtime.json`, validates the loopback host and port, builds
the endpoint itself, and authenticates with `DESKWEAVE_AGENT_TOKEN` by calling
`GET /adapters` before the MCP handshake. The gateway exposes exactly five
tools:

- `list_adapters`
- `list_capabilities`
- `list_tasks`
- `collect_reference_images`
- `get_reference_task`

The gateway never exposes Runtime health diagnostics, task confirmation,
cancellation, artifact previews, artifact opening, or Runtime shutdown. The
desktop UI confirms tasks and owns all privileged actions through the same
Control API.

`--standalone` remains an explicit development mode. It creates a separate
Runtime under `DESKWEAVE_MCP_DATA_DIR` (default `.deskweave-mcp`) and never
silently activates when attach discovery or authentication fails.

## Consequences

- The desktop and MCP processes share task and artifact state.
- Task ownership is enforced by the Runtime's UI/Agent credentials and survives
  Runtime restarts for the stable Agent identity.
- Missing state, invalid discovery data, unavailable Runtime and authentication
  failures are visible MCP startup errors.
- stdio keeps the agent transport local; all logs go to stderr and stdout stays
  reserved for MCP frames.
- Agents poll `get_reference_task`; there is no server push requirement in this
  tool set.

## Revisit if

- Agents need remote or multi-client streaming, or
- the five-tool surface needs a capability that cannot be represented through
  the existing Control API authorization table.
