"""LuminaRef — Simple & Premium Reference Board Application (Python + PyQt6)."""

from __future__ import annotations

import os
import sys

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from auraref import __app_name__
from auraref.i18n import init_language
from auraref.theme import apply_app_theme, load_theme_settings
from auraref.ui.main_window import MainWindow


def _resource_path(relative: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative)


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setStyle("Fusion")

    icon_path = _resource_path(os.path.join("assets", "luminaref.ico"))
    if os.path.isfile(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    saved_theme = load_theme_settings()
    init_language(saved_theme.language)
    apply_app_theme(app, saved_theme, save=False)

    open_file = sys.argv[1] if len(sys.argv) > 1 else None
    window = MainWindow(open_file=open_file)
    window._refresh_theme_icons()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
