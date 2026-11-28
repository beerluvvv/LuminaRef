"""MainWindow: Simple & Premium Floating-HUD Studio UI for AuraRef."""

from __future__ import annotations

import os
from typing import Optional

from PyQt6.QtCore import QEasingCurve, QEvent, QPoint, QPropertyAnimation, QSize, Qt, QTimer
from PyQt6.QtGui import QAction, QBrush, QColor, QKeyEvent, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QSizeGrip,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from auraref import __app_name__
from auraref.canvas.items import FrameItem
from auraref.canvas.scene import RefScene
from auraref.canvas.view import RefView, ToolMode
from auraref.core.hotkeys import normalize_key_event
from auraref.core.models import ColorSwatch
from auraref.core.storage import load_project, save_project
from auraref.theme import BRAND_FONT_FAMILY, Palette, ThemeSettings, apply_app_theme, current_theme
from auraref.ui import icons
from auraref.ui.dialogs import ExportDialog, SettingsDialog, ShortcutsDialog
from auraref.ui.panels import StudioDrawer


def _add_soft_shadow(widget: QWidget, blur: int = 24, y_offset: int = 6):
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(blur)
    shadow.setOffset(0, y_offset)
    shadow.setColor(QColor(0, 0, 0, 125))
    widget.setGraphicsEffect(shadow)


class FloatingTopBar(QFrame):
    """Minimalist floating studio toolbar with drag-to-move window support in frameless mode."""

    def __init__(self, main_window: "MainWindow"):
        super().__init__(main_window)
        self.mw = main_window
        self.setObjectName("FloatingBar")
        self._dragging = False
        self._drag_offset = QPoint()
        _add_soft_shadow(self, 26, 8)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.mw.is_frameless:
            self._dragging = True
            self._drag_offset = event.globalPosition().toPoint() - self.mw.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and self.mw.is_frameless:
            self.mw.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._dragging = False
        super().mouseReleaseEvent(event)


