#!/usr/bin/env bash
# Records docs/demo.md raw output. Run it from an EMPTY scratch folder:
#   mkdir /tmp/govkit-demo && cd /tmp/govkit-demo
#   KIT=/path/to/agent-governance-starter-kit PYBIN=python3 bash "$KIT/docs/record_demo.sh"
# Everything it creates (repos, terms file, locks) stays in that folder.
set +e
export GIT_CONFIG_GLOBAL="$PWD/gitconfig" GIT_CONFIG_NOSYSTEM=1
printf '[user]\n\tname = Demo Agent\n\temail = agent@example.com\n[init]\n\tdefaultBranch = main\n[advice]\n\tdetachedHead = false\n' > gitconfig
export GOVKIT_TERMS_FILE="$PWD/terms.txt" GOVKIT_LOCK_DIR="$PWD/locks" GOVKIT_ALLOWED_EMAILS="agent@example.com"
printf 'zanzibar-widget\n' > terms.txt
git init -q --bare forge.git
git clone -q forge.git work 2>/dev/null
cp -r "$KIT/govkit" "$KIT/hooks" work/
cd work
show() { echo "\$ $*"; "$@" 2>&1; echo "[exit $?]"; echo; }
py() { "$PYBIN" "$@"; }
echo "### 1. Install the hooks"; echo
show py -m govkit.install_hooks
git add -A >/dev/null 2>&1; git commit -qm "add governance kit" ; GOVKIT_REVIEWER_LANDING=1 git push -q origin main 2>/dev/null
echo "### 2. An agent tries to commit a token and a personal term"; echo
git switch -q -c agent-a/notes
printf 'deploy token: %s\nsync with %s on friday\n' "ghp_$(printf 'Xy7Q%.0s' $(seq 9))" "zanzibar-widget" > notes.md
git add notes.md
show git commit -m "add notes"
echo "### 3. The hook was skipped, the push gate still blocks it"; echo
git commit -q --no-verify -m "add notes"
show git push origin agent-a/notes
echo "### 4. Direct push to main is blocked"; echo
git reset -q --hard main
printf 'Clean change.\n' > CHANGES.md; git add CHANGES.md; git commit -qm "add changes" --no-verify
show git push origin HEAD:main
echo "### 5. Lane locks"; echo
show py -m govkit.lane_lock take --lane lane-gpu --owner agent-a --purpose "eval run" --ttl 3600
show py -m govkit.lane_lock take --lane lane-gpu --owner agent-b --purpose "test suite"
show py -m govkit.lane_lock status
show py -m govkit.lane_lock release --lane lane-gpu --owner agent-a
echo "### 6. Strain check"; echo
printf '{"cpu": 92.5, "mem": 61.0, "gpu": null}\n' > ../busy.json
show py -m govkit.strain_check --sample-file ../busy.json
echo "### 7. Decision log validation"; echo
cp "$KIT/docs/decisions.md" ../decisions.md
show py -m govkit.decision_log ../decisions.md
printf '\n## D-005: Skip review for small fixes\n- Date: 2026-13-01\n- Decision: Small fixes land without review.\n- Owner: agent-a\n- Reversible: maybe\n' >> ../decisions.md
show py -m govkit.decision_log ../decisions.md
echo "### 8. Reviewer landing"; echo
git push -q origin HEAD:agent-a/changes 2>/dev/null
show py -m govkit.land --repo example-org/demo --pr 3 --head agent-a/changes --approvals ../approvals.json
printf '[{"repo": "example-org/demo", "pr": 3, "approved_by": "repo-owner", "approved_at": "2026-12-09T15:00:00Z"}]\n' > ../approvals.json
show py -m govkit.land --repo example-org/demo --pr 3 --head agent-a/changes --approvals ../approvals.json
