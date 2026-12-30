#!/usr/bin/env python3
"""Automated verification suite for Miyako Task Manager Widget & Desktop Pet."""

from __future__ import annotations

import json
import math
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import characters
import paths
import reminders as rem_mod
import stats
import storage
import theme
import updater
import version
from pet_engine import ANIM_DEFS, MiyakoPetWindow

EXPECTED_CANVAS = (320, 320)


def _check_pack(base: Path, label: str, min_frames: int, exact_frames: int | None = None) -> tuple[dict[str, dict], list[str]]:
    errors = []
    stats: dict[str, dict] = {}
    for anim in ANIM_DEFS:
        folder = base / anim
        if not folder.exists():
            errors.append(f"Missing {label} folder: {folder}")
            continue
        if label == "video":
            meta_p = folder / "meta.json"
            if not meta_p.exists():
                errors.append(f"video/{anim}: missing meta.json")
            else:
                try:
                    meta = json.loads(meta_p.read_text(encoding="utf-8"))
                    if not meta.get("fps") or not meta.get("frame_count") or meta.get("head_top_ratio") is None:
                        errors.append(f"video/{anim}: invalid meta.json")
                except Exception as exc:
                    errors.append(f"video/{anim}: unreadable meta.json ({exc})")
        frames = sorted(folder.glob("frame_*.png"))
        if exact_frames is not None and len(frames) != exact_frames:
            errors.append(f"{label}/{anim}: expected {exact_frames} frames, found {len(frames)}")
            continue
        if len(frames) < min_frames:
            errors.append(f"{label}/{anim}: expected >={min_frames} frames, found {len(frames)}")
            continue
        areas = []
        for fp in frames:
            with Image.open(fp) as im:
                if im.mode != "RGBA" or im.size != EXPECTED_CANVAS:
                    errors.append(f"{label}/{anim}/{fp.name}: bad mode/size {im.mode} {im.size}, expected {EXPECTED_CANVAS}")
                    continue
                arr = np.array(im)
                alpha = arr[:, :, 3]
                opaque = int((alpha > 20).sum())
                areas.append(opaque)
                if opaque < 1000:
                    errors.append(f"{label}/{anim}/{fp.name}: nearly empty ({opaque} px)")
                r = arr[:, :, 0].astype(np.int16)
                g = arr[:, :, 1].astype(np.int16)
                b = arr[:, :, 2].astype(np.int16)
                blue_left = int(((alpha > 120) & (b - np.maximum(r, g) > 70)).sum())
                if blue_left > 250:
                    errors.append(f"{label}/{anim}/{fp.name}: high blue spill ({blue_left} px)")
        if areas:
            stats[anim] = {"frames": len(frames), "med_sqrtA": round(math.sqrt(float(np.median(areas))), 1)}

    if len(stats) == len(ANIM_DEFS):
        sq_vals = [v["med_sqrtA"] for v in stats.values()]
        ratio = max(sq_vals) / max(1.0, min(sq_vals))
        if ratio > 1.20:
            errors.append(f"{label}: size inconsistency ratio {ratio:.3f} > 1.20 ({min(sq_vals)}..{max(sq_vals)})")
    return stats, errors


