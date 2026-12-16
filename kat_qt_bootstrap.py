"""Prepare PySide6 (Qt) so it loads reliably, and explain clearly when it cannot.

On Windows, "DLL load failed while importing QtCore" usually means Windows found
the wrong copy of a DLL that Qt needs (an older Microsoft C++ runtime, or a
partial PySide6 install elsewhere on the PC). prepare_qt() runs before PySide6 is
imported and points Windows at the complete PySide6 install first.
report_qt_failure() is used if the import still fails: it finds the exact DLL
that will not load, writes kat_startup_error.txt and shows a message box instead
of closing silently.
"""
import os
import sys
from pathlib import Path

RUNTIME_DLLS = ("msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_codecvt_ids.dll")
_loaded_runtime = []  # keep handles alive for the life of the process


def _search_roots():
    """Folders that may hold a PySide6 package, in Python's own order plus the user folder."""
    roots = []
    if getattr(sys, "frozen", False):
        roots.append(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)))
    roots.extend(p for p in sys.path if p)
    try:
        import site
        user_site = site.getusersitepackages()
        if user_site:
            roots.append(user_site)
        roots.extend(site.getsitepackages())
    except Exception:
        pass
    seen, ordered = set(), []
    for r in roots:
        key = os.path.normcase(os.path.abspath(r))
        if key not in seen:
            seen.add(key)
            ordered.append(r)
    return ordered


def find_pyside_root(roots=None, core_name=None):
    """Return the first folder whose PySide6 really contains Qt (QtCore + shiboken6), else None."""
    core_name = core_name or ("QtCore.pyd" if sys.platform == "win32" else None)
    for root in (roots if roots is not None else _search_roots()):
        pkg = Path(root) / "PySide6"
        if not (pkg / "__init__.py").exists() and not getattr(sys, "frozen", False):
            continue
        if core_name:
            has_core = (pkg / core_name).exists()
        else:
            has_core = any(pkg.glob("QtCore.*"))
        has_shiboken = (Path(root) / "shiboken6").is_dir()
        if has_core and has_shiboken:
            return Path(root)
    return None


def prepare_qt():
    """Make the complete PySide6 install the one Windows and Python use. Safe to call anywhere."""
    if sys.platform != "win32":
        return None
    root = find_pyside_root()
    if root is None:
        return None
    pyside_dir, shiboken_dir = root / "PySide6", root / "shiboken6"
    # Prefer this copy over any partial PySide6 folder earlier on sys.path.
    root_s = str(root)
    if not getattr(sys, "frozen", False):
        sys.path[:] = [p for p in sys.path if os.path.normcase(os.path.abspath(p or ".")) != os.path.normcase(os.path.abspath(root_s))]
        sys.path.insert(0, root_s)
    for d in (shiboken_dir, pyside_dir):
        if d.is_dir():
            try:
                os.add_dll_directory(str(d))
            except (OSError, AttributeError):
                pass
    os.environ["PATH"] = os.pathsep.join([str(pyside_dir), str(shiboken_dir), os.environ.get("PATH", "")])
    plugins = pyside_dir / "plugins"
    if plugins.is_dir() and not os.environ.get("QT_PLUGIN_PATH"):
        os.environ["QT_PLUGIN_PATH"] = str(plugins)
    # Load the C++ runtime that ships with PySide6 before Windows picks an older one from System32.
    try:
        import ctypes
        for name in RUNTIME_DLLS:
            for d in (shiboken_dir, pyside_dir):
                f = d / name
                if f.exists():
                    try:
                        _loaded_runtime.append(ctypes.WinDLL(str(f)))
                    except OSError:
                        pass
                    break
    except Exception:
        pass
    return root


def _diagnose(root):
    """Try each key DLL on its own to find the one that fails, with Windows' reason."""
    lines = []
    if sys.platform != "win32" or root is None:
        return lines
    import ctypes
    order = [root / "shiboken6" / "shiboken6.abi3.dll", root / "PySide6" / "Qt6Core.dll",
             root / "PySide6" / "pyside6.abi3.dll", root / "PySide6" / "Qt6Gui.dll", root / "PySide6" / "Qt6Widgets.dll"]
    for f in order:
        if not f.exists():
            lines.append(f"MISSING  {f}")
            continue
        try:
            ctypes.WinDLL(str(f))
            lines.append(f"ok       {f.name}")
        except OSError as e:
            lines.append(f"FAILED   {f.name}: {e}")
    return lines


def report_qt_failure(exc, log_dir):
    """Write a readable error report and show it in a message box. Returns the report text."""
    root = find_pyside_root() if sys.platform == "win32" else None
    report = [
        "KAT could not start because the window toolkit (PySide6 / Qt) failed to load.",
        "",
        f"Error: {exc!r}",
        f"Python: {sys.version.split()[0]} at {sys.executable}",
        f"PySide6 folder used: {root / 'PySide6' if root else 'not found'}",
        "",
        "DLL check:",
        *(_diagnose(root) or ["(not available)"]),
        "",
        "How to fix:",
        "1. Close KAT and double-click REPAIR_PYSIDE6.bat in the KAT folder.",
        "2. If it still fails, install the Microsoft Visual C++ Redistributable (x64):",
        "   https://aka.ms/vs/17/release/vc_redist.x64.exe  then restart the PC.",
    ]
    text = "\n".join(report)
    try:
        Path(log_dir, "kat_startup_error.txt").write_text(text, encoding="utf-8")
    except Exception:
        pass
    print(text, file=sys.stderr)
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text + "\n\nThis report was saved as kat_startup_error.txt.", "KAT could not start", 0x10)
        except Exception:
            pass
    return text
