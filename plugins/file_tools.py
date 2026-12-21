"""
plugins/file_tools.py
---------------------
Find files by name in your usual folders (Desktop, Documents, Downloads, Pictures,
Music, Videos) and read small text files. Finley can only read, never change or delete,
and only inside your user folder.
"""

import os
import time
from pathlib import Path

from core.plugin_loader import register_tool

HOME = Path.home()
FOLDERS = ["Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos", "OneDrive"]
TEXT_TYPES = {".txt", ".md", ".csv", ".json", ".py", ".log", ".ini", ".cfg", ".html", ".xml", ".gd"}


@register_tool
def find_files(name: str) -> str:
    """Search the user's Desktop, Documents, Downloads, Pictures, Music and Videos for files by name.

    Args:
        name: Part of the file name to look for, e.g. "resume" or ".mp3".
    """
    needle = name.strip().lower()
    if len(needle) < 2:
        return "Give me at least two letters of the name."
    found, start = [], time.time()
    for folder in FOLDERS:
        root = HOME / folder
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in ("node_modules", "AppData")]
            for f in filenames:
                if needle in f.lower():
                    found.append(Path(dirpath) / f)
            if len(found) >= 25 or time.time() - start > 6:
                break
    if not found:
        return f"No files with '{name}' in the name in your main folders."
    found.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
    lines = [f"{p.name} (in {p.parent.relative_to(HOME)})" for p in found[:10]]
    return f"Found {len(found)}{'+' if len(found) >= 25 else ''}. Newest: " + "; ".join(lines)


@register_tool
def read_text_file(path: str) -> str:
    """Read a small text file from the user's folders (for summarising or answering questions about it).

    Args:
        path: Full path, or a file name to search for in the main folders.
    """
    p = Path(path).expanduser()
    if not p.is_absolute():
        for folder in FOLDERS:
            matches = list((HOME / folder).rglob(path)) if (HOME / folder).is_dir() else []
            if matches:
                p = matches[0]
                break
    try:
        p = p.resolve()
        p.relative_to(HOME.resolve())
    except (ValueError, OSError):
        return "I can only read files inside your user folder."
    if not p.is_file():
        return f"I couldn't find {path}."
    if p.suffix.lower() not in TEXT_TYPES:
        return f"I can only read text files ({', '.join(sorted(TEXT_TYPES))})."
    text = p.read_text(encoding="utf-8", errors="replace")
    return f"{p.name}: " + (text[:4000] + " ...(cut)" if len(text) > 4000 else text)
