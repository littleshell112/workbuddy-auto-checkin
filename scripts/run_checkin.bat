@echo off
title WorkBuddy Auto Checkin - Manual Run
set "SCRIPT=%~dp0..\src\wb_ipc_checkin.py"

where python.exe >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python 3 not found in PATH. Install Python or run install.ps1 -PythonPath.
    exit /b 1
)

python.exe "%SCRIPT%" %*
echo.
echo [INFO] Exit code: %ERRORLEVEL%
if "%~1"=="" pause >nul
