"""Тесты GUI ActivityViewer: авто-старт сервера, отсутствие кнопок Start/Stop."""
import sys
import unittest
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
ACTIVITY_VIEWER_DIR = PROJECT_DIR / "activity_viewer"
sys.path.insert(0, str(ACTIVITY_VIEWER_DIR))

import tkinter as tk  # noqa: E402
from tkinter import ttk  # noqa: E402

import main as viewer_main  # noqa: E402


def iter_buttons(widget, acc):
    for child in widget.winfo_children():
        if isinstance(child, ttk.Button):
            acc.append(str(child.cget("text")))
        iter_buttons(child, acc)
    return acc


class ActivityViewerGuiTests(unittest.TestCase):
    def test_no_start_stop_buttons(self):
        root = tk.Tk()
        try:
            app = viewer_main.ActivityViewerApp(root)
            texts = iter_buttons(root, [])
            self.assertNotIn("Start Server", texts)
            self.assertNotIn("Stop Server", texts)
        finally:
            try:
                app.stop_server()
            except Exception:
                pass
            root.destroy()

    def test_server_auto_started(self):
        root = tk.Tk()
        try:
            app = viewer_main.ActivityViewerApp(root)
            self.assertIsNotNone(app.srv, "сервер должен стартовать автоматически при запуске")
            self.assertIn("RUNNING", app.status_var.get())
        finally:
            try:
                app.stop_server()
            except Exception:
                pass
            root.destroy()


if __name__ == "__main__":
    unittest.main()
