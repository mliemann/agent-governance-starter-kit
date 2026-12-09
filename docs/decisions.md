# Decision log for this kit

The kit's own decisions, in the kit's own format. CI validates this file.

## D-001: Python standard library only
- Date: 2026-12-09
- Decision: Every tool in `govkit/` uses only the Python 3.9+ standard library; hooks are thin `sh` shims with optional PowerShell equivalents.
- Why: The kit must run unchanged on Windows, Linux and macOS, on a fresh machine, before any package install. Dependencies would also widen the supply chain of a security tool.
- Owner: repo-owner
- Reversible: yes

## D-002: Scanner prints classes, never values
- Date: 2026-12-09
- Decision: The privacy scan prints `location  [class]` for each finding and never the matched text or the personal terms.
- Why: Scan output gets pasted into logs, issues and chats. Printing the value would leak the very data the scan exists to protect.
- Owner: repo-owner
- Reversible: yes

## D-003: Landing is fast-forward only, through a reviewer
- Date: 2026-12-09
- Decision: Pull requests land only via `govkit.land`, which requires a recorded human approval naming repo and PR and refuses anything but a fast-forward.
- Why: Agents can write code quickly but should not decide what ships. One approval per landed head keeps every change on the base branch traceable to a person.
- Owner: repo-owner
- Reversible: yes

## D-004: Stale locks are reported, not silently broken
- Date: 2026-12-09
- Decision: A lane lock past its TTL is shown as STALE and can be taken over only with an explicit `--take-over-stale` flag.
- Why: A silent takeover hides a crashed or stuck run. Making it explicit puts the takeover in the agent's report.
- Owner: repo-owner
- Reversible: yes

## D-005: Static dashboard, rendered from synthetic data for the demo
- Date: 2026-12-09
- Decision: The dashboard is one static HTML page with inline CSS and no JavaScript, rendered by `govkit.dashboard`; the public demo uses a seeded synthetic data set and a fixed clock.
- Why: A static page can be hosted anywhere (including GitHub Pages), has no supply chain, and a fixed seed and clock make the demo byte-for-byte reproducible and testable.
- Owner: repo-owner
- Reversible: yes

## D-006: Self-hosted CI while private, hosted CI once public
- Date: 2026-12-09
- Decision: While the repository is private, CI runs on the owner's self-hosted Windows, Linux and macOS runners; a repository variable switches it to GitHub-hosted runners when the repository goes public.
- Why: Self-hosted runners cost nothing and respect the machines' lane locks, but must never run code from public fork pull requests.
- Owner: repo-owner
- Reversible: yes

## D-007: Commit identities must match an exact allowlist
- Date: 2026-12-09
- Decision: The history scan fails any commit whose author or committer email is not on an exact allowlist; an allowed email vouches for its commit's name field.
- Why: File contents were already scanned, but commit metadata was not, and a single commit with a personal address would publish it. Exact matching blocks near-miss addresses, and trusting the name only behind an allowed email lets GitHub web merges carry the owner's display name.
- Owner: repo-owner
- Reversible: yes

## D-008: Pick CI runners by repository, not by a variable
- Date: 2026-12-09
- Decision: CI uses self-hosted runners only when the repository owner is the private working org; every other copy (the public release copy, forks) uses GitHub-hosted runners. This replaces the CI_RUNNERS variable from D-006.
- Why: A variable can be forgotten or set wrongly on the public copy, which would send public code to the owner's machines. Choosing by repository makes the safe choice automatic.
- Owner: repo-owner
- Reversible: yes

## D-009: Publish through a release copy, fast-forward only
- Date: 2026-12-09
- Decision: The working repo stays private; a public release copy receives only fast-forwards of its main, through tools/publish_release.py (dry run by default, full-history privacy scan first), and only the release copy deploys the Pages demo.
- Why: Day-to-day work, self-hosted runners and review stay private, while readers see a history that has passed the privacy scan on every commit. Fast-forward only means the public history can never be rewritten.
- Owner: repo-owner
- Reversible: yes

## D-010: The publish script is a reviewer landing for the release copy only
- Date: 2026-12-09
- Decision: tools/publish_release.py sets the reviewer-landing flag for its own push, and only when the target is mliemann/agent-governance-starter-kit; the pre-push gate's privacy scan and force-push block still apply.
- Why: The kit's push gate blocked publishing to the release copy's main. Publishing already checks the fast-forward and the full-history privacy scan, which is what a reviewer landing checks. The owner approved this narrow exception in his own words.
- Owner: repo-owner
- Reversible: yes
