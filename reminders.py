"""Daily reminders & motivational scheduler for Miyako Desktop Pet."""

from __future__ import annotations

import json
import os
import random
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal

from paths import DATA_DIR

REMINDERS_FILE = DATA_DIR / "reminders.json"

INTERVAL_CHOICES = [20, 30, 40, 45, 60, 75, 90, 120]

DEFAULT_REMINDERS: list[dict[str, Any]] = [
    {
        "id": "water",
        "kind": "interval",
        "emoji": "💧",
        "title": "Попить воды",
        "enabled": True,
        "interval_min": 45,
        "active_start": "08:00",
        "active_end": "23:00",
        "anim": "sit_look",
        "emote": "water",
        "important": False,
        "custom": False,
        "messages": [
            "Сделай пару глотков водички! 💧",
            "Время попить воды — организм скажет мурр!",
            "Хватит сухариться — налей стакан воды 💧",
            "Мияко проверила миску — а ты попил воды?",
        ],
    },
    {
        "id": "eyes",
        "kind": "interval",
        "emoji": "👀",
        "title": "Отвлечься / глаза",
        "enabled": True,
        "interval_min": 40,
        "active_start": "08:00",
        "active_end": "23:00",
        "anim": "groom",
        "emote": "dots",
        "important": False,
        "custom": False,
        "messages": [
            "Посмотри в окно 20 секунд — дай глазам отдых 👀",
            "Моргни почаще и отвлекись от экрана на минутку!",
            "Микро-пауза! Оторви взгляд от монитора 🐾",
        ],
    },
    {
        "id": "walk",
        "kind": "interval",
        "emoji": "🚶",
        "title": "Встать и пройтись",
        "enabled": True,
        "interval_min": 60,
        "active_start": "08:00",
        "active_end": "23:00",
        "anim": "stretch",
        "emote": "paw",
        "important": False,
        "custom": False,
        "messages": [
            "Встань, потянись как котик и пройдись 2 минутки! 🐾",
            "Пора размять спинку и плечи — выпрямись!",
            "Прогуляйся до кухни и обратно — кровь разгони!",
        ],
    },
    {
        "id": "study",
        "kind": "interval",
        "emoji": "📚",
        "title": "Позаниматься",
        "enabled": True,
        "interval_min": 120,
        "active_start": "09:00",
        "active_end": "22:30",
        "anim": "play_pounce",
        "emote": "fire",
        "important": False,
        "custom": False,
        "messages": [
            "Мини-рывок на учёбу или спорт! Даже 15 минут круто 🔥",
            "Время чуть-чуть позаниматься — маленькие шаги решают!",
            "Пора прокачать скилл или сделать разминку 💪",
        ],
    },
    {
        "id": "motivation",
        "kind": "interval",
        "emoji": "✨",
        "title": "Мотивация",
        "enabled": True,
        "interval_min": 75,
        "active_start": "08:00",
        "active_end": "23:00",
        "anim": "pet_happy",
        "emote": "heart",
        "emotes_pool": ["heart", "star", "ok", "hearts"],
        "important": False,
        "custom": False,
        "messages": [
            "У тебя отлично получается — шаг за шагом! ✨",
            "Не гонись за идеалом, сделай хотя бы на шаг лучше 💪",
            "Я верю в тебя! Мурр~ всё получится 💛",
            "Сделай одну маленькую задачу — дальше легче!",
            "Ты уже проделал большую работу, не забывай хвалить себя!",
            "Фокус на главном — остальное подождёт 🐾",
            "Сложное становится простым, если начать прямо сейчас ✨",
            "Мияко гордится тобой! Держим темп 💛",
        ],
    },
    {
        "id": "school_morning",
        "kind": "daily",
        "emoji": "🎒",
        "title": "Сын в школу (утро)",
        "enabled": True,
        "time": "07:50",
        "weekdays_only": True,
        "anim": "sit_look",
        "emote": "clock",
        "important": True,
        "custom": False,
        "messages": [
            "🎒 Скоро везти сына в школу! Проверь рюкзак и сменку 🐾",
        ],
    },
    {
        "id": "school_pickup",
        "kind": "daily",
        "emoji": "🎒",
        "title": "Сын в школе / забрать",
        "enabled": True,
        "time": "13:30",
        "weekdays_only": True,
        "anim": "celebrate",
        "emote": "exclaim",
        "important": True,
        "custom": False,
        "messages": [
            "🎒 Напоминание про сына в школе! Пора проверить или забрать 💛",
        ],
    },
    {
        "id": "lunch",
        "kind": "daily",
        "emoji": "🍱",
        "title": "Обед",
        "enabled": True,
        "time": "13:00",
        "weekdays_only": False,
        "anim": "sit_look",
        "emote": "food",
        "important": True,
        "custom": False,
        "messages": [
            "🍱 Пора обедать! Отложи клавиатуру и поешь нормально 💛",
            "Обеденный перерыв! Мияко следит, чтобы ты поел 🐾",
        ],
    },
    {
        "id": "work_soon",
        "kind": "daily",
        "emoji": "⏰",
        "title": "Скоро конец работы",
        "enabled": True,
        "time": "18:45",
        "weekdays_only": True,
        "anim": "sit_look",
        "emote": "clock",
        "important": True,
        "custom": False,
        "messages": [
            "⏰ Через 15 минут конец рабочего дня — закругляй задачи!",
        ],
    },
    {
        "id": "work_end",
        "kind": "daily",
        "emoji": "🏁",
        "title": "Закончить работу",
        "enabled": True,
        "time": "19:00",
        "weekdays_only": True,
        "anim": "celebrate",
        "emote": "ok",
        "important": True,
        "custom": False,
        "messages": [
            "🏁 Пора заканчивать работу! Отдыхай — время семьи и уюта 💛",
        ],
    },
]


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _parse_hhmm(val: str) -> tuple[int, int] | None:
    parts = val.strip().split(":")
    if len(parts) != 2:
        return None
    try:
        hh, mm = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if 0 <= hh <= 23 and 0 <= mm <= 59:
        return hh, mm
    return None


