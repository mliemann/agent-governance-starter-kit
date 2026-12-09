from __future__ import annotations

import shutil

from govkit import install_hooks
from tests.conftest import REPO_ROOT, call, git, make_repo


def test_install_sets_hooks_path(tmp_path):
    repo = make_repo(tmp_path / "repo")
    shutil.copytree(REPO_ROOT / "hooks", repo / "hooks")
    code, out = call(install_hooks.run, ["--repo", str(repo)])
    assert code == 0, out
    assert git(repo, "config", "core.hooksPath") == "hooks"
    code, _ = call(install_hooks.run, ["--repo", str(repo), "--uninstall"])
    assert code == 0


def test_install_refuses_without_hooks(tmp_path):
    repo = make_repo(tmp_path / "repo")
    code, out = call(install_hooks.run, ["--repo", str(repo)])
    assert code == 2 and "missing hooks/" in out


def test_install_outside_git(tmp_path):
    assert call(install_hooks.run, ["--repo", str(tmp_path)])[0] == 2


def test_hook_shims_call_python_modules():
    push = (REPO_ROOT / "hooks" / "pre-push").read_text(encoding="utf-8")
    commit = (REPO_ROOT / "hooks" / "pre-commit").read_text(encoding="utf-8")
    assert push.startswith("#!/bin/sh") and "govkit.pre_push" in push
    assert commit.startswith("#!/bin/sh") and "--staged --require-terms" in commit
