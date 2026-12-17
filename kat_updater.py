"""KAT self-updater: checks GitHub Releases, downloads the file for this computer,
verifies its SHA-256 fingerprint, and installs it with a small helper that runs after
Kat closes. The helper backs up the current version first and restores it if anything
fails. User data (tasks, meetings, Intoy memory) lives outside the app and is never touched.

Pure Python (no Qt), so it can be tested headlessly.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import kat_ollama  # reuse its verified download()

REPO = "jepa4tech/kat-task-tracker"
API = os.environ.get("KAT_UPDATE_API", f"https://api.github.com/repos/{REPO}/releases/latest")
OFFICIAL_PREFIX = f"https://github.com/{REPO}/releases/download/"
PAGE = f"https://github.com/{REPO}/releases/latest"
APP_NAME = "KAT Task Tracker"
WIN_UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{6D1F3E7A-4B2C-4E8A-9C51-3A7B2D9E0F44}_is1"


class Cancelled(kat_ollama.Cancelled):
    pass


@dataclass
class UpdateInfo:
    version: str
    notes: str
    asset_name: str
    url: str
    sha256: str
    size: int
    page: str


# ---------------------------------------------------------------- versions
def parse_version(v):
    nums = re.findall(r"\d+", (v or "").lstrip("vV"))
    return tuple(int(x) for x in (nums + ["0", "0", "0"])[:3])


def is_newer(candidate, current):
    return parse_version(candidate) > parse_version(current)


def asset_name_for(version, system=None):
    system = system or ("Windows" if sys.platform == "win32" else "Darwin" if sys.platform == "darwin" else "Linux")
    if system == "Windows":
        return f"KAT-Setup-{version}.exe"
    if system == "Darwin":
        return f"KAT-{version}-mac.zip"
    return None


def whats_new(body):
    """The 'What's new' part of the release notes, as plain text."""
    body = (body or "").replace("\r\n", "\n")
    m = re.search(r"##\s*What's new\s*\n(.*?)(?:\n##\s|\Z)", body, re.S | re.I)
    text = (m.group(1) if m else body).strip()
    return re.sub(r"[*`]", "", text)[:800] or "Improvements and fixes."


# ---------------------------------------------------------------- install location
def is_installed_build():
    return bool(getattr(sys, "frozen", False))


def install_target():
    """Where this copy of Kat lives: the .app on macOS, the program folder on Windows."""
    exe = Path(sys.executable).resolve()
    if sys.platform == "darwin":
        for p in exe.parents:
            if p.suffix == ".app":
                return p
        return None
    if sys.platform == "win32":
        return exe.parent
    return None


# ---------------------------------------------------------------- check
def check(current_version, system=None, timeout=15):
    """Return UpdateInfo if a newer release exists for this computer, else None."""
    req = urllib.request.Request(API, headers={"Accept": "application/vnd.github+json", "User-Agent": "KAT-Task-Tracker"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        rel = json.loads(r.read().decode())
    version = (rel.get("tag_name") or "").lstrip("vV")
    if not version or not is_newer(version, current_version):
        return None
    want = asset_name_for(version, system)
    if not want:
        return None
    assets = {a.get("name"): a for a in rel.get("assets", [])}
    a = assets.get(want)
    if not a:
        return None  # release exists but this computer's file is not attached yet (e.g. Mac still building)
    url = a.get("browser_download_url", "")
    if not url.startswith(OFFICIAL_PREFIX) and "KAT_UPDATE_API" not in os.environ:
        raise RuntimeError("Refusing to download an update from an unofficial address.")
    digest = (a.get("digest") or "").removeprefix("sha256:")
    if len(digest) != 64 and "SHA256SUMS.txt" in assets:
        digest = _digest_from_sums(assets["SHA256SUMS.txt"].get("browser_download_url", ""), want)
    if len(digest) != 64:
        raise RuntimeError("This update has no fingerprint, so Kat will not install it.")
    return UpdateInfo(version, whats_new(rel.get("body")), want, url, digest.lower(), int(a.get("size") or 0),
                      rel.get("html_url") or PAGE)


def _digest_from_sums(url, name):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "KAT-Task-Tracker"}), timeout=15) as r:
            for line in r.read().decode().splitlines():
                parts = line.split()
                if len(parts) == 2 and parts[1].lstrip("*") == name:
                    return parts[0]
    except Exception:
        pass
    return ""


def download(info, progress=None, cancel=None):
    folder = Path(tempfile.mkdtemp(prefix="kat_update_"))
    return kat_ollama.download(info.url, folder / info.asset_name, info.sha256, info.size, progress, cancel,
                               label=f"Downloading Kat {info.version}")


