"""Activity Viewer — конфигурация приёмника HTTP API от Activity Tracker."""
import json
import os
import sys
from pathlib import Path

DEFAULTS = {
    "port": 8080,
    "path": "/api/activity",
    "token": "",
    "db_file": "activity.db",
}


def app_dir() -> Path:
    """Папка приложения: для dev — рядом со скриптом; для frozen-исполняемого — рядом с самим exe."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def default_config_path() -> Path:
    return app_dir() / "config.json"


def load_config(path=None):
    """Загружает конфиг (config.json рядом с программой / env-переопределения).

    Возвращает dict: port, path, token, db_file.
    """
    path = Path(path) if path else default_config_path()
    raw = {}
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except (json.JSONDecodeError, OSError):
            raw = {}

    cfg = dict(DEFAULTS)
    cfg.update(raw)

    token = os.environ.get("ACTIVITY_VIEWER_TOKEN", "").strip()
    if token:
        cfg["token"] = token

    try:
        cfg["port"] = int(cfg.get("port", DEFAULTS["port"]))
    except (TypeError, ValueError):
        cfg["port"] = DEFAULTS["port"]
    if not (1 <= int(cfg["port"]) <= 65535):
        cfg["port"] = DEFAULTS["port"]

    cfg["path"] = str(cfg.get("path") or DEFAULTS["path"]).strip() or DEFAULTS["path"]
    if not cfg["path"].startswith("/"):
        cfg["path"] = "/" + cfg["path"]

    cfg["db_file"] = str(cfg.get("db_file") or DEFAULTS["db_file"])
    return cfg
