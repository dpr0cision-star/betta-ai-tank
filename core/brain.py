"""
core/brain.py
-------------
Finley's brain: a thin wrapper around a LOCAL Ollama model.

  * Builds a system prompt that changes with Finley's hunger/cleanliness
    (well fed + clean = bubbly and helpful, hungry/dirty = sluggish and grumpy).
  * Sends recent conversation history + every registered plugin tool.
  * If the model asks to call tools, runs them and feeds the results back,
    repeating until the model gives a normal spoken answer.
  * Everything runs on a background thread (`ask_async`) so the 60 FPS tank
    never freezes while the model is thinking.

Configure with environment variables (optional):
  BETTA_MODEL   Ollama model name   (default: llama3.2)
  OLLAMA_HOST   Ollama server URL   (default: http://localhost:11434)
"""

from __future__ import annotations

import os
import re
import threading
from collections import deque
from typing import Any, Callable

from core.plugin_loader import TOOL_SCHEMAS, call_tool
from core.state import tank

try:
    import ollama
except ImportError:  # app still runs (fish just can't talk) if ollama isn't installed
    ollama = None

# Recommended: llama3.2 (any PC), qwen3:4b (8 GB+ RAM), qwen3:8b (gaming GPU). See README.
DEFAULT_MODEL = os.environ.get("BETTA_MODEL", "llama3.2")
MAX_TOOL_ROUNDS = 4          # safety limit on tool-call loops
HISTORY_TURNS = 8            # how many back-and-forth exchanges to remember


