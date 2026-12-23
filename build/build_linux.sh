#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
cd "$ROOT"
python3 -m venv .venv-desktop
.venv-desktop/bin/python -m pip install -r requirements-desktop.txt
.venv-desktop/bin/python -m PyInstaller --noconfirm --clean --onedir --name KitchenInventoryExpert --windowed --add-data 'app/templates:app/templates' --add-data 'app/static:app/static' --add-data 'migrations:migrations' desktop_app.py
