"""Lane locks: one owner per machine lane at a time.

A *lane* is a shared resource an agent must not use concurrently with another
agent, for example ``lane-gpu`` (the one GPU box) or ``lane-ci`` (the heavy
test runner). A lock is a small JSON file holding the owner, the purpose, the
time it was taken and a TTL. A lock past its TTL is *stale*: it is reported
as such and can be taken over explicitly, never silently.

    python -m govkit.lane_lock take    --lane lane-gpu --owner agent-a --purpose "eval run"
    python -m govkit.lane_lock status  [--lane lane-gpu]
    python -m govkit.lane_lock release --lane lane-gpu --owner agent-a
    python -m govkit.lane_lock run     --lane lane-gpu --owner agent-a --purpose tests -- pytest

Lock files live in ``$GOVKIT_LOCK_DIR`` (default ``~/.govkit/locks``).

Exit codes: 0 ok, 1 refused (held by someone else, wrong owner), 2 usage
error. ``run`` returns the command's own exit code once it has the lock.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

LOCK_DIR_ENV = "GOVKIT_LOCK_DIR"
DEFAULT_TTL = 2 * 60 * 60  # two hours
_LANE_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


@dataclass
class Lock:
    lane: str
    owner: str
    purpose: str
    acquired_at: float
    ttl_seconds: int

    def is_stale(self, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        return now > self.acquired_at + self.ttl_seconds

    def describe(self, now: float | None = None) -> str:
        now = time.time() if now is None else now
        age = int(now - self.acquired_at)
        state = "STALE" if self.is_stale(now) else "held"
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.acquired_at))
        return (
            f"{self.lane}: {state} by {self.owner} since {stamp} "
            f"({age}s ago, ttl {self.ttl_seconds}s) - {self.purpose}"
        )


class LockError(Exception):
    """Raised when a lock cannot be taken or released."""


def lock_dir(override: str | Path | None = None) -> Path:
    raw = override or os.environ.get(LOCK_DIR_ENV) or Path.home() / ".govkit" / "locks"
    path = Path(raw).expanduser()
    path.mkdir(parents=True, exist_ok=True)
    return path


def _lock_path(directory: Path, lane: str) -> Path:
    if not _LANE_RE.match(lane):
        raise LockError(f"invalid lane name {lane!r}: use lowercase letters, digits, . _ -")
    return directory / f"{lane}.lock"


def read_lock(directory: Path, lane: str) -> Lock | None:
    path = _lock_path(directory, lane)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (json.JSONDecodeError, OSError) as exc:
        raise LockError(f"{lane}: lock file is unreadable ({exc.__class__.__name__})") from exc
    return Lock(**data)


def take(
    directory: Path,
    lane: str,
    owner: str,
    purpose: str,
    ttl: int = DEFAULT_TTL,
    take_over_stale: bool = False,
    now: float | None = None,
) -> Lock:
    """Take the lane lock atomically. Raises LockError if it is held."""
    if not owner.strip() or not purpose.strip():
        raise LockError("owner and purpose are required")
    if ttl <= 0:
        raise LockError("ttl must be positive")
    now = time.time() if now is None else now
    path = _lock_path(directory, lane)
    existing = read_lock(directory, lane)
    if existing is not None:
        if existing.owner == owner and not existing.is_stale(now):
            raise LockError(f"{lane}: already held by you ({owner}); release it first")
        if not existing.is_stale(now):
            raise LockError(f"refused, {existing.describe(now)}")
        if not take_over_stale:
            raise LockError(f"refused, {existing.describe(now)}; pass --take-over-stale")
        path.unlink(missing_ok=True)

    lock = Lock(lane=lane, owner=owner, purpose=purpose, acquired_at=now, ttl_seconds=ttl)
    try:
        # O_EXCL makes creation atomic: two agents cannot both win the race.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError as exc:
        raise LockError(f"{lane}: taken by someone else just now") from exc
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(asdict(lock), handle, indent=2)
    return lock


def release(directory: Path, lane: str, owner: str) -> None:
    existing = read_lock(directory, lane)
    if existing is None:
        raise LockError(f"{lane}: not locked")
    if existing.owner != owner:
        raise LockError(f"{lane}: held by {existing.owner}, not {owner}; not released")
    _lock_path(directory, lane).unlink()


def status(directory: Path, lane: str | None = None, now: float | None = None) -> list[str]:
    lanes = [lane] if lane else sorted(p.stem for p in directory.glob("*.lock"))
    lines = []
    for name in lanes:
        lock = read_lock(directory, name)
        lines.append(lock.describe(now) if lock else f"{name}: free")
    return lines or ["no lanes locked"]


def run(argv: list[str] | None = None, out=None) -> int:
    out = out or sys.stdout
    parser = argparse.ArgumentParser(prog="lane_lock", description="Take, release and inspect lane locks.")
    parser.add_argument("--lock-dir", help=f"lock directory (default ${LOCK_DIR_ENV} or ~/.govkit/locks)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_take = sub.add_parser("take")
    p_run = sub.add_parser("run")
    for p in (p_take, p_run):
        p.add_argument("--lane", required=True)
        p.add_argument("--owner", required=True)
        p.add_argument("--purpose", required=True)
        p.add_argument("--ttl", type=int, default=DEFAULT_TTL, help="seconds (default 7200)")
        p.add_argument("--take-over-stale", action="store_true")
    p_run.add_argument("command", nargs=argparse.REMAINDER, help="-- command to run under the lock")

    p_rel = sub.add_parser("release")
    p_rel.add_argument("--lane", required=True)
    p_rel.add_argument("--owner", required=True)

    p_stat = sub.add_parser("status")
    p_stat.add_argument("--lane")

    args = parser.parse_args(argv)
    try:
        directory = lock_dir(args.lock_dir)
        if args.cmd == "take":
            lock = take(directory, args.lane, args.owner, args.purpose, args.ttl, args.take_over_stale)
            print(f"took {lock.describe()}", file=out)
            return 0
        if args.cmd == "release":
            release(directory, args.lane, args.owner)
            print(f"released {args.lane}", file=out)
            return 0
        if args.cmd == "status":
            for line in status(directory, args.lane):
                print(line, file=out)
            return 0
        # run
        command = args.command[1:] if args.command[:1] == ["--"] else args.command
        if not command:
            print("lane_lock run: give a command after --", file=out)
            return 2
        take(directory, args.lane, args.owner, args.purpose, args.ttl, args.take_over_stale)
        print(f"lane {args.lane} taken by {args.owner}; running", file=out)
        try:
            return subprocess.run(command).returncode
        finally:
            release(directory, args.lane, args.owner)
            print(f"lane {args.lane} released", file=out)
    except LockError as exc:
        print(f"lane_lock: {exc}", file=out)
        return 1


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