def check_reminders() -> list[str]:
    errors = []
    with tempfile.TemporaryDirectory() as td:
        r_path = Path(td) / "reminders.json"
        rems = rem_mod.load_reminders(r_path)
        if len(rems) != 10:
            errors.append(f"Expected 10 default reminders, got {len(rems)}")
        custom = rem_mod.make_custom_reminder("Размять шею", "35м")
        if not custom or custom["kind"] != "interval" or custom["interval_min"] != 35:
            errors.append("Custom interval reminder parse failed")
        custom_d = rem_mod.make_custom_reminder("Позвонить домой", "16:30")
        if not custom_d or custom_d["kind"] != "daily" or custom_d["time"] != "16:30":
            errors.append("Custom daily reminder parse failed")
        rems.append(custom)
        rem_mod.save_reminders(rems, r_path)
        if len(rem_mod.load_reminders(r_path)) != 11:
            errors.append("Reminders save/load round-trip failed")

    # Deterministic scheduler tests (Monday 2026-12-28 07:49)
    clock = [datetime(2026, 12, 28, 7, 49, 0)]
    test_rems = [
        {"id": "d_wd", "kind": "daily", "title": "School", "enabled": True, "time": "07:50", "weekdays_only": True, "important": True, "anim": "sit_look", "emote": "clock", "messages": ["School!"]},
        {"id": "i1", "kind": "interval", "title": "Water", "enabled": True, "interval_min": 45, "active_start": "08:00", "active_end": "23:00", "anim": "sit_look", "emote": "water", "messages": ["Water!"]},
        {"id": "i2", "kind": "interval", "title": "Eyes", "enabled": True, "interval_min": 40, "active_start": "08:00", "active_end": "23:00", "anim": "groom", "emote": "dots", "messages": ["Eyes!"]},
    ]
    sched = rem_mod.ReminderScheduler(test_rems, now_fn=lambda: clock[0])
    clock[0] = datetime(2026, 12, 28, 7, 50, 0)
    fired = sched.check_now(clock[0])
    if [f["id"] for f in fired] != ["d_wd"]:
        errors.append(f"Daily weekday hit failed: {fired}")
    if sched.check_now(clock[0] + timedelta(seconds=20)):
        errors.append("Daily reminder double-fired on same day")
    # Saturday must NOT fire weekdays_only
    clock[0] = datetime(2027, 1, 2, 7, 50, 0)
    if sched.check_now(clock[0]):
        errors.append("Weekdays-only reminder fired on Saturday")
    # Interval fire inside active window + 4-min anti-spam cooldown
    clock[0] = datetime(2026, 12, 28, 8, 50, 0)
    fired_iv = sched.check_now(clock[0])
    if len(fired_iv) != 1:
        errors.append(f"Expected exactly 1 interval reminder due to anti-spam, got {fired_iv}")
    if sched.check_now(clock[0] + timedelta(minutes=2)):
        errors.append("Anti-spam cooldown violated (<4 min)")
    sched.snooze(60)
    if sched.check_now(clock[0] + timedelta(minutes=30)):
        errors.append("Snooze failed to suppress reminders")
    sched.clear_snooze()
    return errors


def check_reminder_bubble_render() -> list[str]:
    from PySide6.QtGui import QColor, QImage

    errors = []
    st = dict(storage.DEFAULT_SETTINGS)
    st["pet_scale"] = 0.60
    st["pet_speech_bubbles"] = True
    pet = MiyakoPetWindow(st)
    pet.force_pose(
        "sit_look",
        frame_idx=0,
        bubble_text="🎒 Скоро везти сына в школу! Проверь рюкзак и сменку 🐾",
    )
    img = QImage(pet.width(), pet.height(), QImage.Format_ARGB32)
    img.fill(QColor("#1A1D26"))
    pet.render(img)
    pet._timer.stop()
    out_p = ROOT / "assets" / "qa" / "reminder_bubble_test.png"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    if not img.save(str(out_p)):
        errors.append("Failed to save reminder_bubble_test.png")
    pet.close()
    return errors


def check_storage_and_theme() -> list[str]:
    errors = []
    if storage.DEFAULT_SETTINGS.get("pet_roam_mode") != "all":
        errors.append("DEFAULT_SETTINGS pet_roam_mode must be 'all'")
    if storage.DEFAULT_SETTINGS.get("pet_sprite_mode") != "video":
        errors.append("DEFAULT_SETTINGS pet_sprite_mode must be 'video'")
    if not storage.DEFAULT_SETTINGS.get("tray_reminders"):
        errors.append("DEFAULT_SETTINGS tray_reminders must be True")

    for rel in ("assets/ui/miyako_badge.png", "assets/ui/miyako.ico", "assets/ui/check_dark.png"):
        if not (ROOT / rel).exists():
            errors.append(f"Missing UI asset: {rel}")

    for tname in theme.THEMES:
        for alpha in (0.15, 0.55, 0.98):
            qss = theme.build_stylesheet(tname, alpha)
            if "QFrame#card" not in qss or "rgba(" not in qss or "check_dark.png" not in qss:
                errors.append(f"Invalid QSS for {tname} alpha={alpha}")
    return errors


