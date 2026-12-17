"""HTTP-отправка отчёта о статусе на удалённый приёмник.

Устойчивость:
- Retry с экспоненциальной задержкой (base * 2^(попытка-1)) между попытками.
- Таймаут запроса — не висим бесконечно.
- Любая ошибка сети/сервера логируется и возвращает False, но НЕ роняет программу.
"""
import logging
import time

import requests

logger = logging.getLogger(__name__)


def send_report(payload, cfg, sleep=time.sleep):
    """Отправляет payload на endpoint_url из конфига. Возвращает True при успехе (2xx).

    sleep — инжектируемая функция ожидания (для тестов без реальной задержки).
    """
    url = cfg["endpoint_url"]
    token = str(cfg.get("token", "") or "").strip()
    attempts = int(cfg.get("retry_attempts", 3))
    base_delay = float(cfg.get("retry_base_delay_seconds", 2))
    timeout = float(cfg.get("request_timeout_seconds", 10))

    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    for attempt in range(1, attempts + 1):
        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
            if 200 <= resp.status_code < 300:
                logger.info("Отчёт отправлен (HTTP %s): device=%s active=%ss idle=%ss now=%s",
                            resp.status_code, payload.get("device_id"),
                            payload.get("active_seconds"), payload.get("idle_seconds"),
                            payload.get("is_active_now"))
                return True
            logger.warning("Сервер ответил HTTP %s (попытка %d/%d): %s",
                           resp.status_code, attempt, attempts, resp.text[:200])
        except requests.RequestException as e:
            logger.warning("Ошибка отправки (попытка %d/%d): %s", attempt, attempts, e)

        if attempt < attempts:
            delay = base_delay * (2 ** (attempt - 1))  # экспоненциальная задержка: 2с, 4с, ...
            logger.info("Повтор через %.1f с...", delay)
            sleep(delay)

    logger.error("Не удалось отправить отчёт после %d попыток (endpoint: %s)", attempts, url)
    return False
