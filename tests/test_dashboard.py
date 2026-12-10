from __future__ import annotations

import json
from html.parser import HTMLParser

from govkit import dashboard, demo_data, lane_lock
from tests.conftest import call, commit_file, make_repo

VOID = {"meta", "link", "br", "hr", "img", "input"}


class TagChecker(HTMLParser):
    """Fails on unclosed or mis-nested tags; collects visible text."""

    def __init__(self):
        super().__init__()
        self.stack: list[str] = []
        self.errors: list[str] = []
        self.text: list[str] = []
        self.ids: list[str] = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name == "id":
                self.ids.append(value)
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(f"unexpected </{tag}> with open {self.stack[-3:]}")
        else:
            self.stack.pop()

    def handle_data(self, data):
        self.text.append(data)


def check(page: str) -> TagChecker:
    assert page.startswith("<!DOCTYPE html>")
    parser = TagChecker()
    parser.feed(page)
    parser.close()
    assert parser.errors == []
    assert parser.stack == [], f"unclosed: {parser.stack}"
    assert len(parser.ids) == len(set(parser.ids)), "duplicate ids"
    return parser


def test_demo_renders_valid_html_with_all_sections():
    page = dashboard.render_demo()
    parser = check(page)
    text = " ".join(parser.text)
    for heading in ("Lane locks", "Privacy scan", "Landing queue", "Decision log"):
        assert heading in text
    assert '<html lang="en">' in page and 'name="viewport"' in page
    assert "<script" not in page, "dashboard is static, no JavaScript"
    assert "https://marlonliemann.com" in page


def test_demo_is_reproducible():
    assert dashboard.render_demo() == dashboard.render_demo()


def test_demo_shows_classes_never_values():
    page = dashboard.render_demo()
    files = demo_data.build()["files"]
    for kind in ("api-key", "email", "ip-address", "home-path"):
        assert f">{kind}<" in page
    planted_lines = [line for body in files.values() for line in body.splitlines()]
    secret_bits = [line.split("=", 1)[1] for line in planted_lines if "DEPLOY_TOKEN" in line]
    assert secret_bits and all(bit not in page for bit in secret_bits)
    assert "mail-host" not in page


def test_demo_states_are_shown():
    page = dashboard.render_demo()
    for state in (
        ">held<",
        ">stale<",
        ">free<",
        ">ready to land<",
        ">needs rebase<",
        ">awaiting approval<",
        "2 issue(s)",
    ):
        assert state in page


def test_untrusted_values_are_escaped(tmp_path):
    lock = lane_lock.Lock("lane-x", "<script>alert(1)</script>", 'a "quoted" & <b>', 0.0, 60)
    page = dashboard.render([("lane-x", lock)], [], "none", [], [], "", 10.0, "test")
    check(page)
    assert "<script>" not in page
    assert "&lt;script&gt;" in page and "&amp; &lt;b&gt;" in page


def test_empty_state_renders(tmp_path):
    page = dashboard.render([], [], "tracked files", [], [], "", 0.0, "Live mode")
    parser = check(page)
    text = " ".join(parser.text)
    assert "No lanes locked." in text and "No open PRs listed." in text
    assert "No decision log entries." in text


def test_cli_demo_writes_file(tmp_path):
    out = tmp_path / "site" / "index.html"
    code, msg = call(dashboard.run, ["--demo", "--out", str(out)])
    assert code == 0 and out.is_file()
    check(out.read_text(encoding="utf-8"))


def test_cli_live_mode(tmp_path, monkeypatch):
    locks = tmp_path / "locks"
    monkeypatch.setenv(lane_lock.LOCK_DIR_ENV, str(locks))
    lane_lock.take(lane_lock.lock_dir(), "lane-ci", "agent-a", "tests")
    repo = make_repo(tmp_path / "repo")
    commit_file(repo, "a.txt", "host " + ".".join(["10", "1", "2", "3"]) + "\n")
    decisions = repo / "decisions.md"
    decisions.write_text(
        "## D-001: x\n- Date: 2026-01-01\n- Decision: d\n- Why: w\n- Owner: o\n- Reversible: yes\n",
        encoding="utf-8",
    )
    prs = tmp_path / "prs.json"
    prs.write_text(
        json.dumps(
            [
                {
                    "repo": "example-org/r",
                    "pr": 1,
                    "head": "agent-a/x",
                    "fast_forward": True,
                    "scan_clean": True,
                }
            ]
        ),
        encoding="utf-8",
    )
    approvals = tmp_path / "approvals.json"
    approvals.write_text(
        json.dumps([{"repo": "example-org/r", "pr": 1, "approved_by": "owner"}]), encoding="utf-8"
    )
    out = tmp_path / "governance.html"
    argv = [
        "--out",
        str(out),
        "--repo",
        str(repo),
        "--decisions",
        str(decisions),
        "--prs",
        str(prs),
        "--approvals",
        str(approvals),
    ]
    code, msg = call(dashboard.run, argv)
    assert code == 0, msg
    page = out.read_text(encoding="utf-8")
    check(page)
    assert "agent-a" in page and ">ip-address<" in page and ">ready to land<" in page
    assert "Live mode" in page


def test_cli_live_mode_outside_git_reports_cleanly(tmp_path, monkeypatch):
    monkeypatch.setenv(lane_lock.LOCK_DIR_ENV, str(tmp_path / "locks"))
    code, msg = call(dashboard.run, ["--out", str(tmp_path / "o.html"), "--repo", str(tmp_path)])
    assert code == 2 and "could not read live state" in msg


def test_demo_intro_header_is_verbatim_and_states_synthetic_data():
    page = dashboard.render_demo()
    lead = (
        "How AI coding agents work under rules: a sign that says who is using each machine, "
        "a privacy check that can stop a push, and a queue where no change goes in until a person "
        "has approved it. Every red item is a rule doing its job."
    )
    assert lead in page
    assert "Governed AI agents, synthetic data" in page
    assert "is synthetic (seed " in page
    head = page.split("</header>")[0]
    assert head.index('class="kicker"') < head.index("<h1") < head.index('class="lede"')


def test_live_render_does_not_claim_synthetic_data():
    page = dashboard.render([], [], "tracked files", [], [], "", 0.0, "Live mode")
    assert "synthetic" not in page.split("</header>")[0]


def test_demo_explains_itself_in_plain_english():
    page = dashboard.render_demo()
    text = " ".join(check(page).text)
    head = page.split("</header>")[0]
    for heading in ("What you&#x27;re looking at", "Why it matters", "What it solves"):
        assert f">{heading}</h2>" in head
    assert "Shows the method, not real company or customer figures." in head
    assert "What the numbers mean" in text
    for label in ("Machines in use", "Privacy findings", "Changes awaiting a person", "Decisions on record"):
        assert f"<dt>{label}</dt>" in page
    # Plain labels keep the technical term next to them.
    assert "fast-forward" in text and "pull request" in text


def test_live_render_has_no_demo_explainer():
    page = dashboard.render([], [], "tracked files", [], [], "", 0.0, "Live mode")
    assert "What you&#x27;re looking at" not in page
    assert "What the numbers mean" in page
