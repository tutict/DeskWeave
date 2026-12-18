"""MCP server exposing DeskWeave runtime tools.

The gateway depends on the runtime but the runtime does not depend on the
gateway, so protocol handling stays decoupled from core business logic.

Extension point for future, side-effecting tools: every such tool must call
``runtime.execute(...)`` (which runs the permission layer) instead of touching
adapters or the database directly.

Argument handling is deliberately strict: the MCP SDK ignores unknown keys, and a
gateway that silently drops arguments is a security problem (a caller can believe
it asked for something it did not). :class:`StrictMCPServer` rejects undeclared
arguments *and* validates them against the tool's published JSON Schema before
dispatch.
"""

from __future__ import annotations

import json
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as JsonSchemaValidationError
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError as PydanticValidationError

from deskweave_contracts import CollectionRequest, DeskWeaveError, ValidationError
from deskweave_runtime import Runtime

from .attach import ControlApiRuntime

__version__ = "0.0.1"

INSTRUCTIONS = (
    "DeskWeave local runtime gateway. Tools report real runtime state and can start "
    "a reference-image collection. Confirming a selection is *not* exposed as a tool: "
    "a human must confirm it in the desktop UI, so an agent can never authorise its own "
    "Blender execution. Use get_reference_task to poll for the outcome."
)

#: Declared argument names per tool. Empty frozenset = the tool takes no arguments.
#: Keep this in sync with ``build_server``; a mismatch is caught by the tests.
TOOL_ARGUMENTS: dict[str, frozenset[str]] = {
    "list_adapters": frozenset(),
    "list_capabilities": frozenset(),
    "list_tasks": frozenset(),
    "collect_reference_images": frozenset({"query", "limit", "source"}),
    "get_reference_task": frozenset({"task_id"}),
    "list_active_plugins": frozenset(),
    "invoke_plugin": frozenset({"plugin_id", "payload"}),
}


class StrictMCPServer(MCPServer):
    """An :class:`MCPServer` that rejects arguments the tool did not declare."""

    def __init__(self, *args: Any, argument_specs: dict[str, frozenset[str]], **kwargs: Any):
        super().__init__(*args, **kwargs)
        self._argument_specs = argument_specs

    async def call_tool(self, name: str, arguments: dict[str, Any], context: Any = None) -> Any:
        declared = self._argument_specs.get(name)
        if declared is not None:
            unknown = sorted(set(arguments) - declared)
            if unknown:
                raise ToolError(f"tool {name!r} does not accept argument(s): {', '.join(unknown)}")
            schema = self._tool_input_schema(name)
            if schema:
                try:
                    Draft202012Validator(schema).validate(arguments)
                except JsonSchemaValidationError as exc:
                    raise ToolError(f"invalid arguments for tool {name!r}: {exc.message}") from exc
        return await super().call_tool(name, arguments, context)


class _GatewayRuntime:
    """Small async backend shared by a local Runtime and an attached client."""

    def __init__(self, runtime: Runtime | ControlApiRuntime) -> None:
        self._runtime = runtime
        if isinstance(runtime, ControlApiRuntime):
            self.list_adapters = runtime.list_adapters
            self.list_tasks = runtime.list_tasks
            self.start_collection = runtime.start_collection
            self.get_view = runtime.get_view
            self.list_plugins = runtime.list_plugins
            self.invoke_plugin = runtime.invoke_plugin
        else:
            self.list_adapters = runtime.list_adapters
            self.list_tasks = runtime.workflow.list_tasks
            self.start_collection = self._start_local_collection
            self.get_view = runtime.references.get_view
            self.list_plugins = runtime.plugins.list_plugins
            self.invoke_plugin = runtime.plugins.invoke

    async def _start_local_collection(self, request: CollectionRequest) -> Any:
        assert isinstance(self._runtime, Runtime)
        return await self._runtime.references.start_collection(request, owner_credential_id="agent")


