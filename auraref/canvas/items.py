"""Canvas graphics items: ReferenceImageItem, TextNoteItem, FrameItem, PaletteCardItem, LoadingPlaceholderItem."""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QCursor,
    QFont,
    QFontMetricsF,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QTransform,
)
from PyQt6.QtWidgets import (
    QGraphicsItem,
    QGraphicsObject,
    QGraphicsTextItem,
    QStyleOptionGraphicsItem,
    QWidget,
)

from auraref.i18n import tr
from auraref.core.models import ColorSwatch, MAIN_LAYER_ID, new_id
from auraref.theme import Palette, qcolor


def _view_scale(painter: QPainter) -> float:
    t = painter.worldTransform()
    sx = math.hypot(t.m11(), t.m21())
    return max(0.05, sx)


class BaseBoardItem(QGraphicsObject):
    """Common base for all selectable, layer-aware items on the board."""

    item_type: str = "base"

    def __init__(self, item_id: Optional[str] = None, layer_id: str = MAIN_LAYER_ID):
        super().__init__()
        self.item_id: str = item_id or new_id(self.item_type)
        self.layer_id: str = layer_id
        self.parent_frame_id: Optional[str] = None
        self.group_id: Optional[str] = None
        self.display_name: str = self.item_type.capitalize()
        self.locked: bool = False
        self.local_z: float = 0.0

        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        self._hovered = False

    def set_locked(self, locked: bool):
        self.locked = locked
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, not locked)
        self.update()

    def hoverEnterEvent(self, event):
        self._hovered = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self._hovered = False
        self.update()
        super().hoverLeaveEvent(event)

    def to_record(self) -> dict:
        return {
            "item_id": self.item_id,
            "item_type": self.item_type,
            "layer_id": self.layer_id,
            "parent_frame_id": self.parent_frame_id,
            "group_id": self.group_id,
            "display_name": self.display_name,
            "locked": self.locked,
            "local_z": self.local_z,
            "x": float(self.pos().x()),
            "y": float(self.pos().y()),
            "scale": float(self.scale()),
            "rotation": float(self.rotation()),
            "opacity": float(self.opacity()),
        }


