#!/usr/bin/env python3
"""Muse Laptop Bridge desktop app entry point (PyInstaller target).

First run creates the token in %LOCALAPPDATA%\\MuseLaptopBridge, detects the
Tailscale IP, and starts the GUI agent. No console, no scripts.
"""
import os
import secrets
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # frozen layout
from muse_laptop_gui import main as gui_main  # noqa: E402


def state_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    path = Path(base) / "MuseLaptopBridge"
    path.mkdir(parents=True, exist_ok=True)
    return path


def ensure_token(path: Path) -> Path:
    token_file = path / "token.txt"
    if not token_file.exists():
        token_file.write_text(secrets.token_urlsafe(32), encoding="ascii")
    return token_file


def tailscale_ip() -> str:
    try:
        out = subprocess.run(["tailscale", "ip", "-4"], capture_output=True,
                             text=True, timeout=5)
        ip = out.stdout.strip().splitlines()[0].strip()
        if ip.startswith("100."):
            return ip
    except Exception:
        pass
    return "127.0.0.1"


if __name__ == "__main__":
    state = state_dir()
    raise SystemExit(gui_main([
        "--host", tailscale_ip(),
        "--port", "8765",
        "--token-file", str(ensure_token(state)),
        "--audit-log", str(state / "audit.jsonl"),
    ]))
