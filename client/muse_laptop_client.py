#!/usr/bin/env python3
"""
Muse Laptop Bridge - client.

Used from the Muse machine to drive the laptop GUI agent.
Coordinates are normalized 0..1000 across the screen by default, matching
how vision models report positions in a screenshot.

Environment:
  MUSE_LAPTOP_URL     e.g. http://100.x.y.z:8765
  MUSE_LAPTOP_TOKEN   bearer token shared with the agent

Examples:
  ./muse_laptop_client.py status
  ./muse_laptop_client.py screenshot screen.png
  ./muse_laptop_client.py click 500 420
  ./muse_laptop_client.py type "hello from Muse"
  ./muse_laptop_client.py hotkey ctrl l
  ./muse_laptop_client.py scroll -6 --x 500 --y 500
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from typing import Any


class LaptopClient:
    """Small library API so agent code can import and drive the laptop."""

    def __init__(self, base_url: str | None = None, token: str | None = None):
        self.base_url = (base_url or os.environ.get("MUSE_LAPTOP_URL", "")).rstrip("/")
        self.token = token or os.environ.get("MUSE_LAPTOP_TOKEN", "")
        if not self.base_url:
            raise SystemExit("Set MUSE_LAPTOP_URL, e.g. http://100.x.y.z:8765")
        if not self.token:
            raise SystemExit("Set MUSE_LAPTOP_TOKEN to the agent token")

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None):
        data = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(
            self.base_url + path,
            data=data,
            method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
            },
        )
        # The agent lives on a private Tailscale address (or an SSH tunnel
        # to it), so bypass any HTTP(S)_PROXY from the environment by
        # default. Set MUSE_LAPTOP_USE_PROXY=1 to use the proxy instead.
        if os.environ.get("MUSE_LAPTOP_USE_PROXY") == "1":
            opener = urllib.request.build_opener()
        else:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=30) as response:
            return response.status, response.headers, response.read()

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        _, _, body = self._request("POST", path, payload)
        return json.loads(body.decode())

    def status(self) -> dict[str, Any]:
        _, _, body = self._request("GET", "/health")
        return json.loads(body.decode())

    def screenshot(self, out_path: str, max_width: int = 1600, fmt: str = "png",
                   region: str | None = None) -> dict:
        query = f"/screenshot?max_width={max_width}&format={fmt}"
        if region:
            query += f"&region={region}"
        _, headers, body = self._request("GET", query)
        with open(out_path, "wb") as handle:
            handle.write(body)
        return {
            "path": out_path,
            "bytes": len(body),
            "screen": [headers.get("X-Screen-Width"), headers.get("X-Screen-Height")],
            "image": [headers.get("X-Image-Width"), headers.get("X-Image-Height")],
        }

    def move(self, x: float, y: float) -> dict:
        return self._post("/mouse/move", {"x": x, "y": y})

    def click(self, x: float, y: float, button: str = "left", clicks: int = 1) -> dict:
        return self._post(
            "/mouse/click", {"x": x, "y": y, "button": button, "clicks": clicks}
        )

    def drag(self, from_x: float, from_y: float, to_x: float, to_y: float) -> dict:
        return self._post(
            "/mouse/drag",
            {"from_x": from_x, "from_y": from_y, "to_x": to_x, "to_y": to_y},
        )

    def scroll(self, amount: int, x: float | None = None, y: float | None = None) -> dict:
        payload: dict[str, Any] = {"amount": amount}
        if x is not None and y is not None:
            payload.update({"x": x, "y": y})
        return self._post("/mouse/scroll", payload)

    def type(self, text: str) -> dict:
        return self._post("/keyboard/type", {"text": text})

    def press(self, key: str) -> dict:
        return self._post("/keyboard/press", {"key": key})

    def hotkey(self, *keys: str) -> dict:
        return self._post("/keyboard/hotkey", {"keys": list(keys)})

    def wait(self, seconds: float) -> dict:
        return self._post("/wait", {"seconds": seconds})

    def position(self) -> dict:
        _, _, body = self._request("GET", "/mouse/position")
        return json.loads(body.decode())

    def windows(self) -> dict:
        _, _, body = self._request("GET", "/windows")
        return json.loads(body.decode())

    def clipboard_get(self) -> dict:
        _, _, body = self._request("GET", "/clipboard")
        return json.loads(body.decode())

    def clipboard_set(self, text: str) -> dict:
        return self._post("/clipboard", {"text": text})

    def open_app(self, app: str) -> dict:
        return self._post("/app/open", {"app": app})

    def batch(self, actions: list[dict]) -> dict:
        return self._post("/batch", {"actions": actions})

    def window(self, action: str, title: str | None = None) -> dict:
        return self._post(f"/window/{action}", {"title": title} if title else {})

    def desktop(self, action: str) -> dict:
        return self._post(f"/desktop/{action.replace('_', '-')}", {})

    def task(self, agent: str, title: str, step: str = "") -> dict:
        return self._post("/task", {"agent": agent, "title": title, "step": step})

    def approval(self, title: str, detail: str = "", timeout: float = 60) -> dict:
        return self._post("/approval", {"title": title, "detail": detail,
                                        "timeout": timeout})

    def pause(self) -> dict:
        return self._post("/pause", {})

    def resume(self) -> dict:
        return self._post("/resume", {})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Drive the Muse Laptop Bridge GUI agent")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status")
    shot = sub.add_parser("screenshot")
    shot.add_argument("out")
    shot.add_argument("--max-width", type=int, default=1600)
    shot.add_argument("--format", choices=["png", "jpeg"], default="png")
    shot.add_argument("--region", help="left,top,width,height in pixels")

    for name in ("move", "click"):
        cmd = sub.add_parser(name)
        cmd.add_argument("x", type=float)
        cmd.add_argument("y", type=float)
        if name == "click":
            cmd.add_argument("--button", choices=["left", "right", "middle"], default="left")
            cmd.add_argument("--clicks", type=int, default=1)

    drag = sub.add_parser("drag")
    for arg in ("from_x", "from_y", "to_x", "to_y"):
        drag.add_argument(arg, type=float)

    scroll = sub.add_parser("scroll")
    scroll.add_argument("amount", type=int)
    scroll.add_argument("--x", type=float)
    scroll.add_argument("--y", type=float)

    type_cmd = sub.add_parser("type")
    type_cmd.add_argument("text")

    press = sub.add_parser("press")
    press.add_argument("key")

    hotkey = sub.add_parser("hotkey")
    hotkey.add_argument("keys", nargs="+")

    wait = sub.add_parser("wait")
    wait.add_argument("seconds", type=float)

    sub.add_parser("pause")
    sub.add_parser("resume")
    sub.add_parser("position")
    sub.add_parser("windows")
    clip = sub.add_parser("clipboard")
    clip.add_argument("text", nargs="?", help="omit to read, provide to set")
    open_cmd = sub.add_parser("open")
    open_cmd.add_argument("app", help="plain app name, e.g. notepad or calc.exe")
    for name in ("focus", "close-app", "minimize", "maximize", "restore"):
        cmd = sub.add_parser(name)
        cmd.add_argument("title", nargs="?", help="window title (partial ok); omit = active window")
    for name in ("desktop", "start-menu", "task-view", "desktop-folder",
                 "new-desktop", "close-desktop", "next-desktop", "prev-desktop"):
        sub.add_parser(name)
    task = sub.add_parser("task")
    task.add_argument("agent"); task.add_argument("title")
    task.add_argument("step", nargs="?", default="")
    approval = sub.add_parser("approval")
    approval.add_argument("title"); approval.add_argument("detail", nargs="?", default="")
    batch = sub.add_parser("batch")
    batch.add_argument("json_file", help="JSON file: list of actions, or - for stdin")

    args = parser.parse_args(argv)
    client = LaptopClient()

    try:
        if args.command == "status":
            result = client.status()
        elif args.command == "screenshot":
            result = client.screenshot(args.out, args.max_width, args.format, args.region)
        elif args.command == "move":
            result = client.move(args.x, args.y)
        elif args.command == "click":
            result = client.click(args.x, args.y, args.button, args.clicks)
        elif args.command == "drag":
            result = client.drag(args.from_x, args.from_y, args.to_x, args.to_y)
        elif args.command == "scroll":
            result = client.scroll(args.amount, args.x, args.y)
        elif args.command == "type":
            result = client.type(args.text)
        elif args.command == "press":
            result = client.press(args.key)
        elif args.command == "hotkey":
            result = client.hotkey(*args.keys)
        elif args.command == "wait":
            result = client.wait(args.seconds)
        elif args.command == "pause":
            result = client.pause()
        elif args.command == "resume":
            result = client.resume()
        elif args.command == "position":
            result = client.position()
        elif args.command == "windows":
            result = client.windows()
        elif args.command == "clipboard":
            result = client.clipboard_set(args.text) if args.text else client.clipboard_get()
        elif args.command == "task":
            result = client.task(args.agent, args.title, args.step)
        elif args.command == "approval":
            result = client.approval(args.title, args.detail)
        elif args.command == "open":
            result = client.open_app(args.app)
        elif args.command in ("focus", "close-app", "minimize", "maximize", "restore"):
            action = "close" if args.command == "close-app" else args.command
            result = client.window(action, args.title)
        elif args.command in ("desktop", "start-menu", "task-view", "desktop-folder",
                              "new-desktop", "close-desktop", "next-desktop", "prev-desktop"):
            action = {"desktop": "show", "desktop-folder": "open_folder"}.get(
                args.command, args.command.replace("-", "_"))
            result = client.desktop(action)
        else:  # batch
            raw = sys.stdin.read() if args.json_file == "-" else open(args.json_file).read()
            actions = json.loads(raw)
            if isinstance(actions, dict):
                actions = actions["actions"]
            result = client.batch(actions)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