def check_updater_and_characters() -> list[str]:
    import hashlib

    errors = []
    if not version.APP_VERSION or "/" not in version.GITHUB_REPO:
        errors.append("Invalid version.py constants")
    chars = characters.list_characters()
    if not chars or chars[0]["id"] != "miyako":
        errors.append("Built-in miyako character missing")
    if characters.get_character("nonexistent")["id"] != "miyako":
        errors.append("Fallback character lookup failed")
    if updater.parse_version("v1.2.3") != (1, 2, 3):
        errors.append("parse_version failed")
    if not updater.is_newer("v1.1.0", "1.0.0"):
        errors.append("is_newer failed for v1.1.0 > 1.0.0")
    if updater.is_newer("v1.0.0", "1.0.0"):
        errors.append("is_newer false positive for v1.0.0 == 1.0.0")
    if updater.is_newer("v0.9.9", "1.0.0"):
        errors.append("is_newer false positive for v0.9.9 < 1.0.0")
    with tempfile.TemporaryDirectory() as td:
        fp = Path(td) / "MiyakoTaskPet_Setup.exe"
        fp.write_bytes(b"miyako-test-payload")
        digest = hashlib.sha256(b"miyako-test-payload").hexdigest()
        sums = f"{digest}  MiyakoTaskPet_Setup.exe\n"
        if not updater.verify_sha256(fp, sums, "MiyakoTaskPet_Setup.exe"):
            errors.append("verify_sha256 failed valid checksum")
        if updater.verify_sha256(fp, "0" * 64 + "  MiyakoTaskPet_Setup.exe\n", "MiyakoTaskPet_Setup.exe"):
            errors.append("verify_sha256 accepted invalid checksum")
    if not callable(getattr(updater, "launch_silent_upgrade", None)):
        errors.append("updater.launch_silent_upgrade missing")
    if not hasattr(updater, "GitSelfUpdaterThread"):
        errors.append("updater.GitSelfUpdaterThread missing")
    iss_path = ROOT / "installer" / "MiyakoTaskPet.iss"
    if not iss_path.exists():
        errors.append("installer/MiyakoTaskPet.iss missing")
    else:
        iss_text = iss_path.read_text(encoding="utf-8-sig")
        if "Check: WizardSilent" not in iss_text:
            errors.append("installer/MiyakoTaskPet.iss missing Check: WizardSilent auto-relaunch entry")
        if f'#define MyAppVersion "{version.APP_VERSION}"' not in iss_text:
            errors.append("installer/MiyakoTaskPet.iss version mismatch with version.py")
    return errors


