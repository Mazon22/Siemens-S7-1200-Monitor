"""
Brakirator - Siemens S7-1200 monitor.

The app reads a contiguous area of a DB via S7 communication and shows the
values on a chart. For S7-1200 the practical stack is:
PROFINET interface -> ISO-on-TCP (RFC 1006) -> S7 communication.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tkinter as tk
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from struct import unpack_from
from tkinter import messagebox, ttk


RUNTIME_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", RUNTIME_DIR))
CONFIG_FILE = RUNTIME_DIR / "plc_config.json"
ICON_FILE = RESOURCE_DIR / "brakirator.ico"
REPORTS_DIR = RUNTIME_DIR / "pdf_reports"


if os.name == "nt" and hasattr(os, "add_dll_directory"):
    os.add_dll_directory(str(RESOURCE_DIR))
    os.environ["PATH"] = f"{RESOURCE_DIR}{os.pathsep}{os.environ.get('PATH', '')}"

import matplotlib

matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
import snap7
from snap7.client import Client


SIEMENS_TEAL = "#009999"
SIEMENS_DARK_TEAL = "#007a7a"
SIEMENS_GRAY = "#787878"
SIEMENS_LIGHT_GRAY = "#e8e8e8"
SIEMENS_BG = "#f5f5f5"
SIEMENS_WHITE = "#ffffff"
STATUS_GREEN = "#00a651"
STATUS_RED = "#c00000"
STATUS_ORANGE = "#ff6600"

DEFAULT_CONFIG = {
    "ip_address": "192.168.1.10",
    "rack": 0,
    "slot": 1,
    "tcp_port": 102,
    "param_db": 1,
    "param_count": 50,
}

PROTOCOL_SUMMARY = (
    "SIMATIC S7-1200 uses S7 communication over ISO-on-TCP (RFC 1006) "
    "through the integrated PROFINET interface."
)


def clamp(value: int, minimum: int, maximum: int) -> int:
    return max(minimum, min(maximum, value))


@dataclass
class PLCSettings:
    ip_address: str = DEFAULT_CONFIG["ip_address"]
    rack: int = DEFAULT_CONFIG["rack"]
    slot: int = DEFAULT_CONFIG["slot"]
    tcp_port: int = DEFAULT_CONFIG["tcp_port"]
    param_db: int = DEFAULT_CONFIG["param_db"]
    param_count: int = DEFAULT_CONFIG["param_count"]

    @classmethod
    def load(cls) -> "PLCSettings":
        if not CONFIG_FILE.exists():
            return cls()

        try:
            with CONFIG_FILE.open("r", encoding="utf-8") as file:
                raw = json.load(file)
        except Exception:
            return cls()

        return cls(
            ip_address=str(raw.get("ip_address", DEFAULT_CONFIG["ip_address"])),
            rack=int(raw.get("rack", DEFAULT_CONFIG["rack"])),
            slot=int(raw.get("slot", DEFAULT_CONFIG["slot"])),
            tcp_port=int(raw.get("tcp_port", DEFAULT_CONFIG["tcp_port"])),
            param_db=int(raw.get("param_db", DEFAULT_CONFIG["param_db"])),
            param_count=int(raw.get("param_count", DEFAULT_CONFIG["param_count"])),
        )

    def save(self) -> None:
        payload = {
            "ip_address": self.ip_address,
            "rack": self.rack,
            "slot": self.slot,
            "tcp_port": self.tcp_port,
            "param_db": self.param_db,
            "param_count": self.param_count,
        }
        with CONFIG_FILE.open("w", encoding="utf-8") as file:
            json.dump(payload, file, indent=2, ensure_ascii=False)


class PLCConnection:
    def __init__(self) -> None:
        self.client: Client | None = None
        self.settings = PLCSettings.load()

    @property
    def connected(self) -> bool:
        return self.client is not None and self.client.get_connected()

    def check_port(self) -> bool:
        try:
            with socket.create_connection(
                (self.settings.ip_address, self.settings.tcp_port), timeout=2.5
            ):
                return True
        except OSError:
            return False

    def connect(self) -> tuple[bool, str]:
        self.disconnect()
        try:
            client = snap7.client.Client()
            client.connect(
                self.settings.ip_address,
                self.settings.rack,
                self.settings.slot,
                self.settings.tcp_port,
            )
            self.client = client
            return True, "Подключение установлено"
        except Exception as exc:
            self.client = None
            return False, self._format_connect_error(exc)

    def disconnect(self) -> None:
        if not self.client:
            return
        try:
            self.client.disconnect()
        except Exception:
            pass
        try:
            self.client.destroy()
        except Exception:
            pass
        self.client = None

    def read_db_block(self, db_number: int, size: int) -> tuple[bytes | None, str | None]:
        if not self.connected or not self.client:
            return None, "Нет подключения к ПЛК"

        try:
            data = self.client.db_read(db_number, 0, size)
            return bytes(data), None
        except Exception as exc:
            return None, str(exc)

    @staticmethod
    def _format_connect_error(exc: Exception) -> str:
        message = str(exc)
        hint = (
            "Проверьте IP, Rack/Slot, доступ по TCP 102, "
            "разрешение PUT/GET и Standard access у DB."
        )
        return f"{message}\n\n{hint}"


@dataclass
class DataTag:
    name: str
    db_number: int
    offset: int
    value: float | None = None

    @property
    def size(self) -> int:
        return 4

    def read_from(self, buffer: bytes) -> float | None:
        if len(buffer) < self.offset + self.size:
            return None
        return float(unpack_from(">f", buffer, self.offset)[0])


class PLCMonitorApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Brakirator - Siemens S7-1200 Monitor")
        self.root.geometry("1180x780")
        self.root.configure(bg=SIEMENS_BG)

        self.plc = PLCConnection()
        self.settings = self.plc.settings
        self.tags: list[DataTag] = []
        self._clock_job: str | None = None

        self._setup_styles()
        self._create_header()
        self._create_toolbar()
        self._create_main_area()
        self._create_status_bar()
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        self._rebuild_tags()
        self._update_chart()
        self._schedule_clock()

    def _setup_styles(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background=SIEMENS_BG)
        style.configure("TLabel", background=SIEMENS_BG, foreground="#333333", font=("Segoe UI", 9))
        style.configure("TEntry", padding=4)
        style.configure("TSpinbox", padding=4)

    def _create_header(self) -> None:
        header = tk.Frame(self.root, bg=SIEMENS_TEAL, height=52)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(
            header,
            text="SIEMENS",
            bg=SIEMENS_TEAL,
            fg=SIEMENS_WHITE,
            font=("Segoe UI", 18, "bold"),
        ).pack(side="left", padx=(16, 8), pady=10)

        tk.Label(
            header,
            text="Brakirator | S7-1200 Monitor",
            bg=SIEMENS_TEAL,
            fg=SIEMENS_WHITE,
            font=("Segoe UI", 11),
        ).pack(side="left", padx=6)

    def _create_toolbar(self) -> None:
        toolbar = tk.Frame(self.root, bg=SIEMENS_LIGHT_GRAY, height=62)
        toolbar.pack(fill="x")
        toolbar.pack_propagate(False)

        self.connect_button = tk.Button(
            toolbar,
            text="Подключиться",
            command=self._main_action,
            bg=SIEMENS_TEAL,
            fg=SIEMENS_WHITE,
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            padx=14,
            pady=8,
            activebackground=SIEMENS_DARK_TEAL,
            activeforeground=SIEMENS_WHITE,
            cursor="hand2",
        )
        self.connect_button.pack(side="left", padx=(10, 6), pady=10)

        self.disconnect_button = tk.Button(
            toolbar,
            text="Отключиться",
            command=self._disconnect,
            bg=SIEMENS_GRAY,
            fg=SIEMENS_WHITE,
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            padx=14,
            pady=8,
            state="disabled",
            cursor="hand2",
        )
        self.disconnect_button.pack(side="left", padx=6, pady=10)

        settings_frame = tk.Frame(toolbar, bg=SIEMENS_LIGHT_GRAY)
        settings_frame.pack(side="left", padx=14)

        self.ip_var = tk.StringVar(value=self.settings.ip_address)
        self.rack_var = tk.StringVar(value=str(self.settings.rack))
        self.slot_var = tk.StringVar(value=str(self.settings.slot))
        self.port_var = tk.StringVar(value=str(self.settings.tcp_port))
        self.db_var = tk.StringVar(value=str(self.settings.param_db))
        self.count_var = tk.StringVar(value=str(self.settings.param_count))

        self._add_labeled_entry(settings_frame, "IP", self.ip_var, 14)
        self._add_labeled_entry(settings_frame, "Rack", self.rack_var, 4)
        self._add_labeled_entry(settings_frame, "Slot", self.slot_var, 4)
        self._add_labeled_entry(settings_frame, "Port", self.port_var, 5)
        self._add_labeled_entry(settings_frame, "DB", self.db_var, 5)
        self._add_labeled_entry(settings_frame, "Тегов", self.count_var, 5)

        apply_button = tk.Button(
            toolbar,
            text="Применить",
            command=self._apply_settings,
            bg=STATUS_ORANGE,
            fg=SIEMENS_WHITE,
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            padx=12,
            pady=8,
            cursor="hand2",
        )
        apply_button.pack(side="left", padx=6, pady=10)

        export_button = tk.Button(
            toolbar,
            text="PDF",
            command=self._export_chart_pdf,
            bg=SIEMENS_TEAL,
            fg=SIEMENS_WHITE,
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            padx=12,
            pady=8,
            cursor="hand2",
        )
        export_button.pack(side="left", padx=(10, 4), pady=10)

        open_reports_button = tk.Button(
            toolbar,
            text="Папка PDF",
            command=self._open_reports_folder,
            bg=SIEMENS_GRAY,
            fg=SIEMENS_WHITE,
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            padx=12,
            pady=8,
            cursor="hand2",
        )
        open_reports_button.pack(side="left", padx=4, pady=10)

        status_box = tk.Frame(toolbar, bg=SIEMENS_LIGHT_GRAY)
        status_box.pack(side="right", padx=16)

        self.status_label = tk.Label(
            status_box,
            text="Не подключено",
            bg=SIEMENS_LIGHT_GRAY,
            fg=STATUS_RED,
            font=("Segoe UI", 9, "bold"),
        )
        self.status_label.pack(side="left", padx=(0, 4))

        self.status_indicator = tk.Label(
            status_box,
            text="●",
            bg=SIEMENS_LIGHT_GRAY,
            fg=STATUS_RED,
            font=("Segoe UI", 10),
        )
        self.status_indicator.pack(side="left")

    def _add_labeled_entry(
        self, parent: tk.Widget, label: str, variable: tk.StringVar, width: int
    ) -> None:
        frame = tk.Frame(parent, bg=SIEMENS_LIGHT_GRAY)
        frame.pack(side="left", padx=4)
        tk.Label(
            frame,
            text=label,
            bg=SIEMENS_LIGHT_GRAY,
            fg="#333333",
            font=("Segoe UI", 8),
        ).pack(anchor="w")
        ttk.Entry(frame, textvariable=variable, width=width).pack()

    def _create_main_area(self) -> None:
        main = tk.Frame(self.root, bg=SIEMENS_BG)
        main.pack(fill="both", expand=True, padx=10, pady=10)

        chart_frame = tk.LabelFrame(
            main,
            text="График параметров",
            bg=SIEMENS_WHITE,
            fg=SIEMENS_TEAL,
            font=("Segoe UI", 9, "bold"),
        )
        chart_frame.pack(fill="both", expand=True, pady=(0, 10))

        self.figure = Figure(figsize=(10, 5), facecolor=SIEMENS_WHITE)
        self.ax = self.figure.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.figure, master=chart_frame)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=5, pady=5)

        log_frame = tk.LabelFrame(
            main,
            text="Журнал событий",
            bg=SIEMENS_WHITE,
            fg=SIEMENS_TEAL,
            font=("Segoe UI", 9, "bold"),
        )
        log_frame.pack(fill="x")

        self.log_text = tk.Text(
            log_frame,
            height=7,
            bg=SIEMENS_WHITE,
            fg="#333333",
            font=("Consolas", 9),
            relief="flat",
            borderwidth=1,
            state="disabled",
        )
        self.log_text.pack(side="left", fill="both", expand=True, padx=5, pady=5)

        scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        scrollbar.pack(side="right", fill="y", pady=5)
        self.log_text.configure(yscrollcommand=scrollbar.set)

    def _create_status_bar(self) -> None:
        status = tk.Frame(self.root, bg=SIEMENS_TEAL, height=28)
        status.pack(fill="x", side="bottom")
        status.pack_propagate(False)

        self.info_label = tk.Label(
            status,
            text=self._build_info_text(),
            bg=SIEMENS_TEAL,
            fg=SIEMENS_WHITE,
            font=("Segoe UI", 8),
            anchor="w",
        )
        self.info_label.pack(side="left", padx=10)

        self.time_label = tk.Label(
            status,
            text=datetime.now().strftime("%H:%M:%S"),
            bg=SIEMENS_TEAL,
            fg=SIEMENS_WHITE,
            font=("Segoe UI", 8),
        )
        self.time_label.pack(side="right", padx=10)

    def _schedule_clock(self) -> None:
        self.time_label.config(text=datetime.now().strftime("%H:%M:%S"))
        self._clock_job = self.root.after(1000, self._schedule_clock)

    def _build_info_text(self) -> str:
        return (
            f"Протокол: S7 Communication | Транспорт: ISO-on-TCP | "
            f"Интерфейс: PROFINET | Port: {self.settings.tcp_port} | "
            f"DB{self.settings.param_db} | Real | {self.settings.param_count} тегов"
        )

    def _apply_settings(self) -> None:
        try:
            self.settings.ip_address = self.ip_var.get().strip() or DEFAULT_CONFIG["ip_address"]
            self.settings.rack = clamp(int(self.rack_var.get()), 0, 7)
            self.settings.slot = clamp(int(self.slot_var.get()), 0, 31)
            self.settings.tcp_port = clamp(int(self.port_var.get()), 1, 65535)
            self.settings.param_db = clamp(int(self.db_var.get()), 1, 65535)
            self.settings.param_count = clamp(int(self.count_var.get()), 1, 500)
            self.settings.save()
        except ValueError:
            messagebox.showwarning("Некорректный ввод", "Проверьте числовые поля.")
            return

        self._rebuild_tags()
        self.info_label.config(text=self._build_info_text())
        self._update_chart()
        self._log("Настройки применены")

    def _rebuild_tags(self) -> None:
        self.tags = [
            DataTag(
                name=f"Parameter_{index:03d}",
                db_number=self.settings.param_db,
                offset=index * 4,
            )
            for index in range(self.settings.param_count)
        ]

    def _main_action(self) -> None:
        self._apply_settings()

        if self.plc.connected:
            self._refresh_values()
            return

        self._log(f"Проверка доступа к {self.settings.ip_address}:{self.settings.tcp_port}")
        if not self.plc.check_port():
            self._log("TCP-порт недоступен")
            messagebox.showwarning(
                "Нет связи",
                "Порт недоступен. Проверьте IP, кабель, firewall и доступ PUT/GET.",
            )
            return

        ok, message = self.plc.connect()
        if not ok:
            self.status_label.config(text="Ошибка", fg=STATUS_RED)
            self.status_indicator.config(fg=STATUS_RED)
            self._log(message)
            messagebox.showerror("Ошибка подключения", message)
            return

        self.status_label.config(text="Подключено", fg=STATUS_GREEN)
        self.status_indicator.config(fg=STATUS_GREEN)
        self.connect_button.config(text="Обновить", bg=STATUS_ORANGE)
        self.disconnect_button.config(state="normal", bg=SIEMENS_TEAL)
        self._log(f"Подключено к {self.settings.ip_address}")
        self._refresh_values()

    def _refresh_values(self) -> None:
        payload_size = self.settings.param_count * 4
        data, error = self.plc.read_db_block(self.settings.param_db, payload_size)

        if error or data is None:
            self._log(f"Ошибка чтения DB{self.settings.param_db}: {error}")
            for tag in self.tags:
                tag.value = None
        else:
            for tag in self.tags:
                tag.value = tag.read_from(data)
            self._log(
                f"Прочитан DB{self.settings.param_db}: {self.settings.param_count} значений"
            )

        self._update_chart()

    def _disconnect(self) -> None:
        self.plc.disconnect()
        self.status_label.config(text="Не подключено", fg=STATUS_RED)
        self.status_indicator.config(fg=STATUS_RED)
        self.connect_button.config(text="Подключиться", bg=SIEMENS_TEAL)
        self.disconnect_button.config(state="disabled", bg=SIEMENS_GRAY)
        for tag in self.tags:
            tag.value = None
        self._update_chart()
        self._log("Соединение закрыто")

    def _export_chart_pdf(self) -> None:
        try:
            REPORTS_DIR.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            file_path = REPORTS_DIR / f"chart_{timestamp}.pdf"
            self.figure.savefig(file_path, format="pdf", bbox_inches="tight")
            self._log(f"PDF сохранен: {file_path.name}")
            messagebox.showinfo("PDF сохранен", f"Файл создан:\n{file_path}")
        except Exception as exc:
            messagebox.showerror("Ошибка экспорта", str(exc))

    def _open_reports_folder(self) -> None:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(REPORTS_DIR))
        except AttributeError:
            subprocess.run(["explorer", str(REPORTS_DIR)], check=False)
        except Exception as exc:
            messagebox.showerror("Ошибка", str(exc))

    def _update_chart(self) -> None:
        self.ax.clear()
        self.ax.set_facecolor(SIEMENS_WHITE)

        if not self.tags:
            self.canvas.draw()
            return

        values = [tag.value if tag.value is not None else 0.0 for tag in self.tags]
        labels = [str(index + 1) for index in range(len(self.tags))]
        x_positions = list(range(len(values)))
        value_count = len(values)

        if value_count <= 12:
            marker_size = 7
            line_width = 2.8
            x_font_size = 12
            y_font_size = 11
            note_font_size = 10
            label_step = 1
            annotate_step = 1
        elif value_count <= 30:
            marker_size = 6
            line_width = 2.4
            x_font_size = 10
            y_font_size = 10
            note_font_size = 8
            label_step = 1
            annotate_step = 1
        elif value_count <= 60:
            marker_size = 5
            line_width = 2.1
            x_font_size = 8
            y_font_size = 9
            note_font_size = 7
            label_step = 1
            annotate_step = 1
        elif value_count <= 100:
            marker_size = 4
            line_width = 1.8
            x_font_size = 7
            y_font_size = 8
            note_font_size = 6
            label_step = 2
            annotate_step = 2
        else:
            marker_size = 3
            line_width = 1.6
            x_font_size = 6
            y_font_size = 8
            note_font_size = 5
            label_step = max(2, value_count // 50)
            annotate_step = max(3, value_count // 30)

        visible_labels = [
            label if index % label_step == 0 else ""
            for index, label in enumerate(labels)
        ]

        self.ax.plot(
            x_positions,
            values,
            color=SIEMENS_TEAL,
            linewidth=line_width,
            marker="o",
            markersize=marker_size,
            markerfacecolor=STATUS_ORANGE,
            markeredgecolor=SIEMENS_WHITE,
            markeredgewidth=1.0,
        )
        self.ax.fill_between(x_positions, values, color=SIEMENS_TEAL, alpha=0.18)
        self.ax.set_ylabel("Расстояние (миллиметры)", fontsize=y_font_size)
        self.ax.set_xticks(x_positions)
        self.ax.set_xticklabels(visible_labels, rotation=90, fontsize=x_font_size)
        self.ax.grid(True, alpha=0.2, linestyle="--", color="#cccccc")

        minimum = min(values)
        maximum = max(values)
        if minimum == maximum:
            padding = 1.0 if minimum == 0 else abs(minimum) * 0.1
            minimum -= padding
            maximum += padding
        self.ax.set_ylim(minimum, maximum)

        if value_count <= 160:
            for index, value in enumerate(values):
                if index % annotate_step != 0:
                    continue
                self.ax.annotate(
                    f"{value:.2f}",
                    xy=(index, value),
                    xytext=(0, 5),
                    textcoords="offset points",
                    ha="center",
                    fontsize=note_font_size,
                    rotation=45,
                    color="#666666",
                )

        self.figure.tight_layout()
        self.canvas.draw()

    def _log(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.config(state="normal")
        self.log_text.insert("end", f"[{timestamp}] {message}\n")
        lines = int(self.log_text.index("end-1c").split(".")[0])
        if lines > 400:
            self.log_text.delete("1.0", "50.0")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def on_close(self) -> None:
        if self._clock_job is not None:
            try:
                self.root.after_cancel(self._clock_job)
            except Exception:
                pass
        self.plc.disconnect()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    if ICON_FILE.exists():
        try:
            root.iconbitmap(str(ICON_FILE))
        except Exception:
            pass

    app = PLCMonitorApp(root)
    app._log(PROTOCOL_SUMMARY)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
