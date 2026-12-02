"""Small web page on the Pi: live controller state + edit config.json.

Open http://<pi-address>:8080 from the PC. Runs in a background thread of
kbm2pad; it only reads the bridge's state and hands it new settings.
"""

import json
import logging
import os
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pad_logic import ALL_ACTIONS

LOG = logging.getLogger("kbm2pad.web")
PORT = 8080
WEB_DIR = Path(__file__).with_name("web")
MAX_BODY_BYTES = 64 * 1024
SYSTEM_CACHE_SECONDS = 1.0


def read_system():
    """Temperature and power flags from vcgencmd (best effort)."""
    def run(*args):
        try:
            return subprocess.run(["vcgencmd", *args], capture_output=True, text=True,
                                  timeout=2).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""
    temp = run("measure_temp").replace("temp=", "").replace("'C", "")
    throttled = run("get_throttled").replace("throttled=", "")
    flags = int(throttled, 16) if throttled.startswith("0x") else 0
    return {
        "temp_c": float(temp) if temp.replace(".", "", 1).isdigit() else None,
        "throttled": throttled,
        "undervoltage_now": bool(flags & 0x1),
        "undervoltage_since_boot": bool(flags & 0x10000),
    }


def make_handler(bridge, config_path, keymap_from_config):
    system_cache = {"at": 0.0, "data": None}
    save_lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # keep the journal quiet
            pass

        def send_json(self, data, status=200):
            body = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                body = (WEB_DIR / "index.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/api/state":
                self.send_json(bridge.snapshot())
            elif self.path == "/api/system":
                now = time.monotonic()
                if now - system_cache["at"] > SYSTEM_CACHE_SECONDS:
                    system_cache.update(at=now, data=read_system())
                self.send_json(system_cache["data"])
            elif self.path == "/api/config":
                config = json.loads(config_path.read_text(encoding="utf-8"))
                self.send_json({"config": config, "actions": sorted(ALL_ACTIONS)})
            else:
                self.send_json({"error": "not found"}, 404)

        def do_POST(self):
            if self.path != "/api/config":
                self.send_json({"error": "not found"}, 404)
                return
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY_BYTES:
                self.send_json({"error": "bad request size"}, 400)
                return
            try:
                raw = json.loads(self.rfile.read(length))
                keymap, mouse = keymap_from_config(raw)
            except (ValueError, TypeError) as exc:
                self.send_json({"error": str(exc)}, 400)
                return
            with save_lock:
                tmp = config_path.with_suffix(".json.tmp")
                tmp.write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n",
                               encoding="utf-8")
                os.replace(tmp, config_path)
            bridge.request_settings(keymap, mouse)
            LOG.info("config saved from the web page")
            self.send_json({"ok": True})

    return Handler


def start_web_ui(bridge, config_path, keymap_from_config, port=PORT):
    try:
        server = ThreadingHTTPServer(("0.0.0.0", port),
                                     make_handler(bridge, Path(config_path), keymap_from_config))
    except OSError as exc:
        LOG.warning("web page not started on port %d: %s", port, exc)
        return None
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, name="webui", daemon=True).start()
    LOG.info("web page on http://0.0.0.0:%d", port)
    return server
