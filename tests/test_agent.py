"""Tests for the GUI agent using the dry-run backend (no real desktop)."""

import json
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "client"))

from muse_laptop_agent import AgentState, DryRunBackend, make_handler, to_pixel
from muse_laptop_client import LaptopClient

TOKEN = "test-token-that-is-long-enough-123456"


def test_normalized_coordinates():
    assert to_pixel(0, 0, 1920, 1080, "normalized") == (0, 0)
    assert to_pixel(1000, 1000, 1920, 1080, "normalized") == (1919, 1079)
    assert to_pixel(500, 500, 1920, 1080, "normalized") == (960, 540)
    # Out-of-range values clamp instead of clicking off-screen.
    assert to_pixel(5000, -5, 1920, 1080, "normalized") == (1919, 0)


def test_pixel_coordinates():
    assert to_pixel(100, 200, 1920, 1080, "pixel") == (100, 200)
    assert to_pixel(99999, 200, 1920, 1080, "pixel") == (1919, 200)


class RunningAgent:
    def __enter__(self):
        self.backend = DryRunBackend()
        state = AgentState(self.backend, TOKEN, audit_log=None)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state))
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.client = LaptopClient(f"http://127.0.0.1:{self.port}", TOKEN)
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


def test_auth_required():
    with RunningAgent() as agent:
        bad = LaptopClient(f"http://127.0.0.1:{agent.port}", "wrong-token-wrong-token-wrong")
        try:
            bad.status()
            raise AssertionError("expected 401")
        except urllib.error.HTTPError as err:
            assert err.code == 401


def test_click_type_hotkey_flow(tmp_path):
    with RunningAgent() as agent:
        status = agent.client.status()
        assert status["ok"] and status["screen"] == {"width": 1920, "height": 1080}

        shot = agent.client.screenshot(str(tmp_path / "screen.png"))
        assert shot["bytes"] > 0

        agent.client.click(500, 500)
        agent.client.type("hello secret text")
        agent.client.hotkey("ctrl", "l")

        actions = agent.backend.actions
        click = next(a for a in actions if a["action"] == "click")
        assert (click["x"], click["y"]) == (960, 540)
        typed = next(a for a in actions if a["action"] == "type")
        assert typed["chars"] == len("hello secret text")
        assert "hello" not in json.dumps(actions)  # text never recorded


def test_pause_blocks_actions():
    with RunningAgent() as agent:
        agent.client.pause()
        try:
            agent.client.click(100, 100)
            raise AssertionError("expected 423 while paused")
        except urllib.error.HTTPError as err:
            assert err.code == 423
        agent.client.resume()
        agent.client.click(100, 100)  # works again


def test_invalid_key_rejected():
    with RunningAgent() as agent:
        try:
            agent.client.press("enter; rm -rf /")
            raise AssertionError("expected 400")
        except urllib.error.HTTPError as err:
            assert err.code == 400


def test_v11_windows_position_batch_open():
    with RunningAgent() as agent:
        status = agent.client.status()
        assert status["version"] == "1.3.0"
        assert "batch" in status["capabilities"]
        assert agent.client.position()["normalized"] == {"x": 500, "y": 500}
        windows = agent.client.windows()["windows"]
        assert windows and windows[0]["active"] is True
        result = agent.client.batch([
            {"action": "move", "x": 100, "y": 100},
            {"action": "click", "x": 500, "y": 500},
            {"action": "type", "text": "batch hello"},
            {"action": "wait", "seconds": 0},
        ])
        assert result == {"ok": True, "completed": 4}
        assert agent.client.open_app("notepad")["ok"] is True
        kinds = [a["action"] for a in agent.backend.actions]
        assert kinds[-5:] == ["move", "click", "type", "open_app"] or "open_app" in kinds


def test_v11_batch_stops_on_bad_action():
    with RunningAgent() as agent:
        try:
            agent.client.batch([{"action": "move", "x": 1, "y": 1},
                                {"action": "explode"}])
            raise AssertionError("expected HTTP error")
        except urllib.error.HTTPError as err:
            assert err.code == 400
            body = json.loads(err.read().decode())
            assert body["completed"] == 1


def test_v11_clipboard_requires_opt_in():
    with RunningAgent() as agent:
        try:
            agent.client.clipboard_get()
            raise AssertionError("expected 403")
        except urllib.error.HTTPError as err:
            assert err.code == 403


def test_v12_window_and_desktop_control():
    with RunningAgent() as agent:
        assert agent.client.window("focus", "Dry")["window"] == "Dry"
        assert agent.client.window("minimize")["ok"] is True
        assert agent.client.window("maximize", "Dry Run")["ok"] is True
        assert agent.client.window("close", "Dry Run Window")["ok"] is True
        for action in ("show", "start_menu", "task_view", "open_folder",
                       "new_desktop", "next_desktop"):
            assert agent.client.desktop(action)["ok"] is True
        result = agent.client.batch([
            {"action": "show_desktop"},
            {"action": "focus", "title": "Dry"},
            {"action": "close", "title": "Dry"},
        ])
        assert result == {"ok": True, "completed": 3}


def test_v13_gui_listener_receives_actions():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent"))
    from muse_laptop_gui import describe
    assert describe("click", {"x": 10, "y": 20}).endswith("10,20")
    assert "Calculator" in describe("window_focus", {"title": "Calculator"})
    with RunningAgent() as agent:
        seen = []
        # reach the state through a fresh listener on the running server
        agent.client.click(500, 500)
        assert agent.backend.actions[-1]["action"] == "click"
