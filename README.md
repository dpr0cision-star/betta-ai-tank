# AI Betta Tank 🐟

A virtual aquarium for your second monitor. Finley, a betta fish, swims around,
eats the pellets you drop, gets grumpy when the water is dirty, and talks with you
using an AI that runs **entirely on your own computer** (no accounts, no internet
needed after setup).

![Finley in his tank](assets/screenshot.png)

---

## 1. Quick start (Windows, no Python needed)

1. Download **`BettaTank-Windows.zip`** from the repository's
   [latest release](../../releases/latest) (direct link: `releases/latest/download/BettaTank-Windows.zip`).
2. Unzip it anywhere (Desktop is fine).
3. Double-click **`Start Finley.bat`**.

The first start installs **Ollama** (the local AI engine) if it's missing and downloads the
`qwen3:8b` model (~5 GB), so give it a few minutes. After that it opens in seconds and runs offline.
If Windows says "Windows protected your PC", click **More info → Run anyway**.

**Updates are automatic.** Every start checks the latest release and installs it if it's newer
(only files you haven't edited are replaced; your save in `%APPDATA%\BettaTank` is never touched).
Every change pushed to `main` is built by GitHub Actions (`.github/workflows/build-windows.yml`),
numbered automatically (`VERSION` file + build number, e.g. `1.0.7`), tested, and published as the
latest release, so every installed copy picks it up on its next start. To start a new series,
change `VERSION` (e.g. to `1.1`).

Change the AI model in `model.txt` next to `Start Finley.bat` (created on first start).

## 2. Running from the source code (to change the code itself)

Needs Python 3.10 – 3.13 (<https://www.python.org/downloads/>, tick "Add python.exe to PATH")
and Ollama (<https://ollama.com/download>).

| Computer | What to do |
|---|---|
| Windows | Double-click **`run_windows.bat`** |
| Mac | Double-click **`run_mac.command`** (if macOS blocks it: right-click → Open) |
| Linux | `./run_mac_linux.sh` |

The first launch builds a private Python environment in `.venv/`, installs the packages and
downloads the AI model. **Second monitor:** `run_windows.bat --display 1 --fullscreen` (or press **F11**).

```bash
# or by hand:
python -m venv .venv
.venv\Scripts\activate            # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
ollama pull qwen3:8b
python main.py
```

## 3. How to play

| Control | What it does |
|---|---|
| Type + **Enter** | Talk to Finley. He swims to the glass and answers out loud. |
| **Feed** button / F1 | Drops pellets. Eating fills the *Fed* bar and earns XP. |
| Click in the water | Drops one pellet exactly there. |
| **Clean Tank** / F2 | Wipes the tank. The water turns greener as it gets dirty. |
| **Talk (Mic)** / F3 | Speak instead of typing (stops when you stop talking). |
| F4 | Change Finley's voice (natural male and female voices) |
| F6 | Tank shape: fit my screen, landscape, portrait (e.g. a 1080x1920 screen) or widescreen |
| F7 | Quest log: a tutorial of everything Finley can do. Trying each one earns XP |
| F8 | Graphics quality: Low / Medium / High (Low is the default on cards under 12 GB) |
| F11 | Fullscreen on/off |
| Ctrl+V | Paste into the chat bar |
| Esc | Clear the text box (or leave fullscreen / quit) |

- Finley slowly gets hungry and the water slowly gets dirty, even a bit while the app is closed.
- Leftover pellets that sit on the gravel rot and dirty the water, so don't overfeed.
- Hungry or dirty = sluggish, grumpy fish. Fed and clean = bubbly, helpful fish.
- Every 100 XP is a new level, and levels unlock decor: rock, moss ball, castle, driftwood.
- Things you can ask (the quest log, F7, walks you through all of them): *"Remember that my
  favorite game is Minecraft"*, *"Add finish homework to my to-do list"*, *"Remind me in 10 minutes
  to stretch"*, *"Start a focus session"*, *"Pause the music"*, *"Turn the volume down"*,
  *"How's my PC doing?"*, *"Find my files called resume"*, *"What's the weather in Chicago?"*,
  *"Have a snack"*, *"How are you doing?"*, *"Clean your tank"*,
  *"Set a 25 minute timer for homework"*, *"What's on my clipboard?"*, *"Open the calculator"*, *"What time is it?"*

Progress is saved in `tank_state.json` (every 20 seconds and on exit). Delete it to start over.
You can rename the fish by changing `"name"` in that file.

## Which AI model should I use?

Finley works with any Ollama model that supports **tools** (that's how he feeds himself,
sets timers, etc). Pick by your computer:

| Your computer | Model | Download | Why |
|---|---|---|---|
| Any laptop / no graphics card (8 GB RAM) | `llama3.2` | ~2 GB | Fast, light, reliable with tools. |
| 16 GB RAM, or a graphics card with 6 GB+ | `qwen3:4b` | ~2.5 GB | Smarter and funnier, better at picking the right tool. |
| Gaming PC (graphics card with 12 GB+) | `qwen3:8b` **(launcher picks it automatically)** | ~5 GB | Best personality and tool use; still quick on a GPU. |
| Graphics card with 6-11 GB | `qwen3:4b` **(launcher picks it automatically)** | ~2.5 GB | Leaves room on the card for the 3D tank. |
| 16 GB graphics card, wants max smarts | `qwen3:14b` | ~9 GB | Even smarter, a bit slower to reply. |
| Very old / slow PC | `llama3.2:1b` | ~1.3 GB | Fastest, but forgets tools more often. |

**How to switch:** open `Start Finley.bat` (or `run_windows.bat` / `run_mac_linux.sh`) in Notepad and change
the model on the `BETTA_MODEL` line, e.g. to `qwen3:14b`. Save and relaunch; the launcher
downloads the new model automatically. (Thinking mode on qwen3 is switched off so replies stay snappy.)

If replies take more than ~5 seconds, go one row up the table. If he often ignores requests like
"feed yourself", go one row down.

## 4. Settings (optional)

Set these as environment variables before launching (Windows: `set BETTA_MODEL=qwen2.5` then run the .bat):

| Variable | Default | Meaning |
|---|---|---|
| `BETTA_MODEL` | `auto` in the launcher (model.txt) | Which AI model (see *Which AI model should I use?* above) |
| `BETTA_STYLE` | `auto` | `auto` (realistic Godot tank, else 3D), `godot`, `3d`, `voxel` or `classic` |
| `BETTA_GODOT` | | Path to the Godot 4.8 editor: run the tank straight from `godot_tank/` (no export needed) |
| `BETTA_RENDER_SCALE` | `1.0` | 3D resolution scale (lower = faster) |
| `BETTA_TTS` | `auto` | Voice: `kokoro`, `say` (Mac), `pyttsx3`, or `none` for silent |
| `BETTA_WHISPER_MODEL` | `base.en` | Speech recognition size: `tiny.en` (fastest) → `small.en` (most accurate) |
| `BETTA_DISPLAY` | `0` | Which monitor to open on |
| `OLLAMA_HOST` | `http://localhost:11434` | Where Ollama is running |

Game balance (how fast he gets hungry, XP per level, which level unlocks what)
is at the top of `core/state.py`.

### Finley's voice and accents
Finley talks with a natural AI voice (Kokoro). The voice files (about 120 MB) download by
themselves into `%APPDATA%\BettaTank\voices` the first time the app starts. Until that
finishes he uses the computer's built-in voice, and a message pops up when the new voice is ready.

He talks in a **natural**, normal voice by default. Press **F4** to cycle through the natural
voices, or just ask him (*"use a female voice"*, *"use Emma's voice"*):

| Voice | Kokoro voice |
|---|---|
| `natural` Michael, male, US (default) | `am_michael` |
| `heart` Heart, female, US | `af_heart` |
| `fenrir` Fenrir, deeper male, US | `am_fenrir` |
| `bella` Bella, female, US | `af_bella` |
| `george` George, male, UK | `bm_george` |
| `emma` Emma, female, UK | `bf_emma` |

Fun accents are still there, but only if you ask for one: *"talk like a pirate"*, *"be French"*,
*"Italian chef"*, *"posh British"*, *"surfer dude"*. Say *"talk normally"* to go back.

The voice sticks (it is saved as `"persona"` in `tank_state.json`). Add your own voices in
`core/personas.py`. `BETTA_KOKORO_VOICE` forces one voice for everything.
Running from source: `pip install kokoro-onnx sounddevice` inside the `.venv`.

---

## The realistic tank (Godot, the default look)

On a PC with a graphics card, Finley lives in a realistic nature aquarium in the style of
Takashi Amano: mossy seiryu stones on both sides of a winding sand path, a green carpet,
hairgrass, tall grass at the back, light rays and caustics through the water. It is drawn by
[Godot 4.8](https://godotengine.org) (free, open source) in `godot/FinleyTank.exe`, which
BettaTank.exe starts and talks to. Python still runs everything else: the AI, voice, save file
and how Finley swims, so plugins and settings work exactly the same.

- **Finley** is a smooth 3D halfmoon betta built from code in `godot_tank/scripts/fish.gd`:
  glittering blue scales (`shaders/fish_body.gdshader`) and a see-through red veil of fins with
  rays and blue streaks (`shaders/fish_fin.gdshader`) that ripple as he swims.
- **The aquascape** is in `godot_tank/scripts/scape.gd` (stones, moss, carpet, sand, bonsai) and
  `plants.gd`. Unlocks: plant = Amazon sword, rock = extra stone group, moss ball, castle = a
  moss bonsai tree, driftwood.
- **To change it:** install Godot 4.8, open the `godot_tank` folder, press F5 to watch a demo.
  To use your changes in the app, either set `BETTA_GODOT` to the Godot editor's .exe (runs your
  edited project directly), or use Project > Export > Windows Desktop to rebuild
  `godot/FinleyTank.exe`.
- If the realistic tank can't start (no suitable graphics), the app falls back to the micro-voxel
  tank below automatically. Its log is `%APPDATA%\BettaTank\godot_log.txt`.

## The 3D micro-voxel tank (the fallback look)

The tank is rendered live on the graphics card with OpenGL (via **ModernGL**):

- **Finley** is ~6,000 tiny cubes: a glittering blue halfmoon betta whose dorsal, tail and anal fins
  form one big translucent red fan with blue streaks at the base. A shader ripples a sine wave from
  head to tail, faster while he's thinking or speaking and slower when he's hungry or the water is dirty.
- **The diorama**: ~20,000-cube layered gravel bed, sculpted driftwood, swaying plants, castle, rock,
  moss ball, rising voxel bubbles and floating gunk when the tank is dirty.
- **Lighting**: a top spotlight with soft PCF shadows, a warm rim light, screen-space ambient
  occlusion (SSAO), bloom on the glowing fin tips, animated Voronoi water caustics, a shimmering
  water surface, water-volume tint (clean blue → murky green), green-tinted thick glass edges and
  ACES tonemapping.

Code: `render3d/meshes.py` (shapes and colours), `render3d/shaders.py` (all the GLSL),
`render3d/engine.py` (the render passes). The game logic is unchanged: it still runs in 2D,
and the HUD/chat/speech bubble are drawn on top.

Needs OpenGL 3.3 (any graphics card from the last ~10 years). If that isn't available the
app switches automatically to the cube-sprite look below. Options:
`--style 3d | voxel | classic`, `BETTA_RENDER_SCALE=0.75` for weaker GPUs, `BETTA_SSAO=0` to
turn ambient occlusion off.

## Voxel sprites (the fallback look)

With `--style voxel` (or automatically when 3D isn't available), Finley and the decor are drawn
from **voxel models** as pre-rendered sprites: 13 turning angles × 8 tail-wave frames. The shipped
sprite sheets in `assets/sprites/` were path-traced with **[Froxel](https://github.com/theromis/Froxel)**
by `tools/froxel_sprites.py`; edited models are drawn by the built-in renderer instead until you re-run it.

- Prefer the original flat drawing? Run with `--style classic` (or set `BETTA_STYLE=classic`).
- The models are ordinary **MagicaVoxel `.vox` files** in `assets/voxels/`:
  `fish.vox`, `plant.vox`, `rock.vox`, `moss_ball.vox`, `castle.vox`, `driftwood.vox`, `pellet.vox`, `gravel.vox`.

### Editing the models

Open any of those files in a free voxel editor, change it, save it under the same name and restart the tank:

| Editor | Notes |
|---|---|
| **[Froxel](https://github.com/theromis/Froxel)** | Free, open source (MIT). Windows (Microsoft Store), Mac (`brew install --cask theromis/froxel/froxel`), Linux. Has a path tracer for gorgeous renders. |
| [MagicaVoxel](https://ephtracy.github.io) | Free, the classic voxel editor. |
| [Goxel](https://goxel.xyz) | Free, open source. |

Tips for `fish.vox`: keep the head pointing to the right and the tail on the left, about the same size,
so the tail-wave animation still lines up. To recolour Finley, just change the palette colours.
Made a mess? Delete the file and the tank rebuilds the original next time
(or run `python -m voxel.models --force` to rebuild all of them).

New decor: make `assets/voxels/treasure.vox`, add `"treasure"` to `DECOR_UNLOCKS` in `core/state.py`,
add its name to the list in `voxel/art.py` (`_decor_names`) and an x position in `DECOR_X` in `main.py`.

## 5. How the code is organised

```text
betta_ai_tank/
├── main.py              Pygame window: fish swimming, pellets, bubbles, decor, buttons, chat bar
├── tank_state.json      Saved stats (name, hunger, cleanliness, xp, unlocked_decor)
├── requirements.txt
├── core/
│   ├── state.py         Thread-safe stats + event queue that plugins use to poke the GUI
│   ├── plugin_loader.py @register_tool decorator + automatic loading of plugins/
│   ├── brain.py         Ollama chat, mood-based system prompt, tool-calling loop
│   └── voice.py         Background text-to-speech + microphone speech-to-text
├── plugins/
│   ├── care_tools.py    feed_fish, clean_tank, check_tank_status
│   └── desktop_tools.py read_clipboard, start_timer, get_current_time, open_app
├── render3d/            Real-time 3D micro-voxel renderer (meshes, GLSL shaders, render passes)
├── voxel/
│   ├── vox_io.py        Reads/writes MagicaVoxel .vox files
│   ├── models.py        Builds the starter voxel models
│   ├── renderer.py      Voxel model -> shaded sprite (lighting + ambient occlusion)
│   └── art.py           Pre-renders all sprites; tail-wave and plant-sway animation
├── tools/froxel_sprites.py  Re-renders the sprite sheets with Froxel's path tracer
├── packaging/           "Start Finley.bat" + notes that go into the Windows zip
├── .github/workflows/   Builds BettaTank.exe and publishes the zip on every push
└── assets/
    ├── voxels/          The .vox models (edit these!)
    └── sprites/         Optional pre-rendered sprite sheets
```

Slow things (the AI thinking, speaking, listening) all run on background threads,
so the aquarium stays at a smooth 60 FPS. Background threads never draw anything
themselves; they call `post_event(...)` and `main.py` handles it on the next frame.

## 6. Writing your own plugin (new AI abilities)

Make a new file in `plugins/`, e.g. `plugins/fun_tools.py`:

```python
from core.plugin_loader import register_tool
from core.state import post_event, tank


@register_tool
def roll_dice(sides: int = 6) -> str:
    """Roll a die and say the result.

    Args:
        sides: How many sides the die has.
    """
    import random
    result = random.randint(1, sides)
    post_event("toast", text=f"Rolled a {result}")   # optional: show it on screen
    return f"Rolled a {result} on a {sides}-sided die."
```

Restart the app and ask *"Finley, roll a d20"*. That's all. The rules:

- **Type hints** (`int`, `float`, `str`, `bool`) tell the AI what kind of values to send.
- The **first line of the docstring** tells the AI *when* to use the tool. The `Args:` lines describe each input.
- In the packaged `.exe`, plugins can use anything the app already bundles (the standard library,
  `pyperclip`, `numpy`...). A plugin that needs a new pip package must run from source (section 2),
  or add the package to `requirements.txt` and push so GitHub rebuilds the `.exe`.
- **Return a short string**: the AI reads it and tells you what happened.
- To make something happen on screen, call `post_event(...)` with `feed`, `clean`, `say`, or `toast`
  (see `core/state.py`). Don't call Pygame from a plugin.
- Files that start with `_` are ignored, handy for half-finished ideas.
- A plugin that crashes on load is skipped with an error in the console; the tank keeps running.

**Ideas:** Spotify/media controls, a CPU/RAM monitor (`psutil`), Pomodoro sessions that
reward XP (`tank.add_xp(20)`), weather from a local file, a "Hey Finley" wake word,
animated sprite sheets (replace `Fish._render_body` in `main.py`), new decor (add a draw
function to `DECOR_DRAWERS` in `main.py` and a level to `DECOR_UNLOCKS` in `core/state.py`).

Tip: you can paste any file from here into Claude and ask for changes, e.g.
*"Here's my plugins folder and core/state.py. Write a plugin that shows my CPU usage."*

## 7. Troubleshooting

| Problem | Fix |
|---|---|
| Finley says *"I can't reach my brain"* | Open the Ollama app (or run `ollama serve`). |
| *"I can't find the model"* | Run `ollama pull llama3.2` (or whatever `BETTA_MODEL` is). |
| Replies are slow | Normal on older PCs for the first message. Try a smaller model: `BETTA_MODEL=llama3.2:1b`. |
| He never uses his tools | Use a model with tool support (`llama3.2`, `qwen2.5`, `llama3.1`). |
| No sound | Check the console for `[voice]` errors. Linux needs `sudo apt install espeak-ng`. |
| Mic button does nothing | The first use downloads the speech model (~150 MB), give it a moment. Mac: `brew install portaudio`, then delete `.venv` and relaunch. Allow microphone access for Terminal. |
| `pip` fails on pyaudio | Install PortAudio (see above), or skip it; everything except the mic still works. |
| Want a clean reinstall | Delete the `.venv` folder and launch again. |
