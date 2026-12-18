"""Hand a produced artifact to the operating system.

The webview never receives a filesystem path. The UI asks for an *artifact id* and
an *action*; the runtime resolves the id through the artifact store — which
re-checks existence and containment inside the allowed roots — and only then
passes the file to the platform.

Two actions exist, because only these two are unambiguous:

``reveal``
    Show the file in the system file manager (selected, where supported).
``open``
    Open the file in the application bound to its type — an adapter's own
    application when one can open this artifact (Blender for a ``.blend``),
    otherwise the platform's file association. On Windows the caller checks
    for a registered handler first (``AssocQueryStringW`` / per-user choice)
    and reports an unassociated type as
    :class:`~deskweave_contracts.ArtifactOpenError` instead of letting the
    shell pop its interactive "open with" picker; the launch itself goes
    through ``ShellExecuteExW`` with ``SEE_MASK_FLAG_NO_UI``.

Both are user-initiated and outlive the request, so the launched process is
detached from the runtime: the runtime never waits for Blender to close, a
blocking launch runs off the event loop, and a failure to *spawn* is reported as
:class:`~deskweave_contracts.ArtifactOpenError` instead of a fake success.
"""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from deskweave_contracts import (
    ArtifactOpenError,
    NotImplementedYetError,
    UnsafeResourceError,
    ValidationError,
)

from .store import ArtifactStore

REVEAL = "reveal"
OPEN = "open"
ACTIONS: frozenset[str] = frozenset({REVEAL, OPEN})

#: Returns a full argv (program first, path included) that opens the artifact in
#: an adapter's interactive application, or ``None`` when no adapter can open it.
OpenCommandResolver = Callable[[Path, str], Sequence[str] | None]


@dataclass(frozen=True)
class LaunchPlan:
    """What will be executed to satisfy an action.

    ``program`` is ``None`` for "let the OS pick the handler" (Windows
    ``os.startfile``), which is the only way to honour the user's file
    associations there.
    """

    action: str
    path: Path
    program: str | None
    arguments: tuple[str, ...] = ()


def plan_launch(action: str, path: Path, platform: str) -> LaunchPlan:
    """Build the launch plan for ``action`` on ``platform``.

    Raises ``NotImplementedYetError`` for a platform with no known opener rather
    than silently doing nothing.
    """
    if platform.startswith("win"):
        if action == REVEAL:
            return LaunchPlan(action, path, "explorer", (f"/select,{path}",))
        return LaunchPlan(action, path, None)
    if platform == "darwin":
        args: tuple[str, ...] = ("-R", str(path)) if action == REVEAL else (str(path),)
        return LaunchPlan(action, path, "open", args)
    if platform.startswith("linux") or platform.startswith("freebsd"):
        target = path.parent if action == REVEAL else path
        return LaunchPlan(action, path, "xdg-open", (str(target),))
    raise NotImplementedYetError(
        f"opening artifacts is not implemented on this platform ({platform})",
        details={"platform": platform},
    )


