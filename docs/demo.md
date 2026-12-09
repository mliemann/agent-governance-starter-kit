# Demo: recorded terminal output

Recorded on a throwaway repository with a local bare remote standing in for the forge.
Everything is synthetic: the token is a fake shape, the personal term is made up, the
terms file lives outside the repository. Note that the scan never prints the matched
token or the term, only where it is and what class it is. Regenerate it with
`docs/record_demo.sh`.

## 1. Install the hooks

```console
$ python -m govkit.install_hooks
hooks installed: pre-commit, pre-push (core.hooksPath=hooks)
[exit 0]
```

## 2. An agent tries to commit a token and a personal term

```console
$ git commit -m "add notes"
  notes.md:1  [api-key]
  notes.md:2  [personal-term]
privacy scan FAILED: 2 finding(s) in staged files (with personal terms).
[exit 1]
```

## 3. The hook was skipped, the push gate still blocks it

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
[exit 1]
```

## 4. Direct push to main is blocked

```console
$ git push origin HEAD:main
pre-push: BLOCKED main: direct pushes to a protected branch are blocked; open a PR and let the reviewer land it
privacy scan clean: tracked files (with personal terms).
privacy scan clean: history and commit identities (with personal terms).
pre-push: push blocked. Fix the above and push again.
error: failed to push some refs to '../forge.git'
[exit 1]
```

## 5. Lane locks

```console
$ python -m govkit.lane_lock take --lane lane-gpu --owner agent-a --purpose "eval run" --ttl 3600
took lane-gpu: held by agent-a since 2026-12-09T15:13:22Z (0s ago, ttl 3600s) - eval run
[exit 0]

$ python -m govkit.lane_lock take --lane lane-gpu --owner agent-b --purpose "test suite"
lane_lock: refused, lane-gpu: held by agent-a since 2026-12-09T15:13:22Z (0s ago, ttl 3600s) - eval run
[exit 1]

$ python -m govkit.lane_lock status
lane-gpu: held by agent-a since 2026-12-09T15:13:22Z (0s ago, ttl 3600s) - eval run
[exit 0]

$ python -m govkit.lane_lock release --lane lane-gpu --owner agent-a
released lane-gpu
[exit 0]
```

## 6. Strain check

```console
$ python -m govkit.strain_check --sample-file ../busy.json
strain check:
  cpu   92.5%   limit  85.0%  OVER
  mem   61.0%   limit  90.0%  ok
  gpu  unknown   limit  90.0%  skip
TOO STRAINED: wait and retry.
[exit 3]
```

## 7. Decision log validation

```console
$ python -m govkit.decision_log ../decisions.md
../decisions.md: OK (4 entries)
[exit 0]

$ python -m govkit.decision_log ../decisions.md
../decisions.md: line 33: missing field 'Why'
../decisions.md: line 34: date '2026-13-01' is not YYYY-MM-DD
../decisions.md: line 37: Reversible must start with 'yes' or 'no'
[exit 1]
```

## 8. Reviewer landing

```console
$ python -m govkit.land --repo example-org/demo --pr 3 --head agent-a/changes --approvals ../approvals.json
land: REFUSED no approvals file; a human must record the approval first
[exit 1]

$ python -m govkit.land --repo example-org/demo --pr 3 --head agent-a/changes --approvals ../approvals.json
landing example-org/demo PR #3: main acae8fc2c -> 29d24cdaf (1 commit(s), fast-forward), approved by repo-owner
landed: main is now 29d24cdaf
[exit 0]
```
