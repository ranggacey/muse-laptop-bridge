#!/usr/bin/env python3
"""
Muse Laptop Bridge - GUI agent.

Runs in the laptop owner's interactive desktop session and exposes a small,
authenticated HTTP API over Tailscale so an AI agent (Muse) can:
  - take screenshots,
  - move / click / drag the mouse and scroll,
  - type text and press hotkeys.

This is the "computer use" half of the bridge: Muse sees the screen as an
image, decides coordinates, acts, then screenshots again - the same loop a
browser agent uses on web pages, applied to the whole desktop.

Safety defaults:
  - Bearer token required (min. 24 chars), compared in constant time.
  - Binds to 127.0.0.1 unless told otherwise; refuses public binds unless
    --allow-public-bind is passed explicitly. Intended bind: the laptop's
    Tailscale IP (100.x.y.z), firewalled to 100.64.0.0/10.
  - Visible console window; Ctrl+C stops it. POST /pause freezes actions.
  - PyAutoGUI failsafe stays ON: slam the mouse to a screen corner to abort.
  - Audit log records actions, never typed text or clipboard contents.
  - Clipboard endpoints are disabled unless --enable-clipboard is passed.

Run it in the interactive user session (double-click / terminal), NOT as a
Windows service: services live in Session 0 and cannot see or control the
desktop.
"""

from __future__ import annotations

import argparse
import base64
import hmac
import io
import ipaddress
import json
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

MAX_BODY_BYTES = 64 * 1024
MAX_TYPE_CHARS = 10_000
VERSION = "1.8.0"
APP_RE = re.compile(r"^[A-Za-z0-9 ._\-]{1,64}(\.exe)?$")
KEY_RE = re.compile(r"^[a-z0-9_+\- ]{1,24}$")

# 1x1 transparent PNG, used by the dry-run backend.
_DRY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII="
)


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def to_pixel(x: float, y: float, width: int, height: int, space: str) -> tuple[int, int]:
    """Convert client coordinates to screen pixels.

    space="normalized": x/y in 0..1000 across the screen (model-friendly,
    resolution independent). space="pixel": raw pixels.
    """
    if space == "normalized":
        px = clamp(float(x), 0, 1000) / 1000 * (width - 1)
        py = clamp(float(y), 0, 1000) / 1000 * (height - 1)
    elif space == "pixel":
        px = clamp(float(x), 0, width - 1)
        py = clamp(float(y), 0, height - 1)
    else:
        raise ValueError("coordinate_space must be 'normalized' or 'pixel'")
    return int(round(px)), int(round(py))


class DryRunBackend:
    """No-op backend for tests and demos. Records every action."""

    def __init__(self, width: int = 1920, height: int = 1080):
        self.width = width
        self.height = height
        self.actions: list[dict[str, Any]] = []

    def screen_size(self) -> tuple[int, int]:
        return self.width, self.height

    def screenshot(self, max_width: int, fmt: str, region=None) -> tuple[bytes, int, int]:
        self.actions.append({"action": "screenshot", "max_width": max_width, "format": fmt})
        return _DRY_PNG, 1, 1

    def move(self, x: int, y: int, duration: float) -> None:
        self.actions.append({"action": "move", "x": x, "y": y, "duration": duration})

    def click(self, x: int, y: int, button: str, clicks: int) -> None:
        self.actions.append(
            {"action": "click", "x": x, "y": y, "button": button, "clicks": clicks}
        )

    def drag(self, x1: int, y1: int, x2: int, y2: int, duration: float) -> None:
        self.actions.append(
            {"action": "drag", "from": [x1, y1], "to": [x2, y2], "duration": duration}
        )

    def scroll(self, amount: int, x: int | None, y: int | None) -> None:
        self.actions.append({"action": "scroll", "amount": amount, "x": x, "y": y})

    def type_text(self, text: str, interval: float) -> None:
        # Record length only, mirroring the audit-log privacy rule.
        self.actions.append({"action": "type", "chars": len(text), "interval": interval})

    def press(self, key: str) -> None:
        self.actions.append({"action": "press", "key": key})

    def hotkey(self, keys: list[str]) -> None:
        self.actions.append({"action": "hotkey", "keys": keys})

    def position(self) -> tuple[int, int]:
        return self.width // 2, self.height // 2

    def windows(self) -> list[dict[str, Any]]:
        return [{"title": "Dry Run Window", "active": True,
                 "left": 0, "top": 0, "width": self.width, "height": self.height}]

    def clipboard_get(self) -> str:
        return getattr(self, "_clipboard", "")

    def clipboard_set(self, text: str) -> None:
        self._clipboard = text
        self.actions.append({"action": "clipboard_set", "chars": len(text)})

    def open_app(self, app: str) -> None:
        self.actions.append({"action": "open_app", "app": app})

    def window_action(self, action: str, title: str | None) -> str:
        self.actions.append({"action": f"window_{action}", "title": title})
        return title or "Dry Run Window"

    def desktop(self, action: str) -> None:
        self.actions.append({"action": f"desktop_{action}"})


