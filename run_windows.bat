@echo off
REM ==========================================================
REM  AI Betta Tank - Windows launcher. Just double-click me.
REM  First run: makes a private Python environment (.venv),
REM  installs the packages and downloads the AI model.
REM  Extra options pass through, e.g.:  run_windows.bat --display 1 --fullscreen
REM ==========================================================
cd /d "%~dp0"
REM Which AI model to use: qwen3:8b for a gaming GPU, llama3.2 for weaker PCs (see README).
if "%BETTA_MODEL%"=="" set BETTA_MODEL=qwen3:8b

where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% --version >nul 2>nul || (
  echo Python is not installed. Get it from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^).
  pause & exit /b 1
)

if not exist .venv (
  echo Creating virtual environment...
  %PY% -m venv .venv || (pause & exit /b 1)
)
call .venv\Scripts\activate.bat

if not exist .venv\installed.flag (
  echo Installing packages ^(first run only, takes a few minutes^)...
  python -m pip install --upgrade pip
  python -m pip install -r requirements.txt || (
    echo.
    echo Some voice packages failed to install. Installing the basics so the tank still runs.
    echo The Talk ^(Mic^) button may not work until pyaudio/faster-whisper install.
    python -m pip install pygame ollama pyttsx3 pyperclip comtypes moderngl
  )
  echo done> .venv\installed.flag
)

where ollama >nul 2>nul || (
  echo.
  echo Ollama is not installed, so Finley can't think yet. Get it from https://ollama.com/download
  echo The tank will still open.
  echo.
)
where ollama >nul 2>nul && (
  ollama list | findstr /i "%BETTA_MODEL%" >nul || (
    echo Downloading the %BETTA_MODEL% model ^(first run only^)...
    ollama pull %BETTA_MODEL%
  )
)

python main.py %*
if errorlevel 1 pause
