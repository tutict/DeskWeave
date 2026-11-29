"""Identity, scopes, task ownership and the route authorisation table.

Two orthogonal concepts drive authorisation:

``Scope``
    Route-level *capability*: may this credential call this route at all?
``TaskReach``
    Instance-level *extent*: which task records may it see once it is in?

Keeping them separate lets one route table serve both identities. The table
declares only scopes (a single value per route/method); reach travels with the
credential and is applied by the handlers through :class:`CallContext`. Encoding
reach as extra scopes would force ``tasks:read_own`` / ``tasks:read_all`` and
turn the table back into a per-identity ``if`` chain.

Nothing here touches HTTP: the module is pure data plus pure functions so the
rules can be unit-tested without a server.
"""

from __future__ import annotations

import hmac
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from deskweave_contracts import DeskWeaveError

#: Task/artifact identifiers accepted by the router. Anything else is a syntax
#: mismatch (404), never an authorisation failure.
ID_PATTERN = r"[A-Za-z0-9_-]{1,64}"


class Identity(StrEnum):
    """Who is calling."""

    UI = "ui"
    AGENT = "agent"


class TaskReach(StrEnum):
    """How far a credential can see into the task store."""

    ALL = "all"
    OWN = "own"


class Scope(StrEnum):
    """Route-level capabilities, named ``resource:action``."""

    RUNTIME_READ = "runtime:read"
    RUNTIME_DIAGNOSTICS = "runtime:diagnostics"
    RUNTIME_SHUTDOWN = "runtime:shutdown"
    TASKS_READ = "tasks:read"
    TASKS_CREATE = "tasks:create"
    TASKS_CONFIRM = "tasks:confirm"
    TASKS_CANCEL = "tasks:cancel"
    EVENTS_READ = "events:read"
    ARTIFACTS_READ = "artifacts:read"
    ARTIFACTS_PREVIEW = "artifacts:preview"
    ARTIFACTS_OPEN = "artifacts:open"
    PLUGINS_READ = "plugins:read"
    PLUGINS_IMPORT = "plugins:import"
    PLUGINS_APPROVE = "plugins:approve"
    PLUGINS_ACTIVATE = "plugins:activate"
    PLUGINS_REVOKE = "plugins:revoke"
    PLUGINS_UNINSTALL = "plugins:uninstall"
    PLUGINS_INVOKE = "plugins:invoke"


#: What a restricted agent may do. ``/health`` (diagnostics) and ``/events`` are
#: deliberately absent: the first exposes the database path and recovery details
#: through a required contract field, the second exposes the whole task state
#: machine. Both are refusal-by-route, not redaction: nothing in the response
#: shape has to change for either identity.
AGENT_SCOPES: frozenset[Scope] = frozenset(
    {
        Scope.RUNTIME_READ,
        Scope.TASKS_READ,
        Scope.TASKS_CREATE,
        Scope.ARTIFACTS_READ,
        Scope.PLUGINS_READ,
        Scope.PLUGINS_INVOKE,
    }
)

#: Sentinel for "this method needs no credential at all".
NO_AUTH: Any = object()

#: Methods answered before the route table is consulted. ``OPTIONS`` carries no
#: credentials (browsers omit ``Authorization`` on preflight), so requiring one
#: would silently break CORS. Registered explicitly rather than skipped.
NO_AUTH_METHODS: frozenset[str] = frozenset({"OPTIONS"})


class ScopeDenied(DeskWeaveError):
    """403: authenticated, but not allowed.

    Distinct from ``permission_denied`` (a business rule about a specific
    resource) and ``browser_access_denied`` (an adapter policy). Route-level
    denials carry only ``required_scope``; instance-level denials also carry
    ``reach`` so the two layers stay distinguishable in tests and in logs.
    """

    code = "insufficient_scope"

    def __init__(self, scope: Scope | None, *, reach: TaskReach | None = None) -> None:
        details: dict[str, Any] = {"required_scope": scope.value if scope else None}
        if reach is not None:
            details["reach"] = reach.value
        message = f"missing scope {scope.value}" if scope else "route is not authorised"
        super().__init__(message, details=details)


@dataclass(frozen=True)
class Credential:
    """One accepted token and everything the server knows about it."""

    credential_id: str
    identity: Identity
    token: str
    scopes: frozenset[Scope]
    task_reach: TaskReach


