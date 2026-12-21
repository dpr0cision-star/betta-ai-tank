"""
core/quests.py
--------------
The quest log: a tutorial that teaches everything Finley can do. Each quest is finished
the first time you use that ability (a tool Finley calls, or a button/key you press) and
gives XP, so learning the app levels Finley up and unlocks tank decor.

Add a quest: append to QUESTS. "tool" quests finish when Finley successfully runs that
plugin tool; "action" quests finish when main.py reports that action.
Progress is saved in tank_state.json under "quests_done".
"""

from __future__ import annotations

from core.state import post_event, tank

# id, title shown in the log, what to try, XP, trigger kind, trigger name(s)
QUESTS: list[dict] = [
    {"id": "hello", "title": "Say hello", "hint": "Type hi in the chat bar and press Enter", "xp": 10, "action": "chat"},
    {"id": "feed", "title": "Feed Finley", "hint": "Press Feed (F1) or click in the water", "xp": 10, "action": "feed"},
    {"id": "status", "title": "Check on him", "hint": "Ask: How are you feeling?", "xp": 15, "tool": "check_tank_status"},
    {"id": "mic", "title": "Talk with your voice", "hint": "Press Talk (F3) and speak", "xp": 20, "action": "mic"},
    {"id": "accent", "title": "Pick his voice", "hint": "Press F4 for male/female voices (or say: use a female voice)", "xp": 15, "tool": "set_accent", "action": "accent"},
    {"id": "clean", "title": "Clean the tank", "hint": "Press Clean (F2) or ask him to clean up", "xp": 15, "tool": "clean_tank", "action": "clean"},
    {"id": "remember", "title": "Teach him about you", "hint": "Say: remember that my favorite game is ...", "xp": 25, "tool": "remember"},
    {"id": "recall", "title": "Test his memory", "hint": "Ask: what do you remember about me?", "xp": 15, "tool": "recall"},
    {"id": "todo", "title": "Make a to-do list", "hint": "Say: add finish homework to my to-do list", "xp": 20, "tool": "add_todo"},
    {"id": "todo_done", "title": "Tick something off", "hint": "Say: I finished my homework", "xp": 15, "tool": "complete_todo"},
    {"id": "reminder", "title": "Set a reminder", "hint": "Say: remind me in 10 minutes to stretch", "xp": 20, "tool": "set_reminder"},
    {"id": "focus", "title": "Focus session", "hint": "Say: start a 25 minute focus session", "xp": 20, "tool": "start_focus_session"},
    {"id": "time", "title": "Ask the time", "hint": "Ask: what time is it?", "xp": 10, "tool": "get_current_time"},
    {"id": "clipboard", "title": "Share your clipboard", "hint": "Copy some text, then ask: what's on my clipboard?", "xp": 15, "tool": "read_clipboard"},
    {"id": "app", "title": "Open an app", "hint": "Say: open the calculator", "xp": 15, "tool": "open_app"},
    {"id": "music", "title": "Be your DJ", "hint": "Play some music, then say: pause the music or next song", "xp": 20, "tool": "media_control"},
    {"id": "volume", "title": "Volume control", "hint": "Say: turn the volume down", "xp": 15, "tool": "set_volume"},
    {"id": "pc", "title": "PC checkup", "hint": "Ask: how's my PC doing?", "xp": 20, "tool": "pc_health"},
    {"id": "files", "title": "Find a file", "hint": "Say: find my files called resume", "xp": 20, "tool": "find_files"},
    {"id": "weather", "title": "Weather report", "hint": "Ask: what's the weather in Chicago?", "xp": 15, "tool": "get_weather"},
    {"id": "view", "title": "Reshape the tank", "hint": "Press View (F6): landscape, portrait or widescreen", "xp": 10, "action": "layout"},
]
_BY_ID = {q["id"]: q for q in QUESTS}


def done_ids() -> list[str]:
    return list(tank.get("quests_done", []) or [])


def _complete(q: dict) -> None:
    done = done_ids()
    if q["id"] in done:
        return
    done.append(q["id"])
    tank.set("quests_done", done)
    # main.py grants the XP (so level-ups and decor unlocks show up) and announces it.
    post_event("quest", id=q["id"])


def on_tool_used(name: str) -> None:
    """Called after Finley successfully runs a tool."""
    for q in QUESTS:
        if q.get("tool") == name:
            _complete(q)


def on_action(name: str) -> None:
    """Called by main.py when the user presses a button or key (feed, clean, mic, ...)."""
    for q in QUESTS:
        if q.get("action") == name:
            _complete(q)


def get(qid: str) -> dict | None:
    return _BY_ID.get(qid)


def next_quests(n: int = 2) -> list[dict]:
    done = set(done_ids())
    return [q for q in QUESTS if q["id"] not in done][:n]


def progress() -> tuple[int, int]:
    return len(set(done_ids()) & set(_BY_ID)), len(QUESTS)


def for_display() -> list[list]:
    """[title, hint, done, xp] for every quest, in order."""
    done = set(done_ids())
    return [[q["title"], q["hint"], q["id"] in done, q["xp"]] for q in QUESTS]