# ---------------------------------------------------------------- apply
WIN_HELPER = r'''param([int]$KatPid,[string]$Setup,[string]$Dir,[string]$Exe,[string]$Log,[string]$Version,[string]$Relaunch,[int]$SimFail=0)
$ErrorActionPreference = "Continue"
function L($m){ Add-Content -Path $Log -Value ("{0} {1}" -f (Get-Date -Format s),$m) }
L "Updating to $Version - waiting for Kat to close"
try { Wait-Process -Id $KatPid -Timeout 90 -ErrorAction SilentlyContinue } catch {}
Start-Sleep -Milliseconds 500
$bak = "$Dir.update-backup"
if (Test-Path $bak) { Remove-Item $bak -Recurse -Force -ErrorAction SilentlyContinue }
L "Backing up $Dir"
Copy-Item $Dir $bak -Recurse -Force
$ok = $false
try {
  if ($SimFail -eq 1) { throw "simulated failure (test)" }
  $p = Start-Process $Setup -ArgumentList @("/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/SP-","/DIR=`"$Dir`"") -PassThru -Wait
  if ($p.ExitCode -ne 0) { throw "installer exit code $($p.ExitCode)" }
  if (!(Test-Path $Exe)) { throw "Kat is missing after the install" }
  $ok = $true
} catch { L "FAILED: $_ - restoring the previous version" }
if ($ok) {
  L "Installed $Version"
  Remove-Item $bak -Recurse -Force -ErrorAction SilentlyContinue
  $flag = "--updated=$Version"
} else {
  Remove-Item $Dir -Recurse -Force -ErrorAction SilentlyContinue
  Copy-Item $bak $Dir -Recurse -Force
  Remove-Item $bak -Recurse -Force -ErrorAction SilentlyContinue
  L "Previous version restored"
  $flag = "--update-failed=$Version"
}
Remove-Item $Setup -Force -ErrorAction SilentlyContinue
$launch = @($flag)
if ($Relaunch) { $launch += $Relaunch }
Start-Process $Exe -ArgumentList $launch
'''

MAC_HELPER = r'''#!/bin/bash
PID="$1"; ZIP="$2"; APP="$3"; LOG="$4"; VER="$5"; SIMFAIL="$6"; shift 6
log(){ echo "$(date '+%Y-%m-%dT%H:%M:%S') $*" >> "$LOG"; }
log "Updating to $VER - waiting for Kat to close"
for i in $(seq 1 180); do kill -0 "$PID" 2>/dev/null || break; sleep 0.5; done
sleep 0.5
STAGE="$(mktemp -d)"; BAK="$APP.update-backup"; ok=0
if ditto -x -k "$ZIP" "$STAGE" && [ -d "$STAGE/KAT Task Tracker.app" ]; then
  rm -rf "$BAK"
  if mv "$APP" "$BAK"; then
    if [ "$SIMFAIL" = "1" ]; then
      log "FAILED: simulated failure (test)"
    elif ditto "$STAGE/KAT Task Tracker.app" "$APP"; then
      ok=1
    else
      log "FAILED: could not copy the new version"
    fi
    if [ "$ok" = "1" ]; then rm -rf "$BAK"; else rm -rf "$APP"; mv "$BAK" "$APP"; log "Previous version restored"; fi
  else
    log "FAILED: cannot replace $APP (no permission to change Applications?)"
  fi
else
  log "FAILED: the downloaded package is not a Kat app"
fi
rm -rf "$STAGE" "$ZIP"
if [ "$ok" = "1" ]; then log "Installed $VER"; FLAG="--updated=$VER"; else FLAG="--update-failed=$VER"; fi
open -n "$APP" --args "$FLAG" "$@"
'''


def apply(package, info, log_path, relaunch_args=None, simulate_failure=False):
    """Start the helper that installs `package` after Kat exits. The caller must then quit Kat."""
    target = install_target()
    if not is_installed_build() or target is None:
        raise RuntimeError("Updates can only be installed into an installed copy of Kat.")
    work = Path(tempfile.mkdtemp(prefix="kat_update_helper_"))
    relaunch = list(relaunch_args or [])
    sim = "1" if simulate_failure or os.environ.get("KAT_UPDATE_SIMULATE_FAILURE") == "1" else "0"
    if sys.platform == "win32":
        script = work / "kat_update.ps1"
        script.write_text(WIN_HELPER, encoding="utf-8")
        exe = target / f"{APP_NAME}.exe"
        args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", str(script),
                "-KatPid", str(os.getpid()), "-Setup", str(package), "-Dir", str(target), "-Exe", str(exe),
                "-Log", str(log_path), "-Version", info.version,
                # colon form: a value starting with "-" (like --self-check=...) would otherwise be read as a parameter name
                "-Relaunch:" + " ".join(relaunch), "-SimFail", sim]
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
        out = open(Path(log_path).with_name("update_helper_output.txt"), "ab")
        try:
            subprocess.Popen(args, creationflags=flags, close_fds=True, stdin=subprocess.DEVNULL, stdout=out, stderr=out)
        except OSError:  # breakaway not allowed in this job: start without it
            subprocess.Popen(args, creationflags=flags & ~getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0), close_fds=True, stdin=subprocess.DEVNULL, stdout=out, stderr=out)
    elif sys.platform == "darwin":
        script = work / "kat_update.sh"
        script.write_text(MAC_HELPER, encoding="utf-8"); script.chmod(0o755)
        out = open(Path(log_path).with_name("update_helper_output.txt"), "ab")
        subprocess.Popen(["/bin/bash", str(script), str(os.getpid()), str(package), str(target), str(log_path), info.version, sim, *relaunch],
                         start_new_session=True, stdin=subprocess.DEVNULL, stdout=out, stderr=out)
    else:
        raise RuntimeError("Automatic updates are available on Windows and macOS.")
    return script


def log_line(log_path, text):
    try:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {text}\n")
    except OSError:
        pass
