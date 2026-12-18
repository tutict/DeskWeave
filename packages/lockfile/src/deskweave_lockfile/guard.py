"""Strict multi-resource locking with one owner per resource.

Two mechanisms, doing two different jobs:

* **The operating system lock** (``msvcrt.locking`` / ``fcntl.flock``) is what
  makes this exclusive *across processes*. It is also the only part that
  survives a crash: the kernel drops the lock when the last descriptor closes,
  no matter how the process died. Nothing here needs to run for that to happen.
* **The in-process registry** is what makes it strict *within* one interpreter.
  It exists because an OS lock alone is not enough in practice: a library that
  keeps its own reference count can hand the same lock to a second caller
  without ever asking the OS (``deskweave_plugin_wasm.locking`` does exactly
  that, deliberately, for a stateless store). This registry never references
  counts: the second claim is refused.

Design decisions, stated rather than implied:

* **Acquire is non-blocking and never retried.** A failed acquisition is an
  answer, not an invitation to spin. Deadlock needs a cycle of *waiting*
  processes; nothing here waits, so no such cycle can form. The fixed ordering
  is not a substitute for that - it makes the failure point deterministic and
  reproducible, and it is what keeps two partially-acquired guards from both
  proceeding.
* **One key is one lock file.** Ordering, deduplication and the registry all use
  ``LockSpec.key`` (the normalised lock-file path), because that - not the
  resource path - is the object the OS is asked about. Two resources that map
  to one lock file are deduplicated rather than locked twice: a second
  ``flock``/``locking`` call on a second descriptor of a file this process
  already locked is refused by the OS, and would be misreported as a conflict.
* **Release is bound to ownership, not to a ``finally``.** A guard only removes
  registry entries whose token is its own, and only closes descriptors it
  opened. A guard whose creation failed can therefore never free the locks of
  the guard that is still running.
* **``release()`` never raises.** It is the last step of teardown; an exception
  there would replace the real reason the caller is shutting down. Failures are
  logged, and closing the descriptor releases the lock anyway.
"""

from __future__ import annotations

import contextlib
import errno
import logging
import os
import sys
import threading
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .errors import LockError, LockInUseError, LockUnavailableError
from .paths import LockSpec, describe, ensure_supported

logger = logging.getLogger("deskweave.lockfile")

#: errno values that mean "somebody else has it" rather than "it is broken".
#: ``EACCES`` is here because that is what ``msvcrt.locking`` reports for a lock
#: violation; a permission problem with the *file* surfaces from ``os.open``,
#: which is classified separately.
_BUSY = tuple(
    code
    for code in (
        getattr(errno, "EACCES", None),
        getattr(errno, "EAGAIN", None),
        getattr(errno, "EWOULDBLOCK", None),
        getattr(errno, "EDEADLK", None),
        getattr(errno, "EDEADLOCK", None),
    )
    if code is not None
)

_GUARD = threading.Lock()
_REGISTRY: dict[str, str] = {}


@dataclass
class _Held:
    key: str
    fd: int
    backend: str
    lock_path: Path


class LockGuard:
    """One acquisition, holding zero or more OS locks until released.

    Instances are not shared and not reused: ``acquire_many`` creates one, the
    caller releases it once. Releasing twice is a no-op.
    """

    __slots__ = ("_entries", "_released", "_token")

    def __init__(self, token: str, entries: tuple[_Held, ...]) -> None:
        self._token = token
        self._entries = entries
        self._released = False

    @property
    def released(self) -> bool:
        return self._released

    @property
    def keys(self) -> tuple[str, ...]:
        """Lock keys held, in acquisition order. For tests and diagnostics."""
        return tuple(held.key for held in self._entries)

    @property
    def lock_paths(self) -> tuple[Path, ...]:
        return tuple(held.lock_path for held in self._entries)

    def release(self) -> None:
        """Drop every lock this guard owns. Never raises."""
        if self._released:
            return
        self._released = True
        with _GUARD:
            for held in reversed(self._entries):
                _close_quietly(held)
                if _REGISTRY.get(held.key) == self._token:
                    del _REGISTRY[held.key]
            self._entries = ()

    def __enter__(self) -> LockGuard:
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()


def order_specs(specs: Sequence[LockSpec]) -> list[LockSpec]:
    """Deduplicate by lock key and sort ascending - the one global order.

    Every entry point funnels through :func:`acquire_many`, so the order is a
    property of the code rather than a convention callers have to remember.
    """
    seen: dict[str, LockSpec] = {}
    for spec in specs:
        seen.setdefault(spec.key, spec)
    return sorted(seen.values(), key=lambda spec: spec.key)


