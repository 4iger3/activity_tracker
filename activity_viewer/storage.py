"""Хранение истории принятых отчётов Activity Tracker — SQLite (activity.db)."""
import sqlite3
import time
from pathlib import Path

from config import app_dir

SCHEMA = """
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    received_at TEXT NOT NULL,
    device_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    interval_seconds INTEGER,
    active_seconds REAL,
    idle_seconds REAL,
    is_active_now INTEGER,
    status TEXT NOT NULL DEFAULT 'ok'
);
CREATE INDEX IF NOT EXISTS idx_reports_received_at ON reports(received_at);
"""


def _db_path(cfg) -> Path:
    p = Path(str(cfg.get("db_file") or "activity.db"))
    if not p.is_absolute():
        p = app_dir() / p
    return p


def _conn(db_path):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.executescript(SCHEMA)
    return conn


def insert_report(cfg, report: dict) -> bool:
    """Сохраняет принятый отчёт. Возвращает True при успехе."""
    db_path = _db_path(cfg)
    conn = _conn(db_path)
    try:
        cur = conn.execute(
            "INSERT INTO reports (received_at, device_id, timestamp, interval_seconds, active_seconds, idle_seconds, is_active_now, status) VALUES (?,?,?,?,?,?,?,?)",
            (
                time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                str(report.get("device_id") or ""),
                str(report.get("timestamp") or ""),
                int(float(report.get("interval_seconds") or 0)),
                float(report.get("active_seconds") or 0.0),
                float(report.get("idle_seconds") or 0.0),
                1 if bool(report.get("is_active_now")) else 0,
                "ok",
            ),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def fetch_recent(cfg, limit: int = 200) -> list:
    """Возвращает последние N отчётов (сначала новые)."""
    db_path = _db_path(cfg)
    conn = _conn(db_path)
    try:
        cur = conn.execute(
            "SELECT id, received_at, device_id, timestamp, interval_seconds, active_seconds, idle_seconds, is_active_now, status FROM reports ORDER BY id DESC LIMIT ?",
            (int(limit),),
        )
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        rows.reverse()  # чтобы первым шёл самый новый
        return rows
    finally:
        conn.close()


def clear_history(cfg) -> None:
    db_path = _db_path(cfg)
    conn = _conn(db_path)
    try:
        conn.execute("DELETE FROM reports")
        conn.commit()
    finally:
        conn.close()
