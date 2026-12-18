"""Attach helpers for connecting the stdio gateway to the desktop Runtime."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import urllib.error
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from deskweave_contracts import (
    AdapterDescriptor,
    CollectionRequest,
    DeskWeaveError,
    ReferenceTaskView,
    TaskRecord,
)
from deskweave_runtime.service.auth import ID_PATTERN


class GatewayAttachError(DeskWeaveError):
    """The gateway could not safely discover or authenticate to a Runtime."""

    code = "gateway_attach_error"


class RuntimeApiError(DeskWeaveError):
    """A scoped Control API request failed."""

    def __init__(self, code: str, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, details=details)
        self.code = code


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        # Never forward Authorization to a location selected by the local server.
        return None


def discover_runtime_url(data_dir: str | Path) -> str:
    """Read the Runtime endpoint from ``runtime.json`` using loopback only.

    The state file is a discovery hint, not an authority. In particular, its
    ``url`` field is ignored so a modified file cannot redirect the Agent token.
    """
    state_path = Path(data_dir) / "runtime.json"
    try:
        state: Any = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GatewayAttachError(
            "runtime state is missing or unreadable; start DeskWeave and check DESKWEAVE_DATA_DIR"
        ) from exc

    if not isinstance(state, dict):
        raise GatewayAttachError("runtime state must be a JSON object")

    host = state.get("host")
    port = state.get("port")
    if not isinstance(host, str):
        raise GatewayAttachError("runtime state host must be a loopback IP address")
    try:
        address = ipaddress.ip_address(host)
    except ValueError as exc:
        raise GatewayAttachError("runtime state host must be a loopback IP address") from exc
    if not address.is_loopback:
        raise GatewayAttachError("runtime state host must be a loopback IP address")
    hostname = f"[{address.compressed}]" if address.version == 6 else address.compressed
    if type(port) is not int or not 1 <= port <= 65535:
        raise GatewayAttachError("runtime state port must be an integer from 1 to 65535")

    return f"http://{hostname}:{port}"


class ControlApiRuntime:
    """The MCP-facing runtime view, backed by the authenticated Control API."""

    def __init__(self, base_url: str, token: str, *, timeout: float = 30.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._timeout = timeout

    async def check_ready(self) -> None:
        await self.list_adapters()

    async def list_adapters(self) -> list[AdapterDescriptor]:
        _status, payload = await self._request_json("GET", "/adapters")
        adapters = payload.get("adapters")
        if not isinstance(adapters, list):
            raise RuntimeApiError("runtime_protocol_error", "Runtime returned invalid adapters")
        try:
            return [AdapterDescriptor.model_validate(adapter) for adapter in adapters]
        except Exception as exc:
            raise RuntimeApiError(
                "runtime_protocol_error", "Runtime returned invalid adapter data"
            ) from exc

    async def list_tasks(self) -> list[TaskRecord]:
        _status, payload = await self._request_json("GET", "/tasks")
        tasks = payload.get("tasks")
        if not isinstance(tasks, list):
            raise RuntimeApiError("runtime_protocol_error", "Runtime returned invalid tasks")
        try:
            return [TaskRecord.model_validate(item["task"]) for item in tasks]
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeApiError(
                "runtime_protocol_error", "Runtime returned invalid tasks"
            ) from exc

    async def start_collection(self, request: CollectionRequest) -> TaskRecord:
        status, payload = await self._request_json(
            "POST", "/tasks", request.model_dump(mode="json")
        )
        if status != 202:
            raise RuntimeApiError(
                "runtime_protocol_error", "Runtime did not accept the collection request"
            )
        try:
            return TaskRecord.model_validate(payload["task"])
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeApiError(
                "runtime_protocol_error", "Runtime returned an invalid collection response"
            ) from exc

    async def get_view(self, task_id: str) -> ReferenceTaskView:
        if re.fullmatch(ID_PATTERN, task_id) is None:
            raise RuntimeApiError("not_found", "no such task")
        _status, payload = await self._request_json("GET", f"/tasks/{task_id}")
        try:
            return ReferenceTaskView.model_validate(payload)
        except (TypeError, ValueError) as exc:
            raise RuntimeApiError(
                "runtime_protocol_error", "Runtime returned an invalid task view"
            ) from exc

    async def list_plugins(self) -> dict[str, Any]:
        _status, payload = await self._request_json("GET", "/plugins")
        if not isinstance(payload.get("plugins"), list):
            raise RuntimeApiError("runtime_protocol_error", "Runtime returned invalid plugins")
        return payload

    async def invoke_plugin(self, plugin_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", plugin_id) is None:
            raise RuntimeApiError("plugin_not_found", "no such plugin")
        _status, response = await self._request_json(
            "POST", f"/plugins/{plugin_id}/invoke", {"payload": payload}
        )
        result = response.get("result")
        if not isinstance(result, dict):
            raise RuntimeApiError(
                "runtime_protocol_error", "Runtime returned an invalid plugin invocation"
            )
        return result

    async def _request_json(
        self, method: str, route: str, body: Mapping[str, Any] | None = None
    ) -> tuple[int, dict[str, Any]]:
        return await asyncio.to_thread(self._request_json_sync, method, route, body)

    def _request_json_sync(
        self, method: str, route: str, body: Mapping[str, Any] | None
    ) -> tuple[int, dict[str, Any]]:
        if not route.startswith("/") or route.startswith("//"):
            raise RuntimeApiError("runtime_protocol_error", "invalid internal Runtime route")
        encoded = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(
            self._base_url + route,
            data=encoded,
            method=method,
            headers={
                "Authorization": f"Bearer {self._token}",
                "Accept": "application/json",
                **({"Content-Type": "application/json"} if encoded is not None else {}),
            },
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirectHandler())
        try:
            with opener.open(request, timeout=self._timeout) as response:
                status = int(response.status)
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            raise self._api_error(exc.code, raw) from exc
        except (OSError, TimeoutError, urllib.error.URLError) as exc:
            raise RuntimeApiError(
                "runtime_unavailable", "could not reach the DeskWeave Runtime"
            ) from exc

        try:
            payload = json.loads(raw)
        except (UnicodeDecodeError, ValueError) as exc:
            raise RuntimeApiError(
                "runtime_protocol_error", "Runtime returned invalid JSON"
            ) from exc
        if not isinstance(payload, dict):
            raise RuntimeApiError("runtime_protocol_error", "Runtime returned an invalid response")
        return status, payload

    @staticmethod
    def _api_error(status: int, raw: bytes) -> RuntimeApiError:
        try:
            payload = json.loads(raw)
            error = payload.get("error") if isinstance(payload, dict) else None
        except (UnicodeDecodeError, ValueError):
            error = None
        if isinstance(error, dict):
            code = error.get("code")
            message = error.get("message")
            details = error.get("details")
            return RuntimeApiError(
                code if isinstance(code, str) else "runtime_error",
                message if isinstance(message, str) else f"Runtime returned HTTP {status}",
                details=details if isinstance(details, dict) else {},
            )
        if 300 <= status < 400:
            return RuntimeApiError(
                "runtime_redirect_refused", "Runtime redirected an authenticated request"
            )
        return RuntimeApiError("runtime_error", f"Runtime returned HTTP {status}")


async def connect_to_runtime(data_dir: str | Path, token: str | None) -> ControlApiRuntime:
    """Discover and verify the attached Runtime before the MCP handshake."""
    if token is None or not token.strip():
        raise GatewayAttachError("DESKWEAVE_AGENT_TOKEN must be configured for MCP attach")
    client = ControlApiRuntime(discover_runtime_url(data_dir), token)
    try:
        await client.check_ready()
    except RuntimeApiError as exc:
        if exc.code == "unauthorized":
            raise GatewayAttachError("Runtime rejected the Agent credential") from exc
        raise GatewayAttachError(f"could not verify the attached Runtime ({exc.code})") from exc
    return client


__all__ = [
    "ControlApiRuntime",
    "GatewayAttachError",
    "RuntimeApiError",
    "connect_to_runtime",
    "discover_runtime_url",
]
