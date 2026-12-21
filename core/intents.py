"""
core/intents.py
---------------
Plain-English shortcuts for Finley's skills.

Small models (like qwen3:4b on 8 GB cards) often answer from the system prompt instead of
calling a tool, so "find my files called resume" got a chatty reply and nothing happened.
Before the AI sees a message, match() looks for the obvious asks below and the brain runs
those tools directly. The AI then just puts the result into words, and the quest log
always gets credit.

Add one: append (regex, tool name, function(match) -> args dict). Patterns are matched
against the lower-cased message with punctuation at the ends stripped.
"""

from __future__ import annotations

import re
from typing import Callable

Args = Callable[[re.Match], dict]

_NUM = r"(\d+(?:\.\d+)?|a|an|one|two|three|five|ten|fifteen|twenty|thirty|half an?)"
_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "five": 5, "ten": 10, "fifteen": 15,
          "twenty": 20, "thirty": 30, "half a": 0.5, "half an": 0.5}


def _num(s: str | None, default: float) -> float:
    if not s:
        return default
    s = s.strip()
    try:
        return float(s)
    except ValueError:
        return float(_WORDS.get(s, default))


def _minutes(m: re.Match) -> float:
    n = _num(m.group("n"), 10)
    unit = (m.group("unit") or "min").lower()
    if unit.startswith(("h", "hr")):
        return n * 60
    if unit.startswith("s"):
        return max(0.1, n / 60)
    return n


