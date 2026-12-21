"""
plugins/planner_tools.py
------------------------
To-do list, reminders and focus sessions (Pomodoro). The to-do list is saved in
todo.json next to the save file. Reminders and focus sessions last while the app is open.
"""

import json
import threading

from core.paths import DATA_DIR
from core.plugin_loader import register_tool
from core.state import post_event

TODO_PATH = DATA_DIR / "todo.json"
_lock = threading.Lock()


def _load() -> list[dict]:
    try:
        return json.loads(TODO_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(items: list[dict]) -> None:
    TODO_PATH.write_text(json.dumps(items, indent=2), encoding="utf-8")


@register_tool
def add_todo(item: str) -> str:
    """Add an item to the user's to-do list.

    Args:
        item: The task, e.g. "finish math homework".
    """
    item = item.strip()
    with _lock:
        items = _load()
        items.append({"item": item, "done": False})
        _save(items)
        open_count = sum(1 for i in items if not i["done"])
    post_event("toast", text=f"To-do added: {item}")
    return f"Added '{item}'. There are {open_count} things on the list."


@register_tool
def list_todos() -> str:
    """Read the user's to-do list."""
    items = [i["item"] for i in _load() if not i["done"]]
    if not items:
        return "The to-do list is empty."
    return "To-do list: " + "; ".join(items)


@register_tool
def complete_todo(item: str) -> str:
    """Tick off (complete) an item on the to-do list.

    Args:
        item: Words from the task that was finished.
    """
    words = [w for w in item.lower().split() if len(w) > 2] or [item.lower()]
    with _lock:
        items = _load()
        for i in items:
            if not i["done"] and any(w in i["item"].lower() for w in words):
                i["done"] = True
                _save([x for x in items if not x["done"]] + [x for x in items if x["done"]][-30:])
                post_event("toast", text=f"Done: {i['item']}")
                post_event("xp", amount=5)
                return f"Ticked off '{i['item']}'. Nice work!"
    return f"I couldn't find '{item}' on the to-do list. " + list_todos()


@register_tool
def set_reminder(minutes: float, message: str) -> str:
    """Remind the user about something after a number of minutes (Finley says it out loud).

    Args:
        minutes: How many minutes from now.
        message: What to remind them about, e.g. "take the pizza out".
    """
    minutes = max(0.1, min(24 * 60.0, float(minutes)))

    def ring():
        post_event("say", text=f"Reminder! {message}")
        post_event("toast", text=f"Reminder: {message}")

    t = threading.Timer(minutes * 60, ring)
    t.daemon = True
    t.start()
    post_event("toast", text=f"Reminder in {minutes:g} min: {message}")
    return f"I'll remind you in {minutes:g} minutes: {message}. (Keep me open so I can.)"


@register_tool
def start_focus_session(minutes: float = 25, break_minutes: float = 5) -> str:
    """Start a Pomodoro focus session: work time, then Finley calls a break. Finishing earns XP.

    Args:
        minutes: Focus time in minutes (default 25).
        break_minutes: Break length announced at the end (default 5).
    """
    minutes = max(1.0, min(180.0, float(minutes)))

    def done():
        post_event("say", text=f"Focus session done, great job! Take a {break_minutes:g} minute break.")
        post_event("toast", text="Focus session complete! +20 XP")
        post_event("xp", amount=20)

    t = threading.Timer(minutes * 60, done)
    t.daemon = True
    t.start()
    post_event("toast", text=f"Focus session: {minutes:g} min")
    return f"Focus session started for {minutes:g} minutes. I'll tell you when it's break time."
