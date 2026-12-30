"""Persistent JSON storage, starter data, and Windows autostart helpers."""

from __future__ import annotations

import json
import os
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from paths import DATA_DIR, IS_FROZEN, RESOURCE_DIR

APP_DIR = RESOURCE_DIR
TASKS_FILE = DATA_DIR / "tasks.json"
SETTINGS_FILE = DATA_DIR / "settings.json"

AUTOSTART_REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_VALUE_NAME = "MiyakoTaskPet"

CATEGORIES = ["Работа", "Личное", "Творчество", "Срочно"]
PRIORITIES = ["high", "medium", "low"]
PRIORITY_LABELS = {"high": "Выс.", "medium": "Сред.", "low": "Низк."}

DEFAULT_SETTINGS: dict[str, Any] = {
    "theme": "cozy_dark",
    "always_on_top": True,
    "overall_opacity": 0.96,
    "glass_opacity": 0.84,
    "widget_width": 392,
    "widget_height": 580,
    "widget_x": None,
    "widget_y": None,
    "collapsed": False,
    "show_settings_drawer": False,
    "pet_visible": True,
    "pet_scale": 1.0,
    "pet_chase_cursor": False,
    "pet_speech_bubbles": True,
    "tray_reminders": True,
    "pet_roam_mode": "all",  # "primary" | "all"
    "pet_sprite_mode": "video",  # "video" | "sheet"
    "pet_character": "miyako",
    "auto_check_updates": True,
    "autostart": False,
    "focus_minutes": 25,
    "active_filter": "all",
}


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_path, path)


def make_task(
    title: str,
    priority: str = "medium",
    category: str = "Работа",
    note: str = "",
    done: bool = False,
) -> dict[str, Any]:
    if priority not in PRIORITIES:
        priority = "medium"
    if category not in CATEGORIES:
        category = "Работа"
    return {
        "id": uuid.uuid4().hex[:10],
        "title": title.strip(),
        "priority": priority,
        "category": category,
        "note": note.strip(),
        "done": bool(done),
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }


def _starter_tasks() -> list[dict[str, Any]]:
    return [
        make_task("Погладить Мияко на экране 🐾", priority="low", category="Личное", note="кликни на кошку"),
        make_task("Настроить прозрачность и размер виджета", priority="medium", category="Творчество", note="кнопка ⚙"),
        make_task("Добавить свои задачи на сегодня", priority="high", category="Работа", note="Enter"),
    ]


def load_tasks(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or TASKS_FILE
    if not target.exists():
        tasks = _starter_tasks()
        save_tasks(tasks, target)
        return tasks
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return raw
    except (OSError, json.JSONDecodeError):
        pass
    return []


def save_tasks(tasks: list[dict[str, Any]], path: Path | None = None) -> None:
    _atomic_write_json(path or TASKS_FILE, tasks)


def load_settings(path: Path | None = None) -> dict[str, Any]:
    target = path or SETTINGS_FILE
    merged = dict(DEFAULT_SETTINGS)
    if target.exists():
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                merged.update(raw)
        except (OSError, json.JSONDecodeError):
            pass
    else:
        save_settings(merged, target)
    # Clamp numeric safety bounds
    merged["overall_opacity"] = max(0.25, min(1.0, float(merged["overall_opacity"])))
    merged["glass_opacity"] = max(0.15, min(0.98, float(merged["glass_opacity"])))
    merged["pet_scale"] = max(0.6, min(1.8, float(merged["pet_scale"])))
    merged["widget_width"] = max(280, min(900, int(merged["widget_width"])))
    merged["widget_height"] = max(260, min(1000, int(merged["widget_height"])))
    return merged


def save_settings(settings: dict[str, Any], path: Path | None = None) -> None:
    _atomic_write_json(path or SETTINGS_FILE, settings)


def get_autostart_enabled() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, AUTOSTART_VALUE_NAME)
            return True
    except OSError:
        return False


def set_autostart_enabled(enabled: bool) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                if IS_FROZEN:
                    cmd = f'"{Path(sys.executable).resolve()}"'
                else:
                    vbs = APP_DIR / "launch_miyako.vbs"
                    if vbs.exists():
                        cmd = f'wscript.exe "{vbs}"'
                    else:
                        pyw = Path(sys.executable).with_name("pythonw.exe")
                        exe = pyw if pyw.exists() else Path(sys.executable)
                        cmd = f'"{exe}" "{APP_DIR / "main.py"}"'
                winreg.SetValueEx(key, AUTOSTART_VALUE_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, AUTOSTART_VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