def check_persistence_and_stats() -> list[str]:
    errors = []
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        # 1. Migration copies missing files, never overwrites existing dst files
        src = root / "legacy"
        dst = root / "unified"
        src.mkdir()
        dst.mkdir()
        (src / "tasks.json").write_text('[{"id":"a","title":"From Legacy","done":false}]', encoding="utf-8")
        (src / "settings.json").write_text('{"theme":"cozy_dark"}', encoding="utf-8")
        (dst / "settings.json").write_text('{"theme":"midnight_glass"}', encoding="utf-8")
        copied = paths.migrate_legacy_data_dir(src, dst)
        if copied != ["tasks.json"]:
            errors.append(f"migrate_legacy_data_dir copied {copied}, expected ['tasks.json']")
        if "midnight_glass" not in (dst / "settings.json").read_text(encoding="utf-8"):
            errors.append("migrate_legacy_data_dir overwrote existing settings.json")

        # 2. Rolling backup + corruption recovery
        tpath = dst / "tasks.json"
        t1 = [{"id": "t1", "title": "Save me", "priority": "high", "category": "Работа", "note": "", "done": False, "created_at": "2026-12-01T10:00:00", "completed_at": None}]
        storage.save_tasks(t1, tpath)
        t2 = t1 + [{"id": "t2", "title": "Second", "priority": "low", "category": "Личное", "note": "", "done": False, "created_at": "2026-12-02T10:00:00", "completed_at": None}]
        storage.save_tasks(t2, tpath)
        if not (dst / "backups" / "tasks.bak.json").exists():
            errors.append("Rolling tasks.bak.json was not created on save_tasks")
        tpath.write_text("{corrupt json!!!", encoding="utf-8")
        recovered = storage.load_tasks(tpath)
        if len(recovered) != 1 or recovered[0].get("id") != "t1":
            errors.append(f"Corruption recovery failed: {recovered}")
        corrupt_copies = list(dst.glob("tasks.corrupt.*.json"))
        if not corrupt_copies:
            errors.append("Corrupt file copy was not preserved")

        # 3. Pre-update snapshot backup
        snap = storage.backup_user_data("pre_update", data_dir=dst)
        if not (snap / "tasks.json").exists() or not (snap / "settings.json").exists():
            errors.append(f"backup_user_data snapshot incomplete: {snap}")

        # 4. Append-only history persists even after done tasks are cleared from tasks.json
        hpath = dst / "history.json"
        done_tasks = [
            {"id": "m1", "title": "Сделать полку", "priority": "high", "category": "Личное", "created_at": "2026-12-28T09:00:00", "completed_at": "2026-12-28T18:00:00", "done": True},
            {"id": "m2", "title": "Перенести 3D модель", "priority": "medium", "category": "Творчество", "created_at": "2026-12-29T10:00:00", "completed_at": "2026-12-29T15:00:00", "done": True},
            {"id": "m3", "title": "Релиз v1.0.1", "priority": "high", "category": "Работа", "created_at": "2026-12-30T08:00:00", "completed_at": "2026-12-30T12:00:00", "done": True},
            {"id": "m4", "title": "Купить подарки", "priority": "low", "category": "Личное", "created_at": "2026-12-30T13:00:00", "completed_at": "2026-12-30T16:00:00", "done": True},
            {"id": "p1", "title": "Прошлогодний план", "priority": "medium", "category": "Работа", "created_at": "2025-12-10T10:00:00", "completed_at": "2025-12-12T10:00:00", "done": True},
            {"id": "n1", "title": "Старая ноябрьская", "priority": "medium", "category": "Срочно", "created_at": "2026-11-15T10:00:00", "completed_at": "2026-11-16T10:00:00", "done": True},
            {"id": "j1", "title": "Январский спринт", "priority": "high", "category": "Работа", "created_at": "2026-01-12T10:00:00", "completed_at": "2026-01-14T10:00:00", "done": True},
        ]
        for dt in done_tasks:
            storage.record_task_completion(dt, path=hpath)
        storage.record_focus_session(25, path=hpath, completed_at="2026-12-28T17:00:00")
        storage.record_focus_session(45, path=hpath, completed_at="2026-12-30T11:30:00")
        storage.record_focus_session(30, path=hpath, completed_at="2026-05-10T11:00:00")

        # Simulate user clicking "Очистить готовые" -> active tasks list no longer holds them!
        remaining_tasks = [
            {"id": "act1", "title": "Активная задача", "priority": "medium", "category": "Работа", "note": "", "done": False, "created_at": "2026-12-30T10:00:00", "completed_at": None}
        ]
        hist = storage.load_history(hpath)
        ms = stats.compute_monthly_summary(remaining_tasks, hist, 2026, 12)
        if ms["completed_count"] != 4:
            errors.append(f"Monthly completed_count expected 4, got {ms['completed_count']}")
        if ms["delta_vs_prev"] != 3:
            errors.append(f"Monthly delta_vs_prev expected 3, got {ms['delta_vs_prev']}")
        if ms["focus_minutes"] != 70 or ms["focus_sessions_count"] != 2:
            errors.append(f"Monthly focus mismatch: {ms['focus_minutes']} / {ms['focus_sessions_count']}")
        if ms["best_streak"] != 3 or ms["active_days"] != 3:
            errors.append(f"Monthly streak/days mismatch: streak={ms['best_streak']} days={ms['active_days']}")
        if not ms["best_day"] or ms["best_day"]["day"] != 30 or ms["best_day"]["count"] != 2:
            errors.append(f"Monthly best_day mismatch: {ms['best_day']}")
        if ms["by_priority"] != {"high": 2, "medium": 1, "low": 1}:
            errors.append(f"Monthly priority mismatch: {ms['by_priority']}")

        ys = stats.compute_yearly_summary(remaining_tasks, hist, 2026)
        if ys["completed_count"] != 6 or ys["delta_vs_prev"] != 5:
            errors.append(f"Yearly count/delta mismatch: {ys['completed_count']} / {ys['delta_vs_prev']}")
        if len(ys["by_month"]) != 12:
            errors.append(f"Yearly by_month length expected 12, got {len(ys['by_month'])}")
        if not ys["best_month"] or ys["best_month"]["month"] != 12 or ys["best_month"]["completed"] != 4:
            errors.append(f"Yearly best_month mismatch: {ys['best_month']}")
        if ys["focus_minutes"] != 100 or ys["focus_sessions_count"] != 3:
            errors.append(f"Yearly focus mismatch: {ys['focus_minutes']} / {ys['focus_sessions_count']}")

        md_m = stats.export_summary_markdown(ms, "month", reports_dir=root / "reports")
        md_y = stats.export_summary_markdown(ys, "year", reports_dir=root / "reports")
        if not md_m.exists() or "Декабрь 2026" not in md_m.read_text(encoding="utf-8"):
            errors.append("Monthly markdown export invalid")
        if not md_y.exists() or "2026" not in md_y.read_text(encoding="utf-8") or "| Дек | 4 |" not in md_y.read_text(encoding="utf-8"):
            errors.append("Yearly markdown export invalid")

        # 5. Unchecking removes completion from history
        storage.remove_task_completion("m4", path=hpath)
        ms_after = stats.compute_monthly_summary(remaining_tasks, storage.load_history(hpath), 2026, 12)
        if ms_after["completed_count"] != 3:
            errors.append(f"remove_task_completion failed: got {ms_after['completed_count']}")
    return errors


