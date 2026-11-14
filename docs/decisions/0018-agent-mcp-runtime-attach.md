# ADR 0018 — Agent MCP attaches to the desktop Runtime

- **Status:** accepted
- **Date:** 2026-11-14
- **Phase:** 2.7 (desktop Runtime attach)
- **Supersedes:** the standalone-data-directory guidance in ADR 0003
- **Extends:** ADR 0004 (local process communication), ADR 0005 (SQLite persistence), and ADR 0010 (Runtime token storage)

## Context

The desktop Runtime already owns the adapter registry, workflow tasks, and artifact store. A default `deskweave-mcp` process that constructs a second Runtime cannot observe the desktop session, cannot share task ownership reliably, and can accidentally create a second local state directory. The MCP boundary must attach to the running desktop process while keeping agent privileges narrower than the UI's privileges.

The local control API is the authority for authentication, route scopes, task reach, and artifact access. The MCP process must therefore remain a protocol adapter: it discovers the desktop endpoint, authenticates with the Agent credential, and maps five tools to the existing API.

## Decision 1 — fixed identities and environment credentials

`RuntimeConfig` reads `DESKWEAVE_AGENT_TOKEN` into `agent_token: str | None` with `repr=False`. The desktop Runtime and the MCP process read the same environment value. The Agent token is never accepted as a command-line argument and is never persisted to `runtime.json`, SQLite, logs, or MCP stdout. The existing UI token remains the Runtime API credential with all scopes.

The stable internal Agent identity is `credential_id="agent"`. Task ownership stores this identifier, never the token string. Replacing the token while preserving the identity leaves existing Agent tasks readable after a Runtime restart.

## Decision 2 — MCP attaches through a trusted local discovery flow

The default MCP command reads `<DESKWEAVE_DATA_DIR>/runtime.json`. It accepts only a valid loopback IP address and an integer port from 1 through 65535, then constructs `http://<loopback>:<port>` itself. It ignores any URL field in the state file and refuses missing, malformed, non-loopback, or unusable state.

Before serving MCP traffic, the gateway sends an authenticated `GET /adapters`. Missing or blank `DESKWEAVE_AGENT_TOKEN`, connection failure, or a 401 response is a startup error. The default path never falls back to an independent Runtime. Redirects are rejected so the Agent token cannot leave the local endpoint.

`--standalone` is the explicit development and isolation mode. It creates a separate Runtime using `DESKWEAVE_MCP_DATA_DIR`, defaulting to `.deskweave-mcp`, and must not reuse the desktop data directory.

## Decision 3 — Control API owns scopes and task reach

The UI credential has every existing scope and `TaskReach.ALL`. The Agent credential has exactly `runtime:read`, `tasks:read`, `tasks:create`, and `artifacts:read`, with `TaskReach.OWN`. The Agent cannot inspect diagnostics/events, confirm or cancel tasks, open or preview artifact bytes, or shut down the Runtime.

All route decisions follow the same order: authenticate, match route syntax, check method, check scope, check task/artifact instance reach, then execute. A UI request can still read all tasks, including tasks created by Agents and legacy tasks. A legacy task with `owner_credential_id IS NULL` is visible only to the UI. An Agent reading another Agent's task receives a permission denial.

## Decision 4 — durable task ownership

SQLite migration version 3 adds nullable `task.owner_credential_id` and an index ordered by owner, creation time, and task id. Existing rows remain NULL. `POST /tasks` passes the authenticated credential id into task creation and persists it before returning HTTP 202. Responses continue to use the existing public task and reference-view schemas and never expose the owner column.

When `RuntimeService.start()` opens the database, it restores the Agent-owned task ids into the in-memory visibility registry. This makes direct task reads and list responses correct immediately after startup. The registration of a newly-created task occurs before the 202 response is sent.

## Decision 5 — MCP tool surface

The stdio server exposes exactly `list_adapters`, `list_capabilities`, `list_tasks`, `collect_reference_images`, and `get_reference_task`. Each tool calls the attached Control API asynchronously and preserves the existing JSON return shapes. `runtime_health` and `cancel_reference_task` are not exposed. Agent confirmation remains a UI action.

## Local trust boundary and limits

The state file is a discovery hint, not an endpoint authority. Loopback binding prevents network exposure, the Agent token limits the caller, and the Control API remains the single authorization layer. A local process that can modify the shared data directory or read the environment can still impersonate the Agent; this ADR does not claim OS-level secret isolation.

## Consequences

- The desktop UI and MCP share tasks, artifacts, adapter state, and SQLite migrations.
- Agent task visibility survives Runtime restarts and token rotation for the same credential identity.
- A missing or broken desktop Runtime is an explicit MCP startup failure.
- Standalone MCP remains available for development, but only through an explicit flag and a separate data directory.
- Existing clients of the public task and reference-view payloads do not receive a new ownership field.
