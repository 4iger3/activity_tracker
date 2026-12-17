"""Опциональная трей-иконка (pystray + Pillow) — только для ручного запуска run --tray.

Иконка показывает состояние отправки через текст меню: «Отправка: ВКЛ/ВЫКЛ».
При переключении On/Off флаг state['sending'] меняется на месте, и цикл отслеживания
(в другом потоке) начинает пропускать или возобновлять отправку отчётов.

Трей НЕ используется в фоновом режиме (start) — там управление через start/stop.
Если pystray/Pillow не установлены, main.py продолжит работу без трея.
"""
import logging

logger = logging.getLogger(__name__)

def _make_icon():
    """Генерирует простую иконку (круг с точкой) без внешних файлов — через Pillow."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([4, 4, 60, 60], fill=(30, 90, 160, 255))   # синий фон
    d.ellipse([24, 24, 40, 40], fill=(255, 255, 255, 255))  # белая точка — «активность»
    return img

class TrayApp:
    def __init__(self, state, on_quit):
        """state — dict с ключом 'sending' (bool). on_quit(icon) вызывается при выходе."""
        self.state = state
        self.on_quit = on_quit
        import pystray  # импортируем здесь — модуль опционален
        self.pystray = pystray
        self.icon = pystray.Icon("activity_tracker", _make_icon(), "Activity Tracker")
        self._rebuild_menu()

    def _rebuild_menu(self):
        import pystray
        sending = bool(self.state.get("sending", True))
        label = "Отправка: ВКЛ" if sending else "Отправка: ВЫКЛ"
        menu = pystray.Menu(
            pystray.MenuItem(label, self._toggle, checked=lambda item: bool(self.state.get("sending", True))),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Выход", self._quit),
        )
        # Некоторые версии pystray не поддерживают переопределение menu через свойство —
        # защищаемся, чтобы переключение On/Off не приводило к падению трея.
        try:
            self.icon.menu = menu
        except Exception as e:
            logger.warning("Не удалось обновить меню трей-иконки: %s", e)

    def _toggle(self, icon=None, item=None):
        self.state["sending"] = not bool(self.state.get("sending", True))
        logger.info("Трей: отправка %s", "ВКЛЮЧЕНА" if self.state["sending"] else "ВЫКЛЮЧЕНА")
        self._rebuild_menu()  # обновить текст меню под новое состояние

    def _quit(self, icon=None, item=None):
        logger.info("Трей: выход по запросу пользователя")
        try:
            self.on_quit(icon)  # вызывающий код (main.py) завершит трей и цикл отслеживания
        except Exception as e:
            logger.warning("Ошибка при выходе из трея: %s", e)

    def run(self):
        self.icon.run()  # блокирует до вызова icon.stop() (через меню «Выход»)
