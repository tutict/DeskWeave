"""Errors raised by :mod:`deskweave_lockfile`.

Three kinds, kept apart on purpose:

``LockInUseError``
    Somebody else holds the resource - another process, or another object in
    this process. The caller may retry, or tell the user to close the thing that
    holds it.
``LockUnavailableError``
    The lock could not be *established* at all: a read-only directory, a full
    disk, an unsupported path, no exclusive primitive on this platform. Retrying
    will not help.
``LockError``
    Anything else that is still about locking.

Merging the first two is the mistake Phase 2.6.6 had to undo for the plugin
store: reporting "another process is governing this store" for a read-only
directory sends the caller looking for a process that does not exist.
"""

from __future__ import annotations

from typing import Any


class LockError(Exception):
    """Base class for every locking failure."""

    code = "lock_error"

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = dict(details or {})

    def __str__(self) -> str:
        return self.message


class LockInUseError(LockError):
    """The resource is held. ``same_process`` says by whom, as far as we know.

    ``same_process`` is ``True`` only when *this module's* registry refused the
    claim. When the operating system refuses it instead, the holder may or may
    not be another process in this same interpreter (a different library, a
    leftover descriptor), so the answer is ``False`` rather than a guess.
    """

    code = "lock_in_use"

    def __init__(
        self,
        message: str,
        *,
        same_process: bool,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.same_process = same_process


class LockUnavailableError(LockError):
    """No lock could be established, and running unlocked is not an option."""

    code = "lock_unavailable"


__all__ = ["LockError", "LockInUseError", "LockUnavailableError"]
