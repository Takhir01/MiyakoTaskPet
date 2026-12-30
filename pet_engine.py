"""Per-pixel transparent 60 FPS frame-by-frame Miyako desktop pet engine.
Supports all 12 Nano Banana 3 8-frame animations, multi-monitor taskbar roaming,
Task Widget roof perching & riding, click-to-pet hearts, Russian speech bubbles,
drag-and-dangle with gravity landing, cursor chase, and context menu triggers.
"""

from __future__ import annotations

import json
import math
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QTransform,
)
from PySide6.QtWidgets import QMenu, QWidget

import characters
import theme
from paths import ASSETS_DIR

SPRITES_DIR = ASSETS_DIR / "sprites"
SPRITES_VIDEO_DIR = ASSETS_DIR / "sprites_video"

BASE_SPRITE_PX = 200
BASELINE_RATIO = 300.0 / 320.0  # feet Y in 320x320 sprites
TOP_PAD = 124
SIDE_PAD = 46
MIN_WIN_W = 316
BOT_PAD = 8

ANIM_DEFS: dict[str, dict[str, Any]] = {
    "idle":        {"label": "Спокойно сидит",      "fps": 7.5},
    "walk":        {"label": "Гуляет",              "fps": 10.5},
    "run":         {"label": "Бежит",               "fps": 14.0},
    "sit_look":    {"label": "Любопытно смотрит",   "fps": 6.5},
    "sleep":       {"label": "Спит клубочком",      "fps": 4.0},
    "groom":       {"label": "Умывается лапкой",    "fps": 7.5},
    "stretch":     {"label": "Потягивается",        "fps": 6.0},
    "jump":        {"label": "Прыгает",             "fps": 12.0},
    "play_pounce": {"label": "Играет и охотится",   "fps": 10.0},
    "pet_happy":   {"label": "Мурлычет от ласки",   "fps": 8.0},
    "celebrate":   {"label": "Празднует задачу!",   "fps": 10.0},
    "drag_dangle": {"label": "Болтается в воздухе", "fps": 9.0},
}

BUBBLES_PET = [
    "Мурр~ ещё погладь!",
    "Мияко довольна 🐾",
    "Мяу! Хорошего дня!",
    "Прр-рр-р… тепло!",
    "Ты лучший хозяин ✨",
]
BUBBLES_TASK_DONE = [
    "Ура! Задача готова! ✨",
    "Молодец! Мурр~",
    "Так держать! 🐾",
    "Минус одно дело! 💛",
]
BUBBLES_TASK_ADD = [
    "Ого, новая задачка!",
    "Записали, сделаем! 🐾",
]
BUBBLES_FOCUS_START = [
    "Режим фокуса! Я рядом~",
    "Мурлычу для концентрации ☕",
]
BUBBLES_FOCUS_DONE = [
    "Спринт готов! Пора отдохнуть!",
    "Перерыв! Погладь кошку ✨",
]
BUBBLES_DRAG = [
    "Мяу! Аккуратнее!",
    "Ой, щекотно!",
    "Я лечууу~",
]
BUBBLES_IDLE = [
    "Не забудь попить воды 💧",
    "Потянись как котик!",
    "Спинку ровно, мяу~",
    "Я охраняю твои задачи!",
    "Всё получится ✨",
]


@dataclass
class Particle:
    kind: str  # "heart" | "star" | "zzz"
    x: float
    y: float
    vx: float
    vy: float
    age: float = 0.0
    life: float = 1.6
    size: float = 14.0


