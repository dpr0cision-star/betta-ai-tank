"""
core/plugin_loader.py
---------------------
The plug-and-play tool system.

Writing a new AI ability is just:

    # plugins/my_cool_tools.py
    from core.plugin_loader import register_tool

    @register_tool
    def roll_dice(sides: int = 6) -> str:
        '''Roll a die and return the result.

        Args:
            sides: How many sides the die has.
        '''
        import random
        return f"You rolled a {random.randint(1, sides)}"

Restart the app and Finley can now roll dice. No edits to main.py or core/.

How it works:
  * `@register_tool` stores the function in TOOL_REGISTRY (name -> function)
    and builds an Ollama/OpenAI-style JSON schema from the function's type hints
    and Google-style docstring, appended to TOOL_SCHEMAS.
  * `load_all_plugins()` imports every module inside plugins/, which runs
    the decorators.
  * `call_tool()` is used by brain.py to safely run whatever the model asked for.
"""

from __future__ import annotations

import importlib
import inspect
import pkgutil
import re
import traceback
import typing
from typing import Any, Callable

TOOL_REGISTRY: dict[str, Callable[..., Any]] = {}
TOOL_SCHEMAS: list[dict[str, Any]] = []

_JSON_TYPES = {int: "integer", float: "number", str: "string", bool: "boolean",
               list: "array", dict: "object"}


# ---------------------------------------------------------------------------
# Docstring + type hint -> JSON schema
# ---------------------------------------------------------------------------
def _parse_docstring(doc: str) -> tuple[str, dict[str, str]]:
    """Return (summary, {arg_name: description}) from a Google-style docstring."""
    doc = inspect.cleandoc(doc or "")
    summary_lines, arg_docs, in_args, current = [], {}, False, None
    for line in doc.splitlines():
        stripped = line.strip()
        if re.match(r"^(Args|Arguments|Parameters):\s*$", stripped):
            in_args = True
            continue
        if re.match(r"^(Returns|Raises|Yields|Examples?):\s*$", stripped):
            in_args = False
            continue
        if in_args:
            m = re.match(r"^(\w+)\s*(\([^)]*\))?\s*:\s*(.*)$", stripped)
            if m:
                current = m.group(1)
                arg_docs[current] = m.group(3)
            elif current and stripped:
                arg_docs[current] += " " + stripped
        elif not arg_docs and stripped:
            summary_lines.append(stripped)
    return " ".join(summary_lines), arg_docs


def _json_type(hint: Any) -> str:
    origin = typing.get_origin(hint)
    if origin is typing.Union or str(origin) == "types.UnionType":   # Optional[int], int | None
        args = [a for a in typing.get_args(hint) if a is not type(None)]
        return _json_type(args[0]) if args else "string"
    return _JSON_TYPES.get(origin or hint, "string")


def build_schema(func: Callable[..., Any]) -> dict[str, Any]:
    summary, arg_docs = _parse_docstring(func.__doc__ or "")
    hints = typing.get_type_hints(func)
    properties, required = {}, []
    for name, param in inspect.signature(func).parameters.items():
        if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
            continue
        properties[name] = {
            "type": _json_type(hints.get(name, str)),
            "description": arg_docs.get(name, ""),
        }
        if param.default is inspect.Parameter.empty:
            required.append(name)
    return {
        "type": "function",
        "function": {
            "name": func.__name__,
            "description": summary or func.__name__.replace("_", " "),
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def register_tool(func: Callable[..., Any]) -> Callable[..., Any]:
    """Decorator: expose a plain Python function to the AI fish as a tool."""
    name = func.__name__
    TOOL_REGISTRY[name] = func
    # Replace any older schema with the same name (safe if a plugin is reloaded).
    TOOL_SCHEMAS[:] = [s for s in TOOL_SCHEMAS if s["function"]["name"] != name]
    TOOL_SCHEMAS.append(build_schema(func))
    return func


def load_all_plugins(package_name: str = "plugins") -> list[str]:
    """Import every module in the plugins package. Returns the loaded module names.

    A broken plugin is reported and skipped, so it can never crash the tank.
    """
    package = importlib.import_module(package_name)
    loaded = []
    for info in pkgutil.iter_modules(package.__path__):
        if info.name.startswith("_"):
            continue  # convention: _draft_plugin.py is ignored
        full_name = f"{package_name}.{info.name}"
        try:
            importlib.import_module(full_name)
            loaded.append(info.name)
        except Exception:
            print(f"[plugins] Failed to load {full_name}:\n{traceback.format_exc()}")
    print(f"[plugins] Loaded {loaded} -> tools: {sorted(TOOL_REGISTRY)}")
    return loaded


def _coerce(value: Any, hint: Any) -> Any:
    """Small models sometimes send "3" instead of 3. Fix the obvious cases."""
    target = typing.get_args(hint)[0] if typing.get_origin(hint) is typing.Union else hint
    try:
        if target is bool and isinstance(value, str):
            return value.strip().lower() in ("true", "yes", "1")
        if target in (int, float) and isinstance(value, str):
            return target(float(value))
        if target is int and isinstance(value, float):
            return int(value)
    except ValueError:
        pass
    return value


def call_tool(name: str, arguments: dict[str, Any] | None) -> str:
    """Run a registered tool and always return a string (errors included)."""
    func = TOOL_REGISTRY.get(name)
    if func is None:
        return f"Error: there is no tool named '{name}'."
    arguments = dict(arguments or {})
    hints = typing.get_type_hints(func)
    params = inspect.signature(func).parameters
    clean_args = {k: _coerce(v, hints.get(k, str)) for k, v in arguments.items() if k in params}
    try:
        result = func(**clean_args)
    except Exception as exc:
        traceback.print_exc()
        return f"Error running {name}: {exc}"
    return "Done." if result is None else str(result)
