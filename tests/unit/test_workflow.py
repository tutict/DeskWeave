"""Unit tests for the workflow / task state machine."""

from __future__ import annotations

import pytest

from deskweave_contracts import (
    EventType,
    LifecycleError,
    NotFoundError,
    TaskStatus,
    WorkflowRunRecord,
    WorkflowRunStatus,
)
from deskweave_runtime import Runtime


async def test_run_and_task_lifecycle(runtime: Runtime) -> None:
    run = await runtime.workflow.start_run("demo")
    assert run.status is WorkflowRunStatus.RUNNING

    task = await runtime.workflow.create_task(run.run_id, "collect")
    assert task.status is TaskStatus.PENDING

    task = await runtime.workflow.set_task_status(task.task_id, TaskStatus.RUNNING)
    task = await runtime.workflow.set_task_status(task.task_id, TaskStatus.WAITING_FOR_CONFIRMATION)
    task = await runtime.workflow.set_task_status(task.task_id, TaskStatus.SUCCEEDED)
    assert task.status is TaskStatus.SUCCEEDED

    run = await runtime.workflow.finish_run(run.run_id, WorkflowRunStatus.SUCCEEDED)
    assert run.status is WorkflowRunStatus.SUCCEEDED


async def test_illegal_task_transition_raises(runtime: Runtime) -> None:
    run = await runtime.workflow.start_run("demo")
    task = await runtime.workflow.create_task(run.run_id, "t")
    with pytest.raises(LifecycleError):
        await runtime.workflow.set_task_status(task.task_id, TaskStatus.SUCCEEDED)


async def test_terminal_task_cannot_transition(runtime: Runtime) -> None:
    run = await runtime.workflow.start_run("demo")
    task = await runtime.workflow.create_task(run.run_id, "t")
    await runtime.workflow.cancel_task(task.task_id)
    with pytest.raises(LifecycleError):
        await runtime.workflow.set_task_status(task.task_id, TaskStatus.RUNNING)


async def test_create_task_for_unknown_run_raises(runtime: Runtime) -> None:
    with pytest.raises(NotFoundError):
        await runtime.workflow.create_task("missing-run", "t")


async def test_status_changes_emit_events(runtime: Runtime) -> None:
    seen: list[EventType] = []
    runtime.events.subscribe(lambda event: seen.append(event.type))
    run = await runtime.workflow.start_run("demo")
    await runtime.workflow.create_task(run.run_id, "t")
    assert EventType.WORKFLOW_RUN_STATUS_CHANGED in seen
    assert EventType.TASK_STATUS_CHANGED in seen


async def test_set_task_status_rechecks_when_the_row_moves_before_the_write(
    runtime: Runtime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = await runtime.workflow.start_run("demo")
    task = await runtime.workflow.create_task(run.run_id, "t")
    tasks = runtime.workflow._tasks  # type: ignore[attr-defined]
    original = tasks.update_if_status
    checked: list[TaskStatus] = []
    raced = False

    async def racing_update(task_id, expected, *, status, error=None, result=None):
        nonlocal raced
        checked.append(expected)
        if not raced:
            raced = True
            # Another writer moves the task after the engine's read but before
            # its guarded update, so the first compare-and-set matches no row.
            await original(task_id, expected, status=TaskStatus.RUNNING)
        return await original(task_id, expected, status=status, error=error, result=result)

    monkeypatch.setattr(tasks, "update_if_status", racing_update)
    task = await runtime.workflow.set_task_status(task.task_id, TaskStatus.FAILED)
    assert task.status is TaskStatus.FAILED
    assert checked == [TaskStatus.PENDING, TaskStatus.RUNNING]


async def test_finish_run_rechecks_when_the_row_moves_before_the_write(
    runtime: Runtime, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = runtime.workflow._runs  # type: ignore[attr-defined]
    await runs.create(
        WorkflowRunRecord(run_id="r-race", workflow="demo", status=WorkflowRunStatus.PENDING)
    )
    original = runs.update_status_if
    checked: list[WorkflowRunStatus] = []
    raced = False

    async def racing_update(run_id, expected, status):
        nonlocal raced
        checked.append(expected)
        if not raced:
            raced = True
            await original(run_id, expected, status=WorkflowRunStatus.RUNNING)
        return await original(run_id, expected, status=status)

    monkeypatch.setattr(runs, "update_status_if", racing_update)
    finished = await runtime.workflow.finish_run("r-race", WorkflowRunStatus.FAILED)
    assert finished.status is WorkflowRunStatus.FAILED
    assert checked == [WorkflowRunStatus.PENDING, WorkflowRunStatus.RUNNING]
