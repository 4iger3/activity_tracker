"""Загрузка и проверка конфигурации приложения.

Конфиг хранится в JSON-файле (по умолчанию config.json рядом с main.py).
Секреты (токен, URL приёмника) можно переопределить переменными окружения:
    ACTIVITY_TRACKER_TOKEN     — токен авторизации (Bearer)
    ACTIVITY_TRACKER_ENDPOINT  — URL приёмника
Это позволяет не хранить секреты в файле.
"""
import json
import os
import sys
import uuid
from pathlib import Path

# Значения по умолчанию, если поле отсутствует в config.json
DEFAULTS = {
    "device_id": "",                       # уникальный идентификатор устройства (автогенерируется)
    "endpoint_url": "",                    # URL приёмника (обязательно для отправки)
    "token": "",                           # Bearer-токен (лучше через env ACTIVITY_TRACKER_TOKEN)
    "interval_seconds": 600,               # интервал между отчётами (10 минут)
    "idle_threshold_seconds": 60,          # порог неактивности: нет ввода дольше — считаем ПК спящим/неактивным
    "sample_interval_seconds": 1,          # как часто опрашивать GetLastInputInfo (в секундах)
    "retry_attempts": 3,                   # попыток отправки при ошибке сети/сервера
    "retry_base_delay_seconds": 2,         # базовая задержка между попытками (экспоненциальная)
    "request_timeout_seconds": 10,         # таймаут HTTP-запроса
    "log_file": "logs/tracker.log",        # файл лога (относительно папки проекта)
    "log_level": "INFO",                   # DEBUG / INFO / WARNING / ERROR
    "use_tray": False,                     # показывать трей-иконку в режиме run (опционально)
}

# Путь к файлу конфига по умолчанию — рядом с main.py / с exe (frozen-режим)
def default_config_path() -> Path:
    base = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    return base / "config.json"


def load_config(path=None):
    """Загружает конфиг, применяет env-переопределения и проверяет его.

    Возвращает (cfg, warnings): cfg — словарь с гарантированными ключами,
    warnings — список предупреждений (например, автогенерация device_id).

    Выбрасывает ValueError при критически некорректном конфиге.
    """
    path = Path(path) if path else default_config_path()

    raw = {}
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            raise ValueError(f"Не удалось прочитать конфиг {path}: {e}")
        if not isinstance(raw, dict):
            raise ValueError(f"Конфиг {path} должен содержать JSON-объект (словарь).")

    cfg = dict(DEFAULTS)
    cfg.update(raw)

    # Переменные окружения переопределяют файл — секреты не храним в репозитории
    env_token = os.environ.get("ACTIVITY_TRACKER_TOKEN", "").strip()
    if env_token:
        cfg["token"] = env_token
    env_endpoint = os.environ.get("ACTIVITY_TRACKER_ENDPOINT", "").strip()
    if env_endpoint:
        cfg["endpoint_url"] = env_endpoint

    warnings = []

    # device_id: если не задан — генерируем и сохраняем обратно в файл,
    # чтобы устройство имело стабильный идентификатор между перезапусками.
    if not str(cfg.get("device_id", "")).strip():
        cfg["device_id"] = uuid.uuid4().hex
        try:
            save_config(path, cfg)
            warnings.append(f"device_id не был задан — сгенерирован и сохранён в {path}")
        except OSError as e:
            warnings.append(f"Не удалось сохранить device_id в {path}: {e}")

    # --- Проверки (критичные ошибки — ValueError, мягкие — предупреждения) ---
    url = str(cfg.get("endpoint_url", "")).strip()
    if not url:
        raise ValueError(
            "endpoint_url не задан в конфиге (или через ACTIVITY_TRACKER_ENDPOINT).\n"
            "Укажите URL приёмника, например https://example.com/api/activity"
        )
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"endpoint_url должен начинаться с http:// или https:// (получено: {url!r})")

    try:
        cfg["interval_seconds"] = int(cfg.get("interval_seconds", 600))
    except (TypeError, ValueError):
        raise ValueError(f"interval_seconds должен быть целым числом (получено: {cfg.get('interval_seconds')!r})")
    if cfg["interval_seconds"] < 10:
        warnings.append(f"interval_seconds={cfg['interval_seconds']} — очень маленький интервал, возможно опечатка")

    try:
        cfg["idle_threshold_seconds"] = int(cfg.get("idle_threshold_seconds", 60))
    except (TypeError, ValueError):
        raise ValueError(f"idle_threshold_seconds должен быть целым числом (получено: {cfg.get('idle_threshold_seconds')!r})")

    try:
        cfg["sample_interval_seconds"] = int(cfg.get("sample_interval_seconds", 1))
    except (TypeError, ValueError):
        raise ValueError(f"sample_interval_seconds должен быть целым числом (получено: {cfg.get('sample_interval_seconds')!r})")
    if cfg["sample_interval_seconds"] < 1:
        warnings.append("sample_interval_seconds < 1 — принудительно установлено в 1")
        cfg["sample_interval_seconds"] = 1

    try:
        cfg["retry_attempts"] = int(cfg.get("retry_attempts", 3))
    except (TypeError, ValueError):
        raise ValueError(f"retry_attempts должен быть целым числом (получено: {cfg.get('retry_attempts')!r})")
    if cfg["retry_attempts"] < 1:
        warnings.append("retry_attempts < 1 — принудительно установлено в 1")
        cfg["retry_attempts"] = 1

    try:
        cfg["retry_base_delay_seconds"] = float(cfg.get("retry_base_delay_seconds", 2))
    except (TypeError, ValueError):
        raise ValueError(f"retry_base_delay_seconds должен быть числом (получено: {cfg.get('retry_base_delay_seconds')!r})")

    try:
        cfg["request_timeout_seconds"] = float(cfg.get("request_timeout_seconds", 10))
    except (TypeError, ValueError):
        raise ValueError(f"request_timeout_seconds должен быть числом (получено: {cfg.get('request_timeout_seconds')!r})")

    level = str(cfg.get("log_level", "INFO")).upper()
    if level not in ("DEBUG", "INFO", "WARNING", "ERROR"):
        warnings.append(f"Неизвестный log_level {level!r} — используется INFO")
        level = "INFO"
    cfg["log_level"] = level

    cfg["use_tray"] = bool(cfg.get("use_tray", False))

    return cfg, warnings


def save_config(path, cfg):
    """Сохраняет конфиг обратно в файл (используется для автогенерации device_id)."""
    path = Path(path)
    # Не сохраняем env-переопределённые секреты в файл: токен и endpoint,
    # заданные через переменные окружения, не должны утекать в config.json.
    to_save = dict(cfg)
    if os.environ.get("ACTIVITY_TRACKER_TOKEN", "").strip():
        to_save["token"] = ""
    if os.environ.get("ACTIVITY_TRACKER_ENDPOINT", "").strip():
        to_save["endpoint_url"] = ""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(to_save, f, ensure_ascii=False, indent=2)
