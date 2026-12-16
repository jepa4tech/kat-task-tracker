#!/bin/bash
# Build packaging/KAT.icns from assets/kat_logo.png (macOS only: uses sips + iconutil).
set -e
cd "$(dirname "$0")/.."
rm -rf packaging/KAT.iconset && mkdir packaging/KAT.iconset
for s in 16 32 128 256 512; do
  sips -z "$s" "$s" assets/kat_logo.png --out "packaging/KAT.iconset/icon_${s}x${s}.png" >/dev/null
  d=$((s*2)); sips -z "$d" "$d" assets/kat_logo.png --out "packaging/KAT.iconset/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns packaging/KAT.iconset -o packaging/KAT.icns
rm -rf packaging/KAT.iconset
echo "packaging/KAT.icns ready"