def build_server(runtime: Runtime | ControlApiRuntime, *, name: str = "deskweave") -> MCPServer:
    """Build an :class:`MCPServer` bound to a local or attached backend."""
    backend = _GatewayRuntime(runtime)
    server = StrictMCPServer(
        name=name,
        version=__version__,
        instructions=INSTRUCTIONS,
        argument_specs=TOOL_ARGUMENTS,
    )

    @server.tool(
        name="list_adapters",
        description="List registered adapter descriptors.",
    )
    async def list_adapters() -> str:
        descriptors = await backend.list_adapters()
        return json.dumps([descriptor.model_dump(mode="json") for descriptor in descriptors])

    @server.tool(
        name="list_capabilities",
        description="List every capability offered by registered adapters.",
    )
    async def list_capabilities() -> str:
        descriptors = await backend.list_adapters()
        capabilities = [
            {"adapter_id": descriptor.adapter_id, **capability.model_dump(mode="json")}
            for descriptor in descriptors
            for capability in descriptor.capabilities
        ]
        return json.dumps(capabilities)

    @server.tool(
        name="list_tasks",
        description="List persisted workflow tasks.",
    )
    async def list_tasks() -> str:
        tasks = await backend.list_tasks()
        return json.dumps([task.model_dump(mode="json") for task in tasks])

    @server.tool(
        name="collect_reference_images",
        description=(
            "Start collecting reference images for a query. Returns immediately with a "
            "task id; the download and the human confirmation happen asynchronously. "
            "Poll get_reference_task for progress."
        ),
    )
    async def collect_reference_images(
        query: str,
        limit: int = 6,
        source: str | None = None,
    ) -> str:
        try:
            request = CollectionRequest.model_validate(
                {"query": query, "limit": limit, **({"source": source} if source else {})}
            )
        except PydanticValidationError as exc:
            # The tool's JSON Schema only checks JSON types; domain bounds
            # (non-empty query, limit range, known source) belong in the
            # structured payload so the session stays usable.
            return _failure(
                ValidationError(
                    "invalid collection request",
                    details={
                        "errors": [
                            {
                                "loc": [str(part) for part in error["loc"]],
                                "msg": error["msg"],
                                "type": error["type"],
                            }
                            for error in exc.errors()
                        ]
                    },
                )
            )
        try:
            task = await backend.start_collection(request)
        except DeskWeaveError as exc:
            return _failure(exc)
        return json.dumps(
            {
                "ok": True,
                "task_id": task.task_id,
                "status": task.status.value,
                "query": request.query,
                "limit": request.limit,
                "source": request.source.value,
                "message": (
                    "Collection started. Poll get_reference_task until the status is "
                    "waiting_for_confirmation, then ask the user to confirm in DeskWeave."
                ),
            }
        )

    @server.tool(
        name="get_reference_task",
        description=(
            "Return one reference task with its candidate artifact ids, per-candidate "
            "failures and the execution outcome. Contains no filesystem paths."
        ),
    )
    async def get_reference_task(task_id: str) -> str:
        try:
            view = await backend.get_view(task_id)
        except DeskWeaveError as exc:
            return _failure(exc)
        return json.dumps(_view_payload(view))

    @server.tool(
        name="list_active_plugins",
        description=(
            "List plugins that are installed and inspectable. "
            "Only the desktop can approve or activate them."
        ),
    )
    async def list_active_plugins() -> str:
        try:
            payload = await backend.list_plugins()
        except DeskWeaveError as exc:
            return _failure(exc)
        return json.dumps(payload)

    @server.tool(
        name="invoke_plugin",
        description=(
            "Invoke a plugin that the user approved and activated in this DeskWeave session."
        ),
    )
    async def invoke_plugin(plugin_id: str, payload: dict[str, Any]) -> str:
        try:
            result = await backend.invoke_plugin(plugin_id, payload)
        except DeskWeaveError as exc:
            return _failure(exc)
        return json.dumps(result)

    return server


def _view_payload(view: Any) -> dict[str, Any]:
    """Serialise a task view for an agent: ids and metadata, never paths."""
    task = view.task
    result = task.result or {}
    return {
        "ok": task.status.value in {"waiting_for_confirmation", "succeeded"},
        "task_id": task.task_id,
        "status": task.status.value,
        "query": result.get("query"),
        "candidates": [
            {
                "artifact_id": artifact.artifact_id,
                "title": artifact.metadata.title,
                "media_type": artifact.media_type,
                "width": artifact.metadata.width,
                "height": artifact.metadata.height,
                "source_page": artifact.metadata.source_page,
            }
            for artifact in view.artifacts
        ],
        "failures": result.get("failures", []),
        "confirmation": result.get("confirmation"),
        "execution": _public_execution(result.get("execution")),
        "error": task.error.model_dump(mode="json") if task.error else None,
        "awaiting_user_confirmation": task.status.value == "waiting_for_confirmation",
    }


def _public_execution(execution: Any) -> dict[str, Any] | None:
    """Strip absolute paths from the execution summary before it leaves the process."""
    if not isinstance(execution, dict):
        return None
    public = {key: value for key, value in execution.items() if key not in {"blend_file"}}
    return public


def _failure(error: Any) -> str:
    info = error.to_info()
    return json.dumps({"ok": False, "error": info.model_dump(mode="json")})


async def run_on_streams(server: MCPServer, read_stream: Any, write_stream: Any) -> None:
    """Run ``server`` on an arbitrary pair of MCP streams.

    This mirrors the SDK's stdio runner and lets the gateway be embedded on a
    custom transport (used by the in-memory protocol tests).
    """
    lowlevel = server._lowlevel_server
    await lowlevel.run(read_stream, write_stream, lowlevel.create_initialization_options())


__all__ = ["INSTRUCTIONS", "TOOL_ARGUMENTS", "StrictMCPServer", "build_server", "run_on_streams"]
