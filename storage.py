"""Persistent JSON storage with rolling backups, corruption recovery,
append-only completion/focus history archive, and Windows autostart helpers.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from paths import DATA_DIR, IS_FROZEN, RESOURCE_DIR

APP_DIR = RESOURCE_DIR
TASKS_FILE = DATA_DIR / "tasks.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
HISTORY_FILE = DATA_DIR / "history.json"
BACKUPS_DIR = DATA_DIR / "backups"
REPORTS_DIR = DATA_DIR / "reports"

AUTOSTART_REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_VALUE_NAME = "MiyakoTaskPet"

CATEGORIES = ["Работа", "Личное", "Творчество", "Срочно"]
PRIORITIES = ["high", "medium", "low"]
PRIORITY_LABELS = {"high": "Выс.", "medium": "Сред.", "low": "Низк."}

_BACKUP_FILES = ("tasks.json", "settings.json", "reminders.json", "history.json")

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
    "last_summary_notified_month": "",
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
    completed_at: str | None = None,
) -> dict[str, Any]:
    if priority not in PRIORITIES:
        priority = "medium"
    if category not in CATEGORIES:
        category = "Работа"
    now_iso = datetime.now().isoformat(timespec="seconds")
    comp_ts = completed_at if completed_at is not None else (now_iso if done else None)
    return {
        "id": uuid.uuid4().hex[:10],
        "title": title.strip(),
        "priority": priority,
        "category": category,
        "note": note.strip(),
        "done": bool(done),
        "created_at": now_iso,
        "completed_at": comp_ts,
    }


def _starter_tasks() -> list[dict[str, Any]]:
    return [
        make_task("Погладить Мияко на экране 🐾", priority="low", category="Личное", note="кликни на кошку"),
        make_task("Настроить прозрачность и размер виджета", priority="medium", category="Творчество", note="кнопка ⚙"),
        make_task("Добавить свои задачи на сегодня", priority="high", category="Работа", note="Enter"),
    ]


def _write_task_backups(target: Path) -> None:
    if not target.exists():
        return
    try:
        raw_text = target.read_text(encoding="utf-8")
        parsed = json.loads(raw_text)
        if not isinstance(parsed, list):
            return
    except (OSError, json.JSONDecodeError):
        return

    backups_dir = target.parent / "backups"
    try:
        backups_dir.mkdir(parents=True, exist_ok=True)
        bak_path = backups_dir / "tasks.bak.json"
        _atomic_write_json(bak_path, parsed)
        today_str = datetime.now().strftime("%Y-%m-%d")
        daily_path = backups_dir / f"tasks_{today_str}.json"
        _atomic_write_json(daily_path, parsed)

        daily_snaps = sorted(
            p for p in backups_dir.glob("tasks_*.json")
            if p.is_file() and p.name != "tasks.bak.json"
        )
        while len(daily_snaps) > 30:
            old = daily_snaps.pop(0)
            try:
                old.unlink(missing_ok=True)
            except OSError:
                pass
    except OSError:
        pass


def _try_recover_tasks(target: Path) -> list[dict[str, Any]] | None:
    backups_dir = target.parent / "backups"
    if not backups_dir.exists():
        return None
    candidates: list[Path] = []
    bak_latest = backups_dir / "tasks.bak.json"
    if bak_latest.exists():
        candidates.append(bak_latest)
    daily_snaps = sorted(
        (p for p in backups_dir.glob("tasks_*.json") if p.is_file() and p.name != "tasks.bak.json"),
        reverse=True,
    )
    candidates.extend(daily_snaps)
    for cand in candidates:
        try:
            raw = json.loads(cand.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                return raw
        except (OSError, json.JSONDecodeError):
            continue
    return None


def load_tasks(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or TASKS_FILE
    if not target.exists():
        recovered = _try_recover_tasks(target)
        if recovered is not None:
            _atomic_write_json(target, recovered)
            return recovered
        tasks = _starter_tasks()
        save_tasks(tasks, target)
        return tasks

    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return raw
    except (OSError, json.JSONDecodeError):
        pass

    # Save a copy of the corrupted file before attempting recovery
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    corrupt_copy = target.parent / f"tasks.corrupt.{ts}.json"
    try:
        shutil.copy2(target, corrupt_copy)
    except OSError:
        pass

    recovered = _try_recover_tasks(target)
    if recovered is not None:
        _atomic_write_json(target, recovered)
        return recovered
    return []


def save_tasks(tasks: list[dict[str, Any]], path: Path | None = None) -> None:
    target = path or TASKS_FILE
    _write_task_backups(target)
    _atomic_write_json(target, tasks)


def backup_user_data(reason: str = "pre_update", data_dir: Path | None = None) -> Path:
    """Create a timestamped snapshot of user JSON files under backups/<reason>_<ts>/."""
    base = Path(data_dir) if data_dir is not None else DATA_DIR
    backups_root = base / "backups"
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    snap_dir = backups_root / f"{reason}_{ts}"
    if snap_dir.exists():
        snap_dir = backups_root / f"{reason}_{ts}_{uuid.uuid4().hex[:4]}"
    snap_dir.mkdir(parents=True, exist_ok=True)
    for fname in _BACKUP_FILES:
        src = base / fname
        if src.exists():
            try:
                shutil.copy2(src, snap_dir / fname)
            except OSError:
                pass

    matching = sorted(
        (p for p in backups_root.glob(f"{reason}_*") if p.is_dir()),
        key=lambda p: p.name,
    )
    while len(matching) > 10:
        old_dir = matching.pop(0)
        try:
            shutil.rmtree(old_dir, ignore_errors=True)
        except OSError:
            pass
    return snap_dir


def _empty_history() -> dict[str, Any]:
    return {"completed_tasks": [], "focus_sessions": []}


def load_history(path: Path | None = None) -> dict[str, Any]:
    target = path or HISTORY_FILE
    if not target.exists():
        return _empty_history()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            comp = raw.get("completed_tasks")
            foc = raw.get("focus_sessions")
            return {
                "completed_tasks": list(comp) if isinstance(comp, list) else [],
                "focus_sessions": list(foc) if isinstance(foc, list) else [],
            }
    except (OSError, json.JSONDecodeError):
        pass
    return _empty_history()


def save_history(history: dict[str, Any], path: Path | None = None) -> None:
    _atomic_write_json(path or HISTORY_FILE, history)


def _history_entry_from_task(task: dict[str, Any]) -> dict[str, Any]:
    now_iso = datetime.now().isoformat(timespec="seconds")
    comp_at = task.get("completed_at") or task.get("created_at") or now_iso
    return {
        "id": str(task.get("id") or uuid.uuid4().hex[:10]),
        "title": str(task.get("title") or "").strip(),
        "priority": str(task.get("priority") or "medium"),
        "category": str(task.get("category") or "Работа"),
        "created_at": str(task.get("created_at") or comp_at),
        "completed_at": str(comp_at),
    }


def record_task_completion(task: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    hist = load_history(path)
    entry = _history_entry_from_task(task)
    tid = entry["id"]
    comp_list: list[dict[str, Any]] = hist["completed_tasks"]
    for i, existing in enumerate(comp_list):
        if str(existing.get("id") or "") == tid:
            comp_list[i] = entry
            break
    else:
        comp_list.append(entry)
    save_history(hist, path)
    return hist


def remove_task_completion(task_id: str, path: Path | None = None) -> dict[str, Any]:
    hist = load_history(path)
    tid = str(task_id)
    new_list = [e for e in hist["completed_tasks"] if str(e.get("id") or "") != tid]
    if len(new_list) != len(hist["completed_tasks"]):
        hist["completed_tasks"] = new_list
        save_history(hist, path)
    return hist


def record_focus_session(
    minutes: int,
    path: Path | None = None,
    completed_at: str | None = None,
) -> dict[str, Any]:
    hist = load_history(path)
    hist["focus_sessions"].append({
        "minutes": max(1, int(minutes)),
        "completed_at": completed_at or datetime.now().isoformat(timespec="seconds"),
    })
    save_history(hist, path)
    return hist


def sync_history_from_tasks(tasks: list[dict[str, Any]], path: Path | None = None) -> dict[str, Any]:
    hist = load_history(path)
    known_ids = {str(e.get("id") or "") for e in hist["completed_tasks"]}
    changed = False
    for task in tasks:
        if task.get("done"):
            tid = str(task.get("id") or "")
            if tid and tid not in known_ids:
                hist["completed_tasks"].append(_history_entry_from_task(task))
                known_ids.add(tid)
                changed = True
    if changed:
        save_history(hist, path)
    return hist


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
