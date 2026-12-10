# Agent Governance Starter Kit

Who approved this AI change? This kit is a set of guardrails for AI coding
agents, where every rule comes with a small tool that enforces it.

**What you're looking at.** Small tools that sit around AI agents writing code:
a "machine in use" sign, a privacy check before every commit and push, a gate
where a change goes in only after a person approves it, and a decision record.
One status page shows all of it.

**Why it matters.** Agents can write and push code faster than a person can
read it. One slip can put a password into shared code, overwrite a colleague's
work, or leave nobody able to say who approved a change.

**What it solves.** Written rules get skipped. Here a tool stops the agent that
forgets a rule. In the demo, the privacy check blocks a push that held 4
sensitive items, and only 1 of 4 proposed changes is ready to go in: the one a
person approved that also passed every check.

The demo uses made-up (synthetic) data. It shows the method, not real company
or customer figures. Python standard library only; runs on Windows, Linux and
macOS, and CI tests it on all three. Built by
[marlonliemann.com](https://marlonliemann.com).

**Live demo:** <https://mliemann.github.io/agent-governance-starter-kit/>. It's
a read-only dashboard on synthetic data.

![Governance dashboard, demo mode](docs/img/dashboard-light.png)

## Problem

AI agents can now write, commit and push code faster than a person can read
it. That speed is useful, and it also means an agent can, in one afternoon:

- commit a token, a home-folder path or a colleague's name into history that
  is hard to clean up once it reaches a remote;
- push straight to `main`, or force-push over someone else's work;
- start a heavy test suite or model run on a machine another agent is already
  using, so both runs crawl or fail;
- make a decision nobody can trace later.

Most teams answer this with a rules document. Rules documents get skipped.
This kit pairs every rule with a small tool that enforces it, so a session
that forgets a rule is stopped by the tool, not by luck.

## What it does

In plain words: each written rule on the left is backed by a tool on the right
that stops an agent which breaks it.

| Rule | Tool | What it enforces |
| --- | --- | --- |
| Nothing personal or secret in git | `govkit/privacy_scan.py` | Scans tracked files, staged files or the whole history (including commit messages) for emails, IP addresses, home-folder paths, private host names, API-key shapes, private keys, phone numbers, and personal terms from a file kept **outside** the repo. Prints `file:line [class]` only, never the value or the term. |
| Scan before every commit and push | `hooks/pre-commit`, `hooks/pre-push`, `govkit/install_hooks.py` | Thin `sh` hooks (run by Git for Windows too) that call Python. Pre-commit scans staged files; pre-push scans tracked files and history. |
| Never push to `main`, never force-push | `govkit/pre_push.py` | Blocks updates or deletion of protected branches and any push that rewrites history. Only the reviewer landing script may update `main`. |
| One heavy job per machine lane | `govkit/lane_lock.py` | Atomic lock files with owner, purpose, timestamp and TTL. A second owner is refused. Stale locks are flagged and only taken over with an explicit flag. `run` holds the lock only while a command runs. |
| Don't start heavy work on a busy machine | `govkit/strain_check.py` | Compares CPU, memory and GPU load with thresholds. Missing tools (no `nvidia-smi`) degrade to `unknown` instead of crashing. |
| Humans approve what lands | `govkit/land.py` | The reviewer lands a PR only if an approval record names that repo and PR (and, if pinned, that exact head commit), and only by fast-forward. |
| Agents follow written rules | `templates/CLAUDE.md` | A rules file for agent sessions: branches only, PRs, privacy scan, lanes, decisions, honest reporting. |
| Decisions are logged | `govkit/decision_log.py`, `templates/decision-log.md` | Validates entries: id, date, decision, why, owner, reversible. Catches missing fields, bad or future dates, duplicate ids. |
| People can see the state at a glance | `govkit/dashboard.py` | Renders one static HTML page (no JavaScript, no dependencies) with lane locks, the latest scan, the landing queue and the decision log. `--demo` uses a seeded synthetic data set. |

## How to run

Plain version: copy the tools into a code project, point the privacy check at a
private list of names, then run each check by hand or let git run them for you.

Requires Python 3.9+ and git. No packages to install.

```sh
# 1. Copy govkit/, hooks/ and templates/CLAUDE.md into your repository, then:
python -m govkit.install_hooks

# 2. Keep a personal-terms file OUTSIDE the repo (names, employer, places,
#    usernames: one per line) and point the scan at it.
export GOVKIT_TERMS_FILE="$HOME/.config/govkit/terms.txt"         # Linux / macOS
$env:GOVKIT_TERMS_FILE = "$HOME\AppData\Local\govkit\terms.txt"   # Windows PowerShell

# 3. Scan by hand any time.
python -m govkit.privacy_scan --require-terms             # tracked files
python -m govkit.privacy_scan --history --require-terms   # every commit and message

# 4. Before heavy work: check load, then hold the lane while it runs.
python -m govkit.strain_check
python -m govkit.lane_lock run --lane lane-gpu --owner agent-a --purpose "eval" -- python -m pytest

# 5. Validate the decision log.
python -m govkit.decision_log docs/decisions.md

# 6. Reviewer only: land an approved PR by fast-forward.
python -m govkit.land --repo example-org/example-repo --pr 12 --approvals ~/.govkit/approvals.json

# 7. See it all on one page.
python -m govkit.dashboard --demo --out site/index.html    # synthetic demo
python -m govkit.dashboard --out governance.html           # your own lanes, repo, decisions
```

Every tool is also available as `python -m govkit <scan|lock|strain|land|decisions|install-hooks|dashboard>`.
Configuration is by environment variable, so nothing personal lives in the repo:

| Variable | Used by | Meaning |
| --- | --- | --- |
| `GOVKIT_TERMS_FILE` | privacy scan, hooks | Personal terms file, outside the repo. Required by the hooks. |
| `GOVKIT_LOCK_DIR` | lane locks | Lock folder (default `~/.govkit/locks`). Point every agent on a machine at the same one. |
| `GOVKIT_PROTECTED_BRANCHES` | push gate | Comma list (default `main,master`). |
| `GOVKIT_APPROVALS` | landing | Approval records JSON, written by the human approver. See `templates/approvals.example.json`. |

Public values that the scan should accept (for example your own site's URL)
go in `.privacy-allow`, one literal per line. Documentation addresses
(`example.com`, `192.0.2.x`) and GitHub no-reply emails are allowed by default.

### Commit identities

Plain version: the check also makes sure every saved change was made under an
approved email address, so a personal address cannot slip into the record.

`--history` also checks who made each commit. Every author and committer email
must match an allowlist exactly, so a commit made with a personal address, or
with a no-reply address that differs by one digit, fails the scan.

- The repo's `.privacy-identities` holds public entries only: GitHub's
  web-flow committer, `noreply@github.com`, used by merges and reverts made
  with GitHub's buttons, plus a commented example of a no-reply address
  (`12345+user@users.noreply.github.com`).
- Your own no-reply address stays outside the repo. Put it in one of these:
  `identities.txt` next to your terms file, the file named by
  `$GOVKIT_IDENTITIES_FILE`, or `$GOVKIT_ALLOWED_EMAILS`, which is
  comma-separated and suits a CI variable.
- When a commit's email is on the allowlist, its name field is trusted. Your
  display name on a GitHub web merge passes even though it's on your terms
  list. With any other email, the name is also checked against your terms.
- The scan prints only `<commit>:author-email [identity]`, never the address.
  `--no-identities` skips the check.

## What it shows about the method

This is the way I run AI agents on real work: let them move fast, and put the
judgment calls where a person can see them.

- **Privacy by default.** The safe path is the default path. The scan runs on
  every commit and push without anyone remembering to run it, the personal
  terms never enter the repo, and the scan's own output is safe to paste
  anywhere because it never echoes what it found.
- **Human-approved landing.** Agents propose; people decide. An agent can open
  as many PRs as it likes, but only a recorded human approval moves `main`,
  and only by fast-forward, so every change on `main` traces to one approval.
- **Lane discipline.** Shared machines are a shared resource. Agents take a
  lane, say why, and give it back. Stale locks are surfaced, not silently
  broken, so a stuck run shows up in a report instead of disappearing.
- **Logged decisions.** Decisions that change how the work runs are written
  down in a fixed format and validated like code, including whether they can
  be undone.
- **Checks before hand-off.** Every tool here is covered by tests that run on
  three operating systems, and the repository is scanned by its own scanner.

## Demo

### Dashboard

Live: <https://mliemann.github.io/agent-governance-starter-kit/>

`python -m govkit.dashboard --demo` renders the page below from synthetic data,
with a fixed seed and a fixed clock. Light and dark themes follow the reader's
system setting. The data tells one small story, summarised at the top of the
page. A two-person team runs four AI agents, and at midday on 15 January 2026:

- two lanes are busy and one holds a stale lock from a crashed overnight run;
- the privacy scan has blocked a handover note that held a deploy token and a
  colleague's contact details;
- one approved PR needs a rebase;
- an agent's proposal to skip review is flagged as incomplete in the decision
  log, so its PR still waits for a human.

The `Pages demo` workflow publishes this page from the public release copy
(see [docs/releasing.md](docs/releasing.md)).

| Light | Dark |
| --- | --- |
| ![Dashboard, light theme](docs/img/dashboard-light.png) | ![Dashboard, dark theme](docs/img/dashboard-dark.png) |

### Terminal

Plain version: what the tools print when they stop an agent.

Recorded terminal output from a throwaway repository: [docs/demo.md](docs/demo.md).
A short excerpt, an agent trying to push a fake token and a personal term:

```console
$ git push origin agent-a/notes
  notes.md:1  [api-key]
  notes.md:2  [personal-term]
privacy scan FAILED: 2 finding(s) in tracked files (with personal terms).
  206f57e2c:notes.md:1  [api-key]
  206f57e2c:notes.md:2  [personal-term]
privacy scan FAILED: 2 finding(s) in history and commit identities (with personal terms).
pre-push: push blocked. Fix the above and push again.
error: failed to push some refs to '../forge.git'
```

```console
$ python -m govkit.lane_lock take --lane lane-gpu --owner agent-b --purpose "test suite"
lane_lock: refused, lane-gpu: held by agent-a since 2026-12-09T15:13:22Z (0s ago, ttl 3600s) - eval run
```

```console
$ python -m govkit.decision_log ../decisions.md
../decisions.md: line 33: missing field 'Why'
../decisions.md: line 34: date '2026-13-01' is not YYYY-MM-DD
../decisions.md: line 37: Reversible must start with 'yes' or 'no'
```

## Tests

Plain version: the commands that check the kit itself still works.

```sh
python -m pip install pytest ruff
python -m pytest          # unit and git-integration tests, each in a temp repo
ruff check .              # lint
python -m govkit.privacy_scan && python -m govkit.privacy_scan --history
python -m govkit.decision_log docs/decisions.md
```

The tests build every planted secret at run time (string concatenation), so
the test files themselves pass the scan. The dashboard tests check that the
page is well-formed HTML, escapes untrusted text, is reproducible, and never
contains a planted value.

CI (`.github/workflows/ci.yml`) runs all of the above on Windows, Linux and
macOS with Python 3.9 and 3.12. The workflow picks runners by repository. In
the private working repo, jobs run on self-hosted runners that respect the
machines' lane locks. Every other copy, including the public one and any fork,
runs on GitHub-hosted runners, so self-hosted machines never serve public code.

## Releasing

Work happens in a private working repo. The public copy only receives
fast-forwards of its `main` through `tools/publish_release.py`. That script
does a dry run by default. Before any push, it runs the full-history privacy
scan, including commit identities, and it never force-pushes. See
[docs/releasing.md](docs/releasing.md).

## Layout

```text
govkit/            the tools (stdlib only), including dashboard.py and demo_data.py
hooks/             sh hooks plus optional PowerShell equivalents
templates/         CLAUDE.md rules, decision-log format, approval and strain examples
tools/             publish_release.py: sync main to the public release copy
docs/releasing.md  how a release reaches the public copy
docs/decisions.md  this kit's own decision log
docs/demo.md       recorded terminal demo
docs/img/          dashboard screenshots
tests/             pytest suite
```

## License

MIT. See [LICENSE](LICENSE).
