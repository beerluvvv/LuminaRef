"""Collapsible Studio Drawer: Layers & Hierarchy Tree, Color Palette Dock, and Properties Inspector."""

from __future__ import annotations

from typing import List, Optional

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QGuiApplication, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStyledItemDelegate,
    QTabWidget,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from auraref.canvas.items import (
    BaseBoardItem,
    FrameItem,
    PaletteCardItem,
    ReferenceImageItem,
    TextNoteItem,
)
from auraref.canvas.scene import RefScene
from auraref.canvas.view import RefView, ToolMode
from auraref.core.models import ColorSwatch, LayerData
from auraref.i18n import tr
from auraref.theme import Palette, qcolor
from auraref.ui import icons


def _color_dot_icon(hex_color: str, size: int = 12) -> QIcon:
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(hex_color))
    p.drawEllipse(2, 2, size - 4, size - 4)
    p.end()
    return QIcon(pm)


def _board_status_icon(hex_color: str, active: bool, size: int = 16) -> QIcon:
    """Active board gets a luminous filled badge with ring; inactive boards get a subtle outline ring."""
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    col = QColor(hex_color)
    if active:
        halo = QColor(col)
        halo.setAlpha(75)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(1, 1, size - 2, size - 2)
        p.setBrush(col)
        p.setPen(QPen(QColor("#FFFFFF"), 1.2))
        p.drawEllipse(4, 4, size - 8, size - 8)
    else:
        muted = QColor(col)
        muted.setAlpha(155)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(muted, 1.5))
        p.drawEllipse(4, 4, size - 8, size - 8)
    p.end()
    return QIcon(pm)


ACTIVE_BOARD_ROLE = Qt.ItemDataRole.UserRole + 1


