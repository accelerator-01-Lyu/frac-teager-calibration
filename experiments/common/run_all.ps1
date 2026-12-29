# Run all Phase 0 unit tests (one command).
# Usage:  powershell -ExecutionPolicy Bypass -File experiments\common\run_all.ps1
$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent (Split-Path -Parent $scriptDir)
Write-Host "Root: $root"
python (Join-Path $root "experiments\common\unit_tests.py")
exit $LASTEXITCODE
