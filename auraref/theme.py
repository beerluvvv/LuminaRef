"""Premium minimalist studio theme, dynamic color customization, and persistent user settings."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from typing import Dict

from PyQt6.QtGui import QColor, QFont, QPalette
from PyQt6.QtWidgets import QApplication


@dataclass
class ThemeSettings:
    preset: str = "Obsidian Studio"
    canvas_bg: str = "#111216"
    surface_bg: str = "#181B22"
    accent: str = "#7C9CFF"
    grid_color: str = "#434A5E"
    panel_opacity: int = 93  # 70..100 %
    is_light: bool = False
    language: str = "auto"  # "auto" | "en" | "ru"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "ThemeSettings":
        lang = str(data.get("language", "auto")).strip().lower()
        if lang not in ("auto", "en", "ru"):
            lang = "auto"
        return cls(
            preset=str(data.get("preset", "Obsidian Studio")),
            canvas_bg=str(data.get("canvas_bg", "#111216")),
            surface_bg=str(data.get("surface_bg", "#181B22")),
            accent=str(data.get("accent", "#7C9CFF")),
            grid_color=str(data.get("grid_color", "#434A5E")),
            panel_opacity=max(70, min(100, int(data.get("panel_opacity", 93)))),
            is_light=bool(data.get("is_light", False)),
            language=lang,
        )


THEME_PRESETS: Dict[str, ThemeSettings] = {
    "Obsidian Studio": ThemeSettings(
        preset="Obsidian Studio",
        canvas_bg="#111216",
        surface_bg="#181B22",
        accent="#7C9CFF",
        grid_color="#434A5E",
        panel_opacity=93,
        is_light=False,
    ),
    "Pure Noir": ThemeSettings(
        preset="Pure Noir",
        canvas_bg="#0A0A0D",
        surface_bg="#141418",
        accent="#E2B86B",
        grid_color="#383844",
        panel_opacity=94,
        is_light=False,
    ),
    "Midnight Emerald": ThemeSettings(
        preset="Midnight Emerald",
        canvas_bg="#0E1312",
        surface_bg="#151D1B",
        accent="#52C79A",
        grid_color="#354A44",
        panel_opacity=93,
        is_light=False,
    ),
    "Warm Espresso": ThemeSettings(
        preset="Warm Espresso",
        canvas_bg="#151211",
        surface_bg="#1F1A18",
        accent="#E09165",
        grid_color="#4E423D",
        panel_opacity=93,
        is_light=False,
    ),
    "Royal Amethyst": ThemeSettings(
        preset="Royal Amethyst",
        canvas_bg="#121018",
        surface_bg="#1B1826",
        accent="#A78BFA",
        grid_color="#463E5E",
        panel_opacity=93,
        is_light=False,
    ),
    "Arctic Light": ThemeSettings(
        preset="Arctic Light",
        canvas_bg="#ECEEF3",
        surface_bg="#FFFFFF",
        accent="#4F6EF7",
        grid_color="#B8C0D0",
        panel_opacity=95,
        is_light=True,
    ),
}


def _luminance(hex_color: str) -> float:
    c = QColor(hex_color)
    return 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()


def _adjust_hex(hex_color: str, factor: int) -> str:
    """Lighten (>100) or darken (<100) a hex color cleanly."""
    c = QColor(hex_color)
    if factor >= 100:
        return c.lighter(factor).name()
    return c.darker(int(10000 / max(1, factor))).name()


def _rgba_css(hex_color: str, alpha_0_255: int) -> str:
    c = QColor(hex_color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha_0_255})"


class Palette:
    # Dynamic runtime palette values (updated when user customizes appearance)
    CANVAS_BG = "#111216"
    CANVAS_GRID = "#434A5E"
    SURFACE_0 = "#15171C"
    SURFACE_1 = "#1B1E25"
    SURFACE_2 = "#232731"
    SURFACE_3 = "#2D3240"

    BORDER_SUBTLE = "#262A34"
    BORDER_DEFAULT = "#323746"
    BORDER_STRONG = "#454C60"

    TEXT_PRIMARY = "#F1F3F7"
    TEXT_SECONDARY = "#9BA3B4"
    TEXT_MUTED = "#656D80"

    ACCENT = "#7C9CFF"
    ACCENT_HOVER = "#95B0FF"
    ACCENT_TEXT = "#0E1015"
    ACCENT_SOFT = "rgba(124, 156, 255, 0.16)"
    ACCENT_GOLD = "#E2B86B"
    SUCCESS = "#52C79A"
    WARNING = "#E5A852"
    DANGER = "#E56B6F"
    PANEL_ALPHA = 238

    FRAME_COLORS = [
        ("Slate", "#5A657D"),
        ("Cobalt", "#5C82E6"),
        ("Sage", "#4FA686"),
        ("Amber", "#D9A05B"),
        ("Rose", "#CF6D85"),
        ("Violet", "#9273D9"),
    ]


_CURRENT_THEME = ThemeSettings()


BRAND_FONT_FAMILY = '"Playfair Display", "Garamond", "Palatino Linotype", "Georgia", serif'


def settings_file_path() -> str:
    home = os.path.expanduser("~")
    return os.path.join(home, ".luminaref_settings.json")


def load_theme_settings() -> ThemeSettings:
    global _CURRENT_THEME
    home = os.path.expanduser("~")
    candidates = [
        settings_file_path(),
        os.path.join(home, ".auraref_settings.json"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                _CURRENT_THEME = ThemeSettings.from_dict(data)
                apply_theme_to_palette(_CURRENT_THEME)
                return _CURRENT_THEME
            except Exception:
                pass
    _CURRENT_THEME = ThemeSettings()
    apply_theme_to_palette(_CURRENT_THEME)
    return _CURRENT_THEME


def save_theme_settings(settings: ThemeSettings) -> None:
    global _CURRENT_THEME
    _CURRENT_THEME = settings
    try:
        with open(settings_file_path(), "w", encoding="utf-8") as f:
            json.dump(settings.to_dict(), f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def current_theme() -> ThemeSettings:
    return _CURRENT_THEME


def apply_theme_to_palette(settings: ThemeSettings) -> None:
    global _CURRENT_THEME
    _CURRENT_THEME = settings

    is_light = _luminance(settings.surface_bg) > 145
    settings.is_light = is_light

    Palette.CANVAS_BG = settings.canvas_bg
    Palette.CANVAS_GRID = settings.grid_color
    Palette.ACCENT = settings.accent
    Palette.ACCENT_HOVER = _adjust_hex(settings.accent, 114 if not is_light else 88)
    Palette.ACCENT_TEXT = "#0E1015" if _luminance(settings.accent) > 130 else "#FFFFFF"
    Palette.ACCENT_SOFT = _rgba_css(settings.accent, 42)
    Palette.PANEL_ALPHA = int(round(settings.panel_opacity * 2.55))

    if is_light:
        Palette.SURFACE_0 = _adjust_hex(settings.surface_bg, 95)
        Palette.SURFACE_1 = settings.surface_bg
        Palette.SURFACE_2 = _adjust_hex(settings.surface_bg, 92)
        Palette.SURFACE_3 = _adjust_hex(settings.surface_bg, 86)
        Palette.BORDER_SUBTLE = "#DCE1EB"
        Palette.BORDER_DEFAULT = "#C7CFDE"
        Palette.BORDER_STRONG = "#A6B1C7"
        Palette.TEXT_PRIMARY = "#161922"
        Palette.TEXT_SECONDARY = "#525B6E"
        Palette.TEXT_MUTED = "#818A9E"
    else:
        Palette.SURFACE_0 = _adjust_hex(settings.surface_bg, 86)
        Palette.SURFACE_1 = settings.surface_bg
        Palette.SURFACE_2 = _adjust_hex(settings.surface_bg, 128)
        Palette.SURFACE_3 = _adjust_hex(settings.surface_bg, 152)
        Palette.BORDER_SUBTLE = _adjust_hex(settings.surface_bg, 145)
        Palette.BORDER_DEFAULT = _adjust_hex(settings.surface_bg, 175)
        Palette.BORDER_STRONG = _adjust_hex(settings.surface_bg, 210)
        Palette.TEXT_PRIMARY = "#F1F3F7"
        Palette.TEXT_SECONDARY = "#9BA3B4"
        Palette.TEXT_MUTED = "#656D80"


def qcolor(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    c.setAlpha(alpha)
    return c


def ui_font(size: int = 10, weight: int = QFont.Weight.Normal) -> QFont:
    font = QFont("Segoe UI Variable", size)
    if not font.exactMatch():
        font = QFont("Segoe UI", size)
    font.setWeight(weight)
    return font


def build_stylesheet() -> str:
    panel_rgba = _rgba_css(Palette.SURFACE_1, Palette.PANEL_ALPHA)
    toast_rgba = _rgba_css(Palette.SURFACE_2, min(250, Palette.PANEL_ALPHA + 8))
    accent_bg_checked = _rgba_css(Palette.ACCENT, 46)
    accent_border_checked = _rgba_css(Palette.ACCENT, 118)
    accent_menu_sel = _rgba_css(Palette.ACCENT, 52)
    accent_tree_sel = _rgba_css(Palette.ACCENT, 42)

    return f"""
