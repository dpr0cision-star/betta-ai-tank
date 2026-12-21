"""
plugins/desktop_tools.py
------------------------
Small desktop helpers: clipboard, timers, the clock and launching apps.

open_app() only launches programs listed in APPS below, so the model can never
run arbitrary commands. Add your own apps to the dict for your OS.
"""

import datetime
import shutil
import subprocess
import sys
import threading
import webbrowser

from core.plugin_loader import register_tool
from core.state import post_event

try:
    import pyperclip
except ImportError:
    pyperclip = None

# Friendly name -> command, per operating system. Edit freely!
APPS = {
    "win32": {
        "calculator": ["calc.exe"],
        "notepad": ["notepad.exe"],
        "file explorer": ["explorer.exe"],
        "paint": ["mspaint.exe"],
        "task manager": ["taskmgr.exe"],
    },
    "darwin": {
        "calculator": ["open", "-a", "Calculator"],
        "notes": ["open", "-a", "Notes"],
        "finder": ["open", "-a", "Finder"],
        "terminal": ["open", "-a", "Terminal"],
        "music": ["open", "-a", "Music"],
    },
    "linux": {
        "calculator": ["gnome-calculator"],
        "text editor": ["gedit"],
        "file manager": ["xdg-open", "."],
        "terminal": ["x-terminal-emulator"],
    },
}
WEBSITES = {
    "browser": "https://duckduckgo.com",
    "youtube": "https://www.youtube.com",
    "spotify": "https://open.spotify.com",
}

_active_timers: list[threading.Timer] = []


@register_tool
def read_clipboard() -> str:
    """Read the text currently copied to the user's clipboard."""
    if pyperclip is None:
        return "Clipboard support is not installed (pip install pyperclip)."
    try:
        text = pyperclip.paste() or ""
    except Exception as exc:
        return f"Could not read the clipboard: {exc}"
    if not text.strip():
        return "The clipboard is empty."
    if len(text) > 2000:
        text = text[:2000] + " ...(truncated)"
    return f"Clipboard contents: {text}"


@register_tool
def start_timer(minutes: float, label: str = "timer") -> str:
    """Start a countdown timer; the fish announces it out loud when time is up.

    Args:
        minutes: Length of the timer in minutes (decimals allowed, e.g. 0.5).
        label: Short name for what the timer is for, like "pasta" or "break".
    """
    minutes = max(0.05, min(600.0, float(minutes)))

    def ring():
        post_event("say", text=f"Ding ding! Your {label} timer is done.")
        post_event("toast", text=f"Timer done: {label}")

    t = threading.Timer(minutes * 60, ring)
    t.daemon = True
    t.start()
    _active_timers.append(t)
    post_event("toast", text=f"Timer set: {label} ({minutes:g} min)")
    return f"Started a {minutes:g} minute timer called {label}."


@register_tool
def get_current_time() -> str:
    """Get the current local date and time."""
    return datetime.datetime.now().strftime("It is %A, %B %d, %I:%M %p.")


@register_tool
def open_app(name: str) -> str:
    """Open a desktop app or website from the allowed list.

    Args:
        name: The app to open, for example calculator, notepad, browser or youtube.
    """
    key = name.strip().lower()
    if key in WEBSITES:
        webbrowser.open(WEBSITES[key])
        return f"Opened {key} in the web browser."

    platform = "win32" if sys.platform == "win32" else "darwin" if sys.platform == "darwin" else "linux"
    apps = APPS[platform]
    if key not in apps:
        allowed = ", ".join(sorted(list(apps) + list(WEBSITES)))
        return f"I'm not allowed to open '{name}'. I can open: {allowed}."
    cmd = apps[key]
    if shutil.which(cmd[0]) is None and platform != "win32":
        return f"{key} doesn't seem to be installed."
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as exc:
        return f"Could not open {key}: {exc}"
    return f"Opened {key}."
