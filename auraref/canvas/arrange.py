"""Mass arrangement and size-normalization algorithms (BeeRef-style)."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from PyQt6.QtCore import QPointF, QRectF


def _item_scene_rect(item) -> QRectF:
    return item.sceneBoundingRect()


def compute_arrange_horizontal(items: List, gap: float = 18.0) -> Dict[str, QPointF]:
    if len(items) < 2:
        return {}
    sorted_items = sorted(items, key=lambda it: _item_scene_rect(it).left())
    start_x = _item_scene_rect(sorted_items[0]).left()
    center_y = sum(_item_scene_rect(it).center().y() for it in sorted_items) / len(sorted_items)

    targets: Dict[str, QPointF] = {}
    cursor_x = start_x
    for it in sorted_items:
        br = _item_scene_rect(it)
        dx = cursor_x - br.left()
        dy = center_y - br.center().y()
        targets[it.item_id] = it.pos() + QPointF(dx, dy)
        cursor_x += br.width() + gap
    return targets


def compute_arrange_vertical(items: List, gap: float = 18.0) -> Dict[str, QPointF]:
    if len(items) < 2:
        return {}
    sorted_items = sorted(items, key=lambda it: _item_scene_rect(it).top())
    start_y = _item_scene_rect(sorted_items[0]).top()
    center_x = sum(_item_scene_rect(it).center().x() for it in sorted_items) / len(sorted_items)

    targets: Dict[str, QPointF] = {}
    cursor_y = start_y
    for it in sorted_items:
        br = _item_scene_rect(it)
        dx = center_x - br.center().x()
        dy = cursor_y - br.top()
        targets[it.item_id] = it.pos() + QPointF(dx, dy)
        cursor_y += br.height() + gap
    return targets


def compute_arrange_grid(items: List, gap: float = 18.0) -> Dict[str, QPointF]:
    if len(items) < 2:
        return {}
    cols = max(1, math.ceil(math.sqrt(len(items))))
    origin_x = min(_item_scene_rect(it).left() for it in items)
    origin_y = min(_item_scene_rect(it).top() for it in items)

    sorted_items = sorted(items, key=lambda it: (_item_scene_rect(it).top() // 120, _item_scene_rect(it).left()))
    targets: Dict[str, QPointF] = {}

    y = origin_y
    for row_start in range(0, len(sorted_items), cols):
        row = sorted_items[row_start : row_start + cols]
        row_h = max(_item_scene_rect(it).height() for it in row)
        x = origin_x
        for it in row:
            br = _item_scene_rect(it)
            dx = x - br.left()
            dy = y - br.top()
            targets[it.item_id] = it.pos() + QPointF(dx, dy)
            x += br.width() + gap
        y += row_h + gap
    return targets


def compute_arrange_optimal(items: List, gap: float = 14.0) -> Dict[str, QPointF]:
    """Shelf bin-packing algorithm optimized for compact aspect-balanced reference walls."""
    if len(items) < 2:
        return {}

    rects = [(it, _item_scene_rect(it)) for it in items]
    origin_x = min(r.left() for _, r in rects)
    origin_y = min(r.top() for _, r in rects)

    total_area = sum((r.width() + gap) * (r.height() + gap) for _, r in rects)
    max_item_w = max(r.width() for _, r in rects)
    # Target a pleasing ~4:3 horizontal wall ratio
    target_width = max(max_item_w, math.sqrt(total_area * 1.38))

    # Sort tallest first for dense shelf packing
    rects.sort(key=lambda pair: pair[1].height(), reverse=True)

    targets: Dict[str, QPointF] = {}
    cursor_x = origin_x
    cursor_y = origin_y
    shelf_h = 0.0

    for it, br in rects:
        if cursor_x > origin_x and (cursor_x - origin_x) + br.width() > target_width:
            cursor_x = origin_x
            cursor_y += shelf_h + gap
            shelf_h = 0.0

        dx = cursor_x - br.left()
        dy = cursor_y - br.top()
        targets[it.item_id] = it.pos() + QPointF(dx, dy)
        cursor_x += br.width() + gap
        shelf_h = max(shelf_h, br.height())

    return targets


def compute_normalize_scales(items: List, mode: str = "height") -> Dict[str, float]:
    """Compute target scale factors so selected items match average width, height, or area."""
    scalable = [it for it in items if getattr(it, "item_type", "") == "image"]
    if len(scalable) < 2:
        return {}

    rects = [_item_scene_rect(it) for it in scalable]
    if mode == "width":
        avg_w = sum(r.width() for r in rects) / len(rects)
        return {
            it.item_id: max(0.05, it.scale() * (avg_w / max(1.0, r.width())))
            for it, r in zip(scalable, rects)
        }
    elif mode == "height":
        avg_h = sum(r.height() for r in rects) / len(rects)
        return {
            it.item_id: max(0.05, it.scale() * (avg_h / max(1.0, r.height())))
            for it, r in zip(scalable, rects)
        }
    else:  # "size" / area
        avg_area = sum(r.width() * r.height() for r in rects) / len(rects)
        return {
            it.item_id: max(0.05, it.scale() * math.sqrt(avg_area / max(1.0, r.width() * r.height())))
            for it, r in zip(scalable, rects)
        }
