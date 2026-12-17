"""HTTP API приёмник — ThreadingHTTPServer (POST /api/activity)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import storage


class ActivityViewerServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, cfg):
        super().__init__(("0.0.0.0", int(cfg["port"])), ViewerHandler)
        self.cfg = cfg

    def stop(self):
        try:
            self.shutdown()
        except Exception:
            pass


class ViewerHandler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, obj: dict):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            length = 0
        raw = self.rfile.read(length) if length > 0 else b""
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        # Health-check / статус — простой GET не принимает данные.
        self._send_json(200, {"status": "ok"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        cfg = self.server.cfg
        if path != cfg["path"]:
            self._send_json(404, {"status": "not_found", "path": path})
            return

        token = str(cfg.get("token") or "")
        auth = self.headers.get("Authorization") or ""
        if token:
            expected_prefix = "Bearer "
            if not auth.startswith(expected_prefix) or auth[len(expected_prefix):].strip() != token:
                self._send_json(401, {"status": "rejected", "reason": "unauthorized"})
                return

        payload = self._read_body()

        required = ["device_id", "timestamp", "interval_seconds", "active_seconds", "idle_seconds", "is_active_now"]
        missing = [k for k in required if k not in payload]
        if missing:
            self._send_json(400, {"status": "error", "reason": f"missing_fields: {','.join(missing)}"})
            return
        if not str(payload.get("device_id") or "").strip():
            self._send_json(400, {"status": "error", "reason": "invalid_device_id"})
            return
        if not isinstance(payload.get("is_active_now"), (bool, int)):
            self._send_json(400, {"status": "error", "reason": "invalid_is_active_now"})
            return

        try:
            ok = storage.insert_report(cfg, payload)
        except Exception as e:
            self._send_json(500, {"status": "error", "reason": str(e)})
            return

        if ok:
            self._send_json(200, {"status": "ok"})
        else:
            self._send_json(500, {"status": "error", "reason": "storage_error"})

    def log_message(self, fmt, *args):
        # В --noconsole консоль не выводится; журнал приёма хранится в SQLite.
        return


def run_server(cfg) -> ActivityViewerServer:
    srv = ActivityViewerServer(cfg)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv
