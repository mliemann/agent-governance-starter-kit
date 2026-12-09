# PowerShell equivalent of hooks/pre-push, for running the gate by hand on
# Windows without Git Bash. Git itself runs the sh hook.
# Example: "refs/heads/feat abc... refs/heads/feat 000..." | ./hooks/pre-push.ps1
$root = git rev-parse --show-toplevel
Set-Location $root
$input | python -m govkit.pre_push @args
exit $LASTEXITCODE
