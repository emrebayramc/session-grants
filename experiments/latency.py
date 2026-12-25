#!/usr/bin/env python3
"""RQ6. Time added by the broker, with an instant stand-in for the model. Run on an idle machine."""
import http.client, json, os, platform, statistics, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import grants


class Bare(BaseHTTPRequestHandler):
    """The same HTTP server with no grant logic."""
    def log_message(self, *a): pass

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"{}")


def measure(handler, path, body, token="", n=1000):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    times = []
    for i in range(n + 50):
        start = time.perf_counter()
        con = http.client.HTTPConnection("127.0.0.1", server.server_port)
        con.request("POST", path, json.dumps(body), {"Authorization": f"Bearer {token}"})
        res = con.getresponse(); res.read(); con.close()
        assert res.status in (200, 403)
        if i >= 50:  # warm up
            times.append((time.perf_counter() - start) * 1000)
    server.shutdown(); server.server_close()
    times.sort()
    return {"n": n, "median_ms": round(statistics.median(times), 2), "p95_ms": round(times[int(n * .95)], 2)}


with tempfile.TemporaryDirectory() as home:
    os.environ["GRANTS_HOME"] = home
    grants.add_session("s", "summary")
    token = grants.create_grant("s", "bob", ["ask", "read:summary"], release="auto")[1]
    grants.ask.__defaults__ = (lambda context, question: "answer",)
    out = {"bare": measure(Bare, "/", {"question": "q"}),
           "ask": measure(grants.Handler, "/v1/ask", {"question": "q"}, token),
           "read": measure(grants.Handler, "/v1/read", {"level": "summary"}, token),
           "refused": measure(grants.Handler, "/v1/act", {"request": "x"}, token),
           "machine": f"{platform.machine()}, {os.cpu_count()} cores, Python {platform.python_version()}"}
(ROOT / "results" / "latency.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
