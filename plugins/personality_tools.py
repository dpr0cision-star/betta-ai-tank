"""
plugins/personality_tools.py
----------------------------
Lets you ask Finley to change his accent / personality ("talk like a pirate!").
The accents themselves live in core/personas.py.
"""

from core.personas import PERSONAS
from core.plugin_loader import register_tool
from core.state import post_event, tank


@register_tool
def set_accent(style: str) -> str:
    """Change the fish's accent and personality when the user asks for one.

    Args:
        style: One of: italian, pirate, french, posh, surfer, smooth.
    """
    key = style.strip().lower().replace(" ", "")
    aliases = {"italianchef": "italian", "british": "posh", "english": "posh", "normal": "smooth",
               "dude": "surfer", "surf": "surfer", "pirates": "pirate"}
    key = aliases.get(key, key)
    if key not in PERSONAS:
        return f"Unknown accent '{style}'. Available: {', '.join(PERSONAS)}."
    tank.set("persona", key)
    post_event("toast", text=f"Accent: {PERSONAS[key]['label']}")
    return (f"Switched to the {PERSONAS[key]['label']} accent. Reply in that new style from now on, "
            f"starting with this reply.")
