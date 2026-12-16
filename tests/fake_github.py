"""A pretend GitHub 'latest release' for update tests.
Usage: python tests/fake_github.py PORT VERSION FILE [FILE...]   (serves until killed)
Also importable: serve(port, version, files, body=None, digests=True) -> server."""
import hashlib, http.server, json, os, sys, threading
from pathlib import Path


def serve(port, version, files, body=None, digests=True, extra_assets=()):
    files = [Path(f) for f in files]

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def do_GET(self):
            base = f"http://127.0.0.1:{self.server.server_address[1]}"
            if self.path.endswith("/releases/latest"):
                assets = []
                for f in files:
                    a = {"name": f.name, "size": f.stat().st_size, "browser_download_url": f"{base}/files/{f.name}"}
                    if digests: a["digest"] = "sha256:" + hashlib.sha256(f.read_bytes()).hexdigest()
                    assets.append(a)
                assets += list(extra_assets)
                if not digests:
                    sums = "".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in files).encode()
                    self.server.sums = sums
                    assets.append({"name": "SHA256SUMS.txt", "size": len(sums), "browser_download_url": f"{base}/files/SHA256SUMS.txt"})
                b = json.dumps({"tag_name": f"v{version}", "html_url": f"{base}/release", "assets": assets,
                                "body": body or "## What's new\n\nFaster follow-up answers\n\n## Download\n\n- stuff"}).encode()
                return self._send(b, "application/json")
            if self.path == "/files/SHA256SUMS.txt":
                return self._send(getattr(self.server, "sums", b""), "text/plain")
            for f in files:
                if self.path == f"/files/{f.name}":
                    return self._send(f.read_bytes(), "application/octet-stream")
            self.send_response(404); self.end_headers()

        def _send(self, b, ctype):
            self.send_response(200); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


if __name__ == "__main__":
    port, version, *paths = sys.argv[1:]
    s = serve(int(port), version, paths)
    print(f"fake GitHub on {s.server_address[1]} offering v{version}: {[Path(p).name for p in paths]}", flush=True)
    threading.Event().wait()
