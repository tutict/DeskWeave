"""Stdio entry point for the DeskWeave MCP gateway.

stdout is reserved for MCP protocol frames; all logging goes to stderr.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

from deskweave_contracts import ConfigError
from deskweave_runtime import Runtime, RuntimeConfig, configure_logging, get_logger
from deskweave_runtime.bootstrap import register_default_adapters

from .attach import GatewayAttachError, connect_to_runtime
from .server import build_server


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="deskweave-mcp")
    parser.add_argument(
        "--standalone",
        action="store_true",
        help="run an isolated local Runtime instead of attaching to the desktop Runtime",
    )
    return parser.parse_args(argv)


def _standalone_data_dir(config: RuntimeConfig) -> Path:
    standalone_dir = Path(os.environ.get("DESKWEAVE_MCP_DATA_DIR", ".deskweave-mcp"))
    try:
        if standalone_dir.resolve() == config.data_dir.resolve():
            raise GatewayAttachError(
                "DESKWEAVE_MCP_DATA_DIR must be separate from DESKWEAVE_DATA_DIR in standalone mode"
            )
    except OSError as exc:
        raise GatewayAttachError("could not resolve standalone MCP data directory") from exc
    return standalone_dir


async def _run(args: argparse.Namespace | None = None) -> int:
    args = args or _parse_args()
    config = RuntimeConfig.from_env()
    configure_logging(config.log_level, force=True)
    logger = get_logger("mcp")

    if not args.standalone:
        backend = await connect_to_runtime(config.data_dir, config.agent_token)
        server = build_server(backend)
        logger.info("MCP gateway ready (attached data_dir=%s)", config.data_dir)
        await server.run_stdio_async()
        return 0

    standalone_dir = _standalone_data_dir(config)
    standalone_config = config.model_copy(update={"data_dir": standalone_dir})
    runtime = await Runtime.create(standalone_config)
    try:
        await runtime.start()
        await register_default_adapters(runtime, logger=logger)
        server = build_server(runtime)
        logger.info(
            "MCP gateway ready (standalone db=%s)", standalone_config.resolved_database_path
        )
        await server.run_stdio_async()
    finally:
        await runtime.close()
    return 0


def main() -> int:
    try:
        return asyncio.run(_run(_parse_args()))
    except (ConfigError, GatewayAttachError) as exc:
        print(f"deskweave-mcp: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
