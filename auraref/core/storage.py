"""SQLite (.aref) single-file project persistence (BeeRef-inspired) and scene export."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from typing import Optional

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter

from auraref.canvas.items import (
    FrameItem,
    PaletteCardItem,
    ReferenceImageItem,
    TextNoteItem,
)
from auraref.canvas.scene import GroupData, RefScene
from auraref.core.models import ColorSwatch, LayerData, MAIN_LAYER_ID
from auraref.i18n import tr
from auraref.theme import Palette

SCHEMA_VERSION = 1


def save_project(scene: RefScene, filepath: str, view_state: Optional[dict] = None) -> None:
    """Save the entire board (layers, groups, frames, images, notes, palettes) into one SQLite file."""
    tmp_path = filepath + ".tmp"
    if os.path.exists(tmp_path):
        os.remove(tmp_path)

    conn = sqlite3.connect(tmp_path)
    try:
        cur = conn.cursor()
        cur.executescript(
            """
            CREATE TABLE meta (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            CREATE TABLE assets (
                sha256 TEXT PRIMARY KEY,
                mime TEXT,
                data BLOB
            );
            CREATE TABLE layers (
                layer_id TEXT PRIMARY KEY,
                order_idx INTEGER,
                data_json TEXT
            );
            CREATE TABLE groups (
                group_id TEXT PRIMARY KEY,
                data_json TEXT
            );
            CREATE TABLE items (
                item_id TEXT PRIMARY KEY,
                item_type TEXT,
                asset_sha256 TEXT,
                data_json TEXT
            );
            """
        )

        cur.execute("INSERT INTO meta VALUES (?, ?)", ("schema_version", str(SCHEMA_VERSION)))
        cur.execute("INSERT INTO meta VALUES (?, ?)", ("active_layer_id", scene.active_layer_id))
        if view_state:
            cur.execute("INSERT INTO meta VALUES (?, ?)", ("view_state", json.dumps(view_state)))

        for idx, lyr in enumerate(scene.layers):
            lyr.order = idx
            cur.execute(
                "INSERT INTO layers VALUES (?, ?, ?)",
                (lyr.layer_id, idx, json.dumps(lyr.to_dict(), ensure_ascii=False)),
            )

        for gid, grp in scene.groups.items():
            cur.execute(
                "INSERT INTO groups VALUES (?, ?)",
                (gid, json.dumps(grp.to_dict(), ensure_ascii=False)),
            )

        stored_assets = set()
        for item_id, item in scene.items_by_id.items():
            asset_hash = None
            if isinstance(item, ReferenceImageItem):
                asset_hash = hashlib.sha256(item.png_bytes).hexdigest()
                if asset_hash not in stored_assets:
                    cur.execute(
                        "INSERT OR IGNORE INTO assets VALUES (?, ?, ?)",
                        (asset_hash, "image/png", sqlite3.Binary(item.png_bytes)),
                    )
                    stored_assets.add(asset_hash)

            cur.execute(
                "INSERT INTO items VALUES (?, ?, ?, ?)",
                (
                    item_id,
                    item.item_type,
                    asset_hash,
                    json.dumps(item.to_record(), ensure_ascii=False),
                ),
            )

        conn.commit()
    finally:
        conn.close()

    os.replace(tmp_path, filepath)


def load_project(scene: RefScene, filepath: str) -> dict:
    """Load a saved SQLite (.aref) board into `scene`. Returns saved view_state dict."""
    conn = sqlite3.connect(filepath)
    view_state: dict = {}
    try:
        cur = conn.cursor()
        meta = dict(cur.execute("SELECT key, value FROM meta").fetchall())
        if "view_state" in meta:
            try:
                view_state = json.loads(meta["view_state"])
            except Exception:
                view_state = {}

        scene.reset_board()

        # Load layers
        rows = cur.execute("SELECT data_json FROM layers ORDER BY order_idx ASC").fetchall()
        if rows:
            loaded_layers = [LayerData.from_dict(json.loads(r[0])) for r in rows]
            if not any(l.is_main for l in loaded_layers):
                loaded_layers.insert(
                    0, LayerData(layer_id=MAIN_LAYER_ID, name=tr("default_board_name"), is_main=True, order=0)
                )
            scene.layers = loaded_layers

        scene.active_layer_id = meta.get("active_layer_id", MAIN_LAYER_ID)
        if not scene.get_layer(scene.active_layer_id):
            scene.active_layer_id = scene.layers[0].layer_id

        # Load groups
        for (gjson,) in cur.execute("SELECT data_json FROM groups").fetchall():
            grp = GroupData.from_dict(json.loads(gjson))
            scene.groups[grp.group_id] = grp

        # Load assets cache
        assets = {
            sha: bytes(blob)
            for sha, blob in cur.execute("SELECT sha256, data FROM assets").fetchall()
        }

        # Load items (frames first so parenting is valid immediately)
        item_rows = cur.execute("SELECT item_id, item_type, asset_sha256, data_json FROM items").fetchall()
        item_rows.sort(key=lambda r: 0 if r[1] == "frame" else 1)

        for item_id, item_type, asset_sha, djson in item_rows:
            rec = json.loads(djson)
            layer_id = rec.get("layer_id", MAIN_LAYER_ID)
            item = None

            if item_type == "image" and asset_sha in assets:
                item = ReferenceImageItem(
                    png_bytes=assets[asset_sha],
                    filename=rec.get("filename", "Reference"),
                    source_url=rec.get("source_url", ""),
                    item_id=item_id,
                    layer_id=layer_id,
                )
                crop = rec.get("crop")
                if crop and len(crop) == 4:
                    item.set_crop_rect(QRectF(*crop))
                item.set_grayscale(bool(rec.get("grayscale", False)))
                item.set_flip(bool(rec.get("flip_h", False)), bool(rec.get("flip_v", False)))
                item.set_smooth(bool(rec.get("smooth_transform", True)))

            elif item_type == "frame":
                item = FrameItem(
                    title=rec.get("title", "Frame"),
                    width=float(rec.get("width", 480)),
                    height=float(rec.get("height", 340)),
                    accent_color=rec.get("accent_color", "#5C82E6"),
                    item_id=item_id,
                    layer_id=layer_id,
                )

            elif item_type == "text":
                item = TextNoteItem(
                    text=rec.get("text", ""),
                    font_size=int(rec.get("font_size", 13)),
                    text_color=rec.get("text_color", "#F1F3F7"),
                    bg_visible=bool(rec.get("bg_visible", True)),
                    item_id=item_id,
                    layer_id=layer_id,
                )

            elif item_type == "palette":
                swatches = [ColorSwatch.from_dict(s) for s in rec.get("swatches", [])]
                item = PaletteCardItem(
                    swatches=swatches,
                    title=rec.get("title", "Palette"),
                    vertical=bool(rec.get("vertical", False)),
                    item_id=item_id,
                    layer_id=layer_id,
                )

            if item is not None:
                item.parent_frame_id = rec.get("parent_frame_id")
                item.group_id = rec.get("group_id")
                item.display_name = rec.get("display_name", item.display_name)
                item.local_z = float(rec.get("local_z", 1.0))
                item.setPos(float(rec.get("x", 0.0)), float(rec.get("y", 0.0)))
                item.setScale(float(rec.get("scale", 1.0)))
                item.setRotation(float(rec.get("rotation", 0.0)))
                item.setOpacity(float(rec.get("opacity", 1.0)))
                item.set_locked(bool(rec.get("locked", False)))
                scene.register_item(item, assign_z=False)

        scene.recompute_all_z_values()
        scene.apply_board_visibility()
        scene.structureChanged.emit()
    finally:
        conn.close()

    return view_state


def export_scene_to_image(
    scene: RefScene,
    filepath: str,
    selection_only: bool = False,
    scale_factor: float = 2.0,
    transparent_bg: bool = False,
    padding: float = 36.0,
) -> bool:
    """Render the board or current selection into a crisp high-res PNG/JPEG file."""
    if selection_only and scene.selected_board_items():
        rect = QRectF()
        for it in scene.selected_board_items():
            rect = rect.united(it.sceneBoundingRect())
    else:
        rect = scene.content_bounding_rect()

    if rect.isNull() or rect.isEmpty():
        return False

    source_rect = rect.adjusted(-padding, -padding, padding, padding)
    img_w = max(1, min(12000, int(source_rect.width() * scale_factor)))
    img_h = max(1, min(12000, int(source_rect.height() * scale_factor)))

    # Clear selection outlines temporarily during render
    prev_selected = list(scene.selectedItems())
    for it in prev_selected:
        it.setSelected(False)

    try:
        image = QImage(img_w, img_h, QImage.Format.Format_ARGB32_Premultiplied)
        if transparent_bg and filepath.lower().endswith(".png"):
            image.fill(Qt.GlobalColor.transparent)
        else:
            image.fill(QColor(Palette.CANVAS_BG))

        painter = QPainter(image)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
            | QPainter.RenderHint.TextAntialiasing
        )
        scene.render(painter, QRectF(0, 0, img_w, img_h), source_rect)
        painter.end()
        return image.save(filepath)
    finally:
        for it in prev_selected:
            it.setSelected(True)
