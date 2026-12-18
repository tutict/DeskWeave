"""Runtime-owned WASM plugin import, approval, activation and invocation."""

from __future__ import annotations

import asyncio
import hashlib
import json
import shutil
import uuid
from pathlib import Path
from typing import Any

from deskweave_contracts import ValidationError
from deskweave_plugin_wasm import (
    Inspection,
    InvocationResult,
    JsonApprovalStore,
    PluginLifecycle,
    WasmPlugin,
    WasmPluginManifest,
    default_registry,
)
from deskweave_plugin_wasm.errors import (
    PluginIntegrityError,
    PluginNotApprovedError,
    PluginNotFoundError,
)
from deskweave_plugin_wasm.integrity import (
    INSTALL_RECORD_NAME,
    MAX_MODULE_BYTES,
    normalise_module_path,
    resolve_module_path,
    sha256_file,
)

from .permissions import PermissionManager


class RuntimePluginManager:
    """One process-local activation set and one persistent approval store."""

    def __init__(self, data_dir: Path, permissions: PermissionManager) -> None:
        self.root = data_dir / "plugins"
        self.approval_store_path = data_dir / "plugin-approvals.json"
        self.root.mkdir(parents=True, exist_ok=True)
        self.registry = default_registry(permissions)
        self._lifecycle = PluginLifecycle(
            registry=self.registry,
            permissions=permissions,
            store=JsonApprovalStore(self.approval_store_path),
            require_install_record=True,
        )
        self._active: dict[str, WasmPlugin] = {}
        self._revoking: set[str] = set()
        self._lock = asyncio.Lock()

    async def list_plugins(self) -> dict[str, Any]:
        async with self._lock:
            self.root.mkdir(parents=True, exist_ok=True)
            for package in sorted(self.root.iterdir()):
                if package.name.startswith(".") or package.is_symlink() or not package.is_dir():
                    continue
                await self._lifecycle.discover(package)
            views = []
            for inspection in await self._lifecycle.list():
                if self._managed(inspection.manifest_path):
                    views.append(self._view(inspection, inspection.plugin_id in self._active))
            return {"plugins": views, "publisher_verification": "not_implemented"}

    async def inspect(self, plugin_id: str) -> dict[str, Any]:
        async with self._lock:
            return {"plugin": await self._plugin_summary(plugin_id)}

    async def import_directory(self, source: str | Path) -> dict[str, Any]:
        async with self._lock:
            try:
                source_dir = Path(source).resolve(strict=True)
            except (OSError, RuntimeError, ValueError) as exc:
                raise ValidationError(
                    "select a folder containing a plugin manifest",
                    details={"reason": type(exc).__name__},
                ) from exc
            if not source_dir.is_dir():
                raise ValidationError("select a folder containing a plugin manifest")
            manifests = sorted(
                item
                for item in source_dir.glob("*.json")
                if item.name != INSTALL_RECORD_NAME and not item.is_symlink()
            )
            if len(manifests) != 1:
                raise ValidationError(
                    "select a folder containing exactly one plugin manifest",
                    details={"manifest_count": len(manifests)},
                )
            try:
                raw = json.loads(manifests[0].read_text(encoding="utf-8"))
                manifest = WasmPluginManifest.model_validate(raw)
            except (OSError, ValueError, TypeError) as exc:
                raise ValidationError("the selected plugin manifest is invalid") from exc

            module_name = normalise_module_path(
                manifest.wasm_path or f"{manifests[0].stem}.wasm",
                plugin_id=manifest.plugin_id,
            )
            module_path = resolve_module_path(source_dir, module_name, plugin_id=manifest.plugin_id)
            if module_path.stat().st_size > MAX_MODULE_BYTES:
                raise ValidationError(
                    "the plugin module exceeds the host size limit",
                    details={
                        "size_bytes": module_path.stat().st_size,
                        "limit_bytes": MAX_MODULE_BYTES,
                    },
                )
            staging_root = self.root / f".import-{uuid.uuid4().hex}"
            staged = staging_root / "package"
            try:
                staged.mkdir(parents=True)
                staged_module = staged / module_path.name
                shutil.copyfile(module_path, staged_module)
                digest, size = sha256_file(staged_module)
                if size > MAX_MODULE_BYTES:
                    raise ValidationError(
                        "the plugin module exceeds the host size limit",
                        details={"size_bytes": size, "limit_bytes": MAX_MODULE_BYTES},
                    )
                if manifest.wasm_sha256 is not None and manifest.wasm_sha256 != digest:
                    raise PluginIntegrityError(
                        "the plugin module does not match the hash in its manifest",
                        details={"plugin_id": manifest.plugin_id},
                    )

                raw["wasm_path"] = module_path.name
                raw["wasm_sha256"] = digest
                manifest_bytes = json.dumps(raw, ensure_ascii=False, indent=2).encode("utf-8")
                package_key = hashlib.sha256(manifest_bytes).hexdigest()[:16]
                target = self.root / f"{manifest.plugin_id}-{package_key}"
                if target.is_symlink():
                    raise PluginIntegrityError(
                        "a managed plugin package cannot be a symbolic link",
                        details={"plugin_id": manifest.plugin_id},
                    )
                if target.exists():
                    target_manifest = target / f"{manifest.plugin_id}.json"
                    target_module = target / module_path.name
                    try:
                        matches = (
                            target.is_dir()
                            and target_manifest.read_bytes() == manifest_bytes
                            and sha256_file(target_module)[0] == digest
                        )
                    except OSError:
                        matches = False
                    if not matches:
                        raise PluginIntegrityError(
                            "the managed package does not match its immutable identity",
                            details={"plugin_id": manifest.plugin_id},
                        )
                else:
                    (staged / f"{manifest.plugin_id}.json").write_bytes(manifest_bytes)
                    staged.rename(target)
            finally:
                shutil.rmtree(staging_root, ignore_errors=True)

            installed_manifest = target / f"{manifest.plugin_id}.json"
            await self._lifecycle.discover(target)
            await self._lifecycle.install(installed_manifest, replace=True)
            self._active.pop(manifest.plugin_id, None)
            return {"plugin": await self._plugin_summary(manifest.plugin_id)}

    async def approve(self, plugin_id: str, capabilities: list[str]) -> dict[str, Any]:
        async with self._lock:
            await self._lifecycle.approve(plugin_id, capabilities, approved_by="desktop-ui")
            return {"plugin": await self._plugin_summary(plugin_id)}

    async def activate(self, plugin_id: str) -> dict[str, Any]:
        async with self._lock:
            await self._activate(plugin_id)
            return {"plugin": self._view(await self._inspection(plugin_id), True)}

    async def _activate(self, plugin_id: str) -> WasmPlugin:
        if plugin_id in self._active:
            return self._active[plugin_id]
        inspection = await self._inspection(plugin_id)
        if not inspection.approval_in_force:
            raise PluginNotApprovedError(
                f"plugin {plugin_id!r} has no current approval",
                details={"plugin_id": plugin_id},
            )
        if not self._managed(inspection.manifest_path):
            raise PluginIntegrityError(
                "the recorded plugin manifest is outside app-managed plugin storage",
                details={"plugin_id": plugin_id},
            )
        manifest_path = Path(inspection.manifest_path)
        manifest = self._manifest(inspection)
        if manifest is None:
            raise PluginIntegrityError(
                "the installed plugin manifest is invalid", details={"plugin_id": plugin_id}
            )
        module_name = normalise_module_path(
            manifest.wasm_path or f"{manifest_path.stem}.wasm", plugin_id=plugin_id
        )
        module_path = resolve_module_path(manifest_path.parent, module_name, plugin_id=plugin_id)
        plugin = await self._lifecycle.activate(module_path, manifest_path)
        self._active[plugin_id] = plugin
        return plugin

    async def invoke(self, plugin_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if plugin_id in self._revoking:
            raise PluginNotApprovedError(
                f"plugin {plugin_id!r} is being revoked", details={"plugin_id": plugin_id}
            )
        plugin = self._active.get(plugin_id)
        if plugin is None:
            raise PluginNotApprovedError(
                f"plugin {plugin_id!r} is not active in this Runtime session",
                details={"plugin_id": plugin_id, "state": "inactive"},
            )
        result: InvocationResult = await self._lifecycle.host.invoke(plugin, payload)
        return {
            "plugin_id": result.plugin_id,
            "ok": result.ok,
            "data": result.data,
            "error": None
            if result.error is None
            else {"code": result.error.code, "message": result.error.message},
            "duration_ms": result.duration_ms,
            "fuel_used": result.fuel_used,
            "cost_used": result.cost_used,
            "cost_budget": result.cost_budget,
            "host_calls": [
                {
                    "capability": call.capability,
                    "status": call.status,
                    "decision": call.decision,
                    "state": call.state,
                    "duration_ms": call.duration_ms,
                    "admitted": call.admitted,
                    "executed": call.executed,
                    "cost": call.cost,
                }
                for call in result.host_calls
            ],
        }

    async def revoke(self, plugin_id: str) -> dict[str, Any]:
        # Serialised with ``activate`` so a concurrent activation cannot write
        # the plugin back into ``self._active`` after it has been revoked.
        async with self._lock:
            self._revoking.add(plugin_id)
            try:
                report = await self._lifecycle.revoke(
                    plugin_id, reason="revoked from the DeskWeave desktop UI"
                )
                self._active.pop(plugin_id, None)
                return {
                    "plugin": await self._plugin_summary(plugin_id),
                    "revocation": {
                        "revoked_grants": list(report.revoked_grants),
                        "was_active": report.was_active,
                        "queued_stopped": report.queued_stopped,
                        "running": report.running,
                        "stopped": report.stopped,
                    },
                }
            finally:
                self._revoking.discard(plugin_id)

    async def uninstall(self, plugin_id: str) -> dict[str, Any]:
        async with self._lock:
            self._revoking.add(plugin_id)
            try:
                record = await self._lifecycle.uninstall(plugin_id)
                self._active.pop(plugin_id, None)
                return {"plugin_id": record.plugin_id, "state": record.state.value}
            finally:
                self._revoking.discard(plugin_id)

    async def close(self) -> int:
        self._active.clear()
        return await self._lifecycle.aclose()

    async def _inspection(self, plugin_id: str) -> Inspection:
        for inspection in await self._lifecycle.list():
            if inspection.plugin_id == plugin_id:
                return inspection
        raise PluginNotFoundError(f"plugin {plugin_id!r} was not found")

    async def _plugin_summary(self, plugin_id: str) -> dict[str, Any]:
        return self._view(await self._inspection(plugin_id), plugin_id in self._active)

    def _managed(self, value: str) -> bool:
        if not value:
            return False
        try:
            return Path(value).resolve().is_relative_to(self.root.resolve())
        except (OSError, RuntimeError, ValueError):
            return False

    def _manifest(self, inspection: Inspection) -> WasmPluginManifest | None:
        if not self._managed(inspection.manifest_path):
            return None
        try:
            raw = json.loads(Path(inspection.manifest_path).read_text(encoding="utf-8"))
            return WasmPluginManifest.model_validate(raw)
        except (OSError, ValueError, TypeError):
            return None

    def _view(self, inspection: Inspection, active: bool) -> dict[str, Any]:
        manifest = self._manifest(inspection)
        catalog = {}
        for name in inspection.requested:
            capability = self.registry.capabilities.get(name)
            catalog[name] = {
                "available": capability is not None,
                "description": name
                if capability is None
                else (capability.__class__.__doc__ or name).strip().splitlines()[0],
                "scope": None if capability is None else capability.scope.value,
                "risk": None if capability is None else capability.risk.value,
                "parameters_schema": {}
                if capability is None
                else dict(capability.parameters_schema),
                "requested": True,
                "approved": name in inspection.approved,
            }
        drift = inspection.drift
        return {
            "plugin_id": inspection.plugin_id,
            "name": manifest.name if manifest else inspection.plugin_id,
            "description": manifest.description if manifest else "",
            "version": inspection.version,
            "interface_version": inspection.interface_version,
            "state": "active" if active else inspection.state.value,
            "pin_state": inspection.pin_state,
            "sha256": inspection.actual_sha256,
            "approved_sha256": inspection.approved_sha256,
            "requested_capabilities": list(inspection.requested),
            "approved_capabilities": list(inspection.approved),
            "capability_catalog": catalog,
            "input_schema": {} if manifest is None else manifest.input_schema,
            "output_schema": {} if manifest is None else manifest.output_schema,
            "approval_in_force": inspection.approval_in_force,
            "active_this_session": active,
            "drift": None
            if drift is None
            else {
                "ok": drift.ok,
                "reason": drift.reason,
                "added": list(drift.added),
                "dropped": list(drift.dropped),
                "unused": list(drift.unused),
            },
            "publisher_verified": False,
            "last_event": None if inspection.last_event is None else inspection.last_event.value,
        }


__all__ = ["RuntimePluginManager"]