class ToastBanner(QFrame):
    """Subtle bottom-center toast notification with optional live color chip."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("ToastBanner")
        _add_soft_shadow(self, 18, 4)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 8, 16, 8)
        lay.setSpacing(8)

        self.dot = QFrame()
        self.dot.setFixedSize(10, 10)
        self.dot.setStyleSheet(f"background-color: {Palette.ACCENT}; border-radius: 5px;")
        lay.addWidget(self.dot)

        self.lbl = QLabel("")
        self.lbl.setStyleSheet(f"color: {Palette.TEXT_PRIMARY}; font-weight: 500;")
        lay.addWidget(self.lbl)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, text: str, kind: str = "info", color_hex: Optional[str] = None, duration_ms: int = 2400):
        color_map = {
            "info": Palette.ACCENT,
            "success": Palette.SUCCESS,
            "error": Palette.DANGER,
            "color": color_hex or Palette.ACCENT_GOLD,
        }
        c = color_hex if color_hex else color_map.get(kind, Palette.ACCENT)
        self.dot.setStyleSheet(f"background-color: {c}; border-radius: 5px; border: 1px solid rgba(255,255,255,0.25);")
        self.lbl.setText(text)
        self.adjustSize()
        self.show()
        self.raise_()
        self._timer.start(duration_ms)


class MainWindow(QMainWindow):
    def __init__(self, open_file: Optional[str] = None):
        super().__init__()
        self.current_file: Optional[str] = None
        self.always_on_top: bool = False
        self.is_frameless: bool = False
        self._dirty: bool = False
        self._suppress_dirty: bool = True

        self.setWindowTitle(f"{__app_name__} — Reference Studio")
        self.resize(1380, 860)
        self.setMinimumSize(640, 420)

        # Core canvas
        self.scene = RefScene(self)
        self.view = RefView(self.scene, self)
        self.setCentralWidget(self.view)

        # Build floating studio HUD overlays
        self._build_top_bar()
        self._build_bottom_hud()
        self._build_studio_drawer()
        self._build_empty_hint()
        self.toast = ToastBanner(self)
        self.size_grip = QSizeGrip(self)
        self.size_grip.hide()

        # Per-board saved camera states (zoom, cx, cy)
        self._board_cameras: dict[str, tuple[float, float, float]] = {}

        # Connect signals
        self.scene.toastRequested.connect(self._show_toast)
        self.scene.structureChanged.connect(self._on_structure_changed)
        self.scene.activeBoardChanged.connect(self._on_active_board_changed)
        self.scene.renameFrameRequested.connect(self._rename_frame_dialog)
        self.scene.undo_stack.indexChanged.connect(self._mark_dirty)
        self.view.zoomChanged.connect(self._on_zoom_changed)
        self.view.toolChanged.connect(self._on_tool_changed)
        self.view.colorPicked.connect(self._on_color_picked)
        self.view.exportRequested.connect(self.open_export_dialog)

        self._setup_shortcuts()
        self._reposition_overlays()

        if open_file and os.path.isfile(open_file):
            self.load_from_path(open_file)
        self._suppress_dirty = False
        self._dirty = False

    # ------------------------------------------------------------------
    # Build Floating Studio Chrome
    # ------------------------------------------------------------------
    def _build_top_bar(self):
        self.top_bar = FloatingTopBar(self)
        lay = QHBoxLayout(self.top_bar)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(4)

        # Brand / Project Menu button (luxury serif display typography)
        self.btn_file = QToolButton()
        self.btn_file.setText(__app_name__)
        self.btn_file.setStyleSheet(
            f"font-family: {BRAND_FONT_FAMILY}; font-size: 14px; font-weight: 600; "
            f"color: {Palette.TEXT_PRIMARY}; padding: 4px 18px 5px 10px; letter-spacing: 0.9px;"
        )
        self.btn_file.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        file_menu = QMenu(self)
        file_menu.addAction("Новая доска\tCtrl+N").triggered.connect(self.new_board)
        file_menu.addAction("Открыть (.lref)...\tCtrl+O").triggered.connect(self.open_board_dialog)
        file_menu.addAction("Сохранить\tCtrl+S").triggered.connect(self.save_board)
        file_menu.addAction("Сохранить как...\tCtrl+Shift+S").triggered.connect(self.save_board_as)
        file_menu.addSeparator()
        file_menu.addAction("Добавить изображения...").triggered.connect(self.import_images_dialog)
        file_menu.addAction("Экспорт в PNG / JPEG...").triggered.connect(lambda: self.open_export_dialog(False))
        file_menu.addSeparator()
        file_menu.addAction("Горячие клавиши...").triggered.connect(self.show_shortcuts_dialog)
        self.btn_file.setMenu(file_menu)
        lay.addWidget(self.btn_file)

        lay.addWidget(self._vdivider())

        # Core Tools (Checkable)
        self._tool_buttons: dict[str, QToolButton] = {}
        tools = [
            (ToolMode.SELECT, icons.icon_select(), "Выделение (V)"),
            (ToolMode.HAND, icons.icon_hand(), "Рука / Перемещение (H или Space)"),
            (ToolMode.EYEDROPPER, icons.icon_eyedropper(), "Пипетка с палитрой (I)"),
            (ToolMode.FRAME, icons.icon_frame(), "Создать Фрейм (F)"),
            (ToolMode.TEXT, icons.icon_text(), "Добавить заметку (T)"),
        ]
        for mode, ic, tip in tools:
            b = QToolButton()
            b.setIcon(ic)
            b.setIconSize(QSize(18, 18))
            b.setToolTip(tip)
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, m=mode: self.view.set_tool(m))
            lay.addWidget(b)
            self._tool_buttons[mode] = b
        self._tool_buttons[ToolMode.SELECT].setChecked(True)

        lay.addWidget(self._vdivider())

        # Quick Actions
        self.btn_import = QToolButton()
        self.btn_import.setIcon(icons.icon_image())
        self.btn_import.setIconSize(QSize(18, 18))
        self.btn_import.setToolTip("Импорт изображений с диска")
        self.btn_import.clicked.connect(self.import_images_dialog)
        lay.addWidget(self.btn_import)

        self.btn_arrange = QToolButton()
        self.btn_arrange.setIcon(icons.icon_arrange())
        self.btn_arrange.setIconSize(QSize(18, 18))
        self.btn_arrange.setToolTip("Упорядочить референсы")
        self.btn_arrange.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        arr_menu = QMenu(self)
        arr_menu.addAction("Оптимальная раскладка").triggered.connect(lambda: self.scene.arrange_selected("optimal"))
        arr_menu.addAction("В ряд (Горизонтально)").triggered.connect(lambda: self.scene.arrange_selected("horizontal"))
        arr_menu.addAction("В столбец (Вертикально)").triggered.connect(lambda: self.scene.arrange_selected("vertical"))
        arr_menu.addAction("Сетка (Grid)").triggered.connect(lambda: self.scene.arrange_selected("grid"))
        arr_menu.addSeparator()
        arr_menu.addAction("Нормализовать высоту").triggered.connect(lambda: self.scene.normalize_selected("height"))
        arr_menu.addAction("Нормализовать ширину").triggered.connect(lambda: self.scene.normalize_selected("width"))
        arr_menu.addAction("Нормализовать площадь").triggered.connect(lambda: self.scene.normalize_selected("size"))
        self.btn_arrange.setMenu(arr_menu)
        lay.addWidget(self.btn_arrange)

        self.btn_save = QToolButton()
        self.btn_save.setIcon(icons.icon_save())
        self.btn_save.setIconSize(QSize(18, 18))
        self.btn_save.setToolTip("Сохранить доску (Ctrl+S)")
        self.btn_save.clicked.connect(self.save_board)
        lay.addWidget(self.btn_save)

        lay.addWidget(self._vdivider())

        # Window & Drawer Controls
        self.btn_pin = QToolButton()
        self.btn_pin.setIcon(icons.icon_pin())
        self.btn_pin.setIconSize(QSize(18, 18))
        self.btn_pin.setCheckable(True)
        self.btn_pin.setToolTip("Поверх всех окон (Ctrl+Shift+A)")
        self.btn_pin.toggled.connect(self.set_always_on_top)
        lay.addWidget(self.btn_pin)

        self.btn_frameless = QToolButton()
        self.btn_frameless.setIcon(icons.icon_frameless())
        self.btn_frameless.setIconSize(QSize(18, 18))
        self.btn_frameless.setCheckable(True)
        self.btn_frameless.setToolTip("Безрамочный режим оверлея (Ctrl+Shift+B)")
        self.btn_frameless.toggled.connect(self.set_frameless_mode)
        lay.addWidget(self.btn_frameless)

        # Settings gear button (placed right between Frameless and Layers/Drawer icons!)
        self.btn_settings = QToolButton()
        self.btn_settings.setIcon(icons.icon_settings())
        self.btn_settings.setIconSize(QSize(18, 18))
        self.btn_settings.setToolTip("Настройки и внешний вид (Ctrl+,)")
        self.btn_settings.clicked.connect(self.open_settings_dialog)
        lay.addWidget(self.btn_settings)

        self.btn_drawer = QToolButton()
        self.btn_drawer.setIcon(icons.icon_layers())
        self.btn_drawer.setIconSize(QSize(18, 18))
        self.btn_drawer.setCheckable(True)
        self.btn_drawer.setChecked(True)
        self.btn_drawer.setToolTip("Показать/скрыть боковую панель (Tab)")
        self.btn_drawer.toggled.connect(self.toggle_drawer)
        lay.addWidget(self.btn_drawer)

        # Frameless close button (hidden when native title bar is shown)
        self.btn_close_frameless = QToolButton()
        self.btn_close_frameless.setText("✕")
        self.btn_close_frameless.setToolTip("Закрыть окно")
        self.btn_close_frameless.clicked.connect(self.close)
        self.btn_close_frameless.hide()
        lay.addWidget(self.btn_close_frameless)

        self.top_bar.adjustSize()

    def _build_bottom_hud(self):
        self.hud_pill = QFrame(self)
        self.hud_pill.setObjectName("HudPill")
        _add_soft_shadow(self.hud_pill, 18, 4)

        lay = QHBoxLayout(self.hud_pill)
        lay.setContentsMargins(10, 4, 10, 4)
        lay.setSpacing(6)

        self.btn_zoom = QToolButton()
        self.btn_zoom.setText("100%")
        self.btn_zoom.setToolTip("Сбросить масштаб 100% (1) • Shift+1 — показать всё")
        self.btn_zoom.clicked.connect(self.view.reset_zoom)
        lay.addWidget(self.btn_zoom)

        btn_fit = QToolButton()
        btn_fit.setText("Fit")
        btn_fit.setToolTip("Вписать всю доску в экран (Shift+1)")
        btn_fit.clicked.connect(lambda: self.view.fit_content(False))
        lay.addWidget(btn_fit)

        lay.addWidget(self._vdivider())

        self.btn_grid = QToolButton()
        self.btn_grid.setIcon(icons.icon_grid())
        self.btn_grid.setIconSize(QSize(15, 15))
        self.btn_grid.setCheckable(True)
        self.btn_grid.setChecked(True)
        self.btn_grid.setToolTip("Показать / скрыть точечную сетку")
        self.btn_grid.toggled.connect(self.view.toggle_grid)
        lay.addWidget(self.btn_grid)

        lay.addWidget(self._vdivider())

        self.board_dot = QFrame()
        self.board_dot.setFixedSize(9, 9)
        self.board_dot.setStyleSheet(f"background-color: {Palette.ACCENT}; border-radius: 4px;")
        lay.addWidget(self.board_dot)

        self.lbl_layer_status = QLabel("<b>Доска</b>  •  0 эл.")
        self.lbl_layer_status.setObjectName("MutedLabel")
        self.lbl_layer_status.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.lbl_layer_status)

        self.hud_pill.adjustSize()

    def _build_studio_drawer(self):
        self.drawer = StudioDrawer(self.scene, self.view, self)
        _add_soft_shadow(self.drawer, 28, 8)
        self._drawer_open = True
        self._drawer_anim = QPropertyAnimation(self.drawer, b"pos", self)
        self._drawer_anim.finished.connect(self._on_drawer_anim_finished)

    def _build_empty_hint(self):
        self.empty_hint = QLabel(
            f"<div style='text-align:center;'>"
            f"<div style='font-family:{BRAND_FONT_FAMILY}; font-size:28px; font-weight:600; "
            f"color:#9BA3B8; letter-spacing:2.4px;'>{__app_name__}</div>"
            f"<div style='font-size:10px; color:#5F677A; letter-spacing:3.6px; margin-top:3px;'>REFERENCE STUDIO</div>"
            f"<div style='font-size:12px; color:#5A6275; margin-top:14px; line-height:1.5;'>"
            f"Перетащите изображения с диска или напрямую из браузера (Pinterest, ArtStation, WebP)<br>"
            f"Нажмите <b>Ctrl+V</b> для вставки • <b>I</b> для пипетки • <b>F</b> для создания фрейма"
            f"</div></div>",
            self,
        )
        self.empty_hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.empty_hint.adjustSize()

    def _vdivider(self) -> QFrame:
        f = QFrame()
        f.setObjectName("VDivider")
        f.setFixedHeight(18)
        return f

    # ------------------------------------------------------------------
    # Global Layout-Independent Shortcuts (100% reliable on EN & RU!)
    # ------------------------------------------------------------------
    def _setup_shortcuts(self):
        QShortcut(QKeySequence("Tab"), self, activated=lambda: self.btn_drawer.setChecked(not self.btn_drawer.isChecked()))
        QShortcut(QKeySequence("F1"), self, activated=self.show_shortcuts_dialog)
        # Install an app-level eventFilter so Ctrl+Ы (Ctrl+S), Ctrl+Я (Ctrl+Z), etc. ALWAYS work on Windows RU layout!
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def _is_typing_in_text_input(self) -> bool:
        fw = QApplication.focusWidget()
        if isinstance(fw, (QLineEdit, QTextEdit, QPlainTextEdit)):
            return True
        focus_item = self.scene.focusItem()
        if focus_item is not None and (focus_item.flags() & focus_item.GraphicsItemFlag.ItemIsFocusable):
            return True
        return False

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
            # Only intercept when this MainWindow is the active top-level window (not inside a modal dialog)
            if not self.isActiveWindow():
                return super().eventFilter(watched, event)

            mods = event.modifiers()
            has_ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
            has_shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
            has_alt = bool(mods & Qt.KeyboardModifier.AltModifier)

            if has_ctrl:
                key = normalize_key_event(event)
                typing = self._is_typing_in_text_input()

                # Always-global Ctrl shortcuts (work even when a sidebar or text box has focus)
                if key == Qt.Key.Key_S and not has_alt:
                    if has_shift:
                        self.save_board_as()
                    else:
                        self.save_board()
                    return True
                if key == Qt.Key.Key_O and not has_shift and not has_alt:
                    self.open_board_dialog()
                    return True
                if key == Qt.Key.Key_N and not has_shift and not has_alt:
                    self.new_board()
                    return True
                if key == Qt.Key.Key_A and has_shift and not has_alt:
                    self.btn_pin.setChecked(not self.btn_pin.isChecked())
                    return True
                if key == Qt.Key.Key_B and has_shift and not has_alt:
                    self.btn_frameless.setChecked(not self.btn_frameless.isChecked())
                    return True
                if key == Qt.Key.Key_Comma and not has_shift and not has_alt:
                    self.open_settings_dialog()
                    return True

                # Canvas/board Ctrl shortcuts (skipped when typing inside a text field so text Undo/Paste works!)
                if not typing:
                    if key == Qt.Key.Key_Z and not has_alt:
                        if has_shift:
                            self.scene.undo_stack.redo()
                        else:
                            self.scene.undo_stack.undo()
                        return True
                    if key == Qt.Key.Key_Y and not has_shift and not has_alt:
                        self.scene.undo_stack.redo()
                        return True
                    if key == Qt.Key.Key_V and not has_shift and not has_alt:
                        self.view.paste_from_clipboard()
                        return True
                    if key == Qt.Key.Key_A and not has_shift and not has_alt:
                        for it in self.scene.items_by_id.values():
                            if it.isVisible():
                                it.setSelected(True)
                        return True
                    if key == Qt.Key.Key_G:
                        if has_alt:
                            self.scene.wrap_selection_in_frame()
                        elif has_shift:
                            self.scene.ungroup_selected()
                        else:
                            self.scene.group_selected()
                        return True
                    if key == Qt.Key.Key_BracketRight and not has_shift and not has_alt:
                        self.scene.adjust_z_order(self.scene.selected_board_items(), "front")
                        return True
                    if key == Qt.Key.Key_BracketLeft and not has_shift and not has_alt:
                        self.scene.adjust_z_order(self.scene.selected_board_items(), "back")
                        return True

        return super().eventFilter(watched, event)

    # ------------------------------------------------------------------
    # Overlay Layout & Window Modes
    # ------------------------------------------------------------------
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition_overlays()

    def _reposition_overlays(self):
        w, h = self.width(), self.height()

        # Center floating top bar
        self.top_bar.adjustSize()
        tx = max(14, (w - self.top_bar.width()) // 2)
        self.top_bar.move(tx, 14)

        # Bottom-left HUD pill
        self.hud_pill.adjustSize()
        self.hud_pill.move(16, h - self.hud_pill.height() - 16)

        # Right floating Studio Drawer (respects fluid animation state)
        drawer_top = 70
        drawer_h = max(260, h - drawer_top - 18)
        open_x = w - self.drawer.width() - 16
        closed_x = w + 28
        self.drawer.resize(self.drawer.width(), drawer_h)
        if self._drawer_anim.state() == QPropertyAnimation.State.Running:
            target_x = open_x if self._drawer_open else closed_x
            self._drawer_anim.setEndValue(QPoint(target_x, drawer_top))
        else:
            self.drawer.move(open_x if self._drawer_open else closed_x, drawer_top)

        # Center empty hint
        self.empty_hint.adjustSize()
        self.empty_hint.move((w - self.empty_hint.width()) // 2, (h - self.empty_hint.height()) // 2)

        # Toast bottom-center
        if self.toast.isVisible():
            self.toast.adjustSize()
            self.toast.move((w - self.toast.width()) // 2, h - self.toast.height() - 20)

        # Corner resize grip for frameless mode
        self.size_grip.move(w - 18, h - 18)

    def toggle_drawer(self, visible: bool):
        """iPhone / iOS-style interruptible fluid spring slide animation for the Tab drawer."""
        self._drawer_open = visible
        w, h = self.width(), self.height()
        drawer_top = 70
        drawer_h = max(260, h - drawer_top - 18)
        open_pos = QPoint(w - self.drawer.width() - 16, drawer_top)
        closed_pos = QPoint(w + 28, drawer_top)

        self.drawer.resize(self.drawer.width(), drawer_h)

        # Smoothly interrupt mid-flight if Tab is pressed rapidly
        was_running = self._drawer_anim.state() == QPropertyAnimation.State.Running
        if was_running:
            start_pos = QPoint(self.drawer.pos())
            self._drawer_anim.stop()
        else:
            start_pos = closed_pos if visible else open_pos

        if visible:
            self.drawer.move(start_pos)
            self.drawer.show()
            self.drawer.raise_()
            curve = QEasingCurve(QEasingCurve.Type.OutBack)
            curve.setOvershoot(0.42)
            self._drawer_anim.setEasingCurve(curve)
            self._drawer_anim.setDuration(360)
            self._drawer_anim.setStartValue(start_pos)
            self._drawer_anim.setEndValue(open_pos)
        else:
            curve = QEasingCurve(QEasingCurve.Type.InOutCubic)
            self._drawer_anim.setEasingCurve(curve)
            self._drawer_anim.setDuration(250)
            self._drawer_anim.setStartValue(start_pos)
            self._drawer_anim.setEndValue(closed_pos)

        self._drawer_anim.start()

    def _on_drawer_anim_finished(self):
        if not self._drawer_open:
            self.drawer.hide()

    def open_settings_dialog(self):
        dlg = SettingsDialog(self)
        dlg.themeUpdated.connect(self.apply_theme)
        dlg.exec()

    def apply_theme(self, settings: ThemeSettings):
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_app_theme(app, settings, save=True)
        # Refresh canvas background, dot grid, scene overlays, and icons
        self.view.setBackgroundBrush(QBrush(QColor(Palette.CANVAS_BG)))
        self.view.viewport().update()
        self.scene.update()
        self._refresh_theme_icons()
        self.btn_file.setStyleSheet(
            f"font-family: {BRAND_FONT_FAMILY}; font-size: 14px; font-weight: 600; "
            f"color: {Palette.TEXT_PRIMARY}; padding: 4px 18px 5px 10px; letter-spacing: 0.9px;"
        )
        self.toast.lbl.setStyleSheet(f"color: {Palette.TEXT_PRIMARY}; font-weight: 500;")
        prev_sup = self._suppress_dirty
        self._suppress_dirty = True
        try:
            self.drawer.layers_panel.rebuild()
            self._on_structure_changed()
        finally:
            self._suppress_dirty = prev_sup

    def _refresh_theme_icons(self):
        ic_color = "#3A4254" if current_theme().is_light else "#CBD2E0"
        self._tool_buttons[ToolMode.SELECT].setIcon(icons.icon_select(ic_color))
        self._tool_buttons[ToolMode.HAND].setIcon(icons.icon_hand(ic_color))
        self._tool_buttons[ToolMode.EYEDROPPER].setIcon(icons.icon_eyedropper(ic_color))
        self._tool_buttons[ToolMode.FRAME].setIcon(icons.icon_frame(ic_color))
        self._tool_buttons[ToolMode.TEXT].setIcon(icons.icon_text(ic_color))
        self.btn_import.setIcon(icons.icon_image(ic_color))
        self.btn_arrange.setIcon(icons.icon_arrange(ic_color))
        self.btn_save.setIcon(icons.icon_save(ic_color))
        self.btn_pin.setIcon(icons.icon_pin(ic_color))
        self.btn_frameless.setIcon(icons.icon_frameless(ic_color))
        self.btn_settings.setIcon(icons.icon_settings(ic_color))
        self.btn_drawer.setIcon(icons.icon_layers(ic_color))
        self.btn_grid.setIcon(icons.icon_grid(ic_color))

    def set_always_on_top(self, enabled: bool):
        self.always_on_top = enabled
        self._apply_window_flags()
        self._show_toast("Поверх всех окон: ВКЛ" if enabled else "Поверх всех окон: ВЫКЛ", "info")

    def set_frameless_mode(self, enabled: bool):
        self.is_frameless = enabled
        self.btn_close_frameless.setVisible(enabled)
        self.size_grip.setVisible(enabled)
        self._apply_window_flags()
        self._reposition_overlays()
        if enabled:
            self._show_toast("Безрамочный режим (тяните за верхнюю панель)", "info")

    def _apply_window_flags(self):
        geo = self.geometry()
        flags = Qt.WindowType.Window
        if self.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        if self.is_frameless:
            flags |= Qt.WindowType.FramelessWindowHint
        self.setWindowFlags(flags)
        self.setGeometry(geo)
        self.show()

    # ------------------------------------------------------------------
    # Signal Handlers
    # ------------------------------------------------------------------
    def _on_zoom_changed(self, zoom: float):
        self.btn_zoom.setText(f"{int(round(zoom * 100))}%")
        self.hud_pill.adjustSize()

    def _on_tool_changed(self, mode: str):
        for m, btn in self._tool_buttons.items():
            btn.setChecked(m == mode)
        if mode == ToolMode.EYEDROPPER:
            if not self.drawer.isVisible():
                self.btn_drawer.setChecked(True)
            self.drawer.tabs.setCurrentWidget(self.drawer.palette_panel)

    def _on_color_picked(self, swatch: ColorSwatch, as_rgb: bool):
        self.drawer.palette_panel.on_color_picked(swatch, as_rgb)
        txt = swatch.rgb_str if as_rgb else swatch.hex_color.upper()
        self._show_toast(f"Скопировано: {txt} (добавлено в мини-палитру)", "color", swatch.hex_color)

    def _on_active_board_changed(self, prev_board_id: str, new_board_id: str):
        # Save outgoing board's camera (zoom + center)
        if prev_board_id:
            center = self.view.mapToScene(self.view.viewport().rect().center())
            self._board_cameras[prev_board_id] = (self.view.current_zoom(), center.x(), center.y())

        # Restore incoming board's camera or start clean centered at 100%
        if new_board_id in self._board_cameras:
            zoom, cx, cy = self._board_cameras[new_board_id]
            self.view.resetTransform()
            self.view.set_zoom(zoom)
            self.view.centerOn(cx, cy)
        elif self.scene.active_board_items():
            self.view.fit_content(False)
        else:
            self.view.reset_zoom()
            self.view.centerOn(0, 0)

    def _mark_dirty(self, *_args):
        if self._suppress_dirty:
            return
        if not self._dirty:
            self._dirty = True
            self._update_title()

    def _on_structure_changed(self):
        active_items = self.scene.active_board_items()
        self.empty_hint.setVisible(len(active_items) == 0)
        lyr = self.scene.active_layer()
        self.board_dot.setStyleSheet(
            f"background-color: {lyr.color}; border-radius: 4px; border: 1px solid rgba(255,255,255,0.35);"
        )
        self.lbl_layer_status.setText(
            f"<span style='color:{Palette.TEXT_PRIMARY}; font-weight:600;'>{lyr.name}</span>"
            f"<span style='color:{Palette.TEXT_MUTED};'>  •  {len(active_items)} эл.</span>"
        )
        self.hud_pill.adjustSize()
        self._mark_dirty()

    def _show_toast(self, message: str, kind: str = "info", color_hex: Optional[str] = None):
        self.toast.show_message(message, kind=kind, color_hex=color_hex)
        self.toast.move((self.width() - self.toast.width()) // 2, self.height() - self.toast.height() - 20)

    def _rename_frame_dialog(self, frame: FrameItem):
        name, ok = QInputDialog.getText(self, "Переименовать фрейм", "Название фрейма:", text=frame.title)
        if ok and name.strip():
            frame.set_title(name.strip())
            self.scene.structureChanged.emit()

    # ------------------------------------------------------------------
    # File Operations (.aref SQLite Projects)
    # ------------------------------------------------------------------
    def _update_title(self):
        star = "*" if self._dirty else ""
        if self.current_file:
            base = os.path.basename(self.current_file)
            self.setWindowTitle(f"{base}{star} — {__app_name__}")
            self.btn_file.setText(f"{__app_name__} · {base[:18]}{star}")
        else:
            self.setWindowTitle(f"{__app_name__}{star} — Reference Studio")
            self.btn_file.setText(f"{__app_name__}{star}")
        self.top_bar.adjustSize()
        self._reposition_overlays()

    def new_board(self):
        if self.scene.items_by_id:
            ans = QMessageBox.question(
                self,
                "Новая доска",
                "Очистить текущую доску и создать новую?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        self._suppress_dirty = True
        try:
            self.scene.reset_board()
            self.current_file = None
            self.view.reset_zoom()
            self._dirty = False
        finally:
            self._suppress_dirty = False
        self._update_title()

    def import_images_dialog(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Добавить референсы",
            "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff *.jfif);;All Files (*)",
        )
        if paths:
            self.view.import_local_files(paths)

    def save_board(self) -> bool:
        if not self.current_file:
            return self.save_board_as()
        try:
            center = self.view.mapToScene(self.view.viewport().rect().center())
            vstate = {"zoom": self.view.current_zoom(), "cx": center.x(), "cy": center.y()}
            save_project(self.scene, self.current_file, view_state=vstate)
            self._dirty = False
            self._update_title()
            self._show_toast(f"Сохранено: {os.path.basename(self.current_file)}", "success")
            return True
        except Exception as err:
            self._show_toast(f"Ошибка сохранения: {err}", "error")
            return False

    def save_board_as(self) -> bool:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить проект LuminaRef",
            self.current_file or "board.lref",
            "LuminaRef Board (*.lref);;SQLite Ref Board (*.aref *.bee)",
        )
        if not path:
            return False
        self.current_file = path
        return self.save_board()

    def open_board_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Открыть проект LuminaRef",
            "",
            "LuminaRef Boards (*.lref *.aref *.bee);;All Files (*)",
        )
        if path:
            self.load_from_path(path)

    def load_from_path(self, path: str):
        self._suppress_dirty = True
        try:
            vstate = load_project(self.scene, path)
            self.current_file = path
            self._dirty = False
            self._update_title()
            if vstate and "zoom" in vstate:
                self.view.resetTransform()
                self.view.set_zoom(float(vstate["zoom"]))
                self.view.centerOn(float(vstate.get("cx", 0)), float(vstate.get("cy", 0)))
            else:
                self.view.fit_content()
            self._show_toast(f"Открыто: {os.path.basename(path)}", "success")
        except Exception as err:
            self._show_toast(f"Ошибка открытия: {err}", "error")
        finally:
            self._suppress_dirty = False

    def closeEvent(self, event):
        def _accept_and_cleanup():
            app = QApplication.instance()
            if app is not None:
                app.removeEventFilter(self)
            event.accept()

        if not self._dirty:
            _accept_and_cleanup()
            return

        box = QMessageBox(self)
        box.setWindowTitle("Несохранённые изменения")
        box.setIcon(QMessageBox.Icon.Question)
        box.setText("Сохранить изменения перед выходом?")
        btn_yes = box.addButton("Да", QMessageBox.ButtonRole.AcceptRole)
        btn_no = box.addButton("Нет", QMessageBox.ButtonRole.DestructiveRole)
        btn_cancel = box.addButton("Отмена", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(btn_yes)
        box.exec()

        clicked = box.clickedButton()
        if clicked is btn_yes:
            if self.save_board():
                _accept_and_cleanup()
            else:
                event.ignore()
        elif clicked is btn_no:
            _accept_and_cleanup()
        else:
            event.ignore()

    def open_export_dialog(self, selection_only: bool = False):
        dlg = ExportDialog(self.scene, selection_only=selection_only, parent=self)
        dlg.exec()

    def show_shortcuts_dialog(self):
        dlg = ShortcutsDialog(self)
        dlg.exec()