QWidget {{
    color: {Palette.TEXT_PRIMARY};
    font-family: "Segoe UI Variable", "Segoe UI", "Inter", sans-serif;
    font-size: 12px;
    selection-background-color: {Palette.ACCENT};
    selection-color: {Palette.ACCENT_TEXT};
}}

QMainWindow {{
    background-color: {Palette.CANVAS_BG};
}}

/* Floating Toolbars & Panels */
QFrame#FloatingBar, QFrame#HudPill, QFrame#StudioDrawer, QFrame#ToastBanner {{
    background-color: {panel_rgba};
    border: 1px solid {Palette.BORDER_SUBTLE};
    border-radius: 12px;
}}

QFrame#StudioDrawer {{
    border-radius: 14px;
}}

QFrame#FloatingBar {{
    border-radius: 13px;
}}

QFrame#HudPill {{
    border-radius: 10px;
}}

QFrame#ToastBanner {{
    background-color: {toast_rgba};
    border: 1px solid {Palette.BORDER_DEFAULT};
    border-radius: 10px;
}}

/* Buttons */
QToolButton, QPushButton {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 5px 8px;
    color: {Palette.TEXT_SECONDARY};
}}

QToolButton:hover, QPushButton:hover {{
    background-color: {Palette.SURFACE_2};
    color: {Palette.TEXT_PRIMARY};
}}

