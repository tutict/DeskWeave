"""Unit tests for SQLite initialization, migrations and persistence."""

from __future__ import annotations

from pathlib import Path

import pytest

from deskweave_contracts import (
    PersistenceError,
    TaskRecord,
    TaskStatus,
    WorkflowRunRecord,
    WorkflowRunStatus,
)
from deskweave_runtime.persistence import (
    LATEST_VERSION,
    Database,
    TaskRepository,
    WorkflowRunRepository,
)
from deskweave_runtime.persistence import database as database_module
from deskweave_runtime.persistence.migrations import MIGRATIONS, Migration


async def test_schema_version_is_latest(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db")
    await db.initialize()
    try:
        assert await db.schema_version() == LATEST_VERSION
    finally:
        await db.close()


async def test_data_survives_restart(tmp_path: Path) -> None:
    path = tmp_path / "test.db"

    db = Database(path)
    await db.initialize()
    runs = WorkflowRunRepository(db)
    await runs.create(
        WorkflowRunRecord(run_id="r1", workflow="demo", status=WorkflowRunStatus.RUNNING)
    )
    tasks = TaskRepository(db)
    await tasks.create(TaskRecord(task_id="t1", run_id="r1", name="collect"))
    await db.close()

    reopened = Database(path)
    await reopened.initialize()
    try:
        run = await WorkflowRunRepository(reopened).get("r1")
        assert run.workflow == "demo"
        task = await TaskRepository(reopened).get("t1")
        assert task.status is TaskStatus.PENDING
    finally:
        await reopened.close()


async def test_close_is_idempotent(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db")
    await db.initialize()
    await db.close()
    await db.close()
    assert not db.is_open


async def test_initialize_is_idempotent(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db")
    await db.initialize()
    await db.initialize()
    assert await db.schema_version() == LATEST_VERSION
    await db.close()


async def test_task_update_roundtrip(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db")
    await db.initialize()
    try:
        runs = WorkflowRunRepository(db)
        await runs.create(WorkflowRunRecord(run_id="r1", workflow="demo"))
        tasks = TaskRepository(db)
        await tasks.create(TaskRecord(task_id="t1", run_id="r1", name="collect"))
        updated = await tasks.update("t1", status=TaskStatus.RUNNING, result={"n": 1})
        assert updated.status is TaskStatus.RUNNING
        assert updated.result == {"n": 1}
    finally:
        await db.close()


async def test_compare_and_set_updates_only_when_the_status_matches(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db")
    await db.initialize()
    try:
        runs = WorkflowRunRepository(db)
        await runs.create(WorkflowRunRecord(run_id="r1", workflow="demo"))
        tasks = TaskRepository(db)
        await tasks.create(TaskRecord(task_id="t1", run_id="r1", name="collect"))

        assert (
            await tasks.update_if_status("t1", TaskStatus.RUNNING, status=TaskStatus.SUCCEEDED)
            is None
        )
        assert (await tasks.get("t1")).status is TaskStatus.PENDING

        updated = await tasks.update_if_status(
            "t1", TaskStatus.PENDING, status=TaskStatus.RUNNING
        )
        assert updated is not None
        assert updated.status is TaskStatus.RUNNING

        assert (
            await runs.update_status_if(
                "r1", WorkflowRunStatus.RUNNING, WorkflowRunStatus.SUCCEEDED
            )
            is None
        )
        finished = await runs.update_status_if(
            "r1", WorkflowRunStatus.PENDING, WorkflowRunStatus.SUCCEEDED
        )
        assert finished is not None
        assert finished.status is WorkflowRunStatus.SUCCEEDED
    finally:
        await db.close()


async def test_task_owner_is_persisted_but_not_part_of_task_record(tmp_path: Path) -> None:
    path = tmp_path / "owned.db"
    db = Database(path)
    await db.initialize()
    try:
        runs = WorkflowRunRepository(db)
        await runs.create(WorkflowRunRecord(run_id="r-agent", workflow="reference"))
        tasks = TaskRepository(db)
        await tasks.create(
            TaskRecord(task_id="t-agent", run_id="r-agent", name="agent task"),
            owner_credential_id="agent",
        )
    finally:
        await db.close()

    reopened = Database(path)
    await reopened.initialize()
    try:
        tasks = TaskRepository(reopened)
        assert [task.task_id for task in await tasks.list(owner_credential_id="agent")] == [
            "t-agent"
        ]
        assert await tasks.list(owner_credential_id="other") == []
        assert [task.task_id for task in await tasks.list()] == ["t-agent"]
        assert "owner_credential_id" not in (await tasks.get("t-agent")).model_dump(mode="json")
        assert await reopened.schema_version() == 3
    finally:
        await reopened.close()


async def test_failed_migration_releases_the_connection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = Migration(version=1, name="broken", statements=("THIS IS NOT SQL",))
    monkeypatch.setattr(database_module, "MIGRATIONS", (broken,))

    db = Database(tmp_path / "broken.db")
    with pytest.raises(PersistenceError):
        await db.initialize()
    assert not db.is_open, "a failed initialize must not leave an open connection behind"


async def test_v2_database_migration_keeps_existing_tasks_unowned(
    tmp_path: Path, monkeypatch
) -> None:
    path = tmp_path / "v2.db"
    monkeypatch.setattr(database_module, "MIGRATIONS", MIGRATIONS[:2])
    old_db = Database(path)
    await old_db.initialize()
    runs = WorkflowRunRepository(old_db)
    await runs.create(WorkflowRunRecord(run_id="r-old", workflow="reference"))
    # Simulate a v2 writer, whose INSERT cannot mention the not-yet-existing column.
    await old_db.execute(
        "INSERT INTO task (task_id, run_id, name, status, created_at, updated_at, error, result)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "t-old",
            "r-old",
            "legacy task",
            "pending",
            "2026-01-01T00:00:00+00:00",
            "2026-01-01T00:00:00+00:00",
            None,
            "{}",
        ),
    )
    await old_db.close()

    monkeypatch.setattr(database_module, "MIGRATIONS", MIGRATIONS)
    upgraded = Database(path)
    await upgraded.initialize()
    try:
        tasks = TaskRepository(upgraded)
        assert await upgraded.schema_version() == 3
        assert [task.task_id for task in await tasks.list()] == ["t-old"]
        assert await tasks.list(owner_credential_id="agent") == []
    finally:
        await upgraded.close()