# ---------------------------------------------------------------------------
# 1. ReferenceImageItem — core image item with interactive handles & crop mode
# ---------------------------------------------------------------------------
class ReferenceImageItem(BaseBoardItem):
    item_type = "image"

    HANDLE_NONE = ""
    HANDLE_TL = "tl"
    HANDLE_TR = "tr"
    HANDLE_BL = "bl"
    HANDLE_BR = "br"
    HANDLE_ROTATE = "rot"
    # Crop-only edge handles
    HANDLE_T = "t"
    HANDLE_B = "b"
    HANDLE_L = "l"
    HANDLE_R = "r"

    def __init__(
        self,
        png_bytes: bytes,
        filename: str = "Reference",
        source_url: str = "",
        item_id: Optional[str] = None,
        layer_id: str = MAIN_LAYER_ID,
    ):
        super().__init__(item_id=item_id, layer_id=layer_id)
        self.png_bytes: bytes = png_bytes
        self.filename: str = filename
        self.source_url: str = source_url
        self.display_name: str = filename or "Reference"

        self._qimage = QImage()
        self._qimage.loadFromData(png_bytes, "PNG")
        self._pixmap = QPixmap.fromImage(self._qimage)
        self._gray_pixmap: Optional[QPixmap] = None

        self.img_width = max(1, self._pixmap.width())
        self.img_height = max(1, self._pixmap.height())

        # Non-destructive attributes
        self.crop_rect = QRectF(0, 0, self.img_width, self.img_height)
        self.grayscale: bool = False
        self.flip_h: bool = False
        self.flip_v: bool = False
        self.smooth_transform: bool = True

        # Interactive handle / crop state
        self.crop_mode: bool = False
        self._crop_backup: Optional[QRectF] = None
        self._active_handle: str = self.HANDLE_NONE
        self._drag_start_scene: QPointF = QPointF()
        self._drag_start_pos: QPointF = QPointF()
        self._drag_start_scale: float = 1.0
        self._drag_start_rot: float = 0.0
        self._drag_start_crop: QRectF = QRectF()
        self._drag_anchor_scene: QPointF = QPointF()
        self._drag_anchor_local: QPointF = QPointF()
        self._drag_start_dist: float = 1.0
        self._drag_start_angle: float = 0.0
        self._show_angle_hud: bool = False

        self.setTransformOriginPoint(self.img_width / 2.0, self.img_height / 2.0)

    def _active_rect(self) -> QRectF:
        if self.crop_mode:
            return QRectF(0, 0, self.img_width, self.img_height)
        return QRectF(self.crop_rect)

    def _current_pixmap(self) -> QPixmap:
        if not self.grayscale:
            return self._pixmap
        if self._gray_pixmap is None:
            gray_img = self._qimage.convertToFormat(QImage.Format.Format_Grayscale8)
            if self._qimage.hasAlphaChannel():
                gray_rgba = gray_img.convertToFormat(QImage.Format.Format_ARGB32)
                gray_rgba.setAlphaChannel(self._qimage.convertToFormat(QImage.Format.Format_Alpha8))
                self._gray_pixmap = QPixmap.fromImage(gray_rgba)
            else:
                self._gray_pixmap = QPixmap.fromImage(gray_img)
        return self._gray_pixmap

    def set_grayscale(self, enabled: bool):
        self.grayscale = enabled
        self.update()

    def set_flip(self, flip_h: Optional[bool] = None, flip_v: Optional[bool] = None):
        if flip_h is not None:
            self.flip_h = flip_h
        if flip_v is not None:
            self.flip_v = flip_v
        self.update()

    def set_smooth(self, smooth: bool):
        self.smooth_transform = smooth
        self.update()

    def set_crop_rect(self, rect: QRectF):
        self.prepareGeometryChange()
        x = max(0.0, min(rect.left(), self.img_width - 10.0))
        y = max(0.0, min(rect.top(), self.img_height - 10.0))
        r = max(x + 10.0, min(rect.right(), float(self.img_width)))
        b = max(y + 10.0, min(rect.bottom(), float(self.img_height)))
        self.crop_rect = QRectF(x, y, r - x, b - y)
        self.setTransformOriginPoint(self.crop_rect.center())
        self.update()

    def enter_crop_mode(self):
        if self.crop_mode or self.locked:
            return
        self.prepareGeometryChange()
        self._crop_backup = QRectF(self.crop_rect)
        self.crop_mode = True
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, False)
        self.update()

    def exit_crop_mode(self, commit: bool = True):
        if not self.crop_mode:
            return
        old_crop = self._crop_backup
        self.prepareGeometryChange()
        if not commit and old_crop is not None:
            self.crop_rect = QRectF(old_crop)
        self.crop_mode = False
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, not self.locked)
        self.setTransformOriginPoint(self.crop_rect.center())
        self.update()
        if commit and old_crop is not None and old_crop != self.crop_rect:
            scene = self.scene()
            if scene and hasattr(scene, "record_crop_change"):
                scene.record_crop_change(self, old_crop, QRectF(self.crop_rect))

    def reset_crop(self):
        old_crop = QRectF(self.crop_rect)
        full = QRectF(0, 0, self.img_width, self.img_height)
        if old_crop != full:
            self.set_crop_rect(full)
            scene = self.scene()
            if scene and hasattr(scene, "record_crop_change"):
                scene.record_crop_change(self, old_crop, full)

    def _handle_margin_local(self) -> float:
        s = self.scale() or 1.0
        # Generous padding for handles + rotation knob even when zoomed out
        return max(36.0 / s, 28.0)

    def boundingRect(self) -> QRectF:
        r = self._active_rect()
        pad = self._handle_margin_local() if (self.isSelected() or self.crop_mode) else 4.0
        return r.adjusted(-pad, -pad * 1.4, pad, pad)

    def shape(self) -> QPainterPath:
        path = QPainterPath()
        if self.isSelected() or self.crop_mode:
            path.addRect(self.boundingRect())
        else:
            path.addRect(self._active_rect())
        return path

    def _current_view_zoom(self) -> float:
        scene = self.scene()
        if scene and scene.views():
            t = scene.views()[0].transform()
            return max(0.05, math.hypot(t.m11(), t.m21()))
        return 1.0

    def _handle_positions(self) -> dict:
        r = self.crop_rect if self.crop_mode else self._active_rect()
        total_scale = max(0.05, self.scale() * self._current_view_zoom())
        rot_offset = 24.0 / total_scale
        pts = {
            self.HANDLE_TL: r.topLeft(),
            self.HANDLE_TR: r.topRight(),
            self.HANDLE_BL: r.bottomLeft(),
            self.HANDLE_BR: r.bottomRight(),
        }
        if self.crop_mode:
            pts[self.HANDLE_T] = QPointF(r.center().x(), r.top())
            pts[self.HANDLE_B] = QPointF(r.center().x(), r.bottom())
            pts[self.HANDLE_L] = QPointF(r.left(), r.center().y())
            pts[self.HANDLE_R] = QPointF(r.right(), r.center().y())
        else:
            pts[self.HANDLE_ROTATE] = QPointF(r.center().x(), r.top() - rot_offset)
        return pts

    def _hit_test_handle(self, local_pos: QPointF) -> str:
        if self.locked:
            return self.HANDLE_NONE
        if not self.crop_mode:
            scene = self.scene()
            if not self.isSelected() or (scene and len(scene.selectedItems()) > 1):
                return self.HANDLE_NONE

        total_scale = max(0.05, self.scale() * self._current_view_zoom())
        hit_r = 11.0 / total_scale
        for name, pt in self._handle_positions().items():
            if math.hypot(local_pos.x() - pt.x(), local_pos.y() - pt.y()) <= hit_r:
                return name
        return self.HANDLE_NONE

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: Optional[QWidget] = None):
        vs = _view_scale(painter)
        inv = 1.0 / vs
        pixmap = self._current_pixmap()

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self.smooth_transform)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Apply flip around the center of the full image
        if self.flip_h or self.flip_v:
            cx = self.img_width / 2.0
            cy = self.img_height / 2.0
            painter.translate(cx, cy)
            painter.scale(-1.0 if self.flip_h else 1.0, -1.0 if self.flip_v else 1.0)
            painter.translate(-cx, -cy)

        if self.crop_mode:
            full_rect = QRectF(0, 0, self.img_width, self.img_height)
            painter.drawPixmap(full_rect, pixmap, full_rect)
        else:
            # Map crop_rect cleanly even if flipped
            src_rect = QRectF(self.crop_rect)
            if self.flip_h:
                src_rect = QRectF(
                    self.img_width - self.crop_rect.right(),
                    src_rect.top(),
                    src_rect.width(),
                    src_rect.height(),
                )
            if self.flip_v:
                src_rect = QRectF(
                    src_rect.left(),
                    self.img_height - self.crop_rect.bottom(),
                    src_rect.width(),
                    src_rect.height(),
                )
            painter.drawPixmap(src_rect, pixmap, src_rect)
        painter.restore()

        # Subtle hover hairline
        if self._hovered and not self.isSelected() and not self.crop_mode:
            painter.save()
            pen = QPen(qcolor(Palette.ACCENT, 130), 1.3 * inv)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(self._active_rect())
            painter.restore()

        # Crop overlay UI
        if self.crop_mode:
            self._paint_crop_overlay(painter, inv)
            return

        # Selection border + handles (for single selection)
        if self.isSelected():
            r = self._active_rect()
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            border_color = qcolor(Palette.ACCENT_GOLD if self.locked else Palette.ACCENT)
            painter.setPen(QPen(border_color, 1.5 * inv))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(r)

            scene = self.scene()
            single_selected = (scene is None) or (len(scene.selectedItems()) == 1)
            if single_selected and not self.locked:
                pts = self._handle_positions()
                # Stem to rotation knob
                rot_pt = pts[self.HANDLE_ROTATE]
                top_mid = QPointF(r.center().x(), r.top())
                painter.setPen(QPen(qcolor(Palette.ACCENT, 190), 1.2 * inv))
                painter.drawLine(top_mid, rot_pt)

                # Rotation circle handle
                rad = 4.8 * inv
                painter.setPen(QPen(qcolor(Palette.ACCENT), 1.6 * inv))
                painter.setBrush(QBrush(QColor("#14171F")))
                painter.drawEllipse(rot_pt, rad, rad)

                # Corner square handles
                hs = 4.4 * inv
                painter.setBrush(QBrush(QColor("#F4F6FB")))
                painter.setPen(QPen(qcolor(Palette.ACCENT), 1.5 * inv))
                for key in (self.HANDLE_TL, self.HANDLE_TR, self.HANDLE_BL, self.HANDLE_BR):
                    p = pts[key]
                    painter.drawRoundedRect(QRectF(p.x() - hs, p.y() - hs, hs * 2, hs * 2), 1.8 * inv, 1.8 * inv)

                # Live rotation readout badge
                if self._show_angle_hud:
                    badge_pos = rot_pt + QPointF(14 * inv, -10 * inv)
                    txt = f"{self.rotation() % 360:.1f}°"
                    font = QFont("Segoe UI", 9)
                    painter.save()
                    painter.translate(badge_pos)
                    painter.scale(inv, inv)
                    painter.setFont(font)
                    fm = QFontMetricsF(font)
                    bw = fm.horizontalAdvance(txt) + 12
                    bh = fm.height() + 6
                    painter.setPen(QPen(qcolor(Palette.BORDER_DEFAULT), 1))
                    painter.setBrush(QBrush(QColor(22, 25, 34, 235)))
                    painter.drawRoundedRect(QRectF(0, 0, bw, bh), 5, 5)
                    painter.setPen(QColor(Palette.TEXT_PRIMARY))
                    painter.drawText(QRectF(0, 0, bw, bh), Qt.AlignmentFlag.AlignCenter, txt)
                    painter.restore()
            painter.restore()

    def _paint_crop_overlay(self, painter: QPainter, inv: float):
        full = QRectF(0, 0, self.img_width, self.img_height)
        cr = self.crop_rect
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Darken excluded regions
        outer = QPainterPath()
        outer.addRect(full)
        inner = QPainterPath()
        inner.addRect(cr)
        scrim = outer.subtracted(inner)
        painter.fillPath(scrim, QColor(8, 10, 14, 178))

        # Rule of thirds grid
        painter.setPen(QPen(QColor(255, 255, 255, 65), 1.0 * inv))
        for i in (1, 2):
            gx = cr.left() + cr.width() * i / 3.0
            gy = cr.top() + cr.height() * i / 3.0
            painter.drawLine(QPointF(gx, cr.top()), QPointF(gx, cr.bottom()))
            painter.drawLine(QPointF(cr.left(), gy), QPointF(cr.right(), gy))

        # Crisp crop frame border
        painter.setPen(QPen(QColor("#FFFFFF"), 1.6 * inv))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(cr)

        # Handles
        hs = 5.0 * inv
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.setPen(QPen(qcolor(Palette.ACCENT), 1.5 * inv))
        for pt in self._handle_positions().values():
            painter.drawRoundedRect(QRectF(pt.x() - hs, pt.y() - hs, hs * 2, hs * 2), 1.8 * inv, 1.8 * inv)
        painter.restore()

    def hoverMoveEvent(self, event):
        h = self._hit_test_handle(event.pos())
        if h in (self.HANDLE_TL, self.HANDLE_BR):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif h in (self.HANDLE_TR, self.HANDLE_BL):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif h in (self.HANDLE_T, self.HANDLE_B):
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        elif h in (self.HANDLE_L, self.HANDLE_R):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif h == self.HANDLE_ROTATE:
            self.setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.unsetCursor()
        super().hoverMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            h = self._hit_test_handle(event.pos())
            if h != self.HANDLE_NONE:
                self._active_handle = h
                self._drag_start_scene = event.scenePos()
                self._drag_start_pos = QPointF(self.pos())
                self._drag_start_scale = float(self.scale())
                self._drag_start_rot = float(self.rotation())
                self._drag_start_crop = QRectF(self.crop_rect)

                if self.crop_mode:
                    event.accept()
                    return

                if h == self.HANDLE_ROTATE:
                    self._show_angle_hud = True
                    center_scene = self.mapToScene(self.transformOriginPoint())
                    self._drag_anchor_scene = center_scene
                    v = event.scenePos() - center_scene
                    self._drag_start_angle = math.degrees(math.atan2(v.y(), v.x()))
                else:
                    # Opposite corner stays pinned unless Alt is held
                    r = self._active_rect()
                    opp_map = {
                        self.HANDLE_TL: r.bottomRight(),
                        self.HANDLE_TR: r.bottomLeft(),
                        self.HANDLE_BL: r.topRight(),
                        self.HANDLE_BR: r.topLeft(),
                    }
                    use_center = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
                    anchor_local = r.center() if use_center else opp_map[h]
                    self._drag_anchor_local = anchor_local
                    self._drag_anchor_scene = self.mapToScene(anchor_local)
                    self._drag_start_dist = max(
                        1.0,
                        math.hypot(
                            event.scenePos().x() - self._drag_anchor_scene.x(),
                            event.scenePos().y() - self._drag_anchor_scene.y(),
                        ),
                    )
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._active_handle != self.HANDLE_NONE:
            if self.crop_mode:
                self._update_crop_drag(event.pos())
                event.accept()
                return

            if self._active_handle == self.HANDLE_ROTATE:
                v = event.scenePos() - self._drag_anchor_scene
                cur_angle = math.degrees(math.atan2(v.y(), v.x()))
                new_rot = self._drag_start_rot + (cur_angle - self._drag_start_angle)
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    new_rot = round(new_rot / 15.0) * 15.0
                self.setRotation(new_rot)
                self.update()
            else:
                cur_dist = max(
                    4.0,
                    math.hypot(
                        event.scenePos().x() - self._drag_anchor_scene.x(),
                        event.scenePos().y() - self._drag_anchor_scene.y(),
                    ),
                )
                ratio = cur_dist / self._drag_start_dist
                new_scale = max(0.03, min(30.0, self._drag_start_scale * ratio))
                self.setScale(new_scale)
                # Keep anchor pinned at exact original scene position
                after_anchor = self.mapToScene(self._drag_anchor_local)
                delta = self._drag_anchor_scene - after_anchor
                self.setPos(self.pos() + delta)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._active_handle != self.HANDLE_NONE:
            h = self._active_handle
            self._active_handle = self.HANDLE_NONE
            self._show_angle_hud = False
            self.update()

            if not self.crop_mode:
                scene = self.scene()
                if scene and hasattr(scene, "record_transform_change"):
                    changed = (
                        self.pos() != self._drag_start_pos
                        or abs(self.scale() - self._drag_start_scale) > 1e-5
                        or abs(self.rotation() - self._drag_start_rot) > 1e-4
                    )
                    if changed:
                        scene.record_transform_change(
                            self,
                            (self._drag_start_pos, self._drag_start_scale, self._drag_start_rot),
                            (QPointF(self.pos()), float(self.scale()), float(self.rotation())),
                        )
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _update_crop_drag(self, local_pos: QPointF):
        r = QRectF(self.crop_rect)
        min_sz = 16.0
        x = max(0.0, min(local_pos.x(), float(self.img_width)))
        y = max(0.0, min(local_pos.y(), float(self.img_height)))
        h = self._active_handle

        if h in (self.HANDLE_TL, self.HANDLE_BL, self.HANDLE_L):
            r.setLeft(min(x, r.right() - min_sz))
        if h in (self.HANDLE_TR, self.HANDLE_BR, self.HANDLE_R):
            r.setRight(max(x, r.left() + min_sz))
        if h in (self.HANDLE_TL, self.HANDLE_TR, self.HANDLE_T):
            r.setTop(min(y, r.bottom() - min_sz))
        if h in (self.HANDLE_BL, self.HANDLE_BR, self.HANDLE_B):
            r.setBottom(max(y, r.top() + min_sz))

        self.crop_rect = r
        self.update()

    def to_record(self) -> dict:
        rec = super().to_record()
        rec.update(
            {
                "filename": self.filename,
                "source_url": self.source_url,
                "crop": [
                    self.crop_rect.x(),
                    self.crop_rect.y(),
                    self.crop_rect.width(),
                    self.crop_rect.height(),
                ],
                "grayscale": self.grayscale,
                "flip_h": self.flip_h,
                "flip_v": self.flip_v,
                "smooth_transform": self.smooth_transform,
            }
        )
        return rec