class _BoardTreeDelegate(QStyledItemDelegate):
    """Paints a sleek translucent accent pill + left indicator bar behind the active board row."""

    def paint(self, painter: QPainter, option, index):
        if index.data(ACTIVE_BOARD_ROLE):
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            r = option.rect.adjusted(2, 1, -2, -1)
            painter.setBrush(QBrush(qcolor(Palette.ACCENT, 44)))
            painter.setPen(QPen(qcolor(Palette.ACCENT, 110), 1.0))
            painter.drawRoundedRect(r, 8, 8)
            # Crisp glowing left accent pill bar
            bar = r.adjusted(2, 5, -(r.width() - 5), -5)
            painter.setBrush(QBrush(qcolor(Palette.ACCENT)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(bar, 1.5, 1.5)
            painter.restore()
        super().paint(painter, option, index)


# ---------------------------------------------------------------------------
# 1. Layers & Hierarchy Panel (Main Board, User Layers, Frames, Groups, Items)
# ---------------------------------------------------------------------------
class LayersPanel(QWidget):
    def __init__(self, scene: RefScene, view: RefView, parent=None):
        super().__init__(parent)
        self.scene = scene
        self.view = view
        self._rebuilding = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # Header actions row
        top_row = QHBoxLayout()
        top_row.setSpacing(4)
        lbl = QLabel(tr("sec_boards_hierarchy"))
        lbl.setObjectName("SectionTitle")
        top_row.addWidget(lbl)
        top_row.addStretch()

        self.btn_add_layer = QToolButton()
        self.btn_add_layer.setIcon(icons.icon_plus())
        self.btn_add_layer.setToolTip(tr("tip_create_board"))
        self.btn_add_layer.clicked.connect(self._create_layer)
        top_row.addWidget(self.btn_add_layer)

        self.btn_add_frame = QToolButton()
        self.btn_add_frame.setIcon(icons.icon_frame())
        self.btn_add_frame.setToolTip(tr("tip_create_frame"))
        self.btn_add_frame.clicked.connect(self._create_or_wrap_frame)
        top_row.addWidget(self.btn_add_frame)

        self.btn_group = QToolButton()
        self.btn_group.setIcon(icons.icon_group())
        self.btn_group.setToolTip(tr("tip_group_selected"))
        self.btn_group.clicked.connect(lambda: self.scene.group_selected())
        top_row.addWidget(self.btn_group)

        layout.addLayout(top_row)

        # Tree showing Layers -> Frames -> Groups -> Items
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(16)
        self.tree.setAnimated(True)
        self.tree.setItemDelegate(_BoardTreeDelegate(self.tree))
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._show_tree_menu)
        self.tree.itemClicked.connect(self._on_tree_clicked)
        self.tree.itemDoubleClicked.connect(self._on_tree_double_clicked)
        layout.addWidget(self.tree, 1)

        # Bottom quick bar for active board operations
        bottom = QHBoxLayout()
        bottom.setSpacing(6)

        btn_new_board = QPushButton(tr("btn_new_board"))
        btn_new_board.setObjectName("SubtleBtn")
        btn_new_board.setToolTip(tr("tip_new_board_btn"))
        btn_new_board.clicked.connect(self._create_layer)
        bottom.addWidget(btn_new_board, 1)

        btn_up = QToolButton()
        btn_up.setText("↑")
        btn_up.setToolTip(tr("tip_board_up"))
        btn_up.clicked.connect(lambda: self.scene.move_layer_order(self.scene.active_layer_id, -1))
        bottom.addWidget(btn_up)

        btn_down = QToolButton()
        btn_down.setText("↓")
        btn_down.setToolTip(tr("tip_board_down"))
        btn_down.clicked.connect(lambda: self.scene.move_layer_order(self.scene.active_layer_id, +1))
        bottom.addWidget(btn_down)

        btn_del = QToolButton()
        btn_del.setIcon(icons.icon_trash())
        btn_del.setToolTip(tr("tip_board_del"))
        btn_del.clicked.connect(self._delete_active_layer)
        bottom.addWidget(btn_del)

        layout.addLayout(bottom)

        self.scene.structureChanged.connect(self.rebuild)
        self.scene.selectionChanged.connect(self._sync_selection_highlight)
        self.rebuild()

    def _create_layer(self):
        name, ok = QInputDialog.getText(
            self,
            tr("dlg_create_board_title"),
            tr("dlg_create_board_label"),
            text=tr("default_board_numbered", n=len(self.scene.layers) + 1),
        )
        if ok and name.strip():
            self.scene.create_layer(name.strip())
            self.scene.toastRequested.emit(tr("toast_board_created", name=name.strip()), "success")

    def _create_or_wrap_frame(self):
        if self.scene.selected_board_items():
            self.scene.wrap_selection_in_frame(
                title=tr("default_frame_numbered", n=sum(1 for i in self.scene.items_by_id.values() if isinstance(i, FrameItem)) + 1)
            )
        else:
            self.view.set_tool(ToolMode.FRAME)
            self.scene.toastRequested.emit(tr("toast_drag_frame"), "info")

    def _move_selected_to_active_layer(self):
        sel = self.scene.selected_board_items()
        if not sel:
            self.scene.toastRequested.emit(tr("toast_select_first"), "info")
            return
        lyr = self.scene.active_layer()
        self.scene.move_items_to_layer(sel, lyr.layer_id)
        self.scene.toastRequested.emit(tr("toast_moved_to_board", name=lyr.name), "success")

    def _confirm_and_delete_board(self, layer_id: str):
        lyr = self.scene.get_layer(layer_id)
        if not lyr or lyr.is_main:
            self.scene.toastRequested.emit(tr("toast_main_board_undeletable"), "info")
            return
        items_count = sum(1 for it in self.scene.items_by_id.values() if it.layer_id == layer_id)
        box = QMessageBox(self)
        box.setWindowTitle(tr("dlg_del_board_title"))
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText(tr("dlg_del_board_msg", name=lyr.name))
        if items_count > 0:
            box.setInformativeText(tr("dlg_del_board_info", count=items_count))
        btn_del = box.addButton(tr("btn_delete"), QMessageBox.ButtonRole.DestructiveRole)
        btn_cancel = box.addButton(tr("btn_cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(btn_cancel)
        box.exec()
        if box.clickedButton() is btn_del:
            name = lyr.name
            self.scene.delete_layer(layer_id, move_items_to_main=False)
            self.scene.toastRequested.emit(tr("toast_board_deleted", name=name), "info")

    def _delete_active_layer(self):
        self._confirm_and_delete_board(self.scene.active_layer_id)

    def rebuild(self):
        self._rebuilding = True
        try:
            self.tree.clear()
            # Display boards in natural order (Доска first, then user-created boards)
            for lyr in self.scene.layers:
                is_active = (lyr.layer_id == self.scene.active_layer_id)
                lock_tag = "  🔒" if lyr.locked else ""
                layer_items = [it for it in self.scene.items_by_id.values() if it.layer_id == lyr.layer_id]
                count_tag = f" ({len(layer_items)})" if layer_items else tr("tree_empty")
                active_tag = tr("tree_active") if is_active else ""

                l_node = QTreeWidgetItem(self.tree)
                l_node.setText(0, f"{lyr.name}{count_tag}{active_tag}{lock_tag}")
                l_node.setIcon(0, _board_status_icon(lyr.color, active=is_active))
                l_node.setData(0, Qt.ItemDataRole.UserRole, ("layer", lyr.layer_id))
                l_node.setData(0, ACTIVE_BOARD_ROLE, is_active)
                l_node.setExpanded(is_active)
                if is_active:
                    font = l_node.font(0)
                    font.setBold(True)
                    l_node.setFont(0, font)
                    l_node.setForeground(0, QBrush(QColor(Palette.TEXT_PRIMARY)))
                else:
                    l_node.setForeground(0, QBrush(QColor(Palette.TEXT_MUTED)))

                frames = [it for it in layer_items if isinstance(it, FrameItem)]
                non_frames = [it for it in layer_items if not isinstance(it, FrameItem)]

                # Add Frames and their children
                for fr in frames:
                    f_node = QTreeWidgetItem(l_node)
                    f_node.setText(0, f"⊞ {fr.title}")
                    f_node.setIcon(0, _color_dot_icon(fr.accent_color))
                    f_node.setData(0, Qt.ItemDataRole.UserRole, ("item", fr.item_id))
                    f_node.setExpanded(True)
                    children = [it for it in non_frames if it.parent_frame_id == fr.item_id]
                    self._populate_items_with_groups(f_node, children)

                # Add Loose items directly on the layer
                loose = [it for it in non_frames if not it.parent_frame_id or it.parent_frame_id not in {f.item_id for f in frames}]
                self._populate_items_with_groups(l_node, loose)
        finally:
            self._rebuilding = False
        self._sync_selection_highlight()

    def _populate_items_with_groups(self, parent_node: QTreeWidgetItem, items: List[BaseBoardItem]):
        grouped: dict[str, List[BaseBoardItem]] = {}
        ungrouped: List[BaseBoardItem] = []
        for it in sorted(items, key=lambda x: x.local_z, reverse=True):
            if it.group_id and it.group_id in self.scene.groups:
                grouped.setdefault(it.group_id, []).append(it)
            else:
                ungrouped.append(it)

        for gid, members in grouped.items():
            grp = self.scene.groups[gid]
            g_node = QTreeWidgetItem(parent_node)
            g_node.setText(0, f"◫ {grp.name} ({len(members)})")
            g_node.setData(0, Qt.ItemDataRole.UserRole, ("group", gid))
            g_node.setExpanded(True)
            for m in members:
                self._add_leaf_node(g_node, m)

        for it in ungrouped:
            self._add_leaf_node(parent_node, it)

    def _add_leaf_node(self, parent_node: QTreeWidgetItem, item: BaseBoardItem):
        tag_map = {"image": "🖼", "text": "T", "palette": "🎨", "frame": "⊞"}
        tag = tag_map.get(item.item_type, "•")
        node = QTreeWidgetItem(parent_node)
        node.setText(0, f"{tag}  {item.display_name}")
        node.setData(0, Qt.ItemDataRole.UserRole, ("item", item.item_id))

    def _sync_selection_highlight(self):
        if self._rebuilding:
            return
        selected_ids = {it.item_id for it in self.scene.selected_board_items()}
        self._rebuilding = True
        try:
            self.tree.clearSelection()
            it_iter = self.tree.invisibleRootItem()
            self._select_recursive(it_iter, selected_ids)
        finally:
            self._rebuilding = False

    def _select_recursive(self, node: QTreeWidgetItem, selected_ids: set):
        for i in range(node.childCount()):
            ch = node.child(i)
            data = ch.data(0, Qt.ItemDataRole.UserRole)
            if data and data[0] == "item" and data[1] in selected_ids:
                ch.setSelected(True)
            self._select_recursive(ch, selected_ids)

    def _on_tree_clicked(self, node: QTreeWidgetItem, _col: int):
        if self._rebuilding:
            return
        data = node.data(0, Qt.ItemDataRole.UserRole)
        if not data:
            return
        kind, obj_id = data
        if kind == "layer":
            self.scene.set_active_layer(obj_id)
        elif kind == "item":
            item = self.scene.items_by_id.get(obj_id)
            if item:
                if item.layer_id != self.scene.active_layer_id:
                    self.scene.set_active_layer(item.layer_id)
                if item.isVisible():
                    self.scene.clearSelection()
                    item.setSelected(True)
        elif kind == "group":
            members = self.scene.group_members(obj_id)
            if members and members[0].layer_id != self.scene.active_layer_id:
                self.scene.set_active_layer(members[0].layer_id)
            self.scene.clearSelection()
            for m in members:
                if m.isVisible():
                    m.setSelected(True)

    def _on_tree_double_clicked(self, node: QTreeWidgetItem, _col: int):
        data = node.data(0, Qt.ItemDataRole.UserRole)
        if not data:
            return
        kind, obj_id = data
        if kind == "layer":
            lyr = self.scene.get_layer(obj_id)
            if lyr:
                name, ok = QInputDialog.getText(self, tr("dlg_rename_board_title"), tr("dlg_name_label"), text=lyr.name)
                if ok and name.strip():
                    self.scene.rename_layer(obj_id, name.strip())
        elif kind == "item":
            item = self.scene.items_by_id.get(obj_id)
            if item:
                self.view.centerOn(item.sceneBoundingRect().center())
        elif kind == "group":
            grp = self.scene.groups.get(obj_id)
            if grp:
                name, ok = QInputDialog.getText(self, tr("dlg_rename_group_title"), tr("dlg_name_label"), text=grp.name)
                if ok and name.strip():
                    grp.name = name.strip()
                    self.scene.structureChanged.emit()

    def _show_tree_menu(self, pos):
        node = self.tree.itemAt(pos)
        if not node:
            return
        data = node.data(0, Qt.ItemDataRole.UserRole)
        if not data:
            return
        kind, obj_id = data
        menu = QMenu(self)

        if kind == "layer":
            lyr = self.scene.get_layer(obj_id)
            if not lyr:
                return
            menu.addAction(tr("ctx_open_board")).triggered.connect(lambda: self.scene.set_active_layer(obj_id))
            menu.addAction(tr("ctx_unlock") if lyr.locked else tr("ctx_lock")).triggered.connect(
                lambda: self.scene.set_layer_locked(obj_id, not lyr.locked)
            )
            menu.addAction(tr("ctx_rename_board")).triggered.connect(lambda: self._on_tree_double_clicked(node, 0))
            if not lyr.is_main:
                menu.addSeparator()
                menu.addAction(tr("ctx_delete_board")).triggered.connect(
                    lambda: self._confirm_and_delete_board(obj_id)
                )
        elif kind == "item":
            item = self.scene.items_by_id.get(obj_id)
            if not item:
                return
            menu.addAction(tr("ctx_goto_item")).triggered.connect(
                lambda: self.view.centerOn(item.sceneBoundingRect().center())
            )
            menu.addAction(tr("ctx_unlock") if item.locked else tr("ctx_lock")).triggered.connect(
                lambda: (item.set_locked(not item.locked), self.scene.structureChanged.emit())
            )
            if isinstance(item, FrameItem):
                menu.addAction(tr("ctx_rename_frame")).triggered.connect(
                    lambda: self.scene.request_rename_frame(item)
                )
            menu.addSeparator()
            menu.addAction(tr("ctx_delete")).triggered.connect(
                lambda: (self.scene.clearSelection(), item.setSelected(True), self.scene.delete_selected())
            )
        elif kind == "group":
            menu.addAction(tr("ctx_rename_group")).triggered.connect(lambda: self._on_tree_double_clicked(node, 0))
            menu.addAction(tr("ctx_ungroup")).triggered.connect(
                lambda: (
                    self.scene.clearSelection(),
                    [m.setSelected(True) for m in self.scene.group_members(obj_id)],
                    self.scene.ungroup_selected(),
                )
            )

        menu.exec(self.tree.viewport().mapToGlobal(pos))


# ---------------------------------------------------------------------------
# 2. Color Picker & Mini-Palette Panel
# ---------------------------------------------------------------------------
class PaletteDockPanel(QWidget):
    def __init__(self, scene: RefScene, view: RefView, parent=None):
        super().__init__(parent)
        self.scene = scene
        self.view = view
        self.collected_swatches: List[ColorSwatch] = []
        self.current_swatch: ColorSwatch = ColorSwatch("#7C9CFF")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # Eyedropper Activation + Format Toggle
        head = QHBoxLayout()
        lbl = QLabel(tr("sec_eyedropper_palette"))
        lbl.setObjectName("SectionTitle")
        head.addWidget(lbl)
        head.addStretch()

        self.btn_pick = QPushButton(tr("btn_eyedropper"))
        self.btn_pick.setObjectName("PrimaryBtn")
        self.btn_pick.setIcon(icons.icon_eyedropper("#0E1015"))
        self.btn_pick.clicked.connect(
            lambda: self.view.set_tool(
                ToolMode.SELECT if self.view.tool_mode == ToolMode.EYEDROPPER else ToolMode.EYEDROPPER
            )
        )
        head.addWidget(self.btn_pick)
        layout.addLayout(head)

        # Active sampled color card
        preview_card = QFrame()
        preview_card.setStyleSheet(
            f"background-color: {Palette.SURFACE_0}; border: 1px solid {Palette.BORDER_SUBTLE}; border-radius: 10px;"
        )
        pc_lay = QHBoxLayout(preview_card)
        pc_lay.setContentsMargins(10, 10, 10, 10)
        pc_lay.setSpacing(10)

        self.swatch_box = QFrame()
        self.swatch_box.setFixedSize(48, 48)
        self.swatch_box.setStyleSheet("background-color: #7C9CFF; border-radius: 9px; border: 1px solid rgba(255,255,255,0.16);")
        pc_lay.addWidget(self.swatch_box)

        codes_col = QVBoxLayout()
        codes_col.setSpacing(4)
        self.btn_copy_hex = QPushButton("#7C9CFF")
        self.btn_copy_hex.setObjectName("SubtleBtn")
        self.btn_copy_hex.setToolTip(tr("tip_copy_hex"))
        self.btn_copy_hex.clicked.connect(lambda: self.scene.copy_swatch_to_clipboard(self.current_swatch, False))
        codes_col.addWidget(self.btn_copy_hex)

        self.btn_copy_rgb = QPushButton("rgb(124, 156, 255)")
        self.btn_copy_rgb.setObjectName("SubtleBtn")
        self.btn_copy_rgb.setToolTip(tr("tip_copy_rgb"))
        self.btn_copy_rgb.clicked.connect(lambda: self.scene.copy_swatch_to_clipboard(self.current_swatch, True))
        codes_col.addWidget(self.btn_copy_rgb)
        pc_lay.addLayout(codes_col, 1)

        layout.addWidget(preview_card)

        self.chk_rgb_default = QCheckBox(tr("chk_copy_rgb"))
        self.chk_rgb_default.toggled.connect(lambda v: setattr(self.view, "eyedropper_rgb_mode", v))
        layout.addWidget(self.chk_rgb_default)

        # Mini-Palette Builder List
        sec2 = QHBoxLayout()
        sec2_lbl = QLabel(tr("sec_collected_palette"))
        sec2_lbl.setObjectName("SectionTitle")
        sec2.addWidget(sec2_lbl)
        sec2.addStretch()

        btn_clear = QToolButton()
        btn_clear.setIcon(icons.icon_trash())
        btn_clear.setToolTip(tr("tip_clear_palette"))
        btn_clear.clicked.connect(self.clear_palette)
        sec2.addWidget(btn_clear)
        layout.addLayout(sec2)

        self.swatch_list = QListWidget()
        self.swatch_list.setIconSize(QSize(22, 22))
        self.swatch_list.setToolTip(tr("tip_swatch_list"))
        self.swatch_list.itemClicked.connect(self._on_swatch_clicked)
        self.swatch_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.swatch_list.customContextMenuRequested.connect(self._on_swatch_menu)
        layout.addWidget(self.swatch_list, 1)

        # Place on Canvas & Auto-Extract Buttons
        btn_place = QPushButton(tr("btn_place_palette"))
        btn_place.setObjectName("PrimaryBtn")
        btn_place.setIcon(icons.icon_palette("#0E1015"))
        btn_place.clicked.connect(self.place_on_canvas)
        layout.addWidget(btn_place)

        btn_auto = QPushButton(tr("btn_auto_palette"))
        btn_auto.setObjectName("SubtleBtn")
        btn_auto.setToolTip(tr("tip_auto_palette"))
        btn_auto.clicked.connect(self.view.extract_palette_from_selected)
        layout.addWidget(btn_auto)

    def on_color_picked(self, swatch: ColorSwatch, as_rgb: bool):
        self.current_swatch = swatch
        self.swatch_box.setStyleSheet(
            f"background-color: {swatch.hex_color}; border-radius: 9px; border: 1px solid rgba(255,255,255,0.22);"
        )
        self.btn_copy_hex.setText(swatch.hex_color.upper())
        self.btn_copy_rgb.setText(swatch.rgb_str)

        # Copy immediately to clipboard
        self.scene.copy_swatch_to_clipboard(swatch, as_rgb=as_rgb)

        # Add to mini-palette buffer if not duplicate of last
        if not any(s.hex_color.upper() == swatch.hex_color.upper() for s in self.collected_swatches):
            self.collected_swatches.append(swatch)
            self._refresh_list()

    def _refresh_list(self):
        self.swatch_list.clear()
        for sw in self.collected_swatches:
            pm = QPixmap(22, 22)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.setBrush(QColor(sw.hex_color))
            p.setPen(QColor(255, 255, 255, 45))
            p.drawRoundedRect(1, 1, 20, 20, 5, 5)
            p.end()

            it = QListWidgetItem(QIcon(pm), f"{sw.hex_color.upper()}   ·   {sw.rgb_str}")
            it.setData(Qt.ItemDataRole.UserRole, sw)
            self.swatch_list.addItem(it)

    def _on_swatch_clicked(self, item: QListWidgetItem):
        sw: ColorSwatch = item.data(Qt.ItemDataRole.UserRole)
        if sw:
            self.current_swatch = sw
            self.swatch_box.setStyleSheet(
                f"background-color: {sw.hex_color}; border-radius: 9px; border: 1px solid rgba(255,255,255,0.22);"
            )
            self.btn_copy_hex.setText(sw.hex_color.upper())
            self.btn_copy_rgb.setText(sw.rgb_str)
            self.scene.copy_swatch_to_clipboard(sw, as_rgb=self.view.eyedropper_rgb_mode)

    def _on_swatch_menu(self, pos):
        item = self.swatch_list.itemAt(pos)
        if not item:
            return
        row = self.swatch_list.row(item)
        sw: ColorSwatch = item.data(Qt.ItemDataRole.UserRole)
        menu = QMenu(self)
        menu.addAction(tr("ctx_copy_hex")).triggered.connect(lambda: self.scene.copy_swatch_to_clipboard(sw, False))
        menu.addAction(tr("ctx_copy_rgb")).triggered.connect(lambda: self.scene.copy_swatch_to_clipboard(sw, True))
        menu.addSeparator()
        menu.addAction(tr("ctx_remove_swatch")).triggered.connect(lambda: self._remove_at(row))
        menu.exec(self.swatch_list.viewport().mapToGlobal(pos))

    def _remove_at(self, row: int):
        if 0 <= row < len(self.collected_swatches):
            self.collected_swatches.pop(row)
            self._refresh_list()

    def clear_palette(self):
        self.collected_swatches.clear()
        self._refresh_list()

    def place_on_canvas(self):
        swatches = list(self.collected_swatches) if self.collected_swatches else [self.current_swatch]
        sel = self.scene.selected_board_items()
        near = sel[0] if sel else None
        self.view.place_palette_card(swatches, title=tr("default_palette_title"), near_item=near)


# ---------------------------------------------------------------------------
# 3. Properties & Mass Arrange Inspector
# ---------------------------------------------------------------------------
class InspectorPanel(QWidget):
    def __init__(self, scene: RefScene, view: RefView, parent=None):
        super().__init__(parent)
        self.scene = scene
        self.view = view
        self._updating = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent;")
        outer.addWidget(scroll)

        body = QWidget()
        body.setStyleSheet("background: transparent;")
        self.lay = QVBoxLayout(body)
        self.lay.setContentsMargins(10, 10, 10, 12)
        self.lay.setSpacing(10)
        scroll.setWidget(body)

        self.lbl_sel = QLabel(tr("lbl_nothing_selected"))
        self.lbl_sel.setObjectName("MutedLabel")
        self.lay.addWidget(self.lbl_sel)

        # Opacity control (applies to any selected item)
        self.opacity_box = QWidget()
        op_lay = QVBoxLayout(self.opacity_box)
        op_lay.setContentsMargins(0, 0, 0, 0)
        op_lay.setSpacing(4)
        op_head = QHBoxLayout()
        op_lbl = QLabel(tr("sec_opacity"))
        op_lbl.setObjectName("SectionTitle")
        self.lbl_opacity_val = QLabel("100%")
        self.lbl_opacity_val.setObjectName("MutedLabel")
        op_head.addWidget(op_lbl)
        op_head.addStretch()
        op_head.addWidget(self.lbl_opacity_val)
        op_lay.addLayout(op_head)

        self.slider_opacity = QSlider(Qt.Orientation.Horizontal)
        self.slider_opacity.setRange(10, 100)
        self.slider_opacity.setValue(100)
        self.slider_opacity.valueChanged.connect(self._on_opacity_changed)
        op_lay.addWidget(self.slider_opacity)
        self.lay.addWidget(self.opacity_box)

        # Image-specific controls
        self.img_box = QWidget()
        im_lay = QVBoxLayout(self.img_box)
        im_lay.setContentsMargins(0, 0, 0, 0)
        im_lay.setSpacing(6)
        im_t = QLabel(tr("sec_image"))
        im_t.setObjectName("SectionTitle")
        im_lay.addWidget(im_t)

        grid = QGridLayout()
        grid.setSpacing(6)
        self.btn_gray = QPushButton(tr("btn_grayscale"))
        self.btn_gray.setObjectName("SubtleBtn")
        self.btn_gray.setCheckable(True)
        self.btn_gray.clicked.connect(self.view.toggle_grayscale_selected)
        grid.addWidget(self.btn_gray, 0, 0)

        self.btn_crop = QPushButton(tr("btn_crop"))
        self.btn_crop.setObjectName("SubtleBtn")
        self.btn_crop.clicked.connect(self.view.toggle_crop_selected)
        grid.addWidget(self.btn_crop, 0, 1)

        btn_fh = QPushButton(tr("btn_flip_h"))
        btn_fh.setObjectName("SubtleBtn")
        btn_fh.clicked.connect(lambda: self.view.flip_selected(True))
        grid.addWidget(btn_fh, 1, 0)

        btn_fv = QPushButton(tr("btn_flip_v"))
        btn_fv.setObjectName("SubtleBtn")
        btn_fv.clicked.connect(lambda: self.view.flip_selected(False))
        grid.addWidget(btn_fv, 1, 1)
        im_lay.addLayout(grid)

        self.chk_smooth = QCheckBox(tr("chk_smooth"))
        self.chk_smooth.setChecked(True)
        self.chk_smooth.toggled.connect(self._on_smooth_toggled)
        im_lay.addWidget(self.chk_smooth)

        btn_reset = QPushButton(tr("btn_reset_transform"))
        btn_reset.setObjectName("SubtleBtn")
        btn_reset.clicked.connect(self.view.reset_transform_selected)
        im_lay.addWidget(btn_reset)
        self.lay.addWidget(self.img_box)

        # Text-specific controls
        self.text_box = QWidget()
        tx_lay = QVBoxLayout(self.text_box)
        tx_lay.setContentsMargins(0, 0, 0, 0)
        tx_lay.setSpacing(6)
        tx_t = QLabel(tr("sec_text_note"))
        tx_t.setObjectName("SectionTitle")
        tx_lay.addWidget(tx_t)

        fs_row = QHBoxLayout()
        fs_row.addWidget(QLabel(tr("lbl_font_size")))
        self.spin_font = QSpinBox()
        self.spin_font.setRange(8, 72)
        self.spin_font.setValue(13)
        self.spin_font.valueChanged.connect(self._on_font_changed)
        fs_row.addWidget(self.spin_font)
        tx_lay.addLayout(fs_row)

        self.chk_note_bg = QCheckBox(tr("chk_note_bg"))
        self.chk_note_bg.setChecked(True)
        self.chk_note_bg.toggled.connect(self._on_note_bg_toggled)
        tx_lay.addWidget(self.chk_note_bg)
        self.lay.addWidget(self.text_box)

        # Frame-specific controls
        self.frame_box = QWidget()
        fr_lay = QVBoxLayout(self.frame_box)
        fr_lay.setContentsMargins(0, 0, 0, 0)
        fr_lay.setSpacing(6)
        fr_t = QLabel(tr("sec_frame"))
        fr_t.setObjectName("SectionTitle")
        fr_lay.addWidget(fr_t)

        self.edit_frame_title = QLineEdit()
        self.edit_frame_title.setPlaceholderText(tr("ph_frame_title"))
        self.edit_frame_title.editingFinished.connect(self._on_frame_title_edited)
        fr_lay.addWidget(self.edit_frame_title)

        color_row = QHBoxLayout()
        color_row.setSpacing(6)
        for cname, chex in Palette.FRAME_COLORS:
            b = QPushButton()
            b.setFixedSize(22, 22)
            b.setToolTip(cname)
            b.setStyleSheet(f"background-color: {chex}; border-radius: 11px; border: 1px solid rgba(255,255,255,0.22);")
            b.clicked.connect(lambda _=False, c=chex: self._set_frame_color(c))
            color_row.addWidget(b)
        color_row.addStretch()
        fr_lay.addLayout(color_row)
        self.lay.addWidget(self.frame_box)

        # Divider + Always-available Mass Arrange / Normalize Tools
        div = QFrame()
        div.setObjectName("Divider")
        self.lay.addWidget(div)

        arr_t = QLabel(tr("sec_arrange_normalize"))
        arr_t.setObjectName("SectionTitle")
        self.lay.addWidget(arr_t)

        ag = QGridLayout()
        ag.setSpacing(6)
        for idx, (label, mode) in enumerate(
            [
                (tr("btn_arr_optimal"), "optimal"),
                (tr("btn_arr_grid"), "grid"),
                (tr("btn_arr_row"), "horizontal"),
                (tr("btn_arr_col"), "vertical"),
            ]
        ):
            b = QPushButton(label)
            b.setObjectName("SubtleBtn")
            b.clicked.connect(lambda _=False, m=mode: self.scene.arrange_selected(m))
            ag.addWidget(b, idx // 2, idx % 2)
        self.lay.addLayout(ag)

        ng = QHBoxLayout()
        ng.setSpacing(6)
        for label, mode in [(tr("btn_norm_h"), "height"), (tr("btn_norm_w"), "width"), (tr("btn_norm_s"), "size")]:
            b = QPushButton(label)
            b.setObjectName("SubtleBtn")
            b.clicked.connect(lambda _=False, m=mode: self.scene.normalize_selected(m))
            ng.addWidget(b)
        self.lay.addLayout(ng)

        self.lay.addStretch()

        self.scene.selectionChanged.connect(self.refresh)
        self.scene.structureChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self._updating = True
        try:
            sel = self.scene.selected_board_items()
            if not sel:
                self.lbl_sel.setText(tr("lbl_nothing_selected"))
                self.opacity_box.setVisible(False)
                self.img_box.setVisible(False)
                self.text_box.setVisible(False)
                self.frame_box.setVisible(False)
                return

            if len(sel) == 1:
                self.lbl_sel.setText(tr("lbl_selected_one", name=sel[0].display_name))
            else:
                self.lbl_sel.setText(tr("lbl_selected_many", count=len(sel)))

            self.opacity_box.setVisible(True)
            op_pct = int(round(sel[0].opacity() * 100))
            self.slider_opacity.setValue(op_pct)
            self.lbl_opacity_val.setText(f"{op_pct}%")

            imgs = [i for i in sel if isinstance(i, ReferenceImageItem)]
            self.img_box.setVisible(bool(imgs))
            if imgs:
                self.btn_gray.setChecked(imgs[0].grayscale)
                self.chk_smooth.setChecked(imgs[0].smooth_transform)

            txts = [i for i in sel if isinstance(i, TextNoteItem)]
            self.text_box.setVisible(bool(txts))
            if txts:
                self.spin_font.setValue(txts[0].font_size)
                self.chk_note_bg.setChecked(txts[0].bg_visible)

            frs = [i for i in sel if isinstance(i, FrameItem)]
            self.frame_box.setVisible(len(frs) == 1)
            if len(frs) == 1:
                self.edit_frame_title.setText(frs[0].title)
        finally:
            self._updating = False

    def _on_opacity_changed(self, val: int):
        if self._updating:
            return
        self.lbl_opacity_val.setText(f"{val}%")
        for it in self.scene.selected_board_items():
            it.setOpacity(val / 100.0)

    def _on_smooth_toggled(self, checked: bool):
        if self._updating:
            return
        for it in self.scene.selected_board_items():
            if isinstance(it, ReferenceImageItem):
                it.set_smooth(checked)

    def _on_font_changed(self, size: int):
        if self._updating:
            return
        for it in self.scene.selected_board_items():
            if isinstance(it, TextNoteItem):
                it.set_font_size(size)

    def _on_note_bg_toggled(self, visible: bool):
        if self._updating:
            return
        for it in self.scene.selected_board_items():
            if isinstance(it, TextNoteItem):
                it.set_bg_visible(visible)

    def _on_frame_title_edited(self):
        if self._updating:
            return
        frs = [i for i in self.scene.selected_board_items() if isinstance(i, FrameItem)]
        if len(frs) == 1:
            frs[0].set_title(self.edit_frame_title.text())
            self.scene.structureChanged.emit()

    def _set_frame_color(self, hex_color: str):
        for it in self.scene.selected_board_items():
            if isinstance(it, FrameItem):
                it.accent_color = hex_color
                it.update()
        self.scene.structureChanged.emit()


# ---------------------------------------------------------------------------
# Combined Collapsible Studio Drawer
# ---------------------------------------------------------------------------
class StudioDrawer(QFrame):
    def __init__(self, scene: RefScene, view: RefView, parent=None):
        super().__init__(parent)
        self.setObjectName("StudioDrawer")
        self.setFixedWidth(286)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(0)

        self.tabs = QTabWidget()
        self.layers_panel = LayersPanel(scene, view)
        self.palette_panel = PaletteDockPanel(scene, view)
        self.inspector_panel = InspectorPanel(scene, view)

        self.tabs.addTab(self.layers_panel, tr("tab_boards"))
        self.tabs.addTab(self.palette_panel, tr("tab_palette"))
        self.tabs.addTab(self.inspector_panel, tr("tab_properties"))

        lay.addWidget(self.tabs)
