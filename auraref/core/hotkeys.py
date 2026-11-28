"""Layout-independent keyboard key normalization (EN QWERTY & RU ЙЦУКЕН on Windows/macOS/Linux)."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeyEvent

RU_TO_QT_KEY = {
    "ф": Qt.Key.Key_A,
    "и": Qt.Key.Key_B,
    "с": Qt.Key.Key_C,
    "в": Qt.Key.Key_D,
    "у": Qt.Key.Key_E,
    "а": Qt.Key.Key_F,
    "п": Qt.Key.Key_G,
    "р": Qt.Key.Key_H,
    "ш": Qt.Key.Key_I,
    "о": Qt.Key.Key_J,
    "л": Qt.Key.Key_K,
    "д": Qt.Key.Key_L,
    "ь": Qt.Key.Key_M,
    "т": Qt.Key.Key_N,
    "щ": Qt.Key.Key_O,
    "з": Qt.Key.Key_P,
    "й": Qt.Key.Key_Q,
    "к": Qt.Key.Key_R,
    "ы": Qt.Key.Key_S,
    "е": Qt.Key.Key_T,
    "г": Qt.Key.Key_U,
    "м": Qt.Key.Key_V,
    "ц": Qt.Key.Key_W,
    "ч": Qt.Key.Key_X,
    "н": Qt.Key.Key_Y,
    "я": Qt.Key.Key_Z,
    "х": Qt.Key.Key_BracketLeft,
    "ъ": Qt.Key.Key_BracketRight,
    "б": Qt.Key.Key_Comma,
    "ю": Qt.Key.Key_Period,
    "ё": Qt.Key.Key_QuoteLeft,
}


def normalize_key_event(event: QKeyEvent) -> int:
    """Return canonical Latin Qt.Key regardless of active OS keyboard layout (EN/RU)."""
    # 1. Windows physical virtual-key code (100% reliable on Windows even with Ctrl/Alt/Shift!)
    vk = event.nativeVirtualKey()
    if 0x41 <= vk <= 0x5A:  # VK_A .. VK_Z
        return vk
    if 0x30 <= vk <= 0x39:  # VK_0 .. VK_9
        return vk
    if vk == 0xDB:  # [ / х
        return int(Qt.Key.Key_BracketLeft)
    if vk == 0xDD:  # ] / ъ
        return int(Qt.Key.Key_BracketRight)
    if vk == 0xBC:  # , / б
        return int(Qt.Key.Key_Comma)
    if vk == 0xBE:  # . / ю
        return int(Qt.Key.Key_Period)
    if vk == 0xBB:  # = / +
        return int(Qt.Key.Key_Equal)
    if vk == 0xBD:  # - / _
        return int(Qt.Key.Key_Minus)

    # 2. Check Qt key code directly if it is a Cyrillic Unicode codepoint (works even with Ctrl!)
    key = event.key()
    if 0x0400 <= key <= 0x04FF:
        ch = chr(key).lower()
        if ch in RU_TO_QT_KEY:
            return int(RU_TO_QT_KEY[ch])

    # 3. Fallback to event text character
    txt = event.text().lower()
    if txt in RU_TO_QT_KEY:
        return int(RU_TO_QT_KEY[txt])

    return int(key)