class PyAutoGuiBackend:
    """Real desktop backend (Windows/macOS/Linux) via PyAutoGUI + mss."""

    def __init__(self) -> None:
        try:
            import pyautogui  # type: ignore
        except ImportError as exc:  # pragma: no cover - depends on laptop
            raise SystemExit(
                "pyautogui is not installed. Run: pip install -r requirements-agent.txt"
            ) from exc
        pyautogui.FAILSAFE = True  # mouse to a corner aborts the action
        pyautogui.PAUSE = 0.05
        self.gui = pyautogui

    def screen_size(self) -> tuple[int, int]:
        size = self.gui.size()
        return int(size.width), int(size.height)

    def screenshot(self, max_width: int, fmt: str, region=None) -> tuple[bytes, int, int]:
        try:
            import mss  # type: ignore
            from PIL import Image  # type: ignore
        except ImportError as exc:  # pragma: no cover
            raise SystemExit(
                "mss/Pillow not installed. Run: pip install -r requirements-agent.txt"
            ) from exc
        with getattr(mss, 'MSS', mss.mss)() as sct:
            if region:
                left, top, width, height = region
                shot = sct.grab({"left": left, "top": top, "width": width, "height": height})
            else:
                shot = sct.grab(sct.monitors[1])  # primary monitor
            image = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        if image.width > max_width:
            ratio = max_width / image.width
            image = image.resize((max_width, int(image.height * ratio)))
        buffer = io.BytesIO()
        if fmt == "jpeg":
            image.save(buffer, format="JPEG", quality=80)
        else:
            image.save(buffer, format="PNG", optimize=True)
        return buffer.getvalue(), image.width, image.height

    def move(self, x: int, y: int, duration: float) -> None:
        self.gui.moveTo(x, y, duration=duration)

    def click(self, x: int, y: int, button: str, clicks: int) -> None:
        self.gui.click(x=x, y=y, button=button, clicks=clicks, interval=0.12)

    def drag(self, x1: int, y1: int, x2: int, y2: int, duration: float) -> None:
        self.gui.moveTo(x1, y1)
        self.gui.dragTo(x2, y2, duration=duration, button="left")

    def scroll(self, amount: int, x: int | None, y: int | None) -> None:
        if x is not None and y is not None:
            self.gui.moveTo(x, y)
        self.gui.scroll(amount)

    def type_text(self, text: str, interval: float) -> None:
        # write() handles ASCII fast; fall back to clipboard-free typewrite
        # semantics by sending unicode via press for anything else is complex,
        # so use pyautogui.write for ASCII and warn through the API otherwise.
        if all(ord(ch) < 128 for ch in text):
            self.gui.write(text, interval=interval)
        else:
            import pyperclip  # type: ignore

            previous = None
            try:
                previous = pyperclip.paste()
            except Exception:
                pass
            pyperclip.copy(text)
            self.gui.hotkey("ctrl", "v")
            if previous is not None:
                time.sleep(0.15)
                pyperclip.copy(previous)

    def press(self, key: str) -> None:
        self.gui.press(key)

    def hotkey(self, keys: list[str]) -> None:
        self.gui.hotkey(*keys)

    def position(self) -> tuple[int, int]:
        pos = self.gui.position()
        return int(pos.x), int(pos.y)

    def windows(self) -> list[dict[str, Any]]:
        try:
            import pygetwindow as gw  # type: ignore
        except ImportError:
            return []
        active = gw.getActiveWindow()
        out = []
        for win in gw.getAllWindows():
            title = (win.title or "").strip()
            if not title or win.width <= 0 or win.height <= 0:
                continue
            out.append({
                "title": title,
                "active": bool(active and win._hWnd == active._hWnd),
                "left": int(win.left), "top": int(win.top),
                "width": int(win.width), "height": int(win.height),
                "minimized": bool(win.isMinimized),
            })
        out.sort(key=lambda w: not w["active"])
        return out[:50]

    def clipboard_get(self) -> str:
        import pyperclip  # type: ignore
        return pyperclip.paste() or ""

    def clipboard_set(self, text: str) -> None:
        import pyperclip  # type: ignore
        pyperclip.copy(text)

    def open_app(self, app: str) -> None:
        import subprocess
        # Plain app names / .exe only (validated by APP_RE): no shell, no paths.
        subprocess.Popen([app], shell=False)

    def _find_window(self, title: str | None):
        import pygetwindow as gw  # type: ignore
        if not title:
            win = gw.getActiveWindow()
            if win is None:
                raise ValueError("no active window")
            return win
        needle = title.lower()
        matches = [w for w in gw.getAllWindows()
                   if needle in (w.title or "").lower() and w.width > 0]
        if not matches:
            raise ValueError(f"no window matching title: {title!r}")
        # Prefer exact, then shortest title (closest match).
        matches.sort(key=lambda w: (w.title.lower() != needle, len(w.title)))
        return matches[0]

    def window_action(self, action: str, title: str | None) -> str:
        win = self._find_window(title)
        if action == "focus":
            if win.isMinimized:
                win.restore()
            win.activate()
        elif action == "close":
            win.close()
        elif action == "minimize":
            win.minimize()
        elif action == "maximize":
            win.maximize()
        elif action == "restore":
            win.restore()
        else:
            raise ValueError(f"unknown window action: {action}")
        return win.title

    def desktop(self, action: str) -> None:
        import subprocess
        if action == "show":
            self.gui.hotkey("winleft", "d")       # show / hide desktop
        elif action == "start_menu":
            self.gui.press("winleft")              # Start menu
        elif action == "task_view":
            self.gui.hotkey("winleft", "tab")      # Task View (all windows/desktops)
        elif action == "open_folder":
            subprocess.Popen(["explorer.exe", "shell:Desktop"], shell=False)
        elif action == "new_desktop":
            self.gui.hotkey("winleft", "ctrl", "d")
        elif action == "close_desktop":
            self.gui.hotkey("winleft", "ctrl", "f4")
        elif action == "next_desktop":
            self.gui.hotkey("winleft", "ctrl", "right")
        elif action == "prev_desktop":
            self.gui.hotkey("winleft", "ctrl", "left")
        else:
            raise ValueError(f"unknown desktop action: {action}")


