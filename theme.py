"""Color palettes and dynamic QSS stylesheet builder harmonized with the
Nano Banana 3 UI concept (assets/raw/ui_design_concept.png).
"""

from __future__ import annotations

from typing import Any

from paths import ASSETS_DIR

THEMES: dict[str, dict[str, Any]] = {
    "cozy_dark": {
        "label": "Уютная ночь",
        "card_rgb": (20, 22, 29),       # obsidian charcoal from concept
        "surface_rgb": (33, 36, 46),    # task row frosted surface
        "surface_hi_rgb": (45, 49, 62),
        "border_rgb": (242, 184, 75),   # warm golden-amber cat-eye glow
        "subtle_border": "rgba(255, 240, 210, 0.11)",
        "accent": "#F2B84B",
        "accent_hover": "#FFD072",
        "accent_dim": "rgba(242, 184, 75, 0.20)",
        "accent_text": "#1A140A",
        "text": "#F5F1E8",
        "text_muted": "#A9A49A",
        "text_done": "#7E7A72",
        "high": "#E06C75",
        "high_bg": "rgba(224, 108, 117, 0.20)",
        "medium": "#E5B552",
        "medium_bg": "rgba(229, 181, 82, 0.20)",
        "low": "#59B58C",
        "low_bg": "rgba(89, 181, 140, 0.20)",
        "done_row_bg": "rgba(82, 66, 38, 0.36)",
        "bubble_bg": (22, 24, 32, 238),
        "bubble_border": (242, 184, 75, 210),
        "bubble_text": "#F5F1E8",
    },
    "midnight_glass": {
        "label": "Стекло",
        "card_rgb": (15, 20, 32),
        "surface_rgb": (27, 36, 54),
        "surface_hi_rgb": (39, 51, 74),
        "border_rgb": (140, 198, 255),
        "subtle_border": "rgba(205, 228, 255, 0.14)",
        "accent": "#8CC6FF",
        "accent_hover": "#B5DAFF",
        "accent_dim": "rgba(140, 198, 255, 0.20)",
        "accent_text": "#0C1524",
        "text": "#EEF4FF",
        "text_muted": "#9FB0C8",
        "text_done": "#6E7F97",
        "high": "#F07A88",
        "high_bg": "rgba(240, 122, 136, 0.20)",
        "medium": "#F2C464",
        "medium_bg": "rgba(242, 196, 100, 0.20)",
        "low": "#62CBA4",
        "low_bg": "rgba(98, 203, 164, 0.20)",
        "done_row_bg": "rgba(38, 68, 96, 0.36)",
        "bubble_bg": (16, 22, 36, 238),
        "bubble_border": (140, 198, 255, 210),
        "bubble_text": "#EEF4FF",
    },
    "warm_espresso": {
        "label": "Эспрессо",
        "card_rgb": (28, 22, 19),
        "surface_rgb": (44, 34, 29),
        "surface_hi_rgb": (60, 46, 39),
        "border_rgb": (232, 168, 104),
        "subtle_border": "rgba(255, 225, 195, 0.12)",
        "accent": "#E8A868",
        "accent_hover": "#F5C28E",
        "accent_dim": "rgba(232, 168, 104, 0.22)",
        "accent_text": "#23140A",
        "text": "#FAF0E6",
        "text_muted": "#BCA796",
        "text_done": "#8B796B",
        "high": "#E5736E",
        "high_bg": "rgba(229, 115, 110, 0.22)",
        "medium": "#E8B458",
        "medium_bg": "rgba(232, 180, 88, 0.22)",
        "low": "#72BA8A",
        "low_bg": "rgba(114, 186, 138, 0.22)",
        "done_row_bg": "rgba(88, 60, 36, 0.40)",
        "bubble_bg": (30, 23, 20, 238),
        "bubble_border": (232, 168, 104, 210),
        "bubble_text": "#FAF0E6",
    },
}


def get_theme(theme_name: str) -> dict[str, Any]:
    return THEMES.get(theme_name, THEMES["cozy_dark"])


def _rgba(rgb: tuple[int, int, int], alpha: float) -> str:
    a = max(0.0, min(1.0, float(alpha)))
    return f"rgba({rgb[0]}, {rgb[1]}, {rgb[2]}, {a:.3f})"


