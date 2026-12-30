"""Frameless translucent always-on-top Task Manager Widget styled after the
Nano Banana 3 UI concept with independent glass/overall opacity, 8-way resize,
ghost click-through mode, appearance drawer, filters, task CRUD, and focus timer.
"""

from __future__ import annotations

import ctypes
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSlider,
    QVBoxLayout,
    QWidget,
)

import characters
import reminders as rem_mod
import stats
import storage
import theme
from paths import ASSETS_DIR
from version import APP_VERSION

BADGE_PATH = ASSETS_DIR / "ui" / "miyako_badge.png"

TOP_PEEK_PAD = 66
SIDE_SHADOW_PAD = 10
BOT_SHADOW_PAD = 10
EDGE_MARGIN = 9

MIN_CARD_W = 286
MIN_CARD_H = 260
MAX_CARD_W = 900
MAX_CARD_H = 1000

SIZE_PRESETS = {
    "S": (326, 440),
    "M": (392, 580),
    "L": (486, 700),
}

PRIORITY_ORDER = ["high", "medium", "low"]
PRIORITY_EMOJI = {"high": "🔴", "medium": "🟡", "low": "🟢"}


def set_win32_click_through(hwnd: int, enabled: bool) -> None:
    if sys.platform != "win32" or not hwnd:
        return
    try:
        user32 = ctypes.windll.user32
        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x00080000
        WS_EX_TRANSPARENT = 0x00000020
        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_NOZORDER = 0x0004
        SWP_FRAMECHANGED = 0x0020

        get_style = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
        set_style = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
        style = get_style(hwnd, GWL_EXSTYLE)
        if enabled:
            new_style = style | WS_EX_LAYERED | WS_EX_TRANSPARENT
        else:
            new_style = (style | WS_EX_LAYERED) & ~WS_EX_TRANSPARENT
        set_style(hwnd, GWL_EXSTYLE, new_style)
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED)
    except Exception:
        pass


class PawProgressBar(QWidget):
    """Sleek golden-amber progress bar with glowing paw indicator matching UI concept."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._value = 0.0
        self._accent = QColor("#F2B84B")
        self._track = QColor(255, 255, 255, 34)
        self.setFixedHeight(20)

    def set_progress(self, ratio: float, accent_hex: str = "#F2B84B") -> None:
        self._value = max(0.0, min(1.0, ratio))
        self._accent = QColor(accent_hex)
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        track_h = 6
        cy = h / 2.0
        pad_x = 6
        usable_w = max(10, w - pad_x * 2)

        # Track
        p.setPen(Qt.NoPen)
        p.setBrush(self._track)
        p.drawRoundedRect(pad_x, int(cy - track_h / 2), usable_w, track_h, 3, 3)

        # Fill
        fill_w = int(usable_w * self._value)
        if fill_w > 0:
            grad = QLinearGradient(pad_x, cy, pad_x + fill_w, cy)
            c_start = QColor(self._accent)
            c_start.setAlpha(210)
            grad.setColorAt(0.0, c_start)
            grad.setColorAt(1.0, self._accent.lighter(115))
            p.setBrush(grad)
            p.drawRoundedRect(pad_x, int(cy - track_h / 2), fill_w, track_h, 3, 3)

        # Cute paw tip at end of progress
        px = pad_x + fill_w
        glow = QColor(self._accent)
        glow.setAlpha(72)
        p.setBrush(glow)
        p.drawEllipse(QPoint(int(px), int(cy)), 9, 9)

        p.setBrush(self._accent.lighter(110))
        p.drawEllipse(QPoint(int(px), int(cy + 1.5)), 4, 3.2)
        for dx, dy in [(-4.2, -3.2), (-1.4, -4.6), (1.4, -4.6), (4.2, -3.2)]:
            p.drawEllipse(QPoint(int(px + dx), int(cy + dy)), 1.6, 1.8)


class MiniFillBar(QWidget):
    """Compact horizontal fill bar for category breakdown inside summary drawer."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ratio = 0.0
        self._accent = QColor("#F2B84B")
        self._track = QColor(255, 255, 255, 30)
        self.setFixedHeight(7)

    def set_value(self, ratio: float, accent_hex: str) -> None:
        self._ratio = max(0.0, min(1.0, ratio))
        self._accent = QColor(accent_hex)
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(Qt.NoPen)
        p.setBrush(self._track)
        p.drawRoundedRect(0, 0, w, h, 3, 3)
        if self._ratio > 0:
            fw = max(6, int(w * self._ratio))
            p.setBrush(self._accent)
            p.drawRoundedRect(0, 0, min(w, fw), h, 3, 3)