class AgentState:
    def __init__(self, backend: Any, token: str, audit_log: Path | None,
                 enable_clipboard: bool = False):
        self.backend = backend
        self.token = token
        self.audit_log = audit_log
        self.enable_clipboard = enable_clipboard
        self.paused = False
        self.listeners: list = []  # GUI app subscribes to audit events
        self.task: dict = {}  # who is driving, what task, current step
        self.approvals: dict = {}  # id -> {title, detail, event, decision}
        self.ui_events: list = []  # GUI polls: "show" / "hide"
        self.lock = threading.Lock()
        self.started_at = time.time()

    def audit(self, action: str, detail: dict[str, Any]) -> None:
        for listener in list(self.listeners):
            try:
                listener(action, detail)
            except Exception:
                pass  # a broken GUI listener must never break control
        if not self.audit_log:
            return
        entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "action": action, **detail}
        try:
            with self.audit_log.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry) + "\n")
        except OSError:
            pass  # auditing must never break control


def validate_key(key: Any) -> str:
    if not isinstance(key, str) or not KEY_RE.match(key.lower()):
        raise ValueError(f"invalid key name: {key!r}")
    return key.lower()


def make_handler(state: AgentState):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"MuseLaptopBridge/{VERSION}"
        protocol_version = "HTTP/1.1"

        # -- helpers -----------------------------------------------------
        def log_message(self, fmt: str, *args: Any) -> None:
            sys.stderr.write("[agent] %s - %s\n" % (self.address_string(), fmt % args))

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self) -> bool:
            header = self.headers.get("Authorization", "")
            expected = f"Bearer {state.token}"
            return hmac.compare_digest(header, expected)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY_BYTES:
                raise ValueError("request body too large")
            raw = self.rfile.read(length) if length else b"{}"
            data = json.loads(raw.decode("utf-8") or "{}")
            if not isinstance(data, dict):
                raise ValueError("JSON object expected")
            return data

        def _coords(self, data: dict[str, Any], x_key: str = "x", y_key: str = "y"):
            width, height = state.backend.screen_size()
            space = data.get("coordinate_space", "normalized")
            return to_pixel(data[x_key], data[y_key], width, height, space)

        # -- routing -----------------------------------------------------
        def do_GET(self) -> None:  # noqa: N802 (http.server API)
            if not self._authorized():
                return self._send_json(401, {"error": "unauthorized"})
            path = self.path.split("?", 1)[0]
            try:
                if path == "/health":
                    width, height = state.backend.screen_size()
                    return self._send_json(200, {
                        "ok": True,
                        "version": VERSION,
                        "capabilities": ["screenshot", "screenshot_region", "mouse",
                                         "keyboard", "batch", "windows", "position",
                                         "open_app", "window_control", "desktop", "gui_app", "task_status", "approval"]
                        + (["clipboard"] if state.enable_clipboard else []),
                        "paused": state.paused,
                    "task": state.task,
                        "screen": {"width": width, "height": height},
                        "uptime_seconds": int(time.time() - state.started_at),
                    })
                if path == "/screenshot":
                    return self._screenshot()
                if path == "/mouse/position":
                    x, y = state.backend.position()
                    width, height = state.backend.screen_size()
                    return self._send_json(200, {
                        "ok": True, "x": x, "y": y,
                        "normalized": {"x": round(x / max(width - 1, 1) * 1000),
                                       "y": round(y / max(height - 1, 1) * 1000)}})
                if path == "/windows":
                    return self._send_json(200, {"ok": True, "windows": state.backend.windows()})
                if path == "/clipboard":
                    if not state.enable_clipboard:
                        return self._send_json(403, {"error": "clipboard disabled; start agent with --enable-clipboard"})
                    text = state.backend.clipboard_get()
                    state.audit("clipboard_get", {"chars": len(text)})
                    return self._send_json(200, {"ok": True, "text": text})
                return self._send_json(404, {"error": "not found"})
            except Exception as exc:  # keep the agent alive on bad input
                return self._send_json(400, {"error": str(exc)})

        def do_POST(self) -> None:  # noqa: N802
            if not self._authorized():
                return self._send_json(401, {"error": "unauthorized"})
            path = self.path.split("?", 1)[0]
            try:
                data = self._read_json()
                with state.lock:
                    return self._dispatch(path, data)
            except KeyError as exc:
                return self._send_json(400, {"error": f"missing field: {exc.args[0]}"})
            except Exception as exc:
                return self._send_json(400, {"error": str(exc)})

        def _screenshot(self) -> None:
            from urllib.parse import parse_qs, urlparse

            query = parse_qs(urlparse(self.path).query)
            max_width = int(clamp(int(query.get("max_width", ["1600"])[0]), 320, 3840))
            fmt = query.get("format", ["png"])[0].lower()
            if fmt not in ("png", "jpeg"):
                raise ValueError("format must be png or jpeg")
            region = None
            if "region" in query:
                parts = [int(v) for v in query["region"][0].split(",")]
                if len(parts) != 4:
                    raise ValueError("region must be left,top,width,height (pixels)")
                sw, sh = state.backend.screen_size()
                left = int(clamp(parts[0], 0, sw - 1)); top = int(clamp(parts[1], 0, sh - 1))
                region = (left, top, int(clamp(parts[2], 1, sw - left)),
                          int(clamp(parts[3], 1, sh - top)))
            image, img_w, img_h = state.backend.screenshot(max_width, fmt, region)
            width, height = state.backend.screen_size()
            state.audit("screenshot", {"format": fmt, "max_width": max_width})
            self.send_response(200)
            self.send_header("Content-Type", f"image/{fmt}")
            self.send_header("Content-Length", str(len(image)))
            self.send_header("X-Screen-Width", str(width))
            self.send_header("X-Screen-Height", str(height))
            self.send_header("X-Image-Width", str(img_w))
            self.send_header("X-Image-Height", str(img_h))
            self.end_headers()
            self.wfile.write(image)

        def _dispatch(self, path: str, data: dict[str, Any]) -> None:
            backend = state.backend

            if path == "/pause":
                state.paused = True
                state.audit("pause", {})
                return self._send_json(200, {"ok": True, "paused": True})
            if path == "/resume":
                state.paused = False
                state.audit("resume", {})
                return self._send_json(200, {"ok": True, "paused": False})
            if state.paused:
                return self._send_json(423, {"error": "agent paused by owner"})

            if path == "/mouse/move":
                x, y = self._coords(data)
                backend.move(x, y, float(clamp(data.get("duration", 0.2), 0, 3)))
                state.audit("move", {"x": x, "y": y})
            elif path == "/mouse/click":
                x, y = self._coords(data)
                button = data.get("button", "left")
                if button not in ("left", "right", "middle"):
                    raise ValueError("button must be left, right, or middle")
                clicks = int(clamp(int(data.get("clicks", 1)), 1, 3))
                backend.click(x, y, button, clicks)
                state.audit("click", {"x": x, "y": y, "button": button, "clicks": clicks})
            elif path == "/mouse/drag":
                x1, y1 = self._coords(data, "from_x", "from_y")
                x2, y2 = self._coords(data, "to_x", "to_y")
                backend.drag(x1, y1, x2, y2, float(clamp(data.get("duration", 0.6), 0, 5)))
                state.audit("drag", {"from": [x1, y1], "to": [x2, y2]})
            elif path == "/mouse/scroll":
                amount = int(clamp(int(data["amount"]), -100, 100))
                x = y = None
                if "x" in data and "y" in data:
                    x, y = self._coords(data)
                backend.scroll(amount, x, y)
                state.audit("scroll", {"amount": amount, "x": x, "y": y})
            elif path == "/keyboard/type":
                text = data["text"]
                if not isinstance(text, str) or len(text) > MAX_TYPE_CHARS:
                    raise ValueError(f"text must be a string up to {MAX_TYPE_CHARS} chars")
                backend.type_text(text, float(clamp(data.get("interval", 0.01), 0, 0.5)))
                state.audit("type", {"chars": len(text)})
            elif path == "/keyboard/press":
                key = validate_key(data["key"])
                backend.press(key)
                state.audit("press", {"key": key})
            elif path == "/keyboard/hotkey":
                keys = [validate_key(k) for k in data["keys"]]
                if not 1 <= len(keys) <= 5:
                    raise ValueError("hotkey needs 1-5 keys")
                backend.hotkey(keys)
                state.audit("hotkey", {"keys": keys})
            elif path == "/clipboard":
                if not state.enable_clipboard:
                    return self._send_json(403, {"error": "clipboard disabled; start agent with --enable-clipboard"})
                text = data["text"]
                if not isinstance(text, str) or len(text) > MAX_TYPE_CHARS:
                    raise ValueError(f"text must be a string up to {MAX_TYPE_CHARS} chars")
                backend.clipboard_set(text)
                state.audit("clipboard_set", {"chars": len(text)})
            elif path == "/app/open":
                app = data["app"]
                if not isinstance(app, str) or not APP_RE.match(app):
                    raise ValueError("app must be a plain app name or .exe, no paths or shell syntax")
                backend.open_app(app)
                state.audit("open_app", {"app": app})
            elif path.startswith("/window/"):
                action = path.rsplit("/", 1)[1]
                if action not in ("focus", "close", "minimize", "maximize", "restore"):
                    return self._send_json(404, {"error": "not found"})
                title = data.get("title")
                if title is not None and not isinstance(title, str):
                    raise ValueError("title must be a string")
                matched = backend.window_action(action, title)
                state.audit(f"window_{action}", {"title": matched})
                return self._send_json(200, {"ok": True, "window": matched})
            elif path.startswith("/desktop/"):
                action = path.rsplit("/", 1)[1].replace("-", "_")
                if action not in ("show", "start_menu", "task_view", "open_folder",
                                  "new_desktop", "close_desktop",
                                  "next_desktop", "prev_desktop"):
                    return self._send_json(404, {"error": "not found"})
                backend.desktop(action)
                state.audit(f"desktop_{action}", {})
            elif path in ("/ui/show", "/ui/hide"):
                state.ui_events.append(path.rsplit("/", 1)[1])
                return self._send_json(200, {"ok": True})
            elif path == "/task":
                state.task = {
                    "agent": str(data.get("agent", ""))[:60],
                    "title": str(data.get("title", ""))[:120],
                    "step": str(data.get("step", ""))[:160],
                }
                state.audit("task", state.task)
                return self._send_json(200, {"ok": True, "task": state.task})
            elif path == "/approval":
                import secrets as _secrets
                import threading as _threading
                title = str(data.get("title", "Approve action?"))[:120]
                detail = str(data.get("detail", ""))[:300]
                timeout = min(float(data.get("timeout", 60)), 300)
                approval_id = _secrets.token_hex(6)
                entry = {"title": title, "detail": detail,
                         "event": _threading.Event(), "decision": None}
                state.approvals[approval_id] = entry
                state.audit("approval_request", {"id": approval_id, "title": title})
                entry["event"].wait(timeout)
                decision = entry["decision"]
                state.approvals.pop(approval_id, None)
                state.audit("approval_decision",
                            {"id": approval_id, "decision": decision or "timeout"})
                return self._send_json(200, {"ok": True,
                                             "approved": decision is True,
                                             "decision": decision or "timeout"})
            elif path == "/batch":
                return self._batch(data)
            elif path == "/wait":
                seconds = float(clamp(float(data.get("seconds", 1)), 0, 30))
                time.sleep(seconds)
                state.audit("wait", {"seconds": seconds})
            else:
                return self._send_json(404, {"error": "not found"})

            return self._send_json(200, {"ok": True})

        def _batch(self, data: dict[str, Any]) -> None:
            """Run a sequence of actions in one request (fewer round trips).

            Body: {"actions": [{"action": "click", "x": 500, "y": 500},
                               {"action": "type", "text": "hi"}, ...]}
            Stops at the first failure and reports how many completed.
            """
            actions = data.get("actions")
            if not isinstance(actions, list) or not 1 <= len(actions) <= 50:
                raise ValueError("actions must be a list of 1-50 items")
            routes = {
                "move": "/mouse/move", "click": "/mouse/click",
                "drag": "/mouse/drag", "scroll": "/mouse/scroll",
                "type": "/keyboard/type", "press": "/keyboard/press",
                "hotkey": "/keyboard/hotkey", "wait": "/wait",
                "open_app": "/app/open",
                "focus": "/window/focus", "close": "/window/close",
                "minimize": "/window/minimize", "maximize": "/window/maximize",
                "restore": "/window/restore",
                "show_desktop": "/desktop/show", "start_menu": "/desktop/start-menu",
                "task_view": "/desktop/task-view",
            }
            done = 0
            for item in actions:
                if not isinstance(item, dict) or item.get("action") not in routes:
                    return self._send_json(400, {
                        "ok": False, "completed": done,
                        "error": f"unknown action: {item.get('action') if isinstance(item, dict) else item!r}"})
                payload = {k: v for k, v in item.items() if k != "action"}
                # Reuse single-action dispatch without its HTTP response by
                # capturing _send_json output.
                captured: dict[str, Any] = {}
                original = self._send_json
                self._send_json = lambda s, p: captured.update(status=s, payload=p)  # type: ignore
                try:
                    self._dispatch(routes[item["action"]], payload)
                finally:
                    self._send_json = original  # type: ignore
                if captured.get("status") != 200:
                    return self._send_json(captured.get("status", 400), {
                        "ok": False, "completed": done,
                        "error": captured.get("payload", {}).get("error", "action failed")})
                done += 1
            state.audit("batch", {"actions": done})
            return self._send_json(200, {"ok": True, "completed": done})

    return Handler


