# Kitchen Inventory Expert

A local-first demo for organizing one kitchen zone. It supports accounts, a one-kitchen/one-zone cap, countable items, pantry fill levels, reorder flags, photo-backed Layout Alpha, CSV/JSON exports, and ZIP backup/restore.

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python run.py
```

Open `http://127.0.0.1:5000`.

## Test

```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```

## Desktop

```powershell
pip install -r requirements-desktop.txt
python desktop_app.py
```

## Demo limits / roadmap

- 1 account-owned kitchen
- 1 drawer, pantry, or counter zone
- Manual shelf/drawer layout editing and reload-safe Layout Alpha
- Future addons: vision item auto-add, arrangement ideas, learned label recognition

## GitHub push

```bash
git init
git add .
git commit -m "feat: add Kitchen Inventory Expert demo"
git remote add origin <your-github-url>
git push -u origin main
```

Never commit `.env`, `.flaskenv`, `*.sqlite3`, `instance/`, virtual environments, backups, or generated build output.
