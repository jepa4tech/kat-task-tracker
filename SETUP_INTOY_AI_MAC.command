#!/bin/bash
set -e
cd "$(dirname "$0")"
echo "=========================================="
echo "KAT - Intoy Assistant Setup (macOS)"
echo "=========================================="
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is required. Install Python 3, then run this again."
  exit 1
fi
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python kat_ollama.py setup
echo
echo "Setup complete. Run RUN_KAT_MAC.command."
