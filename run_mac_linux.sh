#!/usr/bin/env bash
# ==========================================================
#  AI Betta Tank - Mac / Linux launcher.
#  Run:  ./run_mac_linux.sh           (or double-click run_mac.command on a Mac)
#  First run makes a private Python environment (.venv), installs packages
#  and downloads the AI model. Extra options pass through, e.g.
#        ./run_mac_linux.sh --display 1 --fullscreen
# ==========================================================
cd "$(dirname "$0")"
# Which AI model to use. Change llama3.2 to qwen3:4b or qwen3:8b on stronger computers (see README).
MODEL="${BETTA_MODEL:-llama3.2}"
export BETTA_MODEL="$MODEL"

if ! command -v python3 >/dev/null; then
  echo "Python 3 is not installed. Get it from https://www.python.org/downloads/"
  exit 1
fi

if [ ! -d .venv ]; then
  echo "Creating virtual environment..."
  python3 -m venv .venv || exit 1
fi
source .venv/bin/activate

if [ ! -f .venv/installed.flag ]; then
  echo "Installing packages (first run only, takes a few minutes)..."
  python -m pip install --upgrade pip
  if ! python -m pip install -r requirements.txt; then
    echo
    echo "Some voice packages failed to install (Mac: run 'brew install portaudio';"
    echo "Linux: 'sudo apt install portaudio19-dev espeak-ng'). Installing the basics so the tank still runs."
    python -m pip install pygame ollama pyttsx3 pyperclip moderngl
  fi
  touch .venv/installed.flag
fi

if command -v ollama >/dev/null; then
  if ! ollama list | grep -qi "$MODEL"; then
    echo "Downloading the $MODEL model (first run only)..."
    ollama pull "$MODEL"
  fi
else
  echo
  echo "Ollama is not installed, so Finley can't think yet. Get it from https://ollama.com/download"
  echo "The tank will still open."
  echo
fi

python main.py "$@"
