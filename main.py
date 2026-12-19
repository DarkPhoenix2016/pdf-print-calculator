"""Application entry point for PDF Print Calculator."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from app import APP_NAME, APP_VERSION
from app.ui import icons
from app.ui.main_window import MainWindow
from app.ui.styles import APP_STYLESHEET, build_light_palette


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")
    app.setPalette(build_light_palette())
    app.setStyleSheet(APP_STYLESHEET)
    app.setWindowIcon(icons.icon_printer("#2563eb", 32))

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
