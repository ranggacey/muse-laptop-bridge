#!/usr/bin/env python3
"""
Muse Laptop Bridge - GUI app.

Same agent as muse_laptop_agent.py, but as a real desktop app instead of a
console window:

  - a floating status pill (always on top) showing what Muse is doing
    right now: "Screenshot", "Click 500,500", "Typing 42 chars", ...
  - a small activity log, pause/resume button, and token/docs shortcuts
  - a system-tray icon (if pystray is installed) to show/hide the pill,
    pause the agent, or quit
  - a brief ring flash at the click point so you can see where Muse clicked

Run:  python muse_laptop_gui.py --host 100.x.y.z --token-file token.txt
"""

from __future__ import annotations

import argparse
import os
import queue
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from muse_laptop_agent import (  # noqa: E402
    VERSION, AgentState, DryRunBackend, PyAutoGuiBackend,
    is_tailscale_ip, make_handler,
)

ACTION_LABELS = {
    "screenshot": "📸 Screenshot",
    "move": "🖱 Move mouse",
    "click": "👆 Click",
    "drag": "↔ Drag",
    "scroll": "🖱 Scroll",
    "type": "⌨ Typing",
    "press": "⌨ Key",
    "hotkey": "⌨ Hotkey",
    "wait": "⏳ Wait",
    "pause": "⏸ Paused by you",
    "resume": "▶ Resumed",
    "batch": "⚡ Batch actions",
    "open_app": "🚀 Open app",
    "clipboard_get": "📋 Clipboard read",
    "clipboard_set": "📋 Clipboard set",
    "task": "🎯 Task updated",
    "approval_request": "🛡 Asking permission",
    "approval_decision": "🛡 Permission decided",
}


def describe(action: str, detail: dict) -> str:
    label = ACTION_LABELS.get(action)
    if label is None:
        if action.startswith("window_"):
            label = f"🪟 Window {action[7:]}"
        elif action.startswith("desktop_"):
            label = f"🖥 Desktop {action[8:].replace('_', ' ')}"
        else:
            label = action
    bits = []
    if "x" in detail and "y" in detail:
        bits.append(f"{detail['x']},{detail['y']}")
    if action == "type" and "chars" in detail:
        bits.append(f"{detail['chars']} chars")
    if action in ("press",) and "key" in detail:
        bits.append(str(detail["key"]))
    if action == "hotkey" and "keys" in detail:
        bits.append("+".join(detail["keys"]))
    if action == "open_app" and "app" in detail:
        bits.append(str(detail["app"]))
    if action.startswith("window_") and detail.get("title"):
        bits.append(str(detail["title"])[:40])
    if action == "batch" and "actions" in detail:
        bits.append(f"{detail['actions']} actions")
    return label + (f" · {' '.join(bits)}" if bits else "")


def _icon_path(name: str) -> Path | None:
    """Hand-drawn icons in assets/icons (bundled by PyInstaller --add-data)."""
    here = Path(__file__).resolve()
    candidates = [
        here.parent.parent / "assets" / "icons" / f"{name}.png",
        here.parent / "assets" / "icons" / f"{name}.png",
        Path(getattr(sys, "_MEIPASS", "")) / "assets" / "icons" / f"{name}.png",
    ]
    for cand in candidates:
        if cand.exists():
            return cand
    return None


def _app_icon_path() -> Path | None:
    here = Path(__file__).resolve()
    for cand in (here.parent.parent / "assets" / "icon.png",
                 here.parent / "assets" / "icon.png",
                 Path(getattr(sys, "_MEIPASS", "")) / "assets" / "icon.png"):
        if cand.exists():
            return cand
    return None


