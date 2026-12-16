"""Write packaging/win_version.txt (Windows file properties) from the VERSION file."""
from pathlib import Path
root = Path(__file__).resolve().parents[1]
v = (root / "VERSION").read_text().strip()
parts = [int(x) for x in v.split(".")] + [0]
t = tuple(parts[:4])
(root / "packaging" / "win_version.txt").write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={t}, prodvers={t}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'jepa4tech'), StringStruct('FileDescription', 'KAT Task Tracker'),
    StringStruct('FileVersion', '{v}'), StringStruct('ProductName', 'KAT Task Tracker'),
    StringStruct('ProductVersion', '{v}'), StringStruct('OriginalFilename', 'KAT Task Tracker.exe')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
""", encoding="utf-8")
print("win_version.txt for", v)
