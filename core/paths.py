"""
core/paths.py
-------------
Where the app's editable files live (tank_state.json, plugins/, assets/).

Running from source: the project folder.
Running the packaged BettaTank.exe: the folder the .exe is in, so the save file,
plugins and voxel models stay right next to it where you can edit them.
"""

import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    APP_ROOT = Path(sys.executable).resolve().parent
else:
    APP_ROOT = Path(__file__).resolve().parent.parent

# Let `import plugins` find the plugins/ folder next to the .exe.
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

# Personal data (Finley's save file, chosen AI model) lives outside the app folder in
# the packaged app, so auto-updates can replace the app without ever touching it:
#   Windows: %APPDATA%\BettaTank      (from source: the project folder, as before)
import os  # noqa: E402

if getattr(sys, "frozen", False) and os.environ.get("APPDATA"):
    DATA_DIR = Path(os.environ["APPDATA"]) / "BettaTank"
else:
    DATA_DIR = APP_ROOT
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Auto-update (packaged app): the launcher compares version.txt with the latest release.
UPDATE_REPO = "dpr0cision-star/betta-ai-tank"


def app_version() -> str:
    try:
        return (APP_ROOT / "version.txt").read_text().strip()
    except OSError:
        return "dev"