class ArtifactOpener:
    """Resolves an artifact id and hands the file to the platform."""

    def __init__(
        self,
        artifacts: ArtifactStore,
        *,
        platform: str | None = None,
        launch: Callable[[LaunchPlan], None] | None = None,
        resolve_open_command: OpenCommandResolver | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._artifacts = artifacts
        self._platform = platform or sys.platform
        self._launch = launch or self._launch_detached
        self._resolve_open_command = resolve_open_command
        self._logger = logger or logging.getLogger("deskweave.artifacts.open")

    async def open(self, artifact_id: str, action: str) -> dict[str, Any]:
        """Resolve ``artifact_id`` and perform ``action``. Never returns a path."""
        if action not in ACTIONS:
            raise ValidationError(
                f"unsupported artifact action {action!r}",
                details={"allowed": sorted(ACTIONS)},
            )
        artifact = await self._artifacts.get(artifact_id)
        if artifact.uri is None or not _is_local(artifact.uri):
            raise UnsafeResourceError(
                f"artifact {artifact_id!r} is not a local file and cannot be opened",
                details={"artifact_id": artifact_id, "media_type": artifact.media_type},
            )
        # Re-checks that the file still exists and is inside an allowed root.
        path = await self._artifacts.resolve_path(artifact_id)
        # Building the plan may probe an adapter (or the OS) and launching may
        # block on the shell, so neither runs on the event loop.
        plan = await asyncio.to_thread(self._build_plan, path, action, artifact.media_type or "")
        await asyncio.to_thread(self._launch, plan)
        self._logger.info("opened artifact %s (%s) with %s", artifact_id, action, plan.program)
        return {
            "artifact_id": artifact.artifact_id,
            "kind": artifact.kind.value,
            "media_type": artifact.media_type,
            "action": action,
            "opened": True,
        }

    def _build_plan(self, path: Path, action: str, media_type: str) -> LaunchPlan:
        """Resolve an adapter-supplied command, or fall back to the platform."""
        if action == OPEN and self._resolve_open_command is not None:
            resolved = self._resolve_open_command(path, media_type)
            if resolved is not None:
                command = tuple(str(part) for part in resolved)
                if not command or not command[0]:
                    raise ArtifactOpenError(
                        "the resolved open command is empty",
                        details={"action": action},
                    )
                return LaunchPlan(action, path, command[0], command[1:])
        return plan_launch(action, path, self._platform)

    # -- internals --------------------------------------------------------
    @staticmethod
    def _launch_detached(plan: LaunchPlan) -> None:
        """Start the target process without tying it to the runtime's lifetime."""
        if sys.platform.startswith("win") and plan.action == OPEN:
            if plan.program is None:
                # ShellExecuteEx still hands an unknown extension to the system
                # "open with" picker (and reports success). Check for a handler
                # first so an unassociated file fails fast instead of popping UI.
                _require_windows_handler(plan.path, plan.action)
                _shell_execute_windows(str(plan.path), None, plan.action)
            else:
                parameters = subprocess.list2cmdline([str(part) for part in plan.arguments])
                _shell_execute_windows(plan.program, parameters, plan.action)
            return
        try:
            if plan.program is None:
                # Windows association launches are handled above; this remains
                # for a bare plan handed to the launcher directly.
                os.startfile(str(plan.path))  # type: ignore[attr-defined]
                return
            # Fixed program name and a path that the store just verified.
            subprocess.Popen(
                [plan.program, *plan.arguments],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                close_fds=True,
            )
        except OSError as exc:
            raise ArtifactOpenError(
                f"could not open the artifact with {plan.program or 'the system'}: {exc}",
                details={"action": plan.action, "program": plan.program},
            ) from exc


ERROR_NO_ASSOCIATION = 1155


def _windows_associated_executable(extension: str) -> str | None:
    """Executable registered for ``extension``, or ``None`` when there is none."""
    import ctypes
    from ctypes import wintypes

    try:
        shlwapi = ctypes.WinDLL("shlwapi", use_last_error=True)
        query = shlwapi.AssocQueryStringW
    except (OSError, AttributeError):
        return None
    query.argtypes = [
        wintypes.DWORD,
        ctypes.c_int,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    query.restype = ctypes.c_long
    size = wintypes.DWORD(1024)
    buffer = ctypes.create_unicode_buffer(1024)
    status = query(0, 2, extension, None, buffer, ctypes.byref(size))  # ASSOCSTR_EXECUTABLE
    if status != 0 or not buffer.value:
        return None
    return buffer.value


def _windows_has_handler(extension: str) -> bool:
    """True when Windows has an application registered to open ``extension``."""
    if _windows_associated_executable(extension):
        return True
    # Packaged (Store/UWP) handlers register a per-user ProgId rather than a
    # classic executable path; AssocQueryString reports those as unassociated.
    try:
        import winreg

        key_path = (
            "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts"
            f"\\{extension}\\UserChoice"
        )
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            prog_id, _ = winreg.QueryValueEx(key, "ProgId")
    except (ImportError, OSError):
        return False
    return bool(prog_id)


def _require_windows_handler(path: Path, action: str) -> None:
    """Refuse an extension Windows would send to the interactive picker."""
    extension = path.suffix.lower()
    if extension and _windows_has_handler(extension):
        return
    raise ArtifactOpenError(
        f"no application is associated with {extension or 'files without an extension'!r}",
        details={
            "action": action,
            "extension": extension,
            "os_error": ERROR_NO_ASSOCIATION,
        },
    )


def _shell_execute_windows(program: str, parameters: str | None, action: str) -> None:
    """Ask the Windows shell to launch ``program`` without any picker UI.

    ``os.startfile`` uses ShellExecuteEx without ``SEE_MASK_FLAG_NO_UI``: for an
    unassociated file extension the shell starts the system "How do you want to
    open this file?" picker and the call blocks until the user answers. The
    fallback path therefore checks for a registered handler first
    (:func:`_require_windows_handler`) and the NO_UI mask keeps the shell from
    showing error dialogs on top of it. Launching through the shell also keeps
    an explicitly named application (Blender) outside the runtime's Job Object,
    so closing DeskWeave does not end the editor session.
    """
    import ctypes
    from ctypes import wintypes

    see_mask_flag_no_ui = 0x00000400
    sw_shownormal = 1

    class ShellExecuteInfoW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("fMask", wintypes.ULONG),
            ("hwnd", wintypes.HWND),
            ("lpVerb", wintypes.LPCWSTR),
            ("lpFile", wintypes.LPCWSTR),
            ("lpParameters", wintypes.LPCWSTR),
            ("lpDirectory", wintypes.LPCWSTR),
            ("nShow", ctypes.c_int),
            ("hInstApp", ctypes.c_void_p),
            ("lpIDList", ctypes.c_void_p),
            ("lpClass", wintypes.LPCWSTR),
            ("hkeyClass", ctypes.c_void_p),
            ("dwHotKey", wintypes.DWORD),
            ("hIcon", ctypes.c_void_p),
            ("hProcess", ctypes.c_void_p),
        ]

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell_execute = shell32.ShellExecuteExW
    shell_execute.argtypes = [ctypes.POINTER(ShellExecuteInfoW)]
    shell_execute.restype = wintypes.BOOL

    info = ShellExecuteInfoW()
    info.cbSize = ctypes.sizeof(ShellExecuteInfoW)
    info.fMask = see_mask_flag_no_ui
    info.hwnd = None
    info.lpVerb = "open"
    info.lpFile = program
    info.lpParameters = parameters
    info.lpDirectory = None
    info.nShow = sw_shownormal
    if not shell_execute(ctypes.byref(info)):
        error = ctypes.get_last_error()
        raise ArtifactOpenError(
            f"the shell could not open {program!r} (error {error})",
            details={"action": action, "program": program, "os_error": error},
        )


def _is_local(uri: str) -> bool:
    """True for ``file:`` URIs and bare paths; false for remote schemes."""
    return urlsplit(uri).scheme in {"", "file"}


__all__ = [
    "ACTIONS",
    "OPEN",
    "REVEAL",
    "ArtifactOpener",
    "LaunchPlan",
    "OpenCommandResolver",
    "plan_launch",
]
