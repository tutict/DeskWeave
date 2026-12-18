"""Strict locking: one owner per resource, rollback, and ownership-bound release.

These are single-process tests. Real multi-process contention is C-5 and is not
covered here.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

import pytest

from deskweave_lockfile import (
    LockError,
    LockGuard,
    LockInUseError,
    LockSpec,
    LockUnavailableError,
    acquire_many,
    held_lock_keys,
    order_specs,
    spec_for,
)
from deskweave_lockfile import guard as guard_mod


@pytest.fixture(autouse=True)
def _empty_registry() -> None:
    """A leaked claim would make every later test look like a conflict."""
    with guard_mod._GUARD:
        guard_mod._REGISTRY.clear()
    yield
    with guard_mod._GUARD:
        guard_mod._REGISTRY.clear()


def _spec(tmp_path: Path, name: str = "a.db", *, role: str = "database") -> LockSpec:
    return spec_for(tmp_path / name, role=role)


# -- 5. same process, same thread ------------------------------------------


def test_second_claim_in_the_same_thread_is_refused(tmp_path: Path) -> None:
    spec = _spec(tmp_path)
    first = acquire_many([spec])
    try:
        with pytest.raises(LockInUseError) as caught:
            acquire_many([spec])
        assert caught.value.same_process is True
        assert caught.value.details["role"] == "database"
        assert "only once" in caught.value.message
    finally:
        first.release()


# -- 6. same process, another thread ---------------------------------------


def test_second_claim_from_another_thread_is_refused(tmp_path: Path) -> None:
    spec = _spec(tmp_path)
    first = acquire_many([spec])
    outcome: list[BaseException | None] = []

    def contend() -> None:
        try:
            acquire_many([spec]).release()
        except BaseException as exc:
            outcome.append(exc)

    try:
        worker = threading.Thread(target=contend)
        worker.start()
        worker.join(timeout=30)
        assert not worker.is_alive()
    finally:
        first.release()

    assert len(outcome) == 1
    assert isinstance(outcome[0], LockInUseError)
    assert outcome[0].same_process is True


# -- 7. release then re-acquire -------------------------------------------


def test_release_makes_the_resource_available_again(tmp_path: Path) -> None:
    spec = _spec(tmp_path)
    first = acquire_many([spec])
    first.release()

    assert held_lock_keys() == frozenset()
    second = acquire_many([spec])
    assert second.keys == (spec.key,)
    second.release()


# -- 8. idempotent release -------------------------------------------------


def test_release_twice_is_a_no_op(tmp_path: Path) -> None:
    spec = _spec(tmp_path)
    first = acquire_many([spec])
    first.release()
    first.release()

    assert first.released is True
    assert held_lock_keys() == frozenset()
    other = acquire_many([spec])
    other.release()


# -- 9/11. fixed order and dedupe -----------------------------------------


def test_specs_are_ordered_by_lock_key_and_deduplicated(tmp_path: Path) -> None:
    later = _spec(tmp_path, "z.db")
    earlier = _spec(tmp_path, "a.db")
    duplicate = _spec(tmp_path, "a.db", role="database-again")

    ordered = order_specs([later, earlier, duplicate])

    assert [spec.key for spec in ordered] == sorted({later.key, earlier.key})
    assert len(ordered) == 2
    assert ordered[0].role == "database"  # first spelling wins


def test_guard_holds_locks_in_order(tmp_path: Path) -> None:
    later = _spec(tmp_path, "z.db")
    earlier = _spec(tmp_path, "a.db")
    guard = acquire_many([later, earlier])
    try:
        assert guard.keys == tuple(sorted([later.key, earlier.key]))
        assert len(guard.lock_paths) == 2
    finally:
        guard.release()


def test_two_resources_sharing_one_lock_file_are_locked_once(tmp_path: Path) -> None:
    data = tmp_path / "data"
    as_directory = spec_for(data, role="data_dir", kind="directory")
    as_file = spec_for(data / ".deskweave", role="database", kind="file")
    assert as_directory.key == as_file.key

    guard = acquire_many([as_directory, as_file])
    try:
        assert len(guard.keys) == 1
    finally:
        guard.release()


# -- 10. rollback ----------------------------------------------------------


def test_a_failure_on_the_second_lock_releases_the_first(tmp_path: Path) -> None:
    """The failing spec sorts second, so the first one is really acquired first."""
    good = _spec(tmp_path, "a.db")
    bad = _spec(tmp_path, "z.db", role="failing")
    assert good.key < bad.key
    bad.lock_path.mkdir()  # a directory where the lock file should be

    with pytest.raises(LockUnavailableError) as caught:
        acquire_many([good, bad])

    assert not isinstance(caught.value, LockInUseError)
    assert caught.value.details["role"] == "failing"
    assert held_lock_keys() == frozenset()

    # The first lock is genuinely free again, not merely absent from the registry.
    retry = acquire_many([good])
    retry.release()


def test_empty_request_is_a_lock_error() -> None:
    with pytest.raises(LockError) as caught:
        acquire_many([])
    assert "no lock specs" in caught.value.message


# -- 12. token ownership ---------------------------------------------------


def test_a_stale_guard_cannot_free_the_current_owner(tmp_path: Path) -> None:
    """Release is bound to the token, not to "call release in a finally"."""
    spec = _spec(tmp_path)
    stale = acquire_many([spec])
    stale.release()

    current = acquire_many([spec])
    try:
        stale._released = False  # simulate a guard that somehow runs release again
        stale.release()

        assert held_lock_keys() == frozenset({spec.key})
        assert current.released is False
        assert current.keys == (spec.key,)
    finally:
        current.release()


# -- 13. refused resources -------------------------------------------------


def test_unsupported_resource_is_refused_before_anything_is_claimed(tmp_path: Path) -> None:
    target = tmp_path / "data"
    target.mkdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.write_bytes(b"")
    try:
        (target / ".deskweave.lock").symlink_to(elsewhere)
    except OSError as exc:  # pragma: no cover - needs a privilege on Windows
        pytest.skip(f"cannot create a symlink here: {exc}")

    spec = spec_for(target, role="data_dir", kind="directory")
    with pytest.raises(LockUnavailableError):
        acquire_many([spec])

    assert held_lock_keys() == frozenset()


def test_a_lock_file_that_cannot_be_opened_is_not_a_conflict(tmp_path: Path) -> None:
    spec = _spec(tmp_path)
    spec.lock_path.mkdir()

    with pytest.raises(LockUnavailableError) as caught:
        acquire_many([spec])

    assert not isinstance(caught.value, LockInUseError)
    assert "refusing to run unlocked" in caught.value.message


# -- 14. no silent degradation --------------------------------------------


def test_platform_failure_does_not_degrade_to_running_unlocked(tmp_path: Path) -> None:
    spec = _spec(tmp_path)

    def refuse(fd: int, target: LockSpec) -> str:
        raise LockUnavailableError("no primitive here")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(guard_mod, "_lock_fd", refuse)
        with pytest.raises(LockUnavailableError):
            acquire_many([spec])

    assert held_lock_keys() == frozenset()

    # And nothing was left half-open: the same resource can be locked now.
    recovered = acquire_many([spec])
    recovered.release()


def test_release_never_raises_even_when_unlocking_fails(tmp_path: Path) -> None:
    spec = _spec(tmp_path)
    guard = acquire_many([spec])

    def explode(fd: int, backend: str) -> None:
        raise OSError("boom")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(guard_mod, "_unlock_fd", explode)
        guard.release()  # must not raise

    assert guard.released is True
    assert held_lock_keys() == frozenset()


# -- 15. contrast with the plugin-wasm implementation ---------------------


def test_strict_refusal_contrasts_with_the_reference_counted_implementation(
    tmp_path: Path,
) -> None:
    """Same OS primitive, opposite in-process semantics - on purpose.

    ``deskweave_plugin_wasm.locking`` reference-counts a process-wide lock, so a
    second ``acquire`` in one interpreter succeeds. Reusing it for the runtime
    would legalise a second runtime in one process, which is the whole thing
    this package exists to prevent.
    """
    plugin = pytest.importorskip("deskweave_plugin_wasm.locking")

    store = tmp_path / "approvals.json"
    store.write_text("{}", encoding="utf-8")
    lock_path = plugin.lock_path_for(store)

    first = plugin.acquire(store)
    second = None
    try:
        second = plugin.acquire(store)  # reference count: succeeds
        assert first.lock_path == second.lock_path
        assert plugin.held_keys() == frozenset({os.path.normcase(str(store.resolve()))})

        # Our package, aimed at the very same lock file, sees a busy OS lock.
        spec = LockSpec(role="comparison", resource=store.resolve(), lock_path=lock_path)
        with pytest.raises(LockInUseError) as caught:
            acquire_many([spec])
        assert caught.value.same_process is False
    finally:
        if second is not None:
            plugin.release(second)
        plugin.release(first)

    assert plugin.held_keys() == frozenset()

    # Once the other implementation lets go, the same lock file is ours.
    ours = acquire_many([LockSpec(role="comparison", resource=store, lock_path=lock_path)])
    try:
        assert len(ours.keys) == 1
    finally:
        ours.release()


def test_guard_is_usable_as_a_context_manager(tmp_path: Path) -> None:
    spec = _spec(tmp_path)
    with acquire_many([spec]) as guard:
        assert isinstance(guard, LockGuard)
        assert held_lock_keys() == frozenset({spec.key})
    assert held_lock_keys() == frozenset()
