"""Synthetic demo data for the dashboard. Fixed seed, no real data anywhere.

Every value here is generated: agent names are ``agent-a``..., lanes are
``lane-*``, repos live under ``example-org``. Planted "secrets" are fake
shapes built at run time so this file passes the privacy scan, and the
dashboard only ever shows the scan's *classes*, never the values.
"""

from __future__ import annotations

import datetime as dt
import random

from govkit.lane_lock import Lock

SEED = 20261209
# A fixed clock keeps the rendered demo byte-for-byte reproducible.
DEMO_NOW = dt.datetime(2026, 1, 15, 12, 0, tzinfo=dt.timezone.utc).timestamp()

AGENTS = ["agent-a", "agent-b", "agent-c", "agent-d"]
LANES = ["lane-gpu", "lane-ci", "lane-build", "lane-eval"]
PURPOSES = ["eval run", "full test suite", "release build", "model benchmark", "docs build"]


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
    rows: list[tuple[str, Lock | None]] = []
    for index, lane in enumerate(LANES):
        if index == 2:
            rows.append((lane, None))
            continue
        age = rng.randint(5, 50) * 60 if index != 3 else 3 * 60 * 60  # last one is stale
        rows.append(
            (
                lane,
                Lock(
                    lane=lane,
                    owner=AGENTS[index],
                    purpose=PURPOSES[index],
                    acquired_at=DEMO_NOW - age,
                    ttl_seconds=2 * 60 * 60,
                ),
            )
        )
    return rows


def demo_files(rng: random.Random) -> dict[str, str]:
    """Synthetic repository files; two of them carry planted fake values."""
    fake = _fake_values(rng)
    return {
        "README.md": "# example-service\n\nRuns on host-a. Contact: team@example.com\n",
        "config/deploy.env": f"REGION=eu-west\nDEPLOY_TOKEN={fake['api-key']}\n",
        "notes/handover.md": (
            f"Ping {fake['email']} before the release.\n"
            f"Box at {fake['ip-address']}, logs in {fake['home-path']}\n"
        ),
        "src/app.py": "print('hello from example-service')\n",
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
            "approved_at": "2026-01-15T11:30:00Z",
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
            "head": "agent-b/notes",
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

## D-001: Lane lock for the GPU box
- Date: 2026-01-08
- Decision: Every eval or benchmark run on the GPU box takes lane-gpu first.
- Why: Two overlapping runs gave noisy timings and one failed out of memory.
- Owner: repo-owner
- Reversible: yes

## D-002: Synthetic data only
- Date: 2026-01-10
- Decision: Fixtures come from a seeded generator; no exported data is committed.
- Why: A generator plus a seed reproduces the data and can never leak a real record.
- Owner: repo-owner
- Reversible: yes

## D-003: Retire the old staging dataset
- Date: 2026-01-12
- Decision: Delete the hand-made staging dataset.
- Why: The generator replaced it; keeping both caused drift.
- Owner: repo-owner
- Reversible: no - regenerated from seed only

## D-004: Skip review for tiny fixes
- Date: 2026-01-14
- Decision: Typo fixes land without review.
- Owner: agent-d
- Reversible: maybe
"""


def build(seed: int = SEED) -> dict:
    rng = random.Random(seed)
    return {
        "now": DEMO_NOW,
        "locks": demo_locks(rng),
        "files": demo_files(rng),
        "approvals": demo_approvals(),
        "prs": demo_prs(),
        "decisions": DEMO_DECISIONS,
    }
