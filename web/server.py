"""Loopback-only FlowTrace server. One experiment per process, summaries only."""
import argparse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import webbrowser

from build import HERE, snapshot, read
from providers import available
from reproduce import allowed, SEEDS

STORE = HERE.parent / ".flowtrace"
TOKEN = secrets.token_hex(20)
LOCK = threading.RLock()
active = None
worker = None
assets = ("style.css", "topology.js", "live.js", "process.js", "app.js")


def persist(job):
    STORE.mkdir(exist_ok=True)
    path = STORE / (job["id"] + ".json")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(job, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    tmp.replace(path)


def previous():
    jobs = {}
    for path in sorted(STORE.glob("run-*.json"), key=lambda p:p.stat().st_mtime, reverse=True)[:40]:
        try:
            item = json.loads(path.read_text("utf-8"))
            if path.stem == item["id"] and allowed(item["mode"], item["seed"]) and item["events"]:
                jobs[item["id"]] = item
        except (KeyError, ValueError, OSError, TypeError):
            continue
    return jobs


history = previous()


def consume(proc, job):
    try:
        for line in proc.stdout:
            try:
                event = json.loads(line)
                if not isinstance(event, dict) or "phase" not in event:
                    continue
            except ValueError:
                continue
            with LOCK:
                if job["status"] == "running":
                    job["events"].append(event)
    finally:
        code = proc.wait()
        with LOCK:
            events = job["events"]
            phase = events[-1]["phase"] if events else None
            if job["status"] == "stopping":
                job["status"] = "stopped"
            elif code == 0 and phase == 6:
                job["status"] = "done"
            else:
                job["status"] = "error"
                if phase != -1:
                    events.append(dict(phase=-1, message="工作进程意外中止，请检查运行环境"))
            if events:
                history[job["id"]] = job
                try:
                    persist(job)
                except OSError:
                    job["unsaved"] = True


def launch(mode, seed):
    global worker, active
    providers = available()
    if not allowed(mode, seed) or (mode in providers and not providers[mode]["ready"]):
        return False
    worker = subprocess.Popen([sys.executable, "-B", "-u", str(HERE / "reproduce.py"), mode, str(seed)],
                              cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              env={**os.environ, "PYTHONUTF8":"1"})
    active = dict(id="run-"+secrets.token_hex(8), mode=mode, model=providers.get(mode, {}).get("model"),
                  started=datetime.now().isoformat(timespec="seconds"), seed=seed, status="running", events=[])
    threading.Thread(target=consume, args=(worker, active), daemon=True).start()
    return True


def page():
    payload = json.dumps(snapshot(), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    html = read(HERE / "index.html").replace("<!--session-->", TOKEN)
    html = html.replace("<style><!--style.css--></style>", '<link rel="stylesheet" href="/style.css">')
    for name in assets[1:]:
        html = html.replace("<!--"+name+"-->", f'</script><script src="/{name}"></script><script>')
    return html.replace("<!--data-->", payload.replace("<", "\\u003c"))


class LocalServer(ThreadingHTTPServer):
    # Windows may otherwise allow two independent listeners on the same port.
    allow_reuse_address = False


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, obj, kind="application/json", code=200):
        data = (json.dumps(obj, ensure_ascii=False, allow_nan=False) if kind=="application/json" else obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind+"; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.send({}, code=403)
        if self.path == "/":
            return self.send(page(), "text/html")
        if self.path[1:] in assets:
            return self.send(read(HERE/self.path[1:]), "text/css" if self.path.endswith("css") else "text/javascript")
        return self.send({}, code=404)

    def do_POST(self):
        if (self.headers.get("Host") != self.server.host or self.headers.get("Origin") != "http://"+self.server.host
                or self.headers.get("X-Replay-Session") != TOKEN):
            return self.send({}, code=403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size < 512:
                raise ValueError()
            data = json.loads(self.rfile.read(size))
            if not isinstance(data,dict):
                raise ValueError()
        except ValueError:
            return self.send({}, code=400)
        with LOCK:
            busy = active and active["status"] in ("running", "stopping")
            if self.path == "/run":
                if busy:
                    return self.send({"error":"已有实验在运行"}, code=409)
                if not launch(data.get("mode"), data.get("seed")):
                    return self.send({"error":"配置或场景不可用"}, code=400)
            elif self.path == "/stop":
                if busy and active["id"] == data.get("id"):
                    active["status"] = "stopping"
                    worker.terminate()
            elif self.path == "/record":
                return self.send(history.get(str(data.get("id"))))
            elif self.path != "/status":
                return self.send({}, code=404)
            items = sorted(history.values(), key=lambda r:r["started"], reverse=True)[:40]
            self.send(dict(job=active, seeds=SEEDS, providers=available(),
                           history=[{k:v for k,v in r.items() if k!="events"} for r in items]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        server = LocalServer(("127.0.0.1",args.port), Handler)
    except OSError:
        server = LocalServer(("127.0.0.1",0), Handler)
    server.host = "127.0.0.1:"+str(server.server_port)
    url = "http://"+server.host+"/"
    print(url, flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if worker and worker.poll() is None:
            worker.terminate()
        server.server_close()
