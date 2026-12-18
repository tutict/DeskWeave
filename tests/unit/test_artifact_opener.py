"""Handing a produced artifact to the operating system.

The interesting properties are all negative ones: the response must not contain a
path, an unknown action must be rejected, a missing file must be reported instead
of "opened", and a platform without a known opener must say so. The launch itself
is injected, so these tests never open Explorer or Blender.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

import pytest

from deskweave_adapter_blender import BlenderAdapter
from deskweave_adapter_blender.runner import BlenderInfo
from deskweave_contracts import (
    AdapterConnectionError,
    ArtifactKind,
    ArtifactOpenError,
    NotFoundError,
    NotImplementedYetError,
    UnsafeResourceError,
    ValidationError,
)
from deskweave_runtime import Runtime
from deskweave_runtime.artifacts import ArtifactOpener, LaunchPlan, plan_launch


async def _model_artifact(runtime: Runtime, name: str = "plane.blend") -> tuple[str, Path]:
    path = runtime.config.data_dir / "artifacts" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"BLENDER-fake")
    artifact = await runtime.artifacts.register(
        kind=ArtifactKind.MODEL,
        uri=path.resolve().as_uri(),
        media_type="application/x-blender",
        size_bytes=12,
        task_id="task_owner",
    )
    return artifact.artifact_id, path.resolve()


# -- plans ----------------------------------------------------------------
def test_plan_launch_selects_the_file_on_every_supported_platform() -> None:
    path = Path("C:/data/artifacts/plane.blend")

    windows_reveal = plan_launch("reveal", path, "win32")
    assert windows_reveal.program == "explorer"
    assert windows_reveal.arguments == (f"/select,{path}",)
    # "open" defers to the user's file association instead of guessing Blender's path.
    windows_open = plan_launch("open", path, "win32")
    assert windows_open.program is None

    mac_reveal = plan_launch("reveal", path, "darwin")
    assert (mac_reveal.program, mac_reveal.arguments) == ("open", ("-R", str(path)))
    mac_open = plan_launch("open", path, "darwin")
    assert mac_open.arguments == (str(path),)

    linux_reveal = plan_launch("reveal", path, "linux")
    assert linux_reveal.arguments == (str(path.parent),)
    linux_open = plan_launch("open", path, "linux")
    assert linux_open.arguments == (str(path),)


def test_plan_launch_refuses_an_unknown_platform() -> None:
    with pytest.raises(NotImplementedYetError) as excinfo:
        plan_launch("reveal", Path("/tmp/x.blend"), "plan9")
    assert excinfo.value.to_info().code == "not_implemented"
    assert excinfo.value.details["platform"] == "plan9"


# -- opening --------------------------------------------------------------
async def test_open_hands_the_verified_file_to_the_platform(runtime: Runtime) -> None:
    artifact_id, path = await _model_artifact(runtime)
    plans: list[LaunchPlan] = []
    opener = ArtifactOpener(runtime.artifacts, platform="win32", launch=plans.append)

    payload = await opener.open(artifact_id, "reveal")

    assert payload == {
        "artifact_id": artifact_id,
        "kind": "model",
        "media_type": "application/x-blender",
        "action": "reveal",
        "opened": True,
    }
    assert len(plans) == 1
    assert plans[0].path == path
    # Nothing in the answer tells the webview where the file lives.
    serialised = json.dumps(payload)
    assert str(path) not in serialised
    assert "file://" not in serialised


async def test_open_rejects_an_unknown_action(runtime: Runtime) -> None:
    artifact_id, _ = await _model_artifact(runtime)
    plans: list[LaunchPlan] = []
    opener = ArtifactOpener(runtime.artifacts, platform="win32", launch=plans.append)

    with pytest.raises(ValidationError) as excinfo:
        await opener.open(artifact_id, "delete")
    assert excinfo.value.details["allowed"] == ["open", "reveal"]
    assert plans == []


async def test_open_reports_a_missing_file_instead_of_claiming_success(
    runtime: Runtime,
) -> None:
    artifact_id, path = await _model_artifact(runtime)
    path.unlink()
    plans: list[LaunchPlan] = []
    opener = ArtifactOpener(runtime.artifacts, platform="win32", launch=plans.append)

    with pytest.raises(NotFoundError):
        await opener.open(artifact_id, "reveal")
    assert plans == []


async def test_open_rejects_an_artifact_without_a_local_file(runtime: Runtime) -> None:
    artifact = await runtime.artifacts.register(
        kind=ArtifactKind.OTHER,
        uri="https://example.com/remote.glb",
        media_type="model/gltf-binary",
    )
    plans: list[LaunchPlan] = []
    opener = ArtifactOpener(runtime.artifacts, platform="win32", launch=plans.append)

    with pytest.raises(UnsafeResourceError):
        await opener.open(artifact.artifact_id, "open")
    assert plans == []


async def test_open_rejects_an_artifact_outside_the_allowed_roots(runtime: Runtime) -> None:
    """A path is never an authorisation token: containment is re-checked on open."""
    outside = runtime.config.data_dir.parent / "outside.blend"
    outside.write_bytes(b"BLENDER-fake")
    with pytest.raises(Exception):  # noqa: B017 - the store refuses to register it
        await runtime.artifacts.register(
            kind=ArtifactKind.MODEL,
            uri=outside.resolve().as_uri(),
            media_type="application/x-blender",
        )


def test_a_launch_failure_is_an_error_not_a_silent_no_op(tmp_path: Path) -> None:
    target = tmp_path / "plane.blend"
    target.write_bytes(b"x")
    plan = LaunchPlan("open", target, "definitely-not-a-real-program-xyz", ())

    with pytest.raises(ArtifactOpenError) as excinfo:
        ArtifactOpener._launch_detached(plan)
    assert excinfo.value.to_info().code == "artifact_open_failed"
    assert excinfo.value.details["program"] == "definitely-not-a-real-program-xyz"


# -- adapter-supplied open commands ---------------------------------------
async def test_open_uses_the_command_resolved_by_an_adapter(runtime: Runtime) -> None:
    artifact_id, path = await _model_artifact(runtime)
    plans: list[LaunchPlan] = []
    asked: list[tuple[Path, str]] = []

    def resolver(artifact_path: Path, media_type: str) -> tuple[str, ...]:
        asked.append((artifact_path, media_type))
        return ("C:/Program Files/Blender/blender.exe", str(artifact_path))

    opener = ArtifactOpener(
        runtime.artifacts,
        platform="win32",
        launch=plans.append,
        resolve_open_command=resolver,
    )

    payload = await opener.open(artifact_id, "open")

    assert payload["opened"] is True
    assert asked == [(path, "application/x-blender")]
    assert len(plans) == 1
    assert plans[0].program == "C:/Program Files/Blender/blender.exe"
    assert plans[0].arguments == (str(path),)
    assert plans[0].action == "open"


async def test_reveal_never_asks_an_adapter_for_an_open_command(runtime: Runtime) -> None:
    artifact_id, _ = await _model_artifact(runtime)
    plans: list[LaunchPlan] = []

    def resolver(_path: Path, _media_type: str) -> tuple[str, ...]:
        raise AssertionError("reveal must not resolve an application")

    opener = ArtifactOpener(
        runtime.artifacts,
        platform="win32",
        launch=plans.append,
        resolve_open_command=resolver,
    )

    await opener.open(artifact_id, "reveal")

    assert plans[0].program == "explorer"


async def test_open_falls_back_to_the_platform_plan_when_no_adapter_claims_it(
    runtime: Runtime,
) -> None:
    artifact_id, _ = await _model_artifact(runtime)
    plans: list[LaunchPlan] = []
    opener = ArtifactOpener(
        runtime.artifacts,
        platform="linux",
        launch=plans.append,
        resolve_open_command=lambda _path, _media_type: None,
    )

    await opener.open(artifact_id, "open")

    assert plans[0].program == "xdg-open"
    assert plans[0].arguments[0].endswith("plane.blend")


async def test_open_rejects_an_empty_adapter_command(runtime: Runtime) -> None:
    artifact_id, _ = await _model_artifact(runtime)
    plans: list[LaunchPlan] = []
    opener = ArtifactOpener(
        runtime.artifacts,
        platform="win32",
        launch=plans.append,
        resolve_open_command=lambda _path, _media_type: (),
    )

    with pytest.raises(ArtifactOpenError) as excinfo:
        await opener.open(artifact_id, "open")
    assert plans == []
    assert "empty" in str(excinfo.value)


async def test_a_slow_launch_does_not_block_the_event_loop(runtime: Runtime) -> None:
    """The launch runs in a worker thread, not on the runtime's event loop."""
    artifact_id, _ = await _model_artifact(runtime)
    order: list[str] = []

    def launch(_plan: LaunchPlan) -> None:
        time.sleep(0.2)
        order.append("launch")

    opener = ArtifactOpener(runtime.artifacts, platform="win32", launch=launch)

    async def ticker() -> None:
        await asyncio.sleep(0.05)
        order.append("tick")

    await asyncio.wait_for(
        asyncio.gather(opener.open(artifact_id, "reveal"), ticker()), timeout=2.0
    )
    assert order == ["tick", "launch"]


