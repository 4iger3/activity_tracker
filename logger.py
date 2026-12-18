"""Настройка логирования: файл всегда + консоль при отладке.

Логгер именованный ("activity_tracker") — модули импортируют его через
logging.getLogger(__name__) и получают дочерний логгер, который пишет в тот же файл.
"""
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOGGER_NAME = "activity_tracker"

# Формат строки лога: время, уровень, имя модуля, сообщение
FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging(log_file, level="INFO", console=False):
    """Настраивает логгер. Идемпотентно: повторный вызов не дублирует обработчики.

    log_file — путь к файлу лога (относительно папки проекта или абсолютный).
    console=True добавляет вывод в консоль (для отладки / режима run с --debug).
    """
    logger = logging.getLogger()  # ROOT-логгер: модули (main/sender/tracker) вызывают getLogger(__name__)
    if logger.handlers:  # уже настроен — не дублируем обработчики
        return logger

    logger.setLevel(level)
    logger.propagate = True  # модуль-логгеры пробрасывают записи в root — root пишет в файл/консоль

    fmt = logging.Formatter(FORMAT, datefmt=DATE_FORMAT)

    # --- Файловый обработчик с ротацией: 1 МБ x 3 файла ---
    log_path = Path(log_file)
    if not log_path.is_absolute():
        base = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
        log_path = base / log_path
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_path, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(fmt)
        logger.addHandler(file_handler)
    except OSError as e:
        # Не роняем программу из-за недоступного файла лога — только предупреждение в консоль
        print(f"[logger] не удалось открыть файл лога {log_path}: {e}")

    # --- Консольный обработчик (только при отладке) ---
    if console:
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(fmt)
        logger.addHandler(console_handler)

    return logger
