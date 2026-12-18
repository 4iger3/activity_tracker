"""activity_tracker — отслеживание активности ПК и отправка статуса по HTTP.

Команды CLI:
    run     — запустить цикл отслеживания в текущем процессе (Ctrl+C для остановки)
    start   — запустить фоновый процесс без консольного окна (pythonw + detached)
    stop    — остановить фоновый процесс (через файл-флаг, graceful shutdown)
    status  — показать состояние фонового процесса и текущие настройки
    test    — отправить один отчёт сразу (проверка связи с приёмником)

Флаги:
    --config PATH   путь к config.json (по умолчанию рядом с main.py)
    --debug         вывод лога в консоль (в дополнение к файлу)
    --tray          показать трей-иконку On/Off (только для ручного запуска run, не для start)
"""
import argparse
import logging
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

# Импорты локальных модулей — main.py должен работать из любой рабочей директории,
# поэтому добавляем папку скрипта в sys.path (если запускается напрямую).
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

def app_dir() -> Path:
    """Папка приложения: для dev — рядом со скриптом; для frozen-исполняемого — рядом с самим exe."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return SCRIPT_DIR

from config import load_config          # noqa: E402
from logger import setup_logging        # noqa: E402
from sender import send_report          # noqa: E402
from tracker import ActivityTracker, get_idle_seconds  # noqa: E402

logger = logging.getLogger(__name__)

# --- Пути к служебным файлам (PID и флаг остановки) — в папке run/ рядом со скриптом ---
def run_dir() -> Path:
    return app_dir() / "run"

def pid_file() -> Path:
    return run_dir() / "tracker.pid"

def stop_flag_file() -> Path:
    return run_dir() / "stop.flag"

# --- Проверка живости процесса (Windows) через OpenProcess/GetExitCodeProcess ---
STILL_ACTIVE = 259  # значение STILL_ACTIVE из WinAPI

def is_process_alive(pid):
    """True — процесс жив, False — умер, None — неизвестно (не-Windows/ошибка)."""
    if not pid or pid <= 0:
        return False
    try:
        import ctypes
        from ctypes import wintypes
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return False
        try:
            code = wintypes.DWORD()
            ok = ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
            if not ok:
                return None
            return code.value == STILL_ACTIVE
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
    except Exception:
        # Не-Windows или ошибка WinAPI — не считаем процесс мёртвым, просто неизвестно
        return None

def read_pid():
    """Читает PID из файла pidfile. Возвращает int или None."""
    try:
        text = pid_file().read_text(encoding="utf-8").strip()
        return int(text) if text else None
    except (OSError, ValueError):
        return None

def write_pid(pid):
    run_dir().mkdir(parents=True, exist_ok=True)
    pid_file().write_text(str(pid), encoding="utf-8")

def remove_runtime_files():
    """Удаляет PID и флаг остановки (вызывается при чистом выходе процесса)."""
    for p in (pid_file(), stop_flag_file()):
        try:
            p.unlink(missing_ok=True)
        except OSError as e:
            logger.warning("Не удалось удалить %s: %s", p, e)

def find_pythonw():
    """Ищет pythonw.exe рядом с текущим интерпретатором (без консольного окна)."""
    exe = Path(sys.executable)
    candidate = exe.with_name("pythonw.exe")
    if os.name == "nt" and candidate.exists():
        return str(candidate)
    return sys.executable  # fallback — обычный python (с консольным окном)

# --- Основной цикл отслеживания активности ---
def tracking_loop(cfg, state=None, stop_event=None):
    """Цикл опроса и отправки. Возвращает None; выход — по флагу/событию остановки или Ctrl+C.

    state (dict с ключом 'sending') управляет трей-иконкой: если sending=False,
    отчёты не отправляются, но интервал всё равно продвигается и накопленные значения сбрасываются.
    stop_event — threading.Event для остановки из трея (опционально).
    """
    state = state or {"sending": True}
    sample = cfg["sample_interval_seconds"]
    interval = cfg["interval_seconds"]
    tracker = ActivityTracker(
        idle_threshold=cfg["idle_threshold_seconds"],
        sample_interval=sample,
        get_idle=get_idle_seconds,
    )
    logger.info("Цикл запущен: интервал=%dс порог idle=%dс (device=%s)",
                interval, cfg["idle_threshold_seconds"], cfg["device_id"])

    while True:
        if stop_event is not None and stop_event.is_set():
            logger.info("Остановка по событию трея — завершаем цикл...")
            break
        if stop_flag_file().exists():
            logger.info("Файл флага остановки найден — завершаем цикл...")
            break

        tracker.tick()

        if tracker.should_report(interval):
            payload = tracker.build_payload(cfg["device_id"], interval)
            if state.get("sending", True):
                ok = send_report(payload, cfg)
                logger.info("Отчёт %s (active=%ss idle=%ss now=%s)",
                            "отправлен" if ok else "НЕ отправлен",
                            payload["active_seconds"], payload["idle_seconds"],
                            payload["is_active_now"])
            else:
                logger.info("Отправка отключена (трей On/Off = Off) — отчёт пропущен "
                            "(active=%ss idle=%ss now=%s)",
                            payload["active_seconds"], payload["idle_seconds"],
                            payload["is_active_now"])
            # Интервал продвигаем всегда — даже при отключённой отправке,
            # чтобы интервалы не «накапливались» и payload соответствовал одному окну.
            tracker.reset()

        time.sleep(sample)

# --- Команды CLI ---
def cmd_run(args):
    cfg, warnings = load_config(args.config)
    setup_logging(cfg["log_file"], level=cfg["log_level"], console=args.debug)
    for w in warnings:
        logger.warning(w)

    detached = os.environ.get("ACTIVITY_TRACKER_DETACHED") == "1"
    tray_requested = args.tray or cfg["use_tray"]

    if tray_requested and not detached:
        # Трей-иконка — только для ручного запуска в консоли (не для start/фонового режима)
        import threading
        stop_event = threading.Event()
        state = {"sending": True}
        loop_thread = threading.Thread(target=tracking_loop, args=(cfg, state, stop_event), daemon=True)
        loop_thread.start()
        try:
            import tray as tray_mod
            app = tray_mod.TrayApp(state, on_quit=lambda icon: (icon.stop(), stop_event.set()))
            logger.info("Трей-иконка запущена — остановка через меню «Выход»")
            app.run()  # блокирует до выхода из трея
        except ImportError:
            logger.warning("pystray/Pillow не установлены — работаем без трей-иконки "
                           "(установите их или запустите с --tray после pip install)")
        finally:
            stop_event.set()
            loop_thread.join(timeout=10)
    else:
        if tray_requested and detached:
            logger.warning("Трей-иконка отключена в фоновом режиме — используйте start/stop или запустите run вручную с --tray")
        try:
            tracking_loop(cfg)
        except KeyboardInterrupt:
            logger.info("Получен Ctrl+C — завершаем...")

    # Чистим служебные файлы только если они относятся к этому процессу (PID совпадает)
    pid = read_pid()
    if pid == os.getpid():
        remove_runtime_files()
    logger.info("Завершение работы.")

def cmd_start(args):
    cfg, warnings = load_config(args.config)  # fail fast — до запуска фонового процесса
    setup_logging(cfg["log_file"], level=cfg["log_level"], console=args.debug)
    for w in warnings:
        logger.warning(w)

    # Уже запущен? — не плодим дубликаты
    pid = read_pid()
    if pid and is_process_alive(pid):
        print(f"Уже запущено (PID {pid}). Используйте 'stop' для остановки.")
        return 1
    if pid:
        # Устаревший файл PID — процесс умер, чистим и продолжаем
        remove_runtime_files()

    pythonw = find_pythonw()
    if getattr(sys, "frozen", False):
        # В frozen-режиме (сборка PyInstaller) запускаем сам exe без консольного окна,
        # а не интерпретатор + скрипт.
        cmd = [sys.executable, "run"]
        if args.debug:
            cmd.append("--debug")
    else:
        cmd = [pythonw, str(SCRIPT_DIR / "main.py"), "run"]
        if args.debug:
            cmd.append("--debug")

    creationflags = 0
    env = dict(os.environ)
    env["ACTIVITY_TRACKER_DETACHED"] = "1"  # дочерний процесс знает, что запущен в фоне (трей отключён)
    if os.name == "nt":
        creationflags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS

    proc = subprocess.Popen(cmd, cwd=str(SCRIPT_DIR), env=env, creationflags=creationflags)
    write_pid(proc.pid)
    print(f"Запущено в фоне (PID {proc.pid}). Лог: {cfg['log_file']}")
    return 0

def cmd_stop(args):
    pid = read_pid()
    if not pid:
        print("Не запущено (файл PID отсутствует).")
        remove_runtime_files()
        return 0

    alive = is_process_alive(pid)
    if alive is False:
        print(f"Процесс {pid} уже не запущен — удаляю устаревшие файлы.")
        remove_runtime_files()
        return 0

    # Graceful shutdown через файл-флаг: дочерний процесс сам завершится и очистит файлы
    run_dir().mkdir(parents=True, exist_ok=True)
    stop_flag_file().touch()
    print(f"Отправлена команда остановки (PID {pid})...")

    for _ in range(20):  # до ~10 секунд ожидания чистого выхода
        time.sleep(0.5)
        if is_process_alive(pid) is False:
            print(f"Процесс {pid} остановлен.")
            remove_runtime_files()
            return 0

    # Таймаут — принудительная остановка как крайняя мера (с предупреждением)
    print(f"Процесс {pid} не завершился за 10 с — принудительная остановка через taskkill...", file=sys.stderr)
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, text=True, timeout=15)
    except Exception as e:
        print(f"Не удалось принудительно остановить процесс {pid}: {e}", file=sys.stderr)
        return 1
    remove_runtime_files()
    print(f"Процесс {pid} принудительно остановлен.")
    return 0

def cmd_status(args):
    cfg, warnings = load_config(args.config)
    setup_logging(cfg["log_file"], level=cfg["log_level"], console=False)
    for w in warnings:
        logger.warning(w)

    pid = read_pid()
    alive = is_process_alive(pid) if pid else None

    print(f"Статус: {'запущен' if alive else 'не запущен'}" + (f" (PID {pid})" if pid and alive else ""))
    print(f"device_id:  {cfg['device_id']}")
    print(f"endpoint:   {cfg['endpoint_url']}")
    print(f"interval:   {cfg['interval_seconds']} с (порог idle: {cfg['idle_threshold_seconds']} с)")
    print(f"log file:   {cfg['log_file']}")
    if pid and alive is None:
        print("Внимание: не удалось проверить живость процесса (не-Windows или ошибка WinAPI).")
    return 0

def cmd_test(args):
    cfg, warnings = load_config(args.config)
    setup_logging(cfg["log_file"], level=cfg["log_level"], console=True)
    for w in warnings:
        logger.warning(w)

    # Один реальный отчёт сразу (без ожидания полного интервала) — проверка связи и детекции активности
    tracker = ActivityTracker(idle_threshold=cfg["idle_threshold_seconds"], get_idle=get_idle_seconds)
    tracker.tick()
    time.sleep(2)
    tracker.tick()
    payload = tracker.build_payload(cfg["device_id"], cfg["interval_seconds"])
    print(f"Отправка тестового отчёта на {cfg['endpoint_url']} ...")
    print(f"  device_id={payload['device_id']} active={payload['active_seconds']}s "
          f"idle={payload['idle_seconds']}s now={payload['is_active_now']} ts={payload['timestamp']}")
    ok = send_report(payload, cfg)
    print("Результат: " + ("OK — сервер ответил успешно" if ok else "ОШИБКА — отчёт не доставлен"))
    return 0 if ok else 1

# --- Точка входа ---
def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", default=None, help="путь к config.json (по умолчанию рядом с main.py)")
    common.add_argument("--debug", action="store_true", help="вывод лога в консоль")

    parser = argparse.ArgumentParser(description="Отслеживание активности ПК и отправка статуса по HTTP")
    sub = parser.add_subparsers(dest="command")

    p_run = sub.add_parser("run", parents=[common], help="запустить цикл отслеживания в текущем процессе")
    p_run.add_argument("--tray", action="store_true", help="показать трей-иконку On/Off (только для ручного запуска)")
    p_run.set_defaults(func=cmd_run)

    p_start = sub.add_parser("start", parents=[common], help="запустить фоновый процесс без консольного окна")
    p_start.set_defaults(func=cmd_start)

    p_stop = sub.add_parser("stop", parents=[common], help="остановить фоновый процесс (graceful shutdown)")
    p_stop.set_defaults(func=cmd_stop)

    p_status = sub.add_parser("status", parents=[common], help="показать состояние и настройки")
    p_status.set_defaults(func=cmd_status)

    p_test = sub.add_parser("test", parents=[common], help="отправить один отчёт сразу (проверка связи)")
    p_test.set_defaults(func=cmd_test)

    return parser

def main():
    args = build_parser().parse_args()
    try:
        if getattr(args, "command", None) is None:
            # Запуск без команды (например, двойной клик по exe из ярлыка установщика) — стартуем в фоне
            return cmd_start(SimpleNamespace(debug=False, config=None))
        code = args.func(args)
    except ValueError as e:
        print(f"Ошибка конфигурации: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nПрервано пользователем (Ctrl+C).", file=sys.stderr)
        return 130
    return code if isinstance(code, int) else 0

if __name__ == "__main__":
    sys.exit(main())