# ---------------------------------------------------------------------------
# 2. FrameItem — Figma/Miro-style artboard container for grouping by theme
# ---------------------------------------------------------------------------
class FrameItem(BaseBoardItem):
    item_type = "frame"

    def __init__(
        self,
        title: str = "New Frame",
        width: float = 520.0,
        height: float = 380.0,
        accent_color: str = "#5C82E6",
        item_id: Optional[str] = None,
        layer_id: str = MAIN_LAYER_ID,
    ):
        super().__init__(item_id=item_id, layer_id=layer_id)
        self.title = title
        self.display_name = title
        self.frame_rect = QRectF(0, 0, max(120.0, width), max(90.0, height))
        self.accent_color = accent_color
        self.drop_highlight = False

        self._resize_handle = ""
        self._drag_start_rect = QRectF()
        self._drag_start_pos = QPointF()
        self._last_pos = QPointF()
        self._is_dragging_frame = False

    def set_title(self, title: str):
        self.title = title.strip() or "Frame"
        self.display_name = self.title
        self.update()

    def set_frame_size(self, w: float, h: float):
        self.prepareGeometryChange()
        self.frame_rect = QRectF(0, 0, max(120.0, w), max(90.0, h))
        self.update()

    def scene_content_rect(self) -> QRectF:
        return self.mapRectToScene(self.frame_rect)

    def boundingRect(self) -> QRectF:
        # Include top label header area
        return self.frame_rect.adjusted(-16, -34, 16, 16)

    def shape(self) -> QPainterPath:
        path = QPainterPath()
        path.addRect(self.frame_rect)
        # Also make header clickable
        path.addRect(QRectF(0, -30, min(self.frame_rect.width(), 260), 30))
        return path

    def _current_view_zoom(self) -> float:
        scene = self.scene()
        if scene and scene.views():
            t = scene.views()[0].transform()
            return max(0.05, math.hypot(t.m11(), t.m21()))
        return 1.0

    def _hit_resize_handle(self, pos: QPointF) -> str:
        if self.locked or not self.isSelected():
            return ""
        r = self.frame_rect
        tol = 11.0 / self._current_view_zoom()
        corners = {
            "tl": r.topLeft(),
            "tr": r.topRight(),
            "bl": r.bottomLeft(),
            "br": r.bottomRight(),
        }
        for k, pt in corners.items():
            if math.hypot(pos.x() - pt.x(), pos.y() - pt.y()) <= tol:
                return k
        return ""

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: Optional[QWidget] = None):
        vs = _view_scale(painter)
        inv = 1.0 / vs
        r = self.frame_rect
        acc = QColor(self.accent_color)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Translucent studio frame surface
        fill = QColor(acc)
        fill.setAlpha(28 if self.drop_highlight else 16)
        painter.setBrush(QBrush(fill))

        border = QColor(acc)
        if self.drop_highlight:
            border.setAlpha(240)
            pen_w = 2.0 * inv
        elif self.isSelected():
            border = qcolor(Palette.ACCENT)
            pen_w = 1.8 * inv
        elif self._hovered:
            border.setAlpha(185)
            pen_w = 1.4 * inv
        else:
            border.setAlpha(110)
            pen_w = 1.15 * inv

        painter.setPen(QPen(border, pen_w))
        radius = min(12.0 * inv, 18.0)
        painter.drawRoundedRect(r, radius, radius)

        # Sleek Frame Title Pill above top-left corner (screen-space crisp!)
        painter.save()
        painter.translate(r.topLeft())
        painter.scale(inv, inv)

        font = QFont("Segoe UI Variable", 10, QFont.Weight.DemiBold)
        if not font.exactMatch():
            font = QFont("Segoe UI", 10, QFont.Weight.DemiBold)
        painter.setFont(font)
        fm = QFontMetricsF(font)
        label_w = min(max(fm.horizontalAdvance(self.title) + 24, 60), max(120, r.width() * vs))
        pill = QRectF(0, -28, label_w, 22)

        pill_bg = QColor(24, 27, 35, 225)
        painter.setBrush(QBrush(pill_bg))
        pill_border = QColor(acc)
        pill_border.setAlpha(200 if self.isSelected() else 120)
        painter.setPen(QPen(pill_border, 1.0))
        painter.drawRoundedRect(pill, 6, 6)

        # Color dot
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(acc))
        painter.drawEllipse(QPointF(10, -17), 3.3, 3.3)

        # Title text
        painter.setPen(QColor(Palette.TEXT_PRIMARY))
        elided = fm.elidedText(self.title, Qt.TextElideMode.ElideRight, label_w - 24)
        painter.drawText(QRectF(18, -28, label_w - 22, 22), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided)
        painter.restore()

        # Resize corner handles when selected
        if self.isSelected() and not self.locked:
            hs = 4.4 * inv
            painter.setBrush(QBrush(QColor("#F4F6FB")))
            painter.setPen(QPen(qcolor(Palette.ACCENT), 1.5 * inv))
            for pt in (r.topLeft(), r.topRight(), r.bottomLeft(), r.bottomRight()):
                painter.drawRoundedRect(QRectF(pt.x() - hs, pt.y() - hs, hs * 2, hs * 2), 1.8 * inv, 1.8 * inv)

        painter.restore()

    def hoverMoveEvent(self, event):
        h = self._hit_resize_handle(event.pos())
        if h in ("tl", "br"):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif h in ("tr", "bl"):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        else:
            self.unsetCursor()
        super().hoverMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            h = self._hit_resize_handle(event.pos())
            if h:
                self._resize_handle = h
                self._drag_start_rect = QRectF(self.frame_rect)
                self._drag_start_pos = QPointF(self.pos())
                event.accept()
                return
            self._last_pos = QPointF(self.pos())
            self._is_dragging_frame = True
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._resize_handle:
            p = event.pos()
            r = QRectF(self.frame_rect)
            min_w, min_h = 140.0, 100.0
            self.prepareGeometryChange()

            if self._resize_handle == "br":
                r.setWidth(max(min_w, p.x()))
                r.setHeight(max(min_h, p.y()))
                self.frame_rect = r
            elif self._resize_handle == "tr":
                r.setWidth(max(min_w, p.x()))
                dy = min(p.y(), r.height() - min_h)
                self.setPos(self.pos() + QPointF(0, dy))
                self.frame_rect = QRectF(0, 0, r.width(), r.height() - dy)
            elif self._resize_handle == "bl":
                dx = min(p.x(), r.width() - min_w)
                self.setPos(self.pos() + QPointF(dx, 0))
                self.frame_rect = QRectF(0, 0, r.width() - dx, max(min_h, p.y()))
            elif self._resize_handle == "tl":
                dx = min(p.x(), r.width() - min_w)
                dy = min(p.y(), r.height() - min_h)
                self.setPos(self.pos() + QPointF(dx, dy))
                self.frame_rect = QRectF(0, 0, r.width() - dx, r.height() - dy)
            self.update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._resize_handle:
            self._resize_handle = ""
            scene = self.scene()
            if scene and hasattr(scene, "record_frame_resize"):
                if self.frame_rect != self._drag_start_rect or self.pos() != self._drag_start_pos:
                    scene.record_frame_resize(
                        self,
                        (self._drag_start_pos, self._drag_start_rect),
                        (QPointF(self.pos()), QRectF(self.frame_rect)),
                    )
            event.accept()
            return
        self._is_dragging_frame = False
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        # Double-click on header pill renames the frame
        if event.pos().y() < 12:
            scene = self.scene()
            if scene and hasattr(scene, "request_rename_frame"):
                scene.request_rename_frame(self)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            scene = self.scene()
            if self._is_dragging_frame and scene and hasattr(scene, "move_frame_children"):
                delta = value - self._last_pos
                self._last_pos = QPointF(value)
                if not delta.isNull():
                    scene.move_frame_children(self.item_id, delta)
            else:
                self._last_pos = QPointF(value)
        return super().itemChange(change, value)

    def to_record(self) -> dict:
        rec = super().to_record()
        rec.update(
            {
                "title": self.title,
                "width": float(self.frame_rect.width()),
                "height": float(self.frame_rect.height()),
                "accent_color": self.accent_color,
            }
        )
        return rec


