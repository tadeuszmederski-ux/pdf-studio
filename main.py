"""Punkt startowy aplikacji PDF Studio 1.0."""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app_paths import get_resource_dir
from main_window import APP_NAME, APP_VERSION, MainWindow


def main() -> int:
    # Ustawienie AppUserModelID w Windows, aby pasek zadań używał ikony PDF Studio 1.0
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PDFStudio.Desktop.1.0")
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("PDFStudio")

    base_dir = get_resource_dir()
    icon_ico = base_dir / "assets" / "pdf_studio.ico"
    icon_png = base_dir / "assets" / "pdf_studio.png"
    if icon_ico.exists():
        app.setWindowIcon(QIcon(str(icon_ico)))
    elif icon_png.exists():
        app.setWindowIcon(QIcon(str(icon_png)))

    initial_files = [arg for arg in sys.argv[1:] if os.path.exists(arg)]
    window = MainWindow(initial_files=initial_files)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
