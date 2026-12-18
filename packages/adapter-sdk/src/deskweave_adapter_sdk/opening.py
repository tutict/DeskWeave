"""Opening produced artifacts in an adapter's target application.

The runtime can hand a verified artifact file to the operating system's file
association, but for a desktop application the OS association is not always
present (a fresh Blender install often leaves ``.blend`` unassociated). An
adapter that already knows how to drive its application can also say how to open
an artifact in the *interactive* application, without the runtime knowing which
application that is.

The protocol is **optional**. The runtime asks each registered adapter in turn
while resolving ``POST /artifacts/{id}/open`` with ``action="open"``; the first
non-``None`` command wins, and when none applies the runtime falls back to the
platform's file association.

Implementations must:

* return the full command (program followed by its arguments, including the
  artifact path) or ``None`` when the artifact is not theirs to open;
* only name an executable they have verified and never accept a path from a
  caller — the runtime resolves the artifact path itself before asking;
* raise an :class:`~deskweave_contracts.AdapterError` (for example
  :class:`~deskweave_contracts.AdapterConnectionError` when the application is
  not installed) instead of returning a broken command.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable


@runtime_checkable
class ArtifactLauncher(Protocol):
    """An adapter that can open an artifact in its interactive application."""

    def open_command(self, path: Path, *, media_type: str) -> tuple[str, ...] | None:
        """Return the argv that opens ``path``, or ``None`` if not applicable."""
        ...


__all__ = ["ArtifactLauncher"]