def _in_active_window(now: datetime, start_s: str, end_s: str) -> bool:
    s = _parse_hhmm(start_s) or (8, 0)
    e = _parse_hhmm(end_s) or (23, 0)
    cur_m = now.hour * 60 + now.minute
    sm = s[0] * 60 + s[1]
    em = e[0] * 60 + e[1]
    if sm <= em:
        return sm <= cur_m <= em
    return cur_m >= sm or cur_m <= em


def load_reminders(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or REMINDERS_FILE
    if not target.exists():
        data = [dict(r, messages=list(r["messages"])) for r in DEFAULT_REMINDERS]
        save_reminders(data, target)
        return data
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(raw, list) and raw:
            return raw
    except (OSError, json.JSONDecodeError):
        pass
    data = [dict(r, messages=list(r["messages"])) for r in DEFAULT_REMINDERS]
    save_reminders(data, target)
    return data


def save_reminders(items: list[dict[str, Any]], path: Path | None = None) -> None:
    _atomic_write_json(path or REMINDERS_FILE, items)


def make_custom_reminder(title: str, spec: str) -> dict[str, Any] | None:
    """Create a custom reminder from title + spec ('16:00' for daily, '50' or '50м' for interval)."""
    t = title.strip()
    sp = spec.strip().lower().replace("мин", "").replace("м", "").replace("m", "").strip()
    if not t:
        return None
    if _parse_hhmm(sp) is not None:
        hh, mm = _parse_hhmm(sp)  # type: ignore[misc]
        return {
            "id": f"custom_{uuid.uuid4().hex[:8]}",
            "kind": "daily",
            "emoji": "🔔",
            "title": t,
            "enabled": True,
            "time": f"{hh:02d}:{mm:02d}",
            "weekdays_only": False,
            "anim": "sit_look",
            "emote": "clock",
            "important": True,
            "custom": True,
            "messages": [f"🔔 {t}"],
        }
    try:
        mins = int(sp)
    except ValueError:
        return None
    mins = max(5, min(360, mins))
    return {
        "id": f"custom_{uuid.uuid4().hex[:8]}",
        "kind": "interval",
        "emoji": "🔔",
        "title": t,
        "enabled": True,
        "interval_min": mins,
        "active_start": "08:00",
        "active_end": "23:00",
        "anim": "sit_look",
        "emote": "exclaim",
        "important": False,
        "custom": True,
        "messages": [f"🔔 {t}"],
    }


def build_payload(rem: dict[str, Any]) -> dict[str, Any]:
    msgs = rem.get("messages") or [rem.get("title", "Напоминание")]
    msg = random.choice(msgs)
    emotes_pool = rem.get("emotes_pool")
    emote = random.choice(emotes_pool) if emotes_pool else rem.get("emote", "exclaim")
    return {
        "id": rem.get("id", ""),
        "title": rem.get("title", ""),
        "emoji": rem.get("emoji", "🔔"),
        "message": msg,
        "anim": rem.get("anim", "sit_look"),
        "emote": emote,
        "important": bool(rem.get("important", False)),
        "kind": rem.get("kind", "interval"),
    }


class ReminderScheduler(QObject):
    """Checks interval & daily reminders every 15s with anti-spam cooldown and snooze."""

    reminder_triggered = Signal(dict)

    def __init__(
        self,
        reminders: list[dict[str, Any]] | None = None,
        parent: QObject | None = None,
        now_fn=None,
    ) -> None:
        super().__init__(parent)
        self._now_fn = now_fn or datetime.now
        self.reminders: list[dict[str, Any]] = reminders if reminders is not None else load_reminders()
        self._last_interval_fired: dict[str, datetime] = {}
        self._last_any_interval: datetime | None = None
        self._fired_daily_date: dict[str, str] = {}
        self._snooze_until: datetime | None = None

        self._init_stagger(self._now_fn())

        self._timer = QTimer(self)
        self._timer.setInterval(15_000)
        self._timer.timeout.connect(self._on_tick)

    def start(self) -> None:
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def _init_stagger(self, now: datetime) -> None:
        """Stagger first interval triggers across 12..32 min so startup never spams all 5."""
        staggers = [12, 16, 21, 26, 31]
        idx = 0
        for rem in self.reminders:
            if rem.get("kind") == "interval":
                iv = max(5, int(rem.get("interval_min", 60)))
                wait = min(iv, staggers[idx % len(staggers)])
                idx += 1
                self._last_interval_fired[rem["id"]] = now - timedelta(minutes=iv - wait)

    def set_reminders(self, reminders: list[dict[str, Any]]) -> None:
        self.reminders = reminders
        save_reminders(reminders)
        now = self._now_fn()
        for rem in self.reminders:
            if rem.get("kind") == "interval" and rem["id"] not in self._last_interval_fired:
                self._last_interval_fired[rem["id"]] = now

    def snooze(self, minutes: int = 60) -> None:
        self._snooze_until = self._now_fn() + timedelta(minutes=minutes)

    def clear_snooze(self) -> None:
        self._snooze_until = None

    def is_snoozed(self, now: datetime | None = None) -> bool:
        t = now or self._now_fn()
        return self._snooze_until is not None and t < self._snooze_until

    def pick_motivation(self) -> dict[str, Any]:
        for rem in self.reminders:
            if rem.get("id") == "motivation":
                return build_payload(rem)
        for rem in DEFAULT_REMINDERS:
            if rem["id"] == "motivation":
                return build_payload(rem)
        return build_payload({"title": "Мотивация", "messages": ["Всё получится! 💛"], "anim": "pet_happy", "emote": "heart"})

    def _on_tick(self) -> None:
        self.check_now(self._now_fn())

    def check_now(self, now: datetime | None = None) -> list[dict[str, Any]]:
        t = now or self._now_fn()
        if self.is_snoozed(t):
            return []

        fired: list[dict[str, Any]] = []
        today_str = t.strftime("%Y-%m-%d")
        is_weekday = t.weekday() < 5

        # 1. Daily exact-time reminders (always prioritized over interval cooldown!)
        for rem in self.reminders:
            if not rem.get("enabled", True) or rem.get("kind") != "daily":
                continue
            if rem.get("weekdays_only", False) and not is_weekday:
                continue
            hm = _parse_hhmm(str(rem.get("time", "")))
            if hm is None:
                continue
            if t.hour == hm[0] and t.minute == hm[1]:
                rid = rem["id"]
                if self._fired_daily_date.get(rid) != today_str:
                    self._fired_daily_date[rid] = today_str
                    payload = build_payload(rem)
                    fired.append(payload)
                    self.reminder_triggered.emit(payload)

        # 2. Interval reminders (respect active window & 4-min anti-spam cooldown)
        interval_cooldown_ok = (
            self._last_any_interval is None
            or (t - self._last_any_interval) >= timedelta(minutes=4)
        )
        if interval_cooldown_ok:
            for rem in self.reminders:
                if not rem.get("enabled", True) or rem.get("kind") != "interval":
                    continue
                if not _in_active_window(t, rem.get("active_start", "08:00"), rem.get("active_end", "23:00")):
                    continue
                rid = rem["id"]
                iv_min = max(5, int(rem.get("interval_min", 60)))
                last_t = self._last_interval_fired.get(rid)
                if last_t is None or (t - last_t) >= timedelta(minutes=iv_min):
                    self._last_interval_fired[rid] = t
                    self._last_any_interval = t
                    payload = build_payload(rem)
                    fired.append(payload)
                    self.reminder_triggered.emit(payload)
                    break  # fire at most 1 interval reminder per check

        return fired
