"""Runtime-owned entry points for the guarded local WASM plugin lifecycle."""

import json
import shutil
from pathlib import Path

import pytest

from deskweave_contracts import ValidationError
from deskweave_plugin_wasm.errors import PluginNotApprovedError
from deskweave_runtime import Runtime, RuntimeConfig
from support.wasm_plugins import EXAMPLE_DIR


async def test_runtime_owns_a_plugin_manager_under_its_app_data_directory(runtime: Runtime) -> None:
    assert runtime.plugins.root == runtime.config.data_dir / "plugins"
    assert runtime.plugins.approval_store_path == runtime.config.data_dir / "plugin-approvals.json"


async def test_import_pins_the_package_without_approving_or_activating_it(
    runtime: Runtime,
) -> None:
    plugin = await runtime.plugins.import_directory(EXAMPLE_DIR)

    plugin = plugin["plugin"]
    assert plugin["plugin_id"] == "reference-metadata"
    assert plugin["state"] == "installed"
    assert plugin["approval_in_force"] is False
    assert plugin["active_this_session"] is False
    assert plugin["requested_capabilities"] == ["reference.metadata.validate"]
    assert plugin["approved_capabilities"] == []
    assert str(EXAMPLE_DIR) not in json.dumps(plugin)
    assert len(list(runtime.plugins.root.rglob("*.wasm"))) == 1


async def test_importing_a_missing_directory_is_a_validation_error(
    runtime: Runtime, tmp_path: Path
) -> None:
    with pytest.raises(ValidationError):
        await runtime.plugins.import_directory(tmp_path / "does-not-exist")


async def test_failed_plugin_copy_leaves_no_partial_package_and_allows_retry(
    runtime: Runtime, monkeypatch: pytest.MonkeyPatch
) -> None:
    original_copy = shutil.copyfile
    calls = 0

    def fail_first_copy(source: str | Path, destination: str | Path) -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError("simulated disk write failure")
        return original_copy(source, destination)

    monkeypatch.setattr("deskweave_runtime.plugins.shutil.copyfile", fail_first_copy)

    with pytest.raises(OSError, match="simulated disk write failure"):
        await runtime.plugins.import_directory(EXAMPLE_DIR)

    published_packages = [
        path for path in runtime.plugins.root.iterdir() if not path.name.startswith(".")
    ]
    assert published_packages == []

    imported = await runtime.plugins.import_directory(EXAMPLE_DIR)
    assert imported["plugin"]["state"] == "installed"


async def test_agent_invocation_requires_approval_and_explicit_session_activation(
    runtime: Runtime,
) -> None:
    await runtime.plugins.import_directory(EXAMPLE_DIR)

    with pytest.raises(PluginNotApprovedError, match="not active"):
        await runtime.plugins.invoke("reference-metadata", {"images": []})

    await runtime.plugins.approve("reference-metadata", ["reference.metadata.validate"])
    approved = (await runtime.plugins.inspect("reference-metadata"))["plugin"]
    assert approved["approval_in_force"] is True
    assert approved["active_this_session"] is False

    await runtime.plugins.activate("reference-metadata")
    result = await runtime.plugins.invoke(
        "reference-metadata",
        {
            "images": [
                {
                    "artifact_id": "art_1",
                    "title": "Reference",
                    "width": 640,
                    "height": 480,
                    "license": "CC0",
                    "author": "Artist",
                }
            ]
        },
    )

    assert result["ok"] is True
    assert result["data"] is not None
    assert result["host_calls"][0]["capability"] == "reference.metadata.validate"


async def test_changed_build_requires_a_new_approval_and_activation(
    runtime: Runtime, tmp_path: Path
) -> None:
    await runtime.plugins.import_directory(EXAMPLE_DIR)
    await runtime.plugins.approve("reference-metadata", ["reference.metadata.validate"])
    await runtime.plugins.activate("reference-metadata")

    replacement = tmp_path / "replacement"
    replacement.mkdir()
    shutil.copy2(EXAMPLE_DIR / "reference_metadata.wasm", replacement)
    manifest = json.loads((EXAMPLE_DIR / "reference_metadata.json").read_text(encoding="utf-8"))
    manifest["version"] = "0.2.0"
    (replacement / "reference_metadata.json").write_text(json.dumps(manifest), encoding="utf-8")

    updated = await runtime.plugins.import_directory(replacement)

    updated = updated["plugin"]
    assert updated["plugin_id"] == "reference-metadata"
    assert updated["version"] == "0.2.0"
    assert updated["approval_in_force"] is False
    assert updated["active_this_session"] is False


async def test_runtime_restart_does_not_reactivate_a_previously_active_plugin(
    runtime: Runtime,
) -> None:
    data_dir = runtime.config.data_dir
    await runtime.plugins.import_directory(EXAMPLE_DIR)
    await runtime.plugins.approve("reference-metadata", ["reference.metadata.validate"])
    await runtime.plugins.activate("reference-metadata")
    await runtime.close()

    restarted = await Runtime.create(RuntimeConfig(data_dir=data_dir, port=0))
    await restarted.start()
    try:
        plugin = (await restarted.plugins.inspect("reference-metadata"))["plugin"]
        assert plugin["approval_in_force"] is True
        assert plugin["active_this_session"] is False
        with pytest.raises(PluginNotApprovedError, match="not active"):
            await restarted.plugins.invoke("reference-metadata", {"images": []})
    finally:
        await restarted.close()


async def test_revoke_waits_for_an_in_flight_activate_and_clears_it(
    runtime: Runtime, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    await runtime.plugins.import_directory(EXAMPLE_DIR)
    await runtime.plugins.approve("reference-metadata", ["reference.metadata.validate"])

    entered = asyncio.Event()
    release = asyncio.Event()
    lifecycle = runtime.plugins._lifecycle  # type: ignore[attr-defined]
    original_activate = lifecycle.activate

    async def slow_activate(module_path, manifest_path):
        entered.set()
        await release.wait()
        return await original_activate(module_path, manifest_path)

    monkeypatch.setattr(lifecycle, "activate", slow_activate)

    activating = asyncio.create_task(runtime.plugins.activate("reference-metadata"))
    await asyncio.wait_for(entered.wait(), timeout=5)
    revoking = asyncio.create_task(runtime.plugins.revoke("reference-metadata"))
    await asyncio.sleep(0.05)
    assert not revoking.done(), (
        "revoke must wait for the in-flight activate instead of racing it"
    )

    release.set()
    await activating
    await revoking
    assert runtime.plugins._active == {}  # type: ignore[attr-defined]
    summary = (await runtime.plugins.inspect("reference-metadata"))["plugin"]
    assert summary["active_this_session"] is False
