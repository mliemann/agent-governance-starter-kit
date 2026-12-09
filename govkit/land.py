"""Reviewer-only landing: fast-forward a PR branch onto the base branch.

Only the reviewer role runs this. Agents open PRs; they never push to the base
branch themselves (the pre-push hook blocks it). The script refuses to land
unless every one of these holds:

* an approval record names this exact repo and PR number (and, if the record
  pins ``head_sha``, the PR head is still that commit);
* the PR head branch is not itself a protected branch;
* the base branch can be fast-forwarded to the PR head (no merge commits, no
  rewritten history). A PR that is behind gets rebased by its author first.

Approval records are a JSON list kept outside the repo, written by the human
who approved the landing::

    [{"repo": "example-org/example-repo", "pr": 12,
      "approved_by": "owner", "approved_at": "2026-01-15T10:00:00Z",
      "head_sha": "optional full sha"}]

Usage::

    python -m govkit.land --repo example-org/example-repo --pr 12 \\
        --head feature/thing --approvals ~/.govkit/approvals.json [--dry-run]

Exit codes: 0 landed (or dry-run ok), 1 refused, 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from govkit.pre_push import REVIEWER_ENV, protected_branches

APPROVALS_ENV = "GOVKIT_APPROVALS"


class Refused(Exception):
    pass


def git(repo: Path, *args: str, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, env=env)
    if result.returncode != 0:
        last = (result.stderr.strip().splitlines() or ["no output"])[-1]
        raise Refused(f"git {' '.join(args[:2])} failed: {last}")
    return result.stdout.strip()


def find_approval(path: Path, repo_name: str, pr: int) -> dict:
    try:
        records = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise Refused("no approvals file; a human must record the approval first") from exc
    except json.JSONDecodeError as exc:
        raise Refused(f"approvals file is not valid JSON (line {exc.lineno})") from exc
    if not isinstance(records, list):
        raise Refused("approvals file must hold a JSON list")
    for record in records:
        if (
            isinstance(record, dict)
            and record.get("repo") == repo_name
            and record.get("pr") == pr
            and record.get("approved_by")
        ):
            return record
    raise Refused(f"no approval recorded for {repo_name} PR #{pr}")


def pr_head_from_gh(repo_name: str, pr: int) -> str:
    result = subprocess.run(
        ["gh", "pr", "view", str(pr), "--repo", repo_name, "--json", "headRefName", "-q", ".headRefName"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0 or not result.stdout.strip():
        raise Refused("could not read the PR head branch; pass --head")
    return result.stdout.strip()


def land(
    workdir: Path,
    repo_name: str,
    pr: int,
    head: str,
    base: str,
    approvals: Path,
    remote: str = "origin",
    dry_run: bool = False,
    out=None,
) -> str:
    """Land the PR. Returns the landed sha. Raises Refused."""
    out = out or sys.stdout
    record = find_approval(approvals, repo_name, pr)
    if head in protected_branches():
        raise Refused(f"PR head {head!r} is a protected branch; refusing")
    if base not in protected_branches():
        print(f"note: base {base!r} is not in the protected list", file=out)

    git(workdir, "fetch", "--quiet", remote, base, head)
    base_sha = git(workdir, "rev-parse", f"refs/remotes/{remote}/{base}")
    head_sha = git(workdir, "rev-parse", f"refs/remotes/{remote}/{head}")

    pinned = record.get("head_sha")
    if pinned and pinned != head_sha:
        raise Refused(f"approval was for {pinned[:9]} but the PR head is now {head_sha[:9]}; re-approve")
    if base_sha == head_sha:
        raise Refused("nothing to land: the PR head is already the base tip")
    ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor", base_sha, head_sha], cwd=workdir, capture_output=True
    )
    if ancestor.returncode != 0:
        raise Refused(f"{base} cannot fast-forward to {head}; rebase the PR branch on {base} first")

    count = git(workdir, "rev-list", "--count", f"{base_sha}..{head_sha}")
    print(
        f"landing {repo_name} PR #{pr}: {base} {base_sha[:9]} -> {head_sha[:9]} "
        f"({count} commit(s), fast-forward), approved by {record['approved_by']}",
        file=out,
    )
    if dry_run:
        print("dry run: nothing pushed", file=out)
        return head_sha

    env = dict(os.environ, **{REVIEWER_ENV: "1"})
    # No --force anywhere: git itself rejects a non-fast-forward update.
    git(workdir, "push", remote, f"{head_sha}:refs/heads/{base}", env=env)
    print(f"landed: {base} is now {head_sha[:9]}", file=out)
    return head_sha


def run(argv: list[str] | None = None, out=None) -> int:
    out = out or sys.stdout
    parser = argparse.ArgumentParser(prog="land", description="Reviewer-only fast-forward landing.")
    parser.add_argument("--repo", required=True, help="owner/name as on the forge")
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--head", help="PR head branch (default: ask gh)")
    parser.add_argument("--base", default="main")
    parser.add_argument("--approvals", help=f"approvals JSON (default ${APPROVALS_ENV})")
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--workdir", default=".")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    approvals = args.approvals or os.environ.get(APPROVALS_ENV)
    if not approvals:
        print(f"land: pass --approvals or set ${APPROVALS_ENV}", file=out)
        return 2
    try:
        head = args.head or pr_head_from_gh(args.repo, args.pr)
        land(
            Path(args.workdir),
            args.repo,
            args.pr,
            head,
            args.base,
            Path(approvals).expanduser(),
            args.remote,
            args.dry_run,
            out,
        )
    except Refused as exc:
        print(f"land: REFUSED {exc}", file=out)
        return 1
    return 0


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