class YearMiniBarChart(QWidget):
    """12-month rounded bar chart; clicking a month opens its monthly summary."""

    month_clicked = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._rows: list[dict[str, Any]] = []
        self._accent = QColor("#F2B84B")
        self._text = QColor("#F5F1E8")
        self._muted = QColor("#A9A49A")
        self._track = QColor(255, 255, 255, 24)
        self.setFixedHeight(86)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Нажми на столбец месяца, чтобы открыть его итоги")

    def set_data(self, by_month: list[dict[str, Any]], theme_dict: dict[str, Any]) -> None:
        self._rows = list(by_month)
        self._accent = QColor(theme_dict["accent"])
        self._text = QColor(theme_dict["text"])
        self._muted = QColor(theme_dict["text_muted"])
        self.update()

    def _bar_slot(self, month_idx: int) -> QRect:
        # month_idx: 0..11
        pad_x = 4
        usable_w = max(12, self.width() - pad_x * 2)
        slot_w = usable_w / 12.0
        x = int(pad_x + month_idx * slot_w)
        return QRect(x, 0, max(1, int(slot_w)), self.height())

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._rows:
            x = event.position().x() - 4
            usable_w = max(12.0, float(self.width() - 8))
            idx = int(x / (usable_w / 12.0))
            if 0 <= idx < 12:
                self.month_clicked.emit(idx + 1)
                event.accept()
                return
        super().mousePressEvent(event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self._rows:
            return
        max_val = max((int(r.get("completed", 0)) for r in self._rows), default=0)
        max_val = max(1, max_val)

        top_y = 18
        bottom_y = self.height() - 18
        max_bar_h = max(12, bottom_y - top_y)

        font_cnt = QFont("Segoe UI", 8)
        font_cnt.setBold(True)
        font_lbl = QFont("Segoe UI", 8)
        font_lbl.setBold(True)

        for i, row in enumerate(self._rows[:12]):
            slot = self._bar_slot(i)
            bw = max(8, min(18, slot.width() - 6))
            bx = slot.x() + (slot.width() - bw) // 2
            val = int(row.get("completed", 0))

            # Subtle background track
            p.setPen(Qt.NoPen)
            p.setBrush(self._track)
            p.drawRoundedRect(bx, top_y, bw, max_bar_h, 3, 3)

            if val > 0:
                bh = max(6, int(max_bar_h * (val / max_val)))
                by = bottom_y - bh
                col = QColor(self._accent)
                if val == max_val:
                    col = col.lighter(112)
                p.setBrush(col)
                p.drawRoundedRect(bx, by, bw, bh, 3, 3)
                p.setPen(self._text)
                p.setFont(font_cnt)
                p.drawText(QRect(slot.x() - 2, max(0, by - 15), slot.width() + 4, 14), Qt.AlignCenter, str(val))

            p.setPen(self._muted if val == 0 else self._text)
            p.setFont(font_lbl)
            p.drawText(QRect(slot.x(), bottom_y + 2, slot.width(), 15), Qt.AlignCenter, str(row.get("letter", "")))


class TaskRowWidget(QFrame):
    """Single task row card with checkbox, inline edit, priority pill, reorder, delete."""

    toggled = Signal(str, bool)
    edited = Signal(str, str)
    deleted = Signal(str)
    priority_cycled = Signal(str)
    moved = Signal(str, int)  # delta -1 / +1

    def __init__(self, task: dict[str, Any], theme_dict: dict[str, Any], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.task_id = task["id"]
        self.task = task
        self.setObjectName("taskCard")
        self.setProperty("done", "true" if task.get("done") else "false")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(9, 7, 7, 7)
        layout.setSpacing(7)

        self.chk_btn = QPushButton("✓" if task.get("done") else "")
        self.chk_btn.setObjectName("checkBtn")
        self.chk_btn.setCheckable(True)
        self.chk_btn.setChecked(bool(task.get("done")))
        self.chk_btn.setFixedSize(20, 20)
        self.chk_btn.setCursor(Qt.PointingHandCursor)
        self.chk_btn.clicked.connect(self._on_toggle)
        layout.addWidget(self.chk_btn)

        text_col = QVBoxLayout()
        text_col.setSpacing(1)
        text_col.setContentsMargins(0, 0, 0, 0)

        self.lbl_title = QLabel(task.get("title", ""))
        self.lbl_title.setWordWrap(True)
        self.lbl_title.setCursor(Qt.IBeamCursor)
        font = self.lbl_title.font()
        font.setPointSizeF(9.5)
        font.setStrikeOut(bool(task.get("done")))
        self.lbl_title.setFont(font)
        col = theme_dict["text_done"] if task.get("done") else theme_dict["text"]
        self.lbl_title.setStyleSheet(f"color: {col}; background: transparent;")
        self.lbl_title.installEventFilter(self)
        text_col.addWidget(self.lbl_title)

        self.edit_input = QLineEdit(task.get("title", ""))
        self.edit_input.hide()
        self.edit_input.returnPressed.connect(self._commit_edit)
        self.edit_input.editingFinished.connect(self._commit_edit)
        text_col.addWidget(self.edit_input)

        meta_parts = [task.get("category", "Работа")]
        if task.get("note"):
            meta_parts.append(task["note"])
        self.lbl_meta = QLabel(" • ".join(meta_parts))
        self.lbl_meta.setStyleSheet(
            f"color: {theme_dict['text_muted']}; font-size: 9.5px; background: transparent;"
        )
        text_col.addWidget(self.lbl_meta)
        layout.addLayout(text_col, 1)

        # Priority pill (clickable to cycle high -> medium -> low)
        prio = task.get("priority", "medium")
        if task.get("done"):
            p_text, p_fg, p_bg = "Готово", theme_dict["low"], theme_dict["low_bg"]
        else:
            p_text = storage.PRIORITY_LABELS.get(prio, "Сред.")
            p_fg = theme_dict.get(prio, theme_dict["medium"])
            p_bg = theme_dict.get(f"{prio}_bg", theme_dict["medium_bg"])
        self.prio_btn = QPushButton(p_text)
        self.prio_btn.setCursor(Qt.PointingHandCursor)
        self.prio_btn.setToolTip("Нажми, чтобы сменить приоритет")
        self.prio_btn.setStyleSheet(
            f"QPushButton {{ color: {p_fg}; background: {p_bg}; border: 1px solid {p_fg}; "
            f"border-radius: 7px; font-size: 9.5px; font-weight: 700; padding: 2px 7px; }}"
            f"QPushButton:hover {{ border-width: 1.5px; }}"
        )
        self.prio_btn.clicked.connect(lambda: self.priority_cycled.emit(self.task_id))
        layout.addWidget(self.prio_btn)

        # Compact move & delete buttons
        actions_col = QHBoxLayout()
        actions_col.setSpacing(1)
        actions_col.setContentsMargins(0, 0, 0, 0)

        btn_up = QPushButton("▲")
        btn_up.setObjectName("miniActionBtn")
        btn_up.setFixedSize(16, 18)
        btn_up.setToolTip("Выше")
        btn_up.clicked.connect(lambda: self.moved.emit(self.task_id, -1))
        actions_col.addWidget(btn_up)

        btn_dn = QPushButton("▼")
        btn_dn.setObjectName("miniActionBtn")
        btn_dn.setFixedSize(16, 18)
        btn_dn.setToolTip("Ниже")
        btn_dn.clicked.connect(lambda: self.moved.emit(self.task_id, 1))
        actions_col.addWidget(btn_dn)

        btn_del = QPushButton("×")
        btn_del.setObjectName("miniActionBtn")
        btn_del.setFixedSize(18, 18)
        btn_del.setToolTip("Удалить задачу")
        btn_del.setStyleSheet(
            "QPushButton { font-size: 14px; font-weight: 700; color: #9E9890; border: none; background: transparent; }"
            "QPushButton:hover { color: #E06C75; }"
        )
        btn_del.clicked.connect(lambda: self.deleted.emit(self.task_id))
        actions_col.addWidget(btn_del)
        layout.addLayout(actions_col)

    def _on_toggle(self) -> None:
        checked = self.chk_btn.isChecked()
        self.chk_btn.setText("✓" if checked else "")
        self.toggled.emit(self.task_id, checked)

    def eventFilter(self, obj, event) -> bool:
        if obj is self.lbl_title and event.type() == QEvent.MouseButtonDblClick:
            self.lbl_title.hide()
            self.edit_input.setText(self.task.get("title", ""))
            self.edit_input.show()
            self.edit_input.setFocus()
            self.edit_input.selectAll()
            return True
        return super().eventFilter(obj, event)

    def _commit_edit(self) -> None:
        if not self.edit_input.isVisible():
            return
        new_text = self.edit_input.text().strip()
        self.edit_input.hide()
        self.lbl_title.show()
        if new_text and new_text != self.task.get("title", ""):
            self.edited.emit(self.task_id, new_text)


class TaskWidgetWindow(QWidget):
    """Main floating frosted-glass Task Manager widget with peeking Miyako emblem."""

    task_completed = Signal(str)
    task_added = Signal(str)
    geometry_changed = Signal(QRect)
    pet_settings_changed = Signal(dict)
    summon_pet_requested = Signal()
    focus_started = Signal(int)
    focus_completed = Signal()
    reminders_updated = Signal(list)
    test_reminder_requested = Signal(dict)
    snooze_reminders_requested = Signal(bool)
    tray_reminders_changed = Signal(bool)
    check_updates_requested = Signal()
    install_update_requested = Signal(dict)
    character_selected = Signal(str)
    summary_exported = Signal(str)
    hide_requested = Signal()
    quit_requested = Signal()

    def __init__(
        self,
        settings: dict[str, Any],
        tasks: list[dict[str, Any]],
        reminders: list[dict[str, Any]] | None = None,
        history: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(None)
        self.settings = settings
        self.tasks = tasks
        self.history: dict[str, Any] = history if history is not None else storage.sync_history_from_tasks(self.tasks)
        self.reminders: list[dict[str, Any]] = reminders if reminders is not None else rem_mod.load_reminders()
        self.ghost_mode = False
        self._allow_close = False
        self._pre_drawer_height: int | None = None
        self._pending_update: dict[str, Any] | None = None
        self._new_priority = "medium"
        now = datetime.now()
        self._summary_mode = "month"  # "month" | "year"
        self._summary_year = now.year
        self._summary_month = now.month

        # Resize/drag state
        self._dragging = False
        self._drag_offset = QPoint()
        self._resize_dir: str | None = None
        self._resize_start_global = QPoint()
        self._resize_start_geom = QRect()

        # Focus timer state
        self._focus_total_sec = int(self.settings.get("focus_minutes", 25)) * 60
        self._focus_left_sec = self._focus_total_sec
        self._focus_running = False
        self._focus_timer = QTimer(self)
        self._focus_timer.setInterval(1000)
        self._focus_timer.timeout.connect(self._on_focus_tick)

        self.setWindowTitle("Мияко • Задачи")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self._apply_window_flags(initial=True)
        self._build_ui()
        self._apply_theme_and_opacity()
        self._apply_initial_geometry()
        self._refresh_task_list()
        self._update_focus_label()

    def _apply_window_flags(self, initial: bool = False) -> None:
        flags = Qt.FramelessWindowHint | Qt.Tool
        if self.settings.get("always_on_top", True):
            flags |= Qt.WindowStaysOnTopHint
        was_visible = self.isVisible()
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        if not initial and was_visible:
            self.show()
            if self.ghost_mode:
                set_win32_click_through(int(self.winId()), True)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(SIDE_SHADOW_PAD, TOP_PEEK_PAD, SIDE_SHADOW_PAD, BOT_SHADOW_PAD)
        outer.setSpacing(0)

        self.card = QFrame(self)
        self.card.setObjectName("card")
        self.card.setMouseTracking(True)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(242, 184, 75, 58))
        self.card.setGraphicsEffect(shadow)
        self._card_shadow = shadow
        outer.addWidget(self.card)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(14, 22, 14, 12)
        card_layout.setSpacing(8)

        # --- Header ---
        hdr = QHBoxLayout()
        hdr.setSpacing(6)

        self.paw_icon = QLabel("🐾")
        self.paw_icon.setStyleSheet("font-size: 16px;")
        hdr.addWidget(self.paw_icon)

        self.title_lbl = QLabel("Мияко • Задачи")
        self.title_lbl.setObjectName("titleLabel")
        hdr.addWidget(self.title_lbl)

        self.ghost_lbl = QLabel("СКВОЗНОЙ")
        self.ghost_lbl.setObjectName("ghostBadge")
        self.ghost_lbl.hide()
        hdr.addWidget(self.ghost_lbl)

        hdr.addStretch(1)

        self.btn_pin = self._make_icon_btn("📌", "Всегда поверх окон", checkable=True)
        self.btn_pin.setChecked(bool(self.settings.get("always_on_top", True)))
        self.btn_pin.clicked.connect(self._toggle_pin)
        hdr.addWidget(self.btn_pin)

        self.btn_summary = self._make_icon_btn("📊", "Месячные и годовые итоги по задачам", checkable=True)
        self.btn_summary.clicked.connect(self._toggle_summary_drawer)
        hdr.addWidget(self.btn_summary)

        self.btn_reminders = self._make_icon_btn("🔔", "Напоминания Мияко: вода, школа, обед, работа, мотивация", checkable=True)
        self.btn_reminders.clicked.connect(self._toggle_reminders_drawer)
        hdr.addWidget(self.btn_reminders)

        self.btn_settings = self._make_icon_btn("⚙", "Прозрачность, размер, тема и котик", checkable=True)
        self.btn_settings.setChecked(bool(self.settings.get("show_settings_drawer", False)))
        self.btn_settings.clicked.connect(self._toggle_settings_drawer)
        hdr.addWidget(self.btn_settings)

        self.btn_collapse = self._make_icon_btn("—", "Свернуть в полоску", checkable=True)
        self.btn_collapse.setChecked(bool(self.settings.get("collapsed", False)))
        self.btn_collapse.clicked.connect(self._toggle_collapse)
        hdr.addWidget(self.btn_collapse)

        self.btn_hide = self._make_icon_btn("×", "Скрыть в трей")
        self.btn_hide.clicked.connect(self.hide_requested.emit)
        hdr.addWidget(self.btn_hide)

        card_layout.addLayout(hdr)

        # --- Update Banner (hidden until new GitHub release found) ---
        self.update_banner = QFrame(self.card)
        self.update_banner.setObjectName("updateBanner")
        ub_row = QHBoxLayout(self.update_banner)
        ub_row.setContentsMargins(8, 5, 6, 5)
        ub_row.setSpacing(6)
        self.lbl_update_banner = QLabel("✨ Доступно обновление")
        self.lbl_update_banner.setStyleSheet("font-size: 11px; font-weight: 700;")
        ub_row.addWidget(self.lbl_update_banner, 1)
        self.btn_do_update = QPushButton("Обновить")
        self.btn_do_update.setObjectName("accentBtn")
        self.btn_do_update.setCursor(Qt.PointingHandCursor)
        self.btn_do_update.clicked.connect(self._on_install_update_clicked)
        ub_row.addWidget(self.btn_do_update)
        btn_ub_close = QPushButton("×")
        btn_ub_close.setObjectName("miniActionBtn")
        btn_ub_close.setFixedSize(20, 20)
        btn_ub_close.clicked.connect(self.update_banner.hide)
        ub_row.addWidget(btn_ub_close)
        self.update_banner.hide()
        card_layout.addWidget(self.update_banner)

        # --- Progress Bar ---
        prog_row = QHBoxLayout()
        prog_row.setSpacing(6)
        self.lbl_prog = QLabel("0% выполнено")
        self.lbl_prog.setObjectName("mutedLabel")
        prog_row.addWidget(self.lbl_prog)
        prog_row.addStretch(1)
        self.lbl_counts = QLabel("0 / 0")
        self.lbl_counts.setObjectName("mutedLabel")
        prog_row.addWidget(self.lbl_counts)
        card_layout.addLayout(prog_row)

        self.progress_bar = PawProgressBar(self.card)
        card_layout.addWidget(self.progress_bar)

        # --- Body container (hidden in compact collapse mode) ---
        self.body = QWidget(self.card)
        body_layout = QVBoxLayout(self.body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(8)

        # Filter tabs
        tabs_frame = QFrame()
        tabs_frame.setObjectName("tabsWrap")
        tabs_row = QHBoxLayout(tabs_frame)
        tabs_row.setContentsMargins(3, 3, 3, 3)
        tabs_row.setSpacing(2)
        self._filter_group = QButtonGroup(self)
        self._filter_group.setExclusive(True)
        self._filter_buttons: dict[str, QPushButton] = {}
        active_filter = self.settings.get("active_filter", "all")
        for key, label in [("all", "Все"), ("active", "Активные"), ("high", "Важные"), ("done", "Готово")]:
            b = QPushButton(label)
            b.setObjectName("tabBtn")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setChecked(key == active_filter)
            b.clicked.connect(lambda _=False, k=key: self._set_filter(k))
            self._filter_group.addButton(b)
            self._filter_buttons[key] = b
            tabs_row.addWidget(b, 1)
        body_layout.addWidget(tabs_frame)

        # Quick add row
        add_row = QHBoxLayout()
        add_row.setSpacing(5)
        self.input_task = QLineEdit()
        self.input_task.setPlaceholderText("Новая задача… (Enter)")
        self.input_task.returnPressed.connect(self._add_task_from_input)
        add_row.addWidget(self.input_task, 1)

        self.btn_new_prio = QPushButton(PRIORITY_EMOJI[self._new_priority])
        self.btn_new_prio.setObjectName("iconBtn")
        self.btn_new_prio.setFixedSize(28, 28)
        self.btn_new_prio.setToolTip("Приоритет: Средний (клик для смены)")
        self.btn_new_prio.clicked.connect(self._cycle_new_priority)
        add_row.addWidget(self.btn_new_prio)

        self.combo_cat = QComboBox()
        self.combo_cat.addItems(storage.CATEGORIES)
        self.combo_cat.setFixedWidth(92)
        add_row.addWidget(self.combo_cat)

        self.btn_add = QPushButton("+")
        self.btn_add.setObjectName("addBtn")
        self.btn_add.setFixedSize(30, 28)
        self.btn_add.setCursor(Qt.PointingHandCursor)
        self.btn_add.clicked.connect(self._add_task_from_input)
        add_row.addWidget(self.btn_add)
        body_layout.addLayout(add_row)

        # Task list
        self.task_list = QListWidget()
        self.task_list.setObjectName("taskList")
        self.task_list.setSpacing(2)
        self.task_list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.task_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.task_list.setDragDropMode(QAbstractItemView.InternalMove)
        self.task_list.setDefaultDropAction(Qt.MoveAction)
        self.task_list.model().rowsMoved.connect(self._on_rows_reordered)
        body_layout.addWidget(self.task_list, 1)

        # Collapsible Appearance & Pet Drawer
        self.drawer = self._build_settings_drawer()
        self.drawer.setVisible(bool(self.settings.get("show_settings_drawer", False)))
        body_layout.addWidget(self.drawer)

        # Collapsible Reminders Drawer
        self.reminders_drawer = self._build_reminders_drawer()
        self.reminders_drawer.setVisible(False)
        body_layout.addWidget(self.reminders_drawer)

        # Collapsible Monthly / Yearly Summaries Drawer
        self.summary_drawer = self._build_summary_drawer()
        self.summary_drawer.setVisible(False)
        body_layout.addWidget(self.summary_drawer)

        card_layout.addWidget(self.body, 1)

        # --- Footer: Mini Focus Timer + Resize Grip ---
        footer = QFrame()
        footer.setObjectName("footerBar")
        f_row = QHBoxLayout(footer)
        f_row.setContentsMargins(8, 5, 6, 5)
        f_row.setSpacing(6)

        self.btn_timer_toggle = QPushButton("▶")
        self.btn_timer_toggle.setObjectName("accentBtn")
        self.btn_timer_toggle.setFixedSize(28, 24)
        self.btn_timer_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_timer_toggle.setToolTip("Старт / Пауза фокус-таймера")
        self.btn_timer_toggle.clicked.connect(self._toggle_focus_timer)
        f_row.addWidget(self.btn_timer_toggle)

        self.lbl_timer = QLabel("Фокус • 25:00")
        self.lbl_timer.setObjectName("timerLabel")
        f_row.addWidget(self.lbl_timer)

        f_row.addStretch(1)

        for mins in (25, 45, 10):
            mb = QPushButton(f"{mins}")
            mb.setObjectName("miniActionBtn")
            mb.setToolTip(f"{mins} мин")
            mb.setFixedSize(24, 22)
            mb.clicked.connect(lambda _=False, m=mins: self._set_focus_minutes(m))
            f_row.addWidget(mb)

        btn_reset = QPushButton("↺")
        btn_reset.setObjectName("miniActionBtn")
        btn_reset.setToolTip("Сбросить таймер")
        btn_reset.setFixedSize(22, 22)
        btn_reset.clicked.connect(self._reset_focus_timer)
        f_row.addWidget(btn_reset)

        self.size_grip = QSizeGrip(self.card)
        self.size_grip.setFixedSize(14, 14)
        self.size_grip.setToolTip("Потяни для изменения размера")
        f_row.addWidget(self.size_grip, 0, Qt.AlignBottom | Qt.AlignRight)

        card_layout.addWidget(footer)

        # Peeking Miyako badge floating right over the top border of the card!
        self.peeking_badge = QLabel(self)
        self.peeking_badge.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.peeking_badge.setScaledContents(True)
        init_char = characters.get_character(self.settings.get("pet_character", "miyako"))
        init_badge = init_char["badge"] if init_char["badge"].exists() else BADGE_PATH
        if init_badge.exists():
            pm = QPixmap(str(init_badge))
            self.peeking_badge.setPixmap(pm)
            bsz = 82 if init_char["id"] == "miyako_newyear" else 76
            self.peeking_badge.setFixedSize(bsz, bsz)
        else:
            self.peeking_badge.hide()

        self.body.setVisible(not bool(self.settings.get("collapsed", False)))

    def _build_settings_drawer(self) -> QFrame:
        drawer = QFrame()
        drawer.setObjectName("drawer")
        lay = QVBoxLayout(drawer)
        lay.setContentsMargins(9, 6, 9, 6)
        lay.setSpacing(4)

        hdr = QHBoxLayout()
        lbl = QLabel("Настройки вида и Мияко")
        lbl.setStyleSheet("font-weight: 700; font-size: 11px;")
        hdr.addWidget(lbl)
        hdr.addStretch(1)
        hint = QLabel("Ctrl+Alt+G — сквозной")
        hint.setObjectName("mutedLabel")
        hdr.addWidget(hint)
        lay.addLayout(hdr)

        # Overall opacity slider
        self.slider_overall, self.lbl_overall = self._make_slider_row(
            lay, "Прозрачность окна", 25, 100, int(round(self.settings["overall_opacity"] * 100)), "%"
        )
        self.slider_overall.valueChanged.connect(self._on_overall_opacity_changed)

        # Glass opacity slider
        self.slider_glass, self.lbl_glass = self._make_slider_row(
            lay, "Плотность стекла", 15, 98, int(round(self.settings["glass_opacity"] * 100)), "%"
        )
        self.slider_glass.valueChanged.connect(self._on_glass_opacity_changed)

        # Pet size slider
        self.slider_pet_scale, self.lbl_pet_scale = self._make_slider_row(
            lay, "Размер Мияко", 60, 180, int(round(self.settings["pet_scale"] * 100)), "%"
        )
        self.slider_pet_scale.valueChanged.connect(self._on_pet_scale_changed)

        # Size presets + Ghost button
        size_row = QHBoxLayout()
        size_row.setSpacing(4)
        s_lbl = QLabel("Размер:")
        s_lbl.setObjectName("mutedLabel")
        size_row.addWidget(s_lbl)
        for preset in ("S", "M", "L"):
            pb = QPushButton(preset)
            pb.setObjectName("pillBtn")
            pb.setFixedWidth(34)
            pb.setCursor(Qt.PointingHandCursor)
            pb.clicked.connect(lambda _=False, p=preset: self.apply_size_preset(p))
            size_row.addWidget(pb)
        size_row.addStretch(1)
        self.btn_ghost = QPushButton("Сквозной режим")
        self.btn_ghost.setObjectName("pillBtn")
        self.btn_ghost.setCursor(Qt.PointingHandCursor)
        self.btn_ghost.setToolTip("Клики проходят сквозь виджет. Выключить: трей или Ctrl+Alt+G")
        self.btn_ghost.clicked.connect(lambda: self.set_ghost_mode(not self.ghost_mode))
        size_row.addWidget(self.btn_ghost)
        lay.addLayout(size_row)

        # Theme pills
        t_row = QHBoxLayout()
        t_row.setSpacing(4)
        self._theme_btns: dict[str, QPushButton] = {}
        cur_theme = self.settings.get("theme", "cozy_dark")
        for key, td in theme.THEMES.items():
            tb = QPushButton(td["label"])
            tb.setObjectName("pillBtn")
            tb.setCheckable(True)
            tb.setChecked(key == cur_theme)
            tb.setCursor(Qt.PointingHandCursor)
            tb.clicked.connect(lambda _=False, k=key: self._set_theme(k))
            self._theme_btns[key] = tb
            t_row.addWidget(tb, 1)
        lay.addLayout(t_row)

        # Pet toggles
        checks1 = QHBoxLayout()
        self.chk_pet_visible = QCheckBox("Показывать кошку")
        self.chk_pet_visible.setChecked(bool(self.settings.get("pet_visible", True)))
        self.chk_pet_visible.toggled.connect(self._emit_pet_settings)
        checks1.addWidget(self.chk_pet_visible)

        self.chk_chase = QCheckBox("За курсором")
        self.chk_chase.setChecked(bool(self.settings.get("pet_chase_cursor", False)))
        self.chk_chase.toggled.connect(self._emit_pet_settings)
        checks1.addWidget(self.chk_chase)
        lay.addLayout(checks1)

        checks2 = QHBoxLayout()
        self.chk_bubbles = QCheckBox("Фразы")
        self.chk_bubbles.setChecked(bool(self.settings.get("pet_speech_bubbles", True)))
        self.chk_bubbles.toggled.connect(self._emit_pet_settings)
        checks2.addWidget(self.chk_bubbles)

        self.chk_all_mon = QCheckBox("Все мониторы")
        self.chk_all_mon.setChecked(self.settings.get("pet_roam_mode", "all") == "all")
        self.chk_all_mon.toggled.connect(self._emit_pet_settings)
        checks2.addWidget(self.chk_all_mon)

        self.chk_autostart = QCheckBox("Автозапуск")
        self.chk_autostart.setChecked(storage.get_autostart_enabled())
        self.chk_autostart.toggled.connect(self._on_autostart_toggled)
        checks2.addWidget(self.chk_autostart)
        lay.addLayout(checks2)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        btn_summon = QPushButton("🐾 Позвать Мияко на виджет")
        btn_summon.setObjectName("accentBtn")
        btn_summon.setCursor(Qt.PointingHandCursor)
        btn_summon.clicked.connect(self.summon_pet_requested.emit)
        btn_row.addWidget(btn_summon, 1)

        btn_clear_done = QPushButton("Очистить готовые")
        btn_clear_done.setObjectName("pillBtn")
        btn_clear_done.setCursor(Qt.PointingHandCursor)
        btn_clear_done.clicked.connect(self._clear_done_tasks)
        btn_row.addWidget(btn_clear_done)
        lay.addLayout(btn_row)

        # Character / skin selector row + 1-click New Year toggle
        char_row = QHBoxLayout()
        char_row.setSpacing(6)
        c_lbl = QLabel("Скин:")
        c_lbl.setObjectName("mutedLabel")
        char_row.addWidget(c_lbl)
        self.combo_char = QComboBox()
        cur_cid = self.settings.get("pet_character", "miyako")
        sel_idx = 0
        all_chars = characters.list_characters()
        for i, ch in enumerate(all_chars):
            self.combo_char.addItem(f"{ch['emoji']} {ch['name']}", ch["id"])
            if ch["id"] == cur_cid:
                sel_idx = i
        self.combo_char.setCurrentIndex(sel_idx)
        self.combo_char.currentIndexChanged.connect(self._on_character_combo_changed)
        char_row.addWidget(self.combo_char, 1)

        self.btn_newyear_skin = QPushButton("🎅 Новый год")
        self.btn_newyear_skin.setObjectName("pillBtn")
        self.btn_newyear_skin.setCheckable(True)
        self.btn_newyear_skin.setChecked(cur_cid == "miyako_newyear")
        self.btn_newyear_skin.setCursor(Qt.PointingHandCursor)
        self.btn_newyear_skin.setToolTip("Надеть или снять красную шапку и оленьи рожки")
        self.btn_newyear_skin.setVisible(any(ch["id"] == "miyako_newyear" for ch in all_chars))
        self.btn_newyear_skin.clicked.connect(
            lambda checked: self._apply_character_id("miyako_newyear" if checked else "miyako")
        )
        char_row.addWidget(self.btn_newyear_skin)
        lay.addLayout(char_row)

        # Version & auto-update row
        upd_row = QHBoxLayout()
        upd_row.setSpacing(6)
        self.lbl_version = QLabel(f"v{APP_VERSION}")
        self.lbl_version.setObjectName("mutedLabel")
        upd_row.addWidget(self.lbl_version)
        self.lbl_upd_status = QLabel("")
        self.lbl_upd_status.setObjectName("mutedLabel")
        upd_row.addWidget(self.lbl_upd_status, 1)
        self.btn_check_upd = QPushButton("🔄 Обновления")
        self.btn_check_upd.setObjectName("pillBtn")
        self.btn_check_upd.setCursor(Qt.PointingHandCursor)
        self.btn_check_upd.clicked.connect(self._on_check_updates_btn_clicked)
        upd_row.addWidget(self.btn_check_upd)
        lay.addLayout(upd_row)

        return drawer

    def _apply_character_id(self, char_id: str) -> None:
        self.settings["pet_character"] = char_id
        storage.save_settings(self.settings)
        self.sync_character_selection(char_id)
        self.character_selected.emit(char_id)

    def _on_character_combo_changed(self, idx: int) -> None:
        cid = self.combo_char.itemData(idx)
        if not cid:
            return
        self._apply_character_id(str(cid))

    def sync_character_selection(self, char_id: str) -> None:
        self.combo_char.blockSignals(True)
        for i in range(self.combo_char.count()):
            if self.combo_char.itemData(i) == char_id:
                self.combo_char.setCurrentIndex(i)
                break
        self.combo_char.blockSignals(False)
        if hasattr(self, "btn_newyear_skin"):
            self.btn_newyear_skin.blockSignals(True)
            self.btn_newyear_skin.setChecked(char_id == "miyako_newyear")
            self.btn_newyear_skin.blockSignals(False)
        ch = characters.get_character(char_id)
        bsz = 82 if char_id == "miyako_newyear" else 76
        self.update_peeking_badge(ch["badge"], size=bsz)

    def update_peeking_badge(self, badge_path: Path, size: int = 76) -> None:
        if badge_path.exists():
            pm = QPixmap(str(badge_path))
            if not pm.isNull():
                self.peeking_badge.setPixmap(pm)
                self.peeking_badge.setFixedSize(size, size)
                self.peeking_badge.show()
                self._position_peeking_badge()

    def show_update_available(self, info: dict[str, Any]) -> None:
        self._pending_update = info
        ver = info.get("version") or info.get("tag_name") or "?"
        self.lbl_update_banner.setText(f"✨ Доступна версия v{ver}")
        self.btn_do_update.setEnabled(True)
        self.btn_do_update.setText("Обновить")
        self.update_banner.show()
        self.lbl_upd_status.setText(f"Есть v{ver}")

    def set_update_busy(self, text: str) -> None:
        self.btn_do_update.setEnabled(False)
        self.btn_do_update.setText("…")
        self.lbl_update_banner.setText(text)
        self.update_banner.show()
        self.lbl_upd_status.setText(text)

    def set_update_progress(self, pct: int) -> None:
        self.btn_do_update.setEnabled(False)
        self.btn_do_update.setText(f"{pct}%")
        self.lbl_update_banner.setText(f"Загрузка обновления: {pct}%")
        self.update_banner.show()

    def set_update_status(self, text: str) -> None:
        self.lbl_upd_status.setText(text)
        if text:
            self.btn_do_update.setEnabled(True)
            self.btn_do_update.setText("Обновить")

    def _on_check_updates_btn_clicked(self) -> None:
        if self._pending_update:
            self.install_update_requested.emit(dict(self._pending_update))
        else:
            self.check_updates_requested.emit()

    def _on_install_update_clicked(self) -> None:
        if self._pending_update:
            self.install_update_requested.emit(dict(self._pending_update))

    def _make_slider_row(
        self, parent_layout: QVBoxLayout, label: str, lo: int, hi: int, val: int, suffix: str
    ) -> tuple[QSlider, QLabel]:
        row = QHBoxLayout()
        row.setSpacing(8)
        name_lbl = QLabel(label)
        name_lbl.setObjectName("mutedLabel")
        name_lbl.setFixedWidth(116)
        row.addWidget(name_lbl)

        slider = QSlider(Qt.Horizontal)
        slider.setRange(lo, hi)
        slider.setValue(val)
        row.addWidget(slider, 1)

        val_lbl = QLabel(f"{val}{suffix}")
        val_lbl.setFixedWidth(38)
        val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_lbl.setStyleSheet("font-size: 11px; font-weight: 600;")
        row.addWidget(val_lbl)
        parent_layout.addLayout(row)
        return slider, val_lbl

    def _make_icon_btn(self, text: str, tooltip: str, checkable: bool = False) -> QPushButton:
        b = QPushButton(text)
        b.setObjectName("iconBtn")
        b.setCheckable(checkable)
        b.setFixedSize(26, 26)
        b.setToolTip(tooltip)
        b.setCursor(Qt.PointingHandCursor)
        return b

    def _position_peeking_badge(self) -> None:
        if self.peeking_badge.pixmap().isNull():
            return
        bw = self.peeking_badge.width()
        bh = self.peeking_badge.height()
        # Sit Miyako's white paws squarely on top rim of self.card without covering header text!
        x = (self.width() - bw) // 2
        y = TOP_PEEK_PAD - bh + 18
        self.peeking_badge.move(x, max(0, y))
        self.peeking_badge.raise_()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._position_peeking_badge()
        self.geometry_changed.emit(self.card_global_rect())

    def moveEvent(self, event) -> None:
        super().moveEvent(event)
        self.geometry_changed.emit(self.card_global_rect())
        if self.isVisible():
            self.settings["widget_x"] = self.x()
            self.settings["widget_y"] = self.y()
            storage.save_settings(self.settings)

    def card_global_rect(self) -> QRect:
        """Exact visible card rectangle in global screen coordinates (for pet roof perching!)."""
        tl = self.card.mapToGlobal(QPoint(0, 0))
        return QRect(tl.x(), tl.y(), self.card.width(), self.card.height())

    def _apply_initial_geometry(self) -> None:
        screens = QGuiApplication.screens()
        prim = QGuiApplication.primaryScreen()
        avail = prim.availableGeometry() if prim else QRect(0, 0, 1920, 1032)
        if screens:
            union = QRect(screens[0].availableGeometry())
            for s in screens[1:]:
                union = union.united(s.availableGeometry())
        else:
            union = avail

        cw = int(self.settings.get("widget_width", 392))
        ch = 110 if self.settings.get("collapsed", False) else int(self.settings.get("widget_height", 580))
        if not self.settings.get("collapsed", False) and self.settings.get("show_settings_drawer", False) and ch < 700:
            ch = min(MAX_CARD_H, ch + 120)
        ww = cw + SIDE_SHADOW_PAD * 2
        wh = ch + TOP_PEEK_PAD + BOT_SHADOW_PAD

        sx = self.settings.get("widget_x")
        sy = self.settings.get("widget_y")
        if sx is None or sy is None:
            sx = avail.right() - ww - 44
            sy = avail.top() + 56
        else:
            sx = int(sx)
            sy = int(sy)
            # Keep visible against the union of ALL monitors (supports DISPLAY2 X < 0!)
            if sx < union.left() - 200 or sx > union.right() - 80:
                sx = avail.right() - ww - 44
            if sy < union.top() - 40 or sy > union.bottom() - 80:
                sy = avail.top() + 56

        self.setGeometry(sx, sy, ww, wh)
        self._position_peeking_badge()

    def reset_position(self) -> None:
        self.settings["widget_x"] = None
        self.settings["widget_y"] = None
        self.settings["collapsed"] = False
        self.btn_collapse.setChecked(False)
        self.body.setVisible(True)
        self._apply_initial_geometry()
        storage.save_settings(self.settings)

    def _apply_theme_and_opacity(self) -> None:
        t_name = self.settings.get("theme", "cozy_dark")
        t = theme.get_theme(t_name)
        g_alpha = float(self.settings.get("glass_opacity", 0.84))
        self.setStyleSheet(theme.build_stylesheet(t_name, g_alpha))
        self.setWindowOpacity(float(self.settings.get("overall_opacity", 0.96)))

        br, bg, bb = t["border_rgb"]
        self._card_shadow.setColor(QColor(br, bg, bb, 62))
        self._update_progress()

    # --- Settings Handlers ---
    def _on_overall_opacity_changed(self, value: int) -> None:
        self.lbl_overall.setText(f"{value}%")
        self.settings["overall_opacity"] = value / 100.0
        self.setWindowOpacity(self.settings["overall_opacity"])
        storage.save_settings(self.settings)

    def _on_glass_opacity_changed(self, value: int) -> None:
        self.lbl_glass.setText(f"{value}%")
        self.settings["glass_opacity"] = value / 100.0
        self._apply_theme_and_opacity()
        storage.save_settings(self.settings)

    def _on_pet_scale_changed(self, value: int) -> None:
        self.lbl_pet_scale.setText(f"{value}%")
        self.settings["pet_scale"] = value / 100.0
        storage.save_settings(self.settings)
        self._emit_pet_settings()

    def _set_theme(self, theme_name: str) -> None:
        self.settings["theme"] = theme_name
        for k, b in self._theme_btns.items():
            b.setChecked(k == theme_name)
        self._apply_theme_and_opacity()
        self._refresh_task_list()
        self._refresh_summary()
        storage.save_settings(self.settings)
        self._emit_pet_settings()

    def _toggle_pin(self) -> None:
        pinned = self.btn_pin.isChecked()
        self.settings["always_on_top"] = pinned
        storage.save_settings(self.settings)
        self._apply_window_flags(initial=False)

    def _build_reminders_drawer(self) -> QFrame:
        drawer = QFrame()
        drawer.setObjectName("drawer")
        lay = QVBoxLayout(drawer)
        lay.setContentsMargins(9, 7, 9, 7)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        lbl = QLabel("Напоминания Мияко")
        lbl.setStyleSheet("font-weight: 700; font-size: 11px;")
        hdr.addWidget(lbl)
        hdr.addStretch(1)

        self.chk_tray_rem = QCheckBox("В трее")
        self.chk_tray_rem.setChecked(bool(self.settings.get("tray_reminders", True)))
        self.chk_tray_rem.toggled.connect(self._on_tray_rem_toggled)
        hdr.addWidget(self.chk_tray_rem)

        self.btn_snooze = QPushButton("Пауза 1 ч")
        self.btn_snooze.setObjectName("pillBtn")
        self.btn_snooze.setCheckable(True)
        self.btn_snooze.setCursor(Qt.PointingHandCursor)
        self.btn_snooze.clicked.connect(lambda checked: self.snooze_reminders_requested.emit(bool(checked)))
        hdr.addWidget(self.btn_snooze)
        lay.addLayout(hdr)

        self._rem_scroll = QScrollArea()
        self._rem_scroll.setWidgetResizable(True)
        self._rem_scroll.setFrameShape(QFrame.NoFrame)
        self._rem_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._rem_scroll.setFixedHeight(210)
        self._rem_list_host = QWidget()
        self._rem_list_lay = QVBoxLayout(self._rem_list_host)
        self._rem_list_lay.setContentsMargins(0, 0, 4, 0)
        self._rem_list_lay.setSpacing(4)
        self._rem_scroll.setWidget(self._rem_list_host)
        lay.addWidget(self._rem_scroll)

        self._populate_reminders_rows()

        # Quick add custom reminder row
        add_r = QHBoxLayout()
        add_r.setSpacing(4)
        self.input_rem_title = QLineEdit()
        self.input_rem_title.setPlaceholderText("Своё напоминание…")
        add_r.addWidget(self.input_rem_title, 1)

        self.input_rem_spec = QLineEdit()
        self.input_rem_spec.setPlaceholderText("16:00 / 50м")
        self.input_rem_spec.setFixedWidth(78)
        self.input_rem_spec.returnPressed.connect(self._add_custom_reminder)
        add_r.addWidget(self.input_rem_spec)

        btn_add_rem = QPushButton("+")
        btn_add_rem.setObjectName("addBtn")
        btn_add_rem.setFixedSize(28, 26)
        btn_add_rem.setCursor(Qt.PointingHandCursor)
        btn_add_rem.clicked.connect(self._add_custom_reminder)
        add_r.addWidget(btn_add_rem)
        lay.addLayout(add_r)
        return drawer

    def _populate_reminders_rows(self) -> None:
        while self._rem_list_lay.count():
            item = self._rem_list_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        for rem in self.reminders:
            row = QHBoxLayout()
            row.setContentsMargins(2, 1, 2, 1)
            row.setSpacing(4)
            wrap = QWidget()
            wrap.setLayout(row)

            chk = QCheckBox(f"{rem.get('emoji', '🔔')} {rem.get('title', '')}")
            chk.setChecked(bool(rem.get("enabled", True)))
            chk.setStyleSheet("font-size: 10.5px;")
            rid = rem["id"]
            chk.toggled.connect(lambda checked, r_id=rid: self._on_rem_enabled(r_id, checked))
            row.addWidget(chk, 1)

            if rem.get("kind") == "daily":
                t_edit = QLineEdit(str(rem.get("time", "12:00")))
                t_edit.setFixedWidth(48)
                t_edit.setAlignment(Qt.AlignCenter)
                t_edit.setStyleSheet("padding: 2px 3px; font-size: 10.5px;")
                t_edit.editingFinished.connect(lambda e=t_edit, r_id=rid: self._on_rem_time(r_id, e.text()))
                row.addWidget(t_edit)

                wd_btn = QPushButton("Б")
                wd_btn.setObjectName("pillBtn")
                wd_btn.setCheckable(True)
                wd_btn.setChecked(bool(rem.get("weekdays_only", False)))
                wd_btn.setToolTip("Только по будням (Пн–Пт)")
                wd_btn.setFixedSize(22, 22)
                wd_btn.setStyleSheet("padding: 0px; font-size: 9.5px;")
                wd_btn.toggled.connect(lambda checked, r_id=rid: self._on_rem_weekdays(r_id, checked))
                row.addWidget(wd_btn)
            else:
                cb = QComboBox()
                choices = list(rem_mod.INTERVAL_CHOICES)
                cur_iv = int(rem.get("interval_min", 60))
                if cur_iv not in choices:
                    choices.append(cur_iv)
                    choices.sort()
                for m in choices:
                    cb.addItem(f"{m}м", m)
                cb.setCurrentIndex(choices.index(cur_iv))
                cb.setFixedWidth(64)
                cb.setStyleSheet("padding: 2px 4px; font-size: 10px;")
                cb.currentIndexChanged.connect(lambda idx, c=cb, r_id=rid: self._on_rem_interval(r_id, int(c.itemData(idx))))
                row.addWidget(cb)

            btn_test = QPushButton("▶")
            btn_test.setObjectName("miniActionBtn")
            btn_test.setFixedSize(20, 20)
            btn_test.setToolTip("Проверить сейчас")
            btn_test.clicked.connect(lambda _=False, r=rem: self.test_reminder_requested.emit(rem_mod.build_payload(r)))
            row.addWidget(btn_test)

            if rem.get("custom"):
                btn_del = QPushButton("×")
                btn_del.setObjectName("miniActionBtn")
                btn_del.setFixedSize(18, 20)
                btn_del.setToolTip("Удалить")
                btn_del.clicked.connect(lambda _=False, r_id=rid: self._delete_custom_reminder(r_id))
                row.addWidget(btn_del)

            self._rem_list_lay.addWidget(wrap)

        self._rem_list_lay.addStretch(1)

    def _on_rem_enabled(self, rid: str, checked: bool) -> None:
        for r in self.reminders:
            if r["id"] == rid:
                r["enabled"] = bool(checked)
                break
        self.reminders_updated.emit(self.reminders)

    def _on_rem_time(self, rid: str, text: str) -> None:
        hm = rem_mod._parse_hhmm(text)
        if hm is None:
            self._populate_reminders_rows()
            return
        for r in self.reminders:
            if r["id"] == rid:
                r["time"] = f"{hm[0]:02d}:{hm[1]:02d}"
                break
        self.reminders_updated.emit(self.reminders)

    def _on_rem_weekdays(self, rid: str, checked: bool) -> None:
        for r in self.reminders:
            if r["id"] == rid:
                r["weekdays_only"] = bool(checked)
                break
        self.reminders_updated.emit(self.reminders)

    def _on_rem_interval(self, rid: str, mins: int) -> None:
        for r in self.reminders:
            if r["id"] == rid:
                r["interval_min"] = max(5, mins)
                break
        self.reminders_updated.emit(self.reminders)

    def _add_custom_reminder(self) -> None:
        item = rem_mod.make_custom_reminder(self.input_rem_title.text(), self.input_rem_spec.text())
        if not item:
            return
        self.reminders.append(item)
        self.input_rem_title.clear()
        self.input_rem_spec.clear()
        self._populate_reminders_rows()
        self.reminders_updated.emit(self.reminders)

    def _delete_custom_reminder(self, rid: str) -> None:
        self.reminders = [r for r in self.reminders if r["id"] != rid]
        self._populate_reminders_rows()
        self.reminders_updated.emit(self.reminders)

    def _on_tray_rem_toggled(self, checked: bool) -> None:
        self.settings["tray_reminders"] = bool(checked)
        storage.save_settings(self.settings)
        self.tray_reminders_changed.emit(bool(checked))

    def set_snooze_checked(self, checked: bool) -> None:
        self.btn_snooze.setChecked(bool(checked))

    def _build_summary_drawer(self) -> QFrame:
        drawer = QFrame()
        drawer.setObjectName("drawer")
        lay = QVBoxLayout(drawer)
        lay.setContentsMargins(9, 7, 9, 7)
        lay.setSpacing(6)

        # Row 1: Mode toggle (Месяц | Год) + Export Markdown button
        mode_row = QHBoxLayout()
        mode_row.setSpacing(4)
        self.btn_sum_month = QPushButton("Месяц")
        self.btn_sum_month.setObjectName("pillBtn")
        self.btn_sum_month.setCheckable(True)
        self.btn_sum_month.setChecked(True)
        self.btn_sum_month.setCursor(Qt.PointingHandCursor)
        self.btn_sum_month.clicked.connect(lambda: self._set_summary_mode("month"))
        mode_row.addWidget(self.btn_sum_month)

        self.btn_sum_year = QPushButton("Год")
        self.btn_sum_year.setObjectName("pillBtn")
        self.btn_sum_year.setCheckable(True)
        self.btn_sum_year.setCursor(Qt.PointingHandCursor)
        self.btn_sum_year.clicked.connect(lambda: self._set_summary_mode("year"))
        mode_row.addWidget(self.btn_sum_year)

        mode_row.addStretch(1)

        self.btn_sum_export = QPushButton("📄 .md")
        self.btn_sum_export.setObjectName("pillBtn")
        self.btn_sum_export.setCursor(Qt.PointingHandCursor)
        self.btn_sum_export.setToolTip("Сохранить отчёт в Markdown")
        self.btn_sum_export.clicked.connect(self._export_current_summary)
        mode_row.addWidget(self.btn_sum_export)
        lay.addLayout(mode_row)

        # Row 2: Period switcher (◀  Декабрь 2026  ▶)
        nav_row = QHBoxLayout()
        nav_row.setSpacing(6)
        self.btn_sum_prev = QPushButton("◀")
        self.btn_sum_prev.setObjectName("pillBtn")
        self.btn_sum_prev.setFixedWidth(30)
        self.btn_sum_prev.setCursor(Qt.PointingHandCursor)
        self.btn_sum_prev.clicked.connect(lambda: self._shift_summary_period(-1))
        nav_row.addWidget(self.btn_sum_prev)

        self.lbl_sum_period = QLabel("")
        self.lbl_sum_period.setAlignment(Qt.AlignCenter)
        self.lbl_sum_period.setStyleSheet("font-size: 12.5px; font-weight: 700;")
        nav_row.addWidget(self.lbl_sum_period, 1)

        self.btn_sum_next = QPushButton("▶")
        self.btn_sum_next.setObjectName("pillBtn")
        self.btn_sum_next.setFixedWidth(30)
        self.btn_sum_next.setCursor(Qt.PointingHandCursor)
        self.btn_sum_next.clicked.connect(lambda: self._shift_summary_period(1))
        nav_row.addWidget(self.btn_sum_next)
        lay.addLayout(nav_row)

        # KPI Tiles Row
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(5)
        t1, self.lbl_kpi_done_val, self.lbl_kpi_done_sub = self._make_stat_tile("Выполнено")
        t2, self.lbl_kpi_days_val, self.lbl_kpi_days_sub = self._make_stat_tile("Акт. дней")
        t3, self.lbl_kpi_focus_val, self.lbl_kpi_focus_sub = self._make_stat_tile("Фокус")
        kpi_row.addWidget(t1, 1)
        kpi_row.addWidget(t2, 1)
        kpi_row.addWidget(t3, 1)
        lay.addLayout(kpi_row)

        # Miyako verdict banner + best day/month line
        self.lbl_sum_verdict = QLabel("")
        self.lbl_sum_verdict.setObjectName("verdictBanner")
        self.lbl_sum_verdict.setWordWrap(True)
        lay.addWidget(self.lbl_sum_verdict)

        self.lbl_sum_best = QLabel("")
        self.lbl_sum_best.setObjectName("mutedLabel")
        self.lbl_sum_best.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.lbl_sum_best)

        # Yearly 12-month clickable mini bar chart
        self.year_chart = YearMiniBarChart()
        self.year_chart.month_clicked.connect(self._on_year_chart_month_clicked)
        self.year_chart.hide()
        lay.addWidget(self.year_chart)

        # Category mini bars container
        self._cat_bars_host = QWidget()
        self._cat_bars_lay = QVBoxLayout(self._cat_bars_host)
        self._cat_bars_lay.setContentsMargins(0, 0, 0, 0)
        self._cat_bars_lay.setSpacing(3)
        lay.addWidget(self._cat_bars_host)

        # Priority summary line
        self.lbl_sum_prios = QLabel("")
        self.lbl_sum_prios.setObjectName("mutedLabel")
        self.lbl_sum_prios.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.lbl_sum_prios)

        # Scrollable list of completed items for the selected period
        self._sum_scroll = QScrollArea()
        self._sum_scroll.setWidgetResizable(True)
        self._sum_scroll.setFrameShape(QFrame.NoFrame)
        self._sum_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._sum_scroll.setFixedHeight(116)
        self._sum_list_host = QWidget()
        self._sum_list_lay = QVBoxLayout(self._sum_list_host)
        self._sum_list_lay.setContentsMargins(0, 0, 4, 0)
        self._sum_list_lay.setSpacing(4)
        self._sum_scroll.setWidget(self._sum_list_host)
        lay.addWidget(self._sum_scroll)

        self._refresh_summary()
        return drawer

    def _make_stat_tile(self, caption: str) -> tuple[QFrame, QLabel, QLabel]:
        tile = QFrame()
        tile.setObjectName("statTile")
        tl = QVBoxLayout(tile)
        tl.setContentsMargins(6, 5, 6, 5)
        tl.setSpacing(1)
        val_lbl = QLabel("0")
        val_lbl.setObjectName("statValue")
        val_lbl.setAlignment(Qt.AlignCenter)
        sub_lbl = QLabel("")
        sub_lbl.setObjectName("statSub")
        sub_lbl.setAlignment(Qt.AlignCenter)
        cap_lbl = QLabel(caption)
        cap_lbl.setObjectName("statLabel")
        cap_lbl.setAlignment(Qt.AlignCenter)
        tl.addWidget(val_lbl)
        tl.addWidget(sub_lbl)
        tl.addWidget(cap_lbl)
        return tile, val_lbl, sub_lbl

    def _set_summary_mode(self, mode: str) -> None:
        self._summary_mode = "year" if mode == "year" else "month"
        self.btn_sum_month.setChecked(self._summary_mode == "month")
        self.btn_sum_year.setChecked(self._summary_mode == "year")
        self._refresh_summary()

    def _shift_summary_period(self, delta: int) -> None:
        now = datetime.now()
        if self._summary_mode == "year":
            target_y = self._summary_year + delta
            if target_y <= now.year:
                self._summary_year = max(2000, target_y)
        else:
            m = self._summary_month + delta
            y = self._summary_year
            if m < 1:
                m = 12
                y -= 1
            elif m > 12:
                m = 1
                y += 1
            if (y, m) <= (now.year, now.month) and y >= 2000:
                self._summary_year, self._summary_month = y, m
        self._refresh_summary()

    def _on_year_chart_month_clicked(self, month: int) -> None:
        now = datetime.now()
        if (self._summary_year, month) > (now.year, now.month):
            return
        self._summary_month = month
        self._set_summary_mode("month")

    def _current_summary_data(self) -> dict[str, Any]:
        if self._summary_mode == "year":
            return stats.compute_yearly_summary(self.tasks, self.history, self._summary_year)
        return stats.compute_monthly_summary(self.tasks, self.history, self._summary_year, self._summary_month)

    def _export_current_summary(self) -> None:
        data = self._current_summary_data()
        out_path = stats.export_summary_markdown(data, self._summary_mode)
        self.lbl_sum_best.setText(f"Сохранено: reports/{out_path.name}")
        self.summary_exported.emit(str(out_path))

    def _refresh_summary(self) -> None:
        if not hasattr(self, "lbl_sum_period"):
            return
        now = datetime.now()
        td = theme.get_theme(self.settings.get("theme", "cozy_dark"))
        summary = self._current_summary_data()

        self.lbl_sum_period.setText(summary["period_label"])
        if self._summary_mode == "year":
            self.btn_sum_next.setEnabled(self._summary_year < now.year)
        else:
            self.btn_sum_next.setEnabled((self._summary_year, self._summary_month) < (now.year, now.month))

        delta = int(summary["delta_vs_prev"])
        prev_tag = "к пр. г." if self._summary_mode == "year" else "к пр. м."
        if delta > 0:
            d_txt = f"+{delta} {prev_tag}"
        elif delta < 0:
            d_txt = f"{delta} {prev_tag}"
        else:
            d_txt = f"{summary['completion_rate']}% закр."
        self.lbl_kpi_done_val.setText(str(summary["completed_count"]))
        self.lbl_kpi_done_sub.setText(d_txt)

        streak = int(summary["best_streak"])
        self.lbl_kpi_days_val.setText(str(summary["active_days"]))
        self.lbl_kpi_days_sub.setText(f"🔥 {streak} дн." if streak > 0 else "серия 0 дн.")

        sess_cnt = int(summary["focus_sessions_count"])
        self.lbl_kpi_focus_val.setText(stats.format_focus_duration(summary["focus_minutes"]))
        self.lbl_kpi_focus_sub.setText(f"{sess_cnt} сесс.")

        self.lbl_sum_verdict.setText(summary["verdict"])

        if self._summary_mode == "year":
            bm = summary.get("best_month")
            if bm:
                self.lbl_sum_best.setText(f"🏆 Лучший месяц: {bm['name']} ({stats.plural_tasks(bm['completed'])})")
            else:
                self.lbl_sum_best.setText("Нажми на столбец месяца для деталей")
            self.year_chart.set_data(summary["by_month"], td)
            self.year_chart.show()
        else:
            bd = summary.get("best_day")
            if bd:
                self.lbl_sum_best.setText(f"🏆 Лучший день: {bd['label']} ({stats.plural_tasks(bd['count'])}) • Активных сейчас: {summary['active_now']}")
            else:
                self.lbl_sum_best.setText(f"Активных задач сейчас: {summary['active_now']}")
            self.year_chart.hide()

        # Rebuild category mini bars (detach immediately so zero overlap/ghosting)
        while self._cat_bars_lay.count():
            it = self._cat_bars_lay.takeAt(0)
            w_old = it.widget()
            if w_old:
                w_old.hide()
                w_old.setParent(None)
                w_old.deleteLater()
        by_cat = summary.get("by_category") or {}
        max_cat = max((int(v) for v in by_cat.values()), default=0)
        cat_items = [(k, int(v)) for k, v in by_cat.items() if k in storage.CATEGORIES or v > 0]
        for cat_name, cnt in cat_items:
            row_w = QWidget()
            rl = QHBoxLayout(row_w)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(6)
            nl = QLabel(cat_name)
            nl.setObjectName("mutedLabel")
            nl.setFixedWidth(74)
            rl.addWidget(nl)
            bar = MiniFillBar()
            bar.set_value((cnt / max_cat) if max_cat > 0 else 0.0, td["accent"])
            rl.addWidget(bar, 1)
            cl = QLabel(str(cnt))
            cl.setFixedWidth(22)
            cl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            cl.setStyleSheet("font-size: 10.5px; font-weight: 700;")
            rl.addWidget(cl)
            self._cat_bars_lay.addWidget(row_w)

        bp = summary.get("by_priority") or {}
        self.lbl_sum_prios.setText(
            f"🔴 Выс: {bp.get('high', 0)}   🟡 Сред: {bp.get('medium', 0)}   🟢 Низк: {bp.get('low', 0)}"
        )

        # Rebuild completed items scroll list (detach immediately so zero overlap/ghosting)
        while self._sum_list_lay.count():
            it = self._sum_list_lay.takeAt(0)
            w_old = it.widget()
            if w_old:
                w_old.hide()
                w_old.setParent(None)
                w_old.deleteLater()
        comp_items = summary.get("completed_items") or []
        if not comp_items:
            empty_lbl = QLabel("За этот период пока нет выполненных задач 🐾")
            empty_lbl.setAlignment(Qt.AlignCenter)
            empty_lbl.setWordWrap(True)
            empty_lbl.setStyleSheet(f"color: {td['text_muted']}; font-size: 10.5px; padding: 14px 4px;")
            self._sum_list_lay.addWidget(empty_lbl)
        else:
            for item in comp_items:
                dt = stats._parse_dt(item.get("completed_at") or item.get("created_at"))
                ds = f"{dt.day} {stats.MONTH_NAMES_GEN[dt.month]}" if dt else ""
                row_f = QFrame()
                row_f.setObjectName("taskCard")
                rl = QHBoxLayout(row_f)
                rl.setContentsMargins(7, 4, 7, 4)
                rl.setSpacing(6)
                d_lbl = QLabel(ds)
                d_lbl.setStyleSheet(f"color: {td['accent']}; font-size: 9.5px; font-weight: 700; background: transparent;")
                d_lbl.setFixedWidth(44)
                rl.addWidget(d_lbl)
                t_lbl = QLabel(f"{item.get('title', '')}")
                t_lbl.setWordWrap(True)
                t_lbl.setStyleSheet(f"color: {td['text']}; font-size: 10.5px; background: transparent;")
                rl.addWidget(t_lbl, 1)
                c_lbl = QLabel(str(item.get("category") or "Работа"))
                c_lbl.setStyleSheet(f"color: {td['text_muted']}; font-size: 9px; background: transparent;")
                rl.addWidget(c_lbl)
                self._sum_list_lay.addWidget(row_f)
        self._sum_list_lay.addStretch(1)

    def _close_other_drawers(self, keep: str) -> None:
        if keep != "settings" and self.btn_settings.isChecked():
            self.btn_settings.setChecked(False)
            self.settings["show_settings_drawer"] = False
            self.drawer.setVisible(False)
        if keep != "reminders" and self.btn_reminders.isChecked():
            self.btn_reminders.setChecked(False)
            self.reminders_drawer.setVisible(False)
        if keep != "summary" and self.btn_summary.isChecked():
            self.btn_summary.setChecked(False)
            self.summary_drawer.setVisible(False)

    def _sync_height_for_drawer(self, opening: bool, min_card_h: int, grow_by: int) -> None:
        any_open = (
            self.btn_settings.isChecked()
            or self.btn_reminders.isChecked()
            or self.btn_summary.isChecked()
        )
        if opening:
            if self.settings.get("collapsed", False):
                self.btn_collapse.setChecked(False)
                self._toggle_collapse()
            if self.card.height() < min_card_h:
                if self._pre_drawer_height is None:
                    self._pre_drawer_height = self.card.height()
                new_ch = min(MAX_CARD_H, max(min_card_h, self.card.height() + grow_by))
                self.resize(self.width(), new_ch + TOP_PEEK_PAD + BOT_SHADOW_PAD)
        elif not any_open and self._pre_drawer_height is not None and not self.settings.get("collapsed", False):
            self.resize(self.width(), self._pre_drawer_height + TOP_PEEK_PAD + BOT_SHADOW_PAD)
            self._pre_drawer_height = None

    def open_summary_panel(self, mode: str = "month") -> None:
        if not self.isVisible():
            self.show()
        self.raise_()
        self.activateWindow()
        self._summary_mode = "year" if mode == "year" else "month"
        self.btn_sum_month.setChecked(self._summary_mode == "month")
        self.btn_sum_year.setChecked(self._summary_mode == "year")
        self.btn_summary.setChecked(True)
        self._toggle_summary_drawer()

    def open_reminders_panel(self) -> None:
        if not self.isVisible():
            self.show()
        self.raise_()
        self.activateWindow()
        self.btn_reminders.setChecked(True)
        self._toggle_reminders_drawer()

    def _toggle_settings_drawer(self) -> None:
        vis = self.btn_settings.isChecked()
        self.settings["show_settings_drawer"] = vis
        if vis:
            self._close_other_drawers("settings")
        self.drawer.setVisible(vis)
        self._sync_height_for_drawer(vis, min_card_h=680, grow_by=120)
        storage.save_settings(self.settings)

    def _toggle_reminders_drawer(self) -> None:
        vis = self.btn_reminders.isChecked()
        if vis:
            self._close_other_drawers("reminders")
        self.reminders_drawer.setVisible(vis)
        self._sync_height_for_drawer(vis, min_card_h=700, grow_by=140)
        storage.save_settings(self.settings)

    def _toggle_summary_drawer(self) -> None:
        vis = self.btn_summary.isChecked()
        if vis:
            self._close_other_drawers("summary")
            self._refresh_summary()
        self.summary_drawer.setVisible(vis)
        self._sync_height_for_drawer(vis, min_card_h=740, grow_by=180)
        storage.save_settings(self.settings)

    def _toggle_collapse(self) -> None:
        collapsed = self.btn_collapse.isChecked()
        self.settings["collapsed"] = collapsed
        self.body.setVisible(not collapsed)
        if collapsed:
            self.resize(self.width(), 112 + TOP_PEEK_PAD + BOT_SHADOW_PAD)
        else:
            ch = int(self.settings.get("widget_height", 580))
            self.resize(self.width(), ch + TOP_PEEK_PAD + BOT_SHADOW_PAD)
        storage.save_settings(self.settings)
        self.geometry_changed.emit(self.card_global_rect())

    def apply_size_preset(self, preset: str) -> None:
        cw, ch = SIZE_PRESETS.get(preset, SIZE_PRESETS["M"])
        self.settings["widget_width"] = cw
        self.settings["widget_height"] = ch
        self.settings["collapsed"] = False
        self.btn_collapse.setChecked(False)
        self.body.setVisible(True)
        self.resize(cw + SIDE_SHADOW_PAD * 2, ch + TOP_PEEK_PAD + BOT_SHADOW_PAD)
        storage.save_settings(self.settings)

    def set_ghost_mode(self, enabled: bool) -> None:
        self.ghost_mode = bool(enabled)
        self.ghost_lbl.setVisible(self.ghost_mode)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, self.ghost_mode)
        if sys.platform == "win32":
            set_win32_click_through(int(self.winId()), self.ghost_mode)
        else:
            self.setWindowFlag(Qt.WindowTransparentForInput, self.ghost_mode)
            self.show()

    def _on_autostart_toggled(self, checked: bool) -> None:
        storage.set_autostart_enabled(checked)
        self.settings["autostart"] = checked
        storage.save_settings(self.settings)

    def _emit_pet_settings(self) -> None:
        self.settings["pet_visible"] = self.chk_pet_visible.isChecked()
        self.settings["pet_chase_cursor"] = self.chk_chase.isChecked()
        self.settings["pet_speech_bubbles"] = self.chk_bubbles.isChecked()
        self.settings["pet_roam_mode"] = "all" if self.chk_all_mon.isChecked() else "primary"
        storage.save_settings(self.settings)
        self.pet_settings_changed.emit(dict(self.settings))

    # --- Task CRUD ---
    def _cycle_new_priority(self) -> None:
        idx = (PRIORITY_ORDER.index(self._new_priority) + 1) % len(PRIORITY_ORDER)
        self._new_priority = PRIORITY_ORDER[idx]
        self.btn_new_prio.setText(PRIORITY_EMOJI[self._new_priority])
        labels = {"high": "Высокий", "medium": "Средний", "low": "Низкий"}
        self.btn_new_prio.setToolTip(f"Приоритет: {labels[self._new_priority]} (клик для смены)")

    def _set_filter(self, key: str) -> None:
        self.settings["active_filter"] = key
        storage.save_settings(self.settings)
        self._refresh_task_list()

    def _add_task_from_input(self) -> None:
        text = self.input_task.text().strip()
        if not text:
            return
        task = storage.make_task(
            title=text,
            priority=self._new_priority,
            category=self.combo_cat.currentText(),
        )
        self.tasks.insert(0, task)
        storage.save_tasks(self.tasks)
        self.input_task.clear()
        self._refresh_task_list()
        self._refresh_summary()
        self.task_added.emit(task["title"])

    def _find_task(self, task_id: str) -> tuple[int, dict[str, Any] | None]:
        for i, t in enumerate(self.tasks):
            if t["id"] == task_id:
                return i, t
        return -1, None

    def _toggle_task(self, task_id: str, done: bool) -> None:
        _, t = self._find_task(task_id)
        if not t:
            return
        was_done = bool(t.get("done"))
        t["done"] = done
        if done:
            t["completed_at"] = datetime.now().isoformat(timespec="seconds")
            self.history = storage.record_task_completion(t)
        else:
            t["completed_at"] = None
            self.history = storage.remove_task_completion(task_id)
        storage.save_tasks(self.tasks)
        self._refresh_task_list()
        self._refresh_summary()
        if done and not was_done:
            self.task_completed.emit(t.get("title", ""))

    def _edit_task(self, task_id: str, new_title: str) -> None:
        _, t = self._find_task(task_id)
        if not t:
            return
        t["title"] = new_title
        if t.get("done"):
            self.history = storage.record_task_completion(t)
        storage.save_tasks(self.tasks)
        self._refresh_task_list()
        self._refresh_summary()

    def _delete_task(self, task_id: str) -> None:
        idx, _ = self._find_task(task_id)
        if idx >= 0:
            self.tasks.pop(idx)
            storage.save_tasks(self.tasks)
            self._refresh_task_list()
            self._refresh_summary()

    def _cycle_task_priority(self, task_id: str) -> None:
        _, t = self._find_task(task_id)
        if not t:
            return
        cur = t.get("priority", "medium")
        t["priority"] = PRIORITY_ORDER[(PRIORITY_ORDER.index(cur) + 1) % len(PRIORITY_ORDER)]
        if t.get("done"):
            self.history = storage.record_task_completion(t)
        storage.save_tasks(self.tasks)
        self._refresh_task_list()
        self._refresh_summary()

    def _move_task(self, task_id: str, delta: int) -> None:
        idx, _ = self._find_task(task_id)
        new_idx = idx + delta
        if idx >= 0 and 0 <= new_idx < len(self.tasks):
            self.tasks[idx], self.tasks[new_idx] = self.tasks[new_idx], self.tasks[idx]
            storage.save_tasks(self.tasks)
            self._refresh_task_list()

    def _on_rows_reordered(self) -> None:
        # Sync full tasks order when filtering "all"
        if self.settings.get("active_filter", "all") != "all":
            return
        ordered_ids = [
            self.task_list.item(i).data(Qt.UserRole)
            for i in range(self.task_list.count())
        ]
        by_id = {t["id"]: t for t in self.tasks}
        rebuilt = [by_id[tid] for tid in ordered_ids if tid in by_id]
        if len(rebuilt) == len(self.tasks):
            self.tasks = rebuilt
            storage.save_tasks(self.tasks)

    def _clear_done_tasks(self) -> None:
        self.tasks = [t for t in self.tasks if not t.get("done")]
        storage.save_tasks(self.tasks)
        self._refresh_task_list()
        self._refresh_summary()

    def _filtered_tasks(self) -> list[dict[str, Any]]:
        flt = self.settings.get("active_filter", "all")
        if flt == "active":
            return [t for t in self.tasks if not t.get("done")]
        if flt == "high":
            return [t for t in self.tasks if t.get("priority") == "high" and not t.get("done")]
        if flt == "done":
            return [t for t in self.tasks if t.get("done")]
        return list(self.tasks)

    def _update_progress(self) -> None:
        total = len(self.tasks)
        done = sum(1 for t in self.tasks if t.get("done"))
        ratio = (done / total) if total > 0 else 0.0
        pct = int(round(ratio * 100))
        self.lbl_prog.setText(f"{pct}% выполнено")
        self.lbl_counts.setText(f"{done} / {total}")
        td = theme.get_theme(self.settings.get("theme", "cozy_dark"))
        self.progress_bar.set_progress(ratio, td["accent"])

    def _refresh_task_list(self) -> None:
        self.task_list.clear()
        td = theme.get_theme(self.settings.get("theme", "cozy_dark"))
        shown = self._filtered_tasks()
        if not shown:
            empty_item = QListWidgetItem(self.task_list)
            lbl = QLabel("Пусто — Мияко ждёт новых задач 🐾")
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setStyleSheet(f"color: {td['text_muted']}; padding: 18px 8px; font-size: 11.5px;")
            empty_item.setSizeHint(QSize(220, 56))
            empty_item.setFlags(Qt.NoItemFlags)
            self.task_list.setItemWidget(empty_item, lbl)
        else:
            for t in shown:
                row = TaskRowWidget(t, td, self.task_list)
                row.toggled.connect(self._toggle_task)
                row.edited.connect(self._edit_task)
                row.deleted.connect(self._delete_task)
                row.priority_cycled.connect(self._cycle_task_priority)
                row.moved.connect(self._move_task)
                item = QListWidgetItem(self.task_list)
                item.setData(Qt.UserRole, t["id"])
                row.adjustSize()
                item.setSizeHint(QSize(220, max(48, row.sizeHint().height())))
                self.task_list.setItemWidget(item, row)
        self._update_progress()

    # --- Focus Timer ---
    def _set_focus_minutes(self, mins: int) -> None:
        self._focus_running = False
        self._focus_timer.stop()
        self.btn_timer_toggle.setText("▶")
        self.settings["focus_minutes"] = mins
        self._focus_total_sec = mins * 60
        self._focus_left_sec = self._focus_total_sec
        self._update_focus_label()
        storage.save_settings(self.settings)

    def _toggle_focus_timer(self) -> None:
        if self._focus_running:
            self._focus_running = False
            self._focus_timer.stop()
            self.btn_timer_toggle.setText("▶")
        else:
            if self._focus_left_sec <= 0:
                self._focus_left_sec = self._focus_total_sec
            self._focus_running = True
            self._focus_timer.start()
            self.btn_timer_toggle.setText("⏸")
            self.focus_started.emit(max(1, self._focus_left_sec // 60))

    def _reset_focus_timer(self) -> None:
        self._focus_running = False
        self._focus_timer.stop()
        self.btn_timer_toggle.setText("▶")
        self._focus_left_sec = self._focus_total_sec
        self._update_focus_label()

    def _on_focus_tick(self) -> None:
        self._focus_left_sec -= 1
        if self._focus_left_sec <= 0:
            self._focus_left_sec = 0
            self._focus_running = False
            self._focus_timer.stop()
            self.btn_timer_toggle.setText("▶")
            self._update_focus_label()
            self.history = storage.record_focus_session(max(1, self._focus_total_sec // 60))
            self._refresh_summary()
            self.focus_completed.emit()
            return
        self._update_focus_label()

    def _update_focus_label(self) -> None:
        m, s = divmod(max(0, self._focus_left_sec), 60)
        self.lbl_timer.setText(f"Фокус • {m:02d}:{s:02d}")

    # --- Frameless Drag & 8-Direction Resize ---
    def _hit_test_edge(self, pos: QPoint) -> str | None:
        # Relative to visible card rect inside window
        cr = self.card.geometry()
        if not cr.adjusted(-EDGE_MARGIN, -EDGE_MARGIN, EDGE_MARGIN, EDGE_MARGIN).contains(pos):
            return None
        left = abs(pos.x() - cr.left()) <= EDGE_MARGIN
        right = abs(pos.x() - cr.right()) <= EDGE_MARGIN
        top = abs(pos.y() - cr.top()) <= EDGE_MARGIN
        bottom = abs(pos.y() - cr.bottom()) <= EDGE_MARGIN
        res = ""
        if top:
            res += "T"
        elif bottom:
            res += "B"
        if left:
            res += "L"
        elif right:
            res += "R"
        return res or None

    def _cursor_for_edge(self, edge: str | None):
        if edge in ("L", "R"):
            return Qt.SizeHorCursor
        if edge in ("T", "B"):
            return Qt.SizeVerCursor
        if edge in ("TL", "BR"):
            return Qt.SizeFDiagCursor
        if edge in ("TR", "BL"):
            return Qt.SizeBDiagCursor
        return Qt.ArrowCursor

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and not self.ghost_mode:
            pos = event.position().toPoint()
            edge = self._hit_test_edge(pos)
            if edge:
                self._resize_dir = edge
                self._resize_start_global = event.globalPosition().toPoint()
                self._resize_start_geom = self.geometry()
                event.accept()
                return
            if self.card.geometry().contains(pos):
                self._dragging = True
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        pos = event.position().toPoint()
        if self._resize_dir:
            delta = event.globalPosition().toPoint() - self._resize_start_global
            g = QRect(self._resize_start_geom)
            min_w = MIN_CARD_W + SIDE_SHADOW_PAD * 2
            max_w = MAX_CARD_W + SIDE_SHADOW_PAD * 2
            min_h = (110 if self.settings.get("collapsed") else MIN_CARD_H) + TOP_PEEK_PAD + BOT_SHADOW_PAD
            max_h = MAX_CARD_H + TOP_PEEK_PAD + BOT_SHADOW_PAD

            if "R" in self._resize_dir:
                g.setRight(g.left() + max(min_w, min(max_w, self._resize_start_geom.width() + delta.x())) - 1)
            if "L" in self._resize_dir:
                new_w = max(min_w, min(max_w, self._resize_start_geom.width() - delta.x()))
                g.setLeft(self._resize_start_geom.right() - new_w + 1)
            if "B" in self._resize_dir:
                g.setBottom(g.top() + max(min_h, min(max_h, self._resize_start_geom.height() + delta.y())) - 1)
            if "T" in self._resize_dir:
                new_h = max(min_h, min(max_h, self._resize_start_geom.height() - delta.y()))
                g.setTop(self._resize_start_geom.bottom() - new_h + 1)
            self.setGeometry(g)
            event.accept()
            return
        if self._dragging:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        edge = self._hit_test_edge(pos)
        self.setCursor(self._cursor_for_edge(edge))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._resize_dir:
            self._resize_dir = None
            if not self.settings.get("collapsed", False):
                self.settings["widget_width"] = self.card.width()
                self.settings["widget_height"] = self.card.height()
                storage.save_settings(self.settings)
            event.accept()
            return
        if self._dragging:
            self._dragging = False
            storage.save_settings(self.settings)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def closeEvent(self, event) -> None:
        if self._allow_close:
            event.accept()
            return
        event.ignore()
        self.hide_requested.emit()
