"""Resource identity for file locks.

Three different questions live here, and they are *not* the same question:

1. **Lexical normalisation** - ``os.path.normpath``/``normcase``: collapses
   ``..`` and, on Windows, case and separators. Touches no filesystem object,
   so it cannot see through a symlink.
2. **Resolution** - :meth:`Path.resolve` / ``os.path.realpath``: asks the
   operating system about the parts of the path that exist, which is what turns
   a symlink or a Windows junction into its target.
3. **Object identity** - ``os.path.samefile`` / inode / file index: the only
   answer that is unconditionally authoritative, and the only one that requires
   the target to exist. It belongs in assertions, not in the locking path: a
   lock has to be establishable before the resource exists.

This module does (1) and (2) to produce a **key**, and never needs (3). The key
must be a function of the resolved path, so that one resource reached two ways
produces one key - the "reports success and excludes nobody" failure only
happens when two spellings produce two keys.

Order matters and is not negotiable::

    expanduser -> resolve(strict=False) -> normcase

``~`` is not special to ``resolve`` (``Path("~").resolve()`` is ``<cwd>/~``), so
expanding after resolving would invent a directory literally named ``~``.
"""

from __future__ import annotations

import contextlib
import os
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from .errors import LockUnavailableError

#: Lock file for a *directory* resource, created inside it. Keeping it inside
#: means "can I lock this directory" never depends on the parent being writable.
DIRECTORY_LOCK_NAME = ".deskweave.lock"

#: Lock file for a *file* resource, created beside it (``deskweave.db.lock``).
#: Never the resource itself: SQLite keeps its own byte-range locks on its file,
#: and a second, unrelated lock range in the same file is a hazard nobody needs.
FILE_LOCK_SUFFIX = ".lock"

ResourceKind = Literal["directory", "file"]

#: ``GetDriveTypeW`` answers that mean "do not claim this path is exclusive".
_DRIVE_UNKNOWN = 0
_DRIVE_NO_ROOT_DIR = 1
_DRIVE_REMOTE = 4


@dataclass(frozen=True)
class LockSpec:
    """One resource, normalised, plus the lock file that stands for it.

    ``resource`` is the normalised path the caller asked about; ``lock_path`` is
    the object actually locked. Two different resources can map to one lock file
    (see :func:`lock_path_for`), which is why callers must not assume a 1:1
    ratio between specs and lock files.
    """

    role: str
    resource: Path
    lock_path: Path

    @property
    def key(self) -> str:
        """Identity of the object being locked: what ordering and dedupe use."""
        return os.path.normcase(str(self.lock_path))

    @property
    def resource_key(self) -> str:
        """Identity of the resource itself, for diagnostics."""
        return os.path.normcase(str(self.resource))


def normalize_resource(resource: str | Path) -> Path:
    """``expanduser -> resolve(strict=False)``.

    ``strict=False`` is required, not a convenience: a lock must be obtainable
    for a database file that has not been created yet.
    """
    raw = str(resource)
    if not raw.strip():
        raise LockUnavailableError(
            "an empty path names no resource, so no lock can be attributed to it",
            details={"path": raw},
        )
    expanded = os.path.expanduser(raw)
    try:
        return Path(expanded).resolve(strict=False)
    except (OSError, ValueError) as exc:  # pragma: no cover - platform dependent
        raise LockUnavailableError(
            "the resource path cannot be resolved, so no lock can be attributed to it; "
            "refusing to run unlocked",
            details={"path": raw, "problem": str(exc)},
        ) from exc


def resource_key(resource: str | Path) -> str:
    """Normalised identity of a resource: the documented entry point for keys."""
    return os.path.normcase(str(normalize_resource(resource)))


def lock_path_for(resource: str | Path, *, kind: ResourceKind = "file") -> Path:
    """Return the stable lock file that stands for ``resource``.

    * ``kind="directory"`` -> ``<dir>/.deskweave.lock`` (inside it)
    * ``kind="file"`` -> ``<file>.lock`` (beside it)

    Both rules are pure functions of the *resolved* path, so a relative spelling
    cannot produce a second lock file that depends on the working directory.
    """
    target = normalize_resource(resource)
    if kind == "directory":
        return target / DIRECTORY_LOCK_NAME
    try:
        return target.with_name(target.name + FILE_LOCK_SUFFIX)
    except ValueError as exc:
        raise LockUnavailableError(
            "this path has no file name to derive a lock file from",
            details={"path": str(target), "problem": str(exc)},
        ) from exc


def spec_for(resource: str | Path, *, role: str, kind: ResourceKind = "file") -> LockSpec:
    """Build a :class:`LockSpec` from a resource path."""
    target = normalize_resource(resource)
    return LockSpec(role=role, resource=target, lock_path=lock_path_for(target, kind=kind))


