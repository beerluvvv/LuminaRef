"""Internationalization (i18n) with automatic OS locale detection (RU for Russian-speaking users, EN for Europe / worldwide)."""

from __future__ import annotations

import locale
import os
from typing import Dict

from PyQt6.QtCore import QLocale

SUPPORTED_LANGUAGES = ("en", "ru")
_CURRENT_LANG: str = "en"


def detect_system_language() -> str:
    """Detect OS/system language: returns 'ru' for Russian-speaking locales, 'en' for Europe / worldwide."""
    # Optional explicit override via environment variable (useful for testing/CLI)
    env_override = os.environ.get("LUMINAREF_LANG", "").strip().lower()
    if env_override in SUPPORTED_LANGUAGES:
        return env_override

    # 1. Qt system locale (reliable on Windows, macOS, and Linux)
    try:
        sys_locale = QLocale.system()
        if sys_locale.language() == QLocale.Language.Russian:
            return "ru"
        ui_langs = sys_locale.uiLanguages()
        if ui_langs:
            first = ui_langs[0].lower().replace("_", "-")
            if first == "ru" or first.startswith("ru-"):
                return "ru"
            return "en"
        loc_name = sys_locale.name().lower().replace("_", "-")
        if loc_name == "ru" or loc_name.startswith("ru-"):
            return "ru"
    except Exception:
        pass

    # 2. Python locale / POSIX env fallback
    for env_key in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        val = os.environ.get(env_key, "").strip().lower()
        if val:
            if val.startswith("ru"):
                return "ru"
            return "en"

    try:
        loc_code = (locale.getlocale()[0] or "").lower()
        if loc_code.startswith("ru"):
            return "ru"
    except Exception:
        pass

    return "en"


def init_language(preference: str = "auto") -> str:
    """Initialize active language from user preference ('auto', 'en', or 'ru')."""
    global _CURRENT_LANG
    pref = (preference or "auto").strip().lower()
    if pref in SUPPORTED_LANGUAGES:
        _CURRENT_LANG = pref
    else:
        _CURRENT_LANG = detect_system_language()
    return _CURRENT_LANG


def get_language() -> str:
    return _CURRENT_LANG


def set_language(lang: str) -> str:
    return init_language(lang)


TRANSLATIONS: Dict[str, Dict[str, str]] = {
    # ------------------------------------------------------------------
    # Brand & Window
    # ------------------------------------------------------------------
    "window_subtitle": {
        "en": "Reference Studio",
        "ru": "Reference Studio",
    },
    "empty_hint_line1": {
        "en": "Drag & drop images from disk or directly from your browser (Pinterest, ArtStation, WebP)",
        "ru": "Перетащите изображения с диска или напрямую из браузера (Pinterest, ArtStation, WebP)",
    },
    "empty_hint_line2": {
        "en": "Press <b>Ctrl+V</b> to paste • <b>I</b> for Eyedropper • <b>F</b> to create a Frame",
        "ru": "Нажмите <b>Ctrl+V</b> для вставки • <b>I</b> для пипетки • <b>F</b> для создания фрейма",
    },

    # ------------------------------------------------------------------
    # Top Bar File Menu & Tooltips
    # ------------------------------------------------------------------
    "menu_new_board": {"en": "New Board\tCtrl+N", "ru": "Новая доска\tCtrl+N"},
    "menu_open_board": {"en": "Open (.lref)...\tCtrl+O", "ru": "Открыть (.lref)...\tCtrl+O"},
    "menu_save": {"en": "Save\tCtrl+S", "ru": "Сохранить\tCtrl+S"},
    "menu_save_as": {"en": "Save As...\tCtrl+Shift+S", "ru": "Сохранить как...\tCtrl+Shift+S"},
    "menu_add_images": {"en": "Add Images...", "ru": "Добавить изображения..."},
    "menu_export_img": {"en": "Export to PNG / JPEG...", "ru": "Экспорт в PNG / JPEG..."},
    "menu_shortcuts": {"en": "Keyboard Shortcuts...", "ru": "Горячие клавиши..."},

    "tip_select": {"en": "Select (V)", "ru": "Выделение (V)"},
    "tip_hand": {"en": "Hand / Pan (H or Space)", "ru": "Рука / Перемещение (H или Space)"},
    "tip_eyedropper": {"en": "Eyedropper & Palette (I)", "ru": "Пипетка с палитрой (I)"},
    "tip_frame": {"en": "Create Frame (F)", "ru": "Создать Фрейм (F)"},
    "tip_text": {"en": "Add Text Note (T)", "ru": "Добавить заметку (T)"},
    "tip_import": {"en": "Import images from disk", "ru": "Импорт изображений с диска"},
    "tip_arrange": {"en": "Arrange references", "ru": "Упорядочить референсы"},
    "tip_save": {"en": "Save board (Ctrl+S)", "ru": "Сохранить доску (Ctrl+S)"},
    "tip_pin": {"en": "Always on Top (Ctrl+Shift+A)", "ru": "Поверх всех окон (Ctrl+Shift+A)"},
    "tip_frameless": {"en": "Frameless overlay mode (Ctrl+Shift+B)", "ru": "Безрамочный режим оверлея (Ctrl+Shift+B)"},
    "tip_settings": {"en": "Settings & Appearance (Ctrl+,)", "ru": "Настройки и внешний вид (Ctrl+,)"},
    "tip_drawer": {"en": "Show/hide side panel (Tab)", "ru": "Показать/скрыть боковую панель (Tab)"},
    "tip_close": {"en": "Close window", "ru": "Закрыть окно"},

    # Arrange / Normalize Menu
    "arr_optimal": {"en": "Optimal Layout", "ru": "Оптимальная раскладка"},
    "arr_horizontal": {"en": "Row (Horizontal)", "ru": "В ряд (Горизонтально)"},
    "arr_vertical": {"en": "Column (Vertical)", "ru": "В столбец (Вертикально)"},
    "arr_grid": {"en": "Grid", "ru": "Сетка (Grid)"},
    "norm_height": {"en": "Normalize Height", "ru": "Нормализовать высоту"},
    "norm_width": {"en": "Normalize Width", "ru": "Нормализовать ширину"},
    "norm_size": {"en": "Normalize Area", "ru": "Нормализовать площадь"},

    # Bottom HUD
    "tip_zoom": {"en": "Reset zoom 100% (1) • Shift+1 — Fit all", "ru": "Сбросить масштаб 100% (1) • Shift+1 — показать всё"},
    "btn_fit": {"en": "Fit", "ru": "Fit"},
    "tip_fit": {"en": "Fit entire board to screen (Shift+1)", "ru": "Вписать всю доску в экран (Shift+1)"},
    "tip_grid": {"en": "Show / hide dot grid", "ru": "Показать / скрыть точечную сетку"},
    "hud_items_suffix": {"en": "items", "ru": "эл."},

    # Window Toasts & Dialogs
    "toast_pin_on": {"en": "Always on Top: ON", "ru": "Поверх всех окон: ВКЛ"},
    "toast_pin_off": {"en": "Always on Top: OFF", "ru": "Поверх всех окон: ВЫКЛ"},
    "toast_frameless_on": {
        "en": "Frameless mode (drag top bar to move)",
        "ru": "Безрамочный режим (тяните за верхнюю панель)",
    },
    "toast_color_copied": {
        "en": "Copied: {txt} (added to mini-palette)",
        "ru": "Скопировано: {txt} (добавлено в мини-палитру)",
    },
    "dlg_rename_frame_title": {"en": "Rename Frame", "ru": "Переименовать фрейм"},
    "dlg_rename_frame_label": {"en": "Frame name:", "ru": "Название фрейма:"},
    "dlg_new_board_title": {"en": "New Board", "ru": "Новая доска"},
    "dlg_new_board_msg": {
        "en": "Clear the current board and create a new one?",
        "ru": "Очистить текущую доску и создать новую?",
    },
    "dlg_import_title": {"en": "Add References", "ru": "Добавить референсы"},
    "dlg_save_title": {"en": "Save LuminaRef Project", "ru": "Сохранить проект LuminaRef"},
    "dlg_open_title": {"en": "Open LuminaRef Project", "ru": "Открыть проект LuminaRef"},
    "toast_saved": {"en": "Saved: {name}", "ru": "Сохранено: {name}"},
    "toast_save_error": {"en": "Save error: {err}", "ru": "Ошибка сохранения: {err}"},
    "toast_opened": {"en": "Opened: {name}", "ru": "Открыто: {name}"},
    "toast_open_error": {"en": "Open error: {err}", "ru": "Ошибка открытия: {err}"},
    "dlg_unsaved_title": {"en": "Unsaved Changes", "ru": "Несохранённые изменения"},
    "dlg_unsaved_msg": {"en": "Save changes before exiting?", "ru": "Сохранить изменения перед выходом?"},
    "btn_yes": {"en": "Yes", "ru": "Да"},
    "btn_no": {"en": "No", "ru": "Нет"},
    "btn_cancel": {"en": "Cancel", "ru": "Отмена"},
    "btn_delete": {"en": "Delete", "ru": "Удалить"},

    # ------------------------------------------------------------------
    # Studio Drawer Tabs & Panels
    # ------------------------------------------------------------------
    "tab_boards": {"en": "Boards", "ru": "Доски"},
    "tab_palette": {"en": "Palette", "ru": "Палитра"},
    "tab_properties": {"en": "Properties", "ru": "Свойства"},

    # Layers / Boards Panel
    "sec_boards_hierarchy": {"en": "BOARDS & HIERARCHY", "ru": "ДОСКИ И ИЕРАРХИЯ"},
    "tip_create_board": {"en": "Create new board", "ru": "Создать новую доску"},
    "tip_create_frame": {
        "en": "Create frame (F) or wrap selection (Ctrl+Alt+G)",
        "ru": "Создать фрейм (F) или обернуть выделение (Ctrl+Alt+G)",
    },
    "tip_group_selected": {"en": "Group selected items (Ctrl+G)", "ru": "Сгруппировать выделенные (Ctrl+G)"},
    "btn_new_board": {"en": "+ New Board", "ru": "+ Новая доска"},
    "tip_new_board_btn": {
        "en": "Create a new board (empty workspace)",
        "ru": "Создать новую доску (новое пустое пространство)",
    },
    "tip_board_up": {"en": "Move board up", "ru": "Поднять доску выше"},
    "tip_board_down": {"en": "Move board down", "ru": "Опустить доску ниже"},
    "tip_board_del": {"en": "Delete active board (except Main)", "ru": "Удалить активную доску (кроме Основной)"},

    "dlg_create_board_title": {"en": "Create New Board", "ru": "Создать новую доску"},
    "dlg_create_board_label": {"en": "New board name:", "ru": "Название новой доски:"},
    "default_board_name": {"en": "Board", "ru": "Доска"},
    "default_board_numbered": {"en": "Board {n}", "ru": "Доска {n}"},
    "default_frame_numbered": {"en": "Frame {n}", "ru": "Фрейм {n}"},
    "default_group_numbered": {"en": "Group {n}", "ru": "Группа {n}"},
    "default_palette_title": {"en": "Palette", "ru": "Палитра"},
    "default_note_placeholder": {"en": "Note...", "ru": "Заметка..."},
    "default_note_name": {"en": "Note", "ru": "Заметка"},

    "toast_board_created": {
        "en": "Created and opened board “{name}”",
        "ru": "Создана и открыта доска «{name}»",
    },
    "toast_drag_frame": {
        "en": "Drag on canvas to draw a frame",
        "ru": "Протяните на холсте, чтобы нарисовать фрейм",
    },
    "toast_select_first": {
        "en": "Select items on the canvas first",
        "ru": "Сначала выберите элементы на холсте",
    },
    "toast_moved_to_board": {
        "en": "Moved to “{name}”",
        "ru": "Перенесено на «{name}»",
    },
    "toast_main_board_undeletable": {
        "en": "The main board cannot be deleted",
        "ru": "Основную доску нельзя удалить",
    },
    "dlg_del_board_title": {"en": "Delete Board", "ru": "Удаление доски"},
    "dlg_del_board_msg": {
        "en": "Are you sure you want to permanently delete board “{name}”?",
        "ru": "Вы точно хотите удалить доску «{name}» безвозвратно?",
    },
    "dlg_del_board_info": {
        "en": "All items on this board ({count}) will also be permanently deleted.",
        "ru": "Все элементы на этой доске ({count} шт.) также будут удалены без возможности восстановления.",
    },
    "toast_board_deleted": {"en": "Board “{name}” deleted", "ru": "Доска «{name}» удалена"},
    "tree_empty": {"en": " (empty)", "ru": " (пусто)"},
    "tree_active": {"en": "  ·  active", "ru": "  ·  открыта"},
    "dlg_rename_board_title": {"en": "Rename Board", "ru": "Переименовать доску"},
    "dlg_rename_group_title": {"en": "Rename Group", "ru": "Переименовать группу"},
    "dlg_name_label": {"en": "Name:", "ru": "Название:"},

    "ctx_open_board": {"en": "Open this board", "ru": "Открыть эту доску"},
    "ctx_unlock": {"en": "Unlock", "ru": "Разблокировать"},
    "ctx_lock": {"en": "Lock", "ru": "Заблокировать"},
    "ctx_rename_board": {"en": "Rename board...", "ru": "Переименовать доску..."},
    "ctx_delete_board": {"en": "Delete board...", "ru": "Удалить доску..."},
    "ctx_goto_item": {"en": "Jump to item", "ru": "Перейти к элементу"},
    "ctx_rename_frame": {"en": "Rename frame...", "ru": "Переименовать фрейм..."},
    "ctx_delete": {"en": "Delete", "ru": "Удалить"},
    "ctx_rename_group": {"en": "Rename group...", "ru": "Переименовать группу..."},
    "ctx_ungroup": {"en": "Ungroup", "ru": "Разгруппировать"},

    # Palette Dock Panel
    "sec_eyedropper_palette": {"en": "EYEDROPPER & PALETTE", "ru": "ПИПЕТКА И ПАЛИТРА"},
    "btn_eyedropper": {"en": "Eyedropper (I)", "ru": "Пипетка (I)"},
    "tip_copy_hex": {"en": "Click to copy HEX", "ru": "Нажмите, чтобы скопировать HEX"},
    "tip_copy_rgb": {"en": "Click to copy RGB", "ru": "Нажмите, чтобы скопировать RGB"},
    "chk_copy_rgb": {"en": "Copy as RGB on eyedropper click", "ru": "Копировать в RGB при клике пипеткой"},
    "sec_collected_palette": {"en": "COLLECTED MINI-PALETTE", "ru": "СОБРАННАЯ МИНИ-ПАЛИТРА"},
    "tip_clear_palette": {"en": "Clear collected palette", "ru": "Очистить собранную палитру"},
    "tip_swatch_list": {
        "en": "Click — copy HEX • Right-click — RGB / delete",
        "ru": "Клик — копировать HEX • Правый клик — RGB / удалить",
    },
    "btn_place_palette": {"en": "Place palette near reference", "ru": "Поместить палитру рядом с рефом"},
    "btn_auto_palette": {"en": "Auto-palette from selected image", "ru": "Авто-палитра из выбранного фото"},
    "tip_auto_palette": {
        "en": "Automatically extract 6 dominant colors from the selected reference",
        "ru": "Автоматически извлечь 6 главных цветов из выделенного референса",
    },
    "ctx_copy_hex": {"en": "Copy HEX", "ru": "Копировать HEX"},
    "ctx_copy_rgb": {"en": "Copy RGB", "ru": "Копировать RGB"},
    "ctx_remove_swatch": {"en": "Remove from palette", "ru": "Удалить из палитры"},

    # Properties Inspector Panel
    "lbl_nothing_selected": {"en": "Nothing selected", "ru": "Ничего не выбрано"},
    "lbl_selected_one": {"en": "Selected: {name}", "ru": "Выбрано: {name}"},
    "lbl_selected_many": {"en": "Selected items: {count}", "ru": "Выбрано элементов: {count}"},
    "sec_opacity": {"en": "OPACITY", "ru": "ПРОЗРАЧНОСТЬ"},
    "sec_image": {"en": "IMAGE", "ru": "ИЗОБРАЖЕНИЕ"},
    "btn_grayscale": {"en": "B&W (G)", "ru": "Ч/Б (G)"},
    "btn_crop": {"en": "Crop (C)", "ru": "Обрезка (C)"},
    "btn_flip_h": {"en": "Flip H", "ru": "Отр. Гориз."},
    "btn_flip_v": {"en": "Flip V", "ru": "Отр. Верт."},
    "chk_smooth": {"en": "Smoothing (disable for Pixel Art)", "ru": "Сглаживание (выкл. для Pixel Art)"},
    "btn_reset_transform": {
        "en": "Reset scale / rotation / crop",
        "ru": "Сбросить масштаб / поворот / обрезку",
    },
    "sec_text_note": {"en": "TEXT NOTE", "ru": "ТЕКСТОВАЯ ЗАМЕТКА"},
    "lbl_font_size": {"en": "Font size", "ru": "Размер шрифта"},
    "chk_note_bg": {"en": "Show card background", "ru": "Показывать фон карточки"},
    "sec_frame": {"en": "FRAME", "ru": "ФРЕЙМ"},
    "ph_frame_title": {"en": "Frame name...", "ru": "Название фрейма..."},
    "sec_arrange_normalize": {"en": "ARRANGE & NORMALIZE", "ru": "УПОРЯДОЧИТЬ И НОРМАЛИЗОВАТЬ"},
    "btn_arr_optimal": {"en": "Optimal", "ru": "Оптимально"},
    "btn_arr_grid": {"en": "Grid", "ru": "Сетка"},
    "btn_arr_row": {"en": "Row", "ru": "В ряд"},
    "btn_arr_col": {"en": "Column", "ru": "В столбец"},
    "btn_norm_h": {"en": "= Height", "ru": "= Выс."},
    "btn_norm_w": {"en": "= Width", "ru": "= Шир."},
    "btn_norm_s": {"en": "= Area", "ru": "= Площ."},

    # ------------------------------------------------------------------
    # Scene & View Toasts & Context Menu
    # ------------------------------------------------------------------
    "toast_need_2_group": {
        "en": "Select at least 2 items to group",
        "ru": "Выберите минимум 2 элемента для группировки",
    },
    "toast_group_created": {
        "en": "Created {name} ({count} items)",
        "ru": "Создана {name} ({count} эл.)",
    },
    "toast_group_ungrouped": {"en": "Group ungrouped", "ru": "Группа расформирована"},
    "toast_copied": {"en": "Copied: {text}", "ru": "Скопировано: {text}"},
    "toast_need_2_arrange": {
        "en": "Need at least 2 items to arrange",
        "ru": "Нужно минимум 2 элемента для выравнивания",
    },
    "toast_arranged": {"en": "References arranged", "ru": "Референсы упорядочены"},
    "toast_need_2_norm": {
        "en": "Select at least 2 images to normalize",
        "ru": "Выберите минимум 2 изображения для нормализации",
    },
    "toast_normalized": {"en": "Size normalized ({mode})", "ru": "Размер нормализован ({mode})"},
    "toast_group_edit_mode": {
        "en": "Editing inside group (click outside to exit)",
        "ru": "Режим редактирования внутри группы (клик снаружи — выход)",
    },
    "toast_clipboard_empty": {
        "en": "Clipboard contains no image or link",
        "ru": "Буфер обмена не содержит изображения или ссылки",
    },
    "toast_img_load_failed": {
        "en": "Failed to load image: {err}",
        "ru": "Не удалось загрузить изображение: {err}",
    },
    "toast_img_added": {"en": "Added: {name}{fmt}", "ru": "Добавлено: {name}{fmt}"},
    "toast_pick_color_first": {
        "en": "Pick at least one color with the Eyedropper (I) first",
        "ru": "Сначала выберите хотя бы один цвет пипеткой (I)",
    },
    "toast_palette_added": {"en": "Mini-palette added to canvas", "ru": "Мини-палитра добавлена на холст"},
    "toast_select_img_palette": {
        "en": "Select an image to extract its palette",
        "ru": "Выберите изображение для извлечения палитры",
    },
    "toast_color_analysis_err": {"en": "Color analysis error: {err}", "ru": "Ошибка анализа цветов: {err}"},
    "toast_crop_mode": {
        "en": "Crop mode: Enter to apply, Esc to cancel",
        "ru": "Режим обрезки: Enter — применить, Esc — отмена",
    },
    "toast_all_hex_copied": {"en": "All HEX codes copied", "ru": "Все HEX-коды скопированы"},
    "err_pin_not_found": {
        "en": "Image not found at this link (make sure the pin is public)",
        "ru": "Не найдена картинка по этой ссылке (проверьте, что пин открыт)",
    },

    # Canvas Context Menu
    "vctx_paste": {"en": "Paste from Clipboard\tCtrl+V", "ru": "Вставить из буфера\tCtrl+V"},
    "vctx_add_note": {"en": "Add Text Note\tT", "ru": "Добавить заметку\tT"},
    "vctx_eyedropper": {"en": "Eyedropper (Color Picker)\tI", "ru": "Пипетка (Color Picker)\tI"},
    "vctx_extract_palette": {
        "en": "Extract Mini-Palette from Reference",
        "ru": "Собрать мини-палитру из референса",
    },
    "vctx_crop": {"en": "Crop\tC", "ru": "Обрезать (Crop)\tC"},
    "vctx_grayscale": {"en": "Grayscale\tG", "ru": "Чёрно-белый (Grayscale)\tG"},
    "vctx_flip_h": {"en": "Flip Horizontal\tAlt+H", "ru": "Отразить по горизонтали\tAlt+H"},
    "vctx_flip_v": {"en": "Flip Vertical\tAlt+V", "ru": "Отразить по вертикали\tAlt+V"},
    "vctx_reset_transform": {
        "en": "Reset Transform & Crop",
        "ru": "Сбросить трансформации и обрезку",
    },
    "vctx_toggle_orient": {"en": "Toggle Palette Orientation", "ru": "Переключить ориентацию палитры"},
    "vctx_copy_all_hex": {"en": "Copy All HEX Codes", "ru": "Копировать все HEX коды"},
    "vctx_rename_frame": {"en": "Rename Frame...", "ru": "Переименовать фрейм..."},
    "vctx_frame_color": {"en": "Frame Color", "ru": "Цвет фрейма"},
    "vctx_group": {"en": "Group\tCtrl+G", "ru": "Сгруппировать\tCtrl+G"},
    "vctx_ungroup": {"en": "Ungroup\tCtrl+Shift+G", "ru": "Разгруппировать\tCtrl+Shift+G"},
    "vctx_wrap_frame": {"en": "Wrap in Frame\tCtrl+Alt+G", "ru": "Обернуть во фрейм\tCtrl+Alt+G"},
    "vctx_move_board": {"en": "Move to Board", "ru": "Переместить на доску"},
    "vctx_z_order": {"en": "Order (Z-Order)", "ru": "Порядок (Z-Order)"},
    "vctx_z_front": {"en": "Bring to Front\tCtrl+]", "ru": "На передний план\tCtrl+]"},
    "vctx_z_up": {"en": "Bring Forward\t]", "ru": "Выше\t]"},
    "vctx_z_down": {"en": "Send Backward\t[", "ru": "Ниже\t["},
    "vctx_z_back": {"en": "Send to Back\tCtrl+[", "ru": "На задний план\tCtrl+["},
    "vctx_arrange": {"en": "Arrange", "ru": "Упорядочить (Arrange)"},
    "vctx_normalize": {"en": "Normalize Size", "ru": "Нормализовать размер"},
    "vctx_norm_h": {"en": "By Height", "ru": "По высоте"},
    "vctx_norm_w": {"en": "By Width", "ru": "По ширине"},
    "vctx_norm_s": {"en": "By Area", "ru": "По площади"},
    "vctx_fit_all": {"en": "Fit All\tShift+1", "ru": "Показать всё\tShift+1"},
    "vctx_export": {"en": "Export to PNG/JPEG...", "ru": "Экспорт в PNG/JPEG..."},
    "vctx_delete": {"en": "Delete\tDel", "ru": "Удалить\tDel"},

    # ------------------------------------------------------------------
    # Dialogs: Export, Shortcuts, Settings
    # ------------------------------------------------------------------
    "exp_title": {"en": "Export Board", "ru": "Экспорт доски"},
    "exp_header": {"en": "Export Reference Board", "ru": "Экспорт референс-доски"},
    "exp_scope_all": {"en": "Entire Board", "ru": "Вся доска"},
    "exp_scope_sel": {"en": "Selection Only", "ru": "Только выделенные"},
    "exp_scope_lbl": {"en": "Area:", "ru": "Область:"},
    "exp_scale_1x": {"en": "1x (Standard)", "ru": "1x (Стандарт)"},
    "exp_scale_2x": {"en": "2x (Retina / Crisp)", "ru": "2x (Retina / Чёткий)"},
    "exp_scale_3x": {"en": "3x (High)", "ru": "3x (Высокий)"},
    "exp_scale_lbl": {"en": "Scale:", "ru": "Масштаб:"},
    "exp_transparent": {"en": "Transparent background (PNG only)", "ru": "Прозрачный фон (только PNG)"},
    "exp_btn_go": {"en": "Export...", "ru": "Экспортировать..."},
    "exp_save_title": {"en": "Save Image", "ru": "Сохранить изображение"},
    "toast_exported": {"en": "Board exported", "ru": "Доска экспортирована"},
    "toast_export_empty": {"en": "No items to export", "ru": "Нет элементов для экспорта"},

    "sc_title": {"en": "Keyboard Shortcuts — LuminaRef", "ru": "Горячие клавиши — LuminaRef"},
    "sc_header": {"en": "Controls & Keyboard Shortcuts", "ru": "Управление и горячие клавиши"},
    "sc_btn_ok": {"en": "Got it", "ru": "Понятно"},
    "sc_r1_k": {"en": "V / H", "ru": "V / H"},
    "sc_r1_d": {"en": "Select / Hand (Pan)", "ru": "Выделение / Рука (Панорамирование)"},
    "sc_r2_k": {"en": "Space + LMB / MMB", "ru": "Space + ЛКМ / СКМ"},
    "sc_r2_d": {"en": "Pan across the infinite canvas", "ru": "Перемещение по бесконечному холсту"},
    "sc_r3_k": {"en": "Mouse Wheel / 1 / Shift+1", "ru": "Колесо мыши / 1 / Shift+1"},
    "sc_r3_d": {"en": "Zoom / Reset 100% / Fit All", "ru": "Зум / Сброс 100% / Показать всё"},
    "sc_r4_d": {"en": "Eyedropper (Color Picker with loupe & HEX/RGB)", "ru": "Пипетка (Color Picker с лупой и HEX/RGB)"},
    "sc_r5_d": {"en": "Draw Frame (group references by topic)", "ru": "Нарисовать Фрейм (группировка по темам)"},
    "sc_r6_d": {"en": "Add text note", "ru": "Добавить текстовую заметку"},
    "sc_r7_d": {"en": "Group / Ungroup", "ru": "Сгруппировать / Разгруппировать"},
    "sc_r8_d": {"en": "Wrap selection in a Frame", "ru": "Обернуть выделенное во Фрейм"},
    "sc_r9_d": {"en": "Crop selected image", "ru": "Обрезка (Crop) выбранного изображения"},
    "sc_r10_d": {"en": "Grayscale mode", "ru": "Чёрно-белый режим (Grayscale)"},
    "sc_r11_d": {"en": "Flip horizontal / vertical", "ru": "Отразить по горизонтали / вертикали"},
    "sc_r12_k": {"en": "[ / ] & Ctrl+[ / Ctrl+]", "ru": "[ / ] и Ctrl+[ / Ctrl+]"},
    "sc_r12_d": {"en": "Stacking order (Z-Order)", "ru": "Порядок наложения (Z-Order)"},
    "sc_r13_d": {
        "en": "Paste from clipboard or browser (Pinterest, ArtStation, WebP)",
        "ru": "Вставка из буфера или браузера (Pinterest, ArtStation, WebP)",
    },
    "sc_r14_d": {"en": "Show / hide side panel (clean canvas)", "ru": "Скрыть / показать боковую панель (чистый холст)"},
    "sc_r15_d": {"en": "Always on Top", "ru": "Поверх всех окон (Always on Top)"},
    "sc_r16_d": {"en": "Frameless minimalist overlay mode", "ru": "Безрамочный минималистичный режим"},
    "sc_r17_d": {"en": "Save (.lref) / Open / Undo", "ru": "Сохранить (.lref) / Открыть / Отменить"},
    "sc_r18_k": {"en": "Alt+F1 or RMB", "ru": "Alt+F1 или ПКМ"},
    "sc_r18_d": {"en": "Context command menu", "ru": "Контекстное меню команд"},

    "dlg_pick_color": {"en": "Choose Color", "ru": "Выберите цвет"},
    "set_title": {"en": "Settings — LuminaRef", "ru": "Настройки — LuminaRef"},
    "set_sec_title": {"en": "SETTINGS", "ru": "НАСТРОЙКИ"},
    "set_nav_appearance": {"en": "Appearance", "ru": "Внешний вид"},
    "set_nav_shortcuts": {"en": "Shortcuts", "ru": "Горячие клавиши"},
    "set_btn_reset": {"en": "Reset to Default", "ru": "Сбросить по умолчанию"},
    "set_btn_done": {"en": "Done", "ru": "Готово"},
    "set_app_header": {"en": "Appearance", "ru": "Внешний вид"},
    "set_app_sub": {
        "en": "Choose a preset theme or customize canvas, panel, accent colors, and language.",
        "ru": "Выберите готовый стиль или настройте цвета холста, панелей, акцента и язык интерфейса.",
    },
    "set_sec_lang": {"en": "LANGUAGE", "ru": "ЯЗЫК ИНТЕРФЕЙСА"},
    "set_lang_label": {"en": "Interface language", "ru": "Язык приложения"},
    "set_lang_auto": {"en": "Auto (System)", "ru": "Авто (по системе)"},
    "set_lang_en": {"en": "English", "ru": "English"},
    "set_lang_ru": {"en": "Русский", "ru": "Русский"},
    "set_lang_restart_hint": {
        "en": "Language will fully apply on next launch.",
        "ru": "Язык полностью применится при следующем запуске.",
    },
    "set_sec_presets": {"en": "PRESET THEMES", "ru": "ГОТОВЫЕ ТЕМЫ"},
    "set_sec_custom": {"en": "CUSTOM COLORS", "ru": "СВОИ ЦВЕТА"},
    "set_col_canvas": {"en": "Canvas background", "ru": "Фон холста"},
    "set_col_surface": {"en": "Panels & menus background", "ru": "Цвет панелей и меню"},
    "set_col_accent": {"en": "Accent color (selection, buttons)", "ru": "Акцентный цвет (выделение, кнопки)"},
    "set_col_grid": {"en": "Dot grid color", "ru": "Цвет точек сетки"},
    "set_panel_opacity": {"en": "Panel opacity", "ru": "Непрозрачность панелей"},
    "set_sc_header": {"en": "Keyboard Shortcuts", "ru": "Горячие клавиши"},
    "set_sc_r1": {"en": "Select / Hand / Pan", "ru": "Выделение / Рука / Панорамирование"},
    "set_sc_r2": {"en": "Eyedropper (Color Picker with loupe & HEX/RGB)", "ru": "Пипетка (Color Picker с лупой и HEX/RGB)"},
    "set_sc_r3": {"en": "Create Frame / Wrap in Frame", "ru": "Создать Фрейм / Обернуть во Фрейм"},
    "set_sc_r4": {"en": "Add text note", "ru": "Добавить текстовую заметку"},
    "set_sc_r5": {"en": "Group / Ungroup", "ru": "Сгруппировать / Разгруппировать"},
    "set_sc_r6": {"en": "Crop / Grayscale mode", "ru": "Обрезка (Crop) / Чёрно-белый режим"},
    "set_sc_r7": {"en": "Smoothly hide / show side panel", "ru": "Плавно скрыть / показать боковую панель"},
    "set_sc_r8": {"en": "Always on Top / Frameless mode", "ru": "Поверх всех окон / Безрамочный режим"},
    "set_sc_r9": {"en": "Save / Open / Undo", "ru": "Сохранить / Открыть / Отменить"},
}


def tr(key: str, **kwargs) -> str:
    """Translate key to active language ('en' or 'ru') with optional format kwargs."""
    entry = TRANSLATIONS.get(key)
    if entry is None:
        return key
    text = entry.get(_CURRENT_LANG) or entry.get("en") or key
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text