def is_tailscale_ip(host: str) -> bool:
    try:
        return ipaddress.ip_address(host) in ipaddress.ip_network("100.64.0.0/10")
    except ValueError:
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Muse Laptop Bridge GUI agent")
    parser.add_argument("--host", default=os.environ.get("MUSE_LAPTOP_BIND", "127.0.0.1"),
                        help="Bind address. Use the laptop Tailscale IP (100.x.y.z).")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--token", default=os.environ.get("MUSE_LAPTOP_TOKEN", ""),
                        help="Bearer token (or env MUSE_LAPTOP_TOKEN). Min 24 chars.")
    parser.add_argument("--token-file", help="Read the token from this file instead.")
    parser.add_argument("--audit-log", help="Append action audit entries (JSONL) here.")
    parser.add_argument("--enable-clipboard", action="store_true",
                        help="Enable clipboard get/set endpoints (off by default).")
    parser.add_argument("--dry-run", action="store_true",
                        help="Record actions instead of controlling the desktop.")
    parser.add_argument("--allow-public-bind", action="store_true",
                        help="Allow binding outside loopback/Tailscale. Not recommended.")
    args = parser.parse_args(argv)

    token = args.token
    if args.token_file:
        token = Path(args.token_file).read_text(encoding="utf-8").strip()
    if len(token) < 24:
        parser.error("token required, minimum 24 characters "
                     "(--token, --token-file, or MUSE_LAPTOP_TOKEN)")

    host = args.host
    loopback = host in ("127.0.0.1", "localhost", "::1")
    if not loopback and not is_tailscale_ip(host) and not args.allow_public_bind:
        parser.error(
            f"refusing to bind {host}: use 127.0.0.1 or the Tailscale IP, "
            "or pass --allow-public-bind if you really mean it"
        )

    backend = DryRunBackend() if args.dry_run else PyAutoGuiBackend()
    state = AgentState(
        backend=backend,
        token=token,
        audit_log=Path(args.audit_log) if args.audit_log else None,
        enable_clipboard=args.enable_clipboard,
    )
    server = ThreadingHTTPServer((host, args.port), make_handler(state))

    print("=" * 62)
    print(" Muse Laptop Bridge - GUI agent is RUNNING")
    print(f" Listening : http://{host}:{args.port}")
    print(f" Mode      : {'DRY RUN (no real control)' if args.dry_run else 'REAL desktop control'}")
    print(" Stop      : Ctrl+C in this window")
    print(" Failsafe  : slam mouse to a screen corner to abort an action")
    print("=" * 62)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped by owner.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