QToolButton:pressed, QPushButton:pressed {{
    background-color: {Palette.SURFACE_3};
}}

QToolButton:checked {{
    background-color: {accent_bg_checked};
    border: 1px solid {accent_border_checked};
    color: {Palette.ACCENT_HOVER};
}}

QToolButton::menu-indicator {{
    subcontrol-position: right center;
    subcontrol-origin: padding;
    right: 4px;
    width: 8px;
}}

QPushButton#PrimaryBtn {{
    background-color: {Palette.ACCENT};
    color: {Palette.ACCENT_TEXT};
    font-weight: 600;
    border: none;
    padding: 6px 14px;
}}

QPushButton#PrimaryBtn:hover {{
    background-color: {Palette.ACCENT_HOVER};
}}

QPushButton#SubtleBtn {{
    background-color: {Palette.SURFACE_2};
    border: 1px solid {Palette.BORDER_SUBTLE};
    color: {Palette.TEXT_PRIMARY};
    padding: 5px 10px;
}}

QPushButton#SubtleBtn:hover {{
    background-color: {Palette.SURFACE_3};
    border-color: {Palette.BORDER_DEFAULT};
}}

/* Inputs */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background-color: {Palette.SURFACE_0};
    border: 1px solid {Palette.BORDER_SUBTLE};
    border-radius: 7px;
    padding: 5px 8px;
    color: {Palette.TEXT_PRIMARY};
}}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border-color: {Palette.ACCENT};
}}

QComboBox::drop-down {{
    border: none;
    width: 20px;
}}

QComboBox QAbstractItemView {{
    background-color: {Palette.SURFACE_1};
    border: 1px solid {Palette.BORDER_DEFAULT};
    border-radius: 8px;
    padding: 4px;
    selection-background-color: {Palette.SURFACE_3};
}}

/* Sliders */
QSlider::groove:horizontal {{
    height: 4px;
    background: {Palette.SURFACE_3};
    border-radius: 2px;
}}

QSlider::sub-page:horizontal {{
    background: {Palette.ACCENT};
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    background: {Palette.TEXT_PRIMARY};
    border: 2px solid {Palette.ACCENT};
    width: 12px;
    height: 12px;
    margin: -5px 0;
    border-radius: 7px;
}}

