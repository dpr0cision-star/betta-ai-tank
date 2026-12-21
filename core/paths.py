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
