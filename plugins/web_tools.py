"""
plugins/web_tools.py
--------------------
Quick internet lookups (the only plugin that goes online): the weather, via the free
wttr.in service, no account needed.
"""

import json
import urllib.parse
import urllib.request

from core.plugin_loader import register_tool


@register_tool
def get_weather(city: str = "") -> str:
    """Get the current weather and today's forecast for a city (needs internet).

    Args:
        city: City name, e.g. "Chicago". Empty = guess from the internet connection.
    """
    url = f"https://wttr.in/{urllib.parse.quote(city.strip())}?format=j1"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "BettaTank"})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.load(r)
    except Exception as exc:
        return f"Couldn't reach the weather service: {exc}"
    cur = data["current_condition"][0]
    area = data.get("nearest_area", [{}])[0]
    place = area.get("areaName", [{"value": city}])[0]["value"]
    today = data["weather"][0]
    return (f"{place}: {cur['weatherDesc'][0]['value']}, {cur['temp_F']} F ({cur['temp_C']} C), "
            f"feels like {cur['FeelsLikeF']} F. Today: high {today['maxtempF']} F, low {today['mintempF']} F.")
