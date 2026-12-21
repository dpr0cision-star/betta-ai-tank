@echo off
REM Finley the AI betta fish - double-click me to start.
REM Updates, Ollama setup and the AI model are handled by launcher.ps1.
REM To change the AI model, edit model.txt (created on first start).
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0launcher.ps1" %*
if errorlevel 1 pause
