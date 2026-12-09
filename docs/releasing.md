# Releasing

Two repositories, one history:

| Repository | Role |
| --- | --- |
| Private working repo (organisation) | All work: branches, pull requests, reviews, the self-hosted runners. Its `main` is the source of truth. |
| `github.com/mliemann/agent-governance-starter-kit` | The public release copy readers see. It only ever receives fast-forwards of the working repo's `main`. Nobody commits to it directly. |

The same workflows run in both. `ci.yml` picks runners by repository: self-hosted in the working
repo's organisation, GitHub-hosted (`ubuntu-latest`, `windows-latest`, `macos-latest`) everywhere
else, including the release copy. `pages.yml` runs only in the release copy.

## Publishing a release

From an up-to-date clone of the working repo, on any OS:

```sh
git switch main
git pull --ff-only
python tools/publish_release.py            # dry run: checks everything, pushes nothing
python tools/publish_release.py --push     # push main to the release copy
```

To publish a tag too, create it on `main` first: `git tag v0.1.0 main`, then
`python tools/publish_release.py --push --tag v0.1.0`.

Set `GOVKIT_TERMS_FILE` to the personal terms list (kept outside the repository) or pass
`--terms-file`. The owner's no-reply address must be on the identity allowlist (an
`identities.txt` next to the terms file, `$GOVKIT_IDENTITIES_FILE`, or `$GOVKIT_ALLOWED_EMAILS`).
The target defaults to `https://github.com/mliemann/agent-governance-starter-kit.git`; pass
another URL as the first argument to use SSH or a different copy.

### What the script checks before anything is pushed

1. It fetches `origin/main`. The local `main` must equal it exactly, and the working tree must be clean.
2. It runs the full-history privacy scan (`govkit.privacy_scan --history --require-terms`): file
   contents, commit messages, and every commit's author and committer email against the exact
   identity allowlist. A missing terms list also refuses.
3. The release copy's `main` must be an ancestor of the local `main` (or not exist yet), so the
   push is a fast-forward. If the copy has diverged, the script stops and says so.
4. A tag passed with `--tag` must point at `main`.

The push itself goes through the kit's pre-push gate, which blocks pushes to any `main`.
For the release copy only (the target must end in `mliemann/agent-governance-starter-kit`), the
script marks that one push as a reviewer landing (`GOVKIT_REVIEWER_LANDING=1`), as the owner
approved. The gate still runs its own privacy scan and still blocks force-pushes, and any other
target gets no flag.

It never force-pushes. Exit codes: `0` ok (pushed, up to date or dry run), `1` refused or a git
step failed (the reason is printed), `2` usage error.

## Setting up the release copy (once)

1. Create `mliemann/agent-governance-starter-kit` as a **private, empty** repository (no README,
   license or .gitignore), so the first push is a plain fast-forward.
2. Set the repository variable `GOVKIT_ALLOWED_EMAILS` to the owner's no-reply address, so CI's
   identity check passes there.
3. Run the dry run, then `--push`, then check CI on the copy is green on all three systems.

## After publishing

- The owner reviews the README on the release copy and changes its visibility. That step is the
  owner's alone.
- Once the copy is public, turn on Pages (Settings > Pages > Source: GitHub Actions) and run the
  `Pages demo` workflow once (or publish again). The demo then lives at
  <https://mliemann.github.io/agent-governance-starter-kit/>.
