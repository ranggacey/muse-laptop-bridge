#!/usr/bin/env python3
"""
Muse Laptop Bridge - GUI app.

Same agent as muse_laptop_agent.py, but as a real desktop app instead of a
console window:

  - a floating status pill (always on top) showing what Muse is doing
    right now: "Screenshot", "Click 500,500", "Typing 42 chars", ...
  - a small activity log, pause/resume button, and token/docs shortcuts
  - a native Qt system-tray icon to show/hide the pill,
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
    """PySide6 floating pill: frameless rounded card, shadow, animations.

    Drag from anywhere, ✕ / Esc / right-click hides to tray, double-click
    collapses. Slide+fade in, animated collapse, pulsing status dot,
    hover states, animated approval dialog, native Qt tray.
    """

    WIDTH = 372
    HEIGHT = 512
    COLLAPSED = 92
    BUBBLE = 64  # round mini mode: icon + status dot, click to expand

    def __init__(self, state: AgentState, host: str, port: int, token_file: str | None):
        from PySide6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, QPoint
        from PySide6.QtGui import QIcon, QPixmap, QShortcut, QKeySequence
        from PySide6.QtWidgets import (
            QApplication, QWidget, QFrame, QLabel, QPushButton, QListWidget,
            QVBoxLayout, QHBoxLayout, QGraphicsDropShadowEffect, QSystemTrayIcon,
            QMenu,
        )
        self.Qt, self.QTimer = Qt, QTimer
        self.QPropertyAnimation, self.QEasingCurve, self.QPoint = (
            QPropertyAnimation, QEasingCurve, QPoint)
        self.state, self.host, self.port = state, host, port
        self.events: queue.Queue = queue.Queue()
        state.listeners.append(lambda a, d: self.events.put((a, d)))
        self.collapsed = False
        self.bubble_mode = False
        self._bubble_pos = None
        self._pill_pos = None
        self._drag_offset = None
        self._pulse = 0

        self.app = QApplication.instance() or QApplication(sys.argv)
        self.app.setQuitOnLastWindowClosed(False)
        icon_path = _app_icon_path()
        if icon_path:
            self.app.setWindowIcon(QIcon(str(icon_path)))

        self.win = QWidget(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                           | Qt.Tool)
        self.win.setAttribute(Qt.WA_TranslucentBackground)
        self.win.resize(self.WIDTH + 32, self.HEIGHT + 32)
        screen = self.app.primaryScreen().availableGeometry()
        self.home_pos = QPoint(screen.right() - self.WIDTH - 64,
                               screen.bottom() - self.HEIGHT - 64)
        self.win.move(self.home_pos + QPoint(60, 0))
        self.win.setWindowOpacity(0.0)

        card = QFrame(self.win)
        card.setObjectName("card")
        card.setGeometry(16, 16, self.WIDTH, self.HEIGHT)
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(36); shadow.setOffset(0, 10)
        shadow.setColor(self._color(0, 0, 0, 170))
        card.setGraphicsEffect(shadow)
        self.card = card

        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 14, 18, 16); layout.setSpacing(10)

        header = QHBoxLayout(); header.setSpacing(10)
        avatar = QLabel(); avatar.setFixedSize(40, 40)
        if icon_path:
            avatar.setPixmap(QPixmap(str(icon_path)).scaled(
                40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        header.addWidget(avatar)
        titles = QVBoxLayout(); titles.setSpacing(0)
        title = QLabel("Muse Laptop Bridge"); title.setObjectName("title")
        self.subtitle = QLabel(f"Connected · v{VERSION}")
        self.subtitle.setObjectName("muted")
        titles.addWidget(title); titles.addWidget(self.subtitle)
        header.addLayout(titles); header.addStretch()
        self.dot = QLabel("●"); self.dot.setObjectName("dot")
        header.addWidget(self.dot)
        bubble_btn = QPushButton("●"); bubble_btn.setObjectName("iconBtn")
        bubble_btn.setFixedSize(30, 30)
        bubble_btn.setToolTip("Shrink to round bubble")
        bubble_btn.clicked.connect(self.to_bubble)
        header.addWidget(bubble_btn)
        close_btn = QPushButton("✕"); close_btn.setObjectName("iconBtn")
        close_btn.setFixedSize(30, 30); close_btn.setToolTip("Hide to tray")
        close_btn.clicked.connect(self.hide_animated)
        header.addWidget(close_btn)
        layout.addLayout(header)

        self.body = QWidget()
        body_layout = QVBoxLayout(self.body)
        body_layout.setContentsMargins(0, 0, 0, 0); body_layout.setSpacing(10)
        task_card = QFrame(); task_card.setObjectName("inner")
        tl = QVBoxLayout(task_card); tl.setContentsMargins(14, 10, 14, 10)
        cap = QLabel("CURRENT TASK"); cap.setObjectName("caption")
        self.task_label = QLabel("No active task"); self.task_label.setObjectName("task")
        self.task_label.setWordWrap(True)
        tl.addWidget(cap); tl.addWidget(self.task_label)
        body_layout.addWidget(task_card)

        self.status = QLabel("Waiting for Muse…"); self.status.setObjectName("status")
        self.status.setWordWrap(True)
        body_layout.addWidget(self.status)

        cap2 = QLabel("ACTIVITY"); cap2.setObjectName("caption")
        body_layout.addWidget(cap2)
        self.log = QListWidget(); self.log.setObjectName("log")
        body_layout.addWidget(self.log, 1)
        layout.addWidget(self.body, 1)

        bar = QHBoxLayout(); bar.setSpacing(8)
        self.pause_btn = self._button("Pause", "pause", "primary")
        self.pause_btn.clicked.connect(self._toggle_pause)
        stop_btn = self._button("Stop", "stop", "danger")
        stop_btn.clicked.connect(self._stop)
        chat_btn = self._button("Chat", "chat", "accent")
        chat_btn.clicked.connect(self._open_chat)
        for b in (self.pause_btn, stop_btn, chat_btn):
            bar.addWidget(b, 1)
        layout.addLayout(bar)

        self.win.setStyleSheet(self._stylesheet())
        self._install_drag()
        QShortcut(QKeySequence("Esc"), self.win, self.hide_animated)
        self._tray(QSystemTrayIcon, QMenu, QIcon)
        self._make_bubble(icon_path)
        self._ring = None

        timer = QTimer(self.win); timer.timeout.connect(self._poll); timer.start(120)
        pulse = QTimer(self.win); pulse.timeout.connect(self._pulse_dot); pulse.start(90)

    def _color(self, r, g, b, a):
        from PySide6.QtGui import QColor
        return QColor(r, g, b, a)

    def _stylesheet(self) -> str:
        return """
        #card { background: #141a28; border: 1px solid #26314a; border-radius: 20px; }
        #inner { background: #0e1320; border: 1px solid #22304d; border-radius: 14px; }
        QLabel { color: #e8ecf4; font-family: 'Segoe UI'; }
        #title { font-size: 16px; font-weight: 700; }
        #muted { color: #8b98b4; font-size: 11px; }
        #caption { color: #5f6f8f; font-size: 10px; font-weight: 700; letter-spacing: 2px; }
        #task { font-size: 13px; }
        #status { background: #1a2338; border-radius: 12px; padding: 12px 14px;
                  font-size: 15px; font-weight: 700; }
        #dot { color: #22c3a6; font-size: 16px; }
        #log { background: #0b0f18; border: none; border-radius: 12px;
               color: #93a3bf; font-family: Consolas; font-size: 11px; padding: 6px; }
        #log::item { padding: 3px 6px; border-radius: 6px; }
        #log::item:selected { background: #1a2338; }
        QPushButton { border: none; border-radius: 12px; padding: 11px 8px;
                      font-family: 'Segoe UI'; font-size: 13px; font-weight: 700; }
        QPushButton#primary { background: #4f8cff; color: white; }
        QPushButton#primary:hover { background: #6ba1ff; }
        QPushButton#primary:pressed { background: #3a74e8; }
        QPushButton#danger { background: #e5484d; color: white; }
        QPushButton#danger:hover { background: #f25c61; }
        QPushButton#danger:pressed { background: #c93a3f; }
        QPushButton#accent { background: #22c3a6; color: #0b0e14; }
        QPushButton#accent:hover { background: #3fd8ba; }
        QPushButton#accent:pressed { background: #18a98c; }
        QPushButton#iconBtn { background: transparent; color: #8b98b4;
                              font-size: 14px; padding: 0; border-radius: 15px; }
        QPushButton#iconBtn:hover { background: #26314a; color: white; }
        #bubble { background: #141a28; border: 2px solid #22c3a6; border-radius: 32px; }
        #bubbleBadge { background: #e5484d; color: white; border-radius: 11px;
                       font-size: 13px; font-weight: 800; }
        """

    def _button(self, text, icon_name, obj):
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QPushButton
        btn = QPushButton(text); btn.setObjectName(obj)
        path = _icon_path(icon_name)
        if path:
            btn.setIcon(QIcon(str(path))); btn.setIconSize(QSize(16, 16))
        return btn

    # -- drag / collapse / hide -------------------------------------------
    def _install_drag(self):
        win = self.win
        orig_press, orig_move, orig_release = (
            win.mousePressEvent, win.mouseMoveEvent, win.mouseReleaseEvent)
        orig_dbl = win.mouseDoubleClickEvent

        def press(event):
            if event.button() == self.Qt.RightButton:
                self.hide_animated(); return
            if event.button() == self.Qt.LeftButton:
                self._drag_offset = event.globalPosition().toPoint() - win.pos()
            orig_press(event)

        def move(event):
            if self._drag_offset is not None and event.buttons() & self.Qt.LeftButton:
                win.move(event.globalPosition().toPoint() - self._drag_offset)
            orig_move(event)

        def release(event):
            self._drag_offset = None
            orig_release(event)

        def double(event):
            self.to_bubble(); orig_dbl(event)

        win.mousePressEvent, win.mouseMoveEvent = press, move
        win.mouseReleaseEvent, win.mouseDoubleClickEvent = release, double

    def _animate(self, prop, start, end, ms=320):
        anim = self.QPropertyAnimation(self.win, prop)
        anim.setDuration(ms); anim.setStartValue(start); anim.setEndValue(end)
        anim.setEasingCurve(self.QEasingCurve.OutCubic)
        anim.start(); self._anim = anim
        return anim

    def show_animated(self):
        if self.bubble_mode:
            self.from_bubble(); return
        self.win.show(); self.win.raise_(); self.win.activateWindow()
        self._animate(b"pos", self.win.pos(), self.home_pos)
        self._animate(b"windowOpacity", self.win.windowOpacity(), 1.0, 260)

    def hide_animated(self):
        anim = self._animate(b"windowOpacity", self.win.windowOpacity(), 0.0, 200)
        anim.finished.connect(self.win.hide)

    # -- bubble (round mini) mode ------------------------------------------
    def _make_bubble(self, icon_path):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QPixmap
        from PySide6.QtWidgets import (QWidget, QFrame, QLabel,
                                       QGraphicsDropShadowEffect)
        bubble = QWidget(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.Tool)
        bubble.setAttribute(Qt.WA_TranslucentBackground)
        bubble.resize(self.BUBBLE + 32, self.BUBBLE + 32)
        bubble.setToolTip("Muse Laptop Bridge — click to expand, drag to move")
        disc = QFrame(bubble); disc.setObjectName("bubble")
        disc.setGeometry(16, 16, self.BUBBLE, self.BUBBLE)
        shadow = QGraphicsDropShadowEffect(disc)
        shadow.setBlurRadius(28); shadow.setOffset(0, 6)
        shadow.setColor(self._color(0, 0, 0, 180)); disc.setGraphicsEffect(shadow)
        icon = QLabel(disc); icon.setGeometry(10, 10, 44, 44)
        if icon_path:
            icon.setPixmap(QPixmap(str(icon_path)).scaled(
                44, 44, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.bubble_dot = QLabel("●", disc)
        self.bubble_dot.setGeometry(44, 42, 18, 18)
        self.bubble_dot.setStyleSheet("color: #22c3a6; font-size: 15px;")
        self.bubble_badge = QLabel("!", disc)
        self.bubble_badge.setObjectName("bubbleBadge")
        self.bubble_badge.setGeometry(40, 2, 22, 22)
        self.bubble_badge.setAlignment(Qt.AlignCenter)
        self.bubble_badge.hide()
        bubble.setStyleSheet(self._stylesheet())
        screen = self.app.primaryScreen().availableGeometry()
        self._bubble_pos = self.QPoint(screen.right() - self.BUBBLE - 64,
                                       screen.bottom() - self.BUBBLE - 64)
        bubble.move(self._bubble_pos)
        bubble.hide()
        self.bubble = bubble
        self._install_bubble_drag()

    def _install_bubble_drag(self):
        bubble = self.bubble
        state = {"offset": None, "start": None, "moved": False}

        def press(event):
            if event.button() == self.Qt.RightButton:
                bubble.hide(); return
            if event.button() == self.Qt.LeftButton:
                state["offset"] = event.globalPosition().toPoint() - bubble.pos()
                state["start"] = event.globalPosition().toPoint()
                state["moved"] = False

        def move(event):
            if state["offset"] is not None and event.buttons() & self.Qt.LeftButton:
                pos = event.globalPosition().toPoint()
                if (pos - state["start"]).manhattanLength() > 6:
                    state["moved"] = True
                bubble.move(pos - state["offset"])
                self._bubble_pos = bubble.pos()

        def release(event):
            was_click = state["offset"] is not None and not state["moved"]
            state["offset"] = None
            if was_click:
                self.from_bubble()

        bubble.mousePressEvent, bubble.mouseMoveEvent = press, move
        bubble.mouseReleaseEvent = release

    def to_bubble(self):
        """Shrink the pill into the round bubble (animated crossfade)."""
        if self.bubble_mode:
            return
        self.bubble_mode = True
        self._pill_pos = self.win.pos()
        self.bubble.move(self._bubble_pos)
        self.bubble.setWindowOpacity(0.0); self.bubble.show(); self.bubble.raise_()
        anim = self.QPropertyAnimation(self.bubble, b"windowOpacity")
        anim.setDuration(260); anim.setStartValue(0.0); anim.setEndValue(1.0)
        anim.setEasingCurve(self.QEasingCurve.OutCubic); anim.start()
        self._bubble_anim = anim
        self.hide_animated()

    def from_bubble(self):
        """Expand the bubble back into the full pill."""
        self.bubble_mode = False
        self.bubble_badge.hide()
        self.bubble.hide()
        if self._pill_pos is not None:
            self.home_pos = self._pill_pos
        self.win.move(self.home_pos)
        self.win.show(); self.win.raise_(); self.win.activateWindow()
        self._animate(b"windowOpacity", 0.0, 1.0, 260)
        # approvals that arrived while bubbled pop now
        for approval_id, entry in list(self.state.approvals.items()):
            if not entry.get("shown"):
                entry["shown"] = True
                self._approval_popup(approval_id, entry)

    def toggle_collapse(self):
        self.collapsed = not self.collapsed
        target_h = self.COLLAPSED if self.collapsed else self.HEIGHT
        self.body.setVisible(not self.collapsed)
        anim = self.QPropertyAnimation(self.card, b"geometry")
        geo = self.card.geometry()
        anim.setDuration(300); anim.setEasingCurve(self.QEasingCurve.OutCubic)
        anim.setStartValue(geo)
        anim.setEndValue(geo.adjusted(0, 0, 0, target_h - geo.height()))
        anim.start(); self._collapse_anim = anim
        self.win.resize(self.WIDTH + 32, target_h + 32)

    # -- actions ------------------------------------------------------------
    def _toggle_pause(self):
        self.state.paused = not self.state.paused
        self._sync_pause()

    def _sync_pause(self):
        paused = self.state.paused
        self.pause_btn.setText("Resume" if paused else "Pause")
        self.status.setText("⏸ Paused by you" if paused else "▶ Resumed")
        self.subtitle.setText(f"{'Paused' if paused else 'Connected'} · v{VERSION}")

    def _stop(self):
        self.state.paused = True; self._sync_pause()
        self.status.setText("⏹ Stopped by you")

    def _open_chat(self):
        import webbrowser
        webbrowser.open("https://muse.ai")

    def _pulse_dot(self):
        self._pulse = (self._pulse + 1) % 20
        alpha = 140 + int(115 * abs(10 - self._pulse) / 10)
        color = "#e5484d" if self.state.paused else "#22c3a6"
        self.dot.setStyleSheet(f"color: {color}; font-size: {14 + alpha // 60}px;")
        if getattr(self, "bubble_dot", None) is not None:
            self.bubble_dot.setStyleSheet(
                f"color: {color}; font-size: {13 + alpha // 80}px;")
        if getattr(self, "bubble_badge", None) is not None and self.bubble_badge.isVisible():
            self.bubble_badge.setStyleSheet(
                "background: #e5484d; color: white; border-radius: 11px;"
                f"font-size: {12 + alpha // 90}px; font-weight: 800;")

    def _flash_ring(self, x, y):
        from PySide6.QtCore import Qt, QPropertyAnimation
        from PySide6.QtWidgets import QWidget
        ring = QWidget(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        ring.setAttribute(Qt.WA_TranslucentBackground)
        ring.setAttribute(Qt.WA_TransparentForMouseEvents)
        ring.setStyleSheet("border: 3px solid #22c3a6; border-radius: 26px; background: transparent;")
        ring.setGeometry(x - 26, y - 26, 52, 52); ring.show()
        anim = QPropertyAnimation(ring, b"windowOpacity")
        anim.setDuration(500); anim.setStartValue(1.0); anim.setEndValue(0.0)
        anim.finished.connect(ring.close); anim.start()
        self._ring = ring; self._ring_anim = anim

    def _approval_popup(self, approval_id, entry):
        from PySide6.QtCore import Qt, QPropertyAnimation, QEasingCurve, QSize
        from PySide6.QtGui import QIcon, QPixmap
        from PySide6.QtWidgets import (QWidget, QFrame, QLabel, QPushButton,
                                       QVBoxLayout, QHBoxLayout,
                                       QGraphicsDropShadowEffect)
        popup = QWidget(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        popup.setAttribute(Qt.WA_TranslucentBackground)
        popup.resize(412, 272)
        screen = self.app.primaryScreen().availableGeometry()
        popup.move(screen.right() - 452, screen.bottom() - 820)
        card = QFrame(popup); card.setObjectName("card"); card.setGeometry(16, 16, 380, 240)
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(36); shadow.setOffset(0, 10)
        shadow.setColor(self._color(0, 0, 0, 180)); card.setGraphicsEffect(shadow)
        layout = QVBoxLayout(card); layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(10)
        head = QHBoxLayout()
        shield = _icon_path("shield")
        if shield:
            lab = QLabel(); lab.setPixmap(QPixmap(str(shield)).scaled(
                28, 28, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            head.addWidget(lab)
        title = QLabel(entry["title"]); title.setObjectName("title"); title.setWordWrap(True)
        head.addWidget(title, 1); layout.addLayout(head)
        if entry.get("detail"):
            detail = QLabel(entry["detail"]); detail.setObjectName("muted")
            detail.setWordWrap(True); layout.addWidget(detail)
        layout.addStretch()
        bar = QHBoxLayout(); bar.setSpacing(10)

        def decide(value):
            entry["decision"] = value; entry["event"].set(); popup.close()

        deny = QPushButton("Deny"); deny.setObjectName("danger")
        approve = QPushButton("Approve"); approve.setObjectName("accent")
        for btn, name, val in ((deny, "deny", False), (approve, "check", True)):
            path = _icon_path(name)
            if path:
                btn.setIcon(QIcon(str(path))); btn.setIconSize(QSize(16, 16))
            btn.clicked.connect(lambda _=False, v=val: decide(v))
            bar.addWidget(btn, 1)
        layout.addLayout(bar)
        popup.setStyleSheet(self._stylesheet())
        popup.setWindowOpacity(0.0); popup.show(); popup.raise_()
        anim = QPropertyAnimation(popup, b"windowOpacity")
        anim.setDuration(240); anim.setStartValue(0.0); anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic); anim.start()
        self._popup = popup; self._popup_anim = anim

    def _tray(self, QSystemTrayIcon, QMenu, QIcon):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        icon_path = _app_icon_path()
        tray = QSystemTrayIcon(QIcon(str(icon_path)) if icon_path else QIcon(), self.win)
        tray.setToolTip("Muse Laptop Bridge")
        menu = QMenu()
        menu.addAction("Show", self.show_animated)
        menu.addAction("Hide", self.hide_animated)
        menu.addAction("Pause / Resume", self._toggle_pause)
        menu.addSeparator()
        menu.addAction("Quit", self.app.quit)
        tray.setContextMenu(menu)
        tray.activated.connect(
            lambda reason: self.show_animated()
            if reason == QSystemTrayIcon.DoubleClick else None)
        tray.show(); self.tray = tray

    def _poll(self):
        task = self.state.task
        if task:
            line = f"{task.get('agent') or 'Muse'} · {task.get('title', '')}"
            if task.get("step"):
                line += f"\n{task['step']}"
            self.task_label.setText(line)
        for approval_id, entry in list(self.state.approvals.items()):
            if not entry.get("shown"):
                if self.bubble_mode:
                    self.bubble_badge.show()  # click bubble to open approval
                else:
                    entry["shown"] = True
                    self._approval_popup(approval_id, entry)
        while self.state.ui_events:
            event = self.state.ui_events.pop(0)
            if event == "show":
                self.show_animated()
            elif event == "hide":
                self.hide_animated()
        try:
            while True:
                action, detail = self.events.get_nowait()
                text = describe(action, detail)
                self.status.setText(text)
                self.log.insertItem(0, f"{time.strftime('%H:%M:%S')}  {text}")
                while self.log.count() > 30:
                    self.log.takeItem(self.log.count() - 1)
                if action == "click" and "x" in detail:
                    self._flash_ring(int(detail["x"]), int(detail["y"]))
                if action in ("pause", "resume"):
                    self._sync_pause()
        except queue.Empty:
            pass

    def run(self):
        self.win.show()
        self.show_animated()
        return self.app.exec()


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
