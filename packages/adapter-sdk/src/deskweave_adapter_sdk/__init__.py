"""DeskWeave Adapter SDK."""

from __future__ import annotations

from .base import Adapter, PermissionChecker, ResourceResolver, validate_arguments
from .mock import MockAdapter, default_capabilities
from .opening import ArtifactLauncher
from .recovery import RecoverableOutput
from .registry import AdapterRegistry

__version__ = "0.0.1"

__all__ = [
    "Adapter",
    "AdapterRegistry",
    "ArtifactLauncher",
    "MockAdapter",
    "PermissionChecker",
    "RecoverableOutput",
    "ResourceResolver",
    "__version__",
    "default_capabilities",
    "validate_arguments",
]
