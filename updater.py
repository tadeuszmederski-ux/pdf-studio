"""Moduł automatycznej aktualizacji PDF Studio z GitHub Releases."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

from PySide6.QtCore import QThread, Signal

from app_paths import get_app_dir, is_frozen

GITHUB_REPO = "tadeuszmederski-ux/pdf-studio"
GITHUB_LATEST_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
GITHUB_RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases"
USER_AGENT = "PDF-Studio-Updater/1.0"


def parse_version(version_str: str) -> Tuple[int, ...]:
    """Konwertuje np. 'v1.2.3' lub '1.0' na krotkę liczb (1, 2, 3)."""
    nums = [int(x) for x in re.findall(r"\d+", version_str or "")]
    return tuple(nums) if nums else (0,)


def is_newer_version(remote_ver: str, local_ver: str) -> bool:
    """Zwraca True, jeśli remote_ver jest nowsza od local_ver."""
    r = list(parse_version(remote_ver))
    l = list(parse_version(local_ver))
    max_len = max(len(r), len(l))
    r.extend([0] * (max_len - len(r)))
    l.extend([0] * (max_len - len(l)))
    return tuple(r) > tuple(l)


@dataclass
class ReleaseInfo:
    version: str
    tag_name: str
    notes: str
    html_url: str
    asset_name: Optional[str]
    asset_url: Optional[str]
    asset_size: int = 0


class UpdateCheckWorker(QThread):
    """Sprawdza w tle najnowsze wydanie na GitHub Releases."""

    update_available = Signal(object)  # ReleaseInfo
    up_to_date = Signal(str)  # aktualna wersja
    check_failed = Signal(str)  # komunikat błędu

    def __init__(self, current_version: str, silent: bool = True) -> None:
        super().__init__()
        self.current_version = current_version
        self.silent = silent

    def run(self) -> None:
        try:
            req = urllib.request.Request(
                GITHUB_LATEST_API,
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": USER_AGENT,
                },
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            tag = str(data.get("tag_name") or "").strip()
            version = tag.lstrip("vV") or str(data.get("name") or "").strip()
            if not version:
                self.up_to_date.emit(self.current_version)
                return

            if not is_newer_version(version, self.current_version):
                self.up_to_date.emit(self.current_version)
                return

            asset_name: Optional[str] = None
            asset_url: Optional[str] = None
            asset_size = 0
            assets = data.get("assets") or []
            # Szukaj paczki .zip dla Windows, w drugiej kolejności .exe
            for ext in (".zip", ".exe"):
                for asset in assets:
                    name = str(asset.get("name") or "")
                    if name.lower().endswith(ext):
                        asset_name = name
                        asset_url = str(asset.get("browser_download_url") or "")
                        asset_size = int(asset.get("size") or 0)
                        break
                if asset_url:
                    break

            info = ReleaseInfo(
                version=version,
                tag_name=tag or version,
                notes=str(data.get("body") or "").strip(),
                html_url=str(data.get("html_url") or GITHUB_RELEASES_URL),
                asset_name=asset_name,
                asset_url=asset_url,
                asset_size=asset_size,
            )
            self.update_available.emit(info)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                # Brak opublikowanych wydań (Releases) w repozytorium
                self.up_to_date.emit(self.current_version)
            else:
                self.check_failed.emit(f"Błąd serwera GitHub (HTTP {exc.code}).")
        except Exception as exc:
            self.check_failed.emit(f"Nie udało się sprawdzić aktualizacji: {exc}")


class UpdateDownloadWorker(QThread):
    """Pobiera i przygotowuje paczkę aktualizacji w tle."""

    progress = Signal(int)  # 0..100
    download_ready = Signal(str)  # ścieżka do pobranego pliku
    download_failed = Signal(str)

    def __init__(self, url: str, filename: str) -> None:
        super().__init__()
        self.url = url
        self.filename = filename

    def run(self) -> None:
        try:
            tmp_dir = Path(tempfile.mkdtemp(prefix="pdfstudio_upd_"))
            dest = tmp_dir / self.filename
            req = urllib.request.Request(self.url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                with open(dest, "wb") as f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            pct = min(100, int(downloaded * 100 / total))
                            self.progress.emit(pct)
            self.progress.emit(100)
            self.download_ready.emit(str(dest))
        except Exception as exc:
            self.download_failed.emit(f"Błąd pobierania aktualizacji: {exc}")


def apply_downloaded_update(downloaded_path: str) -> Tuple[bool, str]:
    """
    Rozpakowuje aktualizację i uruchamia skrypt podmieniający pliki po zamknięciu PDF Studio.
    Zachowuje ustawienia użytkownika (settings.ini, recent_files.json, signatures/).
    """
    if not is_frozen():
        return False, "Automatyczna podmiana plików działa w spakowanej wersji .exe."

    src_file = Path(downloaded_path)
    app_dir = get_app_dir()
    exe_path = Path(sys.executable).resolve()
    exe_name = exe_path.name
    pid = os.getpid()

    try:
        if src_file.suffix.lower() == ".zip":
            extract_dir = src_file.parent / "extracted"
            extract_dir.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(src_file, "r") as zf:
                zf.extractall(extract_dir)

            # Jeśli archiwum ma pojedynczy podkatalog (np. PDF Studio/), wejdź do niego
            entries = [p for p in extract_dir.iterdir()]
            source_root = extract_dir
            if len(entries) == 1 and entries[0].is_dir():
                source_root = entries[0]

            bat_path = src_file.parent / "_apply_update.bat"
            bat_content = f"""@echo off
chcp 65001 >nul
:wait_loop
tasklist /FI "PID eq {pid}" 2>NUL | find /I "{pid}" >NUL
if "%ERRORLEVEL%"=="0" (
    timeout /t 1 /nobreak >NUL
    goto wait_loop
)
timeout /t 1 /nobreak >NUL
robocopy "{source_root}" "{app_dir}" /E /IS /IT /R:3 /W:1 /XF settings.ini recent_files.json /XD signatures >NUL
start "" "{exe_path}"
rmdir /S /Q "{src_file.parent}" 2>NUL
exit
"""
            bat_path.write_text(bat_content, encoding="utf-8")
            subprocess.Popen(
                ["cmd", "/c", str(bat_path)],
                creationflags=subprocess.CREATE_NO_WINDOW,
                close_fds=True,
            )
            return True, f"Aktualizacja gotowa. Uruchamianie {exe_name}..."

        if src_file.suffix.lower() == ".exe":
            subprocess.Popen([str(src_file)], close_fds=True)
            return True, "Uruchomiono instalator nowej wersji."

        return False, f"Nieobsługiwany format paczki aktualizacji: {src_file.suffix}"
    except Exception as exc:
        return False, f"Nie udało się przygotować aktualizacji: {exc}"
