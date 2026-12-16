"""Ollama manager for KAT: find, install, start and prepare the local AI.

Pure Python (no Qt) so it can be tested headlessly. Everything here downloads only
from Ollama's official GitHub releases and checks each file's SHA-256 fingerprint
(published by GitHub for every release asset) before using it.
"""
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

OLLAMA_URL = os.environ.get("KAT_OLLAMA_URL", "http://127.0.0.1:11434")
RELEASES_API = os.environ.get("KAT_OLLAMA_RELEASES_API", "https://api.github.com/repos/ollama/ollama/releases/latest")
OFFICIAL_DOWNLOAD_PREFIX = "https://github.com/ollama/ollama/releases/download/"

OLD_DEFAULT_MODEL = "llama3.2:3b"
MODEL_SIZES_GB = {"qwen3:8b": 5.2, "qwen3:4b": 2.6, "qwen3:14b": 9.3, "llama3.2:3b": 2.0}
THINKING_MODEL_PREFIXES = ("qwen3", "deepseek-r1", "magistral", "gpt-oss")
INSTALLER_ASSET = {"Darwin": "Ollama-darwin.zip", "Windows": "OllamaSetup.exe"}
INSTALLER_SIZE_GB = {"Darwin": 0.3, "Windows": 2.1}


class Cancelled(Exception):
    pass


# ---------------------------------------------------------------- system facts
def system_name():
    return platform.system()


def total_ram_gb():
    try:
        if sys.platform == "darwin":
            out = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=5).stdout
            return int(out.strip()) / 1024 ** 3
        if sys.platform == "win32":
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            ms = MS(); ms.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
            return ms.ullTotalPhys / 1024 ** 3
        with open("/proc/meminfo") as f:
            return int(f.readline().split()[1]) / 1024 ** 2
    except Exception:
        return 0.0


def recommended_model(system=None, machine=None, ram_gb=None):
    """qwen3:8b on Apple Silicon Macs with 16 GB+; qwen3:4b everywhere else (fast on CPU-only PCs)."""
    system = system or platform.system()
    machine = (machine or platform.machine()).lower()
    ram_gb = total_ram_gb() if ram_gb is None else ram_gb
    if system == "Darwin" and machine in ("arm64", "aarch64") and ram_gb >= 15:
        return "qwen3:8b"
    return "qwen3:4b"


def is_thinking_model(model):
    return (model or "").lower().startswith(THINKING_MODEL_PREFIXES)


def chat_extras(model):
    """Extra /api/chat fields: thinking models answer directly (much faster for voice)."""
    return {"think": False} if is_thinking_model(model) else {}


def strip_thinking(text):
    import re
    return re.sub(r"(?is)<think>.*?</think>", "", text or "").strip()


def free_disk_gb(path=None):
    path = path or str(Path.home())
    try:
        return shutil.disk_usage(path).free / 1024 ** 3
    except Exception:
        return 0.0


def space_needed_gb(model, include_installer):
    need = MODEL_SIZES_GB.get(model, 5.0) + 1.0
    if include_installer:
        need += INSTALLER_SIZE_GB.get(system_name(), 1.0) * 2  # download + installed copy
    return round(need, 1)


# ---------------------------------------------------------------- server API
def _get(path, timeout=2.0):
    with urllib.request.urlopen(OLLAMA_URL + path, timeout=timeout) as r:
        return json.loads(r.read().decode() or "{}")


def is_running(timeout=1.5):
    try:
        _get("/api/version", timeout)
        return True
    except Exception:
        return False


def installed_models(timeout=3.0):
    try:
        return [m.get("name", "") for m in _get("/api/tags", timeout).get("models", [])]
    except Exception:
        return []


def has_model(model, models=None):
    models = installed_models() if models is None else models
    want = model if ":" in model else model + ":latest"
    return any(m == want or m == model for m in models)


