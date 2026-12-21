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
    """Change the fish's voice, or put on a fun accent, ONLY when the user asks for it.

    Args:
        style: A natural voice: natural (Michael, male, default), heart (female), fenrir (deep male),
            bella (female), george (British male), emma (British female). Or a fun accent the user
            asked for: italian, pirate, french, posh, surfer.
    """
    key = style.strip().lower().replace(" ", "")
    aliases = {"italianchef": "italian", "british": "posh", "english": "posh", "normal": "natural", "normally": "natural", "natural": "natural", "michael": "natural", "male": "natural", "female": "heart", "woman": "heart", "man": "natural", "girl": "heart", "guy": "natural", "smooth": "natural", "default": "natural", "none": "natural", "regular": "natural",
               "dude": "surfer", "surf": "surfer", "pirates": "pirate"}
    key = aliases.get(key, key)
    if key not in PERSONAS:
        return f"Unknown accent '{style}'. Available: {', '.join(PERSONAS)}."
    tank.set("persona", key)
    p = PERSONAS[key]
    if p.get("natural"):
        post_event("toast", text=f"Voice: {p['label']}")
        return (f"Switched to the {p['label']} voice. Talk normally from now on, with no accent "
                f"or catchphrases.")
    post_event("toast", text=f"Accent: {p['label']}  (say 'talk normally' to go back)")
    return (f"Switched to the {p['label']} accent. Reply in that new style from now on, "
            f"starting with this reply.")
