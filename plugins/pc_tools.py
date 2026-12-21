"""
plugins/pc_tools.py
-------------------
Control and check the PC: media keys (play/pause, next, previous), volume, a health
report (CPU, memory, disk, NVIDIA GPU temperature) and locking the screen.
Media and volume use the keyboard's media keys, so they work with Spotify, YouTube,
games and most players. Windows only for the keys; the health check works everywhere.
"""

import shutil
import subprocess
import sys

from core.plugin_loader import register_tool

try:
    import psutil
except ImportError:
    psutil = None

VK = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2,
      "volume_up": 0xAF, "volume_down": 0xAE, "mute": 0xAD}


def _press(vk: int, times: int = 1) -> bool:
    if sys.platform != "win32":
        return False
    import ctypes
    user32 = ctypes.windll.user32
    for _ in range(times):
        user32.keybd_event(vk, 0, 1, 0)          # key down (extended)
        user32.keybd_event(vk, 0, 1 | 2, 0)      # key up
    return True


@register_tool
def media_control(action: str) -> str:
    """Control music or video playback (Spotify, YouTube, games...).

    Args:
        action: One of play_pause, next, previous, stop.
    """
    key = action.strip().lower().replace(" ", "_").replace("-", "_")
    key = {"play": "play_pause", "pause": "play_pause", "resume": "play_pause", "skip": "next",
           "next_song": "next", "back": "previous", "prev": "previous"}.get(key, key)
    if key not in ("play_pause", "next", "previous", "stop"):
        return "I can do: play_pause, next, previous or stop."
    if not _press(VK[key]):
        return "Media keys only work on Windows."
    return f"Pressed {key.replace('_', '/')}."


@register_tool
def set_volume(change: str, steps: int = 5) -> str:
    """Turn the computer's volume up or down, or mute/unmute it.

    Args:
        change: up, down or mute.
        steps: How much to change (each step is about 2 percent, default 5).
    """
    c = change.strip().lower()
    steps = max(1, min(50, int(steps)))
    if c.startswith("up") or c in ("louder", "raise"):
        ok, what = _press(VK["volume_up"], steps), f"Volume up {steps * 2}%"
    elif c.startswith("down") or c in ("quieter", "lower"):
        ok, what = _press(VK["volume_down"], steps), f"Volume down {steps * 2}%"
    elif "mute" in c:
        ok, what = _press(VK["mute"]), "Toggled mute"
    else:
        return "Say up, down or mute."
    return what + "." if ok else "Volume keys only work on Windows."


def _gpu() -> str:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return ""
    try:
        out = subprocess.run([exe, "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
        name, temp, util, used, total = [p.strip() for p in out.splitlines()[0].split(",")]
        return f"GPU {name}: {temp} C, {util}% busy, {int(used) / 1024:.1f} of {int(total) / 1024:.0f} GB memory used."
    except Exception:
        return ""


@register_tool
def pc_health() -> str:
    """Check how the computer is doing: CPU and memory use, disk space, GPU temperature."""
    parts = []
    if psutil:
        parts.append(f"CPU {psutil.cpu_percent(interval=0.5):.0f}% busy.")
        mem = psutil.virtual_memory()
        parts.append(f"Memory {mem.percent:.0f}% used ({mem.used / 2**30:.1f} of {mem.total / 2**30:.0f} GB).")
        try:
            disk = psutil.disk_usage("C:\\" if sys.platform == "win32" else "/")
            parts.append(f"Main drive {disk.free / 2**30:.0f} GB free of {disk.total / 2**30:.0f} GB.")
        except OSError:
            pass
        top = sorted(psutil.process_iter(["name", "memory_info"]),
                     key=lambda p: p.info["memory_info"].rss if p.info.get("memory_info") else 0, reverse=True)[:3]
        parts.append("Biggest apps: " + ", ".join(p.info["name"] for p in top if p.info.get("name")) + ".")
    gpu = _gpu()
    if gpu:
        parts.append(gpu)
    if not parts:
        return "I can't read the PC's stats here (psutil is not installed)."
    return " ".join(parts)


@register_tool
def lock_computer() -> str:
    """Lock the computer screen (the user logs back in with their password)."""
    if sys.platform != "win32":
        return "Locking only works on Windows."
    import ctypes
    ctypes.windll.user32.LockWorkStation()
    return "Locked the computer."
