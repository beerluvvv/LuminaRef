"""QUndoCommand implementations for full Undo/Redo across all board actions."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QUndoCommand

from auraref.canvas.items import BaseBoardItem, FrameItem, ReferenceImageItem


class AddItemsCommand(QUndoCommand):
    def __init__(self, scene, items: List[BaseBoardItem], text: str = "Add Items"):
        super().__init__(text)
        self.scene = scene
        self.items = list(items)

    def redo(self):
        for it in self.items:
            self.scene.register_item(it, assign_z=(it.local_z <= 0))

    def undo(self):
        for it in self.items:
            self.scene.unregister_item(it)


class DeleteItemsCommand(QUndoCommand):
    def __init__(self, scene, items: List[BaseBoardItem], text: str = "Delete Items"):
        super().__init__(text)
        self.scene = scene
        self.items = list(items)
        # Preserve frame child links and group memberships for faithful undo
        self.detached_children: List[Tuple[str, str]] = []
        self.saved_groups: Dict[str, object] = {}
        for it in self.items:
            if isinstance(it, FrameItem):
                for ch in self.scene.frame_children(it.item_id):
                    self.detached_children.append((ch.item_id, it.item_id))
            if it.group_id and it.group_id in self.scene.groups:
                self.saved_groups[it.group_id] = self.scene.groups[it.group_id]

    def redo(self):
        for it in self.items:
            self.scene.unregister_item(it)

    def undo(self):
        for gid, grp in self.saved_groups.items():
            self.scene.groups[gid] = grp
        for it in self.items:
            self.scene.register_item(it, assign_z=False)
        for child_id, frame_id in self.detached_children:
            ch = self.scene.items_by_id.get(child_id)
            if ch:
                ch.parent_frame_id = frame_id
        self.scene.structureChanged.emit()


class TransformItemsCommand(QUndoCommand):
    """Records position, scale, and rotation changes for 1 or more items."""

    def __init__(
        self,
        scene,
        old_states: Dict[str, Tuple[QPointF, float, float]],
        new_states: Dict[str, Tuple[QPointF, float, float]],
        text: str = "Transform",
    ):
        super().__init__(text)
        self.scene = scene
        self.old_states = old_states
        self.new_states = new_states
        self._first_redo = True

    def _apply(self, states: Dict[str, Tuple[QPointF, float, float]]):
        moved: List[BaseBoardItem] = []
        for item_id, (pos, scale, rot) in states.items():
            it = self.scene.items_by_id.get(item_id)
            if not it:
                continue
            it.setPos(pos)
            it.setScale(scale)
            it.setRotation(rot)
            moved.append(it)
        if moved:
            self.scene.update_frame_membership_for_items(moved)
        self.scene.update()

    def redo(self):
        if self._first_redo:
            self._first_redo = False
            # Ensure target state is applied (needed for arrange/normalize)
            self._apply(self.new_states)
            return
        self._apply(self.new_states)

    def undo(self):
        self._apply(self.old_states)


class CropItemCommand(QUndoCommand):
    def __init__(self, scene, item: ReferenceImageItem, old_crop: QRectF, new_crop: QRectF):
        super().__init__("Crop Image")
        self.scene = scene
        self.item = item
        self.old_crop = QRectF(old_crop)
        self.new_crop = QRectF(new_crop)

    def redo(self):
        self.item.set_crop_rect(self.new_crop)

    def undo(self):
        self.item.set_crop_rect(self.old_crop)


class ResizeFrameCommand(QUndoCommand):
    def __init__(
        self,
        scene,
        frame: FrameItem,
        old_state: Tuple[QPointF, QRectF],
        new_state: Tuple[QPointF, QRectF],
    ):
        super().__init__("Resize Frame")
        self.scene = scene
        self.frame = frame
        self.old_pos, self.old_rect = old_state
        self.new_pos, self.new_rect = new_state

    def redo(self):
        self.frame.setPos(self.new_pos)
        self.frame.set_frame_size(self.new_rect.width(), self.new_rect.height())

    def undo(self):
        self.frame.setPos(self.old_pos)
        self.frame.set_frame_size(self.old_rect.width(), self.old_rect.height())


class GroupItemsCommand(QUndoCommand):
    def __init__(self, scene, group_data, items: List[BaseBoardItem]):
        super().__init__("Group Items")
        self.scene = scene
        self.group_data = group_data
        self.items = list(items)
        self.prev_group_ids = {it.item_id: it.group_id for it in self.items}
        self.prev_frame_ids = {it.item_id: it.parent_frame_id for it in self.items}

    def redo(self):
        self.scene.groups[self.group_data.group_id] = self.group_data
        for it in self.items:
            it.group_id = self.group_data.group_id
            it.parent_frame_id = self.group_data.parent_frame_id
        self.scene.structureChanged.emit()
        self.scene.update()

    def undo(self):
        self.scene.groups.pop(self.group_data.group_id, None)
        for it in self.items:
            it.group_id = self.prev_group_ids.get(it.item_id)
            it.parent_frame_id = self.prev_frame_ids.get(it.item_id)
        self.scene.structureChanged.emit()
        self.scene.update()


class UngroupItemsCommand(QUndoCommand):
    def __init__(self, scene, group_ids: List[str]):
        super().__init__("Ungroup Items")
        self.scene = scene
        self.saved_groups = {
            gid: scene.groups[gid] for gid in group_ids if gid in scene.groups
        }
        self.member_map: Dict[str, List[BaseBoardItem]] = {
            gid: scene.group_members(gid) for gid in self.saved_groups
        }

    def redo(self):
        for gid, members in self.member_map.items():
            for m in members:
                m.group_id = None
            self.scene.groups.pop(gid, None)
        self.scene.structureChanged.emit()
        self.scene.update()

    def undo(self):
        for gid, grp in self.saved_groups.items():
            self.scene.groups[gid] = grp
            for m in self.member_map.get(gid, []):
                m.group_id = gid
        self.scene.structureChanged.emit()
        self.scene.update()
