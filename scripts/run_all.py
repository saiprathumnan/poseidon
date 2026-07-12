"""
Launch POSEIDON's FastAPI backend and Streamlit frontend together.
Usage:  python scripts/run_all.py
Stop with Ctrl+C (kills both processes).
"""

import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    backend = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=ROOT,
    )
    time.sleep(2)  # give FastAPI a head start before Streamlit's first request
    frontend = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app/streamlit_app.py", "--server.headless", "true"],
        cwd=ROOT,
    )

    def shutdown(*_):
        print("\nShutting down POSEIDON...")
        frontend.terminate()
        backend.terminate()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    try:
        frontend.wait()
    finally:
        shutdown()


if __name__ == "__main__":
    main()
