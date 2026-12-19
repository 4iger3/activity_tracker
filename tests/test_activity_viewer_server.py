"""Тесты HTTP API приёмника ActivityViewer (POST /api/activity -> SQLite)."""
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR / "activity_viewer"))

import server  # noqa: E402
import storage  # noqa: E402
from config import load_config  # noqa: E402

HOST = "127.0.0.1"
PORT = 8899
API_PATH = "/api/activity"


class ActivityViewerServerTests(unittest.TestCase):
    def setUp(self):
        tmpdir = tempfile.mkdtemp()
        cfg = dict(load_config())
        cfg["port"] = PORT
        cfg["path"] = API_PATH
        cfg["db_file"] = str(Path(tmpdir) / "activity.db")
        self.cfg = cfg
        self.srv = server.run_server(self.cfg)
        self.base = f"http://{HOST}:{PORT}"

    def tearDown(self):
        self.srv.stop()

    def _wait_ready(self, timeout: float = 10.0) -> None:
        deadline = time.time() + timeout
        last_err = None
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"{self.base}{API_PATH}", timeout=2) as r:
                    if r.status == 200:
                        return
            except Exception as e:  # noqa: BLE001
                last_err = e
            time.sleep(0.05)
        self.fail(f"сервер не поднялся за {timeout}s: {last_err}")

    def test_get_health_returns_ok(self):
        self._wait_ready()
        with urllib.request.urlopen(f"{self.base}{API_PATH}", timeout=5) as r:
            self.assertEqual(r.status, 200)
            self.assertEqual(json_loads(r.read().decode("utf-8")), {"status": "ok"})

    def test_post_activity_stores_report(self):
        self._wait_ready()
        payload = {
            "device_id": "test-device-1",
            "timestamp": "2026-12-18T12:00:00Z",
            "interval_seconds": 600,
            "active_seconds": 420,
            "idle_seconds": 180,
            "is_active_now": True,
        }
        token = str(self.cfg.get("token") or "")
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(
            f"{self.base}{API_PATH}",
            data=json_dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            self.assertEqual(r.status, 200)
            self.assertEqual(json_loads(r.read().decode("utf-8")), {"status": "ok"})

        rows = storage.fetch_recent(self.cfg, limit=10)
        self.assertTrue(len(rows) >= 1)
        row = rows[0]
        self.assertEqual(row["device_id"], "test-device-1")
        self.assertEqual(row["status"], "ok")
        self.assertEqual(int(row["active_seconds"]), 420)

    def test_post_unknown_path_returns_404(self):
        self._wait_ready()
        req = urllib.request.Request(
            f"{self.base}/api/unknown",
            data=json_dumps({}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(ctx.exception.code, 404)


def json_dumps(obj) -> str:
    import json
    return json.dumps(obj)


def json_loads(s: str):
    import json
    return json.loads(s)


if __name__ == "__main__":
    unittest.main()
