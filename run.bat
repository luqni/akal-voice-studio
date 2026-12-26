@echo off
cd /d "%~dp0"

if not exist ".venv" (
    echo [Akal-Voice-Studio] Membuat virtual environment Python...
    python -m venv .venv
)

echo [Akal-Voice-Studio] Memasang dependensi...
.venv\Scripts\pip install -q --upgrade pip
.venv\Scripts\pip install -q -r requirements.txt

echo [Akal-Voice-Studio] Web Studio aktif di http://localhost:8010
.venv\Scripts\python app.py
pause