def pull_model(model, progress=None, cancel=None):
    """Download a model through Ollama (it resumes partial downloads by itself)."""
    req = urllib.request.Request(OLLAMA_URL + "/api/pull", data=json.dumps({"model": model, "stream": True}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        for line in r:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            line = line.strip()
            if not line:
                continue
            msg = json.loads(line.decode())
            if msg.get("error"):
                raise RuntimeError(msg["error"])
            if msg.get("status") == "success":
                if progress: progress(f"Downloaded AI model {model}", 100.0)
                return True
            total, done = msg.get("total"), msg.get("completed")
            if progress:
                pct = (done / total * 100.0) if total and done is not None else None
                progress(f"Downloading AI model {model}", pct)
    return has_model(model)


# ---------------------------------------------------------------- local install
def _candidates():
    home = Path.home()
    if sys.platform == "darwin":
        return [Path("/Applications/Ollama.app"), home / "Applications" / "Ollama.app",
                Path("/usr/local/bin/ollama"), Path("/opt/homebrew/bin/ollama")]
    if sys.platform == "win32":
        local = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
        pf = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        return [local / "Programs" / "Ollama" / "ollama app.exe", local / "Programs" / "Ollama" / "ollama.exe",
                pf / "Ollama" / "ollama app.exe", pf / "Ollama" / "ollama.exe"]
    return [Path("/usr/local/bin/ollama"), Path("/usr/bin/ollama")]


def find_installed():
    for p in _candidates():
        if p.exists():
            return p
    w = shutil.which("ollama")
    return Path(w) if w else None


def start(wait_seconds=40):
    """Start Ollama in the background if needed. Returns True once it answers."""
    if is_running():
        return True
    exe = find_installed()
    if exe is None:
        return False
    try:
        if sys.platform == "darwin" and exe.suffix == ".app":
            subprocess.Popen(["open", "-g", "-j", str(exe)])
            # On first launch the app can sit on its welcome screen without starting the
            # server. If it has not answered after a few seconds, run the bundled server.
            if not _wait_running(8):
                cli = _app_bundle_cli(exe)
                if cli:
                    subprocess.Popen([str(cli), "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        elif sys.platform == "win32":
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
            args = [str(exe)] if exe.name.lower() == "ollama app.exe" else [str(exe), "serve"]
            subprocess.Popen(args, creationflags=flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen([str(exe), "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception:
        return False
    return _wait_running(wait_seconds)


def _wait_running(seconds):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if is_running():
            return True
        time.sleep(0.5)
    return is_running()


def _app_bundle_cli(app):
    """The `ollama` server binary that ships inside Ollama.app."""
    for rel in ("Contents/Resources/ollama", "Contents/MacOS/ollama"):
        p = Path(app) / rel
        if p.is_file() and os.access(p, os.X_OK):
            return p
    for p in Path(app).glob("Contents/**/ollama"):
        if p.is_file() and os.access(p, os.X_OK):
            return p
    return None


def latest_installer(system=None):
    """Return (name, url, sha256, size) of the official installer for this system."""
    system = system or system_name()
    want = INSTALLER_ASSET.get(system)
    if not want:
        raise RuntimeError("Automatic Ollama install is available on macOS and Windows only.")
    req = urllib.request.Request(RELEASES_API, headers={"Accept": "application/vnd.github+json", "User-Agent": "KAT-Task-Tracker"})
    with urllib.request.urlopen(req, timeout=20) as r:
        rel = json.loads(r.read().decode())
    for a in rel.get("assets", []):
        if a.get("name") == want:
            url = a.get("browser_download_url", "")
            digest = (a.get("digest") or "").removeprefix("sha256:")
            if not url.startswith(OFFICIAL_DOWNLOAD_PREFIX) and not os.environ.get("KAT_OLLAMA_RELEASES_API"):
                raise RuntimeError("Refusing to download Ollama from an unofficial address.")
            if len(digest) != 64:
                raise RuntimeError("The Ollama release has no fingerprint to verify the download.")
            return want, url, digest, int(a.get("size") or 0)
    raise RuntimeError(f"Could not find {want} in Ollama's latest release.")


def download(url, dest, sha256, size=0, progress=None, cancel=None, label="Downloading Ollama"):
    h = hashlib.sha256()
    req = urllib.request.Request(url, headers={"User-Agent": "KAT-Task-Tracker"})
    done = 0
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        total = size or int(r.headers.get("Content-Length") or 0)
        while True:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            chunk = r.read(1024 * 512)
            if not chunk:
                break
            f.write(chunk); h.update(chunk); done += len(chunk)
            if progress:
                progress(label, done / total * 100.0 if total else None)
    if h.hexdigest() != sha256.lower():
        Path(dest).unlink(missing_ok=True)
        raise RuntimeError("The Ollama download failed its fingerprint check and was deleted.")
    return Path(dest)


def _install_mac(archive):
    target_dirs = [Path("/Applications"), Path.home() / "Applications"]
    tmp = Path(tempfile.mkdtemp(prefix="kat_ollama_"))
    # ditto keeps the app's signature and symlinks intact; zipfile would break them.
    subprocess.run(["ditto", "-x", "-k", str(archive), str(tmp)], check=True)
    app = next(tmp.glob("*.app"), None)
    if app is None:
        raise RuntimeError("The Ollama download did not contain the app.")
    for d in target_dirs:
        try:
            d.mkdir(exist_ok=True)
            dest = d / "Ollama.app"
            if dest.exists():
                shutil.rmtree(dest)
            subprocess.run(["ditto", str(app), str(dest)], check=True)
            shutil.rmtree(tmp, ignore_errors=True)
            return dest
        except (OSError, subprocess.CalledProcessError):
            continue
    raise RuntimeError("Could not copy Ollama into Applications.")


def _install_windows(setup_exe):
    # Ollama's installer is an Inno Setup package and installs per user without admin rights.
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    result = subprocess.run([str(setup_exe), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-"],
                            creationflags=flags, timeout=1800)
    if result.returncode != 0:
        raise RuntimeError(f"The Ollama installer stopped with code {result.returncode}.")
    return find_installed()


def install(progress=None, cancel=None):
    """Download the official Ollama for this system, verify it, install it and start it."""
    if find_installed():
        if progress: progress("Ollama is already installed", 100.0)
        return find_installed()
    name, url, digest, size = latest_installer()
    work = Path(tempfile.mkdtemp(prefix="kat_ollama_dl_"))
    archive = download(url, work / name, digest, size, progress, cancel)
    if progress: progress("Installing Ollama", None)
    try:
        if sys.platform == "darwin":
            where = _install_mac(archive)
        elif sys.platform == "win32":
            where = _install_windows(archive)
        else:
            raise RuntimeError("Automatic Ollama install is available on macOS and Windows only.")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return where


def ensure_ready(model, progress=None, cancel=None, allow_install=True):
    """Full setup: install if missing, start, and download the model. Returns a status string."""
    if not find_installed() and not is_running():
        if not allow_install:
            return "not_installed"
        need = space_needed_gb(model, True)
        if free_disk_gb() < need:
            raise RuntimeError(f"Not enough free disk space. Intoy's AI needs about {need:g} GB free.")
        install(progress, cancel)
    if progress: progress("Starting Ollama", None)
    if not start():
        raise RuntimeError("Ollama is installed but did not start. Try opening the Ollama app once, then retry.")
    if not has_model(model):
        need = space_needed_gb(model, False)
        if free_disk_gb() < need:
            raise RuntimeError(f"Not enough free disk space for {model}. It needs about {need:g} GB free.")
        pull_model(model, progress, cancel)
    if progress: progress("Intoy AI is ready", 100.0)
    return "ready"


def status(model):
    """Quick, non-blocking-ish status for the UI: ready / starting_needed / model_missing / not_installed."""
    if is_running():
        return "ready" if has_model(model) else "model_missing"
    return "stopped" if find_installed() else "not_installed"


def _cli():
    """python kat_ollama.py [setup|status] [model] — used by the SETUP scripts."""
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    model = sys.argv[2] if len(sys.argv) > 2 else recommended_model()
    if cmd == "status":
        print(f"Recommended model: {recommended_model()}  (RAM {total_ram_gb():.0f} GB)")
        print(f"Ollama installed: {find_installed() or 'no'}  running: {is_running()}")
        print(f"{model}: {'READY' if is_running() and has_model(model) else 'not downloaded'}")
        return 0
    last = [""]

    def show(text, pct):
        line = f"{text}: {pct:5.1f}%" if pct is not None else f"{text}..."
        if line != last[0]:
            print("\r" + line.ljust(70), end="", flush=True); last[0] = line
    try:
        ensure_ready(model, progress=show)
        print(f"\nIntoy AI is ready with {model}.")
        return 0
    except Exception as e:
        print(f"\nIntoy AI setup failed: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(_cli())
