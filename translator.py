"""Asynchroniczny moduł tłumaczenia tekstu z wieloma silnikami (Google JSON API + MyMemory fallback)."""

from __future__ import annotations

import time
import requests
from PySide6.QtCore import QThread, Signal

LANGUAGES = [
    ("Polski", "pl"),
    ("Angielski", "en"),
    ("Niemiecki", "de"),
    ("Francuski", "fr"),
    ("Hiszpański", "es"),
    ("Włoski", "it"),
    ("Ukraiński", "uk"),
    ("Czeski", "cs"),
]


def _chunk_text(text: str, max_len: int = 1800) -> list[str]:
    """Dzieli długi tekst na mniejsze fragmenty respektując akapity."""
    if len(text) <= max_len:
        return [text]
    chunks: list[str] = []
    current = ""
    for para in text.split("\n"):
        if len(current) + len(para) + 1 <= max_len:
            current = f"{current}\n{para}" if current else para
        else:
            if current:
                chunks.append(current)
            if len(para) <= max_len:
                current = para
            else:
                for i in range(0, len(para), max_len):
                    chunks.append(para[i : i + max_len])
                current = ""
    if current:
        chunks.append(current)
    return chunks


def _translate_google_gtx(text: str, target_lang: str, source_lang: str = "auto") -> str:
    """Szybkie i stabilne JSON API Google Translate (bez HTML scrapingu)."""
    url = "https://translate.googleapis.com/translate_a/single"
    params = {
        "client": "gtx",
        "sl": source_lang,
        "tl": target_lang,
        "dt": "t",
        "q": text,
    }
    headers = {"User-Agent": "Mozilla/5.0"}
    resp = requests.get(url, params=params, headers=headers, timeout=12)
    resp.raise_for_status()
    data = resp.json()
    if not data or not isinstance(data, list) or not data[0]:
        raise RuntimeError("Pusta odpowiedź z serwera tłumaczeń.")
    return "".join(seg[0] for seg in data[0] if seg and seg[0])


def _translate_mymemory(text: str, target_lang: str, source_lang: str = "auto") -> str:
    """Zapasowy darmowy silnik tłumaczeń MyMemory."""
    sl = "pl" if source_lang == "auto" and target_lang != "pl" else ("en" if source_lang == "auto" else source_lang)
    url = "https://api.mymemory.translated.net/get"
    resp = requests.get(url, params={"q": text[:490], "langpair": f"{sl}|{target_lang}"}, timeout=12)
    resp.raise_for_status()
    data = resp.json()
    translated = (data.get("responseData") or {}).get("translatedText")
    if not translated:
        raise RuntimeError("MyMemory nie zwróciło tłumaczenia.")
    return translated


class TranslateWorker(QThread):
    finished_ok = Signal(str)
    finished_err = Signal(str)

    def __init__(self, text: str, target_lang: str = "pl", source_lang: str = "auto") -> None:
        super().__init__()
        self.text = text.strip()
        self.target_lang = target_lang
        self.source_lang = source_lang

    def run(self) -> None:
        if not self.text:
            self.finished_err.emit("Brak tekstu do przetłumaczenia.")
            return
        try:
            parts = _chunk_text(self.text, max_len=1800)
            out_parts: list[str] = []
            for idx, part in enumerate(parts):
                if idx > 0:
                    time.sleep(0.25)
                try:
                    out_parts.append(_translate_google_gtx(part, self.target_lang, self.source_lang))
                except Exception:
                    out_parts.append(_translate_mymemory(part, self.target_lang, self.source_lang))
            self.finished_ok.emit("\n".join(out_parts))
        except Exception as exc:
            self.finished_err.emit(
                f"Nie udało się przetłumaczyć tekstu.\nSprawdź połączenie z internetem.\nSzczegóły: {exc}"
            )
