"""S2-2B: two identities, two layers of authorisation, one route table.

The behaviour asserted here is frozen in ``S2-2A_DESIGN.md`` (§1 order, §2 error
semantics, §4 route table, §8 ownership) and enumerated in
``S2-2A_TEST_MATRIX.md``. Test names carry the matrix id they implement.

Three rules make these tests meaningful rather than decorative:

1. **Never assert a bare 403.** ``403`` has three sources on this API —
   ``insufficient_scope`` (authorisation), ``permission_denied`` (a business rule
   about one resource) and ``browser_access_denied`` (an adapter policy). Every
   refusal here asserts the code, and instance-level refusals also assert
   ``details.reach == "own"`` so the two authorisation layers stay distinguishable.
2. **Every refusal proves the side effect did not happen** — the Blender adapter
   was not called, the OS opener was not asked to launch anything, the task did
   not change state, the service is still serving.
3. **Fixtures can succeed.** A refusal is only evidence if the same request works
   with the UI credential (``test_*_works_with_the_ui_credential``) and if the
   request body would pass business validation.

The pagination test (``TM-OW-02``) deserves a note: it seeds sixty tasks owned by
nobody before the agent creates one, because the pre-existing ``list_views``
helper truncates to fifty *before* filtering by status. Copying that structure
for reach filtering would hide the agent's own task behind the UI's backlog and
every other test in this file would still pass.
"""

from __future__ import annotations

import asyncio
import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

import pytest

from deskweave_contracts import ArtifactKind
from deskweave_runtime import Runtime, RuntimeConfig
from deskweave_runtime.artifacts import ArtifactOpener, LaunchPlan
from deskweave_runtime.service import (
    AGENT_SCOPES,
    NO_AUTH_METHODS,
    ROUTE_TABLE,
    Credential,
    CredentialSet,
    Identity,
    IssuedTaskRegistry,
    RouteSpec,
    RuntimeService,
    Scope,
    TaskReach,
)
from deskweave_runtime.service.app import _STATUS_BY_CODE
from support.doubles import FakeBlender, candidates, install_fakes

UI_TOKEN = "ui-token-for-authorization-tests"
AGENT_TOKEN = "agent-token-for-authorization-tests"
AGENT_TOKEN_B = "second-agent-token-for-isolation"

MISSING_TASK = "task_doesnotexist"
MISSING_ARTIFACT = "artifact_doesnotexist"

CORS_ORIGIN = "http://localhost:5173"


@dataclass
class Api:
    """One isolated runtime + control API on a temporary data directory."""

    runtime: Runtime
    service: RuntimeService
    blender: FakeBlender
    launches: list[LaunchPlan] = field(default_factory=list)


def _header(headers: dict[str, str], name: str) -> str | None:
    for key, value in headers.items():
        if key.lower() == name.lower():
            return value
    return None


