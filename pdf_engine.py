"""Silnik PDF oparty na PyMuPDF z obsługą edycji obiektów (podpisy, markery, skany, komentarze, tekst), druku i Undo/Redo."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List, Optional, Tuple

import pymupdf as fitz
from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPixmap


def find_polish_font_path() -> Optional[str]:
    """Zwraca ścieżkę do systemowej czcionki TrueType obsługującej polskie znaki."""
    candidates = [
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
        r"C:\Windows\Fonts\tahoma.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def find_polish_bold_font_path() -> Optional[str]:
    """Zwraca ścieżkę do pogrubionej czcionki TrueType obsługującej polskie znaki."""
    candidates = [
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\calibrib.ttf",
        r"C:\Windows\Fonts\tahomabd.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return find_polish_font_path()


@dataclass
class AnnotationItem:
    page_index: int
    xref: int
    annot_type: str
    content: str
    author: str
    rect: Tuple[float, float, float, float]
    color: Tuple[float, float, float]


class PdfDocumentEngine:
    """Zarządza jednym dokumentem PDF: renderowanie, edytowalne adnotacje, strony i Undo/Redo."""

    MAX_HISTORY = 25

    def __init__(self) -> None:
        self.doc: Optional[fitz.Document] = None
        self.file_path: Optional[str] = None
        self.dirty: bool = False
        self._undo_stack: List[bytes] = []
        self._redo_stack: List[bytes] = []
        self.font_path: Optional[str] = find_polish_font_path()
        self.bold_font_path: Optional[str] = find_polish_bold_font_path()

    @property
    def is_open(self) -> bool:
        return self.doc is not None

    @property
    def page_count(self) -> int:
        return len(self.doc) if self.doc is not None else 0

    @property
    def can_undo(self) -> bool:
        return len(self._undo_stack) > 0

    @property
    def can_redo(self) -> bool:
        return len(self._redo_stack) > 0

    def open(self, path: str) -> None:
        self.close()
        self.doc = fitz.open(path)
        self.file_path = path
        self.dirty = False
        self._undo_stack.clear()
        self._redo_stack.clear()

    def close(self) -> None:
        if self.doc is not None:
            self.doc.close()
            self.doc = None
        self.file_path = None
        self.dirty = False
        self._undo_stack.clear()
        self._redo_stack.clear()

    def _snapshot(self) -> bytes:
        assert self.doc is not None
        return self.doc.tobytes(garbage=0, deflate=False)

    def push_undo_state(self) -> None:
        if self.doc is None:
            return
        self._undo_stack.append(self._snapshot())
        if len(self._undo_stack) > self.MAX_HISTORY:
            self._undo_stack.pop(0)
        self._redo_stack.clear()
        self.dirty = True

    def undo(self) -> bool:
        if not self.can_undo or self.doc is None:
            return False
        self._redo_stack.append(self._snapshot())
        prev_bytes = self._undo_stack.pop()
        self.doc.close()
        self.doc = fitz.open(stream=prev_bytes, filetype="pdf")
        self.dirty = True
        return True

    def redo(self) -> bool:
        if not self.can_redo or self.doc is None:
            return False
        self._undo_stack.append(self._snapshot())
        next_bytes = self._redo_stack.pop()
        self.doc.close()
        self.doc = fitz.open(stream=next_bytes, filetype="pdf")
        self.dirty = True
        return True

    def save(self, target_path: Optional[str] = None) -> str:
        if self.doc is None:
            raise RuntimeError("Brak otwartego dokumentu PDF.")
        dest = target_path or self.file_path
        if not dest:
            raise ValueError("Nie podano ścieżki zapisu.")

        tmp_path = dest + ".tmp_pdfstudio"
        self.doc.save(tmp_path, garbage=3, deflate=True)
        with open(tmp_path, "rb") as handle:
            data = handle.read()
        self.doc.close()
        try:
            os.replace(tmp_path, dest)
        except OSError as exc:
            # Plik zablokowany: przywracamy dokument z pamięci, żeby nie stracić zmian
            self.doc = fitz.open(stream=data, filetype="pdf")
            self.dirty = True
            raise RuntimeError(
                "Plik jest prawdopodobnie otwarty w innym programie albo zablokowany.\n"
                "Zmiany nadal są w PDF Studio. Zamknij tamten program i zapisz ponownie "
                "albo użyj „Zapisz jako”.\n\n"
                f"Kopia zmian: {tmp_path}\n\n{exc}"
            ) from exc
        self.doc = fitz.open(dest)
        self.file_path = dest
        self.dirty = False
        return dest

    def get_page_size(self, page_index: int) -> Tuple[float, float]:
        assert self.doc is not None
        rect = self.doc[page_index].rect
        return rect.width, rect.height

    def render_page(self, page_index: int, zoom: float = 1.0) -> QPixmap:
        assert self.doc is not None
        page = self.doc[page_index]
        mat = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888)
        return QPixmap.fromImage(img.copy())

    def render_page_for_print(self, page_index: int, dpi: int = 300) -> QImage:
        assert self.doc is not None
        page = self.doc[page_index]
        scale = dpi / 72.0
        mat = fitz.Matrix(scale, scale)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888)
        return img.copy()

    def render_thumbnail(self, page_index: int, max_width: int = 120) -> QPixmap:
        assert self.doc is not None
        page = self.doc[page_index]
        scale = max_width / max(page.rect.width, 1.0)
        mat = fitz.Matrix(scale, scale)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888)
        return QPixmap.fromImage(img.copy())

    # --- Tekst i wyszukiwanie ---

    def get_page_words(self, page_index: int) -> List[Tuple[float, float, float, float, str, int, int, int]]:
        if self.doc is None:
            return []
        return self.doc[page_index].get_text("words")

    def get_page_text(self, page_index: int) -> str:
        if self.doc is None:
            return ""
        return self.doc[page_index].get_text("text").strip()

    def search_text(self, query: str) -> List[Tuple[int, List[QRectF]]]:
        if self.doc is None or not query.strip():
            return []
        results: List[Tuple[int, List[QRectF]]] = []
        for idx in range(len(self.doc)):
            rects = self.doc[idx].search_for(query)
            if rects:
                qrects = [QRectF(r.x0, r.y0, r.width, r.height) for r in rects]
                results.append((idx, qrects))
        return results

    def _extract_all_lines(self, page: fitz.Page) -> List[dict]:
        """Zwraca listę wszystkich linii tekstu na stronie z dokładną ramką, rozmiarem, kolorem i pogrubieniem."""
        lines_out: List[dict] = []
        data = page.get_text("dict")
        for block in data.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                bbox = line.get("bbox")
                if not bbox:
                    continue
                spans = line.get("spans", [])
                text = "".join(s.get("text", "") for s in spans).strip()
                if not text:
                    continue
                first = spans[0] if spans else {}
                size = float(first.get("size", 10.5))
                origin = first.get("origin")
                baseline_y = float(origin[1]) if origin and len(origin) >= 2 else float(bbox[3] - size * 0.2)
                flags = int(first.get("flags", 0))
                font_name = str(first.get("font", "")).lower()
                is_bold = bool(flags & 16) or ("bold" in font_name) or ("bd" in font_name)
                c_int = int(first.get("color", 0))
                r = ((c_int >> 16) & 255) / 255.0
                g = ((c_int >> 8) & 255) / 255.0
                b = (c_int & 255) / 255.0
                lines_out.append(
                    {
                        "rect": fitz.Rect(*bbox),
                        "text": text,
                        "fontsize": max(6.0, min(72.0, round(size, 1))),
                        "color": (r, g, b),
                        "bold": is_bold,
                        "origin": (float(bbox[0]), baseline_y),
                    }
                )
        return lines_out

    def get_text_block_at(self, page_index: int, point: Tuple[float, float]) -> Optional[dict]:
        """Znajduje dokładną klikniętą linię i grupuje tylko sąsiednie linie z tej samej kolumny/komórki."""
        if self.doc is None:
            return None
        page = self.doc[page_index]
        px, py = point
        all_lines = self._extract_all_lines(page)

        # 1. Znajdź dokładną linię pod kursorem
        clicked = None
        for ln in all_lines:
            r = ln["rect"]
            if (r.x0 - 3) <= px <= (r.x1 + 3) and (r.y0 - 3) <= py <= (r.y1 + 3):
                clicked = ln
                break
        if clicked is None:
            return None

        # 2. Zbierz sąsiednie linie w tej samej kolumnie (bez przeskakiwania do innej kolumny tabeli!)
        base_r = clicked["rect"]
        base_size = clicked["fontsize"]
        col_candidates = [
            ln
            for ln in all_lines
            if abs(ln["rect"].x0 - base_r.x0) <= 22.0
            and abs(ln["fontsize"] - base_size) <= 1.8
            and ln["bold"] == clicked["bold"]
        ]
        col_candidates.sort(key=lambda ln: ln["rect"].y0)

        idx_clicked = col_candidates.index(clicked)
        group = [clicked]
        max_gap = max(base_size * 0.85, 8.0)

        # Rozszerz w górę
        cur_top = base_r.y0
        for i in range(idx_clicked - 1, -1, -1):
            cand = col_candidates[i]
            if 0 <= (cur_top - cand["rect"].y1) <= max_gap:
                group.insert(0, cand)
                cur_top = cand["rect"].y0
            else:
                break

        # Rozszerz w dół
        cur_bot = base_r.y1
        for i in range(idx_clicked + 1, len(col_candidates)):
            cand = col_candidates[i]
            if 0 <= (cand["rect"].y0 - cur_bot) <= max_gap:
                group.append(cand)
                cur_bot = cand["rect"].y1
            else:
                break

        union_r = fitz.Rect(group[0]["rect"])
        for ln in group[1:]:
            union_r |= ln["rect"]

        return {
            "rect": (union_r.x0, union_r.y0, union_r.x1, union_r.y1),
            "text": "\n".join(ln["text"] for ln in group),
            "fontsize": clicked["fontsize"],
            "color": clicked["color"],
            "bold": clicked["bold"],
            "origins": [ln["origin"] for ln in group],
        }

    def get_text_in_rect(self, page_index: int, rect: Tuple[float, float, float, float]) -> Optional[dict]:
        """Zwraca wszystkie linie istniejącego tekstu PDF wewnątrz zaznaczonego prostokąta."""
        if self.doc is None:
            return None
        page = self.doc[page_index]
        sel = fitz.Rect(*rect)
        matched = [ln for ln in self._extract_all_lines(page) if sel.intersects(ln["rect"])]
        if not matched:
            return None
        matched.sort(key=lambda ln: (round(ln["rect"].y0, 1), ln["rect"].x0))
        union_r = fitz.Rect(matched[0]["rect"])
        for ln in matched[1:]:
            union_r |= ln["rect"]
        first = matched[0]
        return {
            "rect": (union_r.x0, union_r.y0, union_r.x1, union_r.y1),
            "text": "\n".join(ln["text"] for ln in matched),
            "fontsize": first["fontsize"],
            "color": first["color"],
            "bold": first["bold"],
            "origins": [ln["origin"] for ln in matched],
        }

    def replace_existing_text(
        self,
        page_index: int,
        rect: Tuple[float, float, float, float],
        new_text: str,
        fontsize: float = 11.0,
        color: Tuple[float, float, float] = (0.05, 0.05, 0.05),
        bold: bool = False,
        origins: Optional[List[Tuple[float, float]]] = None,
    ) -> None:
        """Usuwa wyłącznie stare znaki tekstu i wstawia nowy tekst dokładnie na oryginalnych liniach bazowych."""
        if self.doc is None:
            return
        self.push_undo_state()
        page = self.doc[page_index]
        old_rect = fitz.Rect(*rect)
        redact_rect = fitz.Rect(old_rect.x0 - 0.5, old_rect.y0 - 0.5, old_rect.x1 + 0.5, old_rect.y1 + 0.5)
        page.add_redact_annot(redact_rect, fill=False)
        page.apply_redactions(
            images=fitz.PDF_REDACT_IMAGE_NONE,
            graphics=fitz.PDF_REDACT_LINE_ART_NONE,
        )

        if not new_text.strip():
            return

        chosen_font = self.bold_font_path if bold else self.font_path
        font_kwargs = (
            {"fontname": "plfontb" if bold else "plfont", "fontfile": chosen_font}
            if chosen_font
            else {"fontname": "hebo" if bold else "helv"}
        )

        # Wstawiamy każdą linię dokładnie na oryginalnym (x, baseline_y), dzięki czemu tekst się nie zbija!
        if origins:
            new_lines = new_text.splitlines()
            if len(origins) >= 2:
                steps = [origins[i + 1][1] - origins[i][1] for i in range(len(origins) - 1) if origins[i + 1][1] > origins[i][1]]
                avg_step = (sum(steps) / len(steps)) if steps else fontsize * 1.25
            else:
                avg_step = fontsize * 1.25

            for i, line_str in enumerate(new_lines):
                if i < len(origins):
                    ox, oy = origins[i]
                else:
                    last_x, last_y = origins[-1]
                    ox = last_x
                    oy = last_y + avg_step * (i - len(origins) + 1)
                if line_str.strip():
                    page.insert_text(
                        fitz.Point(ox, oy),
                        line_str,
                        fontsize=fontsize,
                        color=color,
                        **font_kwargs,
                    )
            return

        insert_rect = fitz.Rect(
            old_rect.x0,
            old_rect.y0 - 0.5,
            min(max(old_rect.x1 + 8, old_rect.x0 + 40), page.rect.width - 10),
            min(old_rect.y1 + max(fontsize * 0.9, 10.0), page.rect.height - 10),
        )
        page.insert_textbox(
            insert_rect,
            new_text,
            fontsize=fontsize,
            color=color,
            align=fitz.TEXT_ALIGN_LEFT,
            **font_kwargs,
        )

    # --- Pomocnik: własny strumień wyglądu (AP/N) dla podpisów i tekstu z polskimi znakami ---

    def _attach_ap_from_doc(self, annot_xref: int, ap_doc: fitz.Document, width: float, height: float) -> None:
        assert self.doc is not None
        tmp_page = self.doc.new_page()
        xobj_xref = tmp_page.show_pdf_page(fitz.Rect(0, 0, max(width, 1.0), max(height, 1.0)), ap_doc, 0)
        self.doc.xref_set_key(annot_xref, "AP/N", f"{xobj_xref} 0 R")
        self.doc.delete_page(len(self.doc) - 1)

    # --- Dodawanie adnotacji i obiektów edytowalnych ---

    def add_highlight(
        self,
        page_index: int,
        rects: List[Tuple[float, float, float, float]],
        color: Tuple[float, float, float] = (1.0, 0.92, 0.23),
        comment: str = "",
    ) -> None:
        if self.doc is None or not rects:
            return
        self.push_undo_state()
        page = self.doc[page_index]
        fitz_rects = [fitz.Rect(*r) for r in rects]
        annot = page.add_highlight_annot(fitz_rects)
        annot.set_colors(stroke=color)
        annot.set_info(content=comment or "Zakreślenie", title="PDF Studio")
        annot.update()

    def add_scan_highlight(
        self,
        page_index: int,
        rect: Tuple[float, float, float, float],
        color: Tuple[float, float, float] = (1.0, 0.92, 0.23),
    ) -> None:
        """Dodaje półprzezroczysty prostokątny marker — działa idealnie na skanach bez warstwy tekstu."""
        if self.doc is None:
            return
        self.push_undo_state()
        page = self.doc[page_index]
        fitz_rect = fitz.Rect(*rect)
        annot = page.add_rect_annot(fitz_rect)
        annot.set_colors(stroke=color, fill=color)
        annot.set_border(width=0)
        annot.set_opacity(0.38)
        annot.set_info(title="PDF Studio Marker", content="Marker (skan)")
        annot.update()

    def add_ink_highlight(
        self,
        page_index: int,
        points: List[Tuple[float, float]],
        color: Tuple[float, float, float] = (1.0, 0.85, 0.1),
        width: float = 12.0,
        opacity: float = 0.4,
    ) -> None:
        if self.doc is None or len(points) < 2:
            return
        self.push_undo_state()
        page = self.doc[page_index]
        annot = page.add_ink_annot([points])
        annot.set_colors(stroke=color)
        annot.set_border(width=width)
        annot.set_opacity(opacity)
        annot.set_info(title="PDF Studio", content="Zakreślenie odręczne")
        annot.update()

    def add_comment(
        self,
        page_index: int,
        point: Tuple[float, float],
        content: str,
        author: str = "Użytkownik",
        color: Tuple[float, float, float] = (1.0, 0.84, 0.0),
    ) -> None:
        if self.doc is None or not content.strip():
            return
        self.push_undo_state()
        page = self.doc[page_index]
        annot = page.add_text_annot(fitz.Point(*point), content, icon="Comment")
        annot.set_colors(stroke=color)
        annot.set_info(title=author, content=content)
        annot.update()

    def add_text_box(
        self,
        page_index: int,
        rect: Tuple[float, float, float, float],
        text: str,
        fontsize: float = 12.0,
        color: Tuple[float, float, float] = (0.05, 0.05, 0.05),
    ) -> None:
        """Dodaje edytowalną adnotację tekstową z obsługą polskich znaków."""
        if self.doc is None or not text.strip():
            return
        self.push_undo_state()
        page = self.doc[page_index]
        fitz_rect = fitz.Rect(*rect)
        if fitz_rect.width < 60:
            fitz_rect.x1 = fitz_rect.x0 + 200
        if fitz_rect.height < fontsize * 1.8:
            fitz_rect.y1 = fitz_rect.y0 + max(fontsize * 3.0, 36.0)

        annot = page.add_stamp_annot(fitz_rect, stamp=0)
        axref = annot.xref
        annot.set_colors(stroke=color)
        annot.set_info(title=f"PDF Studio Text|{fontsize:.1f}", content=text)

        self._render_text_box_ap(axref, fitz_rect.width, fitz_rect.height, text, fontsize, color)

    def _render_text_box_ap(
        self,
        annot_xref: int,
        width: float,
        height: float,
        text: str,
        fontsize: float,
        color: Tuple[float, float, float],
    ) -> None:
        ap_doc = fitz.open()
        try:
            ap_page = ap_doc.new_page(width=max(width, 20.0), height=max(height, 16.0))
            if self.font_path:
                ap_page.insert_textbox(
                    ap_page.rect,
                    text,
                    fontsize=fontsize,
                    fontname="plfont",
                    fontfile=self.font_path,
                    color=color,
                    align=fitz.TEXT_ALIGN_LEFT,
                )
            else:
                ap_page.insert_textbox(
                    ap_page.rect,
                    text,
                    fontsize=fontsize,
                    fontname="helv",
                    color=color,
                    align=fitz.TEXT_ALIGN_LEFT,
                )
            self._attach_ap_from_doc(annot_xref, ap_doc, width, height)
        finally:
            ap_doc.close()

    def add_whiteout(self, page_index: int, rect: Tuple[float, float, float, float]) -> None:
        """Dodaje edytowalny biały korektor jako standardową adnotację Square."""
        if self.doc is None:
            return
        self.push_undo_state()
        page = self.doc[page_index]
        fitz_rect = fitz.Rect(*rect)
        annot = page.add_rect_annot(fitz_rect)
        annot.set_colors(stroke=(1, 1, 1), fill=(1, 1, 1))
        annot.set_border(width=0)
        annot.set_opacity(1.0)
        annot.set_info(title="PDF Studio Whiteout", content="Korektor")
        annot.update()

    def has_signature(self) -> bool:
        """Czy dokument ma pola podpisu elektronicznego."""
        return self.doc is not None and self.doc.is_pdf and self.doc.get_sigflags() > 0

    def redact_area(self, page_index: int, rect: Tuple[float, float, float, float]) -> None:
        """Trwale usuwa tekst, obrazy, grafikę, adnotacje i pola formularza z zaznaczonego obszaru."""
        if self.doc is None:
            return
        self.push_undo_state()
        page = self.doc[page_index]
        # Zaznaczenie jest we współrzędnych widoku; strona może być obrócona
        area = fitz.Rect(*rect) * page.derotation_matrix
        area.normalize()

        for xref in [a.xref for a in page.annots() or [] if a.rect.intersects(area)]:
            page.delete_annot(page.load_annot(xref))
        for xref in [w.xref for w in page.widgets() or [] if w.rect.intersects(area)]:
            for widget in page.widgets():
                if widget.xref == xref:
                    page.delete_widget(widget)
                    break

        page.add_redact_annot(area, fill=(0, 0, 0))
        page.apply_redactions(
            images=fitz.PDF_REDACT_IMAGE_PIXELS,
            graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
        )

    def insert_signature(
        self,
        page_index: int,
        rect: Tuple[float, float, float, float],
        image_path: str,
    ) -> None:
        """Wstawia podpis jako standardową, edytowalną pieczątkę PDF (Stamp) z przezroczystym PNG."""
        if self.doc is None or not os.path.exists(image_path):
            return
        self.push_undo_state()
        page = self.doc[page_index]
        fitz_rect = fitz.Rect(*rect)
        annot = page.add_stamp_annot(fitz_rect, stamp=0)
        axref = annot.xref
        annot.set_info(title="PDF Studio Signature", content="Podpis")

        ap_doc = fitz.open()
        try:
            ap_page = ap_doc.new_page(width=max(fitz_rect.width, 20.0), height=max(fitz_rect.height, 10.0))
            ap_page.insert_image(ap_page.rect, filename=image_path, keep_proportion=True)
            self._attach_ap_from_doc(axref, ap_doc, fitz_rect.width, fitz_rect.height)
        finally:
            ap_doc.close()

    # --- Odczyt, edycja, przesuwanie, zmiana koloru i usuwanie adnotacji ---

    def list_annotations(self, page_index: Optional[int] = None) -> List[AnnotationItem]:
        if self.doc is None:
            return []
        pages = [page_index] if page_index is not None else list(range(len(self.doc)))
        items: List[AnnotationItem] = []
        for idx in pages:
            page = self.doc[idx]
            for annot in page.annots() or []:
                info = annot.info or {}
                raw_type = annot.type[1] if annot.type else "Unknown"
                title = (info.get("title") or "Użytkownik").strip()
                content = (info.get("content") or "").strip()

                # Rozpoznawanie specjalnych typów utworzonych przez PDF Studio
                if raw_type == "Stamp" and title == "PDF Studio Signature":
                    annot_type = "Signature"
                elif raw_type == "Stamp" and title.startswith("PDF Studio Text"):
                    annot_type = "TextBox"
                elif raw_type == "Square" and title == "PDF Studio Marker":
                    annot_type = "ScanHighlight"
                elif raw_type == "Square" and title == "PDF Studio Whiteout":
                    annot_type = "Whiteout"
                else:
                    annot_type = raw_type

                r = annot.rect
                colors = annot.colors or {}
                stroke = colors.get("stroke") or colors.get("fill") or (1.0, 0.85, 0.2)
                if len(stroke) < 3:
                    stroke = (1.0, 0.85, 0.2)
                items.append(
                    AnnotationItem(
                        page_index=idx,
                        xref=annot.xref,
                        annot_type=annot_type,
                        content=content,
                        author=title,
                        rect=(r.x0, r.y0, r.x1, r.y1),
                        color=(stroke[0], stroke[1], stroke[2]),
                    )
                )
        return items

    def get_annotation_item(self, page_index: int, xref: int) -> Optional[AnnotationItem]:
        for item in self.list_annotations(page_index):
            if item.xref == xref:
                return item
        return None

    def move_or_resize_annotation(
        self,
        page_index: int,
        xref: int,
        new_rect: Tuple[float, float, float, float],
    ) -> bool:
        """Przesuwa lub zmienia rozmiar dowolnej adnotacji (podpis, komentarz, marker, tekst, korektor)."""
        if self.doc is None:
            return False
        item = self.get_annotation_item(page_index, xref)
        if item is None:
            return False

        self.push_undo_state()
        page = self.doc[page_index]
        annot = page.load_annot(xref)
        if annot is None:
            return False

        old_r = annot.rect
        nr = fitz.Rect(*new_rect)
        if nr.width < 6:
            nr.x1 = nr.x0 + max(old_r.width, 16)
        if nr.height < 6:
            nr.y1 = nr.y0 + max(old_r.height, 16)

        dx = nr.x0 - old_r.x0
        dy = nr.y0 - old_r.y0
        raw_type = annot.type[1] if annot.type else ""

        if item.annot_type == "Signature":
            # Nie wywołujemy annot.update(), aby zachować własny strumień PNG /AP
            annot.set_rect(nr)
            return True

        if item.annot_type == "TextBox":
            annot.set_rect(nr)
            fontsize = 12.0
            if "|" in item.author:
                try:
                    fontsize = float(item.author.split("|", 1)[1])
                except ValueError:
                    pass
            if old_r.height > 1.0 and abs(nr.height - old_r.height) > 1.5:
                fontsize = max(6.0, min(144.0, fontsize * (nr.height / old_r.height)))
                annot.set_info(title=f"PDF Studio Text|{fontsize:.1f}")
            self._render_text_box_ap(xref, nr.width, nr.height, item.content, fontsize, item.color)
            return True

        if raw_type == "Highlight":
            # Przesuwamy punkty zakreślenia (quadpoints) o (dx, dy)
            verts = annot.vertices
            if verts:
                new_quads = []
                for i in range(0, len(verts), 4):
                    pts = verts[i : i + 4]
                    if len(pts) == 4:
                        xs = [p[0] + dx for p in pts]
                        ys = [p[1] + dy for p in pts]
                        new_quads.append(fitz.Rect(min(xs), min(ys), max(xs), max(ys)))
                if new_quads:
                    color = item.color
                    content = item.content
                    page.delete_annot(annot)
                    new_a = page.add_highlight_annot(new_quads)
                    new_a.set_colors(stroke=color)
                    new_a.set_info(title="PDF Studio", content=content)
                    new_a.update()
                    return True

        if raw_type == "Ink":
            verts = annot.vertices
            if verts:
                sx = (nr.width / old_r.width) if old_r.width > 1.0 else 1.0
                sy = (nr.height / old_r.height) if old_r.height > 1.0 else 1.0
                moved_strokes = [
                    [
                        (
                            nr.x0 + (p[0] - old_r.x0) * sx,
                            nr.y0 + (p[1] - old_r.y0) * sy,
                        )
                        for p in stroke
                    ]
                    for stroke in verts
                ]
                color = item.color
                opacity = annot.opacity if annot.opacity >= 0 else 0.4
                width = (annot.border or {}).get("width", 12.0)
                content = item.content
                page.delete_annot(annot)
                new_a = page.add_ink_annot(moved_strokes)
                new_a.set_colors(stroke=color)
                new_a.set_border(width=width)
                new_a.set_opacity(opacity)
                new_a.set_info(title="PDF Studio", content=content)
                new_a.update()
                return True

        # Standardowe: Text (komentarz), Square (marker na skanie / korektor), FreeText itp.
        annot.set_rect(nr)
        annot.update()
        return True

    def set_annotation_color(
        self,
        page_index: int,
        xref: int,
        color: Tuple[float, float, float],
    ) -> bool:
        if self.doc is None:
            return False
        item = self.get_annotation_item(page_index, xref)
        if item is None or item.annot_type == "Signature":
            return False

        self.push_undo_state()
        page = self.doc[page_index]
        annot = page.load_annot(xref)
        if annot is None:
            return False

        if item.annot_type == "TextBox":
            annot.set_colors(stroke=color)
            fontsize = 12.0
            if "|" in item.author:
                try:
                    fontsize = float(item.author.split("|", 1)[1])
                except ValueError:
                    pass
            r = annot.rect
            self._render_text_box_ap(xref, r.width, r.height, item.content, fontsize, color)
            return True

        if item.annot_type in ("ScanHighlight", "Whiteout", "Square"):
            annot.set_colors(stroke=color, fill=color)
        else:
            annot.set_colors(stroke=color)
        annot.update()
        return True

    def update_annotation_content(self, page_index: int, xref: int, new_content: str) -> bool:
        if self.doc is None:
            return False
        item = self.get_annotation_item(page_index, xref)
        if item is None:
            return False

        self.push_undo_state()
        page = self.doc[page_index]
        annot = page.load_annot(xref)
        if annot is None:
            return False

        annot.set_info(content=new_content)
        if item.annot_type == "TextBox":
            fontsize = 12.0
            if "|" in item.author:
                try:
                    fontsize = float(item.author.split("|", 1)[1])
                except ValueError:
                    pass
            r = annot.rect
            self._render_text_box_ap(xref, r.width, r.height, new_content, fontsize, item.color)
            return True

        if item.annot_type != "Signature":
            annot.update()
        return True

    def delete_annotation(self, page_index: int, xref: int) -> bool:
        if self.doc is None:
            return False
        page = self.doc[page_index]
        if page.load_annot(xref) is None:
            return False
        self.push_undo_state()
        page = self.doc[page_index]
        annot = page.load_annot(xref)
        if annot is not None:
            page.delete_annot(annot)
            return True
        return False

    # --- Operacje na stronach ---

    def rotate_page(self, page_index: int, delta_degrees: int = 90) -> None:
        if self.doc is None:
            return
        self.push_undo_state()
        page = self.doc[page_index]
        page.set_rotation((page.rotation + delta_degrees) % 360)

    def delete_page(self, page_index: int) -> bool:
        if self.doc is None or len(self.doc) <= 1:
            return False
        self.push_undo_state()
        self.doc.delete_page(page_index)
        return True

    def move_page(self, from_index: int, to_index: int) -> bool:
        if self.doc is None:
            return False
        if from_index == to_index or not (0 <= from_index < len(self.doc)) or not (0 <= to_index < len(self.doc)):
            return False
        self.push_undo_state()
        self.doc.move_page(from_index, to_index)
        return True

    def merge_pdf(self, other_path: str) -> int:
        if self.doc is None:
            return 0
        self.push_undo_state()
        with fitz.open(other_path) as other:
            added = len(other)
            self.doc.insert_pdf(other)
        return added

    def extract_pages(self, page_indices: List[int], out_path: str) -> None:
        if self.doc is None or not page_indices:
            return
        new_doc = fitz.open()
        try:
            for idx in page_indices:
                if 0 <= idx < len(self.doc):
                    new_doc.insert_pdf(self.doc, from_page=idx, to_page=idx)
            new_doc.save(out_path, garbage=3, deflate=True)
        finally:
            new_doc.close()
