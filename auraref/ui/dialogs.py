"""Export dialog and Shortcuts / Quick Help dialog."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from auraref.canvas.scene import RefScene
from auraref.core.storage import export_scene_to_image
from auraref.i18n import init_language, tr
from auraref.theme import Palette, THEME_PRESETS, ThemeSettings, current_theme


class ExportDialog(QDialog):
    def __init__(self, scene: RefScene, selection_only: bool = False, parent=None):
        super().__init__(parent)
        self.scene = scene
        self.setWindowTitle(tr("exp_title"))
        self.setFixedWidth(360)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(14)

        title = QLabel(tr("exp_header"))
        title.setStyleSheet("font-size: 15px; font-weight: 600;")
        lay.addWidget(title)

        form = QFormLayout()
        form.setSpacing(10)

        self.cmb_scope = QComboBox()
        self.cmb_scope.addItems([tr("exp_scope_all"), tr("exp_scope_sel")])
        if selection_only and scene.selected_board_items():
            self.cmb_scope.setCurrentIndex(1)
        form.addRow(tr("exp_scope_lbl"), self.cmb_scope)

        self.cmb_scale = QComboBox()
        self.cmb_scale.addItems([tr("exp_scale_1x"), tr("exp_scale_2x"), tr("exp_scale_3x")])
        self.cmb_scale.setCurrentIndex(1)
        form.addRow(tr("exp_scale_lbl"), self.cmb_scale)

        self.chk_transparent = QCheckBox(tr("exp_transparent"))
        form.addRow("", self.chk_transparent)

        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        btn_cancel = QPushButton(tr("btn_cancel"))
        btn_cancel.setObjectName("SubtleBtn")
        btn_cancel.clicked.connect(self.reject)
        btns.addWidget(btn_cancel)

        btn_go = QPushButton(tr("exp_btn_go"))
        btn_go.setObjectName("PrimaryBtn")
        btn_go.clicked.connect(self._do_export)
        btns.addWidget(btn_go)
        lay.addLayout(btns)

    def _do_export(self):
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("exp_save_title"),
            "luminaref_board.png",
            "PNG Image (*.png);;JPEG Image (*.jpg *.jpeg)",
        )
        if not path:
            return
        scale_map = {0: 1.0, 1: 2.0, 2: 3.0}
        ok = export_scene_to_image(
            self.scene,
            path,
            selection_only=(self.cmb_scope.currentIndex() == 1),
            scale_factor=scale_map[self.cmb_scale.currentIndex()],
            transparent_bg=self.chk_transparent.isChecked(),
        )
        if ok:
            self.scene.toastRequested.emit(tr("toast_exported"), "success")
            self.accept()
        else:
            self.scene.toastRequested.emit(tr("toast_export_empty"), "error")


class ShortcutsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("sc_title"))
        self.setFixedWidth(480)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(12)

        hdr = QLabel(tr("sc_header"))
        hdr.setStyleSheet("font-size: 16px; font-weight: 600;")
        lay.addWidget(hdr)

        rows = [
            (tr("sc_r1_k"), tr("sc_r1_d")),
            (tr("sc_r2_k"), tr("sc_r2_d")),
            (tr("sc_r3_k"), tr("sc_r3_d")),
            ("I", tr("sc_r4_d")),
            ("F", tr("sc_r5_d")),
            ("T", tr("sc_r6_d")),
            ("Ctrl+G / Ctrl+Shift+G", tr("sc_r7_d")),
            ("Ctrl+Alt+G", tr("sc_r8_d")),
            ("C / Enter / Esc", tr("sc_r9_d")),
            ("G", tr("sc_r10_d")),
            ("Alt+H / Alt+V", tr("sc_r11_d")),
            (tr("sc_r12_k"), tr("sc_r12_d")),
            ("Ctrl+V / Drag & Drop", tr("sc_r13_d")),
            ("Tab", tr("sc_r14_d")),
            ("Ctrl+Shift+A", tr("sc_r15_d")),
            ("Ctrl+Shift+B", tr("sc_r16_d")),
            ("Ctrl+S / Ctrl+O / Ctrl+Z", tr("sc_r17_d")),
            (tr("sc_r18_k"), tr("sc_r18_d")),
        ]

        html = "<table width='100%' cellspacing='6'>"
        for keys, desc in rows:
            html += (
                f"<tr>"
                f"<td style='color:{Palette.ACCENT}; font-family:Consolas,monospace; font-weight:600; white-space:nowrap;'>{keys}</td>"
                f"<td style='color:{Palette.TEXT_SECONDARY}; padding-left:14px;'>{desc}</td>"
                f"</tr>"
            )
        html += "</table>"

        lbl = QLabel(html)
        lbl.setTextFormat(Qt.TextFormat.RichText)
        lbl.setWordWrap(True)
        lay.addWidget(lbl)

        btn_ok = QPushButton(tr("sc_btn_ok"))
        btn_ok.setObjectName("PrimaryBtn")
        btn_ok.clicked.connect(self.accept)
        row_btn = QHBoxLayout()
        row_btn.addStretch()
        row_btn.addWidget(btn_ok)
        lay.addLayout(row_btn)


class _ColorRowWidget(QWidget):
    colorChanged = pyqtSignal(str)

    def __init__(self, label: str, hex_color: str, parent=None):
        super().__init__(parent)
        self._hex = hex_color.upper()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(10)

        self.lbl = QLabel(label)
        lay.addWidget(self.lbl, 1)

        self.hex_lbl = QLabel(self._hex)
        self.hex_lbl.setObjectName("MutedLabel")
        self.hex_lbl.setStyleSheet("font-family: Consolas, monospace; font-size: 11px;")
        lay.addWidget(self.hex_lbl)

        self.btn = QPushButton()
        self.btn.setFixedSize(46, 24)
        self.btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn.clicked.connect(self._pick)
        lay.addWidget(self.btn)
        self.set_color(self._hex)

    def set_color(self, hex_color: str):
        self._hex = hex_color.upper()
        self.hex_lbl.setText(self._hex)
        self.btn.setStyleSheet(
            f"background-color: {self._hex}; border-radius: 7px; border: 1px solid rgba(128,128,128,0.45);"
        )

    def _pick(self):
        col = QColorDialog.getColor(QColor(self._hex), self, tr("dlg_pick_color"))
        if col.isValid():
            self.set_color(col.name().upper())
            self.colorChanged.emit(self._hex)


class SettingsDialog(QDialog):
    """Settings modal with Appearance (Внешний вид) live color customization."""

    themeUpdated = pyqtSignal(object)  # ThemeSettings

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("set_title"))
        self.setFixedSize(620, 530)

        cur = current_theme()
        self._draft = ThemeSettings.from_dict(cur.to_dict())

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Left sidebar categories
        sidebar = QFrame()
        sidebar.setFixedWidth(168)
        sidebar.setStyleSheet(
            f"background-color: {Palette.SURFACE_1}; border-right: 1px solid {Palette.BORDER_SUBTLE};"
        )
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(12, 16, 12, 16)
        sb_lay.setSpacing(8)

        sb_title = QLabel(tr("set_sec_title"))
        sb_title.setObjectName("SectionTitle")
        sb_lay.addWidget(sb_title)

        self.nav_list = QListWidget()
        self.nav_list.addItems([tr("set_nav_appearance"), tr("set_nav_shortcuts")])
        self.nav_list.setCurrentRow(0)
        self.nav_list.currentRowChanged.connect(self._on_nav_changed)
        sb_lay.addWidget(self.nav_list, 1)
        root.addWidget(sidebar)

        # Right content area
        right = QVBoxLayout()
        right.setContentsMargins(22, 18, 22, 16)
        right.setSpacing(12)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_appearance_page())
        self.stack.addWidget(self._build_shortcuts_page())
        right.addWidget(self.stack, 1)

        # Bottom action buttons
        div = QFrame()
        div.setObjectName("Divider")
        right.addWidget(div)

        foot = QHBoxLayout()
        btn_reset = QPushButton(tr("set_btn_reset"))
        btn_reset.setObjectName("SubtleBtn")
        btn_reset.clicked.connect(self._reset_default)
        foot.addWidget(btn_reset)
        foot.addStretch()

        btn_done = QPushButton(tr("set_btn_done"))
        btn_done.setObjectName("PrimaryBtn")
        btn_done.clicked.connect(self.accept)
        foot.addWidget(btn_done)
        right.addLayout(foot)

        root.addLayout(right, 1)
        self._sidebar = sidebar

    def _build_appearance_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        hdr = QLabel(tr("set_app_header"))
        hdr.setStyleSheet("font-size: 16px; font-weight: 600;")
        lay.addWidget(hdr)

        sub = QLabel(tr("set_app_sub"))
        sub.setObjectName("MutedLabel")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        # Language selector (Auto / English / Русский)
        lang_row = QHBoxLayout()
        lang_row.setSpacing(10)
        lang_lbl = QLabel(tr("set_lang_label"))
        lang_row.addWidget(lang_lbl, 1)

        self.cmb_lang = QComboBox()
        self.cmb_lang.addItem(tr("set_lang_auto"), "auto")
        self.cmb_lang.addItem(tr("set_lang_en"), "en")
        self.cmb_lang.addItem(tr("set_lang_ru"), "ru")
        idx = self.cmb_lang.findData(self._draft.language)
        self.cmb_lang.setCurrentIndex(idx if idx >= 0 else 0)
        self.cmb_lang.currentIndexChanged.connect(self._on_lang_changed)
        lang_row.addWidget(self.cmb_lang)
        lay.addLayout(lang_row)

        self.lbl_lang_hint = QLabel(tr("set_lang_restart_hint"))
        self.lbl_lang_hint.setObjectName("MutedLabel")
        self.lbl_lang_hint.hide()
        lay.addWidget(self.lbl_lang_hint)

        # Presets grid
        sec_p = QLabel(tr("set_sec_presets"))
        sec_p.setObjectName("SectionTitle")
        lay.addWidget(sec_p)

        pgrid = QGridLayout()
        pgrid.setSpacing(8)
        self._preset_buttons: dict[str, QPushButton] = {}
        for idx, (pname, pset) in enumerate(THEME_PRESETS.items()):
            btn = QPushButton(f"  {pname}")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(34)
            txt_c = "#161922" if pset.is_light else "#F1F3F7"
            btn.setStyleSheet(
                f"QPushButton {{"
                f"  background-color: {pset.canvas_bg};"
                f"  color: {txt_c};"
                f"  border: 2px solid {pset.accent if self._draft.preset == pname else pset.surface_bg};"
                f"  border-radius: 9px;"
                f"  text-align: left;"
                f"  padding-left: 10px;"
                f"  font-weight: 500;"
                f"}}"
                f"QPushButton:hover {{ border-color: {pset.accent}; }}"
            )
            btn.clicked.connect(lambda _=False, n=pname: self._apply_preset(n))
            pgrid.addWidget(btn, idx // 2, idx % 2)
            self._preset_buttons[pname] = btn
        lay.addLayout(pgrid)

        # Custom colors
        sec_c = QLabel(tr("set_sec_custom"))
        sec_c.setObjectName("SectionTitle")
        lay.addWidget(sec_c)

        self.row_canvas = _ColorRowWidget(tr("set_col_canvas"), self._draft.canvas_bg)
        self.row_canvas.colorChanged.connect(lambda c: self._set_custom("canvas_bg", c))
        lay.addWidget(self.row_canvas)

        self.row_surface = _ColorRowWidget(tr("set_col_surface"), self._draft.surface_bg)
        self.row_surface.colorChanged.connect(lambda c: self._set_custom("surface_bg", c))
        lay.addWidget(self.row_surface)

        self.row_accent = _ColorRowWidget(tr("set_col_accent"), self._draft.accent)
        self.row_accent.colorChanged.connect(lambda c: self._set_custom("accent", c))
        lay.addWidget(self.row_accent)

        self.row_grid = _ColorRowWidget(tr("set_col_grid"), self._draft.grid_color)
        self.row_grid.colorChanged.connect(lambda c: self._set_custom("grid_color", c))
        lay.addWidget(self.row_grid)

        # Panel glass opacity slider
        op_row = QHBoxLayout()
        op_row.addWidget(QLabel(tr("set_panel_opacity")))
        self.lbl_op = QLabel(f"{self._draft.panel_opacity}%")
        self.lbl_op.setObjectName("MutedLabel")
        op_row.addWidget(self.lbl_op)
        lay.addLayout(op_row)

        self.slider_op = QSlider(Qt.Orientation.Horizontal)
        self.slider_op.setRange(70, 100)
        self.slider_op.setValue(self._draft.panel_opacity)
        self.slider_op.valueChanged.connect(self._on_opacity_changed)
        lay.addWidget(self.slider_op)

        lay.addStretch()
        return page

    def _build_shortcuts_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        hdr = QLabel(tr("set_sc_header"))
        hdr.setStyleSheet("font-size: 16px; font-weight: 600;")
        lay.addWidget(hdr)

        rows = [
            ("V / H / Space", tr("set_sc_r1")),
            ("I", tr("set_sc_r2")),
            ("F / Ctrl+Alt+G", tr("set_sc_r3")),
            ("T", tr("set_sc_r4")),
            ("Ctrl+G / Ctrl+Shift+G", tr("set_sc_r5")),
            ("C / G", tr("set_sc_r6")),
            ("Tab", tr("set_sc_r7")),
            ("Ctrl+Shift+A / B", tr("set_sc_r8")),
            ("Ctrl+S / Ctrl+O / Ctrl+Z", tr("set_sc_r9")),
        ]
        html = "<table width='100%' cellspacing='6'>"
        for k, d in rows:
            html += f"<tr><td style='font-family:Consolas,monospace; font-weight:600;'>{k}</td><td style='padding-left:12px;'>{d}</td></tr>"
        html += "</table>"
        lbl = QLabel(html)
        lbl.setTextFormat(Qt.TextFormat.RichText)
        lbl.setWordWrap(True)
        lay.addWidget(lbl)
        lay.addStretch()
        return page

    def _on_nav_changed(self, row: int):
        self.stack.setCurrentIndex(max(0, row))

    def _on_lang_changed(self, _index: int):
        lang_val = self.cmb_lang.currentData() or "auto"
        self._draft.language = str(lang_val)
        init_language(self._draft.language)
        self.lbl_lang_hint.show()
        self._emit_update()

    def _apply_preset(self, name: str):
        preset = THEME_PRESETS[name]
        cur_lang = self._draft.language
        self._draft = ThemeSettings.from_dict(preset.to_dict())
        self._draft.language = cur_lang
        self._sync_controls()
        self._emit_update()

    def _set_custom(self, field_name: str, hex_val: str):
        setattr(self._draft, field_name, hex_val)
        self._draft.preset = "Custom"
        self._refresh_preset_borders()
        self._emit_update()

    def _on_opacity_changed(self, val: int):
        self._draft.panel_opacity = val
        self.lbl_op.setText(f"{val}%")
        self._emit_update()

    def _reset_default(self):
        self._apply_preset("Obsidian Studio")

    def _sync_controls(self):
        self.row_canvas.set_color(self._draft.canvas_bg)
        self.row_surface.set_color(self._draft.surface_bg)
        self.row_accent.set_color(self._draft.accent)
        self.row_grid.set_color(self._draft.grid_color)
        self.slider_op.blockSignals(True)
        self.slider_op.setValue(self._draft.panel_opacity)
        self.slider_op.blockSignals(False)
        self.lbl_op.setText(f"{self._draft.panel_opacity}%")
        self._refresh_preset_borders()

    def _refresh_preset_borders(self):
        for pname, btn in self._preset_buttons.items():
            pset = THEME_PRESETS[pname]
            txt_c = "#161922" if pset.is_light else "#F1F3F7"
            border_c = pset.accent if self._draft.preset == pname else pset.surface_bg
            btn.setStyleSheet(
                f"QPushButton {{"
                f"  background-color: {pset.canvas_bg};"
                f"  color: {txt_c};"
                f"  border: 2px solid {border_c};"
                f"  border-radius: 9px;"
                f"  text-align: left;"
                f"  padding-left: 10px;"
                f"  font-weight: 500;"
                f"}}"
                f"QPushButton:hover {{ border-color: {pset.accent}; }}"
            )

    def _emit_update(self):
        self.themeUpdated.emit(ThemeSettings.from_dict(self._draft.to_dict()))
        self._sidebar.setStyleSheet(
            f"background-color: {Palette.SURFACE_1}; border-right: 1px solid {Palette.BORDER_SUBTLE};"
        )