def check_summary_visual_qa() -> list[str]:
    from PySide6.QtGui import QColor, QImage
    from task_widget import TaskWidgetWindow

    errors = []
    qa_dir = ROOT / "assets" / "qa"
    qa_dir.mkdir(parents=True, exist_ok=True)
    st = dict(storage.DEFAULT_SETTINGS)
    st["show_settings_drawer"] = False
    st["collapsed"] = False
    sample_tasks = [
        {"id": "a1", "title": "Сделать полку в спальне", "priority": "medium", "category": "Личное", "note": "", "done": False, "created_at": "2026-12-28T10:00:00", "completed_at": None},
        {"id": "a2", "title": "Перенести 3D персонажа на ноутбук", "priority": "high", "category": "Работа", "note": "", "done": False, "created_at": "2026-12-30T11:00:00", "completed_at": None},
    ]
    sample_history = {
        "completed_tasks": [
            {"id": "c1", "title": "Выпустить Мияко v1.0.1", "priority": "high", "category": "Работа", "created_at": "2026-12-30T09:00:00", "completed_at": "2026-12-30T12:15:00"},
            {"id": "c2", "title": "Добавить автоперезапуск", "priority": "high", "category": "Творчество", "created_at": "2026-12-29T10:00:00", "completed_at": "2026-12-29T18:00:00"},
            {"id": "c3", "title": "Починить размеры спрайтов", "priority": "medium", "category": "Творчество", "created_at": "2026-12-28T12:00:00", "completed_at": "2026-12-28T16:40:00"},
            {"id": "c4", "title": "Настроить напоминания про школу", "priority": "medium", "category": "Личное", "created_at": "2026-12-27T08:00:00", "completed_at": "2026-12-27T09:20:00"},
            {"id": "c5", "title": "Собрать установщик для Windows", "priority": "low", "category": "Срочно", "created_at": "2026-12-26T14:00:00", "completed_at": "2026-12-26T17:10:00"},
            {"id": "c6", "title": "Идея для виджета", "priority": "medium", "category": "Творчество", "created_at": "2026-11-12T10:00:00", "completed_at": "2026-11-12T14:00:00"},
            {"id": "c7", "title": "Осенний релиз", "priority": "high", "category": "Работа", "created_at": "2026-10-05T10:00:00", "completed_at": "2026-10-05T14:00:00"},
            {"id": "c8", "title": "Летний прототип", "priority": "medium", "category": "Работа", "created_at": "2026-07-18T10:00:00", "completed_at": "2026-07-18T14:00:00"},
            {"id": "c9", "title": "Весенняя заметка", "priority": "low", "category": "Личное", "created_at": "2026-04-02T10:00:00", "completed_at": "2026-04-02T14:00:00"},
            {"id": "c10", "title": "Зимний старт", "priority": "high", "category": "Работа", "created_at": "2026-01-20T10:00:00", "completed_at": "2026-01-20T14:00:00"},
            {"id": "c11", "title": "Ранние наброски", "priority": "medium", "category": "Творчество", "created_at": "2026-01-10T10:00:00", "completed_at": "2026-01-10T14:00:00"},
        ],
        "focus_sessions": [
            {"minutes": 25, "completed_at": "2026-12-28T16:00:00"},
            {"minutes": 45, "completed_at": "2026-12-29T17:00:00"},
            {"minutes": 25, "completed_at": "2026-12-30T12:00:00"},
            {"minutes": 45, "completed_at": "2026-07-18T13:00:00"},
        ],
    }
    w = TaskWidgetWindow(st, sample_tasks, reminders=list(rem_mod.DEFAULT_REMINDERS), history=sample_history)
    w._summary_year = 2026
    w._summary_month = 12
    w.btn_summary.setChecked(True)
    w.summary_drawer.setVisible(True)
    w.resize(412, 856)

    for mode, fname in (("month", "summary_month_qa.png"), ("year", "summary_year_qa.png")):
        w._set_summary_mode(mode)
        w.layout().activate()
        img = QImage(w.width(), w.height(), QImage.Format_ARGB32)
        img.fill(QColor("#111319"))
        w.render(img)
        out_p = qa_dir / fname
        if not img.save(str(out_p)):
            errors.append(f"Failed to save {fname}")

    w._allow_close = True
    w.close()
    return errors


