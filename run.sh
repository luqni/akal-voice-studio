#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "[Akal-Voice-Studio] Membuat virtual environment Python..."
  python3 -m venv .venv
fi

echo "[Akal-Voice-Studio] Memasang dependensi..."
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt

if [ "${1:-}" = "--cli" ]; then
  shift
  exec .venv/bin/python akal_voice.py "$@"
else
  echo "[Akal-Voice-Studio] Web Studio aktif di http://localhost:8010"
  exec .venv/bin/python app.py
fi