class CredentialSet:
    """An immutable set of credentials with constant-time lookup.

    Deliberately *not* a ``dict[token, Credential]``: string hashing short
    circuits on the first differing byte inside a bucket, so a dict lookup is not
    an equal-time comparison. The linear scan over ``hmac.compare_digest`` keeps
    the existing timing property, and it never breaks early so "first match" and
    "second match" cost the same.
    """

    def __init__(self, credentials: Iterable[Credential]) -> None:
        self._credentials: tuple[Credential, ...] = tuple(credentials)
        if not self._credentials:
            raise ValueError("at least one credential is required")
        seen_tokens: list[str] = []
        seen_ids: set[str] = set()
        for credential in self._credentials:
            if not credential.token or not credential.token.strip():
                raise ValueError(f"credential {credential.credential_id} has an empty token")
            if not credential.credential_id:
                raise ValueError("every credential needs a credential_id")
            if credential.credential_id in seen_ids:
                raise ValueError(f"duplicate credential_id {credential.credential_id}")
            seen_ids.add(credential.credential_id)
            if any(hmac.compare_digest(credential.token, other) for other in seen_tokens):
                raise ValueError("two credentials share the same token")
            seen_tokens.append(credential.token)

    def __len__(self) -> int:
        return len(self._credentials)

    @property
    def credentials(self) -> tuple[Credential, ...]:
        return self._credentials

    def resolve(self, headers: Any) -> Credential | None:
        """Return the credential behind the presented token, or ``None``."""
        provided = presented_token(headers)
        if not provided:
            return None
        matched: Credential | None = None
        for credential in self._credentials:
            if hmac.compare_digest(provided, credential.token):
                matched = credential
        return matched


def presented_token(headers: Any) -> str:
    """Read the token from ``Authorization: Bearer`` or ``X-DeskWeave-Token``."""
    header = headers.get("Authorization", "")
    if header.startswith("Bearer "):
        return header[len("Bearer ") :]
    return headers.get("X-DeskWeave-Token", "")


class IssuedTaskRegistry:
    """Which tasks each credential created, within this runtime process.

    Written by the server after ``POST /tasks`` succeeds; no request parameter
    can name or forge ownership. Keyed by ``credential_id`` so the token never
    appears in a data structure or a log line. Not persisted: the lifetime of a
    credential is the lifetime of its visibility, which matches the existing
    "rotation is restart" model for the runtime token.

    No eviction: dropping an id would make an agent silently lose sight of a task
    it created, which is worse than the (bounded, tiny) memory cost.
    """

    def __init__(self) -> None:
        self._by_credential: dict[str, dict[str, None]] = {}

    def record(self, credential_id: str, task_id: str) -> None:
        self._by_credential.setdefault(credential_id, {})[task_id] = None

    def issued(self, credential_id: str) -> frozenset[str]:
        return frozenset(self._by_credential.get(credential_id, ()))

    def ordered(self, credential_id: str) -> tuple[str, ...]:
        """Task ids in creation order (stable iteration for list responses)."""
        return tuple(self._by_credential.get(credential_id, ()))


@dataclass(frozen=True)
class CallContext:
    """Per-request authorisation context handed to the endpoint handlers."""

    credential: Credential
    issued: IssuedTaskRegistry

    @property
    def identity(self) -> Identity:
        return self.credential.identity

    @property
    def reach(self) -> TaskReach:
        return self.credential.task_reach

    def may_see_task(self, task_id: str) -> bool:
        if self.reach is TaskReach.ALL:
            return True
        return task_id in self.issued.issued(self.credential.credential_id)

    def may_see_artifact(self, task_id: str | None) -> bool:
        if self.reach is TaskReach.ALL:
            return True
        return task_id is not None and self.may_see_task(task_id)


@dataclass(frozen=True)
class RouteSpec:
    """One route pattern and the decision for each method it accepts."""

    pattern: str
    methods: Mapping[str, Any]
    filter_instance: bool = False

    def __post_init__(self) -> None:
        if not self.pattern.startswith("/"):
            raise ValueError(f"route pattern must start with '/': {self.pattern}")
        if not self.methods:
            raise ValueError(f"route {self.pattern} declares no methods")