# ---------------------------------------------------------------------------
# 3. PaletteCardItem — Visual mini-palette card placed right next to references
# ---------------------------------------------------------------------------
class PaletteCardItem(BaseBoardItem):
    item_type = "palette"

    def __init__(
        self,
        swatches: Optional[List[ColorSwatch]] = None,
        title: str = "Color Palette",
        vertical: bool = False,
        item_id: Optional[str] = None,
        layer_id: str = MAIN_LAYER_ID,
    ):
        super().__init__(item_id=item_id, layer_id=layer_id)
        self.swatches: List[ColorSwatch] = list(swatches or [])
        self.title: str = title
        self.display_name = title
        self.vertical: bool = vertical
        self._hover_swatch_idx: int = -1
        self._swatch_w = 56.0
        self._swatch_h = 64.0
        self._header_h = 26.0
        self._pad = 10.0
        self._gap = 6.0

    def add_swatch(self, swatch: ColorSwatch):
        self.prepareGeometryChange()
        self.swatches.append(swatch)
        self.update()

    def remove_swatch(self, idx: int):
        if 0 <= idx < len(self.swatches):
            self.prepareGeometryChange()
            self.swatches.pop(idx)
            self.update()

    def toggle_orientation(self):
        self.prepareGeometryChange()
        self.vertical = not self.vertical
        self.update()

    def _card_rect(self) -> QRectF:
        n = max(1, len(self.swatches))
        if self.vertical:
            w = 148.0
            h = self._header_h + self._pad * 2 + n * 34.0 + max(0, n - 1) * self._gap
        else:
            w = max(140.0, self._pad * 2 + n * self._swatch_w + max(0, n - 1) * self._gap)
            h = self._header_h + self._pad * 2 + self._swatch_h
        return QRectF(0, 0, w, h)

    def _swatch_rects(self) -> List[QRectF]:
        rects: List[QRectF] = []
        y0 = self._header_h + self._pad
        for i in range(len(self.swatches)):
            if self.vertical:
                rects.append(QRectF(self._pad, y0 + i * (34.0 + self._gap), 148.0 - self._pad * 2, 34.0))
            else:
                rects.append(QRectF(self._pad + i * (self._swatch_w + self._gap), y0, self._swatch_w, self._swatch_h))
        return rects

    def boundingRect(self) -> QRectF:
        return self._card_rect().adjusted(-4, -4, 4, 4)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: Optional[QWidget] = None):
        r = self._card_rect()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Premium dark glass card body
        painter.setBrush(QBrush(QColor(22, 25, 32, 240)))
        border = qcolor(Palette.ACCENT) if self.isSelected() else qcolor(Palette.BORDER_DEFAULT)
        painter.setPen(QPen(border, 1.5 if self.isSelected() else 1.0))
        painter.drawRoundedRect(r, 11, 11)

        # Header title
        font_title = QFont("Segoe UI Variable", 9, QFont.Weight.DemiBold)
        if not font_title.exactMatch():
            font_title = QFont("Segoe UI", 9, QFont.Weight.DemiBold)
        painter.setFont(font_title)
        painter.setPen(QColor(Palette.TEXT_SECONDARY))
        painter.drawText(
            QRectF(self._pad, 5, r.width() - self._pad * 2, self._header_h - 4),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self.title,
        )

        # Swatch chips
        font_hex = QFont("Consolas", 8, QFont.Weight.DemiBold)
        painter.setFont(font_hex)
        for i, (sw, sr) in enumerate(zip(self.swatches, self._swatch_rects())):
            col = QColor(sw.hex_color)
            is_hov = (i == self._hover_swatch_idx)
            painter.setBrush(QBrush(col))
            painter.setPen(QPen(QColor("#FFFFFF") if is_hov else QColor(255, 255, 255, 32), 1.5 if is_hov else 0.8))
            painter.drawRoundedRect(sr, 7, 7)

            # Contrast-aware HEX text
            lum = 0.299 * col.red() + 0.587 * col.green() + 0.114 * col.blue()
            txt_col = QColor("#111318") if lum > 145 else QColor("#F5F7FA")
            painter.setPen(txt_col)
            if self.vertical:
                painter.drawText(
                    sr.adjusted(10, 0, -10, 0),
                    Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                    sw.hex_color.upper(),
                )
            else:
                painter.drawText(
                    sr.adjusted(2, 0, -2, -5),
                    Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignHCenter,
                    sw.hex_color.upper(),
                )

        if not self.swatches:
            painter.setPen(QColor(Palette.TEXT_MUTED))
            painter.drawText(
                QRectF(self._pad, self._header_h, r.width() - self._pad * 2, r.height() - self._header_h),
                Qt.AlignmentFlag.AlignCenter,
                "Empty palette",
            )
        painter.restore()

    def hoverMoveEvent(self, event):
        idx = -1
        for i, sr in enumerate(self._swatch_rects()):
            if sr.contains(event.pos()):
                idx = i
                break
        if idx != self._hover_swatch_idx:
            self._hover_swatch_idx = idx
            if idx >= 0:
                sw = self.swatches[idx]
                self.setCursor(Qt.CursorShape.PointingHandCursor)
                self.setToolTip(f"{sw.hex_color}  |  {sw.rgb_str}\nClick: Copy HEX  •  Shift+Click: Copy RGB")
            else:
                self.unsetCursor()
                self.setToolTip("")
            self.update()
        super().hoverMoveEvent(event)

    def hoverLeaveEvent(self, event):
        self._hover_swatch_idx = -1
        self.unsetCursor()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            for i, sr in enumerate(self._swatch_rects()):
                if sr.contains(event.pos()):
                    sw = self.swatches[i]
                    scene = self.scene()
                    if scene and hasattr(scene, "copy_swatch_to_clipboard"):
                        as_rgb = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                        scene.copy_swatch_to_clipboard(sw, as_rgb=as_rgb)
                    # Still allow dragging the card if user drags
                    break
        super().mousePressEvent(event)

    def to_record(self) -> dict:
        rec = super().to_record()
        rec.update(
            {
                "title": self.title,
                "vertical": self.vertical,
                "swatches": [s.to_dict() for s in self.swatches],
            }
        )
        return rec


