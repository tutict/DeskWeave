"""The stdio MCP gateway attaches through the scoped desktop Control API."""

from __future__ import annotations

import json

import anyio
import pytest
from mcp import ClientSession
from mcp.shared.memory import create_client_server_memory_streams

from deskweave_contracts import CollectionRequest
from deskweave_mcp_gateway import build_server, run_on_streams
from deskweave_mcp_gateway.attach import GatewayAttachError, connect_to_runtime
from deskweave_runtime import Runtime, RuntimeConfig
from deskweave_runtime.service import RuntimeService
from support.doubles import candidates, install_fakes

UI_TOKEN = "ui-token-for-mcp-attach-tests"
AGENT_TOKEN = "agent-token-for-mcp-attach-tests"


async def test_attached_mcp_uses_agent_scopes_and_shared_runtime(
    config: RuntimeConfig,
) -> None:
    runtime = await Runtime.create(config)
    await runtime.start()
    browser, _, _ = await install_fakes(runtime)
    browser.candidates = candidates(1)
    service = RuntimeService(
        runtime, token=UI_TOKEN, agent_token=AGENT_TOKEN, host=config.host, port=0
    )
    await service.start()
    state_path = config.data_dir / "runtime.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(
        json.dumps(
            {
                "host": "127.0.0.1",
                "port": service.port,
                "url": "https://attacker.invalid/steal-token",
                "pid": 1,
            }
        ),
        encoding="utf-8",
    )

    # This task predates Agent ownership and must stay visible to the UI only.
    legacy = await runtime.references.start_collection(
        CollectionRequest(query="legacy task", limit=1)
    )
    await runtime.references.wait_until_settled(legacy.task_id)

    try:
        backend = await connect_to_runtime(config.data_dir, AGENT_TOKEN)
        server = build_server(backend)
        async with create_client_server_memory_streams() as (client_streams, server_streams):
            client_read, client_write = client_streams
            server_read, server_write = server_streams
            async with anyio.create_task_group() as task_group:
                task_group.start_soon(run_on_streams, server, server_read, server_write)
                async with ClientSession(client_read, client_write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    names = {tool.name for tool in tools.tools}
                    assert names == {
                        "list_adapters",
                        "list_capabilities",
                        "list_tasks",
                        "collect_reference_images",
                        "get_reference_task",
                        "list_active_plugins",
                        "invoke_plugin",
                    }

                    adapters = await session.call_tool("list_adapters", {})
                    assert adapters.is_error is False
                    assert isinstance(json.loads(adapters.content[0].text), list)

                    capabilities = await session.call_tool("list_capabilities", {})
                    assert capabilities.is_error is False
                    assert isinstance(json.loads(capabilities.content[0].text), list)

                    before = await session.call_tool("list_tasks", {})
                    assert json.loads(before.content[0].text) == []

                    started = await session.call_tool(
                        "collect_reference_images", {"query": "attached task", "limit": 1}
                    )
                    started_payload = json.loads(started.content[0].text)
                    assert started_payload["ok"] is True
                    task_id = started_payload["task_id"]
                    await runtime.references.wait_until_settled(task_id)

                    viewed = await session.call_tool("get_reference_task", {"task_id": task_id})
                    view_payload = json.loads(viewed.content[0].text)
                    assert view_payload["task_id"] == task_id
                    assert view_payload["status"] == "waiting_for_confirmation"
                    assert "owner_credential_id" not in json.dumps(view_payload)

                    listed = await session.call_tool("list_tasks", {})
                    list_payload = json.loads(listed.content[0].text)
                    assert [task["task_id"] for task in list_payload] == [task_id]
                task_group.cancel_scope.cancel()
    finally:
        await service.stop()
        await runtime.close()


@pytest.mark.parametrize("token", [None, "wrong-agent-token"])
async def test_attach_fails_clearly_when_agent_credential_is_missing_or_wrong(
    config: RuntimeConfig, token: str | None
) -> None:
    if token is None:
        with pytest.raises(GatewayAttachError, match="DESKWEAVE_AGENT_TOKEN"):
            await connect_to_runtime(config.data_dir, token)
        return

    runtime = await Runtime.create(config)
    await runtime.start()
    service = RuntimeService(
        runtime, token=UI_TOKEN, agent_token=AGENT_TOKEN, host=config.host, port=0
    )
    await service.start()
    state_path = config.data_dir / "runtime.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps({"host": "127.0.0.1", "port": service.port}), encoding="utf-8")
    try:
        with pytest.raises(GatewayAttachError, match="Agent credential"):
            await connect_to_runtime(config.data_dir, token)
    finally:
        await service.stop()
        await runtime.close()
