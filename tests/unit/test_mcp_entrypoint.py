"""Startup safety of the MCP gateway entry point."""

from __future__ import annotations

from pathlib import Path

import pytest

from deskweave_mcp_gateway import __main__ as cli
from deskweave_runtime import Runtime


async def test_standalone_startup_failure_closes_the_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DESKWEAVE_DATA_DIR", str(tmp_path / "desktop-data"))
    monkeypatch.setenv("DESKWEAVE_MCP_DATA_DIR", str(tmp_path / "mcp-data"))
    closed: list[bool] = []
    original_close = Runtime.close

    async def tracking_close(self: Runtime) -> None:
        closed.append(True)
        await original_close(self)

    async def failing_bootstrap(runtime: Runtime, *, logger: object) -> None:
        raise RuntimeError("simulated bootstrap failure")

    monkeypatch.setattr(cli, "register_default_adapters", failing_bootstrap)
    monkeypatch.setattr(Runtime, "close", tracking_close)

    with pytest.raises(RuntimeError, match="simulated bootstrap failure"):
        await cli._run(cli._parse_args(["--standalone"]))
    assert closed == [True]