class MiyakoPetWindow(QWidget):
    """Floating desktop cat sprite window with physics, AI state machine, and particles."""

    toggle_widget_requested = Signal()
    open_reminders_requested = Signal()
    motivation_requested = Signal()
    snooze_toggled = Signal(bool)
    character_changed = Signal(str)
    open_summary_requested = Signal(str)
    quit_requested = Signal()

    def __init__(self, settings: dict[str, Any]) -> None:
        super().__init__(None)
        self.settings = settings
        self.setWindowTitle("Мияко")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)

        self._raw_frames: dict[str, list[QPixmap]] = {}
        self._scaled_r: dict[str, list[QPixmap]] = {}
        self._scaled_l: dict[str, list[QPixmap]] = {}
        self._anim_fps: dict[str, float] = {}
        self._head_top_ratios: dict[str, float] = {}
        self._overlay_raw: QPixmap | None = None
        self._overlay_flipped: QPixmap | None = None
        self._overlay_anchors: dict[str, dict[str, list[dict[str, Any]]]] = {}
        self._overlay_anchor_xy: tuple[float, float] = (0.50, 0.82)
        self._sprite_mode = str(settings.get("pet_sprite_mode", "video"))
        self._char_info = characters.get_character(settings.get("pet_character", "miyako"))
        self._sprite_px = int(round(self._char_info["base_sprite_px"] * float(settings.get("pet_scale", 1.0))))
        self._load_all_sprites()
        self._rebuild_scaled_cache()

        # Position in virtual desktop coords (foot center anchor!)
        self._foot_x = 900.0
        self._foot_y = 1000.0
        self._vx = 0.0
        self._vy = 0.0
        self._facing = 1  # 1 = right, -1 = left

        # State machine
        self._state = "idle"
        self._state_timer = 0.0
        self._state_duration = 4.0
        self._frame_accum = 0.0
        self._frame_idx = 0
        self._locked_anim = False  # manual play from context menu
        self._perched = False
        self._widget_rect = QRect()
        self._last_widget_rect = QRect()

        # Jump arc
        self._jumping = False
        self._jump_t = 0.0
        self._jump_dur = 0.65
        self._jump_start = QPointF()
        self._jump_end = QPointF()
        self._jump_dest_perch = False

        # Dragging & falling
        self._dragging = False
        self._drag_press_global = QPoint()
        self._drag_offset = QPointF()
        self._drag_moved = False
        self._last_drag_x = 0.0
        self._drag_tilt = 0.0
        self._falling = False
        self._last_pet_time = 0.0

        # Bubbles & particles
        self._bubble_text = ""
        self._bubble_timer = 0.0
        self._particles: list[Particle] = []
        self._particle_accum = 0.0
        self._snow_accum = 0.0
        self._idle_thought_cd = random.uniform(28.0, 55.0)
        self._last_tick = time.monotonic()
        self._reminders_snoozed = False

        self._resize_window()
        self._place_initial_position()

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    # --- Sprite loading & scaling ---
    def _has_video_pack(self) -> bool:
        vdir = self._char_info["sprites_video"]
        return vdir.exists() and any((vdir / name).exists() for name in ANIM_DEFS)

    def _estimate_head_top_ratio(self, frames: list[QPixmap]) -> float:
        sample = frames[0].toImage().convertToFormat(QImage.Format_ARGB32)
        h, w = sample.height(), sample.width()
        for y in range(0, h, 2):
            for x in range(0, w, 4):
                if qAlpha := ((sample.pixel(x, y) >> 24) & 0xFF) > 32:
                    return max(0.05, min(0.75, y / max(1.0, float(h))))
        return 0.25

    def _load_all_sprites(self) -> None:
        self._raw_frames.clear()
        self._anim_fps.clear()
        self._head_top_ratios.clear()
        vbase = self._char_info["sprites_video"]
        sbase = self._char_info["sprites_sheet"]
        prefer_video = self._sprite_mode == "video" and self._has_video_pack()
        for name, info in ANIM_DEFS.items():
            frames: list[QPixmap] = []
            fps = float(info["fps"])
            head_ratio: float | None = None
            if prefer_video:
                vfolder = vbase / name
                if vfolder.exists():
                    for fp in sorted(vfolder.glob("frame_*.png")):
                        pm = QPixmap(str(fp))
                        if not pm.isNull():
                            frames.append(pm)
                    meta_p = vfolder / "meta.json"
                    if meta_p.exists():
                        try:
                            meta = json.loads(meta_p.read_text(encoding="utf-8"))
                            if meta.get("fps"):
                                fps = float(meta["fps"])
                            if meta.get("head_top_ratio") is not None:
                                head_ratio = float(meta["head_top_ratio"])
                        except Exception:
                            pass
            if not frames:
                folder = sbase / name
                if folder.exists():
                    for fp in sorted(folder.glob("frame_*.png")):
                        pm = QPixmap(str(fp))
                        if not pm.isNull():
                            frames.append(pm)
                fps = float(info["fps"])
            if frames:
                self._raw_frames[name] = frames
                self._anim_fps[name] = fps
                self._head_top_ratios[name] = (
                    head_ratio if head_ratio is not None else self._estimate_head_top_ratio(frames)
                )
        # Ensure fallback if any single animation is missing
        if "idle" not in self._raw_frames:
            fallback = self._char_info["badge_256"]
            if fallback.exists():
                self._raw_frames["idle"] = [QPixmap(str(fallback))]
                self._anim_fps["idle"] = 8.0
                self._head_top_ratios["idle"] = 0.15
        self._load_skin_overlay()

    def _load_skin_overlay(self) -> None:
        self._overlay_raw = None
        self._overlay_flipped = None
        self._overlay_anchors = {}
        ov_path = self._char_info.get("overlay_image")
        anc_path = self._char_info.get("overlay_anchors")
        if not ov_path or not anc_path:
            return
        ov_p = Path(ov_path)
        anc_p = Path(anc_path)
        if not ov_p.exists() or not anc_p.exists():
            return
        pm = QPixmap(str(ov_p))
        if pm.isNull():
            return
        try:
            self._overlay_anchors = json.loads(anc_p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self._overlay_anchors = {}
            return
        self._overlay_raw = pm
        self._overlay_flipped = pm.transformed(QTransform().scale(-1, 1), Qt.SmoothTransformation)
        ax_xy = self._char_info.get("overlay_anchor_xy") or (0.50, 0.82)
        self._overlay_anchor_xy = (float(ax_xy[0]), float(ax_xy[1]))

    def switch_character(self, char_id: str) -> None:
        info = characters.get_character(char_id)
        self._char_info = info
        self.settings["pet_character"] = info["id"]
        self._sprite_px = int(round(info["base_sprite_px"] * float(self.settings.get("pet_scale", 1.0))))
        self._load_all_sprites()
        self._rebuild_scaled_cache()
        self._resize_window()
        self._frame_idx = 0
        self._frame_accum = 0.0
        import storage

        storage.save_settings(self.settings)
        self.character_changed.emit(info["id"])
        if info.get("festive_snow"):
            self._spawn_particles("snow", 6)
            self._spawn_particles("star", 5)
        self.say(str(info.get("greeting") or f"Привет! Я {info['name']} {info['emoji']}"), duration=2.8, force=True)
        self.update()

    def switch_sprite_mode(self, mode: str) -> None:
        self._sprite_mode = "video" if mode == "video" else "sheet"
        self.settings["pet_sprite_mode"] = self._sprite_mode
        self._load_all_sprites()
        self._rebuild_scaled_cache()
        self._frame_idx = 0
        self._frame_accum = 0.0
        import storage

        storage.save_settings(self.settings)
        self.say(
            "Плавные видео-спрайты ✨" if self._sprite_mode == "video" else "Классические 8 кадров 🎨",
            duration=2.2,
        )
        self.update()

    def _rebuild_scaled_cache(self) -> None:
        self._scaled_r.clear()
        self._scaled_l.clear()
        sz = max(64, self._sprite_px)
        flip = QTransform().scale(-1, 1)
        for name, frames in self._raw_frames.items():
            rs = [pm.scaled(sz, sz, Qt.KeepAspectRatio, Qt.SmoothTransformation) for pm in frames]
            ls = [pm.transformed(flip, Qt.SmoothTransformation) for pm in rs]
            self._scaled_r[name] = rs
            self._scaled_l[name] = ls

    def _resize_window(self) -> None:
        w = max(self._sprite_px + SIDE_PAD * 2, MIN_WIN_W)
        h = self._sprite_px + TOP_PAD + BOT_PAD
        self.setFixedSize(w, h)
        self._sync_window_to_foot()

    def _foot_offset_inside_window(self) -> tuple[float, float]:
        # Horizontal center, vertical exact feet baseline inside sprite canvas
        fx = self.width() / 2.0
        fy = TOP_PAD + self._sprite_px * BASELINE_RATIO
        return fx, fy

    def _sync_window_to_foot(self) -> None:
        fx, fy = self._foot_offset_inside_window()
        self.move(int(round(self._foot_x - fx)), int(round(self._foot_y - fy)))

    def apply_settings(self, settings: dict[str, Any]) -> None:
        self.settings = settings
        new_mode = str(settings.get("pet_sprite_mode", self._sprite_mode))
        mode_changed = new_mode != self._sprite_mode
        if mode_changed:
            self._sprite_mode = new_mode
            self._load_all_sprites()
        new_px = int(round(BASE_SPRITE_PX * float(settings.get("pet_scale", 1.0))))
        if mode_changed or abs(new_px - self._sprite_px) >= 2:
            self._sprite_px = new_px
            self._rebuild_scaled_cache()
            self._resize_window()
        vis = bool(settings.get("pet_visible", True))
        if vis and not self.isVisible():
            self.show()
        elif not vis and self.isVisible():
            self.hide()
        self.update()

    # --- Monitor geometry helpers ---
    def _available_floor_at(self, x: float) -> tuple[float, float, float]:
        screens = QGuiApplication.screens()
        if not screens:
            return 0.0, 1920.0, 1032.0
        if self.settings.get("pet_roam_mode") == "all":
            left = min(s.availableGeometry().left() for s in screens)
            right = max(s.availableGeometry().right() for s in screens)
            chosen = QGuiApplication.primaryScreen()
            for s in screens:
                g = s.availableGeometry()
                if g.left() <= x <= g.right():
                    chosen = s
                    break
            return float(left), float(right), float(chosen.availableGeometry().bottom() + 1)
        prim = QGuiApplication.primaryScreen() or screens[0]
        g = prim.availableGeometry()
        return float(g.left()), float(g.right()), float(g.bottom() + 1)

    def _place_initial_position(self) -> None:
        l_x, r_x, floor_y = self._available_floor_at(960)
        self._foot_x = r_x - max(220.0, self._sprite_px * 1.4)
        self._foot_y = floor_y
        self._sync_window_to_foot()

    def update_widget_rect(self, rect: QRect) -> None:
        if rect.isEmpty():
            return
        self._last_widget_rect = QRect(self._widget_rect)
        self._widget_rect = QRect(rect)
        if self._perched and not self._dragging and not self._jumping and not self._last_widget_rect.isEmpty():
            dx = rect.x() - self._last_widget_rect.x()
            dy = rect.y() - self._last_widget_rect.y()
            self._foot_x += dx
            self._foot_y = float(rect.top())
            pad = max(24.0, self._sprite_px * 0.25)
            min_x = rect.left() + pad
            max_x = rect.right() - pad
            if max_x > min_x:
                self._foot_x = max(min_x, min(max_x, self._foot_x))
            self._sync_window_to_foot()

    # --- Public Reactions & Speech ---
    def say(self, text: str, duration: float = 3.2, force: bool = False) -> None:
        if not force and not self.settings.get("pet_speech_bubbles", True):
            return
        self._bubble_text = text
        self._bubble_timer = duration
        self.update()

    def set_snoozed_flag(self, snoozed: bool) -> None:
        self._reminders_snoozed = bool(snoozed)

    def on_reminder(self, payload: dict[str, Any]) -> None:
        """React to a scheduled or manually tested reminder / motivation."""
        anim = str(payload.get("anim", "sit_look"))
        msg = str(payload.get("message", "")).strip()
        if not self._dragging and not self._jumping and not self._falling:
            self._set_state(anim, duration=4.8)
        if msg:
            self.say(msg, duration=10.5, force=True)
        rid = str(payload.get("id", ""))
        if rid in ("motivation", "work_end", "school_pickup") or anim == "celebrate":
            self._spawn_particles("star" if anim == "celebrate" else "heart", 5)

    def _spawn_particles(self, kind: str, count: int = 3) -> None:
        fx, fy = self._foot_offset_inside_window()
        for _ in range(count):
            if kind == "snow":
                ox = random.uniform(-self._sprite_px * 0.55, self._sprite_px * 0.55)
                self._particles.append(
                    Particle(
                        kind="snow",
                        x=fx + ox,
                        y=TOP_PAD + random.uniform(-16.0, 26.0),
                        vx=random.uniform(-10.0, 10.0),
                        vy=random.uniform(22.0, 40.0),
                        life=random.uniform(2.8, 4.4),
                        size=random.uniform(10.0, 14.0),
                    )
                )
                continue
            ox = random.uniform(-self._sprite_px * 0.28, self._sprite_px * 0.28)
            oy = -self._sprite_px * random.uniform(0.55, 0.85)
            self._particles.append(
                Particle(
                    kind=kind,
                    x=fx + ox,
                    y=fy + oy,
                    vx=random.uniform(-16.0, 16.0),
                    vy=random.uniform(-44.0, -24.0),
                    life=random.uniform(1.2, 2.0),
                    size=random.uniform(12.0, 17.0),
                )
            )

    def _set_state(self, name: str, duration: float | None = None, locked: bool = False) -> None:
        if name not in self._raw_frames:
            name = "idle"
        self._state = name
        self._state_timer = 0.0
        self._frame_idx = 0
        self._frame_accum = 0.0
        self._locked_anim = locked
        if duration is not None:
            self._state_duration = duration
        else:
            defaults = {
                "idle": random.uniform(3.5, 6.5),
                "walk": random.uniform(5.0, 12.0),
                "run": random.uniform(2.5, 6.0),
                "sit_look": random.uniform(3.0, 5.2),
                "sleep": random.uniform(10.0, 22.0),
                "groom": random.uniform(3.5, 6.0),
                "stretch": random.uniform(2.2, 3.4),
                "play_pounce": random.uniform(1.8, 3.0),
                "pet_happy": 2.8,
                "celebrate": 3.0,
            }
            self._state_duration = defaults.get(name, 4.0)

    def summon_to_widget(self) -> None:
        if self._widget_rect.isEmpty() or self._widget_rect.top() < 120:
            self._set_state("celebrate", duration=2.6)
            self._spawn_particles("star", 5)
            self.say("Я тут! Мяу~ 🐾")
            return
        tx = self._widget_rect.center().x() + random.uniform(-45.0, 45.0)
        pad = max(28.0, self._sprite_px * 0.25)
        tx = max(self._widget_rect.left() + pad, min(self._widget_rect.right() - pad, tx))
        ty = float(self._widget_rect.top())
        self._start_jump(tx, ty, dest_perch=True)
        self.say("Прыгаю на крышу! ✨")

    def on_task_completed(self, _title: str = "") -> None:
        self._jumping = False
        self._set_state("celebrate", duration=3.0)
        self._spawn_particles("star", 7)
        self.say(random.choice(BUBBLES_TASK_DONE), duration=3.6)

    def on_task_added(self, _title: str = "") -> None:
        if self._state in ("idle", "sit_look", "sleep"):
            self._set_state("sit_look", duration=2.4)
        self.say(random.choice(BUBBLES_TASK_ADD), duration=2.4)

    def on_focus_started(self, _minutes: int) -> None:
        if not self._widget_rect.isEmpty() and self._widget_rect.top() >= 120 and not self._perched:
            self.summon_to_widget()
        else:
            self._set_state("sleep", duration=18.0)
        self.say(random.choice(BUBBLES_FOCUS_START), duration=3.5)

    def on_focus_completed(self) -> None:
        self._set_state("celebrate", duration=3.6)
        self._spawn_particles("star", 9)
        self.say(random.choice(BUBBLES_FOCUS_DONE), duration=4.2)

    def force_pose(
        self,
        anim_name: str,
        frame_idx: int = 0,
        bubble_text: str = "",
        perch: bool = False,
    ) -> None:
        """Deterministic pose placement used by demo screenshot verification."""
        if perch and not self._widget_rect.isEmpty():
            self._perched = True
            self._foot_x = float(self._widget_rect.center().x() + 52)
            self._foot_y = float(self._widget_rect.top())
            self._sync_window_to_foot()
        if anim_name in self._raw_frames:
            self._state = anim_name
            self._frame_idx = frame_idx % len(self._raw_frames[anim_name])
            self._locked_anim = True
        if bubble_text:
            self.say(bubble_text, duration=10.0, force=True)
        if anim_name == "celebrate":
            self._spawn_particles("star", 6)
        elif anim_name == "pet_happy":
            self._spawn_particles("heart", 5)
        self.update()

    # --- Physics & AI ---
    def _start_jump(self, dest_x: float, dest_y: float, dest_perch: bool) -> None:
        self._jumping = True
        self._falling = False
        self._jump_t = 0.0
        self._jump_start = QPointF(self._foot_x, self._foot_y)
        self._jump_end = QPointF(dest_x, dest_y)
        self._jump_dest_perch = dest_perch
        self._facing = 1 if dest_x >= self._foot_x else -1
        dist = math.hypot(dest_x - self._foot_x, dest_y - self._foot_y)
        self._jump_dur = max(0.45, min(0.95, dist / 620.0))
        self._state = "jump"
        self._frame_idx = 0
        self._frame_accum = 0.0
        self._locked_anim = False

    def _other_screen_direction(self) -> int | None:
        screens = QGuiApplication.screens()
        if len(screens) < 2 or self.settings.get("pet_roam_mode", "all") != "all":
            return None
        cur_idx = 0
        for i, s in enumerate(screens):
            g = s.availableGeometry()
            if g.left() <= self._foot_x <= g.right():
                cur_idx = i
                break
        target_scr = screens[(cur_idx + 1) % len(screens)]
        return 1 if target_scr.availableGeometry().center().x() >= self._foot_x else -1

    def _run_to_other_screen(self) -> None:
        direction = self._other_screen_direction()
        if direction is None:
            self.say("Подключён один экран — бегу сюда! 🐾", duration=2.2)
            self._facing = -self._facing
            self._set_state("run", duration=3.0)
            return
        self._perched = False
        _, _, floor_y = self._available_floor_at(self._foot_x)
        self._foot_y = floor_y
        self._facing = direction
        self._set_state("run", duration=6.5)
        self.say("Побежала на другой экран! 🏃✨", duration=2.6)

    def _pick_next_state(self) -> None:
        if self._perched:
            # Cozy behaviors on top of the task widget roof
            r = random.random()
            if r < 0.16 and not self._widget_rect.isEmpty():
                # Jump back down to taskbar
                _, _, floor_y = self._available_floor_at(self._foot_x)
                tx = self._foot_x + random.choice([-1, 1]) * random.uniform(90, 220)
                lx, rx, _ = self._available_floor_at(tx)
                tx = max(lx + 70, min(rx - 70, tx))
                self._start_jump(tx, floor_y, dest_perch=False)
                return
            choice = random.choices(
                ["idle", "walk", "sit_look", "groom", "stretch", "sleep"],
                weights=[24, 24, 16, 14, 10, 12],
                k=1,
            )[0]
            if choice == "walk":
                self._facing = random.choice([-1, 1])
            self._set_state(choice)
            return

        # Taskbar roaming behaviors
        can_jump_widget = (
            not self._widget_rect.isEmpty()
            and self._widget_rect.top() >= 150
            and abs(self._widget_rect.center().x() - self._foot_x) < 420
        )
        if can_jump_widget and random.random() < 0.12:
            self.summon_to_widget()
            return

        choice = random.choices(
            ["walk", "run", "idle", "sit_look", "groom", "stretch", "sleep", "play_pounce"],
            weights=[34, 14, 14, 10, 9, 6, 7, 6],
            k=1,
        )[0]
        if choice in ("walk", "run", "play_pounce"):
            other_dir = self._other_screen_direction()
            if other_dir is not None and random.random() < 0.60:
                self._facing = other_dir
            else:
                self._facing = random.choice([-1, 1])
        self._set_state(choice)

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.05, max(0.001, now - self._last_tick))
        self._last_tick = now

        if not self.isVisible():
            return

        # Bubble timer
        if self._bubble_timer > 0:
            self._bubble_timer -= dt
            if self._bubble_timer <= 0:
                self._bubble_text = ""

        # Particles
        self._particle_accum += dt
        if self._state == "sleep" and self._particle_accum >= 1.1:
            self._particle_accum = 0.0
            self._spawn_particles("zzz", 1)
        elif self._state == "pet_happy" and self._particle_accum >= 0.45:
            self._particle_accum = 0.0
            self._spawn_particles("heart", 1)
        elif self._state == "celebrate" and self._particle_accum >= 0.35:
            self._particle_accum = 0.0
            self._spawn_particles("star", 2)

        if self._char_info.get("festive_snow"):
            self._snow_accum += dt
            if self._snow_accum >= 1.1:
                self._snow_accum = 0.0
                self._spawn_particles("snow", 1)

        alive = []
        for pt in self._particles:
            pt.age += dt
            if pt.age < pt.life:
                if pt.kind == "snow":
                    pt.x += (pt.vx + math.sin(pt.age * 3.0) * 10.0) * dt
                    pt.y += pt.vy * dt
                else:
                    pt.x += pt.vx * dt
                    pt.y += pt.vy * dt
                    pt.vx *= 0.98
                alive.append(pt)
        self._particles = alive

        # Advance sprite animation frame
        frames = self._raw_frames.get(self._state, self._raw_frames["idle"])
        fps = float(self._anim_fps.get(self._state, ANIM_DEFS.get(self._state, {}).get("fps", 8.0)))
        if not self._jumping:
            self._frame_accum += dt * fps
            if self._frame_accum >= 1.0:
                step = int(self._frame_accum)
                self._frame_accum -= step
                self._frame_idx = (self._frame_idx + step) % len(frames)

        # Dragging
        if self._dragging:
            self._drag_tilt *= 0.85
            self.update()
            return

        # Jump arc
        if self._jumping:
            self._jump_t += dt / self._jump_dur
            t = min(1.0, self._jump_t)
            x = self._jump_start.x() + (self._jump_end.x() - self._jump_start.x()) * t
            base_y = self._jump_start.y() + (self._jump_end.y() - self._jump_start.y()) * t
            arc_h = max(110.0, abs(self._jump_end.y() - self._jump_start.y()) * 0.35 + 85.0)
            y = base_y - 4.0 * arc_h * t * (1.0 - t)
            self._foot_x, self._foot_y = x, y
            self._frame_idx = min(len(frames) - 1, int(t * len(frames)))
            self._sync_window_to_foot()
            if t >= 1.0:
                self._jumping = False
                self._perched = self._jump_dest_perch
                self._set_state("idle", duration=2.5)
            self.update()
            return

        # Gravity fall after drop
        if self._falling:
            self._vy += 1750.0 * dt
            next_y = self._foot_y + self._vy * dt
            # Check landing on widget top edge
            if (
                not self._widget_rect.isEmpty()
                and self._widget_rect.left() + 14 <= self._foot_x <= self._widget_rect.right() - 14
                and self._foot_y <= self._widget_rect.top() + 12 <= next_y
            ):
                self._foot_y = float(self._widget_rect.top())
                self._vy = 0.0
                self._falling = False
                self._perched = True
                self._set_state("sit_look", duration=2.4)
                self.say("Прямо на виджет! 🐾", duration=2.4)
            else:
                _, _, floor_y = self._available_floor_at(self._foot_x)
                if next_y >= floor_y:
                    self._foot_y = floor_y
                    self._vy = 0.0
                    self._falling = False
                    self._perched = False
                    self._set_state("idle", duration=2.2)
                else:
                    self._foot_y = next_y
            self._sync_window_to_foot()
            self.update()
            return

        # Optional cursor chase
        if self.settings.get("pet_chase_cursor", False) and not self._locked_anim and not self._perched:
            cur = QCursor.pos()
            _, _, floor_y = self._available_floor_at(self._foot_x)
            dx = cur.x() - self._foot_x
            if abs(cur.y() - floor_y) < 180 and abs(dx) > self._sprite_px * 0.75:
                self._facing = 1 if dx > 0 else -1
                if self._state != "run":
                    self._set_state("run", duration=2.0)
            elif abs(cur.y() - floor_y) < 150 and abs(dx) <= self._sprite_px * 0.75 and self._state == "run":
                self._set_state("play_pounce", duration=1.5)

        # Horizontal locomotion
        scale = self._sprite_px / BASE_SPRITE_PX
        speed = 0.0
        if self._state == "walk":
            speed = 76.0 * scale
        elif self._state == "run":
            speed = 195.0 * scale
        elif self._state == "play_pounce" and 2 <= self._frame_idx <= 5:
            speed = 68.0 * scale

        if speed > 0.0:
            self._foot_x += self._facing * speed * dt
            if self._perched and not self._widget_rect.isEmpty():
                pad = max(24.0, self._sprite_px * 0.25)
                lo = self._widget_rect.left() + pad
                hi = self._widget_rect.right() - pad
                if self._foot_x <= lo:
                    self._foot_x = lo
                    self._facing = 1
                elif self._foot_x >= hi:
                    self._foot_x = hi
                    self._facing = -1
                self._foot_y = float(self._widget_rect.top())
            else:
                lx, rx, floor_y = self._available_floor_at(self._foot_x)
                margin = max(48.0, self._sprite_px * 0.35)
                if self._foot_x <= lx + margin:
                    self._foot_x = lx + margin
                    self._facing = 1
                elif self._foot_x >= rx - margin:
                    self._foot_x = rx - margin
                    self._facing = -1
                self._foot_y = floor_y
            self._sync_window_to_foot()

        # Occasional cozy idle thought
        self._idle_thought_cd -= dt
        if self._idle_thought_cd <= 0:
            self._idle_thought_cd = random.uniform(42.0, 85.0)
            if not self._bubble_text and self._state not in ("sleep", "drag_dangle"):
                self.say(random.choice(BUBBLES_IDLE), duration=3.5)

        # Autonomous state advance
        if not self._locked_anim:
            self._state_timer += dt
            if self._state_timer >= self._state_duration:
                self._pick_next_state()

        self.update()

    # --- Painting ---
    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)

        cache = self._scaled_r if self._facing >= 0 else self._scaled_l
        frames = cache.get(self._state) or cache.get("idle")
        if frames:
            pm = frames[self._frame_idx % len(frames)]
            sx = (self.width() - pm.width()) / 2.0
            sy = TOP_PAD + (self._sprite_px - pm.height()) / 2.0
            p.save()
            if self._dragging and abs(self._drag_tilt) > 0.2:
                pivot = QPointF(self.width() / 2.0, TOP_PAD + self._sprite_px * 0.16)
                p.translate(pivot)
                p.rotate(self._drag_tilt)
                p.translate(-pivot)
            p.drawPixmap(int(round(sx)), int(round(sy)), pm)
            if self._overlay_raw is not None and self._overlay_flipped is not None:
                pack_key = "video" if (self._sprite_mode == "video" and self._has_video_pack()) else "sheet"
                pack_map = self._overlay_anchors.get(pack_key) or {}
                anc_list = pack_map.get(self._state) or pack_map.get("idle")
                if anc_list:
                    anc = anc_list[self._frame_idx % len(anc_list)]
                    cx_r = float(anc["cx"])
                    cy_r = float(anc["cy"])
                    ax_norm, ay_norm = self._overlay_anchor_xy
                    tilt_deg = float(anc.get("tilt", 0.0))
                    if self._facing >= 0:
                        hat_pm = self._overlay_raw
                    else:
                        hat_pm = self._overlay_flipped
                        cx_r = 1.0 - cx_r
                        ax_norm = 1.0 - ax_norm
                        tilt_deg = -tilt_deg
                    draw_w = max(12.0, float(anc["scale"]) * pm.width())
                    draw_h = draw_w * (hat_pm.height() / max(1.0, float(hat_pm.width())))
                    anchor_x = sx + cx_r * pm.width()
                    anchor_y = sy + cy_r * pm.height()
                    p.save()
                    p.translate(anchor_x, anchor_y)
                    if abs(tilt_deg) > 0.2:
                        p.rotate(tilt_deg)
                    p.drawPixmap(
                        QRectF(-draw_w * ax_norm, -draw_h * ay_norm, draw_w, draw_h),
                        hat_pm,
                        QRectF(0.0, 0.0, float(hat_pm.width()), float(hat_pm.height())),
                    )
                    p.restore()
            p.restore()

        # Particles (hearts, golden stars, zZz, snowflakes)
        for pt in self._particles:
            alpha = max(0.0, 1.0 - pt.age / pt.life)
            p.save()
            f = QFont("Segoe UI Emoji" if pt.kind not in ("zzz", "snow") else "Segoe UI", int(pt.size))
            f.setBold(True)
            p.setFont(f)
            if pt.kind == "heart":
                col = QColor(242, 118, 138, int(alpha * 255))
                ch = "♥"
            elif pt.kind == "star":
                col = QColor(245, 198, 86, int(alpha * 255))
                ch = "★"
            elif pt.kind == "snow":
                col = QColor(232, 244, 255, int(alpha * 220))
                ch = "❄"
            else:
                col = QColor(215, 224, 245, int(alpha * 230))
                ch = "z"
            p.setPen(col)
            p.drawText(QPointF(pt.x, pt.y), ch)
            p.restore()

        # Anchor dark Russian speech bubble cleanly right above Miyako's ears (or antlers!)
        lift = float(self._char_info.get("bubble_lift_ratio", 0.0)) if self._overlay_raw is not None else 0.0
        ear_ratio = self._head_top_ratios.get(self._state, 0.28)
        ear_y = TOP_PAD + max(4.0, self._sprite_px * (ear_ratio - lift))
        cx = self.width() / 2.0

        if self._bubble_text:
            td = theme.get_theme(self.settings.get("theme", "cozy_dark"))
            bf = QFont("Segoe UI", 9)
            bf.setBold(True)
            p.setFont(bf)
            fm = QFontMetrics(bf)
            max_tw = max(120, min(268, self.width() - 34))
            bounds = fm.boundingRect(QRect(0, 0, max_tw, 160), Qt.AlignCenter | Qt.TextWordWrap, self._bubble_text)
            bw = min(self.width() - 10, max(92, bounds.width() + 24))
            bh = min(96, max(28, bounds.height() + 14))
            bx = (self.width() - bw) / 2.0
            by = max(6.0, ear_y - bh - 12.0)

            rect_path = QPainterPath()
            rect_path.addRoundedRect(bx, by, bw, bh, 11, 11)
            tail = QPainterPath()
            tail.moveTo(cx - 6, by + bh - 1)
            tail.lineTo(cx, by + bh + 6)
            tail.lineTo(cx + 6, by + bh - 1)
            tail.closeSubpath()
            rect_path = rect_path.united(tail)

            p.setPen(QPen(QColor(*td["bubble_border"]), 1.4))
            p.setBrush(QColor(*td["bubble_bg"]))
            p.drawPath(rect_path)

            p.setPen(QColor(td["bubble_text"]))
            text_rect = QRect(int(bx + 10), int(by + 5), int(bw - 20), int(bh - 10))
            p.drawText(text_rect, Qt.AlignCenter | Qt.TextWordWrap, self._bubble_text)

    # --- Mouse Interactions ---
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self._drag_moved = False
            self._jumping = False
            self._falling = False
            self._locked_anim = False
            self._drag_press_global = event.globalPosition().toPoint()
            self._drag_offset = event.globalPosition() - QPointF(self._foot_x, self._foot_y)
            self._last_drag_x = event.globalPosition().x()
            event.accept()
            return
        if event.button() == Qt.RightButton:
            self._show_context_menu(event.globalPosition().toPoint())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            gp = event.globalPosition()
            if (gp.toPoint() - self._drag_press_global).manhattanLength() > 6:
                if not self._drag_moved:
                    self._drag_moved = True
                    self._perched = False
                    self._set_state("drag_dangle", duration=999.0)
                    self.say(random.choice(BUBBLES_DRAG), duration=1.8)
            if self._drag_moved:
                dx = gp.x() - self._last_drag_x
                self._last_drag_x = gp.x()
                self._drag_tilt = max(-18.0, min(18.0, self._drag_tilt * 0.65 - dx * 0.45))
                self._foot_x = gp.x() - self._drag_offset.x()
                self._foot_y = gp.y() - self._drag_offset.y()
                self._sync_window_to_foot()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._dragging:
            self._dragging = False
            if self._drag_moved:
                self._falling = True
                self._vy = 0.0
                self._set_state("jump", duration=2.0)
            else:
                # Click = pet Miyako! Quick consecutive pets spawn extra hearts!
                now = time.monotonic()
                is_combo = (now - self._last_pet_time) < 2.5
                self._last_pet_time = now
                self._set_state("pet_happy", duration=2.8)
                self._spawn_particles("heart", 5 if is_combo else 3)
                self.say(random.choice(BUBBLES_PET), duration=2.8)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.toggle_widget_requested.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def _show_context_menu(self, global_pos: QPoint) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background: #1A1D26; color: #F5F1E8; border: 1px solid #F2B84B; "
            "border-radius: 8px; padding: 4px; }"
            "QMenu::item { padding: 5px 18px; border-radius: 5px; }"
            "QMenu::item:selected { background: rgba(242,184,75,0.28); color: #F2B84B; }"
        )
        act_pet = menu.addAction("🐾 Погладить Мияко")
        act_pet.triggered.connect(lambda: (self._set_state("pet_happy", 2.8), self._spawn_particles("heart", 5), self.say(random.choice(BUBBLES_PET))))

        if any(ch["id"] == "miyako_newyear" for ch in characters.list_characters()):
            act_ny = menu.addAction("🎅 Новогодний скин (шапка и рога)")
            act_ny.setCheckable(True)
            act_ny.setChecked(self._char_info["id"] == "miyako_newyear")
            act_ny.triggered.connect(
                lambda checked: self.switch_character("miyako_newyear" if checked else "miyako")
            )

        act_motiv = menu.addAction("✨ Сказать мотивацию")
        act_motiv.triggered.connect(self.motivation_requested.emit)

        act_rem = menu.addAction("🔔 Настроить напоминания…")
        act_rem.triggered.connect(self.open_reminders_requested.emit)

        act_sum_m = menu.addAction("📊 Итоги месяца…")
        act_sum_m.triggered.connect(lambda: self.open_summary_requested.emit("month"))

        act_sum_y = menu.addAction("🏆 Итоги года…")
        act_sum_y.triggered.connect(lambda: self.open_summary_requested.emit("year"))

        act_snooze = menu.addAction("🔕 Пауза напоминаний (1 ч)")
        act_snooze.setCheckable(True)
        act_snooze.setChecked(self._reminders_snoozed)
        act_snooze.triggered.connect(lambda checked: self.snooze_toggled.emit(bool(checked)))

        menu.addSeparator()

        act_summon = menu.addAction("⬆ Прыгнуть на виджет")
        act_summon.triggered.connect(self.summon_to_widget)

        act_drop = menu.addAction("⬇ Спрыгнуть на панель задач")
        act_drop.triggered.connect(self._drop_to_taskbar)

        act_other = menu.addAction("🏃 Пробежать на другой экран")
        act_other.triggered.connect(self._run_to_other_screen)

        menu.addSeparator()
        sprite_menu = menu.addMenu("🎞 Стиль спрайтов")
        act_vid = sprite_menu.addAction("✨ Плавная видео-секвенция (PNG)")
        act_vid.setCheckable(True)
        act_vid.setChecked(self._sprite_mode == "video")
        act_vid.setEnabled(self._has_video_pack())
        act_vid.triggered.connect(lambda: self.switch_sprite_mode("video"))
        act_sh = sprite_menu.addAction("🎨 Классические 8 кадров")
        act_sh.setCheckable(True)
        act_sh.setChecked(self._sprite_mode != "video")
        act_sh.triggered.connect(lambda: self.switch_sprite_mode("sheet"))

        anim_menu = menu.addMenu(f"🎬 Анимации ({len(ANIM_DEFS)})")
        for key, info in ANIM_DEFS.items():
            a = anim_menu.addAction(info["label"])
            a.triggered.connect(lambda _=False, k=key: self._set_state(k, duration=6.0, locked=True))
        anim_menu.addSeparator()
        act_auto = anim_menu.addAction("🔄 Вернуть авто-режим")
        act_auto.triggered.connect(lambda: self._set_state("idle", duration=2.0, locked=False))

        all_chars = characters.list_characters()
        if len(all_chars) > 1:
            char_menu = menu.addMenu("🐾 Персонаж")
            cur_cid = self._char_info["id"]
            for ch in all_chars:
                ca = char_menu.addAction(f"{ch['emoji']} {ch['name']}")
                ca.setCheckable(True)
                ca.setChecked(ch["id"] == cur_cid)
                ca.triggered.connect(lambda _=False, cid=ch["id"]: self.switch_character(cid))

        scale_menu = menu.addMenu("📐 Размер кошки")
        for lbl, sc in [("Маленькая (75%)", 0.75), ("Обычная (100%)", 1.0), ("Крупная (130%)", 1.3), ("Огромная (160%)", 1.6)]:
            sa = scale_menu.addAction(lbl)
            sa.triggered.connect(lambda _=False, s=sc: self._set_quick_scale(s))

        menu.addSeparator()
        act_w = menu.addAction("📋 Показать / скрыть задачи")
        act_w.triggered.connect(self.toggle_widget_requested.emit)
        act_q = menu.addAction("⏻ Выход")
        act_q.triggered.connect(self.quit_requested.emit)
        menu.exec(global_pos)

    def _drop_to_taskbar(self) -> None:
        self._perched = False
        _, _, floor_y = self._available_floor_at(self._foot_x)
        self._start_jump(self._foot_x, floor_y, dest_perch=False)

    def _set_quick_scale(self, scale: float) -> None:
        self.settings["pet_scale"] = scale
        self._sprite_px = int(round(BASE_SPRITE_PX * scale))
        self._rebuild_scaled_cache()
        self._resize_window()
        import storage

        storage.save_settings(self.settings)
