# KAT Task Tracker

Personal task, meeting and reminder tracker with **Intoy**, a voice assistant that runs on a local AI (Ollama).
Targets macOS (Apple Silicon) and Windows.

## Run from source

```
pip install -r requirements.txt
python kat_task_tracker.py
```

Windows: double-click `RUN_KAT.bat`. Mac: double-click `RUN_KAT_MAC.command`.
If Kat fails to start on Windows, it writes `kat_startup_error.txt` and shows the fix; `REPAIR_PYSIDE6.bat` reinstalls the window toolkit.

## Tests

```
python SELF_TEST_V14.py
```

## Data and privacy

Your tasks, meetings and Intoy memory live only on your computer (next to the script when run from source, or in
`~/Library/Application Support/KAT Task Tracker` / `%LOCALAPPDATA%\KAT Task Tracker` when installed).
They are never committed here. `starter_db/kat_tracker.db` is an empty database with default settings only,
used for new installs.
