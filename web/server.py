"""Local companion for the portable file. Only serves this page and one fixed experiment."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import secrets
import subprocess
import sys
from threading import Lock, Thread
import webbrowser
from build import build

TOKEN = secrets.token_hex(20)
PAGE = build().replace("<!--session-->", TOKEN).encode()
LOCK = Lock()
EVENTS = []
child = None
status = "idle"


def follow(proc):
    global status
    try:
        for line in proc.stdout:
            event = json.loads(line)
            with LOCK:
                EVENTS.append(event)
        ok = proc.wait() == 0
    except Exception:
        proc.terminate()
        ok = False
    with LOCK:
        if status == "running":
            status = "done" if ok and EVENTS and EVENTS[-1]["phase"] == 6 else "failed"


def stop():
    global status
    if child and child.poll() is None:
        child.terminate()
        child.wait(timeout=10)
        status = "stopped"


class Handler(BaseHTTPRequestHandler):
    def reply(self, payload, mime="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", mime+"; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def route(self, post=False):
        global child, status
        if self.headers.get("Host") != HOST:
            return self.send_error(403)
        if not post and self.path == "/":
            return self.reply(PAGE, "text/html")
        if self.headers.get("X-Replay-Session") != TOKEN:
            return self.send_error(403)
        if post and self.headers.get("Origin") != "http://" + HOST:
            return self.send_error(403)
        with LOCK:
            if post and self.path == "/run":
                if status != "running" and (not child or child.poll() is not None):
                    EVENTS.clear()
                    child = subprocess.Popen([sys.executable, "-B", "-u", str(Path(__file__).with_name("reproduce.py"))],
                                             stdout=subprocess.PIPE, text=True, encoding="utf-8")
                    status = "running"
                    Thread(target=follow, args=(child,), daemon=True).start()
            elif post and self.path == "/stop":
                stop()
            elif post or self.path != "/status":
                return self.send_error(404)
            result = json.dumps(dict(status=status, events=EVENTS)).encode()
        self.reply(result)

    def do_GET(self):
        self.route()

    def do_POST(self):
        self.route(True)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        HOST = f"127.0.0.1:{server.server_port}"
        print(f"FlowTrace   http://{HOST}/    Ctrl+C to stop", flush=True)
        if "--no-browser" not in sys.argv:
            webbrowser.open("http://" + HOST + "/")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            with LOCK:
                stop()
