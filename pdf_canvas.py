"""Interaktywne płótno strony PDF z trybem Edycji (przesuwanie, skalowanie, kolor, usuwanie) i markerem dla skanów."""

from __future__ import annotations

from typing import List, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeyEvent, QMouseEvent, QPainter, QPen, QPixmap, QWheelEvent
from PySide6.QtWidgets import QHBoxLayout, QMenu, QPlainTextEdit, QPushButton, QSpinBox, QWidget

EDIT_COLORS = [
    ("Żółty", (1.0, 0.92, 0.23)),
    ("Zielony", (0.53, 0.94, 0.67)),
    ("Niebieski", (0.49, 0.83, 0.99)),
    ("Różowy", (0.98, 0.66, 0.83)),
    ("Pomarańczowy", (0.99, 0.73, 0.45)),
    ("Czerwony", (0.82, 0.15, 0.15)),
    ("Granatowy", (0.08, 0.22, 0.55)),
    ("Czarny", (0.08, 0.08, 0.08)),
]


class PdfPageCanvas(QWidget):
    """Wyświetla jedną stronę PDF i obsługuje narzędzia podglądu, adnotacji i edycji obiektów."""

    selection_changed = Signal(str)
    request_highlight = Signal(list)  # List[(x0, y0, x1, y1)]
    request_scan_highlight = Signal(tuple)  # (x0, y0, x1, y1) dla skanów bez warstwy tekstu
    request_ink = Signal(list)  # List[(x, y)]
    request_comment = Signal(tuple, str)  # (x, y), domyślny tekst
    request_text_box = Signal(tuple)  # (x0, y0, x1, y1)
    request_whiteout = Signal(tuple)  # (x0, y0, x1, y1)
    request_redact = Signal(tuple)  # (x0, y0, x1, y1)
    request_place_signature = Signal(tuple)  # (x0, y0, x1, y1)
    request_translate_selection = Signal(str)
    request_copy_selection = Signal(str)
    request_zoom_delta = Signal(float)

    # Sygnały trybu Edycji obiektów
    annotation_selected = Signal(int)  # xref (-1 gdy brak)
    request_move_resize_annot = Signal(int, tuple)  # xref, (x0, y0, x1, y1)
    request_edit_annot_content = Signal(int)  # xref
    request_change_annot_color = Signal(int, tuple)  # xref, (r, g, b)
    request_delete_annot = Signal(int)  # xref
    request_edit_pdf_text = Signal(tuple)  # (x, y) pojedyncze kliknięcie w blok tekstu PDF
    request_edit_pdf_text_rect = Signal(tuple)  # (x0, y0, x1, y1) przeciągnięcie po większym fragmencie tekstu
    inline_text_committed = Signal(tuple, str, float, tuple, bool, list)  # rect, new_text, fontsize, color, bold, origins

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._pixmap: Optional[QPixmap] = None
        self._zoom: float = 1.0
        self._page_width_pt: float = 595.0
        self._page_height_pt: float = 842.0
        self.page_index: int = 0
        self._is_rendered: bool = False
        self._is_placeholder: bool = False

        # select | edit | highlight | ink | comment | text | whiteout | signature
        self.tool: str = "select"
        self.highlight_color: QColor = QColor(255, 235, 59, 120)
        self._words: List[Tuple[float, float, float, float, str, int, int, int]] = []
        # (xref, rect_pt, annot_type)
        self._annots_meta: List[Tuple[int, QRectF, str]] = []
        self._search_rects: List[QRectF] = []

        self._selected_word_indices: List[int] = []
        self._selected_text: str = ""

        # Stan trybu Edycji
        self._selected_annot_xref: Optional[int] = None
        self._edit_action: Optional[str] = None  # "move" | "resize"
        self._edit_orig_rect: Optional[QRectF] = None
        self._edit_preview_rect: Optional[QRectF] = None

        self._dragging: bool = False
        self._drag_start_pt: Optional[QPointF] = None
        self._drag_current_pt: Optional[QPointF] = None
        self._ink_points_pt: List[Tuple[float, float]] = []
        self._signature_pixmap: Optional[QPixmap] = None

        # Wbudowany edytor inline (otwierany pod/nad oryginalnym tekstem, aby oryginał był widoczny)
        self._inline_rect_pt: Optional[Tuple[float, float, float, float]] = None
        self._inline_color: Tuple[float, float, float] = (0.05, 0.05, 0.05)
        self._inline_bold: bool = False
        self._inline_origins: List[Tuple[float, float]] = []
        self._inline_editor = QPlainTextEdit(self)
        self._inline_editor.setVisible(False)
        self._inline_editor.setStyleSheet(
            "background: #ffffff; color: #0f172a; border: 2px solid #2563eb; border-radius: 3px; padding: 2px;"
        )
        self._inline_editor.installEventFilter(self)

        self._inline_bar = QWidget(self)
        self._inline_bar.setVisible(False)
        self._inline_bar.setStyleSheet(
            "background: #1e293b; color: #ffffff; border-radius: 4px; padding: 2px;"
        )
        ib_lay = QHBoxLayout(self._inline_bar)
        ib_lay.setContentsMargins(4, 2, 4, 2)
        ib_lay.setSpacing(4)
        self._inline_size_spin = QSpinBox()
        self._inline_size_spin.setRange(6, 72)
        self._inline_size_spin.setValue(11)
        self._inline_size_spin.setFixedWidth(54)
        self._inline_size_spin.setStyleSheet("background: #ffffff; color: #0f172a; border-radius: 3px;")
        self._inline_size_spin.valueChanged.connect(self._update_inline_font)
        btn_ok = QPushButton("✓ Zapisz")
        btn_ok.setStyleSheet("background: #2563eb; color: #ffffff; border: none; padding: 3px 8px; border-radius: 3px; font-weight: 600;")
        btn_ok.clicked.connect(self._commit_inline_edit)
        btn_esc = QPushButton("✕")
        btn_esc.setStyleSheet("background: #475569; color: #ffffff; border: none; padding: 3px 6px; border-radius: 3px;")
        btn_esc.clicked.connect(self.close_inline_editor)
        ib_lay.addWidget(self._inline_size_spin)
        ib_lay.addWidget(btn_ok)
        ib_lay.addWidget(btn_esc)

    def eventFilter(self, obj, event) -> bool:
        if obj is self._inline_editor and event.type() == event.Type.KeyPress:
            if event.key() == Qt.Key.Key_Escape:
                self.close_inline_editor()
                return True
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (
                event.modifiers() & Qt.KeyboardModifier.ControlModifier
            ):
                self._commit_inline_edit()
                return True
        return super().eventFilter(obj, event)

    def open_inline_text_editor(
        self,
        rect_pt: Tuple[float, float, float, float],
        text: str,
        fontsize: float,
        color: Tuple[float, float, float],
        bold: bool = False,
        origins: Optional[List[Tuple[float, float]]] = None,
    ) -> None:
        self._inline_rect_pt = rect_pt
        self._inline_color = color
        self._inline_bold = bold
        self._inline_origins = list(origins) if origins else []
        self._inline_size_spin.blockSignals(True)
        self._inline_size_spin.setValue(max(6, min(72, int(round(fontsize)))))
        self._inline_size_spin.blockSignals(False)

        x0, y0, x1, y1 = rect_pt
        wr = self._pdf_rect_to_widget(QRectF(x0, y0, x1 - x0, y1 - y0))
        ew = max(int(wr.width()) + 40, 260)
        ew = min(ew, max(200, self.width() - 16))
        eh = max(int(wr.height()) + 26, 68)
        eh = min(eh, 220)
        bar_h = 30
        bar_w = 185

        ex = max(6, min(int(wr.x()), max(6, self.width() - ew - 6)))

        # Ustawiamy okienko edycji POD oryginalnym tekstem (lub NAD nim, jeśli jesteśmy blisko dołu strony),
        # dzięki czemu tekst oryginalny w niebieskiej ramce pozostaje cały czas widoczny!
        space_below = self.height() - int(wr.bottom())
        if space_below >= eh + bar_h + 14:
            by = int(wr.bottom()) + 6
            ey = by + bar_h + 2
        else:
            ey = max(bar_h + 6, int(wr.top()) - eh - 6)
            by = max(2, ey - bar_h - 2)

        bx = min(ex, max(6, self.width() - bar_w - 6))

        self._inline_editor.setGeometry(ex, ey, ew, eh)
        self._inline_editor.setPlainText(text)
        self._update_inline_font()
        self._inline_editor.setVisible(True)

        self._inline_bar.setGeometry(bx, by, bar_w, bar_h)
        self._inline_bar.setVisible(True)
        self._inline_bar.raise_()
        self._inline_editor.raise_()
        self.update()
        QTimer.singleShot(0, self._focus_inline_editor)

    def _focus_inline_editor(self) -> None:
        if self._inline_editor.isVisible():
            self._inline_editor.setFocus(Qt.FocusReason.MouseFocusReason)
            cursor = self._inline_editor.textCursor()
            cursor.movePosition(cursor.MoveOperation.End)
            self._inline_editor.setTextCursor(cursor)

    def _update_inline_font(self) -> None:
        pt_size = max(8, int(round(self._inline_size_spin.value() * self._zoom * 0.78)))
        f = QFont("Arial", pt_size)
        f.setBold(self._inline_bold)
        self._inline_editor.setFont(f)

    def _commit_inline_edit(self) -> None:
        if self._inline_rect_pt is None:
            return
        rect = self._inline_rect_pt
        new_text = self._inline_editor.toPlainText().strip()
        size = float(self._inline_size_spin.value())
        color = self._inline_color
        bold = self._inline_bold
        origins = list(self._inline_origins)
        self.close_inline_editor()
        self.inline_text_committed.emit(rect, new_text, size, color, bold, origins)

    def close_inline_editor(self) -> None:
        self._inline_rect_pt = None
        self._inline_editor.setVisible(False)
        self._inline_bar.setVisible(False)
        self.update()

    def set_page_content(
        self,
        pixmap: QPixmap,
        zoom: float,
        page_w_pt: float,
        page_h_pt: float,
        words: List[Tuple[float, float, float, float, str, int, int, int]],
        annots_meta: List[Tuple[int, QRectF, str]],
        search_rects: Optional[List[QRectF]] = None,
    ) -> None:
        self._pixmap = pixmap
        self._zoom = zoom
        self._page_width_pt = page_w_pt
        self._page_height_pt = page_h_pt
        self._is_rendered = True
        self._is_placeholder = False
        self._words = words
        self._annots_meta = annots_meta
        self._search_rects = search_rects or []
        self._selected_word_indices.clear()
        self._selected_text = ""

        # Zachowaj zaznaczenie obiektu jeśli nadal istnieje
        existing_xrefs = {m[0] for m in annots_meta}
        if self._selected_annot_xref not in existing_xrefs:
            self._selected_annot_xref = None
        self._edit_action = None
        self._edit_preview_rect = None

        self.setFixedSize(pixmap.size())
        self.update()

    def set_placeholder(self, width_px: int, height_px: int, zoom: float, page_w_pt: float, page_h_pt: float) -> None:
        self._pixmap = None
        self._zoom = zoom
        self._page_width_pt = page_w_pt
        self._page_height_pt = page_h_pt
        self._is_rendered = False
        self._is_placeholder = True
        self.setFixedSize(max(100, width_px), max(100, height_px))
        self.update()

    def clear_page(self) -> None:
        self._pixmap = None
        self._is_rendered = False
        self._is_placeholder = False
        self._words.clear()
        self._annots_meta.clear()
        self._search_rects.clear()
        self._selected_word_indices.clear()
        self._selected_text = ""
        self._selected_annot_xref = None
        self.setFixedSize(600, 800)
        self.update()

    def set_tool(self, tool: str) -> None:
        self.close_inline_editor()
        self.tool = tool
        self._dragging = False
        self._edit_action = None
        self._edit_preview_rect = None
        self._ink_points_pt.clear()
        if tool != "edit":
            self._selected_annot_xref = None
            self.annotation_selected.emit(-1)
        cursors = {
            "select": Qt.CursorShape.IBeamCursor,
            "edit": Qt.CursorShape.ArrowCursor,
            "edit_text": Qt.CursorShape.IBeamCursor,
            "highlight": Qt.CursorShape.CrossCursor,
            "ink": Qt.CursorShape.CrossCursor,
            "comment": Qt.CursorShape.PointingHandCursor,
            "text": Qt.CursorShape.CrossCursor,
            "whiteout": Qt.CursorShape.CrossCursor,
            "redact": Qt.CursorShape.CrossCursor,
            "signature": Qt.CursorShape.CrossCursor,
        }
        self.setCursor(cursors.get(tool, Qt.CursorShape.ArrowCursor))
        self.update()

    def set_signature_preview(self, image_path: Optional[str]) -> None:
        if image_path:
            pix = QPixmap(image_path)
            self._signature_pixmap = pix if not pix.isNull() else None
        else:
            self._signature_pixmap = None

    def get_selected_annot_xref(self) -> Optional[int]:
        return self._selected_annot_xref

    def select_annotation(self, xref: int) -> None:
        self._selected_annot_xref = xref
        self.annotation_selected.emit(xref)
        self.update()

    def _find_annot_meta(self, xref: Optional[int]) -> Optional[Tuple[int, QRectF, str]]:
        if xref is None:
            return None
        for m in self._annots_meta:
            if m[0] == xref:
                return m
        return None

    def _hit_test_annot(self, pt: QPointF) -> Optional[Tuple[int, QRectF, str]]:
        # Szukamy od końca (najwyżej położone obiekty najpierw)
        for xref, rect, atype in reversed(self._annots_meta):
            if rect.adjusted(-5, -5, 5, 5).contains(pt):
                return (xref, rect, atype)
        return None

    def _is_resizable_type(self, atype: str) -> bool:
        return atype in ("Signature", "TextBox", "ScanHighlight", "Whiteout", "Square", "FreeText")

    def _hit_resize_handle(self, pt: QPointF, rect: QRectF) -> bool:
        handle_r = 9.0 / max(self._zoom, 0.2)
        br = rect.bottomRight()
        return abs(pt.x() - br.x()) <= handle_r and abs(pt.y() - br.y()) <= handle_r

    def get_selected_text(self) -> str:
        return self._selected_text

    def get_selected_rects_pt(self) -> List[Tuple[float, float, float, float]]:
        return [
            (self._words[i][0], self._words[i][1], self._words[i][2], self._words[i][3])
            for i in self._selected_word_indices
            if 0 <= i < len(self._words)
        ]

    def _widget_to_pdf(self, pos: QPointF) -> QPointF:
        return QPointF(pos.x() / max(self._zoom, 0.01), pos.y() / max(self._zoom, 0.01))

    def _pdf_rect_to_widget(self, r: QRectF) -> QRectF:
        z = self._zoom
        return QRectF(r.x() * z, r.y() * z, r.width() * z, r.height() * z)

    def clear_selection(self) -> None:
        self._selected_word_indices.clear()
        self._selected_text = ""
        self.selection_changed.emit("")
        self.update()

    def _compute_selected_words(self, p1: QPointF, p2: QPointF) -> List[int]:
        if not self._words:
            return []
        if abs(p2.x() - p1.x()) < 3 and abs(p2.y() - p1.y()) < 3:
            return []

        # Zaznaczanie obszaru z lekkim marginesem pionowym (działa niezawodnie dla pojedynczych wierszy i tabel)
        sel_rect = QRectF(p1, p2).normalized().adjusted(-1, -3, 1, 3)
        box_indices = [
            idx
            for idx, w in enumerate(self._words)
            if sel_rect.intersects(QRectF(w[0], w[1], w[2] - w[0], w[3] - w[1]))
        ]
        if box_indices:
            return box_indices

        # Fallback: liniowe zaznaczanie od najbliższego słowa startowego do końcowego
        def find_word_near(pt: QPointF) -> Optional[int]:
            best_idx = None
            best_dist = 18.0
            for idx, w in enumerate(self._words):
                r = QRectF(w[0], w[1], w[2] - w[0], w[3] - w[1])
                cx = max(r.left(), min(pt.x(), r.right()))
                cy = max(r.top(), min(pt.y(), r.bottom()))
                d = ((pt.x() - cx) ** 2 + (pt.y() - cy) ** 2) ** 0.5
                if d < best_dist:
                    best_dist = d
                    best_idx = idx
            return best_idx

        i1 = find_word_near(p1)
        i2 = find_word_near(p2)
        if i1 is not None and i2 is not None:
            lo, hi = min(i1, i2), max(i1, i2)
            return list(range(lo, hi + 1))
        return []

    def _update_selection_text(self) -> None:
        if not self._selected_word_indices:
            self._selected_text = ""
        else:
            parts: List[str] = []
            prev_line = None
            for idx in self._selected_word_indices:
                w = self._words[idx]
                line_key = (w[5], w[6])
                if prev_line is not None and line_key != prev_line:
                    parts.append("\n" + w[4])
                else:
                    parts.append((" " if parts else "") + w[4])
                prev_line = line_key
            self._selected_text = "".join(parts).strip()
        self.selection_changed.emit(self._selected_text)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.tool == "edit":
            if self._selected_annot_xref is not None:
                xref = self._selected_annot_xref
                self._selected_annot_xref = None
                self.request_delete_annot.emit(xref)
                event.accept()
                return
        super().keyPressEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = 0.15 if event.angleDelta().y() > 0 else -0.15
            self.request_zoom_delta.emit(delta)
            event.accept()
            return
        # Pozwalamy QScrollArea płynnie przewijać strony kółkiem myszy
        event.ignore()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if self._pixmap is None or event.button() != Qt.MouseButton.LeftButton:
            return
        pt = self._widget_to_pdf(event.position())
        hit = self._hit_test_annot(pt)
        if hit and hit[2] in ("Text", "TextBox", "Highlight", "FreeText"):
            self.request_edit_annot_content.emit(hit[0])
            return
        if self.tool in ("edit", "edit_text"):
            self.request_edit_pdf_text.emit((pt.x(), pt.y()))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._pixmap is None:
            return
        self.setFocus()
        pt = self._widget_to_pdf(event.position())

        if event.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(event.globalPosition().toPoint(), pt)
            return

        if event.button() != Qt.MouseButton.LeftButton:
            return

        # Tryb Edycji obiektów: zaznacz, przesuń lub zmień rozmiar
        if self.tool == "edit":
            cur = self._find_annot_meta(self._selected_annot_xref)
            if cur is not None and self._is_resizable_type(cur[2]) and self._hit_resize_handle(pt, cur[1]):
                self._dragging = True
                self._edit_action = "resize"
                self._drag_start_pt = pt
                self._edit_orig_rect = QRectF(cur[1])
                self._edit_preview_rect = QRectF(cur[1])
                self.update()
                return

            hit = self._hit_test_annot(pt)
            if hit is not None:
                xref, rect, _ = hit
                self._selected_annot_xref = xref
                self.annotation_selected.emit(xref)
                self._dragging = True
                self._edit_action = "move"
                self._drag_start_pt = pt
                self._edit_orig_rect = QRectF(rect)
                self._edit_preview_rect = QRectF(rect)
            else:
                self._selected_annot_xref = None
                self.annotation_selected.emit(-1)
            self.update()
            return

        if self.tool == "edit_text":
            self.close_inline_editor()
            self._dragging = True
            self._drag_start_pt = pt
            self._drag_current_pt = pt
            self.update()
            return

        if self.tool == "select":
            hit = self._hit_test_annot(pt)
            if hit is not None and hit[2] in ("Text", "Highlight", "ScanHighlight"):
                self.request_edit_annot_content.emit(hit[0])
                return

        if self.tool == "comment":
            self.request_comment.emit((pt.x(), pt.y()), "")
            return

        self._dragging = True
        self._drag_start_pt = pt
        self._drag_current_pt = pt
        if self.tool == "ink":
            self._ink_points_pt = [(pt.x(), pt.y())]
        elif self.tool in ("select", "highlight"):
            self._selected_word_indices.clear()
            self._update_selection_text()
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._pixmap is None:
            return
        pt = self._widget_to_pdf(event.position())

        # Kursor uchwytu w trybie Edycji bez kliknięcia
        if self.tool == "edit" and not self._dragging:
            cur = self._find_annot_meta(self._selected_annot_xref)
            if cur is not None and self._is_resizable_type(cur[2]) and self._hit_resize_handle(pt, cur[1]):
                self.setCursor(Qt.CursorShape.SizeFDiagCursor)
            elif self._hit_test_annot(pt) is not None:
                self.setCursor(Qt.CursorShape.SizeAllCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
            return

        if not self._dragging:
            return
        self._drag_current_pt = pt

        if self.tool == "edit" and self._drag_start_pt is not None and self._edit_orig_rect is not None:
            dx = pt.x() - self._drag_start_pt.x()
            dy = pt.y() - self._drag_start_pt.y()
            if self._edit_action == "move":
                self._edit_preview_rect = self._edit_orig_rect.translated(dx, dy)
            elif self._edit_action == "resize":
                new_w = max(20.0, self._edit_orig_rect.width() + dx)
                new_h = max(12.0, self._edit_orig_rect.height() + dy)
                self._edit_preview_rect = QRectF(
                    self._edit_orig_rect.x(), self._edit_orig_rect.y(), new_w, new_h
                )
            self.update()
            return

        if self.tool in ("select", "highlight") and self._drag_start_pt is not None:
            self._selected_word_indices = self._compute_selected_words(self._drag_start_pt, pt)
            self._update_selection_text()
        elif self.tool == "ink":
            self._ink_points_pt.append((pt.x(), pt.y()))
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or not self._dragging:
            return
        self._dragging = False
        pt = self._widget_to_pdf(event.position())
        self._drag_current_pt = pt

        if self.tool == "edit":
            if (
                self._selected_annot_xref is not None
                and self._edit_preview_rect is not None
                and self._edit_orig_rect is not None
            ):
                moved = (
                    abs(self._edit_preview_rect.x() - self._edit_orig_rect.x()) > 1.0
                    or abs(self._edit_preview_rect.y() - self._edit_orig_rect.y()) > 1.0
                    or abs(self._edit_preview_rect.width() - self._edit_orig_rect.width()) > 1.0
                    or abs(self._edit_preview_rect.height() - self._edit_orig_rect.height()) > 1.0
                )
                if moved:
                    r = self._edit_preview_rect
                    self.request_move_resize_annot.emit(
                        self._selected_annot_xref, (r.left(), r.top(), r.right(), r.bottom())
                    )
            self._edit_action = None
            self._edit_orig_rect = None
            self._edit_preview_rect = None
            self.update()
            return

        if self.tool == "edit_text" and self._drag_start_pt is not None:
            r = QRectF(self._drag_start_pt, pt).normalized()
            if r.width() < 8 and r.height() < 8:
                self.request_edit_pdf_text.emit((pt.x(), pt.y()))
            else:
                self.request_edit_pdf_text_rect.emit((r.left(), r.top(), r.right(), r.bottom()))
            self._drag_start_pt = None
            self._drag_current_pt = None
            self.update()
            return

        if self.tool == "highlight" and self._drag_start_pt is not None:
            rects = self.get_selected_rects_pt()
            self._selected_word_indices.clear()
            self._selected_text = ""
            if rects:
                self.request_highlight.emit(rects)
            else:
                # Tryb skanu (brak warstwy tekstu) — zakreśl zaznaczony prostokąt!
                r = QRectF(self._drag_start_pt, pt).normalized()
                if r.width() >= 6 and r.height() >= 4:
                    self.request_scan_highlight.emit((r.left(), r.top(), r.right(), r.bottom()))
        elif self.tool == "ink":
            if len(self._ink_points_pt) >= 2:
                self.request_ink.emit(list(self._ink_points_pt))
            self._ink_points_pt.clear()
        elif self.tool == "text" and self._drag_start_pt is not None:
            r = QRectF(self._drag_start_pt, pt).normalized()
            if r.width() < 20 and r.height() < 15:
                r = QRectF(pt.x(), pt.y(), 220, 48)
            self.request_text_box.emit((r.left(), r.top(), r.right(), r.bottom()))
        elif self.tool == "whiteout" and self._drag_start_pt is not None:
            r = QRectF(self._drag_start_pt, pt).normalized()
            if r.width() >= 4 and r.height() >= 4:
                self.request_whiteout.emit((r.left(), r.top(), r.right(), r.bottom()))
        elif self.tool == "redact" and self._drag_start_pt is not None:
            r = QRectF(self._drag_start_pt, pt).normalized()
            if r.width() >= 4 and r.height() >= 4:
                self.request_redact.emit((r.left(), r.top(), r.right(), r.bottom()))
        elif self.tool == "signature" and self._drag_start_pt is not None:
            r = QRectF(self._drag_start_pt, pt).normalized()
            if r.width() < 20 or r.height() < 10:
                r = QRectF(pt.x(), pt.y() - 30, 160, 60)
            self.request_place_signature.emit((r.left(), r.top(), r.right(), r.bottom()))

        self._drag_start_pt = None
        self._drag_current_pt = None
        self.update()

    def _show_context_menu(self, global_pos, pdf_pt: QPointF) -> None:
        menu = QMenu(self)

        # Menu kontekstowe dla klikniętego obiektu (podpis, marker, komentarz, tekst)
        hit = self._hit_test_annot(pdf_pt)
        if hit is not None:
            xref, _, atype = hit
            self._selected_annot_xref = xref
            self.annotation_selected.emit(xref)
            self.update()

            act_edit_txt = None
            if atype in ("Text", "TextBox", "Highlight", "FreeText"):
                act_edit_txt = menu.addAction("Edytuj treść")

            color_actions = {}
            if atype != "Signature":
                color_menu = menu.addMenu("Zmień kolor")
                for cname, rgb in EDIT_COLORS:
                    color_actions[color_menu.addAction(cname)] = rgb

            act_del = menu.addAction("Usuń obiekt")
            chosen = menu.exec(global_pos)
            if chosen is None:
                return
            if chosen == act_edit_txt:
                self.request_edit_annot_content.emit(xref)
            elif chosen in color_actions:
                self.request_change_annot_color.emit(xref, color_actions[chosen])
            elif chosen == act_del:
                self._selected_annot_xref = None
                self.request_delete_annot.emit(xref)
            return

        if self._selected_text:
            act_copy = menu.addAction("Kopiuj zaznaczony tekst")
            act_hl = menu.addAction("Zakreśl markerem")
            act_tr = menu.addAction("Przetłumacz zaznaczenie")
            act_cm = menu.addAction("Dodaj komentarz do zaznaczenia")
            chosen = menu.exec(global_pos)
            if chosen == act_copy:
                self.request_copy_selection.emit(self._selected_text)
            elif chosen == act_hl:
                rects = self.get_selected_rects_pt()
                if rects:
                    self.request_highlight.emit(rects)
            elif chosen == act_tr:
                self.request_translate_selection.emit(self._selected_text)
            elif chosen == act_cm:
                self.request_comment.emit((pdf_pt.x(), pdf_pt.y()), f'"{self._selected_text[:80]}" — ')
        else:
            act_cm = menu.addAction("Dodaj komentarz tutaj")
            act_txt = menu.addAction("Dodaj pole tekstowe tutaj")
            chosen = menu.exec(global_pos)
            if chosen == act_cm:
                self.request_comment.emit((pdf_pt.x(), pdf_pt.y()), "")
            elif chosen == act_txt:
                self.request_text_box.emit((pdf_pt.x(), pdf_pt.y(), pdf_pt.x() + 220, pdf_pt.y() + 48))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self._pixmap is None:
            if self._is_placeholder:
                painter.fillRect(self.rect(), QColor("#ffffff"))
                painter.setPen(QPen(QColor("#cbd5e1"), 1))
                painter.drawRect(0, 0, self.width() - 1, self.height() - 1)
                painter.setPen(QColor("#94a3b8"))
                painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, f"Ładowanie strony {self.page_index + 1}...")
                return
            painter.fillRect(self.rect(), QColor("#e2e8f0"))
            painter.setPen(QColor("#475569"))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "Otwórz plik PDF (Ctrl+O) lub przeciągnij jeden albo kilka plików tutaj",
            )
            return

        painter.drawPixmap(0, 0, self._pixmap)

        # Podświetlenie aktualnie edytowanego oryginalnego tekstu (aby był cały czas widoczny)
        if self._inline_rect_pt is not None:
            ix0, iy0, ix1, iy1 = self._inline_rect_pt
            iwr = self._pdf_rect_to_widget(QRectF(ix0, iy0, ix1 - ix0, iy1 - iy0))
            painter.fillRect(iwr, QColor(37, 99, 235, 38))
            painter.setPen(QPen(QColor("#2563eb"), 1.8, Qt.PenStyle.SolidLine))
            painter.drawRect(iwr)

        # Podświetlenie wyników wyszukiwania
        for r in self._search_rects:
            wr = self._pdf_rect_to_widget(r)
            painter.fillRect(wr, QColor(249, 115, 22, 100))
            painter.setPen(QPen(QColor(234, 88, 12), 1.5))
            painter.drawRect(wr)

        # Ramki edytowalnych obiektów w trybie Edycji
        if self.tool == "edit":
            for xref, rect, atype in self._annots_meta:
                wr = self._pdf_rect_to_widget(rect)
                if xref == self._selected_annot_xref:
                    draw_rect = self._pdf_rect_to_widget(self._edit_preview_rect) if self._edit_preview_rect else wr
                    painter.fillRect(draw_rect, QColor(37, 99, 235, 30))
                    painter.setPen(QPen(QColor("#2563eb"), 2.0, Qt.PenStyle.DashLine))
                    painter.drawRect(draw_rect)
                    if self._is_resizable_type(atype):
                        br = draw_rect.bottomRight()
                        handle = QRectF(br.x() - 5, br.y() - 5, 10, 10)
                        painter.fillRect(handle, QColor("#2563eb"))
                        painter.setPen(QPen(QColor("#ffffff"), 1))
                        painter.drawRect(handle)
                else:
                    painter.setPen(QPen(QColor(100, 116, 139, 110), 1.0, Qt.PenStyle.DotLine))
                    painter.drawRect(wr)

        # Podświetlenie zaznaczonych słów
        sel_color = self.highlight_color if self.tool == "highlight" else QColor(59, 130, 246, 95)
        for idx in self._selected_word_indices:
            w = self._words[idx]
            wr = self._pdf_rect_to_widget(QRectF(w[0], w[1], w[2] - w[0], w[3] - w[1]))
            painter.fillRect(wr, sel_color)

        # Podgląd markera prostokątnego (dla skanów bez warstwy tekstu)
        if (
            self._dragging
            and self.tool == "highlight"
            and not self._selected_word_indices
            and self._drag_start_pt is not None
            and self._drag_current_pt is not None
        ):
            r_pdf = QRectF(self._drag_start_pt, self._drag_current_pt).normalized()
            wr = self._pdf_rect_to_widget(r_pdf)
            painter.fillRect(wr, self.highlight_color)
            painter.setPen(QPen(QColor(self.highlight_color.red(), self.highlight_color.green(), self.highlight_color.blue(), 220), 1))
            painter.drawRect(wr)

        # Podgląd rysowania odręcznego markera
        if self._dragging and self.tool == "ink" and len(self._ink_points_pt) >= 2:
            c = QColor(self.highlight_color)
            c.setAlpha(120)
            pen = QPen(c, 12.0 * self._zoom, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            for i in range(1, len(self._ink_points_pt)):
                p0 = self._ink_points_pt[i - 1]
                p1 = self._ink_points_pt[i]
                painter.drawLine(
                    QPointF(p0[0] * self._zoom, p0[1] * self._zoom),
                    QPointF(p1[0] * self._zoom, p1[1] * self._zoom),
                )

        # Podgląd prostokąta podczas przeciągania (zaznaczanie, tekst, whiteout, podpis)
        if self._dragging and self._drag_start_pt is not None and self._drag_current_pt is not None:
            r_pdf = QRectF(self._drag_start_pt, self._drag_current_pt).normalized()
            wr = self._pdf_rect_to_widget(r_pdf)
            if self.tool in ("select", "edit_text"):
                painter.fillRect(wr, QColor(59, 130, 246, 28))
                painter.setPen(QPen(QColor("#3b82f6"), 1.0, Qt.PenStyle.DashLine))
                painter.drawRect(wr)
            elif self.tool == "signature":
                painter.setPen(QPen(QColor("#2563eb"), 1.5, Qt.PenStyle.DashLine))
                painter.fillRect(wr, QColor(37, 99, 235, 30))
                if self._signature_pixmap is not None and wr.width() > 8 and wr.height() > 8:
                    scaled = self._signature_pixmap.scaled(
                        int(wr.width()),
                        int(wr.height()),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    x = wr.x() + (wr.width() - scaled.width()) / 2
                    y = wr.y() + (wr.height() - scaled.height()) / 2
                    painter.drawPixmap(int(x), int(y), scaled)
                painter.drawRect(wr)
            elif self.tool == "redact":
                painter.fillRect(wr, QColor(0, 0, 0, 150))
                painter.setPen(QPen(QColor("#ef4444"), 1.5, Qt.PenStyle.DashLine))
                painter.drawRect(wr)
            elif self.tool == "whiteout":
                painter.fillRect(wr, QColor(255, 255, 255, 220))
                painter.setPen(QPen(QColor("#ef4444"), 1.5, Qt.PenStyle.DashLine))
                painter.drawRect(wr)
            elif self.tool == "text":
                painter.fillRect(wr, QColor(59, 130, 246, 30))
                painter.setPen(QPen(QColor("#2563eb"), 1.5, Qt.PenStyle.DashLine))
                painter.drawRect(wr)
