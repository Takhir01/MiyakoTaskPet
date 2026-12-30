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
import reminders as rem_mod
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
    return errors


def main() -> int:
    from PySide6.QtWidgets import QApplication

    _app = QApplication.instance() or QApplication([])
    sheet_stats, sp_errs = _check_pack(ROOT / "assets" / "sprites", "sheet", min_frames=8, exact_frames=8)
    vid_stats, vid_errs = _check_pack(ROOT / "assets" / "sprites_video", "video", min_frames=16)
    rem_errs = check_reminders()
    bub_errs = check_reminder_bubble_render()
    st_errs = check_storage_and_theme()
    upd_errs = check_updater_and_characters()

    def _ratio(st: dict[str, dict]) -> float:
        if not st:
            return 0.0
        vals = [v["med_sqrtA"] for v in st.values()]
        return round(max(vals) / max(1.0, min(vals)), 3)

    all_errs = sp_errs + vid_errs + rem_errs + bub_errs + st_errs + upd_errs
    report = {
        "version": version.APP_VERSION,
        "repo": version.GITHUB_REPO,
        "canvas": EXPECTED_CANVAS,
        "sheet_size_ratio": _ratio(sheet_stats),
        "video_size_ratio": _ratio(vid_stats),
        "video_total_frames": sum(v["frames"] for v in vid_stats.values()),
        "reminders_default_count": len(rem_mod.DEFAULT_REMINDERS),
        "character_count": len(characters.list_characters()),
        "classic_sprite_errors": sp_errs,
        "video_sequence_errors": vid_errs,
        "reminder_errors": rem_errs,
        "bubble_render_errors": bub_errs,
        "storage_theme_errors": st_errs,
        "updater_char_errors": upd_errs,
        "ok": len(all_errs) == 0,
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if not all_errs else 1


if __name__ == "__main__":
    raise SystemExit(main())
