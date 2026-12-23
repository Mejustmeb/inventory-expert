$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }

& $py -m pytest tests -v
if ($LASTEXITCODE -ne 0) { throw "pytest failed" }

& $py -m flask --app run.py db current
& $py -m flask --app run.py db heads

Write-Host "ALL_CHECKS: PASS"