async def test_a_slow_open_command_resolver_does_not_block_the_event_loop(
    runtime: Runtime,
) -> None:
    """Adapters may probe for their application; that work is off the loop too."""
    artifact_id, _ = await _model_artifact(runtime)
    order: list[str] = []

    def resolver(_path: Path, _media_type: str) -> tuple[str, ...] | None:
        time.sleep(0.2)
        order.append("resolve")
        return None

    opener = ArtifactOpener(
        runtime.artifacts,
        platform="win32",
        launch=lambda _plan: order.append("launch"),
        resolve_open_command=resolver,
    )

    async def ticker() -> None:
        await asyncio.sleep(0.05)
        order.append("tick")

    await asyncio.wait_for(asyncio.gather(opener.open(artifact_id, "open"), ticker()), timeout=2.0)
    assert order == ["tick", "resolve", "launch"]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows shell integration")
def test_windows_unassociated_file_is_refused_before_the_shell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No registered handler: a structured failure, never an interactive picker."""
    from deskweave_runtime.artifacts import opener as opener_module

    target = tmp_path / "plane.deskweave-unassociated"
    target.write_bytes(b"x")

    def unexpected_shell(*_args: object) -> None:
        raise AssertionError("the shell must not be invoked without a registered handler")

    monkeypatch.setattr(opener_module, "_windows_has_handler", lambda _extension: False)
    monkeypatch.setattr(opener_module, "_shell_execute_windows", unexpected_shell)

    with pytest.raises(ArtifactOpenError) as excinfo:
        ArtifactOpener._launch_detached(LaunchPlan("open", target, None, ()))

    assert excinfo.value.to_info().code == "artifact_open_failed"
    assert excinfo.value.details["os_error"] == 1155
    assert excinfo.value.details["extension"] == ".deskweave-unassociated"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows shell integration")
def test_windows_registered_file_is_handed_to_the_shell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from deskweave_runtime.artifacts import opener as opener_module

    target = tmp_path / "plane.associated"
    target.write_bytes(b"x")
    calls: list[tuple[str, str | None, str]] = []

    monkeypatch.setattr(opener_module, "_windows_has_handler", lambda _extension: True)
    monkeypatch.setattr(
        opener_module,
        "_shell_execute_windows",
        lambda program, parameters, action: calls.append((program, parameters, action)),
    )

    ArtifactOpener._launch_detached(LaunchPlan("open", target, None, ()))

    assert calls == [(str(target), None, "open")]


# -- runtime wiring --------------------------------------------------------
class _StubRunner:
    def __init__(self, executable: Path | None) -> None:
        self._executable = executable

    def info(self) -> BlenderInfo:
        if self._executable is None:
            raise AdapterConnectionError("no Blender executable found")
        return BlenderInfo(executable=self._executable, version="5.2.0")


async def test_runtime_resolves_blenders_open_command_from_its_adapter(runtime: Runtime) -> None:
    adapter = BlenderAdapter(runner=_StubRunner(Path("C:/Blender/blender.exe")))  # type: ignore[arg-type]
    await runtime.register_adapter(adapter)
    path = Path("C:/data/artifacts/cat.blend")

    assert runtime._resolve_open_command(path, "application/x-blender") == (
        str(Path("C:/Blender/blender.exe")),
        str(path),
    )
    assert runtime._resolve_open_command(Path("C:/data/cat.jpg"), "image/jpeg") is None


async def test_runtime_reports_a_missing_blender_as_an_open_failure(runtime: Runtime) -> None:
    adapter = BlenderAdapter(runner=_StubRunner(None))  # type: ignore[arg-type]
    await runtime.register_adapter(adapter)

    with pytest.raises(ArtifactOpenError) as excinfo:
        runtime._resolve_open_command(Path("C:/data/cat.blend"), "application/x-blender")

    assert excinfo.value.details["reason"] == "adapter_connection_error"
    assert "no Blender executable found" in str(excinfo.value)