def build_stylesheet(theme_name: str, glass_opacity: float) -> str:
    check_img = (ASSETS_DIR / "ui" / "check_dark.png").as_posix()
    t = get_theme(theme_name)
    bg_card = _rgba(t["card_rgb"], glass_opacity)
    row_alpha = min(0.95, max(0.24, glass_opacity * 0.88))
    row_hi_alpha = min(0.98, max(0.32, glass_opacity * 0.96))
    bg_row = _rgba(t["surface_rgb"], row_alpha)
    bg_row_hi = _rgba(t["surface_hi_rgb"], row_hi_alpha)
    bg_drawer = _rgba(t["surface_rgb"], min(0.94, max(0.28, glass_opacity * 0.80)))
    bg_input = _rgba(t["surface_rgb"], min(0.96, max(0.30, glass_opacity * 0.92)))
    border_col = _rgba(t["border_rgb"], 0.62)

    return f"""
QWidget {{
    color: {t["text"]};
    font-family: "Segoe UI", "Inter", "Arial", sans-serif;
    font-size: 12px;
    background: transparent;
}}

QFrame#card {{
    background-color: {bg_card};
    border: 1.5px solid {border_col};
    border-radius: 18px;
}}

QFrame#drawer, QFrame#footerBar, QFrame#tabsWrap {{
    background-color: {bg_drawer};
    border: 1px solid {t["subtle_border"]};
    border-radius: 12px;
}}

QFrame#updateBanner {{
    background-color: {t["accent_dim"]};
    border: 1px solid {_rgba(t["border_rgb"], 0.65)};
    border-radius: 10px;
}}

QFrame#statTile {{
    background-color: {bg_row};
    border: 1px solid {t["subtle_border"]};
    border-radius: 10px;
}}

QLabel#statValue {{
    font-size: 16px;
    font-weight: 800;
    color: {t["accent"]};
    background: transparent;
}}

QLabel#statSub {{
    font-size: 9.5px;
    font-weight: 600;
    color: {t["text"]};
    background: transparent;
}}

QLabel#statLabel {{
    font-size: 9.5px;
    color: {t["text_muted"]};
    background: transparent;
}}

QLabel#verdictBanner {{
    background-color: {t["accent_dim"]};
    border: 1px solid {_rgba(t["border_rgb"], 0.45)};
    border-radius: 9px;
    padding: 5px 8px;
    font-size: 10.5px;
    font-weight: 600;
    color: {t["text"]};
}}

QFrame#taskCard {{
    background-color: {bg_row};
    border: 1px solid {t["subtle_border"]};
    border-radius: 11px;
}}
QFrame#taskCard:hover {{
    background-color: {bg_row_hi};
    border: 1px solid {_rgba(t["border_rgb"], 0.42)};
}}
QFrame#taskCard[done="true"] {{
    background-color: {t["done_row_bg"]};
    border: 1px solid {_rgba(t["border_rgb"], 0.30)};
}}

QLabel#titleLabel {{
    font-size: 16px;
    font-weight: 700;
    color: {t["text"]};
    letter-spacing: 0.2px;
}}

QLabel#mutedLabel {{
    font-size: 11px;
    color: {t["text_muted"]};
}}

QLabel#timerLabel {{
    font-size: 13px;
    font-weight: 700;
    color: {t["accent"]};
}}

QLabel#ghostBadge {{
    font-size: 10px;
    font-weight: 700;
    color: {t["accent_text"]};
    background-color: {t["accent"]};
    border-radius: 6px;
    padding: 2px 6px;
}}

QPushButton#iconBtn {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    color: {t["text_muted"]};
    font-size: 13px;
    font-weight: 600;
    padding: 3px;
}}
QPushButton#iconBtn:hover {{
    background-color: {t["accent_dim"]};
    color: {t["accent"]};
    border: 1px solid {_rgba(t["border_rgb"], 0.35)};
}}
QPushButton#iconBtn:checked {{
    background-color: {t["accent_dim"]};
    color: {t["accent"]};
    border: 1px solid {_rgba(t["border_rgb"], 0.55)};
}}

QPushButton#tabBtn {{
    background: transparent;
    border: none;
    border-radius: 8px;
    color: {t["text_muted"]};
    font-size: 11px;
    font-weight: 600;
    padding: 5px 8px;
}}
QPushButton#tabBtn:hover {{
    color: {t["text"]};
    background-color: rgba(255, 255, 255, 0.05);
}}
QPushButton#tabBtn:checked {{
    background-color: {t["accent_dim"]};
    color: {t["accent"]};
    border: 1px solid {_rgba(t["border_rgb"], 0.45)};
}}

QPushButton#pillBtn {{
    background-color: {bg_row};
    border: 1px solid {t["subtle_border"]};
    border-radius: 8px;
    color: {t["text_muted"]};
    font-size: 11px;
    font-weight: 600;
    padding: 4px 8px;
}}
QPushButton#pillBtn:hover {{
    color: {t["text"]};
    border: 1px solid {_rgba(t["border_rgb"], 0.45)};
}}
QPushButton#pillBtn:checked {{
    background-color: {t["accent"]};
    color: {t["accent_text"]};
    border: 1px solid {t["accent"]};
}}

QPushButton#accentBtn {{
    background-color: {t["accent"]};
    color: {t["accent_text"]};
    border: none;
    border-radius: 9px;
    font-size: 12px;
    font-weight: 700;
    padding: 5px 10px;
}}
QPushButton#accentBtn:hover {{
    background-color: {t["accent_hover"]};
}}

QPushButton#addBtn {{
    background-color: {t["accent"]};
    color: {t["accent_text"]};
    border: none;
    border-radius: 9px;
    font-size: 16px;
    font-weight: 700;
}}
QPushButton#addBtn:hover {{
    background-color: {t["accent_hover"]};
}}

QPushButton#checkBtn {{
    background-color: transparent;
    border: 1.8px solid {t["accent"]};
    border-radius: 6px;
    color: {t["accent_text"]};
    font-size: 12px;
    font-weight: 900;
}}
QPushButton#checkBtn:hover {{
    background-color: {t["accent_dim"]};
}}
QPushButton#checkBtn:checked {{
    background-color: {t["accent"]};
    border: 1.8px solid {t["accent"]};
}}

QPushButton#miniActionBtn {{
    background: transparent;
    border: none;
    border-radius: 5px;
    color: {t["text_muted"]};
    font-size: 11px;
    padding: 1px 3px;
}}
QPushButton#miniActionBtn:hover {{
    color: {t["accent"]};
    background-color: rgba(255, 255, 255, 0.08);
}}

QLineEdit, QComboBox {{
    background-color: {bg_input};
    border: 1px solid {t["subtle_border"]};
    border-radius: 9px;
    padding: 5px 8px;
    color: {t["text"]};
    selection-background-color: {t["accent"]};
    selection-color: {t["accent_text"]};
}}
QLineEdit:focus, QComboBox:focus {{
    border: 1px solid {t["accent"]};
}}
QComboBox::drop-down {{
    border: none;
    width: 18px;
}}
QComboBox QAbstractItemView {{
    background-color: {_rgba(t["card_rgb"], 0.96)};
    border: 1px solid {_rgba(t["border_rgb"], 0.45)};
    border-radius: 8px;
    color: {t["text"]};
    selection-background-color: {t["accent_dim"]};
    selection-color: {t["accent"]};
    outline: 0;
}}

QSlider::groove:horizontal {{
    border: none;
    height: 5px;
    background: rgba(255, 255, 255, 0.14);
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {t["accent"]};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: {t["accent"]};
    border: 2px solid {_rgba(t["card_rgb"], 0.9)};
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}}
QSlider::handle:horizontal:hover {{
    background: {t["accent_hover"]};
}}

QCheckBox {{
    color: {t["text"]};
    spacing: 6px;
    font-size: 11px;
}}
QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1.5px solid {_rgba(t["border_rgb"], 0.65)};
    background: transparent;
}}
QCheckBox::indicator:checked {{
    background-color: {t["accent"]};
    border-color: {t["accent"]};
    image: url("{check_img}");
}}

QListWidget#taskList {{
    background: transparent;
    border: none;
    outline: 0;
}}
QListWidget#taskList::item {{
    background: transparent;
    border: none;
    padding: 0px;
    margin: 0px 0px 6px 0px;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 6px;
    margin: 2px 0;
}}
QScrollBar::handle:vertical {{
    background: {_rgba(t["border_rgb"], 0.32)};
    border-radius: 3px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: {_rgba(t["border_rgb"], 0.62)};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}

QSizeGrip {{
    background: transparent;
    width: 14px;
    height: 14px;
}}
"""
