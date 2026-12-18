"""Startup/CLI safety of the runtime service entry point.

Configuration overrides are re-validated, a failed startup still tears the
runtime down, and the state file records an IP literal the MCP gateway accepts.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from deskweave_contracts import ConfigError
from deskweave_runtime import Runtime
from deskweave_runtime.service import RuntimeService
from deskweave_runtime.service import __main__ as cli


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "DESKWEAVE_DATA_DIR",
        "DESKWEAVE_HOST",
        "DESKWEAVE_PORT",
        "DESKWEAVE_LOG_LEVEL",
        "DESKWEAVE_TOKEN",
        "DESKWEAVE_AGENT_TOKEN",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize(
    "argv",
    [
        ["--host", "0.0.0.0"],
        ["--host", "10.0.0.5"],
        ["--port", "70000"],
        ["--port", "-1"],
        ["--log-level", "LOUD"],
    ],
)
def test_cli_overrides_cannot_bypass_config_validation(argv: list[str]) -> None:
    args = cli._parse_args(argv)
    with pytest.raises(ConfigError):
        cli._build_config(args)


def test_cli_reports_invalid_configuration_with_exit_code_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = cli.main(["--host", "0.0.0.0", "--data-dir", str(tmp_path)])
    assert exit_code == 2
    assert "invalid configuration" in capsys.readouterr().err


def test_cli_valid_overrides_are_applied(tmp_path: Path) -> None:
    args = cli._parse_args(
        [
            "--host",
            "localhost",
            "--port",
            "0",
            "--data-dir",
            str(tmp_path),
            "--token",
            "",
            "--log-level",
            "debug",
        ]
    )
    config = cli._build_config(args)
    assert config.host == "localhost"
    assert config.port == 0
    assert config.data_dir == tmp_path
    assert config.token is None
    assert config.log_level == "DEBUG"


def test_state_host_is_an_ip_literal() -> None:
    assert cli._state_host("localhost") == "127.0.0.1"
    assert cli._state_host("127.0.0.1") == "127.0.0.1"
    assert cli._state_host("::1") == "::1"


async def test_startup_failure_still_closes_the_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    closed: list[bool] = []
    original_close = Runtime.close

    async def tracking_close(self: Runtime) -> None:
        closed.append(True)
        await original_close(self)

    async def failing_bootstrap(runtime: Runtime, *, logger: object) -> None:
        raise RuntimeError("simulated bootstrap failure")

    monkeypatch.setattr(cli, "register_default_adapters", failing_bootstrap)
    monkeypatch.setattr(Runtime, "close", tracking_close)

    args = cli._parse_args(
        ["--data-dir", str(tmp_path / "data"), "--port", "0", "--token", "cli-test-token"]
    )
    with pytest.raises(RuntimeError, match="simulated bootstrap failure"):
        await cli._run(args)
    assert closed == [True]


async def test_service_url_brackets_an_ipv6_host(runtime: Runtime) -> None:
    service = RuntimeService(runtime, token="ipv6-url-token", host="::1", port=9000)
    assert service.url == "http://[::1]:9000"


async def test_run_timeout_reports_adapter_timeout_and_cancels_the_task(
    runtime: Runtime,
) -> None:
    import asyncio

    from deskweave_contracts import AdapterTimeoutError

    service = RuntimeService(
        runtime, token="timeout-test-token", host="127.0.0.1", port=0
    )
    service._loop = asyncio.get_running_loop()  # type: ignore[attr-defined]
    cancelled = asyncio.Event()

    async def slow() -> None:
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    # ``_run`` blocks its calling (handler) thread, so run it off the loop the
    # way the HTTP server does; the short wrapper timeout catches the grace path.
    with pytest.raises(AdapterTimeoutError) as caught:
        await asyncio.wait_for(
            asyncio.to_thread(lambda: service._run(slow(), timeout=0.05)),
            timeout=2.0,
        )
    assert caught.value.code == "adapter_timeout_error"
    assert caught.value.details == {"timeout_seconds": 0.05}
    await asyncio.wait_for(cancelled.wait(), timeout=1.0)
