"""Every planted value is built at run time so this file itself stays clean."""

from __future__ import annotations

import pytest

from govkit import privacy_scan
from govkit.privacy_scan import Scanner
from tests.conftest import REPO_ROOT, call, commit_file, git, make_repo

PLANTED = {
    "email": "jane.doe" + "@" + "corp-mail.io",
    "ip-address": ".".join(["10", "20", "30", "40"]),
    "home-path": "C:" + "\\Users\\" + "jdoe" + "\\notes.txt",
    "private-hostname": "build-box" + ".lan",
    "api-key": "gh" + "p_" + "a1B2" * 9,
    "private-key": "-----BEGIN " + "RSA PRIVATE KEY-----",
    "phone": "+1 " + "555 010 0199",
}

ALSO_CAUGHT = [
    ("home-path", "/home/" + "jdoe" + "/projects"),
    ("home-path", "/Users/" + "jdoe" + "/Desktop"),
    ("api-key", "AKIA" + "Q" * 16),
    ("api-key", "sk-" + "x9" * 12),
]

ALLOWED = [
    "user@example.com",
    "author 1+bot@users.noreply.github.com",
    "server at 192.0.2.10 and 198.51.100.7",
    "localhost 127.0.0.1",
    "C:\\Users\\<you>\\project",
    "/home/$USER/project",
    "/Users/USERNAME/project",
    "host-a and lane-gpu are placeholders",
    "version 3.12 released",
    "base = Path.home() / '.cache'",
    "see printer.local.example.com",
]


@pytest.mark.parametrize("kind,value", list(PLANTED.items()) + ALSO_CAUGHT)
def test_each_pattern_class_is_caught(kind, value):
    assert kind in Scanner().scan_line(f"value: {value} end")


@pytest.mark.parametrize("line", ALLOWED)
def test_public_test_values_pass(line):
    assert Scanner().scan_line(line) == []


def test_personal_terms_caught_case_insensitively():
    scanner = Scanner(terms=["zanzibar-widget"])
    assert scanner.scan_line("the ZANZIBAR-Widget team") == ["personal-term"]
    assert scanner.scan_line("nothing here") == []


def test_terms_match_whole_words_only():
    scanner = Scanner(terms=["rob"])
    assert scanner.scan_line("a robot has a problem") == []
    assert scanner.scan_line("ask Rob, or rob_bot") == ["personal-term"]
    assert scanner.scan_line("path/rob/file") == ["personal-term"]


def test_allowlist_removes_only_the_allowed_literal():
    scanner = Scanner(terms=["acme"], allow=["https://acme.example.com"])
    assert scanner.scan_line("see https://acme.example.com") == []
    assert scanner.scan_line("acme corp") == ["personal-term"]


def test_tracked_scan_finds_and_masks_every_class(tmp_path):
    repo = make_repo(tmp_path / "repo")
    body = "\n".join(f"line {i}: {v}" for i, v in enumerate(PLANTED.values()))
    commit_file(repo, "notes.md", body)
    code, out = call(privacy_scan.run, ["--repo", str(repo)])
    assert code == 1
    for kind in PLANTED:
        assert f"[{kind}]" in out
    for value in PLANTED.values():
        assert value not in out, "scan output must never contain the matched value"
    assert "notes.md:1" in out


def test_terms_are_never_printed_and_file_path_hidden(tmp_path, terms_file):
    repo = make_repo(tmp_path / "repo")
    commit_file(repo, "a.txt", "meeting with zanzibar-widget\n")
    code, out = call(privacy_scan.run, ["--repo", str(repo), "--terms-file", str(terms_file)])
    assert code == 1
    assert "a.txt:1  [personal-term]" in out
    assert "zanzibar" not in out
    assert str(terms_file) not in out


def test_terms_file_from_env(tmp_path, terms_file, monkeypatch):
    repo = make_repo(tmp_path / "repo")
    commit_file(repo, "a.txt", "zanzibar-widget\n")
    monkeypatch.setenv(privacy_scan.TERMS_ENV, str(terms_file))
    code, out = call(privacy_scan.run, ["--repo", str(repo), "--require-terms"])
    assert code == 1 and "with personal terms" in out


def test_require_terms_fails_without_terms(tmp_path):
    repo = make_repo(tmp_path / "repo")
    code, out = call(privacy_scan.run, ["--repo", str(repo), "--require-terms"])
    assert code == 2 and "no terms file" in out


def test_missing_terms_file_is_an_error(tmp_path):
    repo = make_repo(tmp_path / "repo")
    code, _ = call(privacy_scan.run, ["--repo", str(repo), "--terms-file", str(tmp_path / "nope")])
    assert code == 2


def test_terms_file_inside_repo_is_refused(tmp_path):
    repo = make_repo(tmp_path / "repo")
    inside = repo / "terms.txt"
    inside.write_text("x\n", encoding="utf-8")
    code, out = call(privacy_scan.run, ["--repo", str(repo), "--terms-file", str(inside)])
    assert code == 2 and "outside the repository" in out


def test_staged_scan_sees_only_staged_content(tmp_path):
    repo = make_repo(tmp_path / "repo")
    commit_file(repo, "clean.txt", "hello\n")
    (repo / "secret.txt").write_text("token " + PLANTED["api-key"] + "\n", encoding="utf-8")
    code, _ = call(privacy_scan.run, ["--repo", str(repo), "--staged"])
    assert code == 0, "unstaged files are not part of the commit"
    git(repo, "add", "secret.txt")
    code, out = call(privacy_scan.run, ["--repo", str(repo), "--staged"])
    assert code == 1 and "secret.txt:1  [api-key]" in out