class BridgeGui:
    """Tkinter overlay + optional tray, fed by agent audit events."""

    def __init__(self, state: AgentState, host: str, port: int, token_file: str | None):
        import tkinter as tk

        self.state = state
        self.host, self.port = host, port
        self.token_file = token_file
        self.events: queue.Queue[tuple[str, dict]] = queue.Queue()
        state.listeners.append(lambda a, d: self.events.put((a, d)))
        self._images = []  # keep PhotoImage refs alive

        BG, CARD, CARD2 = "#0d1119", "#151c2b", "#1a2336"
        TEXT, MUTED, TEAL, BLUE, RED = "#eef2f9", "#93a1ba", "#22c3a6", "#4f8cff", "#e5484d"
        self._colors = dict(bg=BG, card=CARD, text=TEXT, muted=MUTED, teal=TEAL)

        self.root = tk.Tk()
        self.root.title("Muse Laptop Bridge")
        self.root.attributes("-topmost", True)
        self.root.overrideredirect(True)
        self.root.configure(bg=BG, highlightbackground="#26314a", highlightthickness=1)
        width, height = 384, 528
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.root.geometry(f"{width}x{height}+{sw - width - 18}+{sh - height - 54}")

        def photo(name, size):
            path = _icon_path(name)
            if not path:
                return None
            try:
                from PIL import Image, ImageTk  # type: ignore
                img = ImageTk.PhotoImage(Image.open(path).resize((size, size)))
            except Exception:
                img = tk.PhotoImage(file=str(path)).subsample(max(1, 96 // size))
            self._images.append(img)
            return img

        self._photo = photo
        self._drag = (0, 0)

        # Header: hand-drawn app icon + name + live status dot
        header = tk.Frame(self.root, bg=BG)
        header.pack(fill="x", padx=16, pady=(14, 8))
        icon_path = _app_icon_path()
        if icon_path:
            try:
                from PIL import Image, ImageTk  # type: ignore
                avatar = ImageTk.PhotoImage(Image.open(icon_path).resize((46, 46)))
                self._images.append(avatar)
                tk.Label(header, image=avatar, bg=BG).pack(side="left", padx=(0, 12))
            except Exception:
                pass
        titles = tk.Frame(header, bg=BG)
        titles.pack(side="left")
        tk.Label(titles, text="Muse Laptop Bridge", fg=TEXT, bg=BG,
                 font=("Segoe UI", 13, "bold")).pack(anchor="w")
        sub = tk.Frame(titles, bg=BG)
        sub.pack(anchor="w")
        self.dot = tk.Canvas(sub, width=12, height=12, bg=BG, highlightthickness=0)
        self.dot.pack(side="left", pady=2)
        self._dot_id = self.dot.create_oval(2, 2, 10, 10, fill=TEAL, outline="")
        self.conn_label = tk.Label(sub, text=f"Connected · v{VERSION}", fg=MUTED,
                                   bg=BG, font=("Segoe UI", 9))
        self.conn_label.pack(side="left", padx=(5, 0))
        min_btn = tk.Button(header, image=photo("minimize", 18), text="—",
                            compound="center", command=self.root.withdraw,
                            relief="flat", bg=BG, fg=MUTED, bd=0,
                            activebackground=CARD, cursor="hand2")
        min_btn.pack(side="right", anchor="n")
        for widget in (header, titles):
            widget.bind("<ButtonPress-1>", self._drag_start)
            widget.bind("<B1-Motion>", self._drag_move)

        # Task card: who is driving, what, current step
        task_card = tk.Frame(self.root, bg=CARD, highlightbackground="#26314a",
                             highlightthickness=1)
        task_card.pack(fill="x", padx=16, pady=(2, 8))
        tk.Label(task_card, text="CURRENT TASK", fg=TEAL, bg=CARD,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=14, pady=(10, 2))
        self.task_label = tk.Label(task_card, text="No active task — Muse is idle",
                                   fg=TEXT, bg=CARD, font=("Segoe UI", 10),
                                   anchor="w", padx=14, wraplength=330, justify="left")
        self.task_label.pack(fill="x", pady=(0, 10))

        # Live action status
        self.status = tk.Label(self.root, text="Waiting for Muse…", fg=TEXT,
                               bg=CARD2, font=("Segoe UI", 12, "bold"),
                               anchor="w", padx=14, pady=12,
                               highlightbackground="#26314a", highlightthickness=1)
        self.status.pack(fill="x", padx=16, pady=(0, 8))

        # Activity log
        tk.Label(self.root, text="ACTIVITY", fg=MUTED, bg=BG,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=16)
        self.log = tk.Listbox(self.root, height=3, bg=BG, fg=MUTED,
                              relief="flat", font=("Consolas", 9), bd=0,
                              highlightthickness=0, selectbackground=CARD,
                              activestyle="none")
        self.log.pack(fill="both", expand=True, padx=16, pady=(2, 4))

        # Controls
        bar = tk.Frame(self.root, bg=BG)
        bar.pack(fill="x", padx=16, pady=(4, 16))

        def control(text, icon, bg, fg, command):
            btn = tk.Button(bar, text=f" {text}", image=photo(icon, 18),
                            compound="left", command=command, relief="flat",
                            bg=bg, fg=fg, bd=0, cursor="hand2",
                            activebackground=bg, activeforeground=fg,
                            font=("Segoe UI", 10, "bold"), padx=14, pady=8)
            btn.bind("<Enter>", lambda e: btn.config(bg="#2a3752" if bg == CARD else bg))
            btn.bind("<Leave>", lambda e: btn.config(bg=bg))
            return btn

        self.pause_btn = control("Pause", "pause", BLUE, "white", self._toggle_pause)
        self.pause_btn.pack(side="left", expand=True, fill="x")
        control("Stop", "stop", RED, "white", self._stop).pack(
            side="left", expand=True, fill="x", padx=(8, 0))
        control("Chat", "chat", TEAL, "#0b0e14", self._open_chat).pack(
            side="left", expand=True, fill="x", padx=(8, 0))

        self._ring = None
        self._pulse = False
        self.root.after(700, self._pulse_dot)
        self.root.after(120, self._poll)
        self._start_tray()

    def _pulse_dot(self):
        self._pulse = not self._pulse
        color = "#e5484d" if self.state.paused else ("#22c3a6" if self._pulse else "#157a66")
        try:
            self.dot.itemconfig(self._dot_id, fill=color)
            self.conn_label.config(
                text="Paused by you" if self.state.paused else f"Connected · v{VERSION}")
        except Exception:
            pass
        self.root.after(700, self._pulse_dot)

    # -- window dragging -------------------------------------------------
    def _drag_start(self, event):
        self._drag = (event.x, event.y)

    def _drag_move(self, event):
        x = self.root.winfo_x() + event.x - self._drag[0]
        y = self.root.winfo_y() + event.y - self._drag[1]
        self.root.geometry(f"+{x}+{y}")

    # -- actions ----------------------------------------------------------
    def _stop(self):
        self.state.paused = True
        self.pause_btn.config(text=" Resume", image=self._photo("play", 18))
        self.status.config(text="⏹ Stopped by you")

    def _open_chat(self):
        # Chat lives on the web (muse.ai) - the bridge just opens it.
        import webbrowser
        webbrowser.open("https://muse.ai")

    def _toggle_pause(self):
        self.state.paused = not self.state.paused
        self.pause_btn.config(
            text=" Resume" if self.state.paused else " Pause",
            image=self._photo("play" if self.state.paused else "pause", 18))
        self.status.config(text="⏸ Paused by you" if self.state.paused else "▶ Resumed")

    def _flash_ring(self, x: int, y: int):
        """Brief ring at the click point so the owner sees where Muse clicked."""
        import tkinter as tk
        if self._ring is not None:
            try:
                self._ring.destroy()
            except Exception:
                pass
        ring = tk.Toplevel(self.root)
        ring.overrideredirect(True)
        ring.attributes("-topmost", True)
        ring.attributes("-transparentcolor", "black")
        size = 46
        ring.geometry(f"{size}x{size}+{x - size // 2}+{y - size // 2}")
        canvas = tk.Canvas(ring, width=size, height=size, bg="black", highlightthickness=0)
        canvas.pack()
        canvas.create_oval(4, 4, size - 4, size - 4, outline="#22c3a6", width=3)
        self._ring = ring
        ring.after(450, ring.destroy)

    def _poll(self):
        task = self.state.task
        if task:
            who = task.get("agent") or "Muse"
            line = f"{who} · {task.get('title', '')}"
            if task.get("step"):
                line += f"\n{task['step']}"
            self.task_label.config(text=line)
        for approval_id, entry in list(self.state.approvals.items()):
            if not entry.get("shown"):
                entry["shown"] = True
                self._approval_popup(approval_id, entry)
        try:
            while True:
                action, detail = self.events.get_nowait()
                text = describe(action, detail)
                self.status.config(text=text)
                stamp = time.strftime("%H:%M:%S")
                self.log.insert(0, f"{stamp}  {text}")
                while self.log.size() > 30:
                    self.log.delete(self.log.size() - 1)
                if action == "click" and "x" in detail:
                    self._flash_ring(int(detail["x"]), int(detail["y"]))
                if action == "pause":
                    self.pause_btn.config(text=" Resume", image=self._photo("play", 18))
                if action == "resume":
                    self.pause_btn.config(text=" Pause", image=self._photo("pause", 18))
        except queue.Empty:
            pass
        self.root.after(120, self._poll)

    def _approval_popup(self, approval_id: str, entry: dict):
        import tkinter as tk
        popup = tk.Toplevel(self.root)
        popup.title("Muse asks permission")
        popup.attributes("-topmost", True)
        popup.configure(bg="#151c2b", highlightbackground="#22c3a6", highlightthickness=1)
        popup.geometry("400x260+{}+{}".format(
            self.root.winfo_screenwidth() - 440,
            self.root.winfo_screenheight() - 700))
        head = tk.Frame(popup, bg="#151c2b")
        head.pack(fill="x", padx=18, pady=(16, 4))
        shield = self._photo("shield", 40)
        if shield:
            tk.Label(head, image=shield, bg="#151c2b").pack(side="left", padx=(0, 12))
        titles = tk.Frame(head, bg="#151c2b")
        titles.pack(side="left")
        tk.Label(titles, text="Muse asks permission", fg="#22c3a6", bg="#151c2b",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        tk.Label(titles, text=entry["title"], fg="#eef2f9", bg="#151c2b",
                 font=("Segoe UI", 13, "bold"), wraplength=300,
                 justify="left").pack(anchor="w")
        if entry.get("detail"):
            tk.Label(popup, text=entry["detail"], fg="#93a1ba", bg="#151c2b",
                     font=("Segoe UI", 10), wraplength=360,
                     justify="left").pack(anchor="w", padx=18, pady=(6, 0))
        bar = tk.Frame(popup, bg="#151c2b")
        bar.pack(side="bottom", fill="x", padx=18, pady=16)

        def decide(value):
            entry["decision"] = value
            entry["event"].set()
            popup.destroy()

        tk.Button(bar, text=" Deny", image=self._photo("deny", 18), compound="left",
                  command=lambda: decide(False), relief="flat", bg="#e5484d",
                  fg="white", bd=0, cursor="hand2", activebackground="#c93a3f",
                  font=("Segoe UI", 11, "bold"), padx=20, pady=9).pack(
                      side="left", expand=True, fill="x")
        tk.Button(bar, text=" Approve", image=self._photo("check", 18), compound="left",
                  command=lambda: decide(True), relief="flat", bg="#22c3a6",
                  fg="#0b0e14", bd=0, cursor="hand2", activebackground="#1ba88c",
                  font=("Segoe UI", 11, "bold"), padx=20, pady=9).pack(
                      side="right", expand=True, fill="x", padx=(10, 0))
        popup.protocol("WM_DELETE_WINDOW", lambda: decide(False))
        popup.lift()
        popup.focus_force()

    # -- tray -------------------------------------------------------------
    def _start_tray(self):
        try:
            import pystray  # type: ignore
            from PIL import Image, ImageDraw  # type: ignore
        except ImportError:
            return  # tray is optional; the pill still works
        icon_file = _app_icon_path()
        if icon_file:
            image = Image.open(icon_file).resize((64, 64))
        else:
            image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            draw = ImageDraw.Draw(image)
            draw.ellipse((6, 6, 58, 58), fill=(34, 195, 166, 255))
            draw.ellipse((24, 24, 40, 40), fill=(11, 14, 20, 255))

        def show(icon, item):
            self.root.after(0, self.root.deiconify)

        def toggle_pause(icon, item):
            self.root.after(0, self._toggle_pause)

        def quit_app(icon, item):
            icon.stop()
            self.root.after(0, self.root.destroy)

        menu = pystray.Menu(
            pystray.MenuItem("Show status pill", show, default=True),
            pystray.MenuItem("Pause / Resume", toggle_pause),
            pystray.MenuItem("Quit", quit_app),
        )
        icon = pystray.Icon("muse-laptop-bridge", image, "Muse Laptop Bridge", menu)
        threading.Thread(target=icon.run, daemon=True).start()

    def run(self):
        self.root.mainloop()


def main(argv: list[str] | None = None) -> int:
    if sys.stdout is None or sys.stderr is None:  # pythonw: no console
        log = open(Path.home() / "AppData/Local/MuseLaptopBridge/gui.log",
                   "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log
    parser = argparse.ArgumentParser(description="Muse Laptop Bridge GUI app")
    parser.add_argument("--host", default=os.environ.get("MUSE_LAPTOP_BIND", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--token", default=os.environ.get("MUSE_LAPTOP_TOKEN", ""))
    parser.add_argument("--token-file")
    parser.add_argument("--audit-log")
    parser.add_argument("--enable-clipboard", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--allow-public-bind", action="store_true")
    args = parser.parse_args(argv)

    token = args.token
    if args.token_file:
        token = Path(args.token_file).read_text(encoding="utf-8").strip()
    if len(token) < 24:
        parser.error("token required, minimum 24 characters")
    loopback = args.host in ("127.0.0.1", "localhost", "::1")
    if not loopback and not is_tailscale_ip(args.host) and not args.allow_public_bind:
        parser.error(f"refusing to bind {args.host}: use 127.0.0.1 or the Tailscale IP")

    backend = DryRunBackend() if args.dry_run else PyAutoGuiBackend()
    state = AgentState(backend=backend, token=token,
                       audit_log=Path(args.audit_log) if args.audit_log else None,
                       enable_clipboard=args.enable_clipboard)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(state))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Muse Laptop Bridge GUI v{VERSION} on http://{args.host}:{args.port}")
    try:
        BridgeGui(state, args.host, args.port, args.token_file).run()
    finally:
        server.shutdown()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
