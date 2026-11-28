"""Core data models for layers, palettes, and application state."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import List, Optional


def new_id(prefix: str = "") -> str:
    uid = uuid.uuid4().hex[:12]
    return f"{prefix}_{uid}" if prefix else uid


MAIN_LAYER_ID = "layer_main"


@dataclass
class LayerData:
    layer_id: str
    name: str
    visible: bool = True
    locked: bool = False
    color: str = "#7C9CFF"
    is_main: bool = False
    order: int = 0

    def to_dict(self) -> dict:
        return {
            "layer_id": self.layer_id,
            "name": self.name,
            "visible": self.visible,
            "locked": self.locked,
            "color": self.color,
            "is_main": self.is_main,
            "order": self.order,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "LayerData":
        return cls(
            layer_id=data["layer_id"],
            name=data.get("name", "Layer"),
            visible=bool(data.get("visible", True)),
            locked=bool(data.get("locked", False)),
            color=data.get("color", "#7C9CFF"),
            is_main=bool(data.get("is_main", False)),
            order=int(data.get("order", 0)),
        )


@dataclass
class ColorSwatch:
    hex_color: str
    name: str = ""

    @property
    def rgb(self) -> tuple[int, int, int]:
        h = self.hex_color.lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) != 6:
            return (128, 128, 128)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))

    @property
    def rgb_str(self) -> str:
        r, g, b = self.rgb
        return f"rgb({r}, {g}, {b})"

    def to_dict(self) -> dict:
        return {"hex": self.hex_color.upper(), "name": self.name}

    @classmethod
    def from_dict(cls, data: dict) -> "ColorSwatch":
        return cls(hex_color=data.get("hex", "#FFFFFF").upper(), name=data.get("name", ""))


@dataclass
class LoadedImageResult:
    """Result from async image loader."""
    png_bytes: bytes
    width: int
    height: int
    source_url: str = ""
    filename: str = ""
    original_format: str = "PNG"
    error: Optional[str] = None
    extra_urls: List[str] = field(default_factory=list)
