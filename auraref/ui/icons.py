"""Crisp vector icons drawn with QPainter for a consistent, ultra-clean minimal studio UI."""

from __future__ import annotations

from PyQt6.QtCore import Qt, QPointF, QRectF
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _make_icon(draw_fn, color: str = "#CBD2E0", size: int = 20) -> QIcon:
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2.0)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(QColor(color), 1.65, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    draw_fn(p, size)
    p.end()
    return QIcon(pixmap)


def icon_select(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        path = QPainterPath()
        path.moveTo(5, 3.5)
        path.lineTo(5, 15.5)
        path.lineTo(8.5, 12.2)
        path.lineTo(11.3, 17)
        path.lineTo(13.3, 16)
        path.lineTo(10.5, 11.2)
        path.lineTo(15.2, 11.2)
        path.closeSubpath()
        p.drawPath(path)
    return _make_icon(draw, color)


def icon_hand(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        p.drawRoundedRect(QRectF(6, 8, 8.5, 8.5), 3.5, 3.5)
        p.drawLine(QPointF(7.5, 8), QPointF(7.5, 4.5))
        p.drawLine(QPointF(10, 8), QPointF(10, 3.5))
        p.drawLine(QPointF(12.5, 8), QPointF(12.5, 4.8))
        p.drawLine(QPointF(6, 11.5), QPointF(4, 9.5))
    return _make_icon(draw, color)


def icon_eyedropper(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        # Diagonal pipette
        p.drawLine(QPointF(4.5, 15.5), QPointF(12.5, 7.5))
        p.drawLine(QPointF(10.5, 5.5), QPointF(14.5, 9.5))
        p.drawEllipse(QPointF(14.5, 5.5), 2.3, 2.3)
        p.drawLine(QPointF(4.5, 15.5), QPointF(3.5, 16.5))
        # Tiny droplet
        p.drawEllipse(QPointF(5.5, 14.5), 1.4, 1.4)
    return _make_icon(draw, color)


def icon_frame(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        p.drawLine(QPointF(6, 3), QPointF(6, 17))
        p.drawLine(QPointF(14, 3), QPointF(14, 17))
        p.drawLine(QPointF(3, 6), QPointF(17, 6))
        p.drawLine(QPointF(3, 14), QPointF(17, 14))
    return _make_icon(draw, color)


def icon_text(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        p.drawLine(QPointF(4.5, 4.5), QPointF(15.5, 4.5))
        p.drawLine(QPointF(10, 4.5), QPointF(10, 16))
        p.drawLine(QPointF(7.5, 16), QPointF(12.5, 16))
    return _make_icon(draw, color)


def icon_image(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        p.drawRoundedRect(QRectF(3.5, 4, 13, 12), 2.2, 2.2)
        p.drawEllipse(QPointF(7.5, 8), 1.2, 1.2)
        path = QPainterPath()
        path.moveTo(4, 14)
        path.lineTo(8.5, 10.5)
        path.lineTo(11.5, 13)
        path.lineTo(14, 11)
        path.lineTo(16, 13.5)
        p.drawPath(path)
    return _make_icon(draw, color)


def icon_layers(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        top = QPainterPath()
        top.moveTo(10, 3.5)
        top.lineTo(16.5, 7)
        top.lineTo(10, 10.5)
        top.lineTo(3.5, 7)
        top.closeSubpath()
        p.drawPath(top)

        mid = QPainterPath()
        mid.moveTo(3.5, 10.5)
        mid.lineTo(10, 14)
        mid.lineTo(16.5, 10.5)
        p.drawPath(mid)

        bot = QPainterPath()
        bot.moveTo(3.5, 13.8)
        bot.lineTo(10, 17.2)
        bot.lineTo(16.5, 13.8)
        p.drawPath(bot)
    return _make_icon(draw, color)


def icon_pin(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        p.drawLine(QPointF(7, 4), QPointF(13, 4))
        p.drawLine(QPointF(8, 4), QPointF(7, 10))
        p.drawLine(QPointF(12, 4), QPointF(13, 10))
        p.drawLine(QPointF(5.5, 10), QPointF(14.5, 10))
        p.drawLine(QPointF(10, 10), QPointF(10, 16.5))
    return _make_icon(draw, color)


def icon_palette(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        p.drawRoundedRect(QRectF(3.5, 5, 13, 10), 2.5, 2.5)
        p.drawLine(QPointF(7.8, 5), QPointF(7.8, 15))
        p.drawLine(QPointF(12.2, 5), QPointF(12.2, 15))
    return _make_icon(draw, color)


def icon_grid(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        p.setBrush(QColor(color))
        p.setPen(Qt.PenStyle.NoPen)
        for x in (5, 10, 15):
            for y in (5, 10, 15):
                p.drawEllipse(QPointF(x, y), 1.15, 1.15)
    return _make_icon(draw, color)


def icon_eye(open_eye: bool = True, color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        path = QPainterPath()
        path.moveTo(3, 10)
        path.quadTo(10, 4, 17, 10)
        path.quadTo(10, 16, 3, 10)
        p.drawPath(path)
        if open_eye:
            p.drawEllipse(QPointF(10, 10), 2.2, 2.2)
        else:
            p.drawLine(QPointF(4, 15.5), QPointF(16, 4.5))
    return _make_icon(draw, color)


def icon_lock(locked: bool = True, color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        p.drawRoundedRect(QRectF(5, 9, 10, 7.5), 2, 2)
        path = QPainterPath()
        if locked:
            path.moveTo(7, 9)
            path.lineTo(7, 6.5)
            path.arcTo(QRectF(7, 3.5, 6, 6), 180, -180)
            path.lineTo(13, 9)
        else:
            path.moveTo(7, 9)
            path.lineTo(7, 6.5)
            path.arcTo(QRectF(7, 3.5, 6, 6), 180, -140)
        p.drawPath(path)
    return _make_icon(draw, color)


def icon_plus(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        p.drawLine(QPointF(10, 4.5), QPointF(10, 15.5))
        p.drawLine(QPointF(4.5, 10), QPointF(15.5, 10))
    return _make_icon(draw, color)


def icon_trash(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        p.drawLine(QPointF(4.5, 6), QPointF(15.5, 6))
        p.drawLine(QPointF(8, 4), QPointF(12, 4))
        p.drawRoundedRect(QRectF(6, 6, 8, 10.5), 1.5, 1.5)
        p.drawLine(QPointF(8.7, 8.8), QPointF(8.7, 13.8))
        p.drawLine(QPointF(11.3, 8.8), QPointF(11.3, 13.8))
    return _make_icon(draw, color)


def icon_group(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        p.drawRoundedRect(QRectF(3.5, 3.5, 7, 7), 1.5, 1.5)
        p.drawRoundedRect(QRectF(9.5, 9.5, 7, 7), 1.5, 1.5)
    return _make_icon(draw, color)


def icon_crop(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        p.drawLine(QPointF(6.5, 3.5), QPointF(6.5, 13.5))
        p.drawLine(QPointF(6.5, 13.5), QPointF(16.5, 13.5))
        p.drawLine(QPointF(3.5, 6.5), QPointF(13.5, 6.5))
        p.drawLine(QPointF(13.5, 6.5), QPointF(13.5, 16.5))
    return _make_icon(draw, color)


def icon_save(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        p.drawRoundedRect(QRectF(4, 4, 12, 12), 2, 2)
        p.drawRect(QRectF(7, 4, 6, 4))
        p.drawRect(QRectF(7, 11, 6, 5))
    return _make_icon(draw, color)


def icon_folder(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        path = QPainterPath()
        path.moveTo(3.5, 6)
        path.lineTo(8, 6)
        path.lineTo(9.5, 7.5)
        path.lineTo(16.5, 7.5)
        path.lineTo(16.5, 15.5)
        path.lineTo(3.5, 15.5)
        path.closeSubpath()
        p.drawPath(path)
    return _make_icon(draw, color)


def icon_frameless(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        p.drawRoundedRect(QRectF(3.5, 4.5, 13, 11), 2, 2)
        p.drawLine(QPointF(6, 7.5), QPointF(9, 7.5))
        p.drawLine(QPointF(11, 12.5), QPointF(14, 12.5))
    return _make_icon(draw, color)


def icon_arrange(color="#CBD2E0") -> QIcon:
    def draw(p: QPainter, s: int):
        p.drawRoundedRect(QRectF(3.5, 3.5, 5.5, 7), 1.2, 1.2)
        p.drawRoundedRect(QRectF(11, 3.5, 5.5, 4.5), 1.2, 1.2)
        p.drawRoundedRect(QRectF(3.5, 12.5, 5.5, 4), 1.2, 1.2)
        p.drawRoundedRect(QRectF(11, 10, 5.5, 6.5), 1.2, 1.2)
    return _make_icon(draw, color)


def icon_settings(color="#CBD2E0") -> QIcon:
    import math

    def draw(p: QPainter, s: int):
        cx, cy = 10.0, 10.0
        # Inner ring
        p.drawEllipse(QPointF(cx, cy), 2.6, 2.6)
        # Outer gear ring with 8 crisp minimalist teeth
        outer_r = 5.4
        tooth_r = 7.4
        p.drawEllipse(QPointF(cx, cy), outer_r, outer_r)
        for i in range(8):
            ang = math.radians(i * 45.0)
            x1 = cx + math.cos(ang) * (outer_r + 0.3)
            y1 = cy + math.sin(ang) * (outer_r + 0.3)
            x2 = cx + math.cos(ang) * tooth_r
            y2 = cy + math.sin(ang) * tooth_r
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    return _make_icon(draw, color)
