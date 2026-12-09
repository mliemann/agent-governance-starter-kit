"""Pre-push gate, called by ``hooks/pre-push``.

Git feeds the hook one line per ref being pushed::

    <local ref> <local sha> <remote ref> <remote sha>

The gate blocks the push when any of these hold:

1. it updates or deletes a protected branch (``main``/``master`` by default,
   override with ``$GOVKIT_PROTECTED_BRANCHES="main,release"``), unless the
   push comes from the reviewer landing script (``$GOVKIT_REVIEWER_LANDING=1``);
2. it rewrites history (the remote tip is not an ancestor of the new tip),
   which is what a force-push does;
3. the privacy scan finds anything in tracked files or history. A personal
   terms file is required (``$GOVKIT_TERMS_FILE``).

Exit code 0 lets the push through; anything else blocks it.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
from pathlib import Path

from govkit import privacy_scan

ZERO = "0" * 40
REVIEWER_ENV = "GOVKIT_REVIEWER_LANDING"
PROTECTED_ENV = "GOVKIT_PROTECTED_BRANCHES"


def protected_branches() -> set[str]:
    raw = os.environ.get(PROTECTED_ENV, "main,master")
    return {b.strip() for b in raw.split(",") if b.strip()}


def _is_ancestor(repo: Path, old: str, new: str) -> bool:
    result = subprocess.run(["git", "merge-base", "--is-ancestor", old, new], cwd=repo, capture_output=True)
    return result.returncode == 0


def check_refs(repo: Path, lines: list[str], reviewer: bool) -> list[str]:
    """Return the reasons to block, empty if the refs are fine."""
    problems = []
    protected = protected_branches()
    for line in lines:
        parts = line.split()
        if len(parts) != 4:
            continue
        _local_ref, local_sha, remote_ref, remote_sha = parts
        branch = remote_ref.removeprefix("refs/heads/")
        if local_sha.strip("0") == "":
            if branch in protected:
                problems.append(f"{branch}: deleting a protected branch is not allowed")
            continue
        if branch in protected and not reviewer:
            problems.append(
                f"{branch}: direct pushes to a protected branch are blocked; "
                "open a PR and let the reviewer land it"
            )
        if remote_sha.strip("0") != "":
            known = (
                subprocess.run(
                    ["git", "cat-file", "-e", f"{remote_sha}^{{commit}}"], cwd=repo, capture_output=True
                ).returncode
                == 0
            )
            if not known:
                problems.append(f"{branch}: remote has commits you do not have; fetch and rebase first")
            elif not _is_ancestor(repo, remote_sha, local_sha):
                problems.append(f"{branch}: this push rewrites history (force-push); not allowed")
    return problems


def run(stdin_text: str, repo: Path | None = None, out=None) -> int:
    out = out or sys.stdout
    repo = repo or Path.cwd()
    lines = [ln for ln in stdin_text.splitlines() if ln.strip()]
    reviewer = os.environ.get(REVIEWER_ENV) == "1"

    problems = check_refs(repo, lines, reviewer)
    for problem in problems:
        print(f"pre-push: BLOCKED {problem}", file=out)

    scan_failed = False
    for mode in ([], ["--history"]):
        buffer = io.StringIO()
        code = privacy_scan.run([*mode, "--repo", str(repo), "--require-terms"], out=buffer)
        print(buffer.getvalue(), end="", file=out)
        scan_failed = scan_failed or code != 0

    if problems or scan_failed:
        print("pre-push: push blocked. Fix the above and push again.", file=out)
        return 1
    print("pre-push: all checks passed.", file=out)
    return 0


def main() -> None:
    sys.exit(run(sys.stdin.read()))


if __name__ == "__main__":
    main()
