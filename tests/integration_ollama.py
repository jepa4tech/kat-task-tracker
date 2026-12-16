"""Real end-to-end check on a clean machine: install Ollama, start it, pull a model, ask a question."""
import json, sys, time, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kat_ollama as ko

model = sys.argv[1] if len(sys.argv) > 1 else "qwen3:0.6b"
print("System:", ko.system_name(), "RAM:", round(ko.total_ram_gb()), "GB  recommended:", ko.recommended_model())
print("Installed before:", ko.find_installed(), "running:", ko.is_running())
t0 = time.time()
last = [0]
def show(text, pct):
    if pct is None or pct - last[0] >= 20 or pct >= 100:
        print(f"  {text}: {'' if pct is None else f'{pct:.0f}%'}", flush=True); last[0] = pct or last[0]
try:
    print("Result:", ko.ensure_ready(model, progress=show), f"in {time.time()-t0:.0f}s")
except Exception:
    app = ko.find_installed()
    print("Installed at:", app, " bundled server:", ko._app_bundle_cli(app) if app and str(app).endswith(".app") else "-")
    if app and str(app).endswith(".app"):
        import subprocess; print(subprocess.run(["find", str(app), "-maxdepth", "3", "-name", "ollama*"], capture_output=True, text=True).stdout)
    raise
print("Installed at:", ko.find_installed())
body = {"model": model, "stream": False, "messages": [{"role": "user", "content": "Reply with exactly: KAT OK"}],
        "options": {"temperature": 0, "num_predict": 20}, **ko.chat_extras(model)}
req = urllib.request.Request(ko.OLLAMA_URL + "/api/chat", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
t1 = time.time()
with urllib.request.urlopen(req, timeout=300) as r:
    out = json.loads(r.read())
answer = ko.strip_thinking(out["message"]["content"])
print(f"Answer ({time.time()-t1:.1f}s): {answer!r}  thinking field present: {bool(out['message'].get('thinking'))}")
assert answer and "<think>" not in answer, "empty or thinking-polluted answer"
assert not out["message"].get("thinking"), "model still thought despite think:false"
print("INTEGRATION OK")
