"""Отслеживание активности пользователя через WinAPI (GetLastInputInfo).

Логика:
- GetLastInputInfo возвращает dwTime — количество миллисекунд с момента последнего ввода
  (клавиатура/мышь), отсчитываемых от загрузки системы (GetTickCount).
- Разница между текущим GetTickCount и dwTime даёт время бездействия в секундах.
- Оба значения — DWORD (32 бита): при переполнении ~49.7 дней разность считаем по модулю 2^32,
  что корректно обрабатывает «заворот» таймера.
"""
import time
from datetime import datetime, timezone

try:
    # GetLastInputInfo доступен только на Windows; импорт не должен падать на других ОС —
    # тогда get_idle_seconds() просто вернёт None и программа продолжит работу с предупреждением.
    import ctypes
    from ctypes import wintypes

    class _LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    def get_idle_seconds():
        """Возвращает секунды с последнего ввода пользователя или None при ошибке/не-Windows."""
        try:
            info = _LASTINPUTINFO()
            info.cbSize = ctypes.sizeof(_LASTINPUTINFO)
            if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
                return None
            tick_now = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
            last = info.dwTime & 0xFFFFFFFF
            # Разность по модулю 2^32 — корректно при переполнении DWORD-таймера (~49.7 дней)
            return ((tick_now - last) & 0xFFFFFFFF) / 1000.0
        except Exception:
            return None
except ImportError:  # не Windows — WinAPI недоступна
    def get_idle_seconds():
        return None


class ActivityTracker:
    """Накапливает активное/неактивное время за текущий интервал отчёта.

    Использование (в main.py):
        tracker = ActivityTracker(idle_threshold=60, clock=time.time, get_idle=get_idle_seconds)
        while not stop_flag.exists():
            tracker.tick()               # один «тик» (sample_interval_seconds)
            if tracker.should_report(now, interval_seconds):
                payload = tracker.build_payload(device_id, interval_seconds)
                sender.send(payload, cfg)
                tracker.reset()
            time.sleep(sample_interval)

    clock и get_idle инжектируются — это упрощает тестирование без реального WinAPI.
    """

    def __init__(self, idle_threshold=60, sample_interval=1, clock=time.time, get_idle=None):
        self.idle_threshold = float(idle_threshold)
        self.sample_interval = max(1, int(sample_interval))
        self.clock = clock                       # функция времени (по умолчанию time.time)
        self.get_idle = get_idle or get_idle_seconds  # функция -> секунды бездействия или None

        self.active_seconds = 0.0
        self.idle_seconds = 0.0
        self.last_tick_time = None               # время последнего tick() (для расчёта dt)
        self.is_active_now = False               # классификация на момент последнего tick()
        self.interval_start = None               # начало текущего интервала отчёта

    def reset(self):
        """Сбрасывает накопленные счётчики и начинает новый интервал."""
        self.active_seconds = 0.0
        self.idle_seconds = 0.0
        self.interval_start = self.clock()

    def tick(self):
        """Один опрос активности за прошедший интервал между вызовами (или sample_interval)."""
        now = self.clock()
        if self.last_tick_time is None:
            # Первый тик — только фиксируем время, не считаем dt
            self.last_tick_time = now
            if self.interval_start is None:
                self.interval_start = now
            return
        dt = max(0.0, now - self.last_tick_time)
        self.last_tick_time = now

        idle = self.get_idle()
        if idle is None:
            # Не удалось определить бездействие (не-Windows / ошибка WinAPI) — не считаем, но и не падаем
            return

        active = idle <= self.idle_threshold
        self.is_active_now = active
        if active:
            self.active_seconds += dt
        else:
            self.idle_seconds += dt

    def should_report(self, interval_seconds):
        """True, если прошёл полный интервал с начала текущего отчёта."""
        if self.interval_start is None:
            return False
        return (self.clock() - self.interval_start) >= interval_seconds

    def build_payload(self, device_id, interval_seconds):
        """Собирает JSON-полезную нагрузку для отправки на приёмник."""
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") + "Z"
        return {
            "device_id": device_id,
            "timestamp": ts,
            "interval_seconds": int(interval_seconds),
            "active_seconds": int(self.active_seconds),
            "idle_seconds": int(self.idle_seconds),
            "is_active_now": bool(self.is_active_now),
        }
