# Agent MCP Runtime Attach Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Make the default stdio `deskweave-mcp` gateway attach to the running desktop Runtime with durable Agent task ownership and Control API authorization.

**Architecture:** The desktop Runtime remains the only owner of adapters, tasks, and artifacts. `RuntimeService` authenticates UI and Agent credentials, applies scope and task reach, persists the Agent credential id with each task, and restores ownership on startup. The MCP process either attaches through `runtime.json` and authenticated HTTP or, only with `--standalone`, constructs a separate Runtime in `DESKWEAVE_MCP_DATA_DIR`.

**Tech Stack:** Python 3.12, Pydantic, stdlib `http.server` and `urllib.request`, SQLite migrations, MCP Python SDK, pytest/pytest-asyncio, uv workspace.

**Spec:** `docs/decisions/0018-agent-mcp-runtime-attach.md`

## Global Constraints

- `DESKWEAVE_AGENT_TOKEN` is read from the environment, hidden from repr, and never written to state, logs, SQLite, or MCP stdout.
- The default MCP mode attaches to the shared desktop Runtime and never silently falls back to standalone mode.
- Discovery accepts only loopback host plus port 1–65535 from `runtime.json`; the file URL is ignored.
- Agent scopes are exactly `runtime:read`, `tasks:read`, `tasks:create`, and `artifacts:read`; Agent task reach is own-task only.
- UI task reach remains all tasks; legacy NULL-owner tasks remain UI-only.
- SQLite migration version 3 adds nullable `owner_credential_id` plus an owner index; public task payloads never include that field.
- MCP exposes exactly five tools: `list_adapters`, `list_capabilities`, `list_tasks`, `collect_reference_images`, and `get_reference_task`.
- `--standalone` is explicit and uses an isolated `DESKWEAVE_MCP_DATA_DIR`, default `.deskweave-mcp`.

---

### Task 1: Establish environment and config contracts

**Files:**
- Modify: `runtime/src/deskweave_runtime/config.py`
- Modify: `runtime/src/deskweave_runtime/service/__main__.py`
- Modify: `tests/unit/test_config.py`
- Test: `tests/integration/test_mcp_stdio.py`

**Interfaces:**
- Produces `RuntimeConfig.agent_token: str | None` and explicit CLI mode parsing for default attach vs `--standalone`.

- [x] **Step 1: Write failing tests** for missing, blank, and valid `DESKWEAVE_AGENT_TOKEN`; assert `repr(config)` and validation errors do not contain the token.
- [x] **Step 2: Run the focused tests** with `uv run pytest tests/unit/test_config.py -q`; verify the new assertions fail for the missing implementation.
- [x] **Step 3: Implement minimal config and CLI parsing**. Preserve existing token generation behavior for the UI and pass `agent_token` into the desktop `RuntimeService` from its environment.
- [x] **Step 4: Run focused config and CLI tests** and verify they pass with no token printed to stdout/stderr.
- [x] **Step 5: Include the completed task in the reviewed implementation commit**.

### Task 2: Finish SQLite v3 ownership persistence

**Files:**
- Modify: `runtime/src/deskweave_runtime/persistence/migrations.py`
- Modify: `runtime/src/deskweave_runtime/persistence/repositories.py`
- Modify: `runtime/src/deskweave_runtime/workflow/engine.py`
- Modify: `runtime/src/deskweave_runtime/references/service.py`
- Modify: `tests/unit/test_persistence.py`

**Interfaces:**
- `TaskRepository.create(task, *, owner_credential_id=None) -> TaskRecord`
- `TaskRepository.list_owned_ids(owner_credential_id: str) -> list[str]`
- `WorkflowEngine.create_task(run_id, name, *, owner_credential_id=None) -> TaskRecord`
- `ReferenceService.start_collection(request, *, owner_credential_id=None) -> TaskRecord`

- [x] **Step 1: Add failing migration and repository tests** for v2→v3, NULL legacy owners, owner index, and owner-filtered queries.
- [x] **Step 2: Run** `uv run pytest tests/unit/test_persistence.py -q`; verify the owner column/index and owner-filter assertions fail.
- [x] **Step 3: Implement migration, insert, query, and workflow plumbing** without adding ownership to public Pydantic payloads.
- [x] **Step 4: Run** `uv run pytest tests/unit/test_persistence.py tests/unit/test_workflow.py -q`; verify all pass.
- [x] **Step 5: Include the completed task in the reviewed implementation commit**.

### Task 3: Complete Control API identity, scope, and reach enforcement

**Files:**
- Modify: `runtime/src/deskweave_runtime/service/auth.py`
- Modify: `runtime/src/deskweave_runtime/service/app.py`
- Modify: `runtime/src/deskweave_runtime/service/__init__.py`
- Modify: `runtime/src/deskweave_runtime/service/__main__.py`
- Modify: `tests/integration/test_service_authorization.py`
- Modify: `tests/integration/test_service_api.py`

**Interfaces:**
- `RuntimeService(..., agent_token=None, credentials=None, routes=ROUTE_TABLE)`
- `RuntimeService.start()` restores persisted Agent task ids before serving requests.
- Authenticated task creation records the stable `credential_id` before returning 202.

- [x] **Step 1: Add failing integration tests** for Agent A/B isolation, UI all-task visibility, legacy-task denial, immediate post-202 visibility, and restart restoration.
- [x] **Step 2: Run** `uv run pytest tests/integration/test_service_authorization.py tests/integration/test_service_api.py -q`; confirm failures identify missing behavior rather than test setup errors.
- [x] **Step 3: Implement the smallest route/context changes** that pass the tests: credential identity in `CallContext`, owner filtering after route matching, persisted ownership on POST, and startup registry restoration.
- [x] **Step 4: Run the focused authorization suite**, then run `uv run ruff check runtime tests/integration/test_service_authorization.py tests/integration/test_service_api.py`.
- [x] **Step 5: Include the completed task in the reviewed implementation commit**.

