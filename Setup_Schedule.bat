@echo off
cd /d "%~dp0"
title OpenJobAgent - Task Scheduler Setup

set "PYTHON_EXE=%~dp0.venv\Scripts\pythonw.exe"
set "SCRIPT_PATH=%~dp0job_agent.py"

if not exist "%PYTHON_EXE%" (
    echo [ERROR] Please run Run_OpenJobAgent.bat at least once first to set up the environment.
    pause
    exit /b 1
)

set /p RUN_TIME="Enter daily run time in 24h format (e.g. 09:00 or 14:30): "
if "%RUN_TIME%"=="" set "RUN_TIME=09:00"

schtasks /create /tn "OpenJobAgent_Auto" /tr "\"%PYTHON_EXE%\" \"%SCRIPT_PATH%\"" /sc daily /st %RUN_TIME% /f

if errorlevel 1 (
    echo [ERROR] Could not create the task. Right-click and choose "Run as administrator".
) else (
    echo [SUCCESS] Task "OpenJobAgent_Auto" scheduled daily at %RUN_TIME%.
    echo Tip: Make sure you logged into LinkedIn once and enabled HEADLESS_MODE in the GUI.
)
pause