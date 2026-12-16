#!/bin/bash
cd "$(dirname "$0")"
if [ -x ".venv/bin/python" ]; then
  exec .venv/bin/python kat_task_tracker.py
fi
exec python3 kat_task_tracker.py