def _compile(pattern: str) -> re.Pattern[str]:
    """Turn ``/tasks/{id}/confirm`` into an anchored regex with group ``id``."""
    parts: list[str] = []
    for chunk in re.split(r"(\{[a-z_]+\})", pattern):
        if not chunk:
            continue
        if chunk.startswith("{") and chunk.endswith("}"):
            parts.append(rf"(?P<{chunk[1:-1]}>{ID_PATTERN})")
        else:
            parts.append(re.escape(chunk))
    return re.compile("^" + "".join(parts) + "$")


#: The single source of truth for route authorisation. Order matters only in that
#: the first matching pattern wins; every pattern here is anchored so the
#: concrete routes cannot shadow each other.
ROUTE_TABLE: tuple[RouteSpec, ...] = (
    RouteSpec("/health", {"GET": Scope.RUNTIME_DIAGNOSTICS}),
    RouteSpec("/adapters", {"GET": Scope.RUNTIME_READ}),
    RouteSpec("/events", {"GET": Scope.EVENTS_READ}),
    RouteSpec(
        "/tasks",
        {"GET": Scope.TASKS_READ, "POST": Scope.TASKS_CREATE},
        filter_instance=True,
    ),
    RouteSpec("/tasks/{id}", {"GET": Scope.TASKS_READ}, filter_instance=True),
    RouteSpec("/tasks/{id}/confirm", {"POST": Scope.TASKS_CONFIRM}),
    RouteSpec("/tasks/{id}/cancel", {"POST": Scope.TASKS_CANCEL}),
    RouteSpec("/artifacts/{id}", {"GET": Scope.ARTIFACTS_READ}, filter_instance=True),
    RouteSpec("/artifacts/{id}/preview", {"GET": Scope.ARTIFACTS_PREVIEW}),
    RouteSpec("/artifacts/{id}/open", {"POST": Scope.ARTIFACTS_OPEN}),
    RouteSpec("/plugins", {"GET": Scope.PLUGINS_READ}),
    RouteSpec("/plugins/import", {"POST": Scope.PLUGINS_IMPORT}),
    RouteSpec("/plugins/{id}/approve", {"POST": Scope.PLUGINS_APPROVE}),
    RouteSpec("/plugins/{id}/activate", {"POST": Scope.PLUGINS_ACTIVATE}),
    RouteSpec("/plugins/{id}/revoke", {"POST": Scope.PLUGINS_REVOKE}),
    RouteSpec("/plugins/{id}/uninstall", {"POST": Scope.PLUGINS_UNINSTALL}),
    RouteSpec("/plugins/{id}/invoke", {"POST": Scope.PLUGINS_INVOKE}),
    RouteSpec("/shutdown", {"POST": Scope.RUNTIME_SHUTDOWN}),
)


@dataclass(frozen=True)
class RouteHit:
    """A matched route: the spec plus the regex groups from the concrete path."""

    spec: RouteSpec
    params: Mapping[str, str] = field(default_factory=dict)


class Router:
    """Compiled view of a :class:`RouteSpec` sequence."""

    def __init__(self, routes: Iterable[RouteSpec] = ROUTE_TABLE) -> None:
        self._compiled: tuple[tuple[RouteSpec, re.Pattern[str]], ...] = tuple(
            (spec, _compile(spec.pattern)) for spec in routes
        )

    @property
    def specs(self) -> tuple[RouteSpec, ...]:
        return tuple(spec for spec, _ in self._compiled)

    def match(self, route: str) -> RouteHit | None:
        """Match a normalised path. Pure syntax: identity is not consulted."""
        for spec, pattern in self._compiled:
            found = pattern.match(route)
            if found is not None:
                return RouteHit(spec=spec, params=found.groupdict())
        return None


__all__ = [
    "AGENT_SCOPES",
    "ID_PATTERN",
    "NO_AUTH",
    "NO_AUTH_METHODS",
    "ROUTE_TABLE",
    "CallContext",
    "Credential",
    "CredentialSet",
    "Identity",
    "IssuedTaskRegistry",
    "RouteHit",
    "RouteSpec",
    "Router",
    "Scope",
    "ScopeDenied",
    "TaskReach",
    "presented_token",
]
