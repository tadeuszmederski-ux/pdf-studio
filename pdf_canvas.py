"""Interaktywne płótno strony PDF z trybem Edycji (przesuwanie, skalowanie, kolor, usuwanie) i markerem dla skanów."""

from __future__ import annotations

from typing import List, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QKeyEvent, QKeySequence, QMouseEvent, QPainter, QPen, QPixmap, QWheelEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QToolButton,
    QWidget,
    QWidgetAction,
)

from icons import make_svg_icon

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
    request_enter_edit_mode = Signal(int)  # xref
    request_scale_annot = Signal(int)  # xref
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
        self._edit_handle: Optional[str] = None  # "tl" | "tr" | "bl" | "br"
        self._edit_annot_type: str = ""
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
        return atype in ("Signature", "TextBox", "ScanHighlight", "Whiteout", "Square", "FreeText", "Ink")

    def _hit_resize_handle(self, pt: QPointF, rect: QRectF) -> Optional[str]:
        handle_r = 9.0 / max(self._zoom, 0.2)
        corners = (
            ("tl", rect.topLeft()),
            ("tr", rect.topRight()),
            ("bl", rect.bottomLeft()),
            ("br", rect.bottomRight()),
        )
        for name, c in corners:
            if abs(pt.x() - c.x()) <= handle_r and abs(pt.y() - c.y()) <= handle_r:
                return name
        return None

    def _scale_rect_around_center(self, rect: QRectF, factor: float) -> Tuple[float, float, float, float]:
        cx = rect.center().x()
        cy = rect.center().y()
        nw = max(20.0, rect.width() * factor)
        nh = max(12.0, rect.height() * factor)
        x0 = max(0.0, min(cx - nw / 2.0, max(0.0, self._page_width_pt - nw)))
        y0 = max(0.0, min(cy - nh / 2.0, max(0.0, self._page_height_pt - nh)))
        return (x0, y0, x0 + nw, y0 + nh)

    def get_selected_text(self) -> str:
        return self._selected_text

    def get_selected_rects_pt(self) -> List[Tuple[float, float, float, float]]:
        return [
            (self._words[i][0], self._words[i][1], self._words[i][2], self._words[i][3])
            for i in self._selected_word_indices
            if 0 <= i < len(self._words)
        ]

    def get_merged_selection_rects_pt(self) -> List[Tuple[float, float, float, float]]:
        """Łączy zaznaczone słowa w ciągłe pasy dla każdej linii (bez przerw między słowami)."""
        if not self._selected_word_indices:
            return []
        line_groups: List[Tuple[float, float, float, float]] = []
        current_key: Optional[Tuple[int, int]] = None
        cur_x0 = cur_y0 = cur_x1 = cur_y1 = 0.0

        for idx in self._selected_word_indices:
            if not (0 <= idx < len(self._words)):
                continue
            w = self._words[idx]
            key = (w[5], w[6])
            if current_key is None:
                current_key = key
                cur_x0, cur_y0, cur_x1, cur_y1 = w[0], w[1], w[2], w[3]
            elif key == current_key:
                cur_x0 = min(cur_x0, w[0])
                cur_y0 = min(cur_y0, w[1])
                cur_x1 = max(cur_x1, w[2])
                cur_y1 = max(cur_y1, w[3])
            else:
                line_groups.append((cur_x0, cur_y0 - 0.5, cur_x1, cur_y1 + 0.5))
                current_key = key
                cur_x0, cur_y0, cur_x1, cur_y1 = w[0], w[1], w[2], w[3]

        if current_key is not None:
            line_groups.append((cur_x0, cur_y0 - 0.5, cur_x1, cur_y1 + 0.5))

        # Scal sąsiednie segmenty leżące w tym samym wierszu (np. w tabelach lub rozbitych blokach)
        merged: List[Tuple[float, float, float, float]] = []
        for r in line_groups:
            if (
                merged
                and abs(merged[-1][1] - r[1]) <= 3.0
                and abs(merged[-1][3] - r[3]) <= 3.0
                and 0.0 <= (r[0] - merged[-1][2]) <= 24.0
            ):
                p = merged[-1]
                merged[-1] = (min(p[0], r[0]), min(p[1], r[1]), max(p[2], r[2]), max(p[3], r[3]))
            else:
                merged.append(r)
        return merged

    def _get_selection_union_rect_pt(self) -> Optional[Tuple[float, float, float, float]]:
        rects = self.get_merged_selection_rects_pt()
        if not rects:
            return None
        return (
            min(r[0] for r in rects),
            min(r[1] for r in rects),
            max(r[2] for r in rects),
            max(r[3] for r in rects),
        )

    def select_all_text(self) -> None:
        if not self._words:
            return
        self._selected_word_indices = list(range(len(self._words)))
        self._update_selection_text()
        self.update()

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
        if event.matches(QKeySequence.StandardKey.Copy) and self._selected_text:
            self.request_copy_selection.emit(self._selected_text)
            event.accept()
            return
        if event.matches(QKeySequence.StandardKey.SelectAll) and self._words:
            self.select_all_text()
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.tool == "edit":
            if self._selected_annot_xref is not None:
                xref = self._selected_annot_xref
                self._selected_annot_xref = None
                self.request_delete_annot.emit(xref)
                event.accept()
                return
        if self.tool == "edit" and self._selected_annot_xref is not None:
            step = 10.0 if (event.modifiers() & Qt.KeyboardModifier.ShiftModifier) else 2.0
            dx = dy = 0.0
            if event.key() == Qt.Key.Key_Left:
                dx = -step
            elif event.key() == Qt.Key.Key_Right:
                dx = step
            elif event.key() == Qt.Key.Key_Up:
                dy = -step
            elif event.key() == Qt.Key.Key_Down:
                dy = step
            if dx != 0.0 or dy != 0.0:
                cur = self._find_annot_meta(self._selected_annot_xref)
                if cur is not None:
                    r = cur[1].translated(dx, dy)
                    self.request_move_resize_annot.emit(
                        self._selected_annot_xref, (r.left(), r.top(), r.right(), r.bottom())
                    )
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
            return
        if self.tool == "select" and self._words:
            for idx, w in enumerate(self._words):
                r = QRectF(w[0] - 2, w[1] - 2, (w[2] - w[0]) + 4, (w[3] - w[1]) + 4)
                if r.contains(pt):
                    self._selected_word_indices = [idx]
                    self._update_selection_text()
                    self.update()
                    return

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
            if cur is not None and self._is_resizable_type(cur[2]):
                handle = self._hit_resize_handle(pt, cur[1])
                if handle is not None:
                    self._dragging = True
                    self._edit_action = "resize"
                    self._edit_handle = handle
                    self._edit_annot_type = cur[2]
                    self._drag_start_pt = pt
                    self._edit_orig_rect = QRectF(cur[1])
                    self._edit_preview_rect = QRectF(cur[1])
                    self.update()
                    return

            hit = self._hit_test_annot(pt)
            if hit is not None:
                xref, rect, atype = hit
                self._selected_annot_xref = xref
                self.annotation_selected.emit(xref)
                self._dragging = True
                self._edit_action = "move"
                self._edit_handle = None
                self._edit_annot_type = atype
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
            if cur is not None and self._is_resizable_type(cur[2]):
                h = self._hit_resize_handle(pt, cur[1])
                if h in ("tl", "br"):
                    self.setCursor(Qt.CursorShape.SizeFDiagCursor)
                    return
                if h in ("tr", "bl"):
                    self.setCursor(Qt.CursorShape.SizeBDiagCursor)
                    return
            if self._hit_test_annot(pt) is not None:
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
                orig = self._edit_orig_rect
                h = self._edit_handle or "br"
                x0, y0, x1, y1 = orig.left(), orig.top(), orig.right(), orig.bottom()
                if "l" in h:
                    x0 = min(x1 - 20.0, orig.left() + dx)
                if "r" in h:
                    x1 = max(x0 + 20.0, orig.right() + dx)
                if "t" in h:
                    y0 = min(y1 - 12.0, orig.top() + dy)
                if "b" in h:
                    y1 = max(y0 + 12.0, orig.bottom() + dy)

                shift_held = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                keep_aspect = (self._edit_annot_type == "Signature") != shift_held
                if keep_aspect and orig.width() > 1.0 and orig.height() > 1.0:
                    aspect = orig.width() / orig.height()
                    nw = max(20.0, x1 - x0)
                    nh = max(12.0, nw / aspect)
                    if "t" in h:
                        y0 = y1 - nh
                    else:
                        y1 = y0 + nh

                self._edit_preview_rect = QRectF(x0, y0, x1 - x0, y1 - y0)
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
            rects = self.get_merged_selection_rects_pt()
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

    def _build_styled_context_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.setStyleSheet(
            """
            QMenu {
                background-color: #262626;
                color: #f4f4f5;
                border: 1px solid #3f3f46;
                border-radius: 8px;
                padding: 6px 4px;
                font-family: 'Segoe UI';
                font-size: 9.5pt;
            }
            QMenu::item {
                padding: 7px 16px 7px 10px;
                border-radius: 5px;
                margin: 1px 4px;
                color: #f4f4f5;
            }
            QMenu::item:selected {
                background-color: #3f3f46;
                color: #ffffff;
            }
            QMenu::separator {
                height: 1px;
                background: #3f3f46;
                margin: 5px 10px;
            }
            QMenu::icon {
                padding-left: 6px;
            }
            """
        )
        return menu

    def _add_quick_toolbar(self, menu: QMenu, buttons: List[Tuple[str, str, object]]) -> None:
        """Dodaje górny pasek szybkich ikon w menu podręcznym (styl jak w Adobe Acrobat)."""
        bar = QWidget(menu)
        bar.setStyleSheet("background: transparent;")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(4)

        for icon_name, tooltip, callback in buttons:
            btn = QToolButton(bar)
            btn.setIcon(make_svg_icon(icon_name, color="#e4e4e7", size=17))
            btn.setToolTip(tooltip)
            btn.setFixedSize(32, 30)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                """
                QToolButton {
                    background: transparent;
                    border: none;
                    border-radius: 5px;
                    padding: 4px;
                }
                QToolButton:hover {
                    background-color: #3f3f46;
                }
                """
            )

            def _trigger(checked=False, cb=callback):
                menu.close()
                cb()

            btn.clicked.connect(_trigger)
            layout.addWidget(btn)

        wa = QWidgetAction(menu)
        wa.setDefaultWidget(bar)
        menu.addAction(wa)

        sep_frame = QFrame(menu)
        sep_frame.setFrameShape(QFrame.Shape.HLine)
        sep_frame.setFixedHeight(1)
        sep_frame.setStyleSheet("background-color: #3f3f46; margin: 2px 8px;")
        sep_wa = QWidgetAction(menu)
        sep_wa.setDefaultWidget(sep_frame)
        menu.addAction(sep_wa)

    def _show_context_menu(self, global_pos, pdf_pt: QPointF) -> None:
        menu = self._build_styled_context_menu()
        ico = lambda name: make_svg_icon(name, color="#e4e4e7", size=16)

        # Menu kontekstowe dla klikniętego obiektu (podpis, marker, komentarz, tekst, grafika)
        hit = self._hit_test_annot(pdf_pt)
        if hit is not None:
            xref, rect, atype = hit
            self._selected_annot_xref = xref
            self.annotation_selected.emit(xref)
            self.update()

            act_move_resize = menu.addAction(ico("move_resize"), "Przesuń / Zmień rozmiar")

            scale_actions = {}
            act_custom_scale = None
            if self._is_resizable_type(atype):
                scale_menu = menu.addMenu(ico("scale"), "Skaluj rozmiar")
                scale_menu.setStyleSheet(menu.styleSheet())
                for pct in (50, 75, 90, 110, 125, 150, 200):
                    scale_actions[scale_menu.addAction(f"{pct}%")] = pct / 100.0
                scale_menu.addSeparator()
                act_custom_scale = scale_menu.addAction("Własna skala (%)...")

            act_edit_txt = None
            if atype in ("Text", "TextBox", "Highlight", "FreeText"):
                act_edit_txt = menu.addAction(ico("edit"), "Edytuj treść")

            color_actions = {}
            if atype != "Signature":
                color_menu = menu.addMenu(ico("palette"), "Zmień kolor")
                color_menu.setStyleSheet(menu.styleSheet())
                for cname, rgb in EDIT_COLORS:
                    pix = QPixmap(12, 12)
                    pix.fill(QColor(int(rgb[0] * 255), int(rgb[1] * 255), int(rgb[2] * 255)))
                    color_actions[color_menu.addAction(QIcon(pix), cname)] = rgb

            menu.addSeparator()
            act_del = menu.addAction(ico("trash"), "Usuń obiekt")
            chosen = menu.exec(global_pos)
            if chosen is None:
                return
            if chosen == act_move_resize:
                self.request_enter_edit_mode.emit(xref)
            elif chosen in scale_actions:
                new_r = self._scale_rect_around_center(rect, scale_actions[chosen])
                self.request_move_resize_annot.emit(xref, new_r)
            elif chosen == act_custom_scale and act_custom_scale is not None:
                self.request_scale_annot.emit(xref)
            elif chosen == act_edit_txt:
                self.request_edit_annot_content.emit(xref)
            elif chosen in color_actions:
                self.request_change_annot_color.emit(xref, color_actions[chosen])
            elif chosen == act_del:
                self._selected_annot_xref = None
                self.request_delete_annot.emit(xref)
            return

        if self._selected_text:
            merged_rects = self.get_merged_selection_rects_pt()
            union_rect = self._get_selection_union_rect_pt()

            def _do_copy():
                self.request_copy_selection.emit(self._selected_text)

            def _do_highlight():
                if merged_rects:
                    self.request_highlight.emit(merged_rects)

            def _do_comment():
                self.request_comment.emit((pdf_pt.x(), pdf_pt.y()), f'"{self._selected_text[:80]}" — ')

            def _do_translate():
                self.request_translate_selection.emit(self._selected_text)

            def _do_edit_text():
                if union_rect:
                    self.request_edit_pdf_text_rect.emit(union_rect)

            def _do_redact():
                if union_rect:
                    self.request_redact.emit(union_rect)

            def _do_whiteout():
                if union_rect:
                    self.request_whiteout.emit(union_rect)

            self._add_quick_toolbar(
                menu,
                [
                    ("comment", "Dodaj komentarz do zaznaczenia", _do_comment),
                    ("highlight", "Zakreśl markerem", _do_highlight),
                    ("edit_pdf_text", "Edytuj zaznaczony tekst w PDF", _do_edit_text),
                    ("translate", "Przetłumacz zaznaczenie", _do_translate),
                    ("redact", "Anonimizuj zaznaczenie", _do_redact),
                    ("whiteout", "Zakryj korektorem (whiteout)", _do_whiteout),
                ],
            )

            act_copy = menu.addAction(ico("copy"), "Kopiuj tekst\tCtrl+C")
            act_edit_pdf = menu.addAction(ico("edit_pdf_text"), "Edytuj zaznaczony tekst")
            act_hl = menu.addAction(ico("highlight"), "Zakreśl markerem")
            act_cm = menu.addAction(ico("comment"), "Dodaj komentarz do zaznaczenia")
            act_tr = menu.addAction(ico("translate"), "Przetłumacz zaznaczenie")
            menu.addSeparator()
            act_redact = menu.addAction(ico("redact"), "Anonimizuj zaznaczenie")
            act_white = menu.addAction(ico("whiteout"), "Zakryj korektorem")

            chosen = menu.exec(global_pos)
            if chosen == act_copy:
                _do_copy()
            elif chosen == act_edit_pdf:
                _do_edit_text()
            elif chosen == act_hl:
                _do_highlight()
            elif chosen == act_cm:
                _do_comment()
            elif chosen == act_tr:
                _do_translate()
            elif chosen == act_redact:
                _do_redact()
            elif chosen == act_white:
                _do_whiteout()
        else:
            act_cm = menu.addAction(ico("comment"), "Dodaj komentarz tutaj")
            act_txt = menu.addAction(ico("text"), "Dodaj pole tekstowe tutaj")
            act_edit_here = menu.addAction(ico("edit_pdf_text"), "Edytuj tekst w tym miejscu")
            menu.addSeparator()
            act_sel_all = menu.addAction(ico("select_all"), "Zaznacz cały tekst na stronie\tCtrl+A")
            chosen = menu.exec(global_pos)
            if chosen == act_cm:
                self.request_comment.emit((pdf_pt.x(), pdf_pt.y()), "")
            elif chosen == act_txt:
                self.request_text_box.emit((pdf_pt.x(), pdf_pt.y(), pdf_pt.x() + 220, pdf_pt.y() + 48))
            elif chosen == act_edit_here:
                self.request_edit_pdf_text.emit((pdf_pt.x(), pdf_pt.y()))
            elif chosen == act_sel_all:
                self.select_all_text()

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
                        for corner in (
                            draw_rect.topLeft(),
                            draw_rect.topRight(),
                            draw_rect.bottomLeft(),
                            draw_rect.bottomRight(),
                        ):
                            handle = QRectF(corner.x() - 4.5, corner.y() - 4.5, 9, 9)
                            painter.fillRect(handle, QColor("#2563eb"))
                            painter.setPen(QPen(QColor("#ffffff"), 1))
                            painter.drawRect(handle)
                else:
                    painter.setPen(QPen(QColor(100, 116, 139, 110), 1.0, Qt.PenStyle.DotLine))
                    painter.drawRect(wr)

        # Podświetlenie zaznaczonego tekstu ciągłym pasem dla każdej linii
        sel_color = self.highlight_color if self.tool == "highlight" else QColor(56, 139, 253, 85)
        for r_pt in self.get_merged_selection_rects_pt():
            wr = self._pdf_rect_to_widget(QRectF(r_pt[0], r_pt[1], r_pt[2] - r_pt[0], r_pt[3] - r_pt[1]))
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
