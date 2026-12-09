# PowerShell equivalent of hooks/pre-commit, for running the staged scan by hand.
$root = git rev-parse --show-toplevel
Set-Location $root
python -m govkit.privacy_scan --staged --require-terms
exit $LASTEXITCODE
