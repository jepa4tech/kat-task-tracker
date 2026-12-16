#!/bin/bash
set -e
cd "$(dirname "$0")"
echo "=========================================="
echo "KAT V1.4 - Intoy Assistant Setup (macOS)"
echo "=========================================="
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is required. Install Python 3, then run this again."
  exit 1
fi
if ! command -v ollama >/dev/null 2>&1; then
  echo "Ollama is not in PATH. Install Ollama for macOS first."
  exit 1
fi
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
ollama pull llama3.2:3b
echo
echo "Setup complete. Run RUN_KAT_MAC.command."
