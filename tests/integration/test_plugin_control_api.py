"""The desktop owns plugin lifecycle decisions; Agents can inspect and invoke."""

from __future__ import annotations

import asyncio
import json
import urllib.error
import urllib.request
from typing import Any

import pytest

from deskweave_runtime import Runtime, RuntimeConfig
from deskweave_runtime.service import RuntimeService
from support.wasm_plugins import EXAMPLE_DIR

UI_TOKEN = "ui-token-for-plugin-control-tests"
AGENT_TOKEN = "agent-token-for-plugin-control-tests"
PLUGIN_ID = "reference-metadata"
CAPABILITY = "reference.metadata.validate"


def _call(
    url: str,
    *,
    token: str,
    method: str = "GET",
    body: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any] | None, bytes]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Authorization", f"Bearer {token}")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
            status = response.status
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        status = exc.code
    return status, json.loads(raw) if raw else None, raw


async def _request(api: RuntimeService, path: str, **kwargs: Any):
    return await asyncio.to_thread(_call, f"{api.url}{path}", **kwargs)


@pytest.fixture
async def service(config: RuntimeConfig):
    runtime = await Runtime.create(config)
    await runtime.start()
    control = RuntimeService(
        runtime,
        token=UI_TOKEN,
        agent_token=AGENT_TOKEN,
        host=config.host,
        port=0,
    )
    await control.start()
    try:
        yield runtime, control
    finally:
        await control.stop()
        await runtime.close()


async def test_agent_can_inspect_plugin_state_without_learning_host_paths(service) -> None:
    runtime, control = service
    await runtime.plugins.import_directory(EXAMPLE_DIR)

    status, payload, raw = await _request(control, "/plugins", token=AGENT_TOKEN)

    assert status == 200, raw
    assert payload["plugins"][0]["plugin_id"] == PLUGIN_ID
    assert payload["plugins"][0]["requested_capabilities"] == [CAPABILITY]
    assert "publisher_verification" in payload
    assert str(runtime.config.data_dir) not in raw.decode()
    assert str(EXAMPLE_DIR) not in raw.decode()


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", "/plugins/import", {"directory": "C:/plugins"}),
        ("POST", f"/plugins/{PLUGIN_ID}/approve", {"capabilities": [CAPABILITY]}),
        ("POST", f"/plugins/{PLUGIN_ID}/activate", {}),
        ("POST", f"/plugins/{PLUGIN_ID}/revoke", {}),
        ("POST", f"/plugins/{PLUGIN_ID}/uninstall", {}),
    ],
)
async def test_agent_cannot_make_plugin_lifecycle_decisions(
    service, method: str, path: str, body: dict[str, Any]
) -> None:
    _runtime, control = service

    status, payload, _raw = await _request(
        control, path, token=AGENT_TOKEN, method=method, body=body
    )

    assert status == 403
    assert payload["error"]["code"] == "insufficient_scope"


async def test_ui_import_approval_activation_and_agent_invocation_stay_path_free(service) -> None:
    runtime, control = service

    status, imported, raw = await _request(
        control,
        "/plugins/import",
        token=UI_TOKEN,
        method="POST",
        body={"directory": str(EXAMPLE_DIR)},
    )
    assert status == 200, raw
    assert imported["plugin"]["state"] == "installed"
    assert imported["plugin"]["approval_in_force"] is False

    status, approved, raw = await _request(
        control,
        f"/plugins/{PLUGIN_ID}/approve",
        token=UI_TOKEN,
        method="POST",
        body={"capabilities": [CAPABILITY]},
    )
    assert status == 200, raw
    assert approved["plugin"]["approved_capabilities"] == [CAPABILITY]
    assert approved["plugin"]["active_this_session"] is False

    status, activated, raw = await _request(
        control,
        f"/plugins/{PLUGIN_ID}/activate",
        token=UI_TOKEN,
        method="POST",
        body={},
    )
    assert status == 200, raw
    assert activated["plugin"]["active_this_session"] is True

    status, result, raw = await _request(
        control,
        f"/plugins/{PLUGIN_ID}/invoke",
        token=AGENT_TOKEN,
        method="POST",
        body={
            "payload": {
                "images": [
                    {
                        "artifact_id": "art_1",
                        "title": "Reference image",
                        "width": 640,
                        "height": 480,
                    }
                ]
            }
        },
    )
    assert status == 200, raw
    assert result["result"]["ok"] is True
    assert result["result"]["data"]["accepted"][0]["artifact_id"] == "art_1"
    assert result["result"]["host_calls"][0]["capability"] == CAPABILITY
    assert str(runtime.config.data_dir) not in raw.decode()
    assert "file://" not in raw.decode()


async def test_agent_invocation_is_refused_until_the_user_activates_the_plugin(
    service,
) -> None:
    runtime, control = service
    await runtime.plugins.import_directory(EXAMPLE_DIR)
    await runtime.plugins.approve(PLUGIN_ID, [CAPABILITY])

    status, payload, raw = await _request(
        control,
        f"/plugins/{PLUGIN_ID}/invoke",
        token=AGENT_TOKEN,
        method="POST",
        body={"payload": {"images": []}},
    )

    assert status == 403, raw
    assert payload["error"]["code"] == "plugin_not_approved"
