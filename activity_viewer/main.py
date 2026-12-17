"""Activity Viewer — GUI-интерфейс приёмника API-сигналов Activity Tracker (tkinter)."""
import tkinter as tk
from tkinter import ttk

import server
import storage
from config import load_config


class ActivityViewerApp:
    def __init__(self, root):
        self.root = root
        self.cfg = load_config()
        self.srv = None

        root.title("Activity Viewer")
        root.geometry("940x560")
        root.protocol("WM_DELETE_WINDOW", self._on_close)

        top = ttk.Frame(root)
        top.pack(fill="x", padx=10, pady=6)

        self.status_var = ttk.StringVar(value="Server: STOPPED")
        self.port_var = ttk.StringVar(value=f"Port: {self.cfg['port']}")
        self.path_var = ttk.StringVar(value=f"API path: {self.cfg['path']}")
        self.token_var = ttk.StringVar(value="Token: not required" if not self.cfg.get("token") else "Token: required")

        ttk.Label(top, textvariable=self.status_var, font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(top, textvariable=self.port_var).pack(anchor="w")
        ttk.Label(top, textvariable=self.path_var).pack(anchor="w")
        ttk.Label(top, textvariable=self.token_var).pack(anchor="w")

        main = ttk.Frame(root)
        main.pack(fill="both", expand=True, padx=10, pady=4)

        cols = (
            ("id", "ID", 50),
            ("received_at", "Received", 150),
            ("device_id", "Device", 140),
            ("timestamp", "Timestamp", 150),
            ("interval_seconds", "Interval(s)", 90),
            ("active_seconds", "Active(s)", 90),
            ("idle_seconds", "Idle(s)", 90),
            ("is_active_now", "Active now", 90),
            ("status", "Status", 90),
        )
        self.tree = ttk.Treeview(main, columns=[c[0] for c in cols], show="headings", height=10)
        for cid, title, width in cols:
            self.tree.heading(cid, text=title)
            self.tree.column(cid, width=width, anchor="center")
        vsb = ttk.Scrollbar(main, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(main, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        main.grid_rowconfigure(0, weight=1)
        main.grid_columnconfigure(0, weight=1)

        bottom = ttk.Frame(root)
        bottom.pack(fill="x", padx=10, pady=8)

        ttk.Button(bottom, text="Start Server", command=self.start_server).pack(side="left", padx=4)
        ttk.Button(bottom, text="Stop Server", command=self.stop_server).pack(side="left", padx=4)
        ttk.Button(bottom, text="Clear History", command=self.clear_history).pack(side="left", padx=4)

        self.refresh()
        self.root.after(1000, self._poll)  # периодический опрос истории из SQLite

    def start_server(self):
        if self.srv is not None:
            return
        self.srv = server.run_server(self.cfg)
        self.refresh()
        self.status_var.set(f"Server: RUNNING — 0.0.0.0:{self.cfg['port']}")

    def stop_server(self):
        if self.srv is None:
            return
        self.srv.stop()
        self.srv = None
        self.status_var.set("Server: STOPPED")

    def clear_history(self):
        storage.clear_history(self.cfg)
        self.refresh()

    def refresh(self):
        rows = storage.fetch_recent(self.cfg, limit=200)
        self.tree.delete(*self.tree.get_children())
        for r in rows:
            self.tree.insert(
                "",
                "end",
                values=(
                    str(r.get("id")),
                    str(r.get("received_at")),
                    str(r.get("device_id")),
                    str(r.get("timestamp")),
                    str(r.get("interval_seconds")),
                    str(r.get("active_seconds")),
                    str(r.get("idle_seconds")),
                    str(r.get("is_active_now")),
                    str(r.get("status")),
                ),
            )

    def _poll(self):
        self.refresh()
        self.root.after(1000, self._poll)

    def _on_close(self):
        self.stop_server()
        self.root.destroy()


def main():
    root = tk.Tk()
    app = ActivityViewerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
