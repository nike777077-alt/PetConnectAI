@echo off
title PetConnect Launcher
cd /d "%~dp0"

echo Starting PetConnect...

REM Use the project's virtual environment if it exists.
if exist ".venv\Scripts\python.exe" (
    start "PetConnect Server" /min "%~dp0.venv\Scripts\python.exe" "%~dp0app.py"
) else if exist "venv\Scripts\python.exe" (
    start "PetConnect Server" /min "%~dp0venv\Scripts\python.exe" "%~dp0app.py"
) else (
    start "PetConnect Server" /min cmd /k "cd /d ""%~dp0"" && python app.py"
)

REM Give Flask a few seconds to start, then open the website.
timeout /t 5 /nobreak >nul
start "" "http://127.0.0.1:5000"

exit