### Task 4: Implement safe attach discovery and async Control API client

**Files:**
- Create/modify: `packages/mcp-gateway/src/deskweave_mcp_gateway/attach.py`
- Modify: `packages/mcp-gateway/pyproject.toml`
- Modify: `tests/unit/test_mcp_attach.py`
- Create/modify: `tests/integration/test_mcp_attach_client.py`

**Interfaces:**
- `discover_runtime_url(data_dir: str | Path) -> str`
- `connect_to_runtime(data_dir: str | Path, token: str | None) -> ControlApiRuntime`
- `ControlApiRuntime.list_adapters()`, `.list_tasks()`, `.start_collection()`, `.get_view()` are async and map API error envelopes to `RuntimeApiError`.

- [x] **Step 1: Add failing discovery/attach tests** for missing state, malformed JSON, non-loopback host, invalid ports, ignored URL, missing/blank token, bad token, redirects, and valid attach.
- [x] **Step 2: Run** `uv run pytest tests/unit/test_mcp_attach.py tests/integration/test_mcp_attach_client.py -q`; verify the new cases fail.
- [x] **Step 3: Implement loopback discovery, redirect refusal, bearer auth, startup `/adapters` verification, and async `to_thread` request mapping.
- [x] **Step 4: Run the focused attach suites and inspect captured stdout/stderr** to ensure the token never appears.
- [x] **Step 5: Include the completed task in the reviewed implementation commit**.

### Task 5: Map the five MCP tools to attached or standalone backends

**Files:**
- Modify: `packages/mcp-gateway/src/deskweave_mcp_gateway/server.py`
- Modify: `packages/mcp-gateway/src/deskweave_mcp_gateway/__main__.py`
- Modify: `packages/mcp-gateway/src/deskweave_mcp_gateway/__init__.py`
- Modify: `tests/integration/test_mcp_protocol.py`
- Modify: `tests/integration/test_mcp_reference_tools.py`
- Modify: `tests/integration/test_mcp_stdio.py`
- Create/modify: `tests/integration/test_mcp_attach_client.py`

**Interfaces:**
- `build_server(runtime: Runtime | ControlApiRuntime, *, name="deskweave") -> MCPServer`
- Five tool names and their existing JSON return formats remain stable.

- [x] **Step 1: Add failing protocol tests** asserting the exact five-tool inventory, real Control API routing for all five tools, and rejection of `runtime_health` / `cancel_reference_task`.
- [x] **Step 2: Run** `uv run pytest tests/integration/test_mcp_protocol.py tests/integration/test_mcp_reference_tools.py tests/integration/test_mcp_stdio.py -q`; confirm the adapter type and tool routing failures.
- [x] **Step 3: Implement a narrow backend protocol** shared by the local Runtime and attached HTTP client; pass `credential_id="agent"` through the standalone local backend and preserve all public JSON shapes.
- [x] **Step 4: Add explicit `--standalone` startup** with `DESKWEAVE_MCP_DATA_DIR` (default `.deskweave-mcp`) and fail-fast attach startup in the default path.
- [x] **Step 5: Run** `uv run pytest tests/integration/test_mcp_protocol.py tests/integration/test_mcp_reference_tools.py tests/integration/test_mcp_stdio.py -q` and `uv run ruff format --check packages/mcp-gateway tests/integration/test_mcp_protocol.py tests/integration/test_mcp_reference_tools.py tests/integration/test_mcp_stdio.py`.
- [x] **Step 6: Include the completed task in the reviewed implementation commit**.

### Task 6: Update documentation and environment guidance

**Files:**
- Modify: `docs/decisions/0003-mcp-gateway-boundary.md`
- Modify: `docs/development/getting-started.md`
- Modify: `README.md`
- Modify: `README.zh-CN.md`
- Modify: `.env.example`
- Modify: `packages/mcp-gateway/README.md`

**Interfaces:**
- Documentation names the shared absolute `DESKWEAVE_DATA_DIR`, `DESKWEAVE_AGENT_TOKEN`, and explicit standalone path consistently.

- [x] **Step 1: Search for stale standalone guidance** with `rg -n "separate directory|独立数据目录|runtime_health|cancel_reference_task|DESKWEAVE_AGENT_TOKEN" README* docs packages/mcp-gateway .env.example`.
- [x] **Step 2: Update docs** to describe attach-first behavior, shared state, Agent limits, and standalone isolation.
- [x] **Step 3: Re-run the search** and verify no old default-mode instructions remain.
- [x] **Step 4: Include the completed task in the reviewed implementation commit**.

### Task 7: Full verification and requirement audit

**Files:**
- Modify only files required by failing verification.

- [x] **Step 1: Run** `uv run ruff check .`.
- [x] **Step 2: Run** `uv run ruff format --check .`.
- [x] **Step 3: Run** `uv run pytest -q`.
- [x] **Step 4: Run** `git diff --check` and inspect `git diff --stat` plus all changed tests.
- [x] **Step 5: Walk the ADR requirements line by line**: credentials secrecy, endpoint validation, attach failure, migration, owner persistence, A/B isolation, UI visibility, restart recovery, five-tool stdio mapping, explicit standalone, and docs.
- [x] **Step 6: Include verification-only fixes in the reviewed implementation commit** and rerun the failed command.
