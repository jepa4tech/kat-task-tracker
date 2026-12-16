"""Headless tests for kat_ollama using a fake Ollama server and a fake GitHub release."""
import hashlib, http.server, json, os, sys, tempfile, threading, importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PAYLOAD = b"fake-installer-bytes" * 1000
STATE = {"models": [], "running": True}


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _json(self, obj, code=200):
        b = json.dumps(obj).encode(); self.send_response(code)
        self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        port = self.server.server_address[1]
        if self.path == "/api/version": return self._json({"version": "0.40.22"})
        if self.path == "/api/tags": return self._json({"models": [{"name": m} for m in STATE["models"]]})
        if self.path == "/release":
            digest = hashlib.sha256(PAYLOAD).hexdigest()
            return self._json({"assets": [
                {"name": "OllamaSetup.exe", "size": len(PAYLOAD), "digest": "sha256:" + digest, "browser_download_url": f"http://127.0.0.1:{port}/asset"},
                {"name": "Ollama-darwin.zip", "size": len(PAYLOAD), "digest": "sha256:" + "0" * 64, "browser_download_url": f"http://127.0.0.1:{port}/asset"}]})
        if self.path == "/asset":
            self.send_response(200); self.send_header("Content-Length", str(len(PAYLOAD))); self.end_headers(); self.wfile.write(PAYLOAD); return
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/pull":
            self.send_response(200); self.send_header("Content-Type", "application/x-ndjson"); self.end_headers()
            for done in (0, 50, 100):
                self.wfile.write((json.dumps({"status": "pulling", "total": 100, "completed": done}) + "\n").encode())
            STATE["models"].append(body["model"])
            self.wfile.write(b'{"status":"success"}\n'); return
        self._json({"error": "bad"}, 400)


def main():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    os.environ["KAT_OLLAMA_URL"] = f"http://127.0.0.1:{port}"
    os.environ["KAT_OLLAMA_RELEASES_API"] = f"http://127.0.0.1:{port}/release"
    import kat_ollama as ko
    importlib.reload(ko)
    ok = 0

    def check(cond, msg):
        nonlocal ok
        if not cond: raise AssertionError(msg)
        ok += 1; print("PASS -", msg)

    check(ko.recommended_model("Darwin", "arm64", 18) == "qwen3:8b", "M3 Pro 18 GB gets qwen3:8b")
    check(ko.recommended_model("Darwin", "arm64", 8) == "qwen3:4b", "8 GB Mac gets qwen3:4b")
    check(ko.recommended_model("Windows", "AMD64", 32) == "qwen3:4b", "CPU-only Windows PC gets qwen3:4b")
    check(ko.chat_extras("qwen3:8b") == {"think": False} and ko.chat_extras("llama3.2:3b") == {}, "thinking is turned off only for thinking models")
    check(ko.strip_thinking("<think>hmm</think> Hello") == "Hello", "leftover thinking text is removed from answers")
    check(ko.is_running(), "running Ollama is detected")
    check(ko.status("qwen3:4b") == "model_missing", "missing model is reported")
    seen = []
    ko.pull_model("qwen3:4b", progress=lambda t, p: seen.append(p))
    check(seen[-1] == 100.0 and ko.has_model("qwen3:4b"), "model download reports progress and completes")
    check(ko.status("qwen3:4b") == "ready", "status becomes ready after download")
    check(ko.ensure_ready("qwen3:4b") == "ready", "ensure_ready is a no-op when everything is ready")
    name, url, digest, size = ko.latest_installer("Windows")
    check(name == "OllamaSetup.exe" and len(digest) == 64, "Windows installer is found with its fingerprint")
    with tempfile.TemporaryDirectory() as td:
        f = ko.download(url, Path(td) / name, digest, size)
        check(f.read_bytes() == PAYLOAD, "verified download is kept")
        name2, url2, digest2, size2 = ko.latest_installer("Darwin")
        try:
            ko.download(url2, Path(td) / name2, digest2, size2); bad = False
        except RuntimeError:
            bad = True
        check(bad and not (Path(td) / name2).exists(), "download with a wrong fingerprint is rejected and deleted")
        cancel = threading.Event(); cancel.set()
        try:
            ko.download(url, Path(td) / "c.bin", digest, size, cancel=cancel); cancelled = False
        except ko.Cancelled:
            cancelled = True
        check(cancelled, "a download can be cancelled")
    os.environ.pop("KAT_OLLAMA_RELEASES_API")
    importlib.reload(ko)
    check(ko.space_needed_gb("qwen3:8b", False) == 6.2, "disk space estimate for qwen3:8b")
    srv.shutdown()
    print(f"\nALL {ok} OLLAMA MANAGER TESTS PASSED")


if __name__ == "__main__":
    main()