/* Tabs */
QTabWidget::pane {{
    border: none;
    background: transparent;
}}

QTabBar::tab {{
    background: transparent;
    color: {Palette.TEXT_MUTED};
    padding: 7px 12px;
    margin-right: 4px;
    border-bottom: 2px solid transparent;
    font-weight: 500;
}}

QTabBar::tab:hover {{
    color: {Palette.TEXT_SECONDARY};
}}

QTabBar::tab:selected {{
    color: {Palette.TEXT_PRIMARY};
    border-bottom: 2px solid {Palette.ACCENT};
}}

/* Tree / Lists */
QTreeWidget, QListWidget {{
    background-color: transparent;
    border: none;
    outline: none;
}}

QTreeWidget::item, QListWidget::item {{
    padding: 5px 6px;
    border-radius: 7px;
    margin: 1px 0px;
    color: {Palette.TEXT_SECONDARY};
}}

QTreeWidget::item:hover, QListWidget::item:hover {{
    background-color: {Palette.SURFACE_2};
    color: {Palette.TEXT_PRIMARY};
}}

QTreeWidget::item:selected, QListWidget::item:selected {{
    background-color: {accent_tree_sel};
    color: {Palette.TEXT_PRIMARY};
}}

/* Scrollbars */
QScrollBar:vertical {{
    background: transparent;
    width: 6px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: {Palette.BORDER_DEFAULT};
    border-radius: 3px;
    min-height: 24px;
}}

QScrollBar::handle:vertical:hover {{
    background: {Palette.BORDER_STRONG};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
    height: 0px;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 6px;
    margin: 2px;
}}

QScrollBar::handle:horizontal {{
    background: {Palette.BORDER_DEFAULT};
    border-radius: 3px;
    min-width: 24px;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: none;
    width: 0px;
}}

/* Context Menus */
QMenu {{
    background-color: {Palette.SURFACE_1};
    border: 1px solid {Palette.BORDER_DEFAULT};
    border-radius: 10px;
    padding: 5px;
}}

QMenu::item {{
    padding: 6px 26px 6px 12px;
    border-radius: 6px;
    color: {Palette.TEXT_PRIMARY};
}}

QMenu::item:selected {{
    background-color: {accent_menu_sel};
    color: {Palette.TEXT_PRIMARY};
}}

QMenu::item:disabled {{
    color: {Palette.TEXT_MUTED};
}}

QMenu::separator {{
    height: 1px;
    background: {Palette.BORDER_SUBTLE};
    margin: 5px 8px;
}}

/* Tooltips */
QToolTip {{
    background-color: {Palette.SURFACE_2};
    color: {Palette.TEXT_PRIMARY};
    border: 1px solid {Palette.BORDER_DEFAULT};
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 11px;
}}

/* Labels */
QLabel#SectionTitle {{
    color: {Palette.TEXT_MUTED};
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.8px;
    text-transform: uppercase;
}}

QLabel#MutedLabel {{
    color: {Palette.TEXT_SECONDARY};
    font-size: 11px;
}}

QFrame#Divider {{
    background-color: {Palette.BORDER_SUBTLE};
    max-height: 1px;
    min-height: 1px;
}}

QFrame#VDivider {{
    background-color: {Palette.BORDER_SUBTLE};
    max-width: 1px;
    min-width: 1px;
}}

QDialog {{
    background-color: {Palette.SURFACE_0};
}}
"""


def apply_app_theme(app: QApplication, settings: ThemeSettings, save: bool = True) -> None:
    """Apply ThemeSettings dynamically to the whole running QApplication."""
    apply_theme_to_palette(settings)
    if save:
        save_theme_settings(settings)

    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(Palette.SURFACE_0))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(Palette.TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Base, QColor(Palette.SURFACE_0))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(Palette.SURFACE_1))
    pal.setColor(QPalette.ColorRole.Text, QColor(Palette.TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Button, QColor(Palette.SURFACE_2))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(Palette.TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(Palette.ACCENT))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(Palette.ACCENT_TEXT))
    app.setPalette(pal)
    app.setStyleSheet(build_stylesheet())


APP_STYLESHEET = build_stylesheet()