def check_newyear_skin() -> tuple[dict[str, dict], list[str]]:
    from PySide6.QtGui import QColor, QImage
    from task_widget import TaskWidgetWindow

    errors = []
    chars = characters.list_characters()
    ny = next((c for c in chars if c["id"] == "miyako_newyear"), None)
    if not ny:
        return {}, ["miyako_newyear character not registered in characters.list_characters()"]
    if ny.get("overlay_image") is not None or ny.get("overlay_anchors") is not None:
        errors.append("miyako_newyear must be pure native AI sprites (overlay_image/anchors must be None)")
    for key in ("sprites_video", "sprites_sheet", "badge", "badge_256"):
        p = ny.get(key)
        if not p or not Path(p).exists():
            errors.append(f"miyako_newyear missing {key}: {p}")
    if errors:
        return {}, errors

    ny_sheet_stats, ny_sh_errs = _check_pack(Path(ny["sprites_sheet"]), "ny_sheet", min_frames=8, exact_frames=8)
    ny_vid_stats, ny_vid_errs = _check_pack(Path(ny["sprites_video"]), "ny_video", min_frames=16)
    errors.extend(ny_sh_errs)
    errors.extend(ny_vid_errs)

    qa_dir = ROOT / "assets" / "qa"
    qa_dir.mkdir(parents=True, exist_ok=True)

    # Render pet with native New Year sprites + dark Russian reminder bubble to check antler clearance
    st = dict(storage.DEFAULT_SETTINGS)
    st["pet_character"] = "miyako_newyear"
    st["pet_scale"] = 1.0
    st["pet_speech_bubbles"] = True
    pet = MiyakoPetWindow(st)
    pet.force_pose("sit_look", frame_idx=0, bubble_text="С Новым годом! Не забудь попить водички 🎅💧")
    pet._spawn_particles("snow", 5)
    img_p = QImage(pet.width(), pet.height(), QImage.Format_ARGB32)
    img_p.fill(QColor("#1A1D26"))
    pet.render(img_p)
    pet._timer.stop()
    if not img_p.save(str(qa_dir / "newyear_bubble_qa.png")):
        errors.append("Failed to save newyear_bubble_qa.png")
    pet.close()

    # Render widget with New Year peeking badge + settings drawer open showing skin toggle
    st_w = dict(storage.DEFAULT_SETTINGS)
    st_w["pet_character"] = "miyako_newyear"
    st_w["show_settings_drawer"] = True
    st_w["collapsed"] = False
    sample_tasks = [
        {"id": "n1", "title": "Включить новогоднюю Мияко 🎅", "priority": "high", "category": "Личное", "note": "", "done": False, "created_at": "2026-12-30T10:00:00", "completed_at": None},
    ]
    w = TaskWidgetWindow(st_w, sample_tasks, reminders=list(rem_mod.DEFAULT_REMINDERS), history={"completed_tasks": [], "focus_sessions": []})
    w.resize(412, 760)
    w.layout().activate()
    img_w = QImage(w.width(), w.height(), QImage.Format_ARGB32)
    img_w.fill(QColor("#111319"))
    w.render(img_w)
    if not img_w.save(str(qa_dir / "newyear_widget_qa.png")):
        errors.append("Failed to save newyear_widget_qa.png")
    w._allow_close = True
    w.close()
    return ny_vid_stats, errors


