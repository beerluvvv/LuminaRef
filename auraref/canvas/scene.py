"""RefScene: manages Layers, Frames, Groups, Z-Ordering, Undo/Redo hooks, and Mass Operations."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QGuiApplication, QPainter, QPen, QUndoStack
from PyQt6.QtWidgets import QGraphicsItem, QGraphicsScene

from auraref.canvas.arrange import (
    compute_arrange_grid,
    compute_arrange_horizontal,
    compute_arrange_optimal,
    compute_arrange_vertical,
    compute_normalize_scales,
)
from auraref.canvas.items import (
    BaseBoardItem,
    FrameItem,
    PaletteCardItem,
    ReferenceImageItem,
    TextNoteItem,
)
from auraref.core.models import ColorSwatch, LayerData, MAIN_LAYER_ID, new_id
from auraref.i18n import tr
from auraref.theme import Palette, qcolor


@dataclass
class GroupData:
    group_id: str
    name: str
    layer_id: str = MAIN_LAYER_ID
    parent_frame_id: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "group_id": self.group_id,
            "name": self.name,
            "layer_id": self.layer_id,
            "parent_frame_id": self.parent_frame_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "GroupData":
        return cls(
            group_id=data["group_id"],
            name=data.get("name", "Group"),
            layer_id=data.get("layer_id", MAIN_LAYER_ID),
            parent_frame_id=data.get("parent_frame_id"),
        )


class RefScene(QGraphicsScene):
    """Infinite reference board scene with Layers, Frames, Groups, and Undo Stack."""

    structureChanged = pyqtSignal()
    activeBoardChanged = pyqtSignal(str, str)  # (prev_board_id, new_board_id)
    toastRequested = pyqtSignal(str, str)  # (message, kind)
    colorPicked = pyqtSignal(object, bool)  # (ColorSwatch, add_to_palette)
    renameFrameRequested = pyqtSignal(object)  # FrameItem

    def __init__(self, parent=None):
        super().__init__(parent)
        # Generous infinite-feeling canvas bounds
        self.setSceneRect(-50000, -50000, 100000, 100000)

        self.undo_stack = QUndoStack(self)
        self.layers: List[LayerData] = [
            LayerData(layer_id=MAIN_LAYER_ID, name=tr("default_board_name"), is_main=True, order=0, color="#7C9CFF")
        ]
        self.active_layer_id: str = MAIN_LAYER_ID
        self.groups: Dict[str, GroupData] = {}
        self.items_by_id: Dict[str, BaseBoardItem] = {}
        self._z_counter: float = 1.0
        self._syncing_selection = False
        self.direct_group_edit_id: Optional[str] = None

        self.selectionChanged.connect(self._on_selection_changed)

    # ------------------------------------------------------------------
    # Layer Management
    # ------------------------------------------------------------------
    def get_layer(self, layer_id: str) -> Optional[LayerData]:
        for lyr in self.layers:
            if lyr.layer_id == layer_id:
                return lyr
        return None

    def active_layer(self) -> LayerData:
        return self.get_layer(self.active_layer_id) or self.layers[0]

    def active_board_items(self) -> List[BaseBoardItem]:
        return [it for it in self.items_by_id.values() if it.layer_id == self.active_layer_id]

    def apply_board_visibility(self):
        """Show ONLY the active board's items so each board is an independent workspace."""
        for it in self.items_by_id.values():
            lyr = self.get_layer(it.layer_id)
            should_show = (it.layer_id == self.active_layer_id) and (lyr.visible if lyr else True)
            it.setVisible(should_show)
            if not should_show and it.isSelected():
                it.setSelected(False)
        self.direct_group_edit_id = None
        self.update()

    def set_active_layer(self, layer_id: str):
        if not self.get_layer(layer_id):
            return
        if self.active_layer_id == layer_id:
            return
        prev_id = self.active_layer_id
        self.active_layer_id = layer_id
        self.clearSelection()
        self.apply_board_visibility()
        self.activeBoardChanged.emit(prev_id, layer_id)
        self.structureChanged.emit()

    def create_layer(self, name: Optional[str] = None, color: Optional[str] = None) -> LayerData:
        idx = len(self.layers)
        if not name:
            name = tr("default_board_numbered", n=idx + 1)
        if not color:
            # Skip index 1 (Cobalt) right after default blue main board so adjacent boards look distinct
            _, color = Palette.FRAME_COLORS[(idx + 1) % len(Palette.FRAME_COLORS)]
        layer = LayerData(layer_id=new_id("layer"), name=name, color=color, order=idx)
        self.layers.append(layer)
        prev_id = self.active_layer_id
        self.active_layer_id = layer.layer_id
        self.clearSelection()
        self.recompute_all_z_values()
        self.apply_board_visibility()
        self.activeBoardChanged.emit(prev_id, layer.layer_id)
        self.structureChanged.emit()
        return layer

    def rename_layer(self, layer_id: str, new_name: str):
        lyr = self.get_layer(layer_id)
        if lyr and new_name.strip():
            lyr.name = new_name.strip()
            self.structureChanged.emit()

    def set_layer_visible(self, layer_id: str, visible: bool):
        lyr = self.get_layer(layer_id)
        if not lyr:
            return
        lyr.visible = visible
        self.apply_board_visibility()
        self.structureChanged.emit()

    def set_layer_locked(self, layer_id: str, locked: bool):
        lyr = self.get_layer(layer_id)
        if not lyr:
            return
        lyr.locked = locked
        for it in self.items_by_id.values():
            if it.layer_id == layer_id:
                it.set_locked(locked)
        self.structureChanged.emit()

    def delete_layer(self, layer_id: str, move_items_to_main: bool = True) -> bool:
        lyr = self.get_layer(layer_id)
        if not lyr or lyr.is_main:
            return False
        for it in list(self.items_by_id.values()):
            if it.layer_id == layer_id:
                if move_items_to_main:
                    it.layer_id = MAIN_LAYER_ID
                    it.set_locked(self.layers[0].locked)
                else:
                    self.unregister_item(it)
        for grp in list(self.groups.values()):
            if grp.layer_id == layer_id:
                if move_items_to_main:
                    grp.layer_id = MAIN_LAYER_ID
                else:
                    self.groups.pop(grp.group_id, None)

        self.layers = [l for l in self.layers if l.layer_id != layer_id]
        for i, l in enumerate(self.layers):
            l.order = i
        prev_id = self.active_layer_id
        if self.active_layer_id == layer_id:
            self.active_layer_id = MAIN_LAYER_ID
        self.recompute_all_z_values()
        self.apply_board_visibility()
        if prev_id != self.active_layer_id:
            self.activeBoardChanged.emit(prev_id, self.active_layer_id)
        self.structureChanged.emit()
        return True

    def move_layer_order(self, layer_id: str, direction: int):
        """direction: +1 moves board higher, -1 moves board lower."""
        idx = next((i for i, l in enumerate(self.layers) if l.layer_id == layer_id), -1)
        if idx < 0:
            return
        new_idx = idx + direction
        if new_idx < 0 or new_idx >= len(self.layers):
            return
        self.layers[idx], self.layers[new_idx] = self.layers[new_idx], self.layers[idx]
        for i, l in enumerate(self.layers):
            l.order = i
        self.recompute_all_z_values()
        self.structureChanged.emit()

    def move_items_to_layer(self, items: List[BaseBoardItem], target_layer_id: str):
        lyr = self.get_layer(target_layer_id)
        if not lyr or not items:
            return
        expanded = self._expand_with_frame_and_group_members(items)
        for it in expanded:
            it.layer_id = target_layer_id
            it.set_locked(lyr.locked)
            if it.parent_frame_id:
                parent_f = self.items_by_id.get(it.parent_frame_id)
                if parent_f and parent_f.layer_id != target_layer_id:
                    it.parent_frame_id = None
            if it.group_id and it.group_id in self.groups:
                self.groups[it.group_id].layer_id = target_layer_id
        self.recompute_all_z_values()
        self.apply_board_visibility()
        self.structureChanged.emit()

    # ------------------------------------------------------------------
    # Item Registration & Z-Order Engine
    # ------------------------------------------------------------------
    def next_local_z(self) -> float:
        self._z_counter += 1.0
        return self._z_counter

    def register_item(self, item: BaseBoardItem, assign_z: bool = True):
        if assign_z and item.local_z <= 0:
            item.local_z = self.next_local_z()
        else:
            self._z_counter = max(self._z_counter, item.local_z + 1.0)

        lyr = self.get_layer(item.layer_id)
        if lyr is None:
            item.layer_id = MAIN_LAYER_ID
            lyr = self.layers[0]
        item.setVisible(item.layer_id == self.active_layer_id and lyr.visible)
        if lyr.locked:
            item.set_locked(True)

        self.items_by_id[item.item_id] = item
        if item.scene() is not self:
            self.addItem(item)
        self._apply_item_z(item)
        self.structureChanged.emit()

    def unregister_item(self, item: BaseBoardItem):
        if item.item_id in self.items_by_id:
            self.items_by_id.pop(item.item_id, None)
        # If it was a frame, detach its children cleanly
        if item.item_type == "frame":
            for child in self.items_by_id.values():
                if child.parent_frame_id == item.item_id:
                    child.parent_frame_id = None
        if item.scene() is self:
            self.removeItem(item)
        self._cleanup_empty_groups()
        self.structureChanged.emit()

    def _apply_item_z(self, item: BaseBoardItem):
        layer_idx = next((i for i, l in enumerate(self.layers) if l.layer_id == item.layer_id), 0)
        base = layer_idx * 10000.0
        # Frames sit below content within the same layer so images/notes are always on top of frames
        band = 0.0 if item.item_type == "frame" else 5000.0
        item.setZValue(base + band + (item.local_z % 4900.0))

    def recompute_all_z_values(self):
        for item in self.items_by_id.values():
            self._apply_item_z(item)

    def adjust_z_order(self, items: List[BaseBoardItem], mode: str):
        """mode: 'front', 'back', 'up', 'down'."""
        if not items:
            return
        same_kind = [
            it for it in self.items_by_id.values()
            if it.item_type == items[0].item_type and it.layer_id == items[0].layer_id
        ]
        if not same_kind:
            return
        min_z = min(it.local_z for it in same_kind)
        max_z = max(it.local_z for it in same_kind)
        for it in items:
            if mode == "front":
                it.local_z = max_z + 1.0
                max_z = it.local_z
            elif mode == "back":
                it.local_z = max(0.1, min_z - 1.0)
                min_z = it.local_z
            elif mode == "up":
                it.local_z += 1.5
            elif mode == "down":
                it.local_z = max(0.1, it.local_z - 1.5)
            self._apply_item_z(it)
        self.structureChanged.emit()

    # ------------------------------------------------------------------
    # Frame Containment (Auto-Attach, Move Children, Wrap Selection)
    # ------------------------------------------------------------------
    def frame_children(self, frame_id: str) -> List[BaseBoardItem]:
        return [
            it for it in self.items_by_id.values()
            if it.parent_frame_id == frame_id and it.item_type != "frame"
        ]

    def move_frame_children(self, frame_id: str, delta: QPointF):
        for child in self.frame_children(frame_id):
            if not child.isSelected():
                child.setPos(child.pos() + delta)

    def find_frame_at_point(self, scene_pt: QPointF, layer_id: Optional[str] = None) -> Optional[FrameItem]:
        frames = [
            it for it in self.items_by_id.values()
            if isinstance(it, FrameItem) and it.isVisible()
        ]
        frames.sort(key=lambda f: f.zValue(), reverse=True)
        for f in frames:
            if layer_id and f.layer_id != layer_id:
                continue
            if f.scene_content_rect().contains(scene_pt):
                return f
        return None

    def update_frame_membership_for_items(self, items: List[BaseBoardItem]):
        """Attach/detach moved items based on whether their center lies inside a Frame."""
        changed = False
        for it in items:
            if isinstance(it, FrameItem):
                continue
            center = it.sceneBoundingRect().center()
            frame = self.find_frame_at_point(center)
            new_fid = frame.item_id if frame else None
            if it.parent_frame_id != new_fid:
                it.parent_frame_id = new_fid
                if frame:
                    it.layer_id = frame.layer_id
                    self._apply_item_z(it)
                changed = True
        if changed:
            self.structureChanged.emit()

    def highlight_drop_frame(self, scene_pt: Optional[QPointF]):
        target = self.find_frame_at_point(scene_pt) if scene_pt is not None else None
        for it in self.items_by_id.values():
            if isinstance(it, FrameItem):
                hl = (it is target)
                if it.drop_highlight != hl:
                    it.drop_highlight = hl
                    it.update()

    def wrap_selection_in_frame(self, title: str = "New Frame") -> Optional[FrameItem]:
        selected = [it for it in self.selected_board_items() if not isinstance(it, FrameItem)]
        if not selected:
            return None
        bounds = QRectF()
        for it in selected:
            bounds = bounds.united(it.sceneBoundingRect())
        pad = 32.0
        frame_rect = bounds.adjusted(-pad, -pad, pad, pad)
        color_idx = sum(1 for it in self.items_by_id.values() if isinstance(it, FrameItem))
        _, accent = Palette.FRAME_COLORS[color_idx % len(Palette.FRAME_COLORS)]

        frame = FrameItem(
            title=title,
            width=frame_rect.width(),
            height=frame_rect.height(),
            accent_color=accent,
            layer_id=selected[0].layer_id,
        )
        frame.setPos(frame_rect.topLeft())

        from auraref.core.commands import AddItemsCommand

        self.undo_stack.push(AddItemsCommand(self, [frame], "Create Frame"))
        for it in selected:
            it.parent_frame_id = frame.item_id
        self.structureChanged.emit()
        return frame

    def request_rename_frame(self, frame: FrameItem):
        self.renameFrameRequested.emit(frame)

    # ------------------------------------------------------------------
    # Grouping
    # ------------------------------------------------------------------
    def group_members(self, group_id: str) -> List[BaseBoardItem]:
        return [it for it in self.items_by_id.values() if it.group_id == group_id]

    def group_selected(self, name: Optional[str] = None) -> Optional[GroupData]:
        selected = [it for it in self.selected_board_items() if not isinstance(it, FrameItem)]
        if len(selected) < 2:
            self.toastRequested.emit(tr("toast_need_2_group"), "info")
            return None
        gid = new_id("grp")
        gname = name or tr("default_group_numbered", n=len(self.groups) + 1)
        layer_id = selected[0].layer_id
        parent_fid = next((it.parent_frame_id for it in selected if it.parent_frame_id), None)
        grp = GroupData(group_id=gid, name=gname, layer_id=layer_id, parent_frame_id=parent_fid)

        from auraref.core.commands import GroupItemsCommand

        self.undo_stack.push(GroupItemsCommand(self, grp, selected))
        self.toastRequested.emit(tr("toast_group_created", name=gname, count=len(selected)), "success")
        return grp

    def ungroup_selected(self):
        selected = self.selected_board_items()
        gids = {it.group_id for it in selected if it.group_id}
        if not gids:
            return
        from auraref.core.commands import UngroupItemsCommand

        self.undo_stack.push(UngroupItemsCommand(self, list(gids)))
        self.toastRequested.emit(tr("toast_group_ungrouped"), "info")

    def _cleanup_empty_groups(self):
        active_gids = {it.group_id for it in self.items_by_id.values() if it.group_id}
        for gid in list(self.groups.keys()):
            if gid not in active_gids:
                self.groups.pop(gid, None)

    def _on_selection_changed(self):
        if self._syncing_selection:
            return
        selected = self.selected_board_items()
        if not selected:
            self.direct_group_edit_id = None
            return

        # Expand selection to full group members unless user explicitly entered direct-group-edit mode
        self._syncing_selection = True
        try:
            gids = {
                it.group_id for it in selected
                if it.group_id and it.group_id != self.direct_group_edit_id
            }
            if gids:
                for it in self.items_by_id.values():
                    if it.group_id in gids and it.isVisible() and not it.isSelected():
                        it.setSelected(True)
        finally:
            self._syncing_selection = False
        self.update()

    def drawForeground(self, painter: QPainter, rect: QRectF):
        """Draw crisp subtle dashed outlines around active selected groups."""
        super().drawForeground(painter, rect)
        selected_gids: Set[str] = {
            it.group_id for it in self.selected_board_items() if it.group_id
        }
        if not selected_gids:
            return

        t = painter.worldTransform()
        inv = 1.0 / max(0.05, abs(t.m11()))
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for gid in selected_gids:
            members = [m for m in self.group_members(gid) if m.isVisible()]
            if len(members) < 2:
                continue
            br = QRectF()
            for m in members:
                br = br.united(m.sceneBoundingRect())
            br = br.adjusted(-8 * inv, -8 * inv, 8 * inv, 8 * inv)
            pen = QPen(qcolor(Palette.ACCENT_GOLD, 180), 1.3 * inv, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(br, 6 * inv, 6 * inv)
        painter.restore()

    # ------------------------------------------------------------------
    # Helpers, Selection & Undo Recording Hooks
    # ------------------------------------------------------------------
    def selected_board_items(self) -> List[BaseBoardItem]:
        return [it for it in self.selectedItems() if isinstance(it, BaseBoardItem)]

    def _expand_with_frame_and_group_members(self, items: List[BaseBoardItem]) -> List[BaseBoardItem]:
        seen = set()
        out = []
        queue = list(items)
        while queue:
            it = queue.pop(0)
            if it.item_id in seen:
                continue
            seen.add(it.item_id)
            out.append(it)
            if isinstance(it, FrameItem):
                queue.extend(self.frame_children(it.item_id))
            if it.group_id:
                queue.extend(self.group_members(it.group_id))
        return out

    def delete_selected(self):
        selected = [it for it in self.selected_board_items() if not it.locked]
        if not selected:
            return
        from auraref.core.commands import DeleteItemsCommand

        self.undo_stack.push(DeleteItemsCommand(self, selected))

    def record_transform_change(self, item: BaseBoardItem, old_state: Tuple, new_state: Tuple):
        from auraref.core.commands import TransformItemsCommand

        self.undo_stack.push(TransformItemsCommand(self, {item.item_id: old_state}, {item.item_id: new_state}))

    def record_crop_change(self, item: ReferenceImageItem, old_crop: QRectF, new_crop: QRectF):
        from auraref.core.commands import CropItemCommand

        self.undo_stack.push(CropItemCommand(self, item, old_crop, new_crop))

    def record_frame_resize(self, frame: FrameItem, old_state: Tuple, new_state: Tuple):
        from auraref.core.commands import ResizeFrameCommand

        self.undo_stack.push(ResizeFrameCommand(self, frame, old_state, new_state))

    def copy_swatch_to_clipboard(self, swatch: ColorSwatch, as_rgb: bool = False):
        text = swatch.rgb_str if as_rgb else swatch.hex_color.upper()
        QGuiApplication.clipboard().setText(text)
        self.toastRequested.emit(tr("toast_copied", text=text), "color")

    # ------------------------------------------------------------------
    # Mass Operations (BeeRef Parity)
    # ------------------------------------------------------------------
    def arrange_selected(self, mode: str = "optimal"):
        items = [it for it in self.selected_board_items() if not isinstance(it, FrameItem) and not it.locked]
        if len(items) < 2:
            items = [it for it in self.items_by_id.values() if isinstance(it, ReferenceImageItem) and it.isVisible() and not it.locked]
        if len(items) < 2:
            self.toastRequested.emit(tr("toast_need_2_arrange"), "info")
            return

        fn_map = {
            "optimal": compute_arrange_optimal,
            "horizontal": compute_arrange_horizontal,
            "vertical": compute_arrange_vertical,
            "grid": compute_arrange_grid,
        }
        targets = fn_map.get(mode, compute_arrange_optimal)(items)
        if not targets:
            return

        old_states = {
            it.item_id: (QPointF(it.pos()), float(it.scale()), float(it.rotation()))
            for it in items if it.item_id in targets
        }
        new_states = {
            it.item_id: (targets[it.item_id], float(it.scale()), float(it.rotation()))
            for it in items if it.item_id in targets
        }
        from auraref.core.commands import TransformItemsCommand

        self.undo_stack.push(TransformItemsCommand(self, old_states, new_states, f"Arrange ({mode})"))
        self.toastRequested.emit(tr("toast_arranged"), "success")

    def normalize_selected(self, mode: str = "height"):
        items = [it for it in self.selected_board_items() if isinstance(it, ReferenceImageItem) and not it.locked]
        if len(items) < 2:
            self.toastRequested.emit(tr("toast_need_2_norm"), "info")
            return
        scales = compute_normalize_scales(items, mode=mode)
        if not scales:
            return
        old_states = {
            it.item_id: (QPointF(it.pos()), float(it.scale()), float(it.rotation()))
            for it in items if it.item_id in scales
        }
        new_states = {
            it.item_id: (QPointF(it.pos()), scales[it.item_id], float(it.rotation()))
            for it in items if it.item_id in scales
        }
        from auraref.core.commands import TransformItemsCommand

        self.undo_stack.push(TransformItemsCommand(self, old_states, new_states, f"Normalize {mode}"))
        self.toastRequested.emit(tr("toast_normalized", mode=mode), "success")

    def content_bounding_rect(self) -> QRectF:
        rect = QRectF()
        for it in self.items_by_id.values():
            if it.isVisible():
                rect = rect.united(it.sceneBoundingRect())
        return rect

    def reset_board(self):
        self.undo_stack.clear()
        for it in list(self.items_by_id.values()):
            if it.scene() is self:
                self.removeItem(it)
        self.items_by_id.clear()
        self.groups.clear()
        self.layers = [
            LayerData(layer_id=MAIN_LAYER_ID, name=tr("default_board_name"), is_main=True, order=0, color="#7C9CFF")
        ]
        self.active_layer_id = MAIN_LAYER_ID
        self._z_counter = 1.0
        self.structureChanged.emit()
