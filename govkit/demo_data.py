"""Synthetic demo data for the dashboard. Fixed seed, no real data anywhere.

The demo tells one small, consistent story (see ``SCENARIO``): a two-person
team runs four AI coding agents on two repositories, and it is midday on
15 January 2026. Every name is generic (``agent-a``, ``lane-gpu``,
``example-org``); the one "colleague" in a leaked note is fictional.
Planted "secrets" are fake shapes built at run time so this file passes the
privacy scan, and the dashboard only ever shows the scan's *classes*, never
the values.
"""

from __future__ import annotations

import datetime as dt
import random

from govkit.lane_lock import Lock

SEED = 20261209
# A fixed clock keeps the rendered demo byte-for-byte reproducible.
DEMO_NOW = dt.datetime(2026, 1, 15, 12, 0, tzinfo=dt.timezone.utc).timestamp()
TTL = 2 * 60 * 60

# The demo's two-line intro header (owner's wording), styled like the other portfolio demos.
INTRO_KICKER = "Governed AI agents, synthetic data"
INTRO_LEAD = (
    "How AI coding agents work under rules: a sign that says who is using each machine, "
    "a privacy check that can stop a push, and a queue where no change goes in until a person "
    "has approved it. Every red item is a rule doing its job. "
    f"Every agent, repository and value here is synthetic (seed {SEED}, fixed clock)."
)

# The three plain-English parts shown under the demo header.
EXPLAINER = (
    (
        "What you're looking at",
        "A one-page status board for four AI coding agents on a made-up two-person team. "
        "It shows who is using each machine, what the privacy check caught, which changes "
        "are waiting for a person, and what the team decided.",
    ),
    (
        "Why it matters",
        "AI agents can write and push code faster than a person can read it. One slip can "
        "put a password into shared code, overwrite a colleague's work, or leave nobody able "
        "to say who approved a change.",
    ),
    (
        "What it solves",
        'It answers "Who approved this AI change?" Every rule comes with a small tool that '
        "enforces it, so an agent that forgets a rule is stopped by the tool, not by luck.",
    ),
)

SYNTHETIC_NOTE = "Made-up (synthetic) data. Shows the method, not real company or customer figures."

SCENARIO = (
    "Demo scenario: a two-person team runs four AI coding agents on example-service and "
    "example-docs. It is midday on 15 January 2026. agent-a is benchmarking its retry fix on "
    "the GPU lane and agent-b is running the test suite. agent-d's overnight benchmark crashed "
    "and left a stale lock. The privacy scan blocked agent-b's handover note, which held a "
    "deploy token and a colleague's contact details. agent-c's cache PR is approved but main "
    "has moved, so it must rebase. agent-d proposed skipping review for typo fixes, and the "
    "decision log flags that entry as incomplete, so its docs PR still waits for a human."
)

PR_UNDER_SCAN = "example-org/example-service PR #43 (agent-b/handover-notes), changed files"


def _fake_values(rng: random.Random) -> dict[str, str]:
    alphabet = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    token = "".join(rng.choice(alphabet) for _ in range(36))
    return {
        "api-key": "gh" + "p_" + token,
        "email": "dana.lee" + "@" + "mail-host.io",
        "ip-address": ".".join(str(rng.randint(11, 99)) for _ in range(4)),
        "home-path": "/home/" + "dlee" + "/work",
    }


def demo_locks(rng: random.Random) -> list[tuple[str, Lock | None]]:
    """Two live locks, one free lane, one stale lock from a crashed run."""
    return [
        (
            "lane-gpu",
            Lock(
                "lane-gpu",
                "agent-a",
                "benchmark retry fix (PR #41)",
                DEMO_NOW - rng.randint(15, 30) * 60,
                TTL,
            ),
        ),
        (
            "lane-ci",
            Lock("lane-ci", "agent-b", "full test suite (PR #43)", DEMO_NOW - rng.randint(5, 14) * 60, TTL),
        ),
        ("lane-build", None),
        # Taken at 03:00 for an overnight run that crashed; nine hours old, TTL two hours.
        ("lane-eval", Lock("lane-eval", "agent-d", "overnight model benchmark", DEMO_NOW - 9 * 60 * 60, TTL)),
    ]


def demo_files(rng: random.Random) -> dict[str, str]:
    """The files PR #43 changes; two of them carry planted fake values."""
    fake = _fake_values(rng)
    return {
        "README.md": "# example-service\n\nRuns on host-a. Questions: team@example.com\n",
        "config/deploy.env": f"REGION=eu-west\nDEPLOY_TOKEN={fake['api-key']}\n",
        "notes/handover.md": (
            f"Before the release, ping {fake['email']}.\n"
            f"Staging box is {fake['ip-address']}; logs are in {fake['home-path']}\n"
        ),
    }


def demo_approvals() -> list[dict]:
    return [
        {
            "repo": "example-org/example-service",
            "pr": 41,
            "approved_by": "repo-owner",
            "approved_at": "2026-01-15T09:12:00Z",
        },
        {
            "repo": "example-org/example-service",
            "pr": 44,
            "approved_by": "repo-owner",
            "approved_at": "2026-01-15T10:05:00Z",
        },
    ]


def demo_prs() -> list[dict]:
    """Open PRs with the facts the reviewer checks before landing."""
    return [
        {
            "repo": "example-org/example-service",
            "pr": 41,
            "head": "agent-a/retry-logic",
            "fast_forward": True,
            "scan_clean": True,
        },
        {
            "repo": "example-org/example-service",
            "pr": 43,
            "head": "agent-b/handover-notes",
            "fast_forward": True,
            "scan_clean": False,
        },
        {
            "repo": "example-org/example-service",
            "pr": 44,
            "head": "agent-c/cache-layer",
            "fast_forward": False,
            "scan_clean": True,
        },
        {
            "repo": "example-org/example-docs",
            "pr": 7,
            "head": "agent-d/typo-fixes",
            "fast_forward": True,
            "scan_clean": True,
        },
    ]


DEMO_DECISIONS = """# Decision log

## D-001: Heavy runs take a lane first
- Date: 2026-01-08
- Decision: Benchmarks and model evals take lane-gpu or lane-eval before they start; test suites take lane-ci.
- Why: Two overlapping runs on the GPU box gave noisy timings and one ran out of memory.
- Owner: repo-owner
- Reversible: yes

## D-002: Synthetic data only
- Date: 2026-01-10
- Decision: Test fixtures come from a seeded generator; no exported data is committed.
- Why: A generator plus a seed reproduces the data and can never leak a real record.
- Owner: repo-owner
- Reversible: yes

## D-003: Retire the hand-made staging dataset
- Date: 2026-01-12
- Decision: Delete the hand-made staging dataset now that the generator covers it (see D-002).
- Why: Keeping both caused drift between tests and staging.
- Owner: repo-owner
- Reversible: no - can only be regenerated from the seed

## D-004: Skip review for typo fixes
- Date: 2026-01-14
- Decision: Typo-only docs changes land without human review.
- Owner: agent-d
- Reversible: maybe
"""


def build(seed: int = SEED) -> dict:
    rng = random.Random(seed)
    return {
        "now": DEMO_NOW,
        "scenario": SCENARIO,
        "scan_scope": PR_UNDER_SCAN,
        "locks": demo_locks(rng),
        "files": demo_files(rng),
        "approvals": demo_approvals(),
        "prs": demo_prs(),
        "decisions": DEMO_DECISIONS,
    }