def acquire_many(specs: Sequence[LockSpec]) -> LockGuard:
    """Take every lock or none of them.

    The whole claim-then-acquire sequence runs inside one ``threading.Lock`` and
    contains **no** ``await``: there is no point at which a second task in this
    interpreter could observe a half-claimed registry.
    """
    ordered = order_specs(specs)
    if not ordered:
        raise LockError("no lock specs were requested")

    token = uuid.uuid4().hex
    entries: list[_Held] = []

    with _GUARD:
        for spec in ordered:
            ensure_supported(spec)
            if spec.key in _REGISTRY:
                raise LockInUseError(
                    "this process already holds a runtime lock for this resource; one "
                    "process may own a resource only once",
                    same_process=True,
                    details=describe(spec),
                )

        for spec in ordered:
            _REGISTRY[spec.key] = token

        try:
            for spec in ordered:
                entries.append(_acquire_one(spec))
        except BaseException:
            # Undo in reverse: the OS locks first (closing them is what actually
            # frees the resource), then this call's registry entries. The original
            # exception is what the caller must see.
            for held in reversed(entries):
                _close_quietly(held)
            for spec in ordered:
                if _REGISTRY.get(spec.key) == token:
                    del _REGISTRY[spec.key]
            raise

    return LockGuard(token, tuple(entries))


def held_lock_keys() -> frozenset[str]:
    """Lock keys this process currently holds. For tests and diagnostics."""
    with _GUARD:
        return frozenset(_REGISTRY)


def _acquire_one(spec: LockSpec) -> _Held:
    fd = _open_lock_file(spec)
    try:
        backend = _lock_fd(fd, spec)
    except BaseException:
        with contextlib.suppress(OSError):
            os.close(fd)
        raise
    return _Held(key=spec.key, fd=fd, backend=backend, lock_path=spec.lock_path)


def _open_lock_file(spec: LockSpec) -> int:
    try:
        spec.lock_path.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
        return os.open(spec.lock_path, flags, 0o600)
    except OSError as exc:
        # Not a conflict: nobody else is holding anything, this process simply
        # cannot create the file. Reporting it as "in use" would tell the caller
        # to wait for a process that does not exist.
        raise LockUnavailableError(
            "the lock file could not be created; refusing to run unlocked",
            details={**describe(spec), "problem": str(exc)},
        ) from exc


def _lock_fd(fd: int, spec: LockSpec) -> str:
    """Take a non-blocking exclusive lock. Returns the backend used.

    Does not close ``fd`` on failure - the caller owns it, so there is exactly
    one place that closes a descriptor.
    """
    if sys.platform == "win32":
        import msvcrt

        try:
            if os.fstat(fd).st_size == 0:
                os.write(fd, b"\0")
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return "msvcrt"
        except OSError as exc:
            raise _classified(spec, exc) from exc

    try:
        import fcntl
    except ImportError as exc:  # pragma: no cover - no supported platform lacks both
        raise LockUnavailableError(
            "this platform has neither msvcrt nor fcntl, so an exclusive lock cannot be "
            "taken and this process will not run unlocked",
            details=describe(spec),
        ) from exc

    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return "flock"
    except OSError as exc:
        raise _classified(spec, exc) from exc


def _classified(spec: LockSpec, exc: OSError) -> LockError:
    if exc.errno in _BUSY:
        return LockInUseError(
            "another holder already has a lock on this resource; one resource may be owned "
            "by only one runtime at a time",
            same_process=False,
            details={**describe(spec), "problem": str(exc)},
        )
    return LockUnavailableError(
        "the exclusive lock could not be taken; refusing to run unlocked",
        details={**describe(spec), "problem": str(exc)},
    )


def _unlock_fd(fd: int, backend: str) -> None:
    if backend == "msvcrt":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        return
    import fcntl

    fcntl.flock(fd, fcntl.LOCK_UN)


def _close_quietly(held: _Held) -> None:
    """Release one OS lock. Closing the descriptor releases it either way."""
    try:
        _unlock_fd(held.fd, held.backend)
    except OSError as exc:
        logger.warning(
            "unlocking %s reported %s; closing the descriptor releases it anyway",
            held.lock_path,
            exc,
        )
    finally:
        with contextlib.suppress(OSError):
            os.close(held.fd)


__all__ = ["LockGuard", "acquire_many", "held_lock_keys", "order_specs"]
