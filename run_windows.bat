@echo off
cd /d %~dp0
if not exist .venv\Scripts\python.exe py -3 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
if not exist .env copy .env.example .env
echo.
echo Check your MySQL settings in .env before continuing.
echo Run schema.sql in MySQL Workbench if you have not created the database yet.
echo.
pause
python app.py
