"""Create a clean starter database for packaging.

Copies the schema and app settings from kat_tracker.db into starter_db/kat_tracker.db,
leaving every task, meeting, reminder, log and Intoy memory table empty, so personal
data is never bundled into the installer. Your own kat_tracker.db is not modified.
"""
import sqlite3, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "kat_tracker.db"
OUT_DIR = ROOT / "starter_db"
OUT = OUT_DIR / "kat_tracker.db"
KEEP_ROWS = {"settings"}                 # app preferences only
SKIP_SETTINGS = {"microphone_device"}    # device-specific, let each PC choose

def main():
    if not SRC.exists():
        if OUT.exists():
            print(f"No live kat_tracker.db here; keeping the existing clean starter database: {OUT}"); return 0
        print("kat_tracker.db not found next to this script."); return 1
    OUT_DIR.mkdir(exist_ok=True)
    if OUT.exists(): OUT.unlink()
    src = sqlite3.connect(f"file:{SRC}?mode=ro", uri=True)
    dst = sqlite3.connect(OUT)
    objs = src.execute("SELECT type,name,sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' "
                       "ORDER BY CASE type WHEN 'table' THEN 0 ELSE 1 END").fetchall()
    for _type, _name, sql in objs: dst.execute(sql)
    for t in KEEP_ROWS:
        cols = [r[1] for r in src.execute(f"PRAGMA table_info({t})")]
        if not cols: continue
        rows = src.execute(f"SELECT * FROM {t}").fetchall()
        if t == "settings": rows = [r for r in rows if r[0] not in SKIP_SETTINGS]
        dst.executemany(f"INSERT INTO {t} VALUES({','.join('?'*len(cols))})", rows)
    dst.commit(); dst.execute("VACUUM"); dst.close(); src.close()
    print(f"Clean starter database written: {OUT}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
