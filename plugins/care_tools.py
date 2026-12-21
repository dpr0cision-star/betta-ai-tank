"""
plugins/care_tools.py
---------------------
Lets Finley take care of himself when his owner asks ("Finley, have a snack!").

Tools never touch Pygame directly. They change stats through `tank` and ask
the GUI to animate things through `post_event`.
"""

from core.plugin_loader import register_tool
from core.state import XP_PER_LEVEL, post_event, tank


@register_tool
def feed_fish(pellets: int = 3) -> str:
    """Drop food pellets into the tank so the fish can eat.

    Args:
        pellets: How many pellets to drop, between 1 and 6.
    """
    pellets = max(1, min(6, int(pellets)))
    if tank.get("hunger") >= 95:
        post_event("feed", count=1)
        return "Dropped 1 pellet, but the fish is already completely full. Overfeeding dirties the water."
    post_event("feed", count=pellets)
    return f"Dropped {pellets} pellets into the tank. The fish will swim over and eat them."


@register_tool
def clean_tank() -> str:
    """Clean the aquarium glass and water, restoring cleanliness to 100."""
    before = tank.get("cleanliness")
    post_event("clean")
    return f"Started cleaning the tank. Cleanliness was {before:.0f} and will be 100 in a moment."


@register_tool
def check_tank_status() -> str:
    """Report the fish's fullness, water cleanliness, level and decorations."""
    s = tank.snapshot()
    xp_into_level = s["xp"] % XP_PER_LEVEL
    return (
        f"Name {s['name']}. Fullness {s['hunger']:.0f} of 100. Cleanliness {s['cleanliness']:.0f} of 100. "
        f"Level {tank.level}, {xp_into_level} of {XP_PER_LEVEL} xp toward the next level. "
        f"Decor: {', '.join(s['unlocked_decor'])}."
    )