# ---------------------------------------------------------------------------
# 4. TextNoteItem — Clean studio text notes on the canvas
# ---------------------------------------------------------------------------
class _InnerTextEdit(QGraphicsTextItem):
    def __init__(self, text: str, parent_note: "TextNoteItem"):
        super().__init__(text, parent_note)
        self._parent_note = parent_note
        self.setDefaultTextColor(QColor(Palette.TEXT_PRIMARY))
        font = QFont("Segoe UI Variable", 13)
        if not font.exactMatch():
            font = QFont("Segoe UI", 13)
        self.setFont(font)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.document().contentsChanged.connect(self._on_changed)

    def _on_changed(self):
        self._parent_note.sync_size()

    def focusOutEvent(self, event):
        self.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        cursor = self.textCursor()
        cursor.clearSelection()
        self.setTextCursor(cursor)
        self._parent_note.finish_editing()
        super().focusOutEvent(event)


class TextNoteItem(BaseBoardItem):
    item_type = "text"

    HANDLE_NONE = ""
    HANDLE_TL = "tl"
    HANDLE_TR = "tr"
    HANDLE_BL = "bl"
    HANDLE_BR = "br"

    def __init__(
        self,
        text: str = "",
        font_size: int = 13,
        text_color: str = "#F1F3F7",
        bg_visible: bool = True,
        item_id: Optional[str] = None,
        layer_id: str = MAIN_LAYER_ID,
    ):
        super().__init__(item_id=item_id, layer_id=layer_id)
        self.font_size = font_size
        self.text_color = text_color
        self.bg_visible = bg_visible
        self.placeholder_text = tr("default_note_placeholder")
        self._pad = 12.0

        # 4-corner scale handle drag state (same UX as ReferenceImageItem!)
        self._active_handle: str = self.HANDLE_NONE
        self._drag_start_pos: QPointF = QPointF()
        self._drag_start_scale: float = 1.0
        self._drag_start_rot: float = 0.0
        self._drag_anchor_local: QPointF = QPointF()
        self._drag_anchor_scene: QPointF = QPointF()
        self._drag_start_dist: float = 1.0

        self._editor = _InnerTextEdit(text, self)
        self._editor.setPos(self._pad, self._pad)
        self.set_font_size(font_size)
        self.set_text_color(text_color)
        self._rect = QRectF(0, 0, 120, 44)
        self.sync_size()

    def text(self) -> str:
        return self._editor.toPlainText()

    def set_text(self, value: str):
        self._editor.setPlainText(value)
        self.sync_size()

    def set_font_size(self, size: int):
        self.font_size = max(8, min(96, int(size)))
        f = self._editor.font()
        f.setPointSize(self.font_size)
        self._editor.setFont(f)
        self.sync_size()

    def set_text_color(self, hex_color: str):
        self.text_color = hex_color
        self._editor.setDefaultTextColor(QColor(hex_color))
        self.update()

    def set_bg_visible(self, visible: bool):
        self.bg_visible = visible
        self.update()

    def sync_size(self):
        self.prepareGeometryChange()
        br = self._editor.boundingRect()
        min_w = 110.0 if not self.text().strip() else 80.0
        w = max(min_w, br.width() + self._pad * 2)
        h = max(38.0, br.height() + self._pad * 2)
        self._rect = QRectF(0, 0, w, h)
        self.setTransformOriginPoint(self._rect.center())
        first_line = self.text().strip().splitlines()[0] if self.text().strip() else tr("default_note_name")
        self.display_name = first_line[:28]
        self.update()

    def start_editing(self):
        if self.locked:
            return
        self._editor.setTextInteractionFlags(Qt.TextInteractionFlag.TextEditorInteraction)
        self._editor.setFocus(Qt.FocusReason.MouseFocusReason)
        self.update()

    def finish_editing(self):
        self.sync_size()
        scene = self.scene()
        if scene and hasattr(scene, "structureChanged"):
            scene.structureChanged.emit()

    def _current_view_zoom(self) -> float:
        scene = self.scene()
        if scene and scene.views():
            t = scene.views()[0].transform()
            return max(0.05, math.hypot(t.m11(), t.m21()))
        return 1.0

    def _handle_positions(self) -> dict:
        r = self._rect
        return {
            self.HANDLE_TL: r.topLeft(),
            self.HANDLE_TR: r.topRight(),
            self.HANDLE_BL: r.bottomLeft(),
            self.HANDLE_BR: r.bottomRight(),
        }

    def _hit_test_handle(self, local_pos: QPointF) -> str:
        if self.locked or not self.isSelected():
            return self.HANDLE_NONE
        scene = self.scene()
        if scene and len(scene.selectedItems()) > 1:
            return self.HANDLE_NONE
        total_scale = max(0.05, self.scale() * self._current_view_zoom())
        hit_r = 11.0 / total_scale
        for name, pt in self._handle_positions().items():
            if math.hypot(local_pos.x() - pt.x(), local_pos.y() - pt.y()) <= hit_r:
                return name
        return self.HANDLE_NONE

    def hoverMoveEvent(self, event):
        h = self._hit_test_handle(event.pos())
        if h in (self.HANDLE_TL, self.HANDLE_BR):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif h in (self.HANDLE_TR, self.HANDLE_BL):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        else:
            self.unsetCursor()
        super().hoverMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            h = self._hit_test_handle(event.pos())
            if h != self.HANDLE_NONE:
                self._active_handle = h
                self._drag_start_pos = QPointF(self.pos())
                self._drag_start_scale = float(self.scale())
                self._drag_start_rot = float(self.rotation())

                r = self._rect
                opp_map = {
                    self.HANDLE_TL: r.bottomRight(),
                    self.HANDLE_TR: r.bottomLeft(),
                    self.HANDLE_BL: r.topRight(),
                    self.HANDLE_BR: r.topLeft(),
                }
                use_center = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
                anchor_local = r.center() if use_center else opp_map[h]
                self._drag_anchor_local = anchor_local
                self._drag_anchor_scene = self.mapToScene(anchor_local)
                self._drag_start_dist = max(
                    1.0,
                    math.hypot(
                        event.scenePos().x() - self._drag_anchor_scene.x(),
                        event.scenePos().y() - self._drag_anchor_scene.y(),
                    ),
                )
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._active_handle != self.HANDLE_NONE:
            cur_dist = max(
                4.0,
                math.hypot(
                    event.scenePos().x() - self._drag_anchor_scene.x(),
                    event.scenePos().y() - self._drag_anchor_scene.y(),
                ),
            )
            ratio = cur_dist / self._drag_start_dist
            new_scale = max(0.25, min(12.0, self._drag_start_scale * ratio))
            self.setScale(new_scale)
            after_anchor = self.mapToScene(self._drag_anchor_local)
            delta = self._drag_anchor_scene - after_anchor
            self.setPos(self.pos() + delta)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._active_handle != self.HANDLE_NONE:
            self._active_handle = self.HANDLE_NONE
            scene = self.scene()
            if scene and hasattr(scene, "record_transform_change"):
                if self.pos() != self._drag_start_pos or abs(self.scale() - self._drag_start_scale) > 1e-5:
                    scene.record_transform_change(
                        self,
                        (self._drag_start_pos, self._drag_start_scale, self._drag_start_rot),
                        (QPointF(self.pos()), float(self.scale()), float(self.rotation())),
                    )
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        self.start_editing()
        event.accept()

    def boundingRect(self) -> QRectF:
        pad = max(14.0 / max(0.1, self.scale()), 10.0) if self.isSelected() else 4.0
        return self._rect.adjusted(-pad, -pad, pad, pad)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: Optional[QWidget] = None):
        vs = _view_scale(painter)
        inv = 1.0 / vs
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self.bg_visible:
            painter.setBrush(QBrush(QColor(24, 27, 35, 220)))
            pen_col = qcolor(Palette.ACCENT) if self.isSelected() else qcolor(Palette.BORDER_DEFAULT)
            painter.setPen(QPen(pen_col, (1.5 * inv) if self.isSelected() else (1.0 * inv)))
            painter.drawRoundedRect(self._rect, 9, 9)
        elif self.isSelected() or self._hovered:
            pen_col = qcolor(Palette.ACCENT) if self.isSelected() else qcolor(Palette.BORDER_DEFAULT)
            painter.setPen(QPen(pen_col, 1.2 * inv, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(self._rect, 6, 6)

        # Draw subtle placeholder ONLY when text is completely empty (disappears immediately when typing!)
        if not self.text():
            painter.setFont(self._editor.font())
            painter.setPen(QColor(Palette.TEXT_MUTED))
            painter.drawText(
                self._rect.adjusted(self._pad + 2, self._pad, -self._pad, -self._pad),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self.placeholder_text,
            )

        # 4 corner resize handles when selected (matching ReferenceImageItem!)
        if self.isSelected() and not self.locked:
            scene = self.scene()
            single_selected = (scene is None) or (len(scene.selectedItems()) == 1)
            if single_selected:
                hs = 4.4 * inv
                painter.setBrush(QBrush(QColor("#F4F6FB")))
                painter.setPen(QPen(qcolor(Palette.ACCENT), 1.5 * inv))
                for pt in self._handle_positions().values():
                    painter.drawRoundedRect(
                        QRectF(pt.x() - hs, pt.y() - hs, hs * 2, hs * 2),
                        1.8 * inv,
                        1.8 * inv,
                    )
        painter.restore()

    def to_record(self) -> dict:
        rec = super().to_record()
        rec.update(
            {
                "text": self.text(),
                "font_size": self.font_size,
                "text_color": self.text_color,
                "bg_visible": self.bg_visible,
            }
        )
        return rec


# ---------------------------------------------------------------------------
# 5. LoadingPlaceholderItem — Sleek animated card while remote images fetch
# ---------------------------------------------------------------------------
class LoadingPlaceholderItem(QGraphicsObject):
    def __init__(self, label: str = "Loading image..."):
        super().__init__()
        self.label = label
        self._angle = 0
        self._rect = QRectF(0, 0, 220, 140)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(35)
        self.setZValue(99999)

    def _tick(self):
        self._angle = (self._angle + 12) % 360
        self.update()

    def stop(self):
        self._timer.stop()

    def boundingRect(self) -> QRectF:
        return self._rect

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: Optional[QWidget] = None):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setBrush(QBrush(QColor(24, 27, 36, 225)))
        painter.setPen(QPen(qcolor(Palette.BORDER_DEFAULT), 1.2))
        painter.drawRoundedRect(self._rect, 12, 12)

        # Minimal spinner arc
        cx, cy = self._rect.center().x(), self._rect.center().y() - 12
        arc_rect = QRectF(cx - 14, cy - 14, 28, 28)
        painter.setPen(QPen(qcolor(Palette.SURFACE_3), 2.5))
        painter.drawEllipse(arc_rect)
        painter.setPen(QPen(qcolor(Palette.ACCENT), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(arc_rect, -self._angle * 16, 105 * 16)

        font = QFont("Segoe UI", 9)
        painter.setFont(font)
        painter.setPen(QColor(Palette.TEXT_SECONDARY))
        fm = QFontMetricsF(font)
        short = fm.elidedText(self.label, Qt.TextElideMode.ElideMiddle, self._rect.width() - 24)
        painter.drawText(QRectF(12, cy + 22, self._rect.width() - 24, 24), Qt.AlignmentFlag.AlignCenter, short)
        painter.restore()
