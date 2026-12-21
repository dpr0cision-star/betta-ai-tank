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
    "youtube": "https://www.youtube.com",
    "spotify": "https://open.spotify.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "netflix": "https://www.netflix.com",
    "twitch": "https://www.twitch.tv",
    "reddit": "https://www.reddit.com",
}
# Browsers: (Windows "start" name, macOS app name, Linux command). "browser" = your default one.
BROWSERS = {
    "chrome": ("chrome", "Google Chrome", "google-chrome"),
    "edge": ("msedge", "Microsoft Edge", "microsoft-edge"),
    "firefox": ("firefox", "Firefox", "firefox"),
    "brave": ("brave", "Brave Browser", "brave-browser"),
    "opera": ("opera", "Opera", "opera"),
}
BROWSER_WORDS = {"browser", "web browser", "internet", "the internet", "web", "my browser",
                 "default browser", "internet browser"}


def _browser_key(key: str) -> str | None:
    if key in BROWSER_WORDS:
        return "default"
    for b in BROWSERS:
        if b in key:  # "google chrome", "chrome browser", "microsoft edge"...
            return b
    return None


def _default_browser_exe() -> str | None:
    """Windows: the program registered as the default web browser."""
    try:
        import shlex
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations"
                            r"\UrlAssociations\https\UserChoice") as k:
            prog_id = winreg.QueryValueEx(k, "ProgId")[0]
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog_id + r"\shell\open\command") as k:
            cmd = winreg.QueryValueEx(k, "")[0]
        return shlex.split(cmd, posix=False)[0].strip('"')
    except Exception:
        return None


def _open_browser(which: str) -> str:
    """Open a browser on its own start page (not some search site)."""
    try:
        if sys.platform == "win32":
            if which == "default":
                exe = _default_browser_exe()
                if exe:
                    subprocess.Popen([exe])
                    return "Opened your web browser."
                webbrowser.open("https://www.google.com")
                return "Opened your web browser."
            # "start" finds Chrome/Edge/Firefox through Windows' App Paths, like the Run box does.
            r = subprocess.run(["cmd", "/c", "start", "", BROWSERS[which][0]],
                               capture_output=True, timeout=10)
            if r.returncode != 0:
                return f"I couldn't find {which} on this PC. Is it installed?"
            return f"Opened {which}."
        if sys.platform == "darwin":
            cmd = ["open", "-a", BROWSERS[which][1]] if which != "default" else ["open", "https://www.google.com"]
        else:
            cmd = [BROWSERS[which][2]] if which != "default" else ["xdg-open", "https://www.google.com"]
        if shutil.which(cmd[0]) is None:
            return f"I couldn't find {which} on this computer."
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "Opened your web browser." if which == "default" else f"Opened {which}."
    except Exception as exc:
        return f"Could not open the browser: {exc}"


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
        name: The app to open, for example calculator, notepad, chrome, browser (the default one) or youtube.
    """
    key = name.strip().lower().removeprefix("the ").removesuffix(" app").strip()
    which = _browser_key(key)
    if which:
        return _open_browser(which)
    if key in WEBSITES:
        webbrowser.open(WEBSITES[key])
        return f"Opened {key} in the web browser."

    platform = "win32" if sys.platform == "win32" else "darwin" if sys.platform == "darwin" else "linux"
    apps = APPS[platform]
    if key not in apps:
        allowed = ", ".join(sorted(list(apps) + list(WEBSITES) + list(BROWSERS) + ["browser"]))
        return f"I'm not allowed to open '{name}'. I can open: {allowed}."
    cmd = apps[key]
    if shutil.which(cmd[0]) is None and platform != "win32":
        return f"{key} doesn't seem to be installed."
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as exc:
        return f"Could not open {key}: {exc}"
    return f"Opened {key}."
