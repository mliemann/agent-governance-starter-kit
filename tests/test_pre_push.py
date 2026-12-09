from __future__ import annotations

import io

import pytest

from govkit import pre_push
from tests.conftest import commit_file, git, make_repo

ZERO = "0" * 40


@pytest.fixture
def repo(tmp_path, terms_file, monkeypatch):
    monkeypatch.setenv("GOVKIT_TERMS_FILE", str(terms_file))
    path = make_repo(tmp_path / "repo")
    commit_file(path, "README.md", "hello\n")
    return path


def push(repo, lines):
    out = io.StringIO()
    code = pre_push.run("\n".join(lines) + "\n", repo=repo, out=out)
    return code, out.getvalue()


def test_feature_branch_push_passes(repo):
    sha = git(repo, "rev-parse", "HEAD")
    code, out = push(repo, [f"refs/heads/feat {sha} refs/heads/feat {ZERO}"])
    assert code == 0, out
    assert "all checks passed" in out


def test_direct_push_to_main_is_blocked(repo):
    sha = git(repo, "rev-parse", "HEAD")
    code, out = push(repo, [f"refs/heads/main {sha} refs/heads/main {ZERO}"])
    assert code == 1 and "direct pushes to a protected branch are blocked" in out


def test_reviewer_landing_may_push_main(repo, monkeypatch):
    monkeypatch.setenv(pre_push.REVIEWER_ENV, "1")
    sha = git(repo, "rev-parse", "HEAD")
    assert push(repo, [f"refs/heads/main {sha} refs/heads/main {ZERO}"])[0] == 0


def test_custom_protected_branches(repo, monkeypatch):
    monkeypatch.setenv(pre_push.PROTECTED_ENV, "release")
    sha = git(repo, "rev-parse", "HEAD")
    assert push(repo, [f"refs/heads/main {sha} refs/heads/main {ZERO}"])[0] == 0
    assert push(repo, [f"refs/heads/r {sha} refs/heads/release {ZERO}"])[0] == 1


def test_deleting_main_is_blocked_even_for_reviewer(repo, monkeypatch):
    monkeypatch.setenv(pre_push.REVIEWER_ENV, "1")
    sha = git(repo, "rev-parse", "HEAD")
    code, out = push(repo, [f"(delete) {ZERO} refs/heads/main {sha}"])
    assert code == 1 and "deleting a protected branch" in out


def test_force_push_is_blocked(repo):
    first = git(repo, "rev-parse", "HEAD")
    commit_file(repo, "a.txt", "one\n")
    remote_tip = git(repo, "rev-parse", "HEAD")
    git(repo, "reset", "-q", "--hard", first)
    rewritten = commit_file(repo, "b.txt", "two\n")
    code, out = push(repo, [f"refs/heads/feat {rewritten} refs/heads/feat {remote_tip}"])
    assert code == 1 and "rewrites history" in out


def test_fast_forward_update_passes(repo):
    old = git(repo, "rev-parse", "HEAD")
    new = commit_file(repo, "a.txt", "one\n")
    assert push(repo, [f"refs/heads/feat {new} refs/heads/feat {old}"])[0] == 0


def test_unknown_remote_commit_is_blocked(repo):
    sha = git(repo, "rev-parse", "HEAD")
    code, out = push(repo, [f"refs/heads/feat {sha} refs/heads/feat {'ab' * 20}"])
    assert code == 1 and "fetch and rebase" in out


def test_privacy_finding_blocks_push(repo):
    sha = commit_file(repo, "notes.md", "met zanzibar-widget today\n")
    code, out = push(repo, [f"refs/heads/feat {sha} refs/heads/feat {ZERO}"])
    assert code == 1
    assert "[personal-term]" in out and "zanzibar" not in out


def test_missing_terms_file_blocks_push(repo, monkeypatch):
    monkeypatch.delenv("GOVKIT_TERMS_FILE")
    sha = git(repo, "rev-parse", "HEAD")
    code, out = push(repo, [f"refs/heads/feat {sha} refs/heads/feat {ZERO}"])
    assert code == 1 and "no terms file" in out
