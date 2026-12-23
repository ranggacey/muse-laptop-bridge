# GUI control (computer use)

The terminal bridge lets Muse run commands. This GUI agent lets Muse
**see and operate the desktop itself** — open apps, click buttons, type in
windows, drag files — using the same loop a browser agent uses on the web:

```text
screenshot ──► Muse looks at the image, picks coordinates (0..1000)
     ▲                              │
     └──────── click / type / scroll / hotkey ◄──┘
```

## How it works

```text
┌────────────────────┐  Tailscale + bearer token  ┌───────────────────────┐
│  Muse (cloud VM)   │ ─────────────────────────► │  Laptop GUI agent     │
│  client CLI / lib  │   screenshot PNG back      │  PyAutoGUI + mss      │
└────────────────────┘                            │  (interactive session)│
                                                  └───────────────────────┘
```

- The agent is a small Python HTTP server running **in your desktop
  session** on the laptop. It captures the screen with `mss` and injects
  mouse/keyboard input with PyAutoGUI.
- Coordinates are **normalized 0..1000** across the screen, so Muse can
  point at what it sees in a resized screenshot without knowing the real
  resolution. Raw pixels are also accepted (`coordinate_space: "pixel"`).
- Every request needs the bearer token. The agent binds to the laptop's
  Tailscale IP and the firewall only allows `100.64.0.0/10`.

## Setup on the laptop

1. Install Python 3.10+ and the agent dependencies:

   ```powershell
   pip install -r requirements-agent.txt
   ```

2. One-time firewall rule (PowerShell as Administrator):

   ```powershell
   .\scripts\windows\Install-GuiAgentFirewall.ps1
   ```

3. Start the agent (normal PowerShell, in your desktop session):

   ```powershell
   .\scripts\windows\Start-GuiAgent.ps1
   ```

   First run creates a random token in
   `%LOCALAPPDATA%\MuseLaptopBridge\token.txt` and prints it once. Give it
   to Muse privately. Keep the console window open; Ctrl+C stops control.

   Try it safely first with `-DryRun`: actions are recorded, nothing moves.

## Setup on the Muse machine

```bash
export MUSE_LAPTOP_URL=http://100.x.y.z:8765   # laptop Tailscale IP
export MUSE_LAPTOP_TOKEN=<token from the laptop>

python3 client/muse_laptop_client.py status
python3 client/muse_laptop_client.py screenshot screen.png
python3 client/muse_laptop_client.py click 500 420
python3 client/muse_laptop_client.py type "hello"
python3 client/muse_laptop_client.py hotkey ctrl l
```

Agent code can also import the client:

```python
from muse_laptop_client import LaptopClient
laptop = LaptopClient()
laptop.screenshot("screen.png")
laptop.click(500, 420)
```

## API

| Endpoint | Body | Effect |
| --- | --- | --- |
| `GET /health` | — | status, paused, screen size |
| `GET /screenshot?max_width=1600&format=png` | — | screen image + size headers |
| `POST /mouse/move` | `{x, y}` | move pointer |
| `POST /mouse/click` | `{x, y, button, clicks}` | click / right-click / double-click |
| `POST /mouse/drag` | `{from_x, from_y, to_x, to_y}` | drag |
| `POST /mouse/scroll` | `{amount, x?, y?}` | scroll (negative = down) |
| `POST /keyboard/type` | `{text}` | type text (unicode via clipboard paste) |
| `POST /keyboard/press` | `{key}` | single key, e.g. `enter`, `esc`, `f5` |
| `POST /keyboard/hotkey` | `{keys: ["ctrl", "l"]}` | key combination |
| `POST /wait` | `{seconds}` | pause between actions |
| `POST /pause` / `/resume` | `{}` | freeze / unfreeze all actions |

All coordinates default to normalized 0..1000. Add
`"coordinate_space": "pixel"` for raw pixels.

## Safety

- **You start it, you stop it.** Visible console, Ctrl+C, plus PyAutoGUI
  failsafe (mouse to a screen corner aborts the current action).
- **Token + Tailscale + firewall** are three independent layers. The agent
  refuses to bind public addresses without an explicit override flag.
- **Audit log** (`audit.jsonl`) records every action with coordinates and
  timestamps — never typed text.
- **Not a service.** Windows services run in Session 0 and cannot control
  the desktop; the agent must run in your logged-in session. That also
  means control stops when you log out or close the window. By design.
- Screenshots can contain anything on your screen. Only run the agent when
  you actually want Muse operating the laptop, and pause it
  (`POST /pause`) when you take over.

## Limits

- One primary monitor per screenshot (multi-monitor: coordinates cover the
  primary display).
- No audio, no webcam, no file transfer in the GUI agent — use the SSH
  bridge for files and commands.
- UAC prompts and the lock screen cannot be controlled (Windows security
  boundary). Muse will see a frozen/black frame there; a human must act.
- Typing speed and screenshot size are tuned for reliability over speed:
  expect a screenshot → think → act loop, not 60 fps remote desktop.
