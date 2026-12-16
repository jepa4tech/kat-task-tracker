#!/bin/bash
# Run this script ON macOS. It cannot produce a real macOS .app from Windows/Linux.
set -e
cd "$(dirname "$0")"
if [ ! -x ".venv/bin/python" ]; then
  echo "Run SETUP_INTOY_AI_MAC.command first."
  exit 1
fi
source .venv/bin/activate
python MAKE_STARTER_DB.py
python SELF_TEST_V14.py
python -m pip install pyinstaller
rm -rf build dist KAT.iconset KAT.icns
mkdir -p KAT.iconset
for s in 16 32 128 256 512; do
  sips -z "$s" "$s" assets/kat_logo.png --out "KAT.iconset/icon_${s}x${s}.png" >/dev/null
  d=$((s*2))
  sips -z "$d" "$d" assets/kat_logo.png --out "KAT.iconset/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns KAT.iconset -o KAT.icns
pyinstaller --noconfirm --clean --windowed --onedir \
  --name "KAT Task Tracker" \
  --icon KAT.icns \
  --add-data "assets:assets" \
  --add-data "starter_db/kat_tracker.db:." \
  kat_task_tracker.py
echo
echo "Built: dist/KAT Task Tracker.app"
echo "On first launch KAT stores its writable database under ~/Library/Application Support/KAT Task Tracker/"