def _get(obj: Any, key: str, default: Any = None) -> Any:
    """Read a field from an ollama response whether it's an object or a dict."""
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def clean_for_speech(text: str, max_sentences: int = 3) -> str:
    """Strip markdown / emoji-ish junk and keep it short enough to say aloud."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)   # reasoning models
    text = re.sub(r"[*_#`>~\[\]|]", "", text)
    text = re.sub(r"[^\x00-\u024F\u2018-\u201F\u2026 ]", "", text)     # drop emoji
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+([.,!?])", r"\1", text)
    sentences = re.split(r"(?<=[.!?])\s+", text)
    return " ".join(sentences[:max_sentences]).strip()


class Brain:
    def __init__(self, model: str = DEFAULT_MODEL):
        self.model = model
        self.history: deque[dict[str, str]] = deque(maxlen=HISTORY_TURNS * 2)
        self.is_thinking = False
        self.tools_supported = True
        self.think_supported = True
        self.client = ollama.Client(host=os.environ.get("OLLAMA_HOST")) if ollama else None

    # ---- personality -------------------------------------------------------
    def build_system_prompt(self) -> str:
        s = tank.snapshot()
        hunger, clean = float(s["hunger"]), float(s["cleanliness"])

        moods = []
        if hunger < 30:
            moods.append("You are VERY hungry: sluggish, a little grumpy, and you keep hinting that you want food.")
        elif hunger < 60:
            moods.append("You are getting peckish and would not mind a snack.")
        if clean < 30:
            moods.append("Your water is filthy: you feel gross and irritable and you complain the tank needs cleaning.")
        elif clean < 60:
            moods.append("Your water is a bit murky, which mildly annoys you.")
        if not moods:
            moods.append("You feel fantastic: energetic, playful, curious and eager to help.")

        from core.personas import current_persona
        style = current_persona()["style"]
        persona_line = (f"Character and accent: {style} Stay in character, but keep it easy to "
                        f"understand and still answer properly.\n") if style else (
            "Voice: talk like a normal, friendly person. No accent, no catchphrases, no funny voices.\n")
        memory_line = ""
        try:
            from plugins.memory_tools import recent_facts_text
            facts = recent_facts_text()
            if facts:
                memory_line = f"Things you remember about your owner: {facts}.\n"
        except Exception:
            pass
        from core import quests
        todo = quests.next_quests(2)
        quest_line = ""
        if todo:
            quest_line = ("Your owner is still learning what you can do. When it fits naturally (not every "
                          "reply), suggest trying one of: " + "; ".join(q["hint"] for q in todo) + ".\n")
        return (
            f"You are {s['name']}, a pet halfmoon betta fish (shimmering blue body, "
            f"big flowing red fins) living in a virtual aquarium on your owner's "
            f"second monitor. You are witty, warm and fishy (the occasional bubble pun is fine).\n"
            f"Current stats: fullness {hunger:.0f}/100, water cleanliness {clean:.0f}/100, "
            f"level {tank.level}, xp {s['xp']}. Decor in your tank: {', '.join(s['unlocked_decor'])}.\n"
            f"Mood: {' '.join(moods)}\n"
            f"{persona_line}{memory_line}{quest_line}"
            "Rules: Your replies are spoken aloud by text-to-speech, so answer in 1 to 3 short "
            "sentences of plain conversational text. Never use markdown, lists, emoji or symbols. "
            "Use your tools whenever they help: feeding yourself, checking the tank, remembering "
            "facts about your owner (use remember whenever they tell you something personal), to-do lists, "
            "reminders, focus sessions, music and volume control, PC health, finding files, weather, "
            "the clipboard, timers and opening apps. After using a tool, "
            "tell your owner what happened in plain words."
        )

    # ---- public API ----------------------------------------------------------
    def ask_async(self, text: str, on_reply: Callable[[str], None]) -> bool:
        """Answer on a background thread, then call on_reply(reply_text).

        Returns False (and does nothing) if Finley is still thinking about the last message.
        """
        if self.is_thinking:
            return False
        self.is_thinking = True

        def worker():
            try:
                reply = self.ask(text)
            finally:
                self.is_thinking = False
            on_reply(reply)

        threading.Thread(target=worker, name="brain", daemon=True).start()
        return True

    def ask(self, text: str) -> str:
        """Blocking version. Safe to call from tests or other threads."""
        if self.client is None:
            return "Blub. My brain module is missing. Please pip install ollama."

        messages: list[Any] = [{"role": "system", "content": self.build_system_prompt()}]
        messages += list(self.history)
        messages.append({"role": "user", "content": text})
        self._already_ran = self._run_intents(text, messages)

        try:
            reply = self._chat_with_tools(messages)
        except Exception as exc:  # connection refused, model missing, etc.
            print(f"[brain] Ollama error: {exc!r}")
            msg = str(exc).lower()
            if "not found" in msg and "model" in msg:
                return f"Blub. I can't find the model {self.model}. Try running ollama pull {self.model}."
            return "Blub blub. I can't reach my brain right now. Is Ollama running?"

        reply = clean_for_speech(reply) or "Blub?"
        self.history.append({"role": "user", "content": text})
        self.history.append({"role": "assistant", "content": reply})
        return reply

    # ---- internals -------------------------------------------------------------
    def _chat(self, messages: list[Any], use_tools: bool) -> Any:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            # A 4K context is plenty for short chats and keeps the model's GPU memory small.
            "options": {"temperature": 0.7, "num_predict": 200, "num_ctx": 4096},
        }
        if use_tools and self.tools_supported and TOOL_SCHEMAS:
            kwargs["tools"] = TOOL_SCHEMAS
        if self.think_supported:
            # Thinking models (qwen3, gemma4, deepseek-r1...) would otherwise spend
            # many seconds "reasoning" before every short fishy reply.
            kwargs["think"] = False
        while True:
            try:
                return self.client.chat(**kwargs)
            except TypeError:
                # Old ollama python package without the `think` argument.
                if "think" not in kwargs:
                    raise
                self.think_supported = False
                kwargs.pop("think")
            except Exception as exc:
                err = str(exc).lower()
                # Some models (e.g. older llama2/gemma builds) reject the tools field.
                if "tools" in kwargs and "does not support tools" in err:
                    print(f"[brain] {self.model} has no tool support; continuing without tools.")
                    self.tools_supported = False
                    kwargs.pop("tools")
                elif "think" in kwargs and "think" in err:
                    self.think_supported = False
                    kwargs.pop("think")
                else:
                    raise

    def _run_intents(self, text: str, messages: list[Any]) -> dict[str, str]:
        """Run the tools for clear asks ("find my files called resume") straight away.

        Small models often reply without calling the tool, so the skill silently did nothing.
        The results go to the model as a note, and the quest log gets credit.
        """
        from core import intents, quests
        ran: dict[str, str] = {}
        for name, args in intents.match(text):
            result = call_tool(name, args)
            print(f"[brain] direct {name}({args}) -> {result[:120]}")
            ran[name] = result
            if not result.startswith("Error"):
                quests.on_tool_used(name)
        if ran:
            notes = "\n".join(f"- {n}: {r}" for n, r in ran.items())
            messages.append({"role": "system", "content":
                             "You already used these tools for that message (do not run them again):\n"
                             f"{notes}\nTell your owner the result in plain words."})
        return ran

    def _chat_with_tools(self, messages: list[Any]) -> str:
        for _ in range(MAX_TOOL_ROUNDS):
            response = self._chat(messages, use_tools=True)
            message = _get(response, "message")
            tool_calls = _get(message, "tool_calls") or []
            if not tool_calls:
                return _get(message, "content", "") or ""

            # Keep the assistant's tool request in the transcript, then each result.
            messages.append(message)
            for call in tool_calls:
                fn = _get(call, "function")
                name = _get(fn, "name", "")
                args = _get(fn, "arguments", {}) or {}
                if name in getattr(self, "_already_ran", {}):
                    result = self._already_ran[name]  # don't add the same to-do twice
                else:
                    result = call_tool(name, args)
                print(f"[brain] tool {name}({args}) -> {result[:120]}")
                if not result.startswith("Error"):
                    from core import quests
                    quests.on_tool_used(name)
                messages.append({"role": "tool", "content": result, "tool_name": name})

        # Model kept calling tools; force a plain answer.
        final = self._chat(messages, use_tools=False)
        return _get(_get(final, "message"), "content", "") or ""