def ensure_supported(spec: LockSpec) -> None:
    """Refuse resources whose exclusivity cannot be guaranteed.

    Refusing is the point. A warning followed by a lock that silently excludes
    nobody is worse than a clear failure, because it looks like protection.
    """
    if os.path.islink(spec.lock_path):
        raise LockUnavailableError(
            "the lock file is a symbolic link; replacing it would let two resources share "
            "one lock, or point the lock outside the directory",
            details={"lock_path": str(spec.lock_path), "role": spec.role},
        )
    if sys.platform == "win32":
        _reject_unc(spec)
        _reject_remote_drive(spec)
        return
    if case_insensitive_volume(spec.lock_path.parent):
        raise LockUnavailableError(
            "this filesystem ignores case but os.path.normcase is an identity on this "
            "platform, so two spellings of one path would produce two keys and two locks",
            details={"role": spec.role, "container": str(spec.lock_path.parent)},
        )


def case_insensitive_volume(container: Path) -> bool:
    """Probe ``container`` for case folding. Raises rather than guessing.

    On a case-insensitive volume two spellings of one path are one object, but
    ``os.path.normcase`` only folds on Windows - so on POSIX such a volume would
    give two keys, two lock files and two "owners". The probe creates one
    uniquely named file, asks for its lower-case twin and compares identity.
    """
    try:
        container.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise LockUnavailableError(
            "the directory that would hold the lock file cannot be created, so no lock can "
            "be established",
            details={"container": str(container), "problem": str(exc)},
        ) from exc
    token = uuid.uuid4().hex
    probe = container / f".DWCaseProbe-{token}"
    variant = container / f".dwcaseprobe-{token}"
    try:
        probe.write_bytes(b"")
    except OSError as exc:
        raise LockUnavailableError(
            "cannot determine whether this filesystem folds case, so exclusivity cannot "
            "be guaranteed; refusing to assume it is case-sensitive",
            details={"container": str(container), "problem": str(exc)},
        ) from exc
    try:
        if not variant.exists():
            return False
        try:
            same = os.path.samefile(probe, variant)
        except OSError as exc:
            raise LockUnavailableError(
                "the case probe found a second entry it cannot compare; refusing to assume "
                "the filesystem is case-sensitive",
                details={"container": str(container), "problem": str(exc)},
            ) from exc
        if not same:
            raise LockUnavailableError(
                "the case probe found an unrelated entry at its own lower-case name; "
                "the container is not a trustworthy place to probe",
                details={"container": str(container)},
            )
        return True
    finally:
        for path in (probe, variant):
            with contextlib.suppress(OSError):
                path.unlink()


def _is_unc(text: str) -> bool:
    """True for ``\\\\server\\share`` and for the extended-length UNC form."""
    windows = text.replace("/", "\\")
    lowered = windows.lower()
    if lowered.startswith("\\\\?\\unc\\"):
        return True
    if lowered.startswith("\\\\?\\"):
        windows = windows[4:]
    return windows.startswith("\\\\")


def _reject_unc(spec: LockSpec) -> None:
    text = str(spec.resource)
    if _is_unc(text) or _is_unc(str(spec.lock_path)):
        raise LockUnavailableError(
            "UNC paths are not supported: exclusive locks over SMB are not guaranteed, and "
            "two shares can alias one directory",
            details={"role": spec.role, "path": text},
        )


def drive_type(root: str) -> int:
    """``GetDriveTypeW`` for a drive root. Separate function so it can be faked."""
    import ctypes

    return int(ctypes.windll.kernel32.GetDriveTypeW(str(root)))  # type: ignore[attr-defined]


def _reject_remote_drive(spec: LockSpec) -> None:
    drive, _tail = os.path.splitdrive(str(spec.resource))
    if not drive:
        return
    root = drive + os.sep
    kind = drive_type(root)
    if kind == _DRIVE_REMOTE:
        raise LockUnavailableError(
            "the data directory is on a mapped network drive, where an exclusive lock is "
            "not guaranteed; use a local path",
            details={"role": spec.role, "path": str(spec.resource), "drive_type": kind},
        )
    if kind in (_DRIVE_UNKNOWN, _DRIVE_NO_ROOT_DIR):
        raise LockUnavailableError(
            "the data directory's drive is not available, so no lock can be established",
            details={"role": spec.role, "path": str(spec.resource), "drive_type": kind},
        )


def describe(spec: LockSpec) -> dict[str, Any]:
    """Diagnostic payload for error details. Never used to decide anything."""
    return {
        "role": spec.role,
        "resource": str(spec.resource),
        "lock_path": str(spec.lock_path),
        "key": spec.key,
    }


__all__ = [
    "DIRECTORY_LOCK_NAME",
    "FILE_LOCK_SUFFIX",
    "LockSpec",
    "ResourceKind",
    "case_insensitive_volume",
    "describe",
    "drive_type",
    "ensure_supported",
    "lock_path_for",
    "normalize_resource",
    "resource_key",
    "spec_for",
]
