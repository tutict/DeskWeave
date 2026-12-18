"""Token-gated, loopback-only HTTP control API.

The desktop shell (and local tooling) talk to the runtime through this small JSON
API. It is the *only* way the webview can reach the runtime, and it never exposes
the runtime token, filesystem paths or adapter internals.

Routes
------
``GET  /health``                  runtime health
``GET  /adapters``                registered adapter descriptors
``GET  /tasks``                   task views (optionally ``?status=``)
``POST /tasks``                   start a reference collection; returns immediately
``GET  /tasks/{id}``              one task view (task + candidate artifacts)
``POST /tasks/{id}/confirm``      execute the user's selection exactly once
``POST /tasks/{id}/cancel``       cancel a pending or running task
``GET  /artifacts/{id}``          artifact metadata (no local path)
``GET  /artifacts/{id}/preview``  artifact bytes, served from the store
``POST /artifacts/{id}/open``     hand the file to the OS (``reveal`` / ``open``)
``GET  /events``                  recent events
``POST /shutdown``                graceful shutdown

Every request must carry a credential (``Authorization: Bearer <token>`` or
``X-DeskWeave-Token``). The server binds to a loopback address only (enforced by
:class:`~deskweave_runtime.config.RuntimeConfig`).

Two identities are supported. The desktop UI holds every scope and sees every
task; an optional, separately configured agent credential holds a narrow subset
and only sees the tasks it created (see :mod:`.auth`). A request is processed in
a fixed order — authenticate, match the route, check the method, check the scope,
check the instance, then do the work — so an unauthenticated caller learns
nothing about which routes or resources exist.

Errors use one shape: ``{"error": {"code", "message", "details"}}`` so the UI can
branch on ``code`` without parsing prose.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import json
import logging
import socket
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

from pydantic import ValidationError as PydanticValidationError

from deskweave_contracts import (
    AdapterTimeoutError,
    ArtifactOpenError,
    ArtifactRef,
    CollectionRequest,
    ConfirmRequest,
    DeskWeaveError,
    NotFoundError,
    ReferenceTaskView,
    TaskStatus,
    ValidationError,
)

from ..artifacts import ACTIONS
from ..logging import get_logger
from ..references import public_artifact
from ..runtime import Runtime
from .auth import (
    AGENT_SCOPES,
    NO_AUTH,
    ROUTE_TABLE,
    CallContext,
    Credential,
    CredentialSet,
    Identity,
    IssuedTaskRegistry,
    RouteHit,
    Router,
    RouteSpec,
    Scope,
    ScopeDenied,
    TaskReach,
)

#: Upper bound for a request body. Every accepted body is a small JSON object.
MAX_BODY_BYTES = 64 * 1024

#: Default deadline for a control call, in seconds.
DEFAULT_REQUEST_TIMEOUT = 30.0

#: A confirmation drives Blender, which can legitimately take minutes.
CONFIRM_TIMEOUT = 240.0

#: Handing an artifact to the OS is quick unless the platform shell hangs; keep
#: it below the desktop bridge's own timeout so the caller gets a structured
#: open failure instead of a generic "runtime unreachable".
OPEN_TIMEOUT = 20.0

#: Extra wait beyond the request deadline before the handler thread stops
#: waiting for a blocked event loop and reports the timeout itself.
_CANCEL_GRACE = 5.0

#: Page size for task lists. ``reach=own`` applies it after filtering, never
#: before: truncating first would hide an agent's own task behind fifty others.
TASK_PAGE_LIMIT = 50

#: Methods that may carry a body.
_BODY_METHODS = frozenset({"POST", "PUT", "PATCH"})

#: Maps a stable error code to an HTTP status.
_STATUS_BY_CODE: dict[str, int] = {
    "unauthorized": 401,
    "validation_error": 400,
    "not_found": 404,
    "method_not_allowed": 405,
    "conflict": 409,
    "permission_denied": 403,
    "browser_access_denied": 403,
    "insufficient_scope": 403,
    "unsafe_resource": 422,
    "not_implemented": 501,
    "adapter_timeout_error": 504,
    "adapter_connection_error": 503,
    "adapter_execution_error": 502,
    "adapter_error": 502,
    "plugin_not_approved": 403,
    "plugin_capability_denied": 403,
    "plugin_not_found": 404,
    "plugin_integrity": 422,
    "plugin_store_locked": 409,
    "plugin_lifecycle": 409,
}

_PRIVATE_PLUGIN_DETAIL_KEYS = frozenset({"problem"})


@dataclass(frozen=True)
class Response:
    """A control API response: JSON payload or raw bytes."""

    status: int
    payload: dict[str, Any] | None = None
    body: bytes | None = None
    content_type: str = "application/json"
    headers: dict[str, str] = field(default_factory=dict)


def _error(code: str, message: str, details: dict[str, Any] | None = None) -> Response:
    if code.startswith("plugin_"):
        details = _public_plugin_details(details or {})
    return Response(
        status=_STATUS_BY_CODE.get(code, 500),
        payload={"error": {"code": code, "message": message, "details": details or {}}},
    )


def _public_plugin_details(details: dict[str, Any]) -> dict[str, Any]:
    """Keep host filesystem locations and OS diagnostics inside the Runtime."""
    public: dict[str, Any] = {}
    for key, value in details.items():
        normalised = key.lower()
        if "path" in normalised or normalised in _PRIVATE_PLUGIN_DETAIL_KEYS:
            continue
        if isinstance(value, dict):
            public[key] = _public_plugin_details(value)
        elif isinstance(value, list):
            public[key] = [
                _public_plugin_details(item) if isinstance(item, dict) else item for item in value
            ]
        else:
            public[key] = value
    return public


def _unauthorized(message: str = "a valid runtime token is required") -> Response:
    response = _error("unauthorized", message)
    response.headers["WWW-Authenticate"] = "Bearer"
    return response


def _method_not_allowed(hit: RouteHit, method: str) -> Response:
    """405 with the ``Allow`` header RFC 9110 requires."""
    allowed = sorted(hit.spec.methods)
    response = _error(
        "method_not_allowed",
        f"{method} is not allowed on {hit.spec.pattern}",
        {"allowed": allowed},
    )
    response.headers["Allow"] = ", ".join(allowed)
    return response


class _Handler(BaseHTTPRequestHandler):
    server_version = "DeskWeaveRuntime/0.1.0"

    @property
    def service(self) -> RuntimeService:
        return self.server.service  # type: ignore[attr-defined]

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    # ``PUT``/``DELETE``/``PATCH``/``HEAD`` exist only so unsupported methods
    # reach the router. Without them the stdlib answers 501 *before* any
    # authentication, which would let an unauthenticated caller map the surface.
    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    def do_PATCH(self) -> None:
        self._dispatch("PATCH")

    def do_HEAD(self) -> None:
        self._dispatch("HEAD")

    def do_OPTIONS(self) -> None:
        """Answer CORS preflight for loopback origins.

        The desktop shell talks over IPC and needs none of this; a browser-based
        dev session does. Preflight requests carry no ``Authorization`` header
        (browsers omit it), so authorisation is not required here — but only
        loopback origins are answered at all. Registered in ``NO_AUTH_METHODS``
        rather than silently skipped.
        """
        if _cors_origin(self.headers) is None:
            self._send(_unauthorized("cross-origin requests are not allowed"))
            return
        self._send(Response(204, payload={}))

    def _dispatch(self, method: str) -> None:
        """Authenticate, then route. One guard covers the whole path.

        Authentication used to sit outside the ``try``; a failure there produced
        a bare 500 with a traceback. It is now inside, because an unhandled
        exception is an information leak as surely as a wrong status code.
        """
        try:
            context = self.service.authenticate(self.headers)
            if context is None:
                self._send(_unauthorized())
                return

            body = b""
            if method in _BODY_METHODS:
                body, problem = self._read_body()
                if problem is not None:
                    self._send(problem)
                    return

            response = self.service.handle(context, method, self.path, body)
        except Exception as exc:
            self.service.logger.exception("control API request failed: %s %s", method, self.path)
            # Type name only: exception text can carry filesystem paths.
            response = _error("internal_error", f"request failed: {type(exc).__name__}")
        self._send(response)

    def _read_body(self) -> tuple[bytes, Response | None]:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return b"", _error("validation_error", "invalid Content-Length header")
        if length < 0:
            return b"", _error("validation_error", "invalid Content-Length header")
        if length > MAX_BODY_BYTES:
            return b"", _error(
                "validation_error",
                f"request body exceeds {MAX_BODY_BYTES} bytes",
                {"limit": MAX_BODY_BYTES},
            )
        return self.rfile.read(length) if length else b"", None

    def _send(self, response: Response) -> None:
        if response.body is not None:
            body = response.body
        else:
            body = json.dumps(response.payload or {}).encode("utf-8")
        self.send_response(response.status)
        self.send_header("Content-Type", response.content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        origin = _cors_origin(self.headers)
        if origin is not None:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Headers", "authorization, content-type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Vary", "origin")
        for key, value in response.headers.items():
            self.send_header(key, value)
        self.end_headers()
        if self.command == "HEAD":
            return
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        # Never log headers or bodies: they carry the token and user selections.
        self.service.logger.debug("%s - %s", self.address_string(), format % args)


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class _ServerV6(_Server):
    address_family = socket.AF_INET6


def _default_credentials(token: str, agent_token: str | None) -> CredentialSet:
    """Build the credential table from the two configured tokens.

    An unconfigured agent token means the agent identity does not exist at all:
    behaviour is byte-for-byte what it was before scopes existed. A blank or
    duplicate token is a configuration error and fails at startup rather than
    silently producing an identity nobody can audit.
    """
    credentials = [
        Credential(
            credential_id="ui",
            identity=Identity.UI,
            token=token,
            scopes=frozenset(Scope),
            task_reach=TaskReach.ALL,
        )
    ]
    if agent_token is not None:
        if not agent_token.strip():
            raise ValueError("agent token must be non-empty when configured")
        credentials.append(
            Credential(
                credential_id="agent",
                identity=Identity.AGENT,
                token=agent_token,
                scopes=AGENT_SCOPES,
                task_reach=TaskReach.OWN,
            )
        )
    return CredentialSet(credentials)


class RuntimeService:
    """Runs the control API on a background thread against the async runtime."""

    def __init__(
        self,
        runtime: Runtime,
        *,
        token: str,
        host: str | None = None,
        port: int | None = None,
        agent_token: str | None = None,
        credentials: CredentialSet | None = None,
        routes: tuple[RouteSpec, ...] = ROUTE_TABLE,
    ) -> None:
        if not token:
            raise ValueError("a non-empty token is required")
        self._runtime = runtime
        self._token = token
        self._host = host or runtime.config.host
        self._port = port if port is not None else runtime.config.port
        self._server: _Server | None = None
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._shutdown = asyncio.Event()
        self.logger: logging.Logger = get_logger("service")
        self._issued = IssuedTaskRegistry()
        self._router = Router(routes)
        self._credentials = credentials or _default_credentials(token, agent_token)

    @property
    def port(self) -> int:
        if self._server is not None:
            return int(self._server.server_address[1])
        return self._port

    @property
    def url(self) -> str:
        host = f"[{self._host}]" if ":" in self._host else self._host
        return f"http://{host}:{self.port}"

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        for credential in self._credentials.credentials:
            if credential.task_reach is not TaskReach.OWN:
                continue
            task_ids = await self._runtime.workflow.list_task_ids_by_owner(credential.credential_id)
            for task_id in task_ids:
                self._issued.record(credential.credential_id, task_id)
        server_class = _ServerV6 if ":" in self._host else _Server
        server = server_class((self._host, self._port), _Handler)
        server.service = self  # type: ignore[attr-defined]
        self._server = server
        self._thread = threading.Thread(
            target=server.serve_forever, name="deskweave-control-api", daemon=True
        )
        self._thread.start()
        self.logger.info("control API listening on %s", self.url)

    async def stop(self) -> None:
        if self._server is None:
            return
        await asyncio.to_thread(self._server.shutdown)
        self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)
        self._server = None
        self._thread = None
        self.logger.info("control API stopped")

    async def wait_shutdown(self) -> None:
        await self._shutdown.wait()

    def request_shutdown(self) -> None:
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._shutdown.set)

    # -- request handling (called from the server thread) -----------------
    @property
    def credentials(self) -> CredentialSet:
        """Accepted credentials. Read-only; exposed for startup diagnostics."""
        return self._credentials

    @property
    def routes(self) -> tuple[RouteSpec, ...]:
        return self._router.specs

    def authenticate(self, headers: Any) -> CallContext | None:
        """Resolve the presented token; ``None`` means "unrecognised" → 401.

        A resolver failure fails closed: an exception must never turn into
        "no credential required".
        """
        try:
            credential = self._credentials.resolve(headers)
        except Exception:
            self.logger.exception("credential resolution failed")
            return None
        if credential is None:
            return None
        return CallContext(credential=credential, issued=self._issued)

    def is_authorized(self, headers: Any) -> bool:
        """Yes/no form of :meth:`authenticate`.

        The request path needs the full context, so it calls ``authenticate``
        directly; this predicate currently has no production caller.
        """
        return self.authenticate(headers) is not None

    def handle(self, context: CallContext, method: str, path: str, body: bytes = b"") -> Response:
        """Route one authenticated request. Never raises ``DeskWeaveError``."""
        split = urlsplit(path)
        route = split.path.rstrip("/") or "/"
        query = parse_qs(split.query)

        try:
            return self._route(context, method, route, query, body)
        except DeskWeaveError as exc:
            info = exc.to_info()
            return _error(info.code, info.message, info.details)
        except PydanticValidationError as exc:
            return _error(
                "validation_error",
                "request payload failed validation",
                {"errors": _pydantic_messages(exc)},
            )

    def _route(
        self,
        context: CallContext,
        method: str,
        route: str,
        query: dict[str, list[str]],
        body: bytes,
    ) -> Response:
        """Fixed order: syntax → method → scope → instance → business.

        The order is the whole point. Matching first means a malformed id is a
        404 and never a 403, so route syntax leaks nothing about identity;
        checking the method before the scope means an unauthorised caller cannot
        turn 405/403 differences into a route inventory beyond what the 403
        already reveals; checking the scope before any resource lookup means
        "does not exist" and "not yours" stay indistinguishable.
        """
        hit = self._router.match(route)
        if hit is None:
            # Never echo the raw path: it is attacker-controlled.
            return _error("not_found", "no such route")

        if method not in hit.spec.methods:
            return _method_not_allowed(hit, method)

        decision = hit.spec.methods[method]
        if decision is not NO_AUTH:
            if not isinstance(decision, Scope):
                # A route declared without a decision is a bug; deny anyway.
                raise ScopeDenied(None)
            if decision not in context.credential.scopes:
                raise ScopeDenied(decision)

        return self._invoke(context, method, hit, query, body)

    def _invoke(
        self,
        context: CallContext,
        method: str,
        hit: RouteHit,
        query: dict[str, list[str]],
        body: bytes,
    ) -> Response:
        pattern = hit.spec.pattern
        params = hit.params
        if pattern == "/health":
            return Response(200, self._run(self._health()))
        if pattern == "/adapters":
            return Response(200, self._run(self._adapters()))
        if pattern == "/events":
            return Response(200, self._events())
        if pattern == "/tasks":
            if method == "GET":
                return Response(200, self._run(self._tasks(context, query)))
            return self._start_collection(context, body)
        if pattern == "/tasks/{id}":
            return Response(200, self._run(self._view(context, params["id"])))
        if pattern == "/tasks/{id}/confirm":
            return self._confirm(params["id"], body)
        if pattern == "/tasks/{id}/cancel":
            return Response(200, self._run(self._cancel(params["id"])))
        if pattern == "/artifacts/{id}":
            return self._artifact_metadata(context, params["id"])
        if pattern == "/artifacts/{id}/preview":
            return self._preview(context, params["id"])
        if pattern == "/artifacts/{id}/open":
            return self._open_artifact(context, params["id"], body)
        if pattern == "/plugins":
            return Response(200, self._run(self._runtime.plugins.list_plugins()))
        if pattern == "/plugins/import":
            payload = _json_object(body)
            directory = payload.get("directory")
            if not isinstance(directory, str) or not directory.strip():
                raise ValidationError("directory must be a non-empty string")
            return Response(200, self._run(self._runtime.plugins.import_directory(directory)))
        if pattern == "/plugins/{id}/approve":
            payload = _json_object(body)
            capabilities = payload.get("capabilities")
            if not isinstance(capabilities, list) or not all(
                isinstance(item, str) for item in capabilities
            ):
                raise ValidationError("capabilities must be a list of strings")
            return Response(
                200, self._run(self._runtime.plugins.approve(params["id"], capabilities))
            )
        if pattern == "/plugins/{id}/activate":
            _json_object(body)
            return Response(200, self._run(self._runtime.plugins.activate(params["id"])))
        if pattern == "/plugins/{id}/revoke":
            _json_object(body)
            return Response(200, self._run(self._runtime.plugins.revoke(params["id"])))
        if pattern == "/plugins/{id}/uninstall":
            _json_object(body)
            return Response(200, self._run(self._runtime.plugins.uninstall(params["id"])))
        if pattern == "/plugins/{id}/invoke":
            payload = _json_object(body)
            plugin_payload = payload.get("payload")
            if not isinstance(plugin_payload, dict):
                raise ValidationError("payload must be a JSON object")
            return Response(
                200,
                {"result": self._run(self._runtime.plugins.invoke(params["id"], plugin_payload))},
            )
        if pattern == "/shutdown":
            self.request_shutdown()
            return Response(200, {"status": "shutting_down"})
        raise AssertionError(f"route {pattern} has no handler")

    # -- endpoints --------------------------------------------------------
    def _start_collection(self, context: CallContext, body: bytes) -> Response:
        payload = _json_object(body)
        request = CollectionRequest.model_validate(payload)
        owner_credential_id = (
            context.credential.credential_id if context.reach is TaskReach.OWN else None
        )
        view = self._run(self._collect(request, owner_credential_id))
        task_id = view["task"]["task_id"]
        # Ownership is written here, by the server, after the task exists. No
        # request parameter can name or forge it. If this raises, the request
        # fails rather than returning a task the caller will never see again.
        context.issued.record(context.credential.credential_id, task_id)
        return Response(202, view, headers={"Location": f"/tasks/{task_id}"})

    def _confirm(self, task_id: str, body: bytes) -> Response:
        payload = _json_object(body)
        request = ConfirmRequest.model_validate(payload)
        view = self._run(self._confirm_task(task_id, request), timeout=CONFIRM_TIMEOUT)
        return Response(200, view)

    def _require_artifact(
        self, context: CallContext, artifact_id: str, scope: Scope
    ) -> ArtifactRef:
        """Load an artifact and enforce the caller's task reach on its owner.

        Every artifact route (metadata, preview bytes, OS open) must pass through
        here: having the scope is not the same as being allowed to see the task
        that produced the artifact.
        """
        artifact = self._run(self._runtime.artifacts.get(artifact_id))
        if not context.may_see_artifact(artifact.task_id):
            raise ScopeDenied(scope, reach=context.reach)
        return artifact

    def _artifact_metadata(self, context: CallContext, artifact_id: str) -> Response:
        """Artifact metadata (no ``uri``), filtered by reach.

        The artifact has to be read before its owner is known, so this route
        answers 404 for an unknown id and 403 for a known-but-foreign one. That
        is the one place where "exists" is observable to an agent, and it is
        unavoidable without denormalising ownership onto the artifact; ids are
        32 random hex characters, so it is not enumerable.
        """
        artifact = self._require_artifact(context, artifact_id, Scope.ARTIFACTS_READ)
        return Response(200, {"artifact": public_artifact(artifact)})

    def _preview(self, context: CallContext, artifact_id: str) -> Response:
        self._require_artifact(context, artifact_id, Scope.ARTIFACTS_PREVIEW)
        body, media_type = self._run(self._read_artifact(artifact_id))
        return Response(
            200,
            body=body,
            content_type=media_type,
            headers={"Content-Security-Policy": "default-src 'none'; sandbox"},
        )

    def _open_artifact(self, context: CallContext, artifact_id: str, body: bytes) -> Response:
        """Hand a verified artifact file to the OS (user-initiated).

        The response never contains the path: the webview asked for an id and an
        action, and gets an acknowledgement, not a filesystem location.
        """
        payload = _json_object(body)
        action = payload.get("action")
        if not isinstance(action, str):
            raise ValidationError(
                "an artifact action is required", details={"allowed": sorted(ACTIONS)}
            )
        self._require_artifact(context, artifact_id, Scope.ARTIFACTS_OPEN)
        try:
            opened = self._run(self._runtime.opener.open(artifact_id, action), timeout=OPEN_TIMEOUT)
        except AdapterTimeoutError as exc:
            raise ArtifactOpenError(
                "the operating system did not accept the launch in time",
                details={"action": action, "timeout_seconds": OPEN_TIMEOUT},
            ) from exc
        return Response(200, {"artifact": opened})

    async def _collect(
        self, request: CollectionRequest, owner_credential_id: str | None = None
    ) -> dict[str, Any]:
        task = await self._runtime.references.start_collection(
            request, owner_credential_id=owner_credential_id
        )
        return {"task": task.model_dump(mode="json"), "artifacts": []}

    async def _confirm_task(self, task_id: str, request: ConfirmRequest) -> dict[str, Any]:
        await self._runtime.references.confirm(task_id, request)
        return await self._view_payload(task_id)

    async def _cancel(self, task_id: str) -> dict[str, Any]:
        await self._runtime.references.cancel(task_id)
        return await self._view_payload(task_id)

    async def _view(self, context: CallContext, task_id: str) -> dict[str, Any]:
        """One task view, subject to the caller's reach.

        Checked before the lookup, so "not yours" and "does not exist" return
        the same 403 and cannot be told apart.
        """
        if not context.may_see_task(task_id):
            raise ScopeDenied(Scope.TASKS_READ, reach=context.reach)
        return await self._view_payload(task_id)

    async def _view_payload(self, task_id: str) -> dict[str, Any]:
        view: ReferenceTaskView = await self._runtime.references.get_view(task_id)
        return _serialise_view(view)

    async def _tasks(self, context: CallContext, query: dict[str, list[str]]) -> dict[str, Any]:
        raw_status = (query.get("status") or [None])[0]
        status: TaskStatus | None = None
        if raw_status:
            try:
                status = TaskStatus(raw_status)
            except ValueError as exc:
                raise ValidationError(
                    f"unknown task status {raw_status!r}",
                    details={"allowed": [item.value for item in TaskStatus]},
                ) from exc

        if context.reach is TaskReach.ALL:
            views = await self._runtime.references.list_views(status=status)
            return {"tasks": [_serialise_view(view) for view in views]}

        # reach=own must NOT go through list_views: that one applies LIMIT 50
        # before filtering, so an agent's own task would vanish behind fifty
        # tasks belonging to the UI. Filter first, then sort, then truncate.
        own: list[ReferenceTaskView] = []
        for task_id in context.issued.ordered(context.credential.credential_id):
            try:
                view = await self._runtime.references.get_view(task_id)
            except NotFoundError:
                continue
            if status is not None and view.task.status is not status:
                continue
            own.append(view)
        own.sort(key=lambda view: (view.task.created_at, view.task.task_id))
        return {"tasks": [_serialise_view(view) for view in own[:TASK_PAGE_LIMIT]]}

    async def _health(self) -> dict[str, Any]:
        health = await self._runtime.health()
        return health.model_dump(mode="json")

    async def _adapters(self) -> dict[str, Any]:
        descriptors = await self._runtime.list_adapters()
        return {"adapters": [descriptor.model_dump(mode="json") for descriptor in descriptors]}

    async def _read_artifact(self, artifact_id: str) -> tuple[bytes, str]:
        return await self._runtime.artifacts.read_bytes(artifact_id)

    def _events(self) -> dict[str, Any]:
        events = self._runtime.events.history()
        return {"events": [event.model_dump(mode="json") for event in events]}

    # -- plumbing ---------------------------------------------------------
    def _run(self, coro: Any, *, timeout: float = DEFAULT_REQUEST_TIMEOUT) -> Any:
        if self._loop is None:
            raise RuntimeError("service is not started")
        holder: list[asyncio.Task[Any]] = []

        async def _guarded() -> Any:
            task = asyncio.ensure_future(coro)
            holder.append(task)
            done, _pending = await asyncio.wait({task}, timeout=timeout)
            if task in done:
                return task.result()
            # Cancel on the loop thread: cancelling the concurrent future from
            # the handler thread is a no-op once the task is running.
            task.cancel()
            await asyncio.wait({task})
            raise _RuntimeCallTimeout

        future = asyncio.run_coroutine_threadsafe(_guarded(), self._loop)
        done, _pending = concurrent.futures.wait([future], timeout=timeout + _CANCEL_GRACE)
        if future not in done:
            future.cancel()
            if holder and not holder[0].done():
                self._loop.call_soon_threadsafe(holder[0].cancel)
            raise _timeout_error(timeout)
        try:
            return future.result()
        except _RuntimeCallTimeout:
            raise _timeout_error(timeout) from None


class _RuntimeCallTimeout(Exception):
    """Internal marker: the task outlived the control-call deadline."""


def _timeout_error(timeout: float) -> AdapterTimeoutError:
    return AdapterTimeoutError(
        f"runtime did not answer within {timeout:.0f}s",
        details={"timeout_seconds": timeout},
    )


def _serialise_view(view: ReferenceTaskView) -> dict[str, Any]:
    return {
        "task": view.task.model_dump(mode="json"),
        "artifacts": [public_artifact(artifact) for artifact in view.artifacts],
    }


def _json_object(body: bytes) -> dict[str, Any]:
    if not body:
        raise ValidationError("a JSON body is required")
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationError(f"request body is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValidationError("request body must be a JSON object")
    return payload


def _pydantic_messages(exc: PydanticValidationError) -> list[str]:
    messages: list[str] = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error["loc"])
        messages.append(f"{location}: {error['msg']}" if location else error["msg"])
    return messages


#: Hosts that count as "this machine". Anything else gets no CORS headers at all.
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "[::1]"})


def _cors_origin(headers: Any) -> str | None:
    """Return the request origin when it is a loopback page, else ``None``.

    Loopback-only is deliberate: a remote page must not be able to read runtime
    responses even if it somehow obtained the token, and the token is still
    required for every actual request.
    """
    origin = headers.get("Origin")
    if not origin:
        return None
    parts = urlsplit(origin)
    if parts.scheme not in {"http", "https"}:
        return None
    if (parts.hostname or "") not in _LOOPBACK_HOSTS:
        return None
    return origin


__all__ = ["CONFIRM_TIMEOUT", "MAX_BODY_BYTES", "Response", "RuntimeService"]