def _call(
    url: str,
    *,
    token: str | None = None,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    auth: str | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], dict[str, Any] | None, bytes]:
    """Perform one request. Returns status, headers, parsed JSON, raw bytes."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    if auth is not None:
        request.add_header("Authorization", auth)
    elif token is not None:
        request.add_header("Authorization", f"Bearer {token}")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
            status, response_headers = response.status, dict(response.headers)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        status, response_headers = exc.code, dict(exc.headers)
    payload = None
    content_type = _header(response_headers, "Content-Type") or ""
    if raw and "json" in content_type:
        payload = json.loads(raw)
    return status, response_headers, payload, raw


async def _call_async(api: Api, path: str, **kwargs: Any) -> tuple[Any, Any, Any, Any]:
    return await asyncio.to_thread(_call, f"{api.service.url}{path}", **kwargs)


@pytest.fixture
async def api(config: RuntimeConfig):
    runtime = await Runtime.create(config)
    await runtime.start()
    _, blender, _ = await install_fakes(runtime)
    service = RuntimeService(
        runtime,
        token=UI_TOKEN,
        agent_token=AGENT_TOKEN,
        host=config.host,
        port=0,
    )
    await service.start()
    handle = Api(runtime=runtime, service=service, blender=blender)
    # Replace the OS opener with a recorder: nothing is launched, and "was it
    # called?" becomes observable.
    runtime._opener = ArtifactOpener(  # type: ignore[attr-defined]
        runtime.artifacts, platform="win32", launch=handle.launches.append
    )
    try:
        yield handle
    finally:
        await service.stop()
        await runtime.close()


@pytest.fixture
async def api_without_agent(config: RuntimeConfig):
    runtime = await Runtime.create(config)
    await runtime.start()
    _, blender, _ = await install_fakes(runtime)
    service = RuntimeService(runtime, token=UI_TOKEN, host=config.host, port=0)
    await service.start()
    handle = Api(runtime=runtime, service=service, blender=blender)
    try:
        yield handle
    finally:
        await service.stop()
        await runtime.close()


# -- seeding -----------------------------------------------------------------
async def _seed_waiting(api: Api, *, token: str = UI_TOKEN) -> tuple[str, list[str]]:
    """Drive a real collection to ``waiting_for_confirmation`` over HTTP."""
    api.runtime.registry.get("browser").candidates = candidates(2)
    status, _, payload, raw = await _call_async(
        api,
        "/tasks",
        token=token,
        method="POST",
        body={"query": "anime character reference", "limit": 2},
    )
    assert status == 202, raw
    task_id = payload["task"]["task_id"]
    await api.runtime.references.wait_until_settled(task_id)
    view = await api.runtime.references.get_view(task_id)
    assert view.task.status.value == "waiting_for_confirmation", view.task.status
    return task_id, [artifact.artifact_id for artifact in view.artifacts]


async def _seed_filler_tasks(api: Api, count: int) -> None:
    """Create tasks that belong to nobody's issued set (the UI's backlog)."""
    run = await api.runtime.workflow.start_run("reference")
    for index in range(count):
        await api.runtime.workflow.create_task(run.run_id, f"backlog {index}")


async def _register_blend_artifact(api: Api, *, task_id: str) -> str:
    path = api.runtime.config.data_dir / "artifacts" / f"{task_id}.blend"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"BLENDER-fake")
    artifact = await api.runtime.artifacts.register(
        kind=ArtifactKind.MODEL,
        uri=path.resolve().as_uri(),
        media_type="application/x-blender",
        size_bytes=12,
        task_id=task_id,
    )
    return artifact.artifact_id


def _assert_scope_denied(payload: dict[str, Any], *, scope: str, reach: str | None = None) -> None:
    error = payload["error"]
    assert error["code"] == "insufficient_scope", error
    assert error["details"]["required_scope"] == scope, error
    if reach is None:
        assert "reach" not in error["details"], error
    else:
        assert error["details"]["reach"] == reach, error


# ============================================================================
# TM-AU — authentication (401). Judged before anything else.
# ============================================================================
async def test_au_01_missing_credential_is_rejected_on_the_least_dangerous_route(
    api: Api,
) -> None:
    status, headers, payload, _ = await _call_async(api, "/health")
    assert status == 401
    assert payload["error"]["code"] == "unauthorized"
    assert "required_scope" not in payload["error"]["details"]
    assert _header(headers, "WWW-Authenticate") == "Bearer"


async def test_au_02_unrecognised_token_is_rejected(api: Api) -> None:
    status, _, payload, _ = await _call_async(api, "/tasks", token="not-a-known-token")
    assert status == 401
    assert payload["error"]["code"] == "unauthorized"


async def test_au_03_empty_bearer_value_is_not_treated_as_absent(api: Api) -> None:
    status, _, payload, _ = await _call_async(api, "/tasks", auth="Bearer ")
    assert status == 401
    assert payload["error"]["code"] == "unauthorized"


async def test_au_04_non_bearer_scheme_falls_back_to_the_header_channel(api: Api) -> None:
    status, _, payload, _ = await _call_async(api, "/tasks", auth="Basic dXNlcjpwYXNz")
    assert status == 401
    assert payload["error"]["code"] == "unauthorized"


async def test_au_05_the_second_header_channel_is_not_a_bypass(api: Api) -> None:
    status, _, payload, _ = await _call_async(api, "/tasks", headers={"X-DeskWeave-Token": "wrong"})
    assert status == 401
    assert payload["error"]["code"] == "unauthorized"


async def test_au_06_unauthenticated_write_creates_nothing(api: Api) -> None:
    before = len(await api.runtime.workflow.list_tasks())
    status, _, payload, _ = await _call_async(
        api, "/tasks", method="POST", body={"query": "x", "limit": 2}
    )
    assert status == 401
    assert "task" not in (payload or {})
    assert len(await api.runtime.workflow.list_tasks()) == before


async def test_au_07_authentication_precedes_route_matching(api: Api) -> None:
    """An unknown path and a real one are indistinguishable without a credential.

    §1 puts authentication first. If matching ran first, an unauthenticated
    caller could map the surface by comparing 401 (the route exists) with 404
    (it does not). The proof is two requests on the *same* path: 401 without a
    credential, 404 with one — so the 401 cannot have come from a match.
    """
    unknown = "/definitely-not-a-route"
    anonymous_unknown = await _call_async(api, unknown)
    anonymous_real = await _call_async(api, "/health")

    # 1. No credential → 401, and the answer is identical to the one for a
    #    route that does exist: the status alone cannot separate the two.
    assert anonymous_unknown[0] == anonymous_real[0] == 401
    assert anonymous_unknown[2] == anonymous_real[2]
    for header in ("Content-Type", "WWW-Authenticate", "Allow", "Location"):
        left = _header(anonymous_unknown[1], header)
        assert left == _header(anonymous_real[1], header), header

    # 2. The refusal carries nothing about the path, a task or an artifact.
    error = anonymous_unknown[2]["error"]
    assert error["code"] == "unauthorized"
    assert error["details"] == {}
    text = anonymous_unknown[3].decode("utf-8")
    assert unknown not in text
    assert "task_" not in text and "art_" not in text

    # 3. Positive control: with a credential the same path is a 404, which is
    #    what proves the 401 above was decided before the route was matched.
    for token in (UI_TOKEN, AGENT_TOKEN):
        status, _, payload, _ = await _call_async(api, unknown, token=token)
        assert status == 404, "a syntactically valid path must still be routed"
        assert payload["error"]["code"] == "not_found"
        assert unknown not in json.dumps(payload)


# ============================================================================
# TM-CP — the UI keeps every capability it had. Without these, a blanket denial
# would make the whole file green.
# ============================================================================
async def test_cp_01_ui_credential_still_drives_every_route(api: Api) -> None:
    task_id, selected = await _seed_waiting(api)
    artifact_id = selected[0]

    status, _, _, _ = await _call_async(api, "/health", token=UI_TOKEN)
    assert status == 200
    status, _, payload, _ = await _call_async(api, "/adapters", token=UI_TOKEN)
    assert status == 200 and payload["adapters"]
    status, _, payload, _ = await _call_async(api, "/events", token=UI_TOKEN)
    assert status == 200 and payload["events"]
    status, _, payload, _ = await _call_async(api, "/tasks", token=UI_TOKEN)
    assert status == 200 and payload["tasks"]
    status, _, payload, _ = await _call_async(api, f"/tasks/{task_id}", token=UI_TOKEN)
    assert status == 200 and payload["task"]["task_id"] == task_id
    status, _, payload, _ = await _call_async(api, f"/artifacts/{artifact_id}", token=UI_TOKEN)
    assert status == 200 and "uri" not in payload["artifact"]
    status, headers, _, raw = await _call_async(
        api, f"/artifacts/{artifact_id}/preview", token=UI_TOKEN
    )
    assert status == 200 and raw
    assert _header(headers, "Content-Type") != "application/json"


async def test_cp_02_ui_can_confirm_and_that_executes_once(api: Api) -> None:
    task_id, selected = await _seed_waiting(api)
    status, _, payload, raw = await _call_async(
        api,
        f"/tasks/{task_id}/confirm",
        token=UI_TOKEN,
        method="POST",
        body={"artifact_ids": selected},
    )
    assert status == 200, raw
    assert payload["task"]["status"] == "succeeded"
    assert payload["task"]["result"]["confirmation"] is not None
    assert api.blender.calls == [selected]


async def test_cp_03_ui_can_open_an_artifact_without_leaking_a_path(api: Api) -> None:
    artifact_id = await _register_blend_artifact(api, task_id="task_owner")
    status, _, payload, raw = await _call_async(
        api,
        f"/artifacts/{artifact_id}/open",
        token=UI_TOKEN,
        method="POST",
        body={"action": "reveal"},
    )
    assert status == 200, raw
    assert payload["artifact"]["opened"] is True
    assert "file://" not in json.dumps(payload)
    assert str(api.runtime.config.data_dir) not in json.dumps(payload)
    assert len(api.launches) == 1


async def test_cp_04_ui_can_shut_the_service_down(api: Api) -> None:
    status, _, payload, raw = await _call_async(
        api, "/shutdown", token=UI_TOKEN, method="POST", body={}
    )
    assert status == 200, raw
    assert payload["status"] == "shutting_down"
    await asyncio.wait_for(api.service.wait_shutdown(), timeout=5)


async def test_cp_05_ui_health_still_carries_full_diagnostics(api: Api) -> None:
    status, _, payload, _ = await _call_async(
        api, "/health", headers={"X-DeskWeave-Token": UI_TOKEN}
    )
    assert status == 200
    assert payload["database_path"]
    assert payload["components"]


async def test_cp_06_without_an_agent_token_a_second_credential_still_gets_401(
    api_without_agent: Api,
) -> None:
    status, _, payload, _ = await _call_async(api_without_agent, "/tasks", token=AGENT_TOKEN)
    assert status == 401
    assert payload["error"]["code"] == "unauthorized"
    # ... and the UI credential is unaffected.
    status, _, payload, _ = await _call_async(api_without_agent, "/tasks", token=UI_TOKEN)
    assert status == 200


# ============================================================================
# TM-AL — what the agent may do. Closed loop: discover, create, observe, read.
# ============================================================================
async def test_al_01_agent_can_discover_adapters(api: Api) -> None:
    status, _, payload, _ = await _call_async(api, "/adapters", token=AGENT_TOKEN)
    assert status == 200
    assert payload["adapters"]
    assert str(api.runtime.config.data_dir) not in json.dumps(payload)


async def test_al_02_agent_can_create_a_task(api: Api) -> None:
    api.runtime.registry.get("browser").candidates = candidates(2)
    status, headers, payload, raw = await _call_async(
        api,
        "/tasks",
        token=AGENT_TOKEN,
        method="POST",
        body={"query": "a red cube", "limit": 2},
    )
    assert status == 202, raw
    task_id = payload["task"]["task_id"]
    assert task_id.startswith("task_")
    assert _header(headers, "Location") == f"/tasks/{task_id}"
    await api.runtime.references.wait_until_settled(task_id)


async def test_al_03_agent_sees_only_its_own_task(api: Api) -> None:
    agent_task, _ = await _seed_waiting(api, token=AGENT_TOKEN)
    ui_task, _ = await _seed_waiting(api, token=UI_TOKEN)

    status, _, payload, _ = await _call_async(api, "/tasks", token=AGENT_TOKEN)
    assert status == 200
    ids = [item["task"]["task_id"] for item in payload["tasks"]]
    assert ids == [agent_task], ids
    assert ui_task not in ids


async def test_al_04_agent_can_read_its_own_task(api: Api) -> None:
    agent_task, _ = await _seed_waiting(api, token=AGENT_TOKEN)
    status, _, payload, _ = await _call_async(api, f"/tasks/{agent_task}", token=AGENT_TOKEN)
    assert status == 200
    assert payload["task"]["task_id"] == agent_task
    assert all("uri" not in artifact for artifact in payload["artifacts"])


async def test_al_05_agent_can_read_its_own_artifact_metadata(api: Api) -> None:
    _, selected = await _seed_waiting(api, token=AGENT_TOKEN)
    status, _, payload, _ = await _call_async(api, f"/artifacts/{selected[0]}", token=AGENT_TOKEN)
    assert status == 200
    agent_view = payload["artifact"]
    assert agent_view["artifact_id"] == selected[0]
    assert "uri" not in agent_view

    # Same record, same shape as the UI sees: reach narrows visibility, not content.
    status, _, ui_payload, _ = await _call_async(api, f"/artifacts/{selected[0]}", token=UI_TOKEN)
    assert status == 200
    assert ui_payload["artifact"] == agent_view


async def test_al_06_the_whole_workflow_closes(api: Api) -> None:
    api.runtime.registry.get("browser").candidates = candidates(2)

    status, _, _, _ = await _call_async(api, "/adapters", token=AGENT_TOKEN)
    assert status == 200

    status, _, created, raw = await _call_async(
        api,
        "/tasks",
        token=AGENT_TOKEN,
        method="POST",
        body={"query": "a red cube", "limit": 2},
    )
    assert status == 202, raw
    task_id = created["task"]["task_id"]
    await api.runtime.references.wait_until_settled(task_id)

    status, _, listed, _ = await _call_async(api, "/tasks", token=AGENT_TOKEN)
    assert status == 200
    assert task_id in [item["task"]["task_id"] for item in listed["tasks"]]

    status, _, detail, _ = await _call_async(api, f"/tasks/{task_id}", token=AGENT_TOKEN)
    assert status == 200
    assert detail["task"]["status"] in {"running", "waiting_for_confirmation"}

    artifacts = detail["artifacts"]
    assert artifacts, "the fake adapter produced candidates"
    status, _, metadata, _ = await _call_async(
        api, f"/artifacts/{artifacts[0]['artifact_id']}", token=AGENT_TOKEN
    )
    assert status == 200
    assert "uri" not in metadata["artifact"]

    # Zero desktop side effects along the way.
    assert api.blender.calls == []
    assert api.launches == []


# ============================================================================
# TM-AZ — route-level refusals (④a) and instance-level refusals (④b).
# ============================================================================
async def test_az_01_agent_cannot_confirm_even_its_own_waiting_task(api: Api) -> None:
    task_id, selected = await _seed_waiting(api, token=AGENT_TOKEN)
    status, _, payload, _ = await _call_async(
        api,
        f"/tasks/{task_id}/confirm",
        token=AGENT_TOKEN,
        method="POST",
        body={"artifact_ids": selected},
    )
    assert status == 403
    _assert_scope_denied(payload, scope="tasks:confirm")

    view = await api.runtime.references.get_view(task_id)
    assert view.task.status.value == "waiting_for_confirmation"
    assert view.task.result.get("confirmation") is None
    assert api.blender.calls == []


async def test_az_02_scope_is_checked_before_the_resource_exists(api: Api) -> None:
    status, _, payload, _ = await _call_async(
        api, f"/tasks/{MISSING_TASK}/confirm", token=AGENT_TOKEN, method="POST", body={}
    )
    assert status == 403, "a syntactic id that does not exist must not become a 404"
    _assert_scope_denied(payload, scope="tasks:confirm")


async def test_az_03_agent_cannot_open_its_own_artifact(api: Api) -> None:
    agent_task, _ = await _seed_waiting(api, token=AGENT_TOKEN)
    artifact_id = await _register_blend_artifact(api, task_id=agent_task)
    status, _, payload, _ = await _call_async(
        api,
        f"/artifacts/{artifact_id}/open",
        token=AGENT_TOKEN,
        method="POST",
        body={"action": "reveal"},
    )
    assert status == 403
    _assert_scope_denied(payload, scope="artifacts:open")
    assert api.launches == []


async def test_az_04_open_scope_is_checked_before_the_artifact_exists(api: Api) -> None:
    status, _, payload, _ = await _call_async(
        api, f"/artifacts/{MISSING_ARTIFACT}/open", token=AGENT_TOKEN, method="POST", body={}
    )
    assert status == 403
    _assert_scope_denied(payload, scope="artifacts:open")
    assert api.launches == []


async def test_az_05_agent_cannot_shut_the_service_down(api: Api) -> None:
    status, _, payload, _ = await _call_async(
        api, "/shutdown", token=AGENT_TOKEN, method="POST", body={}
    )
    assert status == 403
    _assert_scope_denied(payload, scope="runtime:shutdown")

    # Still serving: the refusal happened before the side effect, not after.
    status, _, _, _ = await _call_async(api, "/adapters", token=AGENT_TOKEN)
    assert status == 200
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(api.service.wait_shutdown(), timeout=0.3)


async def test_az_06_agent_cannot_cancel_its_own_task(api: Api) -> None:
    task_id, _ = await _seed_waiting(api, token=AGENT_TOKEN)
    status, _, payload, _ = await _call_async(
        api, f"/tasks/{task_id}/cancel", token=AGENT_TOKEN, method="POST", body={}
    )
    assert status == 403
    _assert_scope_denied(payload, scope="tasks:cancel")
    view = await api.runtime.references.get_view(task_id)
    assert view.task.status.value == "waiting_for_confirmation"


async def test_az_07_agent_cannot_read_health(api: Api) -> None:
    status, headers, payload, raw = await _call_async(api, "/health", token=AGENT_TOKEN)
    assert status == 403
    _assert_scope_denied(payload, scope="runtime:diagnostics")
    # Name the sensitive fields instead of proxying them with "no slash in the
    # text": a wording change must not be able to turn this green or red.
    body = json.loads(raw)
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "details"}
    assert set(body["error"]["details"]) == {"required_scope"}
    text = raw.decode("utf-8")
    for sensitive in (
        "database_path",
        "components",
        "adapters",
        "schema_version",
        "uptime_seconds",
        "task_",
    ):
        assert sensitive not in text, sensitive
    assert _header(headers, "Content-Type") == "application/json"


async def test_az_08_agent_cannot_read_the_event_stream(api: Api) -> None:
    await _seed_waiting(api, token=UI_TOKEN)  # the stream now mentions a UI task
    status, _, payload, raw = await _call_async(api, "/events", token=AGENT_TOKEN)
    assert status == 403
    _assert_scope_denied(payload, scope="events:read")
    assert b'"events"' not in raw


async def test_az_09_preview_is_refused_even_for_the_agents_own_artifact(api: Api) -> None:
    _, selected = await _seed_waiting(api, token=AGENT_TOKEN)
    status, headers, payload, _ = await _call_async(
        api, f"/artifacts/{selected[0]}/preview", token=AGENT_TOKEN
    )
    assert status == 403, "metadata and raw bytes are separate capabilities"
    _assert_scope_denied(payload, scope="artifacts:preview")
    assert _header(headers, "Content-Type") == "application/json"


async def test_artifact_routes_check_reach_even_when_the_scope_is_granted(api: Api) -> None:
    """Holding ``artifacts:preview``/``artifacts:open`` is not enough for a foreign task.

    No production credential combines those scopes with ``reach=own`` today, so a
    synthetic one pins the instance-level check on the metadata, preview and open
    routes before such a credential ever exists.
    """
    ui_task, selected = await _seed_waiting(api, token=UI_TOKEN)
    blend_id = await _register_blend_artifact(api, task_id=ui_task)
    token = "scoped-artifact-token"
    scoped = RuntimeService(
        api.runtime,
        token="unused-token",
        credentials=CredentialSet(
            [
                Credential(
                    "scoped",
                    Identity.AGENT,
                    token,
                    frozenset(
                        {Scope.ARTIFACTS_READ, Scope.ARTIFACTS_PREVIEW, Scope.ARTIFACTS_OPEN}
                    ),
                    TaskReach.OWN,
                )
            ]
        ),
        host=api.runtime.config.host,
        port=0,
    )
    await scoped.start()
    try:
        status, _, payload, _ = await asyncio.to_thread(
            _call, f"{scoped.url}/artifacts/{selected[0]}", token=token
        )
        assert status == 403
        _assert_scope_denied(payload, scope="artifacts:read", reach="own")

        status, _, payload, _ = await asyncio.to_thread(
            _call, f"{scoped.url}/artifacts/{selected[0]}/preview", token=token
        )
        assert status == 403
        _assert_scope_denied(payload, scope="artifacts:preview", reach="own")

        status, _, payload, _ = await asyncio.to_thread(
            _call,
            f"{scoped.url}/artifacts/{blend_id}/open",
            token=token,
            method="POST",
            body={"action": "reveal"},
        )
        assert status == 403
        _assert_scope_denied(payload, scope="artifacts:open", reach="own")
        assert api.launches == []
    finally:
        await scoped.stop()


async def test_az_10_agent_cannot_read_someone_elses_task(api: Api) -> None:
    ui_task, _ = await _seed_waiting(api, token=UI_TOKEN)
    status, _, payload, _ = await _call_async(api, f"/tasks/{ui_task}", token=AGENT_TOKEN)
    assert status == 403
    _assert_scope_denied(payload, scope="tasks:read", reach="own")


async def test_az_11_a_missing_task_is_indistinguishable_from_a_foreign_one(api: Api) -> None:
    ui_task, _ = await _seed_waiting(api, token=UI_TOKEN)
    foreign = await _call_async(api, f"/tasks/{ui_task}", token=AGENT_TOKEN)
    missing = await _call_async(api, f"/tasks/{MISSING_TASK}", token=AGENT_TOKEN)

    assert foreign[0] == missing[0] == 403, "not 404: existence must not be probeable"
    # Pin each side on its own *before* comparing whole objects. If both layers
    # collapsed into a single route-level 403, both would lose ``reach`` and a
    # whole-object comparison would still pass.
    _assert_scope_denied(foreign[2], scope="tasks:read", reach="own")
    _assert_scope_denied(missing[2], scope="tasks:read", reach="own")
    assert missing[2]["error"] == foreign[2]["error"]


async def test_az_12_agent_cannot_read_someone_elses_artifact(api: Api) -> None:
    _, selected = await _seed_waiting(api, token=UI_TOKEN)
    status, _, payload, _ = await _call_async(api, f"/artifacts/{selected[0]}", token=AGENT_TOKEN)
    assert status == 403
    _assert_scope_denied(payload, scope="artifacts:read", reach="own")


async def test_az_13_business_refusal_still_says_permission_denied(api: Api) -> None:
    """Reverse control: the UI is allowed to confirm, but not with a foreign artifact."""
    task_id, _ = await _seed_waiting(api, token=UI_TOKEN)
    foreign_artifact = await _register_blend_artifact(api, task_id="task_someone_else")

    status, _, payload, _ = await _call_async(
        api,
        f"/tasks/{task_id}/confirm",
        token=UI_TOKEN,
        method="POST",
        body={"artifact_ids": [foreign_artifact]},
    )
    assert status == 403
    assert payload["error"]["code"] == "permission_denied"
    assert api.blender.calls == []


async def test_az_14_route_scope_precedes_instance_reach(api: Api) -> None:
    """A foreign task and a confirm denial: the route layer answers first."""
    ui_task, _ = await _seed_waiting(api, token=UI_TOKEN)

    read = await _call_async(api, f"/tasks/{ui_task}", token=AGENT_TOKEN)
    confirm = await _call_async(
        api,
        f"/tasks/{ui_task}/confirm",
        token=AGENT_TOKEN,
        method="POST",
        body={"artifact_ids": []},
    )
    assert read[0] == confirm[0] == 403
    _assert_scope_denied(read[2], scope="tasks:read", reach="own")
    _assert_scope_denied(confirm[2], scope="tasks:confirm")  # no reach: route level
    assert api.blender.calls == []


# ============================================================================
# TM-AX — the one accepted leak: artifact existence (§1.0 / §2.2.1).
# ============================================================================
async def test_ax_01_artifact_existence_is_the_only_observable_difference(api: Api) -> None:
    """The two refusals are *not* identical, by decision.

    §1 reason 5 asked for "no lookup before the reach check", which cannot be
    implemented when the owner lives on the record itself. §1.0 rules that this
    route may look first and accepts the resulting one-bit difference: a foreign
    artifact answers 403, an id that does not exist answers 404.

    This test pins the *size* of that difference. It does not claim the bodies
    are equal -- asserting that would contradict both the ruling and the code.
    What it forbids is the difference growing: three documented ``details`` keys,
    nothing else, and no owner id, ``uri`` or path in either body.
    """
    ui_task, selected = await _seed_waiting(api, token=UI_TOKEN)
    foreign_id = selected[0]

    # Positive control: the fixture really created an artifact owned by the UI
    # task, and its owner can read it. Without this, the 403 below could just as
    # well be a mislabelled 404.
    record = await api.runtime.artifacts.get(foreign_id)
    assert record.task_id == ui_task, "the fixture must own this artifact"
    status, _, owner_view, raw = await _call_async(api, f"/artifacts/{foreign_id}", token=UI_TOKEN)
    assert status == 200, raw
    assert owner_view["artifact"]["artifact_id"] == foreign_id

    tasks_before = len(await api.runtime.workflow.list_tasks())
    artifacts_before = len(await api.runtime.artifacts.list())

    foreign = await _call_async(api, f"/artifacts/{foreign_id}", token=AGENT_TOKEN)
    missing = await _call_async(api, f"/artifacts/{MISSING_ARTIFACT}", token=AGENT_TOKEN)

    # 1. Both bodies verbatim. Comparing only the ``error`` sub-object would let
    #    a stray top-level key through, which is exactly how a leak starts.
    assert foreign[0] == 403
    assert foreign[2] == {
        "error": {
            "code": "insufficient_scope",
            "message": "missing scope artifacts:read",
            "details": {"required_scope": "artifacts:read", "reach": "own"},
        }
    }
    assert missing[0] == 404
    assert missing[2] == {
        "error": {
            "code": "not_found",
            "message": f"artifact {MISSING_ARTIFACT!r} not found",
            "details": {"artifact_id": MISSING_ARTIFACT},
        }
    }

    # 2. Same envelope, and the union of the details keys is exactly the three
    #    the design lists. Nothing about the owner may ride along.
    for payload in (foreign[2], missing[2]):
        assert set(payload) == {"error"}
        assert set(payload["error"]) == {"code", "message", "details"}
    assert set(foreign[2]["error"]["details"]) | set(missing[2]["error"]["details"]) == {
        "required_scope",
        "reach",
        "artifact_id",
    }
    blob = json.dumps(foreign[2]) + json.dumps(missing[2])
    assert ui_task not in blob
    assert "uri" not in blob

    # 3. No security-relevant header differs. Content-Length is excluded because
    #    it is a function of the body already compared above; Date is a clock
    #    value. Neither carries information the bodies do not.
    for name in (
        "Content-Type",
        "Cache-Control",
        "WWW-Authenticate",
        "Allow",
        "Location",
        "Access-Control-Allow-Origin",
    ):
        assert _header(foreign[1], name) == _header(missing[1], name), name

    # 4. Neither refusal moved anything. "The file was not opened" is *not*
    #    observable from here -- the metadata route never reads bytes -- so it is
    #    not claimed; only launch/blender counters and row counts are.
    assert api.launches == []
    assert api.blender.calls == []
    assert len(await api.runtime.workflow.list_tasks()) == tasks_before
    assert len(await api.runtime.artifacts.list()) == artifacts_before


# ============================================================================
# TM-OW — ownership and observability. The reason the agent is allowed to read
# at all: it must be able to watch what it started.
# ============================================================================
async def test_ow_01_the_issued_set_grows_with_each_created_task(api: Api) -> None:
    await _seed_waiting(api, token=UI_TOKEN)  # a foreign task the agent must not see
    first, _ = await _seed_waiting(api, token=AGENT_TOKEN)
    second, _ = await _seed_waiting(api, token=AGENT_TOKEN)

    status, _, payload, _ = await _call_async(api, "/tasks", token=AGENT_TOKEN)
    assert status == 200
    ids = [item["task"]["task_id"] for item in payload["tasks"]]
    assert ids == [first, second], ids


async def test_ow_02_sixty_foreign_tasks_do_not_hide_the_agents_own(api: Api) -> None:
    """The pagination trap: filter first, then paginate. Never the reverse."""
    await _seed_filler_tasks(api, 60)
    own, _ = await _seed_waiting(api, token=AGENT_TOKEN)

    status, _, payload, _ = await _call_async(api, "/tasks", token=AGENT_TOKEN)
    assert status == 200
    ids = [item["task"]["task_id"] for item in payload["tasks"]]
    assert ids == [own], f"expected only the agent's task, got {len(ids)}"
    # The backlog is still there for the UI.
    assert len(await api.runtime.workflow.list_tasks()) == 61


async def test_ow_03_two_agent_credentials_do_not_see_each_other(
    api: Api, config: RuntimeConfig
) -> None:
    other = RuntimeService(
        api.runtime,
        token=UI_TOKEN,
        credentials=CredentialSet(
            [
                Credential("ui", Identity.UI, UI_TOKEN, frozenset(Scope), TaskReach.ALL),
                Credential("agent-a", Identity.AGENT, AGENT_TOKEN, AGENT_SCOPES, TaskReach.OWN),
                Credential("agent-b", Identity.AGENT, AGENT_TOKEN_B, AGENT_SCOPES, TaskReach.OWN),
            ]
        ),
        host=config.host,
        port=0,
    )
    await other.start()
    try:
        api.runtime.registry.get("browser").candidates = candidates(1)

        async def create(token: str) -> str:
            status, _, payload, raw = await asyncio.to_thread(
                _call,
                f"{other.url}/tasks",
                token=token,
                method="POST",
                body={"query": "ref", "limit": 1},
            )
            assert status == 202, raw
            task_id = payload["task"]["task_id"]
            await api.runtime.references.wait_until_settled(task_id)
            return task_id

        task_a = await create(AGENT_TOKEN)
        task_b = await create(AGENT_TOKEN_B)

        def list_ids(token: str) -> list[str]:
            status, _, payload, raw = _call(f"{other.url}/tasks", token=token)
            assert status == 200, raw
            return [item["task"]["task_id"] for item in payload["tasks"]]

        assert await asyncio.to_thread(list_ids, AGENT_TOKEN) == [task_a]
        assert await asyncio.to_thread(list_ids, AGENT_TOKEN_B) == [task_b]
        assert await asyncio.to_thread(list_ids, UI_TOKEN) == [task_a, task_b]

        status, _, payload, _ = await asyncio.to_thread(
            _call, f"{other.url}/tasks/{task_b}", token=AGENT_TOKEN
        )
        assert status == 403
        _assert_scope_denied(payload, scope="tasks:read", reach="own")
    finally:
        await other.stop()


async def test_ow_04_visibility_stops_exactly_at_the_permission_boundary(api: Api) -> None:
    task_id, _ = await _seed_waiting(api, token=AGENT_TOKEN)

    readable = await _call_async(api, f"/tasks/{task_id}", token=AGENT_TOKEN)
    assert readable[0] == 200
    assert readable[2]["task"]["status"] == "waiting_for_confirmation"

    confirmable = await _call_async(
        api, f"/tasks/{task_id}/confirm", token=AGENT_TOKEN, method="POST", body={}
    )
    assert confirmable[0] == 403
    _assert_scope_denied(confirmable[2], scope="tasks:confirm")
    assert api.blender.calls == []


async def test_ow_05_ownership_cannot_be_forged_from_the_request(api: Api) -> None:
    forged = "task_" + "0" * 32
    api.runtime.registry.get("browser").candidates = candidates(1)

    # Unknown keys are rejected outright by the request model.
    status, _, payload, _ = await _call_async(
        api,
        "/tasks",
        token=AGENT_TOKEN,
        method="POST",
        body={"query": "ref", "limit": 1, "task_id": forged, "owner": "ui"},
    )
    assert status == 400
    assert payload["error"]["code"] == "validation_error"

    status, _, created, raw = await _call_async(
        api,
        "/tasks",
        token=AGENT_TOKEN,
        method="POST",
        body={"query": "ref", "limit": 1},
    )
    assert status == 202, raw
    task_id = created["task"]["task_id"]
    assert task_id != forged
    await api.runtime.references.wait_until_settled(task_id)

    status, _, listed, _ = await _call_async(api, "/tasks", token=AGENT_TOKEN)
    assert [item["task"]["task_id"] for item in listed["tasks"]] == [task_id]


async def test_ow_06_service_restart_restores_visibility_from_persisted_owner(
    api: Api, config: RuntimeConfig
) -> None:
    """A stable credential id retains its tasks when the HTTP service restarts."""
    task_id, _ = await _seed_waiting(api, token=AGENT_TOKEN)

    restarted = RuntimeService(
        api.runtime, token=UI_TOKEN, agent_token=AGENT_TOKEN, host=config.host, port=0
    )
    await restarted.start()
    try:
        status, _, payload, raw = await asyncio.to_thread(
            _call, f"{restarted.url}/tasks", token=AGENT_TOKEN
        )
        assert status == 200, raw
        assert [item["task"]["task_id"] for item in payload["tasks"]] == [task_id]

        status, _, payload, _ = await asyncio.to_thread(
            _call, f"{restarted.url}/tasks/{task_id}", token=AGENT_TOKEN
        )
        assert status == 200
        assert payload["task"]["task_id"] == task_id

        # The task still exists, and the UI still sees it.
        status, _, payload, _ = await asyncio.to_thread(
            _call, f"{restarted.url}/tasks", token=UI_TOKEN
        )
        assert status == 200
        assert [item["task"]["task_id"] for item in payload["tasks"]] == [task_id]
    finally:
        await restarted.stop()


async def test_ow_06b_runtime_restart_restores_agent_task_visibility(
    api: Api, config: RuntimeConfig
) -> None:
    task_id, _ = await _seed_waiting(api, token=AGENT_TOKEN)
    await api.service.stop()
    await api.runtime.close()

    runtime = await Runtime.create(config)
    await runtime.start()
    await install_fakes(runtime)
    restarted = RuntimeService(
        runtime, token=UI_TOKEN, agent_token=AGENT_TOKEN, host=config.host, port=0
    )
    await restarted.start()
    try:
        status, _, payload, raw = await asyncio.to_thread(
            _call, f"{restarted.url}/tasks", token=AGENT_TOKEN
        )
        assert status == 200, raw
        assert [item["task"]["task_id"] for item in payload["tasks"]] == [task_id]

        status, _, payload, raw = await asyncio.to_thread(
            _call, f"{restarted.url}/tasks/{task_id}", token=AGENT_TOKEN
        )
        assert status == 200, raw
        assert payload["task"]["task_id"] == task_id
    finally:
        await restarted.stop()
        await runtime.close()


async def test_ow_07_a_created_task_is_registered_before_the_202_is_read(
    api: Api, config: RuntimeConfig
) -> None:
    """Ownership is recorded before the caller learns the id.

    What this proves: a GET issued *after* the 202 has been read — no sleep, no
    retry, no polling — already sees the task, and the id the caller was told
    about is the id that is registered. A second agent credential is a
    different principal and is refused, not merely filtered out of a list.

    What this does not prove: that ``record()`` runs before ``_send()``. From
    outside the process those two are microseconds apart and no external
    observation can order them; the guarantee is structural (the handler
    records, then returns, and the request path sends what it returned). What
    the test *can* rule out is registration being dropped or deferred past the
    caller's next request. It asserts no concurrency property.
    """
    other = RuntimeService(
        api.runtime,
        token=UI_TOKEN,
        credentials=CredentialSet(
            [
                Credential("ui", Identity.UI, UI_TOKEN, frozenset(Scope), TaskReach.ALL),
                Credential("agent-a", Identity.AGENT, AGENT_TOKEN, AGENT_SCOPES, TaskReach.OWN),
                Credential("agent-b", Identity.AGENT, AGENT_TOKEN_B, AGENT_SCOPES, TaskReach.OWN),
            ]
        ),
        host=config.host,
        port=0,
    )
    await other.start()
    try:
        api.runtime.registry.get("browser").candidates = candidates(1)
        status, headers, created, raw = await asyncio.to_thread(
            _call,
            f"{other.url}/tasks",
            token=AGENT_TOKEN,
            method="POST",
            body={"query": "a red cube", "limit": 1},
        )
        assert status == 202, raw
        task_id = created["task"]["task_id"]
        assert _header(headers, "Location") == f"/tasks/{task_id}"

        # No sleep, no retry: the very next request must already see it.
        status, _, view, raw = await asyncio.to_thread(
            _call, f"{other.url}/tasks/{task_id}", token=AGENT_TOKEN
        )
        assert status == 200, raw
        assert view["task"]["task_id"] == task_id

        status, _, listed, raw = await asyncio.to_thread(
            _call, f"{other.url}/tasks", token=AGENT_TOKEN
        )
        assert status == 200, raw
        assert [item["task"]["task_id"] for item in listed["tasks"]] == [task_id]

        # A different agent credential is refused on the direct read...
        status, _, denied, _ = await asyncio.to_thread(
            _call, f"{other.url}/tasks/{task_id}", token=AGENT_TOKEN_B
        )
        assert status == 403
        _assert_scope_denied(denied, scope="tasks:read", reach="own")
        # ...and its own list is genuinely empty, not merely ordered differently.
        status, _, other_list, _ = await asyncio.to_thread(
            _call, f"{other.url}/tasks", token=AGENT_TOKEN_B
        )
        assert status == 200
        assert other_list["tasks"] == []

        await api.runtime.references.wait_until_settled(task_id)
    finally:
        await other.stop()


# ============================================================================
# TM-EB — syntax versus semantics: 404 versus 405, and who sees which.
# ============================================================================
async def test_eb_01_unknown_route_is_404_without_echoing_the_path(api: Api) -> None:
    status, _, payload, raw = await _call_async(api, "/nope", token=UI_TOKEN)
    assert status == 404
    assert payload["error"]["code"] == "not_found"
    assert "/nope" not in raw.decode("utf-8")


async def test_eb_02_unknown_route_looks_the_same_to_both_identities(api: Api) -> None:
    ui = await _call_async(api, "/nope", token=UI_TOKEN)
    agent = await _call_async(api, "/nope", token=AGENT_TOKEN)
    assert ui[0] == agent[0] == 404
    assert ui[2] == agent[2]


async def test_eb_03_an_over_long_id_does_not_match_the_route(api: Api) -> None:
    status, _, payload, _ = await _call_async(api, "/tasks/" + "x" * 65, token=AGENT_TOKEN)
    assert status == 404, "syntax, not authorisation"
    assert payload["error"]["code"] == "not_found"


async def test_eb_04_an_over_long_artifact_id_is_404_even_on_a_denied_route(api: Api) -> None:
    status, _, payload, _ = await _call_async(
        api, "/artifacts/" + "x" * 65 + "/open", token=AGENT_TOKEN, method="POST", body={}
    )
    assert status == 404
    assert payload["error"]["code"] == "not_found"
    assert api.launches == []


async def test_eb_05_path_traversal_is_not_a_route(api: Api) -> None:
    status, _, payload, raw = await _call_async(
        api, "/artifacts/../../etc/passwd", token=AGENT_TOKEN
    )
    assert status == 404
    assert payload["error"]["code"] == "not_found"
    assert b"root:" not in raw


async def test_eb_06_wrong_method_on_a_real_route_is_405_with_allow(api: Api) -> None:
    status, headers, payload, _ = await _call_async(api, "/shutdown", token=AGENT_TOKEN)
    assert status == 405
    assert payload["error"]["code"] == "method_not_allowed"
    assert payload["error"]["details"]["allowed"] == ["POST"]
    assert _header(headers, "Allow") == "POST"


async def test_eb_07_405_does_not_depend_on_authorisation(api: Api) -> None:
    """The UI holds every scope, so this 405 cannot come from the scope layer."""
    status, headers, payload, _ = await _call_async(
        api, "/artifacts/whatever/preview", token=UI_TOKEN, method="POST", body={}
    )
    assert status == 405
    assert payload["error"]["details"]["allowed"] == ["GET"]
    assert _header(headers, "Allow") == "GET"


async def test_eb_08_method_check_precedes_scope_check(api: Api) -> None:
    """The agent may not read /health, yet PUT still answers 405, not 403."""
    status, headers, payload, _ = await _call_async(
        api, "/health", token=AGENT_TOKEN, method="PUT", body={}
    )
    assert status == 405
    assert payload["error"]["code"] == "method_not_allowed"
    assert _header(headers, "Allow") == "GET"


async def test_eb_09_authentication_precedes_the_method_check(api: Api) -> None:
    status, headers, payload, _ = await _call_async(api, "/health", method="PUT", body={})
    assert status == 401, "an unauthenticated caller must not learn that /health exists"
    assert payload["error"]["code"] == "unauthorized"
    assert _header(headers, "Allow") is None


async def test_eb_10_head_is_not_get_without_a_body(api: Api) -> None:
    status, headers, _, raw = await _call_async(api, "/health", token=UI_TOKEN, method="HEAD")
    assert status == 405
    assert _header(headers, "Allow") == "GET"
    assert raw == b""


async def test_eb_11_preview_is_not_a_task_subresource(api: Api) -> None:
    task_id, _ = await _seed_waiting(api, token=UI_TOKEN)
    status, _, payload, _ = await _call_async(api, f"/tasks/{task_id}/preview", token=UI_TOKEN)
    assert status == 404, "unlike /confirm, /preview is not a task action"
    assert payload["error"]["code"] == "not_found"


async def test_eb_12_loopback_preflight_is_answered_without_a_token(api: Api) -> None:
    status, headers, _, _ = await _call_async(
        api, "/tasks", method="OPTIONS", headers={"Origin": CORS_ORIGIN}
    )
    assert status == 204
    assert _header(headers, "Access-Control-Allow-Origin") == CORS_ORIGIN
    assert _header(headers, "Access-Control-Allow-Methods")


async def test_eb_13_preflight_from_a_foreign_origin_is_refused(api: Api) -> None:
    status, headers, payload, _ = await _call_async(
        api, "/tasks", method="OPTIONS", headers={"Origin": "https://evil.example"}
    )
    assert status == 401
    assert payload["error"]["code"] == "unauthorized"
    assert _header(headers, "Access-Control-Allow-Origin") is None


async def test_eb_14_a_loopback_origin_is_not_a_credential(api: Api) -> None:
    status, _, payload, _ = await _call_async(api, "/health", headers={"Origin": CORS_ORIGIN})
    assert status == 401
    assert payload["error"]["code"] == "unauthorized"


# ============================================================================
# TM-MF — the route table cannot drift.
# ============================================================================
EXPECTED_ROUTES: dict[tuple[str, str], str] = {
    ("/health", "GET"): "runtime:diagnostics",
    ("/adapters", "GET"): "runtime:read",
    ("/events", "GET"): "events:read",
    ("/tasks", "GET"): "tasks:read",
    ("/tasks", "POST"): "tasks:create",
    ("/tasks/{id}", "GET"): "tasks:read",
    ("/tasks/{id}/confirm", "POST"): "tasks:confirm",
    ("/tasks/{id}/cancel", "POST"): "tasks:cancel",
    ("/artifacts/{id}", "GET"): "artifacts:read",
    ("/artifacts/{id}/preview", "GET"): "artifacts:preview",
    ("/artifacts/{id}/open", "POST"): "artifacts:open",
    ("/plugins", "GET"): "plugins:read",
    ("/plugins/import", "POST"): "plugins:import",
    ("/plugins/{id}/approve", "POST"): "plugins:approve",
    ("/plugins/{id}/activate", "POST"): "plugins:activate",
    ("/plugins/{id}/revoke", "POST"): "plugins:revoke",
    ("/plugins/{id}/uninstall", "POST"): "plugins:uninstall",
    ("/plugins/{id}/invoke", "POST"): "plugins:invoke",
    ("/shutdown", "POST"): "runtime:shutdown",
}


def test_mf_01_route_inventory_matches_the_frozen_list() -> None:
    actual = {(spec.pattern, method) for spec in ROUTE_TABLE for method in spec.methods}
    assert actual == set(EXPECTED_ROUTES), {
        "missing": sorted(set(EXPECTED_ROUTES) - actual),
        "undeclared": sorted(actual - set(EXPECTED_ROUTES)),
    }


def test_mf_02_every_method_has_the_frozen_decision() -> None:
    decisions: dict[tuple[str, str], str | None] = {}
    for spec in ROUTE_TABLE:
        for method, decision in spec.methods.items():
            if decision is None:
                decisions[(spec.pattern, method)] = None
            elif isinstance(decision, Scope):
                decisions[(spec.pattern, method)] = decision.value
            else:  # pragma: no cover - NO_AUTH has no route today
                decisions[(spec.pattern, method)] = "NO_AUTH"
    assert decisions == EXPECTED_ROUTES

    assert _STATUS_BY_CODE["insufficient_scope"] == 403
    assert _STATUS_BY_CODE["method_not_allowed"] == 405


async def test_mf_03_an_undecided_route_denies_everyone(api: Api, config: RuntimeConfig) -> None:
    service = RuntimeService(
        api.runtime,
        token=UI_TOKEN,
        agent_token=AGENT_TOKEN,
        routes=(*ROUTE_TABLE, RouteSpec("/broken", {"GET": None})),
        host=config.host,
        port=0,
    )
    await service.start()
    try:
        for token in (UI_TOKEN, AGENT_TOKEN):
            status, _, payload, raw = await asyncio.to_thread(
                _call, f"{service.url}/broken", token=token
            )
            assert status == 403, raw
            assert payload["error"]["code"] == "insufficient_scope"
            assert payload["error"]["details"]["required_scope"] is None
    finally:
        await service.stop()


def test_mf_04_options_is_declared_rather_than_skipped() -> None:
    assert "OPTIONS" in NO_AUTH_METHODS


def test_mf_05_instance_filtering_is_declared_on_exactly_three_routes() -> None:
    filtered = {spec.pattern for spec in ROUTE_TABLE if spec.filter_instance}
    assert filtered == {"/tasks", "/tasks/{id}", "/artifacts/{id}"}


# ============================================================================
# TM-EX — nothing sensitive leaves through a refusal.
# ============================================================================
async def test_ex_01_health_refusal_carries_no_diagnostics(api: Api) -> None:
    _, _, _, raw = await _call_async(api, "/health", token=AGENT_TOKEN)
    text = raw.decode("utf-8")
    assert "database_path" not in text
    assert "components" not in text
    assert "task_" not in text
    assert "\\" not in text


async def test_ex_02_event_payloads_stay_within_the_known_fields(api: Api) -> None:
    await _seed_waiting(api, token=UI_TOKEN)
    status, _, payload, _ = await _call_async(api, "/events", token=UI_TOKEN)
    assert status == 200

    allowed = {"artifact_id", "kind", "task_id", "run_id", "status", "adapter_id"}
    seen: set[str] = set()
    for event in payload["events"]:
        keys = set(event["payload"])
        assert keys <= allowed, (event["type"], keys - allowed)
        seen |= keys
    assert {"task_id", "run_id", "status", "artifact_id"} <= seen

    text = json.dumps(payload)
    assert "file://" not in text
    assert str(api.runtime.config.data_dir) not in text
    assert UI_TOKEN not in text


async def test_ex_03_metadata_and_bytes_are_separate_capabilities(api: Api) -> None:
    _, selected = await _seed_waiting(api, token=AGENT_TOKEN)
    metadata = await _call_async(api, f"/artifacts/{selected[0]}", token=AGENT_TOKEN)
    assert metadata[0] == 200
    assert "uri" not in metadata[2]["artifact"]

    preview = await _call_async(api, f"/artifacts/{selected[0]}/preview", token=AGENT_TOKEN)
    assert preview[0] == 403
    assert preview[1]["Content-Type"].startswith("application/json")


async def test_ex_04_refusals_never_echo_a_token_or_a_raw_path(api: Api) -> None:
    responses = [
        await _call_async(api, "/nope", token=AGENT_TOKEN),
        await _call_async(api, "/shutdown", token=AGENT_TOKEN),
        await _call_async(api, "/health", token=AGENT_TOKEN),
    ]
    for status, _, _, raw in responses:
        assert status in {403, 404, 405}
        text = raw.decode("utf-8")
        assert AGENT_TOKEN not in text
        assert UI_TOKEN not in text
        assert "/nope" not in text


# ============================================================================
# Unit-level guards for the identity model itself.
# ============================================================================
def test_credential_set_rejects_duplicate_tokens() -> None:
    duplicate = Credential("b", Identity.AGENT, UI_TOKEN, frozenset(), TaskReach.OWN)
    ui = Credential("ui", Identity.UI, UI_TOKEN, frozenset(Scope), TaskReach.ALL)
    with pytest.raises(ValueError):
        CredentialSet([ui, duplicate])


def test_credential_set_rejects_an_empty_table() -> None:
    with pytest.raises(ValueError):
        CredentialSet([])


def test_agent_scopes_exclude_diagnostics_and_events() -> None:
    assert Scope.RUNTIME_DIAGNOSTICS not in AGENT_SCOPES
    assert Scope.EVENTS_READ not in AGENT_SCOPES
    assert {
        Scope.RUNTIME_READ,
        Scope.TASKS_READ,
        Scope.TASKS_CREATE,
        Scope.ARTIFACTS_READ,
        Scope.PLUGINS_READ,
        Scope.PLUGINS_INVOKE,
    } == AGENT_SCOPES


def test_registry_keeps_credentials_apart() -> None:
    registry = IssuedTaskRegistry()
    registry.record("a", "task_1")
    registry.record("b", "task_2")
    assert registry.ordered("a") == ("task_1",)
    assert registry.ordered("b") == ("task_2",)
    assert registry.issued("missing") == frozenset()
