@echo off
cd /d "%~dp0"
title OpenJobAgent Launcher

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH.
    echo Please install Python 3.10+ from https://www.python.org/downloads/
    echo Make sure to check "Add Python to PATH" during installation.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [INFO] First-time setup: Creating virtual environment...
    python -m venv .venv
    echo [INFO] Installing dependencies...
    .venv\Scripts\python.exe -m pip install --upgrade pip
    .venv\Scripts\pip.exe install -r requirements.txt
    echo [INFO] Installing Chromium browser for Playwright...
    .venv\Scripts\playwright.exe install chromium
)

echo [INFO] Starting OpenJobAgent...
.venv\Scripts\python.exe gui_agent.py
if errorlevel 1 pause
