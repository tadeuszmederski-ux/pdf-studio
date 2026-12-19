# PDF Studio

Lekki czytnik i edytor PDF na Windows (PySide6 + PyMuPDF) z obsługą podpisów, markera, komentarzy, edycji tekstu na stronie, tłumaczenia, drukowania oraz **automatycznych aktualizacji z GitHub Releases**.

Repozytorium: https://github.com/tadeuszmederski-ux/pdf-studio

## Uruchomienie ze źródeł (dla programisty)

```powershell
python -m pip install -r requirements.txt
python main.py
```

## Budowanie paczki dla innego użytkownika (Windows)

```powershell
.\build_release.ps1
```

Skrypt tworzy gotową, samodzielną paczkę `dist\PDF-Studio-win64.zip` (nie wymaga instalowania Pythona na komputerze odbiorcy).

## Jak działają automatyczne aktualizacje

1. Po uruchomieniu aplikacji (oraz przez menu **Pomoc → Sprawdź aktualizacje...**) program sprawdza najnowsze wydanie w **GitHub Releases** (`tadeuszmederski-ux/pdf-studio`).
2. Gdy pojawi się nowsza wersja (np. `v1.0.1` > `1.0`), użytkownik dostaje powiadomienie z możliwością pobrania i automatycznej aktualizacji jednym kliknięciem.
3. Podczas aktualizacji zachowywane są dane użytkownika (`settings.ini`, `recent_files.json`, `signatures/`).

### Jak opublikować nową wersję

1. Zwiększ `APP_VERSION` w `main_window.py` (np. na `"1.0.1"`).
2. Wypchnij kod oraz tag wersji (np. `v1.0.1`) na GitHub:
   ```powershell
   git add .
   git commit -m "Release v1.0.1"
   git tag v1.0.1
   git push origin main --tags
   ```
3. GitHub Actions (`.github/workflows/release.yml`) automatycznie zbuduje `PDF-Studio-win64.zip` i opublikuje nowy **Release**, z którego aplikacja u innych użytkowników pobierze aktualizację.
