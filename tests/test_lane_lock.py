from __future__ import annotations

import sys

import pytest

from govkit import lane_lock
from govkit.lane_lock import LockError, read_lock, release, status, take
from tests.conftest import call


def test_take_status_release(tmp_path):
    lock = take(tmp_path, "lane-gpu", "agent-a", "eval run", ttl=60, now=1000.0)
    assert lock.owner == "agent-a"
    assert "held by agent-a" in status(tmp_path, "lane-gpu", now=1010.0)[0]
    release(tmp_path, "lane-gpu", "agent-a")
    assert read_lock(tmp_path, "lane-gpu") is None
    assert status(tmp_path, "lane-gpu") == ["lane-gpu: free"]


def test_second_owner_is_refused(tmp_path):
    take(tmp_path, "lane-gpu", "agent-a", "eval", ttl=60, now=1000.0)
    with pytest.raises(LockError, match="refused, lane-gpu: held by agent-a"):
        take(tmp_path, "lane-gpu", "agent-b", "tests", ttl=60, now=1030.0)


def test_same_owner_cannot_double_take(tmp_path):
    take(tmp_path, "lane-gpu", "agent-a", "eval", ttl=60, now=1000.0)
    with pytest.raises(LockError, match="already held by you"):
        take(tmp_path, "lane-gpu", "agent-a", "eval", ttl=60, now=1001.0)


def test_stale_lock_needs_explicit_takeover(tmp_path):
    take(tmp_path, "lane-gpu", "agent-a", "eval", ttl=60, now=1000.0)
    assert "STALE" in status(tmp_path, now=2000.0)[0]
    with pytest.raises(LockError, match="take-over-stale"):
        take(tmp_path, "lane-gpu", "agent-b", "tests", ttl=60, now=2000.0)
    lock = take(tmp_path, "lane-gpu", "agent-b", "tests", ttl=60, take_over_stale=True, now=2000.0)
    assert lock.owner == "agent-b"


def test_take_over_flag_does_not_break_a_live_lock(tmp_path):
    take(tmp_path, "lane-gpu", "agent-a", "eval", ttl=60, now=1000.0)
    with pytest.raises(LockError, match="refused"):
        take(tmp_path, "lane-gpu", "agent-b", "x", ttl=60, take_over_stale=True, now=1010.0)


def test_wrong_owner_cannot_release(tmp_path):
    take(tmp_path, "lane-gpu", "agent-a", "eval")
    with pytest.raises(LockError, match="not released"):
        release(tmp_path, "lane-gpu", "agent-b")
    assert read_lock(tmp_path, "lane-gpu") is not None


@pytest.mark.parametrize("bad", ["", "Lane", "../etc", "a/b", "x" * 80])
def test_invalid_lane_names(tmp_path, bad):
    with pytest.raises(LockError):
        take(tmp_path, bad, "agent-a", "eval")


def test_owner_and_purpose_required(tmp_path):
    with pytest.raises(LockError, match="required"):
        take(tmp_path, "lane-gpu", "agent-a", "  ")


def test_corrupt_lock_file_is_reported(tmp_path):
    (tmp_path / "lane-gpu.lock").write_text("{not json", encoding="utf-8")
    with pytest.raises(LockError, match="unreadable"):
        read_lock(tmp_path, "lane-gpu")


def test_cli_take_status_release(tmp_path):
    base = ["--lock-dir", str(tmp_path)]
    take_a = ["take", "--lane", "lane-ci", "--owner", "a", "--purpose", "tests"]
    code, out = call(lane_lock.run, base + take_a)
    assert code == 0 and "took lane-ci" in out
    code, out = call(lane_lock.run, base + ["take", "--lane", "lane-ci", "--owner", "b", "--purpose", "x"])
    assert code == 1 and "refused" in out
    code, out = call(lane_lock.run, base + ["status"])
    assert "lane-ci: held by a" in out
    code, out = call(lane_lock.run, base + ["release", "--lane", "lane-ci", "--owner", "a"])
    assert code == 0


def test_cli_run_holds_lock_only_during_command(tmp_path):
    marker = tmp_path / "seen.txt"
    script = (
        "import pathlib,sys;"
        f"p=pathlib.Path(r'{tmp_path}');"
        f"pathlib.Path(r'{marker}').write_text(str((p/'lane-ci.lock').exists()));"
        "sys.exit(7)"
    )
    argv = [
        "--lock-dir",
        str(tmp_path),
        "run",
        "--lane",
        "lane-ci",
        "--owner",
        "a",
        "--purpose",
        "t",
        "--",
        sys.executable,
        "-c",
        script,
    ]
    code, out = call(lane_lock.run, argv)
    assert code == 7, "run returns the command's exit code"
    assert marker.read_text() == "True", "lock was held while the command ran"
    assert not (tmp_path / "lane-ci.lock").exists(), "lock released afterwards"


def test_lock_dir_from_env(tmp_path, monkeypatch):
    monkeypatch.setenv(lane_lock.LOCK_DIR_ENV, str(tmp_path / "locks"))
    assert lane_lock.lock_dir() == tmp_path / "locks"
