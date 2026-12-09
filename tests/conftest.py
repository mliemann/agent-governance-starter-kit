from __future__ import annotations

import io
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def isolated_git(tmp_path_factory, monkeypatch):
    """Keep the developer's own git config, hooks and env out of every test."""
    home = tmp_path_factory.mktemp("home")
    gitconfig = home / "gitconfig"
    gitconfig.write_text(
        "[user]\n\tname = Test Agent\n\temail = agent@example.com\n"
        "[init]\n\tdefaultBranch = main\n[commit]\n\tgpgsign = false\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(gitconfig))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    # Test repos commit as agent@example.com; the history scan must accept it.
    monkeypatch.setenv("GOVKIT_ALLOWED_EMAILS", "agent@example.com")
    for name in (
        "GOVKIT_TERMS_FILE",
        "GOVKIT_IDENTITIES_FILE",
        "GOVKIT_REVIEWER_LANDING",
        "GOVKIT_PROTECTED_BRANCHES",
        "GOVKIT_LOCK_DIR",
        "GOVKIT_APPROVALS",
    ):
        monkeypatch.delenv(name, raising=False)


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


def make_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    return path


def commit_file(repo: Path, name: str, content: str, message: str = "add file") -> str:
    target = repo / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def call(func, argv):
    """Run a tool's run(argv, out) and return (exit code, output)."""
    buffer = io.StringIO()
    code = func(argv, out=buffer)
    return code, buffer.getvalue()


@pytest.fixture
def terms_file(tmp_path):
    path = tmp_path / "outside" / "terms.txt"
    path.parent.mkdir()
    # A made-up personal term. The scan must catch it and never print it.
    path.write_text("# comment\nzanzibar-widget\n\n", encoding="utf-8")
    return path
