#!/usr/bin/env python3
"""18 animated classic Ragnarok Online-style speech-bubble emotes rendered crisply
with QPainter (white rounded bubble, #1B1E28 ink outline, inner cool rim tint,
bottom speech tail, spring pop-in, smooth 60fps internal icon animation, fade-out).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)

RO_EMOTES: dict[str, dict[str, str]] = {
    "exclaim":  {"label": "Восклицание!",   "cmd": "/!"},
    "question": {"label": "Вопрос?",        "cmd": "/?"},
    "heart":    {"label": "Сердечко",       "cmd": "/lv"},
    "hearts":   {"label": "Два сердечка",   "cmd": "/lv2"},
    "music":    {"label": "Музыка",         "cmd": "/music"},
    "idea":     {"label": "Идея!",          "cmd": "/ic"},
    "sweat":    {"label": "Капля пота",     "cmd": "/swt"},
    "dots":     {"label": "Задумчивость",   "cmd": "/..."},
    "zzz":      {"label": "Спит",           "cmd": "/zzz"},
    "star":     {"label": "Звёздочки!",     "cmd": "/ho"},
    "ok":       {"label": "Отлично!",       "cmd": "/no1"},
    "shy":      {"label": "Смущение",       "cmd": "/shy"},
    "anger":    {"label": "Злючка",         "cmd": "/an"},
    "omg":      {"label": "Шок!!",          "cmd": "/omg"},
    "smug":     {"label": "Хитрая морда",   "cmd": "/gg"},
    "fish":     {"label": "Рыбка!",         "cmd": "/fish"},
    "fire":     {"label": "Настрой!",       "cmd": "/fire"},
    "paw":      {"label": "Лапка",          "cmd": "/paw"},
    "water":    {"label": "Попей воды!",    "cmd": "/water"},
    "food":     {"label": "Обед!",          "cmd": "/food"},
    "clock":    {"label": "Время!",         "cmd": "/clock"},
}

INK = QColor("#1B1E28")


@dataclass
class ROEmote:
    key: str
    age: float = 0.0
    duration: float = 2.8


def _heart_path(cx: float, cy: float, size: float) -> QPainterPath:
    p = QPainterPath()
    p.moveTo(cx, cy + size * 0.42)
    p.cubicTo(cx - size * 0.62, cy + size * 0.05, cx - size * 0.62, cy - size * 0.46, cx, cy - size * 0.16)
    p.cubicTo(cx + size * 0.62, cy - size * 0.46, cx + size * 0.62, cy + size * 0.05, cx, cy + size * 0.42)
    p.closeSubpath()
    return p


def _star4_path(cx: float, cy: float, r_out: float, r_in: float) -> QPainterPath:
    p = QPainterPath()
    for i in range(8):
        ang = i * math.pi / 4.0 - math.pi / 2.0
        r = r_out if i % 2 == 0 else r_in
        pt = QPointF(cx + math.cos(ang) * r, cy + math.sin(ang) * r)
        if i == 0:
            p.moveTo(pt)
        else:
            p.lineTo(pt)
    p.closeSubpath()
    return p


def _spring_scale(age: float) -> float:
    if age >= 0.22:
        return 1.0
    t = max(0.0, age / 0.22)
    # Elastic pop-in overshoot (0 -> 1.18 -> 0.96 -> 1.0)
    return 1.0 - math.exp(-7.5 * t) * math.cos(10.5 * t) * 0.95


def _fade_alpha(age: float, duration: float) -> float:
    if age < 0.06:
        return max(0.0, age / 0.06)
    left = duration - age
    if left < 0.25:
        return max(0.0, left / 0.25)
    return 1.0


def _draw_bubble(p: QPainter, bw: float, bh: float, tail_h: float) -> None:
    """Classic Ragnarok Online white speech bubble centered around origin (0, 0) body."""
    r = min(bw, bh) * 0.34
    x0, y0 = -bw / 2.0, -bh / 2.0
    body = QPainterPath()
    body.addRoundedRect(QRectF(x0, y0, bw, bh), r, r)
    tail = QPainterPath()
    tail.moveTo(-6.0, bh / 2.0 - 2.0)
    tail.lineTo(0.0, bh / 2.0 + tail_h)
    tail.lineTo(6.0, bh / 2.0 - 2.0)
    tail.closeSubpath()
    full = body.united(tail)

    # Subtle drop shadow
    p.save()
    p.translate(0.0, 2.0)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(15, 18, 28, 82))
    p.drawPath(full)
    p.restore()

    grad = QLinearGradient(0, y0, 0, bh / 2.0 + tail_h)
    grad.setColorAt(0.0, QColor("#FFFFFF"))
    grad.setColorAt(0.72, QColor("#F8FAFD"))
    grad.setColorAt(1.0, QColor("#DCE4F0"))
    p.setPen(QPen(INK, 2.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(grad)
    p.drawPath(full)

    # Soft top gloss highlight
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 180))
    p.drawRoundedRect(QRectF(x0 + 6, y0 + 3, bw - 12, bh * 0.24), r * 0.5, r * 0.5)


def _draw_icon(p: QPainter, key: str, age: float) -> None:
    t = age
    if key == "exclaim":
        pulse = 1.0 + 0.14 * abs(math.sin(t * 9.0))
        p.save()
        p.scale(pulse, pulse)
        # Radial impact ticks
        p.setPen(QPen(QColor("#F2A03D"), 2.0, Qt.SolidLine, Qt.RoundCap))
        for ang in (-0.55, 0.55, math.pi - 0.55, math.pi + 0.55):
            r0 = 13.0 + 2.0 * abs(math.sin(t * 9.0))
            p.drawLine(QPointF(math.cos(ang) * r0, math.sin(ang) * r0), QPointF(math.cos(ang) * (r0 + 4.5), math.sin(ang) * (r0 + 4.5)))
        f = QFont("Arial Black", 22)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#D92638"))
        p.drawText(QRectF(-20, -20, 40, 40), Qt.AlignCenter, "!")
        p.restore()

    elif key == "question":
        tilt = 13.0 * math.sin(t * 6.0)
        bob = -2.2 * abs(math.sin(t * 6.0))
        p.save()
        p.translate(0, bob)
        p.rotate(tilt)
        f = QFont("Arial Black", 22)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#246BE8"))
        p.drawText(QRectF(-20, -20, 40, 40), Qt.AlignCenter, "?")
        p.restore()

    elif key == "heart":
        beat = 1.0 + 0.16 * max(0.0, math.sin(t * 7.5))
        p.save()
        p.scale(beat, beat)
        hp = _heart_path(0, 1.5, 29.0)
        grad = QRadialGradient(-4, -5, 18)
        grad.setColorAt(0.0, QColor("#FF8DA1"))
        grad.setColorAt(0.55, QColor("#F03056"))
        grad.setColorAt(1.0, QColor("#B8143A"))
        p.setPen(QPen(QColor("#7D102A"), 1.6))
        p.setBrush(grad)
        p.drawPath(hp)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 215))
        p.drawEllipse(QPointF(-5.5, -5.0), 3.4, 2.2)
        p.restore()

    elif key == "hearts":
        for i, (ox, oy, sz, col) in enumerate([
            (-9.5, 3.0, 18.0, "#F03056"),
            (9.5, -4.5, 21.0, "#FF5E8E"),
        ]):
            dy = math.sin(t * 6.5 + i * 2.1) * 3.0
            hp = _heart_path(ox, oy + dy, sz)
            p.setPen(QPen(QColor("#8C1436"), 1.3))
            p.setBrush(QColor(col))
            p.drawPath(hp)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 200))
            p.drawEllipse(QPointF(ox - 2.6, oy + dy - 3.0), 2.0, 1.3)
        # Mini sparkle
        sp = 0.5 + 0.5 * math.sin(t * 10.0)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFD24C"))
        p.drawPath(_star4_path(-13, -11, 4.5 * sp, 1.5 * sp))

    elif key == "music":
        sway = math.sin(t * 6.0) * 8.0
        dy = math.sin(t * 6.0) * 2.4
        p.save()
        p.translate(0, dy)
        p.rotate(sway)
        pen = QPen(QColor("#0F9DA8"), 2.8, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(-6, 8), QPointF(-6, -10))
        p.drawLine(QPointF(10, 5), QPointF(10, -13))
        p.setPen(QPen(QColor("#E03E8C"), 3.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-6, -10), QPointF(10, -13))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#0F9DA8"))
        p.drawEllipse(QPointF(-9.5, 9.0), 5.2, 3.8)
        p.drawEllipse(QPointF(6.5, 6.0), 5.2, 3.8)
        p.restore()

    elif key == "idea":
        glow = 0.65 + 0.35 * math.sin(t * 8.5)
        # Radiating rays
        p.setPen(QPen(QColor(245, 178, 36, int(235 * glow)), 2.2, Qt.SolidLine, Qt.RoundCap))
        for ang in (-2.4, -1.57, -0.74, -2.95, -0.19):
            p.drawLine(QPointF(math.cos(ang) * 13, math.sin(ang) * 13 - 2), QPointF(math.cos(ang) * 18.5, math.sin(ang) * 18.5 - 2))
        p.setPen(QPen(QColor("#8C6200"), 1.6))
        p.setBrush(QColor("#FFE15C"))
        p.drawEllipse(QPointF(0, -3.5), 10.0, 10.0)
        p.setBrush(QColor("#8C96A8"))
        p.drawRoundedRect(QRectF(-5.0, 6.0, 10.0, 6.5), 2, 2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 220))
        p.drawEllipse(QPointF(-3.5, -7.0), 3.0, 2.0)

    elif key == "sweat":
        drop_y = (t * 22.0) % 10.0 - 4.0
        dp = QPainterPath()
        dp.moveTo(0, -14 + drop_y * 0.4)
        dp.cubicTo(11, -1 + drop_y * 0.4, 11, 13 + drop_y * 0.4, 0, 13 + drop_y * 0.4)
        dp.cubicTo(-11, 13 + drop_y * 0.4, -11, -1 + drop_y * 0.4, 0, -14 + drop_y * 0.4)
        grad = QLinearGradient(0, -13, 0, 14)
        grad.setColorAt(0.0, QColor("#A8EFFF"))
        grad.setColorAt(0.6, QColor("#36B5F0"))
        grad.setColorAt(1.0, QColor("#157BC4"))
        p.setPen(QPen(QColor("#115285"), 1.7))
        p.setBrush(grad)
        p.drawPath(dp)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 230))
        p.drawEllipse(QPointF(-3.2, 2.0 + drop_y * 0.4), 2.3, 4.2)

    elif key == "dots":
        active = int(t * 3.2) % 4
        for i, dx in enumerate((-12.5, 0.0, 12.5)):
            on = i < active or active == 0
            r = 4.6 if i == (active - 1) else 3.7
            col = QColor("#242938") if on else QColor("#B9C2D4")
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(QPointF(dx, 1.0 - (2.0 if i == active - 1 else 0.0)), r, r)

    elif key == "zzz":
        for i, (bx, by, sz, phase) in enumerate([(-11, 7, 11, 0.0), (-1, 0, 14, 0.7), (10, -8, 17, 1.4)]):
            dy = math.sin(t * 3.8 + phase) * 2.5
            al = int(170 + 85 * abs(math.sin(t * 2.4 + phase)))
            f = QFont("Arial Black", sz)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(58, 92, 196, al))
            p.drawText(QRectF(bx - 12, by + dy - 12, 24, 24), Qt.AlignCenter, "Z")

    elif key == "star":
        rot = t * 65.0
        for cx, cy, ro, ri, col, mult in [
            (-5, 0, 13.0, 4.5, "#FFB928", 1.0),
            (11, -8, 7.5, 2.6, "#FFE566", -1.4),
            (12, 8, 5.5, 2.0, "#FF914D", 1.8),
        ]:
            p.save()
            p.translate(cx, cy)
            p.rotate(rot * mult)
            p.setPen(QPen(QColor("#A86600"), 1.3))
            p.setBrush(QColor(col))
            p.drawPath(_star4_path(0, 0, ro, ri))
            p.restore()

    elif key == "ok":
        bob = -2.2 * abs(math.sin(t * 6.5))
        p.save()
        p.translate(0, bob)
        p.setPen(QPen(QColor("#2E8B57"), 2.0))
        p.setBrush(QColor("#52C480"))
        p.drawEllipse(QPointF(0, 0), 15.5, 14.0)
        f = QFont("Arial Black", 12)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(-18, -14, 36, 28), Qt.AlignCenter, "OK!")
        p.restore()

    elif key == "shy":
        pulse = 0.72 + 0.28 * math.sin(t * 5.0)
        p.setPen(QPen(QColor(245, 108, 145, int(255 * pulse)), 2.5, Qt.SolidLine, Qt.RoundCap))
        for bx in (-13.0, 13.0):
            for k in (-3.5, 0.0, 3.5):
                p.drawLine(QPointF(bx + k - 1.5, 4.5), QPointF(bx + k + 1.5, -1.5))
        # Cute happy ^ ^ eyes above blush
        p.setPen(QPen(INK, 2.4, Qt.SolidLine, Qt.RoundCap))
        for ex in (-10.0, 10.0):
            ep = QPainterPath()
            ep.moveTo(ex - 4.5, -4.0)
            ep.quadTo(ex, -10.5, ex + 4.5, -4.0)
            p.drawPath(ep)

    elif key == "anger":
        pulse = 1.0 + 0.17 * abs(math.sin(t * 10.5))
        p.save()
        p.scale(pulse, pulse)
        pen = QPen(QColor("#E32636"), 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        for sx, sy in [(-1, -1), (1, -1), (-1, 1), (1, 1)]:
            ap = QPainterPath()
            ap.moveTo(sx * 4, sy * 12)
            ap.quadTo(sx * 4, sy * 4, sx * 12, sy * 4)
            p.drawPath(ap)
        p.restore()

    elif key == "omg":
        jit = math.sin(t * 28.0) * 1.4
        p.save()
        p.translate(jit, 0)
        f = QFont("Arial Black", 19)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#D92638"))
        p.drawText(QRectF(-24, -18, 48, 36), Qt.AlignCenter, "!!")
        p.setPen(QPen(QColor("#1B1E28"), 2.0, Qt.SolidLine, Qt.RoundCap))
        for ang in (0.0, math.pi, 0.55, -0.55, math.pi + 0.55, math.pi - 0.55):
            p.drawLine(QPointF(math.cos(ang) * 17, math.sin(ang) * 11), QPointF(math.cos(ang) * 22, math.sin(ang) * 14))
        p.restore()

    elif key == "smug":
        f = QFont("Arial Black", 16)
        f.setBold(True)
        p.setFont(f)
        p.setPen(INK)
        p.drawText(QRectF(-22, -16, 44, 34), Qt.AlignCenter, ":3")
        sp = 0.6 + 0.4 * abs(math.sin(t * 5.0))
        p.save()
        p.translate(14, -9)
        p.rotate(t * 75.0)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#F2B84B"))
        p.drawPath(_star4_path(0, 0, 7.0 * sp, 2.1 * sp))
        p.restore()

    elif key == "fish":
        bob = math.sin(t * 5.2) * 2.5
        p.save()
        p.translate(0, bob)
        # Tail
        tail = QPolygonF([QPointF(10, 0), QPointF(19, -7.5), QPointF(19, 7.5)])
        p.setPen(QPen(QColor("#1D4B7A"), 1.6))
        p.setBrush(QColor("#5EB0F2"))
        p.drawPolygon(tail)
        # Body
        grad = QLinearGradient(-15, -8, -15, 8)
        grad.setColorAt(0.0, QColor("#A8DDFF"))
        grad.setColorAt(1.0, QColor("#398AD6"))
        p.setBrush(grad)
        p.drawEllipse(QPointF(-3.0, 0.0), 14.0, 8.2)
        p.setPen(Qt.NoPen)
        p.setBrush(INK)
        p.drawEllipse(QPointF(-10.5, -2.0), 2.1, 2.1)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(-11.1, -2.6), 0.7, 0.7)
        p.restore()

    elif key == "fire":
        fl = 1.0 + 0.12 * math.sin(t * 14.0)
        p.save()
        p.translate(0, 2)
        p.scale(1.0, fl)
        outer = QPainterPath()
        outer.moveTo(0, -16)
        outer.cubicTo(11, -7, 15, 5, 8, 12)
        outer.cubicTo(4, 15, -4, 15, -8, 12)
        outer.cubicTo(-15, 5, -10, -4, -3, -7)
        outer.quadTo(-4, -12, 0, -16)
        p.setPen(QPen(QColor("#B5240A"), 1.6))
        p.setBrush(QColor("#FF5B1F"))
        p.drawPath(outer)
        inner = QPainterPath()
        inner.moveTo(0, -6)
        inner.cubicTo(6, 0, 7, 8, 0, 11)
        inner.cubicTo(-7, 8, -6, 0, 0, -6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFE14D"))
        p.drawPath(inner)
        p.restore()

    elif key == "paw":
        bob = -2.2 * abs(math.sin(t * 6.0))
        p.save()
        p.translate(0, bob + 2.0)
        p.setPen(QPen(QColor("#A34768"), 1.5))
        p.setBrush(QColor("#FFA3C2"))
        p.drawEllipse(QPointF(0, 4.0), 9.0, 6.8)
        for dx, dy in [(-9.5, -5.0), (-3.5, -9.5), (3.5, -9.5), (9.5, -5.0)]:
            p.drawEllipse(QPointF(dx, dy), 3.6, 4.2)
        p.restore()

    elif key == "water":
        bob = math.sin(t * 5.0) * 1.8
        ring = (t * 1.3) % 1.0
        # Animated aqua ripple under drop
        p.setPen(QPen(QColor(54, 181, 240, int(190 * (1.0 - ring))), 1.8))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(0, 11.5), 5.0 + 13.0 * ring, 2.0 + 3.5 * ring)
        p.save()
        p.translate(0, bob - 1.5)
        dp = QPainterPath()
        dp.moveTo(0, -14)
        dp.cubicTo(11, -1, 11, 12, 0, 12)
        dp.cubicTo(-11, 12, -11, -1, 0, -14)
        grad = QLinearGradient(0, -14, 0, 12)
        grad.setColorAt(0.0, QColor("#B5F2FF"))
        grad.setColorAt(0.55, QColor("#2DB5F5"))
        grad.setColorAt(1.0, QColor("#1278C4"))
        p.setPen(QPen(QColor("#0E4E82"), 1.7))
        p.setBrush(grad)
        p.drawPath(dp)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 225))
        p.drawEllipse(QPointF(-3.4, 2.0), 2.3, 4.0)
        p.restore()

    elif key == "food":
        # Rising steam curls
        for i, sx in enumerate((-7.0, 0.0, 7.0)):
            phase = (t * 1.5 + i * 0.35) % 1.0
            sy = -6.0 - phase * 10.0
            al = int(200 * (1.0 - phase))
            p.setPen(QPen(QColor(180, 192, 212, al), 1.8, Qt.SolidLine, Qt.RoundCap))
            sp = QPainterPath()
            sp.moveTo(sx, sy + 5.0)
            sp.quadTo(sx + 3.5 * math.sin(t * 5.0 + i), sy + 2.0, sx, sy - 2.0)
            p.drawPath(sp)
        # Rice mound
        p.setPen(QPen(QColor("#9EA8B8"), 1.3))
        p.setBrush(QColor("#FFFDF7"))
        p.drawChord(QRectF(-13.0, -7.5, 26.0, 16.0), 0, 180 * 16)
        # Warm ceramic bowl
        grad = QLinearGradient(0, 0, 0, 14)
        grad.setColorAt(0.0, QColor("#FF8C5A"))
        grad.setColorAt(1.0, QColor("#D94A2A"))
        p.setPen(QPen(QColor("#7A2312"), 1.6))
        p.setBrush(grad)
        p.drawChord(QRectF(-15.0, -10.5, 30.0, 26.0), 180 * 16, 180 * 16)
        p.drawRoundedRect(QRectF(-7.5, 11.5, 15.0, 3.2), 1.4, 1.4)
        # Cute chopsticks
        p.setPen(QPen(QColor("#8C5427"), 2.0, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(2, -1), QPointF(16, -12))
        p.drawLine(QPointF(4, 1), QPointF(17, -7))

    elif key == "clock":
        wig = math.sin(t * 22.0) * 9.0
        p.save()
        p.rotate(wig)
        # Twin bells
        p.setPen(QPen(QColor("#9C6000"), 1.5))
        p.setBrush(QColor("#FFD24C"))
        p.drawEllipse(QPointF(-11.5, -10.5), 5.2, 4.6)
        p.drawEllipse(QPointF(11.5, -10.5), 5.2, 4.6)
        # Body
        p.setPen(QPen(QColor("#8C1E26"), 1.7))
        p.setBrush(QColor("#F04E58"))
        p.drawEllipse(QPointF(0, 1.0), 12.5, 12.5)
        # Dial face
        p.setPen(QPen(QColor("#8C1E26"), 1.0))
        p.setBrush(QColor("#FFFDF5"))
        p.drawEllipse(QPointF(0, 1.0), 9.2, 9.2)
        # Hands
        p.setPen(QPen(INK, 1.9, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(0, 1.0), QPointF(0, -4.8))
        p.drawLine(QPointF(0, 1.0), QPointF(4.8, 2.5))
        p.restore()


def draw_ro_emote(
    p: QPainter,
    emote: ROEmote,
    anchor_x: float,
    anchor_bottom_y: float,
    scale: float = 1.0,
) -> QRectF:
    """Draw bubble so its tail tip hovers at (anchor_x, anchor_bottom_y). Returns drawn bounding rect."""
    bw, bh, tail_h = 58.0, 44.0, 10.0
    pop = _spring_scale(emote.age)
    alpha = _fade_alpha(emote.age, emote.duration)
    if alpha <= 0.01 or pop <= 0.01:
        return QRectF()

    center_y = anchor_bottom_y - (tail_h + bh / 2.0) * scale
    p.save()
    p.setOpacity(p.opacity() * alpha)
    p.translate(anchor_x, center_y)
    # Pivot elastic pop slightly from bottom tail
    p.translate(0.0, (bh / 2.0 + tail_h) * scale)
    p.scale(scale * pop, scale * pop)
    p.translate(0.0, -(bh / 2.0 + tail_h))

    _draw_bubble(p, bw, bh, tail_h)
    _draw_icon(p, emote.key, emote.age)
    p.restore()

    return QRectF(
        anchor_x - (bw * scale) / 2.0,
        anchor_bottom_y - (bh + tail_h) * scale,
        bw * scale,
        (bh + tail_h) * scale,
    )


def render_showcase(out_path: Path) -> None:
    cols, rows = 7, 3
    cw, ch = 148, 134
    img = QImage(cols * cw, rows * ch, QImage.Format_ARGB32)
    img.fill(QColor("#1A1D26"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)

    f_lbl = QFont("Segoe UI", 9)
    f_lbl.setBold(True)
    f_cmd = QFont("Consolas", 8)

    for idx, (key, info) in enumerate(RO_EMOTES.items()):
        r = idx // cols
        c = idx % cols
        x0 = c * cw
        y0 = r * ch
        p.setPen(QPen(QColor("#2E3446"), 1))
        p.setBrush(QColor("#222634"))
        p.drawRoundedRect(QRectF(x0 + 6, y0 + 6, cw - 12, ch - 12), 12, 12)

        em = ROEmote(key=key, age=0.65, duration=3.0)
        draw_ro_emote(p, em, x0 + cw / 2.0, y0 + 82.0, scale=1.12)

        p.setFont(f_lbl)
        p.setPen(QColor("#F5F1E8"))
        p.drawText(QRectF(x0 + 8, y0 + 88, cw - 16, 20), Qt.AlignCenter, info["label"])
        p.setFont(f_cmd)
        p.setPen(QColor("#F2B84B"))
        p.drawText(QRectF(x0 + 8, y0 + 106, cw - 16, 18), Qt.AlignCenter, info["cmd"])

    p.end()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out_path))


if __name__ == "__main__":
    app = QGuiApplication.instance() or QGuiApplication([])
    out = Path(__file__).resolve().parent / "assets" / "qa" / "ro_emotes_showcase.png"
    render_showcase(out)
    print(f"[ok] Saved RO emotes showcase ({len(RO_EMOTES)} emotes) -> {out}")
