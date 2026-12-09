from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import REPO_ROOT, call, commit_file, git

sys.path.insert(0, str(REPO_ROOT / "tools"))
import publish_release  # noqa: E402


@pytest.fixture
def setup(tmp_path, terms_file, monkeypatch):
    """A bare working 'forge', an empty bare release copy, and a clone of the forge."""
    monkeypatch.setenv("GOVKIT_TERMS_FILE", str(terms_file))
    forge = tmp_path / "forge.git"
    target = tmp_path / "release.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(forge))
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(target))
    work = tmp_path / "work"
    git(tmp_path, "clone", "-q", str(forge), str(work))
    commit_file(work, "README.md", "# example\n", "first")
    git(work, "push", "-q", "origin", "main")
    return {"work": work, "target": target, "forge": forge}


def publish(s, *extra):
    return call(publish_release.run, [str(s["target"]), "--root", str(s["work"]), *extra])


def target_main(s) -> str:
    out = subprocess.run(
        ["git", "rev-parse", "refs/heads/main"], cwd=s["target"], capture_output=True, text=True
    )
    return out.stdout.strip()


def test_dry_run_is_default_and_pushes_nothing(setup):
    code, out = publish(setup)
    assert code == 0, out
    assert "dry run, would push" in out and "(empty) ->" in out
    assert target_main(setup) == "refs/heads/main" or target_main(setup) == ""


def test_push_then_up_to_date(setup):
    code, out = publish(setup, "--push")
    assert code == 0, out and "pushed to" in out
    assert target_main(setup) == git(setup["work"], "rev-parse", "main")
    code, out = publish(setup, "--push")
    assert code == 0 and "up to date" in out


def test_fast_forward_update(setup):
    publish(setup, "--push")
    new = commit_file(setup["work"], "a.txt", "more\n", "second")
    git(setup["work"], "push", "-q", "origin", "main")
    code, out = publish(setup, "--push")
    assert code == 0, out
    assert target_main(setup) == new


def test_refuses_diverged_target(setup, tmp_path):
    publish(setup, "--push")
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(setup["target"]), str(other))
    commit_file(other, "x.txt", "direct commit\n", "direct to release copy")
    git(other, "push", "-q", "origin", "main")
    commit_file(setup["work"], "a.txt", "more\n", "second")
    git(setup["work"], "push", "-q", "origin", "main")
    code, out = publish(setup, "--push")
    assert code == 1 and "diverged" in out


def test_refuses_dirty_tree(setup):
    (setup["work"] / "README.md").write_text("changed\n", encoding="utf-8")
    code, out = publish(setup)
    assert code == 1 and "not clean" in out


def test_refuses_local_ahead_of_origin(setup):
    commit_file(setup["work"], "a.txt", "unpushed\n", "local only")
    code, out = publish(setup)
    assert code == 1 and "is not origin/main" in out


def test_refuses_privacy_findings(setup):
    commit_file(setup["work"], "n.txt", "met zanzibar-widget\n", "notes")
    git(setup["work"], "push", "-q", "origin", "main")
    code, out = publish(setup, "--push")
    assert code == 1 and "[personal-term]" in out and "privacy scan failed" in out
    assert "zanzibar" not in out
    assert target_main(setup) in ("", "refs/heads/main")


def test_refuses_unlisted_commit_identity(setup):
    env = dict(os.environ, GIT_AUTHOR_EMAIL="someone" + "@" + "mail-host.io")
    (setup["work"] / "b.txt").write_text("b\n", encoding="utf-8")
    git(setup["work"], "add", "b.txt")
    subprocess.run(["git", "commit", "-q", "-m", "b"], cwd=setup["work"], check=True, env=env)
    git(setup["work"], "push", "-q", "origin", "main")
    code, out = publish(setup)
    assert code == 1 and ":author-email  [identity]" in out and "mail-host" not in out


def test_refuses_without_terms(setup, monkeypatch):
    monkeypatch.delenv("GOVKIT_TERMS_FILE")
    code, out = publish(setup)
    assert code == 1 and "no terms file" in out


def test_tag_must_point_at_main(setup):
    git(setup["work"], "tag", "v0.1.0", "main")
    commit_file(setup["work"], "a.txt", "more\n", "second")
    git(setup["work"], "push", "-q", "origin", "main")
    code, out = publish(setup, "--push", "--tag", "v0.1.0")
    assert code == 1 and "tag v0.1.0 points at" in out
    git(setup["work"], "tag", "-f", "v0.2.0", "main")
    code, out = publish(setup, "--push", "--tag", "v0.2.0")
    assert code == 0, out
    tags = subprocess.run(["git", "tag"], cwd=setup["target"], capture_output=True, text=True).stdout
    assert "v0.2.0" in tags


def test_default_target_is_the_release_copy():
    assert publish_release.DEFAULT_TARGET.endswith("/agent-governance-starter-kit.git")
    assert Path(publish_release.__file__).parent.name == "tools"