def main() -> int:
    from PySide6.QtWidgets import QApplication

    _app = QApplication.instance() or QApplication([])
    sheet_stats, sp_errs = _check_pack(ROOT / "assets" / "sprites", "sheet", min_frames=8, exact_frames=8)
    vid_stats, vid_errs = _check_pack(ROOT / "assets" / "sprites_video", "video", min_frames=16)
    rem_errs = check_reminders()
    bub_errs = check_reminder_bubble_render()
    st_errs = check_storage_and_theme()
    upd_errs = check_updater_and_characters()
    stat_errs = check_persistence_and_stats()
    qa_errs = check_summary_visual_qa()
    ny_vid_stats, ny_errs = check_newyear_skin()

    def _ratio(st: dict[str, dict]) -> float:
        if not st:
            return 0.0
        vals = [v["med_sqrtA"] for v in st.values()]
        return round(max(vals) / max(1.0, min(vals)), 3)

    all_errs = sp_errs + vid_errs + rem_errs + bub_errs + st_errs + upd_errs + stat_errs + qa_errs + ny_errs
    report = {
        "version": version.APP_VERSION,
        "repo": version.GITHUB_REPO,
        "canvas": EXPECTED_CANVAS,
        "sheet_size_ratio": _ratio(sheet_stats),
        "video_size_ratio": _ratio(vid_stats),
        "video_total_frames": sum(v["frames"] for v in vid_stats.values()),
        "newyear_video_size_ratio": _ratio(ny_vid_stats),
        "newyear_video_total_frames": sum(v["frames"] for v in ny_vid_stats.values()),
        "reminders_default_count": len(rem_mod.DEFAULT_REMINDERS),
        "character_count": len(characters.list_characters()),
        "classic_sprite_errors": sp_errs,
        "video_sequence_errors": vid_errs,
        "reminder_errors": rem_errs,
        "bubble_render_errors": bub_errs,
        "storage_theme_errors": st_errs,
        "updater_char_errors": upd_errs,
        "persistence_stats_errors": stat_errs,
        "summary_qa_errors": qa_errs,
        "newyear_skin_errors": ny_errs,
        "ok": len(all_errs) == 0,
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if not all_errs else 1


if __name__ == "__main__":
    raise SystemExit(main())
