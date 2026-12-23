# Changelog

## 1.8.0 — 2026-12-23

- **Bubble mode**: shrink the pill into a small round bubble (64px,
  hand-drawn bridge icon + pulsing status dot) so it stops covering the
  screen. Drag it anywhere, click to expand back with animation,
  double-click the pill or the ● header button to shrink. Approvals
  arriving while bubbled show a pulsing red badge; clicking the bubble
  opens them. Bubble position is remembered for the session.

## 1.7.0 — 2026-12-23

- **Qt GUI (PySide6)** replaces the tkinter pill: frameless rounded card
  with drop shadow, slide/fade-in, animated collapse/expand, hover states,
  pulsing status dot, drag from anywhere, ✕/Esc/right-click hides to the
  native Qt tray, double-click collapses, animated approval dialog.
  Single-instance and `/ui/show` behaviour unchanged; agent API unchanged.

## 1.6.1 — 2026-12-23

- Pill can be dragged from anywhere (not just the header), hidden with
  the ✕ button, Esc, or right-click menu (agent keeps running, tray icon
  brings it back), and collapsed to a mini pill with a double-click.

## 1.6.0 — 2026-12-23

- **UI/UX redesign**: new hand-drawn bridge icon (teal/blue on a dark tile),
  header with the app icon + pulsing connection dot, a proper Current Task
  card, cleaner activity log, and icon buttons (Pause/Stop/Chat) with
  hand-drawn icons in `assets/icons/`. Approval pop-up redesigned with a
  shield icon and larger Approve/Deny buttons. Tray uses the new icon.

## 1.5.0 — 2026-12-23

- **Windows app + installer**: `app/muse_laptop_bridge_app.py` is the
  desktop entry point (creates the token, detects the Tailscale IP, starts
  the GUI agent — no console, no scripts). `scripts/windows/Build-Installer.ps1`
  builds `MuseLaptopBridge.exe` with PyInstaller (onedir) and, when Inno
  Setup 6 is present, `MuseLaptopBridge-Setup-1.5.0.exe` with Start-menu,
  desktop and autostart shortcuts. Icon drawn in-repo (`assets/icon.ico`).
  The exe is unsigned: SmartScreen warns on first run.

## 1.4.0 — 2026-12-23

- **Presence**: Muse sets who is driving + task + current step
  (`POST /task`, client `task "Fina" "title" "step"`); the pill shows it.
- **Control**: big Stop button next to Pause, global hotkeys
  Ctrl+Alt+P (pause) and Ctrl+Alt+S (stop) when `keyboard` is installed,
  and a Chat button that opens muse.ai (chat stays on the web).
- **Approval center**: `POST /approval {title, detail}` pops an
  Approve/Deny dialog on the laptop and waits for the owner's decision
  (timeout = denied). Client: `approval "title" "detail"`.

## 1.3.0 — 2026-12-23

- **GUI app** (`agent/muse_laptop_gui.py`, now the default start mode):
  floating always-on-top status pill showing what Muse is doing right now,
  activity log, pause/resume button, click-point ring flash, and an
  optional system-tray icon (show/hide, pause, quit). Use `-Console` on
  `Start-GuiAgent.ps1` for the old console window.

## 1.2.0 — 2026-12-23

- **Desktop control**: show/hide desktop (Win+D), Start menu, Task View,
  open Desktop folder, and virtual desktops (new/close/next/prev).
- **Window control**: focus (pick the app to drive), close, minimize,
  maximize, restore — by partial window title, or the active window.
- Batch actions understand `focus`, `close`, `minimize`, `maximize`,
  `restore`, `show_desktop`, `start_menu`, `task_view`.

## 1.1.0 — 2026-12-23

- **Batch actions** (`POST /batch`, client `batch actions.json`): run up to
  50 actions in one request; stops at the first failure and reports progress.
- **Window list** (`GET /windows`, client `windows`): titles, bounds and the
  active window, so Muse knows what is open before screenshotting.
- **Mouse position** (`GET /mouse/position`, client `position`).
- **Open app** (`POST /app/open`, client `open notepad`): plain app names
  only, no shell, no paths.
- **Clipboard** (`GET/POST /clipboard`, client `clipboard`): off by default;
  enable with `--enable-clipboard` / `-EnableClipboard`.
- **Screenshot region crop** (`?region=left,top,width,height`,
  client `screenshot --region ...`) for zooming into small UI.
- `/health` now reports `version` and `capabilities`.
- Docs site with EN/ID translate toggle:
  https://ranggacey.github.io/muse-laptop-bridge/

## 1.0.0 — 2026-12-23

- SSH terminal mode (Windows OpenSSH, key-only, Tailscale-only firewall).
- GUI computer-use agent: screenshot, mouse, keyboard over Tailscale with
  bearer-token auth, pause/resume, audit log and PyAutoGUI failsafe.
- Live-tested on a real Windows laptop (screenshot → click → type → verify).
