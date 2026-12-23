import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from werkzeug.serving import make_server

APP_NAME = "Kitchen Inventory Expert"


def user_data_path():
    if sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        root = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return root / "KitchenInventoryExpert"


def select_port():
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind(("127.0.0.1", 5000))
        probe.close()
        return 5000
    except OSError:
        probe.close()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        return port


def start_server():
    data_dir = user_data_path()
    data_dir.mkdir(parents=True, exist_ok=True)
    os.environ["FLASK_INSTANCE_PATH"] = str(data_dir)
    os.environ["FLASK_MIGRATIONS_DIR"] = str(Path(__file__).resolve().parent / "migrations")
    os.environ["DATABASE_URL"] = f"sqlite:///{(data_dir / 'kitchen_inventory_prod.sqlite3').as_posix()}"

    from app import create_app
    from flask_migrate import upgrade

    app = create_app("production")
    with app.app_context():
        upgrade(directory=os.environ["FLASK_MIGRATIONS_DIR"])

    port = select_port()
    server = make_server("127.0.0.1", port, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}/"
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1):
                return server, thread, url
        except OSError:
            time.sleep(.1)
    server.shutdown()
    server.server_close()
    raise RuntimeError("Kitchen Inventory Expert server did not become ready")


def stop_server(state):
    server, thread, _ = state
    if thread.is_alive():
        server.shutdown()
        thread.join(timeout=3)
    server.server_close()


def main():
    state = start_server()
    try:
        import webview
        window = webview.create_window(APP_NAME, state[2], width=1280, height=820, min_size=(900, 620))
        window.events.closed += lambda: stop_server(state)
        webview.start(debug=False)
        stop_server(state)
    except Exception:
        webbrowser.open(state[2])
        try:
            import tkinter as tk
            root = tk.Tk(); root.title(APP_NAME); root.geometry("360x130")
            tk.Label(root, text="Kitchen Inventory Expert is open in your browser.", wraplength=320).pack(padx=16, pady=(20, 12))
            tk.Button(root, text="Close local server", command=root.destroy).pack()
            root.mainloop()
        finally:
            stop_server(state)


if __name__ == "__main__":
    main()
