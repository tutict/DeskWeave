"""Path identity: normalisation order, aliases, and the paths we refuse.

Everything here is a pure function of paths and filesystem metadata; no test in
this file takes a real lock.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from deskweave_lockfile import (
    LockSpec,
    LockUnavailableError,
    lock_path_for,
    normalize_resource,
    resource_key,
    spec_for,
)
from deskweave_lockfile import paths as paths_mod

WINDOWS_ONLY = pytest.mark.skipif(sys.platform != "win32", reason="Windows path semantics")
POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="POSIX-specific branch")


# -- 1. normalisation order -------------------------------------------------


def test_expanduser_runs_before_resolve(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``~`` must be expanded first: ``resolve`` treats it as a literal name."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))

    resolved = normalize_resource("~/data")

    assert resolved == (tmp_path / "data").resolve(strict=False)
    assert "~" not in str(resolved)


def test_resolve_alone_would_invent_a_directory_named_tilde(tmp_path: Path) -> None:
    """The failure the order exists to prevent, stated as an assertion."""
    naive = Path("~").resolve(strict=False)
    assert naive.name == "~"
    assert naive.parent == Path.cwd().resolve(strict=False)


def test_empty_path_is_refused() -> None:
    with pytest.raises(LockUnavailableError) as caught:
        normalize_resource("   ")
    assert "empty path" in caught.value.message


# -- 2. relative / absolute / dot / dotdot ---------------------------------


def test_relative_and_absolute_agree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert normalize_resource(".dw") == normalize_resource(str(tmp_path / ".dw"))


def test_dot_and_dotdot_collapse(tmp_path: Path) -> None:
    a = normalize_resource(tmp_path / "x" / ".." / "y" / "." / "z")
    b = normalize_resource(tmp_path / "y" / "z")
    assert a == b


def test_relative_spelling_produces_the_same_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert resource_key(".dw") == resource_key(str(tmp_path / ".dw"))


# -- 3. Windows case, separators, symlinks, junctions ----------------------


@WINDOWS_ONLY
def test_windows_case_and_separator_are_one_resource(tmp_path: Path) -> None:
    loud = str(tmp_path).upper() + "\\Data"
    quiet = str(tmp_path).lower() + "/data"
    assert resource_key(loud) == resource_key(quiet)


def test_symlink_alias_is_one_resource(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.mkdir()
    alias = tmp_path / "alias"
    try:
        alias.symlink_to(target, target_is_directory=True)
    except OSError as exc:  # pragma: no cover - needs a privilege on Windows
        pytest.skip(f"cannot create a symlink here: {exc}")

    assert resource_key(alias) == resource_key(target)
    assert os.path.samefile(alias, target)


@WINDOWS_ONLY
def test_junction_alias_is_one_resource(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.mkdir()
    junction = tmp_path / "junction"
    done = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(junction), str(target)],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if done.returncode != 0:
        pytest.skip(f"mklink /J refused: {done.stderr.strip() or done.stdout.strip()}")

    assert resource_key(junction) == resource_key(target)
    assert os.path.samefile(junction, target)


# -- 4. targets that do not exist yet --------------------------------------


def test_nonexistent_target_resolves_without_touching_it(tmp_path: Path) -> None:
    target = tmp_path / "not-yet" / "deskweave.db"
    resolved = normalize_resource(target)
    assert resolved == target.resolve(strict=False)
    assert not resolved.exists()


def test_lock_file_for_missing_database_is_beside_it(tmp_path: Path) -> None:
    target = tmp_path / "deskweave.db"
    # lock_path_for resolves first; on Windows CI tmp_path can carry an 8.3
    # short name (RUNNER~1) that resolve() expands.
    assert lock_path_for(target) == target.resolve(strict=False).with_name("deskweave.db.lock")


# -- 5. lock file rules ----------------------------------------------------


def test_directory_lock_lives_inside_the_directory(tmp_path: Path) -> None:
    data = tmp_path / "data"
    assert lock_path_for(data, kind="directory") == data.resolve(strict=False) / ".deskweave.lock"


def test_two_resources_can_share_one_lock_file(tmp_path: Path) -> None:
    """The degenerate case the dedupe exists for: a *file* named like our dir lock."""
    data = tmp_path / "data"
    as_directory = spec_for(data, role="data_dir", kind="directory")
    as_file = spec_for(data / ".deskweave", role="database", kind="file")

    assert as_directory.lock_path == as_file.lock_path
    assert as_directory.key == as_file.key
    assert as_directory.resource_key != as_file.resource_key


def test_spec_keeps_both_keys_apart(tmp_path: Path) -> None:
    spec = spec_for(tmp_path / "data", role="data_dir", kind="directory")
    assert spec.role == "data_dir"
    assert spec.key == os.path.normcase(str(spec.lock_path))
    assert spec.resource_key == os.path.normcase(str(spec.resource))


# -- 6. refused paths ------------------------------------------------------


@WINDOWS_ONLY
def test_unc_path_is_refused(tmp_path: Path) -> None:
    spec = LockSpec(
        role="data_dir",
        resource=Path(r"\\server\share\data"),
        lock_path=Path(r"\\server\share\data\.deskweave.lock"),
    )
    with pytest.raises(LockUnavailableError) as caught:
        paths_mod.ensure_supported(spec)
    assert "UNC" in caught.value.message


@WINDOWS_ONLY
def test_remote_drive_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths_mod, "drive_type", lambda root: 4)
    spec = spec_for(tmp_path / "data", role="data_dir", kind="directory")
    with pytest.raises(LockUnavailableError) as caught:
        paths_mod.ensure_supported(spec)
    assert "network drive" in caught.value.message


@WINDOWS_ONLY
def test_absent_drive_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths_mod, "drive_type", lambda root: 1)
    spec = spec_for(tmp_path / "data", role="data_dir", kind="directory")
    with pytest.raises(LockUnavailableError) as caught:
        paths_mod.ensure_supported(spec)
    assert "not available" in caught.value.message


def test_lock_file_replaced_by_a_symlink_is_refused(tmp_path: Path) -> None:
    data = tmp_path / "data"
    data.mkdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.write_bytes(b"")
    try:
        (data / ".deskweave.lock").symlink_to(elsewhere)
    except OSError as exc:  # pragma: no cover - needs a privilege on Windows
        pytest.skip(f"cannot create a symlink here: {exc}")

    spec = spec_for(data, role="data_dir", kind="directory")
    with pytest.raises(LockUnavailableError) as caught:
        paths_mod.ensure_supported(spec)
    assert "symbolic link" in caught.value.message


@POSIX_ONLY
def test_case_insensitive_volume_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths_mod, "case_insensitive_volume", lambda container: True)
    spec = spec_for(tmp_path / "data", role="data_dir", kind="directory")
    with pytest.raises(LockUnavailableError) as caught:
        paths_mod.ensure_supported(spec)
    assert "ignores case" in caught.value.message


# -- 7. the case probe itself ---------------------------------------------


def test_probe_answers_for_this_filesystem(tmp_path: Path) -> None:
    """On NTFS the probe must say "folds"; on a case-sensitive POSIX FS, "does not"."""
    folded = paths_mod.case_insensitive_volume(tmp_path / "probe-here")
    if sys.platform == "win32":
        assert folded is True
    else:
        assert folded is False


def test_probe_leaves_nothing_behind(tmp_path: Path) -> None:
    container = tmp_path / "probe-cleanup"
    paths_mod.case_insensitive_volume(container)
    leftovers = [item.name for item in container.iterdir() if "caseprobe" in item.name.lower()]
    assert leftovers == []


def test_probe_failure_is_an_error_not_an_assumption(tmp_path: Path) -> None:
    """A container that cannot be created must not be read as "case-sensitive"."""
    occupied = tmp_path / "occupied"
    occupied.write_bytes(b"")
    with pytest.raises(LockUnavailableError) as caught:
        paths_mod.case_insensitive_volume(occupied)
    assert "cannot be created" in caught.value.message
