"""
core/godot_bridge.py
--------------------
Runs the realistic Godot tank window (godot/FinleyTank.exe, source in godot_tank/) and
talks to it over a local socket, one JSON object per line.

Python stays in charge of everything that matters: Finley's brain, voice, save file and
how he swims. Each frame we send his position, the food, bubbles and stats; Godot draws
them and sends back what you do (chat, buttons, clicks in the water).

If Godot can't start (missing file, very old graphics card), main.py falls back to the
built-in OpenGL tank, so the app always opens.

Running from source with the Godot editor installed:
    set BETTA_GODOT=C:\\path\\to\\Godot_v4.8-stable_win64.exe     (or export on Mac/Linux)
"""

from __future__ import annotations

import json
import os
import queue
import shlex
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from core.paths import APP_ROOT, DATA_DIR


def godot_command() -> list[str] | None:
    """How to start the Godot tank, or None if it isn't available."""
    editor = os.environ.get("BETTA_GODOT", "").strip()
    if editor and Path(editor).exists():
        return [editor, "--path", str(APP_ROOT / "godot_tank")]
    for name in ("FinleyTank.exe", "FinleyTank.x86_64", "FinleyTank"):
        exe = APP_ROOT / "godot" / name
        if exe.exists():
            return [str(exe)]
    return None


class GodotBridge:
    def __init__(self):
        self.proc: subprocess.Popen | None = None
        self.conn: socket.socket | None = None
        self.inbox: queue.Queue = queue.Queue()
        self.closed = False
        self.info: dict = {}
        self._send_lock = threading.Lock()

    # ---- start / stop -------------------------------------------------------------
    def start(self, extra_args: list[str] | None = None, timeout: float = 45.0) -> bool:
        cmd = godot_command()
        if not cmd:
            print("[godot] Realistic tank not found; using the built-in renderer.")
            return False
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        server.settimeout(0.5)
        port = server.getsockname()[1]
        cmd = cmd + shlex.split(os.environ.get("BETTA_GODOT_ARGS", "")) + ["--", f"--port={port}"] + (extra_args or [])
        print(f"[godot] Starting: {' '.join(cmd)}")
        try:
            log = open(DATA_DIR / "godot_log.txt", "w", encoding="utf-8", errors="replace")
            self.proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=str(APP_ROOT))
        except OSError as exc:
            print(f"[godot] Could not start it: {exc}")
            return False

        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                print(f"[godot] Window closed during start-up (exit code {self.proc.returncode}). "
                      f"See {DATA_DIR / 'godot_log.txt'}")
                return False
            try:
                self.conn, _ = server.accept()
                break
            except socket.timeout:
                continue
        server.close()
        if not self.conn:
            print("[godot] It didn't connect in time.")
            self.close()
            return False
        self.conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        threading.Thread(target=self._reader, daemon=True).start()

        # Wait for its hello (says which renderer and graphics card it ended up with).
        while time.time() < deadline:
            try:
                msg = self.inbox.get(timeout=0.5)
            except queue.Empty:
                if not self.alive:
                    return False
                continue
            if msg.get("t") == "hello":
                self.info = msg
                print(f"[godot] Connected: {msg.get('renderer')} on {msg.get('gpu')}")
                return True
        self.close()
        return False

    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            self.send({"t": "quit"})
        except Exception:
            pass
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
        if self.conn:
            try:
                self.conn.close()
            except OSError:
                pass

    @property
    def alive(self) -> bool:
        return not self.closed and self.proc is not None and self.proc.poll() is None

    # ---- messages -------------------------------------------------------------------
    def _reader(self):
        buf = b""
        while not self.closed:
            try:
                data = self.conn.recv(65536)
            except OSError:
                break
            if not data:
                break
            buf += data
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    msg = json.loads(line.decode("utf-8"))
                except ValueError:
                    continue
                if isinstance(msg, dict):
                    self.inbox.put(msg)
        self.inbox.put({"t": "quit"})

    def send(self, msg: dict):
        if self.closed and msg.get("t") != "quit":
            return
        data = (json.dumps(msg, separators=(",", ":")) + "\n").encode("utf-8")
        with self._send_lock:
            try:
                self.conn.sendall(data)
            except (OSError, AttributeError):
                self.closed = True

    def poll(self) -> list[dict]:
        out = []
        while True:
            try:
                out.append(self.inbox.get_nowait())
            except queue.Empty:
                return out


if __name__ == "__main__":       # quick manual test: python -m core.godot_bridge
    b = GodotBridge()
    ok = b.start()
    print("started:", ok, b.info)
    t0 = time.time()
    while ok and b.alive and time.time() - t0 < 10:
        x = 480 + 300 * __import__("math").sin(time.time())
        b.send({"t": "f", "fish": [x, 250, 1, 0, 0, 1, time.time()], "bubble": "Testing!"})
        for m in b.poll():
            print("got", m)
        time.sleep(1 / 60)
    b.close()
    sys.exit(0)
