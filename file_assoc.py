"""Rejestracja PDF Studio 1.0 (PDF Studio.exe) jako domyślnej aplikacji do plików .pdf w Windows (HKCU)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PROG_ID = "PDFStudio.PDF.1"


def register_pdf_association() -> tuple[bool, str]:
    """Rejestruje PDF Studio.exe w HKCU jako aplikację 'PDF Studio' dla plików .pdf."""
    if sys.platform != "win32":
        return False, "Rejestracja domyślnego programu jest obsługiwana tylko w Windows."

    import winreg

    base_dir = Path(__file__).resolve().parent
    launcher_exe = base_dir / "PDF Studio.exe"
    icon_ico = str(base_dir / "assets" / "pdf_studio.ico")

    if launcher_exe.exists():
        open_cmd = f'"{launcher_exe}" "%1"'
        icon_val = f'"{launcher_exe}",0'
    else:
        main_py = str(base_dir / "main.py")
        py_dir = Path(sys.executable).resolve().parent
        pyw = py_dir / "pythonw.exe"
        exe = str(pyw if pyw.exists() else Path(sys.executable).resolve())
        open_cmd = f'"{exe}" "{main_py}" "%1"'
        icon_val = f'"{icon_ico}",0'

    try:
        # 1. Definicja ProgID
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{PROG_ID}") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "Dokument PDF (PDF Studio)")
            winreg.SetValueEx(k, "FriendlyTypeName", 0, winreg.REG_SZ, "Dokument PDF")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{PROG_ID}\DefaultIcon") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, icon_val)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{PROG_ID}\shell\open") as k:
            winreg.SetValueEx(k, "FriendlyAppName", 0, winreg.REG_SZ, "PDF Studio")
            winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, icon_val)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{PROG_ID}\shell\open\command") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, open_cmd)

        # 2. Rejestracja Applications\PDF Studio.exe (używana przez menu 'Otwórz za pomocą' i Ustawienia Windows)
        app_key = r"Software\Classes\Applications\PDF Studio.exe"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, app_key) as k:
            winreg.SetValueEx(k, "FriendlyAppName", 0, winreg.REG_SZ, "PDF Studio")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{app_key}\DefaultIcon") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, icon_val)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{app_key}\SupportedTypes") as k:
            winreg.SetValueEx(k, ".pdf", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{app_key}\shell\open") as k:
            winreg.SetValueEx(k, "FriendlyAppName", 0, winreg.REG_SZ, "PDF Studio")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{app_key}\shell\open\command") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, open_cmd)

        # 3. Podpięcie pod .pdf
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\.pdf") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, PROG_ID)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\.pdf\OpenWithProgids") as k:
            winreg.SetValueEx(k, PROG_ID, 0, winreg.REG_NONE, b"")

        # 4. Capabilities + RegisteredApplications (oficjalna lista aplikacji domyślnych Windows 10/11)
        cap_path = r"Software\PDFStudio\Capabilities"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, cap_path) as k:
            winreg.SetValueEx(k, "ApplicationName", 0, winreg.REG_SZ, "PDF Studio")
            winreg.SetValueEx(k, "ApplicationDescription", 0, winreg.REG_SZ, "PDF Studio 1.0 - Czytnik i edytor PDF")
            winreg.SetValueEx(k, "ApplicationIcon", 0, winreg.REG_SZ, icon_val)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{cap_path}\FileAssociations") as k:
            winreg.SetValueEx(k, ".pdf", 0, winreg.REG_SZ, PROG_ID)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\RegisteredApplications") as k:
            winreg.SetValueEx(k, "PDF Studio", 0, winreg.REG_SZ, cap_path)

        # Powiadomienie Eksploratora Windows o zmianie skojarzeń
        try:
            import ctypes

            ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
        except Exception:
            pass

        return True, "Zarejestrowano PDF Studio (PDF Studio.exe) dla plików .pdf."
    except Exception as exc:
        return False, f"Błąd rejestracji: {exc}"


def open_windows_default_apps() -> None:
    """Otwiera systemowe Ustawienia -> Aplikacje domyślne, aby potwierdzić skojarzenie w Windows 11."""
    if sys.platform == "win32":
        try:
            os.startfile("ms-settings:defaultapps")
        except Exception:
            subprocess.Popen(["cmd", "/c", "start", "ms-settings:defaultapps"], shell=False)
