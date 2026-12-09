# Rules for AI agent sessions in this repository

Copy this file to the root of your repository as `CLAUDE.md` (or the
instruction file your agent reads) and fill in the placeholders in `<angle
brackets>`. Every rule here is also enforced by a tool, so a session that
forgets a rule is stopped by the tool, not by luck.

## Branches and landing

- Work on a feature branch named `<agent>/<topic>`. Never commit to `main`.
- Never push to `main` and never force-push. The pre-push hook blocks both.
- Open a pull request for every change. Do not merge it yourself.
- PRs land only through the reviewer (`python -m govkit.land`), fast-forward
  only, after `<owner>` records an approval naming the repo and PR number.
- If `main` moved, rebase your branch on it and push the branch again (a
  normal push of the rebased branch to a new branch name, or ask the owner).

## Privacy by default

- Run `python -m govkit.privacy_scan --staged --require-terms` before every
  commit (the pre-commit hook does this) and
  `python -m govkit.privacy_scan --history --require-terms` before every push
  (the pre-push hook does this). A failing scan blocks the commit or push.
- The personal-terms file lives outside the repository, at the path in
  `$GOVKIT_TERMS_FILE`. Never print it, copy it, or commit it.
- Synthetic data only. Commit the generator script and a fixed seed, never a
  data file copied from a real system.
- No real names, employers, customers, hosts, IP addresses, home-folder paths,
  emails, phone numbers, metrics or secrets in code, tests, docs or commit
  messages. Use placeholders: `host-a`, `lane-gpu`, `user@example.com`,
  `192.0.2.10`.
- Commit author: a no-reply address, for example
  `<id>+<login>@users.noreply.github.com`.

## Lanes and machine load

- Before a heavy run (full test suite, model eval, build), run
  `python -m govkit.strain_check`. If it says TOO STRAINED, wait and retry.
- Then take the lane: `python -m govkit.lane_lock take --lane <lane> --owner
  <session-name> --purpose "<what>"`. If it is held, wait; never delete
  another owner's lock. A stale lock is taken over only with
  `--take-over-stale`, and you say so in your report.
- Release the lane right after the run. Or wrap the run:
  `python -m govkit.lane_lock run --lane <lane> --owner <you> --purpose
  "<what>" -- <command>`.
- One heavy run per lane at a time.

## Decisions

- Record every decision that changes how the project works (a dependency, a
  data rule, a landing rule, anything hard to reverse) in
  `docs/decisions.md` using the format in `templates/decision-log.md`.
- `python -m govkit.decision_log docs/decisions.md` must pass.
- Mark irreversible decisions `Reversible: no` and get `<owner>`'s approval
  before acting on them.

## Reporting

- When you finish, report: what changed, the branch and PR, the results of
  tests, lint and the privacy scan, and anything you could not do.
- Report failures as failures, with the output. Do not hand over work that
  has not passed the checks.
