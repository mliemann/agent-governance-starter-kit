#!/usr/bin/env python3
"""Publish the working repo's main to the public release copy. Standard library only.

All work happens in the private working repo. The public copy only ever receives
fast-forwards of the working repo's main, after these checks pass:

  1. ``origin/main`` is fetched, the local ``main`` equals it exactly, and the working
     tree is clean.
  2. The full-history privacy scan passes with the personal terms list (kept outside
     the repo): file contents, commit messages, and every commit's author and committer
     email against the exact identity allowlist (``govkit.privacy_scan --history``).
  3. The target's ``main`` (if it exists) is an ancestor of the local ``main``, so the
     push is a fast-forward. A diverged copy is refused, never overwritten.
  4. A tag passed with ``--tag`` must point at ``main``.

Dry run is the default: it prints what would be pushed. ``--push`` does the push. It
never force-pushes. Exit codes: 0 ok (pushed, up to date, or dry run), 1 refused or a
git step failed (reason printed), 2 usage error.

    python tools/publish_release.py                      # dry run against the default target
    python tools/publish_release.py --push               # push main
    python tools/publish_release.py --push --tag v0.1.0  # push main and an existing tag
"""

from __future__ import annotations

import argparse
import io
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from govkit import privacy_scan  # noqa: E402

DEFAULT_TARGET = "https://github.com/mliemann/agent-governance-starter-kit.git"


class Refused(Exception):
    pass


def git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        last = (result.stderr.strip().splitlines() or ["no output"])[-1]
        raise Refused(f"git {' '.join(args[:2])} failed: {last}")
    return result.stdout.strip()


def check_clean_and_current(root: Path, branch: str) -> str:
    git(root, "fetch", "--quiet", "origin", branch)
    local = git(root, "rev-parse", f"refs/heads/{branch}")
    remote = git(root, "rev-parse", f"refs/remotes/origin/{branch}")
    if local != remote:
        raise Refused(f"local {branch} ({local[:8]}) is not origin/{branch} ({remote[:8]})")
    if git(root, "status", "--porcelain"):
        raise Refused("working tree is not clean")
    return local


def check_privacy(root: Path, terms: str | None, out) -> None:
    argv = ["--history", "--require-terms", "--repo", str(root)]
    if terms:
        argv += ["--terms-file", terms]
    buffer = io.StringIO()
    code = privacy_scan.run(argv, out=buffer)
    print(buffer.getvalue(), end="", file=out)
    if code != 0:
        raise Refused("privacy scan failed (see findings above)")


def check_fast_forward(root: Path, target: str, branch: str, local_sha: str) -> str | None:
    """Return the target's current sha (None for an empty target). Refuse if not a fast-forward."""
    heads = git(root, "ls-remote", target, f"refs/heads/{branch}")
    if not heads:
        return None
    target_sha = heads.split()[0]
    if target_sha == local_sha:
        return target_sha
    git(root, "fetch", "--quiet", target, f"+refs/heads/{branch}:refs/release-check/{branch}")
    ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor", target_sha, local_sha], cwd=root, capture_output=True
    ).returncode
    if ancestor != 0:
        raise Refused(
            f"target {branch} ({target_sha[:8]}) is not an ancestor of {branch} ({local_sha[:8]}): "
            "the release copy has diverged; resolve it by hand"
        )
    return target_sha


def publish(
    root: Path,
    target: str,
    branch: str,
    terms: str | None,
    push: bool,
    tag: str | None,
    out=None,
) -> str:
    out = out or sys.stdout
    local_sha = check_clean_and_current(root, branch)
    check_privacy(root, terms, out)
    commits = int(git(root, "rev-list", "--count", branch))
    if tag:
        tagged = git(root, "rev-parse", f"refs/tags/{tag}^{{commit}}")
        if tagged != local_sha:
            raise Refused(f"tag {tag} points at {tagged[:8]}, not {branch} ({local_sha[:8]})")
    target_sha = check_fast_forward(root, target, branch, local_sha)
    before = target_sha[:8] if target_sha else "(empty)"
    plan = f"{branch}: {before} -> {local_sha[:8]} ({commits} commits checked)"
    if target_sha == local_sha and not tag:
        return f"up to date: {plan}"
    refspecs = [f"refs/heads/{branch}:refs/heads/{branch}"]
    if tag:
        refspecs.append(f"refs/tags/{tag}:refs/tags/{tag}")
    suffix = f" + tag {tag}" if tag else ""
    if not push:
        return f"dry run, would push to {target}: {plan}{suffix}"
    git(root, "push", target, *refspecs)  # never --force
    return f"pushed to {target}: {plan}{suffix}"


def run(argv: list[str] | None = None, out=None) -> int:
    out = out or sys.stdout
    parser = argparse.ArgumentParser(
        prog="publish_release",
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "target", nargs="?", default=DEFAULT_TARGET, help=f"release remote (default {DEFAULT_TARGET})"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="check and show the plan (default)")
    mode.add_argument("--push", action="store_true", help="really push (never forced)")
    parser.add_argument("--tag", help="also push this existing tag (must point at main)")
    parser.add_argument("--branch", default="main")
    parser.add_argument(
        "--terms-file", help=f"personal terms list outside the repo (default ${privacy_scan.TERMS_ENV})"
    )
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    try:
        root = Path(git(Path(args.root), "rev-parse", "--show-toplevel"))
        print(publish(root, args.target, args.branch, args.terms_file, args.push, args.tag, out), file=out)
    except Refused as exc:
        print(f"publish refused: {exc}", file=out)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(run())
