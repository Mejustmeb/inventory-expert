$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = Join-Path $root ".venv\Scripts\python.exe"
& $python -m pip install -r requirements-desktop.txt
& $python -m PyInstaller --noconfirm --clean --onedir --windowed --name KitchenInventoryExpert desktop_app.py --add-data "app/templates;app/templates" --add-data "app/static;app/static" --add-data "migrations;migrations"
