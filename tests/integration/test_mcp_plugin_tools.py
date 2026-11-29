"""MCP plugin inspection and invocation stay behind the desktop decisions."""

from __future__ import annotations

import json

import anyio
from mcp import ClientSession
from mcp.shared.memory import create_client_server_memory_streams

from deskweave_mcp_gateway import build_server, run_on_streams
from deskweave_runtime import Runtime
from support.wasm_plugins import EXAMPLE_DIR


async def _session(runtime: Runtime):
    server = build_server(runtime)
    streams = create_client_server_memory_streams()
    return server, streams


async def test_mcp_lists_and_invokes_only_a_plugin_the_desktop_activated(
    runtime: Runtime,
) -> None:
    await runtime.plugins.import_directory(EXAMPLE_DIR)
    await runtime.plugins.approve("reference-metadata", ["reference.metadata.validate"])

    server, stream_context = await _session(runtime)
    async with stream_context as (client_streams, server_streams):
        client_read, client_write = client_streams
        server_read, server_write = server_streams
        async with anyio.create_task_group() as group:
            group.start_soon(run_on_streams, server, server_read, server_write)
            async with ClientSession(client_read, client_write) as session:
                await session.initialize()
                names = {tool.name for tool in (await session.list_tools()).tools}
                assert {"list_active_plugins", "invoke_plugin"}.issubset(names)

                before = await session.call_tool("list_active_plugins", {})
                assert (
                    json.loads(before.content[0].text)["plugins"][0]["active_this_session"] is False
                )

                refused = await session.call_tool(
                    "invoke_plugin", {"plugin_id": "reference-metadata", "payload": {"images": []}}
                )
                refused_payload = json.loads(refused.content[0].text)
                assert refused_payload["ok"] is False
                assert refused_payload["error"]["code"] == "plugin_not_approved"
            group.cancel_scope.cancel()