def test_history_scan_finds_value_deleted_later(tmp_path):
    repo = make_repo(tmp_path / "repo")
    commit_file(repo, "cfg.txt", "a\nhost " + PLANTED["ip-address"] + "\n")
    commit_file(repo, "cfg.txt", "a\nhost 192.0.2.1\n", "replace address")
    code, _ = call(privacy_scan.run, ["--repo", str(repo)])
    assert code == 0, "working tree is clean now"
    code, out = call(privacy_scan.run, ["--repo", str(repo), "--history"])
    assert code == 1
    assert ":cfg.txt:2  [ip-address]" in out


def test_history_scan_checks_commit_messages(tmp_path):
    repo = make_repo(tmp_path / "repo")
    commit_file(repo, "a.txt", "ok\n", "ping " + PLANTED["email"])
    code, out = call(privacy_scan.run, ["--repo", str(repo), "--history"])
    assert code == 1 and ":message:1  [email]" in out


def test_binary_files_are_skipped(tmp_path):
    repo = make_repo(tmp_path / "repo")
    (repo / "blob.bin").write_bytes(b"\x00\x01" + PLANTED["email"].encode())
    git(repo, "add", "blob.bin")
    git(repo, "commit", "-q", "-m", "bin")
    code, _ = call(privacy_scan.run, ["--repo", str(repo)])
    assert code == 0


def test_this_repository_scans_clean():
    assert call(privacy_scan.run, ["--repo", str(REPO_ROOT)])[0] == 0


# ------------------------------------------------------- commit identities
# Addresses are built at run time; "Zanzibar Widget" stands in for a real
# display name that is also on the personal terms list.

NOREPLY_DOMAIN = "users." + "noreply.github.com"
OWN_NOREPLY = "424242+" + "zwidget" + "@" + NOREPLY_DOMAIN
NEAR_MISS = "424243+" + "zwidget" + "@" + NOREPLY_DOMAIN
WEB_FLOW = "noreply" + "@" + "github.com"
DISPLAY_NAME = "Zanzibar Widget"


def commit_as(repo, name, email, committer=None, committer_email=None, message="change"):
    import os
    import subprocess

    env = dict(
        os.environ,
        GIT_AUTHOR_NAME=name,
        GIT_AUTHOR_EMAIL=email,
        GIT_COMMITTER_NAME=committer or name,
        GIT_COMMITTER_EMAIL=committer_email or email,
    )
    (repo / "f.txt").write_text(message + "\n", encoding="utf-8")
    subprocess.run(["git", "add", "f.txt"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=repo, check=True, env=env)


def identity_repo(tmp_path, terms_file, monkeypatch):
    terms_file.write_text("zanzibar\n", encoding="utf-8")
    (terms_file.parent / "identities.txt").write_text(OWN_NOREPLY + "\n", encoding="utf-8")
    monkeypatch.setenv(privacy_scan.TERMS_ENV, str(terms_file))
    repo = make_repo(tmp_path / "repo")
    (repo / ".privacy-identities").write_text(WEB_FLOW + "\n", encoding="utf-8")
    return repo


def history(repo):
    return call(privacy_scan.run, ["--repo", str(repo), "--history", "--require-terms"])


def test_allowed_noreply_with_display_name_passes(tmp_path, terms_file, monkeypatch):
    repo = identity_repo(tmp_path, terms_file, monkeypatch)
    commit_as(repo, DISPLAY_NAME, OWN_NOREPLY)
    code, out = history(repo)
    assert code == 0, out
    assert "commit identities" in out


def test_web_flow_committer_passes(tmp_path, terms_file, monkeypatch):
    repo = identity_repo(tmp_path, terms_file, monkeypatch)
    commit_as(repo, DISPLAY_NAME, OWN_NOREPLY, committer="GitHub", committer_email=WEB_FLOW)
    assert history(repo)[0] == 0


def test_same_name_with_other_email_fails(tmp_path, terms_file, monkeypatch):
    repo = identity_repo(tmp_path, terms_file, monkeypatch)
    commit_as(repo, DISPLAY_NAME, "z.widget" + "@" + "mail-host.io")
    code, out = history(repo)
    assert code == 1
    assert ":author-email  [identity]" in out and ":author-name  [personal-term]" in out
    assert "mail-host" not in out and "Zanzibar" not in out


def test_near_miss_noreply_fails(tmp_path, terms_file, monkeypatch):
    repo = identity_repo(tmp_path, terms_file, monkeypatch)
    commit_as(repo, "Build Bot", NEAR_MISS)
    code, out = history(repo)
    assert code == 1 and ":author-email  [identity]" in out and ":committer-email  [identity]" in out


def test_identities_from_env_and_file_var(tmp_path, terms_file, monkeypatch):
    repo = identity_repo(tmp_path, terms_file, monkeypatch)
    (terms_file.parent / "identities.txt").unlink()
    commit_as(repo, "Build Bot", NEAR_MISS)
    assert history(repo)[0] == 1
    monkeypatch.setenv(privacy_scan.ALLOWED_EMAILS_ENV, "agent@example.com, " + NEAR_MISS.upper())
    assert history(repo)[0] == 0
    monkeypatch.setenv(privacy_scan.ALLOWED_EMAILS_ENV, "")
    other = tmp_path / "ids.txt"
    other.write_text(NEAR_MISS + "\n", encoding="utf-8")
    monkeypatch.setenv(privacy_scan.IDENTITIES_ENV, str(other))
    assert history(repo)[0] == 0


def test_no_identities_flag_skips_check(tmp_path, terms_file, monkeypatch):
    repo = identity_repo(tmp_path, terms_file, monkeypatch)
    commit_as(repo, "Build Bot", NEAR_MISS)
    argv = ["--repo", str(repo), "--history", "--require-terms", "--no-identities"]
    assert call(privacy_scan.run, argv)[0] == 0
