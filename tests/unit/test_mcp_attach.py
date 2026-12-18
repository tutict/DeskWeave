"""Security contracts for finding the desktop Runtime from its state file."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from deskweave_mcp_gateway.__main__ import _standalone_data_dir
from deskweave_mcp_gateway.attach import (
    ControlApiRuntime,
    GatewayAttachError,
    RuntimeApiError,
    discover_runtime_url,
)
from deskweave_runtime import RuntimeConfig


def _write_state(data_dir: Path, payload: dict[str, object]) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "runtime.json").write_text(json.dumps(payload), encoding="utf-8")


def test_discovery_constructs_loopback_url_and_ignores_the_url_field(tmp_path: Path) -> None:
    _write_state(
        tmp_path,
        {
            "host": "127.0.0.1",
            "port": 8123,
            "url": "https://attacker.invalid/collect",
            "pid": 1234,
        },
    )

    assert discover_runtime_url(tmp_path) == "http://127.0.0.1:8123"


@pytest.mark.parametrize(
    ("host", "port"),
    [
        ("192.0.2.10", 8123),
        ("localhost", 8123),
        ("localhost.evil", 8123),
        ("127.0.0.1", 0),
        ("127.0.0.1", 65536),
        ("127.0.0.1", "8123"),
        ("127.0.0.1", True),
    ],
)
def test_discovery_refuses_non_loopback_or_invalid_ports(
    tmp_path: Path, host: str, port: object
) -> None:
    _write_state(tmp_path, {"host": host, "port": port})

    with pytest.raises(GatewayAttachError) as caught:
        discover_runtime_url(tmp_path)

    assert "must be" in str(caught.value).lower() or "loopback" in str(caught.value).lower()


def test_discovery_reports_missing_or_malformed_state_without_echoing_secrets(
    tmp_path: Path,
) -> None:
    with pytest.raises(GatewayAttachError, match="runtime state"):
        discover_runtime_url(tmp_path)


def test_standalone_rejects_the_desktop_data_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desktop = tmp_path / "desktop"
    monkeypatch.setenv("DESKWEAVE_MCP_DATA_DIR", str(desktop))

    with pytest.raises(GatewayAttachError, match="must be separate"):
        _standalone_data_dir(RuntimeConfig(data_dir=desktop))

    _write_state(
        tmp_path,
        {"host": "0.0.0.0", "port": 8123, "token": "state-secret-must-not-echo"},
    )
    with pytest.raises(GatewayAttachError) as caught:
        discover_runtime_url(tmp_path)
    assert "state-secret-must-not-echo" not in str(caught.value)

    (tmp_path / "runtime.json").write_text("{broken", encoding="utf-8")
    with pytest.raises(GatewayAttachError, match="runtime state"):
        discover_runtime_url(tmp_path)


async def test_invoke_plugin_requires_a_result_object(monkeypatch: pytest.MonkeyPatch) -> None:
    client = ControlApiRuntime("http://127.0.0.1:1", "token")

    async def reply(payload: object) -> None:
        async def request_json(method: str, route: str, body: object = None) -> tuple[int, object]:
            assert (method, route) == ("POST", "/plugins/demo/invoke")
            return 200, payload

        monkeypatch.setattr(client, "_request_json", request_json)

    await reply({"plugin_id": "demo"})
    with pytest.raises(RuntimeApiError) as caught:
        await client.invoke_plugin("demo", {"x": 1})
    assert caught.value.code == "runtime_protocol_error"

    await reply({"result": ["not", "an", "object"]})
    with pytest.raises(RuntimeApiError) as caught:
        await client.invoke_plugin("demo", {"x": 1})
    assert caught.value.code == "runtime_protocol_error"

    await reply({"result": {"ok": True, "data": {"value": 1}}})
    assert await client.invoke_plugin("demo", {"x": 1}) == {"ok": True, "data": {"value": 1}}
