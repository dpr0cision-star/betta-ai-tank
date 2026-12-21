@echo off
REM ==================================================================
REM  Finley the AI betta fish - double-click me to start.
REM
REM  First run (needs internet once): installs Ollama if it's missing
REM  and downloads the AI model. After that everything runs offline.
REM
REM  Change the AI model on the next line (qwen3:8b suits a 16 GB GPU;
REM  qwen3:14b is smarter but slower; llama3.2 for weak PCs).
REM ==================================================================
set "BETTA_MODEL=qwen3:8b"
cd /d "%~dp0"

call :find_ollama
if not defined OLLAMA (
  echo Ollama ^(the local AI engine^) is not installed. Installing it now...
  winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
  call :find_ollama
)
if not defined OLLAMA (
  echo.
  echo Could not install Ollama automatically.
  echo Please install it from https://ollama.com/download and run this file again.
  echo ^(The tank will still open, but Finley can't talk until Ollama is installed.^)
  echo.
  pause
  goto run
)

REM Make sure the Ollama server is running.
"%OLLAMA%" list >nul 2>nul
if errorlevel 1 (
  echo Starting Ollama...
  start "" /min "%OLLAMA%" serve
  timeout /t 4 /nobreak >nul
)

"%OLLAMA%" list | findstr /i /c:"%BETTA_MODEL%" >nul
if errorlevel 1 (
  echo Downloading the %BETTA_MODEL% AI model ^(first run only, a few GB^)...
  "%OLLAMA%" pull %BETTA_MODEL%
)

:run
echo Starting the tank... ^(this window shows Finley's log; closing it closes the app^)
"%~dp0BettaTank.exe" %*
if errorlevel 1 pause
exit /b

:find_ollama
set "OLLAMA="
for /f "delims=" %%i in ('where ollama 2^>nul') do if not defined OLLAMA set "OLLAMA=%%i"
if not defined OLLAMA if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if not defined OLLAMA if exist "%ProgramFiles%\Ollama\ollama.exe" set "OLLAMA=%ProgramFiles%\Ollama\ollama.exe"
exit /b
