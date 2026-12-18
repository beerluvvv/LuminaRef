"""RefView: infinite canvas viewport with smooth zoom/pan, drag & drop, eyedropper loupe, and tools."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QThreadPool, pyqtSignal
from PyQt6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QCursor,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QWheelEvent,
)
from PyQt6.QtWidgets import QGraphicsView, QInputDialog, QMenu

from auraref.canvas.items import (
    BaseBoardItem,
    FrameItem,
    LoadingPlaceholderItem,
    PaletteCardItem,
    ReferenceImageItem,
    TextNoteItem,
)
from auraref.canvas.scene import RefScene
from auraref.core.commands import AddItemsCommand, TransformItemsCommand
from auraref.core.hotkeys import normalize_key_event
from auraref.core.image_loader import ImageFetchRunnable, extract_dominant_palette
from auraref.core.mime_parser import DropPayload, parse_mime_data
from auraref.core.models import ColorSwatch, LoadedImageResult, new_id
from auraref.i18n import tr
from auraref.theme import Palette, qcolor


class ToolMode:
    SELECT = "select"
    HAND = "hand"
    EYEDROPPER = "eyedropper"
    FRAME = "frame"
    TEXT = "text"


class RefView(QGraphicsView):
    zoomChanged = pyqtSignal(float)
    toolChanged = pyqtSignal(str)
    colorPicked = pyqtSignal(object, bool)  # (ColorSwatch, copy_as_rgb)
    exportRequested = pyqtSignal(bool)  # selection_only

    def __init__(self, scene: RefScene, parent=None):
        super().__init__(scene, parent)
        self.ref_scene: RefScene = scene
        self.thread_pool = QThreadPool.globalInstance()

        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
            | QPainter.RenderHint.TextAntialiasing
        )
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setBackgroundBrush(QBrush(QColor(Palette.CANVAS_BG)))

        # View state
        self.show_grid: bool = True
        self.tool_mode: str = ToolMode.SELECT
        self.eyedropper_rgb_mode: bool = False
        self._space_panning: bool = False
        self._panning: bool = False
        self._pan_start: QPoint = QPoint()

        # Drag-to-move undo tracking
        self._moving_items_start: Dict[str, Tuple[QPointF, float, float]] = {}

        # Interactive Frame creation state
        self._drawing_frame: bool = False
        self._frame_start_scene: QPointF = QPointF()
        self._frame_cur_scene: QPointF = QPointF()

        # Eyedropper live loupe state
        self._eyedropper_pos: Optional[QPoint] = None
        self._eyedropper_snapshot: Optional[QImage] = None
        self._eyedropper_color: QColor = QColor("#FFFFFF")

        # External file/browser drag visual indicator
        self._drag_overlay_active: bool = False

        # Async loading tasks
        self._pending_tasks: Dict[str, Tuple[LoadingPlaceholderItem, QPointF, Optional[str]]] = {}

    # ------------------------------------------------------------------
    # Tool & Zoom Controls
    # ------------------------------------------------------------------
    def set_tool(self, mode: str):
        if self.tool_mode == mode:
            return
        self.tool_mode = mode
        if mode == ToolMode.SELECT:
            self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
            self.viewport().unsetCursor()
            self._eyedropper_snapshot = None
            self._eyedropper_pos = None
        elif mode == ToolMode.HAND:
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
            self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
        elif mode == ToolMode.EYEDROPPER:
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
            self._refresh_eyedropper_snapshot()
        elif mode == ToolMode.FRAME:
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
        elif mode == ToolMode.TEXT:
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
            self.viewport().setCursor(Qt.CursorShape.IBeamCursor)

        self.toolChanged.emit(mode)
        self.viewport().update()

    def current_zoom(self) -> float:
        t = self.transform()
        return max(0.02, math.hypot(t.m11(), t.m21()))

    def set_zoom(self, target_zoom: float):
        target_zoom = max(0.05, min(16.0, target_zoom))
        cur = self.current_zoom()
        factor = target_zoom / cur
        self.scale(factor, factor)
        self.zoomChanged.emit(self.current_zoom())

    def reset_zoom(self):
        self.resetTransform()
        self.zoomChanged.emit(1.0)

    def fit_content(self, selected_only: bool = False):
        if selected_only and self.ref_scene.selected_board_items():
            rect = QRectF()
            for it in self.ref_scene.selected_board_items():
                rect = rect.united(it.sceneBoundingRect())
        else:
            rect = self.ref_scene.content_bounding_rect()
        if rect.isNull() or rect.isEmpty():
            self.reset_zoom()
            self.centerOn(0, 0)
            return
        pad = max(rect.width(), rect.height()) * 0.14 + 60.0
        self.fitInView(rect.adjusted(-pad, -pad, pad, pad), Qt.AspectRatioMode.KeepAspectRatio)
        z = self.current_zoom()
        if z > 2.0:
            self.set_zoom(2.0)
        elif z < 0.08:
            self.set_zoom(0.08)
        else:
            self.zoomChanged.emit(z)

    def toggle_grid(self, show: Optional[bool] = None):
        self.show_grid = (not self.show_grid) if show is None else show
        self.viewport().update()

    # ------------------------------------------------------------------
    # Background Dot Grid & Foreground Overlays (Eyedropper Loupe, Frame Preview, Drop Glow)
    # ------------------------------------------------------------------
    def drawBackground(self, painter: QPainter, rect: QRectF):
        painter.fillRect(rect, QColor(Palette.CANVAS_BG))
        if not self.show_grid:
            return

        zoom = self.current_zoom()
        # Adaptive grid spacing so dots stay clean and uncluttered at any zoom
        step = 32.0
        while step * zoom < 18.0:
            step *= 2.0
        while step * zoom > 72.0:
            step /= 2.0

        alpha = int(max(45, min(160, 105 * min(1.5, zoom + 0.35))))
        dot_color = QColor(Palette.CANVAS_GRID)
        dot_color.setAlpha(alpha)

        left = math.floor(rect.left() / step) * step
        top = math.floor(rect.top() / step) * step

        painter.save()
        pen = QPen(dot_color)
        pen.setWidthF(2.0 / zoom)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)

        pts: List[QPointF] = []
        x = left
        while x <= rect.right():
            y = top
            while y <= rect.bottom():
                pts.append(QPointF(x, y))
                y += step
            x += step
        if pts:
            painter.drawPoints(pts)
        painter.restore()

    def paintEvent(self, event):
        super().paintEvent(event)

        # Draw viewport-space HUD overlays (Frame draw preview, Eyedropper Loupe, Drag Drop Halo)
        needs_overlay = (
            self._drawing_frame
            or (self.tool_mode == ToolMode.EYEDROPPER and self._eyedropper_pos is not None)
            or self._drag_overlay_active
        )
        if not needs_overlay:
            return

        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if self._drag_overlay_active:
            self._paint_drop_overlay(painter)

        if self._drawing_frame:
            self._paint_frame_preview(painter)

        if self.tool_mode == ToolMode.EYEDROPPER and self._eyedropper_pos is not None:
            self._paint_eyedropper_loupe(painter)

        painter.end()

    def _paint_drop_overlay(self, painter: QPainter):
        r = self.viewport().rect().adjusted(10, 10, -10, -10)
        painter.setBrush(QBrush(QColor(124, 156, 255, 16)))
        painter.setPen(QPen(qcolor(Palette.ACCENT, 190), 2.0, Qt.PenStyle.DashLine))
        painter.drawRoundedRect(r, 14, 14)

    def _paint_frame_preview(self, painter: QPainter):
        p1 = self.mapFromScene(self._frame_start_scene)
        p2 = self.mapFromScene(self._frame_cur_scene)
        r = QRectF(QPointF(p1), QPointF(p2)).normalized()
        painter.setBrush(QBrush(QColor(92, 130, 230, 32)))
        painter.setPen(QPen(qcolor(Palette.ACCENT), 1.6, Qt.PenStyle.DashLine))
        painter.drawRoundedRect(r, 10, 10)

        scene_r = QRectF(self._frame_start_scene, self._frame_cur_scene).normalized()
        dim_txt = f"{int(scene_r.width())} × {int(scene_r.height())}"
        font = QFont("Segoe UI", 9, QFont.Weight.DemiBold)
        painter.setFont(font)
        fm = QFontMetricsF(font)
        bw = fm.horizontalAdvance(dim_txt) + 14
        bh = 22
        badge = QRectF(r.right() - bw, r.bottom() + 6, bw, bh)
        painter.setBrush(QBrush(QColor(22, 25, 34, 235)))
        painter.setPen(QPen(qcolor(Palette.BORDER_DEFAULT), 1))
        painter.drawRoundedRect(badge, 6, 6)
        painter.setPen(QColor(Palette.TEXT_PRIMARY))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, dim_txt)

    def _refresh_eyedropper_snapshot(self):
        # Capture crisp rendered viewport pixels (excluding loupe itself)
        prev_pos = self._eyedropper_pos
        self._eyedropper_pos = None
        pm = self.viewport().grab()
        self._eyedropper_snapshot = pm.toImage()
        self._eyedropper_pos = prev_pos

    def _sample_color_at(self, vp_pos: QPoint) -> QColor:
        if self._eyedropper_snapshot is None or self._eyedropper_snapshot.isNull():
            self._refresh_eyedropper_snapshot()
        img = self._eyedropper_snapshot
        if img is None or img.isNull():
            return QColor("#111216")
        dpr = img.devicePixelRatio()
        px = int(max(0, min(img.width() - 1, vp_pos.x() * dpr)))
        py = int(max(0, min(img.height() - 1, vp_pos.y() * dpr)))
        return img.pixelColor(px, py)

    def _paint_eyedropper_loupe(self, painter: QPainter):
        pos = self._eyedropper_pos
        img = self._eyedropper_snapshot
        if pos is None or img is None or img.isNull():
            return

        dpr = img.devicePixelRatio()
        cx = int(pos.x() * dpr)
        cy = int(pos.y() * dpr)

        grid_n = 9  # 9x9 magnified pixel cells
        half = grid_n // 2
        cell = 11
        loupe_size = grid_n * cell  # 99px

        # Position loupe neatly offset from cursor, flipping near viewport edges
        lx = pos.x() + 24
        ly = pos.y() - loupe_size - 28
        if lx + loupe_size + 18 > self.viewport().width():
            lx = pos.x() - loupe_size - 24
        if ly < 14:
            ly = pos.y() + 26

        # Outer card shell with live sampled color ring
        card_rect = QRectF(lx - 6, ly - 6, loupe_size + 12, loupe_size + 46)
        painter.setBrush(QBrush(QColor(20, 23, 30, 244)))
        painter.setPen(QPen(qcolor(Palette.BORDER_STRONG), 1.2))
        painter.drawRoundedRect(card_rect, 12, 12)

        # Magnified pixel grid clipped cleanly
        grid_rect = QRectF(lx, ly, loupe_size, loupe_size)
        clip = QPainterPath()
        clip.addRoundedRect(grid_rect, 8, 8)
        painter.save()
        painter.setClipPath(clip)

        for dy in range(-half, half + 1):
            for dx in range(-half, half + 1):
                sx = cx + dx
                sy = cy + dy
                if 0 <= sx < img.width() and 0 <= sy < img.height():
                    c = img.pixelColor(sx, sy)
                else:
                    c = QColor(Palette.CANVAS_BG)
                rx = lx + (dx + half) * cell
                ry = ly + (dy + half) * cell
                painter.fillRect(QRectF(rx, ry, cell, cell), c)

        # Subtle grid lines
        painter.setPen(QPen(QColor(255, 255, 255, 22), 0.6))
        for i in range(1, grid_n):
            painter.drawLine(QPointF(lx + i * cell, ly), QPointF(lx + i * cell, ly + loupe_size))
            painter.drawLine(QPointF(lx, ly + i * cell), QPointF(lx + loupe_size, ly + i * cell))

        # Center sampled pixel highlight box
        mid_rect = QRectF(lx + half * cell, ly + half * cell, cell, cell)
        painter.setPen(QPen(QColor("#FFFFFF"), 1.8))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(mid_rect)
        painter.restore()

        # Border ring in sampled color
        painter.setPen(QPen(self._eyedropper_color, 2.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(grid_rect, 8, 8)

        # Bottom readout: Swatch dot + HEX + RGB
        col = self._eyedropper_color
        hex_str = col.name().upper()
        rgb_str = f"{col.red()}, {col.green()}, {col.blue()}"
        dot_rect = QRectF(lx + 2, ly + loupe_size + 10, 18, 18)
        painter.setBrush(QBrush(col))
        painter.setPen(QPen(QColor(255, 255, 255, 70), 1))
        painter.drawRoundedRect(dot_rect, 5, 5)

        painter.setFont(QFont("Consolas", 9, QFont.Weight.DemiBold))
        painter.setPen(QColor(Palette.TEXT_PRIMARY))
        painter.drawText(QRectF(lx + 26, ly + loupe_size + 6, loupe_size - 24, 14), Qt.AlignmentFlag.AlignVCenter, hex_str)

        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QColor(Palette.TEXT_SECONDARY))
        painter.drawText(QRectF(lx + 26, ly + loupe_size + 20, loupe_size - 24, 14), Qt.AlignmentFlag.AlignVCenter, f"RGB {rgb_str}")

    # ------------------------------------------------------------------
    # Mouse & Wheel Events
    # ------------------------------------------------------------------
    def wheelEvent(self, event: QWheelEvent):
        delta = event.angleDelta().y()
        if delta == 0:
            return
        factor = 1.13 if delta > 0 else (1.0 / 1.13)
        new_z = self.current_zoom() * factor
        if 0.05 <= new_z <= 16.0:
            self.scale(factor, factor)
            self.zoomChanged.emit(self.current_zoom())
            if self.tool_mode == ToolMode.EYEDROPPER:
                self._refresh_eyedropper_snapshot()

    def mousePressEvent(self, event: QMouseEvent):
        # Middle mouse OR Space+Left OR Hand tool -> Pan
        if (
            event.button() == Qt.MouseButton.MiddleButton
            or (event.button() == Qt.MouseButton.LeftButton and (self._space_panning or self.tool_mode == ToolMode.HAND))
        ):
            self._panning = True
            self._pan_start = event.pos()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return

        # Eyedropper click -> Sample & emit
        if self.tool_mode == ToolMode.EYEDROPPER:
            if event.button() == Qt.MouseButton.LeftButton:
                self._eyedropper_color = self._sample_color_at(event.pos())
                sw = ColorSwatch(self._eyedropper_color.name().upper())
                as_rgb = self.eyedropper_rgb_mode or bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                self.colorPicked.emit(sw, as_rgb)
                event.accept()
                return
            elif event.button() == Qt.MouseButton.RightButton:
                self.set_tool(ToolMode.SELECT)
                event.accept()
                return

        # Frame tool drag start
        if self.tool_mode == ToolMode.FRAME and event.button() == Qt.MouseButton.LeftButton:
            self._drawing_frame = True
            self._frame_start_scene = self.mapToScene(event.pos())
            self._frame_cur_scene = QPointF(self._frame_start_scene)
            self.viewport().update()
            event.accept()
            return

        # Text tool click -> Create note
        if self.tool_mode == ToolMode.TEXT and event.button() == Qt.MouseButton.LeftButton:
            sp = self.mapToScene(event.pos())
            self.add_text_note(sp)
            self.set_tool(ToolMode.SELECT)
            event.accept()
            return

        # If any image is in crop mode and user clicks outside it, commit crop
        if event.button() == Qt.MouseButton.LeftButton:
            clicked_item = self.itemAt(event.pos())
            for it in self.ref_scene.items_by_id.values():
                if isinstance(it, ReferenceImageItem) and it.crop_mode and it is not clicked_item:
                    it.exit_crop_mode(commit=True)

        super().mousePressEvent(event)

        # Record starting transforms of selected items for Undo on drag move
        if event.button() == Qt.MouseButton.LeftButton:
            self._moving_items_start = {
                it.item_id: (QPointF(it.pos()), float(it.scale()), float(it.rotation()))
                for it in self.ref_scene.selected_board_items()
                if not it.locked
            }
            # Also include children of selected frames so undo moves everything cleanly
            for it in list(self.ref_scene.selected_board_items()):
                if isinstance(it, FrameItem):
                    for ch in self.ref_scene.frame_children(it.item_id):
                        if ch.item_id not in self._moving_items_start:
                            self._moving_items_start[ch.item_id] = (
                                QPointF(ch.pos()),
                                float(ch.scale()),
                                float(ch.rotation()),
                            )

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._panning:
            delta = event.pos() - self._pan_start
            self._pan_start = event.pos()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            event.accept()
            return

        if self.tool_mode == ToolMode.EYEDROPPER:
            self._eyedropper_pos = event.pos()
            self._eyedropper_color = self._sample_color_at(event.pos())
            self.viewport().update()
            event.accept()
            return

        if self._drawing_frame:
            self._frame_cur_scene = self.mapToScene(event.pos())
            self.viewport().update()
            event.accept()
            return

        super().mouseMoveEvent(event)

        # Highlight target frame when dragging non-frame items over a frame
        if (event.buttons() & Qt.MouseButton.LeftButton) and self._moving_items_start:
            sel = self.ref_scene.selected_board_items()
            if sel and not any(isinstance(it, FrameItem) for it in sel):
                self.ref_scene.highlight_drop_frame(self.mapToScene(event.pos()))

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self._panning:
            self._panning = False
            if self._space_panning or self.tool_mode == ToolMode.HAND:
                self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
            else:
                self.viewport().unsetCursor()
            if self.tool_mode == ToolMode.EYEDROPPER:
                self._refresh_eyedropper_snapshot()
            event.accept()
            return

        if self._drawing_frame:
            self._drawing_frame = False
            rect = QRectF(self._frame_start_scene, self._frame_cur_scene).normalized()
            if rect.width() < 60 or rect.height() < 50:
                rect = QRectF(self._frame_start_scene.x(), self._frame_start_scene.y(), 460, 340)
            self._create_frame_from_rect(rect)
            self.set_tool(ToolMode.SELECT)
            self.viewport().update()
            event.accept()
            return

        super().mouseReleaseEvent(event)

        self.ref_scene.highlight_drop_frame(None)

        # Commit drag move to Undo stack & update frame membership
        if self._moving_items_start:
            old_states = {}
            new_states = {}
            moved_items: List[BaseBoardItem] = []
            for item_id, old_st in self._moving_items_start.items():
                it = self.ref_scene.items_by_id.get(item_id)
                if not it:
                    continue
                cur_pos = QPointF(it.pos())
                if (cur_pos - old_st[0]).manhattanLength() > 0.5:
                    old_states[item_id] = old_st
                    new_states[item_id] = (cur_pos, float(it.scale()), float(it.rotation()))
                    moved_items.append(it)
            self._moving_items_start = {}
            if old_states:
                self.ref_scene.undo_stack.push(TransformItemsCommand(self.ref_scene, old_states, new_states, "Move"))
                self.ref_scene.update_frame_membership_for_items(moved_items)

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        # Double-clicking an item in a group enters direct-edit mode for that group
        clicked = self.itemAt(event.pos())
        if isinstance(clicked, BaseBoardItem) and clicked.group_id:
            self.ref_scene.direct_group_edit_id = clicked.group_id
            self.ref_scene.clearSelection()
            clicked.setSelected(True)
            self.ref_scene.toastRequested.emit(tr("toast_group_edit_mode"), "info")
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    # ------------------------------------------------------------------
    # Keyboard Shortcuts (Layout-Independent: works identically on EN & RU!)
    # ------------------------------------------------------------------
    def keyPressEvent(self, event: QKeyEvent):
        # If editing a TextNoteItem, let QGraphicsTextItem handle keys cleanly
        focus_item = self.ref_scene.focusItem()
        if focus_item is not None and focus_item.flags() & focus_item.GraphicsItemFlag.ItemIsFocusable:
            if event.key() == Qt.Key.Key_Escape:
                focus_item.clearFocus()
                event.accept()
                return
            super().keyPressEvent(event)
            return

        key = normalize_key_event(event)
        mods = event.modifiers()

        # Check active crop mode first
        cropping = [it for it in self.ref_scene.items_by_id.values() if isinstance(it, ReferenceImageItem) and it.crop_mode]
        if cropping:
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                for it in cropping:
                    it.exit_crop_mode(commit=True)
                event.accept()
                return
            if key == Qt.Key.Key_Escape:
                for it in cropping:
                    it.exit_crop_mode(commit=False)
                event.accept()
                return

        if key == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space_panning = True
            self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()
            return

        if key == Qt.Key.Key_Escape:
            if self.tool_mode != ToolMode.SELECT:
                self.set_tool(ToolMode.SELECT)
            else:
                self.ref_scene.clearSelection()
                self.ref_scene.direct_group_edit_id = None
            event.accept()
            return

        # Tool shortcuts (no Ctrl/Alt)
        if mods == Qt.KeyboardModifier.NoModifier:
            if key == Qt.Key.Key_V:
                self.set_tool(ToolMode.SELECT)
                return
            elif key == Qt.Key.Key_H:
                self.set_tool(ToolMode.HAND)
                return
            elif key == Qt.Key.Key_I:
                self.set_tool(ToolMode.EYEDROPPER if self.tool_mode != ToolMode.EYEDROPPER else ToolMode.SELECT)
                return
            elif key == Qt.Key.Key_F:
                self.set_tool(ToolMode.FRAME)
                return
            elif key == Qt.Key.Key_T:
                self.set_tool(ToolMode.TEXT)
                return
            elif key == Qt.Key.Key_C:
                self.toggle_crop_selected()
                return
            elif key == Qt.Key.Key_G:
                self.toggle_grayscale_selected()
                return
            elif key == Qt.Key.Key_1:
                self.reset_zoom()
                return
            elif key == Qt.Key.Key_BracketRight:
                self.ref_scene.adjust_z_order(self.ref_scene.selected_board_items(), "up")
                return
            elif key == Qt.Key.Key_BracketLeft:
                self.ref_scene.adjust_z_order(self.ref_scene.selected_board_items(), "down")
                return
            elif key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                self.ref_scene.delete_selected()
                return

        # Alt shortcuts (BeeRef flips & Alt+F1 quick menu)
        if mods == Qt.KeyboardModifier.AltModifier:
            if key == Qt.Key.Key_H:
                self.flip_selected(horizontal=True)
                return
            elif key == Qt.Key.Key_V:
                self.flip_selected(horizontal=False)
                return
            elif key == Qt.Key.Key_F1:
                self._show_context_menu(self.viewport().rect().center())
                return

        # Shift+1 -> Fit all
        if mods == Qt.KeyboardModifier.ShiftModifier and key in (Qt.Key.Key_1, Qt.Key.Key_Exclam):
            self.fit_content(selected_only=False)
            return

        # Ctrl shortcuts
        if mods & Qt.KeyboardModifier.ControlModifier:
            if key == Qt.Key.Key_V:
                self.paste_from_clipboard()
                return
            elif key == Qt.Key.Key_A:
                for it in self.ref_scene.items_by_id.values():
                    if it.isVisible():
                        it.setSelected(True)
                return
            elif key == Qt.Key.Key_G:
                if mods & Qt.KeyboardModifier.AltModifier:
                    self.ref_scene.wrap_selection_in_frame()
                elif mods & Qt.KeyboardModifier.ShiftModifier:
                    self.ref_scene.ungroup_selected()
                else:
                    self.ref_scene.group_selected()
                return
            elif key == Qt.Key.Key_BracketRight:
                self.ref_scene.adjust_z_order(self.ref_scene.selected_board_items(), "front")
                return
            elif key == Qt.Key.Key_BracketLeft:
                self.ref_scene.adjust_z_order(self.ref_scene.selected_board_items(), "back")
                return
            elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
                self.set_zoom(self.current_zoom() * 1.2)
                return
            elif key == Qt.Key.Key_Minus:
                self.set_zoom(self.current_zoom() / 1.2)
                return
            elif key == Qt.Key.Key_0:
                self.fit_content()
                return

        super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space_panning = False
            if not self._panning:
                if self.tool_mode == ToolMode.HAND:
                    self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
                elif self.tool_mode == ToolMode.SELECT:
                    self.viewport().unsetCursor()
            event.accept()
            return
        super().keyReleaseEvent(event)

    # ------------------------------------------------------------------
    # Drag & Drop (Browser + Explorer) & Smart Clipboard Paste
    # ------------------------------------------------------------------
    def dragEnterEvent(self, event: QDragEnterEvent):
        mime = event.mimeData()
        if mime.hasUrls() or mime.hasImage() or mime.hasHtml() or mime.hasText():
            event.acceptProposedAction()
            self._drag_overlay_active = True
            self.viewport().update()
        else:
            event.ignore()

    def dragMoveEvent(self, event: QDragMoveEvent):
        event.acceptProposedAction()
        self.ref_scene.highlight_drop_frame(self.mapToScene(event.position().toPoint()))

    def dragLeaveEvent(self, event: QDragLeaveEvent):
        self._drag_overlay_active = False
        self.ref_scene.highlight_drop_frame(None)
        self.viewport().update()

    def dropEvent(self, event: QDropEvent):
        self._drag_overlay_active = False
        self.ref_scene.highlight_drop_frame(None)
        self.viewport().update()

        scene_pos = self.mapToScene(event.position().toPoint())
        payload = parse_mime_data(event.mimeData())
        handled = self._ingest_payload(payload, scene_pos)
        if handled:
            event.acceptProposedAction()
        else:
            event.ignore()

    def paste_from_clipboard(self):
        clipboard = QGuiApplication.clipboard()
        mime = clipboard.mimeData()
        if mime is None:
            return
        center_scene = self.mapToScene(self.viewport().rect().center())
        payload = parse_mime_data(mime)
        if not self._ingest_payload(payload, center_scene):
            self.ref_scene.toastRequested.emit(tr("toast_clipboard_empty"), "info")

    def import_local_files(self, paths: List[str], scene_pos: Optional[QPointF] = None):
        if scene_pos is None:
            scene_pos = self.mapToScene(self.viewport().rect().center())
        payload = DropPayload(local_files=list(paths))
        self._ingest_payload(payload, scene_pos)

    def _ingest_payload(self, payload: DropPayload, origin_scene: QPointF) -> bool:
        target_frame = self.ref_scene.find_frame_at_point(origin_scene)
        target_frame_id = target_frame.item_id if target_frame else None

        offset_idx = 0
        launched = False

        def next_pos() -> QPointF:
            nonlocal offset_idx
            p = origin_scene + QPointF(offset_idx * 28.0, offset_idx * 28.0)
            offset_idx += 1
            return p

        # 1. Local files
        for path in payload.local_files:
            self._launch_image_task(
                pos=next_pos(),
                frame_id=target_frame_id,
                label=path.split("\\")[-1].split("/")[-1],
                runnable_kwargs={"local_path": path},
            )
            launched = True

        # 2. Inline data URIs
        for raw_bytes, name in payload.inline_images:
            self._launch_image_task(
                pos=next_pos(),
                frame_id=target_frame_id,
                label=name,
                runnable_kwargs={"inline_bytes": raw_bytes, "inline_name": name},
            )
            launched = True

        # 3. Remote URL groups (browser drag / Pinterest / ArtStation / WebP)
        for idx, (cands, ref) in enumerate(payload.url_groups):
            short_host = cands[0].split("/")[2] if len(cands[0].split("/")) > 2 else "web image"
            self._launch_image_task(
                pos=next_pos(),
                frame_id=target_frame_id,
                label=short_host,
                runnable_kwargs={
                    "url_candidates": cands,
                    "referer_hint": ref,
                    "fallback_bitmap": payload.fallback_bitmap if idx == 0 else None,
                },
            )
            launched = True

        # 4. Raw clipboard bitmap (Snipping Tool / Copy Image without URLs)
        if not launched and payload.fallback_bitmap:
            self._launch_image_task(
                pos=next_pos(),
                frame_id=target_frame_id,
                label="clipboard.png",
                runnable_kwargs={"fallback_bitmap": payload.fallback_bitmap},
            )
            launched = True

        # 5. Plain text pasted -> create TextNoteItem!
        if not launched and payload.plain_text:
            self.add_text_note(origin_scene, text=payload.plain_text, auto_edit=False)
            launched = True

        return launched

    def _launch_image_task(self, pos: QPointF, frame_id: Optional[str], label: str, runnable_kwargs: dict):
        task_id = new_id("task")
        placeholder = LoadingPlaceholderItem(label=label)
        placeholder.setPos(pos - QPointF(110, 70))
        self.ref_scene.addItem(placeholder)
        self._pending_tasks[task_id] = (placeholder, pos, frame_id)

        worker = ImageFetchRunnable(task_id=task_id, **runnable_kwargs)
        worker.signals.finished.connect(self._on_image_loaded)
        self.thread_pool.start(worker)

    def _on_image_loaded(self, task_id: str, result: LoadedImageResult):
        entry = self._pending_tasks.pop(task_id, None)
        if entry is None:
            return
        placeholder, pos, frame_id = entry
        placeholder.stop()
        if placeholder.scene() is self.ref_scene:
            self.ref_scene.removeItem(placeholder)

        if result.error or not result.png_bytes:
            self.ref_scene.toastRequested.emit(tr("toast_img_load_failed", err=result.error), "error")
            return

        layer_id = self.ref_scene.active_layer_id
        if frame_id and frame_id in self.ref_scene.items_by_id:
            layer_id = self.ref_scene.items_by_id[frame_id].layer_id

        item = ReferenceImageItem(
            png_bytes=result.png_bytes,
            filename=result.filename or "Reference",
            source_url=result.source_url,
            layer_id=layer_id,
        )
        # Auto-scale huge 4K images gently so they fit nicely on arrival without losing original resolution
        max_initial = 680.0
        longest = max(item.img_width, item.img_height)
        if longest > max_initial:
            item.setScale(max_initial / longest)

        # Center item on drop point
        br = item.sceneBoundingRect()
        item.setPos(pos.x() - br.width() / 2.0, pos.y() - br.height() / 2.0)
        item.parent_frame_id = frame_id

        self.ref_scene.undo_stack.push(AddItemsCommand(self.ref_scene, [item], f"Add {item.filename}"))
        self.ref_scene.clearSelection()
        item.setSelected(True)

        fmt_note = f" ({result.original_format})" if result.original_format else ""
        self.ref_scene.toastRequested.emit(tr("toast_img_added", name=item.filename, fmt=fmt_note), "success")

    # ------------------------------------------------------------------
    # Item Creation & Quick Actions
    # ------------------------------------------------------------------
    def _create_frame_from_rect(self, rect: QRectF):
        count = sum(1 for it in self.ref_scene.items_by_id.values() if isinstance(it, FrameItem))
        _, color = Palette.FRAME_COLORS[count % len(Palette.FRAME_COLORS)]
        frame = FrameItem(
            title=tr("default_frame_numbered", n=count + 1),
            width=rect.width(),
            height=rect.height(),
            accent_color=color,
            layer_id=self.ref_scene.active_layer_id,
        )
        frame.setPos(rect.topLeft())
        self.ref_scene.undo_stack.push(AddItemsCommand(self.ref_scene, [frame], "Create Frame"))

        # Automatically capture non-frame items whose centers lie inside the newly drawn frame
        for it in self.ref_scene.items_by_id.values():
            if not isinstance(it, FrameItem) and it.isVisible():
                if rect.contains(it.sceneBoundingRect().center()):
                    it.parent_frame_id = frame.item_id
        self.ref_scene.clearSelection()
        frame.setSelected(True)
        self.ref_scene.structureChanged.emit()

    def add_text_note(self, scene_pos: Optional[QPointF] = None, text: str = "", auto_edit: bool = True):
        if scene_pos is None:
            scene_pos = self.mapToScene(self.viewport().rect().center())
        target_frame = self.ref_scene.find_frame_at_point(scene_pos)
        note = TextNoteItem(text=text, layer_id=self.ref_scene.active_layer_id)
        note.setPos(scene_pos)
        if target_frame:
            note.parent_frame_id = target_frame.item_id
            note.layer_id = target_frame.layer_id
        self.ref_scene.undo_stack.push(AddItemsCommand(self.ref_scene, [note], "Add Note"))
        self.ref_scene.clearSelection()
        note.setSelected(True)
        if auto_edit:
            note.start_editing()

    def place_palette_card(self, swatches: List[ColorSwatch], title: Optional[str] = None, near_item: Optional[BaseBoardItem] = None):
        if title is None:
            title = tr("default_palette_title")
        if not swatches:
            self.ref_scene.toastRequested.emit(tr("toast_pick_color_first"), "info")
            return
        card = PaletteCardItem(swatches=swatches, title=title, layer_id=self.ref_scene.active_layer_id)
        if near_item is not None:
            br = near_item.sceneBoundingRect()
            card.setPos(br.left(), br.bottom() + 14.0)
            card.parent_frame_id = near_item.parent_frame_id
            card.layer_id = near_item.layer_id
        else:
            center = self.mapToScene(self.viewport().rect().center())
            card.setPos(center.x() - card.boundingRect().width() / 2.0, center.y() - card.boundingRect().height() / 2.0)

        self.ref_scene.undo_stack.push(AddItemsCommand(self.ref_scene, [card], "Add Color Palette"))
        self.ref_scene.clearSelection()
        card.setSelected(True)
        self.ref_scene.toastRequested.emit(tr("toast_palette_added"), "success")

    def extract_palette_from_selected(self):
        imgs = [it for it in self.ref_scene.selected_board_items() if isinstance(it, ReferenceImageItem)]
        if not imgs:
            self.ref_scene.toastRequested.emit(tr("toast_select_img_palette"), "info")
            return
        ref = imgs[0]
        try:
            swatches = extract_dominant_palette(ref.png_bytes, count=6)
            self.place_palette_card(swatches, title=tr("default_palette_title"), near_item=ref)
        except Exception as err:
            self.ref_scene.toastRequested.emit(tr("toast_color_analysis_err", err=err), "error")

    def toggle_crop_selected(self):
        imgs = [it for it in self.ref_scene.selected_board_items() if isinstance(it, ReferenceImageItem) and not it.locked]
        if not imgs:
            return
        target = imgs[0]
        if target.crop_mode:
            target.exit_crop_mode(commit=True)
        else:
            target.enter_crop_mode()
            self.ref_scene.toastRequested.emit(tr("toast_crop_mode"), "info")

    def toggle_grayscale_selected(self):
        imgs = [it for it in self.ref_scene.selected_board_items() if isinstance(it, ReferenceImageItem)]
        if not imgs:
            return
        new_val = not imgs[0].grayscale
        for it in imgs:
            it.set_grayscale(new_val)
        self.ref_scene.structureChanged.emit()

    def flip_selected(self, horizontal: bool = True):
        imgs = [it for it in self.ref_scene.selected_board_items() if isinstance(it, ReferenceImageItem)]
        for it in imgs:
            if horizontal:
                it.set_flip(flip_h=not it.flip_h)
            else:
                it.set_flip(flip_v=not it.flip_v)

    def reset_transform_selected(self):
        items = [it for it in self.ref_scene.selected_board_items() if not it.locked]
        if not items:
            return
        old_s = {it.item_id: (QPointF(it.pos()), float(it.scale()), float(it.rotation())) for it in items}
        new_s = {it.item_id: (QPointF(it.pos()), 1.0, 0.0) for it in items}
        self.ref_scene.undo_stack.push(TransformItemsCommand(self.ref_scene, old_s, new_s, "Reset Transform"))
        for it in items:
            if isinstance(it, ReferenceImageItem):
                it.set_flip(flip_h=False, flip_v=False)
                it.reset_crop()

    # ------------------------------------------------------------------
    # Context Menu (Right-Click & Alt+F1)
    # ------------------------------------------------------------------
    def contextMenuEvent(self, event):
        if self.tool_mode == ToolMode.EYEDROPPER:
            self.set_tool(ToolMode.SELECT)
            return
        self._show_context_menu(event.pos())

    def _show_context_menu(self, vp_pos: QPoint):
        scene_pos = self.mapToScene(vp_pos)
        clicked = self.itemAt(vp_pos)
        if isinstance(clicked, BaseBoardItem) and not clicked.isSelected():
            self.ref_scene.clearSelection()
            clicked.setSelected(True)

        selected = self.ref_scene.selected_board_items()
        has_img = any(isinstance(it, ReferenceImageItem) for it in selected)
        has_palette = any(isinstance(it, PaletteCardItem) for it in selected)
        has_frame = any(isinstance(it, FrameItem) for it in selected)
        has_group = any(it.group_id is not None for it in selected)

        menu = QMenu(self)

        # Creation / Paste
        act_paste = menu.addAction(tr("vctx_paste"))
        act_paste.triggered.connect(self.paste_from_clipboard)

        act_note = menu.addAction(tr("vctx_add_note"))
        act_note.triggered.connect(lambda: self.add_text_note(scene_pos))

        act_eye = menu.addAction(tr("vctx_eyedropper"))
        act_eye.triggered.connect(lambda: self.set_tool(ToolMode.EYEDROPPER))

        menu.addSeparator()

        # Image actions
        if has_img:
            act_extract = menu.addAction(tr("vctx_extract_palette"))
            act_extract.triggered.connect(self.extract_palette_from_selected)

            act_crop = menu.addAction(tr("vctx_crop"))
            act_crop.triggered.connect(self.toggle_crop_selected)

            act_gray = menu.addAction(tr("vctx_grayscale"))
            act_gray.triggered.connect(self.toggle_grayscale_selected)

            act_fh = menu.addAction(tr("vctx_flip_h"))
            act_fh.triggered.connect(lambda: self.flip_selected(True))

            act_fv = menu.addAction(tr("vctx_flip_v"))
            act_fv.triggered.connect(lambda: self.flip_selected(False))

            act_reset = menu.addAction(tr("vctx_reset_transform"))
            act_reset.triggered.connect(self.reset_transform_selected)
            menu.addSeparator()

        if has_palette:
            pal = next(it for it in selected if isinstance(it, PaletteCardItem))
            act_orient = menu.addAction(tr("vctx_toggle_orient"))
            act_orient.triggered.connect(pal.toggle_orientation)

            act_copy_all = menu.addAction(tr("vctx_copy_all_hex"))
            act_copy_all.triggered.connect(
                lambda: (
                    QGuiApplication.clipboard().setText(", ".join(s.hex_color for s in pal.swatches)),
                    self.ref_scene.toastRequested.emit(tr("toast_all_hex_copied"), "color"),
                )
            )
            menu.addSeparator()

        if has_frame:
            fr = next(it for it in selected if isinstance(it, FrameItem))
            act_ren = menu.addAction(tr("vctx_rename_frame"))
            act_ren.triggered.connect(lambda: self.ref_scene.request_rename_frame(fr))

            color_sub = menu.addMenu(tr("vctx_frame_color"))
            for cname, chex in Palette.FRAME_COLORS:
                a = color_sub.addAction(cname)
                a.triggered.connect(lambda _=False, c=chex, f=fr: (setattr(f, "accent_color", c), f.update(), self.ref_scene.structureChanged.emit()))
            menu.addSeparator()

        # Grouping, Frames & Layers
        if selected:
            if len(selected) >= 2:
                act_grp = menu.addAction(tr("vctx_group"))
                act_grp.triggered.connect(lambda: self.ref_scene.group_selected())
            if has_group:
                act_ungrp = menu.addAction(tr("vctx_ungroup"))
                act_ungrp.triggered.connect(self.ref_scene.ungroup_selected)

            act_wrap = menu.addAction(tr("vctx_wrap_frame"))
            act_wrap.triggered.connect(lambda: self.ref_scene.wrap_selection_in_frame())

            layer_sub = menu.addMenu(tr("vctx_move_board"))
            for lyr in self.ref_scene.layers:
                a = layer_sub.addAction(lyr.name)
                a.triggered.connect(lambda _=False, lid=lyr.layer_id: self.ref_scene.move_items_to_layer(selected, lid))

            z_sub = menu.addMenu(tr("vctx_z_order"))
            z_sub.addAction(tr("vctx_z_front")).triggered.connect(
                lambda: self.ref_scene.adjust_z_order(selected, "front")
            )
            z_sub.addAction(tr("vctx_z_up")).triggered.connect(
                lambda: self.ref_scene.adjust_z_order(selected, "up")
            )
            z_sub.addAction(tr("vctx_z_down")).triggered.connect(
                lambda: self.ref_scene.adjust_z_order(selected, "down")
            )
            z_sub.addAction(tr("vctx_z_back")).triggered.connect(
                lambda: self.ref_scene.adjust_z_order(selected, "back")
            )

            menu.addSeparator()

        # Arrange & Normalize (BeeRef Mass Actions)
        arr_sub = menu.addMenu(tr("vctx_arrange"))
        arr_sub.addAction(tr("arr_optimal")).triggered.connect(lambda: self.ref_scene.arrange_selected("optimal"))
        arr_sub.addAction(tr("arr_horizontal")).triggered.connect(lambda: self.ref_scene.arrange_selected("horizontal"))
        arr_sub.addAction(tr("arr_vertical")).triggered.connect(lambda: self.ref_scene.arrange_selected("vertical"))
        arr_sub.addAction(tr("arr_grid")).triggered.connect(lambda: self.ref_scene.arrange_selected("grid"))

        if has_img and len(selected) >= 2:
            norm_sub = menu.addMenu(tr("vctx_normalize"))
            norm_sub.addAction(tr("vctx_norm_h")).triggered.connect(lambda: self.ref_scene.normalize_selected("height"))
            norm_sub.addAction(tr("vctx_norm_w")).triggered.connect(lambda: self.ref_scene.normalize_selected("width"))
            norm_sub.addAction(tr("vctx_norm_s")).triggered.connect(lambda: self.ref_scene.normalize_selected("size"))

        menu.addSeparator()
        menu.addAction(tr("vctx_fit_all")).triggered.connect(lambda: self.fit_content(False))
        menu.addAction(tr("vctx_export")).triggered.connect(lambda: self.exportRequested.emit(False))

        if selected:
            menu.addSeparator()
            act_del = menu.addAction(tr("vctx_delete"))
            act_del.triggered.connect(self.ref_scene.delete_selected)

        menu.exec(self.viewport().mapToGlobal(vp_pos))
