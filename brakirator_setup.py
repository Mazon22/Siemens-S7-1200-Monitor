"""
Custom installer for Brakirator.

This installer does not depend on Inno Setup on the target machine.
It bundles the application files and copies them to a user-selected path.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


APP_NAME = "Brakirator"
REPORTS_DIR_NAME = "pdf_reports"
INSTALL_FILES = [
    "Brakirator.exe",
    "snap7.dll",
    "plc_config.json",
    "brakirator.ico",
    "README.md",
]


def resource_dir() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def default_install_dir() -> Path:
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        return Path(local_appdata) / "Programs" / APP_NAME
    return Path.home() / APP_NAME


def normalize_install_dir(path: Path) -> Path:
    cleaned = Path(path)
    if cleaned.name.casefold() == APP_NAME.casefold():
        return cleaned
    return cleaned / APP_NAME


def create_shortcut(shortcut_path: Path, target_path: Path, icon_path: Path) -> None:
    shortcut_path.parent.mkdir(parents=True, exist_ok=True)
    powershell = (
        "$WshShell = New-Object -ComObject WScript.Shell; "
        f"$Shortcut = $WshShell.CreateShortcut('{shortcut_path}'); "
        f"$Shortcut.TargetPath = '{target_path}'; "
        f"$Shortcut.WorkingDirectory = '{target_path.parent}'; "
        f"$Shortcut.IconLocation = '{icon_path},0'; "
        "$Shortcut.Save()"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", powershell],
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def remove_shortcut(shortcut_path: Path) -> None:
    if shortcut_path.exists():
        shortcut_path.unlink()


def find_existing_installations() -> list[Path]:
    candidates = [
        default_install_dir(),
        Path(os.environ.get("ProgramFiles", "")) / APP_NAME,
        Path(os.environ.get("ProgramFiles(x86)", "")) / APP_NAME,
    ]
    found: list[Path] = []
    for candidate in candidates:
        if not str(candidate):
            continue
        exe_path = candidate / "Brakirator.exe"
        if exe_path.exists() and candidate not in found:
            found.append(candidate)
    return found


def install_app(destination: Path, create_desktop_shortcut: bool) -> list[Path]:
    src_dir = resource_dir()
    destination = normalize_install_dir(destination)
    destination.mkdir(parents=True, exist_ok=True)

    copied_files: list[Path] = []
    for filename in INSTALL_FILES:
        source = src_dir / filename
        target = destination / filename
        if not source.exists():
            raise FileNotFoundError(f"Не найден файл: {source}")
        shutil.copy2(source, target)
        copied_files.append(target)

    reports_dir = destination / REPORTS_DIR_NAME
    reports_dir.mkdir(parents=True, exist_ok=True)

    if create_desktop_shortcut:
        desktop = Path.home() / "Desktop"
        create_shortcut(
            desktop / f"{APP_NAME}.lnk",
            destination / "Brakirator.exe",
            destination / "brakirator.ico",
        )

    return copied_files


def uninstall_app(destination: Path) -> None:
    destination = normalize_install_dir(destination)
    if not destination.exists():
        raise FileNotFoundError(f"Папка установки не найдена: {destination}")

    for filename in INSTALL_FILES:
        file_path = destination / filename
        if file_path.exists():
            file_path.unlink()

    reports_dir = destination / REPORTS_DIR_NAME
    if reports_dir.exists():
        shutil.rmtree(reports_dir, ignore_errors=True)

    remove_shortcut(Path.home() / "Desktop" / f"{APP_NAME}.lnk")

    try:
        destination.rmdir()
    except OSError:
        pass


class InstallerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(f"{APP_NAME} Setup")
        self.root.geometry("680x390")
        self.root.resizable(False, False)

        existing_installations = find_existing_installations()
        initial_path = existing_installations[0] if existing_installations else default_install_dir()
        self.path_var = tk.StringVar(value=str(initial_path))
        self.desktop_shortcut_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(value="Готов к установке.")
        self.detected_install_var = tk.StringVar()

        self._build_ui()
        self.path_var.trace_add("write", self._refresh_installation_state)
        self._refresh_installation_state()

    def _build_ui(self) -> None:
        container = ttk.Frame(self.root, padding=18)
        container.pack(fill="both", expand=True)

        ttk.Label(
            container,
            text="Установка Brakirator",
            font=("Segoe UI", 15, "bold"),
        ).pack(anchor="w", pady=(0, 10))

        ttk.Label(
            container,
            text=(
                "Установщик скопирует программу в указанную папку. "
                "Inno Setup на другом компьютере не требуется."
            ),
            wraplength=560,
        ).pack(anchor="w", pady=(0, 14))

        ttk.Label(container, text="Папка установки:").pack(anchor="w")

        path_row = ttk.Frame(container)
        path_row.pack(fill="x", pady=(6, 12))

        ttk.Entry(path_row, textvariable=self.path_var).pack(side="left", fill="x", expand=True)
        ttk.Button(path_row, text="Обзор...", command=self._choose_folder).pack(side="left", padx=(8, 0))

        ttk.Label(
            container,
            textvariable=self.detected_install_var,
            foreground="#444444",
            wraplength=620,
        ).pack(anchor="w", pady=(0, 12))

        ttk.Checkbutton(
            container,
            text="Создать ярлык на рабочем столе",
            variable=self.desktop_shortcut_var,
        ).pack(anchor="w", pady=(0, 16))

        ttk.Label(
            container,
            text="Будут установлены: Brakirator.exe, snap7.dll, plc_config.json, README.md, brakirator.ico",
            wraplength=560,
        ).pack(anchor="w", pady=(0, 18))

        button_row = ttk.Frame(container)
        button_row.pack(fill="x", side="bottom")

        ttk.Label(button_row, textvariable=self.status_var).pack(side="left")
        ttk.Button(button_row, text="Удалить программу", command=self._uninstall).pack(side="right", padx=(8, 0))
        ttk.Button(button_row, text="Установить", command=self._install).pack(side="right")

    def _refresh_installation_state(self, *_args: object) -> None:
        raw_path = self.path_var.get().strip()
        if not raw_path:
            self.detected_install_var.set("Путь установки не указан.")
            return

        target = normalize_install_dir(Path(raw_path))
        exe_path = target / "Brakirator.exe"
        if exe_path.exists():
            self.detected_install_var.set(f"Найдена установленная программа: {target}")
        else:
            self.detected_install_var.set(f"Будет использована папка установки: {target}")

    def _choose_folder(self) -> None:
        selected = filedialog.askdirectory(
            title="Выберите папку установки",
            initialdir=self.path_var.get(),
            mustexist=False,
        )
        if selected:
            self.path_var.set(str(normalize_install_dir(Path(selected))))

    def _install(self) -> None:
        raw_path = self.path_var.get().strip()
        target = normalize_install_dir(Path(raw_path)) if raw_path else Path()
        if not str(target):
            messagebox.showwarning("Путь не указан", "Укажите папку установки.")
            return
        self.path_var.set(str(target))

        try:
            self.status_var.set("Идет установка...")
            self.root.update_idletasks()
            install_app(target, self.desktop_shortcut_var.get())
        except Exception as exc:
            self.status_var.set("Ошибка установки.")
            messagebox.showerror("Ошибка", str(exc))
            return

        self.status_var.set("Установка завершена.")
        if messagebox.askyesno("Готово", "Установка завершена. Запустить программу?"):
            subprocess.Popen([str(target / "Brakirator.exe")], cwd=str(target))
        self.root.destroy()

    def _uninstall(self) -> None:
        raw_path = self.path_var.get().strip()
        target = normalize_install_dir(Path(raw_path)) if raw_path else Path()
        if not raw_path or not (target / "Brakirator.exe").exists():
            messagebox.showwarning("Не найдено", "По указанному пути установка не найдена.")
            return

        if not messagebox.askyesno("Удаление", f"Удалить программу по пути:\n{target}"):
            return

        try:
            uninstall_app(target)
        except Exception as exc:
            self.status_var.set("Ошибка удаления.")
            messagebox.showerror("Ошибка", str(exc))
            return

        self.status_var.set("Программа удалена.")
        self.detected_install_var.set(f"Удалено: {target}")
        messagebox.showinfo("Удаление", "Программа удалена.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--silent", action="store_true", help="Install without GUI.")
    parser.add_argument("--dir", type=Path, help="Installation directory for silent mode.")
    parser.add_argument(
        "--no-desktop-shortcut",
        action="store_true",
        help="Do not create a desktop shortcut.",
    )
    parser.add_argument("--uninstall", action="store_true", help="Remove installed application.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.silent:
        target = normalize_install_dir(args.dir or default_install_dir())
        if args.uninstall:
            uninstall_app(target)
            return
        install_app(target, create_desktop_shortcut=not args.no_desktop_shortcut)
        return

    root = tk.Tk()
    try:
        icon_path = resource_dir() / "brakirator.ico"
        if icon_path.exists():
            root.iconbitmap(str(icon_path))
    except Exception:
        pass

    app = InstallerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
