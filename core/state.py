"""
core/state.py
-------------
Shared, thread-safe pet state plus a tiny event queue.

Why this file exists:
  * The Pygame loop (main thread), the Ollama brain (worker thread) and plugin
    tools (called from the brain thread) all need to read/change Finley's stats.
    `TankState` wraps the data in a lock so nobody trips over anybody else.
  * Plugins must never touch Pygame directly (Pygame is not thread-safe).
    Instead they call `post_event(...)`, and main.py drains `ui_events` once per
    frame and does the visual work (dropping pellets, wiping the glass, etc).

Stat meanings (all 0-100):
  hunger       100 = completely full / well fed, 0 = starving
  cleanliness  100 = sparkling water,           0 = swamp
"""

from __future__ import annotations

import json
import os
import queue
import threading
import time
from pathlib import Path
from typing import Any

from core.paths import APP_ROOT, DATA_DIR  # noqa: E402

STATE_PATH = DATA_DIR / "tank_state.json"
# First run of the packaged app: start from the tank_state.json shipped next to the .exe, if any.
if not STATE_PATH.exists() and (APP_ROOT / "tank_state.json").exists():
    import shutil
    shutil.copy(APP_ROOT / "tank_state.json", STATE_PATH)

# ---- Tunable game balance -------------------------------------------------
HUNGER_DECAY_PER_MIN = 0.8        # how fast Finley gets hungry while the app runs
CLEAN_DECAY_PER_MIN = 0.4         # how fast the water gets dirty while the app runs
OFFLINE_DECAY_FACTOR = 0.25       # decay while the app is closed (gentler)
OFFLINE_FLOOR = 15.0              # offline decay never drops a stat below this
XP_PER_LEVEL = 100

# Decor unlocked when reaching a level. Add new items here AND a draw function
# in main.py's DECOR_DRAWERS dict.
DECOR_UNLOCKS: dict[int, str] = {
    1: "plant",
    2: "rock",
    3: "moss_ball",
    4: "castle",
    5: "driftwood",
}

DEFAULTS: dict[str, Any] = {
    "name": "Finley",
    "hunger": 80.0,
    "cleanliness": 90.0,
    "xp": 0,
    "unlocked_decor": ["plant"],
    "persona": "natural",          # accent / personality, see core/personas.py
    "persona_v": 2,                # 2 = the natural voice became the default
    "quests_done": [],             # tutorial quests finished, see core/quests.py
    "last_saved": None,
}


class TankState:
    """Lock-protected wrapper around the dict stored in tank_state.json."""

    def __init__(self, path: Path = STATE_PATH):
        self.path = Path(path)
        self._lock = threading.RLock()
        self.data: dict[str, Any] = dict(DEFAULTS)
        self.load()

    # ---- persistence --------------------------------------------------------
    def load(self) -> None:
        with self._lock:
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                self.data = {**DEFAULTS, **loaded}
                if loaded.get("persona_v", 1) < 2:
                    # Older saves started on the Italian chef accent; switch everyone to the
                    # natural voice once. Accents stay available with F4.
                    self.data["persona"] = "natural"
                    self.data["persona_v"] = 2
            except FileNotFoundError:
                self.data = dict(DEFAULTS)
            except (json.JSONDecodeError, OSError) as exc:
                print(f"[state] Could not read {self.path.name} ({exc}); starting fresh.")
                self.data = dict(DEFAULTS)
            self._apply_offline_decay()

    def save(self) -> None:
        with self._lock:
            self.data["last_saved"] = time.time()
            tmp = self.path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)  # atomic: never leaves a half-written file

    def _apply_offline_decay(self) -> None:
        """Let a little time pass for the hours the app was closed."""
        last = self.data.get("last_saved")
        if not last:
            return
        minutes = max(0.0, (time.time() - float(last)) / 60.0)
        for key, rate in (("hunger", HUNGER_DECAY_PER_MIN), ("cleanliness", CLEAN_DECAY_PER_MIN)):
            current = float(self.data[key])
            if current <= OFFLINE_FLOOR:
                continue
            decayed = current - minutes * rate * OFFLINE_DECAY_FACTOR
            self.data[key] = max(OFFLINE_FLOOR, decayed)

    # ---- accessors ----------------------------------------------------------
    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            self.data[key] = value

    def snapshot(self) -> dict[str, Any]:
        """A copy that is safe to read without holding the lock."""
        with self._lock:
            return dict(self.data, unlocked_decor=list(self.data["unlocked_decor"]))

    def adjust(self, key: str, delta: float, lo: float = 0.0, hi: float = 100.0) -> float:
        """Add `delta` to a 0-100 stat and clamp it. Returns the new value."""
        with self._lock:
            value = min(hi, max(lo, float(self.data.get(key, 0)) + delta))
            self.data[key] = value
            return value

    @property
    def level(self) -> int:
        return int(self.get("xp", 0)) // XP_PER_LEVEL + 1

    def add_xp(self, amount: int) -> list[str]:
        """Grant XP. Returns any decor items that were newly unlocked."""
        with self._lock:
            self.data["xp"] = int(self.data.get("xp", 0)) + int(amount)
            new_items = []
            for lvl, item in DECOR_UNLOCKS.items():
                if self.level >= lvl and item not in self.data["unlocked_decor"]:
                    self.data["unlocked_decor"].append(item)
                    new_items.append(item)
            return new_items


# One shared instance for the whole app.
tank = TankState()

# ---- UI event queue (worker threads -> Pygame main thread) -----------------
ui_events: "queue.Queue[dict[str, Any]]" = queue.Queue()


def post_event(kind: str, **payload: Any) -> None:
    """Ask the GUI to do something on its next frame.

    Known kinds handled by main.py:
      feed   {count: int}     drop pellets into the tank
      clean  {}               run the glass-wiping animation
      say    {text: str}      show a speech bubble and speak it aloud
      toast  {text: str}      small notification under the HUD
      heard  {text: str}      (internal) speech-to-text result
      reply  {text: str}      (internal) brain finished answering
      quest  {id: str}        a tutorial quest was finished (core/quests.py)
      xp     {amount: int}    grant XP (e.g. a finished focus session)
    """
    ui_events.put({"type": kind, **payload})
