from __future__ import annotations

import json
import os
import subprocess

import pytest

from govkit import land
from tests.conftest import call, commit_file, git, make_repo

REPO = "example-org/example-repo"


@pytest.fixture
def setup(tmp_path):
    """A bare 'forge' remote, the author's clone and the reviewer's clone."""
    forge = tmp_path / "forge.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(forge))
    author = make_repo(tmp_path / "author")
    git(author, "remote", "add", "origin", str(forge))
    commit_file(author, "README.md", "base\n")
    git(author, "push", "-q", "origin", "main")
    git(author, "switch", "-q", "-c", "feat/thing")
    head = commit_file(author, "feature.txt", "new\n", "add feature")
    git(author, "push", "-q", "origin", "feat/thing")
    reviewer = tmp_path / "reviewer"
    git(tmp_path, "clone", "-q", str(forge), str(reviewer))
    approvals = tmp_path / "approvals.json"
    return {"forge": forge, "author": author, "reviewer": reviewer, "head": head, "approvals": approvals}


def approve(path, **record):
    entry = {"repo": REPO, "pr": 7, "approved_by": "repo-owner", "approved_at": "2026-01-15T10:00:00Z"}
    entry.update(record)
    path.write_text(json.dumps([entry]), encoding="utf-8")


def land_args(s, *extra):
    return [
        "--repo",
        REPO,
        "--pr",
        "7",
        "--head",
        "feat/thing",
        "--approvals",
        str(s["approvals"]),
        "--workdir",
        str(s["reviewer"]),
        *extra,
    ]


def test_lands_fast_forward_with_approval(setup):
    approve(setup["approvals"], head_sha=setup["head"])
    code, out = call(land.run, land_args(setup))
    assert code == 0, out
    assert git(setup["forge"], "rev-parse", "main") == setup["head"]
    assert "fast-forward" in out and "approved by repo-owner" in out


def test_dry_run_pushes_nothing(setup):
    approve(setup["approvals"])
    before = git(setup["forge"], "rev-parse", "main")
    code, out = call(land.run, land_args(setup, "--dry-run"))
    assert code == 0 and "dry run" in out
    assert git(setup["forge"], "rev-parse", "main") == before


def test_refuses_without_approvals_file(setup):
    code, out = call(land.run, land_args(setup))
    assert code == 1 and "no approvals file" in out


def test_refuses_approval_for_other_pr(setup):
    approve(setup["approvals"], pr=8)
    code, out = call(land.run, land_args(setup))
    assert code == 1 and "no approval recorded" in out


def test_refuses_approval_for_other_repo(setup):
    approve(setup["approvals"], repo="example-org/other")
    assert call(land.run, land_args(setup))[0] == 1


def test_refuses_when_head_moved_after_approval(setup):
    approve(setup["approvals"], head_sha=setup["head"])
    commit_file(setup["author"], "late.txt", "sneaky\n", "late change")
    git(setup["author"], "push", "-q", "origin", "feat/thing")
    code, out = call(land.run, land_args(setup))
    assert code == 1 and "re-approve" in out


def test_refuses_non_fast_forward(setup):
    approve(setup["approvals"])
    # Someone else advanced main, so the PR branch is now behind.
    other = setup["reviewer"]
    commit_file(other, "other.txt", "x\n", "other change")
    env_push = dict(os.environ, GOVKIT_REVIEWER_LANDING="1")
    subprocess.run(["git", "push", "-q", "origin", "main"], cwd=other, check=True, env=env_push)
    before = git(setup["forge"], "rev-parse", "main")
    code, out = call(land.run, land_args(setup))
    assert code == 1 and "cannot fast-forward" in out
    assert git(setup["forge"], "rev-parse", "main") == before


def test_refuses_protected_head_branch(setup):
    approve(setup["approvals"])
    argv = land_args(setup)
    argv[argv.index("feat/thing")] = "main"
    code, out = call(land.run, argv)
    assert code == 1 and "protected branch" in out


def test_needs_approvals_path(setup):
    argv = ["--repo", REPO, "--pr", "7", "--head", "feat/thing", "--workdir", str(setup["reviewer"])]
    assert call(land.run, argv)[0] == 2


def test_malformed_approvals(setup):
    setup["approvals"].write_text("{", encoding="utf-8")
    code, out = call(land.run, land_args(setup))
    assert code == 1 and "not valid JSON" in out
