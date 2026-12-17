"""Локальный тестовый приёмник отчётов (только stdlib) для проверки отправки.

Запуск:
    python test_server.py [порт]     # по умолчанию 8765

Сервер принимает POST с JSON-полезной нагрузкой, печатает её в консоль и отвечает HTTP 200.
Это позволяет проверить отправку без реального приёмника — например:
    python main.py test --config config.json   # endpoint_url = http://127.0.0.1:8765/api/activity
"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8765

class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length) if length > 0 else b"{}"
            payload = json.loads(body.decode("utf-8"))
        except Exception as e:
            print(f"[{self.address_string()}] ОШИБКА парсинга тела: {e}")
            self.send_error(400, "Bad Request")
            return

        # Печатаем принятый отчёт — удобно для визуальной проверки полей
        print(f"[{self.address_string()}] POST {self.path}")
        for key in ("device_id", "timestamp", "interval_seconds", "active_seconds",
                    "idle_seconds", "is_active_now"):
            if key in payload:
                print(f"  {key}: {payload[key]}")
        auth = self.headers.get("Authorization")
        if auth:
            # Токен не печатаем полностью — только префикс, чтобы проверить наличие заголовка
            print(f"  Authorization: {auth[:20]}... (длина {len(auth)})")
        else:
            print("  Authorization: отсутствует")

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    def log_message(self, format, *args):  # отключаем стандартный access-log — выводим сами
        pass

if __name__ == "__main__":
    import sys
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Тестовый приёмник запущен на http://127.0.0.1:{port}/api/activity")
    print("Остановка: Ctrl+C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nОстановлено пользователем.")
