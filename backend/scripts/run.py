"""Update the database, then run the API and the website until Ctrl+C. Used by start.cmd."""
import os
import shutil
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
FRONTEND = BACKEND.parent / "frontend"
SITE = "http://localhost:5173"
API_PORT = int(os.environ.get("SECUREFDR_API_PORT", "8000"))


def listening(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def main() -> int:
    for port in (API_PORT, 5173):
        if listening(port):
            print(f"Port {port} is already in use. Press Ctrl+C in the other SecureFDR terminal and try again.")
            return 1
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    if subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env,
                      capture_output=True).returncode:
        print("Cannot prepare the database. Check that PostgreSQL is running and scripts/create_db.py has been run.")
        return 1
    children = [
        subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(API_PORT), "--no-proxy-headers",
                          "--no-server-header", "--log-level", "warning"], cwd=BACKEND, env=env),
        subprocess.Popen([shutil.which("node"), "node_modules/vite/bin/vite.js", "--logLevel", "warn",
                          "--host", "127.0.0.1"], cwd=FRONTEND,
                         env={**env, "API_URL": f"http://127.0.0.1:{API_PORT}"}),
    ]
    try:
        deadline = time.monotonic() + 60
        while not (listening(API_PORT) and listening(5173)):
            if any(c.poll() is not None for c in children) or time.monotonic() > deadline:
                print("A part of SecureFDR stopped while starting.")
                return 1
            time.sleep(0.3)
        print(f"\nSecureFDR is running: {SITE}\nKeep this window open. Press Ctrl+C to stop.", flush=True)
        if not os.environ.get("SECUREFDR_NO_BROWSER"):
            webbrowser.open(SITE)
        while all(c.poll() is None for c in children):
            time.sleep(0.5)
        print("A part of SecureFDR stopped.")
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        for c in children:
            if c.poll() is None:
                c.terminate()


if __name__ == "__main__":
    sys.exit(main())
