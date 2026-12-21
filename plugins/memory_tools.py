"""
plugins/memory_tools.py
-----------------------
Finley's long-term memory about his owner: likes, plans, names, birthdays...
Saved in memory.json next to the save file (%APPDATA%\\BettaTank in the packaged app),
and the most recent facts are added to his system prompt so he brings them up naturally.
"""

import datetime
import json
import threading

from core.paths import DATA_DIR
from core.plugin_loader import register_tool

MEMORY_PATH = DATA_DIR / "memory.json"
MAX_FACTS = 200
_lock = threading.Lock()


def load_facts() -> list[dict]:
    try:
        return json.loads(MEMORY_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(facts: list[dict]) -> None:
    MEMORY_PATH.write_text(json.dumps(facts[-MAX_FACTS:], indent=2), encoding="utf-8")


def recent_facts_text(n: int = 15) -> str:
    """Used by core/brain.py to remind Finley what he knows."""
    facts = load_facts()[-n:]
    return "; ".join(f["fact"] for f in facts)


@register_tool
def remember(fact: str) -> str:
    """Save something about the user to long-term memory (likes, plans, names, birthdays, goals).

    Args:
        fact: The thing to remember, written as a short sentence, e.g. "Joey's favorite game is Minecraft".
    """
    fact = fact.strip()
    if not fact:
        return "Nothing to remember."
    with _lock:
        facts = load_facts()
        if any(f["fact"].lower() == fact.lower() for f in facts):
            return f"I already remember that: {fact}"
        facts.append({"fact": fact, "date": datetime.date.today().isoformat()})
        _save(facts)
    return f"Saved to memory: {fact}"


@register_tool
def recall(topic: str = "") -> str:
    """Look up what you remember about the user, optionally about one topic.

    Args:
        topic: Optional word to search for, e.g. "games" or "birthday". Empty = everything.
    """
    facts = load_facts()
    if topic.strip():
        words = [w for w in topic.lower().split() if len(w) > 2]
        facts = [f for f in facts if any(w in f["fact"].lower() for w in words)] or facts[-10:]
    if not facts:
        return "I don't have any memories saved yet."
    return "Memories: " + "; ".join(f["fact"] for f in facts[-25:])


@register_tool
def forget(fact: str) -> str:
    """Delete a memory the user wants you to forget.

    Args:
        fact: Words from the memory to delete.
    """
    words = fact.lower().strip()
    with _lock:
        facts = load_facts()
        keep = [f for f in facts if words not in f["fact"].lower()]
        removed = len(facts) - len(keep)
        _save(keep)
    return f"Forgot {removed} memory." if removed == 1 else f"Forgot {removed} memories."