def _clean_name(s: str) -> str:
    s = re.sub(r"\b(my|the|a|any|all|files?|documents?|docs?|called|named|with|in the name|"
               r"that are|that is|for)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip(" '\"")


def _todo_item(s: str) -> str:
    return re.sub(r"^(my|the|doing|with)\s+", "", s.strip()).strip()


INTENTS: list[tuple[str, str, Args]] = [
    # pet care
    (r"\bhow (are|r) (you|u)\b|how('?s| is) (it going|finley|my fish)|how (are you|do you) feel|"
     r"\bcheck (on )?(you|him|finley|the tank|your (stats|tank|water))|\byour (stats|status)\b|"
     r"\btank status\b|\bare you (hungry|ok|okay|happy|dirty)\b",
     "check_tank_status", lambda m: {}),
    # memory
    (r"what do you (remember|know) about me|what have i told you|test (your|his) memory|"
     r"do you remember (anything|me|what)|what do you remember",
     "recall", lambda m: {}),
    (r"\bdo you (?:remember|know) (?:my |what my |when my |about my )(?P<topic>.{2,})",
     "recall", lambda m: {"topic": m.group("topic")}),
    (r"^(?:please |hey finley,? |finley,? )?(?:remember|don'?t forget|note) (?:that )?(?P<fact>.{3,})",
     "remember", lambda m: {"fact": m.group("fact")}),
    (r"^(?:please )?forget (?:that |about )?(?P<fact>.{3,})",
     "forget", lambda m: {"fact": m.group("fact")}),
    # to-dos
    (r"\badd (?P<item>.+?) to (?:my |the )?(?:to-?do|todo|task)s?(?: list)?\b",
     "add_todo", lambda m: {"item": m.group("item")}),
    (r"\bput (?P<item>.+?) on (?:my |the )?(?:to-?do|todo|task) list\b",
     "add_todo", lambda m: {"item": m.group("item")}),
    (r"^(?:i )?(?:just |finally |have |'ve )?(?:finished|completed|did|done with|got done with) (?P<item>.+)",
     "complete_todo", lambda m: {"item": _todo_item(m.group("item"))}),
    (r"\b(?:tick|check|cross) off (?P<item>.+)|\bmark (?P<item2>.+?) (?:as )?(?:done|complete|finished)\b",
     "complete_todo", lambda m: {"item": _todo_item(m.group("item") or m.group("item2"))}),
    (r"what('?s| is) on my (to-?do|todo|task)|\b(show|read|list|what'?s) (me )?my (to-?do|todo|task)s?( list)?\b",
     "list_todos", lambda m: {}),
    # reminders and focus
    (rf"\bremind me (?:in )?{_NUM.replace('(', '(?P<n>', 1)} ?(?P<unit>sec\w*|min\w*|hours?|hrs?|h)\b"
     r"(?: (?:to|about|that))? ?(?P<msg>.*)",
     "set_reminder", lambda m: {"minutes": _minutes(m), "message": m.group("msg") or "your reminder"}),
    (r"\bremind me (?:to |about )(?P<msg>.+?) in " + _NUM.replace("(", "(?P<n>", 1) +
     r" ?(?P<unit>sec\w*|min\w*|hours?|hrs?|h)\b",
     "set_reminder", lambda m: {"minutes": _minutes(m), "message": m.group("msg")}),
    (r"\b(?:start|begin|do|set)\b.*?(?:(?P<n>\d+)[- ]?(?:min\w*)?)?.*?\b(?:focus|pomodoro|study session)",
     "start_focus_session", lambda m: {"minutes": _num(m.group("n"), 25)}),
    # desktop
    (r"\bwhat time is it\b|\bwhat'?s the time\b|\b(current|the) time\b|\bwhat('?s| is) the date\b",
     "get_current_time", lambda m: {}),
    (r"\bclipboard\b", "read_clipboard", lambda m: {}),
    (r"^(?:please |can you |could you )?(?:open|launch|start up|run) (?:the |my |up )?(?P<app>[a-z0-9 .]+?)(?: app| for me)?$",
     "open_app", lambda m: {"name": m.group("app").strip()}),
    # music and volume
    (r"\b(?:pause|stop|resume|unpause)\b.*\b(?:music|song|track|video|playback|spotify)\b|^(?:pause|play|resume)$|"
     r"\bplay (?:the )?(?:music|song)\b",
     "media_control", lambda m: {"action": "play_pause"}),
    (r"\b(?:next|skip)(?: the| this)? (?:song|track)\b|\bskip (?:it|this)\b",
     "media_control", lambda m: {"action": "next"}),
    (r"\b(?:previous|last|go back a) (?:song|track)\b",
     "media_control", lambda m: {"action": "previous"}),
    (r"\b(?:volume (?P<d1>up|down)|turn (?:the )?(?:volume |sound |it |music )?(?P<d2>up|down)|"
     r"turn (?:the )?(?:volume|sound) (?P<d3>up|down)|(?P<d4>louder|quieter)|(?P<d5>un)?mute)\b",
     "set_volume", lambda m: {"change": "mute" if (m.group(0).endswith("mute")) else
                                ("up" if "up" in m.group(0) or "louder" in m.group(0) else "down")}),
    (r"how('?s| is) my (pc|computer|rig)|\b(pc|computer) (health|check ?up|check|status|doing)\b|"
     r"\bcheck (on )?my (pc|computer)\b|\b(gpu|cpu|ram) (usage|temp\w*)\b",
     "pc_health", lambda m: {}),
    # files
    (r"\b(?:find|search for|look for|locate)\b (?P<what>.+)|\bwhere(?:'s| is| are) my (?P<what2>.+?) files?\b",
     "find_files", lambda m: {"name": _clean_name(m.group("what") or m.group("what2"))}),
    # weather
    (r"\bweather\b(?: (?:like )?(?:in|for|at) (?P<city>[a-z .'-]+))?|\b(?:is it|will it) (?:going to )?(?:rain|snow)",
     "get_weather", lambda m: {"city": (m.groupdict().get("city") or "").replace("today", "").strip()}),
    # voice and accents
    (r"\b(?:talk|speak|sound) (?:like (?:a |an )?)?(?P<s>pirate|french|italian|posh|british|surfer|normal|normally|natural)\b|"
     r"\b(?:use|switch to|try|change to) (?:a |an |the |your )?(?P<s2>female|male|woman|man|girl|guy|heart|bella|emma|"
     r"george|fenrir|michael|normal|natural|deeper|british|pirate|french|italian|posh|surfer)(?:'s)?(?: voice| accent)?\b|"
     r"\bbe (?:a )?(?P<s3>pirate|french|italian chef|posh|surfer)\b",
     "set_accent", lambda m: {"style": {"deeper": "fenrir", "british": "george", "italian chef": "italian"}.get(
         m.group("s") or m.group("s2") or m.group("s3"), m.group("s") or m.group("s2") or m.group("s3"))}),
]
_COMPILED = [(re.compile(p), tool, fn) for p, tool, fn in INTENTS]


def match(text: str) -> list[tuple[str, dict]]:
    """[(tool_name, args)] for the clear asks in text, at most one per tool."""
    t = re.sub(r"\s+", " ", text.lower()).strip(" .!?,")
    out: list[tuple[str, dict]] = []
    seen: set[str] = set()
    for rx, tool, fn in _COMPILED:
        if tool in seen:
            continue
        m = rx.search(t)
        if not m:
            continue
        try:
            args = fn(m)
        except Exception:
            continue
        if any(isinstance(v, str) and not v.strip() and k in ("name", "item", "fact", "app") for k, v in args.items()):
            continue
        seen.add(tool)
        out.append((tool, args))
    # "start a 25 minute focus session" is not "open an app"; "remind me" is not "remember".
    if "start_focus_session" in seen or "set_reminder" in seen:
        out = [o for o in out if o[0] != "open_app"]
    if "find_files" in seen and "set_accent" in seen:
        out = [o for o in out if o[0] != "set_accent"]
    return out
