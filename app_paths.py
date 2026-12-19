"""Pomocnicze funkcje ścieżek działające zarówno w trybie źródłowym, jak i po spakowaniu przez PyInstaller."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    """Zwraca True, jeśli aplikacja działa jako skompilowany plik .exe (PyInstaller)."""
    return bool(getattr(sys, "frozen", False))


def get_resource_dir() -> Path:
    """Katalog z zasobami tylko do odczytu (np. assets/pdf_studio.ico)."""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_app_dir() -> Path:
    """Katalog główny aplikacji (obok PDF Studio.exe lub obok main.py)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_data_dir() -> Path:
    """Katalog zapisywalny na ustawienia, historię plików i podpisy."""
    app_dir = get_app_dir()
    try:
        test_file = app_dir / ".write_test"
        test_file.write_text("ok", encoding="utf-8")
        test_file.unlink(missing_ok=True)
        return app_dir
    except Exception:
        fallback = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PDFStudio"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback
