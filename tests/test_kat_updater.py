"""Headless tests for kat_updater against a pretend GitHub release."""
import importlib, os, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
import fake_github


def check(cond, msg):
    if not cond: raise AssertionError(msg)
    print("PASS -", msg)


td = Path(tempfile.mkdtemp())
win = td / "KAT-Setup-1.5.1.exe"; win.write_bytes(b"windows installer" * 500)
mac = td / "KAT-1.5.1-mac.zip"; mac.write_bytes(b"mac package" * 500)
srv = fake_github.serve(0, "1.5.1", [win, mac])
os.environ["KAT_UPDATE_API"] = f"http://127.0.0.1:{srv.server_address[1]}/repos/x/releases/latest"
import kat_updater as ku
importlib.reload(ku)

check(ku.is_newer("1.5.1", "1.5.0") and ku.is_newer("1.10.0", "1.9.9") and not ku.is_newer("1.5.0", "1.5.0") and not ku.is_newer("1.4.9", "1.5.0"), "version comparison (including 1.10 > 1.9)")
check(ku.asset_name_for("1.5.1", "Windows") == "KAT-Setup-1.5.1.exe" and ku.asset_name_for("1.5.1", "Darwin") == "KAT-1.5.1-mac.zip", "each computer downloads its own file")
check(ku.check("1.5.1", "Windows") is None, "no update offered when already on the latest version")
i = ku.check("1.5.0", "Windows")
check(i and i.version == "1.5.1" and i.asset_name == win.name and len(i.sha256) == 64, "Windows finds 1.5.1 with its fingerprint")
check(i.notes == "Faster follow-up answers", f"'What's new' is taken from the release notes ({i.notes!r})")
m = ku.check("1.5.0", "Darwin")
check(m and m.asset_name == mac.name, "Mac finds its own package")
p = ku.download(i)
check(Path(p).read_bytes() == win.read_bytes(), "download is verified and kept")
bad = ku.UpdateInfo("1.5.1", "", win.name, i.url, "0" * 64, i.size, "")
try:
    ku.download(bad); rejected = False
except RuntimeError:
    rejected = True
check(rejected, "a download with the wrong fingerprint is rejected")
srv.shutdown()

srv2 = fake_github.serve(0, "1.5.2", [win.rename(td / "KAT-Setup-1.5.2.exe")], digests=False)
os.environ["KAT_UPDATE_API"] = f"http://127.0.0.1:{srv2.server_address[1]}/repos/x/releases/latest"; importlib.reload(ku)
j = ku.check("1.5.0", "Windows")
check(j and len(j.sha256) == 64, "fingerprint falls back to SHA256SUMS.txt when GitHub gives none")
check(ku.check("1.5.0", "Darwin") is None, "Mac is not offered an update until its file is attached to the release")
srv2.shutdown()

srv3 = fake_github.serve(0, "1.5.3", [mac.rename(td / "KAT-1.5.3-mac.zip")])
os.environ.pop("KAT_UPDATE_API"); importlib.reload(ku)
ku.API = f"http://127.0.0.1:{srv3.server_address[1]}/repos/x/releases/latest"
try:
    ku.check("1.5.0", "Darwin"); refused = False
except RuntimeError:
    refused = True
check(refused, "updates from anywhere other than the official GitHub releases are refused")
srv3.shutdown()
check(ku.whats_new("## What's new\n\n**Big** fix\n\n## Download\nx") == "Big fix", "release-note formatting is cleaned up")
check(not ku.is_installed_build(), "running from source is detected (no self-install)")
print("\nALL UPDATER TESTS PASSED")
