"""Strict, stdlib-only file locks for DeskWeave resources.

The public surface is deliberately small: build specs from paths, hand them to
:func:`acquire_many`, release the guard. Nothing here knows what a runtime is.
"""

from __future__ import annotations

from .errors import LockError, LockInUseError, LockUnavailableError
from .guard import LockGuard, acquire_many, held_lock_keys, order_specs
from .paths import LockSpec, lock_path_for, normalize_resource, resource_key, spec_for

__all__ = [
    "LockError",
    "LockGuard",
    "LockInUseError",
    "LockSpec",
    "LockUnavailableError",
    "acquire_many",
    "held_lock_keys",
    "lock_path_for",
    "normalize_resource",
    "order_specs",
    "resource_key",
    "spec_for",
]
